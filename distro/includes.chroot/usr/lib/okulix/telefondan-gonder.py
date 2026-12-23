#!/usr/bin/python3
# OKULIX Telefondan Gönder — send photos/PDFs from a phone to the board over Wi-Fi.
# Copyright (C) 2026 Rüzgar Cengiz
# SPDX-License-Identifier: GPL-3.0-or-later

import sys as _sys_; "/usr/lib/okulix" in _sys_.path or _sys_.path.insert(1, "/usr/lib/okulix")
from dil import _t  # OKULIX: Turkish / English  # noqa: E402
import html
import os
import re
import secrets
import socket
import subprocess
import sys
import okulixtema
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import qrcode
from PyQt6.QtCore import QObject, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QIcon, QPainter
from PyQt6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                             QPushButton, QVBoxLayout, QWidget)

GREEN = "#0f7a55"
DEST = os.path.join(os.path.expanduser("~"), "Telefondan Gelenler")
MAX_BYTES = 1024 * 1024 * 1024
TOKEN = secrets.token_urlsafe(8)

PAGE = """<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>OKULIX — Tahtaya Gönder</title>
<style>
 body{margin:0;font:18px/1.5 system-ui,sans-serif;background:#f4f7f5;color:#10241c}
 main{max-width:520px;margin:0 auto;padding:28px 20px}
 h1{font-size:26px;margin:0 0 6px;color:#0b5e42} p{color:#56675f;margin:0 0 22px}
 label{display:block;background:#0f7a55;color:#fff;text-align:center;padding:20px;border-radius:16px;
       font-size:21px;font-weight:600}
 input{display:none} ul{list-style:none;padding:0;margin:22px 0 0}
 li{background:#fff;border:1px solid #dfe6e2;border-radius:12px;padding:12px 14px;margin-bottom:10px}
 .bar{height:6px;background:#dfe6e2;border-radius:3px;margin-top:8px;overflow:hidden}
 .bar i{display:block;height:100%;width:0;background:#0f7a55}
 .ok{color:#0f7a55;font-weight:600} .err{color:#c0392b;font-weight:600}
</style></head><body><main>
<h1>Tahtaya gönder</h1><p>Fotoğraf, PDF, sunum… Seçtiğiniz dosyalar tahtadaki
<b>Telefondan Gelenler</b> klasörüne gider.</p>
<label for="f">Dosya seç</label><input id="f" type="file" multiple>
<ul id="l"></ul></main>
<script>
const l=document.getElementById('l');
document.getElementById('f').onchange=e=>{[...e.target.files].forEach(send);e.target.value='';};
function send(file){
 const li=document.createElement('li');li.innerHTML='<div></div><div class="bar"><i></i></div>';
 li.firstChild.textContent=file.name;l.prepend(li);const bar=li.querySelector('i');
 const x=new XMLHttpRequest();x.open('POST',location.pathname.replace(/[/]+$/,'')+'/yukle');   // 1.0.1: was 'yukle', which went to /yukle and was refused
 x.setRequestHeader('X-Dosya-Adi',encodeURIComponent(file.name));
 x.upload.onprogress=ev=>{if(ev.lengthComputable)bar.style.width=(100*ev.loaded/ev.total)+'%';};
 x.onload=()=>{const s=document.createElement('div');
   if(x.status==200){s.className='ok';s.textContent='✓ Tahtaya ulaştı';bar.style.width='100%';}
   else{s.className='err';s.textContent='✗ Gönderilemedi ('+x.status+')';}
   li.appendChild(s);};
 x.onerror=()=>{const s=document.createElement('div');s.className='err';
   s.textContent='✗ Bağlantı koptu. Tahtadaki pencere açık mı?';li.appendChild(s);};
 x.send(file);
}
</script></body></html>"""


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
    except OSError:
        ip = None
    finally:
        s.close()
    return None if not ip or ip.startswith("127.") else ip


def clean_name(name):
    name = os.path.basename(name.replace("\\", "/")).strip()
    name = re.sub(r'[\x00-\x1f<>:"/\\|?*]', "_", name).lstrip(".")
    return name[:150] or "dosya"


def unique_path(name):
    base, ext = os.path.splitext(name)
    path, n = os.path.join(DEST, name), 2
    while os.path.exists(path):
        path = os.path.join(DEST, f"{base} ({n}){ext}")
        n += 1
    return path


class Bridge(QObject):
    received = pyqtSignal(str)


BRIDGE = None


class Handler(BaseHTTPRequestHandler):
    server_version = "OKULIX"

    def log_message(self, *a):
        pass

    def _ok_path(self, tail=""):
        return urllib.parse.urlsplit(self.path).path.rstrip("/") == f"/{TOKEN}{tail}"

    def do_GET(self):
        if not self._ok_path():
            self.send_error(404)
            return
        body = _t(PAGE).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if not self._ok_path("/yukle"):
            self.send_error(404)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            size = -1
        if size <= 0 or size > MAX_BYTES:
            self.send_error(413 if size > MAX_BYTES else 400)
            return
        name = clean_name(urllib.parse.unquote(self.headers.get("X-Dosya-Adi", "dosya")))
        os.makedirs(DEST, exist_ok=True)
        path = unique_path(name)
        tmp = path + ".part"
        left = size
        try:
            with open(tmp, "wb") as f:
                while left > 0:
                    chunk = self.rfile.read(min(1 << 20, left))
                    if not chunk:
                        raise OSError("bağlantı koptu")
                    f.write(chunk)
                    left -= len(chunk)
            os.replace(tmp, path)
        except OSError:
            try:
                os.remove(tmp)
            except OSError:
                pass
            self.send_error(500)
            return
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"ok")
        BRIDGE.received.emit(path)


