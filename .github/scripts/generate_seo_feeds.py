#!/usr/bin/env python3
"""Regenerate sitemap.xml and feed.xml from the site's actual pages.

Deterministic on purpose: identical source data produces byte-identical XML,
so the price workflow can run it every 4h without causing no-op commits.

lastmod rules:
  * price-driven pages -> latest published rate date from data/history.json
  * blog articles      -> dateModified / datePublished from their JSON-LD
  * other pages        -> their previous sitemap value (or the rate date)
"""
import glob
import html
import json
import os
import re
from datetime import datetime, timezone
from email.utils import format_datetime

SITE = "https://goldpricenepal.online"

PRICE_GLOBS = (
    "index.html", "24k-gold-price-nepal.html", "22k-gold-price-nepal.html",
    "18k-gold-price-nepal.html", "silver-price-nepal.html", "history.html",
    "gold-calculator.html", "gold-vs-fd-calculator.html", "gold-what-if-calculator.html",
    "widget.html", "gold-price-*.html", "ne/index.html",
)


def read(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        return ""


def write_if_changed(path, content):
    if read(path) == content:
        print(f"{path} unchanged — skipping write")
        return False
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(content)
    print(f"{path} regenerated")
    return True


def meta(text, name):
    m = re.search(r'<meta name="' + re.escape(name) + r'" content="([^"]*)"', text)
    return html.unescape(m.group(1)) if m else ""


def schema_date(text, key):
    m = re.search(r'"' + key + r'"\s*:\s*"(\d{4}-\d{2}-\d{2})"', text)
    return m.group(1) if m else ""


def latest_rate_date():
    try:
        with open("data/history.json") as fh:
            history = json.load(fh)
        dates = [h["date"] for h in history if h.get("date")]
        if dates:
            return max(dates)
    except Exception:
        pass
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def page_path(filename):
    if filename == "index.html":
        return "/"
    if filename == "ne/index.html":
        return "/ne/"
    return "/" + filename[:-5]  # drop .html


def is_price_page(filename):
    return any(
        fnmatch(filename, pattern) for pattern in PRICE_GLOBS
    )


def fnmatch(name, pattern):
    """Tiny glob matcher (only '*' is needed here)."""
    if "*" not in pattern:
        return name == pattern
    prefix, suffix = pattern.split("*", 1)
    return name.startswith(prefix) and name.endswith(suffix)


def existing_sitemap_values():
    values = {}
    for m in re.finditer(
        r"<url>\s*<loc>([^<]+)</loc>\s*<lastmod>([^<]+)</lastmod>"
        r"\s*<changefreq>([^<]+)</changefreq>\s*<priority>([^<]+)</priority>",
        read("sitemap.xml"),
    ):
        values[m.group(1)] = (m.group(2), m.group(3), m.group(4))
    return values


def collect_pages(rate_date):
    """Return (ordered list of (loc, lastmod, freq, priority), articles)."""
    old = existing_sitemap_values()
    pages, articles = [], []

    filenames = sorted(f for f in glob.glob("*.html") if f not in ("404.html", "widget-frame.html"))
    filenames += ["ne/index.html", "blog/index.html"]
    filenames += sorted(f for f in glob.glob("blog/*.html") if f != "blog/index.html")

    for filename in filenames:
        text = read(filename)
        if filename.startswith("blog/") and filename != "blog/index.html":
            slug = os.path.basename(filename)[:-5]
            loc = f"{SITE}/blog/{slug}"
            pub = schema_date(text, "datePublished") or rate_date
            mod = schema_date(text, "dateModified") or pub
            freq, priority = old.get(loc, ("", "weekly", "0.6"))[1:]
            pages.append((loc, mod, freq, priority))
            title = re.search(r"<title>(.*?)</title>", text, re.S | re.I)
            articles.append({
                "title": html.unescape(title.group(1)).strip() if title else slug,
                "loc": loc,
                "pub": pub,
                "description": meta(text, "description"),
            })
            continue

        loc = SITE + ("/blog/" if filename == "blog/index.html" else page_path(filename))
        if is_price_page(filename):
            mod = rate_date
            freq, priority = old.get(loc, ("", "daily", "0.9"))[1:]
        else:
            mod = old.get(loc, (rate_date, "monthly", "0.5"))[0]
            freq, priority = old.get(loc, (rate_date, "monthly", "0.5"))[1:]
        pages.append((loc, mod, freq, priority))

    return pages, articles


def build_sitemap(pages):
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"',
        '        xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"',
        '        xsi:schemaLocation="http://www.sitemaps.org/schemas/sitemap/0.9',
        '          http://www.sitemaps.org/schemas/sitemap/0.9/sitemap.xsd">',
    ]
    for loc, mod, freq, priority in pages:
        lines += [
            "  <url>",
            f"    <loc>{html.escape(loc)}</loc>",
            f"    <lastmod>{mod}</lastmod>",
            f"    <changefreq>{freq}</changefreq>",
            f"    <priority>{priority}</priority>",
            "  </url>",
        ]
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"


def rfc822(date_str):
    dt = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    return format_datetime(dt, usegmt=True)


def build_feed(articles, rate_date):
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">',
        "  <channel>",
        "    <title>Gold Price Nepal Blog</title>",
        f"    <link>{SITE}/blog/</link>",
        "    <description>Guides and data on Nepal's daily gold and silver prices.</description>",
        "    <language>en</language>",
        f'    <atom:link href="{SITE}/feed.xml" rel="self" type="application/rss+xml" />',
        f"    <lastBuildDate>{rfc822(rate_date)}</lastBuildDate>",
    ]
    for a in sorted(articles, key=lambda x: (x["pub"], x["loc"]), reverse=True):
        lines += [
            "    <item>",
            f"      <title>{html.escape(a['title'])}</title>",
            f"      <link>{html.escape(a['loc'])}</link>",
            f'      <guid isPermaLink="true">{html.escape(a["loc"])}</guid>',
            f"      <pubDate>{rfc822(a['pub'])}</pubDate>",
            f"      <description>{html.escape(a['description'])}</description>",
            "    </item>",
        ]
    lines += ["  </channel>", "</rss>"]
    return "\n".join(lines) + "\n"


def main():
    rate_date = latest_rate_date()
    pages, articles = collect_pages(rate_date)
    write_if_changed("sitemap.xml", build_sitemap(pages))
    write_if_changed("feed.xml", build_feed(articles, rate_date))
    print(f"SEO feeds: {len(pages)} URLs, {len(articles)} articles, rate date {rate_date}")


if __name__ == "__main__":
    main()
