"""Palette, number formatting and small calculations shared by the charts.

Used by utils/vl_charts.py (the interactive Vega-Lite charts shown in the app
and embedded in the HTML report) and by the map in the app and the report.
Colours are validated with the dataviz skill's scripts/validate_palette.js:
the sequential ramp is one hue, light to dark, and its lightest step still
clears 2:1 against the white surface.
"""
import pandas as pd

TOP_N = 15                 # more bars than this are unreadable
MAX_HEATMAP_COLUMNS = 15
TAIL_FACTOR = 2.0          # max above this × p99: draw the histogram up to p99 only

# "mean" first: it is the default, and unlike "sum" it makes sense for any measure
# (summing temperatures or ages means nothing).
AGGREGATIONS = {"mean": "mean", "sum": "sum", "median": "median", "count": "count"}

# ------------------------------------------------------------------ palette

SURFACE = "#ffffff"
INK = "#191919"            # titles, values
INK_SECONDARY = "#666666"  # subtitles, axis ticks and labels
GRID = "#e7e7e7"           # hairline gridlines
BASELINE = "#c2c2c2"       # axis line, zero line
SERIES = "#257de0"         # the one series colour (categorical slot 1)
POSITIVE = "#ec4647"       # diverging poles: warm = goes up together...
NEGATIVE = "#257de0"       # ...cool = opposite
NEUTRAL = "#efefef"        # diverging midpoint: reads as "nothing"
# Sequential / ordinal ramp, low -> high (blue 250..650). Validated with --ordinal.
SEQUENTIAL = ["#84b9f3", "#519ced", "#257de0", "#1b64be", "#0f4a96"]
NO_VALUE = "#bdbdbd"

_FREQ_NAMES = {"D": "day", "M": "month", "Y": "year"}


# ---------------------------------------------------------------- helpers

def compact(value: float, decimals: int | None = None) -> str:
    """Readable number for labels and ticks: 950 · 12.4K · 3.1M · 4.73.

    Pass `decimals` to print every label of one chart with the same precision.
    """
    value = float(value)
    magnitude = abs(value)
    if magnitude >= 1_000_000:
        return f"{value / 1_000_000:.1f}M".replace(".0M", "M")
    if magnitude >= 10_000:
        return f"{value / 1_000:.1f}K".replace(".0K", "K")
    if decimals is not None:
        return f"{value:,.{decimals}f}"
    if magnitude >= 100 or value == int(value):
        return f"{value:,.0f}"
    return f"{value:.2f}".rstrip("0").rstrip(".")


def spearman_with(numeric: pd.DataFrame, target: str) -> pd.Series:
    """Spearman correlation of every column with `target`, without scipy.

    Spearman is Pearson computed on ranks, so rank first and correlate after.
    """
    ranks = numeric.astype(float).rank()
    return ranks.drop(columns=[target]).corrwith(ranks[target]).dropna()


def color_bins(values: pd.Series, colors: list[str], missing_color: str):
    """Split values into len(colors) equal-sized groups (quantiles), low to high.

    Returns the colour of every row (missing_color where the value is missing)
    and the legend: one (colour, lowest value, highest value) per group.
    Ranking first keeps the groups equal-sized even with many repeated values
    (prices like 100 or 150); neighbouring groups may then share an edge value.
    """
    valid = values.dropna().astype(float)
    row_colors = pd.Series(missing_color, index=values.index, dtype="object")
    if valid.empty:
        return row_colors, []
    groups = pd.qcut(valid.rank(method="first"), q=min(len(colors), len(valid)), labels=False)
    row_colors[valid.index] = groups.map(dict(enumerate(colors)))
    legend = [(colors[g], float(valid[groups == g].min()), float(valid[groups == g].max()))
              for g in sorted(groups.unique())]
    return row_colors, legend


def choose_frequency(dates: pd.Series) -> str:
    """Pick a period that gives a readable number of points."""
    dates = dates.dropna()
    if dates.empty:
        return "M"
    span_days = (dates.max() - dates.min()).days
    if span_days <= 90:
        return "D"
    if span_days <= 5 * 365:
        return "M"
    return "Y"
