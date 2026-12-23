#!/usr/bin/python3
# OKULIX Terminal Kilidi — asks for a separate terminal password before Konsole opens.
# Copyright (C) 2026 Rüzgar Cengiz
# SPDX-License-Identifier: GPL-3.0-or-later

import sys as _sys_; "/usr/lib/okulix" in _sys_.path or _sys_.path.insert(1, "/usr/lib/okulix")
from dil import _t  # OKULIX: Turkish / English  # noqa: E402
import hashlib
import hmac
import os
import secrets
import shutil
import subprocess
import sys
import okulixtema

REAL = "/usr/bin/konsole.real"
HASH_FILE = "/etc/okulix/terminal-kilidi"
HELPER = "/usr/lib/okulix/terminal-kilidi-yaz"
GREEN = "#0f7a55"


def is_live():
    try:
        return os.path.exists("/run/live/medium") or "boot=live" in open("/proc/cmdline").read()
    except OSError:
        return False


def open_terminal():
    os.execv(REAL, ["konsole"] + sys.argv[1:])


def make_hash(pw):
    salt = secrets.token_bytes(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${h.hex()}"


def check(pw, stored):
    try:
        kind, salt, h = stored.strip().split("$")
        if kind != "scrypt":
            return False
        got = hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1, dklen=32)
        return hmac.compare_digest(got.hex(), h)
    except (ValueError, OSError):
        return False


def read_hash():
    try:
        return open(HASH_FILE).read().strip() or None
    except OSError:
        return None


