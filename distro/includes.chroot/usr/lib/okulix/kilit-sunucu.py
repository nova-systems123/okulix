#!/usr/bin/python3
# OKULIX Kilit v2 — board service (root, okulix-kilit.service).
# Copyright (C) 2026 Rüzgar Cengiz
# SPDX-License-Identifier: GPL-3.0-or-later

import sys as _sys_; "/usr/lib/okulix" in _sys_.path or _sys_.path.insert(1, "/usr/lib/okulix")
from dil import _t  # OKULIX: Turkish / English  # noqa: E402
import dil  # noqa: E402
import configparser
import hashlib
import hmac
import io
import json
import os
import pwd
import re
import secrets
import socket
import socketserver
import struct
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, "/usr/lib/okulix")
import kilitlib as K  # noqa: E402

from cryptography.exceptions import InvalidSignature  # noqa: E402
from cryptography.hazmat.primitives import hashes, serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey  # noqa: E402
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305  # noqa: E402
from cryptography.hazmat.primitives.kdf.hkdf import HKDF  # noqa: E402

PORT = 8781
RUN = "/run/okulix-kilit"
PAM_SOCK = RUN + "/pam.sock"
LOG = "/var/log/okulix-kilit.log"
RECOVERY_PUB = "/usr/share/okulix/kurtarma.pub"
RECOVERY_USED = K.STATE + "/kurtarma-kullanilan.json"
RECOVERY_FLAG = RUN + "/kurtarma"
SWITCH_CONF = "/etc/sddm.conf.d/zz-okulix-gecis.conf"
NONCE_LIFE = 60
NONCE_GRACE = 90
MAX_DEVICES = 5
SEP = "\x1f"

lock = threading.RLock()


def log(msg):
    line = time.strftime("%Y-%m-%d %H:%M:%S ") + msg
    print(line, flush=True)
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
        os.chmod(LOG, 0o640)
    except OSError:
        pass


class Store:
    def __init__(self):
        os.makedirs(K.STATE, mode=0o700, exist_ok=True)
        os.chmod(K.STATE, 0o700)
        kp = os.path.join(K.STATE, "tahta.json")
        if not os.path.exists(kp):
            k = X25519PrivateKey.generate()
            raw = k.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
                                  serialization.NoEncryption())
            K.atomic_json(kp, {"id": secrets.token_hex(6), "anahtar": K.b64e(raw)})
            log("new board key created")
        with open(kp, encoding="utf-8") as f:
            d = json.load(f)
        self.board_id = d["id"]
        self.key = X25519PrivateKey.from_private_bytes(K.b64d(d["anahtar"]))
        self.pub = K.b64e(self.key.public_key().public_bytes(serialization.Encoding.Raw,
                                                             serialization.PublicFormat.Raw))
        self.teachers = {}
        self.tmtime = -1
        self.reload_if_changed()

    def reload_if_changed(self):
        m = os.path.getmtime(K.TEACHERS) if os.path.exists(K.TEACHERS) else 0
        if m != self.tmtime:
            self.teachers = K.load_teachers()
            self.tmtime = m

    def save(self):
        K.save_teachers(self.teachers)
        self.tmtime = os.path.getmtime(K.TEACHERS)

    def name_of(self, user):
        rec = self.teachers.get(user, {})
        return (rec.get("hitap") or rec.get("ad") or user).strip()


def sessions():
    out = []
    try:
        lst = subprocess.run(["loginctl", "list-sessions", "--no-legend"], capture_output=True, text=True,
                             timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return out
    for line in lst.splitlines():
        sid = line.split()[0] if line.split() else ""
        if not sid:
            continue
        try:
            info = subprocess.run(["loginctl", "show-session", sid, "-p", "Id", "-p", "Type", "-p", "Active",
                                   "-p", "LockedHint", "-p", "User", "-p", "Name", "-p", "Class", "-p", "State"],
                                  capture_output=True, text=True, timeout=5).stdout
        except (OSError, subprocess.SubprocessError):
            continue
        p = dict(x.split("=", 1) for x in info.splitlines() if "=" in x)
        if p.get("State") != "closing":
            out.append(p)
    return out


def user_session(ss):
    for p in ss:
        if p.get("Class") == "user" and p.get("Type") in ("wayland", "x11") and p.get("Active") == "yes":
            return p
    return None


def board_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def write_user_file(uid, name, text, private=False):
    d = f"/run/user/{uid}"
    if not os.path.isdir(d):
        return False
    p = os.path.join(d, name)
    try:
        with open(p + ".part", "w", encoding="utf-8") as f:
            f.write(text + "\n")
        os.chown(p + ".part", uid, -1)
        os.chmod(p + ".part", 0o600 if private else 0o644)
        os.replace(p + ".part", p)
        return True
    except OSError:
        return False


class State:
    def __init__(self, store):
        self.store = store
        self.mode = "acik"
        self.session = None
        self.nonces = []
        self.used = set()
        self.qr_png = b""
        self.qr_data = ""
        self.qr_v = 0
        self.ip = ""
        self.fails = {}
        self.tokens = {}
        self.switch = None
        self.autologin = None
        self.greet = {}
        self.pin_note = {}
        self.recovery_dev = None
        self.msg = ""
        self.msg_until = 0

    def new_nonce(self):
        if len(self.used) > 500:
            self.used = set(list(self.used)[-200:])
        self.nonces.insert(0, (secrets.token_hex(8), time.time()))
        self.nonces = [x for x in self.nonces if time.time() - x[1] < NONCE_GRACE + NONCE_LIFE][:4]
        self.make_qr()

    def valid_nonce(self, n):
        now = time.time()
        for i, (x, t) in enumerate(self.nonces):
            if hmac.compare_digest(x, str(n)) and x not in self.used and (i == 0 or now - t < NONCE_LIFE + NONCE_GRACE):
                return True
        return False

    def burn_nonces(self):
        for n, _ in self.nonces:
            self.used.add(n)
        self.nonces = []

    def make_qr(self):
        conf = K.read_conf()
        self.ip = board_ip()
        n = self.nonces[0][0] if self.nonces else ""
        from urllib.parse import quote
        self.qr_data = (f"http://{self.ip}:{PORT}/w#v=2&h={self.ip}:{PORT}&b={self.store.board_id}&n={n}"
                        f"&k={self.store.pub}&a={quote(conf.get('sinif', ''))}")
        try:
            import qrcode
            q = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=10, border=2)
            q.add_data(self.qr_data)
            q.make(fit=True)
            buf = io.BytesIO()
            q.make_image(fill_color="black", back_color="white").save(buf, "PNG")
            self.qr_png = buf.getvalue()
            with open(RUN + "/qr.png.part", "wb") as f:
                f.write(self.qr_png)
            os.chmod(RUN + "/qr.png.part", 0o644)
            os.replace(RUN + "/qr.png.part", RUN + "/qr.png")
        except Exception as e:
            log(f"qr failed: {e}")
        self.qr_v += 1

    def blocked(self, key):
        return time.time() < self.fails.get(key, [0, 0])[1]

    def failed(self, key, free=3):
        c = self.fails.get(key, [0, 0])[0] + 1
        wait = 0 if c < free else min(300, 3 * 2 ** (c - free))
        self.fails[key] = [c, time.time() + wait]
        return wait

    def wait_left(self, key):
        return max(0, int(self.fails.get(key, [0, 0])[1] - time.time() + 0.99))

    def ok(self, key):
        self.fails.pop(key, None)

    def say(self, text, secs=8):
        self.msg, self.msg_until = text, time.time() + secs

    def owner_teacher(self):
        if not self.session:
            return None
        return K.teacher_of_linux(self.session.get("Name", ""), self.store.teachers)

    def grant(self, teacher, how):
        name = self.store.name_of(teacher)
        linux = K.ensure_linux_user(teacher, self.store.teachers[teacher].get("ad", teacher))
        self.burn_nonces()
        if self.mode == "kilitli" and self.session:
            if self.session.get("Name") == linux:
                write_user_file(int(self.session["User"]), "okulix-ogretmen", name)
                subprocess.run(["loginctl", "unlock-session", self.session["Id"]], capture_output=True)
                log(f"UNLOCK user={teacher} name={name!r} how={how}")
                return "acildi"
            owner = self.owner_teacher()
            self.switch = {"id": secrets.token_hex(6), "target": linux, "teacher": teacher, "ad": name,
                           "sahip": self.store.name_of(owner) if owner else _t("Yönetici"), "until": time.time() + 60}
            log(f"switch asked: {teacher} wants the board (session of {self.session.get('Name')}) how={how}")
            self.new_nonce()
            return "gecis"
        if self.mode == "giris":
            tok = secrets.token_urlsafe(24)
            self.tokens = {tok: (linux, teacher, time.time() + 30)}
            self.greet[linux] = name
            write_greeter_token(linux, tok, name)
            log(f"LOGIN user={teacher} name={name!r} how={how}")
            return "giris"
        return ""

    def do_switch(self, target, reason):
        s = self.session
        if s:
            subprocess.run(["pkill", "-USR1", "-u", s.get("Name", "-"), "-f", "/usr/lib/okulix/tahta.py"],
                           capture_output=True)
        if os.path.isdir("/run/live/medium"):
            _live_autologin_off()
        os.makedirs(os.path.dirname(SWITCH_CONF), exist_ok=True)
        with open(SWITCH_CONF, "w", encoding="utf-8") as f:
            f.write(f"# OKULIX Kilit: one-time login ({reason}); removed again after the login\n"
                    f"[Autologin]\nUser={target}\nSession=plasma\nRelogin=false\n")
        self.autologin = (target, time.time() + 120)
        log(f"SWITCH to {target} ({reason}), closing session {s.get('Id') if s else '-'}")

        def run():
            time.sleep(2.5)
            if s:
                subprocess.run(["loginctl", "terminate-session", s["Id"]], capture_output=True)
                time.sleep(1.5)
            subprocess.run(["systemctl", "restart", "sddm"], capture_output=True)
        threading.Thread(target=run, daemon=True).start()


