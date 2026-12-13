"""The container depends on a few settings that are easy to break by accident."""
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_upload_limit_fits_cloud_run():
    config = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text())
    # The reverse proxy (Caddy, 32 MB) rejects anything larger.
    assert config["server"]["maxUploadSize"] < 32


def test_image_contains_every_module_the_app_needs():
    dockerfile = (ROOT / "Dockerfile").read_text()
    for needed in ("app.py", "ui.py", "utils", "data", ".streamlit", "requirements.txt"):
        assert needed in dockerfile, needed


def test_image_listens_on_the_given_port():
    assert "${PORT" in (ROOT / "Dockerfile").read_text()


def test_shared_reports_are_served_safely():
    caddyfile = (ROOT / "deploy" / "caddy" / "Caddyfile").read_text()
    shares = caddyfile[caddyfile.index("s.jlbou.dev {"):caddyfile.index("jlbou.dev, www.jlbou.dev")]
    for needed in ("X-Robots-Tag", 'Referrer-Policy "no-referrer"', "Content-Security-Policy",
                   "default-src 'none'", "frame-ancestors 'none'", "try_files {path}.html", "expired.html"):
        assert needed in shares, needed
    # Vega needs eval to draw charts (checked in a real browser): nothing else may be loaded.
    assert "script-src 'unsafe-inline' 'unsafe-eval';" in shares


def test_static_pages_exist_and_the_app_links_the_privacy_page():
    static = ROOT / "deploy" / "caddy" / "static"
    assert "expired or was deleted" in (static / "expired.html").read_text()
    privacy = (static / "privacy.html").read_text()
    for topic in ("30 days", "never written to disk", "s.jlbou.dev", "Esri"):
        assert topic in privacy, topic
    assert "csv.jlbou.dev/privacy" in (ROOT / "app.py").read_text()
