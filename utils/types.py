"""Decide what each column of a CSV is, and convert it accordingly.

The loader reads every column as text. This module then:
  1. infers a ColumnType per column (infer_column_types), and
  2. converts the raw text into real dtypes (apply_types).

Keeping both steps separate lets the user correct a wrong guess before the
conversion happens. No Streamlit here, so it can be reused behind another UI.
"""
import re
from enum import Enum

import pandas as pd


class ColumnType(str, Enum):
    NUMERIC = "numeric"          # quantities you can sum or average
    CATEGORICAL = "categorical"  # a limited set of labels (region, category, postal code)
    DATETIME = "datetime"
    IDENTIFIER = "identifier"    # (almost) one distinct value per row: ids, emails, phones
    TEXT = "text"                # free text: comments, descriptions


# Share of non-empty values that must parse for a guess to be accepted.
NUMERIC_MIN_RATIO = 0.95
DATETIME_MIN_RATIO = 0.90
IDENTIFIER_MIN_UNIQUE_RATIO = 0.95
IDENTIFIER_MIN_ROWS = 20         # with fewer rows everything looks unique
TEXT_MIN_MEAN_LENGTH = 40
# Guessing the format (number? date? which style?) is the slow part, and a
# random sample of this size gives the same answer as the whole column; the
# cheap checks (uniqueness, constant) still look at every value.
INFER_SAMPLE_SIZE = 5000

# Name tokens that mean "these digits are a code, not a quantity".
CODE_NAME_TOKENS = {"code", "zip", "postal", "cp", "phone", "tel"}
ID_NAME_TOKENS = {"id", "uuid", "key"}

# Tried in order; day-first formats go before month-first (European files).
DATE_FORMATS = (
    "ISO8601",
    "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y",
    "%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S",
    "%d/%m/%y",
    "%m/%d/%Y",
)

LATITUDE_NAME_TOKENS = {"lat", "latitude"}
LONGITUDE_NAME_TOKENS = {"lon", "lng", "long", "longitude"}
URL_MIN_RATIO = 0.90

_COMMA_DECIMAL = re.compile(r"^[+-]?\d{1,3}(\.\d{3})*(,\d+)?$|^[+-]?\d+(,\d+)?$")
_THOUSANDS_COMMA = re.compile(r"^[+-]?\d{1,3}(,\d{3})+(\.\d+)?$")  # 1,234.56 (English style)
_NOISE = r"[€$£¥\s\u00a0]"  # currency symbols and spaces, removed before parsing
_BOOLEAN_VALUES = {"true", "false", "yes", "no", "sí", "si", "y", "n", "t", "f"}


# ---------------------------------------------------------------- inference

def infer_column_types(raw: pd.DataFrame) -> dict[str, ColumnType]:
    """Guess a ColumnType for every column of a DataFrame of strings."""
    return {col: infer_column_type(raw[col], name=str(col)) for col in raw.columns}


def infer_column_type(raw: pd.Series, name: str = "") -> ColumnType:
    values = _non_empty(raw)
    if values.empty:
        return ColumnType.CATEGORICAL

    tokens = name_tokens(name)
    distinct = values.nunique()
    looks_unique = len(values) >= IDENTIFIER_MIN_ROWS and distinct / len(values) >= IDENTIFIER_MIN_UNIQUE_RATIO
    sample = values.sample(INFER_SAMPLE_SIZE, random_state=0) if len(values) > INFER_SAMPLE_SIZE else values

    if _parse_ratio(to_number(sample)) >= NUMERIC_MIN_RATIO:
        if tokens & ID_NAME_TOKENS:
            # A unique id names a row; a repeated one (host_id) groups rows.
            return ColumnType.IDENTIFIER if looks_unique else ColumnType.CATEGORICAL
        if tokens & CODE_NAME_TOKENS or _has_leading_zeros(values):
            return ColumnType.CATEGORICAL
        if distinct == 1:
            return ColumnType.CATEGORICAL  # a constant has no mean worth showing
        return ColumnType.NUMERIC

    if _parse_ratio(to_datetime(sample)) >= DATETIME_MIN_RATIO:
        return ColumnType.DATETIME

    if sample.str.match(r"^https?://").mean() >= URL_MIN_RATIO:
        return ColumnType.IDENTIFIER
    if set(values.str.lower().unique()) <= _BOOLEAN_VALUES:
        return ColumnType.CATEGORICAL
    if looks_unique:
        return ColumnType.IDENTIFIER
    if sample.str.len().mean() > TEXT_MIN_MEAN_LENGTH:
        return ColumnType.TEXT
    return ColumnType.CATEGORICAL


