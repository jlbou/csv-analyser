"""Every text the user sees, in every language, and how numbers and dates are written.

The language is chosen once per request (`using_language`), like the chart palette, and
read wherever a text is made: templates through `translator`, charts, quality checks and
the report through `text`. Adding a language means adding a dictionary here; a test checks
that every language has every text. Column names and values from the file are never
translated, only the words around them.
"""
import contextlib
from contextvars import ContextVar

DEFAULT = "en"

TEXTS = {
    "en": {
        "app.title": "CSV Analyzer",
        "app.privacy": "Privacy",
        "upload.heading": "Analyze a CSV file",
        "upload.lead": "Separator, encoding and column types are detected for you.",
        "upload.drop": "Drop your CSV here",
        "upload.hint": ".csv, .tsv, .txt or .csv.gz, up to {mb} MB",
        "upload.choose": "Choose a file",
        "upload.submit": "Analyze",
        "upload.sample": "No file to hand? Open the sample data",
        "upload.privacy_local": "Running on this computer: your file never leaves it. The analysis is "
                                "deleted 30 minutes after your last click, or when you stop the analyzer.",
        "upload.privacy": "Your file is analyzed in memory and never written to disk. The analysis is "
                          "deleted 30 minutes after your last click.",
        "upload.reading": "Reading {name}…",
        "error.too_big": "That file is larger than {mb} MB. Compress it with gzip (.csv.gz) and try again.",
        "error.type": "Only .csv, .tsv, .txt and .csv.gz files can be analyzed.",
        "error.missing": "No file arrived. Choose a file and try again.",
        "error.rate": "Too many files from your connection. Try again in an hour.",
        "error.busy": "The server is analyzing other files right now. Try again in a minute.",
        "error.unreadable": "This file can't be read: {reason}",
        "expired.heading": "This analysis is no longer here",
        "expired.text": "Analyses are deleted 30 minutes after the last click, and when the server restarts.",
        "expired.again": "Analyze a file",
        "analysis.rows_columns": "{rows} rows, {columns} columns",
        "analysis.new_file": "New file",
        "analysis.detected": "Separator {separator}, encoding {encoding}.",
        "analysis.tab": "tab",
        "columns.heading": "Columns",
        "columns.hint": "The type decides how a column is analyzed. Change it if a guess is wrong.",
        "type.numeric": "number",
        "type.categorical": "category",
        "type.datetime": "date",
        "type.identifier": "identifier",
        "type.text": "text",
        "failed.one": "{count} value in {column} could not be read as a {type} and was left empty.",
        "failed.many": "{count} values in {column} could not be read as a {type} and were left empty.",
        "metrics.rows": "Rows",
        "metrics.columns": "Columns",
        "metrics.duplicates": "Duplicated rows",
        "metrics.to_review": "Columns to review",
        "quality.heading_none": "No problems found",
        "quality.none": "No missing values, empty or constant columns, extreme values or duplicated rows.",
        "quality.heading": "{count} things to check before you trust the numbers",
        "quality.heading_one": "1 thing to check before you trust the numbers",
        "columns.type_of": "Type of {name}",
        "columns.apply": "Apply the types",
        "columns.changed": "{name} is now read as a {type}.",
        "columns.lossy": "Some values could not be read as this type",
        "change.refused": "{name} can't be read as a {type}: none of its values is one, for example {examples}. "
                          "It stays a {before}.",
        "change.lossy": "{name} is now read as a {type}, but {failed} of its {filled} values ({share}) aren't, "
                        "and were left empty, for example {examples}.",
        "change.undo": "Undo: read it as a {type} again",
        "error.bad_type": "That type change couldn't be applied. Reload the page and try again.",
        "columns.show_all": "Show all {count} columns",
        "columns.search": "Find a column",
        "columns.none_found": "No column matches.",
        "quality.show_more": "Show {count} more",
        "progress.heading": "Opening {name}",
        "progress.queued": "Waiting for a free slot",
        "progress.reading": "Reading the file",
        "progress.types": "Detecting column types",
        "progress.converting": "Converting values and checking quality",
        "progress.note": "This page fills in by itself. Large files take a few seconds on this small server.",
        "progress.reload": "Reload to see the result",
        "error.heading": "This file can't be analyzed",
        "error.again": "Try another file",
        "actions.report": "Download report",
        "actions.preparing": "Preparing the report…",
        "actions.share": "Share link",
        "share.heading": "Share this report",
        "share.notice": "Anyone with the link can see this report. It includes column names, the most frequent "
                        "values and, if present, the location of every row. It will be stored on the server until "
                        "{date}, unless you delete it sooner.",
        "share.same_view": "It shows what you see now: the same column to explain, comparison and colours.",
        "share.agree": "I understand that anyone with the link can see this report",
        "share.create": "Create link",
        "share.back": "Back to the analysis",
        "share.unavailable": "Share links are not available on this server.",
        "share.done": "Your link is ready",
        "share.link": "Link to share (expires on {date})",
        "share.copy": "Copy",
        "share.copied": "Copied",
        "share.copy_failed": "Couldn't copy it: the link is selected, press Ctrl+C (or ⌘C).",
        "share.delete_link": "Link to delete it. Save it now: it is stored nowhere and can't be shown again.",
        "share.must_agree": "Tick the box first: the link is public.",
        "delete.heading": "Delete a shared report",
        "delete.text": "This deletes the shared report for everyone who has the link. It can't be undone.",
        "delete.button": "Delete this link",
        "delete.done": "The link was deleted. Anyone who opens it now will see that it no longer exists.",
        "delete.failed": "Nothing was deleted: this link doesn't exist, has expired, or the key is not right.",
        "delete.go": "Go to CSV Analyzer",
        "palette.legend": "Chart colours",
        "palette.hint": "Also used in the downloaded report.",
        "focus.label": "What do you want to explain?",
        "focus.none": "Nothing in particular",
        "focus.apply": "Show",
        "focus.heading": "Explain a column",
        "focus.hint": "Charts below rank everything against this column (a price, a total, a score).",
        "charts.moves_with": "What moves with {name}",
        "column.heading": "Column details",
        "column.choose": "Column",
        "column.type": "Type",
        "column.missing": "Missing values",
        "column.unique": "Different values",
        "column.first": "First date",
        "column.last": "Last date",
        "column.frequent": "Most frequent values",
        "column.empty": "This column is empty.",
        "column.no_chart": "No chart for {type} columns: almost every value is different.",
        "compare.heading": "Compare",
        "compare.value": "Value",
        "compare.group": "Grouped by",
        "compare.agg": "Calculation",
        "compare.needs": "Comparing needs at least one numeric column and one category or date column.",
        "agg.mean": "Average",
        "agg.sum": "Sum",
        "agg.median": "Median",
        "agg.count": "Count",
        "correlation.heading": "Correlation",
        "correlation.capped": "Showing {shown} of {total} numeric columns. Choose a column to explain to pick the most related ones.",
        "correlation.capped_focus": "Showing {shown} of {total} numeric columns: the ones most related to {name}.",
        "map.heading": "Map",
        "map.colored_by": "{name}: light is the lowest 20%, dark the highest 20%.",
        "map.no_value": "no value ({count})",
        "map.sampled": "Showing a random sample of {shown} of {total} points.",
        "stats.all_heading": "Statistics of every numeric column",
        "stats.heading": "Statistics",
        "stats.none": "No numeric columns to describe.",
        "stats.column": "Column",
        "stats.choose": "Show the statistics of",
        "stats.all": "All numeric columns",
        "stats.mean": "Mean",
        "stats.std": "Std. dev.",
        "stats.min": "Min",
        "stats.25%": "25%",
        "stats.50%": "Median",
        "stats.75%": "75%",
        "stats.max": "Max",

        # ---- number words and dates (utils, report)
        "month.short": "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec",
        "month.long": "January February March April May June July August September October November December",
        "freq.D": "day",
        "freq.M": "month",
        "freq.Y": "year",
        # ---- quality checks (utils/quality.py)
        "issue.empty": "empty",
        "issue.mostly_empty": "mostly empty ({share} missing)",
        "issue.missing": "{share} missing",
        "issue.missing_tiny": "<0.1% missing",
        "issue.constant": "constant ({value})",
        "issue.too_high": "{count} value(s) above {factor}× the 99th percentile (max {max}, p99 {p99})",
        "issue.zeros": "{count} zero(s) in an otherwise positive column",
        "issue.negatives": "{count} negative value(s) in an otherwise non-negative column",
        "issue.duplicates": "{count} duplicated rows.",
        "issue.empty_columns": "{count} empty columns, with no value at all: {names}{more}.",
        "issue.and_more": " and {count} more",
        # ---- reading files (utils/loader.py)
        "load.damaged": "The compressed file is damaged.",
        "load.too_big": "The file is larger than {mb} MB.",
        "load.empty": "The file is empty.",
        "load.no_columns": "The file has no columns.",
        "load.invalid": "The file is not a valid CSV: {reason}",
        "load.no_rows": "The file has a header but no data rows.",
        "load.not_found": "File {path} not found.",
        "load.encoding": "Could not detect the file encoding.",
        # ---- charts (utils/vl_charts.py)
        "chart.rows": "Rows",
        "chart.share": "Share",
        "chart.median_label": "median {value}",
        "chart.distribution.title": "Distribution of {name}",
        "chart.distribution.reading": "{count} values · median {median} · box: middle 50%, dots: unusual values",
        "chart.distribution.tail": " · {count} values above {p99} not drawn (max {max})",
        "chart.top.title": "Most frequent values of {name}",
        "chart.top.subtitle": "Rows per value, out of {total} with a value",
        "chart.over_time.title": "Rows per {period} · {name}",
        "chart.over_time.subtitle": "{count} dates from {first} to {last}",
        "chart.by_category.title": "{Agg} of {value} by {category}",
        "chart.by_category.subtitle": "Largest first · each bar is the {agg} of {value} for that {category}",
        "chart.agg_of": "{agg} of {value}",
        "chart.value_over_time.title": "{Agg} of {value} per {period}",
        "chart.value_over_time.subtitle": "Grouped by {date}",
        "chart.correlation.legend": "correlation",
        "chart.correlation.column": "Column",
        "chart.correlation.with": "With",
        "chart.correlation.title": "Correlation between numeric columns",
        "chart.correlation.subtitle": "Spearman · from -1 (one rises as the other falls) through 0 (unrelated) to +1 (rise together)",
        "chart.moves.title": "What moves with {target}",
        "chart.moves.subtitle": "Spearman correlation · right: higher {target} comes with higher values · left: with lower",
        "chart.box.low": "Lowest (no outliers)",
        "chart.box.median": "Median",
        "chart.box.high": "Highest (no outliers)",
        "chart.top_of": "{title} (top {top} of {total})",
        "aggname.mean": "mean",
        "aggname.sum": "sum",
        "aggname.median": "median",
        "aggname.count": "count",
        # ---- the HTML report (utils/report.py)
        "report.title": "CSV Analyzer report: {name}",
        "report.rows_columns": "{rows} rows, {columns} columns",
        "report.footer": "Generated with CSV Analyzer on {date}. Values are computed automatically; check them before taking decisions.",
        "report.explains": "What this report explains:",
        "report.quality": "Data quality",
        "report.quality_none": "No missing values, empty or constant columns, extreme values or duplicated rows.",
        "report.check_one": "1 thing to check",
        "report.check_many": "{count} things to check",
        "report.check_lead": "before you trust the numbers",
        "report.columns": "Columns",
        "report.col.column": "column",
        "report.col.type": "type",
        "report.col.missing": "missing (%)",
        "report.col.distinct": "distinct values",
        "report.statistics": "Statistics",
        "report.statistics_hint": "Numeric columns, one per row.",
        "report.what_explains": "What explains {name}",
        "report.map": "Map",
        "report.map_sampled": "Showing a random sample of {shown} of {total} points.",
        "report.map_legend": "light is the lowest 20%, dark the highest 20%.",
        "report.map_no_value": "no value ({count})",
        "report.correlation": "Correlation",
        "report.one_by_one": "Columns one by one",
        "report.related_first": "most related to {name} first",
        "report.file_order": "in file order",
        "report.charts_note": "{shown} of {total} columns with a readable chart, {order}.",
        "report.show_rows": "Show {count} rows",
        "report.chart_failed": "This chart could not be drawn: ",
        "report.shared": "Shared with {app} · this link expires on {date} · content provided by the person who shared it",
        "report.own_csv": "Analyze your own CSV",
    },
}
LANGUAGES = tuple(TEXTS)
_active = ContextVar("language", default=DEFAULT)


