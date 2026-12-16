"""Build the static product site served by Caddy at csv.jlbou.dev.

    python -m csv_analyzer.website.build --out /path/to/folder

Writes the landing page, a 404 page, sitemap.xml, robots.txt, llms.txt and the static
assets. Everything is plain files: crawlers and AI assistants get the full text without
running JavaScript.
"""
import argparse
import hashlib
import json
import os
import shutil
from datetime import date
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from csv_analyzer.website import content

HERE = Path(__file__).resolve().parent
SITE_URL = os.environ.get("SITE_URL", "https://csv.jlbou.dev").rstrip("/")
# Pages listed in the sitemap: path -> file the build writes (privacy is served by Caddy).
PAGES = ["/", "/privacy"]


def structured_data(site_url: str) -> str:
    """JSON-LD: what the tool is and the FAQ, for search engines and AI assistants."""
    data = [
        {
            "@context": "https://schema.org",
            "@type": "WebApplication",
            "name": content.NAME,
            "url": f"{site_url}/",
            "description": content.DESCRIPTION,
            "applicationCategory": "BusinessApplication",
            "operatingSystem": "Any (runs in the browser)",
            "isAccessibleForFree": True,
            "offers": {"@type": "Offer", "price": "0", "priceCurrency": "EUR"},
            "featureList": [title for title, _ in content.FEATURES]
                           + ["Detects number, date, category, identifier and coordinate columns",
                              "Detects the separator and the encoding"],
            "author": {"@type": "Person", "name": content.AUTHOR, "url": content.AUTHOR_URL},
            "sameAs": [content.SOURCE_URL],
        },
        {
            "@context": "https://schema.org",
            "@type": "FAQPage",
            "mainEntity": [
                {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
                for q, a in content.FAQ
            ],
        },
    ]
    # "</" can't appear inside a <script> element; JSON allows escaping the slash.
    return json.dumps(data, ensure_ascii=False, indent=1).replace("</", "<\\/")


def llms_txt(site_url: str) -> str:
    """A plain summary for AI assistants (see llmstxt.org)."""
    lines = [f"# {content.NAME}", "", f"> {content.DESCRIPTION}", "",
             f"Open the tool: {site_url}/app/", "", "## What it does", ""]
    lines += [f"- {title}: {text}" for title, text in content.FEATURES]
    lines += ["", "## Column types it recognizes", ""]
    lines += [f"- {name}: {how} (for example `{example}`)" for name, how, example in content.COLUMN_TYPES]
    lines += ["", "## Questions", ""]
    for q, a in content.FAQ:
        lines += [f"### {q}", "", a, ""]
    lines += ["## Links", "",
              f"- [Privacy]({site_url}/privacy): what is kept and for how long",
              f"- [Source code]({content.SOURCE_URL})", ""]
    return "\n".join(lines)


def sitemap(site_url: str, today: date) -> str:
    urls = "".join(f"  <url><loc>{site_url}{path}</loc><lastmod>{today.isoformat()}</lastmod></url>\n"
                   for path in PAGES)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + urls + "</urlset>\n")


def robots(site_url: str) -> str:
    # The tool itself has nothing for crawlers to read; the upload address takes no GETs.
    return f"User-agent: *\nDisallow: /app/\nDisallow: /es/app/\n\nSitemap: {site_url}/sitemap.xml\n"


def asset_url(path: str) -> str:
    """/static/<path>?v=<content hash>: a new version is a new address, so browsers never keep
    an old script or stylesheet after a deploy (Caddy lets them cache /static for a day)."""
    digest = hashlib.sha256((HERE / "static" / path).read_bytes()).hexdigest()[:10]
    return f"/static/{path}?v={digest}"


def build(out: Path, site_url: str = SITE_URL, today: date | None = None) -> list[Path]:
    today = today or date.today()
    env = Environment(loader=FileSystemLoader(HERE / "templates"),
                      autoescape=select_autoescape(["html"]), trim_blocks=True, lstrip_blocks=True)
    env.globals["asset"] = asset_url
    context = {"c": content, "site_url": site_url, "year": today.year,
               "structured_data": structured_data(site_url)}

    out.mkdir(parents=True, exist_ok=True)
    shutil.copytree(HERE / "static", out / "static", dirs_exist_ok=True)
    # Chart and map libraries for the analyzer's pages (also embedded in downloaded reports).
    shutil.copytree(HERE.parent / "utils" / "vendor", out / "static" / "vendor", dirs_exist_ok=True)
    files = {
        "index.html": env.get_template("index.html").render(**context, canonical=f"{site_url}/"),
        "404.html": env.get_template("404.html").render(**context, canonical=None),
        "sitemap.xml": sitemap(site_url, today),
        "robots.txt": robots(site_url),
        "llms.txt": llms_txt(site_url),
    }
    written = []
    for name, text in files.items():
        path = out / name
        path.write_text(text, encoding="utf-8")
        written.append(path)
    return written


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", required=True, type=Path, help="folder to write the site into")
    args = parser.parse_args()
    for path in build(args.out):
        print(path)


if __name__ == "__main__":
    main()
