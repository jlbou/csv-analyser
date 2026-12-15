import pandas as pd
import pytest

from csv_analyzer.utils.analysis import get_summary, get_column_info


@pytest.fixture
def df():
    return pd.DataFrame({
        "age": [20, 30, 30, None],
        "city": ["Barcelona", "Girona", "Lleida", "Girona"],
    })


def test_summary_counts(df):
    summary = get_summary(df)
    assert summary["Number of rows"] == 4
    assert summary["Number of columns"] == 2
    assert summary["Number of duplicated"] == 0


def test_summary_detects_duplicates():
    dup = pd.DataFrame({"a": [1, 1, 2], "b": ["x", "x", "y"]})
    assert get_summary(dup)["Number of duplicated"] == 1


def test_summary_only_lists_columns_with_missing_values(df):
    assert get_summary(df)["Number of missing values"] == {"age": 1}


def test_column_info_numeric(df):
    info = get_column_info(df, "age")
    assert info["Unique values"] == 2
    assert info["Mode"] == 30
    assert "Mean" in info


def test_column_info_text_has_no_mean(df):
    info = get_column_info(df, "city")
    assert "Mean" not in info
    assert info["Most frequent values"]["Girona"] == 2
