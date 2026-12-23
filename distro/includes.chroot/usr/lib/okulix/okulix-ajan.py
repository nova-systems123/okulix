#!/usr/bin/python3
# OKULIX okul paneli ajanı (1.0): runs in every board session.
# Copyright (C) 2026 Rüzgar Cengiz
# SPDX-License-Identifier: GPL-3.0-or-later

import sys as _sys_; "/usr/lib/okulix" in _sys_.path or _sys_.path.insert(1, "/usr/lib/okulix")
from dil import _t  # OKULIX: Turkish / English  # noqa: E402
import dil  # noqa: E402
import base64
import fcntl
import getpass
import hashlib
import http.server
import json
import os
import pwd
import secrets
import socket
import socketserver
import struct
import sys
import threading
import time
import urllib.parse

PORT, DUYURU = 8791, 8792
PANEL_SIFRE = "/etc/okulix/panel.json"
DURUM = "/run/okulix-kilit/durum.json"
SAYFA = "/usr/share/okulix/okul-paneli.en.html" if dil.DIL == "en" else "/usr/share/okulix/okul-paneli.html"
ANAHTAR_OMRU = 12 * 3600

KONTROL = {"n": 0}
KONTROL_KILIT = threading.Lock()
ANAHTARLAR = {}
TAHTALAR = {}


