"""FastAPI server: one JSON snapshot for the dashboard."""
from __future__ import annotations

import json
import os
import secrets
import threading
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import brief, jalali, market, score, sources, store, telegram, track

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
DATA = ROOT / "data"
CACHE_SECONDS = 300
TEHRAN = timezone(timedelta(hours=3, minutes=30))

_lock = threading.Lock()
_state: dict = {"at": None, "payload": None, "morning_day": None}
_webhook_secret = ""


def _register_webhook() -> None:
    """On Render, tell Telegram to push channel messages here. No env needed."""
    global _webhook_secret
    token, _ = telegram.credentials()
    base = (os.environ.get("PUBLIC_URL")
            or os.environ.get("RENDER_EXTERNAL_URL") or "").strip()
    if not token or not base:
        return
    _webhook_secret = (os.environ.get("TELEGRAM_WEBHOOK_SECRET", "").strip()
                       or secrets.token_hex(16))
    telegram.set_webhook(base.rstrip("/") + "/api/telegram/webhook", _webhook_secret)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    threading.Thread(target=_register_webhook, daemon=True).start()
    yield


app = FastAPI(title="Gold News Desk", version="0.1", lifespan=lifespan)


def next_event() -> dict | None:
    try:
        rows = json.loads((DATA / "calendar.json").read_text(encoding="utf-8"))
    except Exception:
        return None
    now = datetime.now().astimezone()
    best = None
    for row in rows:
        try:
            dt = datetime.fromisoformat(row["date"])
        except Exception:
            continue
        if dt.tzinfo is None:
            dt = dt.astimezone()
        if dt < now:
            continue
        if best is None or dt < best[0]:
            best = (dt, row)
    if not best:
        return None
    dt, row = best
    minutes = int((dt - now).total_seconds() // 60)
    if minutes < 48 * 60:
        left = f"{jalali.fa(minutes // 60)} ساعت و {jalali.fa(minutes % 60)} دقیقه دیگر"
    else:
        left = f"{jalali.fa(minutes // 1440)} روز دیگر"
    return {"title": row.get("title", ""), "date": dt.isoformat(),
            "when_fa": f"{jalali.stamp(dt)} · {left}",
            "importance": row.get("importance", "متوسط"),
            "source": row.get("source", ""),
            "sample": bool(row.get("sample")), "minutes": minutes}


def build_snapshot() -> dict:
    items, online, note = sources.collect()
    now = datetime.now(timezone.utc)
    scored = [score.enrich(it, now) for it in items]
    items = [it for it in scored if it["relevant"]]
    dropped = len(scored) - len(items)

    new_items = store.record(items)
    vol = store.volume()
    clusters = score.cluster(items)
    market_data = market.snapshot() if online else None
    event = next_event()
    summary = brief.build(items, clusters, market_data, event, vol)

    try:
        track.settle(market_data)
        track.capture(items, market_data, summary.get("pressure"))
        tracking = track.report()
    except Exception:
        tracking = {"ready": False, "settled": 0, "note": "سنجش دقت در دسترس نیست."}

    items_sorted = sorted(items, key=lambda i: -i["impact"])
    return {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "online": online,
        "source_note": note,
        "new_count": new_items,
        "dropped": dropped,
        "items": items_sorted[:80],
        "clusters": [{**{k: v for k, v in c.items() if k != "items"},
                      "items": c["items"][:5]} for c in clusters[:8]],
        "brief": summary,
        "market": market_data,
        "event": event,
        "volume": vol,
        "track": tracking,
        "counts": {
            "total": len(items),
            "important": sum(1 for i in items if i["impact"] >= 65),
            "gold_related": sum(1 for i in items if i["weights"]["gold"] >= 0.45),
            "silver_related": sum(1 for i in items if i["weights"]["silver"] >= 0.45),
        },
    }


def get_snapshot(force: bool = False) -> dict:
    with _lock:
        at = _state.get("at")
        fresh = at and (datetime.now(timezone.utc) - at).total_seconds() < CACHE_SECONDS
        if _state["payload"] and fresh and not force:
            return _state["payload"]
        payload = build_snapshot()
        _state["at"] = datetime.now(timezone.utc)
        _state["payload"] = payload
        return payload


@app.get("/api/dashboard")
def dashboard(refresh: int = 0):
    return get_snapshot(force=bool(refresh))


@app.get("/api/telegram")
def telegram_preview():
    """The morning text, ready to copy or send."""
    snapshot = get_snapshot()
    return {"text": telegram.compose(snapshot, html=False),
            "configured": telegram.configured()}


@app.post("/api/telegram/send")
def telegram_send():
    return telegram.send(telegram.compose(get_snapshot(), html=True))


def _reply_to_channel(message: dict) -> None:
    """Someone wrote in the channel: refresh the news, then post a short update."""
    chat_id = (message.get("chat") or {}).get("id")
    if not chat_id:
        return
    try:
        snapshot = get_snapshot(force=True)
        telegram.send(telegram.compose(snapshot, html=True), chat=str(chat_id),
                      reply_to=message.get("message_id"))
    except Exception:
        pass


@app.post("/api/telegram/webhook")
async def telegram_webhook(request: Request):
    """Telegram pushes messages here. Refresh on any human channel message."""
    if _webhook_secret:
        given = request.headers.get("x-telegram-bot-api-secret-token", "")
        if given != _webhook_secret:
            return JSONResponse({"ok": False}, status_code=403)
    try:
        update = await request.json()
    except Exception:
        return {"ok": True}
    message = update.get("channel_post") or update.get("message") or {}
    sender = message.get("from") or {}
    if message.get("text") and not sender.get("is_bot"):
        threading.Thread(target=_reply_to_channel, args=(message,), daemon=True).start()
    return {"ok": True}


@app.get("/api/telegram/webhook-info")
def telegram_webhook_info():
    return telegram.webhook_info()


@app.get("/api/cron/morning")
def cron_morning(test: int = 0):
    """Call once a day at 08:00 Tehran time. Sends at most one digest per day.

    test=1 sends right now and does not use up today's morning slot.
    """
    today = datetime.now(TEHRAN).date().isoformat()
    if not test:
        with _lock:
            if _state.get("morning_day") == today:
                return {"ok": True, "skipped": True, "note": "امروز قبلاً ارسال شده است."}
    result = telegram.send(telegram.compose(get_snapshot(force=True), html=True))
    if result.get("ok") and not test:
        with _lock:
            _state["morning_day"] = today
    return result


@app.get("/api/track")
def track_report():
    """How well the scores matched the next day's price move."""
    return track.report()


@app.get("/api/health")
def health():
    return {"ok": True, "items": (_state.get("payload") or {}).get("counts", {}).get("total", 0)}


app.mount("/assets", StaticFiles(directory=str(WEB)), name="assets")


@app.get("/")
def index():
    return FileResponse(WEB / "index.html")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", 8430)))
