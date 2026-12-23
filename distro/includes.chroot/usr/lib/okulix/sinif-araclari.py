#!/usr/bin/python3
# OKULIX Sınıf Araçları — classroom tools for a touch board.
# Copyright (C) 2026 Rüzgar Cengiz
# SPDX-License-Identifier: GPL-3.0-or-later

import sys as _sys_; "/usr/lib/okulix" in _sys_.path or _sys_.path.insert(1, "/usr/lib/okulix")
from dil import _t  # OKULIX: Turkish / English  # noqa: E402
import os
import random
import sys

import okulixtema

from PyQt6.QtCore import QElapsedTimer, QSize, Qt, QTime, QTimer
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (QApplication, QMessageBox, QCheckBox, QGridLayout, QHBoxLayout, QLabel,
                             QLineEdit, QMainWindow, QPlainTextEdit, QPushButton, QStackedWidget,
                             QTabWidget, QVBoxLayout, QWidget)

GREEN = "#0f7a55"
LIST_FILE = os.path.join(os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")),
                         "okulix", "sinif-listesi.txt")

STYLE = f"""
QTabBar::tab {{ min-width: 130px; font-size: 22px; }}
QPushButton {{ min-height: 72px; font-size: 22px; }}
QPushButton#big {{ font-size: 28px; }}
QLabel#display {{ color: #17251e; }}
"""


def big_label(text="", size=150):
    lab = QLabel(text)
    lab.setObjectName("display")
    lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
    lab.base = f"font-size: {size}px; font-weight: 800;"
    lab.setStyleSheet(lab.base)
    return lab


def set_color(lab, color=""):
    lab.setStyleSheet(lab.base + (f" color: {color};" if color else ""))


def fmt(ms, tenths=False):
    s = max(0, ms) // 1000
    m, s = divmod(s, 60)
    h, m = divmod(m, 60)
    out = f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"
    if tenths:
        out += f".{(max(0, ms) % 1000) // 100}"
    return out


class Countdown(QWidget):
    def __init__(self):
        super().__init__()
        self.total = 5 * 60 * 1000
        self.left = self.total
        self.running = False
        self.flash = 0
        self.clock = QElapsedTimer()
        self.tick = QTimer(self, interval=100, timeout=self.update_time)

        v = QVBoxLayout(self)
        presets = QHBoxLayout()
        for m in (1, 3, 5, 10, 15, 20, 30, 40):
            b = QPushButton(_t("{0} dk").format(m))
            b.clicked.connect(lambda _=False, m=m: self.set_minutes(m))
            presets.addWidget(b)
        v.addLayout(presets)

        self.display = big_label(fmt(self.left), 230)
        v.addWidget(self.display, 1)

        adj = QHBoxLayout()
        for label, delta in ((_t("− 1 dk"), -60), (_t("− 10 sn"), -10), (_t("+ 10 sn"), 10), (_t("+ 1 dk"), 60)):
            b = QPushButton(label)
            b.clicked.connect(lambda _=False, d=delta: self.adjust(d))
            adj.addWidget(b)
        v.addLayout(adj)

        ctl = QHBoxLayout()
        self.start_btn = QPushButton(_t("Başlat"))
        self.start_btn.setObjectName("big")
        self.start_btn.clicked.connect(self.toggle)
        reset = QPushButton(_t("Sıfırla"))
        reset.clicked.connect(self.reset)
        ctl.addWidget(self.start_btn, 2)
        ctl.addWidget(reset, 1)
        v.addLayout(ctl)

    def set_minutes(self, m):
        self.stop()
        self.total = self.left = m * 60 * 1000
        self.show_time()

    def adjust(self, sec):
        if self.running:
            self.left = max(0, self.left - self.clock.restart() + sec * 1000)
        else:
            self.left = max(0, self.left + sec * 1000)
            self.total = self.left
        self.show_time()

    def toggle(self):
        if self.running:
            self.stop()
        elif self.left > 0:
            self.running = True
            self.flash = 0
            self.clock.start()
            self.tick.start()
            self.start_btn.setText(_t("Duraklat"))

    def stop(self):
        if self.running:
            self.left -= self.clock.elapsed()
        self.running = False
        self.tick.stop()
        self.start_btn.setText(_t("Başlat"))
        self.show_time()

    def reset(self):
        self.stop()
        self.left = self.total
        self.flash = 0
        self.show_time()

    def update_time(self):
        if self.running:
            self.left -= self.clock.restart()
            if self.left <= 0:
                self.left = 0
                self.running = False
                self.start_btn.setText(_t("Başlat"))
                self.flash = 20
                QApplication.beep()
            self.show_time()
        elif self.flash:
            self.flash -= 1
            self.show_time()
            if not self.flash:
                self.tick.stop()

    def show_time(self):
        self.display.setText(fmt(self.left + 999) if self.left else "00:00")
        if self.left == 0:
            set_color(self.display, "#c0392b" if self.flash % 4 < 2 else "#f4f7f5")
        elif self.left <= 10_000 and self.running:
            set_color(self.display, "#d9822b")
        else:
            set_color(self.display)


