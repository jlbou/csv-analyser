import pandas as pd
import pytest

from csv_analyzer.utils import chart_helpers as helpers


@pytest.mark.parametrize("start, end, expected", [
    ("2024-01-01", "2024-02-15", "D"),
    ("2023-01-01", "2024-12-31", "M"),
    ("2010-01-01", "2024-12-31", "Y"),
])
def test_choose_frequency(start, end, expected):
    assert helpers.choose_frequency(pd.Series(pd.to_datetime([start, end]))) == expected


@pytest.mark.parametrize("value, expected", [
    (950, "950"), (12_400, "12.4K"), (3_100_000, "3.1M"), (4.73, "4.73"), (20.0, "20"),
])
def test_compact(value, expected):
    assert helpers.compact(value) == expected


def test_compact_with_shared_precision():
    assert [helpers.compact(v, 0) for v in [233.0, 77.9, 74.03]] == ["233", "78", "74"]


def test_spearman_matches_pandas():
    df = pd.DataFrame({"a": [1.0, 2, 3, 4, 5], "b": [1.0, 4, 9, 16, 25], "c": [5.0, 4, 3, 2, 1]})
    ours = helpers.spearman_with(df, "a")
    expected = df.corr(method="spearman")["a"].drop("a")
    pd.testing.assert_series_equal(ours, expected, check_names=False)


def test_color_bins_and_legend():
    values = pd.Series([10.0, 20.0, None, 30.0, 40.0, 50.0])
    colors, legend = helpers.color_bins(values, ["c1", "c2", "c3", "c4", "c5"], "grey")
    assert colors.tolist() == ["c1", "c2", "grey", "c3", "c4", "c5"]
    assert legend[0] == ("c1", 10.0, 10.0) and legend[-1] == ("c5", 50.0, 50.0)


def test_color_bins_with_repeated_values_keeps_equal_groups():
    values = pd.Series([100.0] * 60 + [150.0] * 30 + [900.0] * 10)
    colors, legend = helpers.color_bins(values, ["a", "b", "c", "d", "e"], "grey")
    assert colors.value_counts().tolist() == [20] * 5
    assert legend[-1][2] == 900.0
