# OKULIX school hours — shared by okulix-zil, Okul Saatleri and the morning wake-up.
# Copyright (C) 2026 Rüzgar Cengiz
# SPDX-License-Identifier: GPL-3.0-or-later

import configparser
import datetime as dt
import re

SAAT_CONF = "/etc/okulix/okul-saatleri.conf"
KAPANMA_CONF = "/etc/okulix/otomatik-kapanma.conf"

DEFAULT_LESSONS = [("08:30", "09:10"), ("09:20", "10:00"), ("10:10", "10:50"), ("11:00", "11:40"),
                   ("11:50", "12:30"), ("13:30", "14:10"), ("14:20", "15:00"), ("15:10", "15:50")]

TIME_RE = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")


def yes(v):
    return str(v).strip().lower() in ("1", "true", "evet", "yes", "on")


def parse_time(s):
    m = TIME_RE.match(str(s).strip())
    return dt.time(int(m.group(1)), int(m.group(2))) if m else None


def parse_days(s):
    out = set()
    for x in str(s).split(","):
        x = x.strip()
        if x.isdigit() and 1 <= int(x) <= 7:
            out.add(int(x))
    return out or {1, 2, 3, 4, 5}


def load():
    c = configparser.ConfigParser()
    try:
        c.read(SAAT_CONF, encoding="utf-8")
    except (configparser.Error, OSError):
        pass
    lessons = []
    if c.has_section("dersler"):
        for key, val in sorted(c.items("dersler"), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 99):
            parts = str(val).split("-")
            if len(parts) == 2:
                a, b = parse_time(parts[0]), parse_time(parts[1])
                if a and b and a < b:
                    lessons.append((a, b))
    if not c.has_section("dersler"):
        lessons = [(parse_time(a), parse_time(b)) for a, b in DEFAULT_LESSONS]
    z = c["zil"] if c.has_section("zil") else {}
    w = c["acilis"] if c.has_section("acilis") else {}
    return {
        "lessons": sorted(lessons),
        "zil_etkin": yes(z.get("etkin", "true")),
        "ders_modu_otomatik": yes(z.get("ders_modu_otomatik", "false")),
        "teneffus_kilit": yes(z.get("teneffus_kilit", "true")),
        "zil_gunler": parse_days(z.get("gunler", "1,2,3,4,5")),
        "acilis_etkin": yes(w.get("etkin", "false")),
        "acilis_saat": parse_time(w.get("saat", "07:50")) or dt.time(7, 50),
        "acilis_gunler": parse_days(w.get("gunler", "1,2,3,4,5")),
    }


def state(cfg, now=None):
    now = now or dt.datetime.now()
    if now.isoweekday() not in cfg["zil_gunler"] or not cfg["lessons"]:
        return ("tatil", None, None)
    t = now.time()
    lessons = cfg["lessons"]
    if t < lessons[0][0]:
        return ("once", 1, lessons[0][0])
    for i, (a, b) in enumerate(lessons):
        if a <= t < b:
            return ("ders", i + 1, b)
        if i + 1 < len(lessons) and b <= t < lessons[i + 1][0]:
            return ("teneffus", i + 2, lessons[i + 1][0])
    return ("bitti", None, None)


def minutes_until(t, now=None):
    now = now or dt.datetime.now()
    target = now.replace(hour=t.hour, minute=t.minute, second=0, microsecond=0)
    return max(0, int((target - now).total_seconds() + 59) // 60)


def next_wake(cfg, now=None):
    if not cfg["acilis_etkin"]:
        return None
    now = now or dt.datetime.now()
    t = cfg["acilis_saat"]
    for d in range(0, 8):
        day = (now + dt.timedelta(days=d)).date()
        cand = dt.datetime.combine(day, t)
        if day.isoweekday() in cfg["acilis_gunler"] and cand > now + dt.timedelta(minutes=10):
            return cand
    return None


def render(lessons, zil_etkin, ders_modu_otomatik, zil_gunler, acilis_etkin, acilis_saat, acilis_gunler,
           teneffus_kilit=True):
    days = lambda s: ",".join(str(d) for d in sorted(s))
    lines = ["# OKULIX — okul saatleri (Okul Saatleri penceresiyle düzenlenir)", "",
             "[dersler]", "# ders = başlangıç-bitiş"]
    for i, (a, b) in enumerate(lessons, 1):
        lines.append(f"{i} = {a.strftime('%H:%M')}-{b.strftime('%H:%M')}")
    lines += ["", "[zil]", f"etkin = {'true' if zil_etkin else 'false'}",
              f"ders_modu_otomatik = {'true' if ders_modu_otomatik else 'false'}",
              f"teneffus_kilit = {'true' if teneffus_kilit else 'false'}",
              f"gunler = {days(zil_gunler)}", "",
              "[acilis]", "# BIOS desteği gerekir; tatillerde kapalı tutun",
              f"etkin = {'true' if acilis_etkin else 'false'}",
              f"saat = {acilis_saat.strftime('%H:%M')}", f"gunler = {days(acilis_gunler)}", ""]
    return "\n".join(lines)
