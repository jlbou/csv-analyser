"""Charts chosen by column type, not by column name.

Every function receives already-typed data (see utils.types), never modifies
its input, and returns a matplotlib Figure. Closing it is the caller's job.

Visual style follows the dataviz guidelines used for this project: the data is
the only loud thing. One series colour, thin marks, hairline grid on the value
axis only, text in grey inks (never in the data colour), a left-aligned title
with a one-line subtitle that says how to read the chart, and values printed
where they replace an axis. Colours are validated (scripts/validate_palette.js):
the sequential ramp is one hue, light to dark, and its lightest step still
clears 2:1 against the white surface.
"""
import matplotlib as mpl
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sb
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.ticker import FuncFormatter

TOP_N = 15                 # more bars than this are unreadable
MAX_HEATMAP_COLUMNS = 15
TAIL_FACTOR = 2.0          # max above this × p99: draw the histogram up to p99 only
FIGSIZE = (9, 4.5)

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

DIVERGING = LinearSegmentedColormap.from_list("diverging", [NEGATIVE, NEUTRAL, POSITIVE])

mpl.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Segoe UI", "Helvetica Neue", "Arial", "DejaVu Sans"],
    "font.size": 9,
    "text.color": INK,
    "axes.labelcolor": INK_SECONDARY,
    "axes.labelsize": 9,
    "axes.edgecolor": BASELINE,
    "axes.linewidth": 0.8,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": False,
    "axes.axisbelow": True,
    "grid.color": GRID,
    "grid.linewidth": 0.8,
    "xtick.color": INK_SECONDARY,
    "ytick.color": INK_SECONDARY,
    "xtick.labelsize": 8.5,
    "ytick.labelsize": 8.5,
    "xtick.major.size": 0,
    "ytick.major.size": 0,
    "figure.facecolor": SURFACE,
    "axes.facecolor": SURFACE,
    "savefig.facecolor": SURFACE,
    "legend.frameon": False,
    # constrained layout keeps titles, subtitles and long labels inside the figure
    "figure.constrained_layout.use": True,
})


# ----------------------------------------------------------- single column

def plot_numeric_distribution(series: pd.Series):
    """Histogram plus boxplot: shape of the distribution and its outliers."""
    values = series.dropna().astype(float)
    median = values.median()
    # A few huge values (an 11,245 $ night) squash every bar into one column.
    # Then the chart shows up to the 99th percentile and says what it left out.
    p99 = values.quantile(0.99)
    long_tail = p99 > 0 and values.max() > TAIL_FACTOR * p99
    hidden = values[values > p99] if long_tail else values.iloc[:0]
    shown = values[values <= p99] if long_tail else values
    fig, (ax_hist, ax_box) = plt.subplots(
        2, 1, figsize=FIGSIZE, sharex=True, gridspec_kw={"height_ratios": (5, 1)}
    )
    if _few_integers(shown):
        # whole numbers (guests, rooms, ratings): one bar per value, centred on it
        bins = [v - 0.5 for v in range(int(shown.min()), int(shown.max()) + 2)]
        ax_hist.hist(shown, bins=bins, color=SERIES, edgecolor=SURFACE, linewidth=2)
    else:
        ax_hist.hist(shown, bins="auto", color=SERIES, edgecolor=SURFACE, linewidth=0.5)
    ax_hist.grid(axis="y")
    ax_hist.yaxis.set_major_formatter(FuncFormatter(lambda v, _: compact(v)))
    ax_hist.set_ylabel("Rows")
    _reference_line(ax_hist, median, f"median {compact(median)}")

    ax_box.boxplot(shown, orientation="horizontal", widths=0.55, patch_artist=True,
                   boxprops={"facecolor": _tint(SERIES), "edgecolor": SERIES, "linewidth": 1},
                   medianprops={"color": SERIES, "linewidth": 2},
                   whiskerprops={"color": BASELINE}, capprops={"color": BASELINE},
                   flierprops={"marker": "o", "markersize": 3, "markerfacecolor": SERIES,
                               "markeredgecolor": "none", "alpha": 0.35})
    ax_box.set_yticks([])
    ax_box.spines["left"].set_visible(False)
    ax_box.xaxis.set_major_formatter(FuncFormatter(lambda v, _: compact(v)))
    ax_box.set_xlabel(str(series.name))

    reading = f"{len(values):,} values · median {compact(median)} · box: middle 50%, dots: unusual values"
    if long_tail:
        reading += f" · {len(hidden):,} values above {compact(p99)} not drawn (max {compact(values.max())})"
    _header(ax_hist, f"Distribution of {series.name}", reading)
    return fig


