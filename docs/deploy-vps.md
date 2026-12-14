# Deploying to a VPS

The public app at **https://csv.jlbou.dev** runs on a small VPS (Ubuntu 24.04, 2 vCPU, 2 GB RAM):
the Docker image from this repository, behind [Caddy](https://caddyserver.com) for HTTPS.
Why a VPS and not Cloud Run: [ADR-0002](adr/0002-host-the-container-on-a-vps-instead-of-cloud-run.md).

```
browser ──https──▶ Caddy (:443, certificates from Let's Encrypt)
                     ├─ csv.jlbou.dev
                     │    ├─ /         product site (static files built from website/)
                     │    ├─ /upload   upload bridge container (127.0.0.1:8081) ─┐ tmpfs volume
                     │    ├─ /app/     analyzer container (127.0.0.1:8080) ◀─────┘ csv-handoff
                     │    ├─ /beta/    new analyzer while it is built (127.0.0.1:8082, web/) ── tmpfs csv-analyses
                     │    └─ /privacy  static page
                     ├─ s.jlbou.dev   ──▶ shared reports (files the app wrote, served as-is)
                     └─ jlbou.dev     ──▶ 302 to csv.jlbou.dev
```

Why the site is static and the analyzer sits at `/app`: [ADR-0003](adr/0003-replace-streamlit-with-server-rendered-pages.md).
A file dropped on the home page is posted to the bridge, which keeps it in a memory-only volume
and sends the browser to `/app/?file=<id>`; the analyzer takes it once and it is gone
(`utils/handoff.py`). Files nobody opens are deleted after 5 minutes.

Server configuration lives in the repository, in `deploy/`: the Caddyfile and its static pages
(`deploy/caddy/`), the daily clean-up of expired share links (`deploy/systemd/`) and the script
that rebuilds and restarts everything (`deploy/update.sh`).

## 1. Server

Install Ubuntu 24.04 with an SSH key from the provider's panel, then as root:

```bash
timedatectl set-timezone Europe/Madrid
apt update && apt -y upgrade && apt -y install unattended-upgrades ufw
adduser --disabled-password --gecos "" USER && usermod -aG sudo USER
install -d -m 700 -o USER -g USER /home/USER/.ssh && install -m 600 -o USER -g USER /root/.ssh/authorized_keys /home/USER/.ssh/authorized_keys
fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile && echo '/swapfile none swap sw 0 0' >> /etc/fstab
echo 'vm.swappiness=10' > /etc/sysctl.d/99-swappiness.conf && sysctl --system > /dev/null
ufw allow OpenSSH && ufw allow 80/tcp && ufw allow 443/tcp && ufw --force enable
```

Set a password for the user (`passwd USER`, needed by `sudo`), log in as that user in a second
window, and only then close root login and passwords:

```bash
printf 'PermitRootLogin no\nPasswordAuthentication no\nKbdInteractiveAuthentication no\n' | sudo tee /etc/ssh/sshd_config.d/00-hardening.conf
sudo sshd -t && sudo systemctl reload ssh
```

The file starts with `00-` because sshd keeps the first value it reads for each option.

> Interactive commands (`passwd`, `apt`, `docker run` pulling an image) read the keyboard and
> swallow lines pasted after them: paste them on their own.

## 2. App

```bash
sudo apt -y install docker.io docker-compose-v2 git
sudo install -d -o $USER -g $USER /opt/csv-analyser && git clone https://github.com/jlbou/csv-analyser.git /opt/csv-analyser
cd /opt/csv-analyser && sudo docker build -t csv-analyser .
sudo install -d -o 10001 -g 10001 /var/lib/csv-analyser /var/lib/csv-analyser/shares /var/lib/csv-analyser/shares/public
sudo install -d -m 700 -o 10001 -g 10001 /var/lib/csv-analyser/shares/meta
sh /opt/csv-analyser/deploy/update.sh
```

`deploy/update.sh` builds the image, builds the product site into `/var/lib/csv-analyser/site`
and starts two containers from the same image: the analyzer (`csv-analyser`, Streamlit at `/app`)
and the upload bridge (`csv-bridge`, `uvicorn bridge`). The first time, Caddy isn't running yet,
so its last two lines fail; that is expected (step 3 starts it).

- `127.0.0.1:8080` / `:8081`: reachable only from the server itself. Docker opens published
  ports without going through `ufw`, so publishing on all interfaces would expose them unencrypted.
- `--memory`: a huge upload restarts a container, not the server.
- `/var/lib/csv-analyser` belongs to uid 10001, the user the containers run as. It holds the
  usage counts (`USAGE_LOG`, see below), the share links (`SHARES_DIR`: `shares/public` is
  what `s.jlbou.dev` serves, `shares/meta` (dates and a hash of each delete key) is never served)
  and the built site (`site/`).
- `csv-handoff` is a Docker volume of type `tmpfs` (128 MB, memory only) shared by the bridge and
  the analyzer; the bridge's own `/tmp`, where uploads are buffered, is `tmpfs` too.

## 3. Domain and HTTPS

1. DNS (Cloudflare): `A` records for `csv`, `s`, `@` and `www` → the server's IP, proxy status
   **DNS only** (with the proxy on, Cloudflare answers with its own addresses and Caddy can't
   get certificates the simple way).
2. Caddy, configured by `deploy/caddy/Caddyfile`, gets and renews the certificates by itself:

```bash
sudo mkdir -p /var/log/caddy
sudo docker run -d --name caddy --restart unless-stopped --network host -v /opt/csv-analyser/deploy/caddy:/etc/caddy:ro -v /var/lib/csv-analyser/site:/srv/site:ro -v /var/lib/csv-analyser/shares/public:/srv/shares:ro -v caddy_data:/data -v caddy_config:/config -v /var/log/caddy:/var/log/caddy caddy:2
```

What the Caddyfile does:
- `csv.jlbou.dev`: the product site at `/` (a Content-Security-Policy that allows only the site's
  own files, and a 404 page), the analyzer at `/app/`, the upload bridge at `/upload`, uploads up
  to 32 MB, access log with shortened IPs kept 30 days, and the privacy page at `/privacy`. Delete
  links made before the analyzer moved (`/?delete=…`) are redirected to `/app/?delete=…`.
- `s.jlbou.dev`: shared reports, on their own origin (report text comes from users), with
  `noindex`, `Referrer-Policy: no-referrer` (the link's address never reaches the map tile
  server) and a Content-Security-Policy that only allows the report's own inline code (with `eval`,
  which Vega needs to draw charts) and the map tiles. Missing or expired links show `static/expired.html`.
