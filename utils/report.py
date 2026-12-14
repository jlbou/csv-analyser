"""Build a self-contained HTML report of an analysis.

One .html file that opens offline and can be emailed: styles, chart libraries
(Vega, Vega-Lite, vega-embed) and map library (Leaflet) are embedded, never linked.
The charts are the same interactive ones as in the app (utils/vl_charts.py).
No Streamlit here.

Privacy and safety:
  - Identifier columns (emails, phones, ids) never show values in the report.
  - Every string that comes from the user's file (column names, labels) is
    escaped before it goes into the HTML, so a file cannot inject markup or
    scripts into the report.
"""
import base64
import html
import io
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import pandas as pd

from utils import chart_helpers as charts
from utils import vl_charts
from utils.analysis import get_summary
from utils.quality import format_number, quality_report
from utils.types import ColumnType

MAX_COLUMN_CHARTS = 12
MAX_CATEGORIES_FOR_CHART = 50   # a "top 15 of 14,387 titles" chart says nothing
MIN_DATES_FOR_CHART = 10        # 3 scrape dates make a meaningless time line
NEAR_DUPLICATE_RHO = 0.95       # columns this correlated say the same thing: chart only one
FOLD_TABLES_OVER = 15           # longer tables start folded (click to open)
MAX_MAP_POINTS = 20_000         # more points make the file heavy and the map slow

# Leaflet 1.9.4 (BSD-2-Clause, see vendor/leaflet/LICENSE), embedded so the
# report loads no code from outside. Only the background map tiles need internet;
# offline, the points still show on a plain background.
_VENDOR = Path(__file__).parent / "vendor" / "leaflet"
# Vega 6.4.2, Vega-Lite 6.4.1 (the version Altair targets) and vega-embed 7.5.0,
# BSD-3-Clause (see vendor/vega/LICENSE-*): they draw the same charts as the app.
_VEGA = Path(__file__).parent / "vendor" / "vega"
# Esri World Light Gray Canvas: free, no API key, works from a file opened locally
# (CARTO now refuses requests without a key). Base = streets; reference = place
# and neighbourhood names, drawn above the points so they stay readable.
_ESRI = "https://{s}.arcgisonline.com/ArcGIS/rest/services/Canvas"
TILES_URL = _ESRI + "/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}"
LABELS_URL = _ESRI + "/World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}"
TILES_MAX_ZOOM = 16  # deepest zoom Esri serves these layers at; Leaflet upscales beyond
TILES_ATTRIBUTION = ("Sources: Esri, HERE, Garmin, &copy; "
                     "<a href='https://www.openstreetmap.org/copyright'>OpenStreetMap</a> contributors, "
                     "and the GIS user community")


@dataclass
class ReportOptions:
    """What the user was looking at in the app, so the report matches it."""
    file_name: str = "data.csv"
    focus: str | None = None              # numeric column to explain
    group: str | None = None              # categorical/date column for the relationship chart
    agg: str = "mean"
    coordinates: tuple[str, str] | None = None
    palette: str | None = None            # chart colours (utils.chart_helpers.PALETTES); None = blue


def build_report(df: pd.DataFrame, types: dict[str, ColumnType], options: ReportOptions) -> str:
    """Return the full HTML document as a string, with charts in the chosen palette."""
    with charts.using_palette(options.palette):
        return _build_report(df, types, options)


