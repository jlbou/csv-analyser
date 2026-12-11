"""Build a self-contained HTML report of an analysis.

One .html file that opens offline and can be emailed: styles are inline and
charts are embedded as PNG images (base64), never linked. No Streamlit here.

Privacy and safety:
  - Identifier columns (emails, phones, ids) never show values in the report.
  - Every string that comes from the user's file (column names, labels) is
    escaped before it goes into the HTML, so a file cannot inject markup or
    scripts into the report.
"""
import base64
import html
import io
from dataclasses import dataclass
from datetime import datetime

import matplotlib

matplotlib.use("Agg")  # the report is built without a display, also on servers
import matplotlib.pyplot as plt
import pandas as pd

from utils import charts
from utils.analysis import get_summary
from utils.quality import format_number, quality_report
from utils.types import ColumnType

MAX_COLUMN_CHARTS = 12
MAX_CATEGORIES_FOR_CHART = 50   # a "top 15 of 14,387 titles" chart says nothing
MIN_DATES_FOR_CHART = 10        # 3 scrape dates make a meaningless time line
FOLD_TABLES_OVER = 15           # longer tables start folded (click to open)
CHART_DPI = 100


@dataclass
class ReportOptions:
    """What the user was looking at in the app, so the report matches it."""
    file_name: str = "data.csv"
    focus: str | None = None              # numeric column to explain
    group: str | None = None              # categorical/date column for the relationship chart
    agg: str = "mean"
    coordinates: tuple[str, str] | None = None


def build_report(df: pd.DataFrame, types: dict[str, ColumnType], options: ReportOptions) -> str:
    """Return the full HTML document as a string."""
    summary = get_summary(df)
    quality = quality_report(df, types)
    sections = [
        _header(df, summary, quality, options),
        _quality_section(quality, summary["Number of duplicated"]),
        _types_section(df, types),
        _statistics_section(summary["Statistics"]),
        _focus_section(df, types, options),
        _locations_section(df, options),
        _correlation_section(df, types, options),
        _column_charts_section(df, types, options.focus),
    ]
    body = "\n".join(s for s in sections if s)
    title = _e(f"CSV Analyzer report: {options.file_name}")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>{_CSS}</style></head>
