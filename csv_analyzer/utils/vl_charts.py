"""Interactive charts (Vega-Lite, written with Altair), chosen by column type.

Used both by the analyzer (web/) and by the HTML report (embedded with vega-embed),
so every chart exists once. Tooltips everywhere, zoom on time lines.

Two rules keep them fast with big files:
  - Data is aggregated in pandas first (bins, counts, quartiles, group values):
    a chart receives at most a few hundred rows, never the whole file.
  - Every function returns an alt.Chart and draws nothing itself: the
    Vega-Lite JSON (chart.to_dict()) is what the pages embed.
"""
import altair as alt
import numpy as np
import pandas as pd

from csv_analyzer.i18n import compact, date, decimal, integer, percent, text
from csv_analyzer.utils.chart_helpers import (AGGREGATIONS, palette, BASELINE, GRID, INK, INK_SECONDARY, NEUTRAL,
                          TAIL_FACTOR, TOP_N, MAX_HEATMAP_COLUMNS, choose_frequency, freq_name,
                          spearman_with)

WIDTH = "container"         # single charts stretch to the page...
STACKED_WIDTH = 680         # ...stacked ones (histogram over boxplot) can't, so they get a fixed width
HEIGHT = 300
MAX_OUTLIER_POINTS = 300   # boxplot dots: enough to see them, few enough to stay light
MAX_LABEL_CHARS = 40
FONT = "Segoe UI, Helvetica Neue, Arial, sans-serif"
_TIME_FORMATS = {"D": "%d %b %Y", "M": "%b %Y", "Y": "%Y"}


@alt.theme.register("csv_analyzer", enable=True)
def theme():
    """The same quiet style as the static charts: grey inks, hairline grid, one series colour."""
    return alt.theme.ThemeConfig({
        "config": {
            "font": FONT,
            "background": "white",
            "view": {"stroke": None},
            "title": {"anchor": "start", "fontSize": 15, "fontWeight": 600, "color": INK,
                      "subtitleFontSize": 12, "subtitleColor": INK_SECONDARY, "subtitlePadding": 4,
                      "offset": 14},
            "axis": {"labelColor": INK_SECONDARY, "titleColor": INK_SECONDARY, "labelFontSize": 11,
                     "titleFontSize": 11, "titleFontWeight": "normal", "domainColor": BASELINE,
                     "tickColor": BASELINE, "tickSize": 0, "gridColor": GRID, "labelPadding": 6},
            "axisX": {"grid": False},
            "legend": {"labelColor": INK_SECONDARY, "titleColor": INK_SECONDARY},
            "bar": {"color": palette().series},
            "line": {"color": palette().series, "strokeWidth": 2},
            "point": {"color": palette().series},
            "range": {"category": [palette().series]},
        }
    })


# ----------------------------------------------------------- single column

def numeric_distribution(series: pd.Series) -> alt.Chart:
    """Histogram plus boxplot, with the median marked and a long tail cut at p99 (and said so)."""
    values = series.dropna().astype(float)
    name = str(series.name)
    median = float(values.median())
    p99 = float(values.quantile(0.99))
    long_tail = p99 > 0 and values.max() > TAIL_FACTOR * p99
    shown = values[values <= p99] if long_tail else values

    bins = _histogram(shown)
    x_scale = alt.Scale(domain=[float(bins["start"].min()), float(bins["end"].max())], nice=False)
    hist = alt.Chart(bins).mark_bar(stroke="white", strokeWidth=0.5).encode(
        # the boxplot below carries the x axis; repeating its labels here is noise
        x=alt.X("start:Q", title=None, scale=x_scale, axis=alt.Axis(labels=False, domain=False)),
        x2="end:Q",
        y=alt.Y("rows:Q", title=text("chart.rows"), axis=alt.Axis(format=_axis_format(bins["rows"].max()), grid=True)),
        # with x2 set, Vega-Lite would draw a horizontal bar; y2 = 0 makes it a column from the axis up
        y2=alt.datum(0),
        tooltip=[alt.Tooltip("range:N", title=name), alt.Tooltip("rows:Q", title=text("chart.rows"), format=",")],
    ).properties(width=STACKED_WIDTH, height=HEIGHT - 70)
    median_rule = alt.Chart(pd.DataFrame({"x": [median], "label": [text("chart.median_label", value=compact(median))]})).mark_rule(
        color=INK_SECONDARY, strokeDash=[6, 4], strokeWidth=1.5).encode(x="x:Q")
    # label on the right of the line, or on its left when the median sits near the right edge
    near_right = median > bins["start"].min() + 0.8 * (bins["end"].max() - bins["start"].min())
    median_label = median_rule.mark_text(align="right" if near_right else "left", dx=-5 if near_right else 5,
                                         dy=-4, baseline="top", color=INK_SECONDARY,
                                         fontSize=11).encode(text="label:N", y=alt.value(0))

    box = _boxplot(shown, name, x_scale)
    reading = text("chart.distribution.reading", count=integer(len(values)), median=compact(median))
    if long_tail:
        hidden = int((values > p99).sum())
        reading += text("chart.distribution.tail", count=integer(hidden), p99=compact(p99), max=compact(values.max()))

    return alt.vconcat(hist + median_rule + median_label, box, spacing=4).resolve_scale(x="shared").properties(
        title=alt.Title(text("chart.distribution.title", name=name), subtitle=reading))


