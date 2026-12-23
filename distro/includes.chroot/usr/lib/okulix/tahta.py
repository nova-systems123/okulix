#!/usr/bin/python3
# OKULIX Tahta — the OKULIX whiteboard (replaces OpenBoard).
# Copyright (C) 2026 Rüzgar Cengiz
# SPDX-License-Identifier: GPL-3.0-or-later

import sys as _sys_; "/usr/lib/okulix" in _sys_.path or _sys_.path.insert(1, "/usr/lib/okulix")
from dil import _t  # OKULIX: Turkish / English  # noqa: E402
import base64
import datetime as dt
import time
import json
import math
import os
import signal
import sys

from PyQt6.QtCore import QByteArray, QBuffer, QEvent, QMarginsF, QPoint, QPointF, QRectF, QSettings, QSize, QSizeF, Qt, QTimer
from PyQt6.QtGui import (QColor, QEventPoint, QFont, QFontMetricsF, QGuiApplication, QIcon, QImage, QPageLayout, QPageSize, QPainter,
                         QPainterPath, QPdfWriter, QPen, QPixmap, QPolygonF)
from PyQt6.QtWidgets import (QApplication, QFileDialog, QFrame, QGridLayout, QLabel, QPlainTextEdit,
                             QPushButton, QToolButton, QVBoxLayout, QHBoxLayout, QWidget)

try:
    from PyQt6.QtSvg import QSvgRenderer
except ImportError:
    QSvgRenderer = None

LESSONS = os.path.expanduser("~/Tahta Dersleri")
COLORS = ["#111111", "#1e63d6", "#e53935", "#1b9e4b", "#ff9800", "#8e24aa", "#ffffff"]
WIDTHS = [(_t("İnce"), 3), (_t("Orta"), 6), (_t("Kalın"), 12)]
BACKGROUNDS = [("ekran", _t("Ekran (şeffaf)")), ("bos", _t("Düz")), ("cizgili", _t("Çizgili")), ("kareli", _t("Kareli")), ("karatahta", _t("Kara tahta"))]
SHAPES = [("cizgi", _t("Çizgi")), ("ok", _t("Ok")), ("dikdortgen", _t("Dikdörtgen")), ("daire", _t("Daire"))]
CHALK = QColor("#21473a")

SVG = {
    "pen": '<path d="M4 20l4-1 11-11-3-3L5 16z"/><path d="M14 6l3 3"/>',
    "hl": '<path d="M9 14l-4 4v2h4l4-4"/><path d="M9 14l7-9 4 4-9 7z"/>',
    "er": '<path d="M7 20h11"/><path d="M4 15l9-9 6 6-7 7H8z"/>',
    "sh": '<rect x="3" y="13" width="8" height="8" rx="1"/><circle cx="17" cy="7" r="4"/><path d="M3 9l5-6 5 6z"/>',
    "tx": '<path d="M5 6V4h14v2"/><path d="M12 4v16"/><path d="M9 20h6"/>',
    "im": '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="2"/><path d="M21 17l-5-5-9 8"/>',
    "un": '<path d="M9 14L4 9l5-5"/><path d="M4 9h10a6 6 0 010 12h-3"/>',
    "re": '<path d="M15 14l5-5-5-5"/><path d="M20 9H10a6 6 0 000 12h3"/>',
    "ek": '<rect x="3" y="4" width="18" height="12" rx="1.5"/><path d="M8 20h8M12 16v4"/><path d="M8.5 12.5l5-5 1.5 1.5-5 5H8.5z"/>',
    "mn": '<circle cx="12" cy="5" r="1.6"/><circle cx="12" cy="12" r="1.6"/><circle cx="12" cy="19" r="1.6"/>',
    "l": '<path d="M15 18l-6-6 6-6"/>',
    "r": '<path d="M9 18l6-6-6-6"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "show": '<path d="M9 18l6-6-6-6"/>',
}
FALLBACK = {"pen": "K", "hl": "F", "er": "S", "sh": "◇", "tx": "T", "im": "R", "un": "↶", "re": "↷",
            "mn": "⋮", "ek": "E", "l": "‹", "r": "›", "plus": "+", "show": "›"}


def icon(name, size, color="#e8f1ec"):
    if QSvgRenderer is None:
        return QIcon()
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
           f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{SVG[name]}</svg>')
    r = QSvgRenderer(QByteArray(svg.encode()))
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    r.render(p)
    p.end()
    pm.setDevicePixelRatio(2)
    return QIcon(pm)


class Page:
    def __init__(self, bg="bos", pdf=None):
        self.bg, self.pdf = bg, pdf
        self.items, self.undo, self.redo = [], [], []

    def push(self, action):
        kind, data = action
        if kind == "add":
            self.items.append(data)
        elif kind == "clear":
            self.items = []
        self.undo.append(action)
        self.redo.clear()

    def do_undo(self):
        if not self.undo:
            return False
        kind, data = a = self.undo.pop()
        if kind == "add":
            self.items.remove(data)
        elif kind == "clear":
            self.items = list(data)
        self.redo.append(a)
        return True

    def do_redo(self):
        if not self.redo:
            return False
        kind, data = a = self.redo.pop()
        if kind == "add":
            self.items.append(data)
        elif kind == "clear":
            self.items = []
        self.undo.append(a)
        return True


