"""Topic, direction and impact score for a gold/silver headline.

Everything is rule based so the dashboard works with no API key. The rules are
readable and easy to tune: topics carry a weight for gold and for silver.
"""
from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from urllib.parse import urlsplit

TOPICS: dict[str, dict] = {
    "rates": {
        "label": "نرخ بهره و فدرال‌رزرو", "gold": 1.0, "silver": 0.85,
        "kw": ["fed", "fomc", "federal reserve", "rate cut", "rate hike", "rates",
               "interest rate", "powell", "hawkish", "dovish", "yield", "yields", "treasury"],
    },
    "inflation": {
        "label": "تورم و داده قیمت", "gold": 0.95, "silver": 0.8,
        "kw": ["inflation", "cpi", "ppi", "pce", "price index", "deflation", "consumer prices"],
    },
    "dollar": {
        "label": "دلار آمریکا", "gold": 0.9, "silver": 0.8,
        "kw": ["dollar", "dxy", "greenback", "euro", "yen", "currency market"],
    },
    "geopolitics": {
        "label": "تنش سیاسی و جنگ", "gold": 0.9, "silver": 0.65,
        "kw": ["war", "attack", "sanction", "conflict", "missile", "strike", "tension",
               "military", "tariff", "trade war", "safe haven", "haven"],
    },
    "central_bank": {
        "label": "خرید بانک‌های مرکزی", "gold": 0.85, "silver": 0.5,
        "kw": ["central bank", "reserves", "pboc", "rbi", "gold buying", "bullion purchase",
               "official sector"],
    },
    "etf": {
        "label": "صندوق‌های ETF و جریان سرمایه", "gold": 0.7, "silver": 0.7,
        "kw": ["etf", "inflow", "inflows", "outflow", "outflows", "holdings", "spdr", "gld", "slv"],
    },
    "industry": {
        "label": "تقاضای صنعتی و عرضه", "gold": 0.35, "silver": 1.0,
        "kw": ["industrial", "solar", "electronics", "deficit", "mine", "mining", "supply",
               "output", "smelter", "producer", "refinery", "copper"],
    },
    "china": {
        "label": "چین و تقاضای آسیا", "gold": 0.6, "silver": 0.85,
        "kw": ["china", "chinese", "india", "shanghai", "import", "jewellery", "jewelry",
               "demand in asia", "lunar new year"],
    },
    "jobs": {
        "label": "اشتغال و رشد اقتصادی", "gold": 0.75, "silver": 0.65,
        "kw": ["payroll", "payrolls", "jobs", "unemployment", "gdp", "recession", "growth"],
    },
    "energy": {
        "label": "انرژی و کامودیتی", "gold": 0.45, "silver": 0.6,
        "kw": ["oil", "crude", "opec", "energy", "commodity", "commodities"],
    },
}
OTHER = {"label": "سایر", "gold": 0.3, "silver": 0.3, "kw": []}

UP_WORDS = [
    "rate cut", "rate cuts", "dovish", "weaker dollar", "dollar falls", "dollar weakens",
    "dollar slips", "safe haven", "haven demand", "record high", "all-time high", "surges",
    "surge", "rally", "rallies", "jumps", "climbs", "gains", "rises", "soars", "war",
    "attack", "sanction", "inflation rises", "hotter inflation", "central bank buying",
    "inflows", "deficit", "tariff", "stimulus", "recession fear", "uncertainty", "geopolitical",
]
DOWN_WORDS = [
    "rate hike", "hawkish", "stronger dollar", "dollar rises", "dollar strengthens",
    "dollar gains", "yields rise", "yields climb", "risk-on", "sell-off", "selloff", "slides",
    "falls", "fall", "drops", "drop", "tumbles", "slump", "declines", "lower", "profit-taking",
    "outflows", "cooler inflation", "soft landing", "beats expectations", "strong jobs",
    "stronger-than-expected", "import duty", "weak demand",
]

AUTHORITY = [
    ("reuters.com", 1.0), ("bloomberg.com", 0.95), ("ft.com", 0.9), ("wsj.com", 0.9),
    ("apnews.com", 0.85), ("gold.org", 0.85), ("cnbc.com", 0.8), ("kitco.com", 0.8),
    ("marketwatch.com", 0.75), ("mining.com", 0.72), ("fxstreet.com", 0.7),
    ("investing.com", 0.65), ("yahoo.com", 0.6), ("news.google.com", 0.6),
]

