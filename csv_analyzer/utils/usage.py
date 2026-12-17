"""Anonymous usage counts, to learn whether people use the app (ADR-0001, step 2).

One JSON line per event in the file named by the USAGE_LOG environment variable;
without it (local runs) nothing is written.

What is recorded: the time, the kind of event, a random id per analysis
(not stored in the browser, so it can't follow anyone across visits), the
language of the page (en, es) and the shape of the data: rows, columns and size.
Never file names or contents. Events written before languages existed count as English.

Logging must never break the app: every error here is swallowed.
"""
import json
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from statistics import median

ENV_VAR = "USAGE_LOG"
EVENTS = ("visit", "upload", "upload_error", "report", "share_created", "share_deleted")


def log_event(kind: str, session: str, rows: int | None = None, columns: int | None = None,
              size_bytes: int | None = None, path: str | None = None, lang: str = "en") -> None:
    """Append one event. path defaults to $USAGE_LOG; no path means do nothing."""
    path = path or os.environ.get(ENV_VAR)
    if not path or kind not in EVENTS:
        return
    event = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "event": kind, "session": session,
             "lang": lang}
    if rows is not None:
        event.update(rows=int(rows), columns=int(columns))
    if size_bytes is not None:
        event["mb"] = round(size_bytes / 1_048_576, 2)
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(event) + "\n")
    except OSError:
        pass


def summarize(lines) -> list[dict]:
    """Per day: sessions, uploads (and how many in Spanish), failed uploads, reports, share links,
    median rows and MB of uploads."""
    days: dict[str, dict] = defaultdict(lambda: {"sessions": set(), "events": Counter(), "rows": [], "mb": [],
                                                 "uploads_es": 0})
    for line in lines:
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        day = days[event["ts"][:10]]
        day["sessions"].add(event["session"])
        day["events"][event["event"]] += 1
        if event["event"] == "upload":
            day["uploads_es"] += event.get("lang") == "es"
            day["rows"].append(event.get("rows", 0))
            day["mb"].append(event.get("mb", 0))
    return [{
        "day": d,
        "sessions": len(v["sessions"]),
        "uploads": v["events"]["upload"],
        "uploads_es": v["uploads_es"],
        "failed": v["events"]["upload_error"],
        "reports": v["events"]["report"],
        "shares": v["events"]["share_created"],
        "median_rows": int(median(v["rows"])) if v["rows"] else 0,
        "median_mb": round(median(v["mb"]), 2) if v["mb"] else 0,
    } for d, v in sorted(days.items())]


def main(argv: list[str]) -> None:
    """python -m csv_analyzer.utils.usage [file]: a table per day."""
    path = argv[1] if len(argv) > 1 else os.environ.get(ENV_VAR)
    if not path or not os.path.exists(path):
        print("No usage log yet.")
        return
    with open(path, encoding="utf-8") as f:
        rows = summarize(f)
    header = ["day", "sessions", "uploads", "uploads_es", "failed", "reports", "shares", "median_rows", "median_mb"]
    print("  ".join(f"{h:>11}" for h in header))
    for row in rows:
        print("  ".join(f"{row[h]!s:>11}" for h in header))


if __name__ == "__main__":
    main(sys.argv)
