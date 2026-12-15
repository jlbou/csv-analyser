"""Which columns to show by default: shared by the analyzer (web/) and the report.

Plain functions of the typed data and its column types; no user interface here.
"""
import pandas as pd

from csv_analyzer.utils.chart_helpers import MAX_HEATMAP_COLUMNS, TOP_N, spearman_with
from csv_analyzer.utils.types import ColumnType

CHARTABLE = {ColumnType.NUMERIC, ColumnType.CATEGORICAL, ColumnType.DATETIME}


def columns_of(df: pd.DataFrame, types: dict, column_type: ColumnType) -> list[str]:
    """Columns of one type that have at least one value."""
    return [c for c in df.columns if types[c] is column_type and df[c].notna().any()]


def group_columns(df: pd.DataFrame, types: dict) -> list[str]:
    """Columns a number can be grouped by: categories, then dates."""
    return columns_of(df, types, ColumnType.CATEGORICAL) + columns_of(df, types, ColumnType.DATETIME)


def default_value(df: pd.DataFrame, numeric: list[str]) -> str:
    # The column with the largest values is usually the money/amount one.
    return max(numeric, key=lambda c: abs(df[c].astype(float).mean()))


def default_group(df: pd.DataFrame, types: dict, groups: list[str]) -> str:
    # The categorical column with the most groups that still fit in one readable chart
    # (districts, room types...); binary flags like yes/no say less.
    categorical = [c for c in groups if types[c] is ColumnType.CATEGORICAL and 2 <= df[c].nunique() <= TOP_N]
    if categorical:
        return max(categorical, key=lambda c: df[c].nunique())
    return groups[0]


def heatmap_columns(df: pd.DataFrame, numeric: list[str], focus: str | None,
                    correlations: pd.Series | None = None) -> list[str]:
    """At most MAX_HEATMAP_COLUMNS: with a focus, the ones most related to it.

    correlations: spearman_with(df[numeric], focus), when the caller already has it.
    """
    if len(numeric) <= MAX_HEATMAP_COLUMNS:
        return numeric
    if focus:
        # The focus may be left out of `numeric` (a latitude is not drawn in the heatmap), so
        # it is added to the frame it is ranked against.
        frame = df[numeric] if focus in numeric else df[numeric + [focus]]
        ranked = (correlations if correlations is not None else spearman_with(frame, focus))
        ranked = ranked.reindex([c for c in numeric if c != focus]).abs()
        others = ranked.sort_values(ascending=False).index[: MAX_HEATMAP_COLUMNS - 1]
        return [focus, *others]
    return numeric[:MAX_HEATMAP_COLUMNS]


def first_chartable(df: pd.DataFrame, types: dict) -> str:
    """The first column that has a chart (not an id column), else the first column."""
    return next((c for c in df.columns if types[c] in CHARTABLE and df[c].nunique() > 1), df.columns[0])
