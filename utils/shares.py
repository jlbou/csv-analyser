"""Share links: store a finished HTML report for 30 days behind an unguessable address.

Only the report is stored, never the CSV. Layout under the shares folder:

    public/<id>.html   served as-is by the web server (Caddy) at https://s.jlbou.dev/<id>
    meta/<id>.json     creation and expiry dates, size, and a hash of the delete key;
                       never published, and the delete key itself is never stored

Without a shares folder (SHARES_DIR unset: local runs, Streamlit Community Cloud)
the feature is off. No Streamlit here, so it can be reused behind another UI.
"""
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

ENV_VAR = "SHARES_DIR"
SHARE_BASE_URL = os.environ.get("SHARE_BASE_URL", "https://s.jlbou.dev")  # where Caddy serves public/
APP_URL = os.environ.get("APP_URL", "https://csv.jlbou.dev/app")
TTL = timedelta(days=30)
MAX_REPORT_BYTES = 5 * 1024 * 1024      # one report
MAX_TOTAL_BYTES = 2 * 1024 * 1024 * 1024  # all reports together
MAX_PER_HOUR = 10                       # new links from one client
_ID = re.compile(r"^[A-Za-z0-9_-]{22}$")  # secrets.token_urlsafe(16): 128 random bits


class ShareError(Exception):
    """A link could not be created. The message is safe to show to users."""


@dataclass(frozen=True)
class Share:
    id: str
    delete_key: str  # shown once to whoever created the link
    expires_at: datetime


class RateLimiter:
    """At most `limit` events per client in a sliding hour. In memory: a restart resets it."""

    def __init__(self, limit: int = MAX_PER_HOUR, window: float = 3600.0, clock=time.monotonic):
        self.limit, self.window, self.clock = limit, window, clock
        self._events: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, client: str) -> bool:
        now = self.clock()
        with self._lock:
            events = self._events[client]
            while events and now - events[0] >= self.window:
                events.popleft()
            if len(events) >= self.limit:
                return False
            events.append(now)
            return True


class ShareStore:
    def __init__(self, root: str | Path, limiter: RateLimiter | None = None, now=None):
        self.root = Path(root)
        self.public = self.root / "public"
        self.meta = self.root / "meta"
        self.limiter = limiter or RateLimiter()
        self.now = now or (lambda: datetime.now(timezone.utc))
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ create

    def create(self, html: str, client: str) -> Share:
        data = html.encode("utf-8")
        if len(data) > MAX_REPORT_BYTES:
            raise ShareError(f"This report is too large to share ({len(data) / 1_048_576:.1f} MB; "
                             f"the limit is {MAX_REPORT_BYTES // 1_048_576} MB). You can still download it.")
        if not self.limiter.allow(client):
            raise ShareError(f"You have created {MAX_PER_HOUR} links in the last hour. Please try again later.")
        with self._lock:
            if self.used_bytes() + len(data) > MAX_TOTAL_BYTES:
                raise ShareError("Sharing is temporarily unavailable: the storage for links is full.")
            self.public.mkdir(parents=True, exist_ok=True)
            self.meta.mkdir(parents=True, exist_ok=True)
            share_id = secrets.token_urlsafe(16)
            delete_key = secrets.token_urlsafe(24)
            created = self.now()
            meta = {
                "created": created.isoformat(timespec="seconds"),
                "expires": (created + TTL).isoformat(timespec="seconds"),
                "bytes": len(data),
                "delete_key_sha256": _hash(delete_key),
            }
            try:
                # Metadata first: a report never exists without the way to delete it.
                _write_atomic(self.meta / f"{share_id}.json", json.dumps(meta).encode())
                _write_atomic(self.public / f"{share_id}.html", data)
            except OSError as e:
                self._remove(share_id)
                raise ShareError("The link could not be saved. Please try again later.") from e
        return Share(share_id, delete_key, created + TTL)

    # ------------------------------------------------------------------ delete

    def delete(self, share_id: str, delete_key: str) -> bool:
        """True if the link existed and the key matched. A wrong key and a missing
        link look the same to the caller, so nobody can probe which links exist."""
        meta = self._meta(share_id)
        if meta is None or not hmac.compare_digest(meta["delete_key_sha256"], _hash(delete_key)):
            return False
        self._remove(share_id)
        return True

    def exists(self, share_id: str) -> bool:
        meta = self._meta(share_id)
        return meta is not None and not self._expired(meta) and (self.public / f"{share_id}.html").exists()

    # ------------------------------------------------------------- maintenance

    def purge_expired(self) -> int:
        """Delete expired links and any half-written leftovers. Returns how many links went."""
        removed = 0
        ids = {p.stem for p in self.meta.glob("*.json")} | {p.stem for p in self.public.glob("*.html")}
        for share_id in ids:
            meta = self._meta(share_id)
            if meta is None or self._expired(meta) or not (self.public / f"{share_id}.html").exists():
                self._remove(share_id)
                removed += 1
        return removed

    def used_bytes(self) -> int:
        return sum(p.stat().st_size for p in self.public.glob("*.html")) if self.public.exists() else 0

    # ----------------------------------------------------------------- helpers

    def _meta(self, share_id: str) -> dict | None:
        if not _ID.match(share_id or ""):  # also keeps paths inside the folder
            return None
        try:
            return json.loads((self.meta / f"{share_id}.json").read_text())
        except (OSError, ValueError):
            return None

    def _expired(self, meta: dict) -> bool:
        return datetime.fromisoformat(meta["expires"]) <= self.now()

    def _remove(self, share_id: str) -> None:
        if not _ID.match(share_id or ""):
            return
        # The public page goes first: once it is gone the link no longer works.
        for path in (self.public / f"{share_id}.html", self.meta / f"{share_id}.json"):
            path.unlink(missing_ok=True)


def store_from_env() -> ShareStore | None:
    """The store configured by SHARES_DIR, or None when sharing is off."""
    root = os.environ.get(ENV_VAR)
    return ShareStore(root) if root else None


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def _write_atomic(path: Path, data: bytes) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(data)
    tmp.chmod(0o644)  # the web server, another user, must be able to read it
    os.replace(tmp, path)


def main(argv: list[str]) -> None:
    """python -m utils.shares purge  (run daily by the server)."""
    store = store_from_env()
    if store is None or argv[1:] != ["purge"]:
        print("Usage: SHARES_DIR=/path python -m utils.shares purge")
        return
    removed = store.purge_expired()
    print(f"Removed {removed} expired link(s); {store.used_bytes() / 1_048_576:.1f} MB in use.")


if __name__ == "__main__":
    main(sys.argv)
