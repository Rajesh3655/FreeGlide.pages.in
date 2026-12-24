import threading
from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLineEdit,
                               QFormLayout, QTabWidget, QWidget, QComboBox, QTextEdit,
                               QSpinBox, QCheckBox, QMessageBox, QListWidget, QColorDialog)
from .style import label, button, theme
from ..control.access import probe, privacy, shortcut_error
from ..control.screen import protect
from ..settings import OS, HOME
from .providers import Connections
from ..engine.providers import NAMES, DEFAULTS, GEMINI_MODELS, credential
from ..engine.speech import system_voices

PAGES = ["understood", "key", "screen", "control", "microphone", "shortcut"]
COPY = {
    "understood": ("Before you start", "Your selected AI receives requests and screen images. When you use voice, Freeglide may send audio to that provider for transcription. Windows dictation runs locally when a provider has no speech service. Close private windows before sharing your screen."),
    "key": ("Choose your AI", "Your provider receives the screen images for each task. Credentials are protected by your system keyring."),
    "screen": ("See your screen", "Freeglide needs an image to locate things. Without this permission, screen tasks are off."),
    "control": ("Control mouse and keyboard", "Allow desktop actions and global shortcuts. Skip to use guidance only."),
    "microphone": ("Use your microphone", "Freeglide listens while voice mode is active. If it cannot hear you, choose an input in Settings → Voice."),
    "shortcut": ("Choose your shortcut", "Open Freeglide or end the session from any app. This requires control permission.")
}


