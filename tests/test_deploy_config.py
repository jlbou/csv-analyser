"""The container depends on a few settings that are easy to break by accident."""
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_upload_limit_fits_cloud_run():
    config = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
    # The reverse proxy (Caddy, 32 MB) rejects anything larger.
    assert config["server"]["maxUploadSize"] < 32


def test_image_contains_every_module_the_app_needs():
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    for needed in ("app.py", "ui.py", "utils", "data", ".streamlit", "requirements.txt"):
        assert needed in dockerfile, needed


def test_image_listens_on_the_given_port():
    assert "${PORT" in (ROOT / "Dockerfile").read_text(encoding="utf-8")


def test_shared_reports_are_served_safely():
    caddyfile = (ROOT / "deploy" / "caddy" / "Caddyfile").read_text(encoding="utf-8")
    shares = caddyfile[caddyfile.index("s.jlbou.dev {"):caddyfile.index("jlbou.dev, www.jlbou.dev")]
    for needed in ("X-Robots-Tag", 'Referrer-Policy "no-referrer"', "Content-Security-Policy",
                   "default-src 'none'", "frame-ancestors 'none'", "try_files {path}.html", "expired.html"):
        assert needed in shares, needed
    # Vega needs eval to draw charts (checked in a real browser): nothing else may be loaded.
    assert "script-src 'unsafe-inline' 'unsafe-eval';" in shares


def test_static_pages_exist_and_the_app_links_the_privacy_page():
    static = ROOT / "deploy" / "caddy" / "static"
    assert "expired or was deleted" in (static / "expired.html").read_text(encoding="utf-8")
    privacy = (static / "privacy.html").read_text(encoding="utf-8")
    for topic in ("30 days", "never written to disk", "s.jlbou.dev", "Esri"):
        assert topic in privacy, topic
    assert "csv.jlbou.dev/privacy" in (ROOT / "app.py").read_text(encoding="utf-8")


def _site_block():
    caddyfile = (ROOT / "deploy" / "caddy" / "Caddyfile").read_text(encoding="utf-8")
    return caddyfile[caddyfile.index("csv.jlbou.dev {"):caddyfile.index("s.jlbou.dev {")]


def test_home_page_analyzer_and_bridge_are_routed():
    site = _site_block()
    for needed in ("handle /app/*", "reverse_proxy 127.0.0.1:8080", "handle /upload",
                   "reverse_proxy 127.0.0.1:8081", "root * /srv/site", "/404.html"):
        assert needed in site, needed
    # Delete links handed out before the move still work.
    assert "query delete=*" in site and "redir @old_delete /app/?{query}" in site


def test_home_page_loads_nothing_from_other_sites():
    site = _site_block()
    csp = site[site.index('Content-Security-Policy "', site.index("root * /srv/site")):]
    csp = csp[:csp.index('"\n')]
    assert "default-src 'self'" in csp and "script-src 'self';" in csp
    assert "unsafe" not in csp and "http" not in csp


def test_image_contains_the_bridge_and_the_site():
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "bridge.py" in dockerfile and "COPY website ./website" in dockerfile
    requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    for package in ("jinja2", "fastapi", "uvicorn", "python-multipart"):
        assert package in requirements, package


def test_delete_links_point_to_the_analyzer():
    from utils.shares import APP_URL
    assert APP_URL.endswith("/app")


def test_privacy_page_explains_the_drop_zone():
    privacy = (ROOT / "deploy" / "caddy" / "static" / "privacy.html").read_text(encoding="utf-8")
    assert "5 minutes" in privacy and "Community Cloud" not in privacy


def test_update_script_runs_the_app_at_app_and_keeps_uploads_in_memory():
    script = (ROOT / "deploy" / "update.sh").read_text(encoding="utf-8")
    for needed in ("STREAMLIT_SERVER_BASE_URL_PATH=app", "HANDOFF_DIR=/handoff", "type=tmpfs",
                   "--tmpfs /tmp", "127.0.0.1:8080:8080", "127.0.0.1:8081:8081",
                   "uvicorn --factory bridge:make_app", "python -m website.build --out /out",
                   "caddy validate"):
        assert needed in script, needed


def test_the_new_analyzer_runs_at_beta_unindexed_with_memory_only_storage():
    site = _site_block()
    start = site.index("handle /beta/*")
    beta = site[start:site.index("reverse_proxy 127.0.0.1:8082", start)]
    assert 'X-Robots-Tag "noindex, nofollow"' in beta
    assert "Content-Security-Policy" not in beta  # the app sends its own; two would both apply
    script = (ROOT / "deploy" / "update.sh").read_text(encoding="utf-8")
    for needed in ("csv-analyses", "size=512m", "ANALYSES_DIR=/analyses", "web.app:make_app", "127.0.0.1:8082:8082"):
        assert needed in script, needed
    assert "COPY web ./web" in (ROOT / "Dockerfile").read_text(encoding="utf-8")


def test_delete_links_open_the_new_delete_page():
    site = _site_block()
    block = site[site.index("@delete_page {"):site.index("# The analyzer (Streamlit")]
    assert "path /app/" in block and "query delete=*" in block
    assert "rewrite * /beta/?{query}" in block and "reverse_proxy 127.0.0.1:8082" in block
    # it must come before the Streamlit route, or Streamlit answers first
    assert site.index("handle @delete_page") < site.index("handle /app/*")
