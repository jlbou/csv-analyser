"""Upload bridge: the landing page's drop zone sends the file here.

The file is put in the handoff folder (memory only, see utils/handoff.py) and the
browser is sent on to the analyzer with the file's id: /app/?file=<id>. Errors go back
to the landing page as /?upload_error=<code>, which the page turns into a message.

Run (the Docker image has everything):
    HANDOFF_DIR=/handoff uvicorn --factory bridge:make_app --host 0.0.0.0 --port 8081
"""
import asyncio
import contextlib
import os

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse

from utils.handoff import MAX_BYTES, HandoffError, HandoffStore, HANDOFF_ENV_VAR
from utils.shares import RateLimiter

APP_PATH = os.environ.get("APP_PATH", "/app/")
UPLOADS_PER_HOUR = int(os.environ.get("UPLOADS_PER_HOUR", "30"))
PURGE_EVERY = 60  # seconds


def create_app(store: HandoffStore, limiter: RateLimiter | None = None) -> FastAPI:
    limiter = limiter or RateLimiter(limit=UPLOADS_PER_HOUR)

    @contextlib.asynccontextmanager
    async def lifespan(_app):
        async def purge_forever():
            while True:
                store.purge()
                await asyncio.sleep(PURGE_EVERY)

        task = asyncio.create_task(purge_forever())
        yield
        task.cancel()

    api = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @api.post("/upload")
    async def upload(request: Request):
        # The page's script compresses the file and sends it with fetch(); it wants JSON
        # back instead of a redirect. Without the script, the form posts and is redirected.
        script = request.headers.get("x-upload") == "fetch"

        def back(code: str):
            if script:
                return JSONResponse({"error": code}, status_code=422)
            return RedirectResponse(f"/?upload_error={code}#drop", status_code=303)

        # Behind Caddy the visitor's address is in X-Forwarded-For (Caddy replaces any
        # value the visitor sent); without Caddy, the socket's address.
        client = (request.headers.get("x-forwarded-for", "").split(",")[0].strip()
                  or (request.client.host if request.client else "unknown"))
        if not limiter.allow(client):
            return back("rate")
        try:
            form = await request.form(max_files=1, max_fields=5)
        except Exception:  # not a form, or a malformed one
            return back("missing")
        upload = form.get("file")
        if upload is None or not hasattr(upload, "read") or not upload.filename:
            return back("missing")
        content = await upload.read(MAX_BYTES + 1)
        await form.close()
        try:
            file_id = store.put(content, upload.filename)
        except HandoffError as e:
            return back(e.code)
        location = f"{APP_PATH}?file={file_id}"
        if script:
            return JSONResponse({"location": location})
        return RedirectResponse(location, status_code=303)

    @api.get("/upload")
    async def upload_page():
        return RedirectResponse("/", status_code=303)

    @api.get("/healthz")
    async def health():
        return PlainTextResponse("ok")

    return api


def make_app() -> FastAPI:
    """Entry point for uvicorn --factory: the handoff folder comes from the environment."""
    root = os.environ.get(HANDOFF_ENV_VAR)
    if not root:
        raise RuntimeError(f"Set {HANDOFF_ENV_VAR} to the handoff folder (a tmpfs mount).")
    return create_app(HandoffStore(root))
