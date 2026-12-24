import os
import platform
from pathlib import Path

OS = platform.system()
ASSETS = Path(__file__).parent / "assets"
MODEL = os.getenv("FREEGLIDE_MODEL", "gemini-3.5-flash-lite")
LOUDNESS = int(os.getenv("FREEGLIDE_LOUDNESS", "500"))
MAX_STEPS = 20
KEY_FILE = Path.home() / ".freeglide_key"


def save_key(value):
    import keyring
    keyring.set_password("Freeglide", "Gemini", value)
    if keyring.get_password("Freeglide", "Gemini") != value:
        raise RuntimeError("Couldn't verify the secure key store.")


def load_key():
    import keyring
    if KEY_FILE.is_file():
        value = KEY_FILE.read_text(encoding="utf-8").strip()
        if value:
            save_key(value)
            KEY_FILE.unlink()
    return keyring.get_password("Freeglide", "Gemini") or ""
