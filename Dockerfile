# One image, three uses on the VPS (see docs/deploy-vps.md): the analyzer (default command),
# the upload bridge (uvicorn bridge) and the product site build (python -m website.build).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_ROOT_USER_ACTION=ignore

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app.py ui.py bridge.py ./
COPY utils ./utils
COPY website ./website
COPY web ./web
COPY data ./data
COPY .streamlit ./.streamlit

# Don't run as root inside the container.
RUN useradd --create-home --uid 10001 app
USER app

# Listens on $PORT if set (as Cloud Run does), else 8080.
CMD ["sh", "-c", "exec streamlit run app.py --server.port=${PORT:-8080} --server.address=0.0.0.0"]
