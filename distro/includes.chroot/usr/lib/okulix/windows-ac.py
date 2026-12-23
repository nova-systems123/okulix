#!/usr/bin/python3
# OKULIX: open a Windows program (.exe, .msi, .lnk) with Wine. The first time, Wine prepares the teacher's own Windows folder (~/.wine), which takes about a minute: a small window explains this instead 
# Copyright (C) 2026 Rüzgar Cengiz
# SPDX-License-Identifier: GPL-3.0-or-later

import sys as _sys_; "/usr/lib/okulix" in _sys_.path or _sys_.path.insert(1, "/usr/lib/okulix")
from dil import _t  # OKULIX: Turkish / English  # noqa: E402
import os
import shutil
import subprocess
import sys
import okulixtema

from PyQt6.QtCore import QProcess, Qt, QTimer
from PyQt6.QtWidgets import QApplication, QLabel, QMessageBox, QProgressBar, QVBoxLayout, QWidget

ENV = dict(os.environ, WINEDEBUG="-all", WINEDLLOVERRIDES="mscoree=;mshtml=")
PREFIX = os.environ.get("WINEPREFIX", os.path.expanduser("~/.wine"))


def launch(path):
    low = path.lower()
    cmd = ["wine", "msiexec", "/i", path] if low.endswith(".msi") else ["wine", "start", "/unix", path] \
        if low.endswith(".lnk") else ["wine", path]
    subprocess.Popen(cmd, env=ENV, cwd=os.path.dirname(os.path.abspath(path)) or None,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def main():
    app = QApplication(sys.argv); okulixtema.uygula(app)
    app.setDesktopFileName("okulix-windows")
    files = [a for a in sys.argv[1:] if os.path.isfile(a)]
    if not shutil.which("wine"):
        QMessageBox.warning(None, _t("Windows programı"), _t("Bu tahtada Windows programı desteği kurulu değil."))
        return 1
    if not files:
        QMessageBox.information(None, _t("Windows programı"),
                                _t("Bir Windows programını (.exe) açmak için Dosyalar'da üstüne çift dokunun."))
        return 0
    if os.path.exists(os.path.join(PREFIX, "system.reg")):
        for f in files:
            launch(f)
        return 0
    w = QWidget()
    w.setWindowTitle(_t("Windows programı hazırlanıyor"))
    w.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
    lay = QVBoxLayout(w)
    lay.setContentsMargins(28, 24, 28, 24)
    t = QLabel(_t("<b style='font-size:20px'>Windows programı açılıyor…</b><br><br>"
               "Bu tahtada ilk kez bir Windows programı açıldığı için kısa bir hazırlık yapılıyor.<br>"
               "Bu yalnızca bir kez olur ve bir dakika kadar sürer."))
    t.setWordWrap(True)
    lay.addWidget(t)
    bar = QProgressBar()
    bar.setRange(0, 0)
    lay.addWidget(bar)
    w.resize(560, 200)
    w.show()
    p = QProcess()
    pe = p.processEnvironment()
    for k, v in ENV.items():
        pe.insert(k, v)
    p.setProcessEnvironment(pe)

    def done(*_):
        for f in files:
            launch(f)
        QTimer.singleShot(1500, app.quit)
    p.finished.connect(done)
    p.start("wineboot", ["--init"])
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
