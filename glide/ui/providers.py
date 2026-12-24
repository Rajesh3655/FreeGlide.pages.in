"""The same connection form is used at first run and when switching providers."""
import threading
import requests
from PySide6.QtCore import QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QComboBox,QLineEdit
from ..engine import connect
from ..engine.providers import NAMES, DEFAULTS, LINKS, GEMINI_MODELS, catalog, slot
from ..settings import save_key, load_key, forget_key
from .style import label, button


class Connections(QWidget):
    done = Signal(object)

    def __init__(self, setup):
        super().__init__()
        self.setup = setup
        self.cfg = setup.cfg
        self.cancel = threading.Event()
        self.tested = None
        self.done.connect(self.finished)
        box = QVBoxLayout(self)
        box.setContentsMargins(0,0,0,0)
        self.provider = QComboBox()
        self.provider.setAccessibleName("AI provider")
        for code,title in NAMES.items():
            self.provider.addItem(title,code)
        self.provider.setCurrentIndex(max(0,self.provider.findData(self.cfg.provider)))
        self.info = label("")
        self.browser = button("Continue with ChatGPT",lambda:self.start(True),"primary")
        self.router = button("Use OpenRouter sign-in",self.via_router)
        self.key = QLineEdit(placeholderText="API key")
        self.key.setEchoMode(QLineEdit.Password)
        self.key.setAccessibleName("API key")
        self.address = QLineEdit(self.cfg.endpoint)
        self.address.setAccessibleName("Server API base URL")
        self.address.setPlaceholderText("https://your-server.example/v1")
        self.model = QComboBox()
        self.model.setAccessibleName("Screen-capable model")
        self.model.setMinimumContentsLength(20)
        self.model.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.model.setMaxVisibleItems(10)
        self.model.hide()
        for widget in (self.provider,self.info,self.address,self.browser,self.router,self.key,self.model):
            box.addWidget(widget)
        links = QHBoxLayout()
        box.addLayout(links)
        self.link = button("Get API key ↗",lambda:QDesktopServices.openUrl(QUrl(LINKS[self.name])))
        self.remove = button("Disconnect",self.disconnect)
        links.addWidget(self.link)
        links.addWidget(self.remove)
        self.provider.currentIndexChanged.connect(self.select)
        self.provider.activated.connect(self.open_provider)
        self.key.textChanged.connect(self.reset_test)
        self.address.textChanged.connect(self.edit_address)
        self.filter = ""

    @property
    def name(self):
        return self.provider.currentData()

    def edit_address(self):
        self.key.clear()
        self.reset_test()

    def reset_test(self):
        self.tested = None
        self.model.setVisible(self.name=="gemini")
        self.setup.allow.setText("Load models" if self.name!="gemini" else "Test && save")
        self.setup.notice.clear()

    def select(self):
        self.filter = ""
        name = self.name
        self.reset_test()
        self.link.setVisible(name!="custom")
        self.key.setVisible(name!="chatgpt")
        self.link.setText("Manage usage ↗" if name=="chatgpt" else "Get API key ↗")
        self.address.setVisible(name=="custom")
        self.router.setVisible(name in ("claude","deepseek"))
        self.browser.setVisible(name=="router")
        self.browser.setText("Continue with ChatGPT" if name=="chatgpt" else "Continue with OpenRouter")
        self.key.setPlaceholderText("Optional for loopback servers" if name=="custom" else "Paste your API key")
        self.key.clear()
        self.model.clear()
        if name=="gemini":
            for code,title in GEMINI_MODELS.items():
                self.model.addItem(title,code)
            self.model.setCurrentIndex(max(0,self.model.findData(self.cfg.models.get(name,"gemini-live-1"))))
        self.info.setText({
            "chatgpt":"Sign in through your browser. Eligible requests use your ChatGPT plan. Review limits in Manage usage.",
            "router":"Sign in through OpenRouter or use a key. OpenRouter and your chosen model provider receive your request and screenshot.",
            "custom":"Use a trusted vision server with /models and /chat/completions. Screenshots go to this URL. Local Ollama and LM Studio are supported.",
            "gemini":"Use a Google AI Studio key for continuous Live voice or step-by-step Lite mode.",
            "openai":"Use OpenAI API billing. For an eligible ChatGPT subscription, select ChatGPT above.",
            "claude":"Use your Anthropic developer key, or sign in via OpenRouter for its Claude models. These billing options are separate.",
            "deepseek":"Use a DeepSeek API key, or sign in via OpenRouter for available DeepSeek vision models."
        }[name])
        self.remove.hide()
        try:
            if name=="chatgpt":
                with connect.locked():
                    account = connect.read().get("account",{})
                if account.get("access_token"):
                    self.setup.notice.setText("Connected · "+(account.get("email") or "ChatGPT"))
                    self.remove.show()
                    self.browser.show()
                    self.browser.setText("Reconnect ChatGPT")
                else:
                    self.setup.allow.setText("Continue with ChatGPT")
            else:
                key = load_key(slot(name,self.address.text().strip()))
                if key:
                    self.key.setText(key)
                    self.setup.notice.setText("Saved key · verify to use this provider.")
                    self.remove.show()
        except Exception:
            self.setup.notice.setText("Check your system keyring before connecting.")
        self.setup.fit()

    def open_provider(self, index):
        name = self.provider.itemData(index)
        if name in ("chatgpt", "router"):
            self.start(True)
        elif name in LINKS:
            QDesktopServices.openUrl(QUrl(LINKS[name]))

    def via_router(self):
        preferred = self.name
        self.provider.setCurrentIndex(self.provider.findData("router"))
        self.filter = "anthropic/" if preferred=="claude" else "deepseek/"
        self.start(True)

    def disconnect(self):
        from .setup import confirm
        name = self.name
        if not confirm(self,"Disconnect "+NAMES[name]):
            return
        if name=="chatgpt":
            self.start(False,True)
            return
        try:
            forget_key(slot(name,self.address.text().strip()))
            self.cleared(True)
        except Exception:
            self.setup.notice.setText("Could not remove the key. Unlock your system keyring.")

    def cleared(self,revoked):
        if self.cfg.provider==self.name:
            self.setup.bar.key = ""
            self.setup.bar.context = ""
            self.setup.bar.provider_changed()
        self.select()
        self.setup.notice.setText("Disconnected locally." if revoked else
                                  "Signed out locally. Revoke access in ChatGPT settings too.")

    def start(self,browser=False,remove=False):
        if self.setup.busy:
            return
        if self.tested is not None and not browser and not remove:
            return self.commit()
        name, value, address = self.name, self.key.text().strip(), self.address.text().strip()
        if name=="chatgpt" and not self.remove.isVisible() and not remove:
            browser = True
        self.cancel = threading.Event()
        cancel = self.cancel
        self.setup.busy = True
        self.setEnabled(False)
        self.setup.allow.setEnabled(False)
        self.setup.skip.setText("Cancel")
        self.setup.notice.setText("Complete sign-in in your browser…" if browser else "Checking connection…")
        self.setup.fit()

        def worker():
            key = value
            error = ""
            models = None
            try:
                if remove:
                    models = connect.sign_out()
                else:
                    if browser and name=="router":
                        key = connect.authorize(name,cancel)
                    if browser and name=="chatgpt":
                        connect.login(cancel)
                    if not cancel.is_set():
                        models = catalog(name,key,address)
            except PermissionError:
                error = "Access denied. Check your key or reconnect."
            except requests.RequestException:
                error = "Connection failed. Check your network or server."
            except (ValueError,connect.ConnectError,RuntimeError) as exc:
                error = str(exc) if type(exc) in (ValueError,connect.ConnectError,RuntimeError) else "Invalid provider response."
            except Exception:
                error = "Could not verify the connection. Check your model, account and keyring."
            self.done.emit((cancel,name,key,address,models,error,remove))
        threading.Thread(target=worker,daemon=True).start()

    def finished(self,result):
        cancel,name,key,address,models,error,remove = result
        self.setup.busy = False
        self.setEnabled(True)
        self.setup.allow.setEnabled(True)
        self.setup.skip.setText("Not now")
        if cancel.is_set():
            self.select()
            return self.setup.notice.setText("Cancelled.")
        if error:
            self.setup.notice.setText(error)
            self.setup.fit()
            return
        if remove:
            return self.cleared(models)
        self.tested = (name,key,address)
        self.catalog = models
        if name=="gemini":
            return self.commit()
        if name=="chatgpt":
            self.remove.show()
            self.browser.setText("Reconnect ChatGPT")
            self.browser.show()
        self.model.clear()
        for code,title in models.items():
            self.model.addItem(str(title),code)
        prefer = self.cfg.models.get(name,DEFAULTS.get(name,""))
        idx = self.model.findData(prefer)
        if self.filter:
            idx = next((i for i,k in enumerate(models) if k.startswith(self.filter)),-1)
        self.model.setCurrentIndex(max(0,idx))
        self.model.show()
        self.setup.allow.setText("Use this model")
        text = ("Using ChatGPT plan. Choose a vision model; audio-capable models are marked Voice." if name=="chatgpt"
                else "Connected. Choose a model with vision.")
        if self.filter and idx < 0:
            text = "No matching vision model on OpenRouter. Choose another model or use a direct key."
            self.model.setCurrentIndex(-1)
        self.setup.notice.setText(text)
        self.setup.fit()

    def commit(self):
        name,key,address = self.tested
        if name!="gemini" and not self.model.currentData():
            return self.setup.notice.setText("Select a model first.")
        try:
            if key:
                save_key(key,slot(name,address))
            verified = key or ("connected" if name=="chatgpt" else "local")
            if name=="custom":
                self.cfg.endpoint = address
                self.cfg.no_key = not key
            self.cfg.provider = name
            self.cfg.models[name] = self.model.currentData()
            self.cfg.catalogs[name] = self.catalog
            self.setup.bar.key = verified
            self.setup.bar.context = ""
            self.setup.bar.lite.setChecked(name=="gemini" and self.cfg.models[name]!="gemini-live-1")
            self.setup.bar.provider_changed()
        except Exception:
            return self.setup.notice.setText("Could not save securely. Check your system keyring.")
        self.key.clear()
        self.setup.next(True)
