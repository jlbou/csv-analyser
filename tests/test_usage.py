import json

from csv_analyzer.utils.usage import log_event, summarize


def test_nothing_is_written_without_a_path(tmp_path, monkeypatch):
    monkeypatch.delenv("USAGE_LOG", raising=False)
    log_event("upload", "s1", rows=10, columns=3, size_bytes=1000)
    assert list(tmp_path.iterdir()) == []


def test_events_hold_only_counts(tmp_path):
    path = tmp_path / "usage.jsonl"
    log_event("upload", "s1", rows=15236, columns=90, size_bytes=8_388_608, path=str(path))
    event = json.loads(path.read_text(encoding="utf-8"))
    assert set(event) == {"ts", "event", "session", "rows", "columns", "mb"}
    assert event["mb"] == 8.0 and event["rows"] == 15236


def test_unknown_events_and_unwritable_paths_are_ignored(tmp_path):
    log_event("anything", "s1", path=str(tmp_path / "u.jsonl"))
    assert not (tmp_path / "u.jsonl").exists()
    log_event("visit", "s1", path=str(tmp_path / "missing-dir" / "u.jsonl"))  # must not raise


def test_summary_per_day():
    lines = [
        '{"ts": "2026-12-14T10:00:00+00:00", "event": "visit", "session": "a"}',
        '{"ts": "2026-12-14T10:01:00+00:00", "event": "upload", "session": "a", "rows": 100, "columns": 5, "mb": 1.0}',
        '{"ts": "2026-12-14T11:00:00+00:00", "event": "visit", "session": "b"}',
        '{"ts": "2026-12-14T11:02:00+00:00", "event": "upload", "session": "b", "rows": 300, "columns": 5, "mb": 3.0}',
        '{"ts": "2026-12-14T11:03:00+00:00", "event": "report", "session": "b", "rows": 300, "columns": 5}',
        'not json',
        '{"ts": "2026-12-15T09:00:00+00:00", "event": "upload_error", "session": "c", "mb": 0.1}',
    ]
    days = summarize(lines)
    assert days[0] == {"day": "2026-12-14", "sessions": 2, "uploads": 2, "failed": 0, "reports": 1,
                       "shares": 0, "median_rows": 200, "median_mb": 2.0}
    assert days[1]["failed"] == 1 and days[1]["uploads"] == 0
