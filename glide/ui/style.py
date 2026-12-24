from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QPushButton, QLabel

NIGHT, CLOUD, TEAL, AMBER, RED = "#14213D", "#F5F8FB", "#007F86", "#FFB000", "#C8102E"


def theme(dark=False):
    bg, fg, field, line = ("#14213D", CLOUD, "#203252", "#455773") if dark else (CLOUD, NIGHT, "#FFFFFF", "#d6e2ea")
    return f"""
    QWidget {{ color:{fg}; font-size:15px; }}
    QDialog, QMenu, QFrame#card, QAbstractItemView, QMessageBox, QTabWidget::pane {{ background:{bg}; }}
    QTabWidget::pane {{border:0; padding-top:10px;}}
    QTabBar::tab {{padding:8px 9px; background:{bg}; color:{fg}; border-bottom:2px solid {line};}}
    QTabBar::tab:selected {{border-bottom:3px solid {TEAL};font-weight:bold; color:{'#61DDD7' if dark else TEAL};}}
    QCheckBox {{spacing:9px;}}
    QToolTip {{background:{NIGHT}; color:{CLOUD};padding:4px;border-radius:4px;}}
    QFrame#card {{ border:1px solid {line}; border-radius:22px; }}
    QLabel#heading {{font-size:24px;font-weight:700;}}
    QLabel#brand {{color:{'#61DDD7' if dark else TEAL};font-size:17px;font-weight:700;}}
    QMenu {{ padding:6px; border:1px solid {line}; }}
    QMenu::item {{padding:7px 22px;border-radius:6px;}}
    QMenu::item:selected, QAbstractItemView::item:selected {{ color:white;background:{TEAL}; }}
    QLineEdit, QPlainTextEdit, QSpinBox, QComboBox, QListWidget, QTextEdit {{
        background:{field}; border:1px solid {line}; border-radius:9px;padding:7px;selection-background-color:{TEAL}; }}
    QPlainTextEdit#draft {{border:0;background:transparent;font-size:18px;padding:2px;}}
    QPushButton {{ border:1px solid {line}; background:{field}; border-radius:12px;padding:8px 14px;font-weight:600;}}
    QPushButton#icon {{padding:4px;border:0;background:transparent;}}
    QPushButton#primary {{background:{TEAL};color:white;border-color:{TEAL};}}
    QPushButton#stop {{color:{RED};background:#ffe9ed;border:0;padding:8px 10px;}}
    QPushButton#yes {{background:{AMBER};color:{NIGHT};border-color:{AMBER};}}
    QPushButton:hover {{border-color:{TEAL};}}
    QPushButton#icon:hover {{background:#cee8e9;}}
    QPushButton:pressed {{background:#68c8c9;}}
    QPushButton:disabled {{background:{line};color:#748199;border-color:{line};}}
    QPushButton:focus, QLineEdit:focus, QTextEdit:focus, QComboBox:focus, QListWidget:focus {{border:2px solid {TEAL};}}
    """


def icon(kind="logo", color=TEAL):
    pix = QPixmap(128, 128)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(4, 4)
    p.setPen(QPen(QColor(color), 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    if kind == "logo":
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(NIGHT))
        p.drawRoundedRect(0, 0, 32, 32, 10, 10)
        path = QPainterPath(QPointF(5, 19))
        path.cubicTo(11, 18, 14, 8, 27, 6)
        path.lineTo(20, 26)
        path.lineTo(15, 19)
        path.lineTo(22, 11)
        path.cubicTo(16, 15, 13, 23, 5, 19)
        p.fillPath(path, QColor("#5ce5d4"))
        p.setBrush(QColor(CLOUD))
        p.drawEllipse(7, 23, 3, 3)
    elif kind == "mic":
        p.drawRoundedRect(12, 4, 8, 15, 4, 4)
        p.drawArc(8, 7, 16, 16, 180*16, 180*16)
        p.drawLine(16, 23, 16, 28)
        p.drawLine(12, 28, 20, 28)
    elif kind == "wave":
        for x, h in enumerate((3, 7, 11, 5, 8, 3)):
            p.drawLine(x*4+6, 16-h, x*4+6, 16+h)
    elif kind == "go":
        p.drawLine(16, 6, 16, 26)
        p.drawLine(16, 6, 7, 15)
        p.drawLine(16, 6, 25, 15)
    elif kind == "close":
        p.drawLine(9, 9, 23, 23)
        p.drawLine(23, 9, 9, 23)
    elif kind == "menu":
        for x in (7, 16, 25):
            p.drawPoint(x, 16)
    p.end()
    return QIcon(pix)


def button(text, fn, role="", symbol=None):
    b = QPushButton("" if symbol else text)
    b.setObjectName(role)
    b.setAccessibleName(text)
    b.setToolTip(text)
    b.setAutoDefault(False)
    if symbol:
        b.setIcon(icon(symbol))
        b.setIconSize(b.iconSize() * 1.5)
        b.setFixedSize(36, 36)
    b.clicked.connect(lambda: fn())
    return b


def label(text, role=""):
    w = QLabel()
    w.setTextFormat(Qt.PlainText)
    w.setWordWrap(True)
    w.setObjectName(role)
    w.setText(text)
    return w
