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
        entry("/app/"), entry("/privacy", ip="10.0.0.0"),          # 10.0.0.0 loads no page files: a bot
        entry("/upload", method="POST", status=303),
        entry("/", agent="Googlebot/2.1"), entry("/.env", agent=BROWSER, status=404),  # bot, probe
        entry("/", day=1),                                    # too old for 7 days
        "not json",
    ]
    text = visits.render(visits.summarize(lines, days=7, now=NOW))
    assert "Mon 14 Dec          1      2        1       0      3     0" in text
    assert "www.google.com" in text and "      2  /" not in text.split("Most visited pages")[0]
    assert "(nothing" not in text


def test_reads_rolled_and_gzipped_logs(tmp_path):
    (tmp_path / "csv.log").write_text(entry("/") + "\n")
    with gzip.open(tmp_path / "csv-2026-12-01T00-00-00.000.log.gz", "wt") as f:
        f.write(entry("/privacy") + "\n")
    assert len(list(visits.read_lines(tmp_path))) == 2


def test_an_empty_log_says_so():
    assert "(nothing in the log" in visits.render(visits.summarize([], days=7, now=NOW))


def test_streamlit_leftovers_are_left_out_and_spanish_uploads_count():
    lines = [
        entry("/static/style.css?v=1"),
        entry("/es/"), entry("/es/app/analyses", method="POST", status=303),
        entry("/es/app/a/abc123"), entry("/app/a/def456"), entry("/app/a/ghi789"),
        entry("/_stcore/health", status=410), entry("/app/_stcore/stream", status=410),
    ]
    summary = visits.summarize(lines, days=7, now=NOW)
    day = summary["days"][NOW.date()]
    assert day["uploads"] == 1 and day["errors"] == 0 and day["streamlit"] == 2
    assert summary["pages"]["/app/a/…"] == 2 and summary["pages"]["/es/app/a/…"] == 1
    text = visits.render(summary)
    assert "Left out: 2 calls from Streamlit tabs" in text and "_stcore/health" not in text.split("Left out")[0]


def test_your_own_network_is_counted_apart(tmp_path):
    own_file = tmp_path / "own.txt"
    assert visits.add_own(own_file, "85.87.13.200", today=NOW) == "85.87.13.0"
    visits.add_own(own_file, "85.87.13.7", today=NOW)                # same network: written once
    assert visits.add_own(own_file, "2a01:4f8:1:2::5", today=NOW) == "2a01:4f8:1::"
    text = own_file.read_text(encoding="utf-8")
    assert text.count("85.87.13.0") == 1 and "85.87.13.200" not in text and "# added 2026-12-14" in text
    own = visits.read_own(own_file)
    lines = [entry("/"), entry("/app/"), entry("/", ip="31.4.200.0"), entry("/static/style.css", ip="31.4.200.0")]
    summary = visits.summarize(lines, days=7, now=NOW, own=own)
    day = summary["days"][NOW.date()]
    assert day["own"] == 2 and len(day["visitors"]) == 1 and day["pages"] == 1
    assert visits.render(summary).splitlines()[3].endswith("     2")


def test_a_missing_own_file_means_nobody_is_left_out(tmp_path):
    assert visits.read_own(tmp_path / "none.txt") == set()


def test_shorten_refuses_what_is_not_an_address():
    import pytest
    with pytest.raises(ValueError):
        visits.shorten("")


def test_networks_list_finds_your_other_addresses():
    lines = [entry("/", ip="85.87.13.0"), entry("/app/", ip="85.87.13.0"),
             entry("/", ip="2a01:4f8:1::"), entry("/app/analyses", method="POST", status=303, ip="2a01:4f8:1::"),
             entry("/", ip="31.4.200.0", agent="Googlebot/2.1"), entry("/api/.env", ip="31.4.200.0")]
    rows = visits.networks(lines, days=7, own={"85.87.13.0"}, now=NOW)
    assert [r[0] for r in rows] == ["85.87.13.0", "2a01:4f8:1::"]          # bots and probes left out
    assert rows[1] == ("2a01:4f8:1::", 2, 1, 1, 1, False) and rows[0][5] is True
    assert "--add-me" in visits.render_networks(rows)


def test_hidden_files_are_probes():
    for path in ("/api/.env", "/.hg/requires", "/.DS_Store"):
        assert visits.PROBE.search(path), path
    assert not visits.PROBE.search("/.well-known/security.txt") and not visits.PROBE.search("/app/")


def test_scripts_posing_as_browsers_are_bots():
    """From a cloud server, a browser's User-Agent, pages only: not a person."""
    lines = [entry("/", ip="34.12.243.0"), entry("/app/", ip="34.12.243.0"), entry("/privacy", ip="34.12.243.0"),
             entry("/", ip="85.87.13.0"), entry("/static/fonts/x.woff2", ip="85.87.13.0", status=304)]
    day = visits.summarize(lines, days=7, now=NOW)["days"][NOW.date()]
    assert len(day["visitors"]) == 1 and day["pages"] == 1 and day["bots"] == 3


def test_page_files_count_only_for_the_same_browser_on_the_same_day():
    lines = [entry("/", day=13), entry("/static/style.css", day=14),      # files the next day: still a bot on the 13th
             entry("/", agent="Mozilla/5.0 Firefox/133"), entry("/static/style.css")]  # another browser, same address
    days = visits.summarize(lines, days=7, now=NOW)["days"]
    assert days[(NOW - visits.timedelta(days=1)).date()]["bots"] == 1
    assert len(days[NOW.date()]["visitors"]) == 0 and days[NOW.date()]["bots"] == 1


def test_crawler_files_are_not_pages_and_scanners_errors_are_bots():
    lines = [entry("/"), entry("/static/style.css"), entry("/ads.txt"), entry("/.well-known/security.txt"),
             entry("/missing", status=404),                                    # a person's 404: an error
             entry("/wp-login.php.bak", ip="45.148.10.0", status=404),          # a scanner's guess: a bot
             entry("/old-page", ip="45.148.10.0", status=404)]
    summary = visits.summarize(lines, days=7, now=NOW)
    day = summary["days"][NOW.date()]
    assert day["pages"] == 1 and set(summary["pages"]) == {"/"}
    assert day["errors"] == 1 and day["bots"] == 2


def test_only_the_sites_own_pages_are_pages():
    lines = [entry("/static/style.css")] + [entry(p) for p in (
        "/", "/es/", "/privacy", "/es/privacy", "/app/", "/es/app/a/abc", "/beta/",        # pages
        "/sellers.json", "/manifest.json", "/humans.txt", "/appendix", "/es/whatever")]     # not
    summary = visits.summarize(lines, days=7, now=NOW)
    assert set(summary["pages"]) == {"/", "/es/", "/privacy", "/es/privacy", "/app/", "/es/app/a/…", "/beta/"}
