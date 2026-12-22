#!/usr/bin/python3
# OKULIX Kilit Ayarları — for the school admin: school code, school/class name, teachers, look, unlock log.
# Copyright (C) 2026 Rüzgar Cengiz
# SPDX-License-Identifier: GPL-3.0-or-later

import json, os, secrets, subprocess, sys
import okulixtema
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QMessageBox,
                             QPlainTextEdit, QPushButton, QScrollArea, QTabWidget, QVBoxLayout, QWidget)
H = "/usr/lib/okulix/kilit-yaz"

def run(*a, inp=None):
    r = subprocess.run(["pkexec", H, *a], input=inp, capture_output=True, text=True)
    if r.returncode in (126, 127) and "hata" not in r.stdout:
        raise RuntimeError("Yönetici şifresi girilmedi ya da yanlış. Kilit Ayarları'nı açmak için yönetici şifresi gerekir.")
    if r.returncode != 0:
        try:
            msg = json.loads(r.stdout).get("hata", "")
        except ValueError:
            msg = ""
        raise RuntimeError(msg or r.stderr.strip() or "Yetki verilmedi.")
    return r.stdout

def pin_listesi(parent, out):
    o = out.get("ogretmenler") or []
    satir = "".join(f"<tr><td>{t['ad']}</td><td style='font-family: monospace; font-size: 22px'><b>{t['pin'][:3]} {t['pin'][3:]}</b></td>"
                    f"<td style='font-family: monospace'>{t['ana']}</td></tr>" for t in o)
    txt = (f"<b>{out.get('okul_adi', '')}</b> okul dosyası yüklendi ✓"
           + (f"<br>Wi-Fi: {out['wifi']}" if out.get("wifi") else "") + "<br><br>")
    if out.get("okul_pini"):
        txt += (f"<b>{out['okul_pini']} öğretmen</b> okulun PIN'iyle eklendi: diğer tahtalarda kullandıkları PIN "
                "ve ana şifre burada da geçerli.<br><br>")
    if o:
        txt += ("<b>Yeni öğretmenlerin PIN'leri</b> (📸 telefonla fotoğrafını çekin; bir daha gösterilmeyecek):"
                "<table cellpadding='6'><tr><th align='left'>Öğretmen</th><th align='left'>PIN</th><th align='left'>Ana şifre</th></tr>"
                + satir + "</table>")
    elif not out.get("okul_pini"):
        txt += "Dosyadaki öğretmenlerin hepsi bu tahtada zaten vardı."
    QMessageBox.information(parent, "Okul dosyası", txt)