REASON = {
    "rates": ("نشانه کاهش نرخ بهره یا سیاست آسان‌تر است؛ هزینه نگهداری طلا پایین می‌آید.",
              "نشانه نرخ بهره بالاتر است؛ هزینه نگهداری طلا بالا می‌رود."),
    "inflation": ("تورم بالاتر تقاضای پناهگاه امن را زیاد می‌کند.",
                  "تورم خنثی یا کمتر، نیاز به پناهگاه امن را کم می‌کند."),
    "dollar": ("دلار ضعیف‌تر، طلا را برای خریداران غیردلاری ارزان‌تر می‌کند.",
               "دلار قوی‌تر، خرید طلا را برای بقیه دنیا گران‌تر می‌کند."),
    "geopolitics": ("ریسک سیاسی بالا، سرمایه را به سمت طلا می‌برد.",
                    "کاهش تنش یا بازار ریسک‌پذیر، فشار فروش روی طلا می‌آورد."),
    "central_bank": ("خرید بانک مرکزی، تقاضای ثابت و بزرگ زیر بازار است.",
                     "کاهش خرید رسمی، بخشی از تقاضای ساختاری را حذف می‌کند."),
    "etf": ("ورود پول به صندوق‌ها یعنی تقاضای واقعی و فوری.",
            "خروج پول از صندوق‌ها یعنی عرضه واقعی در بازار."),
    "industry": ("تقاضای صنعتی و کمبود عرضه، پایه قیمت را می‌سازد.",
                 "افت تقاضای صنعتی یا عرضه بیشتر، قیمت را پایین می‌کشد."),
    "china": ("تقاضای آسیا، مخصوصاً فیزیکی، حاشیه امن قیمت است.",
              "ضعف تقاضای آسیا، معمولاً صادرکننده‌ها را به تخفیف مجبور می‌کند."),
    "jobs": ("بازار کار ضعیف، فشار برای کاهش نرخ بهره می‌آورد.",
             "بازار کار قوی، فدرال را محتاط نگه می‌دارد."),
    "energy": ("انرژی گران‌تر، انتظار تورم را بالا می‌برد.",
               "انرژی ارزان‌تر، انتظار تورم را پایین می‌آورد."),
    "other": ("خبر مرتبط با فلزات گران‌بها است ولی اثر مستقیم روشنی ندارد.",
              "خبر مرتبط با فلزات گران‌بها است ولی اثر مستقیم روشنی ندارد."),
}


def _host(url: str) -> str:
    try:
        host = urlsplit(url).netloc.lower()
    except Exception:
        return ""
    return host[4:] if host.startswith("www.") else host


def authority(url: str) -> float:
    host = _host(url)
    for domain, value in AUTHORITY:
        if host.endswith(domain):
            return value
    return 0.55


def _hits(text: str, words: list[str]) -> int:
    return sum(1 for w in words if w in text)


METAL_WORDS = ["gold", "silver", "bullion", "precious metal", "metal", "xau", "xag", "ounce"]
MACRO_TOPICS = {"rates", "inflation", "dollar", "jobs", "geopolitics", "central_bank", "etf", "china"}


def pick_topic(title: str, summary: str = "") -> str:
    """Topic from the headline first; the summary only breaks ties."""
    t, s = title.lower(), summary.lower()
    best, best_score = "other", 0
    for name, spec in TOPICS.items():
        n = 3 * _hits(t, spec["kw"]) + _hits(s, spec["kw"])
        if n > best_score:
            best, best_score = name, n
    return best


def relevant(item: dict, topic: str) -> bool:
    """Drop unrelated stories that only matched the broad news query."""
    text = (item["title"] + " " + item.get("summary", "")).lower()
    if any(w in text for w in METAL_WORDS):
        return True
    return topic in MACRO_TOPICS


def direction_of(text: str) -> float:
    up, down = _hits(text, UP_WORDS), _hits(text, DOWN_WORDS)
    if up == down:
        return 0.0
    return max(-1.0, min(1.0, (up - down) / 2.0))


