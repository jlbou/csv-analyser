"""Analyses kept between clicks.

Each page of the new analyzer is a separate request, so the uploaded data must wait
somewhere between them. It waits here, in a folder that is a memory-only mount (tmpfs)
on the server, and is deleted IDLE_TTL after the last time it was used.

    <root>/<id>/raw.parquet     the file as read: every value still text
    <root>/<id>/typed.parquet   the same data converted to the chosen column types
    <root>/<id>/meta.json       file name, encoding, separator, types, failed conversions
"""
import json
import re
import secrets
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from utils.types import ColumnType, apply_types, infer_column_types

IDLE_TTL = 30 * 60  # seconds after the last click
_ID = re.compile(r"^[A-Za-z0-9_-]{22}$")  # secrets.token_urlsafe(16)


@dataclass
class Analysis:
    id: str
    name: str
    encoding: str
    separator: str
    types: dict[str, ColumnType]
    failed: dict[str, int]
    df: pd.DataFrame = field(repr=False)


class AnalysisStore:
    def __init__(self, root: str | Path, ttl: float = IDLE_TTL, clock=time.time):
        self.root = Path(root)
        self.ttl = ttl
        self.clock = clock
        self.root.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ create
    def create(self, raw: pd.DataFrame, name: str, encoding: str, separator: str,
               timings: list | None = None) -> Analysis:
        """Store a file read by utils.loader (all text), with its detected types.

        timings, if given, receives (step, seconds) pairs: where the time goes on a slow server.
        """
        timings = timings if timings is not None else []
        clock = time.perf_counter
        start = clock()
        types = infer_column_types(raw)
        timings.append(("infer_types", clock() - start))
        analysis_id = secrets.token_urlsafe(16)
        folder = self.root / analysis_id
        folder.mkdir()
        try:
            start = clock()
            raw.to_parquet(folder / "raw.parquet", index=False)
            timings.append(("write_raw", clock() - start))
            start = clock()
            df, failed = apply_types(raw, types)
            timings.append(("apply_types", clock() - start))
            start = clock()
            df.to_parquet(folder / "typed.parquet", index=False)
            timings.append(("write_typed", clock() - start))
            self._write_meta(folder, {"name": name, "encoding": encoding, "separator": separator,
                                      "types": {c: t.value for c, t in types.items()}, "failed": failed})
        except BaseException:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        return Analysis(analysis_id, name, encoding, separator, types, failed, df)

    # ------------------------------------------------------------------ read
    def get(self, analysis_id: str) -> Analysis | None:
        """The analysis, or None if the id is unknown or it expired. Each read counts as a click."""
        folder = self._folder(analysis_id)
        if folder is None:
            return None
        meta_path = folder / "meta.json"
        if self.clock() - meta_path.stat().st_mtime > self.ttl:
            shutil.rmtree(folder, ignore_errors=True)
            return None
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        meta_path.touch()  # the idle time starts again
        df = pd.read_parquet(folder / "typed.parquet")
        types = {c: ColumnType(t) for c, t in meta["types"].items()}
        return Analysis(analysis_id, meta["name"], meta["encoding"], meta["separator"],
                        types, meta["failed"], df)

    def set_types(self, analysis_id: str, types: dict[str, ColumnType]) -> Analysis | None:
        """Convert the original text again with the types the visitor chose."""
        folder = self._folder(analysis_id)
        if folder is None:
            return None
        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        raw = pd.read_parquet(folder / "raw.parquet")
        types = {c: types.get(c, ColumnType(meta["types"][c])) for c in raw.columns}
        df, failed = apply_types(raw, types)
        df.to_parquet(folder / "typed.parquet", index=False)
        meta.update(types={c: t.value for c, t in types.items()}, failed=failed)
        self._write_meta(folder, meta)
        return Analysis(analysis_id, meta["name"], meta["encoding"], meta["separator"], types, failed, df)

    # ------------------------------------------------------------------ clean-up
    def purge(self) -> int:
        """Delete analyses idle for longer than the TTL. Returns how many were removed."""
        removed = 0
        now = self.clock()
        for folder in self.root.iterdir():
            meta = folder / "meta.json"
            try:
                idle = now - meta.stat().st_mtime
            except FileNotFoundError:  # half-created, or being deleted
                idle = now - folder.stat().st_mtime if folder.exists() else 0
            if idle > self.ttl:
                shutil.rmtree(folder, ignore_errors=True)
                removed += 1
        return removed

    def used_bytes(self) -> int:
        return sum(p.stat().st_size for p in self.root.rglob("*") if p.is_file())

    # ------------------------------------------------------------------ helpers
    def _folder(self, analysis_id: str) -> Path | None:
        if not _ID.fullmatch(analysis_id or ""):
            return None
        folder = self.root / analysis_id
        return folder if (folder / "meta.json").exists() else None

    @staticmethod
    def _write_meta(folder: Path, meta: dict) -> None:
        partial = folder / "meta.json.part"
        partial.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        partial.replace(folder / "meta.json")