- `jlbou.dev` and `www`: a temporary (302) redirect to the app until there is a main site.

After changing the Caddyfile (`git pull`), apply it without downtime:

```bash
sudo docker exec caddy caddy validate --config /etc/caddy/Caddyfile && sudo docker exec caddy caddy reload --config /etc/caddy/Caddyfile
```

## 4. Daily clean-up of expired share links

```bash
sudo cp /opt/csv-analyser/deploy/systemd/csv-analyser-purge.* /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now csv-analyser-purge.timer
```

Run it by hand with `sudo systemctl start csv-analyser-purge`; see when it last ran with
`systemctl list-timers csv-analyser-purge.timer` and what it did with
`journalctl -u csv-analyser-purge`.

## Updating

```bash
cd /opt/csv-analyser && git pull && sh deploy/update.sh
```

## Checking it works

- `curl -s https://csv.jlbou.dev/app/_stcore/health` answers `ok`; `curl -sI https://csv.jlbou.dev` answers `200`;
  `curl -sI https://jlbou.dev` answers `302`.
- Upload bridge: `curl -s -o /dev/null -w '%{http_code} %{redirect_url}\n' -F file=@/opt/csv-analyser/data/clients_purchases.csv https://csv.jlbou.dev/upload`
  answers `303 https://csv.jlbou.dev/app/?file=…`.
- `sudo docker ps` shows `csv-analyser`, `csv-bridge`, `csv-web` and `caddy` as `Up`;
  `curl -s https://csv.jlbou.dev/beta/healthz` answers `{"ok":true}`.
- `curl -sI https://s.jlbou.dev/doesnotexist` answers `404` with the expired page.
- Logs: `sudo docker logs --tail 50 csv-analyser`, `sudo docker logs --tail 50 csv-bridge`, `sudo docker logs --tail 50 caddy`.
- Memory while analysing a big file: `sudo docker stats --no-stream; free -h`.

## Usage statistics

Two sources, both without cookies:

- **Visits** (Caddy access log, `/var/log/caddy/csv.log`): client IPs are cut to /24 (IPv4) and
  /48 (IPv6) before they are written, and files older than 30 days are deleted. Read them with
  [GoAccess](https://goaccess.io) in the terminal (`sudo apt -y install goaccess` once):

  ```bash
  sudo goaccess /var/log/caddy/csv.log --log-format=CADDY
  ```

- **What people do in the app** (`utils/usage.py`): one line per visit, upload, failed upload and
  report, with a random per-session id and the shape of the data (rows, columns, MB), never file
  names or contents. A summary per day:

  ```bash
  sudo docker exec csv-analyser python -m utils.usage
  ```

  Neither source can tell whether someone comes back on another day: that needs accounts.

- **Visits as plain text** (`deploy/visits.py`, standard library only): per day, visitors, pages,
  uploads, errors and bots, then the most visited pages and the sites people come from:

  ```bash
  sudo python3 /opt/csv-analyser/deploy/visits.py --days 7
  ```

Shortcuts on the server, added once to `~/.bashrc`:

```bash
stats()  { sudo docker exec csv-web python -m utils.usage "$@"; }
visits() { sudo python3 /opt/csv-analyser/deploy/visits.py "$@"; }
```

## Performance

One core of this VPS is about 6 times slower than a recent laptop. The 43 MB, 90-column Airbnb
file takes about 13 s; typical files of a few MB take a few seconds. A plan with dedicated cores
is the fix if real users bring large files.
