#!/usr/bin/python3
# OKULIX Sürücüler — what hardware the board has, and drivers for it from the internet.
# Copyright (C) 2026 Rüzgar Cengiz
# SPDX-License-Identifier: GPL-3.0-or-later

import sys as _sys_; "/usr/lib/okulix" in _sys_.path or _sys_.path.insert(1, "/usr/lib/okulix")
from dil import _t  # OKULIX: Turkish / English  # noqa: E402
import glob
import json
import os
import subprocess
import sys

sys.path.insert(0, "/usr/lib/okulix")
import okulixtema  # noqa: E402
from PyQt6.QtCore import QLockFile, QProcess, Qt  # noqa: E402
from PyQt6.QtWidgets import (QApplication, QCheckBox, QHBoxLayout, QLabel, QMessageBox, QPushButton,  # noqa: E402
                             QScrollArea, QVBoxLayout, QWidget)

OK, NO = "<span style='color:#2fbf71'>●</span>", "<span style='color:#e0913f'>●</span>"


def input_devices():
    touch = []
    try:
        blocks = open("/proc/bus/input/devices", encoding="utf-8", errors="replace").read().split("\n\n")
    except OSError:
        return touch
    for b in blocks:
        name = next((l.split("=", 1)[1].strip('"') for l in b.splitlines() if l.startswith("N: Name=")), "")
        props = next((l.split("=", 1)[1] for l in b.splitlines() if l.startswith("B: PROP=")), "0")
        try:
            direct = int(props.split()[-1], 16) & 0x2
        except ValueError:
            direct = 0
        if direct or "touch" in name.lower():
            touch.append(name)
    return touch


