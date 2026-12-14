"""The new analyzer (ADR-0003 phase 2): FastAPI + Jinja2, pages rendered on the server.

It is built at /beta/ while Streamlit keeps serving /app/; docs/phase-2-parity.md says
what it must do before it takes over. Run:

    ANALYSES_DIR=/analyses uvicorn --factory web.app:make_app --host 0.0.0.0 --port 8082

An upload is kept as it arrives and processed in a background thread (web/store.py), so
the visitor sees the page at once and it fills in as each step finishes (analysis.js).
Endpoints are plain `def`: FastAPI runs them in a thread pool, so slow pandas work never
blocks the server's event loop.
"""
import asyncio
import contextlib
import hashlib
import logging
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, File, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.concurrency import run_in_threadpool

from utils.types import ColumnType
from web.store import AnalysisStore
from web.strings import translator
from web.views import page_context, progress_context

log = logging.getLogger("uvicorn.error")  # shown by `docker logs`


@lru_cache(maxsize=None)
def asset_url(path: str) -> str:
    """/static/<path>?v=<content hash>: a new version is a new address, so browsers never
    keep an old script or stylesheet after a deploy (Caddy lets them cache /static a day)."""
    digest = hashlib.sha256((ROOT / "website" / "static" / path).read_bytes()).hexdigest()[:10]
    return f"/static/{path}?v={digest}"

ROOT = Path(__file__).resolve().parents[1]
ANALYSES_ENV_VAR = "ANALYSES_DIR"
BASE = os.environ.get("ANALYZER_BASE", "/beta")  # becomes "/app" at the switch
MAX_UPLOAD_MB = 30
ALLOWED_SUFFIXES = (".csv", ".tsv", ".txt", ".gz")
SAMPLE = ROOT / "data" / "clients_purchases.csv"
MAX_CONCURRENT_READS = 2
MAX_WAITING = 4  # files that may wait for a free slot; more are turned away
PURGE_EVERY = 60  # seconds


