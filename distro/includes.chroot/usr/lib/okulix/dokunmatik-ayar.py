#!/usr/bin/python3
# OKULIX Dokunmatik Ayarı — touch calibration for boards whose touch lands off target.
# Copyright (C) 2026 Rüzgar Cengiz
# SPDX-License-Identifier: GPL-3.0-or-later

import sys as _sys_; "/usr/lib/okulix" in _sys_.path or _sys_.path.insert(1, "/usr/lib/okulix")
from dil import _t  # OKULIX: Turkish / English  # noqa: E402
import os
import subprocess
import sys
import okulixtema

from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QApplication, QMessageBox, QWidget

HELPER = "/usr/lib/okulix/dokunmatik-yaz"
CURRENT = "/etc/okulix/dokunmatik.conf"
TARGETS = [(0.1, 0.1), (0.9, 0.1), (0.9, 0.9), (0.1, 0.9), (0.5, 0.5)]
GREEN = "#0f7a55"


def current_matrix():
    try:
        with open(CURRENT, encoding="ascii") as f:
            v = [float(x) for x in f.read().split()]
        if len(v) == 6:
            return v
    except (OSError, ValueError):
        pass
    return [1, 0, 0, 0, 1, 0]


def solve3(m, y):
    a = [row[:] + [y[i]] for i, row in enumerate(m)]
    for c in range(3):
        p = max(range(c, 3), key=lambda r: abs(a[r][c]))
        if abs(a[p][c]) < 1e-12:
            raise ValueError("singular")
        a[c], a[p] = a[p], a[c]
        for r in range(3):
            if r != c:
                f = a[r][c] / a[c][c]
                a[r] = [x - f * z for x, z in zip(a[r], a[c])]
    return [a[i][3] / a[i][i] for i in range(3)]


def fit(observed, targets):
    ata = [[0.0] * 3 for _ in range(3)]
    atx, aty = [0.0] * 3, [0.0] * 3
    for (ox, oy), (tx, ty) in zip(observed, targets):
        v = (ox, oy, 1.0)
        for i in range(3):
            for j in range(3):
                ata[i][j] += v[i] * v[j]
            atx[i] += v[i] * tx
            aty[i] += v[i] * ty
    return solve3(ata, atx) + solve3(ata, aty)


def compose(a, m):
    A = [a[0:3], a[3:6], [0, 0, 1]]
    M = [m[0:3], m[3:6], [0, 0, 1]]
    r = [[sum(A[i][k] * M[k][j] for k in range(3)) for j in range(3)] for i in range(2)]
    return r[0] + r[1]


