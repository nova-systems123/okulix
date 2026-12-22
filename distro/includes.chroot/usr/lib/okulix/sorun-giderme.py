#!/usr/bin/python3
# OKULIX Sorun Giderme — a troubleshooting guide for teachers.
# Copyright (C) 2026 Rüzgar Cengiz
# SPDX-License-Identifier: GPL-3.0-or-later

import shutil
import subprocess
import sys
import okulixtema

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QPushButton, QScrollArea,
                             QVBoxLayout, QWidget)

GREEN = "#0f7a55"

PROBLEMS = [
    ("Ses gelmiyor", "audio-volume-muted", [
        "Sağ alttaki <b>hoparlör simgesine</b> dokunun; ses kapalıysa açın, çubuğu sağa çekin.",
        "Tahtanın ya da hoparlörün kendi ses düğmesini kontrol edin.",
        "Hoparlör kablo ile bağlıysa kablonun takılı olduğundan emin olun.",
        "Videonun kendisinin sessize alınmadığına bakın (oynatıcıdaki hoparlör simgesi).",
        "Hâlâ ses yoksa aşağıdaki düğmeyle ses ayarlarını açın ve doğru çıkışı seçin.",
    ], [("Ses ayarlarını aç", ["systemsettings", "kcm_pulseaudio"])]),

    ("Dokunmatik çalışmıyor", "input-touchscreen", [
        "Tahtanın USB dokunmatik kablosunun bilgisayara takılı olduğundan emin olun.",
        "Kabloyu çıkarıp 5 saniye bekleyin, yeniden takın.",
        "Dokunuş kayıyorsa: ekran ayarlarında doğru ekranın seçili olduğuna bakın.",
        "Hiçbiri olmazsa bilgisayarı yeniden başlatın.",
    ], [("Ekran ayarlarını aç", ["systemsettings", "kcm_kscreen"])]),

    ("İnternet yok", "network-wireless-disconnected", [
        "Sağ alttaki <b>ağ simgesine</b> dokunun. Kablosuz ağ listesinden okulun ağını seçin.",
        "Kablolu bağlantı kullanıyorsanız kablonun iki ucunun da takılı olduğuna bakın.",
        "Diğer cihazlarda internet var mı? Yoksa sorun okul ağındadır; BT sorumlusuna haber verin.",
        "Tarayıcıda bir site açılmıyorsa başka bir siteyi deneyin (örneğin eba.gov.tr).",
    ], [("Ağ ayarlarını aç", ["systemsettings", "kcm_networkmanagement"])]),

    ("Projeksiyonda görüntü yok", "video-display", [
        "Kablonun (HDMI) iki ucunun da takılı olduğundan emin olun.",
        "Projeksiyonun açık ve doğru girişte (HDMI 1, HDMI 2…) olduğuna bakın.",
        "Klavyede <b>Meta (Windows) + P</b> tuşlarına basın ve “Yansıt”ı seçin.",
        "Ya da aşağıdaki düğmeyle ekran ayarlarını açın.",
    ], [("Ekran ayarlarını aç", ["systemsettings", "kcm_kscreen"])]),

    ("USB bellek görünmüyor", "drive-removable-media-usb", [
        "Belleği çıkarıp birkaç saniye sonra başka bir USB girişine takın.",
        "Sağ alttaki bildirimde “Aç”a dokunun ya da <b>Dosyalarım</b>'ı açıp soldaki listeye bakın.",
        "Bellek başka bilgisayarda da açılmıyorsa bellek bozulmuş olabilir.",
        "Çıkarmadan önce Dosyalarım'da belleğin yanındaki <b>çıkar simgesine</b> dokunun.",
    ], [("Dosyalarım'ı aç", ["dolphin"])]),

    ("Bir program dondu", "dialog-warning", [
        "Biraz bekleyin; büyük dosyalar açılırken program birkaç saniye donabilir.",
        "Pencerenin sağ üstündeki <b>✕</b> ile kapatın; “Zorla kapat” sorulursa onaylayın.",
        "Kapanmıyorsa aşağıdaki düğmeyle Görev Yöneticisi'ni açın, programı seçip “Sonlandır”a dokunun.",
        "Hiçbir şey yanıt vermiyorsa bilgisayarı yeniden başlatın.",
    ], [("Görev Yöneticisi'ni aç", ["plasma-systemmonitor"])]),

    ("Ekran klavyesi çıkmıyor", "input-keyboard", [
        "Yazı yazılacak kutuya bir kez dokunun; klavye kendiliğinden açılmalıdır.",
        "Açılmazsa sağ alttaki <b>klavye simgesine</b> dokunun.",
        "Fiziksel klavye takılıysa ekran klavyesi gizlenebilir; çıkarıp yeniden deneyin.",
    ], [("Klavye ayarlarını aç", ["systemsettings", "kcm_virtualkeyboard"])]),

    ("Dosya açılmıyor", "document-open", [
        "Dosyaya <b>bir kez</b> dokunun (OKULIX'te tek dokunuş açar).",
        "PowerPoint dosyaları <b>Sunum</b>, Word dosyaları <b>Belge</b>, PDF'ler <b>PDF Okuyucu</b> ile açılır.",
        "Dosya hasar görmüş olabilir: başka bir bilgisayarda açılıyor mu, deneyin.",
        "Dosyaya sağ dokunup (ya da basılı tutup) “Birlikte aç”ı seçebilirsiniz.",
    ], []),

    ("Bilgisayar kendi kendine kapandı", "system-shutdown", [
        "OKULIX, okul günü bitince (öntanımlı 18:30) kendini kapatır ve 5 dakika önce uyarır.",
        "Ders devam ediyorsa uyarıdaki <b>İptal — bugün kapatma</b>'ya dokunun.",
        "Saati değiştirmek için BT sorumlusuna başvurun.",
        "Başka bir saatte kapandıysa elektrik kesintisi olabilir; Geri Bildirim ile bize yazın.",
    ], []),

    ("Yazılar çok küçük / büyük", "zoom-in", [
        "Aşağıdaki düğmeyle ekran ayarlarını açın.",
        "“Ölçek” değerini büyütün (örneğin %150) ve <b>Uygula</b>'ya dokunun.",
        "Tarayıcıda yalnızca sayfayı büyütmek için Ctrl ile + tuşlarını kullanın.",
    ], [("Ekran ayarlarını aç", ["systemsettings", "kcm_kscreen"])]),

    ("Ekran kararıyor / kilitleniyor", "preferences-desktop-screensaver", [
        "OKULIX prize takılıyken ekranı karartmaz ve kilitlemez.",
        "Ders sırasında kesin olsun istiyorsanız <b>Ders Modu</b>'na dokunun.",
        "Pil ile çalışan bir cihazdaysanız enerji ayarlarına bakın.",
    ], [("Ders Modu'nu aç", ["okulix-ders-modu"]),
        ("Enerji ayarlarını aç", ["systemsettings", "kcm_powerdevilprofilesconfig"])]),

    ("Hiçbiri işe yaramadı", "help-contents", [
        "Bilgisayarı yeniden başlatın: sol alttaki OKULIX simgesi → <b>Yeniden Başlat</b>. "
        "Çoğu sorun böyle çözülür.",
        "Sorun devam ederse <b>Geri Bildirim</b> ile bize yazın; ne olduğunu kısaca anlatın, "
        "mümkünse ekran görüntüsü ekleyin.",
        "Okulunuzun BT sorumlusuna da haber verebilirsiniz.",
    ], [("Geri Bildirim gönder", ["okulix-geri-bildirim"])]),
]

