import json

import numpy as np
import pandas as pd
import pytest

from csv_analyzer.utils import vl_charts


@pytest.fixture
def df():
    """Typed data unrelated to sales: nothing in the charts may depend on column names."""
    return pd.DataFrame({
        "temperature": pd.array([12.5, 14.0, None, 9.75, 21.0, 18.5], dtype="Float64"),
        "rain_mm": pd.array([0.0, 3.2, 1.1, 0.0, 0.0, 7.4], dtype="Float64"),
        "station": pd.array(["Lleida", "Girona", "Lleida", "Tarragona", "Girona", "Lleida"], dtype="string"),
        "day": pd.to_datetime(["2024-01-01", "2024-01-15", "2024-02-01", "2024-03-10", "2024-05-02", "2024-06-30"]),
    })


def spec(chart) -> dict:
    """Vega-Lite JSON; Altair validates it against the schema on the way."""
    d = chart.to_dict()
    json.dumps(d)  # must be plain JSON, reusable by any frontend
    return d


def rows_sent(d: dict) -> int:
    return sum(len(v) for v in d.get("datasets", {}).values())


def all_charts(df):
    return [
        vl_charts.numeric_distribution(df["temperature"]),
        vl_charts.top_categories(df["station"]),
        vl_charts.counts_over_time(df["day"]),
        vl_charts.numeric_by_category(df, "rain_mm", "station"),
        vl_charts.numeric_over_time(df, "rain_mm", "day"),
        vl_charts.correlation(df),
        vl_charts.target_correlation(df, "rain_mm"),
    ]


def test_every_chart_is_valid_vega_lite(df):
    for chart in all_charts(df):
        d = spec(chart)
        assert d["$schema"].startswith("https://vega.github.io/schema/vega-lite/")


def test_charts_do_not_modify_input(df):
    original = df.copy()
    all_charts(df)
    pd.testing.assert_frame_equal(df, original)


@pytest.mark.parametrize("agg", ["mean", "sum", "median", "count"])
def test_aggregations(df, agg):
    spec(vl_charts.numeric_by_category(df, "rain_mm", "station", agg))
    spec(vl_charts.numeric_over_time(df, "rain_mm", "day", agg))


def test_big_columns_send_aggregated_data_only():
    rng = np.random.default_rng(0)
    n = 20_000
    big = pd.DataFrame({
        "price": pd.array(rng.lognormal(5, 0.8, n), dtype="Float64"),
        "beds": pd.array(rng.integers(1, 8, n).astype(float), dtype="Float64"),
        "district": pd.array(rng.choice([f"d{i}" for i in range(30)], n), dtype="string"),
        "day": pd.to_datetime("2024-01-01") + pd.to_timedelta(rng.integers(0, 700, n), unit="D"),
    })
    for chart in [vl_charts.numeric_distribution(big["price"]), vl_charts.top_categories(big["district"]),
                  vl_charts.numeric_by_category(big, "price", "district"),
                  vl_charts.numeric_over_time(big, "price", "day"), vl_charts.target_correlation(big, "price")]:
        assert rows_sent(spec(chart)) <= 500


def test_long_tail_is_cut_and_reported():
    values = pd.Series([float(v) for v in range(50, 250)] + [11_245.0], name="price")
    d = spec(vl_charts.numeric_distribution(values))
    assert "not drawn" in " ".join(d["title"]["subtitle"] if isinstance(d["title"]["subtitle"], list)
                                   else [d["title"]["subtitle"]])
    hist_data = next(v for v in d["datasets"].values() if v and "start" in v[0])
    assert max(row["end"] for row in hist_data) < 1000


def test_integer_histogram_has_one_bar_per_value():
    d = spec(vl_charts.numeric_distribution(pd.Series([1.0, 2.0, 2.0, 3.0, 3.0, 3.0], name="beds")))
    hist_data = next(v for v in d["datasets"].values() if v and "start" in v[0])
    assert [row["rows"] for row in hist_data] == [1, 2, 3]


def test_top_categories_are_capped():
    many = pd.Series([f"label{i}" for i in range(40)], name="label")
    d = spec(vl_charts.top_categories(many, top_n=10))
    assert rows_sent(d) == 10
    assert "top 10 of 40" in d["title"]["text"]


def test_long_labels_that_shorten_to_the_same_text_stay_distinct():
    prefix = "A very long listing title that keeps going and going "
    labels = pd.Series([prefix + "one"] * 3 + [prefix + "two"] * 2, name="title")
    d = spec(vl_charts.top_categories(labels))
    data = next(iter(d["datasets"].values()))
    assert len({row["short"] for row in data}) == 2


def test_tooltips_are_present(df):
    text = json.dumps(spec(vl_charts.numeric_by_category(df, "rain_mm", "station")))
    assert '"tooltip"' in text


def test_columns_named_like_internal_fields():
    # the heatmap builds a table with fields a, b, r: user columns with those names must still work
    df = pd.DataFrame({"a": [1.0, 2, 3, 4], "b": [2.0, 1, 4, 3], "r": [4.0, 3, 2, 1]})
    spec(vl_charts.correlation(df))
    spec(vl_charts.target_correlation(df, "r"))


def test_every_chart_compiles_with_the_real_vega_lite_engine(df):
    """Schema-valid is not enough: a spec can pass validation and still fail to compile."""
    vlc = pytest.importorskip("vl_convert")
    for chart in all_charts(df):
        vlc.vegalite_to_svg(spec(chart))


def test_heatmap_asks_for_a_frame_that_fits_labels_and_legend():
    df = pd.DataFrame({"a_long_column_name": [1.0, 2, 3, 4], "b": [2.0, 1, 4, 3]})
    d = spec(vl_charts.correlation(df))
    assert d["usermeta"]["pixel_width"] > d["width"] + 100
    assert d["usermeta"]["pixel_height"] > d["height"] + 50


def test_a_period_with_only_missing_values_does_not_break_the_line():
    import pandas as pd
    from csv_analyzer.utils import vl_charts
    df = pd.DataFrame({"when": pd.to_datetime(["2024-01-01", "2024-02-01", "2024-03-01"]),
                       "price": [10.0, None, None]})
    spec = vl_charts.numeric_over_time(df, "price", "when", "mean").to_dict()
    assert spec  # used to fail: the last period's mean was NaN