class Calibrate(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(_t("Dokunmatik Ayarı"))
        self.points = []
        self.msg = ""

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#f4f7f5"))
        p.setPen(QColor("#10241c"))
        p.setFont(QFont("Noto Sans", 22, QFont.Weight.Bold))
        i = len(self.points)
        text = (_t('Hedefin tam ortasına dokunun ({0} / {1})').format((i + 1), (len(TARGETS))) if i < len(TARGETS) else self.msg)
        p.drawText(self.rect().adjusted(40, 0, -40, -int(self.height() * 0.3)), Qt.AlignmentFlag.AlignCenter, text)
        p.setFont(QFont("Noto Sans", 14))
        p.setPen(QColor("#56675f"))
        p.drawText(self.rect().adjusted(40, int(self.height() * 0.62), -40, -40), Qt.AlignmentFlag.AlignHCenter,
                   _t("Kalem ya da parmakla dokunun. Vazgeçmek için Esc."))
        if i < len(TARGETS):
            tx, ty = TARGETS[i]
            c = QPointF(tx * self.width(), ty * self.height())
            p.setPen(QPen(QColor(GREEN), 4))
            p.drawEllipse(c, 34, 34)
            p.drawEllipse(c, 6, 6)
            p.drawLine(c + QPointF(-50, 0), c + QPointF(50, 0))
            p.drawLine(c + QPointF(0, -50), c + QPointF(0, 50))

    def mousePressEvent(self, e):
        if len(self.points) >= len(TARGETS):
            return
        self.points.append((e.position().x() / max(1, self.width()), e.position().y() / max(1, self.height())))
        self.update()
        if len(self.points) == len(TARGETS):
            self.finish()

    def finish(self):
        try:
            a = fit(self.points, TARGETS)
        except ValueError:
            return self.fail(_t("Dokunuşlar okunamadı."))
        err = max(abs(a[0] * ox + a[1] * oy + a[2] - tx) + abs(a[3] * ox + a[4] * oy + a[5] - ty)
                  for (ox, oy), (tx, ty) in zip(self.points, TARGETS))
        if not (0.5 < abs(a[0]) < 2 and 0.5 < abs(a[4]) < 2) or err > 0.08:
            return self.fail(_t("Dokunuşlar tutarsız görünüyor (hedeflerin ortasına dokunduğunuzdan emin olun)."))
        if abs(a[0] - 1) < 0.01 and abs(a[4] - 1) < 0.01 and abs(a[2]) < 0.01 and abs(a[5]) < 0.01 \
                and abs(a[1]) < 0.01 and abs(a[3]) < 0.01:
            self.msg = _t("Dokunmatik zaten doğru ayarlı ✓")
            self.update()
            QMessageBox.information(self, _t("Dokunmatik Ayarı"), self.msg)
            return self.close()
        new = compose(a, current_matrix())
        self.hide()
        QApplication.processEvents()
        r = subprocess.run(["pkexec", HELPER, "ayarla", *[f"{x:.6f}" for x in new]], capture_output=True, text=True)
        if r.returncode != 0:
            return self.fail(_t("Kaydedilemedi (yönetici şifresi gerekli)."))
        self.msg = _t("Kaydedildi ✓")
        self.update()
        if QMessageBox.question(self, _t("Dokunmatik Ayarı"), _t("Yeni ayar tahta yeniden başlayınca geçerli olur.\n"
                                "Şimdi yeniden başlatılsın mı?")) == QMessageBox.StandardButton.Yes:
            subprocess.Popen(["qdbus6", "org.kde.Shutdown", "/Shutdown", "logoutAndReboot"])
        self.close()

    def fail(self, text):
        QMessageBox.warning(self, _t("Dokunmatik Ayarı"), text + _t("\nTekrar deneyin."))
        self.points = []
        self.update()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.close()


def reset():
    r = subprocess.run(["pkexec", HELPER, "sifirla"], capture_output=True)
    QMessageBox.information(None, _t("Dokunmatik Ayarı"), _t("Dokunmatik ayarı sıfırlandı. Tahta yeniden başlayınca geçerli olur.")
                            if r.returncode == 0 else _t("Sıfırlanamadı (yönetici şifresi gerekli)."))
    return 0


def main():
    app = QApplication(sys.argv); okulixtema.uygula(app)
    app.setDesktopFileName("okulix-dokunmatik-ayar")
    if "--sifirla" in sys.argv:
        return reset()
    box = QMessageBox(QMessageBox.Icon.Question, _t("Dokunmatik Ayarı"),
                      _t("Dokunduğunuz yer ile ekranda işaretlenen yer farklıysa bu ayarı yapın.\n\n"
                      "Ekranda 5 hedef çıkacak; her birinin tam ortasına dokunun."))
    start = box.addButton(_t("Başla"), QMessageBox.ButtonRole.AcceptRole)
    reset = box.addButton(_t("Ayarı sıfırla"), QMessageBox.ButtonRole.DestructiveRole) if os.path.exists(CURRENT) else None
    box.addButton(_t("Vazgeç"), QMessageBox.ButtonRole.RejectRole)
    box.exec()
    if reset is not None and box.clickedButton() is reset:
        return reset()
    if box.clickedButton() is not start:
        return 0
    w = Calibrate()
    w.showFullScreen()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
