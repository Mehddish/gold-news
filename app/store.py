"""Small SQLite archive: remembers seen headlines and daily news volume."""
from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
DB_PATH = DATA / "news.db"


def connect() -> sqlite3.Connection:
    DATA.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""CREATE TABLE IF NOT EXISTS seen(
                      url TEXT PRIMARY KEY, title TEXT, topic TEXT,
                      day TEXT, impact INTEGER, at TEXT)""")
    conn.commit()
    return conn


def record(items: list[dict]) -> int:
    """Insert headlines. Return how many are new."""
    conn = connect()
    today = datetime.now().date().isoformat()
    now = datetime.now().isoformat(timespec="seconds")
    new = 0
    for it in items:
        cur = conn.execute("INSERT OR IGNORE INTO seen(url,title,topic,day,impact,at) VALUES(?,?,?,?,?,?)",
                           (it["url"], it["title"][:300], it.get("topic", ""), today,
                            int(it.get("impact", 0)), now))
        new += cur.rowcount
    conn.commit()
    conn.close()
    return new


def volume(days: int = 7) -> dict:
    """Today's count against the average of earlier days."""
    conn = connect()
    today = datetime.now().date().isoformat()
    today_n = conn.execute("SELECT COUNT(*) FROM seen WHERE day=?", (today,)).fetchone()[0]
    rows = conn.execute("SELECT day, COUNT(*) FROM seen WHERE day<>? GROUP BY day ORDER BY day DESC LIMIT ?",
                        (today, days)).fetchall()
    conn.close()
    avg = round(sum(n for _, n in rows) / len(rows), 1) if rows else 0
    ratio = round(today_n / avg, 1) if avg else None
    return {"today": today_n, "avg": avg, "ratio": ratio, "days": len(rows)}