def _build_report(df: pd.DataFrame, types: dict[str, ColumnType], options: ReportOptions) -> str:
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
</main>{_chart_scripts() if "class='vl'" in body else ""}</body></html>"""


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
        parts.append(_vl(vl_charts.target_correlation(df, focus)))
    group = options.group
    if group in df.columns:
        if types[group] is ColumnType.DATETIME:
            parts.append(_vl(vl_charts.numeric_over_time(df, focus, group, options.agg)))
        elif types[group] is ColumnType.CATEGORICAL:
            parts.append(_vl(vl_charts.numeric_by_category(df, focus, group, options.agg)))
    return "".join(parts)


def _locations_section(df, options):
    if not options.coordinates:
        return ""
    lat, lon = options.coordinates
    return f"<h2>Locations</h2>{interactive_map(df, lat, lon, options.focus)}"


def map_data(df, lat, lon, focus=None) -> dict:
    """The points of a map and their colours: shared by this report and the web analyzer.

    points: [lat, lon, palette index, focus value or None], lowest values first so the
    highest stay visible where points overlap; legend: (colour, low, high) per bin.
    """
    points = df[[lat, lon]].dropna().astype(float)
    total = len(points)
    if total > MAX_MAP_POINTS:
        points = points.sample(MAX_MAP_POINTS, random_state=0)

    if focus:
        values = df.loc[points.index, focus]
        colors, legend = charts.color_bins(values, list(charts.palette().sequential), charts.NO_VALUE)
        values = values.astype(float).round(2).tolist()
    else:
        colors, legend, values = pd.Series(charts.palette().series, index=points.index), [], [None] * len(points)

    palette = sorted(set(colors))
    data = [[round(la, 5), round(lo, 5), palette.index(c), None if pd.isna(v) else v]
            for la, lo, c, v in zip(points[lat], points[lon], colors, values)]
    # draw points without a value first and the highest values last, so grey dots
    # never hide coloured ones and the top 20% stays visible where points overlap
    data.sort(key=lambda p: -1 if p[3] is None else p[3])
    missing = int(pd.isna(pd.Series(values)).sum()) if focus else 0
    return {"points": data, "palette": palette, "legend": legend, "missing": missing,
            "shown": len(points), "total": total}


def interactive_map(df, lat, lon, focus=None) -> str:
    """A zoomable map of the points (Leaflet), coloured like the app's map, with a legend."""
    found = map_data(df, lat, lon, focus)
    note = ""
    if found["shown"] < found["total"]:
        note = f"<p class='note'>Showing a random sample of {found['shown']:,} of {found['total']:,} points.</p>"
    # Leaflet renders tooltips as HTML: the column name must be escaped here too.
    payload = _json_for_script({"points": found["points"], "palette": found["palette"], "label": _e(focus or ""),
                                "tiles": TILES_URL, "labels": LABELS_URL, "nativeZoom": TILES_MAX_ZOOM,
                                "attribution": TILES_ATTRIBUTION})
    legend_html = _map_legend(focus, found["legend"], found["missing"])
    return f"""{note}<style>{(_VENDOR / "leaflet.css").read_text()}</style>
<div id="report-map" style="height:520px;border-radius:8px;background:#f2f2f2"></div>{legend_html}
<script>{(_VENDOR / "leaflet.js").read_text()}</script>
<script>(function () {{
  var cfg = {payload};
  var map = L.map("report-map", {{preferCanvas: true, scrollWheelZoom: false, maxZoom: 18}});
  var tiles = {{maxNativeZoom: cfg.nativeZoom, maxZoom: 18, subdomains: ["server", "services"]}};
  L.tileLayer(cfg.tiles, Object.assign({{attribution: cfg.attribution}}, tiles)).addTo(map);
  map.createPane("labels");
  map.getPane("labels").style.zIndex = 450;            // above the points (overlay pane is 400)
  map.getPane("labels").style.pointerEvents = "none";  // hovering still reaches the points
  L.tileLayer(cfg.labels, Object.assign({{pane: "labels"}}, tiles)).addTo(map);
  var renderer = L.canvas({{padding: 0.5}}), bounds = [];
  cfg.points.forEach(function (p) {{
    var m = L.circleMarker([p[0], p[1]], {{renderer: renderer, radius: 3, stroke: false,
                                           fillColor: cfg.palette[p[2]], fillOpacity: 0.85}});
    if (cfg.label && p[3] !== null) {{ m.bindTooltip(cfg.label + ": " + p[3].toLocaleString()); }}
    m.addTo(map); bounds.push([p[0], p[1]]);
  }});
  if (bounds.length) {{ map.fitBounds(bounds, {{padding: [12, 12]}}); }}
}})();</script>"""


def _map_legend(focus, legend, missing):
    if not legend:
        return ""
    def item(color, label):
        return (f"<span class='key'><span class='dot' style='background:{color}'></span>{_e(label)}</span>")
    items = [item(c, f"{format_number(lo)} – {format_number(hi)}") for c, lo, hi in legend]
    if missing:
        items.append(item(charts.NO_VALUE, f"no value ({missing:,})"))
    return (f"<p class='legend'><b>{_e(focus)}</b> · light: lowest 20%, dark: highest 20%"
            f"<br>{''.join(items)}</p>")


def _json_for_script(obj) -> str:
    """JSON safe to put inside <script>: no '</script>' can close the tag early."""
    return json.dumps(obj).replace("</", "<\\/").replace("<!--", "<\\!--")


def _correlation_section(df, types, options):
    numeric = [c for c in df.columns if types[c] is ColumnType.NUMERIC and df[c].notna().any()
               and c not in (options.coordinates or ())]
    if len(numeric) < 2:
        return ""
    if len(numeric) > charts.MAX_HEATMAP_COLUMNS and options.focus in numeric:
        ranked = charts.spearman_with(df[numeric], options.focus).abs().sort_values(ascending=False)
        numeric = [options.focus, *ranked.index[: charts.MAX_HEATMAP_COLUMNS - 1]]
    return f"<h2>Correlation</h2>{_vl(vl_charts.correlation(df[numeric]))}"


