import json
from datetime import datetime, timedelta, timezone

import pytest

from csv_analyzer.utils import shares
from csv_analyzer.utils.shares import RateLimiter, ShareError, ShareStore

REPORT = "<!DOCTYPE html><html><body>report</body></html>"


class Clock:
    def __init__(self):
        self.t = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.t


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def store(tmp_path, clock):
    return ShareStore(tmp_path, now=clock)


def test_create_stores_the_report_and_expires_in_30_days(store, clock):
    share = store.create(REPORT, client="1.2.3.0")
    assert (store.public / f"{share.id}.html").read_text(encoding="utf-8") == REPORT
    assert share.expires_at == clock.t + timedelta(days=30)
    assert store.exists(share.id)


def test_ids_and_keys_are_long_random_and_different(store):
    a, b = store.create(REPORT, "c"), store.create(REPORT, "c")
    assert a.id != b.id and a.delete_key != b.delete_key
    assert len(a.id) == 22 and len(a.delete_key) == 32


def test_delete_key_is_never_stored_in_clear(store, tmp_path):
    share = store.create(REPORT, "c")
    for path in tmp_path.rglob("*"):
        if path.is_file():
            assert share.delete_key not in path.read_text(encoding="utf-8")
    meta = json.loads((store.meta / f"{share.id}.json").read_text(encoding="utf-8"))
    assert set(meta) == {"created", "expires", "bytes", "delete_key_sha256"}


def test_metadata_is_not_in_the_published_folder(store):
    store.create(REPORT, "c")
    assert [p.suffix for p in store.public.iterdir()] == [".html"]


def test_delete_needs_the_right_key(store):
    share = store.create(REPORT, "c")
    assert store.delete(share.id, "wrong-key") is False
    assert store.exists(share.id)
    assert store.delete(share.id, share.delete_key) is True
    assert not store.exists(share.id)
    assert not (store.public / f"{share.id}.html").exists()
    assert store.delete(share.id, share.delete_key) is False  # already gone: same answer as a wrong key


@pytest.mark.parametrize("bad_id", ["../../etc/passwd", "", "short", "a" * 22 + "/x", None])
def test_malformed_ids_are_rejected(store, bad_id):
    assert store.delete(bad_id, "key") is False
    assert store.exists(bad_id) is False


def test_expired_links_stop_existing_and_are_purged(store, clock):
    old = store.create(REPORT, "c")
    clock.t += timedelta(days=29)
    recent = store.create(REPORT, "c")
    clock.t += timedelta(days=1, seconds=1)
    assert not store.exists(old.id) and store.exists(recent.id)
    assert store.purge_expired() == 1
    assert not (store.public / f"{old.id}.html").exists()
    assert (store.public / f"{recent.id}.html").exists()


def test_purge_removes_half_written_leftovers(store):
    share = store.create(REPORT, "c")
    (store.public / f"{share.id}.html").unlink()  # metadata without a report
    orphan = "B" * 22
    (store.public / f"{orphan}.html").write_text(REPORT)  # report without metadata
    assert store.purge_expired() == 2
    assert list(store.public.iterdir()) == [] and list(store.meta.iterdir()) == []


def test_reports_over_the_size_limit_are_refused(store, monkeypatch):
    monkeypatch.setattr(shares, "MAX_REPORT_BYTES", 100)
    with pytest.raises(ShareError, match="too large"):
        store.create("x" * 101, "c")
    assert not store.public.exists() or not any(store.public.iterdir())


def test_total_storage_limit(store, monkeypatch):
    monkeypatch.setattr(shares, "MAX_TOTAL_BYTES", len(REPORT) * 2)
    store.create(REPORT, "a")
    store.create(REPORT, "b")
    with pytest.raises(ShareError, match="full"):
        store.create(REPORT, "c")


def test_rate_limit_per_client_and_window():
    now = [0.0]
    limiter = RateLimiter(limit=2, window=3600, clock=lambda: now[0])
    assert limiter.allow("a") and limiter.allow("a")
    assert not limiter.allow("a")
    assert limiter.allow("b")  # other clients are not affected
    now[0] = 3600
    assert limiter.allow("a")  # the hour has passed


def test_rate_limit_is_applied_on_create(tmp_path, clock):
    store = ShareStore(tmp_path, limiter=RateLimiter(limit=1), now=clock)
    store.create(REPORT, "1.2.3.0")
    with pytest.raises(ShareError, match="last hour"):
        store.create(REPORT, "1.2.3.0")


def test_failed_write_leaves_nothing_behind(store, monkeypatch):
    real = shares._write_atomic

    def fail_on_report(path, data):
        if path.suffix == ".html":
            raise OSError("disk full")
        real(path, data)

    monkeypatch.setattr(shares, "_write_atomic", fail_on_report)
    with pytest.raises(ShareError, match="could not be saved"):
        store.create(REPORT, "c")
    assert list(store.meta.iterdir()) == []


def test_store_is_off_without_the_environment_variable(monkeypatch, tmp_path):
    monkeypatch.delenv("SHARES_DIR", raising=False)
    assert shares.store_from_env() is None
    monkeypatch.setenv("SHARES_DIR", str(tmp_path))
    assert shares.store_from_env().root == tmp_path
