"""The new analyzer (web/): storage between clicks and the first pages."""
import gzip
import json
import os
import re

import pytest
from fastapi.testclient import TestClient

from utils.loader import load_csv
from utils.types import ColumnType
from web.app import SAMPLE, create_app
from web.store import AnalysisStore
from web.strings import STRINGS, translator
from web.views import STAT_ROWS, page_context

# 21 rows: one price that isn't a number still leaves the column numeric (95% rule).
ROWS = [("Vigo" if i % 2 else "Lugo", f"{10 + i},5", f"2024-01-{i + 1:02d}") for i in range(20)]
CSV = ("city;price;when\n" + "".join(";".join(row) + "\n" for row in ROWS)
       + "Vigo;x;2024-01-21\n").encode()


class Clock:
    def __init__(self, now=1_000_000.0):
        self.now = now

    def __call__(self):
        return self.now


@pytest.fixture
def store(tmp_path):
    return AnalysisStore(tmp_path)


@pytest.fixture
def client(store):
    with TestClient(create_app(store), follow_redirects=False) as c:
        yield c


def create(store, content=CSV, name="prices.csv"):
    loaded = load_csv(content)
    return store.create(loaded.df, name, loaded.encoding, loaded.separator)


# ---------------------------------------------------------------- store

def test_an_analysis_survives_between_requests(store):
    created = create(store)
    again = store.get(created.id)
    assert again.name == "prices.csv" and again.separator == ";"
    assert again.types["price"] is ColumnType.NUMERIC
    assert list(again.df.columns) == ["city", "price", "when"]
    assert again.df["price"].tolist()[:2] == [10.5, 11.5]  # decimal comma understood


def test_changing_a_type_converts_the_original_text_again(store):
    created = create(store)
    changed = store.set_types(created.id, {"price": ColumnType.CATEGORICAL})
    assert changed.df["price"].tolist()[:2] == ["10,5", "11,5"]
    back = store.set_types(created.id, {"price": ColumnType.NUMERIC})
    assert back.df["price"].tolist()[:2] == [10.5, 11.5]
    assert store.get(created.id).types["price"] is ColumnType.NUMERIC


def test_an_analysis_expires_after_being_idle(tmp_path):
    clock = Clock()
    store = AnalysisStore(tmp_path, ttl=1800, clock=clock)
    created = create(store)
    meta = tmp_path / created.id / "meta.json"
    clock.now = meta.stat().st_mtime + 1700
    assert store.get(created.id) is not None  # a click: the idle time starts again
    clock.now = meta.stat().st_mtime + 1801
    assert store.get(created.id) is None
    assert not (tmp_path / created.id).exists()


def test_purge_removes_idle_analyses_only(tmp_path):
    clock = Clock()
    store = AnalysisStore(tmp_path, ttl=1800, clock=clock)
    old, new = create(store), create(store)
    os.utime(tmp_path / old.id / "meta.json", (clock.now - 2000, clock.now - 2000))
    os.utime(tmp_path / new.id / "meta.json", (clock.now, clock.now))
    assert store.purge() == 1
    assert store.get(old.id) is None and store.get(new.id) is not None


@pytest.mark.parametrize("bad", ["", "nope", "../../etc", "A" * 21 + ".", None])
def test_malformed_ids_find_nothing(store, bad):
    assert store.get(bad) is None and store.set_types(bad, {}) is None


def test_nothing_is_written_outside_the_store(store, tmp_path):
    create(store)
    assert {p.name for p in tmp_path.iterdir() for p in p.iterdir()} == {"raw.parquet", "typed.parquet", "meta.json"}
    assert json.loads(next(tmp_path.glob("*/meta.json")).read_text(encoding="utf-8"))["name"] == "prices.csv"


# ---------------------------------------------------------------- what the page shows

def test_page_context_reports_failures_quality_and_statistics(store):
    context = page_context(create(store), translator())
    assert context["failed"] == ["1 value in price could not be read as a number and was left empty."]
    assert context["separator"] == "“;”"
    assert ("Rows", "21") in context["metrics"]
    assert [row["column"] for row in context["stats"]["rows"]] == ["price"]
    assert any(issue.column == "price" and "missing" in issue.text for issue in context["issues"])


def test_every_template_key_exists():
    keys = set()
    for path in (SAMPLE.parents[1] / "web" / "templates").glob("*.html"):
        keys |= set(re.findall(r't\("([a-z0-9_.%-]+)"', path.read_text(encoding="utf-8")))
    keys = {k for k in keys if not k.endswith(".")}  # prefixes completed in the template
    keys |= {f"stats.{s}" for s in STAT_ROWS} | {f"type.{t.value}" for t in ColumnType}
    assert keys and keys <= set(STRINGS["en"])


