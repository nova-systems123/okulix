#!/usr/bin/python3
# OKULIX Geri Bildirim — teacher-friendly bug report / feedback app.
# Copyright (C) 2026 Rüzgar Cengiz
# SPDX-License-Identifier: GPL-3.0-or-later

import sys as _sys_; "/usr/lib/okulix" in _sys_.path or _sys_.path.insert(1, "/usr/lib/okulix")
from dil import _t  # OKULIX: Turkish / English  # noqa: E402
import configparser
import datetime
import json
import os
import re
import platform
import shutil
import subprocess
import sys
import okulixtema
import time
import urllib.parse
import urllib.request

from PyQt6.QtCore import QSize, Qt, QTimer, QUrl
from PyQt6.QtGui import QColor, QDesktopServices, QFont, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QHBoxLayout,
                             QLabel, QLineEdit, QMessageBox, QPlainTextEdit,
                             QPushButton, QScrollArea, QFrame, QVBoxLayout, QWidget)

CONF_PATH = "/etc/okulix/geri-bildirim.conf"
GREEN = "#0b5e42"
DARK = "#10241c"
MAX_BODY = 1800


def load_conf():
    c = configparser.ConfigParser()
    c.read_dict({"gonderim": {"method": "email", "to": "", "subject_prefix": "[OKULIX]",
                              "http_url": "", "http_token": ""}})
    c.read(CONF_PATH)
    return c["gonderim"]


def read(path, default=""):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return default


def os_release():
    d = {}
    for line in read("/etc/os-release").splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            d[k] = v.strip('"')
    return d


def ekran_modeli():
    import glob
    out = []
    for yol in sorted(glob.glob("/sys/class/drm/card*-*/edid")):
        try:
            with open(yol, "rb") as f:
                e = f.read()
        except OSError:
            continue
        if len(e) < 128 or e[:8] != b"\x00\xff\xff\xff\xff\xff\xff\x00":
            continue
        m = (e[8] << 8) | e[9]
        uretici = "".join(chr(((m >> s) & 31) + 64) for s in (10, 5, 0))
        kod = f"{e[11]:02x}{e[10]:02x}"
        ad = ""
        for i in range(54, 126, 18):
            if e[i:i + 3] == b"\x00\x00\x00" and e[i + 3] == 0xFC:
                ad = e[i + 5:i + 18].split(b"\n")[0].decode("ascii", "replace").strip()
        port = os.path.basename(os.path.dirname(yol)).split("-", 1)[1]
        out.append(f"{uretici} · {ad or '?'} · kod {kod} ({port})")
    return "; ".join(out)


def system_info(screen):
    osr = os_release()
    mem_kb = 0
    for line in read("/proc/meminfo").splitlines():
        if line.startswith("MemTotal:"):
            mem_kb = int(line.split()[1])
    du = shutil.disk_usage("/")
    touch = []
    block = []
    for line in read("/proc/bus/input/devices").splitlines() + [""]:
        if line.strip():
            block.append(line)
            continue
        name = next((b.split("=", 1)[1].strip('"') for b in block if b.startswith("N: Name=")), "")
        ids = next((b for b in block if b.startswith("I: ")), "")
        prop = next((b.split("=", 1)[1] for b in block if b.startswith("B: PROP=")), "0")
        try:
            direct = bool(int(prop.split()[-1], 16) & 2)
        except ValueError:
            direct = False
        if direct or "touch" in name.lower() or "pen" in name.lower():
            vp = re.search(r"Vendor=(\w+) Product=(\w+)", ids)
            touch.append(name + (f" [{vp.group(1)}:{vp.group(2)}]" if vp else ""))
        block = []
    geo = screen.geometry() if screen else None
    return {
        "OKULIX": osr.get("PRETTY_NAME", "?"),
        "Cekirdek": platform.release(),
        "Cihaz": (read("/sys/class/dmi/id/sys_vendor") + " " + read("/sys/class/dmi/id/product_name")).strip() or "?",
        "Ekran": f"{geo.width()}x{geo.height()}" if geo else "?",
        "Ekran modeli": ekran_modeli() or "?",
        "Anakart": (read("/sys/class/dmi/id/board_vendor") + " " + read("/sys/class/dmi/id/board_name")).strip() or "?",
        "Dokunmatik": ", ".join(touch) if touch else "algilanmadi",
        "Bellek": f"{mem_kb // 1024} MB",
        "Disk (bos)": f"{du.free // 2**30} GB / {du.total // 2**30} GB",
        "Oturum": os.environ.get("XDG_SESSION_TYPE", "?"),
        "Calisma suresi": f"{int(float(read('/proc/uptime', '0 0').split()[0]) // 60)} dk",
    }


