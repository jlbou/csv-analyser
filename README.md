# CSV Analyzer

A web tool that takes any CSV file and produces an instant statistical summary, data quality checks and charts chosen for each column's type, without writing a single line of code. Python on the server (pandas, FastAPI, pages rendered with Jinja2), interactive Vega-Lite charts in the browser. Built as a portfolio piece to demonstrate data analysis, data visualization, and web development with Python.

Try it at **[csv.jlbou.dev](https://csv.jlbou.dev)**.

## Features

- **Upload or try the sample**: drop a CSV (on the home page or the analyzer), or open the sample dataset (`data/clients_purchases.csv`). The page appears at once and fills in as each step finishes; the file is processed in the background and gzip-compressed by the browser before it is sent when it can.
- **Any CSV in**: separator (`,` `;` tab `|`) and encoding (UTF-8, Windows-1252, Latin-1) are detected automatically, so files exported from a Spanish/European Excel work as-is. Compressed `.csv.gz` files are accepted too.
- **Column type detection**: every column is classified as numeric, categorical, datetime, identifier or free text. Decimal commas (`1.234,5`), prices with currency symbols (`$1,234.00`, `12 €`), percentages (`95%`), day-first dates (`25/12/2023`), codes with leading zeros (`08001`), URLs and repeated ids (`host_id`) are handled. Wrong guesses can be corrected from the app.
- **Data quality report**: empty, constant and mostly-empty columns, duplicated rows, and values that break a column's scale (an 11,245 $ night, a flat with 127 beds, a 0 in a 1–5 rating).
- **Focus column**: pick the number you want to explain (a price, a sales total; often guessed from the column name) and the app ranks what moves with it.
- **Map**: when the data has latitude/longitude, points are drawn on a map, coloured by the focus column, with a legend of the real value ranges.
- **HTML report**: one self-contained file (summary, data quality, focus charts, correlation, an interactive map and the most relevant columns) that can be emailed. Its charts are the same interactive ones as in the app. Everything is embedded, including the chart libraries ([Vega](https://vega.github.io), BSD-3-Clause) and the map library ([Leaflet](https://leafletjs.com), BSD-2-Clause), in `utils/vendor/`; only the map's background tiles need internet, and offline the points still show. Identifier columns (emails, phones, ids) never show values in the report.
- **Automatic summary**: row/column counts, duplicate count, missing values per column, and descriptive statistics.
- **Column inspector**: pick any column and see its data type, unique values and most frequent values, plus mean/median/mode for numbers and first/last date for dates.
- **Interactive charts chosen by column type, not by column name** (Vega-Lite via Altair: tooltips on every bar and point, zoom on time lines), in one consistent, colour-checked style (one series colour, hairline grid, values printed on the bars, a one-line reading guide under every title):
  - numeric → histogram + boxplot (a long tail beyond the 99th percentile is cut and reported in the subtitle); categorical → most frequent values; date → rows over time
  - **Relationships**: pick a numeric value, a categorical or date column to group by, and an aggregation (mean, sum, median, count)
  - **Correlation** heatmap (Spearman) when there are two or more numeric columns; with many columns, the 15 most related to the focus column
  - Long category lists are cut to the top 15, and the time period (day/month/year) adapts to the date range
- **Colour palettes**: five two-hue palettes, checked for colour-blind readers, for the charts, the map and the report.
- **Graceful error handling**: empty, malformed or oversized files and values that can't be converted show a clear message instead of crashing the app.
- **Fast on a small server**: what doesn't depend on the visitor's choices (summary, checks, correlations) is computed once per analysis and kept; finished charts are kept by their inputs, so going back to an earlier choice is immediate.

## Project structure

```
csv-analyser/
├── csv_analyzer/                 # The Python package (pip install .)
│   ├── web/                      # The analyzer at /app (FastAPI + Jinja2)
│   │   ├── app.py                # Routes, background processing, upload limits, Content-Security-Policy
│   │   ├── store.py              # Analyses kept between clicks (parquet in a memory-only folder)
│   │   ├── facts.py              # Results kept per analysis: summary, checks, correlations, finished cards
│   │   ├── views.py, charts.py   # What each page and card shows
│   │   ├── strings.py            # Every word of the interface, ready for translation
│   │   └── templates/            # Pages and the parts refreshed on their own
│   ├── website/                  # Product site at csv.jlbou.dev: templates, styles and scripts, build script
│   ├── utils/
│   │   ├── loader.py             # CSV loading: separator/encoding detection, clear errors
│   │   ├── types.py              # Column type inference and conversion
│   │   ├── quality.py            # Data quality report
│   │   ├── analysis.py           # Summary statistics and column inspection
│   │   ├── choices.py            # Default columns for each chart
│   │   ├── vl_charts.py          # Interactive charts, shared by the analyzer and the report (Vega-Lite/Altair)
│   │   ├── chart_helpers.py      # Palettes, number formatting, correlation, colour bins
│   │   ├── report.py             # Self-contained HTML report
│   │   ├── usage.py              # Anonymous usage counts (only where USAGE_LOG is set)
│   │   ├── shares.py             # Share links: store reports for 30 days (only where SHARES_DIR is set)
│   │   └── vendor/               # Leaflet 1.9.4 and Vega/Vega-Lite/vega-embed + licenses, embedded in the report
│   └── data/clients_purchases.csv  # Sample dataset
├── tests/                        # pytest suite
├── docs/                         # Architecture decisions and the VPS deployment guide
├── deploy/                       # Server configuration: Caddyfile, static pages, clean-up timer, update script
├── pyproject.toml                # Package metadata and dependencies (lower bounds)
├── Dockerfile                    # The server image: the analyzer and the site build
├── requirements.txt              # Exact versions for the server image
└── requirements-dev.txt          # The same + test dependencies
```

## Requirements

- Python 3.12 or newer
- Dependencies (installed by pip, listed in `pyproject.toml`): `pandas`, `numpy`, `altair`, `fastapi`, `uvicorn`, `jinja2`, `pyarrow`

## Installation

```bash
git clone https://github.com/jlbou/csv-analyser.git
cd csv-analyser
pip install .
```

## Usage

```bash
csv-analyzer                       # opens the analyzer in your browser, running on this computer
csv-analyzer report sales.csv      # writes sales_report.html, without opening anything
csv-analyzer report sales.csv --focus total --palette teal -o out/report.html
csv-analyzer --help
```

Running on your own computer, files up to 500 MB are accepted (`--max-mb` to change it), nothing is sent anywhere, and the analyses are deleted when you stop it (Ctrl+C). Only the map's background tiles come from the internet.

To run it as the public server does: `ANALYSES_DIR=analyses uvicorn --factory csv_analyzer.web.app:make_app --port 8082` (see [docs/deploy-vps.md](docs/deploy-vps.md)). To build the product site (the home page) as static files: `python -m csv_analyzer.website.build --out site`.

## Design decisions

The reasons behind the main technical choices are recorded as short Architecture Decision Records in [`docs/adr/`](docs/adr/README.md).

## Running tests

```bash
pip install -r requirements-dev.txt
pytest
```

Any CSV with a header row works. After uploading, check the **Columns** list: if a column was detected wrongly (e.g. a numeric code treated as a quantity), change its type and the whole analysis updates.

## Known limitations

This is a portfolio/demo project, not a production tool. A few trade-offs worth mentioning:

- Type detection is heuristic: it uses value patterns plus a few column-name hints (`id`, `code`, `postal`, `phone`...). It can be wrong, which is why types are editable.
- A number written as `1,234` is read as 1.234 (decimal comma), not 1234 (English thousands separator). Columns that mix both styles can be misread.
- Time charts don't flag incomplete periods: if the data ends mid-month, the last point covers only part of that month.
- Identifier and free-text columns get no chart (there is no meaningful one without text analysis).
- Analyses are kept in the server's memory for 30 minutes after the last click: an open page left longer must upload the file again. On the 2-core server a 15,000-row, 80-column file takes about 10 seconds to process and about a second for each change of choice.
- Separator and encoding are detected automatically (`,` `;` tab `|`; UTF-8, Windows-1252, Latin-1), but detection can be wrong on unusual files, and there is no manual override yet. Uploads are limited to 30 MB (compress bigger files with gzip) and to 50 MB once decompressed (a 40 MB, 90-column file takes a few seconds; column types are guessed from a 5,000-row sample).
- "Extreme values" are a heuristic (more than 3× the 99th percentile, zeros or negatives where the rest of the column has none). They point at values worth checking, not at confirmed errors.
- The pages and routes have automated tests (FastAPI's test client), but what the browser scripts do (charts, map, partial refreshes) is checked by hand.

## Deployment

**[csv.jlbou.dev](https://csv.jlbou.dev)** is a static product site with a drop zone; the analyzer is at [csv.jlbou.dev/app](https://csv.jlbou.dev/app/). Until December 2026 it was a Streamlit app; why it was replaced by server-rendered pages: [ADR-0003](docs/adr/0003-replace-streamlit-with-server-rendered-pages.md). Both run on a VPS, in Docker, behind Caddy for HTTPS (why: [ADR-0002](docs/adr/0002-host-the-container-on-a-vps-instead-of-cloud-run.md); how: [docs/deploy-vps.md](docs/deploy-vps.md)).

There, a prepared report can also be shared as a link for 30 days (read-only, deletable by whoever created it). What the site keeps and for how long: [privacy page](https://csv.jlbou.dev/privacy).

It keeps anonymous usage counts (visits, uploads and reports, with the number of rows, columns and MB; never file names or contents, no cookies): see `utils/usage.py` and [docs/deploy-vps.md](docs/deploy-vps.md#usage-statistics).

## License

This project is available for portfolio/demonstration purposes.
