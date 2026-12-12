"""Optional free price snapshot (Stooq, then Yahoo). Used only as context."""
from __future__ import annotations

import json
import urllib.parse
import urllib.request

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) GoldNewsDesk/1.0"}
STOOQ = "https://stooq.com/q/l/?s=xauusd+xagusd&f=sd2t2ohlcv&h&e=csv"
YAHOO = "https://query1.finance.yahoo.com/v8/finance/chart/{}?range=5d&interval=1d"


def _get(url: str) -> str | None:
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=7) as r:
            return r.read().decode("utf-8", "replace")
    except Exception:
        return None


def _num(value) -> float | None:
    try:
        return float(value)
    except Exception:
        return None


def _from_stooq() -> dict | None:
    text = _get(STOOQ)
    if not text:
        return None
    rows = [line.split(",") for line in text.strip().splitlines() if line.count(",") >= 6]
    out: dict[str, dict] = {}
    for row in rows[1:]:
        symbol = row[0].strip().lower()
        if symbol not in ("xauusd", "xagusd"):
            continue
        close, open_ = _num(row[6]), _num(row[3])
        if not close:
            continue
        change = round((close - open_) / open_ * 100, 2) if open_ else None
        out[symbol] = {"price": round(close, 2), "change": change}
    return {"gold": out.get("xauusd"), "silver": out.get("xagusd")} if out else None


def _from_yahoo(symbol: str) -> dict | None:
    text = _get(YAHOO.format(urllib.parse.quote(symbol, safe="")))
    if not text:
        return None
    try:
        meta = json.loads(text)["chart"]["result"][0]["meta"]
    except Exception:
        return None
    price = _num(meta.get("regularMarketPrice"))
    prev = _num(meta.get("chartPreviousClose")) or _num(meta.get("previousClose"))
    if not price:
        return None
    change = round((price - prev) / prev * 100, 2) if prev else None
    return {"price": round(price, 2), "change": change}


def snapshot() -> dict | None:
    data = _from_stooq()
    gold = (data or {}).get("gold") or _from_yahoo("GC=F")
    silver = (data or {}).get("silver") or _from_yahoo("SI=F")
    if not gold and not silver:
        return None
    ratio = None
    if gold and silver and silver.get("price"):
        ratio = round(gold["price"] / silver["price"], 1)
    return {"gold": gold, "silver": silver, "ratio": ratio}
