#!/usr/bin/python3
# OKULIX Zil — shows the current lesson in the tray and notifies at each bell.
# Copyright (C) 2026 Rüzgar Cengiz
# SPDX-License-Identifier: GPL-3.0-or-later

import datetime as dt
import shutil
import subprocess
import sys
import okulixtema

sys.path.insert(0, "/usr/lib/okulix")
import okulsaat  # noqa: E402

from PyQt6.QtCore import QRect, Qt, QTimer  # noqa: E402
from PyQt6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPixmap  # noqa: E402
from PyQt6.QtWidgets import (QApplication, QLabel, QMenu, QPushButton, QSystemTrayIcon,  # noqa: E402
                             QVBoxLayout, QWidget)

GREEN = "#0f7a55"


def notify(title, body):
    if shutil.which("notify-send"):
        subprocess.Popen(["notify-send", "-a", "Zil", "-i", "okulix-okul-saatleri", title, body],
                         start_new_session=True)


def badge(text, color):
    pm = QPixmap(64, 64)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QColor(color))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(2, 2, 60, 60, 14, 14)
    p.setPen(QColor("white"))
    f = QFont()
    f.setBold(True)
    f.setPixelSize(36 if len(text) <= 2 else 26)
    p.setFont(f)
    p.drawText(QRect(0, 0, 64, 64), Qt.AlignmentFlag.AlignCenter, text)
    p.end()
    return QIcon(pm)


class Today(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Ders Programı")
        self.setWindowIcon(QIcon.fromTheme("okulix-okul-saatleri"))
        self.setStyleSheet(f"""QWidget {{ font-size: 20px; }} QLabel#now {{ font-size: 34px; font-weight: 800;
            color: #0b5e42; }} QPushButton {{ min-height: 52px; border-radius: 20px; border: none;
            background: #e6f3ec; color: #0b5e42; font-weight: 600; padding: 0 18px; }}""")
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 20, 24, 20)
        self.now = QLabel()
        self.now.setObjectName("now")
        v.addWidget(self.now)
        self.table = QLabel()
        self.table.setTextFormat(Qt.TextFormat.RichText)
        v.addWidget(self.table, 1)
        edit = QPushButton("Saatleri düzenle")
        edit.clicked.connect(lambda: subprocess.Popen(["okulix-okul-saatleri"], start_new_session=True))
        v.addWidget(edit)
        self.resize(460, 560)

    def refresh(self, cfg, st, title):
        self.now.setText(title)
        rows = []
        for i, (a, b) in enumerate(cfg["lessons"], 1):
            cur = st[0] == "ders" and st[1] == i
            style = f"background:{GREEN};color:white;font-weight:700" if cur else ""
            rows.append(f"<tr style='{style}'><td style='padding:6px 14px'>{i}. ders</td>"
                        f"<td style='padding:6px 14px'>{a:%H:%M} – {b:%H:%M}</td></tr>")
        self.table.setText("<table cellspacing='0'>" + "".join(rows) + "</table>")


class Bell:
    def __init__(self, app):
        self.app = app
        self.last = None
        self.tray = QSystemTrayIcon()
        self.window = Today()
        menu = QMenu()
        a1 = QAction("Ders programını göster", menu)
        a1.triggered.connect(self.show_window)
        a2 = QAction("Okul Saatleri…", menu)
        a2.triggered.connect(lambda: subprocess.Popen(["okulix-okul-saatleri"], start_new_session=True))
        menu.addAction(a1)
        menu.addAction(a2)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda r: self.show_window()
                                    if r == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.timer = QTimer(interval=15000, timeout=self.tick)
        self.timer.start()
        self.tick(first=True)

    def show_window(self):
        self.window.show()
        self.window.raise_()
        self.window.activateWindow()

    def ders_modu(self, on):
        if shutil.which("okulix-ders-modu"):
            subprocess.Popen(["okulix-ders-modu", "--ac" if on else "--kapat"], start_new_session=True)

    def tick(self, first=False):
        cfg = okulsaat.load()
        now = dt.datetime.now()
        st = okulsaat.state(cfg, now)
        kind, n, t = st
        if not cfg["zil_etkin"] or kind in ("tatil", "bitti"):
            self.tray.hide()
            title = "Bugün ders yok" if kind == "tatil" else "Dersler bitti"
        else:
            mins = okulsaat.minutes_until(t, now)
            if kind == "ders":
                title = f"{n}. ders · {mins} dk kaldı"
                self.tray.setIcon(badge(str(mins), GREEN))
            elif kind == "teneffus":
                title = f"Teneffüs · {n}. ders {mins} dk sonra"
                self.tray.setIcon(badge(str(mins), "#d9822b"))
            else:
                title = f"1. ders {t:%H:%M}'de başlıyor"
                self.tray.setIcon(badge("☀" if mins > 99 else str(mins), "#56675f"))
            self.tray.setToolTip(title)
            self.tray.show()
        self.window.refresh(cfg, st, title)

        key = (kind, n)
        if not first and key != self.last and cfg["zil_etkin"]:
            if kind == "ders":
                notify(f"{n}. ders başladı", f"Bitiş {t:%H:%M}")
                if cfg["ders_modu_otomatik"]:
                    self.ders_modu(True)
            elif self.last and self.last[0] == "ders":
                if kind == "teneffus":
                    notify("Teneffüs", f"{n}. ders {t:%H:%M}'de başlıyor")
                else:
                    notify("Dersler bitti", "İyi günler!")
                if cfg["ders_modu_otomatik"]:
                    self.ders_modu(False)
        self.last = key


def main():
    app = QApplication(sys.argv); okulixtema.uygula(app)
    app.setApplicationName("Zil")
    app.setDesktopFileName("okulix-zil")
    app.setQuitOnLastWindowClosed(False)
    if not QSystemTrayIcon.isSystemTrayAvailable():
        QTimer.singleShot(5000, lambda: None)
    Bell(app)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
