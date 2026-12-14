"""The upload bridge behind the landing page's drop zone."""
import pytest
from fastapi.testclient import TestClient

from bridge import create_app
from utils.handoff import MAX_BYTES, HandoffStore
from utils.shares import RateLimiter

CSV = b"city,price\nVigo,10\nLugo,12\n"


@pytest.fixture
def store(tmp_path):
    return HandoffStore(tmp_path)


def client_for(store, limit=30):
    return TestClient(create_app(store, RateLimiter(limit=limit)), follow_redirects=False)


def test_an_upload_is_handed_to_the_analyzer(store):
    with client_for(store) as client:
        response = client.post("/upload", files={"file": ("sales.csv", CSV, "text/csv")})
    assert response.status_code == 303
    location = response.headers["location"]
    assert location.startswith("/app/?file=")
    taken = store.take(location.split("=", 1)[1])
    assert taken.content == CSV and taken.name == "sales.csv"


@pytest.mark.parametrize("files,code", [
    ({"file": ("photo.png", b"\x89PNG", "image/png")}, "type"),
    ({"file": ("empty.csv", b"", "text/csv")}, "empty"),
    ({"other": ("a.csv", CSV, "text/csv")}, "missing"),
])
def test_bad_uploads_go_back_to_the_landing_page(store, files, code):
    with client_for(store) as client:
        response = client.post("/upload", files=files)
    assert response.status_code == 303
    assert response.headers["location"] == f"/?upload_error={code}#drop"


def test_a_file_over_the_limit_is_refused(store):
    with client_for(store) as client:
        response = client.post("/upload", files={"file": ("big.csv", b"x" * (MAX_BYTES + 1), "text/csv")})
    assert response.headers["location"] == "/?upload_error=size#drop"


def test_not_a_form_is_refused(store):
    with client_for(store) as client:
        response = client.post("/upload", content=b"a,b\n", headers={"content-type": "text/csv"})
    assert response.headers["location"] == "/?upload_error=missing#drop"


def test_uploads_are_limited_per_visitor(store):
    with client_for(store, limit=2) as client:
        send = lambda ip: client.post("/upload", files={"file": ("a.csv", CSV, "text/csv")},
                                      headers={"X-Forwarded-For": ip})
        assert send("1.2.3.4").headers["location"].startswith("/app/")
        assert send("1.2.3.4").headers["location"].startswith("/app/")
        assert send("1.2.3.4").headers["location"] == "/?upload_error=rate#drop"
        assert send("5.6.7.8").headers["location"].startswith("/app/")  # someone else


def test_opening_the_upload_address_leads_home(store):
    with client_for(store) as client:
        assert client.get("/upload").headers["location"] == "/"
        assert client.get("/healthz").text == "ok"
        assert client.get("/docs").status_code == 404  # no API pages in production


def test_the_page_script_gets_json_instead_of_a_redirect(store):
    import gzip
    with client_for(store) as client:
        ok = client.post("/upload", files={"file": ("sales.csv", gzip.compress(CSV), "application/octet-stream")},
                         headers={"X-Upload": "fetch"})
        assert ok.status_code == 200 and ok.json()["location"].startswith("/app/?file=")
        bad = client.post("/upload", files={"file": ("a.png", b"x", "image/png")}, headers={"X-Upload": "fetch"})
        assert bad.status_code == 422 and bad.json() == {"error": "type"}
    # Compressed in the browser but still named .csv: the analyzer reads the gzip itself.
    from utils.loader import load_csv
    taken = store.take(ok.json()["location"].split("=", 1)[1])
    assert taken.name == "sales.csv" and load_csv(taken.content).df.shape == (2, 2)
