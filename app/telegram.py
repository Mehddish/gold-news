"""Morning brief for Telegram: plain text builder plus a small sender.

Only the Python standard library is used. Set these environment variables or
put them in a .env file that you load before start:
    TELEGRAM_BOT_TOKEN   token from @BotFather
    TELEGRAM_CHAT_ID     chat or channel id, for example -1001234567890

Run it once:      python -m app.telegram
Print only:       python -m app.telegram --print
"""
from __future__ import annotations

import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

from . import jalali

MAX_CHARS = 3900


def _esc(text) -> str:
    return (str(text or "").replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;"))


def compose(snapshot: dict, html: bool = True) -> str:
    """Build the message. html=True for the bot API, False for copy and paste."""
    esc = _esc if html else (lambda t: str(t or ""))
    bold = (lambda t: f"<b>{t}</b>") if html else str
    italic = (lambda t: f"<i>{t}</i>") if html else str

    def link(url, title) -> str:
        if not url:
            return esc(title)
        if html:
            return f'<a href="{_esc(url)}">{_esc(title)}</a>'
        return f"{title}\n{url}"

    brief = snapshot.get("brief") or {}
    counts = snapshot.get("counts") or {}
    market = snapshot.get("market") or {}
    event = snapshot.get("event") or {}
    pressure = brief.get("pressure") or {}
    clusters = snapshot.get("clusters") or []

    try:
        made = datetime.fromisoformat(snapshot["generated_at"])
    except Exception:
        made = datetime.now().astimezone()

    lines: list[str] = []
    lines.append(bold("میز خبر طلا و نقره · خلاصه صبح"))
    lines.append(f"{jalali.stamp(made)}")

    if brief.get("headline"):
        lines.append("")
        lines.append(bold("خلاصه"))
        lines.append(esc(brief["headline"]))
        for row in (brief.get("lines") or [])[:4]:
            lines.append("• " + esc(row))

    lines.append("")
    lines.append(bold("فشار خبرها"))
    lines.append(f"طلا: {esc(pressure.get('gold_label', '—'))} "
                 f"({jalali.fa(abs(pressure.get('gold', 0)))} از ۱۰۰)")
    lines.append(f"نقره: {esc(pressure.get('silver_label', '—'))} "
                 f"({jalali.fa(abs(pressure.get('silver', 0)))} از ۱۰۰)")
    lines.append(f"{jalali.fa(counts.get('total', 0))} خبر بررسی شد؛ "
                 f"{jalali.fa(counts.get('important', 0))} خبر با اثر بالا.")

    if clusters:
        lines.append("")
        lines.append(bold("محرک‌های اصلی"))
        for i, c in enumerate(clusters[:3], 1):
            item = (c.get("items") or [{}])[0]
            lines.append(f"{jalali.fa(i)}. "
                         + link(item.get("url"), c.get("title", ""))
                         + f" (اثر {jalali.fa(c.get('impact', 0))})")

    gold, silver = market.get("gold"), market.get("silver")
    if gold or silver:
        lines.append("")
        lines.append(bold("بازار"))
        if gold:
            ch = gold.get("change")
            side = ("کاهش " if ch is not None and ch < 0 else "رشد " if ch else "")
            pct = f" ({side}{jalali.fa(round(abs(ch), 2))}٪)" if ch is not None else ""
            lines.append(f"انس طلا: {jalali.fa(gold['price'])} دلار{pct}")
        if silver:
            lines.append(f"انس نقره: {jalali.fa(silver['price'])} دلار")
        if market.get("ratio"):
            lines.append(f"نسبت طلا به نقره: {jalali.fa(market['ratio'])}")

    if event:
        lines.append("")
        lines.append(bold("رویداد بعدی"))
        lines.append(esc(event.get("title", "")))
        lines.append(esc(event.get("when_fa", "")))

    lines.append("")
    lines.append(italic("تحلیل خودکار از تیتر خبرها است، نه توصیه معاملاتی."))

    text = "\n".join(lines)
    return text if len(text) <= MAX_CHARS else text[:MAX_CHARS - 1] + "…"


def quick(snapshot: dict, html: bool = True) -> str:
    """Short update for a channel message: a few lines, not the full brief."""
    esc = _esc if html else (lambda t: str(t or ""))
    bold = (lambda t: f"<b>{t}</b>") if html else str

    def link(url, title) -> str:
        if not url:
            return esc(title)
        if html:
            return f'<a href="{_esc(url)}">{_esc(title)}</a>'
        return f"{title}\n{url}"

    brief = snapshot.get("brief") or {}
    market = snapshot.get("market") or {}
    pressure = brief.get("pressure") or {}
    try:
        made = datetime.fromisoformat(snapshot["generated_at"])
    except Exception:
        made = datetime.now().astimezone()

    lines = [bold("به‌روزرسانی میز خبر"), jalali.stamp(made)]
    if brief.get("headline"):
        lines.append("")
        lines.append(esc(brief["headline"]))
    top = [c for c in (snapshot.get("clusters") or [])[:3]]
    if top:
        lines.append("")
        for i, c in enumerate(top, 1):
            item = (c.get("items") or [{}])[0]
            lines.append(f"{jalali.fa(i)}. " + link(item.get("url"), c.get("title", ""))
                         + f" (اثر {jalali.fa(c.get('impact', 0))})")
    gold, silver = market.get("gold"), market.get("silver")
    if gold or silver:
        lines.append("")
        if gold:
            lines.append(f"طلا: {jalali.fa(gold['price'])} دلار")
        if silver:
            lines.append(f"نقره: {jalali.fa(silver['price'])} دلار")
    lines.append("")
    lines.append(f"فشار خبرها — طلا: {esc(pressure.get('gold_label', '—'))} / "
                 f"نقره: {esc(pressure.get('silver_label', '—'))}")
    text = "\n".join(lines)
    return text if len(text) <= MAX_CHARS else text[:MAX_CHARS - 1] + "…"


def credentials() -> tuple[str, str]:
    return os.environ.get("TELEGRAM_BOT_TOKEN", "").strip(), \
        os.environ.get("TELEGRAM_CHAT_ID", "").strip()


def configured() -> bool:
    token, chat = credentials()
    return bool(token and chat)


def _call(method: str, payload: dict) -> dict:
    """One call to the bot API. Never raise."""
    token, _ = credentials()
    if not token:
        return {"ok": False, "note": "TELEGRAM_BOT_TOKEN تنظیم نشده است."}
    body = urllib.parse.urlencode(payload).encode()
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/{method}",
        data=body, headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=20) as res:
            res.read()
        return {"ok": True, "note": "انجام شد."}
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:200]
        return {"ok": False, "note": f"تلگرام خطا داد ({e.code}). {detail}"}
    except Exception as e:
        return {"ok": False, "note": f"انجام نشد: {type(e).__name__}"}


