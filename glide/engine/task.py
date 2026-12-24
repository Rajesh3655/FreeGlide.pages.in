import threading
import asyncio
import queue

from ..control.desktop import Desktop, Stopped
from ..control.screen import capture, different
from ..safety import needs_ok, describe, validate
from ..control.guard import Guard, TakenOver
from ..safety import guidance, VISUAL, SECRET
from .audio import speak, record, transcribe_voice
from .providers import ask_provider
from .lite import ask_model, MAX_STEPS


class Task:
    def __init__(self, ui, request, voice):
        self.ui, self.request, self.voice = ui, request, voice
        self.stop, self.finish = threading.Event(), threading.Event()
        self.guard = Guard(self.stop)
        self.sharing = False
        self.live = ui.cfg.provider=='gemini' and not ui.lite.isChecked()
        self.listening = False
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
        self.pending_action = None
        self.user_focus = ui.editing

    def check(self):
        if self.stop.is_set():
            raise Stopped

    def update(self, state, text=""):
        self.check()
        self.ui.post(lambda: self.ui.status(state, text) if self.ui.task is self and not self.ui.choice and not self.ui.pending else None)

    def report(self, msg):
        self.update("Ready", msg)
        if self.voice and msg:
            speak(msg, self.cfg, self.stop)

    def prompt(self, kind):
        event = threading.Event()
        self.dialog = (kind, event)
        self.ui.post(lambda: self.ui.prompt(self, kind, event))
        while not event.wait(.05):
            self.check()
        self.check()
        return self.decision

    def meter(self,calls=0,seconds=0,pause=None,resume=None):
        self.check()
        event = self.ui.call(lambda:self.ui.count(self,calls,seconds))
        if event == 100:
            raise ValueError("Daily budget reached. See Settings → Usage.")
        if event == 50:
            self.sharing = False
            if pause:
                pause()
            if not self.prompt("half"):
                raise Stopped
            if resume:
                resume()
            self.sharing = True
            self.update("Listening" if self.voice else "Thinking")

    def action(self, a):
        self.check()
        self.guard.check()
        a["window"] = self.ui.target_name
        a["intent"] = self.request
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
        if kind=="remember":
            text = str(a.get("text","")).strip()
            if not text or len(text)>250 or SECRET.search(text) or text.casefold() not in self.request.casefold():
                raise ValueError("Please state the exact preference you want saved.")
            ok = True
            a["target"] = text
        if ok:
            self.pending_action = a
            original = self.ui.target_window
            approved = threading.Event()
            self.ui.call(lambda: self.ui.confirm(self, a, approved))
            while not approved.wait(0.05):
                self.guard.check()
            self.check()
            if not self.approved:
                self.update("Ready", "Declined. I skipped that step.")
                return False
            if kind not in ("remember","open_app","open_url") and original:
                monitor, _ = capture(self.ui, self.number)
                if self.ui.target_window != original or self.desktop.monitor != monitor:
                    raise ValueError("The destination changed. Please review it and ask again.")
            self.desktop.expected = None
        self.update("Acting", describe(a))
        self.guard.check()
        if kind=="remember":
            def remember():
                if text not in self.cfg.memories:
                    self.cfg.memories.append(text)
                    self.cfg.save()
            self.ui.call(remember)
        else:
            self.desktop.execute(a, self.stop)
            if self.user_focus and self.cfg.focus=="Automatic" and kind not in VISUAL:
                self.guard.check()
                self.ui.call(lambda: self.ui.reveal() if self.ui.task is self else None)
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
        self.sharing = True
        audio = None
        if self.voice:
            self.listening = True
            self.update("Listening", "Speak naturally; pause to send your request.")
            try:
                audio = record(self)
            except (Stopped,ValueError):
                raise
            except Exception:
                self.ui.post(lambda: self.ui.problem("mic",self) if self.ui.task is self else None)
                return
            finally:
                self.listening = False
                self.volume = 0
            self.check()
            if self.cfg.provider!="gemini":
                self.update("Thinking","Recognizing your voice with the selected provider…")
                self.request = transcribe_voice(self.cfg,self.key,audio,self.stop)
                self.check()
                audio = None
                if not self.request or self.request.lower().strip(".! ")=="stop":
                    return self.update("Ready","Stopped." if self.request else "I didn't catch that. Try again.")
        self.desktop = Desktop(self.ui, self.stop, self.guard)
        for step in range(MAX_STEPS):
            self.check()
            self.meter(calls=1)
            self.guard.fresh()
            self.update("Thinking")
            self.desktop.monitor, jpeg = capture(self.ui, self.number)
            self.check()
            prompt = f"User preferences: {self.cfg.instructions} {self.cfg.memories}\n"
            prompt += f"Earlier request for context only: {self.context}\n"
            prompt += f"Request: {self.request}" if self.request else "The request is in the attached audio."
            prompt += "\nActions taken so far:\n" + ("\n".join(self.history[-12:]) or "none")
            prompt += f"\nDisplay {self.ui.display[0]} of {self.ui.display[1]}."
            clip = audio if step == 0 else None
            if self.cfg.provider=="gemini":
                a = ask_model(self.key, prompt, jpeg, clip, self.stop, lambda s: self.update("Thinking", s))
            else:
                a = ask_provider(self.cfg,self.key,prompt,jpeg,self.stop)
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
                self.ui.call(lambda: self.ui.answer(False) if self.ui.task is self else None)
                self.history.append("User took over. Inspect the new state. Never repeat an old action.")
                continue
        self.report(f"I stopped after {MAX_STEPS} steps.")

    def verify(self, a, before):
        if a["action"] in VISUAL or a["action"]=="remember":
            return
        self.desktop.pause(self.stop, {"Deliberate":1.2,"Balanced":.65,"Fast":.35}[self.cfg.speed])
        _, after = capture(self.ui,self.number)
        if not different(before, after):
            self.failures += 1
            self.history.append("No visible change. Check expected result and use another approach.")
            if self.failures >= 3 or needs_ok(a):
                raise ValueError("I couldn't verify the result. Please check before trying again.")
        else:
            self.failures = 0
        return after

