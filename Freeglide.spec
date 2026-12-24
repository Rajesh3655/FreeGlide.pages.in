# Build on each host with python -m PyInstaller --noconfirm Freeglide.spec
import sys
from PyInstaller.utils.hooks import collect_submodules, copy_metadata

platform = {"win32":"win32", "darwin":"darwin"}.get(sys.platform, "xorg")
backend = {"win32":"Windows", "darwin":"macOS"}.get(sys.platform,"SecretService")
hidden = ["pynput.keyboard._"+platform, "pynput.mouse._"+platform,
          "keyring.backends."+backend, "google.genai.live", "google.genai.types"]
if sys.platform=="win32":
    hidden += ["pythoncom","pywintypes","win32com.client"]
datas = [("glide/assets","glide/assets")] + copy_metadata("google-genai") + copy_metadata("keyring")
a = Analysis(["freeglide.py"], pathex=[], binaries=[], datas=datas,
             hiddenimports=hidden, hookspath=[], runtime_hooks=[],
             excludes=["tkinter","PySide6.QtWebEngineCore","PySide6.QtQml","PySide6.QtQuick","numpy","pytest"],
             noarchive=False)
pyz = PYZ(a.pure)
icon = "glide/assets/Freeglide.ico" if sys.platform=="win32" else "glide/assets/Freeglide.icns"
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Freeglide",
          debug=False, strip=False, upx=False, console=False, icon=icon)
coll = COLLECT(exe,a.binaries,a.datas,strip=False,upx=False,name="Freeglide")
if sys.platform=="darwin":
    app = BUNDLE(coll, name="Freeglide.app", icon=icon, bundle_identifier="app.freeglide.desktop",
                 info_plist={"NSMicrophoneUsageDescription":"Use your microphone for voice requests while listening.",
                             "NSHighResolutionCapable":True})