def _live_autologin_off():
    files = ["/etc/sddm.conf"] + [os.path.join("/etc/sddm.conf.d", n) for n in
                                  (os.listdir("/etc/sddm.conf.d") if os.path.isdir("/etc/sddm.conf.d") else [])]
    for f in files:
        if not os.path.isfile(f) or f == SWITCH_CONF:
            continue
        try:
            with open(f, encoding="utf-8") as fh:
                parts = fh.read().split("\n[")
            keep = [x for x in parts if not x.lstrip("[").startswith("Autologin]")]
            if len(keep) != len(parts):
                out = "\n[".join(keep)
                if keep and parts[0] is not keep[0] and not out.startswith("["):
                    out = "[" + out
                with open(f, "w", encoding="utf-8") as fh:
                    fh.write(out)
                log(f"live: autologin removed from {f}")
        except OSError as e:
            log(f"live autologin: {f}: {e}")


store = Store()
st = State(store)


def write_greeter_token(linux, tok, name):
    p = RUN + "/giris.json"
    try:
        sd = pwd.getpwnam("sddm")
    except KeyError:
        return
    K.atomic_json(p, {"u": linux, "t": tok, "ad": name, "v": secrets.token_hex(4)}, 0o600)
    os.chown(p, sd.pw_uid, sd.pw_gid)


def clear_greeter_token():
    try:
        os.unlink(RUN + "/giris.json")
    except FileNotFoundError:
        pass


_last_status = None


