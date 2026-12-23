#!/usr/bin/python3
# OKULIX first-boot setup (admin session, full screen, cannot be skipped). Runs from autostart with --gerekirse: only for admins, and only while the board has no school code or no fewer than two teacher
# Copyright (C) 2026 Rüzgar Cengiz
# SPDX-License-Identifier: GPL-3.0-or-later

import sys as _sys_; "/usr/lib/okulix" in _sys_.path or _sys_.path.insert(1, "/usr/lib/okulix")
from dil import _t  # OKULIX: Turkish / English  # noqa: E402
import grp
import json
import os
import secrets
import subprocess
import sys
import okulixtema

from PyQt6.QtCore import QEventLoop, QProcess, QSize, Qt, QTimer, QUrl
from PyQt6.QtGui import QFont, QIcon, QPixmap
from PyQt6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QFileDialog, QGridLayout, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit,
                             QPushButton, QScrollArea, QStackedWidget, QToolButton, QVBoxLayout, QWidget,
                             QInputDialog, QMessageBox)

HELPER = "/usr/lib/okulix/kilit-yaz"
GREEN = "#0f7a55"
MIN_TEACHERS = 0
LIDER = os.path.isdir("/usr/share/ahenk")


def status():
    try:
        with open("/run/okulix-kilit/durum.json", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def is_live():
    try:
        return os.path.exists("/run/live/medium") or "boot=live" in open("/proc/cmdline").read()
    except OSError:
        return False


def needed():
    if is_live():
        return False
    try:
        if os.environ.get("USER", "") not in grp.getgrnam("sudo").gr_mem:
            return False
        with open("/run/okulix-kilit/durum.json", encoding="utf-8") as f:
            return bool(json.load(f).get("kurulum"))
    except (OSError, ValueError, KeyError):
        return False


def new_code():
    abc = "ABCDEFGHJKLMNPRSTUVYZ23456789"
    return "-".join("".join(secrets.choice(abc) for _ in range(4)) for _ in range(2))


def cikarilabilir_baglar():
    try:
        r = subprocess.run(["lsblk", "-J", "-o", "PATH,RM,HOTPLUG,TYPE,FSTYPE,MOUNTPOINT"],
                           capture_output=True, text=True, timeout=10)
        aygitlar = json.loads(r.stdout or "{}").get("blockdevices") or []
    except (OSError, subprocess.SubprocessError, ValueError):
        return []

    def hepsi(l):
        for a in l:
            yield a
            yield from hepsi(a.get("children") or [])
    yerler = []
    for a in hepsi(aygitlar):
        if not (a.get("rm") or a.get("hotplug")) or not a.get("fstype") or a.get("type") not in ("part", "rom", "disk"):
            continue
        if a.get("fstype") in ("swap", "crypto_LUKS", "LVM2_member"):
            continue
        yer = a.get("mountpoint")
        if not yer:
            try:
                subprocess.run(["udisksctl", "mount", "-b", a["path"], "--no-user-interaction"],
                               capture_output=True, text=True, timeout=20)
                yer = subprocess.run(["lsblk", "-no", "MOUNTPOINT", a["path"]], capture_output=True, text=True,
                                     timeout=5).stdout.strip()
            except (OSError, subprocess.SubprocessError):
                yer = ""
        if yer and yer != "/" and not yer.startswith(("/boot", "/run/live", "/usr/lib/live")):
            yerler.append(yer)
    return yerler

class Stack(QStackedWidget):
    def sizeHint(self):
        return self.currentWidget().sizeHint() if self.currentWidget() else super().sizeHint()

    def minimumSizeHint(self):
        return self.currentWidget().minimumSizeHint() if self.currentWidget() else super().minimumSizeHint()

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        c = self.currentWidget()
        return c.heightForWidth(w) if c and c.hasHeightForWidth() else (c.sizeHint().height() if c else 0)


class Page(QWidget):
    def __init__(self, title, text=""):
        super().__init__()
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(16)
        t = QLabel(title)
        t.setStyleSheet("font-size: 34px; font-weight: 800; color: #10241c;")
        self.lay.addWidget(t)
        if text:
            d = QLabel(text)
            d.setWordWrap(True)
            d.setStyleSheet("font-size: 19px; color: #3a4a43;")
            self.lay.addWidget(d)


class Wizard(QWidget):
    def __init__(self):
        self.oto = os.path.exists("/etc/sddm.conf.d/90-okulix-ilk-kurulum.conf")
        super().__init__()
        self.setWindowTitle(_t("OKULIX Kurulum"))
        self.setStyleSheet(f"""
            QWidget {{ background: #f4f7f5; font-family: 'Noto Sans'; }}
            QLineEdit {{ background: white; border: 2px solid #e1e9e4; border-radius: 16px; padding: 8px 14px;
                         font-size: 20px; min-width: 420px; min-height: 34px; }}
            QLineEdit:focus {{ border-color: {GREEN}; }}
            QLabel {{ font-size: 18px; }}
            QPushButton {{ font-size: 19px; font-weight: 700; padding: 14px 30px; border-radius: 20px;
                           background: #e6f3ec; border: none; color: #0b5e42; }}
            QPushButton#ana {{ background: {GREEN}; color: white; border: none; }}
            QPushButton:disabled, QPushButton#ana:disabled {{ background: #dfe6e2; color: white; border: none; }}
            QCheckBox {{ font-size: 19px; }}
        """)
        outer = QHBoxLayout(self)
        outer.addStretch(1)
        col = QWidget()
        scr = QApplication.primaryScreen()
        self.colw = min(900, (scr.availableGeometry().width() if scr else 1280) - 120)
        col.setFixedWidth(self.colw)
        mid = QVBoxLayout(col)
        outer.addWidget(col)
        outer.addStretch(1)
        mid.setContentsMargins(0, 14, 0, 14)
        logo = QLabel()
        logo.setPixmap(QPixmap("/usr/share/okulix/logo-green.png").scaled(84, 84, Qt.AspectRatioMode.KeepAspectRatio,
                                                                          Qt.TransformationMode.SmoothTransformation))
        mid.addWidget(logo)
        self.stack = Stack()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(self.stack)
        mid.addWidget(scroll, 1)
        self.scroll = scroll
        self.err = QLabel("")
        self.err.setStyleSheet("color: #c0392b; font-size: 18px; font-weight: 700;")
        self.err.setWordWrap(True)
        mid.addWidget(self.err)
        row = QHBoxLayout()
        self.steps = QLabel("")
        self.steps.setStyleSheet("color: #56675f;")
        row.addWidget(self.steps)
        row.addStretch(1)
        self.back = QPushButton(_t("‹ Geri"))
        self.back.clicked.connect(lambda: self.go(self.stack.currentIndex() - 1))
        self.next = QPushButton(_t("Devam ›"))
        self.next.setObjectName("ana")
        self.next.clicked.connect(self.forward)
        row.addWidget(self.back)
        row.addWidget(self.next)
        mid.addLayout(row)

        p = Page(_t("OKULIX'e hoş geldiniz"),
                 _t("Bu tahtayı birkaç adımda hazırlayalım: okul bilgileri, isterseniz öğretmen hesapları "
                 "ve İnternetsiz Vikipedi. Kurulumu ister BT sorumlusu ister bir öğretmen yapsın; "
                 "kurulum bitmeden öğretmenler giriş yapamaz."))
        p.lay.addStretch(1)
        self.stack.addWidget(p)

        p = Page(_t("Okul"), _t("Okul kodu, okuldaki bütün OKULIX tahtalarında aynı olmalı. Öğretmenler OKULIX Öğretmen "
                         "uygulamasında hesap açarken bu kodu yazar. Okulunuzda kod yoksa yeni bir tane oluşturun."))
        f = QFormLayout()
        f.setSpacing(12)
        self.okul, self.sinif, self.kod = QLineEdit(), QLineEdit(), QLineEdit()
        self.okul.setPlaceholderText(_t("ör. Atatürk Ortaokulu"))
        try:
            with open("/etc/okulix/okul-varsayilan.conf", encoding="utf-8") as vf:
                for satir in vf:
                    if satir.startswith("okul_adi=") and satir.split("=", 1)[1].strip():
                        self.okul.setText(satir.split("=", 1)[1].strip())
        except OSError:
            pass
        self.sinif.setPlaceholderText(_t("ör. 7-A"))
        kr = QHBoxLayout()
        kr.addWidget(self.kod)
        gen = QPushButton(_t("Yeni kod oluştur"))
        gen.clicked.connect(lambda: self.kod.setText(new_code()))
        kr.addWidget(gen)
        f.addRow(_t("Okul adı:"), self.okul)
        f.addRow(_t("Sınıf:"), self.sinif)
        f.addRow(_t("Okul kodu:"), kr)
        p.lay.addLayout(f)
        dosya_not = QLabel(_t("Okuldaki başka bir OKULIX tahtasından <b>okul dosyası</b> (.okulix) getirdiyseniz, "
                           "önce <b>sınıfı</b> yazın, sonra dosyayı seçin: okul bilgileri, ders saatleri, görünüm ve "
                           "öğretmenler kendiliğinden dolar."))
        dosya_not.setWordWrap(True)
        dosya_not.setStyleSheet("color: #5a6b63;")
        p.lay.addWidget(dosya_not)
        dosya_b = QPushButton(_t("📁  Okul dosyasıyla kur"))
        dosya_b.clicked.connect(self.okul_dosyasi)
        p.lay.addWidget(dosya_b, 0, Qt.AlignmentFlag.AlignLeft)
        p.lay.addStretch(1)
        self.stack.addWidget(p)

        p = Page(_t("Öğretmen hesapları"),
                 _t("Burada öğretmen hesabı açmak <b>zorunlu değil</b>. Öğretmenler OKULIX Öğretmen uygulamasıyla kilit "
                 "ekranındaki QR kodu okutunca hesapları kendiliğinden açılır. Telefonu olmayan öğretmen için "
                 "buradan PIN'li hesap açabilirsiniz."))
        self.count = QLabel("")
        self.count.setStyleSheet(f"font-weight: 800; color: {GREEN}; font-size: 17px;")
        p.lay.addWidget(self.count)
        self.added = QLabel("")
        self.added.setWordWrap(True)
        p.lay.addWidget(self.added)
        self.form = QWidget()
        f = QFormLayout(self.form)
        f.setContentsMargins(0, 0, 0, 0)
        f.setSpacing(8)
        self.ad, self.hitap = QLineEdit(), QLineEdit()
        self.ad.setPlaceholderText(_t("ör. Mehmet Demir"))
        self.hitap.setPlaceholderText(_t("ör. Mehmet Bey"))
        f.addRow(_t("Ad soyad:"), self.ad)
        f.addRow(_t("Nasıl hitap edilsin?"), self.hitap)
        pin_note = QLabel(_t("Kullanıcı adı ve şifre yok: tahta her öğretmene <b>6 haneli bir PIN</b> verir. "
                          "Öğretmen tahtayı bu PIN'le (ya da telefonuyla) açar; tahta kim olduğunu PIN'den anlar."))
        pin_note.setWordWrap(True)
        pin_note.setStyleSheet("color: #5a6b63;")
        f.addRow(pin_note)
        self.add_btn = QPushButton(_t("+ Öğretmeni ekle"))
        self.add_btn.setObjectName("ana")
        self.add_btn.clicked.connect(self.add_teacher)
        self.hitap.returnPressed.connect(self.add_teacher)
        f.addRow("", self.add_btn)
        p.lay.addWidget(self.form)
        self.mp = QFrame()
        self.mp.setStyleSheet("QFrame { background: white; border-radius: 18px; }")
        ml = QVBoxLayout(self.mp)
        ml.setContentsMargins(24, 18, 24, 18)
        self.mp_who = QLabel("")
        self.mp_who.setWordWrap(True)
        ml.addWidget(self.mp_who)
        self.pin = QLabel("")
        self.pin.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.pin.setStyleSheet(f"font-family: 'Noto Sans Mono'; font-size: 52px; font-weight: 800; color: {GREEN};"
                               "letter-spacing: 6px;")
        self.pin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ml.addWidget(self.pin)
        self.master_lbl = QLabel(_t("Ana şifre (PIN'ini unutursa yenisini bununla alır):"))
        self.master_lbl.setStyleSheet("color: #5a6b63;")
        ml.addWidget(self.master_lbl)
        self.master = QLabel("")
        self.master.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.master.setStyleSheet(f"font-family: 'Noto Sans Mono'; font-size: 30px; font-weight: 800; color: {GREEN};")
        self.master.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ml.addWidget(self.master)
        self.yazdim = QCheckBox(_t("Öğretmen PIN'in fotoğrafını çekti"))
        self.yazdim.toggled.connect(self.master_done)
        ml.addWidget(self.yazdim)
        self.mp.hide()
        p.lay.addWidget(self.mp)
        p.lay.addStretch(1)
        self.stack.addWidget(p)

        p = Page(_t("İnternetsiz Vikipedi"), _t("Türkçe Vikipedi'yi bu tahtaya indirirseniz internet olmadan da açılır. "
                                         "1,6 GB ile 8,3 GB arasında paket seçenekleri var; indirme arka planda "
                                         "sürer. İsterseniz daha sonra menüden de indirebilirsiniz."))
        vr = QHBoxLayout()
        self.viki = QPushButton(_t("Şimdi indir"))
        self.viki.setObjectName("ana")
        self.viki.clicked.connect(self.vikipedi)
        vr.addWidget(self.viki)
        vr.addStretch(1)
        p.lay.addLayout(vr)
        self.viki_note = QLabel("")
        self.viki_note.setStyleSheet(f"color: {GREEN}; font-weight: 700;")
        p.lay.addWidget(self.viki_note)
        p.lay.addStretch(1)
        self.stack.addWidget(p)

        p = Page(_t("Görünüm"), _t("Tahtanın görünüşünü seçin. Bu seçim tahtadaki <b>bütün öğretmen hesaplarına</b> "
                            "uygulanır; emin değilseniz olduğu gibi bırakın."))
        sec = QLabel("Panel")
        sec.setStyleSheet("font-size: 21px; font-weight: 800; color: #10241c;")
        p.lay.addWidget(sec)
        self.panel_grp = QButtonGroup(self)
        pr = QHBoxLayout()
        pr.setSpacing(18)
        for key, label in (("koyu", _t("Koyu · varsayılan")), ("acik", _t("Açık"))):
            b = QToolButton()
            b.setText(label)
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            b.setSizePolicy(b.sizePolicy().horizontalPolicy().Expanding, b.sizePolicy().verticalPolicy())
            b.setCheckable(True)
            b.setObjectName("secim")
            b.setProperty("anahtar", key)
            img = QPixmap(f"/usr/share/okulix/gorunum/{key}.png")
            if not img.isNull():
                b.setIcon(QIcon(img))
                iw = max(200, min(380, (self.colw - 100) // 2))
                b.setIconSize(QSize(iw, iw * 5 // 8))
            b.setStyleSheet("QToolButton#secim { background: white; border: 4px solid #e1e9e4; border-radius: 24px;"
                            " padding: 14px; color: #10241c; font-size: 20px; font-weight: 700; min-height: 80px; }"
                            f" QToolButton#secim:checked {{ border-color: {GREEN}; color: {GREEN}; }}")
            self.panel_grp.addButton(b)
            pr.addWidget(b, 1)
            if key == "koyu":
                b.setChecked(True)
        p.lay.addLayout(pr)
        sec = QLabel(_t("Renk"))
        sec.setStyleSheet("font-size: 21px; font-weight: 800; color: #10241c; margin-top: 8px;")
        p.lay.addWidget(sec)
        self.renk_grp = QButtonGroup(self)
        rr = QHBoxLayout()
        rr.setSpacing(8)
        for key, (label, rgb) in okulixtema.RENKLER.items():
            hx = "rgb(%d,%d,%d)" % rgb
            b = QPushButton(label)
            b.setCheckable(True)
            b.setObjectName("renk")
            b.setProperty("anahtar", key)
            b.setStyleSheet(f"QPushButton#renk {{ background: {hx}; color: white; border: 4px solid {hx};"
                            " border-radius: 24px; min-height: 64px; padding: 0 6px; font-size: 19px; }"
                            " QPushButton#renk:checked { border: 4px solid #10201a; }")
            self.renk_grp.addButton(b)
            rr.addWidget(b, 1)
            if key == "yesil":
                b.setChecked(True)
        p.lay.addLayout(rr)
        note = QLabel(_t("Sonradan yönetici, menüdeki Kilit Ayarları → Görünüm'den değiştirebilir."))
        note.setStyleSheet("color: #56675f; font-size: 16px;")
        p.lay.addWidget(note)
        p.lay.addStretch(1)
        self.stack.addWidget(p)

        p = Page(_t("MEB / Lider (isteğe bağlı)"),
                 _t("Okulunuzun tahtaları MEB'in <b>Lider</b> sistemiyle yönetiliyorsa bu tahtayı da bağlayabilirsiniz. "
                 "Sunucu adresini, kullanıcı adını ve şifreyi <b>okulun bilişim yöneticisi</b> verir. "
                 "Bilmiyorsanız bu adımı atlayın; sonradan Kilit Ayarları'ndan da bağlanabilir."))
        self.lider_ac = QCheckBox(_t("Bu tahtayı okulun Lider sunucusuna bağla"))
        p.lay.addWidget(self.lider_ac)
        self.lider_form = QWidget()
        lf = QFormLayout(self.lider_form)
        lf.setSpacing(12)
        lf.setContentsMargins(0, 0, 0, 0)
        self.lider_sunucu, self.lider_kul, self.lider_sifre = QLineEdit(), QLineEdit(), QLineEdit()
        self.lider_sunucu.setPlaceholderText(_t("ör. lider.ilce.meb.gov.tr"))
        self.lider_sifre.setEchoMode(QLineEdit.EchoMode.Password)
        lf.addRow(_t("Sunucu:"), self.lider_sunucu)
        lf.addRow(_t("Kullanıcı adı:"), self.lider_kul)
        lf.addRow(_t("Şifre:"), self.lider_sifre)
        p.lay.addWidget(self.lider_form)
        lnot = QLabel(_t("Bağlanınca tahta kendini Lider'e <b>OKULIX</b> olarak bildirir. Ekranın altındaki panelde her zaman "
                      "bir <b>“MEB Lider” işareti</b> görünür; tahtanın uzaktan yönetildiğini herkes bilir. "
                      "Öğretmen hesaplarına ve PIN girişine dokunulmaz."))
        lnot.setWordWrap(True)
        lnot.setStyleSheet("color: #56675f; font-size: 16px;")
        p.lay.addWidget(lnot)
        self.lider_form.setEnabled(False)
        self.lider_ac.toggled.connect(self.lider_form.setEnabled)
        self.lider_ac.toggled.connect(lambda _: self.update_buttons())
        p.lay.addStretch(1)
        self.lider_page = p
        if LIDER:
            self.stack.addWidget(p)
        self.lider_i = 5 if LIDER else -1

        p = Page(_t("Hazır!"), _t("Tahta kullanıma hazır. “Bitir”e dokununca giriş ekranına dönülür; öğretmenler QR kodu "
                           "telefonun kamerasıyla okutarak ya da “Telefonum yok” ile giriş yapar.<br><br>"
                           "Okul bilgilerini ve öğretmenleri sonradan menüdeki <b>Kilit Ayarları</b>'ndan "
                           "değiştirebilirsiniz."))
        p.lay.addStretch(1)
        self.stack.addWidget(p)

        self.done_setup = False
        self.pending = False
        self.names = []
        st = status()
        self.school_saved = bool(st.get("okul_var"))
        self.n = int(st.get("ogretmen_sayisi") or 0)
        self.refresh_teachers()
        self.go(2 if self.school_saved else 0)

    def go(self, i):
        i = max(0, min(i, self.stack.count() - 1))
        self.stack.setCurrentIndex(i)
        self.stack.updateGeometry()
        self.err.setText("")
        self.update_buttons()

    def update_buttons(self):
        i = self.stack.currentIndex()
        self.steps.setText(_t('Adım {0} / {1}').format((i + 1), (self.stack.count())))
        self.back.setVisible(i == 1 or (i == 2 and not self.school_saved))
        last = i == self.stack.count() - 1
        self.next.setText(_t("Bitir") if last else (_t("Sonra ›") if i == 3 else
                          ((_t("Bağlan ›") if self.lider_ac.isChecked() else _t("Atla ›")) if i == self.lider_i else _t("Devam ›"))))
        self.next.setEnabled(not (i == 2 and (self.n < MIN_TEACHERS or self.pending)))

    def forward(self):
        i = self.stack.currentIndex()
        if i == 1:
            if not self.okul.text().strip():
                return self.err.setText(_t("Okul adını yazın."))
            if len(self.kod.text().replace("-", "").replace(" ", "")) < 6:
                return self.err.setText(_t("Okul kodu en az 6 karakter olmalı (ya da “Yeni kod oluştur”a dokunun)."))
        if i == 2 and self.n < MIN_TEACHERS:
            return self.err.setText(_t('En az {0} öğretmen hesabı açın.').format((MIN_TEACHERS)))
        if i == 4 and not self.save_look():
            return
        if i == self.lider_i and self.lider_ac.isChecked() and not self.lider_baglan():
            return
        if i == self.stack.count() - 1:
            self.done_setup = True
            if self.oto:
                self.yetkili("ilk-bitti", {})
                QApplication.quit()
                return
            subprocess.Popen(["qdbus6", "org.kde.Shutdown", "/Shutdown", "logout"])
            QApplication.quit()
            return
        self.go(i + 1)

    def save_look(self):
        d = {"panel": self.panel_grp.checkedButton().property("anahtar"),
             "renk": self.renk_grp.checkedButton().property("anahtar")}
        try:
            r = self.yetkili("gorunum", d)
        except OSError:
            r = None
        if r is None or r.returncode != 0:
            self.err.setText(_t("Görünüm kaydedilemedi (yönetici şifresi girilmedi ya da yanlış). Tekrar deneyin."))
            return False
        subprocess.Popen(["/usr/lib/okulix/gorunum-uygula"], start_new_session=True)
        return True

    def refresh_teachers(self):
        left = max(0, MIN_TEACHERS - self.n)
        self.count.setText(_t('Açılan öğretmen hesabı: {0}').format((self.n)) + (_t(' · en az {0} tane daha').format((left)) if left else (" ✓" if self.n else _t(" · isteğe bağlı"))))
        self.added.setText("".join(f"✓ {n}<br>" for n in self.names))
        self.added.setVisible(bool(self.names))
        self.update_buttons()

    def add_teacher(self):
        if self.pending:
            return
        t = {"ad": self.ad.text().strip(), "hitap": self.hitap.text().strip()}
        if not t["ad"]:
            self.ad.setFocus()
            return self.err.setText(_t("Öğretmenin adını soyadını yazın."))
        if self.school_saved:
            cmd, d = "ogretmen-ekle", t
        else:
            cmd = "kurulum"
            d = {"okul_adi": self.okul.text().strip(), "sinif": self.sinif.text().strip(),
                 "okul_kodu": self.kod.text().strip(), "ogretmen": t}
        r = self.yetkili(cmd, d)
        try:
            out = json.loads(r.stdout or "{}")
        except ValueError:
            out = {}
        if r.returncode != 0 or not out.get("ana") or not out.get("pin"):
            return self.err.setText(out.get("hata") or _t("Kaydedilemedi (yönetici şifresi gerekli)."))
        self.err.setText("")
        self.school_saved = True
        self.n += 1
        self.names.append(t["ad"])
        for w in (self.ad, self.hitap):
            w.clear()
        self.mp_who.setText(_t('<b>{0}</b> için PIN. Tahtayı bununla açar. <b>📸 Öğretmen bu ekranın fotoğrafını telefonuyla çeksin; bir daha gösterilmeyecek.</b>').format((t['ad'])))
        self.pin.setText(out["pin"][:3] + " " + out["pin"][3:])
        self.master.setText(out["ana"])
        self.yazdim.setChecked(False)
        self.form.hide()
        self.pending = True
        self.mp.show()
        self.refresh_teachers()
        QTimer.singleShot(60, lambda: self.scroll.ensureWidgetVisible(self.yazdim, 0, 24))

    def okul_dosyasi(self):
        if not self.sinif.text().strip():
            self.sinif.setFocus()
            return self.err.setText(_t("Önce bu tahtanın sınıfını yazın (ör. 7-A), sonra okul dosyasını seçin."))
        from PyQt6.QtCore import QLibraryInfo, QTranslator
        if not getattr(self, "_qt_tr", None):
            self._qt_tr = QTranslator()
            if self._qt_tr.load("qtbase_tr", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
                QApplication.instance().installTranslator(self._qt_tr)
        surucu = cikarilabilir_baglar()
        yol = self.okul_dosyasi_bul(surucu)
        if yol is None:
            d = QFileDialog(self, _t("Okul dosyası seç"), "/media", _t("OKULIX okul dosyası (*.okulix)"))
            d.setOption(QFileDialog.Option.DontUseNativeDialog, True)
            d.setFileMode(QFileDialog.FileMode.ExistingFile)
            d.setSidebarUrls([QUrl.fromLocalFile(x) for x in surucu + ["/media", os.path.expanduser("~")]
                              if os.path.isdir(x)])
            if surucu:
                def diske():
                    if d.isVisible() and os.path.realpath(d.directory().absolutePath()) in (
                            "/", "/media", os.path.realpath(surucu[0])):
                        d.setDirectory("/media")
                        d.setDirectory(surucu[0])
                for ms in (150, 600):
                    QTimer.singleShot(ms, diske)
            geo = self.screen().availableGeometry()
            w, h = min(980, geo.width() - 80), min(640, geo.height() - 80)
            d.setGeometry(geo.x() + (geo.width() - w) // 2, geo.y() + (geo.height() - h) // 2, w, h)
            yol = d.selectedFiles()[0] if d.exec() and d.selectedFiles() else ""
        if not yol:
            return
        try:
            with open(yol, encoding="utf-8") as f:
                dosya = json.load(f)
        except (OSError, ValueError):
            return self.err.setText(_t("Bu dosya okunamadı. OKULIX okul dosyası mı?"))
        r = self.yetkili("okul-dosyasi-yukle", {"dosya": dosya, "sinif": self.sinif.text().strip()})
        try:
            out = json.loads(r.stdout or "{}")
        except ValueError:
            out = {}
        if r.returncode != 0:
            return self.err.setText(out.get("hata") or _t("Okul dosyası yüklenemedi (yönetici şifresi gerekli)."))
        self.okul.setText(out.get("okul_adi", ""))
        if out.get("lider_sunucu"):
            self.lider_sunucu.setText(out["lider_sunucu"])
            self.lider_ac.setChecked(True)
        self.kod.setText(out.get("okul_kodu", ""))
        g = dosya.get("gorunum") or {}
        for grp_, k in ((self.panel_grp, g.get("panel")), (self.renk_grp, g.get("renk"))):
            for b in grp_.buttons():
                if b.property("anahtar") == k:
                    b.setChecked(True)
        self.school_saved = True
        yeni = out.get("ogretmenler") or []
        self.n += len(yeni)
        self.names += [t["ad"] for t in yeni]
        self.go(2)
        self.names += [o.get("ad", "") for o in (dosya.get("ogretmenler") or [])
                       if o.get("gizli") and o.get("ad") not in self.names][:out.get("okul_pini", 0)]
        self.n += out.get("okul_pini", 0)
        if not yeni and out.get("okul_pini"):
            QMessageBox.information(self, _t("Okul dosyası"), _t("<b>Okul dosyası yüklendi ✓</b>")
                                    + (f" · Wi-Fi: {out['wifi']}" if out.get("wifi") else "")
                                    + _t("<br><br><b>{0} öğretmen</b> okulun PIN'iyle eklendi: diğer tahtalarda kullandıkları PIN ve ana şifre bu tahtada da geçerli.").format((out['okul_pini'])))
        if yeni:
            satir = "".join(f"<tr><td>{t['ad']}</td><td style='font-family: monospace; font-size: 22px; color: {GREEN}'>"
                            f"<b>{t['pin'][:3]} {t['pin'][3:]}</b></td><td style='font-family: monospace'>{t['ana']}</td></tr>"
                            for t in yeni)
            self.mp_who.setText(_t("<b>Okul dosyası yüklendi ✓</b>") + (f" · Wi-Fi: {out['wifi']}" if out.get("wifi") else "")
                                + _t("<br>Öğretmenlerin bu tahtadaki PIN'leri. <b>📸 Telefonla fotoğrafını çekin; "
                                "bir daha gösterilmeyecek.</b><table cellpadding='3'><tr><th align='left'>Öğretmen</th>"
                                "<th align='left'>PIN</th><th align='left'>Ana şifre</th></tr>") + satir + "</table>")
            for w in (self.pin, self.master_lbl, self.master):
                w.hide()
            self.yazdim.setChecked(False)
            self.form.hide()
            self.pending = True
            QTimer.singleShot(80, lambda: self.scroll.verticalScrollBar().setValue(0))
            self.mp.show()
            QTimer.singleShot(60, lambda: self.scroll.ensureWidgetVisible(self.yazdim, 0, 24))
        self.refresh_teachers()

    def okul_dosyasi_bul(self, surucu):
        bulunan = []
        for s in surucu:
            for kok, klasorler, dosyalar in os.walk(s):
                if kok[len(s):].count(os.sep) >= 2:
                    klasorler[:] = []
                klasorler[:] = [k for k in klasorler if not k.startswith(".")]
                bulunan += sorted(os.path.join(kok, f) for f in dosyalar if f.lower().endswith(".okulix"))
                if len(bulunan) > 30:
                    break
        if not bulunan:
            return None
        if len(bulunan) == 1:
            m = QMessageBox(QMessageBox.Icon.Question, _t("Okul dosyası"),
                            _t("Takılı diskte bir okul dosyası bulundu:<br><br><b>{0}</b><br><span style='color: gray'>{1}</span><br><br>Yüklensin mi?").format((os.path.basename(bulunan[0])), (os.path.dirname(bulunan[0]))),
                            parent=self)
            evet = m.addButton(_t("Yükle"), QMessageBox.ButtonRole.AcceptRole)
            m.addButton(_t("Başka dosya seç"), QMessageBox.ButtonRole.RejectRole)
            m.setDefaultButton(evet)
            m.exec()
            return bulunan[0] if m.clickedButton() is evet else None
        adlar = [os.path.relpath(b, "/media") if b.startswith("/media/") else b for b in bulunan]
        diger = _t("Başka dosya seç…")
        sec, ok = QInputDialog.getItem(self, _t("Okul dosyası"), _t("Takılı disklerde birden çok okul dosyası bulundu. "
                                       "Hangisi yüklensin?"), adlar + [diger], 0, False)
        if not ok:
            return ""
        return None if sec == diger else bulunan[adlar.index(sec)]

    def lider_baglan(self):
        sunucu, kul, sifre = self.lider_sunucu.text().strip(), self.lider_kul.text().strip(), self.lider_sifre.text()
        if not (sunucu and kul and sifre):
            self.err.setText(_t("Sunucu, kullanıcı adı ve şifreyi yazın ya da kutunun işaretini kaldırıp atlayın."))
            return False
        self.err.setText("")
        self.next.setEnabled(False)
        self.next.setText(_t("Bağlanıyor…"))
        QApplication.processEvents()
        r = self.yetkili("lider-baglan", {"sunucu": sunucu, "kullanici": kul, "sifre": sifre})
        self.lider_sifre.setText("")
        self.next.setEnabled(True)
        self.update_buttons()
        if r.returncode != 0:
            try:
                hata = json.loads(r.stdout or "{}").get("hata")
            except ValueError:
                hata = None
            self.err.setText(hata or _t("Lider'e bağlanılamadı (yönetici şifresi gerekli)."))
            return False
        return True

    def master_done(self, on):
        if not on:
            return
        self.master.setText("")
        self.pin.setText("")
        for w in (self.pin, self.master_lbl, self.master):
            w.show()
        self.pending = False
        self.mp.hide()
        self.form.show()
        self.refresh_teachers()
        self.ad.setFocus()

    def vikipedi(self):
        subprocess.Popen(["/usr/bin/python3", "/usr/lib/okulix/vikipedi.py", "--indir"], start_new_session=True)
        self.viki_note.setText(_t("İndirme penceresi açıldı. Paketi seçin; indirme arka planda sürer."))
        self.next.setText(_t("Devam ›"))

    def closeEvent(self, e):
        if not self.done_setup:
            if e.spontaneous() and not getattr(self, "_yetkide", False):
                e.accept()
                QTimer.singleShot(0, QApplication.quit)
                return
            e.ignore()

    def yetkili(self, cmd, d):
        self.showMaximized()
        self._yetkide = True
        QApplication.instance().setProperty("okulix_mesgul", True)
        p = QProcess(self)
        p.start("pkexec", [HELPER, cmd])
        p.write(json.dumps(d).encode())
        p.closeWriteChannel()
        bekle = QEventLoop()
        p.finished.connect(bekle.quit)
        if p.state() != QProcess.ProcessState.NotRunning:
            bekle.exec()
        self._yetkide = False
        QApplication.instance().setProperty("okulix_mesgul", False)
        kod = 127 if p.error() == QProcess.ProcessError.FailedToStart else p.exitCode()
        sonuc = subprocess.CompletedProcess(["pkexec", HELPER, cmd], kod,
                                            bytes(p.readAllStandardOutput()).decode("utf-8", "replace"), "")
        for ms in (250, 700, 1400):
            QTimer.singleShot(ms, self.one_gel)
        return sonuc

    def one_gel(self):
        if not self.isFullScreen():
            self.showFullScreen()
        self.show()
        self.raise_()
        self.activateWindow()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            return
        super().keyPressEvent(e)


if __name__ == "__main__":
    if "--gerekirse" in sys.argv and not needed():
        sys.exit(0)
    app = QApplication(sys.argv); okulixtema.uygula(app)
    app.setDesktopFileName("okulix-kilit-ayarlari")
    app.setFont(QFont("Noto Sans", 12))
    w = Wizard()
    w.showFullScreen()
    sys.exit(app.exec())
