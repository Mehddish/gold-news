"""Collect gold and silver headlines from free, keyless sources.

GDELT DOC 2.0 (no key, 15 minute updates) plus a few public RSS feeds.
When the network is blocked the app falls back to ./data/sample_news.json so
the dashboard still works for a demo, clearly marked as sample data.
"""
from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) GoldNewsDesk/1.0",
    "Accept": "application/json, application/rss+xml, application/xml, text/xml, */*",
}
TIMEOUT = 8

RSS_FEEDS = [
    ("Google News", "https://news.google.com/rss/search?q=(gold+OR+silver)+price+when:2d&hl=en-US&gl=US&ceid=US:en"),
    ("Google News", "https://news.google.com/rss/search?q=%22federal+reserve%22+(gold+OR+silver)+when:2d&hl=en-US&gl=US&ceid=US:en"),
    ("Kitco", "https://www.kitco.com/rss/KitcoNews.xml"),
    ("FXStreet", "https://www.fxstreet.com/rss/news"),
    ("Mining.com", "https://www.mining.com/feed/"),
]


def _gdelt_url() -> str:
    params = {
        "query": "(gold OR silver) sourcelang:english",
        "mode": "artlist",
        "format": "json",
        "maxrecords": "75",
        "timespan": "1d",
        "sort": "hybridrel",
    }
    return "https://api.gdeltproject.org/api/v2/doc/doc?" + urllib.parse.urlencode(params)


def _get(url: str) -> str | None:
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return r.read().decode("utf-8", "replace")
    except Exception:
        return None


def _clean(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


def _parse_date(value: str) -> datetime | None:
    value = (value or "").strip()
    if not value:
        return None
    try:
        dt = parsedate_to_datetime(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        pass
    try:  # GDELT style: 20261212T053000Z
        return datetime.strptime(value, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
    except Exception:
        pass
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
    except Exception:
        return None


def _parse_rss(text: str, feed: str) -> list[dict]:
    out: list[dict] = []
    try:
        root = ET.fromstring(text.encode("utf-8"))
    except Exception:
        return out
    for node in root.iter():
        tag = node.tag.split("}")[-1]
        if tag not in ("item", "entry"):
            continue
        title = ""
        link = ""
        date = ""
        summary = ""
        source = feed
        for child in list(node):
            name = child.tag.split("}")[-1]
            if name == "title":
                title = _clean(child.text or "")
            elif name == "link":
                link = (child.text or "").strip() or child.attrib.get("href", "")
            elif name in ("pubDate", "published", "updated", "date"):
                date = (child.text or "").strip()
            elif name in ("description", "summary"):
                summary = _clean(child.text or "")[:300]
            elif name == "source":
                source = _clean(child.text or "") or feed
        if not title or not link:
            continue
        title = re.sub(r"\s+-\s+" + re.escape(source) + r"$", "", title)
        dt = _parse_date(date) or (datetime.now(timezone.utc) - timedelta(hours=8))
        out.append({"title": title, "url": link, "source": source,
                    "published": _iso(dt), "summary": summary})
    return out


def _parse_gdelt(text: str) -> list[dict]:
    try:
        data = json.loads(text)
    except Exception:
        return []
    out = []
    for a in data.get("articles", []) or []:
        title = _clean(a.get("title", ""))
        url = (a.get("url") or "").strip()
        if not title or not url:
            continue
        domain = (a.get("domain") or "").replace("www.", "")
        dt = _parse_date(a.get("seendate", "")) or datetime.now(timezone.utc)
        out.append({"title": title, "url": url, "source": domain or "GDELT",
                    "published": _iso(dt), "summary": ""})
    return out


def _key(item: dict) -> str:
    t = re.sub(r"[^a-z0-9 ]", " ", item["title"].lower())
    return " ".join(t.split())[:90]


def dedupe(items: list[dict]) -> list[dict]:
    seen_url, seen_title, out = set(), set(), []
    for it in items:
        u = it["url"].split("?")[0].rstrip("/")
        t = _key(it)
        if u in seen_url or t in seen_title:
            continue
        seen_url.add(u)
        seen_title.add(t)
        out.append(it)
    return out


def _sample(now: datetime) -> list[dict]:
    path = DATA / "sample_news.json"
    try:
        rows = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    out = []
    for r in rows:
        dt = now - timedelta(hours=float(r.get("hours_ago", 6)))
        out.append({"title": r["title"], "url": r.get("url", "#"),
                    "source": r.get("source", "نمونه"),
                    "published": _iso(dt), "summary": r.get("summary", "")})
    return out


def collect() -> tuple[list[dict], bool, str]:
    """Return (items, online, note)."""
    now = datetime.now(timezone.utc)
    jobs = [("gdelt", _gdelt_url())] + [(name, url) for name, url in RSS_FEEDS]
    raw: dict[str, str | None] = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = {pool.submit(_get, url): (name, url) for name, url in jobs}
        for fut, (name, url) in futures.items():
            raw[url] = fut.result()

    items: list[dict] = []
    ok_feeds = 0
    text = raw.get(_gdelt_url())
    if text:
        got = _parse_gdelt(text)
        if got:
            ok_feeds += 1
            items.extend(got)
    for name, url in RSS_FEEDS:
        text = raw.get(url)
        if not text:
            continue
        got = _parse_rss(text, name)
        if got:
            ok_feeds += 1
            items.extend(got)

    items = dedupe([i for i in items if len(i["title"]) > 15])
    if len(items) < 3:
        note = "اتصال به منابع خبری برقرار نشد. داده نمونه نمایش داده می‌شود."
        return _sample(now), False, note
    return items, True, f"{ok_feeds} منبع خبری پاسخ داد."