def send(text: str, chat: str | None = None, reply_to: int | None = None) -> dict:
    """Send one message. Return a small result dict, never raise."""
    _, default_chat = credentials()
    chat_id = str(chat or default_chat)
    if not chat_id:
        return {"ok": False, "note": "TELEGRAM_BOT_TOKEN و TELEGRAM_CHAT_ID تنظیم نشده‌اند."}
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": "true",
    }
    if reply_to:
        payload["reply_to_message_id"] = reply_to
        payload["allow_sending_without_reply"] = "true"
    result = _call("sendMessage", payload)
    if result.get("ok"):
        result["note"] = "خلاصه به تلگرام ارسال شد."
    return result


def webhook_info() -> dict:
    """What Telegram currently pushes to us. Read only."""
    import json as _json
    token, _ = credentials()
    if not token:
        return {"ok": False, "note": "TELEGRAM_BOT_TOKEN تنظیم نشده است."}
    try:
        with urllib.request.urlopen(
                f"https://api.telegram.org/bot{token}/getWebhookInfo", timeout=15) as res:
            data = _json.loads(res.read().decode("utf-8", "replace"))
        return {"ok": bool(data.get("ok")), **(data.get("result") or {})}
    except Exception as e:
        return {"ok": False, "note": type(e).__name__}


def set_webhook(url: str, secret: str) -> dict:
    """Ask Telegram to push channel messages to our server."""
    import json as _json
    return _call("setWebhook", {
        "url": url,
        "secret_token": secret,
        "allowed_updates": _json.dumps(["message", "channel_post"]),
        "drop_pending_updates": "false",
    })


def main(argv: list[str]) -> int:
    from .server import get_snapshot

    snapshot = get_snapshot(force="--refresh" in argv)
    if "--print" in argv:
        print(compose(snapshot, html=False))
        return 0
    text = compose(snapshot, html=True)
    result = send(text)
    print(result["note"])
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
