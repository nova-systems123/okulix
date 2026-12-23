#!/usr/bin/python3
# OKULIX: carries out phone remote-control commands inside the teacher's own session.
# Copyright (C) 2026 Rüzgar Cengiz
# SPDX-License-Identifier: GPL-3.0-or-later

import sys as _sys_; "/usr/lib/okulix" in _sys_.path or _sys_.path.insert(1, "/usr/lib/okulix")
from dil import _t  # OKULIX: Turkish / English  # noqa: E402
import glob
import json
import os
import shutil
import subprocess
import sys
import okulixtema

from PyQt6.QtCore import QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QPainter
from PyQt6.QtWidgets import QApplication, QLabel, QPushButton, QVBoxLayout, QWidget

CMD = f"/run/user/{os.getuid()}/okulix-uzaktan-"
KINDS = ("karart", "sayac", "mesaj", "ac")
GREEN = "#0f7a55"
APPS = {"tahta": ["okulix-tahta"], "ekrana-ciz": ["okulix-ekrana-ciz"], "vikipedi": ["okulix-vikipedi"]}


def ding():
    for f in ("/usr/share/sounds/ocean/stereo/complete.oga", "/usr/share/sounds/freedesktop/stereo/complete.oga",
              *glob.glob("/usr/share/sounds/*/stereo/complete.oga")):
        if os.path.exists(f) and shutil.which("paplay"):
            subprocess.Popen(["paplay", f], start_new_session=True)
            return
    QApplication.beep()


class Dark(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(_t("OKULIX · Gözler tahtada"))
        self.setStyleSheet("background: #0b0f0d;")
        lay = QVBoxLayout(self)
        self.lbl = QLabel("")
        self.lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl.setWordWrap(True)
        self.lbl.setStyleSheet("color: #e8f1ec; font-size: 64px; font-weight: 800;")
        hint = QLabel(_t("Öğretmen telefonundan açacak · tahtada iki kez dokunarak da açılır"))
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setStyleSheet("color: #46574f; font-size: 18px;")
        lay.addStretch(1)
        lay.addWidget(self.lbl)
        lay.addStretch(1)
        lay.addWidget(hint)

    def show_msg(self, text):
        self.lbl.setText(text or _t("👀  Gözler tahtada"))
        self.showFullScreen()
        self.raise_()

    def mouseDoubleClickEvent(self, e):
        self.hide()


class Countdown(QWidget):

    def __init__(self):
        super().__init__()
        self.setWindowTitle(_t("OKULIX · Sayaç"))
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowTransparentForInput
                            | Qt.WindowType.WindowDoesNotAcceptFocus | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.left = 0
        self.done_for = 0
        self.t = QTimer(self, interval=1000, timeout=self.tick)

    def start(self, secs):
        self.left, self.done_for = secs, 0
        if secs <= 0:
            self.t.stop()
            self.hide()
            return
        self.t.start()
        self.showFullScreen()
        self.update()

    def tick(self):
        if self.left > 0:
            self.left -= 1
            if self.left == 0:
                self.done_for = 12
                ding()
        elif self.done_for > 0:
            self.done_for -= 1
            if self.done_for == 0:
                self.t.stop()
                self.hide()
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        done = self.left == 0
        text = _t("Süre doldu!") if done else f"{self.left // 60:02d}:{self.left % 60:02d}"
        w, h = (520 if done else 340), 140
        r = QRectF(self.width() - w - 36, 36, w, h)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#c0392b" if done else ("#d9822b" if self.left <= 30 else GREEN)))
        p.drawRoundedRect(r, 28, 28)
        p.setPen(QColor("white"))
        p.setFont(QFont("Noto Sans", 54, QFont.Weight.ExtraBold))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, text)


class Message(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(_t("OKULIX · Mesaj"))
        self.setStyleSheet("background: #f4f7f5;")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(120, 80, 120, 80)
        self.lbl = QLabel("")
        self.lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl.setWordWrap(True)
        self.lbl.setStyleSheet("color: #10241c; font-size: 72px; font-weight: 800; background: transparent;")
        close = QPushButton(_t("Kapat"))
        close.setStyleSheet(f"background: {GREEN}; color: white; font-size: 24px; font-weight: 700;"
                            "padding: 16px 48px; border-radius: 18px;")
        close.clicked.connect(self.hide)
        lay.addStretch(1)
        lay.addWidget(self.lbl)
        lay.addStretch(1)
        lay.addWidget(close, 0, Qt.AlignmentFlag.AlignHCenter)

    def show_msg(self, text):
        if not text:
            return self.hide()
        self.lbl.setText(text)
        self.showFullScreen()
        self.raise_()


def main():
    app = QApplication(sys.argv); okulixtema.uygula(app)
    app.setDesktopFileName("okulix-uzaktan")
    app.setQuitOnLastWindowClosed(False)
    dark, count, msg = Dark(), Countdown(), Message()
    seen = {}
    for kind in KINDS:
        try:
            seen[kind] = os.stat(CMD + kind).st_mtime
        except OSError:
            seen[kind] = 0

    def poll():
        for kind in KINDS:
            try:
                mt = os.stat(CMD + kind).st_mtime
                if mt == seen[kind]:
                    continue
                seen[kind] = mt
                with open(CMD + kind, encoding="utf-8") as f:
                    d = json.loads(f.read())
            except (OSError, ValueError):
                continue
            if d.get("k") == kind:
                run(kind, str(d.get("a", "")))

    def run(k, a):
        if k == "karart":
            on, _, text = a.partition(" ")
            dark.show_msg(text.strip()) if on == "1" else dark.hide()
        elif k == "sayac":
            count.start(max(0, min(int(a) if a.isdigit() else 0, 3 * 3600)))
        elif k == "mesaj":
            msg.show_msg(a.strip())
        elif k == "ac" and a in APPS:
            subprocess.Popen(APPS[a], start_new_session=True)
        if k in ("karart", "mesaj") and count.isVisible():
            count.hide()
            QTimer.singleShot(150, lambda: count.t.isActive() and count.showFullScreen())

    QTimer(app, interval=400, timeout=poll).start()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
