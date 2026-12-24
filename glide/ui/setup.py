import threading
from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLineEdit,
                               QFormLayout, QTabWidget, QWidget, QComboBox, QTextEdit,
                               QSpinBox, QCheckBox, QMessageBox, QListWidget, QColorDialog)
from .style import label, button, theme
from ..control.access import probe, privacy, shortcut_error
from ..control.screen import protect
from ..settings import load_key, save_key, test_key, forget_key, OS, HOME

PAGES = ["understood", "key", "screen", "control", "microphone", "shortcut"]
COPY = {
    "understood": ("Before you start", "While a session is on, pictures of your screen and your voice go to Google. On the free tier Google may use them to improve its products. Close banking and private windows."),
    "key": ("Connect to Gemini", "Test your key with Google. Freeglide stores it in your system keyring."),
    "screen": ("See your screen", "Freeglide needs an image to locate things. Without this permission, screen tasks are off."),
    "control": ("Control mouse and keyboard", "Allow desktop actions and global shortcuts. Skip to use guidance only."),
    "microphone": ("Use your microphone", "Optional. Allow to speak with Freeglide or keep typing instead."),
    "shortcut": ("Choose your shortcut", "Open Freeglide or end the session from any app. This requires control permission.")
}


class Setup(QDialog):
    def __init__(self, bar, single=None):
        super().__init__(None, Qt.WindowStaysOnTopHint | Qt.Dialog)
        self.setWindowTitle("Freeglide · Setup")
        self.bar, self.cfg = bar, bar.cfg
        self.pages = [single] if single else PAGES[int(self.cfg.understood):]
        self.single, self.busy, self.watching = single, False, False
        self.setFixedWidth(460)
        box = QVBoxLayout(self)
        box.setContentsMargins(28, 24, 28, 24)
        box.setSpacing(14)
        self.brand = label("", "brand")
        self.title = label("", "heading")
        self.why = label("")
        self.why.setMinimumWidth(395)
        self.field = QLineEdit()
        self.link = button("Get a Gemini key ↗", lambda: QDesktopServices.openUrl(QUrl("https://aistudio.google.com/apikey")))
        self.system = button("Open Windows Settings" if OS=="Windows" else "Open System Settings", lambda: privacy(self.kind))
        self.input = button("Open Input Monitoring", lambda: privacy("input"))
        self.notice = label("")
        for w in (self.brand, self.title, self.why, self.field, self.link, self.system, self.input, self.notice):
            box.addWidget(w)
        row = QHBoxLayout()
        self.skip = button("Not now", self.next)
        self.allow = button("Allow", self.grant, "primary")
        row.addWidget(self.skip)
        row.addWidget(self.allow)
        box.addLayout(row)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.recheck)
        self.excluded = protect(self)
        self.render()

    def render(self):
        self.kind = k = self.pages[0]
        title, why = COPY[k]
        self.brand.setText("Freeglide" + ("" if self.single else f"     /     {PAGES.index(k)+1} of 6"))
        self.title.setText(title)
        self.why.setText(why)
        self.notice.setText("Allowed" if getattr(self.cfg, k, False) is True else "")
        self.field.setVisible(k in ("key", "shortcut"))
        self.field.setAccessibleName(title)
        self.field.setEchoMode(QLineEdit.Password if k=="key" else QLineEdit.Normal)
        self.field.setText(self.cfg.shortcut if k=="shortcut" else "")
        self.link.setVisible(k=="key")
        self.system.setVisible(OS=="Darwin" and k in ("screen", "control", "microphone"))
        self.input.setVisible(OS=="Darwin" and k=="control")
        self.skip.setText({"understood":"Quit", "microphone":"I'll type instead"}.get(k,"Not now"))
        self.allow.setText({"understood":"I understand", "key":"Test & save", "shortcut":"Finish"}.get(k,"Allow"))
        if k=="key":
            try:
                self.field.setText(self.bar.key or load_key())
                if self.field.text():
                    self.notice.setText("Saved key found. Test it to continue.")
            except Exception:
                self.notice.setText("Couldn't open the system keyring. Unlock it and retry.")
        self.allow.setFocus()
        QTimer.singleShot(0, self.adjustSize)

    def next(self, granted=False):
        self.timer.stop()
        self.watching = False
        if self.kind=="understood" and not granted:
            return self.reject()
        if self.kind in ("screen", "control", "microphone", "understood") and granted:
            setattr(self.cfg, self.kind, True)
        self.pages = self.pages[1:]
        if not self.pages and not self.single:
            self.cfg.setup = True
        self.cfg.save()
        if self.pages:
            self.render()
        else:
            self.accept()

    def grant(self):
        k = self.kind
        if k=="key":
            val = self.field.text().strip()
            self.busy = True
            self.allow.setEnabled(False)
            self.skip.setEnabled(False)
            self.field.setEnabled(False)
            self.notice.setText("Checking key with Google…")

            def verify():
                error = test_key(val)
                self.bar.post(lambda: self.checked(val, error))
            threading.Thread(target=verify, daemon=True).start()
            return
        if k=="shortcut":
            val = self.field.text().strip()
            err = shortcut_error(val)
            if err:
                return self.notice.setText(err)
            self.cfg.shortcut = val
        if k in ("screen", "control", "microphone"):
            self.watching = True
            return self.recheck()
        self.next(True)

    def recheck(self):
        if not self.watching:
            return
        if probe(self.kind, self.cfg.device):
            return self.next(True)
        self.notice.setText("Access blocked. Check your privacy settings or device and retry.")
        self.system.setVisible(OS!="Linux")
        if OS=="Darwin" and self.kind!="microphone":
            self.timer.start(1500)

    def checked(self, value, error):
        self.busy = False
        self.allow.setEnabled(True)
        self.skip.setEnabled(True)
        self.field.setEnabled(True)
        if error:
            return self.notice.setText(error)
        try:
            save_key(value)
        except Exception:
            return self.notice.setText("Couldn't save securely. Unlock the system keyring.")
        self.bar.key = value
        self.field.clear()
        self.next(True)

    def reject(self):
        if not self.busy:
            self.timer.stop()
            super().reject()