def write_status():
    global _last_status
    conf = K.read_conf()
    sw = st.switch if st.switch and time.time() < st.switch["until"] else None
    admins = K.admin_users()
    d = {"mod": st.mode, "kilitli": st.mode in ("kilitli", "giris"), "qr_v": st.qr_v, "dil": dil.DIL,
         "okul": conf.get("okul_adi", ""), "sinif": conf.get("sinif", ""), "ders": lesson_line(),
         "duzen": lock_layout(), "zil": bell_info(),
         "okul_kodu_var": bool(conf.get("okul_kodu")),
         "kurulum": not conf.get("okul_kodu"),
         "okul_var": bool(conf.get("okul_kodu")), "ogretmen_sayisi": len(store.teachers),
         "bekle": st.blocked("pam"), "ip": st.ip, "tahta": store.board_id,
         "yonetici": admins[0] if admins else "", "kurtarma": os.path.exists(RECOVERY_FLAG),
         "gecis": {"id": sw["id"], "ad": sw["ad"], "sahip": sw["sahip"]} if sw else None,
         "mesaj": st.msg if time.time() < st.msg_until else "",
         "aciliyor": bool(st.tokens) or bool(sw),
         "zaman": int(time.time() // 30), "qr": st.qr_data if st.mode in ("kilitli", "giris") else ""}
    if d == _last_status:
        return
    _last_status = d
    try:
        K.atomic_json(RUN + "/durum.json", d, 0o644)
    except OSError:
        pass


def watcher():
    last_conf = None
    while True:
        try:
            with lock:
                store.reload_if_changed()
                ss = sessions()
                us = user_session(ss)
                st.session = us
                if us:
                    mode = "kilitli" if us.get("LockedHint") == "yes" else "acik"
                else:
                    mode = "giris" if any(p.get("Class") == "greeter" for p in ss) else "acik"
                showing = mode in ("kilitli", "giris")
                if mode != st.mode:
                    log(f"mode {st.mode} -> {mode} ({us.get('Name') if us else '-'})")
                    st.burn_nonces()
                    if mode != "giris":
                        clear_greeter_token()
                    if mode != "kilitli":
                        st.switch = None
                    st.mode = mode
                    if showing:
                        st.new_nonce()
                elif showing and (not st.nonces or time.time() - st.nonces[0][1] > NONCE_LIFE):
                    st.new_nonce()
                elif showing and board_ip() != st.ip:
                    st.make_qr()
                c = os.path.getmtime(K.CONF) if os.path.exists(K.CONF) else 0
                if showing and c != last_conf:
                    st.make_qr()
                last_conf = c
                if us:
                    nm = us.get("Name", "")
                    if nm in st.greet and write_user_file(int(us["User"]), "okulix-ogretmen", st.greet[nm]):
                        st.greet.pop(nm, None)
                    if nm in st.pin_note and write_user_file(int(us["User"]), "okulix-yeni-pin", st.pin_note[nm],
                                                             private=True):
                        st.pin_note.pop(nm, None)
                    if st.autologin and st.autologin[0] == nm:
                        _remove_switch_conf()
                        st.autologin = None
                if st.autologin and time.time() > st.autologin[1]:
                    _remove_switch_conf()
                    st.autologin = None
                st.tokens = {k: v for k, v in st.tokens.items() if time.time() < v[2]}
                if not st.tokens and st.mode == "giris":
                    clear_greeter_token()
                write_status()
        except Exception as e:
            log(f"watcher error: {e!r}")
        time.sleep(1)


def _remove_switch_conf():
    try:
        os.unlink(SWITCH_CONF)
    except FileNotFoundError:
        pass


def code_for(device_key, n):
    mac = hmac.new(device_key, f"kod|{store.board_id}|{n}".encode(), hashlib.sha256).digest()
    return f"{int.from_bytes(mac[:4], 'big') % 1000000:06d}"


def check_password_or_code(user, secret):
    rec = store.teachers.get(user)
    if not rec:
        return False
    if re.fullmatch(r"\d{6}", secret):
        for n, _ in st.nonces:
            if n in st.used:
                continue
            for dev in rec.get("cihazlar", []):
                if hmac.compare_digest(code_for(K.b64d(dev["anahtar"]), n), secret):
                    return "kod"
    return "sifre" if K.check_pw(secret, rec) else False


def teacher_by_code_or_pin(secret):
    if not re.fullmatch(r"\d{6}", secret):
        return None, False
    for n, _ in st.nonces:
        if n in st.used:
            continue
        for u, rec in store.teachers.items():
            for dev in rec.get("cihazlar", []):
                if hmac.compare_digest(code_for(K.b64d(dev["anahtar"]), n), secret):
                    return u, "kod"
    u = K.teacher_by_pin(secret, store.teachers)
    if u and store.teachers[u].get("_yeni_ix"):
        store.save()
    return (u, "pin") if u else (None, False)


class PamHandler(socketserver.StreamRequestHandler):
    def handle(self):
        try:
            data = json.loads(self.rfile.readline(8192).decode("utf-8"))
            pam_user, token = str(data.get("u", "")), str(data.get("p", ""))
        except (ValueError, UnicodeDecodeError):
            return self.answer("HAYIR")
        parts = token.split(SEP)
        if len(parts) < 3 or parts[0] != "okx1":
            return self.answer("HAYIR")
        with lock:
            if st.mode not in ("kilitli", "giris"):
                return self.answer("HAYIR")
            key = self.fail_key(parts[1], parts[2:])
            if st.blocked("pam") or st.blocked(key):
                left = max(st.wait_left("pam"), st.wait_left(key))
                st.say(_t('Çok fazla yanlış deneme. {0} saniye sonra tekrar deneyin.').format((left)), min(left, 30))
                return self.answer("BEKLE")
            word = self.decide(pam_user, parts[1], parts[2:])
            if word == "HAYIR" and parts[1] not in ("!gec", "!iptal"):
                st.failed("pam", free=12)
                wait = st.failed(key, free=5 if parts[1] in ("!pin", "!ana") else 3)
                if wait:
                    st.say(_t('Çok fazla yanlış deneme. {0} saniye sonra tekrar deneyin.').format((wait)), min(wait, 30))
            elif word in ("EVET", "GECIS"):
                st.ok(key)
            write_status()
            self.answer("HAYIR" if word == "GECIS" else word)

    @staticmethod
    def fail_key(a, rest):
        if a in ("!tok", "!yon", "!gec", "!iptal", "!pin"):
            return "pam" + a
        if a == "!ana":
            return "pam!ana" if len(rest) == 1 else "pam:" + (rest[0].strip().lower() if rest else "")
        return "pam:" + a.strip().lower()

    def answer(self, word):
        self.wfile.write(word.encode() + b"\n")

    def decide(self, pam_user, a, rest):
        if a == "!tok":
            t = st.tokens.get(rest[0])
            if st.mode == "giris" and t and t[0] == pam_user and time.time() < t[2]:
                st.tokens.pop(rest[0], None)
                clear_greeter_token()
                return "EVET"
            return "HAYIR"
        if a == "!yon":
            ok = K.check_admin_password(rest[0])
            if ok and (st.mode == "kilitli" or pam_user in K.admin_users()):
                st.ok("pam")
                st.burn_nonces()
                st.new_nonce()
                log(f"UNLOCK admin password (session user {pam_user})")
                return "EVET"
            log("failed admin password")
            return "HAYIR"
        if a in ("!gec", "!iptal"):
            sw = st.switch
            if sw and hmac.compare_digest(sw["id"], rest[0]) and time.time() < sw["until"]:
                st.switch = None
                if a == "!gec":
                    st.greet[sw["target"]] = sw["ad"]
                    st.say(_t('Oturum kapatılıyor, {0} için açılıyor…').format((sw['ad'])), 20)
                    st.do_switch(sw["target"], f"teacher {sw['teacher']}")
                else:
                    log("switch cancelled on the board")
            return "HAYIR"
        if a == "!pin":
            user, how = teacher_by_code_or_pin(rest[0])
            if not user:
                log("failed PIN / code")
                return "HAYIR"
            st.ok("pam")
            return self.after_teacher(pam_user, user, how)
        if a == "!ana" and len(rest) == 1:
            user = K.teacher_by_master(rest[0], store.teachers)
            if not user:
                store.save()
                log("failed master password (PIN reset)")
                return "HAYIR"
            rec = store.teachers[user]
            pin = K.new_pin({u: r for u, r in store.teachers.items() if u != user})
            K.set_pin(rec, pin)
            rec["tuz"], rec["sifre"] = K.hash_pw(pin)
            store.save()
            st.ok("pam")
            linux = K.ensure_linux_user(user, rec.get("ad", user))
            st.pin_note[linux] = pin
            log(f"new PIN with master password user={user}")
            return self.after_teacher(pam_user, user, "ana-sifre")
        if a == "!ana":
            if len(rest) < 3:
                return "HAYIR"
            user, master, new = rest[0].strip().lower(), rest[1], rest[2]
            rec = store.teachers.get(user)
            if rec and K.check_master(master, rec) and len(new) >= 6:
                rec["tuz"], rec["sifre"] = K.hash_pw(new)
                store.save()
                st.ok("pam")
                log(f"password changed with master password user={user}")
                return self.after_teacher(pam_user, user, "ana-sifre")
            log(f"failed master password user={user!r}")
            return "HAYIR"
        user = a.strip().lower()
        how = check_password_or_code(user, rest[0]) if K.USER_RE.match(user) else False
        if not how:
            log(f"failed password user={user!r}")
            return "HAYIR"
        st.ok("pam")
        return self.after_teacher(pam_user, user, how)

    @staticmethod
    def after_teacher(pam_user, user, how):
        linux = K.ensure_linux_user(user, store.teachers[user].get("ad", user))
        if pam_user == linux:
            name = store.name_of(user)
            st.greet[linux] = name
            if st.session and st.session.get("Name") == linux:
                write_user_file(int(st.session["User"]), "okulix-ogretmen", name)
            st.burn_nonces()
            st.new_nonce()
            log(f"{'UNLOCK' if st.mode == 'kilitli' else 'LOGIN'} user={user} name={name!r} how={how}")
            return "EVET"
        if st.mode in ("kilitli", "giris"):
            st.grant(user, how)
        return "GECIS"


class UnixServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True


class Http(BaseHTTPRequestHandler):
    server_version = "OKULIX-Kilit"
    sys_version = ""

    def log_message(self, *a):
        pass

    def reply(self, code, obj=None):
        body = json.dumps(obj or {}, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if self.path.startswith("/yonetim/"):
            self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        if self.path.startswith("/yonetim/"):
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "POST")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def yonetim_req(self, ip, path, d):
        if path == "/yonetim/giris":
            with lock:
                if st.blocked("yon!" + ip):
                    return self.reply(429, {"hata": _t('Çok fazla yanlış şifre. {0} sn bekleyin.').format((st.wait_left('yon!' + ip)))})
            ok = panel_sifre_dogru(str(d.get("sifre", ""))[:200])
            if ok is None:
                return self.reply(403, {"hata": _t("Bu tahtada panel şifresi yok (Kilit Ayarları › Okul dosyası · Panel).")})
            with lock:
                if not ok:
                    st.failed("yon!" + ip)
                    log(f"PANEL wrong password from {ip}")
                    return self.reply(403, {"hata": _t("Panel şifresi yanlış.")})
                st.ok("yon!" + ip)
                now = time.time()
                for x in [x for x, u in yonetim_anahtar.items() if u < now]:
                    del yonetim_anahtar[x]
                k = secrets.token_urlsafe(24)
                yonetim_anahtar[k] = now + YONETIM_OMRU
            return self.reply(200, {"anahtar": k})
        if yonetim_anahtar.get(str(d.get("k", "")), 0) < time.time():
            return self.reply(401, {"hata": "giriş"})
        if path == "/yonetim/durum":
            return self.reply(200, yonetim_durum())
        if path == "/yonetim/ayarlar":
            out = {}
            for ad, (yol, _) in AYAR_DOSYALARI.items():
                try:
                    with open(yol, encoding="utf-8") as f:
                        out[ad] = f.read()
                except OSError:
                    pass
            return self.reply(200, out)
        if path == "/yonetim/komut":
            komut = str(d.get("komut", ""))
            neden = yonetim_komut(komut, d.get("a", ""))
            if komut not in ("saat",):
                log(f"PANEL {komut} from {ip}: {neden or 'ok'}")
            return self.reply(200, {"ok": True}) if not neden else self.reply(409, {"hata": neden})
        return self.reply(404)

    WEB = {"/w": ("ogretmen.html", "text/html; charset=utf-8"), "/w/": ("ogretmen.html", "text/html; charset=utf-8"),
           "/w/manifest.json": ("manifest.json", "application/manifest+json"), "/w/ikon.png": ("ikon.png", "image/png")}

    def do_GET(self):
        web = self.WEB.get(self.path.split("?")[0].split("#")[0])
        if web:
            try:
                name = web[0]
                if dil.DIL == "en" and name in ("ogretmen.html", "manifest.json"):
                    name = name.replace(".", ".en.", 1)
                with open("/usr/share/okulix/web/" + name, "rb") as f:
                    body = f.read()
            except OSError:
                return self.reply(404)
            self.send_response(200)
            self.send_header("Content-Type", web[1])
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            return self.wfile.write(body)
        if self.path.split("?")[0] == "/":
            conf = K.read_conf()
            return self.reply(200, {"okulix": "kilit", "v": 3, "tahta": store.board_id,
                                    "okul": conf.get("okul_adi", ""), "sinif": conf.get("sinif", ""),
                                    "simdi": int(time.time())})
        self.reply(404)

    def read_json(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > 16384:
            raise ValueError("size")
        return json.loads(self.rfile.read(n).decode("utf-8"))

    def do_POST(self):
        ip = self.client_address[0]
        path = self.path.split("?")[0]
        try:
            data = self.read_json()
        except (ValueError, UnicodeDecodeError):
            return self.reply(400, {"hata": "istek"})
        if path.startswith("/yonetim/"):
            try:
                return self.yonetim_req(ip, path, data)
            except Exception as e:                          # noqa: BLE001
                log(f"PANEL error: {e!r}")
                return self.reply(500, {"hata": _t("tahtada hata")})
        with lock:
            if st.blocked("durum!" + ip if path == "/kilit/durum" else ip):
                return self.reply(429, {"hata": "bekle"})
            store.reload_if_changed()
            if path == "/kilit/kilitle":
                return self.command_req(ip, dict(data, k="kilitle", a="", eski=True))
            if path == "/kilit/komut":
                return self.command_req(ip, data)
            if path == "/kilit/durum":
                return self.status_req(ip, data)
            if st.mode not in ("kilitli", "giris"):
                return self.reply(409, {"hata": "kilitli_degil"})
            if path == "/kilit/ac":
                return self.unlock_req(ip, data)
            if path == "/kilit/kayit":
                return self.register_req(ip, data)
            if path == "/kilit/sifre":
                return self.password_req(ip, data)
            if path == "/w/kayit":
                if st.blocked("pam!pin"):
                    return self.reply(429, {"hata": "bekle"})
                return self.register_v3(ip, {"pin": str(data.get("pin", "")), "n": str(data.get("n", "")),
                                             "cihaz": str(data.get("cihaz", ""))}, K.read_conf())
            self.reply(404)

    def answer_grant(self, user, result, extra=None):
        out = {"ok": True, "ad": store.name_of(user)}
        if result == "gecis":
            out["gecis"] = True
        out.update(extra or {})
        self.reply(200, out)

    def unlock_req(self, ip, d):
        user, n, m = str(d.get("u", "")).lower(), str(d.get("n", "")), str(d.get("m", ""))
        rec = store.teachers.get(user)
        if not rec:
            return self.reply(404, {"hata": "kayitli_degil"})
        if not st.valid_nonce(n):
            st.failed(ip)
            return self.reply(403, {"hata": "eski_kod"})
        msg = f"ac|{store.board_id}|{n}".encode()
        for dev in rec.get("cihazlar", []):
            if hmac.compare_digest(hmac.new(K.b64d(dev["anahtar"]), msg, hashlib.sha256).hexdigest(), m):
                st.ok(ip)
                dev["son"] = int(time.time())
                store.save()
                return self.answer_grant(user, st.grant(user, "uygulama"))
        st.failed(ip)
        log(f"failed app unlock user={user!r} from {ip}")
        self.reply(403, {"hata": "imza"})

    def decrypt(self, d):
        eph = X25519PublicKey.from_public_bytes(K.b64d(d["e"]))
        key = HKDF(algorithm=hashes.SHA256(), length=32, salt=None,
                   info=b"okulix-kilit-v1|" + store.board_id.encode()).derive(store.key.exchange(eph))
        out = json.loads(ChaCha20Poly1305(key).decrypt(K.b64d(d["i"]), K.b64d(d["c"]),
                                                       store.board_id.encode()).decode("utf-8"))
        return out

    @staticmethod
    def pin_taken(pw, user):
        if not re.fullmatch(r"\d{6}", pw):
            return False
        ix = K.index_of("pin", pw)
        return (any(u != user and r.get("pin_ix") == ix for u, r in store.teachers.items())
                or bool(K._pin_of_unindexed(pw, store.teachers, skip=user)))

    def add_device(self, rec, dev):
        devs = [x for x in rec["cihazlar"] if x["anahtar"] != K.b64e(dev)]
        devs.append({"anahtar": K.b64e(dev), "eklendi": int(time.time()), "son": int(time.time())})
        rec["cihazlar"] = devs[-MAX_DEVICES:]

    def register_v3(self, ip, p, conf):
        if not st.valid_nonce(str(p.get("n", ""))):
            st.failed(ip)
            return self.reply(403, {"hata": "eski_kod"})
        try:
            dev = K.b64d(p["cihaz"])
            assert len(dev) == 32
        except Exception:
            return self.reply(400, {"hata": "cihaz"})
        user = K.teacher_by_pin(str(p.get("pin", "")), store.teachers)
        if user and store.teachers[user].get("_yeni_ix"):
            store.save()
        if not user:
            st.failed(ip)
            st.failed("pam!pin", free=5)
            log(f"wrong PIN (app login) from {ip}")
            return self.reply(403, {"hata": "pin"})
        rec = store.teachers[user]
        log(f"LOGIN app user={user} new phone (PIN) from {ip}")
        extra = {}
        self.add_device(rec, dev)
        store.save()
        st.ok(ip)
        extra.update({"tahta": store.board_id, "u": user})
        self.answer_grant(user, st.grant(user, "uygulama-kayit"), extra)

    def register_req(self, ip, d):
        conf = K.read_conf()
        if not conf.get("okul_kodu"):
            return self.reply(503, {"hata": "okul_kodu_yok"})
        try:
            p = self.decrypt(d)
        except Exception:
            st.failed(ip)
            return self.reply(400, {"hata": "sifreleme"})
        if "pin" in p:
            return self.register_v3(ip, p, conf)
        user, n = str(p.get("u", "")).strip().lower(), str(p.get("n", ""))
        if not K.USER_RE.match(user):
            return self.reply(400, {"hata": "kullanici_adi"})
        clash = [u for u in store.teachers if u != user and K.linux_name(u) == K.linux_name(user)]
        if clash:
            return self.reply(409, {"hata": "kullanici_adi_dolu"})
        if not st.valid_nonce(n):
            st.failed(ip)
            return self.reply(403, {"hata": "eski_kod"})
        login = bool(p.get("giris"))
        if login:
            if user not in store.teachers:
                st.failed(ip)
                return self.reply(404, {"hata": "hesap_yok"})
        else:
            proof = hmac.new(K.norm_code(conf["okul_kodu"]).encode(), f"kayit|{user}|{n}".encode(),
                             hashlib.sha256).hexdigest()
            if not hmac.compare_digest(proof, str(p.get("kanit", ""))):
                st.failed(ip)
                log(f"wrong school code in registration user={user!r} from {ip}")
                return self.reply(403, {"hata": "okul_kodu"})
        pw = str(p.get("sifre", ""))
        if len(pw) < 6:
            return self.reply(400, {"hata": "sifre_kisa"})
        try:
            dev = K.b64d(p["cihaz"])
            assert len(dev) == 32
        except Exception:
            return self.reply(400, {"hata": "cihaz"})
        if self.pin_taken(pw, user):
            return self.reply(409, {"hata": "pin_dolu"})
        rec = store.teachers.get(user)
        if rec:
            if not K.check_pw(pw, rec):
                st.failed(ip)
                return self.reply(403, {"hata": "sifre"})
            if p.get("ana") and not rec.get("ana_sifre"):
                K.set_master(rec, str(p["ana"]))
            if re.fullmatch(r"\d{6}", pw) and not rec.get("pin_ix"):
                K.set_pin(rec, pw)
            if login:
                log(f"LOGIN app user={user} new phone from {ip}")
        else:
            rec = K.new_teacher(str(p.get("ad", "")).strip() or user, str(p.get("hitap", "")), pw,
                                str(p["ana"]) if p.get("ana") else None)
            store.teachers[user] = rec
            log(f"NEW teacher user={user} name={rec['ad']!r} from {ip}")
        self.add_device(rec, dev)
        store.save()
        st.ok(ip)
        self.answer_grant(user, st.grant(user, "uygulama-kayit"), {"tahta": store.board_id})

    def password_req(self, ip, d):
        try:
            p = self.decrypt(d)
        except Exception:
            st.failed(ip)
            return self.reply(400, {"hata": "sifreleme"})
        user = str(p.get("u", "")).strip().lower()
        rec = store.teachers.get(user)
        if not rec:
            return self.reply(404, {"hata": "kayitli_degil"})
        if not st.valid_nonce(str(p.get("n", ""))):
            st.failed(ip)
            return self.reply(403, {"hata": "eski_kod"})
        if not K.check_master(str(p.get("ana", "")), rec):
            st.failed(ip)
            log(f"failed master password (app) user={user!r} from {ip}")
            return self.reply(403, {"hata": "ana_sifre"})
        new = str(p.get("yeni", ""))
        if len(new) < 6:
            return self.reply(400, {"hata": "sifre_kisa"})
        if self.pin_taken(new, user):
            return self.reply(409, {"hata": "pin_dolu"})
        rec["tuz"], rec["sifre"] = K.hash_pw(new)
        if re.fullmatch(r"\d{6}", new):
            K.set_pin(rec, new)
        store.save()
        st.ok(ip)
        log(f"password changed with master password (app) user={user}")
        self.reply(200, {"ok": True})

    def signed_by(self, user, msg, m):
        rec = store.teachers.get(user)
        for dev in (rec or {}).get("cihazlar", []):
            if hmac.compare_digest(hmac.new(K.b64d(dev["anahtar"]), msg.encode(), hashlib.sha256).hexdigest(), m):
                return True
        return False

    def status_req(self, ip, d):
        user, t, m = str(d.get("u", "")).lower(), int(d.get("t", 0) or 0), str(d.get("m", ""))
        if abs(time.time() - t) > 60:
            return self.reply(400, {"hata": "saat", "simdi": int(time.time())})
        if not self.signed_by(user, f"durum|{store.board_id}|{t}", m):
            st.failed("durum!" + ip)
            return self.reply(403, {"hata": "imza"})
        st.ok("durum!" + ip)
        s = st.session
        owner = st.owner_teacher()
        conf = K.read_conf()
        self.reply(200, {"mod": st.mode, "benim": bool(s and s.get("Name") == K.linux_name(user)),
                         "oturum": store.name_of(owner) if owner else (_t("Yönetici") if s else ""),
                         "okul": conf.get("okul_adi", ""), "sinif": conf.get("sinif", ""), "ders": lesson_line(),
                         "tahta": store.board_id, **today_plan()})

    def command_req(self, ip, d):
        user, t, m = str(d.get("u", "")).lower(), int(d.get("t", 0) or 0), str(d.get("m", ""))
        k, a, r = str(d.get("k", "")), str(d.get("a", ""))[:300], str(d.get("r", ""))[:32]
        s = st.session
        if k not in REMOTE or user not in store.teachers or abs(time.time() - t) > 120:
            if k in REMOTE and user in store.teachers:
                return self.reply(400, {"hata": "saat", "simdi": int(time.time())})
            return self.reply(400, {"hata": "komut"})
        msg = f"kilitle|{store.board_id}|{t}" if d.get("eski") else f"komut|{store.board_id}|{t}|{r}|{k}|{a}"
        if ("c", m) in st.used:
            return self.reply(409, {"hata": "tekrar"})
        if not self.signed_by(user, msg, m):
            st.failed(ip)
            return self.reply(403, {"hata": "imza"})
        st.ok(ip)
        st.used.add(("c", m))
        if not s or st.mode != "acik":
            return self.reply(409, {"hata": "kilitlenemez" if k == "kilitle" else "oturum_yok"})
        if s.get("Name") != K.linux_name(user):
            return self.reply(403, {"hata": "baskasinin_oturumu"})
        ok = REMOTE[k](s, a)
        if k in ("kilitle", "karart", "mesaj"):
            log(f"REMOTE {k} from phone user={user}")
        return self.reply(200, {"ok": True}) if ok else self.reply(400, {"hata": "komut"})


class VirtualKeys:
    KEYS = {"ileri": 109, "geri": 104, "basla": 63, "bitir": 1, "ses+": 115, "ses-": 114, "sessiz": 113}

    def __init__(self):
        self.fd = None

    def open(self):
        import fcntl
        fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
        fcntl.ioctl(fd, 0x40045564, 1)
        for code in self.KEYS.values():
            fcntl.ioctl(fd, 0x40045565, code)
        name = b"OKULIX telefon kumandasi".ljust(80, b"\0")
        os.write(fd, name + struct.pack("HHHHi", 6, 0x0c0c, 0x0001, 1, 0) + b"\0" * (4 * 64 * 4))
        fcntl.ioctl(fd, 0x5501)
        time.sleep(0.6)
        self.fd = fd

    def press(self, name):
        code = self.KEYS.get(name)
        if code is None:
            return False
        try:
            if self.fd is None:
                self.open()
            for value in (1, 0):
                os.write(self.fd, struct.pack("llHHi", 0, 0, 1, code, value) + struct.pack("llHHi", 0, 0, 0, 0, 0))
            return True
        except OSError as e:
            log(f"virtual keys: {e}")
            self.fd = None
            return False


vkeys = VirtualKeys()


def to_session(kind):
    def run(s, a):
        return write_user_file(int(s["User"]), f"okulix-uzaktan-{kind}",
                               json.dumps({"id": secrets.token_hex(6), "k": kind, "a": a}, ensure_ascii=False))
    return run


REMOTE = {
    "kilitle": lambda s, a: subprocess.run(["loginctl", "lock-session", s["Id"]], capture_output=True).returncode == 0,
    "tus": lambda s, a: vkeys.press(a),
    "karart": to_session("karart"),
    "sayac": to_session("sayac"),
    "mesaj": to_session("mesaj"),
    "ac": to_session("ac"),
}


PANEL_SIFRE = "/etc/okulix/panel.json"
AYAR_DOSYALARI = {"okul-saatleri": ("/etc/okulix/okul-saatleri.conf", ("dersler",)),
                  "otomatik-kapanma": ("/etc/okulix/otomatik-kapanma.conf", ("kapanma",))}
YONETIM_OMRU = 12 * 3600
yonetim_anahtar = {}
guncelleme = {"durum": "", "zaman": 0}


def panel_sifre_dogru(girilen):
    import base64
    try:
        with open(PANEL_SIFRE, encoding="utf-8") as f:
            r = json.load(f)
        tuz, ozet, tur = base64.b64decode(r["tuz"]), base64.b64decode(r["ozet"]), int(r["tur"])
    except (OSError, ValueError, KeyError):
        return None
    return hmac.compare_digest(hashlib.pbkdf2_hmac("sha256", girilen.encode(), tuz, tur), ozet)


def okulix_surum():
    try:
        with open("/usr/share/okulix/os-release", encoding="utf-8") as f:
            for line in f:
                if line.startswith("PRETTY_NAME="):
                    return line.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return ""


def ayar_damgasi():
    h = hashlib.sha256()
    for yol, _ in AYAR_DOSYALARI.values():
        try:
            with open(yol, "rb") as f:
                h.update(f.read())
        except OSError:
            pass
    return h.hexdigest()[:10]


def kaydet_ve(komut):
    def is_():
        time.sleep(2)
        with lock:
            s = st.session
        if s:
            subprocess.run(["pkill", "-USR1", "-u", s.get("Name", "-"), "-f", "/usr/lib/okulix/tahta.py"],
                           capture_output=True)
            time.sleep(5)
        subprocess.run(["systemctl", komut], capture_output=True)
    threading.Thread(target=is_, daemon=True).start()


def guncelle_arkada():
    def is_():
        guncelleme.update(durum="kontrol", zaman=time.time())
        r = subprocess.run(["/usr/lib/okulix/guncelle-kur", "kontrol"], capture_output=True, text=True, timeout=900)
        if r.returncode != 0:
            guncelleme.update(durum=_t("hata: internet yok"), zaman=time.time())
            return
        guncelleme.update(durum="kuruluyor", zaman=time.time())
        r = subprocess.run(["/usr/lib/okulix/guncelle-kur", "kur"], capture_output=True, text=True, timeout=3700)
        try:
            ok = json.loads(r.stdout or "{}").get("ok")
        except ValueError:
            ok = False
        guncelleme.update(durum="bitti" if ok else "hata", zaman=time.time())
        log(f"PANEL update finished ok={ok}")
    if guncelleme["durum"] in ("kontrol", "kuruluyor"):
        return False
    threading.Thread(target=is_, daemon=True).start()
    return True


def ayar_yaz(ad, metin):
    if ad not in AYAR_DOSYALARI or not isinstance(metin, str) or len(metin) > 8192:
        return False
    yol, bolumler = AYAR_DOSYALARI[ad]
    c = configparser.ConfigParser()
    try:
        c.read_string(metin)
    except configparser.Error:
        return False
    if not all(c.has_section(b) for b in bolumler):
        return False
    tmp = yol + ".panel"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(metin)
    os.chmod(tmp, 0o644)
    os.replace(tmp, yol)
    return True


def yonetim_komut(komut, a):
    if not isinstance(a, (str, int, float)) or isinstance(a, bool):
        return _t("komut biçimi yanlış")
    with lock:
        s, mode = st.session, st.mode
    acik = bool(s) and mode == "acik"
    if komut == "kilitle":
        if not acik:
            return "" if mode in ("kilitli", "giris") else _t("oturum yok")
        ok = subprocess.run(["loginctl", "lock-session", s["Id"]], capture_output=True).returncode == 0
        return "" if ok else "kilitlenemedi"
    if komut == "mesaj":
        a = str(a)[:300]
        st.say(a, 120 if a else 0)
        if acik:
            to_session("mesaj")(s, a)
        return ""
    if komut in ("karart", "sayac"):
        if not acik:
            return _t("kimse derste değil")
        return "" if to_session(komut)(s, str(a)[:300]) else _t("olmadı")
    if komut in ("kapat", "yeniden"):
        kaydet_ve("poweroff" if komut == "kapat" else "reboot")
        return ""
    if komut == "saat":
        try:
            t = int(a)
        except (TypeError, ValueError):
            return _t("saat okunamadı")
        if t < 1767225600:
            return _t("paneldeki saat yanlış")
        if abs(t - time.time()) < 30:
            return ""
        r = subprocess.run(["date", "-s", f"@{t}"], capture_output=True)
        subprocess.run(["hwclock", "--systohc"], capture_output=True)
        log(f"PANEL clock set from panel (was {int(time.time() - t):+d} s off)")
        return "" if r.returncode == 0 else _t("saat ayarlanamadı")
    if komut == "guncelle":
        return "" if guncelle_arkada() else _t("zaten güncelleniyor")
    if komut == "ayar":
        try:
            d = json.loads(a)
        except (TypeError, ValueError):
            return _t("ayar okunamadı")
        if not isinstance(d, dict) or not d:
            return _t("ayar okunamadı")
        for ad, metin in d.items():
            if not ayar_yaz(ad, metin):
                return _t("ayar dosyası bozuk")
        log(f"PANEL settings copied: {', '.join(sorted(d))}")
        return ""
    return _t("bilinmeyen komut")


def yonetim_durum():
    conf = K.read_conf()
    with lock:
        owner, mode, s = st.owner_teacher(), st.mode, st.session
        ogretmen = len(store.teachers)
    try:
        up = int(float(open("/proc/uptime").read().split()[0]))
    except (OSError, ValueError, IndexError):
        up = 0
    try:
        v = os.statvfs("/")
        disk = round(v.f_bavail * v.f_frsize / 1e9, 1)
    except OSError:
        disk = 0
    return {"tahta": store.board_id, "okul": conf.get("okul_adi", ""), "sinif": conf.get("sinif", ""),
            "mod": mode, "oturum": store.name_of(owner) if owner else (_t("Yönetici") if s else ""),
            "surum": okulix_surum(), "acik_sure": up, "disk_gb": disk, "simdi": int(time.time()),
            "ogretmen": ogretmen, "ders": lesson_line(), "ayar": ayar_damgasi(),
            "guncelleme": guncelleme["durum"], "ip": board_ip()}


def duyuru():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    while True:
        try:
            conf = K.read_conf()
            with lock:
                owner, mode = st.owner_teacher(), st.mode
            b = {"okulix": 1, "port": 8791, "yonetim": PORT, "mod": mode, "id": store.board_id,
                 "okul": conf.get("okul_adi", ""), "sinif": conf.get("sinif", ""),
                 "kullanici": store.name_of(owner) if owner else ""}
            s.sendto(json.dumps(b, ensure_ascii=False).encode(), ("255.255.255.255", 8792))
        except Exception:
            pass
        time.sleep(5)


def recovery_pub():
    try:
        with open(RECOVERY_PUB, encoding="ascii") as f:
            return Ed25519PublicKey.from_public_bytes(K.b64d(f.read().strip()))
    except (OSError, ValueError):
        return None


def removable_partitions():
    out = set()
    for dev in os.listdir("/sys/block"):
        try:
            with open(f"/sys/block/{dev}/removable") as f:
                rem = f.read().strip() == "1"
        except OSError:
            continue
        usb = "usb" in os.path.realpath(f"/sys/block/{dev}")
        if not (rem or usb) or dev.startswith(("loop", "sr", "ram", "zram")):
            continue
        parts = [p for p in os.listdir(f"/sys/block/{dev}") if p.startswith(dev)]
        out.update(parts or [dev])
    return out


def read_recover_file(part):
    mnt = RUN + "/usb"
    os.makedirs(mnt, mode=0o700, exist_ok=True)
    r = subprocess.run(["mount", "-o", "ro,nosuid,nodev,noexec,noatime", f"/dev/{part}", mnt],
                       capture_output=True, timeout=15)
    if r.returncode != 0:
        return None
    try:
        for name in ("RECOVER", "RECOVER.txt", "recover", "recover.txt"):
            try:
                fd = os.open(os.path.join(mnt, name), os.O_RDONLY | os.O_NOFOLLOW)
            except OSError:
                continue
            with os.fdopen(fd, "rb") as f:
                if os.fstat(f.fileno()).st_size > 16384:
                    return None
                return f.read(16384).decode("ascii", "replace")
        return None
    finally:
        subprocess.run(["umount", "-l", mnt], capture_output=True, timeout=15)


def check_recover(text):
    pub = recovery_pub()
    lines = [x.strip() for x in text.strip().splitlines() if x.strip()]
    if not pub or len(lines) != 3 or lines[0] != "OKULIX-KURTARMA-1":
        return None, "bicim"
    try:
        pub.verify(K.b64d(lines[2]), lines[1].encode())
        d = json.loads(K.b64d(lines[1]))
    except (InvalidSignature, ValueError):
        return None, "imza"
    if d.get("b") != store.board_id:
        return None, "baska_tahta"
    if time.time() > float(d.get("x", 0)):
        return None, "suresi_dolmus"
    try:
        with open(RECOVERY_USED, encoding="utf-8") as f:
            used = json.load(f)
    except (OSError, ValueError):
        used = []
    if d.get("n") in used:
        return None, "kullanilmis"
    used.append(d.get("n"))
    K.atomic_json(RECOVERY_USED, used[-200:])
    return d, ""


def usb_watcher():
    seen = removable_partitions()
    while True:
        time.sleep(2)
        try:
            now = removable_partitions()
            if os.path.exists(RECOVERY_FLAG) and st.recovery_dev and st.recovery_dev not in now:
                end_recovery("USB stick removed")
            new = now - seen
            seen = now
            if not new or st.mode not in ("kilitli", "giris") or not recovery_pub():
                continue
            for part in sorted(new):
                text = read_recover_file(part)
                if text is None:
                    continue
                d, why = check_recover(text)
                with lock:
                    if not d:
                        log(f"RECOVERY refused ({why}) from /dev/{part}")
                        st.say(_t("Kurtarma anahtarı geçersiz: ") + {"imza": _t("imza doğrulanamadı"),
                                                                "baska_tahta": _t("başka bir tahtaya ait"),
                                                                "suresi_dolmus": _t("süresi dolmuş"),
                                                                "kullanilmis": _t("daha önce kullanılmış"),
                                                                "bicim": _t("dosya bozuk")}.get(why, why))
                        continue
                    admins = K.admin_users()
                    if not admins:
                        log("RECOVERY: no admin account")
                        continue
                    st.recovery_dev = part
                    with open(RECOVERY_FLAG, "w") as f:
                        f.write(f"{int(time.time())} {d.get('n')}\n")
                    os.chmod(RECOVERY_FLAG, 0o644)
                    log(f"RECOVERY MODE opened with key {d.get('n')} from /dev/{part}")
                    st.say(_t("Kurtarma modu açılıyor…"), 20)
                    st.do_switch(admins[0], "USB recovery")
                break
        except Exception as e:
            log(f"usb watcher error: {e!r}")


def end_recovery(why):
    try:
        os.unlink(RECOVERY_FLAG)
    except FileNotFoundError:
        pass
    st.recovery_dev = None
    log(f"RECOVERY MODE ended ({why})")
    with lock:
        if st.session:
            subprocess.run(["loginctl", "lock-session", st.session["Id"]], capture_output=True)


def lock_layout():
    try:
        with open("/etc/okulix/gorunum.conf", encoding="utf-8") as f:
            k = json.load(f).get("kilit")
        return k if k in ("klasik", "buzlu") else "klasik"
    except (OSError, ValueError):
        return "klasik"


def bell_info():
    try:
        import okulsaat
        import datetime as dt
        now = dt.datetime.now()
        cfg = okulsaat.load()
        kind, num, t = okulsaat.state(cfg, now)
        ls = cfg["lessons"]
        if kind == "ders":
            a, b = ls[num - 1]
            sol, sag = _t('{0}. ders').format((num)), _t('Teneffüse {0} dk').format((okulsaat.minutes_until(b, now)))
        elif kind == "teneffus":
            a, b = ls[num - 2][1], ls[num - 1][0]
            sol, sag = _t("Teneffüs"), _t('{0}. derse {1} dk').format((num), (okulsaat.minutes_until(b, now)))
        else:
            return None
        day = now.date()
        start, end = dt.datetime.combine(day, a), dt.datetime.combine(day, b)
        oran = (now - start).total_seconds() / max(1.0, (end - start).total_seconds())
        return {"sol": sol, "sag": sag, "oran": round(min(1.0, max(0.0, oran)), 2)}
    except Exception:
        return None


def today_plan():
    try:
        import okulsaat
        import datetime as dt
        now = dt.datetime.now()
        cfg = okulsaat.load()
        if now.isoweekday() not in cfg["zil_gunler"]:
            return {"program": [], "simdi": 0}
        kind, num, _ = okulsaat.state(cfg, now)
        return {"program": [[a.strftime("%H:%M"), b.strftime("%H:%M")] for a, b in cfg["lessons"]],
                "simdi": num if kind == "ders" else 0}
    except Exception:
        return {"program": [], "simdi": 0}


def lesson_line():
    try:
        import okulsaat
        import datetime as dt
        now = dt.datetime.now()
        kind, num, t = okulsaat.state(okulsaat.load(), now)
        if kind == "ders":
            return _t('{0}. ders · {1} dk kaldı').format((num), (okulsaat.minutes_until(t, now)))
        if kind == "teneffus":
            return _t("Teneffüs · {0} dk · {1}. ders {2}'de").format((okulsaat.minutes_until(t, now)), (num), (t.strftime('%H:%M')))
        if kind == "once":
            return _t("1. ders {0}'de").format((t.strftime('%H:%M')))
    except Exception:
        pass
    return ""


def school_day_watcher():
    import datetime as dt
    import okulsaat
    locked_break = None
    off_done = None
    ders_oturumu = None
    while True:
        time.sleep(20)
        try:
            now = dt.datetime.now()
            cfg = okulsaat.load()
            kind, num, t = okulsaat.state(cfg, now)
            if kind == "ders":
                with lock:
                    ders_oturumu = st.session.get("Id") if st.session and st.mode == "acik" else ders_oturumu
            if kind == "teneffus" and cfg.get("teneffus_kilit", True):
                key = (now.date(), num)
                start = dt.datetime.combine(now.date(), cfg["lessons"][num - 2][1])
                with lock:
                    s, owner = st.session, st.owner_teacher()
                    if (locked_break != key and st.mode == "acik" and s and owner and s.get("Id") == ders_oturumu
                            and now >= start + dt.timedelta(minutes=1) and okulsaat.minutes_until(t, now) >= 3):
                        locked_break = key
                        subprocess.run(["loginctl", "lock-session", s["Id"]], capture_output=True)
                        st.say(_t('Teneffüs 🔔 Tahta kilitlendi.').format(), 60)
                        log(f"break lock (before lesson {num}), session of {owner}")
            c = configparser.ConfigParser()
            c.read(okulsaat.KAPANMA_CONF, encoding="utf-8")
            k = c["kapanma"] if c.has_section("kapanma") else {}
            if not okulsaat.yes(k.get("etkin", "true")) or off_done == now.date():
                continue
            when = okulsaat.parse_time(k.get("saat", "18:30")) or dt.time(18, 30)
            warn = int(k.get("uyari_dakika", "5")) if str(k.get("uyari_dakika", "5")).isdigit() else 5
            due = dt.datetime.combine(now.date(), when) + dt.timedelta(minutes=warn)
            if now.isoweekday() in okulsaat.parse_days(k.get("gunler", "1,2,3,4,5,6,7")) and \
                    due <= now <= due + dt.timedelta(minutes=30):
                with lock:
                    mode, s = st.mode, st.session
                if mode in ("giris", "kilitli"):
                    off_done = now.date()
                    try:
                        up = float(open("/proc/uptime").read().split()[0])
                    except (OSError, ValueError, IndexError):
                        up = 1e9
                    if up < 15 * 60:
                        log("end of school day: board started recently, not switching off")
                        continue
                    vazgecti = False
                    for left in range(120, 0, -1):
                        st.say(_t('Okul günü bitti. Tahta {0}:{1:02d} sonra kapanacak. Kapanmasın istiyorsanız giriş yapın.').format((left // 60), (left % 60)), 3)
                        with lock:
                            mode = st.mode
                            bekleyen = bool(st.switch and time.time() < st.switch["until"])
                        if mode not in ("giris", "kilitli") or bekleyen:
                            vazgecti = True
                            break
                        time.sleep(1)
                    if vazgecti:
                        st.say("", 0)
                        log("end of school day: someone logged in, not switching off")
                        continue
                    with lock:
                        mode, s = st.mode, st.session
                    log(f"end of school day: switching off ({mode})")
                    if s:
                        subprocess.run(["pkill", "-USR1", "-u", s.get("Name", "-"), "-f", "/usr/lib/okulix/tahta.py"],
                                       capture_output=True)
                        time.sleep(5)
                    subprocess.run(["systemctl", "poweroff"], capture_output=True)
        except Exception as e:
            log(f"school day watcher: {e}")


GUC_SURE = 30


def _guc_aygitlari():
    out = []
    try:
        with open("/proc/bus/input/devices", encoding="utf-8", errors="replace") as f:
            bloklar = f.read().split("\n\n")
    except OSError:
        return out
    for b in bloklar:
        ev = re.search(r"^H: Handlers=.*?\b(event\d+)", b, re.M)
        kb = re.search(r"^B: KEY=([0-9a-f ]+)$", b, re.M)
        if not ev or not kb:
            continue
        bits = 0
        for w in kb.group(1).split():
            bits = (bits << 64) | int(w, 16)
        if bits >> 116 & 1:
            out.append("/dev/input/" + ev.group(1))
    return out


guc_iptal = threading.Event()
guc_sayiyor = threading.Event()


def guc_geri_sayim():
    try:
        log("power button on the lock screen: countdown")
        for left in range(GUC_SURE, 0, -1):
            st.say(_t('Tahta {0} saniye sonra kapanacak. Vazgeçmek için güç düğmesine yeniden basın ya da giriş yapın.').format((left)), 3)
            for _ in range(10):
                with lock:
                    mode = st.mode
                if guc_iptal.is_set() or mode != "kilitli":
                    st.say(_t("Kapatma iptal edildi."), 5)
                    log("power button countdown cancelled")
                    return
                time.sleep(0.1)
        st.say(_t("Dersler kaydediliyor, tahta kapanıyor…"), 60)
        log("power button: switching off")
        kaydet_ve("poweroff")
    finally:
        guc_sayiyor.clear()


def guc_dugmesi_watcher():
    import select
    fmt = "llHHi"
    n = struct.calcsize(fmt)
    acik = {}
    son_tarama = 0
    while True:
        try:
            if time.time() - son_tarama > 30:
                son_tarama = time.time()
                for yol in _guc_aygitlari():
                    if yol not in acik:
                        try:
                            acik[yol] = os.open(yol, os.O_RDONLY | os.O_NONBLOCK)
                        except OSError:
                            pass
            if not acik:
                time.sleep(30)
                continue
            hazir, _, _ = select.select(list(acik.values()), [], [], 5)
            for fd in hazir:
                try:
                    veri = os.read(fd, n * 64)
                except OSError:
                    for yol, f in list(acik.items()):
                        if f == fd:
                            os.close(fd)
                            del acik[yol]
                    continue
                for i in range(0, len(veri) - n + 1, n):
                    _, _, tip, kod, deger = struct.unpack_from(fmt, veri, i)
                    if tip != 1 or kod != 116 or deger != 1:
                        continue
                    with lock:
                        mode = st.mode
                    if mode != "kilitli":
                        continue
                    if guc_sayiyor.is_set():
                        guc_iptal.set()
                    else:
                        guc_iptal.clear()
                        guc_sayiyor.set()
                        threading.Thread(target=guc_geri_sayim, daemon=True).start()
        except Exception as e:
            log(f"power button watcher: {e}")
            time.sleep(5)


def main():
    os.makedirs(RUN, mode=0o755, exist_ok=True)
    _remove_switch_conf()
    for p in (PAM_SOCK, RECOVERY_FLAG, RUN + "/giris.json"):
        try:
            os.unlink(p)
        except FileNotFoundError:
            pass
    us = UnixServer(PAM_SOCK, PamHandler)
    os.chmod(PAM_SOCK, 0o666)
    threading.Thread(target=us.serve_forever, daemon=True).start()
    threading.Thread(target=watcher, daemon=True).start()
    threading.Thread(target=usb_watcher, daemon=True).start()
    threading.Thread(target=school_day_watcher, daemon=True).start()
    threading.Thread(target=duyuru, daemon=True).start()
    threading.Thread(target=guc_dugmesi_watcher, daemon=True).start()
    ThreadingHTTPServer.allow_reuse_address = True
    hs = ThreadingHTTPServer(("0.0.0.0", PORT), Http)
    hs.daemon_threads = True
    log(f"OKULIX Kilit v2 started (board {store.board_id}, {len(store.teachers)} teachers, "
        f"recovery key {'yes' if recovery_pub() else 'no'})")
    hs.serve_forever()


if __name__ == "__main__":
    main()
