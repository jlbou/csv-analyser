# Container served at csv.jlbou.dev (see docs/deploy-vps.md).
# Streamlit Community Cloud ignores this file.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_ROOT_USER_ACTION=ignore

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app.py ui.py ./
COPY utils ./utils
COPY data ./data
COPY .streamlit ./.streamlit

# Don't run as root inside the container.
RUN useradd --create-home --uid 10001 app
USER app

# Listens on $PORT if set (as Cloud Run does), else 8080.
CMD ["sh", "-c", "exec streamlit run app.py --server.port=${PORT:-8080} --server.address=0.0.0.0"]
