"""Words used by the product site, kept apart from the templates so the page, the
structured data (JSON-LD) and llms.txt always say the same thing."""

NAME = "CSV Analyzer"
TAGLINE = "Drop a CSV. See what's in it."
DESCRIPTION = ("Free online CSV analyzer: upload a CSV file and get column types, data quality "
               "checks, statistics and interactive charts in seconds. No sign-up; files are "
               "analyzed in memory and never stored.")
TITLE = "CSV Analyzer: free online CSV file analysis, data quality and charts"
AUTHOR = "Joel León"
AUTHOR_URL = "https://github.com/jlbou"
SOURCE_URL = "https://github.com/jlbou/csv-analyser"

# The limits the app enforces (see .streamlit/config.toml and utils/handoff.py).
MAX_UPLOAD_MB = 30

COLUMN_TYPES = [
    ("Number", "Decimal dots or commas, thousands separators, currency symbols, percentages", "1.234,50 €"),
    ("Date", "ISO dates and the common day-first and month-first formats", "08/09/2023"),
    ("Category", "Short text that repeats: cities, products, statuses", "Valencia"),
    ("Identifier", "Codes and ids, even when they look like numbers, so they are never averaged", "CLI0001"),
    ("Coordinates", "Latitude and longitude pairs, drawn on a map", "41.3874, 2.1686"),
]

FEATURES = [
    ("Problems, before they cost you",
     "Empty and constant columns, missing values, duplicated rows and values far outside the rest "
     "are listed first, column by column."),
    ("The charts worth looking at",
     "Distributions, top categories, trends over time and a correlation map. Pick a column such as "
     "price and see what moves with it."),
    ("A report you can send",
     "Download everything as one HTML file that opens anywhere, offline, or share a read-only link "
     "that expires after 30 days."),
]

FAQ = [
    ("Which files work?",
     f"CSV files with a header row, separated by commas, semicolons, tabs or pipes, in UTF-8, "
     f"Windows-1252 or Latin-1. Up to {MAX_UPLOAD_MB} MB; larger files can be compressed with gzip "
     f"(.csv.gz)."),
    ("Do I need an account?",
     "No. Drop a file on this page or open the analyzer. It is free."),
    ("Is my data stored?",
     "No. Your file is analyzed in memory and discarded when you leave. A file dropped on this page "
     "waits in memory until the analyzer opens it, for 5 minutes at most. Only if you create a share "
     "link is the report kept, for 30 days at most, and you can delete it sooner."),
    ("What is in the report?",
     "A summary, the data quality checks, statistics, the charts and, if your data has coordinates, "
     "a map. It is one HTML file with interactive charts that opens offline."),
    ("Who made it?",
     f"{AUTHOR}, a data engineering student. The code is open source on GitHub."),
]
