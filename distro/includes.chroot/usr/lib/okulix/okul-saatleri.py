#!/usr/bin/python3
# OKULIX Okul Saatleri — set lesson times, end-of-day shutdown and morning wake-up.
# Copyright (C) 2026 Rüzgar Cengiz
# SPDX-License-Identifier: GPL-3.0-or-later

import sys as _sys_; "/usr/lib/okulix" in _sys_.path or _sys_.path.insert(1, "/usr/lib/okulix")
from dil import _t  # OKULIX: Turkish / English  # noqa: E402
import configparser
import datetime as dt
import shutil
import subprocess
import sys
import okulixtema

sys.path.insert(0, "/usr/lib/okulix")
import okulsaat  # noqa: E402

from PyQt6.QtCore import QTime, Qt  # noqa: E402
from PyQt6.QtGui import QIcon  # noqa: E402
from PyQt6.QtWidgets import (QApplication, QCheckBox, QGridLayout, QGroupBox, QHBoxLayout,  # noqa: E402
                             QLabel, QMessageBox, QPushButton, QScrollArea, QTimeEdit,
                             QVBoxLayout, QWidget)

GREEN = "#0f7a55"
HELPER = "/usr/lib/okulix/okul-saatleri-yaz"
DAYS = [_t("Pzt"), _t("Sal"), _t("Çar"), _t("Per"), _t("Cum"), _t("Cmt"), _t("Paz")]


def qt(t):
    return QTime(t.hour, t.minute)


def py(q):
    return dt.time(q.hour(), q.minute())


def time_edit(t):
    e = QTimeEdit(qt(t))
    e.setDisplayFormat("HH:mm")
    e.setMinimumHeight(52)
    e.setMinimumWidth(130)
    e.setMaximumWidth(170)
    return e


class DayPicker(QWidget):
    def __init__(self, days):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.boxes = []
        for i, name in enumerate(DAYS, 1):
            b = QCheckBox(name)
            b.setChecked(i in days)
            row.addWidget(b)
            self.boxes.append(b)
        row.addStretch(1)

    def days(self):
        return {i for i, b in enumerate(self.boxes, 1) if b.isChecked()}


def load_kapanma():
    c = configparser.ConfigParser()
    c.read(okulsaat.KAPANMA_CONF, encoding="utf-8")
    s = c["kapanma"] if c.has_section("kapanma") else {}
    return {"etkin": okulsaat.yes(s.get("etkin", "true")),
            "saat": okulsaat.parse_time(s.get("saat", "18:30")) or dt.time(18, 30),
            "uyari": s.get("uyari_dakika", "5"),
            "gunler": okulsaat.parse_days(s.get("gunler", "1,2,3,4,5,6,7"))}


def render_kapanma(etkin, saat, uyari, gunler):
    return ("# OKULIX — okul günü sonunda otomatik kapanma (Okul Saatleri ile düzenlenir)\n"
            "[kapanma]\n"
            f"etkin = {'true' if etkin else 'false'}\n"
            f"saat = {saat.strftime('%H:%M')}\n"
            f"uyari_dakika = {uyari}\n"
            f"gunler = {','.join(str(d) for d in sorted(gunler))}\n")


