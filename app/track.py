"""Keep each day's score, then compare it with the next price move.

Every dashboard build writes today's scored headlines and the price at that
moment into SQLite. On the next day the move is filled in, so the weights can
be judged with numbers instead of opinion. No extra API key is needed.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone

from . import store

TEHRAN = timezone(timedelta(hours=3, minutes=30))
CALL = 0.15   # |direction| below this is not a call, only noise
NOISE = 0.15  # percent: a smaller price move says nothing
KEEP_DAYS = 60
BUCKETS = [("اثر ۶۵ و بیشتر", 65, 101), ("اثر ۴۵ تا ۶۴", 45, 65), ("اثر زیر ۴۵", 0, 45)]

SCHEMA = """
CREATE TABLE IF NOT EXISTS track_day(
  day TEXT PRIMARY KEY, at TEXT, gold REAL, silver REAL,
  pressure_gold REAL, pressure_silver REAL, items INTEGER,
  ret_gold REAL, ret_silver REAL, hours REAL, settled INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS track_signal(
  day TEXT, item_id TEXT, title TEXT, topic TEXT, source TEXT, url TEXT,
  direction REAL, impact INTEGER, w_gold REAL, w_silver REAL, at TEXT,
  gold_ret REAL, silver_ret REAL, PRIMARY KEY(day, item_id));
CREATE INDEX IF NOT EXISTS track_signal_day ON track_signal(day);
"""


def _db() -> sqlite3.Connection:
    conn = store.connect()
    conn.executescript(SCHEMA)
    conn.row_factory = sqlite3.Row
    return conn


def _num(value) -> float | None:
    try:
        return float(value)
    except Exception:
        return None


def capture(items: list[dict], market: dict | None, pressure: dict | None) -> None:
    """Write today's call. Safe to run again: the day keeps its first price."""
    market = market or {}
    gold = (market.get("gold") or {}).get("price")
    silver = (market.get("silver") or {}).get("price")
    pressure = pressure or {}
    now = datetime.now(TEHRAN)
    day = now.date().isoformat()
    stamp = now.isoformat(timespec="seconds")

    conn = _db()
    conn.execute(
        "INSERT OR IGNORE INTO track_day(day,at,gold,silver,pressure_gold,pressure_silver,items)"
        " VALUES(?,?,?,?,?,?,?)",
        (day, stamp, _num(gold), _num(silver),
         _num(pressure.get("gold")), _num(pressure.get("silver")), len(items)))
    for it in items:
        weights = it.get("weights") or {}
        conn.execute(
            "INSERT OR REPLACE INTO track_signal"
            "(day,item_id,title,topic,source,url,direction,impact,w_gold,w_silver,at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (day, it.get("id") or it.get("url", ""), (it.get("title") or "")[:300],
             it.get("topic", ""), it.get("source", ""), it.get("url", ""),
             float(it.get("direction") or 0), int(it.get("impact") or 0),
             float(weights.get("gold") or 0), float(weights.get("silver") or 0), stamp))
    conn.commit()
    conn.close()


def settle(market: dict | None) -> int:
    """Fill the price move for past days. Return how many days got a number."""
    market = market or {}
    gold = _num((market.get("gold") or {}).get("price"))
    silver = _num((market.get("silver") or {}).get("price"))
    if not gold:
        return 0

    now = datetime.now(TEHRAN)
    today = now.date().isoformat()
    conn = _db()
    rows = conn.execute(
        "SELECT day,at,gold,silver FROM track_day WHERE settled=0 AND day<? ORDER BY day",
        (today,)).fetchall()
    done = 0
    for row in rows:
        base = _num(row["gold"])
        conn.execute("UPDATE track_day SET settled=1 WHERE day=?", (row["day"],))
        if not base:
            continue
        gold_ret = round((gold - base) / base * 100, 3)
        silver_ret = None
        base_silver = _num(row["silver"])
        if silver and base_silver:
            silver_ret = round((silver - base_silver) / base_silver * 100, 3)
        hours = None
        try:
            started = datetime.fromisoformat(row["at"])
            hours = round((now - started).total_seconds() / 3600, 1)
        except Exception:
            pass
        conn.execute(
            "UPDATE track_day SET ret_gold=?, ret_silver=?, hours=? WHERE day=?",
            (gold_ret, silver_ret, hours, row["day"]))
        conn.execute(
            "UPDATE track_signal SET gold_ret=?, silver_ret=? WHERE day=? AND gold_ret IS NULL",
            (gold_ret, silver_ret, row["day"]))
        done += 1
    conn.commit()
    conn.close()
    return done


def _rate(hits: int, total: int) -> int | None:
    return round(100 * hits / total) if total else None


