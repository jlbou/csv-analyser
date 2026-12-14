#!/bin/sh
# Rebuild and restart everything that comes from this repository (see docs/deploy-vps.md):
# the product site, the analyzer and the upload bridge, then reload Caddy.
# Run on the server after `git pull`:   sh /opt/csv-analyser/deploy/update.sh
set -eu
cd "$(dirname "$0")/.."

IMAGE=csv-analyser
DATA=/var/lib/csv-analyser

sudo docker build -t "$IMAGE" .

# Files dropped on the home page wait here for the analyzer: memory only (tmpfs), 128 MB at most.
sudo docker volume inspect csv-handoff >/dev/null 2>&1 || \
  sudo docker volume create --driver local --opt type=tmpfs --opt device=tmpfs \
    --opt o=size=128m,uid=10001,gid=10001,mode=0700 csv-handoff

# Analyses of the new analyzer, kept between clicks: memory only (tmpfs), 512 MB at most.
sudo docker volume inspect csv-analyses >/dev/null 2>&1 || \
  sudo docker volume create --driver local --opt type=tmpfs --opt device=tmpfs \
    --opt o=size=512m,uid=10001,gid=10001,mode=0700 csv-analyses

# Product site: static files that Caddy serves from /srv/site.
sudo install -d -o 10001 -g 10001 "$DATA/site"
sudo docker run --rm -v "$DATA/site:/out" "$IMAGE" python -m website.build --out /out

sudo docker rm -f csv-analyser csv-bridge csv-web 2>/dev/null || true

# The analyzer (Streamlit) at /app.
sudo docker run -d --name csv-analyser --restart unless-stopped \
  -p 127.0.0.1:8080:8080 --memory 1400m --memory-swap 2g \
  -e STREAMLIT_SERVER_BASE_URL_PATH=app \
  -e USAGE_LOG=/data/usage.jsonl -e SHARES_DIR=/data/shares -e HANDOFF_DIR=/handoff \
  -v "$DATA:/data" -v csv-handoff:/handoff \
  "$IMAGE"

# The upload bridge at /upload. Its /tmp is memory too: uploads never touch the disk.
sudo docker run -d --name csv-bridge --restart unless-stopped \
  -p 127.0.0.1:8081:8081 --memory 400m --memory-swap 400m \
  --tmpfs /tmp:size=64m,mode=1777 \
  -e HANDOFF_DIR=/handoff -v csv-handoff:/handoff \
  "$IMAGE" uvicorn --factory bridge:make_app --host 0.0.0.0 --port 8081 --no-access-log

# The new analyzer at /beta/ (web/), until it replaces the one at /app.
sudo docker run -d --name csv-web --restart unless-stopped \
  -p 127.0.0.1:8082:8082 --memory 1000m --memory-swap 1500m \
  --tmpfs /tmp:size=64m,mode=1777 \
  -e ANALYSES_DIR=/analyses -v csv-analyses:/analyses \
  -e USAGE_LOG=/data/usage.jsonl -e SHARES_DIR=/data/shares -v "$DATA:/data" \
  "$IMAGE" uvicorn --factory web.app:make_app --host 0.0.0.0 --port 8082 --no-access-log

sudo docker exec caddy caddy validate --config /etc/caddy/Caddyfile
sudo docker exec caddy caddy reload --config /etc/caddy/Caddyfile
echo "Updated: https://csv.jlbou.dev"
