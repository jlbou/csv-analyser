"""Visits to csv.jlbou.dev, from Caddy's access log, as plain text in the terminal.

    sudo python3 /opt/csv-analyser/deploy/visits.py            # last 7 days
    sudo python3 /opt/csv-analyser/deploy/visits.py --days 30
    sudo python3 /opt/csv-analyser/deploy/visits.py --add-me "${SSH_CLIENT%% *}"

Only the standard library: it runs with the server's own python3, outside Docker.
IPs in the log are already shortened (/24, /48) by Caddy; a "visitor" is one shortened
IP with one browser on one day, so it is an estimate. Bots (crawlers, scanners, scripts)
are counted apart, and files the pages load (scripts, styles, fonts) are left out, as are
the calls of Streamlit tabs left open since before the move (/_stcore/…): they are a
browser retrying on its own, not a person.

A visitor is someone whose browser also loaded the page's own files (/static/…) that day:
a real browser fetches the stylesheet and the font, while scripts that only pretend to be
one (from cloud servers, with a browser's User-Agent) ask for pages and nothing else. Their
pages count as bots. The cost: someone back within a day, with those files still cached,
is not counted again on the second day.

Your own visits: --add-me IP marks the network of that address as yours (shortened the
way Caddy shortens it, so the file holds no full address). Requests from it are counted
in their own column, "Own", not as visitors. Over SSH, "${SSH_CLIENT%% *}" is the address
you are connecting from, which is also the one your browser uses on that network.
"""
import argparse
import gzip
import ipaddress
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

LOG_DIR = Path("/var/log/caddy")
OWN_FILE = Path("/var/lib/csv-visits/own-networks.txt")
BOT = re.compile(r"bot|crawl|spider|slurp|curl|wget|python|httpx|go-http|java/|scan|headless|"
                 r"facebookexternalhit|preview|monitor|uptime|zgrab|masscan|nmap", re.I)
PROBE = re.compile(r"^/(\.env|\.git|\.svn|wp-|xmlrpc|phpmyadmin|cgi-bin|vendor/|admin|config)"
                   r"|/\.(?!well-known/)", re.I)   # any hidden file or folder: /api/.env, /.hg/requires
NOT_A_PAGE = re.compile(r"^/(static/|app/static/|beta/static/|favicon|robots\.txt|sitemap\.xml|"
                        r"llms\.txt|ads\.txt|app-ads\.txt|\.well-known/)|/healthz$|/part$")   # files crawlers check
STREAMLIT = re.compile(r"/_stcore/")
UPLOADS = ("/upload", "/beta/analyses", "/app/analyses", "/es/app/analyses")
# One analysis page per upload, each at its own random address: counted as one line.
ANALYSIS_PAGE = re.compile(r"^(/beta|/app|/es/app)/a/[^/]+")
PAGE_FILES = re.compile(r"^/(app/|beta/)?static/")   # what only a real browser loads with a page
# The pages the site has: anything else (sellers.json, humans.txt, ...) is a crawler checking
# for a file, not a page someone reads, whatever status it got.
SITE_PAGES = re.compile(r"^(/|/es/?|/privacy|/es/privacy|/404\.html)$|^(/es)?/app(/|$)|^/beta(/|$)")
OWN_SITE = "jlbou.dev"


def read_lines(log_dir: Path):
    """The current log and the rolled ones (Caddy may gzip those)."""
    for path in sorted(log_dir.glob("csv*.log*")):
        opener = gzip.open if path.suffix == ".gz" else open
        try:
            with opener(path, "rt", encoding="utf-8", errors="replace") as f:
                yield from f
        except OSError:
            continue


def shorten(ip: str) -> str:
    """85.87.13.200 -> 85.87.13.0, 2a01:4f8:1:2::5 -> 2a01:4f8:1:: (Caddy's ip_mask 24 48)."""
    address = ipaddress.ip_address(ip.strip())
    bits = 24 if address.version == 4 else 48
    return str(ipaddress.ip_network(f"{address}/{bits}", strict=False).network_address)


