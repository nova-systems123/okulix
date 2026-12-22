#!/usr/bin/python3
# OKULIX Güncellemeler — check and install updates by hand (never on its own, never during a lesson unless the teacher wants). Uses only sources the board already trusts.
# Copyright (C) 2026 Rüzgar Cengiz
# SPDX-License-Identifier: GPL-3.0-or-later

import json
import os
import sys

sys.path.insert(0, "/usr/lib/okulix")
import okulixtema  # noqa: E402
from PyQt6.QtCore import QLockFile, QProcess, Qt  # noqa: E402
from PyQt6.QtWidgets import QApplication, QLabel, QListWidget, QPushButton, QVBoxLayout, QWidget  # noqa: E402

OK = "<span style='color:#2fbf71'>●</span>"


def version():
    try:
        for line in open("/etc/os-release", encoding="utf-8"):
            if line.startswith("PRETTY_NAME="):
                return line.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return "OKULIX"


def lesson_now():
    try:
        import okulsaat
        return okulsaat.state(okulsaat.load())[0] == "ders"
    except Exception:
        return False


class Guncellemeler(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Güncellemeler")
        self.p = QProcess(self)
        self.p.finished.connect(self.done)
        self.job = ""
        self.found = []
        v = QVBoxLayout(self)
        v.setContentsMargins(44, 36, 44, 32)
        v.setSpacing(12)
        t = QLabel("Güncellemeler")
        t.setStyleSheet("font-size: 32px; font-weight: 800;")
        v.addWidget(t)
        sub = QLabel(f"Bu tahta: <b>{version()}</b>")
        sub.setStyleSheet("font-size: 17px;")
        v.addWidget(sub)
        self.st = QLabel("Güncellemeler kendiliğinden kurulmaz. Ne zaman kurulacağına siz karar verirsiniz.")
        self.st.setWordWrap(True)
        self.st.setTextFormat(Qt.TextFormat.RichText)
        self.st.setStyleSheet("font-size: 17px;")
        v.addWidget(self.st)
        self.lst = QListWidget()
        self.lst.setStyleSheet("font-size: 15px;")
        self.lst.hide()
        v.addWidget(self.lst, 1)
        v.addStretch(0)
        self.btn = QPushButton("Güncellemeleri denetle")
        self.btn.setObjectName("big")
        self.btn.setMinimumHeight(60)
        self.btn.clicked.connect(self.go)
        v.addWidget(self.btn)
        note = QLabel("İnternet bağlantısı ve yönetici şifresi gerekir. Güncelleme sırasında tahtayı kapatmayın.")
        note.setWordWrap(True)
        note.setStyleSheet("font-size: 14px; color: #5d6b64;")
        v.addWidget(note)

    def go(self):
        if self.found:
            if lesson_now():
                from PyQt6.QtWidgets import QMessageBox
                if QMessageBox.question(self, "Güncellemeler", "Şu an ders saati. Güncelleme birkaç dakika sürebilir ve "
                                        "tahtayı yavaşlatabilir. Yine de şimdi kurulsun mu?") != QMessageBox.StandardButton.Yes:
                    return
            self.job = "kur"
            self.st.setText(f"{len(self.found)} güncelleme kuruluyor… Tahtayı kapatmayın.")
        else:
            self.job = "kontrol"
            self.st.setText("Güncellemeler denetleniyor…")
        self.btn.setEnabled(False)
        self.p.start("pkexec", ["/usr/lib/okulix/guncelle-kur", self.job])

    def done(self, code, _s):
        self.btn.setEnabled(True)
        out = bytes(self.p.readAllStandardOutput()).decode("utf-8", "replace").strip()
        try:
            d = json.loads(out.splitlines()[-1])
        except (ValueError, IndexError):
            d = {}
        if code in (126, 127) and not d:
            return self.st.setText("Yönetici şifresi girilmedi ya da yanlış. Güncelleme için yönetici şifresi gerekir.")
        if d.get("hata"):
            return self.st.setText("Olmadı: " + d["hata"])
        if self.job == "kontrol":
            self.found = d.get("paketler", [])
            self.lst.clear()
            if not self.found:
                self.lst.hide()
                self.btn.setText("Yeniden denetle")
                return self.st.setText(f"{OK} Tahta güncel. Yeni güncelleme yok.")
            for name, old, new in self.found:
                self.lst.addItem(f"{name}    {old} → {new}")
            self.lst.show()
            ok = d.get("okulix", 0)
            self.st.setText(f"<b>{len(self.found)} güncelleme</b> var" + (f", {ok} tanesi OKULIX'in kendi uygulamaları" if ok else "") + ".")
            self.btn.setText(f"{len(self.found)} güncellemeyi kur")
        else:
            self.found = []
            self.lst.hide()
            self.btn.setText("Güncellemeleri denetle")
            self.st.setText(f"{OK} Güncellemeler kuruldu. Bazı değişiklikler tahta yeniden başlayınca geçerli olur."
                            if d.get("ok") else "Güncelleme tamamlanamadı: " + d.get("hata", ""))


def main():
    lock = QLockFile(os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "okulix-guncellemeler.lock"))
    if not lock.tryLock(100):
        return 0
    app = QApplication(sys.argv)
    app.setDesktopFileName("okulix-guncellemeler")
    okulixtema.uygula(app, "")
    w = Guncellemeler()
    w.resize(760, 600)
    w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
