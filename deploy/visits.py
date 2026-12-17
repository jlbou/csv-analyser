"""Visits to csv.jlbou.dev, from Caddy's access log, as plain text in the terminal.

    sudo python3 /opt/csv-analyser/deploy/visits.py            # last 7 days
    sudo python3 /opt/csv-analyser/deploy/visits.py --days 30

Only the standard library: it runs with the server's own python3, outside Docker.
IPs in the log are already shortened (/24, /48) by Caddy; a "visitor" is one shortened
IP with one browser on one day, so it is an estimate. Bots (crawlers, scanners, scripts)
are counted apart, and files the pages load (scripts, styles, fonts) are left out, as are
the calls of Streamlit tabs left open since before the move (/_stcore/…): they are a
browser retrying on its own, not a person.
"""
import argparse
import gzip
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

LOG_DIR = Path("/var/log/caddy")
BOT = re.compile(r"bot|crawl|spider|slurp|curl|wget|python|httpx|go-http|java/|scan|headless|"
                 r"facebookexternalhit|preview|monitor|uptime|zgrab|masscan|nmap", re.I)
PROBE = re.compile(r"^/(\.env|\.git|\.svn|wp-|xmlrpc|phpmyadmin|cgi-bin|vendor/|admin|config)", re.I)
NOT_A_PAGE = re.compile(r"^/(static/|app/static/|beta/static/|favicon|robots\.txt|sitemap\.xml|"
                        r"llms\.txt)|/healthz$|/part$")
STREAMLIT = re.compile(r"/_stcore/")
UPLOADS = ("/upload", "/beta/analyses", "/app/analyses", "/es/app/analyses")
# One analysis page per upload, each at its own random address: counted as one line.
ANALYSIS_PAGE = re.compile(r"^(/beta|/app|/es/app)/a/[^/]+")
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


def summarize(lines, days: int, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    since = (now - timedelta(days=days - 1)).date()
    per_day = defaultdict(lambda: {"visitors": set(), "pages": 0, "bots": 0, "uploads": 0, "errors": 0,
                                   "streamlit": 0})
    pages, referrers = Counter(), Counter()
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
        if BOT.search(agent) or not agent or PROBE.search(path):
            stats["bots"] += 1
            continue
        if status >= 400:
            stats["errors"] += 1
        if request.get("method") == "POST" and path in UPLOADS and status < 400:
            stats["uploads"] += 1
        if request.get("method") != "GET" or NOT_A_PAGE.search(path) or status >= 400:
            continue
        stats["pages"] += 1
        stats["visitors"].add((request.get("client_ip") or request.get("remote_ip"), agent))
        pages[ANALYSIS_PAGE.sub(r"\1/a/…", path)] += 1
        referrer = " ".join(request.get("headers", {}).get("Referer", []))
        host = urlsplit(referrer).hostname or ""
        if host and not host.endswith(OWN_SITE):
            referrers[host] += 1
    return {"days": dict(sorted(per_day.items())), "pages": pages, "referrers": referrers, "since": since}


def render(summary: dict, top: int = 8) -> str:
    out = [f"Visits since {summary['since']:%d %b %Y} (bots and page files left out)", "",
           f"{'Day':<12}{'Visitors':>9}{'Pages':>7}{'Uploads':>9}{'Errors':>8}{'Bots':>7}"]
    totals = Counter()
    for day, s in summary["days"].items():
        row = {"visitors": len(s["visitors"]), "pages": s["pages"], "uploads": s["uploads"],
               "errors": s["errors"], "bots": s["bots"]}
        totals.update(row)
        out.append(f"{day:%a %d %b}  {row['visitors']:>9}{row['pages']:>7}{row['uploads']:>9}"
                   f"{row['errors']:>8}{row['bots']:>7}")
    leftovers = sum(s["streamlit"] for s in summary["days"].values())
    if not summary["days"]:
        out.append("(nothing in the log for these days)")
    else:
        out.append(f"{'Total':<12}{totals['visitors']:>9}{totals['pages']:>7}{totals['uploads']:>9}"
                   f"{totals['errors']:>8}{totals['bots']:>7}")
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
    args = parser.parse_args()
    print(render(summarize(read_lines(args.log_dir), max(args.days, 1))))


if __name__ == "__main__":
    main()