def write_hash(line):
    if not shutil.which("pkexec"):
        return False
    args = ["pkexec", HELPER] + (["--sil"] if line is None else [])
    try:
        r = subprocess.run(args, input=(line or "") + "\n", text=True, timeout=300)
        return r.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def main():
    if is_live() or not os.access(REAL, os.X_OK):
        if os.access(REAL, os.X_OK):
            open_terminal()
        return 1

    from PyQt6.QtCore import Qt, QTimer
    from PyQt6.QtGui import QIcon, QPixmap
    from PyQt6.QtWidgets import (QApplication, QDialog, QHBoxLayout, QLabel, QLineEdit,
                                 QPushButton, QVBoxLayout)

    app = QApplication(sys.argv)
    app.setDesktopFileName("org.kde.konsole")
    okulixtema.uygula(app, f"""
        QWidget {{ font-size: 19px; }}
        QLabel#title {{ font-size: 28px; font-weight: 800; color: #0b5e42; }}
        QLabel#msg {{ color: #56675f; }}
        QLabel#err {{ color: #c0392b; font-weight: 600; }}
        QLineEdit {{ min-height: 52px; padding: 0 14px; border: 2px solid #e1e9e4; border-radius: 16px; }}
        QLineEdit:focus {{ border-color: {GREEN}; }}
        QPushButton {{ min-height: 54px; padding: 0 22px; border-radius: 20px; border: none;
                      background: #e6f3ec; color: #0b5e42; font-weight: 600; }}
        QPushButton#main {{ background: {GREEN}; color: white; }}
        QPushButton#main:disabled {{ background: #e8efeb; color: #9aa8a1; border: none; }}
        QPushButton#link {{ border: none; min-height: 36px; padding: 0; color: #56675f;
                           font-weight: 400; font-size: 16px; }}
    """)

    class Lock(QDialog):
        def __init__(self):
            super().__init__()
            self.setWindowTitle(_t("OKULIX Terminal Kilidi"))
            self.setWindowIcon(QIcon.fromTheme("system-lock-screen"))
            self.setMinimumWidth(560)
            self.fails = 0
            lay = QVBoxLayout(self)
            lay.setContentsMargins(36, 30, 36, 26)
            lay.setSpacing(12)
            top = QHBoxLayout()
            logo = QLabel()
            pm = QPixmap("/usr/share/okulix/logo-green.png")
            if not pm.isNull():
                logo.setPixmap(pm.scaled(64, 64, Qt.AspectRatioMode.KeepAspectRatio,
                                         Qt.TransformationMode.SmoothTransformation))
            top.addWidget(logo)
            self.title = QLabel(_t("OKULIX Terminal Kilidi"))
            self.title.setObjectName("title")
            top.addWidget(self.title, 1)
            lay.addLayout(top)
            self.msg = QLabel()
            self.msg.setObjectName("msg")
            self.msg.setWordWrap(True)
            lay.addWidget(self.msg)
            self.pw1 = QLineEdit()
            self.pw1.setEchoMode(QLineEdit.EchoMode.Password)
            self.pw2 = QLineEdit()
            self.pw2.setEchoMode(QLineEdit.EchoMode.Password)
            self.pw2.setPlaceholderText(_t("Yeni şifre (tekrar)"))
            lay.addWidget(self.pw1)
            lay.addWidget(self.pw2)
            self.err = QLabel()
            self.err.setObjectName("err")
            self.err.setWordWrap(True)
            lay.addWidget(self.err)
            row = QHBoxLayout()
            cancel = QPushButton(_t("İptal"))
            cancel.clicked.connect(self.reject)
            self.ok = QPushButton()
            self.ok.setObjectName("main")
            self.ok.setDefault(True)
            self.ok.clicked.connect(self.submit)
            row.addWidget(cancel)
            row.addStretch(1)
            row.addWidget(self.ok)
            lay.addLayout(row)
            links = QHBoxLayout()
            self.change = QPushButton(_t("Şifreyi değiştir"))
            self.change.setObjectName("link")
            self.change.clicked.connect(lambda: self.set_mode("change"))
            self.forgot = QPushButton(_t("Şifremi unuttum"))
            self.forgot.setObjectName("link")
            self.forgot.clicked.connect(self.reset)
            links.addWidget(self.change)
            links.addStretch(1)
            links.addWidget(self.forgot)
            lay.addLayout(links)
            self.timer = QTimer(self)
            self.timer.timeout.connect(self.tick)
            self.wait = 0
            self.set_mode("unlock" if read_hash() else "setup")

        def set_mode(self, mode):
            self.mode = mode
            self.err.clear()
            self.pw1.clear()
            self.pw2.clear()
            self.pw2.setVisible(mode in ("setup", "change"))
            self.change.setVisible(mode == "unlock")
            self.forgot.setVisible(mode == "unlock")
            if mode == "unlock":
                self.msg.setText(_t("Terminal kilitli. Açmak için terminal şifresini girin."))
                self.pw1.setPlaceholderText(_t("Terminal şifresi"))
                self.ok.setText(_t("Kilidi aç"))
            elif mode == "setup":
                self.msg.setText(_t("Bu bilgisayarda henüz terminal şifresi yok. Öğrencilerin bilmediği, "
                                 "giriş şifrenizden <b>farklı</b> bir şifre belirleyin. "
                                 "Kaydederken yönetici şifresi sorulacak."))
                self.pw1.setPlaceholderText(_t("Yeni terminal şifresi"))
                self.ok.setText(_t("Kaydet ve aç"))
            else:
                self.msg.setText(_t("Önce şu anki terminal şifresini, sonra yeni şifreyi iki kez girin. "
                                 "Kaydederken yönetici şifresi sorulacak."))
                self.pw1.setPlaceholderText(_t("Şu anki terminal şifresi"))
                self.ok.setText(_t("Devam"))
                self.change_step = 0
            self.pw1.setFocus()

        def tick(self):
            self.wait -= 1
            if self.wait <= 0:
                self.timer.stop()
                self.ok.setEnabled(True)
                self.err.setText(_t("Yeniden deneyebilirsiniz."))
            else:
                self.err.setText(_t('Şifre yanlış. {0} saniye bekleyin.').format((self.wait)))

        def wrong(self):
            self.fails += 1
            self.wait = (3, 3, 10, 30, 60)[min(self.fails - 1, 4)]
            self.ok.setEnabled(False)
            self.pw1.clear()
            self.err.setText(_t('Şifre yanlış. {0} saniye bekleyin.').format((self.wait)))
            self.timer.start(1000)

        def new_pw_ok(self):
            a, b = self.pw1.text(), self.pw2.text()
            if len(a) < 4:
                self.err.setText(_t("Şifre en az 4 karakter olmalı."))
                return None
            if a != b:
                self.err.setText(_t("İki şifre aynı değil."))
                return None
            return a

        def submit(self):
            stored = read_hash()
            if self.mode == "unlock":
                if stored and check(self.pw1.text(), stored):
                    self.accept()
                else:
                    self.wrong()
            elif self.mode == "setup":
                pw = self.new_pw_ok()
                if pw and self.save(pw):
                    self.accept()
            elif self.mode == "change":
                if self.change_step == 0:
                    if stored and check(self.pw1.text(), stored):
                        self.change_step = 1
                        self.pw1.clear()
                        self.pw1.setPlaceholderText(_t("Yeni terminal şifresi"))
                        self.pw2.setVisible(True)
                        self.err.clear()
                    else:
                        self.wrong()
                else:
                    pw = self.new_pw_ok()
                    if pw and self.save(pw):
                        self.accept()

        def save(self, pw):
            self.err.setText(_t("Yönetici şifresi bekleniyor…"))
            QApplication.processEvents()
            if write_hash(make_hash(pw)):
                return True
            self.err.setText(_t("Şifre kaydedilemedi (yönetici şifresi girilmedi ya da yanlış).") if shutil.which("pkexec")
                             else _t("Şifre kaydedilemedi: yönetici aracı (pkexec) eksik. OKULIX'i güncelleyin."))
            return False

        def reset(self):
            self.err.setText(_t("Yönetici şifresi bekleniyor…"))
            QApplication.processEvents()
            if write_hash(None):
                self.set_mode("setup")
                self.err.setText(_t("Eski şifre silindi. Yeni bir terminal şifresi belirleyin."))
            else:
                self.err.setText(_t("Sıfırlanamadı (yönetici şifresi girilmedi ya da yanlış)."))

    dlg = Lock()
    if dlg.exec() == QDialog.DialogCode.Accepted:
        app.quit()
        open_terminal()
    return 1


if __name__ == "__main__":
    sys.exit(main())
