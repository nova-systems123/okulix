#!/usr/bin/python3
# OKULIX Ekranı Yansıt — show an iPhone, iPad, Mac (AirPlay) or Android (AirPlay app) screen on the board.
# Copyright (C) 2026 Rüzgar Cengiz
# SPDX-License-Identifier: GPL-3.0-or-later

import sys as _sys_; "/usr/lib/okulix" in _sys_.path or _sys_.path.insert(1, "/usr/lib/okulix")
from dil import _t  # OKULIX: Turkish / English  # noqa: E402
import json
import socket
import sys

sys.path.insert(0, "/usr/lib/okulix")
import okulixtema  # noqa: E402
import os  # noqa: E402
from PyQt6.QtCore import QLockFile, QProcess, Qt  # noqa: E402
from PyQt6.QtWidgets import QApplication, QLabel, QPushButton, QVBoxLayout, QWidget  # noqa: E402


def board_name():
    try:
        with open("/run/okulix-kilit/durum.json", encoding="utf-8") as f:
            s = (json.load(f).get("sinif") or "").strip()
        if s:
            return "OKULIX " + s
    except (OSError, ValueError):
        pass
    return "OKULIX " + socket.gethostname().split("-")[-1]


class Yansit(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(_t("Ekranı Yansıt"))
        self.name = board_name()
        self.p = QProcess(self)
        self.p.finished.connect(lambda *_: self.show_state(False))
        v = QVBoxLayout(self)
        v.setContentsMargins(48, 40, 48, 40)
        v.setSpacing(14)
        t = QLabel(_t("Ekranı Yansıt"))
        t.setStyleSheet("font-size: 34px; font-weight: 800;")
        v.addWidget(t)
        self.st = QLabel()
        self.st.setStyleSheet("font-size: 20px;")
        v.addWidget(self.st)
        how = QLabel(
            _t('<b>iPhone / iPad:</b> Denetim Merkezi → <b>Ekran Yansıtma</b> → <b>{0}</b><br><b>Mac:</b> Menü çubuğu → Ekran Yansıtma → <b>{1}</b><br><b>Android:</b> AirPlay destekli bir yansıtma uygulamasıyla aynı adı seçin.<br><br>Telefon ve tahta <b>aynı Wi-Fi ağında</b> olmalı. Görüntü yalnızca okul ağında kalır, kaydedilmez.').format((self.name), (self.name)))
        how.setWordWrap(True)
        how.setStyleSheet("font-size: 18px; line-height: 150%;")
        v.addWidget(how)
        v.addStretch(1)
        self.btn = QPushButton()
        self.btn.setObjectName("big")
        self.btn.setMinimumHeight(64)
        self.btn.clicked.connect(self.toggle)
        v.addWidget(self.btn)
        self.start()

    def start(self):
        self.p.start("uxplay", ["-n", self.name, "-nh", "-fs"])
        self.show_state(self.p.waitForStarted(3000))

    def toggle(self):
        if self.p.state() == QProcess.ProcessState.NotRunning:
            self.start()
        else:
            self.p.terminate()
            self.p.waitForFinished(3000)
            self.show_state(False)

    def show_state(self, on):
        self.st.setText(_t("<span style='color:#2fbf71'>●</span> Hazır — telefonda <b>{0}</b> adını seçin").format((self.name)) if on
                        else _t("<span style='color:#9aa5a0'>●</span> Yansıtma kapalı"))
        self.btn.setText(_t("Yansıtmayı durdur") if on else _t("Yansıtmayı başlat"))

    def closeEvent(self, e):
        if self.p.state() != QProcess.ProcessState.NotRunning:
            self.p.terminate()
            self.p.waitForFinished(3000)
        e.accept()


def main():
    lock = QLockFile(os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "okulix-yansit.lock"))
    if not lock.tryLock(100):
        return 0
    app = QApplication(sys.argv)
    app.setDesktopFileName("okulix-yansit")
    okulixtema.uygula(app, "")
    w = Yansit()
    w.resize(760, 560)
    w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