class Stopwatch(QWidget):
    def __init__(self):
        super().__init__()
        self.base = 0
        self.running = False
        self.clock = QElapsedTimer()
        self.tick = QTimer(self, interval=100, timeout=self.show_time)
        v = QVBoxLayout(self)
        self.display = big_label("00:00.0", 200)
        v.addWidget(self.display, 1)
        self.laps = QLabel("")
        self.laps.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(self.laps)
        ctl = QHBoxLayout()
        self.start_btn = QPushButton(_t("Başlat"))
        self.start_btn.setObjectName("big")
        self.start_btn.clicked.connect(self.toggle)
        lap = QPushButton(_t("Tur"))
        lap.clicked.connect(self.lap)
        reset = QPushButton(_t("Sıfırla"))
        reset.clicked.connect(self.reset)
        ctl.addWidget(self.start_btn, 2)
        ctl.addWidget(lap, 1)
        ctl.addWidget(reset, 1)
        v.addLayout(ctl)
        self.lap_list = []

    def elapsed(self):
        return self.base + (self.clock.elapsed() if self.running else 0)

    def toggle(self):
        if self.running:
            self.base = self.elapsed()
            self.running = False
            self.tick.stop()
            self.start_btn.setText(_t("Devam"))
        else:
            self.running = True
            self.clock.start()
            self.tick.start()
            self.start_btn.setText(_t("Durdur"))
        self.show_time()

    def lap(self):
        if self.elapsed():
            self.lap_list.append(fmt(self.elapsed(), True))
            self.laps.setText("   ".join(f"{i}. {t}" for i, t in enumerate(self.lap_list[-6:], max(1, len(self.lap_list) - 5))))

    def reset(self):
        self.running = False
        self.tick.stop()
        self.base = 0
        self.lap_list = []
        self.laps.setText("")
        self.start_btn.setText(_t("Başlat"))
        self.show_time()

    def show_time(self):
        self.display.setText(fmt(self.elapsed(), True))