def create_app(store: AnalysisStore, base: str = BASE, max_reads: int = MAX_CONCURRENT_READS,
               max_waiting: int = MAX_WAITING) -> FastAPI:
    # Files are processed in the background, at most max_reads at once; a few more may wait.
    workers = ThreadPoolExecutor(max_workers=max(max_reads, 1), thread_name_prefix="analysis")
    slots = threading.BoundedSemaphore(max_reads + max_waiting) if max_reads else None
    t = translator("en")
    templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
    templates.env.globals.update(t=t, base=base, max_mb=MAX_UPLOAD_MB, asset=asset_url)

    @contextlib.asynccontextmanager
    async def lifespan(_app):
        async def purge_forever():
            while True:
                await asyncio.to_thread(store.purge)
                await asyncio.sleep(PURGE_EVERY)

        task = asyncio.create_task(purge_forever())
        yield
        task.cancel()
        workers.shutdown(wait=False, cancel_futures=True)

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    # In production Caddy serves /static from the built site; this is for running locally.
    app.mount("/static", StaticFiles(directory=ROOT / "website" / "static"), name="static")

    @app.middleware("http")
    async def timing(request: Request, call_next):
        """How long each request takes, in the Server-Timing header (browser dev tools) and,
        for uploads, in the log. No names or data are logged, only durations."""
        start = time.perf_counter()
        response = await call_next(request)
        total = time.perf_counter() - start
        response.headers["Server-Timing"] = f"total;dur={total * 1000:.0f}"
        if request.url.path.endswith(("/analyses", "/sample")):
            log.info("timing upload total=%.2fs", total)
        return response

    def page(request, template, code=200, **context):
        return templates.TemplateResponse(request, template, context, status_code=code)

    def wants_json(request):
        # The upload page's script compresses the file and sends it with fetch().
        return request.headers.get("x-upload") == "fetch"

    def upload_page(request, error=None, status=200):
        if error and wants_json(request):
            return JSONResponse({"message": error}, status_code=status)
        return page(request, "upload.html", code=status, error=error)

    def run(analysis_id):
        try:
            timings = []
            store.process(analysis_id, timings)
            log.info("timing process %s", " ".join(f"{name}={sec:.2f}s" for name, sec in timings))
        finally:
            slots.release()

    def start(request, content, name):
        """Keep the file, process it in the background and go to its page straight away."""
        if slots is None or not slots.acquire(blocking=False):
            return upload_page(request, t("error.busy"), status=503)
        try:
            analysis_id = store.add_upload(content, name)
        except BaseException:
            slots.release()
            raise
        workers.submit(run, analysis_id)
        location = f"{base}/a/{analysis_id}"
        if wants_json(request):
            return JSONResponse({"location": location})
        return RedirectResponse(location, status_code=303)

    @app.get(f"{base}/", response_class=HTMLResponse)
    def home(request: Request):
        return upload_page(request)

    @app.post(f"{base}/analyses")
    def upload(request: Request, file: UploadFile | None = File(None)):
        if file is None or not file.filename:
            return upload_page(request, t("error.missing"), status=422)
        if not file.filename.lower().endswith(ALLOWED_SUFFIXES):
            return upload_page(request, t("error.type"), status=422)
        content = file.file.read(MAX_UPLOAD_MB * 1024 * 1024 + 1)
        if len(content) > MAX_UPLOAD_MB * 1024 * 1024:
            return upload_page(request, t("error.too_big", mb=MAX_UPLOAD_MB), status=413)
        if not content:
            return upload_page(request, t("error.unreadable", reason="The file is empty."), status=422)
        name = file.filename.replace("\\", "/").rsplit("/", 1)[-1][:200]
        return start(request, content, name)

    @app.post(f"{base}/sample")
    def sample(request: Request):
        return start(request, SAMPLE.read_bytes(), SAMPLE.name)

    def body(request, analysis_id):
        """What the analysis page shows now: finished, still working, or failed."""
        progress = store.progress(analysis_id)
        if progress is None:
            return None, None
        if progress.status == "done":
            analysis = store.get(analysis_id)
            if analysis is not None:
                return "done", page_context(analysis, t)
        return progress.status, progress_context(progress, t)

    @app.get(f"{base}/a/{{analysis_id}}", response_class=HTMLResponse)
    def analysis_page(request: Request, analysis_id: str):
        status, context = body(request, analysis_id)
        if status is None:
            return page(request, "expired.html", code=404)
        return page(request, "analysis.html", code=422 if status == "error" else 200, **context)

    @app.get(f"{base}/a/{{analysis_id}}/part", response_class=HTMLResponse)
    def analysis_part(request: Request, analysis_id: str):
        """The page's content alone, asked for every second by analysis.js while it is being made."""
        status, context = body(request, analysis_id)
        if status is None:
            response = page(request, "expired_part.html", code=404)
            status = "expired"
        else:
            response = page(request, "_analysis_body.html", **context)
        response.headers["X-Analysis-Status"] = status
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.post(f"{base}/a/{{analysis_id}}/types")
    async def change_types(request: Request, analysis_id: str):
        """Change column types. The page's script sends one change (col<index>=<type>) and gets
        the page's content back; without the script, the whole list is sent and the page reloads."""
        script = request.headers.get("x-requested-with") == "fetch"
        progress = await run_in_threadpool(store.progress, analysis_id)
        if progress is None:
            return page(request, "expired_part.html" if script else "expired.html", code=404)
        if progress.status != "done" or not progress.columns:
            return page(request, "expired_part.html" if script else "expired.html", code=409)
        form = await request.form(max_fields=len(progress.columns) + 5)
        wanted = {}
        for key, value in form.items():
            if not key.startswith("col") or not key[3:].isdigit():
                continue
            index = int(key[3:])
            if index >= len(progress.columns) or value not in ColumnType._value2member_map_:
                return JSONResponse({"message": t("error.bad_type")}, status_code=422)
            wanted[progress.columns[index]] = ColumnType(value)
        before = progress.types or {}
        analysis = await run_in_threadpool(store.set_types, analysis_id, wanted)
        if analysis is None:
            return page(request, "expired_part.html" if script else "expired.html", code=404)
        if not script:
            return RedirectResponse(f"{base}/a/{analysis_id}", status_code=303)
        changes = [c for c, ct in wanted.items() if before.get(c) is not ct]
        message = (t("columns.changed", name=changes[0], type=t(f"type.{wanted[changes[0]].value}"))
                   if len(changes) == 1 else None)
        context = await run_in_threadpool(page_context, analysis, t, message)
        response = page(request, "_analysis_body.html", **context)
        response.headers["X-Analysis-Status"] = "done"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get(f"{base}/healthz")
    def health():
        return {"ok": True}

    return app


def make_app() -> FastAPI:
    """Entry point for uvicorn --factory: the analyses folder comes from the environment."""
    root = os.environ.get(ANALYSES_ENV_VAR)
    if not root:
        raise RuntimeError(f"Set {ANALYSES_ENV_VAR} to the analyses folder (a tmpfs mount).")
    return create_app(AnalysisStore(root))
