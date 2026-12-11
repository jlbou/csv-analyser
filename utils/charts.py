"""Charts chosen by column type, not by column name.

Every function receives already-typed data (see utils.types), never modifies
its input, and returns a matplotlib Figure. Closing it is the caller's job.
"""
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sb

TOP_N = 15                 # more bars than this are unreadable
MAX_HEATMAP_COLUMNS = 15
FIGSIZE = (9, 4.5)

# "mean" first: it is the default, and unlike "sum" it makes sense for any measure
# (summing temperatures or ages means nothing).
AGGREGATIONS = {"mean": "mean", "sum": "sum", "median": "median", "count": "count"}


# ----------------------------------------------------------- single column

def plot_numeric_distribution(series: pd.Series):
    """Histogram plus boxplot: shape of the distribution and its outliers."""
    values = series.dropna().astype(float)
    fig, (ax_hist, ax_box) = plt.subplots(
        2, 1, figsize=FIGSIZE, sharex=True, gridspec_kw={"height_ratios": (4, 1)}
    )
    sb.histplot(x=values, bins="auto", ax=ax_hist)
    ax_box.boxplot(values, orientation="horizontal", widths=0.6)
    ax_box.set_yticks([])
    ax_hist.set_title(f"Distribution of {series.name}")
    ax_hist.set_ylabel("Frequency")
    ax_box.set_xlabel(str(series.name))
    fig.tight_layout()
    return fig


def plot_top_categories(series: pd.Series, top_n: int = TOP_N):
    """Most frequent values of a categorical column."""
    counts = series.value_counts()
    shown = counts.head(top_n)
    fig, ax = plt.subplots(figsize=_bar_figsize(len(shown)))
    sb.barplot(x=shown.values, y=shown.index.astype(str), orient="h", ax=ax)
    ax.set_title(_top_title(f"Most frequent values of {series.name}", len(counts), top_n))
    ax.set_xlabel("Rows")
    ax.set_ylabel("")
    fig.tight_layout()
    return fig


def plot_counts_over_time(series: pd.Series):
    """Number of rows per period of a datetime column."""
    dates = series.dropna()
    freq = choose_frequency(dates)
    counts = dates.dt.to_period(freq).value_counts().sort_index()
    fig, ax = plt.subplots(figsize=FIGSIZE)
    ax.plot(counts.index.to_timestamp(), counts.values, marker="o")
    ax.set_title(f"Rows per {_FREQ_NAMES[freq]} ({series.name})")
    ax.set_ylabel("Rows")
    ax.set_ylim(bottom=0)  # counts: a cut axis would exaggerate small changes
    fig.autofmt_xdate()
    fig.tight_layout()
    return fig


# ------------------------------------------------------------ two columns

def plot_numeric_by_category(df: pd.DataFrame, value: str, category: str, agg: str = "mean", top_n: int = TOP_N):
    """A numeric column aggregated per category, largest first."""
    grouped = df.groupby(category, observed=True)[value].agg(AGGREGATIONS[agg]).sort_values(ascending=False)
    shown = grouped.head(top_n)
    fig, ax = plt.subplots(figsize=_bar_figsize(len(shown)))
    sb.barplot(x=shown.values.astype(float), y=shown.index.astype(str), orient="h", ax=ax)
    ax.set_title(_top_title(f"{agg.capitalize()} of {value} by {category}", len(grouped), top_n))
    ax.set_xlabel(f"{agg} of {value}")
    ax.set_ylabel("")
    fig.tight_layout()
    return fig


def plot_numeric_over_time(df: pd.DataFrame, value: str, date: str, agg: str = "mean"):
    """A numeric column aggregated per period of a datetime column."""
    data = df[[date, value]].dropna(subset=[date])
    freq = choose_frequency(data[date])
    period = data[date].dt.to_period(freq).rename("period")
    grouped = data.groupby(period)[value].agg(AGGREGATIONS[agg]).sort_index()
    fig, ax = plt.subplots(figsize=FIGSIZE)
    ax.plot(grouped.index.to_timestamp(), grouped.values.astype(float), marker="o")
    ax.set_title(f"{agg.capitalize()} of {value} per {_FREQ_NAMES[freq]}")
    ax.set_ylabel(f"{agg} of {value}")
    fig.autofmt_xdate()
    fig.tight_layout()
    return fig


def plot_correlation(df: pd.DataFrame):
    """Spearman correlation between numeric columns (at most MAX_HEATMAP_COLUMNS)."""
    numeric = df.select_dtypes(include="number").iloc[:, :MAX_HEATMAP_COLUMNS].astype(float)
    corr = numeric.corr(method="spearman")
    n = len(corr.columns)
    fig, ax = plt.subplots(figsize=(9, 7))
    sb.heatmap(corr, annot=n <= 10, fmt=".2f", annot_kws={"size": 8}, vmin=-1, vmax=1,
               cmap="RdBu_r", square=True, ax=ax, cbar_kws={"shrink": 0.7})
    ax.tick_params(labelsize=8)
    ax.set_title("Correlation between numeric columns (Spearman)")
    fig.tight_layout()
    return fig


def plot_target_correlation(df: pd.DataFrame, target: str, top_n: int = TOP_N):
    """Which numeric columns move together with the target, strongest first.

    Spearman (rank) correlation: robust to outliers and to skewed columns such
    as prices, and it catches any monotonic relationship, not only straight lines.
    """
    corr = spearman_with(df.select_dtypes(include="number"), target)
    corr = corr.reindex(corr.abs().sort_values(ascending=False).index)
    shown = corr.head(top_n)
    fig, ax = plt.subplots(figsize=FIGSIZE)
    colors = ["#b2182b" if v > 0 else "#2166ac" for v in shown.values]
    ax.barh(shown.index.astype(str)[::-1], shown.values[::-1], color=colors[::-1])
    ax.axvline(0, color="black", linewidth=0.8)
    ax.set_xlim(-1, 1)
    ax.set_title(_top_title(f"What moves with {target}", len(corr), top_n))
    ax.set_xlabel("Spearman correlation (red: goes up together, blue: opposite)")
    ax.tick_params(axis="y", labelsize=8)
    fig.tight_layout()
    return fig


# ---------------------------------------------------------------- helpers

_FREQ_NAMES = {"D": "day", "M": "month", "Y": "year"}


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


def _bar_figsize(bars: int) -> tuple[float, float]:
    """Height grows with the number of bars: 2 bars don't need the room of 15."""
    return FIGSIZE[0], min(FIGSIZE[1], 1.2 + 0.32 * bars)


def _top_title(title: str, total: int, top_n: int) -> str:
    return f"{title} (top {top_n} of {total})" if total > top_n else title
