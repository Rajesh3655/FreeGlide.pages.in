import threading
import asyncio
import queue

from ..control.desktop import Desktop, Stopped
from ..control.screen import capture
from ..safety import needs_ok, describe, validate
from ..control.guard import Guard, TakenOver
from ..safety import guidance, VISUAL, SECRET
from .audio import speak, record
from .lite import ask_model, MAX_STEPS


class Task:
    def __init__(self, ui, request, voice):
        self.ui, self.request, self.voice = ui, request, voice
        self.stop, self.finish = threading.Event(), threading.Event()
        self.guard = Guard(self.stop)
        self.live = not ui.lite.isChecked()
        self.messages = queue.Queue()
        self.muted = False
        self.volume = 0
        self.dialog = None
        self.number = None
        self.failures = 0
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

    def prompt(self, kind):
        event = threading.Event()
        self.dialog = (kind, event)
        self.ui.post(lambda: self.ui.prompt(self, kind, event))
        while not event.wait(.05):
            self.check()
        self.check()
        return self.decision

    def action(self, a):
        self.check()
        self.guard.check()
        a["window"] = self.ui.target_name
        ok = needs_ok(a)
        validate(a)
        kind = a["action"]
        if kind == "look":
            self.number = int(a["monitor"])
            return True
        if kind not in VISUAL and guidance(self.request):
            if "x" in a and "y" in a:
                self.ui.call(lambda: self.ui.point(*self.desktop.xy(a), 5000))
            self.report("Guidance only. Say ‘now do it’ to act.")
            return False
        if kind in ("type","key") and (SECRET.search(a["window"]) or SECRET.search(self.request)):
            raise ValueError("Please enter sensitive information yourself.")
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
                self.guard.check()
            self.check()
            if not self.approved:
                self.update("Ready", "Declined. Nothing sent or changed.")
                return False
            self.desktop.expected = None
        self.update("Acting", describe(a))
        self.guard.check()
        self.desktop.execute(a, self.stop)
        if kind == 'type':
            self.last_text = a.get('text','')
        self.history.append(describe(a))
        if kind == "point":
            self.report(a.get("say", "") or "It is right here.")
            return False
        return True

    def run(self):
        try:
            if self.live:
                from .live import Live
                asyncio.run(Live(self).run())
            else:
                self.run_lite()
        except Stopped:
            pass
        except PermissionError:
            self.ui.post(lambda: self.ui.problem("key",self))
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
            try:
                audio = record(self)
            except Exception:
                self.ui.post(lambda: self.ui.problem("mic",self) if self.ui.task is self else None)
                return
            self.check()
        self.desktop = Desktop(self.ui, self.stop, self.guard)
        for step in range(MAX_STEPS):
            self.check()
            self.guard.fresh()
            self.update("Thinking")
            self.desktop.monitor, jpeg = capture(self.ui, self.number)
            prompt = f"User preferences: {self.cfg.instructions}\\n"
            prompt += f"Earlier request for context only: {self.context}\n"
            prompt += f"Request: {self.request}" if self.request else "The request is in the attached audio."
            prompt += "\nActions taken so far:\n" + ("\n".join(self.history[-12:]) or "none")
            prompt += f"\nDisplay {self.ui.display[0]} of {self.ui.display[1]}."
            clip = audio if step == 0 else None
            a = ask_model(self.key, prompt, jpeg, clip, self.stop, lambda s: self.update("Thinking", s))
            self.check()
            if clip:
                self.request = str(a.get("heard", "")).strip()
                if self.request.lower().rstrip(".! ") == "stop":
                    return self.update("Ready","Stopped.")
                if not self.request:
                    return self.update("Ready", "I didn't catch that. Try again.")
            try:
                self.desktop.check_takeover()
                if not self.action(a):
                    return
                self.verify(a, jpeg)
            except TakenOver:
                self.history.append("User took over. Inspect the new state. Never repeat an old action.")
                continue
        self.report(f"I stopped after {MAX_STEPS} steps.")

    def verify(self, a, before):
        if a["action"] in VISUAL:
            return
        self.desktop.pause(self.stop, {"Deliberate":1.2,"Balanced":.65,"Fast":.35}[self.cfg.speed])
        _, after = capture(self.ui,self.number)
        if after == before:
            self.failures += 1
            self.history.append("No visible change. Check expected result and use another approach.")
            if self.failures >= 3 or needs_ok(a):
                raise ValueError("I couldn't verify the result. Please check before trying again.")
        else:
            self.failures = 0
        return after