def desktop_dir():
    try:
        out = subprocess.run(["xdg-user-dir", "DESKTOP"], capture_output=True, text=True, timeout=5).stdout.strip()
        if out and os.path.isdir(out):
            return out
    except (OSError, subprocess.SubprocessError):
        pass
    for name in ("Masaüstü", "Desktop"):
        p = os.path.join(os.path.expanduser("~"), name)
        if os.path.isdir(p):
            return p
    return os.path.expanduser("~")


def _white(icon, size=24):
    pm = icon.pixmap(size, size)
    out = QPixmap(pm.size()); out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out); p.drawPixmap(0, 0, pm)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    p.fillRect(out.rect(), QColor("white")); p.end()
    return out


def ic(button, names, on_green=False):
    for name in names.split():
        icon = QIcon.fromTheme(name)
        if not icon.isNull():
            break
    else:
        return
    out = QIcon()
    normal = _white(icon) if on_green else icon.pixmap(24, 24)
    out.addPixmap(normal, QIcon.Mode.Normal, QIcon.State.Off)
    out.addPixmap(_white(icon), QIcon.Mode.Normal, QIcon.State.On)
    button.setIcon(out)
    button.setIconSize(QSize(24, 24))


class App(QWidget):
    def __init__(self):
        super().__init__()
        self.conf = load_conf()
        self.shot_path = None
        self.setWindowTitle(_t("OKULIX Geri Bildirim"))
        self.setMinimumSize(760, 640)
        self.setStyleSheet(f"""
            QWidget {{ font-size: 17px; }}
            QLabel#title {{ font-size: 26px; font-weight: bold; color: {DARK}; }}
            QPushButton {{ min-height: 52px; padding: 6px 18px; border-radius: 20px;
                           border: none; background: #e6f3ec; color: #0b5e42; }}
            QPushButton:checked {{ background: {GREEN}; color: white; }}
            QPushButton#send {{ background: {GREEN}; color: white; font-weight: bold; }}
            QPlainTextEdit, QLineEdit {{ border: 2px solid #e1e9e4; border-radius: 16px; padding: 8px 12px; background: white; }}
            QCheckBox::indicator {{ width: 28px; height: 28px; }}
        """)
        dis = QVBoxLayout(self)
        dis.setContentsMargins(0, 0, 0, 0)
        self.kayan = QScrollArea()
        self.kayan.setWidgetResizable(True)
        self.kayan.setFrameShape(QFrame.Shape.NoFrame)
        self.kayan.setStyleSheet("QScrollArea { background: transparent; }")
        self.kayan.viewport().setAutoFillBackground(False)
        icerik = QWidget()
        icerik.setAutoFillBackground(False)
        icerik.setMinimumHeight(600)
        self.kayan.setWidget(icerik)
        dis.addWidget(self.kayan)
        QApplication.instance().focusChanged.connect(
            lambda _o, n: n is not None and icerik.isAncestorOf(n) and QTimer.singleShot(250, lambda: self.kayan.ensureWidgetVisible(n, 20, 40)))
        v = QVBoxLayout(icerik)
        v.setSpacing(12)

        title = QLabel(_t("Bir sorun mu var? Bize yazın"))
        title.setObjectName("title")
        v.addWidget(title)
        v.addWidget(QLabel(_t("OKULIX'i geliştirmemize yardım edin. Kısaca ne olduğunu yazmanız yeterli.")))

        row = QHBoxLayout()
        self.kind = QButtonGroup(self)
        for i, (text, icon) in enumerate([(_t("Hata"), "tools-report-bug"), (_t("Öneri"), "games-hint help-hint"), (_t("Soru"), "question help-contextual help-about")]):
            b = QPushButton(text)
            ic(b, icon)
            b.setCheckable(True)
            b.setChecked(i == 0)
            self.kind.addButton(b, i)
            row.addWidget(b)
        v.addLayout(row)

        self.text = QPlainTextEdit()
        self.text.setPlaceholderText(_t("Ne oldu? Ne yapıyordunuz?\nÖrnek: Akıllı Tahta'da kalem çizmiyor, dokunmatik çalışmıyor."))
        v.addWidget(self.text, 1)

        row2 = QHBoxLayout()
        self.name = QLineEdit()
        self.name.setPlaceholderText(_t("Adınız (isteğe bağlı)"))
        self.school = QLineEdit()
        self.school.setPlaceholderText(_t("Okul / sınıf (isteğe bağlı)"))
        row2.addWidget(self.name)
        row2.addWidget(self.school)
        v.addLayout(row2)

        row3 = QHBoxLayout()
        self.shot_btn = QPushButton(_t("Ekran görüntüsü al"))
        ic(self.shot_btn, "camera-photo")
        self.shot_btn.clicked.connect(self.take_screenshot)
        self.shot_label = QLabel("")
        row3.addWidget(self.shot_btn)
        row3.addWidget(self.shot_label, 1)
        v.addLayout(row3)

        self.sysinfo = QCheckBox(_t("Sistem bilgilerini ekle (cihaz modeli, ekran, OKULIX sürümü — kişisel bilgi yok)"))
        self.sysinfo.setChecked(True)
        v.addWidget(self.sysinfo)

        row4 = QHBoxLayout()
        if self.conf.get("method") == "http" and self.conf.get("http_url"):
            b = QPushButton(_t("Gönder"))
            ic(b, "mail-send", True)
            b.setObjectName("send")
            b.clicked.connect(lambda: self.send("http"))
            row4.addWidget(b)
        else:
            for label, how in ((_t("Gmail ile gönder"), "gmail"), (_t("Outlook ile gönder"), "outlook")):
                b = QPushButton(label)
                ic(b, "mail-send", True)
                b.setObjectName("send")
                b.clicked.connect(lambda _=False, h=how: self.send(h))
                row4.addWidget(b)
        save = QPushButton(_t("Sadece kaydet"))
        ic(save, "document-save")
        save.clicked.connect(lambda: self.send("save"))
        row4.addWidget(save)
        v.addLayout(row4)

    def take_screenshot(self):
        self.hide()
        QTimer.singleShot(900, self._grab)

    def _grab(self):
        path = os.path.join("/tmp", f"okulix-ekran-{int(time.time())}.png")
        ok = False
        if shutil.which("spectacle"):
            try:
                subprocess.run(["spectacle", "-b", "-n", "-f", "-o", path], timeout=20)
                ok = os.path.exists(path)
            except (OSError, subprocess.SubprocessError):
                ok = False
        self.show()
        self.raise_()
        if ok:
            self.shot_path = path
            pm = QPixmap(path).scaledToHeight(48, Qt.TransformationMode.SmoothTransformation)
            self.shot_label.setPixmap(pm)
        else:
            self.shot_label.setText(_t("Ekran görüntüsü alınamadı."))

    def report(self):
        kinds = [_t("Hata"), _t("Öneri"), _t("Soru")]
        r = {
            "tur": kinds[self.kind.checkedId()],
            "aciklama": self.text.toPlainText().strip(),
            "ad": self.name.text().strip(),
            "okul": self.school.text().strip(),
            "tarih": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        }
        if self.sysinfo.isChecked():
            r["sistem"] = system_info(self.screen())
        return r

    def as_text(self, r):
        lines = [f"Tür: {r['tur']}", f"Tarih: {r['tarih']}"]
        if r["ad"]:
            lines.append(f"Ad: {r['ad']}")
        if r["okul"]:
            lines.append(f"Okul/Sınıf: {r['okul']}")
        lines += ["", "Açıklama:", r["aciklama"], ""]
        if "sistem" in r:
            lines.append("Sistem:")
            lines += [f"  {k}: {v}" for k, v in r["sistem"].items()]
        return "\n".join(lines)

    def save_folder(self, r):
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        folder = os.path.join(desktop_dir(), f"OKULIX-geri-bildirim-{stamp}")
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "rapor.txt"), "w") as f:
            f.write(self.as_text(r) + "\n")
        if self.shot_path and os.path.exists(self.shot_path):
            shutil.copy(self.shot_path, os.path.join(folder, "ekran-goruntusu.png"))
        return folder

    def send(self, how):
        r = self.report()
        if not r["aciklama"]:
            QMessageBox.information(self, "OKULIX", _t("Lütfen önce ne olduğunu kısaca yazın."))
            self.text.setFocus()
            return
        folder = self.save_folder(r)
        if how == "save":
            QMessageBox.information(self, "OKULIX", _t('Rapor kaydedildi:\n{0}\n\nBu klasörü USB ile ya da e-postayla iletebilirsiniz.').format((folder)))
            return
        if how == "http":
            return self.send_http(r, folder)

        to = self.conf.get("to", "")
        subject = f"{self.conf.get('subject_prefix', '[OKULIX]')} {r['tur']}: {r['aciklama'][:60]}"
        body = self.as_text(r)
        if len(body) > MAX_BODY:
            body = body[:MAX_BODY] + "\n…(devamı rapor.txt dosyasında)"
        if self.shot_path:
            body += _t("\n\nNot: Ekran görüntüsü Masaüstündeki rapor klasöründe (ekran-goruntusu.png). Lütfen e-postaya ekleyin.")
        q = urllib.parse.quote
        if how == "gmail":
            url = f"https://mail.google.com/mail/?view=cm&fs=1&to={q(to)}&su={q(subject)}&body={q(body)}"
        else:
            url = f"https://outlook.live.com/mail/0/deeplink/compose?to={q(to)}&subject={q(subject)}&body={q(body)}"
        QDesktopServices.openUrl(QUrl(url))
        QMessageBox.information(self, "OKULIX",
                                _t('Tarayıcıda hazır bir e-posta açıldı.\nSadece "Gönder" düğmesine basın.\n\nBir kopyası Masaüstüne de kaydedildi:\n{0}\n\nTeşekkürler! 💚').format((os.path.basename(folder))))

    def send_http(self, r, folder):
        data = json.dumps(r).encode()
        req = urllib.request.Request(self.conf.get("http_url"), data=data,
                                     headers={"Content-Type": "application/json",
                                              **({"Authorization": f"Bearer {self.conf.get('http_token')}"} if self.conf.get("http_token") else {})})
        try:
            urllib.request.urlopen(req, timeout=15)
            QMessageBox.information(self, "OKULIX", _t("Gönderildi. Teşekkürler! 💚"))
        except Exception:
            QMessageBox.warning(self, "OKULIX", _t('İnternet bağlantısı yok gibi görünüyor.\nRapor Masaüstüne kaydedildi:\n{0}').format((os.path.basename(folder))))


def main():
    app = QApplication(sys.argv); okulixtema.uygula(app)
    app.setApplicationName(_t("OKULIX Geri Bildirim"))
    app.setDesktopFileName("okulix-geri-bildirim")
    app.setWindowIcon(QIcon.fromTheme("okulix-geri-bildirim"))
    f = app.font()
    f.setPointSize(max(f.pointSize(), 11))
    app.setFont(f)
    w = App()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
