#!/usr/bin/python3
# OKULIX USB recovery: a red bar on top of the admin desktop while recovery mode is on (/run/okulix-kilit/kurtarma exists). A KWin rule (app id okulix-kurtarma) keeps it on top, at 0,0.
# Copyright (C) 2026 Rüzgar Cengiz
# SPDX-License-Identifier: GPL-3.0-or-later

import sys as _sys_; "/usr/lib/okulix" in _sys_.path or _sys_.path.insert(1, "/usr/lib/okulix")
from dil import _t  # OKULIX: Turkish / English  # noqa: E402
import os, sys
import okulixtema
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QApplication, QLabel

FLAG = "/run/okulix-kilit/kurtarma"
app = QApplication(sys.argv); okulixtema.uygula(app)
app.setDesktopFileName("okulix-kurtarma")
app.setQuitOnLastWindowClosed(False)
bar = QLabel(_t("⚠  KURTARMA MODU — tam yetkili yönetici oturumu. USB belleği çıkarınca ya da yeniden başlatınca biter."))
bar.setWindowTitle(_t("OKULIX Kurtarma Modu"))
bar.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool
                   | Qt.WindowType.WindowDoesNotAcceptFocus)
bar.setAlignment(Qt.AlignmentFlag.AlignCenter)
bar.setStyleSheet("background: #c0392b; color: white; font-family: 'Noto Sans'; font-size: 18px; font-weight: 800;")


def check():
    on = os.path.exists(FLAG)
    if on and not bar.isVisible():
        g = app.primaryScreen().geometry()
        bar.setFixedSize(g.width(), 40)
        bar.show()
    elif not on and bar.isVisible():
        bar.hide()


t = QTimer(interval=2000, timeout=check)
t.start()
check()
sys.exit(app.exec())
