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

_COMMA_DECIMAL = re.compile(r"^[+-]?\d{1,3}(\.\d{3})*(,\d+)?$|^[+-]?\d+(,\d+)?$")
_BOOLEAN_VALUES = {"true", "false", "yes", "no", "sí", "si", "y", "n"}


# ---------------------------------------------------------------- inference

def infer_column_types(raw: pd.DataFrame) -> dict[str, ColumnType]:
    """Guess a ColumnType for every column of a DataFrame of strings."""
    return {col: infer_column_type(raw[col], name=str(col)) for col in raw.columns}


def infer_column_type(raw: pd.Series, name: str = "") -> ColumnType:
    values = _non_empty(raw)
    if values.empty:
        return ColumnType.CATEGORICAL

    tokens = _name_tokens(name)
    unique_ratio = values.nunique() / len(values)
    looks_unique = len(values) >= IDENTIFIER_MIN_ROWS and unique_ratio >= IDENTIFIER_MIN_UNIQUE_RATIO

    if _parse_ratio(to_number(values)) >= NUMERIC_MIN_RATIO:
        if tokens & ID_NAME_TOKENS and looks_unique:
            return ColumnType.IDENTIFIER
        if tokens & CODE_NAME_TOKENS or _has_leading_zeros(values):
            return ColumnType.CATEGORICAL
        return ColumnType.NUMERIC

    if _parse_ratio(to_datetime(values)) >= DATETIME_MIN_RATIO:
        return ColumnType.DATETIME

    if set(values.str.lower().unique()) <= _BOOLEAN_VALUES:
        return ColumnType.CATEGORICAL
    if looks_unique:
        return ColumnType.IDENTIFIER
    if values.str.len().mean() > TEXT_MIN_MEAN_LENGTH:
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
    """Parse numbers written as 1234.5 or as 1.234,5 / 1234,5 (decimal comma).

    The style is decided for the whole column, not per value, so a column never
    mixes both interpretations: both are tried and the one that reads more
    values wins (a tie, e.g. only integers, keeps the dot style).
    """
    text = series.astype("string").str.strip()
    dot_style = pd.to_numeric(text, errors="coerce").astype("Float64")

    # Only values that really look like "1.234,5" are rewritten; anything else
    # (e.g. "2.5") stays unparsed in this interpretation instead of becoming 25.
    looks_comma = text.str.match(_COMMA_DECIMAL).fillna(False).astype(bool)
    normalized = text.where(looks_comma).str.replace(".", "", regex=False).str.replace(",", ".", regex=False)
    comma_style = pd.to_numeric(normalized, errors="coerce").astype("Float64")

    return comma_style if comma_style.notna().sum() > dot_style.notna().sum() else dot_style


def to_datetime(series: pd.Series) -> pd.Series:
    """Parse dates with the single format (from DATE_FORMATS) that fits the most values."""
    text = series.astype("string").str.strip()
    best = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")
    for fmt in DATE_FORMATS:
        parsed = pd.to_datetime(text, format=fmt, errors="coerce")
        if parsed.notna().sum() > best.notna().sum():
            best = parsed
    return best


# ------------------------------------------------------------------ helpers

def _non_empty_mask(series: pd.Series) -> pd.Series:
    text = series.astype("string").str.strip()
    return text.notna() & (text != "")


def _non_empty(series: pd.Series) -> pd.Series:
    return series[_non_empty_mask(series)].astype("string").str.strip()


def _parse_ratio(parsed: pd.Series) -> float:
    return parsed.notna().mean() if len(parsed) else 0.0


def _name_tokens(name: str) -> set[str]:
    return {t for t in re.split(r"[^a-z0-9]+", name.lower()) if t}


def _has_leading_zeros(values: pd.Series) -> bool:
    return values.str.match(r"^0\d").any()
