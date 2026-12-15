# Phase 2: what the new analyzer must do before it replaces Streamlit

[ADR-0003](adr/0003-replace-streamlit-with-server-rendered-pages.md) rebuilds the analyzer with
FastAPI + Jinja2 + HTMX. It replaces the Streamlit tool at `/app/` only when every item below works
(**parity**). New features wait until after the switch. Each item names where the behaviour lives
today, so it can be checked against the old tool.

The new tool was built at `/beta/` (not indexed, not linked) and switched over in one change on
15 December 2026: it is now `/app/`, and Streamlit is gone. Every item below is ticked; the
references to `app.py`, `ui.py` and `.streamlit/` point at files that no longer exist (see git history).

## Getting a file in

- [x] Upload a `.csv`, `.tsv`, `.txt` or `.csv.gz` file up to 30 MB; a `.gz` may expand to 50 MB
      (`.streamlit/config.toml`, `utils/loader.py`).
- [x] Separator (`,` `;` tab `|`) and encoding (UTF-8, Windows-1252, Latin-1) detected; the page says
      which were found ("Detected separator: ',', encoding: utf-8-sig") (`app.py`).
- [x] Clear error message for files that can't be read: empty, no header, not text, too large
      once decompressed (`utils/loader.py` `CSVLoadError`).
- [x] The sample file (`data/clients_purchases.csv`) can be opened without uploading anything
      (today: the "Demonstration" tab).
- [x] A file dropped on the home page opens directly: the drop zone posts to `/app/analyses`
      (the bridge and its handoff are gone; `/upload` is still accepted for pages opened before).

## Column types

- [x] Every column shows its detected type and an example value (`render_type_editor`).
- [x] Any type can be changed to any value of `ColumnType` (numeric, categorical, datetime,
      identifier, text), and the whole analysis updates.
- [x] Values that can't be converted to the chosen type are left empty and the page says how many,
      per column (`apply_types` failures, `app.py` warning).
- [x] With more than 20 columns the list starts collapsed (`EXPAND_TYPES_UP_TO`); in the new design
      the side panel shows a first part and a "Show all" control.

## Summary and data quality

- [x] Rows, columns, duplicated rows and number of columns to review (`render_analysis` metrics).
- [x] Data quality: duplicated rows, and per column missing values (%), empty, constant and extreme
      values; "no issues found" when there are none (`render_quality`, `utils/quality.py`).
- [x] Statistics table for numeric columns; a message when there are none (`get_summary`).

## Focus column

- [x] Offered only with 2 or more numeric columns; guessed from the column names (total, revenue,
      sales, amount, price, cost, income, salary), with "none" as a choice (`render_focus_picker`).
- [x] With a focus: "What moves with <focus>" chart (`vl_charts.target_correlation`).
- [x] The focus also drives the map colours, the correlation columns and the compare defaults.

## Charts

- [x] Column information: pick any column; facts about it plus the chart that fits its type:
      distribution (numbers), top categories, counts over time (dates), or a message for
      identifiers and text (`render_column_section`, `get_column_info`).
      Starts on the first column that has a chart.
- [x] Compare: a numeric value grouped by a category or date column, with an aggregation
      (`AGGREGATIONS`); sensible defaults (`_default_value`, `_default_group`); a message when
      the data has no such pair (`render_relationships`).
- [x] Correlation heatmap with 2+ numeric columns; capped at `MAX_HEATMAP_COLUMNS`, keeping the
      columns most related to the focus, with a note saying how many are shown (`_heatmap_columns`).
- [x] Map when latitude/longitude columns are found (`find_coordinates`): points coloured by the
      focus in equal-sized groups (`color_bins`), a
      legend with the real ranges and the count of points without a value (`render_map`).
- [x] Charts are the same Vega-Lite specs as today, interactive (tooltips), same palette.

## Report and sharing

- [x] "Prepare report" then download one self-contained HTML file named `<file>_report.html`, using
      the current focus, group and aggregation (`render_report_download`, `utils/report.py`).
- [x] Share: consent checkbox, then a read-only link on `s.jlbou.dev` for 30 days and a delete link
      shown once; per-client hourly limit and size limits with clear errors (`render_share`,
      `utils/shares.py`).
- [x] Delete page from the delete link: asks before deleting, then says whether it worked
      (`render_delete_page`). Existing delete links (`/app/?delete=…`, `/?delete=…`) keep working.

## Around the tool

- [x] Anonymous usage events, same names and fields: visit, upload, upload_error, report,
      share_created, share_deleted (`utils/usage.py`), counted once per visitor session.
- [x] Privacy link on every page (footer); the privacy page updated for the new retention (an
      analysis is kept in memory until 30 minutes after the last click, never on disk) and for
      cookies (none now).
- [x] Works at phone width (390 px: no sideways scrolling); keyboard usable (skip link, then the
      actions and every control in order); no file names or contents in any log (tested).
- [x] Uploads limited per visitor address, as the bridge did (30 an hour).
- [x] The Airbnb test file (about 8 MB, 15,000 rows) is not slower on the VPS than with Streamlit
      (about 13 s to the first full page).
      Measured 15/12 before keeping results (`web/facts.py`): processing about 10 s in the
      background, page 0.2 s, but every focus or palette change 2.7–3.1 s, types 3.2 s, report
      6.4 s, csv-web 410 MiB. With the summary, quality checks and correlations kept per analysis
      and Altair's schema check skipped, a change does about a quarter of the work (0.82 → 0.22 s
      locally, so expect well under 1 s on the VPS). To measure again after deploying.
      Measured after deploying: changes 1.2–1.5 s, but the first click 4.4 s and a type change
      4.3 s (the whole correlation matrix, every pair ranked again because of missing values).
      Now only the heatmap's pairs are worked out for the first page, the rest in a background
      thread (pandas releases the GIL), unchanged pairs survive a type change, and finished cards
      are kept by their inputs. Locally: first page 2.3 → 0.8 s, change 0.25 s, type 0.6 s,
      going back to an earlier choice or palette 0.03 s.
      On the VPS after that: first page 2.8 s after the 10 s of processing (about 13 s in all,
      as with Streamlit), changes 1.3–1.65 s, type change 2.5 s, csv-web 463 MiB.

## Changes on purpose (from the design, not parity gaps)

- Columns and their types live in a side panel instead of a table in an expander.
- Data quality is written as sentences that say what to check and why, above the charts.
- The focus question is the page heading; download and share are always in the top bar.
- Reloading the page keeps the analysis (for 30 minutes), which Streamlit can't do today.
- The choices (focus, column, comparison) live in the page's address: a reload or a copied link shows the same view.
- Statistics live in the column details card; the table of every numeric column is folded below.
- The visitor picks the chart colours (five two-hue palettes); the report and share links use them too.
- The report downloads in one click (no "Prepare report" step) and shares are made on their own page.
