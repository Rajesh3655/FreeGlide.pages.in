import sys
import time
import threading
from concurrent.futures import Future

from PySide6.QtCore import Qt, QTimer, Signal, QEvent, QPoint, QPropertyAnimation, QEasingCurve
from PySide6.QtGui import QFontDatabase, QFont, QShortcut, QPainter, QColor, QPen, QDesktopServices
from PySide6.QtCore import QUrl
from collections import deque
from ..engine.providers import NAMES, credential
from ..engine.connect import USAGE
from PySide6.QtWidgets import (QApplication, QWidget, QFrame, QPlainTextEdit, QVBoxLayout,
                               QHBoxLayout, QMenu, QSystemTrayIcon, QInputDialog, QLineEdit)
from ..settings import ASSETS, load_key, Settings, HOME, OS
from ..usage import Budget, remember_history
from .history import History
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

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.levels = deque(maxlen=90)
        self.reduced = False

    def amplitude(self, level, reduced=False):
        self.reduced = reduced
        if level is None:
            if not self.levels:
                return
            self.levels.clear()
            self.setPlaceholderText("Talk or type")
        else:
            self.setPlaceholderText("")
            self.levels.append(max(0,min(100,level)))
        self.viewport().update()

    def paintEvent(self,event):
        super().paintEvent(event)
        if not self.levels or not self.document().isEmpty():
            return
        p = QPainter(self.viewport())
        p.setRenderHint(QPainter.Antialiasing)
        width,cy = self.viewport().width(), self.viewport().height()//2
        positions = range(9,width-9,5)
        n = min(len(self.levels),max(1,len(positions)))
        pen = QPen(QColor("#139F9C"),2.6,Qt.SolidLine,Qt.RoundCap)
        p.setPen(pen)
        samples = list(self.levels)[-n:]
        for i,x in enumerate(positions):
            value = samples[i-len(positions)] if i>=len(positions)-n else 0
            if self.reduced:
                value = samples[-1] if i < (width/5)*samples[-1]/100 else 0
            h = round(1+min(cy-3,12)*(value/100)**.65)
            p.drawLine(x,cy-h,x,cy+h)
        p.end()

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
        self.budget = Budget()
        self.persist = False
        self.overlay = Overlay(self)
        self.display = (1,1)
        self.target_name = ""
        self.target_window = None
        self.watcher = None
        self.connection_dialog = None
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
        self.grow = QPropertyAnimation(self.draft,b"maximumHeight",self)
        self.grow.setDuration(130)
        self.grow.setEasingCurve(QEasingCurve.OutCubic)
        self.grow.valueChanged.connect(self.fit)
        self.draft.textChanged.connect(lambda: QTimer.singleShot(0,self.resize_draft))
        self.draft.submit.connect(self.submit)
        self.go = button("Submit request", self.submit, "icon", "go")
        self.mic = button("Start voice", self.microphone_click, "icon", "mic")
        self.mute = button("Mute", self.toggle_mute)
        self.mute.hide()
        self.stop_button = button("Stop", self.halt, "stop")
        menu_btn = button("Menu", self.toggle_menu, "icon", "menu")
        self.close_btn = button("Quit Freeglide", self.close, "icon", "close")
        for w in (self.logo, self.draft, self.go, self.mic, self.mute, self.stop_button, menu_btn, self.close_btn):
            row.addWidget(w)
        self.close_btn.hide()
        self.state = label("", "brand")
        self.detail = label("")
        self.detail.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.box.addWidget(self.state)
        self.box.addWidget(self.detail)
        self.banner = label("")
        self.banner.hide()
        self.box.addWidget(self.banner)
        self.banner_timer = QTimer(self)
        self.banner_timer.setSingleShot(True)
        self.banner_timer.timeout.connect(self.hide_notice)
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
        self.continue_key = QShortcut("Return", self, lambda: self.choose(True))
        self.continue_key.setEnabled(False)
        self.menu = QMenu(self)
        self.menu.addAction("Open", self.reveal)
        self.menu.addAction("Hide to tray", self.minimize)
        self.switch_ai = self.menu.addAction("AI provider", self.connections)
        self.usage_link = self.menu.addAction("Manage ChatGPT usage",lambda:QDesktopServices.openUrl(QUrl(USAGE)))
        self.usage_link.setVisible(False)
        self.lite = self.menu.addAction("Lite mode")
        self.lite.setCheckable(True)
        self.lite.toggled.connect(self.halt)
        self.practice = self.menu.addAction("Practice mode")
        self.practice.setCheckable(True)
        self.practice.toggled.connect(self.halt)
        self.menu.addAction("Settings", self.settings)
        self.menu.addAction("History", self.history)
        self.menu.addAction("Report a problem", self.report)
        self.menu.addAction("Quit", self.quit)
        self.tray = QSystemTrayIcon(icon(), self)
        self.tray.setToolTip("Freeglide")
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(lambda why: self.reveal() if why == QSystemTrayIcon.Trigger else None)
        self.shortcut = QShortcut("Ctrl+D", self, self.voice)
        self.wave = QTimer(self)
        self.wave.timeout.connect(self.activity)
        self.wave.start(55)
        self.status("Ready")
        self.excluded = protect(self)
        self.move_top()

    def eventFilter(self, obj, e):
        if obj is self.logo and e.type() == QEvent.MouseButtonPress:
            self.offset = e.position().toPoint() + obj.pos()
            self.dragged = False
        if obj is self.logo and e.type() == QEvent.MouseMove and e.buttons() & Qt.LeftButton:
            self.dragged = True
            pos = e.globalPosition().toPoint()
            area = (QApplication.screenAt(pos) or self.screen()).availableGeometry()
            self.move(max(area.left(), min(area.right()-self.width()+1,pos.x()-self.offset.x())), area.top()+14)
            return True
        if obj is self.logo and e.type()==QEvent.MouseButtonRelease and getattr(self,"dragged",False):
            self.logo.setDown(False)
            self.dragged = False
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
        metrics = self.draft.fontMetrics()
        area = metrics.boundingRect(0,0,max(120,self.draft.viewport().width()-13),5000,
                                    Qt.TextWordWrap | Qt.TextWrapAnywhere, self.draft.toPlainText())
        height = min(152, max(38, area.height()+16))
        self.grow.stop()
        if self.cfg.reduced:
            self.draft.setFixedHeight(height)
        else:
            self.draft.setMinimumHeight(38)
            self.grow.setStartValue(self.draft.height())
            self.grow.setEndValue(height)
            self.grow.start()
        self.fit()

    def fit(self):
        QTimer.singleShot(0, self.adjustSize)

    def resizeEvent(self, event):
        self.rect = self.physical(self)
        super().resizeEvent(event)

    def moveEvent(self, event):
        self.rect = self.physical(self)
        super().moveEvent(event)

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
        masks = []
        for w in QApplication.topLevelWidgets():
            if not w.isVisible() or getattr(w,"excluded",False):
                continue
            if getattr(w,"overlay",False):
                x,y,_,_ = self.physical(w)
                ratio = scale(w.screen())
                for shape in w.shapes:
                    rect = shape["bounds"].adjusted(-5,-5,5,5)
                    masks.append((round(x+rect.x()*ratio),round(y+rect.y()*ratio),
                                  round(rect.width()*ratio),round(rect.height()*ratio)))
            else:
                masks.append(self.physical(w))
        return masks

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
        if self.cfg.provider!="gemini":
            txt += "    ·    "+("Using ChatGPT plan" if self.cfg.provider=="chatgpt" else NAMES[self.cfg.provider])
        elif self.lite.isChecked():
            txt += "    ·    Lite mode"
        if self.task and getattr(self.task,"sharing",True):
            txt += "    ·    Screen shared"
            if self.task.voice and (self.task.live or self.task.listening or self.task.muted):
                txt += "    ·    Mic muted" if self.task.muted else "    ·    Mic on"
        if self.practice.isChecked():
            txt += "    ·    Practice"
        self.base_status = txt
        self.state.setText(txt)
        self.detail.setText(detail)
        self.detail.setVisible(bool(detail))
        self.fit()

    def activity(self):
        t = self.task
        if t and t.voice and not t.muted and t.listening and t.sharing and not self.choice:
            self.draft.amplitude(t.volume,self.cfg.reduced)
        else:
            self.draft.amplitude(None)

    def provider_changed(self):
        self.switch_ai.setText("AI provider · "+NAMES[self.cfg.provider])
        self.lite.setVisible(self.cfg.provider=="gemini")
        self.usage_link.setVisible(self.cfg.provider=="chatgpt")
        ready = bool(self.key and self.cfg.models.get(self.cfg.provider))
        self.go.setEnabled(ready)
        self.mic.setEnabled(ready)
        self.draft.setPlaceholderText("Talk or type" if ready else "Connect an AI and choose a model")
        self.go.setToolTip("Submit request" if ready else "Choose an AI model first")
        self.mic.setToolTip("Start voice" if ready else "Choose an AI model first")
        self.status("Ready", "" if ready else "Connect an AI provider and select a model to begin.")

    def connections(self):
        if self.connection_dialog and self.connection_dialog.isVisible():
            self.connection_dialog.raise_()
            self.connection_dialog.activateWindow()
            return
        self.halt()
        self.unwatch()
        dialog = Setup(self, "key")
        dialog.setWindowModality(Qt.NonModal)
        dialog.setAttribute(Qt.WA_DeleteOnClose, True)
        self.connection_dialog = dialog
        dialog.finished.connect(lambda _result, current=dialog: self.connection_finished(current))
        dialog.adjustSize()
        area = self.screen().availableGeometry()
        x = max(area.left()+8, min(self.x(), area.right()-dialog.width()+1))
        y = self.y()+self.height()+10
        if y+dialog.height() > area.bottom():
            y = max(area.top()+8, self.y()-dialog.height()-10)
        dialog.move(x, y)
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    def connection_finished(self, dialog):
        if self.connection_dialog is dialog:
            self.connection_dialog = None
        self.apply_settings()
        dialog.deleteLater()

    def history(self):
        self.halt()
        modal = History(self)
        if modal.exec():
            self.reveal()
            self.draft.setPlainText(modal.request)

    def hide_notice(self):
        self.banner.hide()
        self.fit()

    def notice(self,pct,demo=False):
        if demo:
            self.reveal()
        if pct==50 and demo:
            self.offer("You've used half of today's budget.","Continue","Stop",
                       lambda ok: self.status("Ready","Preview complete."))
        elif pct==100:
            self.status("Ready","Daily budget reached. Change your limits in Settings → Usage.")
        else:
            self.banner.setText(f"{pct}% of today's budget used.")
            self.banner.show()
            self.banner_timer.start(20000)
            self.fit()

    def count(self,task,calls,seconds):
        if self.task is not task:
            return 100
        pct = self.budget.count(self.cfg,calls,seconds)
        if pct and pct not in (50,100):
            self.notice(pct)
        return pct

    def save_history(self,task):
        if self.persist:
            self.budget.save()
            remember_history(task)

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
        self.positive.setDefault(True)
        self.continue_key.setEnabled(yes=="Continue")
        self.status("Paused",message)
        self.positive.setFocus()

    def choose(self, yes):
        if self.choice:
            fn,self.choice = self.choice,None
            self.continue_key.setEnabled(False)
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
                    return self.connections()
                if kind=="mic":
                    return privacy("microphone") or self.settings()
                if kind!="offline":
                    self.lite.setChecked(True)
                if req:
                    self.draft.setPlainText(req)
                self.status("Ready","Review the request and press Enter to retry.")
            self.draft.setFocus()
        options = {"mic":("I can't hear you.","Open settings","Type instead"),
                   "key":(NAMES[self.cfg.provider]+" denied access.","Reconnect","Close"),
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
        self.question.setText(text[:1400])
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
        e.accept()
        self.quit()

    def halt(self):
        if self.task:
            self.task.stop.set()
            self.save_history(self.task)
        self.answer(False)
        self.choice = None
        self.continue_key.setEnabled(False)
        self.prompt_row.hide()
        self.mute.hide()
        self.task = None
        self.clear()
        self.voice_icon()
        self.status("Ready", "Stopped.")

    def finished(self, task):
        if task is self.task:
            self.answer(False)
            self.save_history(task)
            self.task = None
            self.mute.hide()
            self.context = (task.request or "")[-500:]
            self.voice_icon()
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

    def microphone_click(self):
        if self.task and self.task.live and self.task.voice:
            self.halt()
        else:
            self.voice()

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
        self.draft.amplitude(0 if on and not self.task.muted else None)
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
        log.write_text(f"Freeglide · {OS} · Python {sys.version.split()[0]}\n{time.ctime()}\n"
                       f"{self.state.text()}\nDisplays: {self.display[1]}\n"
                       f"Screen consent: {self.cfg.screen}, control: {self.cfg.control}, microphone: {self.cfg.microphone}\n"
                       f"Budget used: {self.budget.percent(self.cfg)}%\n", encoding="utf8")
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
        self.provider_changed()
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
        if request.lower() in ("clear that","clear drawings"):
            self.clear()
            return True
        if self.task and self.task.live and not voice:
            if self.pending:
                self.answer(False)
            self.task.guard.takeover(0)
            self.task.messages.put(request)
            return True
        if self.task:
            self.status("Acting", "Stop the current task first.")
            return False
        if self.budget.percent(self.cfg) >= 100:
            self.notice(100)
            return False
        if not self.key or not self.cfg.models.get(self.cfg.provider):
            self.connections()
            self.status("Ready", "Connect an AI provider and select a model to begin.")
            return False
        for k in (["screen","microphone"] if voice else ["screen"]):
            if not getattr(self.cfg,k):
                self.setup(k)
                if not getattr(self.cfg,k):
                    self.status("Ready", f"Enable {k} access in Settings.")
                    return False
        if voice:
            from ..control.access import probe
            if not probe("microphone",self.cfg.device):
                self.status("Paused", "Can't access the selected microphone. Choose a working input in Settings → Voice.")
                return False
        self.task = Task(self, request, voice)
        self.voice_icon()
        self.status("Listening" if voice else "Thinking")
        threading.Thread(target=self.task.run, daemon=True).start()
        return True


def application():
    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyle("Fusion")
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
    if "--self-test" in sys.argv:
        from ..engine.tools import config
        from ..engine.speech import system_voices
        from ..engine.connect import jwt
        import keyring
        from ..engine.audio import sd
        if sd is None or keyring.get_keyring().priority <= 0 or len(config(bar.cfg).tools[0].function_declarations)!=13:
            return 2
        demo = Setup(bar)
        demo.show()
        app.processEvents()
        demo.reject()
        prefs = Preferences(bar)
        if prefs.provider.count()<7 or prefs.model.count()<2:
            return 3
        if OS=="Windows" and not system_voices():
            return 4
        prefs.reject()
        bar.reveal()
        QTimer.singleShot(450, bar.quit)
        return app.exec()
    bar.cfg = Settings.read()
    if bar.cfg.provider=="gemini" and bar.cfg.models.get("gemini","gemini-live-1")!="gemini-live-1":
        bar.lite.setChecked(True)
    bar.budget = Budget(HOME/"usage.json")
    bar.persist = True
    app.setStyleSheet(theme(bar.cfg.dark))
    if not bar.cfg.setup or not bar.cfg.understood:
        if not bar.setup():
            return 0
    else:
        try:
            bar.key = credential(bar.cfg)
        except Exception:
            bar.status("Ready", "Unlock the system keyring to access your key.")
    bar.apply_settings()
    bar.tray.show()
    bar.reveal()
    return app.exec()
