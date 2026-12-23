#!/usr/bin/python3
# OKULIX Başlat — the OKULIX full-screen app launcher (replaces KDE's menu).
# Copyright (C) 2026 Rüzgar Cengiz
# SPDX-License-Identifier: GPL-3.0-or-later

import sys as _sys_; "/usr/lib/okulix" in _sys_.path or _sys_.path.insert(1, "/usr/lib/okulix")
from dil import _t  # OKULIX: Turkish / English  # noqa: E402
import dil  # noqa: E402
import configparser
import difflib
import datetime as dt
import glob
import math
import os
import shlex
import subprocess
import sys
import okulixtema
import time
import xml.etree.ElementTree as ET

from PyQt6.QtCore import QRectF, QSize, Qt, QTimer, QUrl, pyqtClassInfo, pyqtSlot
from PyQt6.QtDBus import QDBusAbstractAdaptor, QDBusConnection, QDBusInterface
from PyQt6.QtGui import QColor, QFont, QIcon, QPainter, QTransform
from PyQt6.QtWidgets import QApplication, QLabel, QLineEdit, QPushButton, QToolButton, QWidget

sys.path.insert(0, "/usr/lib/okulix")
try:
    import okulsaat
except Exception:
    okulsaat = None

SERVICE, PATH = "tr.okulix.Baslat", "/Baslat"
HOME = os.path.expanduser("~")
LESSONS = os.path.join(HOME, "Tahta Dersleri")

FIRST = ["okulix-tahta", "okulix-ders-modu", "okulix-sinif-araclari",
         "okulix-telefondan-gonder", "okulix-vikipedi", "okulix-okul-saatleri"]
GROUPS = [(_t("Ofis"), {"Office"}), (_t("Medya"), {"AudioVideo", "Audio", "Video", "Graphics", "Photography"}),
          (_t("İnternet"), {"Network", "WebBrowser"}), (_t("Araçlar"), set())]
LAST = ["okulix-sorun-giderme", "okulix-geri-bildirim", "okulix-tur", "systemsettings", "org.kde.konsole"]
WEB = [("🌐 e-Okul", "https://e-okul.meb.gov.tr"), ("🌐 EBA", "https://www.eba.gov.tr")]
NEW = {"okulix-tahta": _t("+ Yeni tahta"), "libreoffice-writer": _t("+ Yeni belge"),
       "libreoffice-calc": _t("+ Yeni tablo"), "libreoffice-impress": _t("+ Yeni sunum")}


def fold(s):
    s = s.replace("İ", "i").replace("I", "ı").lower()
    return s.translate(str.maketrans("ığüşöçâîû", "igusocaiu"))


