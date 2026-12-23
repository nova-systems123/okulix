# OKULIX 0.7 "Visuel" — shared light & soft look for every OKULIX app.
# Copyright (C) 2026 Rüzgar Cengiz
# SPDX-License-Identifier: GPL-3.0-or-later

import sys as _sys_; "/usr/lib/okulix" in _sys_.path or _sys_.path.insert(1, "/usr/lib/okulix")
from dil import _t  # OKULIX: Turkish / English  # noqa: E402
import json
import os
import re

from PyQt6.QtGui import QColor, QPalette
from PyQt6.QtWidgets import QApplication, QGraphicsDropShadowEffect, QWidget

GORUNUM_CONF = os.environ.get("OKULIX_GORUNUM_DENEME", "/etc/okulix/gorunum.conf")
RENKLER = {
    "yesil": (_t("Yeşil"), (15, 122, 85)),
    "mavi": (_t("Mavi"), (31, 103, 171)),
    "mor": (_t("Mor"), (106, 76, 166)),
    "turuncu": (_t("Turuncu"), (184, 90, 20)),
    "visne": (_t("Vişne"), (176, 48, 82)),
}


def gorunum():
    try:
        with open(GORUNUM_CONF, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    panel = d.get("panel") if d.get("panel") in ("koyu", "acik") else "koyu"
    renk = d.get("renk") if d.get("renk") in RENKLER else "yesil"
    kilit = d.get("kilit") if d.get("kilit") in ("klasik", "buzlu") else "klasik"
    return {"panel": panel, "renk": renk, "kilit": kilit}


def _mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def _hex(c):
    return "#%02x%02x%02x" % c


def palet(renk="yesil"):
    a, w, k = RENKLER.get(renk, RENKLER["yesil"])[1], (255, 255, 255), (0, 0, 0)
    if renk == "yesil":
        return dict(G="#0f7a55", GD="#0b5e42", GH="#128a60", SOFT="#e6f3ec", SOFT_H="#d9ede2", SOFT_P="#c9e5d6",
                    BG="#f5f8f6", TRACK="#e8efeb", LINE="#e1e9e4", INK="#17251e", MUTE="#66766e",
                    DEEP="#10241c", LIGHT="#6fd1a8")
    grey = (128, 134, 131)
    return dict(G=_hex(a), GD=_hex(_mix(a, k, 0.23)), GH=_hex(_mix(a, w, 0.08)),
                SOFT=_hex(_mix(a, w, 0.885)), SOFT_H=_hex(_mix(a, w, 0.835)), SOFT_P=_hex(_mix(a, w, 0.77)),
                BG=_hex(_mix(_mix(a, grey, 0.6), w, 0.95)), TRACK=_hex(_mix(_mix(a, grey, 0.7), w, 0.84)),
                LINE=_hex(_mix(_mix(a, grey, 0.7), w, 0.8)), INK=_hex(_mix(_mix(a, grey, 0.5), k, 0.8)),
                MUTE=_hex(_mix(_mix(a, grey, 0.8), k, 0.3)), DEEP=_hex(_mix(a, k, 0.75)),
                LIGHT=_hex(_mix(a, w, 0.45)))


AYAR = gorunum()
P = palet(AYAR["renk"])

BG = P["BG"]
CARD = "#ffffff"
TRACK = P["TRACK"]
LINE = P["LINE"]
SOFT = P["SOFT"]
SOFT_H = P["SOFT_H"]
SOFT_P = P["SOFT_P"]
G = P["G"]
GD = P["GD"]
INK = P["INK"]
MUTE = P["MUTE"]
RED, RED_SOFT = "#c0392b", "#fbe9e7"
IMG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tema")
ORANGE = "#d9822b"

_ESKI = {"#0f7a55": "G", "#0b5e42": "GD", "#128a60": "GH", "#1a8f66": "GH", "#e6f3ec": "SOFT", "#d9efe4": "SOFT",
         "#d9ede2": "SOFT_H", "#c9e5d6": "SOFT_P", "#f5f8f6": "BG", "#f4f7f5": "BG", "#e8efeb": "TRACK",
         "#e8f1ec": "TRACK", "#e1e9e4": "LINE", "#dfe6e2": "LINE", "#17251e": "INK", "#10201a": "INK",
         "#66766e": "MUTE", "#56675f": "MUTE", "#10241c": "DEEP", "#6fd1a8": "LIGHT", "#7fe0ae": "LIGHT"}
_RE = re.compile("|".join(_ESKI), re.I)


def renkle(qss):
    if AYAR["renk"] == "yesil" or not qss:
        return qss
    return _RE.sub(lambda m: P[_ESKI[m.group(0).lower()]], qss)


QSS = f"""
* {{ font-family: "Noto Sans"; }}
QWidget {{ color: {INK}; font-size: 20px; }}
QMainWindow, QDialog {{ background: {BG}; }}
QToolTip {{ background: {INK}; color: white; border: none; border-radius: 10px; padding: 6px 10px; }}

QPushButton {{ min-height: 60px; padding: 6px 22px; border: none; border-radius: 20px;
              background: {SOFT}; color: {GD}; font-weight: 700; }}
QPushButton:hover {{ background: {SOFT_H}; }}
QPushButton:pressed, QPushButton:checked {{ background: {SOFT_P}; }}
QPushButton:disabled {{ background: {TRACK}; color: #9aa8a1; }}
QPushButton#big, QPushButton#primary {{ background: {G}; color: white; }}
QPushButton#big:hover, QPushButton#primary:hover {{ background: #128a60; }}
QPushButton#big:pressed, QPushButton#primary:pressed {{ background: {GD}; }}
QPushButton#danger {{ background: {RED_SOFT}; color: {RED}; }}
QPushButton#danger:pressed {{ background: #f6d3cf; }}
QPushButton#flat {{ background: transparent; color: {GD}; }}

QTabWidget::pane {{ border: none; background: transparent; top: 8px; }}
QTabWidget::tab-bar {{ alignment: center; }}
QTabBar {{ background: {TRACK}; border-radius: 26px; qproperty-drawBase: 0; }}
QTabBar::tab {{ background: transparent; color: {MUTE}; min-height: 52px; padding: 4px 26px;
               margin: 5px 3px; border-radius: 22px; font-weight: 700; }}
QTabBar::tab:hover {{ color: {GD}; }}
QTabBar::tab:selected {{ background: {CARD}; color: {G}; }}

QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QTimeEdit, QComboBox {{
    background: {CARD}; border: 2px solid {LINE}; border-radius: 16px; padding: 8px 14px;
    selection-background-color: {G}; selection-color: white; }}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QSpinBox:focus, QTimeEdit:focus, QComboBox:focus {{
    border-color: {G}; }}
QLineEdit {{ min-height: 44px; }}
QComboBox::drop-down {{ border: none; width: 34px; }}
QComboBox QAbstractItemView {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 12px;
    selection-background-color: {SOFT}; selection-color: {GD}; padding: 6px; }}

QCheckBox, QRadioButton {{ spacing: 12px; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 26px; height: 26px; border: 2px solid #c3d2ca;
    background: {CARD}; }}
QCheckBox::indicator {{ border-radius: 9px; }}
QRadioButton::indicator {{ border-radius: 15px; }}
QCheckBox::indicator:checked, QRadioButton::indicator:checked {{ background: {G}; border-color: {G}; }}
QCheckBox::indicator:checked {{ image: url({IMG}/tik.svg); }}
QRadioButton::indicator:checked {{ image: url({IMG}/nokta.svg); }}

QAbstractSpinBox {{ padding-right: 40px; }}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{ subcontrol-origin: border; width: 34px; border: none;
    background: {SOFT}; }}
QAbstractSpinBox::up-button {{ subcontrol-position: top right; border-top-right-radius: 14px; margin: 2px 2px 0 0; }}
QAbstractSpinBox::down-button {{ subcontrol-position: bottom right; border-bottom-right-radius: 14px; margin: 0 2px 2px 0; }}
QAbstractSpinBox::up-button:pressed, QAbstractSpinBox::down-button:pressed {{ background: {SOFT_P}; }}
QAbstractSpinBox::up-arrow {{ image: url({IMG}/yukari.svg); width: 16px; height: 16px; }}
QAbstractSpinBox::down-arrow {{ image: url({IMG}/asagi.svg); width: 16px; height: 16px; }}
QComboBox::down-arrow {{ image: url({IMG}/asagi.svg); width: 18px; height: 18px; }}

QGroupBox {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 24px; margin-top: 40px; padding: 18px 16px 14px; }}
QGroupBox::title {{ subcontrol-origin: margin; subcontrol-position: top left; left: 8px; top: 4px; padding: 0 6px;
    color: {GD}; font-weight: 800; }}

QListWidget, QTreeWidget, QTableWidget, QListView {{ background: {CARD}; border: 2px solid {LINE};
    border-radius: 18px; padding: 6px; outline: none; }}
QListWidget::item, QListView::item {{ border-radius: 12px; padding: 10px; }}
QListWidget::item:selected, QListView::item:selected {{ background: {SOFT}; color: {GD}; }}
QHeaderView::section {{ background: {BG}; border: none; border-bottom: 2px solid {LINE}; padding: 8px; font-weight: 700; }}

QProgressBar {{ background: {TRACK}; border: none; border-radius: 9px; min-height: 18px; max-height: 18px;
    text-align: center; color: transparent; }}
QProgressBar::chunk {{ background: {G}; border-radius: 9px; }}
QSlider::groove:horizontal {{ height: 10px; background: {TRACK}; border-radius: 5px; }}
QSlider::sub-page:horizontal {{ background: {G}; border-radius: 5px; }}
QSlider::handle:horizontal {{ width: 30px; height: 30px; margin: -10px 0; border-radius: 15px; background: {CARD};
    border: 3px solid {G}; }}

QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 4px; }}
QScrollBar::handle:vertical {{ background: #c9d6cf; border-radius: 4px; min-height: 40px; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 4px; }}
QScrollBar::handle:horizontal {{ background: #c9d6cf; border-radius: 4px; min-width: 40px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}

QFrame#card {{ background: {CARD}; border-radius: 24px; border: 1px solid {LINE}; }}
QLabel#title {{ font-size: 34px; font-weight: 800; color: {GD}; }}
QLabel#muted, QLabel#mute {{ color: {MUTE}; }}
QMenu {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 14px; padding: 6px; }}
QMenu::item {{ padding: 10px 22px; border-radius: 10px; }}
QMenu::item:selected {{ background: {SOFT}; color: {GD}; }}
QMessageBox {{ background: {BG}; }}
"""


def uygula(app, extra=""):
    pal = app.palette()
    for role, col in ((QPalette.ColorRole.Window, BG), (QPalette.ColorRole.Base, CARD),
                      (QPalette.ColorRole.AlternateBase, BG), (QPalette.ColorRole.Text, INK),
                      (QPalette.ColorRole.WindowText, INK), (QPalette.ColorRole.Button, SOFT),
                      (QPalette.ColorRole.ButtonText, GD), (QPalette.ColorRole.Highlight, G),
                      (QPalette.ColorRole.HighlightedText, "#ffffff"), (QPalette.ColorRole.PlaceholderText, "#93a39b")):
        pal.setColor(role, QColor(col))
    app.setPalette(pal)
    app.setStyleSheet(QSS + renkle(extra))
    if AYAR["renk"] != "yesil" and not getattr(QWidget, "_okulix_renk", False):
        orig = QWidget.setStyleSheet
        QWidget.setStyleSheet = lambda self, qss: orig(self, renkle(qss))
        QWidget._okulix_renk = True
    kapanis_bekcisi(app)
    parmakla_kaydir(app)


def parmakla_kaydir(app):
    from PyQt6.QtCore import QEvent, QObject
    from PyQt6.QtWidgets import QAbstractScrollArea, QScroller
    if getattr(app, "_okulix_kaydir", None):
        return

    class Kaydir(QObject):
        def eventFilter(self, o, e):
            if e.type() == QEvent.Type.Show and isinstance(o, QAbstractScrollArea) and not o.property("okulix_kaydir"):
                o.setProperty("okulix_kaydir", True)
                QScroller.grabGesture(o.viewport(), QScroller.ScrollerGestureType.TouchGesture)
            return False

    app._okulix_kaydir = Kaydir(app)
    app.installEventFilter(app._okulix_kaydir)


def oturum_kapaniyor():
    try:
        from PyQt6.QtDBus import QDBusConnection
        i = QDBusConnection.sessionBus().interface()
        return bool(i is not None and i.isServiceRegistered("org.kde.Shutdown").value())
    except Exception:
        return False


def kapanis_bekcisi(app):
    from PyQt6.QtCore import QEvent, QObject, QTimer
    if getattr(app, "_okulix_bekci", None):
        return

    def bitir():
        for w in QApplication.topLevelWidgets():
            if w.isVisible() and w.isModal():
                w.close()
        import threading
        t = threading.Timer(3, os._exit, (0,))
        t.daemon = True
        t.start()
        app.quit()

    class Bekci(QObject):
        def eventFilter(self, o, e):
            if (e.type() == QEvent.Type.Close and e.spontaneous() and isinstance(o, QWidget) and o.isWindow()
                    and o.isModal() and not app.property("okulix_mesgul") and oturum_kapaniyor()):
                QTimer.singleShot(0, bitir)
            return False

    app._okulix_bekci = Bekci(app)
    app.installEventFilter(app._okulix_bekci)


def golge(widget, blur=36, y=10, alpha=28):
    eff = QGraphicsDropShadowEffect(widget)
    eff.setBlurRadius(blur)
    eff.setOffset(0, y)
    eff.setColor(QColor(16, 36, 28, alpha))
    widget.setGraphicsEffect(eff)
    return eff