def _metal(rows: list[sqlite3.Row], key: str) -> dict:
    calls = [r for r in rows if abs(r["direction"]) >= CALL and r[key] is not None]
    hits = sum(1 for r in calls if abs(r[key]) >= NOISE and r["direction"] * r[key] > 0)
    judged = sum(1 for r in calls if abs(r[key]) >= NOISE)

    buckets = []
    for label, low, high in BUCKETS:
        group = [r for r in calls if low <= r["impact"] < high]
        b_hits = sum(1 for r in group if abs(r[key]) >= NOISE and r["direction"] * r[key] > 0)
        b_judged = sum(1 for r in group if abs(r[key]) >= NOISE)
        buckets.append({"label": label, "calls": len(group), "judged": b_judged,
                        "hits": b_hits, "rate": _rate(b_hits, b_judged)})

    topics: dict[str, list] = {}
    for r in calls:
        if abs(r[key]) < NOISE:
            continue
        t = topics.setdefault(r["topic"] or "other", [0, 0])
        t[0] += 1
        if r["direction"] * r[key] > 0:
            t[1] += 1
    by_topic = sorted(
        ({"topic": name, "judged": n, "hits": h, "rate": _rate(h, n)}
         for name, (n, h) in topics.items()),
        key=lambda x: -x["judged"])[:5]

    return {"calls": len(calls), "judged": judged, "hits": hits,
            "rate": _rate(hits, judged), "buckets": buckets, "topics": by_topic}


def _corr(pairs: list[tuple[float, float]]) -> float | None:
    if len(pairs) < 4:
        return None
    xs = [p[0] for p in pairs]
    ys = [p[1] for p in pairs]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    top = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx = sum((x - mx) ** 2 for x in xs) ** 0.5
    dy = sum((y - my) ** 2 for y in ys) ** 0.5
    if not dx or not dy:
        return None
    return round(top / (dx * dy), 2)


def report() -> dict:
    conn = _db()
    days = conn.execute(
        "SELECT day,at,gold,silver,pressure_gold,pressure_silver,items,"
        "ret_gold,ret_silver,hours FROM track_day ORDER BY day DESC LIMIT ?",
        (KEEP_DAYS,)).fetchall()
    signals = conn.execute(
        "SELECT direction,impact,topic,gold_ret,silver_ret FROM track_signal").fetchall()
    conn.close()

    settled = [d for d in days if d["ret_gold"] is not None]
    checked = [s for s in signals if s["gold_ret"] is not None]
    hours = [d["hours"] for d in settled if d["hours"]]
    window = round(sum(hours) / len(hours), 1) if hours else None

    day_calls = [d for d in settled if d["pressure_gold"] is not None]
    day_judged = [d for d in day_calls if abs(d["ret_gold"]) >= NOISE]
    day_hits = sum(1 for d in day_judged if d["pressure_gold"] * d["ret_gold"] > 0)

    silver_days = [d for d in settled if d["pressure_silver"] is not None and d["ret_silver"] is not None]
    silver_judged = [d for d in silver_days if abs(d["ret_silver"]) >= NOISE]
    silver_hits = sum(1 for d in silver_judged if d["pressure_silver"] * d["ret_silver"] > 0)

    ready = len(settled) >= 3
    if not ready:
        note = f"در حال جمع‌آوری. {len(days)} روز ثبت شده و برای نتیجه به ۳ روز سنجیده‌شده نیاز است."
    else:
        note = (f"{len(settled)} روز سنجیده شد. اینجا «درست» یعنی جهت خبر با حرکت قیمت یکی بود "
                f"و حرکت از ۰٫۱۵٪ بیشتر بود.")

    return {
        "ready": ready,
        "days": len(days),
        "settled": len(settled),
        "last_day": days[0]["day"] if days else None,
        "window_hours": window,
        "signals": len(signals),
        "checked": len(checked),
        "gold": _metal(signals, "gold_ret"),
        "silver": _metal(signals, "silver_ret"),
        "pressure": {
            "days": len(day_calls),
            "judged": len(day_judged),
            "hits": day_hits,
            "rate": _rate(day_hits, len(day_judged)),
            "silver_judged": len(silver_judged),
            "silver_hits": silver_hits,
            "silver_rate": _rate(silver_hits, len(silver_judged)),
            "corr_gold": _corr([(d["pressure_gold"], d["ret_gold"]) for d in day_calls]),
            "corr_silver": _corr([(d["pressure_silver"], d["ret_silver"]) for d in silver_days]),
        },
        "recent": [{"day": d["day"], "pressure_gold": d["pressure_gold"],
                    "ret_gold": d["ret_gold"], "ret_silver": d["ret_silver"],
                    "items": d["items"]} for d in settled[:10]],
        "note": note,
    }