def plot_top_categories(series: pd.Series, top_n: int = TOP_N):
    """Most frequent values of a categorical column."""
    counts = series.value_counts()
    shown = counts.head(top_n)
    total = int(counts.sum())
    fig, ax = plt.subplots(figsize=_bar_figsize(len(shown)))
    _hbar(ax, shown.index.astype(str), shown.values.astype(float),
          labels=[f"{compact(v)}  ({v / total:.0%})" for v in shown.values])
    _header(ax, _top_title(f"Most frequent values of {series.name}", len(counts), top_n),
            f"Rows per value, out of {total:,} with a value")
    return fig


def plot_counts_over_time(series: pd.Series):
    """Number of rows per period of a datetime column."""
    dates = series.dropna()
    freq = choose_frequency(dates)
    counts = dates.dt.to_period(freq).value_counts().sort_index()
    fig, ax = plt.subplots(figsize=FIGSIZE)
    _line(ax, counts.index.to_timestamp(), counts.values.astype(float), from_zero=True)
    _header(ax, f"Rows per {_FREQ_NAMES[freq]} · {series.name}",
            f"{len(dates):,} dates from {dates.min():%d %b %Y} to {dates.max():%d %b %Y}")
    return fig


# ------------------------------------------------------------ two columns

def plot_numeric_by_category(df: pd.DataFrame, value: str, category: str, agg: str = "mean", top_n: int = TOP_N):
    """A numeric column aggregated per category, largest first."""
    grouped = df.groupby(category, observed=True)[value].agg(AGGREGATIONS[agg]).sort_values(ascending=False)
    shown = grouped.head(top_n)
    fig, ax = plt.subplots(figsize=_bar_figsize(len(shown)))
    _hbar(ax, shown.index.astype(str), shown.values.astype(float))
    _header(ax, _top_title(f"{agg.capitalize()} of {value} by {category}", len(grouped), top_n),
            f"Largest first · each bar is the {agg} of {value} for that {category}")
    return fig


def plot_numeric_over_time(df: pd.DataFrame, value: str, date: str, agg: str = "mean"):
    """A numeric column aggregated per period of a datetime column."""
    data = df[[date, value]].dropna(subset=[date])
    freq = choose_frequency(data[date])
    period = data[date].dt.to_period(freq).rename("period")
    grouped = data.groupby(period)[value].agg(AGGREGATIONS[agg]).sort_index()
    fig, ax = plt.subplots(figsize=FIGSIZE)
    _line(ax, grouped.index.to_timestamp(), grouped.values.astype(float), from_zero=agg in ("sum", "count"))
    _header(ax, f"{agg.capitalize()} of {value} per {_FREQ_NAMES[freq]}",
            f"Grouped by {date}")
    return fig


def plot_correlation(df: pd.DataFrame):
    """Spearman correlation between numeric columns (at most MAX_HEATMAP_COLUMNS)."""
    numeric = df.select_dtypes(include="number").iloc[:, :MAX_HEATMAP_COLUMNS].astype(float)
    corr = numeric.corr(method="spearman")
    n = len(corr.columns)
    fig, ax = plt.subplots(figsize=(9, 7.5))
    sb.heatmap(corr, annot=n <= 10, fmt=".2f", annot_kws={"size": 8}, vmin=-1, vmax=1,
               cmap=DIVERGING, square=True, ax=ax, linewidths=2, linecolor=SURFACE,
               cbar_kws={"shrink": 0.6, "label": "correlation", "ticks": [-1, -0.5, 0, 0.5, 1]})
    ax.collections[0].colorbar.outline.set_visible(False)
    ax.tick_params(labelsize=8)
    _header(ax, "Correlation between numeric columns",
            "Spearman · red: rise together · blue: one rises as the other falls · grey: unrelated")
    return fig


def plot_target_correlation(df: pd.DataFrame, target: str, top_n: int = TOP_N):
    """Which numeric columns move together with the target, strongest first.

    Spearman (rank) correlation: robust to outliers and to skewed columns such
    as prices, and it catches any monotonic relationship, not only straight lines.
    """
    corr = spearman_with(df.select_dtypes(include="number"), target)
    corr = corr.reindex(corr.abs().sort_values(ascending=False).index)
    shown = corr.head(top_n)
    fig, ax = plt.subplots(figsize=_bar_figsize(len(shown)))
    colors = [POSITIVE if v > 0 else NEGATIVE for v in shown.values]
    _hbar(ax, shown.index.astype(str), shown.values.astype(float), colors=colors,
          labels=[f"{v:+.2f}" for v in shown.values])
    ax.set_xlim(-1.15, 1.15)
    ax.axvline(0, color=BASELINE, linewidth=0.8)
    ax.spines["left"].set_visible(False)
    _header(ax, _top_title(f"What moves with {target}", len(corr), top_n),
            f"Spearman correlation · red: higher {target} comes with higher values · blue: with lower")
    return fig