STYLE = f"""
QWidget {{ font-size: 20px; background: #f4f7f5; color: #10241c; }}
QLabel#title {{ font-size: 34px; font-weight: 800; color: #0b5e42; }}
QLabel#sub {{ color: #56675f; }}
QLabel#steps {{ background: white; border: none; border-radius: 22px; padding: 18px 22px; }}
QPushButton#topic {{ text-align: left; min-height: 60px; padding: 6px 16px; border-radius: 20px;
                    border: none; background: white; font-weight: 600; }}
QPushButton#topic:checked {{ background: {GREEN}; color: white; border-color: {GREEN}; }}
QPushButton#action {{ min-height: 62px; padding: 4px 26px; border-radius: 20px; border: 2px solid {GREEN};
                     background: {GREEN}; color: white; font-weight: 600; }}
QPushButton#action:pressed {{ background: #0b5e42; }}
QScrollArea {{ border: none; }}
"""


class Guide(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Sorun Giderme")
        self.setWindowIcon(QIcon.fromTheme("okulix-sorun-giderme", QIcon.fromTheme("help-browser")))
        root = QHBoxLayout(self)
        root.setContentsMargins(20, 20, 20, 20)
        root.setSpacing(20)

        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 8, 0)
        ll.setSpacing(8)
        head = QLabel("Ne oldu?")
        head.setObjectName("title")
        ll.addWidget(head)
        self.buttons = []
        for i, (text, icon, _, _) in enumerate(PROBLEMS):
            b = QPushButton("  " + text)
            b.setObjectName("topic")
            b.setIcon(QIcon.fromTheme(icon))
            b.setIconSize(b.iconSize() * 1.6)
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, k=i: self.show_problem(k))
            ll.addWidget(b)
            self.buttons.append(b)
        ll.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidget(left)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setMinimumWidth(470)
        root.addWidget(scroll, 4)

        right = QVBoxLayout()
        self.title = QLabel()
        self.title.setObjectName("title")
        self.title.setWordWrap(True)
        right.addWidget(self.title)
        sub = QLabel("Adımları sırayla deneyin. Çoğu sorun ilk iki adımda çözülür.")
        sub.setObjectName("sub")
        sub.setWordWrap(True)
        right.addWidget(sub)
        self.steps = QLabel()
        self.steps.setObjectName("steps")
        self.steps.setWordWrap(True)
        self.steps.setTextFormat(Qt.TextFormat.RichText)
        self.steps.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        right.addWidget(self.steps, 1)
        self.actions = QHBoxLayout()
        right.addLayout(self.actions)
        root.addLayout(right, 6)
        self.show_problem(0)

    def show_problem(self, k):
        text, _, steps, actions = PROBLEMS[k]
        for i, b in enumerate(self.buttons):
            b.setChecked(i == k)
        self.title.setText(text)
        self.steps.setText(
            "<ol style='margin-left:-10px'>" +
            "".join(f"<li style='margin-bottom:14px'>{s}</li>" for s in steps) + "</ol>")
        while self.actions.count():
            w = self.actions.takeAt(0).widget()
            if w:
                w.deleteLater()
        for label, cmd in actions:
            if not shutil.which(cmd[0]):
                continue
            b = QPushButton(label)
            b.setObjectName("action")
            b.clicked.connect(lambda _=False, c=cmd: subprocess.Popen(c, start_new_session=True))
            self.actions.addWidget(b)
        self.actions.addStretch(1)


def main():
    app = QApplication(sys.argv)
    app.setDesktopFileName("okulix-sorun-giderme")
    okulixtema.uygula(app, STYLE)
    w = Guide()
    g = app.primaryScreen().availableGeometry()
    if g.width() < 1400 or g.height() < 900:
        w.showMaximized()
    else:
        w.resize(1240, 820)
        w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