class App:
    def __init__(self, did, path, d):
        self.id, self.path = did, path
        loc = "" if dil.DIL == "en" else "[tr]"
        self.name = d.get(f"Name{loc}") or d.get("Name", did)
        self.generic = d.get(f"GenericName{loc}") or d.get("GenericName", "")
        self.keywords = (d.get("Keywords[tr]", "") + ";" + d.get("Keywords", "")).replace(";", " ")
        self.icon_name = d.get("Icon", "")
        self.exec = d.get("Exec", "")
        self.cats = set(filter(None, d.get("Categories", "").split(";")))
        self.mimes = set(filter(None, d.get("MimeType", "").split(";")))
        self.search = fold(" ".join([self.name, self.generic, self.keywords, did]))
        self._pm = None

    def pixmap(self, size):
        if self._pm is None or self._pm.width() < size:
            ic = QIcon(self.icon_name) if self.icon_name.startswith("/") else QIcon.fromTheme(self.icon_name)
            if ic.isNull():
                ic = QIcon.fromTheme("application-x-executable")
            self._pm = ic.pixmap(QSize(size, size))
        return self._pm

    def command(self, target=None):
        parts = []
        for a in shlex.split(self.exec):
            if a in ("%f", "%F", "%u", "%U"):
                if target:
                    parts.append(target)
                continue
            if len(a) == 2 and a.startswith("%"):
                continue
            parts.append(a.replace("%%", "%"))
        if target and not any(target == p for p in parts):
            parts.append(target)
        return parts

    def launch(self, target=None):
        cmd = self.command(target)
        if cmd:
            try:
                subprocess.Popen(cmd, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError:
                pass


def read_desktop(path):
    cp = configparser.RawConfigParser(strict=False, interpolation=None)
    cp.optionxform = str
    try:
        cp.read(path, encoding="utf-8")
        return dict(cp["Desktop Entry"])
    except (configparser.Error, KeyError, UnicodeDecodeError, OSError):
        return None


def load_apps():
    dirs = [os.path.join(HOME, ".local/share/applications"), "/usr/local/share/applications", "/usr/share/applications"]
    seen, apps = set(), []
    for d in dirs:
        for path in sorted(glob.glob(os.path.join(d, "**", "*.desktop"), recursive=True)):
            did = os.path.relpath(path, d)[:-8].replace(os.sep, "-")
            if did in seen:
                continue
            seen.add(did)
            e = read_desktop(path)
            if not e or e.get("Type") != "Application" or e.get("NoDisplay", "").lower() == "true" \
                    or e.get("Hidden", "").lower() == "true" or e.get("Terminal", "").lower() == "true":
                continue
            only = e.get("OnlyShowIn", "")
            if only and "KDE" not in only.split(";"):
                continue
            if "KDE" in e.get("NotShowIn", "").split(";"):
                continue
            if did == "okulix-baslat":
                continue
            apps.append(App(did, path, e))
    first = [a for k in FIRST for a in apps if a.id == k]
    last = [a for k in LAST for a in apps if a.id == k]
    rest = [a for a in apps if a not in first and a not in last]
    out = [(a, "OKULIX") for a in first]
    taken = set()
    for gname, cats in GROUPS:
        grp = [a for a in rest if a not in taken and (not cats or a.cats & cats)]
        taken.update(grp)
        out += [(a, gname) for a in sorted(grp, key=lambda a: fold(a.name))]
    out += [(a, _t("Araçlar")) for a in last]
    return out


def recent_files():
    p = os.path.join(HOME, ".local/share/recently-used.xbel")
    out = []
    try:
        root = ET.parse(p).getroot()
    except (OSError, ET.ParseError):
        return out
    ns = {"mime": "http://www.freedesktop.org/standards/shared-mime-info"}
    for b in root.findall("bookmark"):
        href = b.get("href", "")
        if not href.startswith("file://"):
            continue
        path = QUrl(href).toLocalFile()
        if not os.path.exists(path):
            continue
        m = b.find(".//mime:mime-type", ns)
        out.append((b.get("modified") or b.get("visited") or "", path, m.get("type") if m is not None else ""))
    out.sort(reverse=True)
    return [(p, m) for _, p, m in out]


@pyqtClassInfo("D-Bus Interface", SERVICE)
class Adaptor(QDBusAbstractAdaptor):
    def __init__(self, parent):
        super().__init__(parent)
        self.win = parent

    @pyqtSlot()
    def toggle(self):
        self.win.toggle()

    @pyqtSlot()
    def show(self):
        self.win.open()


SYS_SVG = {
    "system-lock-screen": '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 018 0v4"/>',
    "system-shutdown": '<path d="M12 3v9"/><path d="M6.3 6.3a8 8 0 1011.4 0"/>',
}


def white_icon(body, size):
    if not body:
        return None
    try:
        from PyQt6.QtCore import QByteArray
        from PyQt6.QtGui import QPixmap
        from PyQt6.QtSvg import QSvgRenderer
    except ImportError:
        return None
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2" '
           f'stroke-linecap="round" stroke-linejoin="round">{body}</svg>')
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    QSvgRenderer(QByteArray(svg.encode())).render(p)
    p.end()
    pm.setDevicePixelRatio(2)
    return QIcon(pm)


STEP, RADIUS, ICON = math.radians(30), 540, 200


