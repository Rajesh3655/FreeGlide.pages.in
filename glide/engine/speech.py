"""Local Windows text-to-speech. All COM calls stay on the owning thread."""
import re
from ..settings import OS


def system_voices():
    if OS!="Windows":
        return []
    try:
        from win32com.client import Dispatch
        return [item.GetDescription() for item in Dispatch("SAPI.SpVoice").GetVoices()]
    except Exception:
        return []


class Narrator:
    def __init__(self, cfg):
        self.cfg = cfg
        self.engine = None
        self.buffer = ""
        self.pending = False
        self.initialized = False

    def open(self):
        if self.engine is None:
            import pythoncom
            from win32com.client import Dispatch
            pythoncom.CoInitialize()
            self.initialized = True
            self.engine = Dispatch("SAPI.SpVoice")
            for token in self.engine.GetVoices():
                if token.GetDescription()==self.cfg.local_voice:
                    self.engine.Voice = token
                    break
            self.engine.Rate = max(-3,min(7,int(self.cfg.voice_rate)))

    def feed(self, text, final=False):
        self.buffer += text
        if not final and not re.search(r"[.!?।。！？]\s*$", self.buffer) and (
                len(self.buffer)<85 or not self.buffer.endswith(" ")):
            return
        phrase, self.buffer = self.buffer.strip(),""
        if phrase:
            self.open()
            self.engine.Speak(phrase,17)  # asynchronous, plain text only
            self.pending = True

    def playing(self):
        if self.pending and self.engine.WaitUntilDone(0):
            self.pending = False
        return self.pending

    def clear(self):
        if self.engine and self.pending:
            self.engine.Speak("",19)  # purge pending speech
        self.buffer = ""
        self.pending = False

    def close(self):
        self.clear()
        self.engine = None
        if self.initialized:
            import pythoncom
            pythoncom.CoUninitialize()
            self.initialized = False