def _recency(published: str, now: datetime) -> float:
    try:
        dt = datetime.fromisoformat(published)
        hours = max(0.0, (now - dt).total_seconds() / 3600)
    except Exception:
        hours = 12.0
    if hours <= 6:
        return 1.0
    return max(0.2, 1 - (hours - 6) / 36)


def _specificity(text: str) -> float:
    if re.search(r"\d", text) and re.search(r"%|\$|tonne|ton|oz|ounce", text):
        return 1.0
    return 0.4


def effect(weight: float, direction: float) -> str:
    if weight < 0.45:
        return "کم"
    if direction > 0.15:
        return "مثبت"
    if direction < -0.15:
        return "منفی"
    return "بی‌جهت"


def enrich(item: dict, now: datetime) -> dict:
    title = item["title"]
    topic = pick_topic(title, item.get("summary", ""))
    spec = TOPICS.get(topic, OTHER)
    title_low = title.lower()
    direction = direction_of(title_low)
    intensity = min(1.0, _hits(title_low, spec["kw"]) / 4)
    impact = round(100 * (0.24 * authority(item["url"])
                          + 0.30 * max(spec["gold"], spec["silver"])
                          + 0.16 * _recency(item["published"], now)
                          + 0.12 * _specificity(title_low)
                          + 0.18 * intensity))
    up, down = REASON.get(topic, REASON["other"])
    reason = up if direction > 0 else down if direction < 0 else REASON["other"][0]
    item.update({
        "id": hashlib.md5(item["url"].encode("utf-8")).hexdigest()[:10],
        "topic": topic,
        "topic_label": spec["label"],
        "direction": round(direction, 2),
        "direction_label": ("مثبت" if direction > 0.15 else "منفی" if direction < -0.15 else "بی‌جهت"),
        "impact": max(5, min(100, impact)),
        "why": reason,
        "weights": {"gold": spec["gold"], "silver": spec["silver"]},
        "effect_gold": effect(spec["gold"], direction),
        "effect_silver": effect(spec["silver"], direction),
        "relevant": relevant(item, topic),
    })
    return item


STOP = set("the a an and or of for to in on at with as by from is are was were be been "
           "gold silver price prices news says say after before over under new its it this "
           "than that will would could may might".split())


def _tokens(title: str) -> set[str]:
    clean = re.sub(r"[^a-z0-9 ]", " ", title.lower())
    return {w for w in clean.split() if len(w) > 2 and w not in STOP}


def _jaccard(a: set[str], b: set[str]) -> float:
    return len(a & b) / max(1, len(a | b))


def cluster(items: list[dict], threshold: float = 0.28) -> list[dict]:
    groups: list[dict] = []
    for it in sorted(items, key=lambda x: -x["impact"]):
        toks = _tokens(it["title"])
        for g in groups:
            if g["topic"] == it["topic"] and _jaccard(toks, g["tokens"]) >= threshold:
                g["items"].append(it)
                g["tokens"] |= toks
                break
        else:
            groups.append({"topic": it["topic"], "title": it["title"],
                           "tokens": set(toks), "items": [it]})

    out = []
    for g in groups:
        members = g["items"]
        sources = {m["source"] for m in members}
        weight = sum(m["impact"] for m in members) or 1
        direction = sum(m["direction"] * m["impact"] for m in members) / weight
        impact = min(100, max(m["impact"] for m in members) + 4 * (len(sources) - 1))
        out.append({
            "topic": g["topic"],
            "topic_label": members[0]["topic_label"],
            "title": members[0]["title"],
            "impact": round(impact),
            "sources": len(sources),
            "count": len(members),
            "direction": round(direction, 2),
            "direction_label": ("مثبت" if direction > 0.15 else "منفی" if direction < -0.15 else "بی‌جهت"),
            "effect_gold": effect(members[0]["weights"]["gold"], direction),
            "effect_silver": effect(members[0]["weights"]["silver"], direction),
            "why": members[0]["why"],
            "items": sorted(members, key=lambda m: -m["impact"]),
        })
    out.sort(key=lambda c: -c["impact"])
    return out
