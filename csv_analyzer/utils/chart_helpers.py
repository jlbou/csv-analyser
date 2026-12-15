"""Palette, number formatting and small calculations shared by the charts.

Used by utils/vl_charts.py (the interactive Vega-Lite charts shown in the app
and embedded in the HTML report) and by the map in the app and the report.
Colours are validated with the dataviz skill's scripts/validate_palette.js:
the sequential ramp is one hue, light to dark, and its lightest step still
clears 2:1 against the white surface.
"""
import contextlib
from contextvars import ContextVar
from dataclasses import dataclass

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


# ------------------------------------------------------------ chart palettes
# The visitor picks the colours of the charts, the map and the report. Each palette has two
# hues: its own (bars, lines, and a 5-step ramp light -> dark for the map and bins) and a
# contrasting one, which with the first makes the diverging pair of the correlation charts
# (positive / negative around a grey midpoint). Ramps share the blue one's OKLCH lightness
# and chroma; every ramp (--ordinal) and every diverging pair was checked with the dataviz
# skill's validate_palette.js: monotone light -> dark, visible steps, the light end clears
# 2:1 on white, and the two poles stay apart under colour-vision deficiency (CVD dE >= 8).
# Magnitude stays one hue on purpose: a ramp that changes hue reads as categories.

@dataclass(frozen=True)
class Palette:
    key: str
    name: str            # for screen readers; the picker shows colours only
    series: str
    sequential: tuple[str, ...]
    tint: str            # light fill behind the series colour (the box of a box plot)
    negative: str        # diverging pole: one rises as the other falls
    positive: str        # diverging pole: rise together
    positive_light: str  # the picker's swatch: tones of the second hue
    positive_dark: str


PALETTES = {p.key: p for p in (
    Palette("blue", "Blue and red", series="#257de0", sequential=("#84b9f3", "#519ced", "#257de0", "#1b64be", "#0f4a96"), tint="#d4e5fa",
            negative="#257de0", positive="#ec4647", positive_light="#e7958e", positive_dark="#932b2a"),
    Palette("teal", "Teal and orange", series="#009090", sequential=("#53c2c2", "#04aeaf", "#009090", "#077575", "#065959"), tint="#caebea",
            negative="#009090", positive="#d76503", positive_light="#e19b74", positive_dark="#873d02"),
    Palette("violet", "Violet and gold", series="#7f66db", sequential=("#ada4ea", "#9887e9", "#7f66db", "#6850b9", "#4f3a91"), tint="#e2e0f9",
            negative="#7f66db", positive="#be7902", positive_light="#d7a365", positive_dark="#774a03"),
    Palette("green", "Green and pink", series="#009744", sequential=("#7fc18d", "#4db168", "#009744", "#037b37", "#005e28"), tint="#d4ead7",
            negative="#009744", positive="#de479b", positive_light="#de94b7", positive_dark="#8a2b60"),
    Palette("amber", "Amber and blue", series="#c45c04", sequential=("#e29c74", "#dd7b3f", "#c45c04", "#a04a03", "#7a3702"), tint="#f7ddcf",
            negative="#c45c04", positive="#5e7dff", positive_light="#95abee", positive_dark="#384ca2"),
)}
DEFAULT_PALETTE = "blue"
_active = ContextVar("palette", default=PALETTES[DEFAULT_PALETTE])


def palette() -> Palette:
    """The palette charts are drawn with right now (blue unless using_palette says otherwise)."""
    return _active.get()


@contextlib.contextmanager
def using_palette(key: str | None):
    """Draw the charts made (and turned into specs) inside this block with another palette.

    Altair applies the theme when a chart is turned into a spec (to_dict): do that inside too.
    An unknown key means the default palette.
    """
    token = _active.set(PALETTES.get(key or DEFAULT_PALETTE, PALETTES[DEFAULT_PALETTE]))
    try:
        yield
    finally:
        _active.reset(token)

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
