"""The folder that passes a dropped file from the upload bridge to the analyzer."""
import os

import pytest

from utils.handoff import MAX_BYTES, HandoffError, HandoffStore

CSV = b"a,b\n1,2\n"


class Clock:
    def __init__(self, now=1_000_000.0):
        self.now = now

    def __call__(self):
        return self.now


def test_a_file_can_be_taken_once(tmp_path):
    store = HandoffStore(tmp_path)
    file_id = store.put(CSV, "sales.csv")
    taken = store.take(file_id)
    assert taken.content == CSV and taken.name == "sales.csv"
    assert store.take(file_id) is None
    assert list(tmp_path.iterdir()) == []  # nothing left behind


@pytest.mark.parametrize("name,code", [("photo.png", "type"), ("data", "type")])
def test_only_csv_like_files_are_accepted(tmp_path, name, code):
    with pytest.raises(HandoffError) as e:
        HandoffStore(tmp_path).put(CSV, name)
    assert e.value.code == code


def test_empty_and_oversized_files_are_refused(tmp_path):
    store = HandoffStore(tmp_path)
    with pytest.raises(HandoffError) as e:
        store.put(b"", "a.csv")
    assert e.value.code == "empty"
    with pytest.raises(HandoffError) as e:
        store.put(b"x" * (MAX_BYTES + 1), "a.csv")
    assert e.value.code == "size"


def test_compressed_and_tab_separated_files_are_accepted(tmp_path):
    store = HandoffStore(tmp_path)
    for name in ("a.csv.gz", "b.TSV", "c.txt"):
        assert store.take(store.put(CSV, name)).name == name


def test_paths_and_control_characters_are_removed_from_the_name(tmp_path):
    store = HandoffStore(tmp_path)
    taken = store.take(store.put(CSV, "C:\\Users\\me\\Desktop\\re\x00port.csv"))
    assert taken.name == "report.csv"


@pytest.mark.parametrize("bad", ["", "short", "../../etc/passwd", "A" * 21 + "/", None])
def test_malformed_ids_are_ignored(tmp_path, bad):
    assert HandoffStore(tmp_path).take(bad) is None


def test_an_expired_file_is_not_given_out(tmp_path):
    clock = Clock()
    store = HandoffStore(tmp_path, max_age=300, clock=clock)
    file_id = store.put(CSV, "a.csv")
    clock.now = os.stat(tmp_path / f"{file_id}.csv").st_mtime + 301
    assert store.take(file_id) is None
    assert list(tmp_path.iterdir()) == []


def test_purge_removes_only_old_files(tmp_path):
    clock = Clock()
    store = HandoffStore(tmp_path, max_age=300, clock=clock)
    old = store.put(CSV, "old.csv")
    for path in tmp_path.iterdir():
        os.utime(path, (clock.now - 400, clock.now - 400))
    new = store.put(CSV, "new.csv")
    for path in tmp_path.glob(f"{new}.*"):
        os.utime(path, (clock.now, clock.now))
    assert store.purge() == 1
    assert store.take(old) is None and store.take(new).name == "new.csv"


def test_a_full_memory_mount_is_reported_as_busy(tmp_path, monkeypatch):
    store = HandoffStore(tmp_path)

    def full(*_args, **_kwargs):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr("pathlib.Path.write_bytes", full)
    with pytest.raises(HandoffError) as e:
        store.put(CSV, "a.csv")
    assert e.value.code == "busy"
    assert list(tmp_path.iterdir()) == []
