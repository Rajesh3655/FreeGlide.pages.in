import threading

from ..control.desktop import Desktop, Stopped
from ..control.screen import capture
from ..safety import needs_ok, describe, validate
from .audio import speak, record
from .lite import ask_model, MAX_STEPS


class Task:
    def __init__(self, ui, request, voice):
        self.ui, self.request, self.voice = ui, request, voice
        self.stop, self.finish = threading.Event(), threading.Event()
        self.cfg = ui.cfg
        self.practice = ui.practice.isChecked() or not self.cfg.control
        self.key = ui.key
        self.context = ui.context
        self.history = []
        self.desktop = None

    def check(self):
        if self.stop.is_set():
            raise Stopped

    def update(self, state, text=""):
        self.check()
        self.ui.post(lambda: self.ui.status(state, text) if self.ui.task is self else None)

    def report(self, msg):
        self.update("Ready", msg)
        if self.voice and msg:
            speak(msg)

    def action(self, a):
        self.check()
        ok = needs_ok(a)
        validate(a)
        kind = a["action"]
        if kind in ("ask", "done"):
            self.report(a.get("say", "") or "Done.")
            return False
        if self.practice and kind not in ("point", "draw", "clear_drawings"):
            if "x" in a and "y" in a:
                self.ui.call(lambda: self.ui.point(*self.desktop.xy(a), 4000))
            self.update("Ready", "Practice only · " + describe(a))
            return False
        if ok:
            approved = threading.Event()
            self.ui.call(lambda: self.ui.confirm(self, a, approved))
            while not approved.wait(0.05):
                self.check()
            self.check()
            if not self.approved:
                self.update("Ready", "Declined. Nothing sent or changed.")
                return False
            self.desktop.expected = None
        self.update("Acting", describe(a))
        self.desktop.execute(a, self.stop)
        self.history.append(describe(a))
        if kind == "point":
            self.report(a.get("say", "") or "It is right here.")
            return False
        return True

    def run(self):
        try:
            self.run_lite()
        except Stopped:
            pass
        except PermissionError:
            self.update("Ready", "Google did not accept this key.")
        except Exception as exc:
            if not self.stop.is_set():
                self.update("Ready", str(exc) if isinstance(exc, (ValueError, RuntimeError)) else
                            "Request failed · " + type(exc).__name__)
        finally:
            self.ui.post(lambda: self.ui.finished(self))

    def run_lite(self):
        audio = None
        if self.voice:
            self.update("Listening", "Speak, then pause")
            audio = record(self)
            self.check()
        self.desktop = Desktop(self.ui, self.stop)
        for step in range(MAX_STEPS):
            self.check()
            self.update("Thinking")
            self.desktop.monitor, jpeg = capture(self.ui)
            prompt = f"User preferences: {self.cfg.instructions}\\n"
            prompt += f"Earlier request for context only: {self.context}\n"
            prompt += f"Request: {self.request}" if self.request else "The request is in the attached audio."
            prompt += "\nActions taken so far:\n" + ("\n".join(self.history[-12:]) or "none")
            clip = audio if step == 0 else None
            a = ask_model(self.key, prompt, jpeg, clip, self.stop, lambda s: self.update("Thinking", s))
            self.check()
            if clip:
                self.request = str(a.get("heard", "")).strip()
                if not self.request:
                    return self.update("Ready", "I didn't catch that. Try again.")
            self.desktop.check_takeover()
            if not self.action(a):
                return
            self.desktop.pause(self.stop, 1)
        self.report(f"I stopped after {MAX_STEPS} steps.")
