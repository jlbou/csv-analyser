import matplotlib

matplotlib.use("Agg")  # no window needed to draw figures in tests

import matplotlib.pyplot as plt
import pandas as pd
import pytest

from utils import charts
from utils.loader import load_csv
from utils.types import apply_types, infer_column_types


@pytest.fixture
def df():
    """Typed data unrelated to sales: nothing in the charts may depend on column names."""
    return pd.DataFrame({
        "temperature": pd.array([12.5, 14.0, None, 9.75, 21.0, 18.5], dtype="Float64"),
        "rain_mm": pd.array([0.0, 3.2, 1.1, 0.0, 0.0, 7.4], dtype="Float64"),
        "station": pd.array(["Lleida", "Girona", "Lleida", "Tarragona", "Girona", "Lleida"], dtype="string"),
        "day": pd.to_datetime(["2024-01-01", "2024-01-15", "2024-02-01", "2024-03-10", "2024-05-02", "2024-06-30"]),
    })


def draw(fn, *args, **kwargs):
    fig = fn(*args, **kwargs)
    assert fig.axes, "the figure has no axes"
    plt.close(fig)


def test_single_column_charts(df):
    draw(charts.plot_numeric_distribution, df["temperature"])
    draw(charts.plot_top_categories, df["station"])
    draw(charts.plot_counts_over_time, df["day"])


@pytest.mark.parametrize("agg", list(charts.AGGREGATIONS))
def test_relationship_charts(df, agg):
    draw(charts.plot_numeric_by_category, df, "rain_mm", "station", agg)
    draw(charts.plot_numeric_over_time, df, "rain_mm", "day", agg)


def test_correlation(df):
    draw(charts.plot_correlation, df)
    draw(charts.plot_target_correlation, df, "rain_mm")


def test_charts_do_not_modify_input(df):
    original = df.copy()
    for fn, args in [
        (charts.plot_numeric_distribution, (df["temperature"],)),
        (charts.plot_top_categories, (df["station"],)),
        (charts.plot_counts_over_time, (df["day"],)),
        (charts.plot_numeric_by_category, (df, "rain_mm", "station")),
        (charts.plot_numeric_over_time, (df, "rain_mm", "day")),
        (charts.plot_correlation, (df,)),
        (charts.plot_target_correlation, (df, "temperature")),
    ]:
        draw(fn, *args)
    pd.testing.assert_frame_equal(df, original)


def test_top_categories_are_capped():
    many = pd.Series([f"label{i}" for i in range(40)], name="label")
    fig = charts.plot_top_categories(many, top_n=10)
    assert len(fig.axes[0].patches) == 10
    assert "top 10 of 40" in fig.axes[0].get_title(loc="left")
    plt.close(fig)


@pytest.mark.parametrize("start, end, expected", [
    ("2024-01-01", "2024-02-15", "D"),
    ("2023-01-01", "2024-12-31", "M"),
    ("2010-01-01", "2024-12-31", "Y"),
])
def test_choose_frequency(start, end, expected):
    assert charts.choose_frequency(pd.Series(pd.to_datetime([start, end]))) == expected


def test_demo_dataset_end_to_end():
    raw = load_csv("data/clients_purchases.csv").df
    df, failed = apply_types(raw, infer_column_types(raw))
    assert failed == {}
    draw(charts.plot_numeric_by_category, df, "total_purchase", "category")
    draw(charts.plot_numeric_over_time, df, "total_purchase", "purchase_date")


def test_color_bins_and_legend():
    values = pd.Series([10.0, 20.0, None, 30.0, 40.0, 50.0])
    colors, legend = charts.color_bins(values, ["c1", "c2", "c3", "c4", "c5"], "grey")
    assert colors.tolist() == ["c1", "c2", "grey", "c3", "c4", "c5"]
    assert legend[0] == ("c1", 10.0, 10.0) and legend[-1] == ("c5", 50.0, 50.0)


def test_color_bins_with_repeated_values_keeps_equal_groups():
    values = pd.Series([100.0] * 60 + [150.0] * 30 + [900.0] * 10)
    colors, legend = charts.color_bins(values, ["a", "b", "c", "d", "e"], "grey")
    assert colors.value_counts().tolist() == [20] * 5
    assert legend[-1][2] == 900.0


def test_labels_of_one_chart_share_precision():
    from utils.charts import _shared_decimals, compact
    values = [233.0, 77.9, 74.03]
    d = _shared_decimals(values)
    assert [compact(v, d) for v in values] == ["233", "78", "74"]
    assert _shared_decimals([4.73, 3.1]) == 2


def test_integer_histogram_has_one_bar_per_value():
    fig = charts.plot_numeric_distribution(pd.Series([1.0, 2.0, 2.0, 3.0, 3.0, 3.0], name="beds"))
    assert len(fig.axes[0].patches) == 3
    plt.close(fig)


def test_long_tail_is_cut_and_reported():
    values = pd.Series([float(v) for v in range(50, 250)] + [11_245.0], name="price")
    fig = charts.plot_numeric_distribution(values)
    subtitle = " ".join(t.get_text() for t in fig.axes[0].texts)
    assert "not drawn" in subtitle and "max 11.2K" in subtitle
    assert fig.axes[0].get_xlim()[1] < 1000
    plt.close(fig)
