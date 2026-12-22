# OKULIX Kilit — shared helpers (used by kilit-sunucu.py and kilit-yaz, both run as root).
# Copyright (C) 2026 Rüzgar Cengiz
# SPDX-License-Identifier: GPL-3.0-or-later

import base64
import ctypes
import ctypes.util
import grp
import hashlib
import hmac
import json
import os
import pwd
import re
import secrets
import subprocess
import time

CONF = "/etc/okulix/kilit.conf"
STATE = "/var/lib/okulix/kilit"
TEACHERS = STATE + "/ogretmenler.json"
USER_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{2,29}$")
TEACHER_GROUPS = ["cdrom", "floppy", "audio", "dip", "video", "plugdev", "netdev", "scanner", "bluetooth", "users",
                  "okulix-ogretmen"]


def b64e(b):
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def b64d(s):
    s = str(s)
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def norm_code(code):
    return re.sub(r"[\s\-_]", "", str(code)).upper()


def read_conf():
    c = {"okul_kodu": "", "okul_adi": "", "sinif": ""}
    try:
        with open(CONF, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if "=" in line and not line.startswith("#"):
                    k, v = line.split("=", 1)
                    c[k.strip()] = v.strip()
    except OSError:
        pass
    return c


def write_conf(d):
    clean = lambda v: re.sub(r"[\r\n=]", " ", str(v)).strip()[:80]
    os.makedirs(os.path.dirname(CONF), exist_ok=True)
    with open(CONF + ".part", "w", encoding="utf-8") as f:
        f.write("# OKULIX Kilit\n")
        for k in ("okul_kodu", "okul_adi", "sinif"):
            f.write(f"{k}={clean(d.get(k, ''))}\n")
    os.chmod(CONF + ".part", 0o600)
    os.replace(CONF + ".part", CONF)


def atomic_json(path, data, mode=0o600):
    tmp = path + ".part"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def load_teachers():
    try:
        with open(TEACHERS, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_teachers(t):
    os.makedirs(STATE, mode=0o700, exist_ok=True)
    for rec in t.values():
        rec.pop("_yeni_ix", None)
    atomic_json(TEACHERS, t)


def hash_pw(pw, salt=None):
    salt = salt or secrets.token_bytes(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    return b64e(salt), b64e(h)


def check_pw(pw, rec, field="sifre", salt_field="tuz"):
    try:
        _, h = hash_pw(pw, b64d(rec[salt_field]))
        return hmac.compare_digest(h, rec[field])
    except (KeyError, ValueError):
        return False


def new_master():
    abc = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "-".join("".join(secrets.choice(abc) for _ in range(4)) for _ in range(4))


def norm_master(m):
    return re.sub(r"[\s\-_]", "", str(m)).upper()


def set_master(rec, master):
    rec["ana_tuz"], rec["ana_sifre"] = hash_pw(norm_master(master))
    rec["ana_ix"] = index_of("ana", norm_master(master))


def check_master(master, rec):
    return bool(rec.get("ana_sifre")) and check_pw(norm_master(master), rec, "ana_sifre", "ana_tuz")


def new_teacher(ad, hitap, pin, master=None):
    salt, h = hash_pw(pin)
    rec = {"ad": ad.strip()[:60], "hitap": (hitap or ad).strip()[:60], "tuz": salt, "sifre": h,
           "cihazlar": [], "olusturma": int(time.time())}
    if re.fullmatch(r"\d{6}", pin):
        set_pin(rec, pin)
    if master:
        set_master(rec, master)
    return rec


PIN_KEY = STATE + "/pin.anahtar"
_WEAK = {"123456", "654321", "123123", "121212", "112233", "000000", "111111", "222222", "333333", "444444",
         "555555", "666666", "777777", "888888", "999999", "012345", "543210", "696969", "101010", "123321"}


def _pin_key():
    try:
        with open(PIN_KEY, "rb") as f:
            k = f.read()
        if len(k) == 32:
            return k
    except FileNotFoundError:
        pass
    os.makedirs(STATE, mode=0o700, exist_ok=True)
    k = secrets.token_bytes(32)
    fd = os.open(PIN_KEY + ".part", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(k)
    os.replace(PIN_KEY + ".part", PIN_KEY)
    return k


def index_of(kind, secret):
    return hmac.new(_pin_key(), f"{kind}|{secret}".encode(), hashlib.sha256).hexdigest()[:32]


def _pin_of_unindexed(pin, teachers, skip=None):
    for u, rec in teachers.items():
        if u != skip and not rec.get("pin_ix") and rec.get("pin_sifre") and check_pw(pin, rec, "pin_sifre", "pin_tuz"):
            return u
    return None


def new_pin(teachers):
    used = {r.get("pin_ix") for r in teachers.values()}
    while True:
        p = f"{secrets.randbelow(1000000):06d}"
        if p in _WEAK or len(set(p)) < 3:
            continue
        if index_of("pin", p) not in used and not _pin_of_unindexed(p, teachers):
            return p


def set_pin(rec, pin):
    rec["pin_ix"] = index_of("pin", pin)
    rec["pin_tuz"], rec["pin_sifre"] = hash_pw(pin)


def teacher_by_pin(pin, teachers):
    if not re.fullmatch(r"\d{6}", str(pin)):
        return None
    ix = index_of("pin", pin)
    for u, rec in teachers.items():
        if rec.get("pin_ix") and hmac.compare_digest(rec["pin_ix"], ix):
            return u if check_pw(pin, rec, "pin_sifre", "pin_tuz") else None
    u = _pin_of_unindexed(pin, teachers)
    if u:
        teachers[u]["pin_ix"] = ix
        teachers[u]["_yeni_ix"] = True
    return u


OKUL_GIZLI = ("tuz", "sifre", "pin_tuz", "pin_sifre", "ana_tuz", "ana_sifre")


def okul_gizli(rec):
    return {k: rec[k] for k in OKUL_GIZLI if isinstance(rec.get(k), str)}


def okul_gizli_yaz(rec, g):
    if not isinstance(g, dict):
        return False
    temiz = {}
    for k in OKUL_GIZLI:
        v = g.get(k)
        if v is None:
            continue
        try:
            if not isinstance(v, str) or len(b64d(v)) not in (16, 32):
                return False
        except ValueError:
            return False
        temiz[k] = v
    if not ("pin_tuz" in temiz and "pin_sifre" in temiz):
        return False
    for k in ("pin_ix", "ana_ix"):
        rec.pop(k, None)
    rec.update(temiz)
    return True


def teacher_by_master(master, teachers):
    m = norm_master(master)
    if len(m) < 8:
        return None
    ix = index_of("ana", m)
    for u, rec in teachers.items():
        if rec.get("ana_ix") and hmac.compare_digest(rec["ana_ix"], ix):
            return u if check_master(m, rec) else None
    for u, rec in teachers.items():
        if not rec.get("ana_ix") and check_master(m, rec):
            rec["ana_ix"] = ix
            return u
    return None


def username_for(ad, teachers):
    tr = str.maketrans("çğıöşüâîûÇĞİÖŞÜÂÎÛ", "cgiosuaiuCGIOSUAIU")
    base = re.sub(r"[^a-z0-9]+", ".", ad.translate(tr).lower()).strip(".")[:24].strip(".")
    if len(base) < 3:
        base = "ogretmen"
    taken = {linux_name(x) for x in teachers}
    u, i = base, 2
    while u in teachers or linux_name(u) in taken or not USER_RE.match(u):
        u, i = f"{base}{i}", i + 1
    return u


def linux_name(user):
    return "o-" + re.sub(r"[._]", "-", user)


def teacher_of_linux(name, teachers):
    for u in teachers:
        if linux_name(u) == name:
            return u
    return None


def ensure_linux_user(user, ad):
    name = linux_name(user)
    try:
        pwd.getpwnam(name)
        if _group_exists("okulix-ogretmen") and name not in grp.getgrnam("okulix-ogretmen").gr_mem:
            subprocess.run(["usermod", "-aG", "okulix-ogretmen", name], capture_output=True)
        return name
    except KeyError:
        pass
    groups = ",".join(g for g in TEACHER_GROUPS if _group_exists(g))
    gecos = re.sub(r"[:,\n]", " ", ad)[:60]
    subprocess.run(["useradd", "--create-home", "--shell", "/bin/bash", "--comment", gecos,
                    "--groups", groups, name], check=True, capture_output=True)
    subprocess.run(["usermod", "--lock", name], capture_output=True)
    return name


def remove_linux_user(user):
    name = linux_name(user)
    try:
        pwd.getpwnam(name)
    except KeyError:
        return
    subprocess.run(["pkill", "-KILL", "-u", name], capture_output=True)
    subprocess.run(["userdel", "--remove", name], capture_output=True)


def _group_exists(g):
    try:
        grp.getgrnam(g)
        return True
    except KeyError:
        return False


def admin_users():
    try:
        members = grp.getgrnam("sudo").gr_mem
    except KeyError:
        return []
    out = []
    for m in members:
        try:
            if pwd.getpwnam(m).pw_uid >= 1000:
                out.append(m)
        except KeyError:
            pass
    return sorted(out)


_libcrypt = None


def check_unix_password(user, pw):
    global _libcrypt
    try:
        with open("/etc/shadow", encoding="utf-8") as f:
            for line in f:
                p = line.split(":")
                if p[0] == user:
                    stored = p[1]
                    break
            else:
                return False
    except OSError:
        return False
    if not stored or stored[0] in "!*":
        return False
    if _libcrypt is None:
        _libcrypt = ctypes.CDLL(ctypes.util.find_library("crypt") or "libcrypt.so.1")
        _libcrypt.crypt.restype = ctypes.c_char_p
        _libcrypt.crypt.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
    out = _libcrypt.crypt(pw.encode(), stored.encode())
    return bool(out) and hmac.compare_digest(out.decode(), stored)


def check_admin_password(pw):
    return any(check_unix_password(a, pw) for a in admin_users())