def read_own(path: Path) -> set[str]:
    """The networks marked as yours: one per line, # starts a comment."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return set()
    return {line.split("#")[0].strip() for line in lines if line.split("#")[0].strip()}


def add_own(path: Path, ip: str, today: datetime | None = None) -> str:
    network = shorten(ip)
    if network not in read_own(path):
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"{network}  # added {(today or datetime.now(timezone.utc)):%Y-%m-%d}\n")
    return network


def summarize(lines, days: int, now: datetime | None = None, own: set[str] = frozenset()) -> dict:
    now = now or datetime.now(timezone.utc)
    since = (now - timedelta(days=days - 1)).date()
    per_day = defaultdict(lambda: {"visitors": set(), "pages": 0, "bots": 0, "uploads": 0, "errors": 0,
                                   "streamlit": 0, "own": 0})
    pages, referrers = Counter(), Counter()
    loaded_files = set()          # (day, address, browser) that fetched the page's own files
    page_views = defaultdict(list)  # (day, address, browser) -> [(page, referrer host)]
    failed = Counter()              # (day, address, browser) -> requests that failed (4xx, 5xx)
    for line in lines:
        try:
            entry = json.loads(line)
            request = entry["request"]
            day = datetime.fromtimestamp(float(entry["ts"]), timezone.utc).date()
        except (ValueError, KeyError, TypeError):
            continue
        if day < since:
            continue
        stats = per_day[day]
        path = urlsplit(request.get("uri", "/")).path or "/"
        agent = " ".join(request.get("headers", {}).get("User-Agent", [""]))
        status = int(entry.get("status", 0))
        if STREAMLIT.search(path):
            stats["streamlit"] += 1
            continue
        if (request.get("client_ip") or request.get("remote_ip")) in own:
            stats["own"] += 1
            continue
        if BOT.search(agent) or not agent or PROBE.search(path):
            stats["bots"] += 1
            continue
        if request.get("method") == "POST" and path in UPLOADS and status < 400:
            stats["uploads"] += 1
        who = (day, request.get("client_ip") or request.get("remote_ip"), agent)
        if PAGE_FILES.search(path) and status < 400:      # 304 too: the browser asked
            loaded_files.add(who)
        if status >= 400:                                 # a person's, or a scanner's guess: decided below
            failed[who] += 1
        if (request.get("method") != "GET" or NOT_A_PAGE.search(path) or status >= 400
                or not SITE_PAGES.search(path)):
            continue
        referrer = " ".join(request.get("headers", {}).get("Referer", []))
        host = urlsplit(referrer).hostname or ""
        page_views[who].append((ANALYSIS_PAGE.sub(r"\1/a/…", path), host))
    # Only now is it known who loaded the page's files: a person, or a script posing as a browser.
    for who, count in failed.items():
        per_day[who[0]]["errors" if who in loaded_files else "bots"] += count
    for who, views in page_views.items():
        stats = per_day[who[0]]
        if who not in loaded_files:
            stats["bots"] += len(views)
            continue
        stats["pages"] += len(views)
        stats["visitors"].add(who[1:])
        for page, host in views:
            pages[page] += 1
            if host and not host.endswith(OWN_SITE):
                referrers[host] += 1
    return {"days": dict(sorted(per_day.items())), "pages": pages, "referrers": referrers, "since": since}


def networks(lines, days: int, own: set[str], now: datetime | None = None) -> list[tuple]:
    """Who sends the most requests, by network (as shortened in the log), bots left out: to find
    your own. (network, requests, pages, uploads, days seen, is it marked as yours), busiest first."""
    now = now or datetime.now(timezone.utc)
    since = (now - timedelta(days=days - 1)).date()
    seen = defaultdict(lambda: {"requests": 0, "pages": 0, "uploads": 0, "days": set()})
    for line in lines:
        try:
            entry = json.loads(line)
            request = entry["request"]
            day = datetime.fromtimestamp(float(entry["ts"]), timezone.utc).date()
        except (ValueError, KeyError, TypeError):
            continue
        path = urlsplit(request.get("uri", "/")).path or "/"
        agent = " ".join(request.get("headers", {}).get("User-Agent", [""]))
        if day < since or BOT.search(agent) or not agent or PROBE.search(path) or STREAMLIT.search(path):
            continue
        network = request.get("client_ip") or request.get("remote_ip") or "?"
        n = seen[network]
        n["requests"] += 1
        n["days"].add(day)
        status = int(entry.get("status", 0))
        if request.get("method") == "POST" and path in UPLOADS and status < 400:
            n["uploads"] += 1
        elif request.get("method") == "GET" and not NOT_A_PAGE.search(path) and status < 400:
            n["pages"] += 1
    rows = [(net, v["requests"], v["pages"], v["uploads"], len(v["days"]), net in own) for net, v in seen.items()]
    return sorted(rows, key=lambda r: -r[1])


def render_networks(rows, top: int = 15) -> str:
    out = ["Busiest networks (bots left out). Mark yours with --add-me <one of these>", "",
           f"{'Network':<24}{'Requests':>9}{'Pages':>7}{'Uploads':>9}{'Days':>6}  Yours"]
    out += [f"{net:<24}{req:>9}{pages:>7}{ups:>9}{days:>6}  {'yes' if mine else ''}"
            for net, req, pages, ups, days, mine in rows[:top]] or ["(nothing in the log for these days)"]
    return "\n".join(out)


def render(summary: dict, top: int = 8) -> str:
    out = [f"Visits since {summary['since']:%d %b %Y} (bots and page files left out)", "",
           f"{'Day':<12}{'Visitors':>9}{'Pages':>7}{'Uploads':>9}{'Errors':>8}{'Bots':>7}{'Own':>6}"]
    totals = Counter()
    for day, s in summary["days"].items():
        row = {"visitors": len(s["visitors"]), "pages": s["pages"], "uploads": s["uploads"],
               "errors": s["errors"], "bots": s["bots"], "own": s["own"]}
        totals.update(row)
        out.append(f"{day:%a %d %b}  {row['visitors']:>9}{row['pages']:>7}{row['uploads']:>9}"
                   f"{row['errors']:>8}{row['bots']:>7}{row['own']:>6}")
    leftovers = sum(s["streamlit"] for s in summary["days"].values())
    if not summary["days"]:
        out.append("(nothing in the log for these days)")
    else:
        out.append(f"{'Total':<12}{totals['visitors']:>9}{totals['pages']:>7}{totals['uploads']:>9}"
                   f"{totals['errors']:>8}{totals['bots']:>7}{totals['own']:>6}")
    for title, counter in (("Most visited pages", summary["pages"]), ("Coming from", summary["referrers"])):
        out += ["", title]
        out += [f"  {count:>5}  {name}" for name, count in counter.most_common(top)] or ["  (none)"]
    if leftovers:
        out += ["", f"Left out: {leftovers:,} calls from Streamlit tabs still open since before the move (/_stcore/)"]
    return "\n".join(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--days", type=int, default=7, help="how many days back (default 7)")
    parser.add_argument("--log-dir", type=Path, default=LOG_DIR)
    parser.add_argument("--own-file", type=Path, default=OWN_FILE)
    parser.add_argument("--add-me", metavar="IP", help='mark the network of IP as yours (over SSH: "${SSH_CLIENT%%%% *}")')
    parser.add_argument("--networks", action="store_true", help="the busiest networks, to find your own")
    args = parser.parse_args()
    if args.networks:
        print(render_networks(networks(read_lines(args.log_dir), max(args.days, 1), read_own(args.own_file))))
        return
    if args.add_me is not None:
        try:
            network = add_own(args.own_file, args.add_me)
        except ValueError:
            parser.error(f"not an IP address: {args.add_me!r} (over SSH, SSH_CLIENT may be empty under sudo: "
                         "pass it from your own shell, as in the docstring)")
        print(f"{network} is now counted as yours ({args.own_file}).")
        return
    print(render(summarize(read_lines(args.log_dir), max(args.days, 1), own=read_own(args.own_file))))


if __name__ == "__main__":
    main()
