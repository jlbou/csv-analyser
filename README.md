# CSV Analyzer

A small [Streamlit](https://streamlit.io/) app that takes any CSV file and produces an instant statistical summary and charts chosen for each column's type, without writing a single line of code. Built as a portfolio piece to demonstrate data analysis, data visualization, and app development with Python.

## Screenshots

![Overview](docs/screenshots/overview.png)
![Chart example](docs/screenshots/chart_example.png)
![Try it yourself](docs/screenshots/try_it_yourself.png)

## Features

- **Demo tab**: preloaded sample dataset (`data/clients_purchases.csv`) with a full analysis ready to explore.
- **Try it yourself tab**: upload your own CSV and get the same analysis instantly.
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
- **Graceful error handling**: empty, malformed or oversized files and values that can't be converted show a clear message instead of crashing the app.

## Project structure

```
CSV Analyzer/
├── app.py                    # Streamlit entry point
├── ui.py                     # Shared rendering logic for both tabs
├── bridge.py                 # Upload bridge: the home page's drop zone hands files to the app (FastAPI)
├── website/                  # Product site at csv.jlbou.dev: templates, styles, build script
├── web/                      # New analyzer (FastAPI + Jinja2), built at /beta/ until it replaces Streamlit
├── utils/
│   ├── loader.py             # CSV loading: separator/encoding detection, clear errors
│   ├── types.py              # Column type inference and conversion
│   ├── quality.py            # Data quality report
│   ├── analysis.py           # Summary statistics and column inspection
│   ├── vl_charts.py          # Interactive charts, shared by the app and the report (Vega-Lite/Altair)
│   ├── chart_helpers.py      # Palette, number formatting, correlation, colour bins
│   ├── report.py             # Self-contained HTML report
│   ├── usage.py              # Anonymous usage counts (only where USAGE_LOG is set)
│   ├── shares.py             # Share links: store reports for 30 days (only where SHARES_DIR is set)
│   ├── handoff.py            # Files dropped on the home page, waiting in memory for the app
│   └── vendor/               # Leaflet 1.9.4 and Vega/Vega-Lite/vega-embed + licenses, embedded in the report
├── data/
│   └── clients_purchases.csv # Sample dataset used in the demo tab
├── tests/                    # pytest suite
├── docs/                     # Architecture decisions and the VPS deployment guide
├── .streamlit/config.toml    # Server settings (upload limit, headless)
├── deploy/                   # Server configuration: Caddyfile, static pages, clean-up timer, update script
├── Dockerfile                # One image: the app, the upload bridge and the site build
├── requirements.txt          # Pinned runtime dependencies
└── requirements-dev.txt      # Runtime + test dependencies
```

## Requirements

- Python 3.12 (pinned in `.python-version`)
- Dependencies pinned in `requirements.txt`: `pandas`, `numpy`, `streamlit`, `altair`

## Installation

```bash
git clone <repo-url>
cd "CSV Analyzer"
pip install -r requirements.txt
```

## Usage

```bash
streamlit run app.py
```

This opens the app in your browser (by default at `http://localhost:8501`).

- Go to **Demonstration** to explore the analysis on the sample dataset right away.
- Go to **Try it yourself** to upload your own CSV.

## Design decisions

The reasons behind the main technical choices are recorded as short Architecture Decision Records in [`docs/adr/`](docs/adr/README.md).

## Running tests

```bash
pip install -r requirements-dev.txt
pytest
```

Any CSV with a header row works. After uploading, check the **Column types** table: if a column was detected wrongly (e.g. a numeric code treated as a quantity), change its type and the whole analysis updates.

## Known limitations

This is a portfolio/demo project, not a production tool. A few trade-offs worth mentioning:

- Type detection is heuristic: it uses value patterns plus a few column-name hints (`id`, `code`, `postal`, `phone`...). It can be wrong, which is why types are editable.
- A number written as `1,234` is read as 1.234 (decimal comma), not 1234 (English thousands separator). Columns that mix both styles can be misread.
- Time charts don't flag incomplete periods: if the data ends mid-month, the last point covers only part of that month.
- Identifier and free-text columns get no chart (there is no meaningful one without text analysis).
- Only file reading is cached: statistics and charts are still recomputed on every interaction (e.g. selecting a different column). Fine for small files, slower on large ones.
- Separator and encoding are detected automatically (`,` `;` tab `|`; UTF-8, Windows-1252, Latin-1), but detection can be wrong on unusual files, and there is no manual override yet. Uploads are limited to 30 MB (compress bigger files with gzip) and to 50 MB once decompressed (a 40 MB, 90-column file takes a few seconds; column types are guessed from a 5,000-row sample).
- "Extreme values" are a heuristic (more than 3× the 99th percentile, zeros or negatives where the rest of the column has none). They point at values worth checking, not at confirmed errors.
- The Streamlit UI itself is only checked manually; the logic behind it (loading, type detection, analysis, charts) has automated tests.

## Deployment

**[csv.jlbou.dev](https://csv.jlbou.dev)** is a static product site with a drop zone; the app itself is at [csv.jlbou.dev/app](https://csv.jlbou.dev/app/) ([ADR-0003](docs/adr/0003-replace-streamlit-with-server-rendered-pages.md)). Both run on a VPS, in Docker, behind Caddy for HTTPS (why: [ADR-0002](docs/adr/0002-host-the-container-on-a-vps-instead-of-cloud-run.md); how: [docs/deploy-vps.md](docs/deploy-vps.md)).

There, a prepared report can also be shared as a link for 30 days (read-only, deletable by whoever created it). What the site keeps and for how long: [privacy page](https://csv.jlbou.dev/privacy).

It keeps anonymous usage counts (visits, uploads and reports, with the number of rows, columns and MB; never file names or contents, no cookies): see `utils/usage.py` and [docs/deploy-vps.md](docs/deploy-vps.md#usage-statistics).

## License

This project is available for portfolio/demonstration purposes.
