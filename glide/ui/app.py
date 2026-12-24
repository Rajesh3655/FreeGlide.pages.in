import sys
import time
import threading
from concurrent.futures import Future

from PySide6.QtCore import Qt, QTimer, Signal, QEvent, QPoint
from PySide6.QtGui import QFontDatabase, QFont, QShortcut
from PySide6.QtWidgets import (QApplication, QWidget, QFrame, QPlainTextEdit, QVBoxLayout,
                               QHBoxLayout, QMenu, QSystemTrayIcon, QInputDialog, QLineEdit)
from ..settings import ASSETS, load_key, Settings, HOME, OS
from .setup import Setup, Preferences
from ..control.screen import protect
from ..engine.task import Task
from ..safety import describe
from ..control.guard import Watcher
from .overlay import Overlay, project, scale
from .style import button, label, theme, icon, TEAL

TOP = Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint | Qt.Tool


class Draft(QPlainTextEdit):
    submit = Signal()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.clear()
        elif e.key() in (Qt.Key_Return, Qt.Key_Enter) and not e.modifiers() & Qt.ShiftModifier:
            self.submit.emit()
        else:
            super().keyPressEvent(e)


class Bar(QWidget):
    queued = Signal(object)

    def __init__(self):
        super().__init__(None, TOP)
        self.queued.connect(lambda fn: fn(), Qt.QueuedConnection)
        self.setWindowTitle("Freeglide")
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.cfg = Settings()
        self.overlay = Overlay(self)
        self.display = (1,1)
        self.target_name = ""
        self.target_window = None
        self.watcher = None
        self.editing = False
        self.rect = (0,0,0,0)
        QApplication.instance().focusChanged.connect(self.focus_changed)
        self.task = self.pending = self.ring = None
        self.context = self.key = ""
        self.setFixedWidth(min(584, self.screen().availableGeometry().width()-12))
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.card = QFrame(objectName="card")
        outer.addWidget(self.card)
        self.box = QVBoxLayout(self.card)
        self.box.setContentsMargins(15, 11, 13, 11)
        self.box.setSpacing(5)
        row = QHBoxLayout()
        self.box.addLayout(row)
        self.logo = button("Freeglide · drag to move", self.toggle_menu, "icon", "logo")
        self.logo.setIconSize(self.logo.size() * 0.94)
        self.logo.installEventFilter(self)
        self.draft = Draft(objectName="draft")
        self.draft.setAccessibleName("Request")
        self.draft.setPlaceholderText("Talk or type")
        self.draft.setFixedHeight(38)
        self.draft.textChanged.connect(self.resize_draft)
        self.draft.submit.connect(self.submit)
        self.go = button("Submit request", self.submit, "icon", "go")
        self.mic = button("Start voice", self.voice, "icon", "mic")
        self.mute = button("Mute", self.toggle_mute)
        self.mute.hide()
        self.stop_button = button("Stop", self.halt, "stop")
        menu_btn = button("Menu", self.toggle_menu, "icon", "menu")
        self.close_btn = button("Minimize Freeglide", self.minimize, "icon", "close")
        for w in (self.logo, self.draft, self.go, self.mic, self.mute, self.stop_button, menu_btn, self.close_btn):
            row.addWidget(w)
        self.close_btn.hide()
        self.state = label("", "brand")
        self.detail = label("")
        self.detail.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.box.addWidget(self.state)
        self.box.addWidget(self.detail)
        self.question = label("")
        self.box.addWidget(self.question)
        self.actions = QFrame()
        controls = QHBoxLayout(self.actions)
        controls.setContentsMargins(0, 4, 0, 0)
        self.yes = button("Yes (F8)", lambda: self.answer(True), "yes")
        self.yes.setFocusPolicy(Qt.NoFocus)
        self.no = button("No", lambda: self.answer(False))
        controls.addWidget(self.yes)
        controls.addWidget(self.no)
        self.box.addWidget(self.actions)
        self.question.hide()
        self.actions.hide()
        self.prompt_row = QFrame()
        line = QHBoxLayout(self.prompt_row)
        line.setContentsMargins(0,0,0,0)
        self.positive = button("Continue",lambda:self.choose(True),"primary")
        self.negative = button("Stop",lambda:self.choose(False))
        line.addWidget(self.positive)
        line.addWidget(self.negative)
        self.box.addWidget(self.prompt_row)
        self.prompt_row.hide()
        self.choice = None
        self.menu = QMenu(self)
        self.menu.addAction("Open", self.reveal)
        self.lite = self.menu.addAction("Lite mode")
        self.lite.setCheckable(True)
        self.lite.toggled.connect(self.halt)
        self.practice = self.menu.addAction("Practice mode")
        self.practice.setCheckable(True)
        self.practice.toggled.connect(self.halt)
        self.menu.addAction("Settings", self.settings)
        self.menu.addAction("Report a problem", self.report)
        self.menu.addAction("Quit", self.quit)
        self.tray = QSystemTrayIcon(icon(), self)
        self.tray.setToolTip("Freeglide")
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(lambda why: self.reveal() if why == QSystemTrayIcon.Trigger else None)
        self.shortcut = QShortcut("Meta+D" if OS == "Darwin" else "Ctrl+D", self, self.voice)
        self.wave = QTimer(self)
        self.wave.timeout.connect(self.activity)
        self.wave.start(100)
        self.status("Ready")
        self.excluded = protect(self)
        self.move_top()

    def eventFilter(self, obj, e):
        if obj is self.logo and e.type() == QEvent.MouseButtonPress:
            self.offset = e.position().toPoint() + obj.pos()
        if obj is self.logo and e.type() == QEvent.MouseMove and e.buttons() & Qt.LeftButton:
            self.move(e.globalPosition().toPoint() - self.offset)
            return True
        return super().eventFilter(obj, e)

    def move_top(self):
        area = self.screen().availableGeometry()
        self.move(area.center().x()-self.width()//2, area.top()+14)

    def enterEvent(self, e):
        self.close_btn.show()

    def leaveEvent(self, e):
        self.close_btn.hide()

    def resize_draft(self):
        self.draft.setFixedHeight(min(152, 15+max(1, self.draft.document().lineCount())*23))
        self.fit()

    def fit(self):
        QTimer.singleShot(0, self.adjustSize)

    def post(self, fn):
        self.queued.emit(fn)

    def call(self, fn):
        if threading.current_thread() is threading.main_thread():
            return fn()
        result = Future()

        def invoke():
            if result.set_running_or_notify_cancel():
                try:
                    result.set_result(fn())
                except Exception as exc:
                    result.set_exception(exc)
        self.post(invoke)
        try:
            return result.result(timeout=10)
        finally:
            result.cancel()

    def focus_changed(self, old, new):
        self.editing = new is self.draft

    def inside(self,x,y):
        l,t,w,h = self.rect
        return l<=x<l+w and t<=y<t+h

    def toggle(self):
        self.minimize() if self.isVisible() and not self.isMinimized() else self.reveal()

    def physical(self, w):
        g = w.screen().geometry()
        s = scale(w.screen())
        r = w.frameGeometry()
        return (round(g.x()+(r.x()-g.x())*s), round(g.y()+(r.y()-g.y())*s),
                round(r.width()*s),round(r.height()*s))

    def masks(self):
        self.rect = self.physical(self)
        return [self.physical(w) for w in QApplication.topLevelWidgets()
                if w.isVisible() and not getattr(w, "excluded", False) and not getattr(w,"overlay",False)]

    def away(self, x, y):
        if self.inside(x,y):
            area = self.screen().availableGeometry()
            self.move(self.x(), area.bottom()-self.height()-10 if self.y() < area.center().y() else area.top()+10)
            self.rect = self.physical(self)

    def point(self, x, y, ms):
        self.overlay.draw(x, y, ms=ms)

    def clear(self):
        self.overlay.clear()

    def status(self, state, detail=""):
        symbols = {"Ready":"◇", "Thinking":"◌", "Listening":"≋", "Acting":"➜", "Needs your OK":"⚠",
                   "Paused":"Ⅱ", "Offline":"×", "Connecting":"…"}
        txt = f"{symbols.get(state, '•')}  {state}"
        if self.lite.isChecked():
            txt += "    ·    Lite mode"
        if self.task:
            txt += "    ·    Screen shared"
            if self.task.voice:
                txt += "    ·    Mic muted" if self.task.muted else "    ·    Mic on"
        self.base_status = txt
        if self.practice.isChecked():
            txt += "    ·    Practice"
        self.base_status = txt
        self.state.setText(txt)
        self.detail.setText(detail)
        self.detail.setVisible(bool(detail))
        self.fit()

    def activity(self):
        t = self.task
        if t and t.live and t.voice and not t.muted:
            self.state.setText(self.base_status+"  "+ "▂▃▄▅▆▇"[:1+int(t.volume/20)])

    def prompt(self, task, kind, event):
        if self.task is not task:
            return
        def decide(ok):
            task.decision = ok
            event.set()
            if not ok:
                self.halt()
        text = "Resume the interrupted task?" if kind=="resume" else "You've used half of today's budget."
        self.offer(text,"Continue","Stop",decide)

    def offer(self, message, yes, no, fn):
        self.choice = fn
        self.positive.setText(yes)
        self.negative.setText(no)
        self.prompt_row.show()
        self.status("Paused",message)
        self.positive.setFocus()

    def choose(self, yes):
        if self.choice:
            fn,self.choice = self.choice,None
            self.prompt_row.hide()
            fn(yes)
            self.fit()

    def problem(self, kind, task):
        from ..control.access import privacy
        if self.task is not task:
            return
        req = task.request
        self.halt()
        def retry(yes):
            if yes:
                if kind=="key":
                    return self.setup("key")
                if kind=="mic":
                    return privacy("microphone") or self.settings()
                if kind!="offline":
                    self.lite.setChecked(True)
                if req:
                    self.draft.setPlainText(req)
                self.status("Ready","Review the request and press Enter to retry.")
            self.draft.setFocus()
        options = {"mic":("I can't hear you.","Open settings","Type instead"),
                   "key":("Google did not accept this key.","Enter a new key","Close"),
                   "offline":("I'm offline.","Retry","Close"),
                   "quota":("Live quota exhausted.","Use Lite mode","Close"),
                   "unavailable":("Gemini Live is unavailable.","Use Lite mode","Close")}
        self.offer(*options[kind],retry)
        if kind=="offline":
            self.status("Offline","I'm offline.")

    def confirm(self, task, action, event):
        if self.task is not task or task.stop.is_set():
            return
        self.status("Needs your OK")
        self.pending = (task, event)
        import re
        target = str(action.get("target") or action.get("app") or action.get("url") or "this item")
        risk = str(action.get("risk",""))+" "+target
        if re.search(r"\b(send|post|publish|share|forward)\b", risk,re.I):
            who = str(action.get("who") or target)
            preview = action.get("preview") or getattr(task, "last_text", "") or "Check the message in the app."
            text = f"Send this message to {who}?\n{preview}"
            yes = "Yes, send (F8)"
        elif re.search(r"\b(delete|discard|trash|remove)\b",risk,re.I):
            text, yes = f"Permanently delete {target}?", "Yes, delete (F8)"
        else:
            text, yes = "I need your OK to "+describe(action)+".", "Yes (F8)"
        if "x" in action and "y" in action:
            self.overlay.draw(*task.desktop.xy(action), ms=3600000, color="#FFB000")
        self.question.setText(text)
        self.yes.setText(yes)
        self.question.show()
        self.actions.show()
        self.yes.setEnabled(False)
        self.allow_at = time.monotonic()+3
        QTimer.singleShot(3100, lambda: self.yes.setEnabled(True) if self.pending == (task, event) else None)
        self.fit()

    def answer(self, yes):
        if not self.pending or (yes and (not self.yes.isEnabled() or time.monotonic() < self.allow_at)):
            return
        task, event = self.pending
        self.pending = None
        self.actions.hide()
        self.question.hide()
        self.overlay.clear(True)
        task.approved = yes
        event.set()
        self.fit()

    def toggle_menu(self):
        self.menu.popup(self.mapToGlobal(QPoint(self.width()-160, self.height())))

    def reveal(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self.draft.setFocus()
        self.fit()

    def minimize(self):
        self.halt()
        self.context = ""
        self.hide() if self.tray.isSystemTrayAvailable() else self.showMinimized()

    def quit(self):
        self.halt()
        self.unwatch()
        self.tray.hide()
        QApplication.quit()

    def closeEvent(self, e):
        e.ignore()
        self.minimize()

    def halt(self):
        if self.task:
            self.task.stop.set()
        self.answer(False)
        self.choice = None
        self.prompt_row.hide()
        self.mute.hide()
        self.task = None
        self.clear()
        self.mic.setIcon(icon("mic"))
        self.status("Ready", "Stopped.")

    def finished(self, task):
        if task is self.task:
            self.task = None
            self.mute.hide()
            self.context = (task.request or "")[-500:]
            self.mic.setIcon(icon("mic"))
            self.status("Ready", self.detail.text())

    def submit(self):
        if self.choice:
            return self.choose(True)
        text = self.draft.toPlainText().strip()
        if text.lower() == "stop":
            self.halt()
        elif not text or not self.start(text, False):
            return
        self.draft.clear()

    def voice(self):
        if self.task and self.task.live:
            if not self.task.voice and not self.cfg.microphone:
                return self.status("Paused","Enable microphone access in Settings.")
            self.task.voice = not self.task.voice
            self.task.muted = False
            self.voice_icon()
            self.status("Listening" if self.task.voice else "Ready", self.detail.text())
        elif self.task and self.task.voice:
            self.task.finish.set()
        else:
            self.start("", True)

    def voice_icon(self):
        on = self.task and self.task.voice
        self.mic.setIcon(icon("wave" if on else "mic"))
        self.mic.setAccessibleName("End voice" if on else "Start voice")
        self.mic.setToolTip(self.mic.accessibleName())
        self.mute.setVisible(bool(on and self.task.live))
        self.mute.setText("Unmute" if self.task and self.task.muted else "Mute")

    def toggle_mute(self):
        if self.task:
            self.task.muted = not self.task.muted
            self.voice_icon()
            self.status("Ready" if self.task.muted else "Listening",self.detail.text())

    def report(self):
        HOME.mkdir(parents=True, exist_ok=True)
        log = HOME / "report.txt"
        log.write_text(f"Freeglide · {OS} · Python {sys.version.split()[0]}\n{self.state.text()}\n", encoding="utf8")
        self.reveal()
        self.status("Ready", f"Saved a local report to {log}")

    def settings(self):
        self.halt()
        self.unwatch()
        Preferences(self).exec()
        self.apply_settings()

    def unwatch(self):
        if self.watcher:
            self.watcher.close()
            self.watcher = None

    def apply_settings(self):
        if self.cfg.control and not self.watcher:
            try:
                self.watcher = Watcher(self)
            except Exception:
                self.cfg.control = False
                self.status("Ready","Global controls unavailable. Guidance only.")
        QApplication.instance().setStyleSheet(theme(self.cfg.dark))

    def setup(self, single=None):
        return Setup(self, single).exec()

    def start(self, request, voice):
        if self.task and self.task.live and not voice:
            if self.pending:
                self.answer(False)
            self.task.guard.takeover(0)
            self.task.messages.put(request)
            return True
        if self.task:
            self.status("Acting", "Stop the current task first.")
            return False
        if not self.key and not self.setup("key"):
            self.status("Ready", "Add a Gemini key in Settings.")
            return False
        for k in (["screen","microphone"] if voice else ["screen"]):
            if not getattr(self.cfg,k):
                self.setup(k)
                if not getattr(self.cfg,k):
                    self.status("Ready", f"Enable {k} access in Settings.")
                    return False
        if request.lower() in ("clear that","clear drawings"):
            self.clear()
            return True
        self.task = Task(self, request, voice)
        self.voice_icon()
        self.status("Listening" if voice else "Thinking")
        threading.Thread(target=self.task.run, daemon=True).start()
        return True


def application():
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("Freeglide")
    app.setWindowIcon(icon())
    app.setQuitOnLastWindowClosed(False)
    for path in ASSETS.glob("*.ttf"):
        QFontDatabase.addApplicationFont(str(path))
    app.setFont(QFont("Atkinson Hyperlegible", 11))
    app.setStyleSheet(theme())
    return app


def main():
    app = application()
    bar = Bar()
    bar.cfg = Settings.read()
    app.setStyleSheet(theme(bar.cfg.dark))
    if not bar.cfg.setup or not bar.cfg.understood:
        if not bar.setup():
            return 0
    else:
        try:
            bar.key = load_key()
        except Exception:
            bar.status("Ready", "Unlock the system keyring to access your key.")
    bar.apply_settings()
    bar.tray.show()
    bar.reveal()
    return app.exec()
