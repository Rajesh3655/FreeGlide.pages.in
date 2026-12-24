import array
import math
import io
import wave
import os
import subprocess
import shutil
from ..settings import OS, LOUDNESS
try:
    import sounddevice as sd
except Exception:  # no microphone library: typing still works
    sd = None

def speak(text):
    """Read a reply aloud with the voice built into the computer."""
    try:
        if OS == "Darwin":
            p = subprocess.Popen(["say"], stdin=subprocess.PIPE)
            p.stdin.write(text.encode())
            p.stdin.close()
        elif OS == "Windows":
            script = ("Add-Type -AssemblyName System.Speech; "
                      "(New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak($env:FG_TEXT)")
            subprocess.Popen(["powershell", "-NoProfile", "-Command", script],
                             env={**os.environ, "FG_TEXT": text}, creationflags=subprocess.CREATE_NO_WINDOW)
        elif shutil.which("spd-say"):
            subprocess.Popen(["spd-say", "--", text])
    except Exception:
        pass

def record(task):
    chunks, spoke, quiet = [], False, 0
    if sd is None:
        raise RuntimeError("I can't hear you. Type your request instead.")
    with sd.RawInputStream(device=task.cfg.device, samplerate=16000, channels=1, dtype="int16", blocksize=1600) as mic:
        while not task.finish.is_set() and len(chunks) < 300:
            task.check()
            data = bytes(mic.read(1600)[0])
            chunks.append(data)
            if len(chunks)%10==0:
                task.meter(seconds=1, pause=mic.stop, resume=mic.start)
            samples = array.array("h", data)
            loud = math.sqrt(sum(s*s for s in samples) / max(1, len(samples))) > LOUDNESS
            spoke = spoke or loud
            quiet = 0 if loud else quiet+1
            if quiet >= (15 if spoke else 80):
                break
    if not spoke:
        raise ValueError("I didn't hear anything.")
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"".join(chunks))
    return out.getvalue()