def language() -> str:
    """The language texts are made in right now (English unless using_language says otherwise)."""
    return _active.get()


@contextlib.contextmanager
def using_language(lang: str | None):
    """Make the texts and numbers inside this block in another language (unknown: English).

    Charts take their words when they are built: build them (and turn them into specs) inside.
    """
    token = _active.set(lang if lang in TEXTS else DEFAULT)
    try:
        yield
    finally:
        _active.reset(token)


def text(key: str, lang: str | None = None, **values) -> str:
    """The text for `key` in the current language, with {values} filled in."""
    template = TEXTS[lang or language()][key]
    return template.format(**values) if values else template


def translator(lang: str = DEFAULT):
    """t(key, **values) for templates, bound to one language."""
    def t(key: str, **values) -> str:
        return text(key, lang, **values)

    t.lang = lang  # kept cards are kept per language
    return t


# ------------------------------------------------------------------ numbers
# Python writes 1,234.5; other languages swap the separators (Spanish: 1.234,5).

_SEPARATORS = {"en": (",", ".")}  # (thousands, decimal) per language; English is Python's own


def _localize(formatted: str, lang: str | None = None) -> str:
    thousands, decimal = _SEPARATORS.get(lang or language(), (",", "."))
    if (thousands, decimal) == (",", "."):
        return formatted
    return formatted.replace(",", "\0").replace(".", decimal).replace("\0", thousands)


