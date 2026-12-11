# CSV Analyzer

A small [Streamlit](https://streamlit.io/) app that takes any CSV file and produces an instant statistical summary and a set of charts, without writing a single line of code. Built as a portfolio piece to demonstrate data analysis, data visualization, and app development with Python.

## Screenshots

![Overview](docs/screenshots/overview.png)
![Chart example](docs/screenshots/chart_example.png)
![Try it yourself](docs/screenshots/try_it_yourself.png)

## Features

- **Demo tab**: preloaded sample dataset (`data/clients_purchases.csv`) with a full analysis ready to explore.
- **Try it yourself tab**: upload your own CSV and get the same analysis instantly.
- **Any CSV in**: separator (`,` `;` tab `|`) and encoding (UTF-8, Windows-1252, Latin-1) are detected automatically, so files exported from a Spanish/European Excel work as-is.
- **Column type detection**: every column is classified as numeric, categorical, datetime, identifier or free text. Decimal commas (`1.234,5`), day-first dates (`25/12/2023`) and codes with leading zeros (`08001`) are handled. Wrong guesses can be corrected from the app.
- **Automatic summary**: row/column counts, duplicate count, missing values per column, and descriptive statistics.
- **Column inspector**: pick any column and see its data type, unique values and most frequent values, plus mean/median/mode for numbers and first/last date for dates.
- **Charts**: sales by category, sales by region, sales over time, and age distribution (rendered only when the required columns are present).
- **Graceful error handling**: missing files, unreadable CSVs, or missing columns show a clear message instead of crashing the app.

## Project structure

```
CSV Analyzer/
├── app.py                  # Streamlit entry point
├── ui.py                   # Shared rendering logic for both tabs
├── utils/
│   ├── loader.py            # CSV loading: separator/encoding detection, clear errors
│   ├── types.py             # Column type inference and conversion
│   ├── analysis.py          # Summary statistics and column inspection
│   └── charts.py             # Matplotlib/Seaborn chart generation
├── data/
│   └── clients_purchases.csv # Sample dataset used in the demo tab
├── tests/                    # pytest suite
├── requirements.txt          # Pinned runtime dependencies
└── requirements-dev.txt      # Runtime + test dependencies
```

## Requirements

- Python 3.12 (pinned in `.python-version`)
- Dependencies pinned in `requirements.txt`: `pandas`, `streamlit`, `matplotlib`, `seaborn`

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

## Running tests

```bash
pip install -r requirements-dev.txt
pytest
```

To get the full set of charts when uploading your own file, it should include these columns: `age`, `category`, `region`, `total_purchase`, `purchase_date`, `quantity`. If a column is missing, the app skips that specific chart and shows a warning instead of failing.

## Known limitations

This is a portfolio/demo project, not a production tool. A few trade-offs worth mentioning:

- Type detection is heuristic: it uses value patterns plus a few column-name hints (`id`, `code`, `postal`, `phone`...). It can be wrong, which is why types are editable.
- A number written as `1,234` is read as 1.234 (decimal comma), not 1234 (English thousands separator). Columns that mix both styles can be misread.
- The charts are still specific to the sample sales dataset: column names must match exactly (`age`, `category`, `region`, `total_purchase`, `purchase_date`, `quantity`, lowercase, no synonyms). There's no column mapping step, so a CSV using different naming conventions won't be recognized even if the data itself is equivalent.
- Only file reading is cached: statistics and charts are still recomputed on every interaction (e.g. selecting a different column). Fine for small files, slower on large ones.
- Separator and encoding are detected automatically (`,` `;` tab `|`; UTF-8, Windows-1252, Latin-1), but detection can be wrong on unusual files, and there is no manual override yet. Files are limited to 50 MB.
- Test coverage is still small: the analysis functions and the main chart side effect are covered, but the Streamlit UI and most charts are only checked manually.

## Deployment note

The app is deployed on [Streamlit Community Cloud](https://csv-analyser-jlbou.streamlit.app/). If you redeploy it yourself, make sure the Python version is pinned to **3.12** in the deployment's "Advanced settings" (not just in `.python-version`, which Streamlit Cloud doesn't always honor). At the time of writing, Streamlit Cloud defaults new deployments to Python 3.14, which causes a `Segmentation fault` on startup because some native dependencies (numpy, pandas, matplotlib) don't yet have stable prebuilt wheels for that version.

## License

This project is available for portfolio/demonstration purposes.