def top_categories(series: pd.Series, top_n: int = TOP_N) -> alt.Chart:
    """Most frequent values, with their share of rows."""
    counts = series.value_counts()
    total = int(counts.sum())
    data = counts.head(top_n).rename_axis("value").reset_index(name="rows")
    data["share"] = data["rows"] / total
    data["text"] = [f"{compact(r)}  ({percent_label(s)})" for r, s in zip(data["rows"], data["share"])]
    return _hbar(data, "value", "rows", name=str(series.name), value_title=text("chart.rows"),
                 extra_tooltip=[alt.Tooltip("share:Q", title=text("chart.share"), format=".1%")]).properties(
        title=alt.Title(_top_title(text("chart.top.title", name=series.name), len(counts), top_n),
                        subtitle=text("chart.top.subtitle", total=integer(total))))


def counts_over_time(series: pd.Series) -> alt.Chart:
    """Rows per day, month or year (chosen from the date range)."""
    dates = series.dropna()
    freq = choose_frequency(dates)
    counts = dates.dt.to_period(freq).value_counts().sort_index()
    data = pd.DataFrame({"when": counts.index.to_timestamp(), "value": counts.values.astype(float)})
    return _line(data, freq, value_title=text("chart.rows"), from_zero=True).properties(
        title=alt.Title(text("chart.over_time.title", period=freq_name(freq), name=series.name),
                        subtitle=text("chart.over_time.subtitle", count=integer(len(dates)),
                                      first=date(dates.min()), last=date(dates.max()))))


# ------------------------------------------------------------ two columns

def numeric_by_category(df: pd.DataFrame, value: str, category: str, agg: str = "mean",
                        top_n: int = TOP_N) -> alt.Chart:
    """A numeric column aggregated per category, largest first."""
    grouped = df.groupby(category, observed=True)[value].agg(AGGREGATIONS[agg]).sort_values(ascending=False)
    counts = df.groupby(category, observed=True)[value].count()
    data = grouped.head(top_n).rename_axis("group").reset_index(name="value")
    data["value"] = data["value"].astype(float)
    data["rows"] = data["group"].map(counts).astype(int)
    decimals = _decimals(data["value"])
    data["text"] = [compact(v, decimals) for v in data["value"]]
    name = text(f"aggname.{agg}")
    return _hbar(data, "group", "value", name=category, value_title=text("chart.agg_of", agg=name, value=value),
                 extra_tooltip=[alt.Tooltip("rows:Q", title=text("chart.rows"), format=",")]).properties(
        title=alt.Title(_top_title(text("chart.by_category.title", Agg=name.capitalize(), value=value,
                                        category=category), len(grouped), top_n),
                        subtitle=text("chart.by_category.subtitle", agg=name, value=value, category=category)))


def numeric_over_time(df: pd.DataFrame, value: str, date_column: str, agg: str = "mean") -> alt.Chart:
    """A numeric column aggregated per period of a date column."""
    data = df[[date_column, value]].dropna(subset=[date_column])
    freq = choose_frequency(data[date_column])
    grouped = data.groupby(data[date_column].dt.to_period(freq))[value].agg(AGGREGATIONS[agg]).sort_index()
    # A period whose values are all missing has no mean: leave a gap, don't draw a point at NaN.
    grouped = grouped.dropna()
    line_data = pd.DataFrame({"when": grouped.index.to_timestamp(), "value": grouped.values.astype(float)})
    name = text(f"aggname.{agg}")
    return _line(line_data, freq, value_title=text("chart.agg_of", agg=name, value=value),
                 from_zero=agg in ("sum", "count")).properties(
        title=alt.Title(text("chart.value_over_time.title", Agg=name.capitalize(), value=value, period=freq_name(freq)),
                        subtitle=text("chart.value_over_time.subtitle", date=date_column)))