class Baslat(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(_t("OKULIX Başlat"))
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.items, self.shown = [], []
        self.pos_f, self.cur = 0.0, 0
        self.anim_from = self.anim_to = 0.0
        self.anim_t0, self.anim_dur = 0.0, 0.0
        self.anim = QTimer(self, interval=14, timeout=self.step)
        self.drag = None
        self.wheel_acc = 0

        self.search = QLineEdit(self)
        self.search.setPlaceholderText(_t("🔍  Ara… (yazmaya başlayın)"))
        self.search.setObjectName("search")
        self.search.textChanged.connect(self.filter)
        self.search.returnPressed.connect(self.launch_current)

        self.lockb = self.sysbtn("system-lock-screen", _t("Kilitle"), self.lock)
        self.offb = self.sysbtn("system-shutdown", _t("Kapat", "Shut down"), self.shutdown)
        self.chips = []
        self.clock = QTimer(self, interval=20000, timeout=self.update)
        self.panel_hap = QLabel(_t("👁  Okul paneli kontrol ediyor"), self)
        self.panel_hap.setStyleSheet("background: rgba(0,0,0,0.6); color: white; border-radius: 15px; padding: 0 16px;"
                                     " font-size: 13px; font-weight: 700;")
        self.panel_hap.setFixedHeight(30)
        self.panel_hap.adjustSize()
        self.panel_hap.hide()
        self.panel_bak = QTimer(self, interval=400, timeout=self.panel_durumu)

        self.setStyleSheet("""
            QLineEdit#search { background: rgba(255,255,255,0.95); color: #222; border: 0; border-radius: 26px;
                               padding: 0 22px; font-size: 19px; }
            QToolButton#sys { background: rgba(255,255,255,0.13); border: 0; border-radius: 14px; }
            QToolButton#sys:pressed { background: rgba(255,255,255,0.3); }
            QPushButton#chip { font-family: "Noto Sans", "Noto Color Emoji"; color: white; background: transparent; border: 2px solid rgba(255,255,255,0.35);
                               border-radius: 14px; padding: 0 18px; font-size: 17px; font-weight: 700; min-height: 46px; }
            QPushButton#chip[new="true"] { background: #0f7a55; border-color: #0f7a55; }
            QPushButton#chip:pressed { background: rgba(255,255,255,0.25); }
        """)

    def sysbtn(self, icon, tip, fn):
        b = QToolButton(self)
        b.setObjectName("sys")
        b.setIcon(white_icon(SYS_SVG.get(icon), 30) or QIcon.fromTheme(icon))
        b.setIconSize(QSize(30, 30))
        b.setFixedSize(58, 58)
        b.setToolTip(tip)
        b.clicked.connect(fn)
        return b

    def toggle(self):
        if self.isVisible():
            self.hide()
        else:
            self.open()

    def open(self):
        self.items = load_apps()
        self.recent = recent_files()
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self.shown = list(range(len(self.items)))
        self.pos_f = 0.0
        self.cur = -1
        self.set_current()
        self.showFullScreen()
        self.raise_()
        self.activateWindow()
        self.search.setFocus()
        self.clock.start()
        self.panel_durumu()
        self.panel_bak.start()

    def panel_durumu(self):
        acik = os.path.exists(os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp", "okulix-panel-kontrol"))
        if acik:
            self.panel_hap.move((self.width() - self.panel_hap.width()) // 2, 6)
            self.panel_hap.raise_()
        self.panel_hap.setVisible(acik)

    def hideEvent(self, e):
        self.clock.stop()
        self.panel_bak.stop()
        self.anim.stop()

    def resizeEvent(self, e):
        W, H = self.width(), self.height()
        self.search.setFixedSize(min(460, W - 80), 54)
        self.search.move((W - self.search.width()) // 2, H - 54 - 34)
        self.offb.move(W - 58 - 30, 28)
        self.lockb.move(W - 2 * 58 - 42, 28)
        self.place_chips()

    def geometry_(self):
        W, H = self.width(), self.height()
        cy = int(H * 0.47)
        return W, H, W / 2, cy

    def app_at(self, k):
        return self.items[self.shown[k]][0]

    def filter(self, text):
        q = fold(text.strip())
        if q:
            words = q.split()
            self.shown = [i for i, (a, _) in enumerate(self.items) if all(w in a.search for w in words)]
            def sira(i):
                ad = fold(self.items[i][0].name)
                return 0 if ad.startswith(q) else 1 if all(w in ad for w in words) else 2
            self.shown.sort(key=sira)
            if not self.shown:
                def close(w, a):
                    toks = a.search.split()
                    return any(difflib.SequenceMatcher(None, w, t[:len(w) + 1]).ratio() >= 0.75 for t in toks)
                self.shown = [i for i, (a, _) in enumerate(self.items) if all(close(w, a) for w in words)]
        else:
            self.shown = list(range(len(self.items)))
        self.anim.stop()
        self.pos_f = 0.0
        self.cur = -2
        self.set_current()
        self.update()

    def set_current(self):
        n = len(self.shown)
        c = max(0, min(n - 1, round(self.pos_f))) if n else -1
        if c == self.cur:
            return
        self.cur = c
        for b in self.chips:
            b.deleteLater()
        self.chips = []
        if c < 0:
            return
        for label, fn, new in self.actions(self.app_at(c))[:2]:
            b = QPushButton(label, self)
            b.setObjectName("chip")
            b.setProperty("new", new)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, fn=fn: (self.hide(), fn()))
            b.show()
            self.chips.append(b)
        self.place_chips()

    def place_chips(self):
        if not self.chips:
            return
        W, H, cx, cy = self.geometry_()
        for b in self.chips:
            b.adjustSize()
        total = sum(b.width() for b in self.chips) + 12 * (len(self.chips) - 1)
        x = (W - total) / 2
        y = cy + ICON / 2 + 74
        for b in self.chips:
            b.move(int(x), int(y))
            x += b.width() + 12

    def actions(self, app):
        acts = []
        if app.id in NEW:
            acts.append((NEW[app.id], app.launch, True))
        if app.id == "okulix-tahta":
            files = sorted(glob.glob(os.path.join(LESSONS, "*.tahta")), key=os.path.getmtime, reverse=True)
            if files:
                f = files[0]
                acts.append(("🖊️ " + os.path.basename(f)[:-6], lambda f=f: app.launch(f), False))
        elif app.id == "chromium" or "WebBrowser" in app.cats:
            for label, url in WEB:
                acts.append((label, lambda u=url: app.launch(u), False))
        elif app.mimes:
            for path, mime in self.recent:
                if mime in app.mimes:
                    name = os.path.basename(path)
                    acts.append(("📄 " + (name if len(name) <= 28 else name[:26] + "…"),
                                 lambda p=path: app.launch(p), False))
                    break
        return acts

    def launch_current(self):
        if not self.isVisible():
            return
        if 0 <= self.cur < len(self.shown):
            a = self.app_at(self.cur)
            self.hide()
            a.launch()

    def go(self, k):
        n = len(self.shown)
        if not n:
            return
        k = max(0, min(n - 1, k))
        self.anim_from, self.anim_to = self.pos_f, float(k)
        self.anim_t0 = time.monotonic()
        self.anim_dur = 0.42 + min(0.6, abs(k - self.pos_f) * 0.09)
        self.anim.start()

    def step(self):
        k = min(1.0, (time.monotonic() - self.anim_t0) / self.anim_dur)
        e = 1 - (1 - k) ** 3
        self.pos_f = self.anim_from + (self.anim_to - self.anim_from) * e
        if k >= 1:
            self.anim.stop()
        self.set_current()
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor(6, 20, 16, 246))
        W, H, cx, cy = self.geometry_()
        now = dt.datetime.now()

        p.setPen(QColor("white"))
        f = QFont("Noto Sans")
        f.setFamilies(["Noto Sans", "Noto Color Emoji"])
        f.setPixelSize(54)
        f.setWeight(QFont.Weight.ExtraBold)
        p.setFont(f)
        p.drawText(QRectF(34, 22, 400, 66), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, now.strftime("%H:%M"))
        f.setPixelSize(17)
        f.setWeight(QFont.Weight.DemiBold)
        p.setFont(f)
        p.setPen(QColor(255, 255, 255, 205))
        p.drawText(QRectF(36, 88, 600, 26), Qt.AlignmentFlag.AlignLeft, self.lesson_line(now))

        f.setPixelSize(30)
        f.setWeight(QFont.Weight.ExtraBold)
        p.setFont(f)
        p.setPen(QColor("white"))
        p.drawText(QRectF(0, cy - ICON / 2 - 92, W, 44), Qt.AlignmentFlag.AlignCenter, self.greeting(now))

        n = len(self.shown)
        if not n:
            f.setPixelSize(22)
            f.setWeight(QFont.Weight.DemiBold)
            p.setFont(f)
            p.setPen(QColor(255, 255, 255, 200))
            p.drawText(QRectF(0, cy - 20, W, 40), Qt.AlignmentFlag.AlignCenter, _t("Bulunamadı. Başka bir kelime deneyin."))
            return

        order = sorted(range(n), key=lambda k: -abs(k - self.pos_f))
        self.hit = []
        for k in order:
            d = k - self.pos_f
            ad = abs(d)
            if ad > 2.9:
                continue
            ang = d * STEP
            x = cx + RADIUS * math.sin(ang)
            sc = 1 - 0.27 * min(ad, 2.6)
            op = max(0.0, min(1.0, (2.9 - ad) / 1.4))
            size = ICON * sc
            y = cy + (1 - sc) * 70
            app = self.app_at(k)
            pm = app.pixmap(int(ICON * self.devicePixelRatioF()))
            p.save()
            p.setOpacity(op)
            t = QTransform()
            t.translate(x, y)
            t.rotate(-math.degrees(ang) * 0.9, Qt.Axis.YAxis)
            p.setTransform(t)
            p.drawPixmap(QRectF(-size / 2, -size / 2, size, size), pm, QRectF(pm.rect()))
            p.restore()
            p.setOpacity(max(0.0, 1 - ad * 0.7))
            f.setPixelSize(26 if ad < 0.5 else 17)
            f.setWeight(QFont.Weight.ExtraBold if ad < 0.5 else QFont.Weight.DemiBold)
            p.setFont(f)
            p.setPen(QColor("white"))
            p.drawText(QRectF(x - 160, y + size / 2 + 8, 320, 60),
                       Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap, app.name)
            p.setOpacity(1)
            self.hit.append((QRectF(x - size / 2, y - size / 2, size, size + 50), k))

        for i, (ax, txt) in enumerate(((44, "‹"), (W - 44 - 60, "›"))):
            en = (self.cur > 0) if i == 0 else (self.cur < n - 1)
            p.setOpacity(1 if en else 0.3)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 36))
            p.drawEllipse(QRectF(ax, cy - 30, 60, 60))
            p.setPen(QColor("white"))
            f.setPixelSize(36)
            f.setWeight(QFont.Weight.Bold)
            p.setFont(f)
            p.drawText(QRectF(ax, cy - 34, 60, 60), Qt.AlignmentFlag.AlignCenter, txt)
        p.setOpacity(1)
        self.arrow_rects = (QRectF(44, cy - 30, 60, 60), QRectF(W - 104, cy - 30, 60, 60))

    def lesson_line(self, now):
        days = [_t("Pazartesi"), _t("Salı"), _t("Çarşamba"), _t("Perşembe"), _t("Cuma"), _t("Cumartesi"), _t("Pazar")]
        months = [_t("Ocak"), _t("Şubat"), _t("Mart"), _t("Nisan"), _t("Mayıs"), _t("Haziran"), _t("Temmuz"), _t("Ağustos"), _t("Eylül"), _t("Ekim"),
                  _t("Kasım"), _t("Aralık")]
        date = f"{now.day} {months[now.month - 1]} {days[now.weekday()]}"
        if okulsaat is None:
            return date
        try:
            kind, num, t = okulsaat.state(okulsaat.load(), now)
            if kind == "ders":
                return _t('{0}. ders · {1} dk kaldı').format((num), (okulsaat.minutes_until(t, now)))
            if kind == "teneffus":
                return _t('Teneffüs · {0}. derse {1} dk').format((num), (okulsaat.minutes_until(t, now)))
            if kind == "once":
                return _t("{0} · 1. ders {1}'de").format((date), (t.strftime('%H:%M')))
        except Exception:
            pass
        return date

    GUNLER = {
        (1, 1): (_t("Mutlu yıllar"), "🎉"),
        (18, 3): (_t("Çanakkale şehitlerimizi saygıyla anıyoruz"), ""),
        (23, 4): (_t("23 Nisan kutlu olsun"), "🎈"),
        (19, 5): (_t("19 Mayıs kutlu olsun"), "🇹🇷"),
        (30, 8): (_t("Zafer Bayramı kutlu olsun"), "🇹🇷"),
        (29, 10): (_t("Cumhuriyet Bayramı kutlu olsun"), "🇹🇷"),
        (10, 11): (_t("Atatürk'ü saygı ve özlemle anıyoruz"), ""),
        (24, 11): (_t("Öğretmenler Gününüz kutlu olsun"), "🌷"),
    }

    def greeting(self, now):
        h = now.hour
        g = (_t("Günaydın") if 5 <= h < 11 else _t("İyi günler") if 11 <= h < 17 else _t("İyi akşamlar") if 17 <= h < 22
             else _t("İyi geceler"))
        icon = "👋"
        special = self.GUNLER.get((now.day, now.month))
        if special:
            g, icon = special
        elif now.weekday() == 4 and h >= 14:
            g = _t("İyi hafta sonları")
        elif now.weekday() == 0 and 5 <= h < 11:
            g, icon = _t("Haftaya güzel bir başlangıç"), "☀️"
        name = ""
        try:
            with open(f"/run/user/{os.getuid()}/okulix-ogretmen", encoding="utf-8") as fh:
                name = fh.read().strip()[:40]
        except OSError:
            pass
        if special and not icon:
            return g
        return f"{g}, {name} {icon}" if name else f"{g} {icon}"

    def mousePressEvent(self, e):
        self.anim.stop()
        self.drag = {"x": e.position().x(), "p": self.pos_f, "lx": e.position().x(), "lt": time.monotonic(),
                     "v": 0.0, "moved": False}

    def mouseMoveEvent(self, e):
        d = self.drag
        if not d:
            return
        x = e.position().x()
        if abs(x - d["x"]) > 8:
            d["moved"] = True
        if d["moved"]:
            n = len(self.shown)
            self.pos_f = max(-0.6, min(n - 0.4, d["p"] - (x - d["x"]) / 210))
            now = time.monotonic()
            dtm = max(0.001, now - d["lt"])
            d["v"] = -(x - d["lx"]) / 210 / dtm
            d["lx"], d["lt"] = x, now
            self.set_current()
            self.update()

    def mouseReleaseEvent(self, e):
        d, self.drag = self.drag, None
        if not d:
            return
        if d["moved"]:
            if time.monotonic() - d["lt"] > 0.12:
                d["v"] = 0
            self.go(round(self.pos_f + d["v"] * 0.35))
            return
        pos = e.position()
        a0, a1 = getattr(self, "arrow_rects", (QRectF(), QRectF()))
        if a0.contains(pos):
            self.go(self.cur - 1)
            return
        if a1.contains(pos):
            self.go(self.cur + 1)
            return
        for r, k in reversed(getattr(self, "hit", [])):
            if r.contains(pos):
                if k == self.cur:
                    self.launch_current()
                else:
                    self.go(k)
                return
        self.hide()

    def wheelEvent(self, e):
        self.wheel_acc += e.angleDelta().y() + e.angleDelta().x()
        if abs(self.wheel_acc) >= 120:
            self.go(self.cur + (-1 if self.wheel_acc > 0 else 1))
            self.wheel_acc = 0

    def keyPressEvent(self, e):
        k = e.key()
        if k == Qt.Key.Key_Escape:
            if self.search.text():
                self.search.clear()
            else:
                self.hide()
        elif k == Qt.Key.Key_Right:
            self.go(self.cur + 1)
        elif k == Qt.Key.Key_Left:
            self.go(self.cur - 1)
        elif k in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.launch_current()
        else:
            super().keyPressEvent(e)

    def lock(self):
        self.hide()
        subprocess.Popen(["loginctl", "lock-session"], start_new_session=True)

    def shutdown(self):
        self.hide()
        i = QDBusInterface("org.kde.LogoutPrompt", "/LogoutPrompt", "org.kde.LogoutPrompt", QDBusConnection.sessionBus())
        if i.isValid():
            i.call("promptShutDown")
        else:
            subprocess.Popen(["systemctl", "poweroff"], start_new_session=True)


def main():
    background = "--arkaplan" in sys.argv
    bus = QDBusConnection.sessionBus()
    if bus.isConnected() and bus.interface().isServiceRegistered(SERVICE).value():
        if not background:
            QDBusInterface(SERVICE, PATH, SERVICE, bus).call("toggle")
        return 0
    app = QApplication(sys.argv); okulixtema.uygula(app)
    app.setApplicationName(_t("OKULIX Başlat"))
    app.setDesktopFileName("okulix-baslat")
    app.setQuitOnLastWindowClosed(False)
    w = Baslat()
    Adaptor(w)
    if not (bus.registerService(SERVICE) and bus.registerObject(PATH, w)):
        if not background:
            QDBusInterface(SERVICE, PATH, SERVICE, bus).call("toggle")
        return 0
    if not background:
        QTimer.singleShot(0, w.open)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