def sinif_bilgisi():
    try:
        with open(DURUM, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    tid = str(d.get("tahta", ""))
    u = getpass.getuser()
    try:
        ad = pwd.getpwnam(u).pw_gecos.split(",")[0] or u
    except KeyError:
        ad = u
    return {"okul": d.get("okul", ""), "sinif": d.get("sinif", ""), "kullanici": ad, "id": tid or socket.gethostname()}


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def sifre_dogru(girilen):
    try:
        with open(PANEL_SIFRE, encoding="utf-8") as f:
            r = json.load(f)
        tuz, ozet, tur = base64.b64decode(r["tuz"]), base64.b64decode(r["ozet"]), int(r["tur"])
    except (OSError, ValueError, KeyError):
        return None
    return secrets.compare_digest(hashlib.pbkdf2_hmac("sha256", girilen.encode(), tuz, tur), ozet)


def anahtar_gecerli(k):
    t = ANAHTARLAR.get(k or "")
    return bool(t and t > time.time())


class Ekran:
    def __init__(self):
        self.kilit = threading.Lock()
        self.ham = (0.0, None)
        self.jpg = {}
        self.boyut = (1920, 1080)

    def _yakala(self):
        import dbus
        from PyQt6.QtGui import QImage
        if not hasattr(self, "ss"):
            self.ss = dbus.Interface(dbus.SessionBus().get_object("org.kde.KWin.ScreenShot2", "/org/kde/KWin/ScreenShot2"),
                                     "org.kde.KWin.ScreenShot2")
        r, w = os.pipe()
        try:
            meta = self.ss.CaptureActiveScreen({"include-cursor": True, "native-resolution": False},
                                               dbus.types.UnixFd(w), signature="a{sv}h")
        finally:
            os.close(w)
        W, H, st = int(meta["width"]), int(meta["height"]), int(meta["stride"])
        gerek, parca, n = st * H, [], 0
        while n < gerek:
            p = os.read(r, min(1 << 20, gerek - n))
            if not p:
                break
            parca.append(p)
            n += len(p)
        os.close(r)
        self.boyut = (W, H)
        return QImage(b"".join(parca), W, H, st, QImage.Format(int(meta["format"]))).copy()

    def jpeg(self, genislik):
        from PyQt6.QtCore import QBuffer, QByteArray, QIODevice, Qt
        genislik = max(160, min(1600, genislik))
        with self.kilit:
            simdi = time.monotonic()
            j = self.jpg.get(genislik)
            if j and simdi - j[0] < 0.08:
                return j[1]
            if self.ham[1] is None or simdi - self.ham[0] > 0.08:
                self.ham = (simdi, self._yakala())
            img = self.ham[1]
            if img.width() > genislik:
                img = img.scaledToWidth(genislik, Qt.TransformationMode.SmoothTransformation)
            ba = QByteArray()
            b = QBuffer(ba)
            b.open(QIODevice.OpenModeFlag.WriteOnly)
            img.save(b, "JPG", 72 if genislik > 600 else 60)
            veri = bytes(ba)
            self.jpg[genislik] = (simdi, veri)
            return veri


EV_SYN, EV_KEY, EV_ABS = 0, 1, 3
BTN_TOUCH = 0x14a
ABS_X, ABS_Y = 0, 1
ABS_MT_SLOT, ABS_MT_POSITION_X, ABS_MT_POSITION_Y, ABS_MT_TRACKING_ID = 0x2f, 0x35, 0x36, 0x39
UI_SET_EVBIT, UI_SET_KEYBIT, UI_SET_ABSBIT, UI_SET_PROPBIT = 0x40045564, 0x40045565, 0x40045567, 0x4004556E
UI_DEV_SETUP, UI_ABS_SETUP, UI_DEV_CREATE = 0x405C5503, 0x401C5504, 0x5501
INPUT_PROP_DIRECT = 1
SLOTLAR, OLCEK = 10, 32767


class Dokunmatik:
    def __init__(self):
        self.fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
        for bit, deger in ((UI_SET_EVBIT, EV_KEY), (UI_SET_EVBIT, EV_ABS), (UI_SET_KEYBIT, BTN_TOUCH),
                           (UI_SET_PROPBIT, INPUT_PROP_DIRECT)):
            fcntl.ioctl(self.fd, bit, deger)
        for kod, mx in ((ABS_X, OLCEK), (ABS_Y, OLCEK), (ABS_MT_SLOT, SLOTLAR - 1),
                        (ABS_MT_POSITION_X, OLCEK), (ABS_MT_POSITION_Y, OLCEK), (ABS_MT_TRACKING_ID, 65535)):
            fcntl.ioctl(self.fd, UI_SET_ABSBIT, kod)
            fcntl.ioctl(self.fd, UI_ABS_SETUP, struct.pack("HHiiiiii", kod, 0, 0, 0, mx, 0, 0, 0))
        fcntl.ioctl(self.fd, UI_DEV_SETUP, struct.pack("HHHH80sI", 0x06, 0x4f4b, 0x0002, 1, b"OKULIX Okul Paneli", 0))
        fcntl.ioctl(self.fd, UI_DEV_CREATE)
        self.kilit = threading.Lock()
        self.slot, self.sayac, self.son_slot = {}, 1, -1

    def _yaz(self, tip, kod, deger):
        os.write(self.fd, struct.pack("llHHi", 0, 0, tip, kod, deger))

    def _sec(self, s):
        if s != self.son_slot:
            self._yaz(EV_ABS, ABS_MT_SLOT, s)
            self.son_slot = s

    def olay(self, istemci, t, i, x, y):
        x, y = max(0, min(OLCEK, int(x * OLCEK))), max(0, min(OLCEK, int(y * OLCEK)))
        with self.kilit:
            a = (istemci, i)
            if t == "d":
                bos = [s for s in range(SLOTLAR) if s not in self.slot.values()]
                if not bos or a in self.slot:
                    return
                self.slot[a] = s = bos[0]
                self._sec(s)
                self._yaz(EV_ABS, ABS_MT_TRACKING_ID, self.sayac)
                self.sayac = self.sayac % 60000 + 1
                self._yaz(EV_ABS, ABS_MT_POSITION_X, x)
                self._yaz(EV_ABS, ABS_MT_POSITION_Y, y)
                if len(self.slot) == 1:
                    self._yaz(EV_KEY, BTN_TOUCH, 1)
                self._yaz(EV_ABS, ABS_X, x)
                self._yaz(EV_ABS, ABS_Y, y)
            elif a in self.slot:
                self._sec(self.slot[a])
                if t == "m":
                    for k, v in ((ABS_MT_POSITION_X, x), (ABS_MT_POSITION_Y, y), (ABS_X, x), (ABS_Y, y)):
                        self._yaz(EV_ABS, k, v)
                else:
                    self._yaz(EV_ABS, ABS_MT_TRACKING_ID, -1)
                    del self.slot[a]
                    if not self.slot:
                        self._yaz(EV_KEY, BTN_TOUCH, 0)
            else:
                return
            self._yaz(EV_SYN, 0, 0)

    def birak(self, istemci):
        for (c, i) in list(self.slot):
            if c == istemci:
                self.olay(c, "u", i, 0, 0)


def duyur():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    while True:
        try:
            b = sinif_bilgisi()
            b.update({"okulix": 1, "port": PORT})
            s.sendto(json.dumps(b, ensure_ascii=False).encode(), ("255.255.255.255", DUYURU))
        except OSError:
            pass
        time.sleep(5)


def dinle():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    if hasattr(socket, "SO_REUSEPORT"):
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
    try:
        s.bind(("", DUYURU))
    except OSError as e:
        print("duyuru dinlenemiyor:", e, file=sys.stderr)
        return
    while True:
        try:
            veri, (ip, _) = s.recvfrom(2048)
            d = json.loads(veri)
            if d.get("okulix") == 1:
                t = TAHTALAR.setdefault(ip, {"ip": ip, "ekran_son": 0})
                t.update({"port": int(d.get("port", PORT)), "okul": str(d.get("okul", ""))[:80],
                          "sinif": str(d.get("sinif", ""))[:40], "kullanici": str(d.get("kullanici", ""))[:60],
                          "son": time.time()})
                if d.get("yonetim"):
                    t.update(yonetim=int(d["yonetim"]), mod=str(d.get("mod", ""))[:10])
                else:
                    t.update(ekran_son=time.time(), id=str(d.get("id", ""))[:40])
                t.setdefault("id", str(d.get("id", ""))[:40])
                t["ekran"] = time.time() - t["ekran_son"] < 20
        except (OSError, ValueError, TypeError):
            pass


class Sunucu(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def isleyici(ekran, dokun_al):
    class H(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def _gonder(self, kod, tip, veri):
            self.send_response(kod)
            self.send_header("Content-Type", tip)
            self.send_header("Content-Length", str(len(veri)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(veri)

        def _json(self, kod, d):
            self._gonder(kod, "application/json; charset=utf-8", json.dumps(d, ensure_ascii=False).encode())

        def do_OPTIONS(self):
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_GET(self):
            u = urllib.parse.urlsplit(self.path)
            q = urllib.parse.parse_qs(u.query)
            if u.path in ("/", "/panel"):
                with open(SAYFA, "rb") as f:
                    return self._gonder(200, "text/html; charset=utf-8", f.read())
            if not anahtar_gecerli(q.get("k", [""])[0]):
                return self._json(401, {"hata": "giriş"})
            if u.path == "/panel/bilgi":
                b = sinif_bilgisi()
                b.update({"ip": lan_ip(), "genislik": ekran.boyut[0], "yukseklik": ekran.boyut[1],
                          "kontrol": KONTROL["n"] > 0})
                return self._json(200, b)
            if u.path == "/panel/tahtalar":
                simdi = time.time()
                return self._json(200, [dict(t, ekran=simdi - t.get("ekran_son", 0) < 20)
                                        for t in list(TAHTALAR.values()) if simdi - t["son"] < 20])
            if u.path == "/panel/ekran":
                try:
                    w = int(q.get("w", ["480"])[0])
                except ValueError:
                    w = 480
                try:
                    return self._gonder(200, "image/jpeg", ekran.jpeg(w))
                except Exception as e:  # noqa: BLE001  (KWin refused, session ending...)
                    return self._json(503, {"hata": str(e)[:200]})
            if u.path == "/panel/kontrol" and self.headers.get("Upgrade", "").lower() == "websocket":
                return self._ws(dokun_al())
            self._json(404, {"hata": "yok"})

        def do_POST(self):
            if urllib.parse.urlsplit(self.path).path != "/panel/giris":
                return self._json(404, {"hata": "yok"})
            n = min(int(self.headers.get("Content-Length", "0") or 0), 1000)
            try:
                girilen = str(json.loads(self.rfile.read(n) or b"{}").get("sifre", ""))
            except ValueError:
                girilen = ""
            time.sleep(0.6)
            ok = sifre_dogru(girilen)
            if ok is None:
                return self._json(403, {"hata": _t("Bu tahtada panel şifresi yok (Kilit Ayarları › Okul dosyası · Panel).")})
            if not ok:
                return self._json(403, {"hata": _t("Panel şifresi yanlış.")})
            k = secrets.token_urlsafe(24)
            ANAHTARLAR[k] = time.time() + ANAHTAR_OMRU
            self._json(200, {"anahtar": k})

        def _ws(self, dokun):
            kabul = base64.b64encode(hashlib.sha1((self.headers.get("Sec-WebSocket-Key", "") +
                                                   "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
            self.send_response(101)
            self.send_header("Upgrade", "websocket")
            self.send_header("Connection", "Upgrade")
            self.send_header("Sec-WebSocket-Accept", kabul)
            self.end_headers()
            self.wfile.flush()
            istemci, r = object(), self.rfile
            with KONTROL_KILIT:
                KONTROL["n"] += 1
            try:
                while True:
                    b = r.read(2)
                    if len(b) < 2:
                        break
                    op, n = b[0] & 0x0F, b[1] & 0x7F
                    if n == 126:
                        n = struct.unpack(">H", r.read(2))[0]
                    elif n == 127:
                        n = struct.unpack(">Q", r.read(8))[0]
                    if n > 65536:
                        break
                    maske = r.read(4) if b[1] & 0x80 else b"\0\0\0\0"
                    veri = bytes(c ^ maske[k % 4] for k, c in enumerate(r.read(n)))
                    if op == 8:
                        break
                    if op != 1 or not dokun:
                        continue
                    try:
                        for o in json.loads(veri):
                            dokun.olay(istemci, o["t"], int(o["i"]), float(o["x"]), float(o["y"]))
                    except (ValueError, KeyError, TypeError):
                        pass
            except OSError:
                pass
            finally:
                if dokun:
                    dokun.birak(istemci)
                with KONTROL_KILIT:
                    KONTROL["n"] -= 1
            self.close_connection = True
    return H


def goz_penceresi():
    from PyQt6.QtCore import QPointF, QRectF, Qt
    from PyQt6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen
    from PyQt6.QtWidgets import QWidget

    class Goz(QWidget):

        def __init__(self):
            super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                             | Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus
                             | Qt.WindowType.WindowTransparentForInput)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
            self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
            self.setWindowTitle(_t("OKULIX Göz"))
            self.setFixedSize(GOZ_W, GOZ_H)

        def paintEvent(self, _):
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, 150))
            p.drawRoundedRect(QRectF(0, 0, GOZ_W, GOZ_H), GOZ_H / 2, GOZ_H / 2)
            f = p.font()
            f.setPixelSize(13)
            f.setBold(True)
            p.setFont(f)
            p.setPen(QColor("white"))
            p.drawText(QRectF(34, 0, GOZ_W - 42, GOZ_H), int(Qt.AlignmentFlag.AlignVCenter), _t("Okul paneli kontrol ediyor"))
            p.translate(2, 3)
            yol = QPainterPath()
            yol.moveTo(6, 12)
            yol.quadTo(17, 2, 28, 12)
            yol.quadTo(17, 22, 6, 12)
            p.setPen(QPen(QColor("white"), 1.8))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(yol)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(QColor("white")))
            p.drawEllipse(QPointF(17, 12), 3.4, 3.4)

    return Goz()


GOZ_W, GOZ_H = 230, 30
GOZ_KURALI = {"Description": "OKULIX okul paneli: kontrol edilirken üstte ortadaki göz", "wmclass": "okulix-goz",
              "wmclassmatch": "1", "position": "8,8", "positionrule": "2", "above": "true", "aboverule": "2",
              "skiptaskbar": "true", "skiptaskbarrule": "2", "skippager": "true", "skippagerrule": "2",
              "skipswitcher": "true", "skipswitcherrule": "2", "noborder": "true", "noborderrule": "2",
              "acceptfocus": "false", "acceptfocusrule": "2",
              "type": "16", "typerule": "2"}


def goz_kurali(ekran_w):
    import subprocess
    kural = dict(GOZ_KURALI, position=f"{max(0, (ekran_w - GOZ_W) // 2)},6")
    yol = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "kwinrulesrc")
    try:
        with open(yol, encoding="utf-8") as f:
            metin = f.read()
        bolum = metin.split("[okulix-goz]", 1)[1].split("\n[", 1)[0] if "[okulix-goz]" in metin else ""
        if all(f"\n{k}={v}\n" in bolum + "\n" for k, v in kural.items() if k != "Description"):
            return
    except OSError:
        pass
    try:
        w = ["kwriteconfig6", "--file", "kwinrulesrc"]
        kurallar = subprocess.run(["kreadconfig6", "--file", "kwinrulesrc", "--group", "General", "--key", "rules"],
                                  capture_output=True, text=True, timeout=10).stdout.strip()
        liste = [r for r in kurallar.split(",") if r and r != "okulix-goz"] + ["okulix-goz"]
        for k, v in kural.items():
            subprocess.run(w + ["--group", "okulix-goz", "--key", k, v], timeout=10)
        subprocess.run(w + ["--group", "General", "--key", "rules", ",".join(liste)], timeout=10)
        subprocess.run(w + ["--group", "General", "--key", "count", str(len(liste))], timeout=10)
        subprocess.run(["qdbus6", "org.kde.KWin", "/KWin", "reconfigure"], capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError) as e:
        print("göz kuralı yazılamadı:", e, file=sys.stderr)


def main():
    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QApplication
    app = QApplication(sys.argv)
    app.setDesktopFileName("okulix-goz")
    app.setQuitOnLastWindowClosed(False)
    ekran = Ekran()
    dokun = {"d": None}
    kilit = threading.Lock()

    def dokun_al():
        with kilit:
            if dokun["d"] is None:
                try:
                    dokun["d"] = Dokunmatik()
                except OSError as e:
                    print("dokunmatik açılamadı (/dev/uinput):", e, file=sys.stderr)
            return dokun["d"]

    try:
        srv = Sunucu(("0.0.0.0", PORT), isleyici(ekran, dokun_al))
    except OSError as e:
        print("okul paneli ajanı başlatılamadı:", e, file=sys.stderr)
        return 0
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    threading.Thread(target=duyur, daemon=True).start()
    threading.Thread(target=dinle, daemon=True).start()
    geo = app.primaryScreen().geometry()
    ekran.boyut = (geo.width(), geo.height())
    goz_kurali(geo.width())
    goz = goz_penceresi()

    isaret = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp", "okulix-panel-kontrol")
    try:
        os.unlink(isaret)
    except OSError:
        pass

    import subprocess
    QML, GOZ_QML = "/usr/lib/qt6/bin/qml", "/usr/share/okulix/panel-goz.qml"
    katman = os.path.exists(QML) and os.path.exists(GOZ_QML) and any(
        os.path.exists(d + "/org/kde/layershell/qmldir") for d in ("/usr/lib/x86_64-linux-gnu/qt6/qml", "/usr/lib/qt6/qml"))
    ust = {"p": None, "olum": 0}

    def katman_ac():
        if ust["p"] is not None and ust["p"].poll() is not None:
            ust["p"], ust["olum"] = None, ust["olum"] + 1
        if ust["p"] is None:
            try:
                ust["p"] = subprocess.Popen([QML, GOZ_QML], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError:
                ust["p"] = None

    def katman_kapat():
        if ust["p"] is not None:
            ust["p"].terminate()
            try:
                ust["p"].wait(3)
            except subprocess.TimeoutExpired:
                ust["p"].kill()
            ust["p"] = None

    def bak():
        acik = KONTROL["n"] > 0
        if katman and ust["olum"] >= 3 and not ust.get("vazgec"):
            print("göz: katman açılamadı, pencereye geçiliyor", file=sys.stderr)
            katman_kapat()
            ust["vazgec"] = True
        if katman and not ust.get("vazgec"):
            if acik:
                katman_ac()
                if ust["p"] is not None:
                    return
            else:
                katman_kapat()
                return
        if acik and not goz.isVisible():
            goz.show()
            open(isaret, "w").close()
        elif not acik and goz.isVisible():
            goz.hide()
            try:
                os.unlink(isaret)
            except OSError:
                pass
    app.aboutToQuit.connect(katman_kapat)
    t = QTimer()
    t.timeout.connect(bak)
    t.start(300)
    print(f"OKULIX okul paneli ajanı: http://{lan_ip()}:{PORT}/panel", flush=True)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
