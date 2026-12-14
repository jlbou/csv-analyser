"""The new analyzer (ADR-0003 phase 2): FastAPI + Jinja2, pages rendered on the server.

It is built at /beta/ while Streamlit keeps serving /app/; docs/phase-2-parity.md says
what it must do before it takes over. Run:

    ANALYSES_DIR=/analyses uvicorn --factory web.app:make_app --host 0.0.0.0 --port 8082

Endpoints are plain `def`: FastAPI runs them in a thread pool, so slow pandas work
never blocks the server's event loop. A semaphore caps how many files are read at once.
"""
import asyncio
import contextlib
import logging
import os
import threading
import time
from pathlib import Path

from fastapi import FastAPI, File, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from utils.loader import CSVLoadError, load_csv
from web.store import AnalysisStore
from web.strings import translator
from web.views import page_context

log = logging.getLogger("uvicorn.error")  # shown by `docker logs`

ROOT = Path(__file__).resolve().parents[1]
ANALYSES_ENV_VAR = "ANALYSES_DIR"
BASE = os.environ.get("ANALYZER_BASE", "/beta")  # becomes "/app" at the switch
MAX_UPLOAD_MB = 30
ALLOWED_SUFFIXES = (".csv", ".tsv", ".txt", ".gz")
SAMPLE = ROOT / "data" / "clients_purchases.csv"
MAX_CONCURRENT_READS = 2
PURGE_EVERY = 60  # seconds


def create_app(store: AnalysisStore, base: str = BASE, max_reads: int = MAX_CONCURRENT_READS) -> FastAPI:
    reads = threading.BoundedSemaphore(max_reads)
    t = translator("en")
    templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
    templates.env.globals.update(t=t, base=base, max_mb=MAX_UPLOAD_MB)

    @contextlib.asynccontextmanager
    async def lifespan(_app):
        async def purge_forever():
            while True:
                await asyncio.to_thread(store.purge)
                await asyncio.sleep(PURGE_EVERY)

        task = asyncio.create_task(purge_forever())
        yield
        task.cancel()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def timing(request: Request, call_next):
        """How long each step takes, in the log and in the Server-Timing header (browser dev tools).
        "total" includes receiving the upload; the steps are measured in the handlers. No names
        or data are logged, only the kind of request and durations."""
        request.state.steps = []
        start = time.perf_counter()
        response = await call_next(request)
        steps = [("total", time.perf_counter() - start), *request.state.steps]
        response.headers["Server-Timing"] = ", ".join(f"{name};dur={sec * 1000:.0f}" for name, sec in steps)
        kind = "upload" if request.url.path.endswith(("/analyses", "/sample")) else \
               "page" if "/a/" in request.url.path else None
        if kind:
            log.info("timing %s %s", kind, " ".join(f"{name}={sec:.2f}s" for name, sec in steps))
        return response

    @contextlib.contextmanager
    def step(request, name):
        start = time.perf_counter()
        yield
        request.state.steps.append((name, time.perf_counter() - start))
    # In production Caddy serves /static from the built site; this is for running locally.
    app.mount("/static", StaticFiles(directory=ROOT / "website" / "static"), name="static")

    def page(request, name, status=200, **context):
        return templates.TemplateResponse(request, name, context, status_code=status)

    def wants_json(request):
        # The upload page's script compresses the file and sends it with fetch().
        return request.headers.get("x-upload") == "fetch"

    def upload_page(request, error=None, status=200):
        if error and wants_json(request):
            return JSONResponse({"message": error}, status_code=status)
        return page(request, "upload.html", status=status, error=error)

    def analyse(request, read):
        """Read a file (under the concurrency cap), store it and go to its page."""
        if not reads.acquire(blocking=False):
            return upload_page(request, t("error.busy"), status=503)
        try:
            with step(request, "read_csv"):
                loaded, name = read()
            analysis = store.create(loaded.df, name, loaded.encoding, loaded.separator,
                                    timings=request.state.steps)
        except CSVLoadError as e:
            return upload_page(request, t("error.unreadable", reason=str(e)), status=422)
        finally:
            reads.release()
        location = f"{base}/a/{analysis.id}"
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
        name = file.filename.replace("\\", "/").rsplit("/", 1)[-1][:200]
        return analyse(request, lambda: (load_csv(content), name))

    @app.post(f"{base}/sample")
    def sample(request: Request):
        return analyse(request, lambda: (load_csv(SAMPLE), SAMPLE.name))

    @app.get(f"{base}/a/{{analysis_id}}", response_class=HTMLResponse)
    def analysis_page(request: Request, analysis_id: str):
        with step(request, "load"):
            analysis = store.get(analysis_id)
        if analysis is None:
            return page(request, "expired.html", status=404)
        with step(request, "summary_quality"):
            context = page_context(analysis, t)
        with step(request, "render"):
            return page(request, "analysis.html", **context)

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