<body><main>
{body}
<footer>Generated with CSV Analyzer on {datetime.now():%Y-%m-%d %H:%M}.
Values are computed automatically; check them before taking decisions.</footer>
</main></body></html>"""


# ---------------------------------------------------------------- sections

def _header(df, summary, quality, options):
    cards = "".join(
        f"<div class='card'><div class='label'>{label}</div><div class='value'>{value}</div></div>"
        for label, value in [
            ("Rows", f"{summary['Number of rows']:,}"),
            ("Columns", summary["Number of columns"]),
            ("Duplicated rows", summary["Number of duplicated"]),
            ("Columns to review", len(quality)),
        ]
    )
    focus = f"<p>Focus column: <b>{_e(options.focus)}</b></p>" if options.focus else ""
    return f"<h1>{_e(options.file_name)}</h1>{focus}<div class='cards'>{cards}</div>"


def _quality_section(quality, duplicates):
    if quality.empty and not duplicates:
        return "<h2>Data quality</h2><p class='ok'>No issues found.</p>"
    dup = f"<p class='warn'>{duplicates} duplicated row(s).</p>" if duplicates else ""
    table = _table(quality.rename(columns={"missing": "missing (%)"})) if not quality.empty else ""
    return f"<h2>Data quality</h2>{dup}{_fold(table, len(quality))}"


def _types_section(df, types):
    # No example values on purpose: they could be personal data (emails, names).
    rows = pd.DataFrame({
        "column": list(df.columns),
        "type": [types[c].value for c in df.columns],
        "missing (%)": [round(df[c].isna().mean() * 100, 1) for c in df.columns],
        "distinct values": [int(df[c].nunique()) for c in df.columns],
    })
    return f"<h2>Columns</h2>{_fold(_table(rows), len(rows))}"


def _statistics_section(statistics):
    if statistics is None:
        return ""
    # One row per column: a wide table with dozens of columns doesn't fit a page.
    return _section("Statistics (numeric columns)", _fold(_table(statistics.T.round(2), index=True), len(statistics.columns)))


def _focus_section(df, types, options):
    focus = options.focus
    if not focus or focus not in df.columns:
        return ""
    parts = [f"<h2>Focus: {_e(focus)}</h2>"]
    if df.select_dtypes(include="number").shape[1] >= 2:
        parts.append(_img(charts.plot_target_correlation(df, focus)))
    group = options.group
    if group in df.columns:
        if types[group] is ColumnType.DATETIME:
            parts.append(_img(charts.plot_numeric_over_time(df, focus, group, options.agg)))
        elif types[group] is ColumnType.CATEGORICAL:
            parts.append(_img(charts.plot_numeric_by_category(df, focus, group, options.agg)))
    return "".join(parts)


def _locations_section(df, options):
    if not options.coordinates:
        return ""
    lat, lon = options.coordinates
    return f"<h2>Locations</h2>{_img(plot_locations(df, lat, lon, options.focus))}"


def _correlation_section(df, types, options):
    numeric = [c for c in df.columns if types[c] is ColumnType.NUMERIC and df[c].notna().any()
               and c not in (options.coordinates or ())]
    if len(numeric) < 2:
        return ""
    if len(numeric) > charts.MAX_HEATMAP_COLUMNS and options.focus in numeric:
        ranked = charts.spearman_with(df[numeric], options.focus).abs().sort_values(ascending=False)
        numeric = [options.focus, *ranked.index[: charts.MAX_HEATMAP_COLUMNS - 1]]
    return f"<h2>Correlation</h2>{_img(charts.plot_correlation(df[numeric]))}"


def _column_charts_section(df, types, focus=None):
    chartable = _chart_worthy_columns(df, types, focus)
    shown = chartable[:MAX_COLUMN_CHARTS]
    if not shown:
        return ""
    images = []
    for c in shown:
        if types[c] is ColumnType.NUMERIC:
            images.append(_img(charts.plot_numeric_distribution(df[c])))
        elif types[c] is ColumnType.CATEGORICAL:
            images.append(_img(charts.plot_top_categories(df[c])))
        else:
            images.append(_img(charts.plot_counts_over_time(df[c])))
    what = f"most related to {_e(focus)} first" if focus else "in file order"
    note = (f"<p class='note'>{len(shown)} of {len(chartable)} columns with a readable chart, {what}.</p>"
            if len(chartable) > len(shown) else "")
    return f"<h2>Columns one by one</h2>{note}{''.join(images)}"


def _chart_worthy_columns(df, types, focus):
    """Columns whose single chart says something, most relevant first.

    With a focus column: the focus itself, then numeric columns by strength of
    their relation to it, then categorical and date columns. Skipped: columns
    with one value, categoricals with too many labels, dates with few distinct days.
    """
    numeric, other = [], []
    for c in df.columns:
        distinct = df[c].nunique()
        if distinct <= 1 or c == focus:
            continue
        if types[c] is ColumnType.NUMERIC:
            numeric.append(c)
        elif types[c] is ColumnType.CATEGORICAL and distinct <= MAX_CATEGORIES_FOR_CHART:
            other.append(c)
        elif types[c] is ColumnType.DATETIME and distinct >= MIN_DATES_FOR_CHART:
            other.append(c)
    if focus and focus in df.columns and numeric:
        strength = charts.spearman_with(df[[focus, *numeric]], focus).abs()
        numeric = sorted(numeric, key=lambda c: -strength.get(c, 0))
    first = [focus] if focus in df.columns and df[focus].nunique() > 1 else []
    # alternate numeric and other columns so neither kind fills all the slots
    mixed = [c for pair in zip(numeric, other) for c in pair]
    longer = numeric[len(other):] if len(numeric) > len(other) else other[len(numeric):]
    return first + mixed + longer


# ------------------------------------------------------------------ charts

def plot_locations(df, lat, lon, focus=None):
    """Static stand-in for the interactive map: a map needs internet, the report doesn't."""
    points = df[[lat, lon]].dropna().astype(float)
    fig, ax = plt.subplots(figsize=(8, 6.5))
    if focus:
        colors, legend = charts.color_bins(df.loc[points.index, focus], charts.SEQUENTIAL, charts.NO_VALUE)
        ax.scatter(points[lon], points[lat], c=colors.tolist(), s=5, linewidths=0)
        handles = [plt.Line2D([], [], marker="o", linestyle="", color=c, markersize=7,
                              label=f"{format_number(low)} – {format_number(high)}") for c, low, high in legend]
        ax.legend(handles=handles, title=focus, loc="upper left", fontsize=8, title_fontsize=8.5,
                  alignment="left")
        subtitle = f"Each dot is a row · coloured by {focus}: light = lowest 20%, dark = highest 20%"
    else:
        ax.scatter(points[lon], points[lat], s=5, linewidths=0, color=charts.SERIES, alpha=0.6)
        subtitle = "Each dot is a row"
    ax.set_aspect("equal", adjustable="datalim")
    ax.grid(True)
    ax.set_xlabel(lon)
    ax.set_ylabel(lat)
    charts._header(ax, f"{focus} by location" if focus else "Where the rows are", subtitle)
    return fig


# ----------------------------------------------------------------- helpers

def _img(fig) -> str:
    """Embed a figure as a PNG data URI, then free it."""
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=CHART_DPI, bbox_inches="tight")
    plt.close(fig)
    data = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"<img src='data:image/png;base64,{data}' alt='chart'>"


def _table(df: pd.DataFrame, index: bool = False) -> str:
    # to_html escapes cell contents and headers by default; keep it explicit.
    return df.to_html(index=index, escape=True, border=0, classes="table", na_rep="")


def _fold(content: str, rows: int) -> str:
    """Long tables start folded so the report stays readable; one click opens them."""
    if rows <= FOLD_TABLES_OVER or not content:
        return content
    return f"<details><summary>Show {rows} rows</summary>{content}</details>"


def _section(title: str, content: str) -> str:
    return f"<h2>{title}</h2>{content}"


def _e(text) -> str:
    return html.escape(str(text))


_CSS = """
body{font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:#222;background:#fafafa;margin:0}
main{max-width:960px;margin:0 auto;padding:32px 24px;background:#fff}
h1{margin:0 0 8px;font-size:1.8rem;word-break:break-all}
h2{margin-top:40px;border-bottom:2px solid #eee;padding-bottom:6px;font-size:1.3rem}
.cards{display:flex;gap:12px;flex-wrap:wrap;margin:16px 0}
.card{flex:1;min-width:140px;border:1px solid #e5e5e5;border-radius:8px;padding:12px 16px}
.card .label{font-size:.8rem;color:#666}.card .value{font-size:1.6rem;font-weight:600}
table.table{border-collapse:collapse;width:100%;font-size:.85rem;margin:8px 0}
table.table th,table.table td{border-bottom:1px solid #eee;padding:6px 8px;text-align:left}
table.table th{background:#f5f5f5}
img{max-width:100%;display:block;margin:16px auto}
details summary{cursor:pointer;color:#1f6feb;margin:8px 0}
.ok{color:#1b7f3b}.warn{color:#b26a00}.note{color:#666;font-size:.85rem}
footer{margin-top:48px;color:#888;font-size:.8rem;border-top:1px solid #eee;padding-top:12px}
"""
