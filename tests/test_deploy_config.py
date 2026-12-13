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