# --------------------------------------------------------------- conversion

def apply_types(raw: pd.DataFrame, types: dict[str, ColumnType]) -> tuple[pd.DataFrame, dict[str, int]]:
    """Convert raw text columns to the chosen types.

    Returns the converted DataFrame (a new one; raw is not modified) and, per
    column, how many non-empty values could not be converted and became empty.
    """
    df = pd.DataFrame(index=raw.index)
    failed: dict[str, int] = {}
    for col in raw.columns:
        column_type = ColumnType(types.get(col, ColumnType.CATEGORICAL))
        series = raw[col]
        if column_type is ColumnType.NUMERIC:
            converted = to_number(series)
        elif column_type is ColumnType.DATETIME:
            converted = to_datetime(series)
        else:
            converted = series.str.strip()

        lost = int((_non_empty_mask(series) & converted.isna()).sum())
        if lost:
            failed[col] = lost
        df[col] = converted
    return df, failed


def to_number(series: pd.Series) -> pd.Series:
    """Parse numbers written in any of these styles:

        1234.5   1234,5   1.234,5   1,234.5   $274.00   12 €   95%

    Currency symbols, spaces and a trailing % are removed first ("95%" -> 95).
    The style is then decided for the whole column, not per value, so a
    column never mixes interpretations: every style is tried and the one that
    reads more values wins. On a tie the order is dot, then decimal comma
    (so an ambiguous "1,234" is read as 1.234).
    """
    text = series.astype("string").str.strip()
    text = text.str.replace(_NOISE, "", regex=True).str.replace(r"%$", "", regex=True)

    dot_style = pd.to_numeric(text, errors="coerce")

    # Only values that really look like "1.234,5" are rewritten; anything else
    # (e.g. "2.5") stays unparsed in this interpretation instead of becoming 25.
    looks_comma = text.str.match(_COMMA_DECIMAL).fillna(False).astype(bool)
    comma = text.where(looks_comma).str.replace(".", "", regex=False).str.replace(",", ".", regex=False)
    comma_style = pd.to_numeric(comma, errors="coerce")

    looks_thousands = text.str.match(_THOUSANDS_COMMA).fillna(False).astype(bool)
    thousands = text.where(~looks_thousands, text.str.replace(",", "", regex=False))
    thousands_style = pd.to_numeric(thousands, errors="coerce")

    candidates = [dot_style, comma_style, thousands_style]
    best = max(candidates, key=lambda parsed: parsed.notna().sum())  # max keeps the first on ties
    return best.astype("Float64")


def to_datetime(series: pd.Series) -> pd.Series:
    """Parse dates with the single format (from DATE_FORMATS) that fits the most values."""
    text = series.astype("string").str.strip()
    best = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")
    for fmt in DATE_FORMATS:
        parsed = pd.to_datetime(text, format=fmt, errors="coerce")
        if parsed.notna().sum() > best.notna().sum():
            best = parsed
    return best


# -------------------------------------------------------------- coordinates

def find_coordinates(df: pd.DataFrame, types: dict[str, ColumnType]) -> tuple[str, str] | None:
    """Return the (latitude, longitude) column names if the data has a valid pair."""
    def candidates(tokens, limit):
        return [
            c for c in df.columns
            if types.get(c) is ColumnType.NUMERIC
            and name_tokens(str(c)) & tokens
            and df[c].notna().any()
            and df[c].dropna().astype(float).abs().le(limit).all()
        ]

    latitudes = candidates(LATITUDE_NAME_TOKENS, 90)
    longitudes = candidates(LONGITUDE_NAME_TOKENS, 180)
    return (latitudes[0], longitudes[0]) if latitudes and longitudes else None


# ------------------------------------------------------------------ helpers

def _non_empty_mask(series: pd.Series) -> pd.Series:
    text = series.astype("string").str.strip()
    return text.notna() & (text != "")


def _non_empty(series: pd.Series) -> pd.Series:
    return series[_non_empty_mask(series)].astype("string").str.strip()


def _parse_ratio(parsed: pd.Series) -> float:
    return parsed.notna().mean() if len(parsed) else 0.0


def name_tokens(name: str) -> set[str]:
    return {t for t in re.split(r"[^a-z0-9]+", name.lower()) if t}


def _has_leading_zeros(values: pd.Series) -> bool:
    return values.str.match(r"^0\d").any()
