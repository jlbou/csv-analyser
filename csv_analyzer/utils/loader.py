"""Load CSV files whose separator and encoding are not known in advance.

Every column is read as text: deciding what a column really is (number, date,
code...) is the job of utils.types, so that nothing is lost at read time
(e.g. the leading zero of postal code 08001).

No user interface here: the same logic serves the analyzer and the tests.
"""
import csv
import gzip
import io
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

# Tried in order. utf-8-sig also handles the BOM that Excel adds when it
# exports "CSV UTF-8". cp1252 covers files exported by Excel on Spanish /
# Western European Windows. latin-1 never fails to decode, so it is the last resort.
ENCODINGS = ("utf-8-sig", "cp1252", "latin-1")
SEPARATORS = ",;\t|"
SNIFF_SAMPLE_CHARS = 64 * 1024
MAX_FILE_BYTES = 50 * 1024 * 1024  # 50 MB, once decompressed
GZIP_MAGIC = b"\x1f\x8b"


class CSVLoadError(Exception):
    """The file could not be turned into a table. The message is safe to show to users."""


@dataclass
class LoadedCSV:
    df: pd.DataFrame
    encoding: str
    separator: str


def load_csv(source, max_bytes: int = MAX_FILE_BYTES) -> LoadedCSV:
    """Read a CSV from a path, raw bytes or a file-like object (e.g. an upload).

    max_bytes: the largest file accepted once decompressed (the server keeps it small; a
    local run can afford more).
    """
    raw = _read_bytes(source)
    if raw[:2] == GZIP_MAGIC:  # .csv.gz, as published by many open-data sites
        try:
            # Read at most one byte past the limit: a tiny file that expands to
            # gigabytes (a "gzip bomb") must not exhaust the server's memory.
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f:
                raw = f.read(max_bytes + 1)
        except (OSError, EOFError) as e:
            raise CSVLoadError("The compressed file is damaged.") from e
    if len(raw) > max_bytes:
        raise CSVLoadError(f"The file is larger than {max_bytes // (1024 * 1024)} MB.")
    if not raw.strip():
        raise CSVLoadError("The file is empty.")

    encoding = _detect_encoding(raw)
    separator = _detect_separator(raw[:SNIFF_SAMPLE_CHARS].decode(encoding, errors="ignore"))

    try:
        # From the bytes, not from a decoded copy: pandas decodes while it parses,
        # which is faster and holds one copy of the file in memory instead of two.
        df = pd.read_csv(io.BytesIO(raw), sep=separator, dtype=str, encoding=encoding)
    except pd.errors.EmptyDataError as e:
        raise CSVLoadError("The file has no columns.") from e
    except pd.errors.ParserError as e:
        raise CSVLoadError(f"The file is not a valid CSV: {e}") from e

    if df.empty:
        raise CSVLoadError("The file has a header but no data rows.")

    return LoadedCSV(df=df, encoding=encoding, separator=separator)


def _read_bytes(source) -> bytes:
    if isinstance(source, bytes):
        return source
    if isinstance(source, (str, Path)):
        try:
            return Path(source).read_bytes()
        except FileNotFoundError as e:
            raise CSVLoadError(f"File {source} not found.") from e
    if hasattr(source, "getvalue"):  # io.BytesIO and other file-like objects
        return source.getvalue()
    return source.read()


def _detect_encoding(raw: bytes) -> str:
    for encoding in ENCODINGS:
        try:
            raw.decode(encoding)
            return encoding
        except UnicodeDecodeError:
            continue
    raise CSVLoadError("Could not detect the file encoding.")  # unreachable with latin-1, kept as a guard


def _detect_separator(text: str) -> str:
    sample = text[:SNIFF_SAMPLE_CHARS]
    try:
        return csv.Sniffer().sniff(sample, delimiters=SEPARATORS).delimiter
    except csv.Error:
        # A single-column file has no separator to find; a comma is the safe default.
        return ","