class QrView(QWidget):
    def __init__(self, text):
        super().__init__()
        qr = qrcode.QRCode(border=2, error_correction=qrcode.constants.ERROR_CORRECT_M)
        qr.add_data(text)
        qr.make(fit=True)
        self.matrix = qr.get_matrix()
        self.setMinimumSize(300, 300)

    def paintEvent(self, e):
        p = QPainter(self)
        n = len(self.matrix)
        side = min(self.width(), self.height())
        cell = side / n
        x0, y0 = (self.width() - side) / 2, (self.height() - side) / 2
        p.fillRect(QRectF(x0, y0, side, side), QColor("white"))
        for r, row in enumerate(self.matrix):
            for c, on in enumerate(row):
                if on:
                    p.fillRect(QRectF(x0 + c * cell, y0 + r * cell, cell + 0.5, cell + 0.5), QColor("black"))


class Window(QWidget):
    def __init__(self, url):
        super().__init__()
        self.setWindowTitle(_t("Telefondan Gönder"))
        self.setWindowIcon(QIcon.fromTheme("okulix-telefondan-gonder"))
        root = QHBoxLayout(self)
        root.setContentsMargins(30, 30, 30, 30)
        root.setSpacing(30)
        left = QVBoxLayout()
        title = QLabel(_t("Telefondan Gönder"))
        title.setObjectName("title")
        left.addWidget(title)
        if url:
            steps = QLabel(
                _t("<ol style='margin-left:-14px'>"
                "<li style='margin-bottom:10px'>Telefonunuz <b>okulun Wi-Fi ağına</b> bağlı olsun.</li>"
                "<li style='margin-bottom:10px'>Telefonun kamerasıyla sağdaki <b>kodu okutun</b>.</li>"
                "<li style='margin-bottom:10px'>Açılan sayfada <b>Dosya seç</b>'e dokunun.</li></ol>"))
        else:
            steps = QLabel(_t("<b>Bu tahta bir ağa bağlı değil.</b><br>Sağ alttaki ağ simgesinden "
                           "okulun Wi-Fi ağına bağlanın, sonra bu pencereyi yeniden açın."))
        steps.setWordWrap(True)
        steps.setTextFormat(Qt.TextFormat.RichText)
        left.addWidget(steps)
        if url:
            addr = QLabel(_t('Kod okumazsa tarayıcıya yazın:<br><b>{0}</b>').format((html.escape(url))))
            addr.setObjectName("sub")
            addr.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            addr.setWordWrap(True)
            left.addWidget(addr)
        left.addWidget(QLabel(_t("Gelen dosyalar")))
        self.list = QListWidget()
        self.list.itemActivated.connect(lambda it: self.open(it.data(Qt.ItemDataRole.UserRole)))
        self.list.itemClicked.connect(lambda it: self.open(it.data(Qt.ItemDataRole.UserRole)))
        left.addWidget(self.list, 1)
        folder = QPushButton(_t("Klasörü aç"))
        folder.clicked.connect(lambda: self.open(DEST))
        left.addWidget(folder)
        note = QLabel(_t("Pencere açıkken çalışır. Kapatınca tahta dosya almayı bırakır."))
        note.setObjectName("sub")
        note.setWordWrap(True)
        left.addWidget(note)
        root.addLayout(left, 5)
        if url:
            root.addWidget(QrView(url), 5)

    def open(self, path):
        os.makedirs(DEST, exist_ok=True)
        subprocess.Popen(["xdg-open", path], start_new_session=True)

    def add(self, path):
        it = QListWidgetItem(QIcon.fromTheme("document-open"), os.path.basename(path))
        it.setData(Qt.ItemDataRole.UserRole, path)
        self.list.insertItem(0, it)
        subprocess.Popen(["notify-send", "-a", _t("Telefondan Gönder"), "-i", "okulix-telefondan-gonder",
                          _t("Dosya geldi"), os.path.basename(path)], start_new_session=True)


def main():
    global BRIDGE
    app = QApplication(sys.argv)
    app.setDesktopFileName("okulix-telefondan-gonder")
    okulixtema.uygula(app, f"""
        QWidget {{ font-size: 21px; background: #f4f7f5; color: #10241c; }}
        QLabel#title {{ font-size: 36px; font-weight: 800; color: #0b5e42; }}
        QLabel#sub {{ color: #56675f; font-size: 18px; }}
        QListWidget {{ background: white; border: 1px solid #dfe6e2; border-radius: 12px; padding: 6px; }}
        QListWidget::item {{ min-height: 48px; }}
        QPushButton {{ min-height: 60px; border-radius: 20px; border: 2px solid {GREEN};
                      background: {GREEN}; color: white; font-weight: 600; }}
    """)
    BRIDGE = Bridge()
    ip = lan_ip()
    server = url = None
    if ip:
        for port in range(8780, 8800):
            try:
                server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
                break
            except OSError:
                continue
        if server:
            url = f"http://{ip}:{server.server_address[1]}/{TOKEN}"
            threading.Thread(target=server.serve_forever, daemon=True).start()
    w = Window(url)
    BRIDGE.received.connect(w.add)
    g = app.primaryScreen().availableGeometry()
    if g.width() < 1400 or g.height() < 900:
        w.showMaximized()
    else:
        w.resize(1240, 780)
        w.show()
    code = app.exec()
    if server:
        server.shutdown()
    return code


if __name__ == "__main__":
    sys.exit(main())
