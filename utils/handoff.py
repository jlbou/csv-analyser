"""Pass a file from the landing page's drop zone to the analyzer.

The upload bridge (bridge.py) receives the file and puts it here; the analyzer (app.py)
takes it once, by its id, and the file is gone. The folder is a memory-only mount
(tmpfs) on the server, so files never reach the disk, and anything not taken within
MAX_AGE is purged.

    <dir>/<id>.csv    the file, as uploaded
    <dir>/<id>.name   its original name (shown in the analyzer and the report)
"""
import re
import secrets
import time
from dataclasses import dataclass
from pathlib import Path

HANDOFF_ENV_VAR = "HANDOFF_DIR"
MAX_AGE = 5 * 60  # seconds
MAX_BYTES = 30 * 1024 * 1024  # the analyzer's own upload limit (.streamlit/config.toml)
ALLOWED_SUFFIXES = (".csv", ".tsv", ".txt", ".gz")
_ID = re.compile(r"^[A-Za-z0-9_-]{22}$")  # secrets.token_urlsafe(16)


class HandoffError(Exception):
    """The file can't be accepted. `code` is what the landing page shows a message for."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class Handoff:
    content: bytes
    name: str


def _safe_name(name: str) -> str:
    """Keep only the file name (browsers may send a path) and drop control characters."""
    name = name.replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join(ch for ch in name if ch.isprintable()).strip()
    return name[:200] or "data.csv"


class HandoffStore:
    def __init__(self, root: str | Path, max_age: float = MAX_AGE, clock=time.time):
        self.root = Path(root)
        self.max_age = max_age
        self.clock = clock
        self.root.mkdir(parents=True, exist_ok=True)

    def put(self, content: bytes, name: str) -> str:
        name = _safe_name(name)
        if not name.lower().endswith(ALLOWED_SUFFIXES):
            raise HandoffError("type")
        if not content:
            raise HandoffError("empty")
        if len(content) > MAX_BYTES:
            raise HandoffError("size")
        file_id = secrets.token_urlsafe(16)
        data, label = self.root / f"{file_id}.csv", self.root / f"{file_id}.name"
        try:
            # The name first and the data last, through a temporary name: the analyzer
            # never sees half a file.
            label.write_text(name, encoding="utf-8")
            partial = self.root / f".{file_id}.part"
            partial.write_bytes(content)
            partial.replace(data)
        except OSError:  # the memory mount is full
            for path in (label, self.root / f".{file_id}.part"):
                path.unlink(missing_ok=True)
            raise HandoffError("busy") from None
        return file_id

    def take(self, file_id: str) -> Handoff | None:
        """Return the file and delete it. None if the id is unknown, used or expired."""
        if not _ID.fullmatch(file_id or ""):
            return None
        data, label = self.root / f"{file_id}.csv", self.root / f"{file_id}.name"
        claimed = self.root / f".{file_id}.taken"
        try:
            data.replace(claimed)  # atomic: of two tabs opening the same link, one wins
        except FileNotFoundError:
            return None
        try:
            if self.clock() - claimed.stat().st_mtime > self.max_age:
                return None
            name = label.read_text(encoding="utf-8") if label.exists() else "data.csv"
            return Handoff(content=claimed.read_bytes(), name=name)
        finally:
            claimed.unlink(missing_ok=True)
            label.unlink(missing_ok=True)

    def purge(self) -> int:
        """Delete files older than max_age. Returns how many uploads were removed."""
        removed = 0
        now = self.clock()
        for path in self.root.iterdir():
            try:
                if now - path.stat().st_mtime > self.max_age:
                    path.unlink()
                    removed += path.suffix == ".csv"
            except FileNotFoundError:
                pass
        return removed