class Picker(QWidget):
    def __init__(self):
        super().__init__()
        v = QHBoxLayout(self)
        left = QVBoxLayout()
        left.addWidget(QLabel(_t("Sınıf listesi (her satıra bir isim):")))
        self.names = QPlainTextEdit()
        self.names.setPlaceholderText(_t("Ayşe Yılmaz\nMehmet Demir\n…"))
        self.names.setPlainText(self.load())
        self.names.textChanged.connect(self.save)
        left.addWidget(self.names, 1)
        self.remove = QCheckBox(_t("Seçilen tekrar seçilmesin"))
        self.remove.setChecked(True)
        left.addWidget(self.remove)
        v.addLayout(left, 1)

        right = QVBoxLayout()
        self.display = big_label("?", 110)
        self.display.setWordWrap(True)
        right.addWidget(self.display, 1)
        self.info = QLabel("")
        self.info.setAlignment(Qt.AlignmentFlag.AlignCenter)
        right.addWidget(self.info)
        row = QHBoxLayout()
        pick = QPushButton(_t("Öğrenci Seç"))
        pick.setObjectName("big")
        pick.clicked.connect(self.pick)
        again = QPushButton(_t("Herkesi geri al"))
        again.clicked.connect(self.reset_pool)
        row.addWidget(pick, 2)
        row.addWidget(again, 1)
        right.addLayout(row)
        v.addLayout(right, 2)

        self.used = set()
        self.spin = QTimer(self, interval=70, timeout=self.spin_step)
        self.spin_left = 0
        self.final = ""

    def load(self):
        try:
            with open(LIST_FILE, encoding="utf-8") as f:
                return f.read()
        except OSError:
            return ""

    def save(self):
        try:
            os.makedirs(os.path.dirname(LIST_FILE), exist_ok=True)
            with open(LIST_FILE, "w", encoding="utf-8") as f:
                f.write(self.names.toPlainText())
        except OSError:
            pass

    def all_names(self):
        return [n.strip() for n in self.names.toPlainText().splitlines() if n.strip()]

    def pool(self):
        names = self.all_names()
        return [n for n in names if n not in self.used] if self.remove.isChecked() else names

    def pick(self):
        names = self.all_names()
        if not names:
            self.display.setText(_t("Önce listeye isim yazın"))
            return
        pool = self.pool()
        if not pool:
            self.display.setText(_t("Herkes seçildi!"))
            self.info.setText(_t("“Herkesi geri al” ile baştan başlayın."))
            return
        self.final = random.choice(pool)
        self.spin_left = 14
        self.spin.start()

    def spin_step(self):
        names = self.all_names()
        self.spin_left -= 1
        if self.spin_left > 0:
            self.display.setText(random.choice(names))
            return
        self.spin.stop()
        self.display.setText(self.final)
        if self.remove.isChecked():
            self.used.add(self.final)
        left = len(self.pool())
        self.info.setText(_t('Kalan: {0} öğrenci').format((left)) if self.remove.isChecked() else "")

    def reset_pool(self):
        self.used.clear()
        self.display.setText("?")
        self.info.setText("")


class Dice(QWidget):
    def __init__(self):
        super().__init__()
        self.count = 1
        v = QVBoxLayout(self)
        row = QHBoxLayout()
        for n in (1, 2, 3):
            b = QPushButton(f"{n} zar")
            b.clicked.connect(lambda _=False, n=n: self.set_count(n))
            row.addWidget(b)
        v.addLayout(row)
        self.display = big_label("🎲", 170)
        v.addWidget(self.display, 1)
        self.total = QLabel("")
        self.total.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.total.setStyleSheet("font-size: 40px; font-weight: 700;")
        v.addWidget(self.total)
        roll = QPushButton(_t("Zar At"))
        roll.setObjectName("big")
        roll.clicked.connect(self.roll)
        v.addWidget(roll)
        self.anim = QTimer(self, interval=60, timeout=self.anim_step)
        self.steps = 0

    def set_count(self, n):
        self.count = n
        self.roll()

    def roll(self):
        self.steps = 10
        self.anim.start()

    def anim_step(self):
        vals = [random.randint(1, 6) for _ in range(self.count)]
        self.display.setText("  ".join(str(x) for x in vals))
        self.steps -= 1
        if self.steps <= 0:
            self.anim.stop()
            self.total.setText(_t('Toplam: {0}').format((sum(vals))) if self.count > 1 else "")


RULES_FILE = os.path.join(os.path.dirname(LIST_FILE), "sinav-kurallari.txt")
DEFAULT_RULES = (_t("Telefonlar kapalı ve çantada.\n"
                 "Konuşmak yasaktır.\n"
                 "Kâğıdınıza adınızı ve numaranızı yazın.\n"
                 "Sorunuz olursa parmak kaldırın."))


