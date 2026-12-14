"""The share flow through the real app (Streamlit's test runner, no browser)."""
import pytest
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "app.py"


@pytest.fixture
def shares_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("SHARES_DIR", str(tmp_path))
    return tmp_path


def _app():
    at = AppTest.from_file(str(APP), default_timeout=120)
    at.run()
    return at


def test_no_share_box_without_a_shares_folder(monkeypatch):
    monkeypatch.delenv("SHARES_DIR", raising=False)
    at = _app()
    [b for b in at.button if b.label.startswith("Prepare")][0].click().run()
    assert not [e for e in at.expander if e.label == "Share this report"]


def test_create_and_delete_a_share_link(shares_dir):
    at = _app()
    [b for b in at.button if b.label.startswith("Prepare")][0].click().run()
    create = [b for b in at.button if b.label == "Create link"][0]
    assert create.disabled  # consent first
    [c for c in at.checkbox if c.label.startswith("I understand")][0].check().run()
    [b for b in at.button if b.label == "Create link"][0].click().run()
    assert not at.exception and not at.error

    published = list((shares_dir / "public").glob("*.html"))
    assert len(published) == 1
    assert "Analyze your own CSV" in published[0].read_text(encoding="utf-8")
    codes = [c.value for c in at.code]
    share_url = next(c for c in codes if "/?delete=" not in c)
    delete_url = next(c for c in codes if "/?delete=" in c)
    share_id = share_url.rsplit("/", 1)[1]
    assert share_id == published[0].stem

    query = dict(part.split("=", 1) for part in delete_url.split("?", 1)[1].split("&"))
    page = AppTest.from_file(str(APP), default_timeout=120)
    page.query_params["delete"] = query["delete"]
    page.query_params["key"] = query["key"]
    page.run()
    assert list((shares_dir / "public").glob("*.html"))  # opening the page deletes nothing
    page.button[0].click().run()
    assert page.success and not list((shares_dir / "public").glob("*.html"))


def test_delete_page_with_a_wrong_key(shares_dir):
    page = AppTest.from_file(str(APP), default_timeout=120)
    page.query_params["delete"] = "A" * 22
    page.query_params["key"] = "nope"
    page.run()
    page.button[0].click().run()
    assert page.error and not page.success
