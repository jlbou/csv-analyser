"""deploy/visits.py: the visits summary printed on the server."""
import gzip
import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("visits", ROOT / "deploy" / "visits.py")
visits = importlib.util.module_from_spec(spec)
spec.loader.exec_module(visits)

NOW = datetime(2026, 12, 14, 20, 0, tzinfo=timezone.utc)
BROWSER = "Mozilla/5.0 (Windows NT 10.0) Chrome/131"


def entry(uri, agent=BROWSER, ip="85.87.13.0", status=200, method="GET", referer=None, day=14):
    headers = {"User-Agent": [agent]}
    if referer:
        headers["Referer"] = [referer]
    ts = datetime(2026, 12, day, 12, 0, tzinfo=timezone.utc).timestamp()
    return json.dumps({"ts": ts, "status": status, "request": {"client_ip": ip, "method": method, "uri": uri,
                                                               "headers": headers}})


def test_counts_people_pages_uploads_and_bots_apart(tmp_path):
    lines = [
        entry("/", referer="https://www.google.com/"),
        entry("/static/style.css?v=1"),                       # a file the page loads: not a page
        entry("/app/"), entry("/privacy", ip="10.0.0.0"),
        entry("/upload", method="POST", status=303),
        entry("/", agent="Googlebot/2.1"), entry("/.env", agent=BROWSER, status=404),  # bot, probe
        entry("/", day=1),                                    # too old for 7 days
        "not json",
    ]
    text = visits.render(visits.summarize(lines, days=7, now=NOW))
    assert "Mon 14 Dec          2      3        1       0      2" in text
    assert "www.google.com" in text and "      2  /" not in text.split("Most visited pages")[0]
    assert "(nothing" not in text


def test_reads_rolled_and_gzipped_logs(tmp_path):
    (tmp_path / "csv.log").write_text(entry("/") + "\n")
    with gzip.open(tmp_path / "csv-2026-12-01T00-00-00.000.log.gz", "wt") as f:
        f.write(entry("/privacy") + "\n")
    assert len(list(visits.read_lines(tmp_path))) == 2


def test_an_empty_log_says_so():
    assert "(nothing in the log" in visits.render(visits.summarize([], days=7, now=NOW))