class Setup(QDialog):
    def __init__(self, bar, single=None):
        super().__init__(bar, Qt.WindowStaysOnTopHint | Qt.Dialog)
        self.setWindowTitle("Freeglide · Setup")
        self.bar, self.cfg = bar, bar.cfg
        self.pages = [single] if single else PAGES[int(self.cfg.understood):]
        self.single, self.busy, self.watching = single, False, False
        self.setFixedWidth(500)
        self.layout_timer = QTimer(self)
        self.layout_timer.setSingleShot(True)
        self.layout_timer.timeout.connect(self.adjustSize)
        box = QVBoxLayout(self)
        box.setContentsMargins(28, 24, 28, 24)
        box.setSpacing(14)
        self.brand = label("", "brand")
        self.title = label("", "heading")
        self.why = label("")
        self.why.setMinimumWidth(435)
        self.field = QLineEdit()
        self.connections = Connections(self)
        self.system = button("Open Windows Settings" if OS=="Windows" else "Open System Settings", lambda: privacy(self.kind))
        self.input = button("Open Input Monitoring", lambda: privacy("input"))
        self.notice = label("")
        for w in (self.brand, self.title, self.why, self.field, self.connections, self.system, self.input, self.notice):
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
        self.field.setVisible(k=="shortcut")
        self.field.setAccessibleName(title)
        self.field.setEchoMode(QLineEdit.Password if k=="key" else QLineEdit.Normal)
        self.field.setText(self.cfg.shortcut if k=="shortcut" else "")
        self.connections.setVisible(k=="key")
        self.system.setVisible(OS=="Darwin" and k in ("screen", "control", "microphone"))
        self.input.setVisible(OS=="Darwin" and k=="control")
        self.skip.setText({"understood":"Quit", "microphone":"I'll type instead"}.get(k,"Not now"))
        self.allow.setText({"understood":"I understand", "key":"Test & save", "shortcut":"Finish"}.get(k,"Allow"))
        if k=="key":
            self.connections.select()
        self.allow.setFocus()
        self.fit()

    def fit(self):
        self.layout_timer.start(0)

    def next(self, granted=False):
        if self.busy:
            self.connections.cancel.set()
            self.notice.setText("Cancelling…")
            return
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
            return self.connections.start()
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

    def reject(self):
        if self.busy:
            self.connections.cancel.set()
        else:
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
        self.resize(724, 582)
        self.excluded = protect(self)
        self.fields = {}
        box = QVBoxLayout(self)
        box.setContentsMargins(18, 18, 18, 18)
        box.addWidget(label("Freeglide   /   Settings", "brand"))
        tabs = self.tabs = QTabWidget()
        box.addWidget(tabs)
        self.page("AI && Models")
        self.provider = QComboBox()
        self.model = QComboBox()
        self.provider.setAccessibleName("AI provider")
        self.model.setAccessibleName("AI model")
        self.model.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        for code,name in NAMES.items():
            self.provider.addItem(name,code)
        self.provider.setCurrentIndex(self.provider.findData(self.cfg.provider))
        self.form.addRow("AI provider",self.provider)
        self.form.addRow("Model",self.model)
        self.connection_info = label("")
        self.form.addRow(self.connection_info)
        self.form.addRow(button("Connect, refresh models or disconnect",self.providers))
        self.provider.currentIndexChanged.connect(self.refresh_models)
        self.refresh_models()
        self.choice("Thinking · Gemini Live", "thinking", ["Fastest","Careful"])
        self.entry("Instructions", "instructions", True)
        self.page("General")
        self.entry("Open shortcut", "shortcut")
        self.choice("Action speed", "speed", ["Deliberate","Balanced","Fast"])
        self.choice("Keep typing focus", "focus", ["Automatic","Off"])
        self.check("Dark theme", "dark")
        self.check("Reduce motion", "reduced")
        self.page("Permissions")
        for kind in ("screen","control","microphone"):
            self.permission(kind)
        self.form.addRow(label("Allow screen access for guidance. Desktop actions and global hotkeys also need control permission."))
        self.page("Voice")
        if OS=="Windows":
            self.choice("Reply engine", "voice_engine", ["Automatic","Windows local"])
        self.choice("Google Live voice", "voice", ["Kore","Puck","Aoede","Charon","Fenrir","Leda","Zephyr"])
        if OS=="Windows":
            self.choice("Windows voice","local_voice",["System default"]+system_voices())
            rate = QSpinBox()
            rate.setRange(-3,7)
            rate.setValue(self.cfg.voice_rate)
            self.fields["voice_rate"] = rate.value
            self.form.addRow("Windows speed · 0 is normal",rate)
        self.form.addRow(label("Voice recognition uses the selected provider's speech service when available. OpenAI API, DeepSeek and OpenRouter use their speech-to-text services; audio-capable ChatGPT models can transcribe directly. Other providers use Windows dictation when available. Cloud transcription may use provider credits."))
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
        self.page("Notes")
        for k in ("ink", "paper"):
            b = button(getattr(self.cfg,k), lambda: None)
            b.clicked.connect(lambda _, btn=b: self.color(btn))
            self.form.addRow("Note text" if k=="ink" else "Note background", b)
            self.fields[k] = b.text
        self.page("Privacy")
        self.form.addRow(label("Your selected service receives requests and screen images. Voice audio goes to its speech service when available; Windows dictation stays on this computer. Freeglide saves no audio or screenshots. Text history stays on this computer."))
        self.form.addRow(button("Manage connections or remove keys", self.providers))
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

    def providers(self):
        dialog = Setup(self.bar,"key")
        dialog.connections.provider.setCurrentIndex(self.provider.currentIndex())
        if dialog.exec():
            self.provider.setCurrentIndex(self.provider.findData(self.cfg.provider))
        self.refresh_models()

    def refresh_models(self):
        name = self.provider.currentData()
        models = GEMINI_MODELS if name=="gemini" else self.cfg.catalogs.get(name,{})
        self.model.clear()
        for code,title in models.items():
            self.model.addItem(title,code)
        selected = self.cfg.models.get(name,DEFAULTS.get(name,""))
        if name=="gemini":
            selected = DEFAULTS[name] if self.bar.lite.isChecked() else "gemini-live-1"
        if not models:
            self.model.addItem(selected or "Connect to list your available models",selected)
        self.model.setCurrentIndex(max(0,self.model.findData(selected)))
        self.model.setEnabled(bool(models))
        connected = self.cfg.provider==name and self.bar.key
        message = "Active connection · "+NAMES[name] if connected else "Connect to verify access and load models for this provider."
        self.connection_info.setText(message+"  Only Gemini Live continuously streams voice. Other models work one screenshot at a time.")

    def extra(self):
        self.page("Usage")
        if self.cfg.provider=="chatgpt":
            self.form.addRow(button("Manage ChatGPT usage ↗",lambda:QDesktopServices.openUrl(QUrl("https://chatgpt.com/settings/usage"))))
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
        self.form.addRow(label("The first limit reached ends work. Live turns and Lite requests count toward this local meter. Providers may impose separate limits."))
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
        self.message.setText("Done.")

    def save(self):
        err = shortcut_error(self.fields["shortcut"]())
        if err:
            return self.message.setText(err)
        name, model = self.provider.currentData(), self.model.currentData()
        if name!=self.cfg.provider:
            self.tabs.setCurrentIndex(0)
            from dataclasses import replace
            try:
                key = credential(replace(self.cfg,provider=name)) if name in self.cfg.models else ""
            except Exception:
                key = ""
            if not key or not model:
                return self.message.setText("Connect this provider first to choose a verified model.")
            self.bar.key = key
            self.bar.context = ""
            self.cfg.provider = name
        if model:
            self.cfg.models[name] = model
        self.bar.lite.setChecked(name=="gemini" and model==DEFAULTS["gemini"])
        for k, read in self.fields.items():
            setattr(self.cfg, k, read())
        self.cfg.device = self.device.currentData()
        self.cfg.save()
        self.accept()