def integer(value) -> str:
    """1234 -> '1,234' (English)."""
    return _localize(f"{int(value):,}")


def decimal(value: float, decimals: int) -> str:
    """Fixed decimals with thousands separators: 1234.5, 1 -> '1,234.5'."""
    return _localize(f"{float(value):,.{decimals}f}")


def percent(share: float, decimals: int = 1) -> str:
    """0.123 -> '12.3%'."""
    return _localize(f"{float(share):.{decimals}%}")


def number(value: float) -> str:
    """For sentences and tables: 11245.03 -> '11,245'; 8.88 -> '8.88' (no scientific notation)."""
    value = float(value)
    return _localize(f"{value:,.0f}" if abs(value) >= 100 else f"{value:,.3g}")


def compact(value: float, decimals: int | None = None) -> str:
    """Readable number for labels and ticks: 950 · 12.4K · 3.1M · 4.73.

    Pass `decimals` to print every label of one chart with the same precision.
    """
    value = float(value)
    magnitude = abs(value)
    if magnitude >= 1_000_000:
        return _localize(f"{value / 1_000_000:.1f}M".replace(".0M", "M"))
    if magnitude >= 10_000:
        return _localize(f"{value / 1_000:.1f}K".replace(".0K", "K"))
    if decimals is not None:
        return _localize(f"{value:,.{decimals}f}")
    if magnitude >= 100 or value == int(value):
        return _localize(f"{value:,.0f}")
    return _localize(f"{value:.2f}".rstrip("0").rstrip("."))


# -------------------------------------------------------------------- dates

def date(when, fmt: str = "%d %b %Y") -> str:
    """strftime with the month names of the current language (%b short, %B long)."""
    months_short = text("month.short").split()
    months_long = text("month.long").split()
    fmt = fmt.replace("%b", months_short[when.month - 1]).replace("%B", months_long[when.month - 1])
    return when.strftime(fmt)