def lspci(kind):
    try:
        out = subprocess.run(["lspci"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    return [l.split(": ", 1)[1] for l in out.splitlines() if kind in l and ": " in l]


def summary():
    rows = []
    t = input_devices()
    rows.append((bool(t), _t("Dokunmatik ekran"), ", ".join(t[:2]) if t else _t("Bulunamadı — kablo/USB bağlantısını kontrol edin")))
    g = lspci("VGA") + lspci("Display")
    rows.append((bool(g), _t("Ekran kartı"), g[0] if g else _t("Bilinmiyor")))
    wifi = [os.path.basename(p) for p in glob.glob("/sys/class/net/*") if os.path.isdir(p + "/wireless")]
    rows.append((bool(wifi), "Wi-Fi", _t("Çalışıyor") if wifi else _t("Wi-Fi kartı görünmüyor — sürücü gerekebilir")))
    snd = os.path.exists("/proc/asound/cards") and "no soundcards" not in open("/proc/asound/cards").read()
    rows.append((snd, _t("Ses"), _t("Çalışıyor") if snd else _t("Ses kartı görünmüyor")))
    cam = glob.glob("/dev/video*")
    rows.append((bool(cam), _t("Kamera"), _t("Bağlı") if cam else _t("Bağlı değil (isteğe bağlı)")))
    return rows


class Suruculer(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(_t("Sürücüler"))
        self.p = QProcess(self)
        self.p.finished.connect(self.done)
        self.job = ""
        v = QVBoxLayout(self)
        v.setContentsMargins(44, 36, 44, 32)
        v.setSpacing(12)
        t = QLabel(_t("Sürücüler"))
        t.setStyleSheet("font-size: 32px; font-weight: 800;")
        v.addWidget(t)
        hw = QLabel("<br>".join(f"{OK if ok else NO} <b>{name}:</b> {what}" for ok, name, what in summary()))
        hw.setWordWrap(True)
        hw.setTextFormat(Qt.TextFormat.RichText)
        hw.setStyleSheet("font-size: 18px; line-height: 160%;")
        v.addWidget(hw)
        info = QLabel(_t("Eksik bir şey varsa OKULIX, bu tahtanın donanımına uygun sürücüleri <b>Debian'ın kendi deposundan</b> "
                      "bulup kurabilir. İnternet bağlantısı ve yönetici şifresi gerekir."))
        info.setWordWrap(True)
        info.setStyleSheet("font-size: 16px;")
        v.addWidget(info)
        self.st = QLabel("")
        self.st.setWordWrap(True)
        self.st.setStyleSheet("font-size: 17px; font-weight: 600;")
        v.addWidget(self.st)
        self.box = QVBoxLayout()
        holder = QWidget()
        holder.setLayout(self.box)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setWidget(holder)
        sc.setFrameShape(QScrollArea.Shape.NoFrame)
        v.addWidget(sc, 1)
        row = QHBoxLayout()
        self.fw = QPushButton(_t("Eksik firmware'i kur"))
        self.fw.clicked.connect(lambda: self.start("firmware"))
        self.ara = QPushButton(_t("İnternette sürücü ara"))
        self.ara.setObjectName("big")
        self.ara.setMinimumHeight(58)
        self.ara.clicked.connect(self.search_or_install)
        row.addWidget(self.fw)
        row.addWidget(self.ara, 1)
        v.addLayout(row)
        self.checks = []

    def start(self, job, args=()):
        self.job = job
        self.fw.setEnabled(False)
        self.ara.setEnabled(False)
        self.st.setText({"ara": _t("Debian'da bu tahtaya uygun sürücüler aranıyor… (1-2 dakika)"),
                         "kur": _t("Sürücüler kuruluyor… Tahtayı kapatmayın."),
                         "firmware": _t("Eksik firmware aranıyor ve kuruluyor…")}[job])
        self.p.start("pkexec", ["/usr/lib/okulix/surucu-kur", job, *args])

    def search_or_install(self):
        chosen = [c.text() for c in self.checks if c.isChecked()]
        if self.checks and chosen:
            return self.start("kur", chosen)
        self.start("ara")

    def done(self, code, _status):
        self.fw.setEnabled(True)
        self.ara.setEnabled(True)
        out = bytes(self.p.readAllStandardOutput()).decode("utf-8", "replace")
        try:
            d = json.loads(out.strip().splitlines()[-1])
        except (ValueError, IndexError):
            d = {}
        if code in (126, 127) and not d:
            self.st.setText(_t("Yönetici şifresi girilmedi ya da yanlış. Sürücü kurmak için yönetici şifresi gerekir."))
            return
        if d.get("hata"):
            self.st.setText(_t("Olmadı: ") + d["hata"])
            return
        if self.job == "ara":
            for c in self.checks:
                c.deleteLater()
            self.checks = []
            for name in d.get("paketler", []):
                c = QCheckBox(name)
                c.setChecked(True)
                c.setStyleSheet("font-size: 17px;")
                self.box.addWidget(c)
                self.checks.append(c)
            if self.checks:
                self.st.setText(_t('Bu tahta için {0} paket bulundu. Kurmak istediklerinizi seçin.').format((len(self.checks))))
                self.ara.setText(_t("Seçilenleri kur"))
            else:
                self.st.setText(_t('{0} Bu tahtanın donanımı için gereken her şey zaten kurulu.').format((OK)))
        elif self.job == "kur":
            self.st.setText(_t('{0} Kuruldu: {1}. Değişikliğin tam çalışması için tahtayı yeniden başlatın.').format((OK), (', '.join(d.get('paketler', []))))
                            if d.get("ok") else _t("Kurulum tamamlanamadı."))
            for c in self.checks:
                c.deleteLater()
            self.checks = []
            self.ara.setText(_t("İnternette sürücü ara"))
        elif self.job == "firmware":
            self.st.setText(_t('{0} Firmware kontrolü bitti. Yeni bir şey kurulduysa tahtayı yeniden başlatın.').format((OK))
                            if d.get("ok") else _t("Firmware kurulamadı. İnternet bağlantısını kontrol edin."))


def main():
    lock = QLockFile(os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "okulix-suruculer.lock"))
    if not lock.tryLock(100):
        return 0
    app = QApplication(sys.argv)
    app.setDesktopFileName("okulix-suruculer")
    okulixtema.uygula(app, "")
    w = Suruculer()
    w.resize(780, 620)
    w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
