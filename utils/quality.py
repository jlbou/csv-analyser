"""Find problems in a dataset before analysing it.

Works on already-typed data (see utils.types). No Streamlit here.
"""
import pandas as pd

from utils.types import ColumnType

MOSTLY_EMPTY_RATIO = 0.5
# A value is "extreme" when it breaks the column's scale: more than this many
# times the 99th percentile. The usual IQR rule was tried first and rejected:
# on real skewed data (prices, review counts) it flags hundreds of legitimate
# values per column, which buries the few that are really suspicious.
EXTREME_FACTOR = 3.0
MIN_ROWS_FOR_EXTREMES = 100  # percentiles of a handful of values mean nothing


def quality_report(df: pd.DataFrame, types: dict[str, ColumnType]) -> pd.DataFrame:
    """One row per column worth reviewing (missing values, empty, constant, outliers), most missing first.

    Columns: column, type, missing (%), issues (human-readable).
    """
    rows = []
    for col in df.columns:
        series = df[col]
        missing = series.isna().mean()
        issues = []

        if missing == 1:
            issues.append("empty")
        else:
            if missing > MOSTLY_EMPTY_RATIO:
                issues.append(f"mostly empty ({missing:.0%} missing)")
            elif missing > 0:
                issues.append(f"{missing:.1%} missing" if missing >= 0.001 else "<0.1% missing")
            if series.nunique() == 1:
                issues.append(f"constant ({series.dropna().iloc[0]})")
            if types.get(col) is ColumnType.NUMERIC:
                issues.extend(extreme_values(series))

        if issues:
            rows.append({"column": col, "type": types[col].value,
                         "missing": round(missing * 100, 1), "issues": "; ".join(issues)})

    report = pd.DataFrame(rows, columns=["column", "type", "missing", "issues"])
    return report.sort_values("missing", ascending=False, ignore_index=True)


def extreme_values(series: pd.Series) -> list[str]:
    """Values that don't fit the rest of the column (e.g. an 11,245 $ night, a 0 € price)."""
    values = series.dropna().astype(float)
    if len(values) < MIN_ROWS_FOR_EXTREMES:
        return []
    issues = []
    p1, p99 = values.quantile([0.01, 0.99])

    if p99 > 0:
        too_high = values[values > EXTREME_FACTOR * p99]
        if not too_high.empty:
            issues.append(f"{len(too_high)} value(s) above {EXTREME_FACTOR:g}× the 99th percentile "
                          f"(max {format_number(too_high.max())}, p99 {format_number(p99)})")
    if p1 > 0 and (values == 0).any():
        issues.append(f"{int((values == 0).sum())} zero(s) in an otherwise positive column")
    if p1 >= 0 and (values < 0).any():
        issues.append(f"{int((values < 0).sum())} negative value(s) in an otherwise non-negative column")
    return issues


def format_number(value: float) -> str:
    """11245.03 -> '11,245'; 8.88 -> '8.88' (no scientific notation)."""
    return f"{value:,.0f}" if abs(value) >= 100 else f"{value:,.3g}"
