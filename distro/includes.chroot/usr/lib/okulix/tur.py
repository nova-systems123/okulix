#!/usr/bin/python3
# OKULIX Turu — a short, picture-based tour for teachers.
# Copyright (C) 2026 Rüzgar Cengiz
# SPDX-License-Identifier: GPL-3.0-or-later

import sys as _sys_; "/usr/lib/okulix" in _sys_.path or _sys_.path.insert(1, "/usr/lib/okulix")
from dil import _t  # OKULIX: Turkish / English  # noqa: E402
import os
import subprocess
import sys
import okulixtema

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon, QKeySequence, QPixmap, QShortcut
from PyQt6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QPushButton, QSizePolicy,
                             QStackedWidget, QVBoxLayout, QWidget)

GREEN = "#0f7a55"
PICS = "/usr/share/okulix/tur"
CONF = os.path.join(os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")), "okulix")
SEEN = os.path.join(CONF, "tur-goruldu")

PAGES = [
    (_t("OKULIX'e hoş geldiniz"), "/usr/share/okulix/logo-green.png",
     _t("Bu kısa tur, OKULIX'i birkaç dakikada tanımanızı sağlar.<br>"
     "İleri'ye dokunarak devam edin. Turu istediğiniz zaman menüden yeniden açabilirsiniz.")),
    (_t("Masaüstü"), "masaustu.jpg",
     _t("Alttaki çubukta en çok kullanılan uygulamalar var: <b>Akıllı Tahta</b>, <b>İnternet</b>, "
     "<b>Dosyalarım</b>, <b>Sunum</b> ve diğerleri.<br>Açmak için bir kez dokunmanız yeterli.")),
    (_t("Menü"), "menu.jpg",
     _t("Sol alttaki OKULIX simgesine dokunun. Tüm uygulamalar Türkçe adlarıyla burada.<br>"
     "Aradığınızı yazarak da bulabilirsiniz, örneğin “hesap” ya da “harita”.")),
    (_t("Akıllı Tahta"), "tahta.jpg",
     _t("Kalemle yazın, çizin; şekil, yazı ve resim ekleyin. Soldaki araç çubuğunu tutup istediğiniz yere taşıyın.<br>"
     "PDF açıp üstüne yazabilir, dersi kaydedip sonraki derste kaldığınız yerden devam edebilirsiniz.")),
    (_t("Dosyalarınız"), "dosyalar.jpg",
     _t("USB belleği takın; <b>Dosyalarım</b> açılır.<br>"
     "PowerPoint, Word, Excel, PDF, video ve resimler ek program gerekmeden açılır.")),
    (_t("Sınıf Araçları"), "araclar.jpg",
     _t("Büyük zamanlayıcı, kronometre, <b>rastgele öğrenci seçici</b> ve zar.<br>"
     "Sınıf listenizi bir kez yazın; OKULIX hatırlar.")),
    (_t("Ders Modu"), "/usr/share/icons/hicolor/256x256/apps/okulix-ders-modu.png",
     _t("Ders başlarken <b>Ders Modu</b>'na dokunun: ekran kararmaz, bildirim çıkmaz, "
     "Akıllı Tahta açılır.<br>Bitirmek için tekrar dokunun.")),
    (_t("İnternet"), "internet.jpg",
     _t("EBA, e-Okul, MEB ve YouTube başlangıç sayfasında ve yer imlerinde hazır.<br>"
     "Arama kutusuna yazıp Google'da arayabilirsiniz.")),
    (_t("Ekrana çizin, telefondan gönderin"), "ciz.jpg",
     _t("<b>Akıllı Tahta</b>'da ekran düğmesine dokunun, açık olan her şeyin üstüne kalemle çizin: PDF, video, "
     "Vikipedi… <b>Tahtaya dön</b> ile beyaz tahtaya geçin, <b>Bitir</b> ile çizim kalkar.<br>"
     "<b>Telefondan Gönder</b>: QR kodu telefonla okutun, fotoğraf ya da dosya tahtaya gelsin. "
     "<b>İnternetsiz Vikipedi</b> internet olmadan da açılır.")),
    (_t("Okul günü bitince"), "kapanma.jpg",
     _t("Akşam belirlenen saatte tahta kendini kapatır; 5 dakika önce uyarır.<br>"
     "Ders devam ediyorsa <b>İptal</b>'e dokunmanız yeterli.")),
    (_t("Okul saatleri"), "/usr/share/icons/hicolor/256x256/apps/okulix-okul-saatleri.png",
     _t("Okulunuzun <b>ders saatlerini</b> bir kez girin: tahta hangi derste olduğunuzu gösterir, "
     "zil saatinde haber verir.<br>Akşam kapanma ve sabah açılma saati de buradan ayarlanır "
     "(yönetici şifresi gerekir).")),
    (_t("Yardım her zaman yakın"), "/usr/share/okulix/logo-green.png",
     _t("Bir sorun olursa <b>Sorun Giderme</b> rehberine bakın.<br>"
     "Bize bir şey söylemek isterseniz <b>Geri Bildirim</b> uygulamasını kullanın.")),
]

STYLE = f"""
QWidget {{ font-size: 21px; background: #f4f7f5; color: #10241c; }}
QLabel#title {{ font-size: 38px; font-weight: 800; color: #0b5e42; }}
QLabel#pic {{ background: transparent; }}
QPushButton {{ min-height: 66px; min-width: 170px; padding: 4px 26px; border-radius: 20px;
              border: none; background: #e6f3ec; color: #0b5e42; font-weight: 600; }}
QPushButton:pressed {{ background: #d9efe4; }}
QPushButton#main {{ background: {GREEN}; color: white; }}
QPushButton#main:pressed {{ background: #0b5e42; }}
QPushButton#flat {{ border: none; background: transparent; color: #56675f; min-width: 0; }}
"""


def is_live():
    return os.path.exists("/run/live/medium") or "boot=live" in open("/proc/cmdline").read()


class Pic(QLabel):
    def __init__(self, path, max_side=None):
        super().__init__()
        self.setObjectName("pic")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.orig = QPixmap(path)
        self.max_side = max_side

    def resizeEvent(self, e):
        if not self.orig.isNull():
            w, h = self.width(), self.height()
            if self.max_side:
                w, h = min(w, self.max_side), min(h, self.max_side)
            self.setPixmap(self.orig.scaled(max(1, w), max(1, h), Qt.AspectRatioMode.KeepAspectRatio,
                                            Qt.TransformationMode.SmoothTransformation))
        super().resizeEvent(e)


class Page(QWidget):
    def __init__(self, title, pic, text, buttons=()):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(40, 0, 40, 0)
        lay.setSpacing(14)
        t = QLabel(title)
        t.setObjectName("title")
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(t)
        logo = pic.startswith("/")
        lay.addWidget(Pic(pic if logo else os.path.join(PICS, pic), 260 if logo else None), 1)
        body = QLabel(text)
        body.setWordWrap(True)
        body.setAlignment(Qt.AlignmentFlag.AlignCenter)
        body.setTextFormat(Qt.TextFormat.RichText)
        lay.addWidget(body)
        if buttons:
            row = QHBoxLayout()
            row.addStretch(1)
            for label, cmd in buttons:
                b = QPushButton(label)
                b.clicked.connect(lambda _=False, c=cmd: launch(c))
                row.addWidget(b)
            row.addStretch(1)
            lay.addLayout(row)


def launch(cmd):
    try:
        subprocess.Popen([cmd], start_new_session=True)
    except OSError:
        pass


class Tour(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(_t("OKULIX Turu"))
        self.setWindowIcon(QIcon.fromTheme("okulix-tur", QIcon("/usr/share/okulix/logo-green.png")))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 20, 20, 20)

        top = QHBoxLayout()
        top.addStretch(1)
        skip = QPushButton(_t("Turu kapat"))
        skip.setObjectName("flat")
        skip.clicked.connect(self.close)
        top.addWidget(skip)
        lay.addLayout(top)

        self.stack = QStackedWidget()
        page_buttons = {
            _t("Okul saatleri"): ((_t("Ders saatlerini ayarla"), "okulix-okul-saatleri"),),
            _t("Yardım her zaman yakın"): ((_t("Sorun Giderme"), "okulix-sorun-giderme"),
                                       (_t("Geri Bildirim"), "okulix-geri-bildirim")),
        }
        for p in PAGES:
            self.stack.addWidget(Page(*p, buttons=page_buttons.get(p[0], ())))
        lay.addWidget(self.stack, 1)

        self.dots = QLabel()
        self.dots.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.dots)

        nav = QHBoxLayout()
        self.back = QPushButton(_t("‹  Geri"))
        self.back.clicked.connect(lambda: self.go(-1))
        nav.addWidget(self.back)
        nav.addStretch(1)
        self.next = QPushButton(_t("İleri  ›"))
        self.next.setObjectName("main")
        self.next.clicked.connect(lambda: self.go(1))
        nav.addWidget(self.next)
        lay.addLayout(nav)
        self.update_nav()
        for key, step in (("Right", 1), ("Left", -1), ("PgDown", 1), ("PgUp", -1)):
            QShortcut(QKeySequence(key), self, activated=lambda s=step: self.go(s))
        QShortcut(QKeySequence("Esc"), self, activated=self.close)

    def go(self, step):
        i = self.stack.currentIndex() + step
        if i >= self.stack.count():
            self.close()
            return
        self.stack.setCurrentIndex(max(0, i))
        self.update_nav()

    def update_nav(self):
        i, n = self.stack.currentIndex(), self.stack.count()
        self.back.setVisible(i > 0)
        last = i == n - 1
        self.next.setText(_t("Başlayalım") if last else _t("İleri  ›"))
        self.dots.setText(" ".join(
            f"<span style='color:{GREEN if k == i else '#dfe6e2'}; font-size:26px'>●</span>"
            for k in range(n)))


def setup_pending():
    try:
        import json
        with open("/run/okulix-kilit/durum.json", encoding="utf-8") as f:
            return bool(json.load(f).get("kurulum"))
    except (OSError, ValueError):
        return False


def is_admin():
    import grp
    import pwd
    try:
        me = pwd.getpwuid(os.getuid())
        sudo = grp.getgrnam("sudo")
    except KeyError:
        return False
    return me.pw_name in sudo.gr_mem or me.pw_gid == sudo.gr_gid


def main():
    first = "--ilk-acilis" in sys.argv
    if first:
        if os.path.exists(SEEN) or is_live():
            return 0
        if setup_pending():
            return 0
        if is_admin():
            return 0
        os.makedirs(CONF, exist_ok=True)
        open(SEEN, "w").close()
    app = QApplication(sys.argv)
    app.setDesktopFileName("okulix-tur")
    okulixtema.uygula(app, STYLE)
    w = Tour()
    w.showMaximized()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
