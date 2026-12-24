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

def speak(text, cfg, stop):
    """Read a reply aloud with the voice built into the computer."""
    try:
        if OS == "Darwin":
            p = subprocess.Popen(["say"], stdin=subprocess.PIPE)
            p.stdin.write(text.encode())
            p.stdin.close()
        elif OS == "Windows":
            from .speech import Narrator
            voice = Narrator(cfg)
            try:
                voice.feed(text,True)
                while voice.playing() and not stop.wait(.04):
                    pass
            finally:
                voice.close()
        elif shutil.which("spd-say"):
            subprocess.Popen(["spd-say", "--", text])
    except Exception:
        pass

def record(task):
    chunks, spoke, quiet = [], False, 0
    ambient = []
    ceiling = max(80, LOUDNESS)
    threshold = ceiling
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
            level = math.sqrt(sum(s*s for s in samples) / max(1, len(samples)))
            task.volume = min(100,round(level/35))
            if len(ambient) < 5:
                ambient.append(level)
                if len(ambient) == 5:
                    floor = sorted(ambient)[1]
                    threshold = max(80, min(ceiling, round(floor*1.8)))
            loud = level > threshold
            spoke = spoke or loud
            quiet = 0 if loud else quiet+1
            if quiet >= (8 if spoke else 80):
                break
    if not spoke:
        raise ValueError("No speech detected. Try again or check the microphone in Settings → Voice.")
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"".join(chunks))
    return out.getvalue()


def transcribe_local(wav, stop):
    """Use the Windows desktop speech recognizer with an in-memory WAV on stdin."""
    if OS != "Windows":
        raise ValueError("Use typing with this provider, or select Gemini for voice on this system.")
    command = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$language = [System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers() | Select-Object -First 1
$engine = New-Object System.Speech.Recognition.SpeechRecognitionEngine($language)
$stream = New-Object System.IO.MemoryStream
[Console]::OpenStandardInput().CopyTo($stream)
$stream.Position = 0
$engine.SetInputToWaveStream($stream)
$engine.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar))
[Console]::OutputEncoding = [Text.Encoding]::UTF8
while ($null -ne ($result = $engine.Recognize())) {
    if ($result.Confidence -lt 0.4) {exit 2}
    [Console]::WriteLine($result.Text)
}
$engine.Dispose()
"""
    if stop.is_set():
        return ""
    try:
        result = subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-Command",command],
                                input=wav,capture_output=True,timeout=45,creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError,subprocess.SubprocessError):
        raise ValueError("Windows dictation is unavailable. Try typing instead.") from None
    if result.returncode:
        raise ValueError("Couldn't recognize speech. Check your Windows speech language or type instead.")
    return result.stdout.decode("utf-8-sig").strip()

