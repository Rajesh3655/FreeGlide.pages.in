import math
import time

from PySide6.QtCore import Qt, QPoint, QPointF, QTimer, QRect
from PySide6.QtGui import QPainter, QPolygonF, QPen, QColor, QCursor, QFont
from PySide6.QtWidgets import QWidget, QApplication
from ..control.screen import protect
from ..settings import OS
from .style import TEAL, button

FLAGS = Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus


def scale(screen):
    return 1 if OS=="Darwin" else screen.devicePixelRatio()


def project(x, y):
    for screen in QApplication.screens():
        g = screen.geometry()
        s = scale(screen)
        dx, dy = (x-g.x())/s, (y-g.y())/s
        if 0 <= dx < g.width() and 0 <= dy < g.height():
            return screen, QPoint(round(dx), round(dy))
    raise ValueError("That display changed. Ask again.")


class Layer(QWidget):
    def __init__(self, screen):
        super().__init__(None, FLAGS | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setGeometry(screen.geometry())
        self.shapes = []
        self.trail = []
        self.excluded = protect(self)
        self.overlay = True
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(60)
        self.show()

    def add(self, shape, ms):
        shape["until"] = time.monotonic()+ms/1000 if ms else None
        if not ms:
            b = button("Remove drawing", lambda: self.remove(shape), "stop")
            b.setText("×")
            b.setWindowFlags(FLAGS)
            b.setFixedSize(32,32)
            b.excluded = protect(b)
            shape["button"] = b
        self.shapes.append(shape)
        self.update()

    def remove(self, shape):
        if shape in self.shapes:
            self.shapes.remove(shape)
            if "button" in shape:
                shape["button"].close()
                shape["button"].deleteLater()
            self.update()

    def clear(self, temporary=False):
        for a in self.shapes[:]:
            if not temporary or a["until"]:
                self.remove(a)
        self.trail.clear()
        self.update()

    def tick(self):
        now = time.monotonic()
        if self.trail and now-self.trail[-1][1] > .35:
            self.trail.clear()
            self.update()
        for a in self.shapes[:]:
            if a["until"] and now >= a["until"]:
                self.remove(a)
            elif "button" in a:
                b, r = a["button"], a["bounds"]
                hover = r.adjusted(-18,-22,22,16).contains(self.mapFromGlobal(QCursor.pos()))
                if hover and not b.isVisible():
                    b.move(self.mapToGlobal(QPoint(max(0,min(self.width()-32,r.right()-14)), max(0,r.top()-14))))
                    b.show()
                elif not hover and b.isVisible():
                    b.hide()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        for a in self.shapes:
            color = QColor(a["color"])
            p.setPen(QPen(color,4,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            kind, r, points = a["kind"], a["bounds"], a["points"]
            if kind in ("note","caption"):
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(a["bg"]))
                p.drawRoundedRect(r,10,10)
                p.setPen(QColor(a["ink"]))
                p.setFont(QFont("Atkinson Hyperlegible",12))
                p.drawText(r.adjusted(10,6,-10,-6), Qt.TextWordWrap|Qt.AlignVCenter, a["text"])
            elif kind in ("pointer","circle"):
                p.drawEllipse(r)
                if kind=="pointer":
                    p.setBrush(color)
                    p.drawEllipse(r.center(),5,5)
            elif kind=="highlight":
                color.setAlpha(58)
                p.setBrush(color)
                p.drawRoundedRect(r,6,6)
            elif kind=="arrow":
                start,end = points[0],points[-1]
                p.drawLine(start,end)
                theta = math.atan2(start.y()-end.y(),start.x()-end.x())
                for offset in (-.48,.48):
                    p.drawLine(QPointF(end),QPointF(end)+QPointF(18*math.cos(theta+offset),18*math.sin(theta+offset)))
            else:
                p.drawPolyline(QPolygonF([QPointF(pt) for pt in points]))
        if self.trail:
            for i,(pt,_) in enumerate(self.trail):
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(0,127,134,25+180*(i+1)//len(self.trail)))
                p.drawEllipse(pt,3+i//2,3+i//2)
            p.setPen(QPen(Qt.white,2))
            p.setBrush(QColor(TEAL))
            p.drawPolygon([pt,pt+QPoint(7,25),pt+QPoint(12,14),pt+QPoint(24,10)])
        p.end()


class Overlay:
    def __init__(self, bar):
        self.bar = bar
        self.layers = {}

    def layer(self, screen):
        if screen not in self.layers:
            self.layers[screen] = Layer(screen)
        return self.layers[screen]

    def clear(self, temporary=False):
        for layer in self.layers.values():
            layer.clear(temporary)
            if not layer.shapes:
                layer.close()
                layer.deleteLater()
        self.layers = {k:v for k,v in self.layers.items() if v.shapes}

    def cursor(self,x,y):
        screen,pt = project(x,y)
        layer = self.layer(screen)
        layer.trail = layer.trail[-7:] + [(pt,time.monotonic())]
        layer.update()

    def draw(self, x, y, action=None, monitor=None, ms=0, color=TEAL):
        a = action or {}
        screen, pt = project(x,y)
        layer = self.layer(screen)
        kind = a.get("kind","pointer")
        points = [pt]
        bounds = QRect(pt-QPoint(26,26),pt+QPoint(26,26))
        if monitor and "x2" in a and "y2" in a:
            points.append(project(*monitor.xy(a["x2"],a["y2"]))[1])
            bounds = QRect(*points).normalized()
        if kind=="freehand":
            points.extend(project(*monitor.xy(p["x"],p["y"]))[1] for p in a.get("points",[])[:150])
            bounds = QPolygonF([QPointF(p) for p in points]).boundingRect().toAlignedRect()
        if kind in ("note","caption"):
            bounds = QRect(min(pt.x(),layer.width()-288),min(pt.y(),layer.height()-94),286,92)
        cfg = self.bar.cfg
        def valid(k, fallback):
            return a[k] if k in a and QColor.isValidColorName(str(a[k])) else fallback
        layer.add(dict(kind=kind,points=points,bounds=bounds,color=color,text=str(a.get("text",""))[:110],
                       ink=valid("ink",cfg.ink), bg=valid("background",cfg.paper)),ms)
