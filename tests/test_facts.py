"""Results kept per analysis must be the same as computing them again, and must follow type changes."""
import numpy as np
import pandas as pd
import pytest

from utils.analysis import get_summary
from utils.chart_helpers import spearman_with
from utils.loader import load_csv
from utils.types import ColumnType
from web import facts
from web.store import AnalysisStore


@pytest.fixture
def analysis(tmp_path):
    rng = np.random.default_rng(1)
    n = 300
    df = pd.DataFrame({"price": rng.gamma(3, 40, n), "beds": rng.integers(1, 5, n), "rating": rng.normal(4, 0.5, n),
                       "code": rng.integers(100, 999, n), "city": rng.choice(["a", "b"], n)})
    loaded = load_csv(df.to_csv(index=False).encode())
    store = AnalysisStore(str(tmp_path))
    facts._facts.items.clear()
    return store, store.create(loaded.df, "x.csv", loaded.encoding, loaded.separator)


def test_kept_correlations_match_fresh_ones(analysis):
    store, a = analysis
    kept = facts.facts_for(a)
    numeric = a.df.select_dtypes(include="number")
    pd.testing.assert_series_equal(kept.spearman_with("price"), spearman_with(numeric, "price"))
    pd.testing.assert_frame_equal(kept.spearman_matrix(), numeric.astype(float).corr(method="spearman"))
    assert kept.summary["Number of duplicated"] == get_summary(a.df)["Number of duplicated"]


def test_same_object_until_a_type_changes(analysis):
    store, a = analysis
    first = facts.facts_for(store.get(a.id))
    assert facts.facts_for(store.get(a.id)) is first
    assert a.types["beds"] is ColumnType.NUMERIC
    changed, _ = store.set_types(a.id, {"beds": ColumnType.CATEGORICAL})
    after = facts.facts_for(changed)
    assert after is not first
    assert "beds" in first.spearman_matrix().columns
    assert "beds" not in after.spearman_matrix().columns


def test_only_a_few_analyses_are_kept(analysis):
    store, a = analysis
    for i in range(facts.MAX_ANALYSES + 2):
        facts._facts.put((f"other{i}", ()), object())
    assert len(facts._facts.items) == facts.MAX_ANALYSES
