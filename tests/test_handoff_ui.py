"""A file dropped on the landing page, opened by the analyzer (Streamlit's test runner)."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from utils.handoff import HandoffStore

APP = Path(__file__).resolve().parents[1] / "app.py"
CSV = "city,price,date\nVigo,10,2024-01-02\nLugo,12,2024-01-03\nVigo,9,2024-01-04\n"


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("HANDOFF_DIR", str(tmp_path))
    return HandoffStore(tmp_path)


def open_app(file_id):
    at = AppTest.from_file(str(APP), default_timeout=120)
    at.query_params["file"] = file_id
    at.run()
    return at


def test_a_dropped_file_is_analyzed_and_deleted(store, tmp_path):
    file_id = store.put(CSV.encode(), "prices.csv")
    at = open_app(file_id)
    assert not at.exception and not at.error
    assert [h.value for h in at.header] == ["prices.csv"]
    assert at.success  # "File loaded..."
    assert list(tmp_path.iterdir()) == []  # taken: nothing waits on the server any more


def test_the_analysis_stays_after_clicking_around(store):
    at = open_app(store.put(CSV.encode(), "prices.csv"))
    [b for b in at.button if b.label.startswith("Prepare")][0].click().run()
    assert not at.exception and [h.value for h in at.header] == ["prices.csv"]
    [b for b in at.button if b.label == "Analyze another file"][0].click().run()
    assert not at.header or at.header[0].value == "Try it yourself"


def test_clicking_around_does_not_lose_the_file(store):
    at = open_app(store.put(CSV.encode(), "prices.csv"))
    [b for b in at.button if b.label.startswith("Prepare")][0].click().run()
    assert not at.warning  # the id is still in the address, but this session already has the file


def test_reloading_the_page_explains_that_the_file_is_gone(store):
    file_id = store.put(CSV.encode(), "prices.csv")
    open_app(file_id)
    reloaded = open_app(file_id)  # F5: a new session, same address
    assert reloaded.warning and "no longer here" in reloaded.warning[0].value
    assert "](/)" in reloaded.warning[0].value  # a way back to the drop zone
    assert not reloaded.exception


def test_an_unknown_link_says_so(store):
    at = open_app("A" * 22)
    assert at.warning and "no longer here" in at.warning[0].value
    assert not at.exception
