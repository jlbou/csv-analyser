"""Results kept per analysis must be the same as computing them again, and must follow type changes."""
import numpy as np
import pandas as pd
import pytest

from csv_analyzer.utils.analysis import get_summary
from csv_analyzer.utils.chart_helpers import spearman_with
from csv_analyzer.utils.loader import load_csv
from csv_analyzer.utils.types import ColumnType
from csv_analyzer.web import facts
from csv_analyzer.web.store import AnalysisStore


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
    shown = list(numeric.columns)
    pd.testing.assert_frame_equal(kept.spearman_matrix(shown), numeric.astype(float).corr(method="spearman"),
                                  check_exact=False, atol=1e-12)
    pd.testing.assert_frame_equal(kept.spearman_matrix(shown[:2]), numeric[shown[:2]].astype(float).corr(method="spearman"),
                                  check_exact=False, atol=1e-12)
    assert kept.summary["Number of duplicated"] == get_summary(a.df)["Number of duplicated"]


def test_same_object_until_a_type_changes(analysis):
    store, a = analysis
    first = facts.facts_for(store.get(a.id))
    assert facts.facts_for(store.get(a.id)) is first
    assert a.types["beds"] is ColumnType.NUMERIC
    changed, _ = store.set_types(a.id, {"beds": ColumnType.CATEGORICAL})
    after = facts.facts_for(changed)
    assert after is not first
    assert "beds" in first.spearman_with("price").index
    assert "beds" not in after.spearman_with("price").index


def test_only_a_few_analyses_are_kept(analysis):
    store, a = analysis
    for i in range(facts.MAX_ANALYSES + 2):
        facts._facts.put((f"other{i}", ()), object())
    assert len(facts._facts.items) == facts.MAX_ANALYSES


def test_a_coordinate_as_main_column_with_many_numbers(tmp_path):
    """Latitude is left out of the heatmap; choosing it as the main column used to fail."""
    from csv_analyzer.web import charts, views
    from csv_analyzer.web.strings import translator

    rng = np.random.default_rng(2)
    n = 400
    df = pd.DataFrame({"latitude": rng.uniform(41.35, 41.44, n), "longitude": rng.uniform(2.1, 2.2, n),
                       **{f"n{i}": rng.normal(size=n) for i in range(20)}})
    loaded = load_csv(df.to_csv(index=False).encode())
    store = AnalysisStore(str(tmp_path))
    a = store.create(loaded.df, "x.csv", loaded.encoding, loaded.separator)
    for kept in (True, False):  # with and without the kept results
        facts._facts.items.clear()
        if not kept:
            from csv_analyzer.utils.choices import heatmap_columns
            numeric = [c for c in a.df.columns if c.startswith("n")]
            assert len(heatmap_columns(a.df, numeric, "latitude")) == 15
        context = views.page_context(store.get(a.id), translator(), view=charts.View(focus="latitude"))
        assert context["correlation_card"] is not None


def test_cards_are_reused_only_when_their_inputs_match(analysis):
    from csv_analyzer.web import charts, views
    from csv_analyzer.web.strings import translator

    store, a = analysis
    t = translator()
    first = views.page_context(store.get(a.id), t, view=charts.View(focus="price", column="beds"))
    other_focus = views.page_context(store.get(a.id), t, view=charts.View(focus="rating", column="beds"))
    assert other_focus["column_card"] is first["column_card"]      # the focus doesn't change it (with a column chosen)
    assert other_focus["focus_card"] is not first["focus_card"]
    other_palette = views.page_context(store.get(a.id), t, view=charts.View(focus="price", column="beds", palette="teal"))
    assert other_palette["focus_card"] is not first["focus_card"]  # colours are part of the card
    back = views.page_context(store.get(a.id), t, view=charts.View(focus="price", column="beds"))
    assert back["focus_card"] is first["focus_card"]


def test_after_a_type_change_the_matrix_equals_a_fresh_one(tmp_path):
    rng = np.random.default_rng(4)
    n = 300
    df = pd.DataFrame({"price": rng.gamma(3, 40, n), "beds": rng.integers(1, 5, n),
                       "rating": np.where(rng.random(n) < 0.3, np.nan, rng.normal(4, 0.5, n)),
                       "reviews": np.where(rng.random(n) < 0.2, np.nan, rng.integers(0, 300, n))})
    loaded = load_csv(df.to_csv(index=False).encode())
    store = AnalysisStore(str(tmp_path))
    facts._facts.items.clear()
    a = store.create(loaded.df, "x.csv", loaded.encoding, loaded.separator)
    everything = list(a.df.columns)
    facts.facts_for(store.get(a.id)).spearman_matrix(everything)
    for change in ({"beds": ColumnType.CATEGORICAL}, {"beds": ColumnType.NUMERIC}):
        changed, _ = store.set_types(a.id, change)
        kept = facts.facts_for(changed).spearman_matrix(everything)
        fresh = changed.df.select_dtypes(include="number").astype(float).corr(method="spearman")
        pd.testing.assert_frame_equal(kept, fresh, check_exact=False, atol=1e-12)


def test_a_few_new_columns_are_worked_out_pair_by_pair_with_the_same_result():
    rng = np.random.default_rng(5)
    n = 200
    df = pd.DataFrame({f"c{i}": np.where(rng.random(n) < 0.25, np.nan, rng.integers(0, 6, n)).astype(float)
                       for i in range(8)})
    df["const"] = 1.0
    kept = facts.Facts(df, {})
    kept.spearman_matrix(list(df.columns[:7]))  # most pairs new: one call
    columns = list(df.columns)                   # then only the pairs of c7 and const
    pd.testing.assert_frame_equal(kept.spearman_matrix(columns), df.corr(method="spearman"),
                                  check_exact=False, atol=1e-12)


def test_the_background_warm_up_fills_every_pair_with_the_same_values():
    rng = np.random.default_rng(6)
    n = 200
    df = pd.DataFrame({f"c{i}": np.where(rng.random(n) < 0.2, np.nan, rng.normal(size=n)) for i in range(6)})
    kept = facts.Facts(df, {})
    kept.spearman_matrix(["c0", "c1"])
    for _ in range(200):  # the warm-up runs in its own thread
        if len(kept._pairs) == 21:
            break
        import time
        time.sleep(0.01)
    pd.testing.assert_frame_equal(kept.spearman_matrix(list(df.columns)), df.corr(method="spearman"),
                                  check_exact=False, atol=1e-12)
