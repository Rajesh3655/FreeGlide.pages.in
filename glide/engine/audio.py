import array
import math
import io
import wave
import os
import subprocess
import shutil
import base64
import requests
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


def transcribe_voice(cfg, key, audio, stop):
    """Turn a captured command into text with the selected provider when supported."""
    if stop.is_set():
        return ""

    name = cfg.provider
    headers = {"Authorization": "Bearer "+key} if key and key!="connected" else {}
    try:
        if name == "openai":
            response = requests.post("https://api.openai.com/v1/audio/transcriptions",
                headers=headers, data={"model":"gpt-transcribe"},
                files={"file":("freeglide.wav",audio,"audio/wav")}, timeout=(12,75), allow_redirects=False)
            field = "text"
        elif name == "deepseek":
            response = requests.post("https://api.deepseek.com/v1/tools/asr", headers=headers,
                files={"file":("freeglide.wav",audio,"audio/wav")}, timeout=(12,75), allow_redirects=False)
            field = "text"
        elif name == "router":
            response = requests.post("https://openrouter.ai/api/v1/audio/transcriptions", headers=headers,
                json={"model":"openai/whisper-large-v3",
                      "input_audio":{"data":base64.b64encode(audio).decode("ascii"),"format":"wav"}},
                timeout=(12,75), allow_redirects=False)
            field = "text"
        elif name == "chatgpt":
            from . import connect
            token = connect.token()
            data = base64.b64encode(audio).decode("ascii")
            response = requests.post(connect.API+"/responses",
                headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"},
                json={"model":cfg.models[name],"store":False,
                      "instructions":"Transcribe the spoken command exactly. Return only the words you hear, in the original language.",
                      "input":[{"role":"user","content":[
                          {"type":"input_audio","audio_url":"data:audio/wav;base64,"+data}]}]},
                timeout=(12,75), allow_redirects=False)
            field = "output_text"
        elif name == "custom":
            from .providers import endpoint
            response = requests.post(endpoint(name,cfg.endpoint)+"/audio/transcriptions", headers=headers,
                data={"model":cfg.models.get(name,"whisper-1")},
                files={"file":("freeglide.wav",audio,"audio/wav")}, timeout=(12,75), allow_redirects=False)
            field = "text"
        else:
            return transcribe_local(audio,stop)
    except requests.RequestException:
        raise RuntimeError("AI speech recognition could not connect. Check your provider access and try again.") from None

    if stop.is_set():
        return ""
    if response.status_code in (401,403):
        raise PermissionError
    if response.status_code == 429:
        raise RuntimeError("Speech recognition usage limit reached. Check your provider plan or try again later.")
    if not response.ok:
        if name == "chatgpt" and response.status_code in (400,404,422):
            raise RuntimeError("This ChatGPT model cannot hear audio. Choose an audio-capable model or use Google Gemini, OpenAI API, DeepSeek, or OpenRouter for voice input.")
        if name == "custom" and response.status_code in (404,405,422):
            try:
                return transcribe_local(audio,stop)
            except (RuntimeError,ValueError):
                raise RuntimeError("This server has no speech-to-text endpoint and Windows dictation is unavailable. Choose a supported AI speech provider or install a Windows speech language.") from None
        label = {"openai":"OpenAI", "deepseek":"DeepSeek", "router":"OpenRouter",
                 "chatgpt":"ChatGPT", "custom":"Your server"}.get(name,"AI provider")
        raise RuntimeError(f"{label} speech recognition failed. Check the provider's audio access and try again.")
    try:
        payload = response.json()
        text = payload.get(field,"")
        if name == "chatgpt" and not text:
            text = "".join(part.get("text","") for item in payload.get("output",[])
                           for part in item.get("content",[]) if part.get("type")=="output_text")
    except (ValueError,AttributeError,TypeError):
        raise RuntimeError("The speech model returned an unreadable transcript. Please try again.") from None
    text = str(text).strip()
    if not text:
        raise ValueError("No speech was recognized. Speak clearly, then pause and try again.")
    return text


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
        raise ValueError("Windows speech recognition couldn't transcribe that. Add the matching Windows speech language, or choose Gemini, OpenAI API, DeepSeek or OpenRouter for model-based voice input.")
    return result.stdout.decode("utf-8-sig").strip()

