import re

from csv_analyzer.web.app import SAMPLE
import pandas as pd
import pytest

from csv_analyzer.utils.report import ReportOptions, build_report
from csv_analyzer.utils.types import ColumnType


@pytest.fixture
def data():
    n = 40
    df = pd.DataFrame({
        "email": pd.array([f"person{i}@example.com" for i in range(n)], dtype="string"),
        "station": pd.array(["Lleida", "Girona", "Reus", "Vic"] * (n // 4), dtype="string"),
        "temperature": pd.array([10.0 + i % 7 for i in range(n)], dtype="Float64"),
        "rain_mm": pd.array([float(i % 5) for i in range(n)], dtype="Float64"),
        "day": pd.date_range("2024-01-01", periods=n, freq="7D"),
        "lat": pd.array([41.0 + i / 100 for i in range(n)], dtype="Float64"),
        "lon": pd.array([2.0 + i / 100 for i in range(n)], dtype="Float64"),
    })
    types = {"email": ColumnType.IDENTIFIER, "station": ColumnType.CATEGORICAL,
             "temperature": ColumnType.NUMERIC, "rain_mm": ColumnType.NUMERIC,
             "day": ColumnType.DATETIME, "lat": ColumnType.NUMERIC, "lon": ColumnType.NUMERIC}
    return df, types


def test_report_is_a_complete_self_contained_page(data):
    df, types = data
    html = build_report(df, types, ReportOptions(file_name="weather.csv", focus="temperature",
                                                 group="station", coordinates=("lat", "lon")))
    assert html.startswith("<!DOCTYPE html>")
    for section in ["Data quality", "Columns", "Statistics", "Map", "Correlation", "Columns one by one"]:
        assert section in html
    assert html.count("class='vl'") >= 5          # interactive chart placeholders
    assert "vegaEmbed" in html and "Leaflet 1.9.4" in html
    # no code, styles or images loaded from outside (only map tiles, by Leaflet at runtime)
    assert not re.search(r"""<(script|img)[^>]+src=['"]https?://""", html)
    assert not re.search(r"""<link[^>]+href=['"]https?://""", html)
    assert 'id="report-map"' in html


def test_identifier_values_never_appear(data):
    df, types = data
    html = build_report(df, types, ReportOptions(focus="temperature"))
    assert "@example.com" not in html


def test_column_names_and_labels_are_escaped():
    df = pd.DataFrame({
        "<script>alert(1)</script>": pd.array(["<b>x</b>", "y", "<b>x</b>"], dtype="string"),
        "value": pd.array([1.0, 2.0, 3.0], dtype="Float64"),
    })
    types = {df.columns[0]: ColumnType.CATEGORICAL, "value": ColumnType.NUMERIC}
    html = build_report(df, types, ReportOptions(file_name="<img src=x onerror=alert(1)>.csv"))
    assert "<script>alert(1)</script>" not in html
    assert "<img src=x" not in html
    assert "&lt;script&gt;" in html


def test_report_without_focus_or_numbers():
    df = pd.DataFrame({"label": pd.array(["a", "b", "a", "c"], dtype="string")})
    html = build_report(df, {"label": ColumnType.CATEGORICAL}, ReportOptions())
    assert "Statistics" not in html and "Correlation" not in html
    assert "Columns one by one" in html


def test_demo_dataset_report():
    from csv_analyzer.utils.loader import load_csv
    from csv_analyzer.utils.types import apply_types, infer_column_types
    raw = load_csv(SAMPLE).df
    types = infer_column_types(raw)
    df, _ = apply_types(raw, types)
    html = build_report(df, types, ReportOptions(file_name="clients_purchases.csv",
                                                 focus="total_purchase", group="category"))
    assert "12 of" in html and "most related to total_purchase first" in html
    assert "@example" not in html  # emails are identifiers


def test_chart_selection_skips_useless_columns():
    from csv_analyzer.utils.report import _chart_worthy_columns
    n = 200
    df = pd.DataFrame({
        "price": pd.array([float(i) for i in range(n)], dtype="Float64"),
        "beds": pd.array([float(i // 50 + (i * 13) % 3) for i in range(n)], dtype="Float64"),  # related, not a copy
        "noise": pd.array([float((i * 7919) % 13) for i in range(n)], dtype="Float64"),
        "title": pd.array([f"flat {i}" for i in range(n)], dtype="string"),      # too many labels
        "room": pd.array(["private", "entire"] * (n // 2), dtype="string"),
        "scraped": pd.to_datetime(["2026-09-17"] * n),                           # one date
    })
    types = {"price": ColumnType.NUMERIC, "beds": ColumnType.NUMERIC, "noise": ColumnType.NUMERIC,
             "title": ColumnType.CATEGORICAL, "room": ColumnType.CATEGORICAL, "scraped": ColumnType.DATETIME}
    chosen = _chart_worthy_columns(df, types, focus="price")
    assert chosen[0] == "price" and chosen[1] == "beds"   # focus, then the most related column
    assert "title" not in chosen and "scraped" not in chosen
    assert "room" in chosen


def test_long_tables_are_folded(data):
    df, types = data
    wide = pd.concat([df] + [df[["temperature"]].rename(columns={"temperature": f"t{i}"}) for i in range(20)], axis=1)
    wide_types = {**types, **{f"t{i}": ColumnType.NUMERIC for i in range(20)}}
    html = build_report(wide, wide_types, ReportOptions())
    assert "<details><summary>Show" in html


def test_no_chart_libraries_when_there_are_no_charts():
    df = pd.DataFrame({"id": pd.array(["a1", "a2", "a3"], dtype="string")})
    html = build_report(df, {"id": ColumnType.IDENTIFIER}, ReportOptions())
    assert "vegaEmbed" not in html


def test_chart_specs_are_escaped_into_an_attribute():
    df = pd.DataFrame({"x</div><script>alert(1)</script>": pd.array([1.0, 2.0, 3.0], dtype="Float64")})
    types = {df.columns[0]: ColumnType.NUMERIC}
    html = build_report(df, types, ReportOptions())
    assert "<script>alert(1)" not in html
    assert "data-spec='" in html


def test_no_map_without_coordinates(data):
    df, types = data
    html = build_report(df, types, ReportOptions(focus="temperature"))
    assert "report-map" not in html and "Leaflet" not in html


def test_map_data_cannot_break_out_of_the_script():
    n = 30
    evil = "</script><img src=x onerror=alert(1)>"
    df = pd.DataFrame({
        "lat": pd.array([41.0 + i / 100 for i in range(n)], dtype="Float64"),
        "lon": pd.array([2.0 + i / 100 for i in range(n)], dtype="Float64"),
        evil: pd.array([float(i) for i in range(n)], dtype="Float64"),
    })
    types = {c: ColumnType.NUMERIC for c in df.columns}
    html = build_report(df, types, ReportOptions(focus=evil, coordinates=("lat", "lon")))
    assert evil not in html
    assert "<img src=x" not in html
    # only our own scripts: Leaflet + map setup, and Vega x4 (with the interpreter) + chart drawing
    assert html.count("</script>") == 7


def test_map_points_are_sampled(data, monkeypatch):
    import csv_analyzer.utils.report as report
    monkeypatch.setattr(report, "MAX_MAP_POINTS", 10)
    df, types = data
    html = build_report(df, types, ReportOptions(focus="temperature", coordinates=("lat", "lon")))
    assert "random sample of 10 of 40 points" in html


def test_map_uses_keyless_esri_tiles_with_credits(data):
    df, types = data
    html = build_report(df, types, ReportOptions(focus="temperature", coordinates=("lat", "lon")))
    assert "World_Light_Gray_Base" in html and "World_Light_Gray_Reference" in html
    assert "cartocdn" not in html  # needs an API key: the map showed "API KEY REQUIRED"
    assert "Sources: Esri" in html and "OpenStreetMap" in html


def test_near_duplicate_columns_get_one_chart():
    from csv_analyzer.utils.report import _chart_worthy_columns
    n = 100
    base = [float(i % 37) for i in range(n)]
    df = pd.DataFrame({
        "price": pd.array(base, dtype="Float64"),
        "price_quote": pd.array([v * 1.21 for v in base], dtype="Float64"),          # same idea, another unit
        "nights": pd.array([float((i * 7) % 11) for i in range(n)], dtype="Float64"),
        "min_nights": pd.array([float((i * 7) % 11) for i in range(n)], dtype="Float64"),  # exact copy
    })
    types = {c: ColumnType.NUMERIC for c in df.columns}
    chosen = _chart_worthy_columns(df, types, focus="price")
    assert "price_quote" not in chosen
    assert ("nights" in chosen) != ("min_nights" in chosen)


def test_share_header_adds_banner_and_privacy_tags():
    from datetime import datetime, timezone
    from csv_analyzer.utils.report import add_share_header
    html = "<!DOCTYPE html><html><head><title>x</title></head><body><main>r</main></body></html>"
    shared = add_share_header(html, datetime(2027, 1, 13, tzinfo=timezone.utc), "https://csv.example/?a=1&b=2")
    assert '<meta name="robots" content="noindex">' in shared
    assert '<meta name="referrer" content="no-referrer">' in shared
    assert "expires on 13 January 2027" in shared
    assert "Analyze your own CSV" in shared
    assert "?a=1&amp;b=2" in shared  # the app address is escaped like any other text
    assert shared.index("class='shared'") < shared.index("<main>")


def test_report_looks_like_the_analyzer(data):
    df, types = data
    html = build_report(df, types, ReportOptions(file_name="weather.csv", focus="temperature"))
    assert "@font-face{font-family:'Schibsted Grotesk'" in html and "data:font/woff2;base64," in html
    assert "class='checks" in html and "class='card'" in html and "class=\"bar\"" in html
    assert "What explains temperature" in html


def test_empty_columns_are_said_once():
    import numpy as np
    from csv_analyzer.utils.quality import issue_sentences, quality_report
    df = pd.DataFrame({"a": [1.0, 2.0, 3.0], **{f"e{i}": [np.nan] * 3 for i in range(10)}})
    types = {c: ColumnType.NUMERIC for c in df.columns}
    sentences = issue_sentences(quality_report(df, types), duplicates=2)
    assert sentences[0] == (None, "2 duplicated rows.")
    assert sentences[1][0] is None and sentences[1][1].startswith("10 empty columns, with no value at all: e0, e1")
    assert sentences[1][1].endswith("and 2 more.") and len(sentences) == 2



def test_empty_columns_are_named_under_the_table_not_listed_in_it(data):
    df, types = data
    for name in ("license", "calendar_updated", "neighbourhood_group"):
        df[name] = pd.array([pd.NA] * len(df), dtype="string")
        types[name] = ColumnType.CATEGORICAL
    html = build_report(df, types, ReportOptions(file_name="listings.csv"))
    assert "3 empty columns are left out of the table: license, calendar_updated, neighbourhood_group." in html
    assert "<td>license</td>" not in html and "<td>station</td>" in html


def test_a_single_empty_column_stays_in_the_table(data):
    df, types = data
    df["license"] = pd.array([pd.NA] * len(df), dtype="string")
    types["license"] = ColumnType.CATEGORICAL
    html = build_report(df, types, ReportOptions(file_name="listings.csv"))
    assert "<td>license</td>" in html and "left out of the table" not in html