def confirm(parent, action):
    box = QMessageBox(parent)
    box.setWindowTitle("Freeglide")
    box.setText(action + "? This can't be undone.")
    choice = box.addButton(action.split()[0], QMessageBox.DestructiveRole)
    box.setStandardButtons(QMessageBox.Cancel)
    box.setDefaultButton(QMessageBox.Cancel)
    box.exec()
    return box.clickedButton() == choice


class Preferences(QDialog):
    def __init__(self, bar):
        super().__init__(None, Qt.Dialog | Qt.WindowStaysOnTopHint)
        self.setWindowTitle("Freeglide · Settings")
        self.bar, self.cfg = bar, bar.cfg
        self.resize(654, 546)
        self.excluded = protect(self)
        self.fields = {}
        box = QVBoxLayout(self)
        box.setContentsMargins(18, 18, 18, 18)
        box.addWidget(label("Freeglide   /   Settings", "brand"))
        tabs = self.tabs = QTabWidget()
        box.addWidget(tabs)
        self.page("General")
        self.entry("Open shortcut", "shortcut")
        self.choice("Action speed", "speed", ["Deliberate","Balanced","Fast"])
        self.choice("Thinking · next session", "thinking", ["Fastest","Careful"])
        self.choice("Keep typing focus", "focus", ["Automatic","Off"])
        self.check("Dark theme", "dark")
        self.check("Reduce motion", "reduced")
        self.entry("Instructions", "instructions", True)
        self.page("Permissions")
        for kind in ("screen","control","microphone"):
            self.permission(kind)
        self.form.addRow(button("Change Gemini key", lambda: self.bar.setup("key")))
        self.form.addRow(label("Allow screen access for guidance. Desktop actions and global hotkeys also need control permission."))
        self.page("Voice && notes")
        self.choice("Gemini voice", "voice", ["Kore","Puck","Aoede","Charon","Fenrir","Leda","Zephyr"])
        self.device = QComboBox()
        self.device.addItem("System default", None)
        from ..engine.audio import sd
        try:
            for i, dev in enumerate(sd.query_devices()):
                if dev["max_input_channels"]:
                    self.device.addItem(dev["name"][:46], i)
        except Exception:
            pass
        self.device.setCurrentIndex(max(0,self.device.findData(self.cfg.device)))
        self.form.addRow("Microphone", self.device)
        self.check("Headphones · allow interruption during playback", "headphones")
        self.form.addRow(label("With speakers, the microphone pauses while Freeglide speaks."))
        for k in ("ink", "paper"):
            b = button(getattr(self.cfg,k), lambda: None)
            b.clicked.connect(lambda _, btn=b: self.color(btn))
            self.form.addRow("Note text" if k=="ink" else "Note background", b)
            self.fields[k] = b.text
        self.page("Privacy")
        self.form.addRow(label("During sessions Google receives screen images, requests, instructions, saved preferences and enabled voice input. Freeglide saves no audio or screenshots. Text history stays on this computer."))
        self.form.addRow(button("Remove API key", lambda: self.erase("Remove API key")))
        self.form.addRow(button("Delete history", lambda: self.erase("Delete history")))
        self.form.addRow(label("Remembered preferences"))
        self.mem = QListWidget()
        self.mem.addItems(self.cfg.memories)
        self.form.addRow(self.mem)
        self.form.addRow(button("Reset memory", lambda: self.erase("Reset memory")))
        self.extra()
        self.message = label("")
        box.addWidget(self.message)
        box.addWidget(button("Save settings", self.save, "primary"))

    def extra(self):
        self.page("Usage")
        budget = self.bar.budget
        pct = budget.percent(self.cfg)
        self.form.addRow(label(f"Today  ·  {pct}% used","heading"))
        self.form.addRow(label(f"{budget.calls} requests   /   {budget.seconds/60:.1f} listening minutes"))
        for k,title in [("minutes","Daily minutes"),("requests","Daily requests")]:
            w = QSpinBox()
            w.setRange(1,100000)
            w.setValue(getattr(self.cfg,k))
            self.form.addRow(title,w)
            self.fields[k] = w.value
        self.form.addRow(label("The first limit reached ends work. Live turns and Lite requests count toward this local meter. Google may impose separate limits."))
        self.form.addRow(label("Test a notice without spending any budget"))
        self.demo = QComboBox()
        self.demo.addItems([f"{v}%" for v in range(10,101,10)])
        self.form.addRow(self.demo,button("Preview notice",self.preview))
        self.page("Private apps")
        self.form.addRow(label("Stop sharing if a visible window title or application matches any line. Close the private window before starting again."))
        self.entry("One per line","private",True)

    def preview(self):
        pct = int(self.demo.currentText()[:-1])
        self.reject()
        self.bar.notice(pct,True)

    def page(self, name):
        tab = QWidget()
        self.tabs.addTab(tab, name)
        self.form = QFormLayout(tab)
        self.form.setVerticalSpacing(12)

    def permission(self, kind):
        b = button("", lambda: change())
        def refresh():
            b.setText("Allowed · Revoke" if getattr(self.cfg,kind) else "Off · Allow")
        def change():
            if getattr(self.cfg,kind):
                setattr(self.cfg,kind,False)
                self.cfg.save()
            else:
                self.bar.setup(kind)
            refresh()
        refresh()
        self.form.addRow(COPY[kind][0], b)

    def check(self, title, k):
        field = QCheckBox(title)
        field.setChecked(getattr(self.cfg,k))
        self.form.addRow(field)
        self.fields[k] = field.isChecked

    def choice(self, title, k, items):
        field = QComboBox()
        field.addItems(items)
        field.setCurrentText(getattr(self.cfg, k))
        self.form.addRow(title, field)
        self.fields[k] = field.currentText

    def entry(self, title, k, multi=False):
        field = QTextEdit() if multi else QLineEdit()
        if multi:
            field.setAcceptRichText(False)
            field.setPlainText(getattr(self.cfg, k))
        else:
            field.setText(getattr(self.cfg, k))
        self.form.addRow(title, field)
        self.fields[k] = field.toPlainText if multi else field.text

    def color(self, btn):
        col = QColorDialog.getColor(parent=self)
        if col.isValid():
            btn.setText(col.name())

    def erase(self, what):
        if not confirm(self, what):
            return
        if what.startswith("Reset"):
            self.mem.clear()
            self.cfg.memories.clear()
            self.cfg.save()
        elif what.startswith("Delete"):
            (HOME/"history.json").unlink(missing_ok=True)
            self.bar.context = ""
        else:
            try:
                forget_key()
                self.bar.key = ""
            except Exception:
                return self.message.setText("Unlock the keyring and retry.")
        self.message.setText("Done.")

    def save(self):
        err = shortcut_error(self.fields["shortcut"]())
        if err:
            return self.message.setText(err)
        for k, read in self.fields.items():
            setattr(self.cfg, k, read())
        self.cfg.device = self.device.currentData()
        self.cfg.save()
        self.accept()