# ---------------------------------------------------------------- helpers

_FREQ_NAMES = {"D": "day", "M": "month", "Y": "year"}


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


def _few_integers(values: pd.Series, limit: int = 60) -> bool:
    return bool((values == values.round()).all()) and values.max() - values.min() <= limit


def _shared_decimals(values) -> int:
    """One precision for a whole chart, from its largest value: 233 and 74 · 4.73 and 3.10."""
    largest = max((abs(float(v)) for v in values), default=0)
    if all(float(v) == int(float(v)) for v in values) or largest >= 100:
        return 0
    return 1 if largest >= 10 else 2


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


def _header(ax, title: str, subtitle: str = ""):
    """Left-aligned title in primary ink, one-line reading guide below in secondary ink."""
    ax.set_title(title, loc="left", fontsize=12, fontweight="bold", color=INK,
                 pad=22 if subtitle else 10)
    if subtitle:
        ax.text(0, 1.02, subtitle, transform=ax.transAxes, fontsize=8.5,
                color=INK_SECONDARY, ha="left", va="bottom")


def _hbar(ax, names, values, colors=None, labels=None):
    """Horizontal bars, first item on top, value printed at each tip.

    With values at the tips the value axis is redundant, so it is hidden:
    the chart reads like a ranked table.
    """
    names, values = list(names)[::-1], list(values)[::-1]
    colors = list(colors)[::-1] if colors else SERIES
    decimals = _shared_decimals(values)
    labels = list(labels)[::-1] if labels else [compact(v, decimals) for v in values]
    positions = range(len(values))
    ax.barh(positions, values, color=colors, height=0.62)
    # positions, not names: two long names cut to the same text must not share a bar
    ax.set_yticks(list(positions), [n if len(n) <= 40 else n[:38] + "…" for n in map(str, names)])
    span = max((abs(v) for v in values), default=1) or 1
    for y, (v, text) in enumerate(zip(values, labels)):
        offset = span * 0.012
        ax.text(v + offset if v >= 0 else v - offset, y, text, va="center",
                ha="left" if v >= 0 else "right", fontsize=8.5, color=INK_SECONDARY)
    ax.margins(x=0.14)
    ax.xaxis.set_visible(False)
    ax.spines["bottom"].set_visible(False)
    ax.tick_params(axis="y", labelsize=8.5, labelcolor=INK)


def _line(ax, x, y, from_zero=False):
    """2px line, ringed markers, a light wash underneath, and the last value labelled."""
    ax.plot(x, y, color=SERIES, linewidth=2, solid_capstyle="round", solid_joinstyle="round",
            marker="o", markersize=6 if len(y) <= 40 else 0, markerfacecolor=SERIES,
            markeredgecolor=SURFACE, markeredgewidth=1.5, zorder=3)
    base = 0 if from_zero else min(y)
    ax.fill_between(x, y, base, color=SERIES, alpha=0.08, linewidth=0)
    if from_zero:
        ax.set_ylim(bottom=0)  # counts and sums: a cut axis would exaggerate small changes
    ax.grid(axis="y")
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: compact(v)))
    locator = mdates.AutoDateLocator()
    ax.xaxis.set_major_locator(locator)
    ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))
    if len(y):
        ax.annotate(compact(y[-1]), (x[-1], y[-1]), xytext=(6, 0), textcoords="offset points",
                    va="center", fontsize=8.5, color=INK)


def _reference_line(ax, x, label):
    """Dashed reference line in secondary ink, named at the top."""
    ax.axvline(x, color=INK_SECONDARY, linewidth=1.5, linestyle=(0, (6, 4)), zorder=3)
    ax.annotate(label, (x, 1), xycoords=("data", "axes fraction"), xytext=(4, -2),
                textcoords="offset points", va="top", fontsize=8.5, color=INK_SECONDARY)


def _tint(hex_color: str, amount: float = 0.82) -> str:
    """A light tint of a colour (mixed with white), for box fills."""
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    mix = [round(c + (255 - c) * amount) for c in (r, g, b)]
    return "#" + "".join(f"{c:02x}" for c in mix)


def _bar_figsize(bars: int) -> tuple[float, float]:
    """Height grows with the number of bars: 2 bars don't need the room of 15."""
    return FIGSIZE[0], min(FIGSIZE[1] + 0.5, 1.5 + 0.3 * bars)


def _top_title(title: str, total: int, top_n: int) -> str:
    return f"{title} (top {top_n} of {total})" if total > top_n else title