def correlation(df: pd.DataFrame, matrix: pd.DataFrame | None = None) -> alt.Chart:
    """Spearman correlation between numeric columns, as a heatmap.

    matrix: the Spearman matrix of these columns (or more), when the caller already has it.
    """
    numeric = df.select_dtypes(include="number").iloc[:, :MAX_HEATMAP_COLUMNS]
    if matrix is not None and set(numeric.columns) <= set(matrix.columns):
        corr = matrix.loc[numeric.columns, numeric.columns]
    else:
        corr = numeric.astype(float).corr(method="spearman")
    names = [str(c) for c in corr.columns]
    # Built from positions, not with melt/reset_index: a user column called "a" or "r"
    # must not collide with these helper names.
    long = pd.DataFrame([(names[i], names[j], float(corr.iat[i, j]))
                         for i in range(len(names)) for j in range(len(names))], columns=["a", "b", "r"]).dropna()
    long["text"] = long["r"].map(lambda r: decimal(0, 2) if abs(r) < 0.005 else decimal(r, 2))  # no "-0.00"

    size = max(260, min(560, 36 * len(names)))
    base = alt.Chart(long).encode(
        x=alt.X("b:N", title=None, sort=names, axis=alt.Axis(labelAngle=-40, labelLimit=140)),
        y=alt.Y("a:N", title=None, sort=names, axis=alt.Axis(labelLimit=160)),
    )
    cells = base.mark_rect(stroke="white", strokeWidth=2).encode(
        color=alt.Color("r:Q", title=text("chart.correlation.legend"),
                        scale=alt.Scale(domain=[-1, 0, 1], range=[palette().negative, NEUTRAL, palette().positive]),
                        legend=alt.Legend(values=[-1, -0.5, 0, 0.5, 1], format=".1~f", gradientLength=size * 0.6)),
        tooltip=[alt.Tooltip("a:N", title=text("chart.correlation.column")),
                 alt.Tooltip("b:N", title=text("chart.correlation.with")),
                 alt.Tooltip("r:Q", title="Spearman", format=".2f")],
    )
    layers = cells
    if len(names) <= 10:
        # white text on strong colours, dark text on pale ones
        ink = alt.condition("abs(datum.r) > 0.6", alt.value("white"), alt.value(INK))
        layers = cells + base.mark_text(fontSize=11).encode(text="text:N", color=ink)
    # The frame must hold the grid plus the column names and the legend: a page that
    # sizes the chart to `size` alone squashes everything (seen in Streamlit).
    label_room = min(170, 8 * max(len(n) for n in names))
    frame = {"pixel_width": size + label_room + 130, "pixel_height": size + label_room + 80}
    return layers.properties(width=size, height=size, usermeta=frame, title=alt.Title(
        text("chart.correlation.title"), subtitle=text("chart.correlation.subtitle")))


def target_correlation(df: pd.DataFrame, target: str, top_n: int = TOP_N,
                       correlations: pd.Series | None = None) -> alt.Chart:
    """Which numeric columns move together with the target, strongest first.

    correlations: spearman_with(numeric columns, target), when the caller already has it.
    """
    corr = correlations if correlations is not None else spearman_with(df.select_dtypes(include="number"), target)
    corr = corr.reindex(corr.abs().sort_values(ascending=False).index)
    data = corr.head(top_n).rename_axis("column").reset_index(name="r")
    data["column"] = data["column"].astype(str)
    data["text"] = data["r"].map(lambda r: decimal(0, 2) if abs(r) < 0.005 else ("+" if r > 0 else "") + decimal(r, 2))  # no "-0.00"
    data["label"] = data["column"].map(_short)
    order = data["label"].tolist()

    y = alt.Y("label:N", sort=order, title=None, axis=alt.Axis(labelLimit=260, labelColor=INK, domain=False))
    bars = alt.Chart(data).mark_bar(cornerRadiusEnd=4, height={"band": 0.62}).encode(
        x=alt.X("r:Q", scale=alt.Scale(domain=[-1.15, 1.15]), axis=None),
        y=y,
        color=alt.condition(alt.datum.r > 0, alt.value(palette().positive), alt.value(palette().negative)),
        tooltip=[alt.Tooltip("column:N", title=text("chart.correlation.column")),
                 alt.Tooltip("r:Q", title="Spearman", format="+.2f")],
    )
    # positive values: label right of the bar tip; negative: left of it
    label = alt.Chart(data).encode(x="r:Q", y=y, text="text:N")
    tips = (label.mark_text(fontSize=11, color=INK_SECONDARY, align="left", dx=6).transform_filter(alt.datum.r > 0)
            + label.mark_text(fontSize=11, color=INK_SECONDARY, align="right", dx=-6).transform_filter(alt.datum.r <= 0))
    zero = alt.Chart(pd.DataFrame({"x": [0]})).mark_rule(color=BASELINE).encode(x="x:Q")
    return (bars + tips + zero).properties(
        width=WIDTH, height=_bar_height(len(data)), title=alt.Title(
            _top_title(text("chart.moves.title", target=target), len(corr), top_n),
            subtitle=text("chart.moves.subtitle", target=target)))


