#!/usr/bin/python3
# OKULIX Otomatik Kapanma — shut the board down at the end of the school day.
# Copyright (C) 2026 Rüzgar Cengiz
# SPDX-License-Identifier: GPL-3.0-or-later

import sys as _sys_; "/usr/lib/okulix" in _sys_.path or _sys_.path.insert(1, "/usr/lib/okulix")
from dil import _t  # OKULIX: Turkish / English  # noqa: E402
import configparser
import datetime as dt
import os
import subprocess
import sys
import okulixtema

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtDBus import QDBusConnection, QDBusInterface
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

CONF = "/etc/okulix/otomatik-kapanma.conf"
WINDOW_MIN = 30


def load():
    c = configparser.ConfigParser()
    c.read(CONF, encoding="utf-8")
    s = c["kapanma"] if c.has_section("kapanma") else {}
    on = str(s.get("etkin", "true")).strip().lower() in ("1", "true", "evet", "yes", "on")
    try:
        h, m = (int(x) for x in str(s.get("saat", "18:30")).split(":"))
        when = dt.time(h, m)
    except ValueError:
        when = dt.time(18, 30)
    try:
        warn = max(1, int(s.get("uyari_dakika", "5")))
    except ValueError:
        warn = 5
    days = str(s.get("gunler", "1,2,3,4,5,6,7"))
    days = {int(d) for d in days.replace(" ", "").split(",") if d.isdigit()}
    return on, when, warn, days


def shutdown():
    iface = QDBusInterface("org.kde.Shutdown", "/Shutdown", "org.kde.Shutdown", QDBusConnection.sessionBus())
    if iface.isValid():
        reply = iface.call("logoutAndShutdown")
        if not reply.errorMessage():
            return
    subprocess.Popen(["systemctl", "poweroff"])


class Warning(QWidget):
    def __init__(self, minutes, on_cancel):
        super().__init__()
        self.left = minutes * 60
        self.on_cancel = on_cancel
        self.setWindowTitle(_t("Otomatik Kapanma"))
        self.setWindowIcon(QIcon.fromTheme("system-shutdown"))
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        self.setStyleSheet("""
            QWidget { background: #0b5e42; color: white; font-size: 26px; }
            QPushButton { min-height: 90px; border-radius: 20px; font-size: 30px; font-weight: 700;
                          padding: 0 40px; border: 3px solid white; }
            QPushButton#cancel { background: white; color: #0b5e42; }
            QPushButton#now { background: transparent; color: white; }
        """)
        v = QVBoxLayout(self)
        v.setContentsMargins(60, 50, 60, 50)
        v.setSpacing(24)
        t = QLabel(_t("Okul günü bitti — bilgisayar kapanıyor"))
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        t.setWordWrap(True)
        t.setStyleSheet("font-size: 40px; font-weight: 800;")
        v.addWidget(t)
        self.count = QLabel()
        self.count.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.count.setStyleSheet("font-size: 170px; font-weight: 800;")
        v.addWidget(self.count)
        hint = QLabel(_t("Kaydedilmemiş işiniz varsa şimdi kaydedin."))
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(hint)
        row = QHBoxLayout()
        cancel = QPushButton(_t("İptal — bugün kapatma"))
        cancel.setObjectName("cancel")
        cancel.clicked.connect(self.cancel)
        now = QPushButton(_t("Şimdi kapat"))
        now.setObjectName("now")
        now.clicked.connect(self.finish)
        row.addWidget(cancel, 2)
        row.addWidget(now, 1)
        v.addLayout(row)
        self.timer = QTimer(self, interval=1000, timeout=self.tick)
        self.timer.start()
        self.tick(first=True)
        self.resize(1000, 620)

    def tick(self, first=False):
        if not first:
            self.left -= 1
        m, s = divmod(max(0, self.left), 60)
        self.count.setText(f"{m}:{s:02d}")
        if self.left <= 0:
            self.finish()

    def cancel(self):
        self.timer.stop()
        self.close()
        self.on_cancel()

    def finish(self):
        self.timer.stop()
        self.close()
        shutdown()

    def closeEvent(self, e):
        if self.timer.isActive():
            self.timer.stop()
            self.on_cancel()
        super().closeEvent(e)


class Watcher:
    def __init__(self, app):
        self.app = app
        self.done_for = None
        self.win = None
        self.timer = QTimer(interval=30_000, timeout=self.check)
        self.timer.start()
        QTimer.singleShot(5000, self.check)

    def check(self):
        on, when, warn, days = load()
        now = dt.datetime.now()
        if not on or now.isoweekday() not in days or self.done_for == now.date() or self.win:
            return
        start = dt.datetime.combine(now.date(), when)
        if start <= now <= start + dt.timedelta(minutes=WINDOW_MIN):
            self.done_for = now.date()
            self.win = Warning(warn, self.cancelled)
            self.win.show()
            self.win.raise_()

    def cancelled(self):
        self.win = None


def main():
    if os.path.exists("/run/live/medium") or "boot=live" in open("/proc/cmdline").read():
        return 0
    app = QApplication(sys.argv); okulixtema.uygula(app)
    app.setDesktopFileName("okulix-okul-saatleri")
    app.setApplicationName(_t("Otomatik Kapanma"))
    app.setQuitOnLastWindowClosed(False)
    if "--test" in sys.argv:
        w = Warning(1, app.quit)
        w.show()
    else:
        Watcher(app)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
