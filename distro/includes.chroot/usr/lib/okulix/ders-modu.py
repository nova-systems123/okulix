#!/usr/bin/python3
# OKULIX Ders Modu (Lesson Mode) — one tap toggle.
# Copyright (C) 2026 Rüzgar Cengiz
# SPDX-License-Identifier: GPL-3.0-or-later

import sys as _sys_; "/usr/lib/okulix" in _sys_.path or _sys_.path.insert(1, "/usr/lib/okulix")
from dil import _t  # OKULIX: Turkish / English  # noqa: E402
import shutil
import subprocess
import sys
import okulixtema

from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QAction, QIcon
from PyQt6.QtNetwork import QLocalServer, QLocalSocket
from PyQt6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

KEY = "okulix-ders-modu"


def already_running(send_stop=True):
    s = QLocalSocket()
    s.connectToServer(KEY)
    if s.waitForConnected(300):
        if send_stop:
            s.write(b"stop")
            s.flush()
            s.waitForBytesWritten(300)
        s.disconnectFromServer()
        return True
    return False


def notify(title, body):
    if shutil.which("notify-send"):
        subprocess.Popen(["notify-send", "-a", _t("Ders Modu"), "-i", "okulix-ders-modu", title, body])


class LessonMode:
    def __init__(self, app):
        self.app = app
        self.server = QLocalServer()
        QLocalServer.removeServer(KEY)
        self.server.listen(KEY)
        self.server.newConnection.connect(self.on_message)

        notify(_t("Ders Modu açık"), _t("Ekran kararmaz, kilitlenmez; bildirimler gizlenir. "
               "Bitirmek için Ders Modu'na tekrar dokunun."))
        cmd = ["sleep", "infinity"]
        if shutil.which("kde-inhibit"):
            cmd = ["kde-inhibit", "--power", "--screenSaver"] + cmd
        self.inhibit = subprocess.Popen(cmd)
        self.quiet = None
        QTimer.singleShot(6000, self.start_quiet)

        if shutil.which("okulix-tahta") and subprocess.run(["pgrep", "-f", "/usr/lib/okulix/tahta.py"],
                                                          capture_output=True).returncode != 0:
            box = QMessageBox(QMessageBox.Icon.Question, _t("Ders Modu"), _t("Akıllı Tahta açılsın mı?"))
            box.setInformativeText(_t("Derse tahtada yazarak başlamak isterseniz açabilirim."))
            evet = box.addButton(_t("Evet, aç"), QMessageBox.ButtonRole.YesRole)
            box.addButton(_t("Hayır"), QMessageBox.ButtonRole.NoRole)
            box.setDefaultButton(evet)
            box.setStyleSheet("* { font-size: 18px; } QPushButton { padding: 10px 22px; }")
            box.exec()
            if box.clickedButton() is evet:
                subprocess.Popen(["okulix-tahta"], start_new_session=True)

        self.tray = QSystemTrayIcon(QIcon.fromTheme("okulix-ders-modu"))
        self.tray.setToolTip(_t("Ders Modu açık"))
        menu = QMenu()
        stop = QAction(_t("Ders Modunu Bitir"), menu)
        stop.triggered.connect(self.stop)
        menu.addAction(stop)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda reason: self.stop()
                                    if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.tray.show()

        self.watch = QTimer(interval=5000, timeout=self.check)
        self.watch.start()

    def on_message(self):
        conn = self.server.nextPendingConnection()
        conn.readyRead.connect(lambda: self.stop() if bytes(conn.readAll()).startswith(b"stop") else None)

    def start_quiet(self):
        if self.inhibit.poll() is None and shutil.which("kde-inhibit"):
            self.quiet = subprocess.Popen(["kde-inhibit", "--notifications", "sleep", "infinity"])

    def check(self):
        if self.inhibit.poll() is not None:
            self.stop(silent=True)

    def stop(self, silent=False):
        self.watch.stop()
        for p in (self.quiet, self.inhibit):
            if p is not None and p.poll() is None:
                p.terminate()
                try:
                    p.wait(3)
                except subprocess.TimeoutExpired:
                    p.kill()
        self.tray.hide()
        self.server.close()
        if not silent:
            notify(_t("Ders Modu kapandı"), _t("Ekran koruyucu, uyku ve bildirimler normale döndü."))
        self.app.quit()


def main():
    app = QApplication(sys.argv); okulixtema.uygula(app)
    app.setApplicationName(_t("Ders Modu"))
    app.setDesktopFileName("okulix-ders-modu")
    app.setQuitOnLastWindowClosed(False)
    if "--kapat" in sys.argv:
        already_running(send_stop=True)
        return 0
    if "--ac" in sys.argv:
        if already_running(send_stop=False):
            return 0
    elif already_running():
        return 0
    LessonMode(app)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