# ---------------------------------------------------------------- helpers

def _hbar(data: pd.DataFrame, label: str, value: str, name: str, value_title: str,
          extra_tooltip=()) -> alt.Chart:
    """Horizontal bars, largest on top, value printed at each tip (so no value axis)."""
    data = data.copy()
    data["full"] = data[label].astype(str)
    data["short"] = _unique_short(data["full"])
    order = data["short"].tolist()
    y = alt.Y("short:N", sort=order, title=None, axis=alt.Axis(labelLimit=260, labelColor=INK, domain=False))
    tooltip = [alt.Tooltip("full:N", title=name), alt.Tooltip(f"{value}:Q", title=value_title, format=",.4~g"),
               *extra_tooltip]
    # 18% of headroom after the longest bar, so its label at the tip is never cut off
    top = float(data[value].max()) if len(data) else 1.0
    bars = alt.Chart(data).mark_bar(cornerRadiusEnd=4, height={"band": 0.62}).encode(
        x=alt.X(f"{value}:Q", axis=None, scale=alt.Scale(domain=[0, (top or 1.0) * 1.18], nice=False)),
        y=y, tooltip=tooltip)
    tips = bars.mark_text(align="left", dx=6, color=INK_SECONDARY, fontSize=11).encode(text="text:N")
    return (bars + tips).properties(width=WIDTH, height=_bar_height(len(data)))


def _line(data: pd.DataFrame, freq: str, value_title: str, from_zero: bool) -> alt.Chart:
    """2px line with ringed points, a light wash underneath and the last value labelled."""
    fmt = _TIME_FORMATS[freq]
    y_scale = alt.Scale(zero=from_zero)
    axis = alt.Axis(format=fmt, grid=False) if freq == "Y" else alt.Axis(grid=False)  # years: no "Jan" on ticks
    x = alt.X("when:T", title=None, axis=axis)
    y = alt.Y("value:Q", title=value_title, scale=y_scale,
              axis=alt.Axis(format=_axis_format(data["value"].abs().max()), grid=True))
    tooltip = [alt.Tooltip("when:T", title=freq_name(freq).capitalize(), format=fmt),
               alt.Tooltip("value:Q", title=value_title, format=",.4~g")]
    area = alt.Chart(data).mark_area(opacity=0.08, color=palette().series).encode(x=x, y=y)
    line = alt.Chart(data).mark_line(
        point=alt.OverlayMarkDef(filled=True, size=45, stroke="white", strokeWidth=1.5) if len(data) <= 40 else False,
        strokeCap="round", strokeJoin="round").encode(x=x, y=y, tooltip=tooltip)
    # a wide invisible layer so hovering anywhere near a point shows its tooltip
    hover = alt.Chart(data).mark_point(size=400, opacity=0).encode(x=x, y=y, tooltip=tooltip)
    last = data.tail(1).assign(text=lambda d: d["value"].map(compact))
    label = alt.Chart(last).mark_text(align="left", dx=8, color=INK, fontSize=11).encode(x=x, y=y, text="text:N")
    return (area + line + hover + label).properties(width=WIDTH, height=HEIGHT).interactive(bind_y=False)


