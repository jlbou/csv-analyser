"""The container depends on a few settings that are easy to break by accident."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_upload_limit_fits_the_proxy():
    from web.app import MAX_UPLOAD_MB
    # The reverse proxy (Caddy, 32 MB) rejects anything larger.
    assert MAX_UPLOAD_MB < 32


def test_image_contains_every_module_the_app_needs():
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    for needed in ("COPY utils ./utils", "COPY web ./web", "COPY website ./website", "COPY data ./data",
                   "requirements.txt"):
        assert needed in dockerfile, needed
    for gone in ("app.py", "ui.py", "bridge.py", ".streamlit", "streamlit run"):
        assert gone not in dockerfile, gone


def test_image_runs_the_analyzer_on_the_given_port():
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "web.app:make_app" in dockerfile and "${PORT:-8082}" in dockerfile


def test_streamlit_is_gone():
    assert "streamlit" not in (ROOT / "requirements.txt").read_text(encoding="utf-8").lower()
    for gone in ("app.py", "ui.py", "bridge.py", "utils/handoff.py", ".streamlit"):
        assert not (ROOT / gone).exists(), gone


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
    # every page of the analyzer links it
    assert 'href="/privacy"' in (ROOT / "web" / "templates" / "base_app.html").read_text(encoding="utf-8")

def _site_block():
    caddyfile = (ROOT / "deploy" / "caddy" / "Caddyfile").read_text(encoding="utf-8")
    return caddyfile[caddyfile.index("csv.jlbou.dev {"):caddyfile.index("s.jlbou.dev {")]


def test_home_page_and_analyzer_are_routed():
    site = _site_block()
    for needed in ("handle /app/*", "reverse_proxy 127.0.0.1:8082", "root * /srv/site", "/404.html"):
        assert needed in site, needed
    for gone in ("127.0.0.1:8080", "127.0.0.1:8081", "@delete_page"):
        assert gone not in site, gone
    # Delete links handed out before the move to /app still work.
    assert "query delete=*" in site and "redir @old_delete /app/?{query}" in site


def test_old_addresses_lead_to_the_analyzer():
    site = _site_block()
    # /beta/a/<id>?focus=x -> /app/a/<id>?focus=x
    assert "redir /beta /app/ 308" in site
    beta = site[site.index("handle_path /beta/* {"):]
    assert "redir * /app{uri} 308" in beta[:beta.index("\n\t}")]
    # a home page opened before the switch posts its file to /upload
    upload = site[site.index("@old_upload {"):]
    assert "method POST" in upload and "rewrite * /app/analyses" in upload
    assert "redir @old_upload_page / 303" in site and "not method POST" in site


def test_home_page_loads_nothing_from_other_sites():
    site = _site_block()
    csp = site[site.index('Content-Security-Policy "', site.index("root * /srv/site")):]
    csp = csp[:csp.index('"\n')]
    assert "default-src 'self'" in csp and "script-src 'self';" in csp
    assert "unsafe" not in csp and "http" not in csp


def test_requirements_cover_the_analyzer_and_the_site():
    requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    for package in ("jinja2", "fastapi", "uvicorn", "python-multipart", "pyarrow", "altair"):
        assert package in requirements, package


def test_delete_links_point_to_the_analyzer():
    from utils.shares import APP_URL
    assert APP_URL.endswith("/app")


def test_privacy_page_matches_the_analyzer():
    privacy = (ROOT / "deploy" / "caddy" / "static" / "privacy.html").read_text(encoding="utf-8")
    assert "30 minutes" in privacy
    for gone in ("Community Cloud", "Streamlit", "5 minutes", "upload service"):
        assert gone not in privacy, gone


def test_update_script_runs_only_the_analyzer_with_memory_only_storage():
    script = (ROOT / "deploy" / "update.sh").read_text(encoding="utf-8")
    for needed in ("csv-analyses", "size=512m", "type=tmpfs", "ANALYSES_DIR=/analyses", "--tmpfs /tmp",
                   "127.0.0.1:8082:8082", "python -m website.build --out /out", "caddy validate"):
        assert needed in script, needed
    for gone in ("8080", "8081", "bridge:make_app", "HANDOFF", "STREAMLIT"):
        assert gone not in script, gone


def test_analyzer_is_not_indexed_and_sends_its_own_policy():
    site = _site_block()
    start = site.index("handle /app/* {")
    block = site[start:site.index("reverse_proxy 127.0.0.1:8082", start)]
    assert 'X-Robots-Tag "noindex, nofollow"' in block
    assert "Content-Security-Policy" not in block  # the app sends its own; two would both apply


def test_the_purge_job_runs_in_the_analyzer_container():
    service = (ROOT / "deploy" / "systemd" / "csv-analyser-purge.service").read_text(encoding="utf-8")
    assert "docker exec csv-web python -m utils.shares purge" in service