# ---------------------------------------------------------------- pages

def test_upload_page_is_not_indexed(client):
    html = client.get("/beta/").text
    assert '<meta name="robots" content="noindex">' in html
    assert 'action="/beta/analyses"' in html and 'enctype="multipart/form-data"' in html


def test_uploading_a_file_opens_its_analysis(client):
    response = client.post("/beta/analyses", files={"file": ("prices.csv", CSV, "text/csv")})
    assert response.status_code == 303
    page = client.get(response.headers["location"])
    assert page.status_code == 200
    assert "prices.csv" in page.text and "21 rows, 3 columns" in page.text
    assert "could not be read as a number" in page.text


def test_a_compressed_file_works(client):
    response = client.post("/beta/analyses", files={"file": ("p.csv.gz", gzip.compress(CSV), "application/gzip")})
    assert response.status_code == 303


def test_the_sample_opens_without_uploading(client):
    response = client.post("/beta/sample")
    page = client.get(response.headers["location"])
    assert "clients_purchases.csv" in page.text and "500 rows, 19 columns" in page.text
    assert "<b>rating</b>: 30.0% missing" in page.text


@pytest.mark.parametrize("files,status,message", [
    ({"file": ("photo.png", b"\x89PNG", "image/png")}, 422, "Only .csv"),
    ({"file": ("empty.csv", b"", "text/csv")}, 422, "This file can"),
    ({"file": ("bin.csv", b"\x00\x01\x02", "text/csv")}, 422, "This file can"),
    ({}, 422, "No file arrived"),
])
def test_bad_files_get_a_clear_message(client, files, status, message):
    response = client.post("/beta/analyses", files=files or {"other": ("a", b"", "text/plain")})
    assert response.status_code == status and message in response.text


def test_a_file_over_the_limit_is_refused(client):
    big = b"a\n" + b"1\n" * (15 * 1024 * 1024 + 1)  # just over 30 MB
    response = client.post("/beta/analyses", files={"file": ("big.csv", big, "text/csv")})
    assert response.status_code == 413 and "larger than 30 MB" in response.text


def test_an_unknown_or_expired_analysis_says_so(client):
    response = client.get("/beta/a/" + "A" * 22)
    assert response.status_code == 404 and "no longer here" in response.text


def test_too_many_files_at_once_are_turned_away(store):
    with TestClient(create_app(store, max_reads=0), follow_redirects=False) as client:
        response = client.post("/beta/sample")
    assert response.status_code == 503 and "Try again in a minute" in response.text


def test_the_page_escapes_names_from_the_file(client):
    evil = b'<script>alert(1)</script>;b\n1;2\n'
    response = client.post("/beta/analyses", files={"file": ("<img src=x>.csv", evil, "text/csv")})
    page = client.get(response.headers["location"]).text
    assert "<script>alert(1)</script>" not in page and "<img src=x>" not in page


def test_each_step_is_timed_without_logging_names(client, caplog):
    import logging
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    response = client.post("/beta/analyses", files={"file": ("secret-name.csv", CSV, "text/csv")})
    assert "read_csv;dur=" in response.headers["Server-Timing"]
    page = client.get(response.headers["location"])
    assert "summary_quality;dur=" in page.headers["Server-Timing"]
    lines = [r.getMessage() for r in caplog.records if r.getMessage().startswith("timing")]
    assert any(line.startswith("timing upload total=") for line in lines)
    assert any(line.startswith("timing page total=") for line in lines)
    assert not any("secret-name" in line or "Vigo" in line for line in lines)


def test_the_upload_script_gets_json(client):
    ok = client.post("/beta/analyses", headers={"X-Upload": "fetch"},
                     files={"file": ("prices.csv", gzip.compress(CSV), "application/octet-stream")})
    assert ok.status_code == 200 and ok.json()["location"].startswith("/beta/a/")
    assert "prices.csv" in client.get(ok.json()["location"]).text
    bad = client.post("/beta/analyses", headers={"X-Upload": "fetch"}, files={"file": ("a.png", b"x", "image/png")})
    assert bad.status_code == 422 and bad.json()["message"].startswith("Only .csv")


def test_the_drop_zone_script_compresses_before_sending():
    script = (SAMPLE.parents[1] / "website" / "static" / "landing.js").read_text(encoding="utf-8")
    assert 'new CompressionStream("gzip")' in script and '"X-Upload": "fetch"' in script
    assert "form.submit()" in script  # browsers without fetch still send the form
