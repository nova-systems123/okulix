#!/usr/bin/python3
# OKULIX Tahta, screen mode ("Ekrana çiz") — draw over anything on the screen (a PDF, a video, a web page).
# Copyright (C) 2026 Rüzgar Cengiz
# SPDX-License-Identifier: GPL-3.0-or-later

import sys as _sys_; "/usr/lib/okulix" in _sys_.path or _sys_.path.insert(1, "/usr/lib/okulix")
from dil import _t  # OKULIX: Turkish / English  # noqa: E402
import sys

from PyQt6.QtCore import QPointF, Qt, QTimer
from PyQt6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QApplication, QButtonGroup, QFrame, QHBoxLayout, QPushButton, QWidget

COLORS = [(_t("Siyah"), "#111111"), (_t("Kırmızı"), "#e53935"), (_t("Mavi"), "#1e63d6"),
          (_t("Yeşil"), "#1b9e4b"), (_t("Beyaz"), "#ffffff")]


class Stroke:
    def __init__(self, color, width, erase=False):
        self.color, self.width, self.erase = QColor(color), width, erase
        self.path = QPainterPath()


class Overlay(QWidget):
    def __init__(self, board=None):
        super().__init__()
        self.board = board
        self.setWindowTitle(_t("Akıllı Tahta · Ekrana çiz"))
        self.setWindowIcon(QIcon.fromTheme("okulix-tahta"))
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.strokes, self.current = [], None
        self.color, self.pen_w, self.mode = COLORS[1][1], 6, "pen"
        self.build_toolbar()

    def build_toolbar(self):
        bar = QFrame(self)
        bar.setObjectName("bar")
        row = QHBoxLayout(bar)
        row.setContentsMargins(14, 10, 14, 10)
        row.setSpacing(8)
        group = QButtonGroup(self)
        for name, col in COLORS:
            b = QPushButton()
            b.setToolTip(name)
            b.setCheckable(True)
            b.setFixedSize(60, 60)
            b.setStyleSheet(f"QPushButton {{ background: {col}; border: 3px solid #777; border-radius: 27px;"
                            f" min-width: 54px; max-width: 54px; min-height: 54px; max-height: 54px; padding: 0; }}"
                            f"QPushButton:checked {{ border: 5px solid #6fd1a8; }}")
            b.clicked.connect(lambda _=False, c=col: self.set_tool("pen", c))
            group.addButton(b)
            row.addWidget(b)
            if col == self.color:
                b.setChecked(True)
        for label, mode in ((_t("Fosforlu"), "marker"), (_t("Silgi"), "erase")):
            b = QPushButton(label)
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, m=mode: self.set_tool(m))
            group.addButton(b)
            row.addWidget(b)
        self.thick = QPushButton(_t("Kalın"))
        self.thick.setCheckable(True)
        self.thick.toggled.connect(lambda on: setattr(self, "pen_w", 14 if on else 6))
        row.addWidget(self.thick)
        for label, fn in ((_t("Geri al"), self.undo), (_t("Temizle"), self.clear)):
            b = QPushButton(label)
            b.clicked.connect(fn)
            row.addWidget(b)
        tb = QPushButton(_t("Tahtaya dön"))
        tb.setToolTip(_t("Çizimleri silmeden beyaz tahtaya geçer"))
        tb.clicked.connect(self.to_board)
        row.addWidget(tb)
        done = QPushButton(_t("Bitir"))
        done.setObjectName("done")
        done.clicked.connect(self.close)
        row.addWidget(done)
        bar.setStyleSheet("""
            QFrame#bar { background: rgba(30, 38, 34, 235); border-radius: 22px; }
            QPushButton { min-height: 58px; min-width: 84px; font-size: 18px; font-weight: 600; color: white;
                          background: #2f3d37; border: 2px solid #46574f; border-radius: 16px; padding: 0 12px; }
            QPushButton:checked { background: #0f7a55; border-color: #6fd1a8; }
            QPushButton#done { background: #0f7a55; border-color: #0f7a55; }
        """)
        bar.adjustSize()
        self.bar = bar

    def to_board(self):
        if self.board is None:
            from tahta import Tahta
            self.board = Tahta()
            self.board.overlay = self
        self.hide()
        self.board.showFullScreen()
        self.board.raise_()
        self.board.activateWindow()

    def closeEvent(self, e):
        self.strokes.clear()
        if e.spontaneous() and self.board is not None and not self.board.isVisible():
            self.board.sessiz_kaydet()
            e.accept()
            QTimer.singleShot(0, QApplication.quit)
            return
        if self.board is not None and getattr(self, "back", False) and not self.board.isVisible():
            self.board.showFullScreen()
        e.accept()

    def resizeEvent(self, e):
        self.bar.adjustSize()
        self.bar.move((self.width() - self.bar.width()) // 2, self.height() - self.bar.height() - 24)
        super().resizeEvent(e)

    def set_tool(self, mode, color=None):
        self.mode = mode
        if color:
            self.color = color

    def new_stroke(self, pos):
        if self.mode == "erase":
            s = Stroke("#000000", 48, erase=True)
        elif self.mode == "marker":
            c = QColor("#ffeb3b")
            c.setAlpha(110)
            s = Stroke(c, 30)
        else:
            s = Stroke(self.color, self.pen_w)
        s.path.moveTo(pos)
        s.path.lineTo(pos + QPointF(0.1, 0.1))
        return s

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.current = self.new_stroke(e.position())
            self.strokes.append(self.current)
            self.update()

    def mouseMoveEvent(self, e):
        if self.current:
            self.current.path.lineTo(e.position())
            self.update()

    def mouseReleaseEvent(self, e):
        self.current = None

    def undo(self):
        if self.strokes:
            self.strokes.pop()
            self.update()

    def clear(self):
        self.strokes.clear()
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(0, 0, 0, 2))
        for s in self.strokes:
            pen = QPen(s.color, s.width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            if s.erase:
                p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
                p.strokePath(s.path, pen)
                p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
                p.strokePath(s.path, QPen(QColor(0, 0, 0, 2), s.width, Qt.PenStyle.SolidLine,
                                          Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            else:
                p.strokePath(s.path, pen)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.close()
        elif e.key() == Qt.Key.Key_Z and e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.undo()


def main():
    app = QApplication(sys.argv)
    app.setDesktopFileName("okulix-tahta")
    w = Overlay()
    w.showFullScreen()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
