import ctypes
import re
from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from ..settings import OS


def privacy(kind):
    if OS == "Darwin":
        pane = dict(screen="ScreenCapture", control="Accessibility", microphone="Microphone", input="ListenEvent")[kind]
        url = "x-apple.systempreferences:com.apple.preference.security?Privacy_" + pane
    elif OS == "Windows":
        url = "ms-settings:privacy-" + ("microphone" if kind == "microphone" else "graphicsCaptureProgrammatic")
    else:
        return False
    return QDesktopServices.openUrl(QUrl(url))


def probe(kind, device=None):
    if kind == "microphone":
        from ..engine.audio import sd
        try:
            with sd.RawInputStream(device=device, samplerate=16000, channels=1, dtype="int16"):
                return True
        except Exception:
            return False
    if OS == "Darwin":
        import Quartz as q
        if kind == "control":
            return q.AXIsProcessTrusted() and q.CGPreflightListenEventAccess()
        return q.CGPreflightScreenCaptureAccess()
    if kind == "screen":
        try:
            import mss
            with mss.mss() as cap:
                m = cap.monitors[1]
                cap.grab((m["left"], m["top"], m["left"]+1, m["top"]+1))
        except Exception:
            return False
    return True


def shortcut_error(value):
    parts = value.lower().replace(" ", "").split("+")
    mods = {"alt":1, "ctrl":2, "shift":4, "win":8, "cmd":8}
    if (len(parts) < 2 or len(set(parts)) != len(parts) or
            any(k not in mods for k in parts[:-1]) or not re.fullmatch(r"[a-z0-9]|space", parts[-1])):
        return "Use Ctrl, Shift, Alt or Cmd with a letter, digit or Space."
    if value.lower().replace(" ", "") in ("ctrl+d", "cmd+d"):
        return "This shortcut switches voice and typing."
    if OS == "Windows":
        u = ctypes.windll.user32
        key = 32 if parts[-1] == "space" else ord(parts[-1].upper())
        if not u.RegisterHotKey(None, 0x5511, sum(mods[k] for k in parts[:-1]), key):
            return "This shortcut is taken. Try a different one."
        u.UnregisterHotKey(None, 0x5511)
    return ""
