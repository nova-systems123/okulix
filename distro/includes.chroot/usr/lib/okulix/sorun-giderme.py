#!/usr/bin/python3
# OKULIX Sorun Giderme — a troubleshooting guide for teachers.
# Copyright (C) 2026 Rüzgar Cengiz
# SPDX-License-Identifier: GPL-3.0-or-later

import sys as _sys_; "/usr/lib/okulix" in _sys_.path or _sys_.path.insert(1, "/usr/lib/okulix")
from dil import _t  # OKULIX: Turkish / English  # noqa: E402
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
    (_t("Ses gelmiyor"), "audio-volume-muted", [
        _t("Sağ alttaki <b>hoparlör simgesine</b> dokunun; ses kapalıysa açın, çubuğu sağa çekin."),
        _t("Tahtanın ya da hoparlörün kendi ses düğmesini kontrol edin."),
        _t("Hoparlör kablo ile bağlıysa kablonun takılı olduğundan emin olun."),
        _t("Videonun kendisinin sessize alınmadığına bakın (oynatıcıdaki hoparlör simgesi)."),
        _t("Hâlâ ses yoksa aşağıdaki düğmeyle ses ayarlarını açın ve doğru çıkışı seçin."),
    ], [(_t("Ses ayarlarını aç"), ["systemsettings", "kcm_pulseaudio"])]),

    (_t("Dokunmatik çalışmıyor"), "input-touchscreen", [
        _t("Tahtanın USB dokunmatik kablosunun bilgisayara takılı olduğundan emin olun."),
        _t("Kabloyu çıkarıp 5 saniye bekleyin, yeniden takın."),
        _t("Dokunuş kayıyorsa: ekran ayarlarında doğru ekranın seçili olduğuna bakın."),
        _t("Hiçbiri olmazsa bilgisayarı yeniden başlatın."),
    ], [(_t("Ekran ayarlarını aç"), ["systemsettings", "kcm_kscreen"])]),

    (_t("İnternet yok"), "network-wireless-disconnected", [
        _t("Sağ alttaki <b>ağ simgesine</b> dokunun. Kablosuz ağ listesinden okulun ağını seçin."),
        _t("Kablolu bağlantı kullanıyorsanız kablonun iki ucunun da takılı olduğuna bakın."),
        _t("Diğer cihazlarda internet var mı? Yoksa sorun okul ağındadır; BT sorumlusuna haber verin."),
        _t("Tarayıcıda bir site açılmıyorsa başka bir siteyi deneyin (örneğin eba.gov.tr)."),
    ], [(_t("Ağ ayarlarını aç"), ["systemsettings", "kcm_networkmanagement"])]),

    (_t("Projeksiyonda görüntü yok"), "video-display", [
        _t("Kablonun (HDMI) iki ucunun da takılı olduğundan emin olun."),
        _t("Projeksiyonun açık ve doğru girişte (HDMI 1, HDMI 2…) olduğuna bakın."),
        _t("Klavyede <b>Meta (Windows) + P</b> tuşlarına basın ve “Yansıt”ı seçin."),
        _t("Ya da aşağıdaki düğmeyle ekran ayarlarını açın."),
    ], [(_t("Ekran ayarlarını aç"), ["systemsettings", "kcm_kscreen"])]),

    (_t("USB bellek görünmüyor"), "drive-removable-media-usb", [
        _t("Belleği çıkarıp birkaç saniye sonra başka bir USB girişine takın."),
        _t("Sağ alttaki bildirimde “Aç”a dokunun ya da <b>Dosyalarım</b>'ı açıp soldaki listeye bakın."),
        _t("Bellek başka bilgisayarda da açılmıyorsa bellek bozulmuş olabilir."),
        _t("Çıkarmadan önce Dosyalarım'da belleğin yanındaki <b>çıkar simgesine</b> dokunun."),
    ], [(_t("Dosyalarım'ı aç"), ["dolphin"])]),

    (_t("Bir program dondu"), "dialog-warning", [
        _t("Biraz bekleyin; büyük dosyalar açılırken program birkaç saniye donabilir."),
        _t("Pencerenin sağ üstündeki <b>✕</b> ile kapatın; “Zorla kapat” sorulursa onaylayın."),
        _t("Kapanmıyorsa aşağıdaki düğmeyle Görev Yöneticisi'ni açın, programı seçip “Sonlandır”a dokunun."),
        _t("Hiçbir şey yanıt vermiyorsa bilgisayarı yeniden başlatın."),
    ], [(_t("Görev Yöneticisi'ni aç"), ["plasma-systemmonitor"])]),

    (_t("Ekran klavyesi çıkmıyor"), "input-keyboard", [
        _t("Yazı yazılacak kutuya bir kez dokunun; klavye kendiliğinden açılmalıdır."),
        _t("Açılmazsa sağ alttaki <b>klavye simgesine</b> dokunun."),
        _t("Fiziksel klavye takılıysa ekran klavyesi gizlenebilir; çıkarıp yeniden deneyin."),
    ], [(_t("Klavye ayarlarını aç"), ["systemsettings", "kcm_virtualkeyboard"])]),

    (_t("Dosya açılmıyor"), "document-open", [
        _t("Dosyaya <b>bir kez</b> dokunun (OKULIX'te tek dokunuş açar)."),
        _t("PowerPoint dosyaları <b>Sunum</b>, Word dosyaları <b>Belge</b>, PDF'ler <b>PDF Okuyucu</b> ile açılır."),
        _t("Dosya hasar görmüş olabilir: başka bir bilgisayarda açılıyor mu, deneyin."),
        _t("Dosyaya sağ dokunup (ya da basılı tutup) “Birlikte aç”ı seçebilirsiniz."),
    ], []),

    (_t("Bilgisayar kendi kendine kapandı"), "system-shutdown", [
        _t("OKULIX, okul günü bitince (öntanımlı 18:30) kendini kapatır ve 5 dakika önce uyarır."),
        _t("Ders devam ediyorsa uyarıdaki <b>İptal — bugün kapatma</b>'ya dokunun."),
        _t("Saati değiştirmek için BT sorumlusuna başvurun."),
        _t("Başka bir saatte kapandıysa elektrik kesintisi olabilir; Geri Bildirim ile bize yazın."),
    ], []),

    (_t("Yazılar çok küçük / büyük"), "zoom-in", [
        _t("Aşağıdaki düğmeyle ekran ayarlarını açın."),
        _t("“Ölçek” değerini büyütün (örneğin %150) ve <b>Uygula</b>'ya dokunun."),
        _t("Tarayıcıda yalnızca sayfayı büyütmek için Ctrl ile + tuşlarını kullanın."),
    ], [(_t("Ekran ayarlarını aç"), ["systemsettings", "kcm_kscreen"])]),

    (_t("Ekran kararıyor / kilitleniyor"), "preferences-desktop-screensaver", [
        _t("OKULIX prize takılıyken ekranı karartmaz ve kilitlemez."),
        _t("Ders sırasında kesin olsun istiyorsanız <b>Ders Modu</b>'na dokunun."),
        _t("Pil ile çalışan bir cihazdaysanız enerji ayarlarına bakın."),
    ], [(_t("Ders Modu'nu aç"), ["okulix-ders-modu"]),
        (_t("Enerji ayarlarını aç"), ["systemsettings", "kcm_powerdevilprofilesconfig"])]),

    (_t("Hiçbiri işe yaramadı"), "help-contents", [
        _t("Bilgisayarı yeniden başlatın: sol alttaki OKULIX simgesi → <b>Yeniden Başlat</b>. "
        "Çoğu sorun böyle çözülür."),
        _t("Sorun devam ederse <b>Geri Bildirim</b> ile bize yazın; ne olduğunu kısaca anlatın, "
        "mümkünse ekran görüntüsü ekleyin."),
        _t("Okulunuzun BT sorumlusuna da haber verebilirsiniz."),
    ], [(_t("Geri Bildirim gönder"), ["okulix-geri-bildirim"])]),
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
        self.setWindowTitle(_t("Sorun Giderme"))
        self.setWindowIcon(QIcon.fromTheme("okulix-sorun-giderme", QIcon.fromTheme("help-browser")))
        root = QHBoxLayout(self)
        root.setContentsMargins(20, 20, 20, 20)
        root.setSpacing(20)

        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 8, 0)
        ll.setSpacing(8)
        head = QLabel(_t("Ne oldu?"))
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
        sub = QLabel(_t("Adımları sırayla deneyin. Çoğu sorun ilk iki adımda çözülür."))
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
