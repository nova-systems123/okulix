#!/usr/bin/python3
# OKULIX Kilit greeting: after a teacher unlocks, show "Hoş geldiniz, Mehmet Bey 👋" for a moment. The Kilit service writes the name to /run/user/UID/okulix-ogretmen; this watches that file. After "Şifre
# Copyright (C) 2026 Rüzgar Cengiz
# SPDX-License-Identifier: GPL-3.0-or-later

import sys as _sys_; "/usr/lib/okulix" in _sys_.path or _sys_.path.insert(1, "/usr/lib/okulix")
from dil import _t  # OKULIX: Turkish / English  # noqa: E402
import os, sys
import okulixtema
from PyQt6.QtCore import QFileSystemWatcher, Qt, QTimer
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QApplication, QLabel, QPushButton, QVBoxLayout, QWidget
D = f"/run/user/{os.getuid()}"
F = os.path.join(D, "okulix-ogretmen")
P = os.path.join(D, "okulix-yeni-pin")


class YeniPin(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        outer = QVBoxLayout(self)
        card = QWidget(objectName="card")
        card.setStyleSheet("#card { background: white; border-radius: 30px; }")
        okulixtema.golge(card)
        lay = QVBoxLayout(card); lay.setContentsMargins(56, 44, 56, 40); lay.setSpacing(14)
        t = QLabel(_t("Yeni PIN'iniz"), alignment=Qt.AlignmentFlag.AlignCenter)
        t.setStyleSheet("font-size: 30px; font-weight: 800; color: #10241c;")
        self.pin = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.pin.setStyleSheet("font-family: 'Noto Sans Mono'; font-size: 84px; font-weight: 800; color: #0f7a55;"
                               "letter-spacing: 10px; background: #e6f3ec; border-radius: 22px; padding: 10px 34px;")
        n = QLabel(_t("Tahtayı bundan sonra bu 6 haneli PIN ile açarsınız.<br>Lütfen not alın: bir daha gösterilmez."),
                   alignment=Qt.AlignmentFlag.AlignCenter)
        n.setStyleSheet("font-size: 19px; color: #3a4a43;")
        b = QPushButton(_t("Not aldım"), objectName="primary"); b.setMinimumHeight(58)
        b.clicked.connect(self.done)
        for w in (t, self.pin, n, b):
            lay.addWidget(w)
        outer.addWidget(card, 0, Qt.AlignmentFlag.AlignCenter)

    def check(self):
        try:
            pin = open(P, encoding="utf-8").read().strip()
        except OSError:
            return
        if len(pin) == 6 and pin.isdigit():
            self.pin.setText(pin[:3] + " " + pin[3:])
            self.showFullScreen()
            self.raise_()

    def done(self):
        try:
            os.unlink(P)
        except OSError:
            pass
        self.pin.setText("")
        self.hide()


class Selam(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        lay = QVBoxLayout(self)
        self.lbl = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.lbl.setStyleSheet("background: rgba(15,122,85,235); color: white; border-radius: 28px; padding: 34px 60px;"
                               "font-family: 'Noto Sans','Noto Color Emoji'; font-size: 38px; font-weight: 800;")
        lay.addWidget(self.lbl, 0, Qt.AlignmentFlag.AlignCenter)
        self.hide_t = QTimer(self, singleShot=True, interval=2800, timeout=self.hide)
        self.w = QFileSystemWatcher([D], self)
        self.w.directoryChanged.connect(self.check)
        self.last = os.path.getmtime(F) if os.path.exists(F) else 0
        self.yeni = YeniPin()
        QTimer.singleShot(1500, self.yeni.check)

    def check(self, *_):
        if os.path.exists(P) and not self.yeni.isVisible():
            QTimer.singleShot(3600, self.yeni.check)
        m = os.path.getmtime(F) if os.path.exists(F) else 0
        if m and m != self.last:
            self.last = m
            name = open(F, encoding="utf-8").read().strip()[:40]
            if name:
                QTimer.singleShot(700, lambda: self.greet(name))

    def greet(self, name):
        self.lbl.setText(_t('👋\nHoş geldiniz, {0}').format((name)))
        self.showFullScreen()
        self.hide_t.start()

    def mousePressEvent(self, e):
        self.hide()

app = QApplication(sys.argv); okulixtema.uygula(app)
app.setDesktopFileName("okulix-kilit-ayarlari")
app.setQuitOnLastWindowClosed(False)
s = Selam()
sys.exit(app.exec())
