# Changelog

All notable changes to this project. Versions follow [semantic versioning](https://semver.org).

## 0.1.0 — 2026-12-16

The first version that can be installed and run on your own computer.

- `csv-checkup` (also `csv-analyzer`): opens the analyzer in your browser, running on this computer only (files up to 500 MB, nothing sent anywhere, analyses deleted when it stops).
- `csv-checkup report FILE`: writes the self-contained HTML report without opening anything (`--focus`, `--group`, `--agg`, `--palette`, `-o`).
- The analyzer is a FastAPI app with server-rendered pages; it replaced the earlier Streamlit version ([ADR-0003](docs/adr/0003-replace-streamlit-with-server-rendered-pages.md)).
- Separator, encoding and column types detected for you, including European number formats, prices with currency symbols, day-first dates and codes with leading zeros.
- Data quality checks, a focus column with what moves with it, comparisons by group, correlation, maps for latitude/longitude, five colour-blind-checked palettes.