class W(QTabWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Kilit Ayarları"); self.resize(940, 720)
        self.setStyleSheet("* { font-size: 17px; } QPushButton { padding: 10px 18px; }")
        o = QWidget(); f = QFormLayout(o)
        self.kod, self.okul, self.sinif = QLineEdit(), QLineEdit(), QLineEdit()
        rnd = QPushButton("Yeni kod oluştur"); rnd.clicked.connect(lambda: self.kod.setText(
            "-".join("".join(secrets.choice("ABCDEFGHJKLMNPRSTUVYZ23456789") for _ in range(4)) for _ in range(2))))
        row = QHBoxLayout(); row.addWidget(self.kod); row.addWidget(rnd)
        info = QLabel("Öğretmenler uygulamada hesap açarken bu <b>okul kodunu</b> yazar. "
                      "Okuldaki bütün tahtalarda aynı kodu kullanın. Kod değişince eski hesaplar çalışmaya devam eder.")
        info.setWordWrap(True)
        f.addRow(info)
        f.addRow("Okul kodu:", row); f.addRow("Okul adı:", self.okul); f.addRow("Sınıf:", self.sinif)
        save = QPushButton("Kaydet"); save.clicked.connect(self.save); f.addRow(save)
        self.tahta = QLabel(""); self.tahta.setTextInteractionFlags(self.tahta.textInteractionFlags() | Qt.TextInteractionFlag.TextSelectableByMouse)
        f.addRow("Tahta kimliği:", self.tahta)
        f.addRow(QLabel("<small>Kurtarma anahtarı istemek için bu kimliği OKULIX ekibine bildirin.</small>"))
        self.addTab(o, "Okul")
        t = QWidget(); v = QVBoxLayout(t); self.lst = QListWidget(); v.addWidget(self.lst)
        r2 = QHBoxLayout()
        a = QPushButton("Öğretmen ekle"); a.clicked.connect(self.add); r2.addWidget(a)
        pn = QPushButton("Yeni PIN ver"); pn.clicked.connect(self.new_pin); r2.addWidget(pn)
        d = QPushButton("Seçili öğretmeni sil"); d.clicked.connect(self.delete); r2.addWidget(d)
        v.addLayout(r2)
        v.addWidget(QLabel("<small>Burada eklenen öğretmen, telefonunu OKULIX Öğretmen uygulamasında “Hesabım var, giriş yap”a PIN'ini yazarak ekler.<br>"
                           "PIN'ini unutan öğretmen giriş ekranında “PIN'imi unuttum”a ana şifresini yazar; ana şifresi de yoksa buradan “Yeni PIN ver”.</small>"))
        self.addTab(t, "Öğretmenler")
        g = QWidget(); gf = QFormLayout(g)
        gi = QLabel("Panelin rengi (koyu/açık) ve vurgu rengi tahtadaki <b>bütün hesaplara</b> uygulanır. "
                    "Öğretmenler bir sonraki girişlerinde yeni görünümü görür.")
        gi.setWordWrap(True); gf.addRow(gi)
        self.panel = QComboBox(); self.panel.addItem("Koyu (varsayılan)", "koyu"); self.panel.addItem("Açık", "acik")
        self.renk = QComboBox()
        for k, (ad, _) in okulixtema.RENKLER.items():
            self.renk.addItem(ad + (" (varsayılan)" if k == "yesil" else ""), k)
        ay = okulixtema.gorunum()
        self.panel.setCurrentIndex(self.panel.findData(ay["panel"])); self.renk.setCurrentIndex(self.renk.findData(ay["renk"]))
        self.kilit = QComboBox()
        self.kilit.addItem("Klasik (varsayılan)", "klasik"); self.kilit.addItem("Buzlu cam + zil çubuğu", "buzlu")
        self.kilit.setCurrentIndex(self.kilit.findData(ay["kilit"]))
        gf.addRow("Panel:", self.panel); gf.addRow("Renk:", self.renk); gf.addRow("Kilit ekranı:", self.kilit)
        gs = QPushButton("Kaydet"); gs.clicked.connect(self.save_look); gf.addRow(gs)
        self.addTab(g, "Görünüm")
        k = QWidget(); kv = QVBoxLayout(k)
        ki = QLabel("<b>Okul dosyası (.okulix)</b><br>Bu tahtanın okul adını, okul kodunu, ders saatlerini, görünümünü ve "
                    "öğretmen adlarını tek dosyaya yazar. Dosyayı USB'yle diğer tahtalara götürün: ilk açılışta "
                    "“Okul dosyası yükle” ile hepsi dolar, yalnız sınıf adı sorulur. Öğretmenler <b>her tahtada "
                    "aynı PIN'i</b> kullanır (dosyada PIN'in kendisi değil, şifrelenmiş hâli durur; yine de USB'yi "
                    "kaybetmeyin). Bir öğretmenin PIN'i değişirse dosyayı yeniden oluşturup tahtalara yükleyin.")
        ki.setWordWrap(True); kv.addWidget(ki)
        self.wifi = QCheckBox("Wi-Fi adını ve şifresini de ekle (dosya şifresiz olduğu için USB'yi kaybetmeyin)")
        kv.addWidget(self.wifi)
        kr = QHBoxLayout()
        ko = QPushButton("Okul dosyası oluştur"); ko.clicked.connect(self.dosya_olustur); kr.addWidget(ko)
        ky = QPushButton("Okul dosyası yükle"); ky.clicked.connect(self.dosya_yukle); kr.addWidget(ky)
        kv.addLayout(kr)
        kv.addSpacing(24)
        pi = QLabel("<b>Okul paneli şifresi</b><br>Okul paneli, okuldaki tahtaları bir bilgisayardan canlı izler ve "
                    "kontrol eder. Panel bu şifreyle bağlanır; bütün tahtalarda aynı olmalı (okul dosyası bunu da taşır). "
                    "Tahta kontrol edilirken ekranın üstünde ortada “Okul paneli kontrol ediyor” yazısı görünür.")
        pi.setWordWrap(True); kv.addWidget(pi)
        pf = QFormLayout()
        self.psifre, self.psifre2 = QLineEdit(), QLineEdit()
        for e in (self.psifre, self.psifre2):
            e.setEchoMode(QLineEdit.EchoMode.Password)
        self.psifre.setPlaceholderText("en az 10 karakter")
        pf.addRow("Panel şifresi:", self.psifre); pf.addRow("Tekrar:", self.psifre2)
        kv.addLayout(pf)
        ps = QPushButton("Panel şifresini kaydet"); ps.clicked.connect(self.panel_sifre); kv.addWidget(ps)
        kv.addStretch(1)
        ks = QScrollArea(); ks.setWidgetResizable(True); ks.setFrameShape(QScrollArea.Shape.NoFrame); ks.setWidget(k)
        self.addTab(ks, "Okul dosyası · Panel")
        m = QWidget(); mv = QVBoxLayout(m)
        mi = QLabel("Okulunuzun tahtaları MEB'in <b>Lider</b> sistemiyle yönetiliyorsa bu tahtayı da bağlayabilirsiniz. "
                    "Sunucu adresini, kullanıcı adını ve şifreyi okulun bilişim yöneticisi verir.<br><br>"
                    "Bağlıyken ekranın altındaki panelde her zaman <b>“MEB Lider”</b> işareti görünür. "
                    "Öğretmen hesaplarına ve PIN girişine dokunulmaz.")
        mi.setWordWrap(True); mv.addWidget(mi)
        self.lider_durum = QLabel(""); self.lider_durum.setWordWrap(True); mv.addWidget(self.lider_durum)
        lf = QFormLayout()
        self.l_sunucu, self.l_kul, self.l_sifre = QLineEdit(), QLineEdit(), QLineEdit()
        self.l_sunucu.setPlaceholderText("ör. lider.ilce.meb.gov.tr"); self.l_sifre.setEchoMode(QLineEdit.EchoMode.Password)
        lf.addRow("Sunucu:", self.l_sunucu); lf.addRow("Kullanıcı adı:", self.l_kul); lf.addRow("Şifre:", self.l_sifre)
        mv.addLayout(lf)
        lr = QHBoxLayout()
        self.l_bagla = QPushButton("Lider'e bağlan"); self.l_bagla.clicked.connect(self.lider_bagla); lr.addWidget(self.l_bagla)
        self.l_kes = QPushButton("Bağlantıyı kes"); self.l_kes.clicked.connect(self.lider_kes); lr.addWidget(self.l_kes)
        lr.addStretch(1); mv.addLayout(lr); mv.addStretch(1)
        self.lider_sekme = m
        if os.path.isdir("/usr/share/ahenk"):
            self.addTab(m, "MEB / Lider")
        self.log = QPlainTextEdit(readOnly=True); self.addTab(self.log, "Günlük")
        self.load()

    def save_look(self):
        try:
            run("gorunum", inp=json.dumps({"panel": self.panel.currentData(), "renk": self.renk.currentData(),
                                           "kilit": self.kilit.currentData()}))
        except RuntimeError as e:
            return QMessageBox.warning(self, "Kilit Ayarları", str(e))
        subprocess.Popen(["/usr/lib/okulix/gorunum-uygula"], start_new_session=True)
        QMessageBox.information(self, "Kilit Ayarları", "Görünüm kaydedildi. Bu oturumda hemen, öğretmenlerde bir sonraki girişte uygulanır.")

    def load(self):
        try:
            d = json.loads(run("liste")); self.log.setPlainText(run("gunluk"))
        except (RuntimeError, ValueError) as e:
            QMessageBox.warning(self, "Kilit Ayarları", str(e)); sys.exit(1)
        self.tahta.setText(f"<b style='font-family: monospace'>{d.get('tahta', '')}</b>")
        o = d["okul"]; self.kod.setText(o.get("okul_kodu", "")); self.okul.setText(o.get("okul_adi", "")); self.sinif.setText(o.get("sinif", ""))
        self.lst.clear()
        for t in d["ogretmenler"]:
            self.lst.addItem(f"{t['ad']} · " + (f"{t['telefon']} telefon" if t['telefon'] else "telefonsuz")
                             + ("" if t.get("pin") else " · PIN yok"))
            self.lst.item(self.lst.count() - 1).setData(256, t["u"])
        try:
            self.lider_goster(json.loads(run("lider-durum")))
        except (RuntimeError, ValueError):
            self.lider_goster({})

    def lider_goster(self, d):
        if not d.get("kurulu"):
            txt = "Bu tahtada Ahenk kurulu değil."
        elif d.get("bagli"):
            txt = (f"<b style='color:#0f7a55'>● Bağlı</b>: {d.get('sunucu') or '?'}"
                   + ("" if d.get("calisiyor") else " · <b style='color:#c0392b'>servis çalışmıyor</b>"))
        else:
            txt = "<b>○ Bağlı değil</b>"
        self.lider_durum.setText(txt)
        if d.get("sunucu") and not self.l_sunucu.text():
            self.l_sunucu.setText(d["sunucu"])
        self.l_bagla.setEnabled(bool(d.get("kurulu")) and not d.get("bagli"))
        self.l_kes.setEnabled(bool(d.get("bagli")))

    def lider_bagla(self):
        if not (self.l_sunucu.text().strip() and self.l_kul.text().strip() and self.l_sifre.text()):
            return QMessageBox.warning(self, "MEB / Lider", "Sunucu, kullanıcı adı ve şifreyi yazın.")
        self.l_bagla.setEnabled(False); self.l_bagla.setText("Bağlanıyor…"); QApplication.processEvents()
        try:
            d = json.loads(run("lider-baglan", inp=json.dumps({"sunucu": self.l_sunucu.text().strip(),
                               "kullanici": self.l_kul.text().strip(), "sifre": self.l_sifre.text()})))
            QMessageBox.information(self, "MEB / Lider", "Tahta Lider'e bağlandı ✓")
        except (RuntimeError, ValueError) as e:
            d = None
            QMessageBox.warning(self, "MEB / Lider", str(e))
        self.l_sifre.setText(""); self.l_bagla.setText("Lider'e bağlan")
        self.lider_goster(d or json.loads(run("lider-durum")))
        subprocess.Popen(["/usr/lib/okulix/lider-isaret.py"], start_new_session=True)

    def lider_kes(self):
        if QMessageBox.question(self, "MEB / Lider", "Bu tahtanın Lider bağlantısı kesilsin mi?<br><br>"
                                "Tahta Lider'den yönetilemez olur; okul bilişim yöneticisine haber verin.") \
                != QMessageBox.StandardButton.Yes:
            return
        try:
            self.lider_goster(json.loads(run("lider-kes")))
        except (RuntimeError, ValueError) as e:
            QMessageBox.warning(self, "MEB / Lider", str(e))

    def save(self):
        if len(self.kod.text().replace("-", "").strip()) < 6:
            QMessageBox.warning(self, "Kilit Ayarları", "Okul kodu en az 6 karakter olmalı."); return
        try:
            run("okul", inp=json.dumps({"okul_kodu": self.kod.text(), "okul_adi": self.okul.text(), "sinif": self.sinif.text()}))
            QMessageBox.information(self, "Kilit Ayarları", "Kaydedildi ✓")
        except RuntimeError as e:
            QMessageBox.warning(self, "Kilit Ayarları", str(e))

    def dosya_olustur(self):
        try:
            icerik = run("okul-dosyasi-olustur", inp=json.dumps({"wifi": self.wifi.isChecked()}))
            d = json.loads(icerik)
        except (RuntimeError, ValueError) as e:
            return QMessageBox.warning(self, "Kilit Ayarları", str(e))
        ad = "".join(c for c in (d.get("okul_adi") or "okul") if c.isalnum() or c in " -_").strip().replace(" ", "-") or "okul"
        yol, _ = QFileDialog.getSaveFileName(self, "Okul dosyasını kaydet", f"/media/{ad}.okulix", "OKULIX okul dosyası (*.okulix)")
        if not yol:
            return
        if not yol.endswith(".okulix"):
            yol += ".okulix"
        try:
            with open(yol, "w", encoding="utf-8") as f:
                f.write(icerik)
        except OSError as e:
            return QMessageBox.warning(self, "Kilit Ayarları", f"Dosya yazılamadı: {e}")
        n = len(d.get("ogretmenler", []))
        QMessageBox.information(self, "Kilit Ayarları", f"Okul dosyası kaydedildi ✓<br><br>{yol}<br>"
                                f"{n} öğretmen" + (" · Wi-Fi şifresiyle" if "wifi" in d else "") +
                                ("" if "panel" in d else "<br><br>Not: panel şifresi henüz yok; dosyada da olmayacak."))

    def dosya_yukle(self):
        yol, _ = QFileDialog.getOpenFileName(self, "Okul dosyası seç", "/media", "OKULIX okul dosyası (*.okulix)")
        if not yol:
            return
        if not self.sinif.text().strip():
            from PyQt6.QtWidgets import QInputDialog
            sinif, ok = QInputDialog.getText(self, "Okul dosyası", "Bu tahtanın sınıfı (ör. 7-A):")
            if not ok or not sinif.strip():
                return
            self.sinif.setText(sinif.strip())
        try:
            with open(yol, encoding="utf-8") as f:
                dosya = json.load(f)
            out = json.loads(run("okul-dosyasi-yukle", inp=json.dumps({"dosya": dosya, "sinif": self.sinif.text()})))
        except (OSError, ValueError, RuntimeError) as e:
            return QMessageBox.warning(self, "Kilit Ayarları", f"Yüklenemedi: {e}")
        self.load()
        pin_listesi(self, out)

    def panel_sifre(self):
        a, b = self.psifre.text(), self.psifre2.text()
        if len(a) < 10:
            return QMessageBox.warning(self, "Kilit Ayarları", "Panel şifresi en az 10 karakter olmalı.")
        if a != b:
            return QMessageBox.warning(self, "Kilit Ayarları", "İki şifre aynı değil.")
        try:
            run("panel-sifre", inp=json.dumps({"sifre": a}))
        except RuntimeError as e:
            return QMessageBox.warning(self, "Kilit Ayarları", str(e))
        self.psifre.clear(); self.psifre2.clear()
        QMessageBox.information(self, "Kilit Ayarları", "Panel şifresi kaydedildi ✓")

    def show_secret(self, title, who, pin, master=""):
        pin = pin[:3] + " " + pin[3:]
        txt = (f"<b>{who}</b><br><br>PIN (tahtayı bununla açar):<br>"
               f"<b style='font-size: 40px; font-family: monospace; letter-spacing: 4px'>{pin}</b>")
        if master:
            txt += ("<br><br>Ana şifre (PIN'ini unutursa yenisini bununla alır):<br>"
                    f"<b style='font-size: 24px; font-family: monospace'>{master}</b>")
        QMessageBox.information(self, title, txt + "<br><br>📸 Öğretmen telefonuyla fotoğrafını çeksin; bir daha gösterilmeyecek.")

    def add(self):
        dl = QDialog(self); dl.setWindowTitle("Öğretmen ekle"); f = QFormLayout(dl)
        ad, hitap = QLineEdit(), QLineEdit()
        ad.setPlaceholderText("ör. Mehmet Demir"); hitap.setPlaceholderText("ör. Mehmet Bey")
        f.addRow(QLabel("Kullanıcı adı ve şifre yok: tahta öğretmene 6 haneli bir PIN verir.<br>"
                        "Öğretmen giriş ekranında “Telefonum yok”a dokunup bu PIN'i yazar."))
        for k, w in (("Ad soyad:", ad), ("Hitap:", hitap)):
            f.addRow(k, w)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(dl.accept); bb.rejected.connect(dl.reject); f.addRow(bb)
        if dl.exec() != QDialog.DialogCode.Accepted:
            return
        if not ad.text().strip():
            QMessageBox.warning(self, "Öğretmen ekle", "Ad soyad gerekli."); return
        try:
            out = json.loads(run("ogretmen-ekle", inp=json.dumps({"ad": ad.text().strip(), "hitap": hitap.text().strip()})))
        except (RuntimeError, ValueError) as e:
            QMessageBox.warning(self, "Öğretmen ekle", str(e)); return
        self.show_secret("Öğretmen eklendi ✓", out.get("ad", ""), out.get("pin", ""), out.get("ana", ""))
        self.load()

    def new_pin(self):
        it = self.lst.currentItem()
        if not it:
            QMessageBox.information(self, "Yeni PIN", "Önce listeden öğretmeni seçin."); return
        who = it.text().split(" · ")[0]
        if QMessageBox.question(self, "Yeni PIN", f"{who} için yeni PIN verilsin mi?<br><br>Eski PIN'i hemen çalışmaz olur. "
                                "Telefonla girişi etkilenmez.") != QMessageBox.StandardButton.Yes:
            return
        try:
            out = json.loads(run("pin-yenile", it.data(256)))
        except (RuntimeError, ValueError) as e:
            QMessageBox.warning(self, "Yeni PIN", str(e)); return
        self.show_secret("Yeni PIN", who, out.get("pin", ""))
        self.load()

    def delete(self):
        it = self.lst.currentItem()
        if it and QMessageBox.question(self, "Sil", f"{it.text()} silinsin mi?<br><br><b>Bu öğretmenin tahtadaki "
                                       "bütün dosyaları da silinir.</b>") == QMessageBox.StandardButton.Yes:
            try:
                run("sil", it.data(256))
            except RuntimeError as e:
                QMessageBox.warning(self, "Sil", str(e))
            self.load()

app = QApplication(sys.argv); okulixtema.uygula(app); app.setDesktopFileName("okulix-kilit-ayarlari"); w = W(); w.show(); sys.exit(app.exec())