def _column_charts_section(df, types, focus=None):
    chartable = _chart_worthy_columns(df, types, focus)
    shown = chartable[:MAX_COLUMN_CHARTS]
    if not shown:
        return ""
    images = []
    for c in shown:
        if types[c] is ColumnType.NUMERIC:
            images.append(_vl(vl_charts.numeric_distribution(df[c])))
        elif types[c] is ColumnType.CATEGORICAL:
            images.append(_vl(vl_charts.top_categories(df[c])))
        else:
            images.append(_vl(vl_charts.counts_over_time(df[c])))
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
    numeric = _drop_near_duplicates(df, numeric, already=first)
    # alternate numeric and other columns so neither kind fills all the slots
    mixed = [c for pair in zip(numeric, other) for c in pair]
    longer = numeric[len(other):] if len(numeric) > len(other) else other[len(numeric):]
    return first + mixed + longer


# ------------------------------------------------------------------ charts

def _drop_near_duplicates(df, columns, already=()):
    """Keep a column only if it isn't a near copy (|Spearman| > NEAR_DUPLICATE_RHO) of one kept before.

    Real exports repeat themselves (price and price_quote_price_per_night,
    minimum_nights and minimum_minimum_nights): one chart per idea is enough.
    """
    if not columns:
        return []
    ranks = df[[*already, *columns]].astype(float).rank()
    corr = ranks.corr().abs()
    kept = []
    for c in columns:
        if all(not (corr.at[c, k] > NEAR_DUPLICATE_RHO) for k in [*already, *kept]):
            kept.append(c)
    return kept


# ----------------------------------------------------------------- helpers

def _chart_scripts() -> str:
    """The Vega libraries (embedded once) and the code that draws every chart placeholder."""
    libraries = "".join(f"<script>{(_VEGA / name).read_text()}</script>"
                        for name in ("vega.min.js", "vega-lite.min.js", "vega-embed.min.js"))
    draw = """<script>
document.querySelectorAll("div.vl").forEach(function (el) {
  var spec = JSON.parse(el.getAttribute("data-spec"));
  vegaEmbed(el, spec, {actions: false, renderer: "svg"}).catch(function (err) {
    el.textContent = "This chart could not be drawn: " + err.message;
  });
});
</script>"""
    return libraries + draw


def _vl(chart) -> str:
    """A placeholder for one interactive chart; the spec is drawn by vega-embed at the end."""
    spec = chart.to_dict()
    spec.pop("usermeta", None)  # app-only sizing hint
    return (f"<div class='vl' data-spec='{_e(json.dumps(spec))}'></div>")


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


# Only in reports opened from a share link (see add_share_header).
_SHARE_HEAD = '<meta name="robots" content="noindex"><meta name="referrer" content="no-referrer">'


def add_share_header(report_html: str, expires_at: datetime, app_url: str) -> str:
    """The report as served from a share link: a banner on top (who made it, when the link
    expires, a way to the app) and tags that keep it out of search engines and keep the
    link's address from being sent to the map tile server."""
    date = f"{expires_at.day} {expires_at:%B %Y}"
    app = _e(app_url)
    banner = (f"<div class='shared'><span>Shared with <a href='{app}'>CSV Analyzer</a> · "
              f"this link expires on {date} · content provided by the person who shared it</span>"
              f"<a class='cta' href='{app}'>Analyze your own CSV</a></div>")
    report_html = report_html.replace("<head>", "<head>" + _SHARE_HEAD, 1)
    return report_html.replace("<body>", "<body>" + banner, 1)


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
.vl{width:100%;margin:24px 0}
details summary{cursor:pointer;color:#1f6feb;margin:8px 0}
.legend{font-size:.85rem;color:#666;margin:8px 0}.legend b{color:#191919}
.key{display:inline-flex;align-items:center;margin-right:16px}
.dot{width:10px;height:10px;border-radius:50%;display:inline-block;margin-right:6px}
.ok{color:#1b7f3b}.warn{color:#b26a00}.note{color:#666;font-size:.85rem}
footer{margin-top:48px;color:#888;font-size:.8rem;border-top:1px solid #eee;padding-top:12px}
.shared{display:flex;gap:16px;align-items:center;justify-content:space-between;flex-wrap:wrap;
  max-width:960px;margin:0 auto;padding:12px 24px;background:#f2f6fc;color:#444;font-size:.85rem;box-sizing:border-box}
.shared a{color:#1b64be}.shared .cta{background:#257de0;color:#fff;text-decoration:none;padding:6px 12px;border-radius:6px;white-space:nowrap}
"""
