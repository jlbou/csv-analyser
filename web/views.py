"""Turn an analysis into what the page shows: plain values, already formatted.

Templates only lay these out; the numbers and sentences are decided here, where tests
can check them without parsing HTML.
"""
from dataclasses import dataclass

import pandas as pd

from utils.analysis import get_summary
from utils.quality import format_number, quality_report
from web.store import Analysis

STAT_ROWS = ["mean", "std", "min", "25%", "50%", "75%", "max"]


@dataclass
class Issue:
    column: str | None  # None for issues of the whole table (duplicated rows)
    text: str


def separator_label(separator: str, t) -> str:
    return t("analysis.tab") if separator == "\t" else f"“{separator}”"


def page_context(analysis: Analysis, t) -> dict:
    df = analysis.df
    summary = get_summary(df)
    quality = quality_report(df, analysis.types)
    duplicates = summary["Number of duplicated"]

    issues = []
    if duplicates:
        issues.append(Issue(None, t("quality.duplicates", count=f"{duplicates:,}")))
    issues += [Issue(row.column, row.issues) for row in quality.itertuples()]

    failed = [
        t("failed.one" if count == 1 else "failed.many", count=f"{count:,}", column=column,
          type=t(f"type.{analysis.types[column].value}"))
        for column, count in analysis.failed.items() if count
    ]

    return {
        "analysis": analysis,
        "rows": f"{df.shape[0]:,}",
        "columns_count": df.shape[1],
        "columns": [{"name": c, "type": analysis.types[c].value, "type_label": t(f"type.{analysis.types[c].value}"),
                     "missing": float(df[c].isna().mean())} for c in df.columns],
        "metrics": [(t("metrics.rows"), f"{df.shape[0]:,}"), (t("metrics.columns"), f"{df.shape[1]:,}"),
                    (t("metrics.duplicates"), f"{duplicates:,}"), (t("metrics.to_review"), f"{len(quality):,}")],
        "issues": issues,
        "failed": failed,
        "stats": _stats_table(summary["Statistics"]),
        "separator": separator_label(analysis.separator, t),
    }


def _stats_table(stats: pd.DataFrame | None) -> dict | None:
    """Columns as rows (easier to read with many columns), statistics across."""
    if stats is None:
        return None
    rows = []
    for column in stats.columns:
        values = []
        for stat in STAT_ROWS:
            value = stats.at[stat, column] if stat in stats.index else None
            values.append("" if value is None or pd.isna(value) else format_number(float(value)))
        rows.append({"column": column, "values": values})
    return {"headers": STAT_ROWS, "rows": rows}