def img_to_b64(img):
    buf = QBuffer()
    buf.open(QBuffer.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    return base64.b64encode(bytes(buf.data())).decode()


def b64_to_img(s):
    img = QImage()
    img.loadFromData(base64.b64decode(s), "PNG")
    return img


def paint_background(p, page, rect, scale=1.0, opaque=False):
    w, h = rect.width(), rect.height()
    if page.bg == "ekran":
        if opaque:
            p.fillRect(rect, QColor("#ffffff"))
        else:
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
            p.fillRect(rect, Qt.GlobalColor.transparent)
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        return
    if page.bg == "karatahta":
        p.fillRect(rect, CHALK)
        return
    p.fillRect(rect, QColor("#fdfdfb"))
    if page.bg == "pdf" and page.pdf is not None:
        img = page.pdf
        s = min(w / img.width(), h / img.height())
        tw, th = img.width() * s, img.height() * s
        p.drawImage(QRectF((w - tw) / 2, (h - th) / 2, tw, th), img)
    elif page.bg == "cizgili":
        p.setPen(QPen(QColor("#cfe0ee"), max(1, scale)))
        step = 40 * scale
        y = step * 2
        while y < h:
            p.drawLine(QPointF(0, y), QPointF(w, y))
            y += step
        p.setPen(QPen(QColor("#f2b8b8"), max(1, scale)))
        p.drawLine(QPointF(90 * scale, 0), QPointF(90 * scale, h))
    elif page.bg == "kareli":
        p.setPen(QPen(QColor("#e1e7ed"), max(1, scale)))
        step = 32 * scale
        x = 0.0
        while x < w:
            p.drawLine(QPointF(x, 0), QPointF(x, h))
            x += step
        y = 0.0
        while y < h:
            p.drawLine(QPointF(0, y), QPointF(w, y))
            y += step


def stroke_path(points):
    path = QPainterPath()
    if not points:
        return path
    path.moveTo(QPointF(*points[0]))
    if len(points) == 1:
        path.lineTo(QPointF(points[0][0] + 0.1, points[0][1] + 0.1))
    for i in range(1, len(points) - 1):
        x0, y0 = points[i]
        x1, y1 = points[i + 1]
        path.quadTo(QPointF(x0, y0), QPointF((x0 + x1) / 2, (y0 + y1) / 2))
    if len(points) > 1:
        path.lineTo(QPointF(*points[-1]))
    return path


def pen_for(color, width, alpha=255):
    c = QColor(color)
    c.setAlpha(alpha)
    return QPen(c, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)


def paint_item(p, it, images):
    t = it["type"]
    if t == "stroke":
        if it["tool"] == "er":
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
            p.strokePath(stroke_path(it["points"]), pen_for("#000", it["width"]))
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        elif it["tool"] == "hl":
            p.strokePath(stroke_path(it["points"]), pen_for(it["color"], it["width"], 110))
        else:
            p.strokePath(stroke_path(it["points"]), pen_for(it["color"], it["width"]))
    elif t == "shape":
        paint_shape(p, it["kind"], QPointF(*it["p1"]), QPointF(*it["p2"]), pen_for(it["color"], it["width"]))
    elif t == "text":
        f = QFont("Noto Sans", 10)
        f.setPixelSize(int(it["size"]))
        p.setFont(f)
        p.setPen(QColor(it["color"]))
        x, y = it["pos"]
        p.drawText(QRectF(x, y, 4000, 4000), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, it["text"])
    elif t == "image":
        img = images.get(it["key"])
        if img is not None:
            p.drawImage(QRectF(*it["rect"]), img)


def paint_shape(p, kind, a, b, pen):
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    if kind in ("cizgi", "ok"):
        p.drawLine(a, b)
        if kind == "ok":
            ang = math.atan2(b.y() - a.y(), b.x() - a.x())
            L = max(18, pen.widthF() * 4)
            for d in (math.radians(150), math.radians(-150)):
                p.drawLine(b, QPointF(b.x() + L * math.cos(ang + d), b.y() + L * math.sin(ang + d)))
    elif kind == "dikdortgen":
        p.drawRect(QRectF(a, b).normalized())
    elif kind == "daire":
        p.drawEllipse(QRectF(a, b).normalized())


class Canvas(QWidget):
    PALM_MIN = 70

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.layer = None
        self.bgimg = None
        self.base = None
        self.strokes = {}
        self.paths = {}
        self.pending = []
        self.cur = None
        self.placing = None
        self.single = None
        self.cache = {}
        self.snap = None
        self.last_touch = 0.0
        self.fingers_seen = self.palms_seen = 0
        self.palm_off = False
        self.setAttribute(Qt.WidgetAttribute.WA_AcceptTouchEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)

    @property
    def page(self):
        return self.app.pages[self.app.index]

    def busy(self):
        return bool(self.strokes or self.cur or (self.placing and getattr(self, "drag_from", None) is not None))

    def new_layer(self):
        img = QImage(self.size(), QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(Qt.GlobalColor.transparent)
        return img

    def rebuild(self):
        if self.width() < 2 or self.height() < 2:
            return
        self.strokes.clear()
        self.paths.clear()
        self.pending, self.base, self.snap = [], None, None
        self.layer = self.new_layer()
        p = QPainter(self.layer)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for it in self.page.items:
            paint_item(p, it, self.app.images)
        p.end()
        self.update()

    def show_page(self, old):
        if old is not None and self.layer is not None and old is not self.page:
            self.cache.pop(old, None)
            self.cache[old] = self.layer
            per = max(1, self.width() * self.height() * 4)
            while len(self.cache) > max(1, min(6, (48 << 20) // per)):
                self.cache.pop(next(iter(self.cache)))
        self.bgimg = None
        self.snap = None
        lay = self.cache.pop(self.page, None)
        if lay is not None and lay.size() == self.size():
            self.strokes.clear()
            self.paths.clear()
            self.pending, self.base, self.cur = [], None, None
            self.layer = lay
            self.update()
        else:
            self.rebuild()

    def undo_fast(self, depth):
        sn, self.snap = self.snap, None
        if sn is not None and sn[0] is self.page and sn[1] == depth and sn[2].size() == self.size():
            self.layer = sn[2]
            self.update()
            return True
        return False

    def forget(self):
        self.cache.clear()
        self.bgimg = None

    def background(self):
        if self.bgimg is None or self.bgimg.size() != self.size():
            img = QImage(self.size(), QImage.Format.Format_ARGB32_Premultiplied)
            p = QPainter(img)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            paint_background(p, self.page, QRectF(img.rect()))
            p.end()
            self.bgimg = img
        return self.bgimg

    def paint_on_layer(self, items, before=None):
        if self.layer is None:
            self.rebuild()
            return
        before = before if before is not None else QImage(self.layer)
        pg = self.page
        self.snap = (pg, len(pg.undo), before) if len(items) == 1 else None
        p = QPainter(self.layer)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF()
        for it in items:
            paint_item(p, it, self.app.images)
            box = box.united(item_box(it))
        p.end()
        self.update(box.toAlignedRect().intersected(self.rect()))

    def resizeEvent(self, e):
        self.cache.clear()
        self.bgimg = None
        self.rebuild()

    def paintEvent(self, e):
        p = QPainter(self)
        r = e.rect()
        if self.page.bg == "ekran":
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
            p.drawImage(r, self.background(), r)
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        else:
            p.drawImage(r, self.background(), r)
        if self.layer is not None and self.layer.size() == self.size():
            p.drawImage(r, self.layer, r)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for k, path in self.paths.items():
            s = self.strokes.get(k)
            if s:
                p.strokePath(path, pen_for(s["color"], s["width"], 110))
                if len(s["points"]) > 1:
                    a, b = s["points"][-2], s["points"][-1]
                    p.setPen(pen_for(s["color"], s["width"], 110))
                    p.drawLine(QPointF((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), QPointF(*b))
        c = self.cur
        if c:
            paint_shape(p, c["kind"], QPointF(*c["p1"]), QPointF(*c["p2"]), pen_for(c["color"], c["width"]))
        if self.placing:
            pr = QRectF(*self.placing["rect"])
            img = self.app.images.get(self.placing["key"])
            if img is not None:
                p.drawImage(pr, img)
            p.setPen(QPen(QColor("#0f7a55"), 3, Qt.PenStyle.DashLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(pr)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#0f7a55"))
            p.drawEllipse(pr.bottomRight(), 22, 22)

    def stroke_begin(self, key, pos, tool=None, width=None):
        a = self.app
        tool = tool or a.tool
        if self.layer is None:
            self.rebuild()
        if not self.strokes:
            self.base = QImage(self.layer)
        if width is None:
            width = {"pen": a.pen_w, "hl": a.pen_w * 4 + 10, "er": a.pen_w * 6 + 30}[tool]
        s = {"type": "stroke", "tool": tool, "color": a.color, "width": width,
             "points": [[round(pos.x(), 1), round(pos.y(), 1)]]}
        self.strokes[key] = s
        if tool == "hl":
            path = QPainterPath()
            path.moveTo(pos)
            self.paths[key] = path
            self.update_near(s["points"], width)
        else:
            self.draw_segment(s)

    def stroke_move(self, key, pos):
        s = self.strokes.get(key)
        if not s:
            return
        pts = s["points"]
        last = pts[-1]
        if abs(pos.x() - last[0]) + abs(pos.y() - last[1]) < 1.5:
            return
        pts.append([round(pos.x(), 1), round(pos.y(), 1)])
        if s["tool"] == "hl":
            if len(pts) >= 3:
                (x0, y0), (x1, y1) = pts[-2], pts[-1]
                self.paths[key].quadTo(QPointF(x0, y0), QPointF((x0 + x1) / 2, (y0 + y1) / 2))
            self.update_near(pts[-3:], s["width"])
        else:
            self.draw_segment(s)

    def stroke_end(self, key):
        s = self.strokes.pop(key, None)
        self.paths.pop(key, None)
        if not s:
            return
        self.page.push(("add", s))
        self.app.dirty = True
        self.pending.append(s)
        if not self.strokes:
            before = self.base
            if before is not None:
                self.layer = QImage(before)
            self.base = None
            done, self.pending = self.pending, []
            self.paint_on_layer(done, before)
        self.app.update_buttons()

    def update_near(self, pts, width):
        xs = [x for x, _ in pts]
        ys = [y for _, y in pts]
        m = width + 4
        self.update(int(min(xs) - m), int(min(ys) - m), int(max(xs) - min(xs) + 2 * m), int(max(ys) - min(ys) + 2 * m))

    def draw_segment(self, c):
        pts = c["points"][-3:]
        p = QPainter(self.layer)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if c["tool"] == "er":
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
            p.strokePath(stroke_path(pts), pen_for("#000", c["width"]))
        else:
            p.strokePath(stroke_path(pts), pen_for(c["color"], c["width"]))
        p.end()
        self.update_near(pts, c["width"])

    def press_at(self, pos):
        a = self.app
        if a.sheet_tap():
            return
        a.close_flyouts()
        if self.placing:
            r = QRectF(*self.placing["rect"])
            br = r.bottomRight()
            self.resizing = abs(pos.x() - br.x()) < 40 and abs(pos.y() - br.y()) < 40
            if self.resizing or r.contains(pos):
                self.drag_from = pos
                return
            self.finish_placing()
            return
        if a.tool == "tx":
            a.text_editor(pos)
            return
        if a.tool == "sh":
            self.cur = {"type": "shape", "kind": a.shape, "color": a.color, "width": a.pen_w,
                        "p1": [pos.x(), pos.y()], "p2": [pos.x(), pos.y()]}
            return
        self.stroke_begin("m", pos)

    def move_at(self, pos):
        if self.placing and getattr(self, "drag_from", None) is not None:
            d = pos - self.drag_from
            self.drag_from = pos
            r = self.placing["rect"]
            if getattr(self, "resizing", False):
                ratio = r[3] / max(1, r[2])
                nw = max(60, r[2] + d.x())
                self.placing["rect"] = [r[0], r[1], nw, nw * ratio]
            else:
                self.placing["rect"] = [r[0] + d.x(), r[1] + d.y(), r[2], r[3]]
            self.update()
            return
        c = self.cur
        if c:
            old = item_box(c)
            c["p2"] = [pos.x(), pos.y()]
            self.update(old.united(item_box(c)).toAlignedRect())
            return
        self.stroke_move("m", pos)

    def release_at(self):
        if self.placing:
            self.drag_from = None
            return
        c, self.cur = self.cur, None
        if c:
            if abs(c["p1"][0] - c["p2"][0]) + abs(c["p1"][1] - c["p2"][1]) < 6:
                self.update(item_box(c).toAlignedRect())
                return
            self.page.push(("add", c))
            self.app.dirty = True
            self.paint_on_layer([c])
            self.app.update_buttons()
            return
        self.stroke_end("m")

    def from_touch(self):
        return time.monotonic() - self.last_touch < 0.6

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and not self.from_touch():
            self.press_at(e.position())

    def mouseMoveEvent(self, e):
        if not self.from_touch():
            self.move_at(e.position())

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and not self.from_touch():
            self.release_at()

    def is_palm(self, tp):
        d = tp.ellipseDiameters()
        size = max(d.width(), d.height())
        if size <= 0 or self.palm_off:
            return False
        if size < max(self.PALM_MIN, self.height() * 0.07):
            self.fingers_seen += 1
            return False
        self.palms_seen += 1
        if self.palms_seen >= 8 and self.palms_seen > 4 * self.fingers_seen:
            self.palm_off = True
        return self.fingers_seen > 0 and not self.palm_off

    def event(self, e):
        t = e.type()
        if t not in (QEvent.Type.TouchBegin, QEvent.Type.TouchUpdate, QEvent.Type.TouchEnd, QEvent.Type.TouchCancel):
            return super().event(e)
        self.last_touch = time.monotonic()
        a = self.app
        multi = a.tool in ("pen", "hl", "er") and not self.placing
        for tp in e.points():
            st, pos, tid = tp.state(), tp.position(), tp.id()
            if st == QEventPoint.State.Pressed:
                if not self.strokes and self.single is None and a.sheet_tap():
                    continue
                if multi:
                    if self.single is None and not self.strokes:
                        a.close_flyouts()
                    if a.tool in ("pen", "hl") and self.is_palm(tp):
                        d = tp.ellipseDiameters()
                        self.stroke_begin(tid, pos, tool="er", width=max(60.0, d.width(), d.height()))
                    else:
                        self.stroke_begin(tid, pos)
                elif self.single is None:
                    self.single = tid
                    self.press_at(pos)
            elif st == QEventPoint.State.Released or t == QEvent.Type.TouchCancel:
                if tid == self.single:
                    self.single = None
                    self.release_at()
                else:
                    self.stroke_end(tid)
            elif st == QEventPoint.State.Updated:
                if tid == self.single:
                    self.move_at(pos)
                else:
                    self.stroke_move(tid, pos)
        if t in (QEvent.Type.TouchEnd, QEvent.Type.TouchCancel):
            for k in [k for k in self.strokes if k != "m"]:
                self.stroke_end(k)
            if self.single is not None:
                self.single = None
                self.release_at()
        e.accept()
        return True

    def add_text_item(self, pos, text, color, size):
        it = {"type": "text", "text": text, "color": color, "size": size, "pos": [pos.x(), pos.y()]}
        self.page.push(("add", it))
        self.app.dirty = True
        self.paint_on_layer([it])
        self.app.update_buttons()

    def start_placing(self, key, img):
        w, h = self.width(), self.height()
        s = min(1.0, 0.6 * w / img.width(), 0.6 * h / img.height())
        tw, th = img.width() * s, img.height() * s
        self.placing = {"type": "image", "key": key, "rect": [(w - tw) / 2, (h - th) / 2, tw, th]}
        self.drag_from = None
        self.app.toast(_t("Resmi sürükleyin, köşedeki yeşil noktayla büyütün; bitince boş bir yere dokunun."))
        self.update()

    def finish_placing(self):
        it, self.placing = self.placing, None
        self.drag_from = None
        self.page.push(("add", it))
        self.app.dirty = True
        self.paint_on_layer([it])
        self.update()
        self.app.update_buttons()


def item_box(it):
    t = it["type"]
    if t == "stroke":
        xs = [x for x, _ in it["points"]]
        ys = [y for _, y in it["points"]]
        m = it["width"] / 2 + 3
        return QRectF(min(xs) - m, min(ys) - m, max(xs) - min(xs) + 2 * m, max(ys) - min(ys) + 2 * m)
    if t == "shape":
        m = max(20, it["width"] * 4) + 4
        return QRectF(QPointF(*it["p1"]), QPointF(*it["p2"])).normalized().adjusted(-m, -m, m, m)
    if t == "text":
        f = QFont("Noto Sans", 10)
        f.setPixelSize(max(1, int(it["size"])))
        br = QFontMetricsF(f).boundingRect(QRectF(0, 0, 4000, 4000), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop), it["text"])
        return br.translated(*it["pos"]).adjusted(-4, -4, 4, 4)
    if t == "image":
        return QRectF(*it["rect"]).adjusted(-4, -4, 4, 4)
    return QRectF(0, 0, 10 ** 5, 10 ** 5)


class RailButton(QToolButton):

    def __init__(self, name, label, size, checkable=False):
        super().__init__()
        self.label = label
        self.setToolTip(label)
        self.setCheckable(checkable)
        self.setFixedSize(size, size)
        self.setIconSize(QSize(int(size * 0.55), int(size * 0.55)))
        if QSvgRenderer is not None:
            self.setIcon(icon(name, int(size * 0.55)))
        else:
            self.setText(FALLBACK[name])
        self.hold = QTimer(self)
        self.hold.setSingleShot(True)
        self.hold.timeout.connect(self.show_name)

    def show_name(self):
        self.held = True
        w = self.window()
        if hasattr(w, "toast"):
            w.toast(self.label, anchor=self)

    def mousePressEvent(self, e):
        self.held = False
        self.hold.start(550)
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        self.hold.stop()
        if getattr(self, "held", False):
            self.held = False
            self.setDown(False)
            e.accept()
            return
        super().mouseReleaseEvent(e)


class Grip(QWidget):
    def __init__(self, rail, size):
        super().__init__(rail)
        self.rail = rail
        self.setFixedSize(size, int(size * 0.42))
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setToolTip(_t("Sürükleyerek taşıyın"))
        self.off = None

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#8ea69a"))
        r = max(2.0, self.height() / 9)
        cx, cy = self.width() / 2, self.height() / 2
        for dx in (-2.4, 0, 2.4):
            for dy in (-1.2, 1.2):
                p.drawEllipse(QPointF(cx + dx * r * 1.6, cy + dy * r * 1.6), r, r)

    def mousePressEvent(self, e):
        self.off = e.globalPosition().toPoint() - self.rail.pos()
        self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        if self.off is not None:
            self.rail.move_to(e.globalPosition().toPoint() - self.off)

    def mouseReleaseEvent(self, e):
        self.off = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.rail.snap()


class Rail(QFrame):
    def __init__(self, app, B):
        super().__init__(app)
        self.app = app
        self.setObjectName("rail")
        lay = QVBoxLayout(self)
        m = max(4, B // 10)
        lay.setContentsMargins(m, m, m, m)
        lay.setSpacing(max(2, B // 18))
        lay.addWidget(Grip(self, B), 0, Qt.AlignmentFlag.AlignHCenter)
        self.b = {}
        def add(name, label, checkable=False):
            btn = RailButton(name, label, B, checkable)
            lay.addWidget(btn, 0, Qt.AlignmentFlag.AlignHCenter)
            self.b[name] = btn
            return btn
        def sep():
            s = QFrame()
            s.setFixedSize(int(B * 0.6), 1)
            s.setStyleSheet("background:#4a5a53;")
            lay.addWidget(s, 0, Qt.AlignmentFlag.AlignHCenter)
        for name, label in (("pen", _t("Kalem")), ("hl", _t("Fosforlu kalem")), ("er", _t("Silgi"))):
            add(name, label, True).clicked.connect(lambda _=False, n=name: app.set_tool(n))
        self.colorbtn = QToolButton()
        self.colorbtn.setFixedSize(B, B)
        self.colorbtn.setToolTip(_t("Renk ve kalınlık"))
        self.colorbtn.clicked.connect(lambda: app.open_flyout("renk", self.colorbtn))
        lay.addWidget(self.colorbtn, 0, Qt.AlignmentFlag.AlignHCenter)
        sep()
        add("sh", _t("Şekiller"), True).clicked.connect(lambda: app.open_flyout("sekil", self.b["sh"]))
        add("tx", _t("Yazı"), True).clicked.connect(lambda: app.set_tool("tx"))
        add("im", _t("Resim ekle")).clicked.connect(app.insert_image)
        sep()
        add("un", _t("Geri al")).clicked.connect(app.undo)
        add("re", _t("İleri al")).clicked.connect(app.redo)
        sep()
        add("ek", _t("Ekran ↔ Akıllı tahta")).clicked.connect(app.screen_mode)
        add("mn", _t("Daha fazla")).clicked.connect(lambda: app.open_flyout("menu", self.b["mn"]))
        self.adjustSize()

    def set_color_icon(self, color, width):
        B = self.colorbtn.width()
        pm = QPixmap(B * 2, B * 2)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = B * 0.62 * (0.75 + width / 24)
        p.setBrush(QColor(color))
        p.setPen(QPen(QColor("#ffffff"), B * 0.12))
        p.drawEllipse(QPointF(B, B), r, r)
        p.end()
        pm.setDevicePixelRatio(2)
        self.colorbtn.setIcon(QIcon(pm))
        self.colorbtn.setIconSize(QSize(B, B))

    def move_to(self, pt):
        W, H = self.app.width(), self.app.height()
        x = min(max(0, pt.x()), W - self.width())
        y = min(max(0, pt.y()), H - self.height())
        self.move(x, y)
        self.app.place_pagebar()

    def snap(self):
        W = self.app.width()
        x, y = self.x(), self.y()
        edge = max(60, W // 14)
        gap = 10
        if x < edge:
            x = gap
        elif x + self.width() > W - edge:
            x = W - self.width() - gap
        self.move(x, y)
        s = QSettings("OKULIX", _t("Tahta"))
        s.setValue("rail_x", x / max(1, W))
        s.setValue("rail_y", y / max(1, self.app.height()))
        self.app.place_pagebar()


class Tahta(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(_t("OKULIX Tahta"))
        self.setWindowIcon(QIcon.fromTheme("okulix-tahta"))
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        scr = QGuiApplication.primaryScreen().size()
        self.B = max(40, min(64, scr.height() // 21))
        self.pages, self.index = [Page("ekran")], 0
        self.rev = self.saved_rev = 0
        self.kurtarma, self.oto_yeni, self.sheetw, self._b64 = None, False, None, {}
        self.images, self.dirty, self.file = {}, False, None
        self.tool, self.color, self.pen_w, self.shape = "pen", COLORS[1], 6, "cizgi"
        self.canvas = Canvas(self)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.canvas)
        self.rail = Rail(self, self.B)
        self.build_pagebar()
        self.build_showtab()
        self.flyout = None
        self.toastw = QLabel(self)
        self.toastw.setObjectName("toast")
        self.toastw.hide()
        self.toast_t = QTimer(self)
        self.toast_t.setSingleShot(True)
        self.toast_t.timeout.connect(self.toastw.hide)
        self.setStyleSheet(STYLE.replace("@B", str(self.B)).replace("@R", str(self.B // 3)))
        self.set_tool("pen")
        self.rail.set_color_icon(self.color, self.pen_w)
        self.oto = QTimer(self, interval=60_000, timeout=self.otomatik_kaydet)
        self.oto.start()

    @property
    def dirty(self):
        return self._dirty

    @dirty.setter
    def dirty(self, v):
        self._dirty = v
        if v:
            self.rev += 1

    def build_pagebar(self):
        self.pagebar = QFrame(self)
        self.pagebar.setObjectName("rail")
        h = QHBoxLayout(self.pagebar)
        m = max(4, self.B // 10)
        h.setContentsMargins(m, m, m, m)
        h.setSpacing(m)
        s = int(self.B * 0.85)
        self.prevb = RailButton("l", _t("Önceki sayfa"), s)
        self.prevb.clicked.connect(lambda: self.go(self.index - 1))
        self.pagelbl = QLabel("1 / 1")
        self.pagelbl.setObjectName("pagelbl")
        self.nextb = RailButton("r", _t("Sonraki sayfa"), s)
        self.nextb.clicked.connect(lambda: self.go(self.index + 1))
        self.addb = RailButton("plus", _t("Yeni sayfa"), s)
        self.addb.setObjectName("green")
        self.addb.clicked.connect(self.new_page)
        for w in (self.prevb, self.pagelbl, self.nextb, self.addb):
            h.addWidget(w)
        self.pagebar.adjustSize()

    def build_showtab(self):
        self.showtab = QPushButton("›", self)
        self.showtab.setObjectName("showtab")
        self.showtab.setToolTip(_t("Araçları göster"))
        self.showtab.setFixedSize(int(self.B * 0.6), int(self.B * 1.6))
        self.showtab.clicked.connect(self.unhide)
        self.showtab.hide()

    restored = False

    def showEvent(self, e):
        QTimer.singleShot(300, self.restore_rail)

    def restore_rail(self):
        self.restored = True
        s = QSettings("OKULIX", _t("Tahta"))
        fx, fy = float(s.value("rail_x", 0.0)), float(s.value("rail_y", 0.06))
        self.rail.move(int(fx * self.width()), int(fy * self.height()))
        self.rail.move_to(self.rail.pos())
        self.rail.snap()

    def resizeEvent(self, e):
        if self.restored and self.rail.isVisible():
            self.rail.move_to(self.rail.pos())
        self.place_pagebar()

    def rail_left(self):
        return self.rail.x() + self.rail.width() / 2 < self.width() / 2

    def place_pagebar(self):
        self.pagebar.adjustSize()
        m = 12
        y = self.height() - self.pagebar.height() - m
        x = self.width() - self.pagebar.width() - m if self.rail_left() else m
        self.pagebar.move(x, y)
        self.pagebar.raise_()
        self.rail.raise_()

    def set_tool(self, t):
        self.tool = t
        for n in ("pen", "hl", "er", "sh", "tx"):
            self.rail.b[n].setChecked(n == t)
        if self.canvas.placing:
            self.canvas.finish_placing()

    def set_color(self, c):
        self.color = c
        if self.tool in ("er",):
            self.set_tool("pen")
        self.rail.set_color_icon(self.color, self.pen_w)

    def set_width(self, w):
        self.pen_w = w
        self.rail.set_color_icon(self.color, self.pen_w)

    def update_buttons(self):
        pg = self.pages[self.index]
        self.rail.b["un"].setEnabled(bool(pg.undo))
        self.rail.b["re"].setEnabled(bool(pg.redo))
        t = f"{self.index + 1} / {len(self.pages)}"
        if t != self.pagelbl.text():
            self.pagelbl.setText(t)
            if getattr(self, "pagebar", None) is not None and getattr(self, "rail", None) is not None:
                self.place_pagebar()
        self.prevb.setEnabled(self.index > 0)
        self.nextb.setEnabled(self.index < len(self.pages) - 1)

    def undo(self):
        depth = len(self.pages[self.index].undo)
        if self.pages[self.index].do_undo():
            self.dirty = True
            if not self.canvas.undo_fast(depth):
                self.canvas.rebuild()
        self.update_buttons()

    def redo(self):
        if self.pages[self.index].do_redo():
            self.dirty = True
            self.canvas.rebuild()
        self.update_buttons()

    def go(self, i):
        if 0 <= i < len(self.pages):
            if self.canvas.placing:
                self.canvas.finish_placing()
            old = self.pages[self.index] if 0 <= self.index < len(self.pages) else None
            self.index = i
            dark = self.pages[i].bg == "karatahta"
            if dark and self.color == "#111111":
                self.set_color("#ffffff")
            elif not dark and self.color == "#ffffff":
                self.set_color("#111111")
            self.canvas.show_page(old)
            self.update_buttons()

    def new_page(self):
        bg = self.pages[self.index].bg
        self.pages.insert(self.index + 1, Page("bos" if bg in ("pdf", "ekran") else bg))
        self.dirty = True
        self.go(self.index + 1)

    def set_background(self, bg):
        pg = self.pages[self.index]
        pg.bg, pg.pdf = bg, None
        if bg == "karatahta" and self.color == "#111111":
            self.set_color("#ffffff")
        elif bg != "karatahta" and self.color == "#ffffff":
            self.set_color("#111111")
        self.dirty = True
        self.canvas.bgimg = None
        self.canvas.update()

    def clear_page(self):
        pg = self.pages[self.index]
        if pg.items:
            pg.push(("clear", list(pg.items)))
            self.dirty = True
            self.canvas.rebuild()
            self.update_buttons()
            self.toast(_t("Sayfa temizlendi. Geri almak için ↶"))

    def hide_tools(self):
        self.close_flyouts()
        self.rail.hide()
        self.pagebar.hide()
        left = self.rail_left()
        self.showtab.setText("›" if left else "‹")
        y = self.rail.y() + 10
        self.showtab.move(0 if left else self.width() - self.showtab.width(), y)
        self.showtab.show()
        self.showtab.raise_()

    def unhide(self):
        self.showtab.hide()
        self.rail.show()
        self.pagebar.show()
        self.place_pagebar()

    def close_flyouts(self):
        if self.flyout is not None:
            self.flyout.deleteLater()
            self.flyout = None
            for n in ("sh",):
                self.rail.b[n].setChecked(self.tool == n)

    def open_flyout(self, kind, anchor):
        was = self.flyout is not None and self.flyout.property("kind") == kind
        self.close_flyouts()
        if was:
            return
        f = QFrame(self)
        f.setObjectName("rail")
        f.setProperty("kind", kind)
        g = QGridLayout(f)
        m = max(6, self.B // 8)
        g.setContentsMargins(m, m, m, m)
        g.setSpacing(m)
        s = int(self.B * 0.9)
        if kind == "renk":
            for i, c in enumerate(COLORS):
                b = QPushButton()
                b.setFixedSize(s, s)
                b.setObjectName("swatch")
                b.setStyleSheet(f"background:{c}; border-radius:{s // 2}px;"
                                f"border:{4 if c == self.color else 2}px solid {'#6fd1a8' if c == self.color else '#6c7a73'};")
                b.clicked.connect(lambda _=False, c=c: (self.set_color(c), self.close_flyouts()))
                g.addWidget(b, 0, i)
            for i, (lbl, w) in enumerate(WIDTHS):
                b = QPushButton(lbl)
                b.setObjectName("chip")
                b.setProperty("on", w == self.pen_w)
                b.clicked.connect(lambda _=False, w=w: (self.set_width(w), self.close_flyouts()))
                g.addWidget(b, 1, i * 2, 1, 2)
        elif kind == "sekil":
            for i, (k, lbl) in enumerate(SHAPES):
                b = QPushButton(lbl)
                b.setObjectName("chip")
                b.setProperty("on", self.tool == "sh" and self.shape == k)
                b.clicked.connect(lambda _=False, k=k: (setattr(self, "shape", k), self.set_tool("sh"), self.close_flyouts()))
                g.addWidget(b, i // 2, i % 2)
        elif kind == "menu":
            items = [(_t("Arka plan…"), lambda: self.open_flyout("arka", anchor)), (_t("PDF aç"), self.open_pdf),
                     (_t("Kaydet"), self.save), (_t("Kayıtlı ders aç"), self.open_lesson), (_t("Sayfayı temizle"), self.clear_page),
                     (_t("Araçları gizle"), self.hide_tools), (_t("Kapat"), self.kullanici_kapat)]
            for i, (lbl, fn) in enumerate(items):
                b = QPushButton(lbl)
                b.setObjectName("menuitem")
                b.clicked.connect(lambda _=False, fn=fn: (self.close_flyouts(), QTimer.singleShot(60, fn)))
                g.addWidget(b, i, 0)
        elif kind == "arka":
            cur = self.pages[self.index].bg
            for i, (k, lbl) in enumerate(BACKGROUNDS):
                b = QPushButton(lbl)
                b.setObjectName("chip")
                b.setProperty("on", cur == k)
                b.clicked.connect(lambda _=False, k=k: (self.set_background(k), self.close_flyouts()))
                g.addWidget(b, i // 2, i % 2)
        f.adjustSize()
        a = anchor.mapTo(self, QPoint(0, 0))
        gap = 10
        if self.rail_left():
            x = self.rail.x() + self.rail.width() + gap
        else:
            x = self.rail.x() - f.width() - gap
        y = min(max(8, a.y() + anchor.height() // 2 - f.height() // 2), self.height() - f.height() - 8)
        f.move(x, y)
        f.show()
        f.raise_()
        self.flyout = f

    def insert_image(self):
        self.close_flyouts()
        QApplication.processEvents()
        start = next((d for d in (os.path.expanduser("~/Telefondan Gelenler"), os.path.expanduser("~/Resimler"),
                                  os.path.expanduser("~/Pictures")) if os.path.isdir(d)), os.path.expanduser("~"))
        self.dosya_sec(_t("Resim seçin"), start, _t("Resimler (*.png *.jpg *.jpeg *.webp *.bmp *.gif)"), self.insert_image_file)

    def insert_image_file(self, path):
        img = QImage(path)
        if img.isNull():
            self.toast(_t("Bu resim açılamadı."))
            return
        if img.width() > 2400 or img.height() > 2400:
            img = img.scaled(2400, 2400, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        n = len(self.images) + 1
        while f"img{n}" in self.images:
            n += 1
        key = f"img{n}"
        self.images[key] = img
        self.canvas.start_placing(key, img)

    def open_pdf(self):
        try:
            from PyQt6.QtPdf import QPdfDocument
        except ImportError:
            self.toast(_t("PDF desteği bu sistemde kurulu değil."))
            return
        start = next((d for d in (os.path.expanduser("~/Belgeler"), os.path.expanduser("~/Documents")) if os.path.isdir(d)),
                     os.path.expanduser("~"))
        self.dosya_sec(_t("PDF seçin"), start, "PDF (*.pdf)", lambda path: self.open_pdf_file(path, QPdfDocument))

    def open_pdf_file(self, path, QPdfDocument):
        doc = QPdfDocument(self)
        doc.load(path)
        n = doc.pageCount()
        if n <= 0:
            self.toast(_t("Bu PDF açılamadı."))
            return
        if n > 60:
            self.toast(_t("İlk 60 sayfa açıldı."))
            n = 60
        W, H = self.canvas.width(), self.canvas.height()
        new = []
        for i in range(n):
            ps = doc.pagePointSize(i)
            s = min(W / ps.width(), H / ps.height()) * 1.5
            img = doc.render(i, QSize(int(ps.width() * s), int(ps.height() * s)))
            new.append(Page("pdf", img))
        empty = len(self.pages) == 1 and not self.pages[0].items and self.pages[0].bg != "pdf"
        if empty:
            self.pages, self.index = new, 0
            self.canvas.forget()
        else:
            self.pages[self.index + 1:self.index + 1] = new
            self.index += 1
        self.dirty = True
        self.go(self.index)
        self.toast(_t('{0} sayfa açıldı. Üstüne yazabilirsiniz.').format((n)))

    overlay = None

    def screen_mode(self, back=True):
        pg = self.pages[self.index]
        self.set_background("bos" if pg.bg == "ekran" else "ekran")
        self.toast(_t("Akıllı tahta") if pg.bg != "ekran" else _t("Ekrana yazma: ekranın üstüne yazıyorsunuz"))

    def save(self):
        os.makedirs(LESSONS, exist_ok=True)
        if not self.file:
            name = _t("Ders ") + dt.datetime.now().strftime("%Y-%m-%d %H.%M")
            self.file = os.path.join(LESSONS, name + ".tahta")
        base = self.file[:-6]
        try:
            self.write_pdf(base + ".pdf")
            self.write_tahta(self.file)
        except OSError as e:
            self.toast(_t('Kaydedilemedi: {0}').format((e.strerror or e)))
            return False
        self.dirty = False
        self.saved_rev = self.rev
        self.kurtarma_sil()
        self.toast(_t('Kaydedildi ✓  Tahta Dersleri / {0}').format((os.path.basename(base))))
        return True

    def write_pdf(self, path):
        w = QPdfWriter(path)
        w.setTitle(_t("OKULIX Tahta"))
        w.setCreator(_t("OKULIX Tahta"))
        cw0, ch0 = max(1, self.canvas.width()), max(1, self.canvas.height())
        w.setPageLayout(QPageLayout(QPageSize(QSizeF(297, 297 * ch0 / cw0), QPageSize.Unit.Millimeter, _t("OKULIX Tahta")),
                                    QPageLayout.Orientation.Portrait, QMarginsF(0, 0, 0, 0)))
        w.setResolution(150)
        p = QPainter(w)
        cw, ch = self.canvas.width(), self.canvas.height()
        for i, pg in enumerate(self.pages):
            if i:
                w.newPage()
            vp = p.viewport()
            s = min(vp.width() / cw, vp.height() / ch)
            p.save()
            p.translate((vp.width() - cw * s) / 2, (vp.height() - ch * s) / 2)
            p.scale(s, s)
            rect = QRectF(0, 0, cw, ch)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            paint_background(p, pg, rect, opaque=True)
            layer = QImage(cw, ch, QImage.Format.Format_ARGB32_Premultiplied)
            layer.fill(Qt.GlobalColor.transparent)
            lp = QPainter(layer)
            lp.setRenderHint(QPainter.RenderHint.Antialiasing)
            for it in pg.items:
                paint_item(lp, it, self.images)
            lp.end()
            p.drawImage(rect, layer)
            p.restore()
        p.end()

    def write_tahta(self, path):
        data = {"version": 1, "size": [self.canvas.width(), self.canvas.height()],
                "images": {k: self.b64(v) for k, v in self.images.items()},
                "pages": [{"bg": pg.bg, "pdf": self.b64(pg.pdf) if pg.pdf is not None else None,
                           "items": pg.items} for pg in self.pages]}
        tmp = path + ".part"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, separators=(",", ":"))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)

    def b64(self, img):
        hit = self._b64.get(id(img))
        if hit is None or hit[0] is not img:
            hit = self._b64[id(img)] = (img, img_to_b64(img))
        return hit[1]

    def otomatik_kaydet(self):
        if not self.dirty or self.rev == self.saved_rev:
            return
        if self.canvas.busy():
            QTimer.singleShot(3000, self.otomatik_kaydet)
            return
        try:
            os.makedirs(LESSONS, exist_ok=True)
            if not self.file:
                self.file = os.path.join(LESSONS, _t("Ders ") + dt.datetime.now().strftime("%Y-%m-%d %H.%M") + " (otomatik).tahta")
                self.oto_yeni = True
            if self.file.endswith("(otomatik).tahta"):
                hedef = self.file
            else:
                hedef = self.kurtarma = self.kurtarma or self.file[:-6] + " (otomatik).tahta"
            rev = self.rev
            self.write_tahta(hedef)
            self.saved_rev = rev
        except OSError:
            pass

    def kurtarma_sil(self):
        if self.kurtarma:
            try:
                os.remove(self.kurtarma)
            except OSError:
                pass
            self.kurtarma = None

    def open_lesson(self):
        if self.dirty:
            self.sheet(_t("Başka ders açmadan önce tahtadaki çalışma kaydedilsin mi?"),
                       [(_t("Kaydet"), lambda: self.save() and self.open_lesson(), True),
                        (_t("Kaydetme"), self.open_lesson_choose, False), (_t("Vazgeç"), None, False)])
            return
        self.open_lesson_choose()

    def open_lesson_choose(self):
        os.makedirs(LESSONS, exist_ok=True)
        self.dosya_sec(_t("Kayıtlı ders aç"), LESSONS, _t("OKULIX Tahta (*.tahta)"), self.load)

    def dosya_sec(self, title, start, filt, done):
        d = QFileDialog(self, title, start, filt)
        d.setFileMode(QFileDialog.FileMode.ExistingFile)
        d.setModal(False)
        d.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        d.fileSelected.connect(lambda p: p and QTimer.singleShot(0, lambda: done(p)))
        d.show()

    def load(self, path):
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            self.images = {k: b64_to_img(v) for k, v in data.get("images", {}).items()}
            ow, oh = data.get("size", [self.canvas.width(), self.canvas.height()])
            sx, sy = self.canvas.width() / ow, self.canvas.height() / oh
            pages = []
            for d in data["pages"]:
                pg = Page(d.get("bg", "bos"), b64_to_img(d["pdf"]) if d.get("pdf") else None)
                pg.items = [scale_item(it, sx, sy) for it in d.get("items", [])] if (sx, sy) != (1, 1) else d.get("items", [])
                pages.append(pg)
        except (OSError, ValueError, KeyError, TypeError) as e:
            self.toast(_t('Bu ders açılamadı: {0}').format((e)))
            return
        self.kurtarma_sil()
        self.pages, self.index, self.file, self.dirty = pages or [Page()], 0, path, False
        self.saved_rev, self.oto_yeni = self.rev, False
        self.canvas.forget()
        self.go(0)
        self.toast(_t("Ders açıldı. Kaldığınız yerden devam edebilirsiniz."))

    def sheet(self, text, buttons, top=False):
        self.close_sheet()
        f = QFrame(self)
        f.setObjectName("sheet")
        v = QVBoxLayout(f)
        m = max(14, self.B // 3)
        v.setContentsMargins(m, m, m, m)
        v.setSpacing(m)
        lbl = QLabel(text)
        lbl.setObjectName("sheettext")
        lbl.setWordWrap(True)
        v.addWidget(lbl)
        h = QHBoxLayout()
        h.setSpacing(m)
        for txt, fn, green in buttons:
            b = QPushButton(txt)
            b.setObjectName("sheetgo" if green else "sheetbtn")
            b.clicked.connect(lambda _=False, fn=fn: (self.close_sheet(), fn and QTimer.singleShot(0, fn)))
            h.addWidget(b)
        v.addLayout(h)
        f.setFixedWidth(min(self.width() - 40, max(560, self.B * 11)))
        f.adjustSize()
        f.move((self.width() - f.width()) // 2, m if top else (self.height() - f.height()) // 3)
        f.show()
        f.raise_()
        self.sheetw = f

    def sheet_tap(self):
        if self.sheetw is None:
            return False
        if self.sheetw.property("yazi"):
            return True
        self.close_sheet()
        return False

    def close_sheet(self):
        if self.sheetw is not None:
            self.sheetw.hide()
            self.sheetw.deleteLater()
            self.sheetw = None

    def text_editor(self, pos):
        self.close_sheet()
        f = QFrame(self)
        f.setObjectName("sheet")
        f.setProperty("yazi", True)
        v = QVBoxLayout(f)
        m = max(12, self.B // 4)
        v.setContentsMargins(m, m, m, m)
        v.setSpacing(m)
        size = 18 + self.pen_w * 4
        ed = QPlainTextEdit()
        ed.setObjectName("yazi")
        ed.setPlaceholderText(_t("Tahtaya yazılacak metin…"))
        ed.setStyleSheet(f"font-size:{max(18, size)}px; color:{self.color if self.color != '#ffffff' else '#111111'};")
        ed.setFixedHeight(max(120, size * 4))
        v.addWidget(ed)
        h = QHBoxLayout()
        h.setSpacing(m)
        color = self.color
        def yaz():
            t = ed.toPlainText()
            self.close_sheet()
            if t.strip():
                self.canvas.add_text_item(pos, t, color, size)
        ok = QPushButton(_t("Tahtaya yaz"))
        ok.setObjectName("sheetgo")
        ok.clicked.connect(yaz)
        no = QPushButton(_t("Vazgeç"))
        no.setObjectName("sheetbtn")
        no.clicked.connect(self.close_sheet)
        h.addWidget(ok)
        h.addWidget(no)
        v.addLayout(h)
        f.setFixedWidth(min(self.width() - 40, max(520, self.B * 10)))
        f.adjustSize()
        x = min(max(20, int(pos.x())), self.width() - f.width() - 20)
        y = max(20, min(int(pos.y()), self.height() // 2 - f.height()))
        f.move(x, y)
        f.show()
        f.raise_()
        self.sheetw = f
        ed.setFocus()

    def kullanici_kapat(self):
        if not self.dirty:
            self.close()
            return
        self.sheet(_t("Tahtadaki çalışma kaydedilsin mi?"),
                   [(_t("Kaydet"), self.kaydet_kapat, True), (_t("Kaydetme"), self.atla_kapat, False), (_t("Vazgeç"), None, False)])

    def kaydet_kapat(self):
        if self.save():
            self.close()

    def atla_kapat(self):
        self.kurtarma_sil()
        if self.oto_yeni and self.file:
            for f in (self.file, self.file[:-6] + ".pdf"):
                try:
                    os.remove(f)
                except OSError:
                    pass
        self._dirty = False
        self.close()

    def sessiz_kaydet(self):
        if not self.dirty:
            return
        try:
            os.makedirs(LESSONS, exist_ok=True)
            if not self.file:
                self.file = os.path.join(LESSONS, _t("Ders ") + dt.datetime.now().strftime("%Y-%m-%d %H.%M") + " (otomatik).tahta")
            self.write_tahta(self.file)
            self.dirty = False
            self.saved_rev = self.rev
            self.kurtarma_sil()
            self.write_pdf(self.file[:-6] + ".pdf")
        except OSError:
            pass

    def closeEvent(self, e):
        if self.dirty:
            self.sessiz_kaydet()
        self.close_sheet()
        for d in self.findChildren(QFileDialog):
            d.close()
        e.accept()
        QTimer.singleShot(0, QApplication.quit)

    def toast(self, msg, anchor=None):
        t = self.toastw
        t.setText(msg)
        t.adjustSize()
        if anchor is not None:
            a = anchor.mapTo(self, QPoint(0, 0))
            x = a.x() + anchor.width() + 12 if self.rail_left() else a.x() - t.width() - 12
            y = a.y() + (anchor.height() - t.height()) // 2
        else:
            x, y = (self.width() - t.width()) // 2, self.height() - t.height() - self.B * 2
        t.move(int(x), int(y))
        t.show()
        t.raise_()
        self.toast_t.start(2600)

    def keyPressEvent(self, e):
        k, mod = e.key(), e.modifiers()
        ctrl = mod & Qt.KeyboardModifier.ControlModifier
        if ctrl and k == Qt.Key.Key_Z:
            self.undo()
        elif ctrl and k == Qt.Key.Key_Y:
            self.redo()
        elif ctrl and k == Qt.Key.Key_S:
            self.save()
        elif k in (Qt.Key.Key_Right, Qt.Key.Key_PageDown):
            self.go(self.index + 1)
        elif k in (Qt.Key.Key_Left, Qt.Key.Key_PageUp):
            self.go(self.index - 1)
        elif k == Qt.Key.Key_Escape:
            self.close_flyouts()
            self.close_sheet()


def scale_item(it, sx, sy):
    it = dict(it)
    if it["type"] == "stroke":
        it["points"] = [[x * sx, y * sy] for x, y in it["points"]]
        it["width"] = it["width"] * min(sx, sy)
    elif it["type"] == "shape":
        it["p1"] = [it["p1"][0] * sx, it["p1"][1] * sy]
        it["p2"] = [it["p2"][0] * sx, it["p2"][1] * sy]
    elif it["type"] == "text":
        it["pos"] = [it["pos"][0] * sx, it["pos"][1] * sy]
        it["size"] = it["size"] * min(sx, sy)
    elif it["type"] == "image":
        x, y, w, h = it["rect"]
        it["rect"] = [x * sx, y * sy, w * sx, h * sy]
    return it


STYLE = """
QFrame#rail { background: rgba(30,40,36,235); border-radius: @Rpx; }
QToolButton { background: transparent; border: 0; border-radius: @Rpx; color: #e8f1ec; font-size: 20px; font-weight: 700; }
QToolButton:hover { background: #33433c; }
QToolButton:checked { background: #0f7a55; }
QToolButton#green { background: #0f7a55; }
QLabel#pagelbl { color: white; font-size: 17px; font-weight: 700; padding: 0 4px; background: transparent; }
QPushButton#chip, QPushButton#menuitem { min-height: 44px; font-size: 17px; font-weight: 700; color: white;
    background: #3a4a43; border: 0; border-radius: 12px; padding: 0 16px; }
QPushButton#menuitem { text-align: left; min-width: 210px; }
QPushButton#chip[on="true"] { background: #0f7a55; }
QPushButton#chip:hover, QPushButton#menuitem:hover { background: #4a5c54; }
QPushButton#showtab { background: rgba(30,40,36,220); color: white; font-size: 26px; font-weight: 800; border: 0; border-radius: 10px; }
QFrame#sheet { background: rgba(30,40,36,242); border-radius: 18px; }
QLabel#sheettext { color: white; font-size: 20px; font-weight: 700; background: transparent; }
QPushButton#sheetgo, QPushButton#sheetbtn { min-height: 56px; font-size: 19px; font-weight: 800; color: white;
    border: 0; border-radius: 14px; padding: 0 22px; background: #3a4a43; }
QPushButton#sheetgo { background: #0f7a55; }
QPlainTextEdit#yazi { background: #fdfdfb; border: 0; border-radius: 10px; padding: 8px; }
QLabel#toast { background: #1d2622; color: white; font-size: 17px; font-weight: 700; padding: 10px 16px; border-radius: 12px; }
"""


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(_t("OKULIX Tahta"))
    app.setDesktopFileName("okulix-tahta")
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    w = Tahta()
    w.showFullScreen()
    stop = []
    signal.signal(signal.SIGUSR1, lambda *_: stop.append(1))
    signal.signal(signal.SIGTERM, lambda *_: stop.append(1))
    app.commitDataRequest.connect(lambda sm: w.sessiz_kaydet())
    def check_stop():
        if stop:
            w.sessiz_kaydet()
            app.quit()
    QTimer(w, interval=200, timeout=check_stop).start()
    acilan = [a for a in sys.argv[1:] if a.endswith(".tahta") and os.path.exists(a)]
    for a in acilan:
        QTimer.singleShot(200, lambda a=a: w.load(a))
    if not acilan and "--ekran" not in sys.argv:
        QTimer.singleShot(600, lambda: yarim_ders_sor(w))
    return app.exec()


def yarim_ders_sor(w):
    sorulan = os.path.expanduser("~/.local/state/okulix/tahta-sorulan")
    try:
        son = max((os.path.join(LESSONS, f) for f in os.listdir(LESSONS) if f.endswith("(otomatik).tahta")),
                  key=os.path.getmtime)
    except (OSError, ValueError):
        return
    if time.time() - os.path.getmtime(son) > 12 * 3600 or w.dirty:
        return
    try:
        with open(sorulan, encoding="utf-8") as f:
            if f.read().strip() == son:
                return
    except OSError:
        pass
    try:
        os.makedirs(os.path.dirname(sorulan), exist_ok=True)
        with open(sorulan, "w", encoding="utf-8") as f:
            f.write(son)
    except OSError:
        pass
    saat = dt.datetime.fromtimestamp(os.path.getmtime(son)).strftime("%H:%M")
    w.sheet(_t("Yarım kalan bir dersiniz var ({0}'de otomatik kaydedildi). Kaldığınız yerden açılsın mı?").format((saat)),
            [(_t("Dersi aç"), lambda: w.load(son), True), (_t("Boş sayfa"), None, False)], top=True)


if __name__ == "__main__":
    sys.exit(main())
