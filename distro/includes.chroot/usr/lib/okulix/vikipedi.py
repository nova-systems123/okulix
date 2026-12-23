#!/usr/bin/python3
# OKULIX Vikipedi — Turkish Wikipedia that works without internet (Kiwix, shown in Chromium).
# Copyright (C) 2026 Rüzgar Cengiz
# SPDX-License-Identifier: GPL-3.0-or-later

import sys as _sys_; "/usr/lib/okulix" in _sys_.path or _sys_.path.insert(1, "/usr/lib/okulix")
from dil import _t  # OKULIX: Turkish / English  # noqa: E402
import dil  # noqa: E402
import hashlib
import os
import re
import shutil
import socket
import subprocess
import sys
import okulixtema
import threading
import time
import urllib.request

from PyQt6.QtCore import QObject, Qt, pyqtSignal
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QProgressBar, QPushButton,
                             QRadioButton, QVBoxLayout, QWidget)

GREEN = "#0f7a55"
DIR = "/var/lib/okulix/vikipedi"
BASE = "https://download.kiwix.org/zim/wikipedia/"
UA = {"User-Agent": "OKULIX-Vikipedi/1.0"}
CHOICES = [
    ("wikipedia_tr_top_maxi", _t("En çok okunan maddeler, resimli"), _t("yaklaşık 1,6 GB · önerilen")),
    ("wikipedia_tr_all_nopic", _t("Tüm maddeler, resimsiz"), _t("yaklaşık 3,5 GB")),
    ("wikipedia_tr_all_maxi", _t("Tüm maddeler, resimli"), _t("yaklaşık 8,3 GB")),
]
if dil.DIL == "en":
    CHOICES = [
        ("wikipedia_en_top_nopic", "Most-read articles, no pictures", "about 3.2 GB · recommended"),
        ("wikipedia_en_top_maxi", "Most-read articles, with pictures", "about 7.2 GB"),
        ("wikipedia_en_all_mini", "All articles, short versions", "about 13 GB"),
    ]


def installed():
    try:
        zims = sorted(f for f in os.listdir(DIR) if f.endswith(".zim"))
    except OSError:
        return None
    return os.path.join(DIR, zims[-1]) if zims else None


PORT = 8790


