import numpy as np
import pandas as pd

from csv_analyzer.utils.quality import extreme_values, quality_report
from csv_analyzer.utils.types import ColumnType


def report_for(df, types):
    return quality_report(df, types).set_index("column")["issues"].to_dict()


def test_clean_data_has_no_issues():
    df = pd.DataFrame({"x": [1.0, 2.0, 3.0], "label": ["a", "b", "a"]})
    assert quality_report(df, {"x": ColumnType.NUMERIC, "label": ColumnType.CATEGORICAL}).empty


def test_empty_constant_and_missing_columns():
    df = pd.DataFrame({
        "empty": [None, None, None, None],
        "constant": ["same", "same", "same", "same"],
        "mostly_empty": [1.0, None, None, None],
        "some_missing": ["a", "b", None, "c"],
    })
    types = {c: ColumnType.CATEGORICAL for c in df.columns}
    issues = report_for(df, types)
    assert issues["empty"] == "empty"
    assert "constant" in issues["constant"]
    assert "mostly empty" in issues["mostly_empty"]
    assert issues["some_missing"] == "25.0% missing"


def test_extreme_price_is_flagged():
    rng = np.random.default_rng(0)
    prices = pd.Series(np.append(rng.uniform(50, 300, 500), 11_245.0))
    issues = extreme_values(prices)
    assert len(issues) == 1 and "11,245" in issues[0]


def test_skewed_but_legitimate_data_is_not_flagged():
    # review counts: long right tail, but nothing that breaks the scale
    counts = pd.Series(np.random.default_rng(1).exponential(30, 2000).round())
    assert extreme_values(counts) == []


def test_zero_in_positive_column():
    scores = pd.Series([4.5, 4.8, 5.0, 4.2] * 50 + [0.0])
    assert any("zero" in i for i in extreme_values(scores))


def test_too_few_rows_are_not_judged():
    assert extreme_values(pd.Series([1.0, 2.0, 1000.0])) == []