class Exam(QWidget):
    def __init__(self):
        super().__init__()
        self.minutes = 40
        self.left = 0
        self.running = False
        self.end_at = None
        self.clock = QElapsedTimer()
        self.tick = QTimer(self, interval=250, timeout=self.update_time)
        self.stack = QStackedWidget()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.stack)

        setup = QWidget()
        v = QVBoxLayout(setup)
        v.addWidget(QLabel(_t("Sınavın adı")))
        self.name = QLineEdit()
        self.name.setPlaceholderText(_t("Örnek: 7-A Matematik 1. Yazılı"))
        self.name.setStyleSheet("min-height: 56px; padding: 0 12px;")
        v.addWidget(self.name)
        v.addWidget(QLabel(_t("Süre")))
        row = QHBoxLayout()
        self.mins_label = QLabel()
        self.mins_label.setStyleSheet("font-size: 40px; font-weight: 800; min-width: 150px;")
        self.mins_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        for m in (20, 30, 40, 60, 80):
            b = QPushButton(_t("{0} dk").format(m))
            b.clicked.connect(lambda _=False, m=m: self.set_minutes(m))
            row.addWidget(b)
        for label, d in (("− 5", -5), ("+ 5", 5)):
            b = QPushButton(label)
            b.clicked.connect(lambda _=False, d=d: self.set_minutes(self.minutes + d))
            row.addWidget(b)
        row.addWidget(self.mins_label)
        v.addLayout(row)
        v.addWidget(QLabel(_t("Kurallar (tahtada gösterilir)")))
        self.rules = QPlainTextEdit()
        try:
            self.rules.setPlainText(open(RULES_FILE).read())
        except OSError:
            self.rules.setPlainText(DEFAULT_RULES)
        v.addWidget(self.rules, 1)
        start = QPushButton(_t("Sınavı Başlat"))
        start.setObjectName("big")
        start.clicked.connect(self.start)
        v.addWidget(start)
        self.stack.addWidget(setup)

        page = QWidget()
        page.setStyleSheet("background: #10241c; color: white;")
        g = QVBoxLayout(page)
        g.setContentsMargins(40, 24, 40, 24)
        self.title = QLabel()
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title.setWordWrap(True)
        self.title.setStyleSheet("font-size: 44px; font-weight: 800; color: white;")
        g.addWidget(self.title)
        self.times = QLabel()
        self.times.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.times.setStyleSheet("font-size: 30px; color: #d9efe4;")
        g.addWidget(self.times)
        mid = QHBoxLayout()
        self.big = QLabel()
        self.big.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.big_base = "font-weight: 800; font-size: 210px;"
        self.big.setStyleSheet(self.big_base + " color: white;")
        mid.addWidget(self.big, 3)
        self.rules_view = QLabel()
        self.rules_view.setWordWrap(True)
        self.rules_view.setTextFormat(Qt.TextFormat.RichText)
        self.rules_view.setStyleSheet("font-size: 28px; color: white; background: #173a2c;"
                                      " border-radius: 18px; padding: 24px;")
        mid.addWidget(self.rules_view, 2)
        g.addLayout(mid, 1)
        self.status = QLabel()
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status.setStyleSheet("font-size: 36px; font-weight: 700; color: #ffcc80;")
        g.addWidget(self.status)
        ctl = QHBoxLayout()
        for label, fn in ((_t("+ 5 dk"), lambda: self.add(5)), (_t("Duraklat"), self.pause), (_t("Sınavı bitir"), self.finish_sor)):
            b = QPushButton(label)
            b.setStyleSheet("min-height: 52px; font-size: 20px; background: transparent; color: #d9efe4;"
                            " border: 2px solid #3d6b58; border-radius: 14px; padding: 0 22px;")
            b.clicked.connect(fn)
            ctl.addWidget(b)
            if label == _t("Duraklat"):
                self.pause_btn = b
        ctl.insertStretch(0, 1)
        ctl.addStretch(1)
        g.addLayout(ctl)
        self.stack.addWidget(page)
        self.set_minutes(40)

    def set_minutes(self, m):
        self.minutes = max(5, min(240, m))
        self.mins_label.setText(_t("{0} dk").format(self.minutes))

    def start(self):
        os.makedirs(os.path.dirname(RULES_FILE), exist_ok=True)
        try:
            with open(RULES_FILE, "w") as f:
                f.write(self.rules.toPlainText())
        except OSError:
            pass
        self.title.setText(self.name.text().strip() or _t("Sınav"))
        items = [r.strip() for r in self.rules.toPlainText().splitlines() if r.strip()]
        self.rules_view.setText(_t("<b>Kurallar</b><ul style='margin-left:-20px'>") +
                                "".join(f"<li style='margin-top:10px'>{r}</li>" for r in items) + "</ul>")
        self.rules_view.setVisible(bool(items))
        self.left = self.minutes * 60 * 1000
        self.running = True
        self.pause_btn.setText(_t("Duraklat"))
        self.clock.start()
        self.tick.start()
        self.stack.setCurrentIndex(1)
        self.show_tabs(False)
        self.window().showFullScreen()
        self.update_time()

    def show_tabs(self, on):
        tabs = self.window().centralWidget()
        if isinstance(tabs, QTabWidget):
            tabs.tabBar().setVisible(on)
            tabs.setStyleSheet("" if on else "QTabWidget::pane { top: 0px; }")
            if tabs.cornerWidget():
                tabs.cornerWidget().setVisible(on)

    def add(self, m):
        if self.left <= 0:
            self.left = 0
            self.running = True
            self.clock.restart()
            self.pause_btn.setText(_t("Duraklat"))
        self.left += m * 60 * 1000
        self.update_time()

    def pause(self):
        if self.left <= 0:
            return
        if self.running:
            self.left -= self.clock.elapsed()
            self.running = False
            self.pause_btn.setText(_t("Devam et"))
        else:
            self.running = True
            self.clock.start()
            self.pause_btn.setText(_t("Duraklat"))
        self.update_time()

    def finish_sor(self):
        if QMessageBox.question(self, _t("Sınavı bitir"), _t("Sınav bitirilsin mi? Saat duracak."),
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes:
            self.finish()

    def finish(self):
        self.tick.stop()
        self.running = False
        self.stack.setCurrentIndex(0)
        self.show_tabs(True)
        self.window().showNormal()

    def update_time(self):
        if self.running:
            self.left -= self.clock.restart()
            if self.left <= 0:
                self.left = 0
                self.running = False
                QApplication.beep()
        now = QTime.currentTime()
        end = now.addMSecs(max(0, self.left)) if self.left > 0 else now
        self.times.setText(_t('Saat {0}   ·   Bitiş {1}').format((now.toString('HH:mm')), (end.toString('HH:mm')))
                           if self.left > 0 else _t('Saat {0}').format((now.toString('HH:mm'))))
        self.big.setText(fmt(self.left + 999) if self.left > 0 else "00:00")
        if self.left == 0:
            self.big.setStyleSheet(self.big_base + " color: #ef5350;")
            self.status.setText(_t("Süre doldu — kalemler bırakılsın, kâğıtlar teslim edilsin."))
        elif not self.running:
            self.big.setStyleSheet(self.big_base + " color: #d9efe4;")
            self.status.setText(_t("Sınav duraklatıldı"))
        elif self.left <= 5 * 60 * 1000:
            self.big.setStyleSheet(self.big_base + " color: #ffb74d;")
            self.status.setText(_t("Son 5 dakika — cevaplarınızı kontrol edin."))
        else:
            self.big.setStyleSheet(self.big_base + " color: white;")
            self.status.setText("")


class Main(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(_t("Sınıf Araçları"))
        self.setWindowIcon(QIcon.fromTheme("okulix-sinif-araclari"))
        tabs = QTabWidget()
        tabs.tabBar().setExpanding(True)
        tabs.setUsesScrollButtons(False)
        tabs.setIconSize(QSize(32, 32))
        tabs.addTab(Countdown(), _t("Zamanlayıcı"))
        tabs.addTab(Stopwatch(), _t("Kronometre"))
        tabs.addTab(Picker(), _t("Rastgele Öğrenci"))
        tabs.addTab(Dice(), _t("Zar"))
        tabs.addTab(Exam(), _t("Sınav"))
        corner = QPushButton(_t("Tam ekran"))
        corner.setStyleSheet("min-height: 56px;")
        corner.clicked.connect(self.toggle_full)
        tabs.setCornerWidget(corner)
        self.setCentralWidget(tabs)
        self.resize(1100, 720)

    def toggle_full(self):
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape and self.isFullScreen():
            self.showNormal()
        else:
            super().keyPressEvent(e)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(_t("Sınıf Araçları"))
    app.setDesktopFileName("okulix-sinif-araclari")
    okulixtema.uygula(app, STYLE)
    w = Main()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
