import os
import platform
from pathlib import Path

OS = platform.system()
ASSETS = Path(__file__).parent / "assets"
MODEL = os.getenv("FREEGLIDE_MODEL", "gemini-3.5-flash-lite")
LOUDNESS = int(os.getenv("FREEGLIDE_LOUDNESS", "500"))
MAX_STEPS = 20
KEY_FILE = Path.home() / ".freeglide_key"


def save_key(value, name='Gemini'):
    import keyring
    keyring.set_password("Freeglide", name, value)
    if keyring.get_password("Freeglide", name) != value:
        raise RuntimeError("Couldn't verify the secure key store.")


def load_key(name='Gemini'):
    import keyring
    if name=='Gemini' and KEY_FILE.is_file():
        value = KEY_FILE.read_text(encoding="utf-8").strip()
        if value:
            save_key(value)
            KEY_FILE.unlink()
    return keyring.get_password("Freeglide", name) or ""

import json
from dataclasses import asdict, dataclass, field

HOME = Path.home() / ".freeglide"
DEFAULT_SHORTCUT = "Ctrl+Space" if OS == "Darwin" else "Ctrl+Shift+Space"


@dataclass
class Settings:
    provider: str = "gemini"
    endpoint: str = "http://127.0.0.1:11434/v1"
    models: dict = field(default_factory=dict)
    catalogs: dict = field(default_factory=dict)
    no_key: bool = False
    understood: bool = False
    setup: bool = False
    screen: bool = False
    control: bool = False
    microphone: bool = False
    shortcut: str = DEFAULT_SHORTCUT
    instructions: str = ""
    speed: str = "Balanced"
    thinking: str = "Fastest"
    focus: str = "Automatic"
    voice: str = "Kore"
    voice_engine: str = "Automatic"
    local_voice: str = "System default"
    voice_rate: int = 2
    device: int | None = None
    headphones: bool = False
    dark: bool = False
    reduced: bool = False
    ink: str = "#14213D"
    paper: str = "#FFF1B8"
    minutes: int = 60
    requests: int = 100
    memories: list = field(default_factory=list)
    private: str = ""

    @classmethod
    def read(cls):
        try:
            data = json.loads((HOME / "settings.json").read_text(encoding="utf8"))
            return cls(**{k:v for k,v in data.items() if k in cls.__annotations__})
        except (OSError, ValueError, TypeError, AttributeError):
            return cls()

    def save(self):
        HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
        tmp = HOME / "settings.tmp"
        tmp.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf8")
        tmp.replace(HOME / "settings.json")


def forget_key(name='Gemini'):
    import keyring
    if keyring.get_password("Freeglide", name):
        keyring.delete_password("Freeglide", name)
    if name=='Gemini':
        KEY_FILE.unlink(missing_ok=True)


def test_key(value):
    import requests
    if not value:
        return "Enter your Gemini key first."
    try:
        resp = requests.get("https://generativelanguage.googleapis.com/v1beta/models/"+MODEL,
                            headers={"x-goog-api-key":value}, timeout=12)
        if resp.ok and resp.json().get("name"):
            return ""
        if resp.status_code in (400, 401, 403):
            return "Google did not accept this key."
        return f"Google returned {resp.status_code}. Check model access or retry."
    except (requests.RequestException, ValueError):
        return "I'm offline. Check the connection and retry."

