# Deploying to a VPS

The public app at **https://csv.jlbou.dev** runs on a small VPS (Ubuntu 24.04, 2 vCPU, 2 GB RAM):
the Docker image from this repository, behind [Caddy](https://caddyserver.com) for HTTPS.
Why a VPS and not Cloud Run: [ADR-0002](adr/0002-host-the-container-on-a-vps-instead-of-cloud-run.md).

```
browser ──https──▶ Caddy (:443, certificate from Let's Encrypt) ──▶ app container (127.0.0.1:8080)
```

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
sudo install -d -o 10001 -g 10001 /var/lib/csv-analyser
sudo docker run -d --name csv-analyser --restart unless-stopped -p 127.0.0.1:8080:8080 --memory 1400m --memory-swap 2g -e USAGE_LOG=/data/usage.jsonl -v /var/lib/csv-analyser:/data csv-analyser
```

- `127.0.0.1:8080`: the app is reachable only from the server itself. Docker opens published
  ports without going through `ufw`, so publishing on all interfaces would expose it unencrypted.
- `--memory`: a huge upload restarts the app, not the server.
- `USAGE_LOG` + `/var/lib/csv-analyser`: anonymous usage counts (see below). The folder belongs
  to uid 10001, the user the container runs as.

## 3. Domain and HTTPS

1. DNS (Cloudflare): `A` records for `csv`, `@` and `www` → the server's IP, proxy status
   **DNS only** (with the proxy on, Cloudflare answers with its own addresses and Caddy can't
   get certificates the simple way).
2. Caddy, which gets and renews the certificates by itself. `jlbou.dev` redirects to the app
   for now, with a temporary (302) redirect so browsers don't remember it once a main site
   takes its place:

```bash
sudo mkdir -p /opt/caddy && printf 'csv.jlbou.dev {\n\tencode zstd gzip\n\trequest_body {\n\t\tmax_size 32MB\n\t}\n\treverse_proxy 127.0.0.1:8080\n}\n\njlbou.dev, www.jlbou.dev {\n\tredir https://csv.jlbou.dev{uri} 302\n}\n' | sudo tee /opt/caddy/Caddyfile
sudo docker run -d --name caddy --restart unless-stopped --network host -v /opt/caddy/Caddyfile:/etc/caddy/Caddyfile:ro -v caddy_data:/data -v caddy_config:/config caddy:2
```

After editing the Caddyfile, apply it without downtime:

```bash
sudo docker exec caddy caddy validate --config /etc/caddy/Caddyfile && sudo docker exec caddy caddy reload --config /etc/caddy/Caddyfile
```

## Updating

```bash
cd /opt/csv-analyser && git pull && sudo docker build -t csv-analyser .
sudo docker rm -f csv-analyser && sudo docker run -d --name csv-analyser --restart unless-stopped -p 127.0.0.1:8080:8080 --memory 1400m --memory-swap 2g -e USAGE_LOG=/data/usage.jsonl -v /var/lib/csv-analyser:/data csv-analyser
```

## Checking it works

- `curl -s https://csv.jlbou.dev/_stcore/health` answers `ok`; `curl -sI https://jlbou.dev` answers `302` to the app.
- `sudo docker ps` shows `csv-analyser` and `caddy` as `Up`.
- Logs: `sudo docker logs --tail 50 csv-analyser`, `sudo docker logs --tail 50 caddy`.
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

## Performance

One core of this VPS is about 6 times slower than a recent laptop. The 43 MB, 90-column Airbnb
file takes about 13 s; typical files of a few MB take a few seconds. A plan with dedicated cores
is the fix if real users bring large files.
