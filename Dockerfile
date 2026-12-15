# One image, two uses on the VPS (see docs/deploy-vps.md): the analyzer (default command)
# and the product site build (python -m website.build).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_ROOT_USER_ACTION=ignore

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY utils ./utils
COPY website ./website
COPY web ./web
COPY data ./data

# Don't run as root inside the container.
RUN useradd --create-home --uid 10001 app
USER app

# Listens on $PORT if set, else 8082 (the port Caddy proxies /app to).
CMD ["sh", "-c", "exec uvicorn --factory web.app:make_app --host 0.0.0.0 --port ${PORT:-8082} --no-access-log"]
