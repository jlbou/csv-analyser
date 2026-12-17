"""The csv-analyzer command: the report it writes, its errors, and the local analyzer."""
import pytest
from fastapi.testclient import TestClient

from csv_analyzer.cli import _free_port, _report_name, main
from csv_analyzer.web.app import SAMPLE, create_app
from csv_analyzer.web.store import AnalysisStore


def test_report_writes_the_same_report_as_the_analyzer(tmp_path, capsys):
    out = tmp_path / "r.html"
    assert main(["report", str(SAMPLE), "-o", str(out), "--palette", "teal", "--focus", "total_purchase"]) == 0
    html = out.read_text(encoding="utf-8")
    assert "clients_purchases.csv" in html and "<html" in html and "total_purchase" in html
    captured = capsys.readouterr()
    assert captured.out.strip() == str(out)          # only the path on stdout, for scripts
    assert "500 rows, 19 columns" in captured.err


def test_report_is_written_here_by_default(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert main(["report", str(SAMPLE)]) == 0
    assert (tmp_path / "clients_purchases_report.html").exists()


@pytest.mark.parametrize("name, expected", [("sales.csv", "sales_report.html"), ("x.csv.gz", "x_report.html"),
                                            ("DATA.TSV", "DATA_report.html"), (".csv", "data_report.html")])
def test_report_names(name, expected):
    from pathlib import Path
    assert _report_name(Path(name)) == expected


@pytest.mark.parametrize("args, message", [
    (["report", "missing.csv"], "is not a file"),
    (["report", str(SAMPLE), "--focus", "nope"], "no column named 'nope'"),
    (["report", str(SAMPLE), "--palette", "pink"], "unknown palette"),
])
def test_report_errors_say_what_is_wrong(args, message, capsys):
    assert main(args) == 2
    assert message in capsys.readouterr().err


def test_a_file_that_cant_be_read_is_an_error_not_a_crash(tmp_path, capsys):
    empty = tmp_path / "empty.csv"
    empty.write_text("")
    assert main(["report", str(empty), "-o", str(tmp_path / "r.html")]) == 1
    assert "empty" in capsys.readouterr().err


def test_purge_shares_needs_its_folder(monkeypatch, capsys):
    monkeypatch.delenv("SHARES_DIR", raising=False)
    assert main(["purge-shares"]) == 2
    assert "SHARES_DIR" in capsys.readouterr().err


def test_usage_reads_the_log(tmp_path, capsys):
    log = tmp_path / "usage.jsonl"
    log.write_text('{"ts": "2026-12-16T10:00:00+00:00", "event": "upload", "session": "a", "rows": 10, "columns": 2, "mb": 0.1}\n')
    assert main(["usage", str(log)]) == 0
    assert "2026-12-16" in capsys.readouterr().out


def test_a_busy_port_moves_to_the_next():
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        busy = s.getsockname()[1]
        assert _free_port("127.0.0.1", busy) != busy


def test_local_analyzer_opens_at_the_root_and_has_no_server_only_parts(tmp_path):
    app = create_app(AnalysisStore(tmp_path), local=True, max_upload_mb=500)
    with TestClient(app, follow_redirects=False) as client:
        assert client.get("/").headers["location"] == "/app/"
        page = client.get("/app/").text
        assert "Running on this computer" in page and 'href="/privacy"' not in page
        assert "up to 500" in page
        analysis = client.get(client.post("/app/sample").headers["location"]).text
        assert 'id="share-link"' not in analysis
        # No hourly limit (the public server allows 30): a full queue may say "busy", never "too many".
        assert all(client.post("/app/sample").status_code != 429 for _ in range(40))


def test_the_public_server_keeps_its_parts(tmp_path):
    with TestClient(create_app(AnalysisStore(tmp_path)), follow_redirects=False) as client:
        assert client.get("/").status_code == 404
        assert 'href="/privacy"' in client.get("/app/").text


def test_report_in_spanish(tmp_path, capsys):
    out = tmp_path / "r.html"
    assert main(["report", str(SAMPLE), "-o", str(out), "--lang", "es"]) == 0
    html = out.read_text(encoding="utf-8")
    assert '<html lang="es">' in html and "formatLocale" in html
    assert "<th>Mediana</th>" in html and "<th>mean</th>" not in html and "Ver las 19 columnas" in html
    assert "500 rows, 19 columns" in capsys.readouterr().err      # the command itself stays in English


def test_report_refuses_an_unknown_language(capsys):
    with pytest.raises(SystemExit):
        main(["report", str(SAMPLE), "--lang", "fr"])
