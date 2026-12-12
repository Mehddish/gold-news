"""Gregorian to Jalali (Solar Hijri) date, stdlib only."""
from __future__ import annotations

from datetime import date, datetime

DIGITS = "۰۱۲۳۴۵۶۷۸۹"
MONTHS = ["فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
          "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"]


def fa(value) -> str:
    return "".join(DIGITS[int(c)] if c.isdigit() else c for c in str(value))


def g2j(d: date) -> tuple[int, int, int]:
    gy, gm, gd = d.year, d.month, d.day
    days_of_month = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    if gy > 1600:
        jy = 979
        gy -= 1600
    else:
        jy = 0
        gy -= 621
    gy2 = gy + 1 if gm > 2 else gy
    days = (365 * gy + (gy2 + 3) // 4 - (gy2 + 99) // 100
            + (gy2 + 399) // 400 - 80 + gd + days_of_month[gm - 1])
    jy += 33 * (days // 12053)
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        jm, jd = 1 + days // 31, 1 + days % 31
    else:
        jm, jd = 7 + (days - 186) // 30, 1 + (days - 186) % 30
    return jy, jm, jd


def short(dt: date) -> str:
    """1405/09/21"""
    jy, jm, jd = g2j(dt)
    return fa(f"{jy}/{jm:02d}/{jd:02d}")


def long(dt: date) -> str:
    """۲۱ آذر ۱۴۰۵"""
    jy, jm, jd = g2j(dt)
    return f"{fa(jd)} {MONTHS[jm - 1]} {fa(jy)}"


def stamp(dt: datetime) -> str:
    """۲۱ آذر ۱۴۰۵ · ۲۱:۳۰"""
    return f"{long(dt.date())} · {fa(dt.strftime('%H:%M'))}"