def _histogram(values: pd.Series) -> pd.DataFrame:
    """Pre-computed bins: whole numbers get one bar per value, the rest numpy's 'auto' bins."""
    if bool((values == values.round()).all()) and values.max() - values.min() <= 60:
        edges = np.arange(values.min() - 0.5, values.max() + 1.5)
    else:
        edges = np.histogram_bin_edges(values, bins="auto")
        if len(edges) > 81:  # 'auto' can return thousands of bins on huge ranges
            edges = np.histogram_bin_edges(values, bins=80)
    counts, edges = np.histogram(values, bins=edges)
    data = pd.DataFrame({"start": edges[:-1], "end": edges[1:], "rows": counts})
    whole = bool((values == values.round()).all())
    data["range"] = [compact(s + 0.5) if whole and e - s == 1 else f"{compact(s)} – {compact(e)}"
                     for s, e in zip(data["start"], data["end"])]
    return data


def _boxplot(values: pd.Series, name: str, x_scale: alt.Scale) -> alt.Chart:
    """Box from quartiles computed in pandas; only unusual values are sent as dots."""
    q1, median, q3 = (float(v) for v in values.quantile([0.25, 0.5, 0.75]))
    iqr = q3 - q1
    low = float(values[values >= q1 - 1.5 * iqr].min())
    high = float(values[values <= q3 + 1.5 * iqr].max())
    stats = pd.DataFrame({"q1": [q1], "median": [median], "q3": [q3], "low": [low], "high": [high]})
    outliers = values[(values < low) | (values > high)]
    if len(outliers) > MAX_OUTLIER_POINTS:
        outliers = outliers.sample(MAX_OUTLIER_POINTS, random_state=0)

    tooltip = [alt.Tooltip("low:Q", title=text("chart.box.low"), format=",.4~g"),
               alt.Tooltip("q1:Q", title="25%", format=",.4~g"),
               alt.Tooltip("median:Q", title=text("chart.box.median"), format=",.4~g"),
               alt.Tooltip("q3:Q", title="75%", format=",.4~g"),
               alt.Tooltip("high:Q", title=text("chart.box.high"), format=",.4~g")]
    x_axis = alt.Axis(format=_axis_format(values.abs().max()), title=name)
    whisker = alt.Chart(stats).mark_rule(color=BASELINE).encode(
        x=alt.X("low:Q", scale=x_scale, axis=x_axis), x2="high:Q", tooltip=tooltip)
    box = alt.Chart(stats).mark_bar(size=18, color=palette().tint, stroke=palette().series, strokeWidth=1).encode(
        x=alt.X("q1:Q", scale=x_scale, axis=x_axis), x2="q3:Q", tooltip=tooltip)
    mid = alt.Chart(stats).mark_tick(color=palette().series, size=18, thickness=2).encode(
        x=alt.X("median:Q", scale=x_scale, axis=x_axis), tooltip=tooltip)
    dots = alt.Chart(pd.DataFrame({"v": outliers.values})).mark_circle(size=14, opacity=0.35, color=palette().series).encode(
        x=alt.X("v:Q", scale=x_scale, axis=x_axis), tooltip=[alt.Tooltip("v:Q", title=name, format=",.4~g")])
    return (whisker + box + mid + dots).properties(width=STACKED_WIDTH, height=40)


def _axis_format(largest: float) -> str:
    """Short SI labels (12k, 3M) only for big numbers; 100, 250 or 4.5 stay as they are."""
    return "~s" if abs(float(largest or 0)) >= 10_000 else ",~r"


def _bar_height(bars: int) -> int:
    return int(min(HEIGHT + 60, 40 + 26 * bars))


def _decimals(values) -> int:
    largest = max((abs(float(v)) for v in values), default=0)
    if all(float(v) == int(float(v)) for v in values) or largest >= 100:
        return 0
    return 1 if largest >= 10 else 2


def _short(text: str) -> str:
    return text if len(text) <= MAX_LABEL_CHARS else text[: MAX_LABEL_CHARS - 2] + "…"


def _unique_short(labels: pd.Series) -> list[str]:
    """Shortened labels that stay distinct, so two long names never share one bar."""
    seen, result = {}, []
    for full in labels:
        short = _short(full)
        if short in seen and seen[short] != full:
            n = 2
            while f"{short} ({n})" in seen:
                n += 1
            short = f"{short} ({n})"
        seen[short] = full
        result.append(short)
    return result


def percent_label(share: float) -> str:
    """12% for a bar label (no decimals: the tooltip has them)."""
    return percent(share, 0)


def _top_title(title: str, total: int, top_n: int) -> str:
    return text("chart.top_of", title=title, top=top_n, total=integer(total)) if total > top_n else title
