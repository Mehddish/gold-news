"""Build the Persian daily brief from scored headlines."""
from __future__ import annotations

LEVELS = [(35, "مثبت قوی"), (12, "مثبت ملایم"), (-12, "بی‌جهت"), (-35, "منفی ملایم")]


def pressure(items: list[dict], metal: str) -> int:
    num = den = 0.0
    for it in items:
        w = it["weights"][metal]
        if w < 0.45:
            continue
        num += it["impact"] * it["direction"] * w
        den += it["impact"] * w
    return round(100 * num / den) if den else 0


def level(value: int) -> str:
    for limit, label in LEVELS:
        if value >= limit:
            return label
    return "منفی قوی"


def _fa(n) -> str:
    digits = "۰۱۲۳۴۵۶۷۸۹"
    return "".join(digits[int(d)] if d.isdigit() else d for d in str(n))


def _signed(n) -> str:
    """Persian text cannot keep a leading minus in place, so use words."""
    if n > 0:
        return "مثبت " + _fa(n)
    if n < 0:
        return "منفی " + _fa(abs(n))
    return "صفر"


def build(items: list[dict], clusters: list[dict], market: dict | None,
          next_event: dict | None, vol: dict) -> dict:
    gold, silver = pressure(items, "gold"), pressure(items, "silver")
    bull = sum(i["impact"] for i in items if i["direction"] > 0.15)
    bear = sum(i["impact"] for i in items if i["direction"] < -0.15)
    total = bull + bear or 1
    lines: list[str] = []

    lines.append(
        f"امروز {_fa(len(items))} خبر مرتبط جمع شد. فشار خالص روی طلا {_fa(level(gold))} "
        f"({_signed(gold)} از ۱۰۰) و روی نقره {_fa(level(silver))} ({_signed(silver)} از ۱۰۰) است."
    )

    drivers = [c for c in clusters[:3] if c["impact"] >= 45]
    if drivers:
        parts = [f"{c['title'][:70]}… ({_fa(c['sources'])} منبع، اثر {_fa(c['impact'])})" for c in drivers]
        lines.append("محرک‌های اصلی: " + "، ".join(parts) + ".")
    else:
        lines.append("خبر با اثر بالای ۴۵ پیدا نشد. بازار خبر سنگین ندارد.")

    if bull / total > 0.7:
        lines.append("جهت خبرها یک‌طرفه و مثبت است. اگر تیم فیزیکی برنامه خرید دارد، عجله منطقی است.")
    elif bear / total > 0.7:
        lines.append("جهت خبرها یک‌طرفه و منفی است. برای فروش عمده، فشار عرضه را در نظر بگیرید.")
    elif bull / total > 0.3 and bear / total > 0.3:
        lines.append("خبرها دو طرفه‌اند: هم سیگنال مثبت هست و هم منفی. تا روشن شدن داده بعدی، اندازه پوزیشن را کوچک نگه دارید.")

    industry = [c for c in clusters
                if c["topic"] in ("industry", "china") and c["impact"] >= 40 and c["direction"] != 0]
    if industry:
        c = industry[0]
        lines.append(f"نکته نقره: {c['why']} این خبر روی نقره وزن بیشتری از طلا دارد.")

    if market:
        g, s = market.get("gold"), market.get("silver")
        if g and s:
            ch = f" ({_signed(g['change'])}٪)" if g.get("change") is not None else ""
            lines.append(f"انس طلا {_fa(g['price'])} دلار{ch} و نقره {_fa(s['price'])} دلار است. "
                         f"نسبت طلا به نقره {_fa(market.get('ratio'))} است.")
            if g.get("change") is not None and abs(g["change"]) >= 0.7 and len(items) < 5:
                lines.append("هشدار سکوت: قیمت حرکت کرده ولی خبر تازه‌ای نیست. این معمولاً یعنی جریان سفارش، نه خبر.")

    if vol.get("ratio") and vol["ratio"] >= 1.8:
        lines.append(f"حجم خبر امروز {_fa(vol['ratio'])} برابر میانگین هفته است. بازار پرخبر است.")

    if next_event:
        lines.append(f"رویداد مهم بعدی: {next_event['title']} — {next_event['when_fa']}.")

    headline = lines[0] if lines else "داده‌ای برای تحلیل نیست."
    return {
        "pressure": {"gold": gold, "silver": silver,
                     "gold_label": level(gold), "silver_label": level(silver)},
        "headline": headline,
        "lines": lines[1:],
        "drivers": [{"title": c["title"], "impact": c["impact"], "sources": c["sources"],
                     "direction_label": c["direction_label"], "topic_label": c["topic_label"]}
                    for c in clusters[:3]],
        "disclaimer": "این متن تحلیل خودکار از تیترها است، نه توصیه معاملاتی.",
    }