def open_kiwix(path):
    book = os.path.basename(path)[:-4]
    url = f"http://127.0.0.1:{PORT}/content/{book}/"
    if not port_open():
        exe = shutil.which("kiwix-serve")
        if not exe:
            return
        subprocess.Popen([exe, "--address", "127.0.0.1", "--port", str(PORT), path],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        for _ in range(50):
            if port_open():
                break
            time.sleep(0.1)
    browser = shutil.which("chromium") or "xdg-open"
    subprocess.Popen([browser, url], start_new_session=True)


def port_open():
    with socket.socket() as s:
        s.settimeout(0.2)
        return s.connect_ex(("127.0.0.1", PORT)) == 0


def newest(prefix):
    with urllib.request.urlopen(urllib.request.Request(BASE, headers=UA), timeout=30) as r:
        listing = r.read().decode("utf-8", "replace")
    names = sorted(set(re.findall(rf'href="({prefix}_\d{{4}}-\d{{2}}\.zim)"', listing)))
    if not names:
        raise OSError("dosya listesi okunamadı")
    return names[-1]


class Worker(QObject):
    progress = pyqtSignal(int, str)
    done = pyqtSignal(bool, str)

    def __init__(self, prefix):
        super().__init__()
        self.prefix = prefix
        self.stop = False

    def run(self):
        try:
            name = newest(self.prefix)
            os.makedirs(DIR, exist_ok=True)
            final = os.path.join(DIR, name)
            part = final + ".part"
            self.progress.emit(0, _t("Bağlanılıyor…"))
            with urllib.request.urlopen(urllib.request.Request(BASE + name + ".sha256", headers=UA),
                                        timeout=30) as r:
                want = r.read().decode().split()[0].lower()
            have = os.path.getsize(part) if os.path.exists(part) else 0
            req = urllib.request.Request(BASE + name, headers=dict(UA, Range=f"bytes={have}-"))
            with urllib.request.urlopen(req, timeout=60) as r:
                if r.status != 206:
                    have = 0
                total = have + int(r.headers.get("Content-Length", "0"))
                with open(part, "ab" if have else "wb") as f:
                    got = have
                    while not self.stop:
                        chunk = r.read(1 << 20)
                        if not chunk:
                            break
                        f.write(chunk)
                        got += len(chunk)
                        pct = int(got * 100 / total) if total else 0
                        self.progress.emit(pct, _t('{0:.2f} / {1:.2f} GB indirildi').format((got / 1e9), (total / 1e9)))
            if self.stop:
                self.done.emit(False, _t("Durduruldu. Daha sonra kaldığı yerden devam eder."))
                return
            self.progress.emit(100, _t("Dosya kontrol ediliyor…"))
            h = hashlib.sha256()
            with open(part, "rb") as f:
                for block in iter(lambda: f.read(1 << 22), b""):
                    h.update(block)
            if h.hexdigest() != want:
                os.remove(part)
                self.done.emit(False, _t("İndirilen dosya bozuk çıktı ve silindi. Lütfen yeniden deneyin."))
                return
            os.replace(part, final)
            for old in os.listdir(DIR):
                if old.endswith(".zim") and old != name:
                    try:
                        os.remove(os.path.join(DIR, old))
                    except OSError:
                        pass
            self.done.emit(True, final)
        except OSError as e:
            self.done.emit(False, _t('İndirilemedi: internet bağlantısını kontrol edin. ({0})').format((e)))


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(_t("İnternetsiz Vikipedi"))
        self.setWindowIcon(QIcon.fromTheme("okulix-vikipedi"))
        v = QVBoxLayout(self)
        v.setContentsMargins(30, 26, 30, 26)
        v.setSpacing(12)
        t = QLabel(_t("İnternetsiz Vikipedi"))
        t.setObjectName("title")
        v.addWidget(t)
        s = QLabel(_t("Türkçe Vikipedi'yi bir kez indirin; sonra internet olmadan da açılır. "
                   "İndirme okulun internetiyle bir kez yapılır ve bu tahtadaki herkes kullanır."))
        s.setWordWrap(True)
        s.setObjectName("sub")
        v.addWidget(s)
        self.radios = []
        for i, (prefix, label, size) in enumerate(CHOICES):
            r = QRadioButton(f"{label}  —  {size}")
            r.setChecked(i == 0)
            r.prefix = prefix
            v.addWidget(r)
            self.radios.append(r)
        free = shutil.disk_usage(os.path.dirname(DIR) if os.path.isdir(os.path.dirname(DIR)) else "/").free
        self.free = QLabel(_t('Boş alan: {0:.0f} GB').format((free / 1e9)))
        self.free.setObjectName("sub")
        v.addWidget(self.free)
        self.bar = QProgressBar()
        self.bar.setVisible(False)
        v.addWidget(self.bar)
        self.msg = QLabel()
        self.msg.setWordWrap(True)
        v.addWidget(self.msg)
        v.addStretch(1)
        row = QHBoxLayout()
        row.addStretch(1)
        self.cancel = QPushButton(_t("Kapat"))
        self.cancel.clicked.connect(self.close)
        self.go = QPushButton(_t("İndir"))
        self.go.setObjectName("main")
        self.go.clicked.connect(self.start)
        row.addWidget(self.cancel)
        row.addWidget(self.go)
        v.addLayout(row)
        self.worker = None

    def start(self):
        prefix = next(r.prefix for r in self.radios if r.isChecked())
        for r in self.radios:
            r.setEnabled(False)
        self.go.setEnabled(False)
        self.cancel.setText(_t("Durdur"))
        self.cancel.clicked.disconnect()
        self.cancel.clicked.connect(self.halt)
        self.bar.setVisible(True)
        self.worker = Worker(prefix)
        self.worker.progress.connect(lambda p, m: (self.bar.setValue(p), self.msg.setText(m)))
        self.worker.done.connect(self.finished)
        threading.Thread(target=self.worker.run, daemon=True).start()

    def halt(self):
        if self.worker:
            self.worker.stop = True
            self.msg.setText(_t("Durduruluyor…"))

    def finished(self, ok, info):
        self.cancel.setText(_t("Kapat"))
        self.cancel.clicked.disconnect()
        self.cancel.clicked.connect(self.close)
        if ok:
            self.msg.setText(_t("Hazır! Vikipedi açılıyor."))
            open_kiwix(info)
            self.close()
        else:
            self.msg.setText(info)
            self.go.setEnabled(True)
            self.go.setText(_t("Yeniden dene"))
            for r in self.radios:
                r.setEnabled(True)

    def closeEvent(self, e):
        if self.worker:
            self.worker.stop = True
        super().closeEvent(e)


def main():
    path = installed()
    if path and "--indir" not in sys.argv:
        open_kiwix(path)
        return 0
    app = QApplication(sys.argv)
    app.setDesktopFileName("okulix-vikipedi")
    okulixtema.uygula(app, f"""
        QWidget {{ font-size: 20px; }}
        QLabel#title {{ font-size: 34px; font-weight: 800; color: #0b5e42; }}
        QLabel#sub {{ color: #56675f; font-size: 17px; }}
        QRadioButton {{ min-height: 48px; }}
        QProgressBar {{ min-height: 26px; border-radius: 8px; text-align: center; }}
        QProgressBar::chunk {{ background: {GREEN}; border-radius: 8px; }}
        QPushButton {{ min-height: 56px; padding: 0 26px; border-radius: 20px; border: none;
                      background: #e6f3ec; color: #0b5e42; font-weight: 600; }}
        QPushButton#main {{ background: {GREEN}; color: white; }}
        QPushButton#main:disabled {{ background: #e8efeb; color: #9aa8a1; border: none; }}
    """)
    w = Window()
    w.resize(760, 560)
    w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