class Settings(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(_t("Okul Saatleri"))
        self.setWindowIcon(QIcon.fromTheme("okulix-okul-saatleri", QIcon.fromTheme("preferences-system-time")))
        cfg = okulsaat.load()
        kap = load_kapanma()
        self.uyari = kap["uyari"]

        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 20, 24, 20)
        head = QLabel(_t("Okul Saatleri"))
        head.setObjectName("title")
        outer.addWidget(head)
        sub = QLabel(_t("Ders saatlerini bir kez girin: tahta hangi derste olduğunuzu gösterir ve zil saatinde haber verir."))
        sub.setObjectName("sub")
        sub.setWordWrap(True)
        outer.addWidget(sub)

        body = QWidget()
        v = QVBoxLayout(body)
        v.setContentsMargins(0, 0, 8, 0)
        v.setSpacing(16)

        g = QGroupBox(_t("Ders saatleri"))
        gl = QVBoxLayout(g)
        self.grid = QGridLayout()
        self.grid.setHorizontalSpacing(14)
        self.grid.setColumnStretch(4, 1)
        gl.addLayout(self.grid)
        self.rows = []
        for a, b in cfg["lessons"]:
            self.add_row(a, b)
        btns = QHBoxLayout()
        add = QPushButton(_t("+ Ders ekle"))
        add.clicked.connect(self.add_after_last)
        rem = QPushButton(_t("− Son dersi sil"))
        rem.clicked.connect(self.remove_last)
        btns.addWidget(add)
        btns.addWidget(rem)
        btns.addStretch(1)
        gl.addLayout(btns)
        self.zil_days = DayPicker(cfg["zil_gunler"])
        gl.addWidget(QLabel(_t("Okul günleri:")))
        gl.addWidget(self.zil_days)
        self.zil_on = QCheckBox(_t("Zil saatinde bildirim göster ve köşede kalan süreyi göster"))
        self.zil_on.setChecked(cfg["zil_etkin"])
        gl.addWidget(self.zil_on)
        self.auto_ders = QCheckBox(_t("Ders başlayınca Ders Modu'nu kendiliğinden aç, bitince kapat"))
        self.auto_ders.setChecked(cfg["ders_modu_otomatik"])
        gl.addWidget(self.auto_ders)
        self.ten_kilit = QCheckBox(_t("Teneffüste tahtayı kilitle (zilden 1 dakika sonra; öğretmen telefonla açar)"))
        self.ten_kilit.setChecked(cfg.get("teneffus_kilit", True))
        gl.addWidget(self.ten_kilit)
        v.addWidget(g)

        g2 = QGroupBox(_t("Akşam otomatik kapanma"))
        l2 = QVBoxLayout(g2)
        r = QHBoxLayout()
        self.kap_on = QCheckBox(_t("Şu saatte kapat:"))
        self.kap_on.setChecked(kap["etkin"])
        self.kap_time = time_edit(kap["saat"])
        r.addWidget(self.kap_on)
        r.addWidget(self.kap_time)
        r.addStretch(1)
        l2.addLayout(r)
        self.kap_days = DayPicker(kap["gunler"])
        l2.addWidget(self.kap_days)
        hint = QLabel(_t('Kapanmadan {0} dakika önce büyük bir uyarı çıkar; öğretmen iptal edebilir.').format((self.uyari)))
        hint.setObjectName("sub")
        hint.setWordWrap(True)
        l2.addWidget(hint)
        v.addWidget(g2)

        g3 = QGroupBox(_t("Sabah otomatik açılma"))
        l3 = QVBoxLayout(g3)
        r3 = QHBoxLayout()
        self.wake_on = QCheckBox(_t("Şu saatte kendiliğinden açıl:"))
        self.wake_on.setChecked(cfg["acilis_etkin"])
        self.wake_time = time_edit(cfg["acilis_saat"])
        r3.addWidget(self.wake_on)
        r3.addWidget(self.wake_time)
        r3.addStretch(1)
        l3.addLayout(r3)
        self.wake_days = DayPicker(cfg["acilis_gunler"])
        l3.addWidget(self.wake_days)
        hint3 = QLabel(_t("Tahtanın donanımı (BIOS) desteklemelidir. Tatillerde kapatmayı unutmayın; "
                       "yoksa tahta boş okulda da açılır."))
        hint3.setObjectName("sub")
        hint3.setWordWrap(True)
        l3.addWidget(hint3)
        v.addWidget(g3)
        v.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidget(body)
        scroll.setWidgetResizable(True)
        outer.addWidget(scroll, 1)

        bottom = QHBoxLayout()
        self.msg = QLabel()
        self.msg.setObjectName("sub")
        bottom.addWidget(self.msg, 1)
        cancel = QPushButton(_t("Kapat"))
        cancel.clicked.connect(self.close)
        save = QPushButton(_t("Kaydet"))
        save.setObjectName("main")
        save.clicked.connect(self.save)
        bottom.addWidget(cancel)
        bottom.addWidget(save)
        outer.addLayout(bottom)

    def add_row(self, a, b):
        n = len(self.rows) + 1
        lab = QLabel(_t('{0}. ders').format((n)))
        e1, e2 = time_edit(a), time_edit(b)
        dash = QLabel("–")
        for col, w in enumerate((lab, e1, dash, e2)):
            self.grid.addWidget(w, n, col)
        self.rows.append((lab, e1, dash, e2))

    def add_after_last(self):
        if self.rows:
            last_end = py(self.rows[-1][3].time())
            start = (dt.datetime.combine(dt.date.today(), last_end) + dt.timedelta(minutes=10)).time()
        else:
            start = dt.time(8, 30)
        end = (dt.datetime.combine(dt.date.today(), start) + dt.timedelta(minutes=40)).time()
        if end <= start:
            return
        self.add_row(start, end)

    def remove_last(self):
        if self.rows:
            for w in self.rows.pop():
                self.grid.removeWidget(w)
                w.deleteLater()

    def save(self):
        lessons = [(py(r[1].time()), py(r[3].time())) for r in self.rows]
        for i, (a, b) in enumerate(lessons, 1):
            if a >= b:
                QMessageBox.warning(self, _t("Okul Saatleri"), _t('{0}. dersin bitişi başlangıcından sonra olmalı.').format((i)))
                return
            if i > 1 and a < lessons[i - 2][1]:
                QMessageBox.warning(self, _t("Okul Saatleri"), _t('{0}. ders, önceki ders bitmeden başlıyor.').format((i)))
                return
        for on, picker, ad in ((self.zil_on, self.zil_days, _t("Zil")),
                               (self.kap_on, self.kap_days, _t("Otomatik kapanma")),
                               (self.wake_on, self.wake_days, _t("Sabah açılışı"))):
            if on.isChecked() and not picker.days():
                QMessageBox.warning(self, _t("Okul Saatleri"), _t('{0} açık ama hiç gün seçilmemiş. En az bir gün seçin ya da özelliği kapatın.').format((ad)))
                return
        saat = okulsaat.render(lessons, self.zil_on.isChecked(), self.auto_ders.isChecked(),
                               self.zil_days.days(), self.wake_on.isChecked(),
                               py(self.wake_time.time()), self.wake_days.days(), self.ten_kilit.isChecked())
        kap = render_kapanma(self.kap_on.isChecked(), py(self.kap_time.time()), self.uyari, self.kap_days.days())
        self.msg.setText(_t("Yönetici şifresi bekleniyor…"))
        QApplication.processEvents()
        if not shutil.which("pkexec"):
            self.msg.setText(_t("Kaydedilemedi: yönetici aracı (pkexec) eksik. OKULIX'i güncelleyin."))
            return
        payload = saat + "\n@@@KAPANMA@@@\n" + kap
        try:
            r = subprocess.run(["pkexec", HELPER], input=payload, text=True, timeout=300)
            ok = r.returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            ok = False
        if ok:
            self.msg.setText(_t("Kaydedildi ✓  Yeni saatler hemen geçerli."))
        else:
            self.msg.setText(_t("Kaydedilemedi (yönetici şifresi girilmedi ya da yanlış)."))


def main():
    app = QApplication(sys.argv)
    app.setDesktopFileName("okulix-okul-saatleri")
    okulixtema.uygula(app, f"""
        QWidget {{ font-size: 20px; }}
        QLabel#title {{ font-size: 34px; font-weight: 800; color: #0b5e42; }}
        QLabel#sub {{ color: #56675f; font-size: 17px; }}
        QGroupBox {{ font-weight: 700; border: 1px solid #dfe6e2; border-radius: 14px; margin-top: 16px;
                    padding: 22px 16px 12px 16px; }}
        QGroupBox::title {{ subcontrol-origin: margin; left: 14px; padding: 0 6px; color: #0b5e42; }}
        QCheckBox {{ min-height: 40px; }}
        QPushButton {{ min-height: 54px; padding: 0 22px; border-radius: 20px; border: none;
                      background: #e6f3ec; color: #0b5e42; font-weight: 600; }}
        QPushButton#main {{ background: {GREEN}; color: white; }}
    """)
    w = Settings()
    g = app.primaryScreen().availableGeometry()
    if g.height() < 950:
        w.showMaximized()
    else:
        w.resize(900, 940)
        w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
