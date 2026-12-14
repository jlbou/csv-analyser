"""Every sentence the analyzer shows, in one place, so that adding Spanish means adding
a second dictionary, not editing templates. Templates call t("key", name=value).
"""
STRINGS = {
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
        "upload.privacy": "Your file is analyzed in memory and never written to disk. The analysis is "
                          "deleted 30 minutes after your last click.",
        "upload.reading": "Reading {name}…",
        "error.too_big": "That file is larger than {mb} MB. Compress it with gzip (.csv.gz) and try again.",
        "error.type": "Only .csv, .tsv, .txt and .csv.gz files can be analyzed.",
        "error.missing": "No file arrived. Choose a file and try again.",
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
        "quality.duplicates": "{count} duplicated rows.",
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
    },
}


def translator(lang: str = "en"):
    table = STRINGS[lang]

    def t(key: str, **values) -> str:
        return table[key].format(**values) if values else table[key]

    return t
