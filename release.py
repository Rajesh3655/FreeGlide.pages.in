"""Developer release helper. Run after building Freeglide.spec in a dedicated venv."""
import importlib.metadata
from pathlib import Path
import re
import shutil
import sys
from PyInstaller.loader.pyimod01_archive import ZlibArchiveReader

ROOT = Path(__file__).resolve().parent


def verify():
    build = "build/latest/Freeglide/PYZ-00.pyz" if sys.platform=="win32" else "build/Freeglide/PYZ-00.pyz"
    archive = ZlibArchiveReader(str(ROOT / build))
    count = 0
    for path in sorted((ROOT / "glide").rglob("*.py")):
        module = ".".join(path.relative_to(ROOT).with_suffix("").parts).removesuffix(".__init__")
        code = archive.extract(module)
        if not code or code != compile(path.read_bytes(),code.co_filename,"exec",dont_inherit=True):
            raise RuntimeError("Rebuild required for " + module)
        count += 1
    print(f"Verified {count} packaged Python modules.")


def notices():
    folder = ROOT / 'dist/latest/Freeglide' if sys.platform=='win32' else ROOT / 'dist/Freeglide'
    if sys.platform=="darwin":
        folder = ROOT / "dist/Freeglide.app/Contents/Resources"
    sections = ["Freeglide third-party components and development environment",
                "Font license: glide/assets/OFL.txt",
                "Qt for Python source: https://code.qt.io/cgit/pyside/pyside-setup.git/",
                "Qt library source: https://code.qt.io/cgit/qt/"]
    for d in sorted(importlib.metadata.distributions(),key=lambda d:d.name.lower()):
        if d.name.lower()=="pip":
            continue
        sections.append("\n--- "+d.name+" "+d.version+" ---")
        sections.append(d.metadata.get("License-Expression") or d.metadata.get("License") or "")
        for item in d.files or []:
            if ".dist-info/" not in str(item):
                continue
            if item.name.upper().startswith(("LICENSE","COPYING","NOTICE","LGPL","GPL")):
                sections.append(item.locate().read_text(encoding="utf8",errors="replace"))
    (folder / "Third-party notices.txt").write_text("\n".join(sections),encoding="utf8")


def website_installer():
    if sys.platform != "win32":
        return
    script = (ROOT / "installer.iss").read_text(encoding="utf8")
    match = re.search(r"^OutputBaseFilename=(.+)$", script, re.MULTILINE)
    if not match:
        raise RuntimeError("The Windows installer output name is missing.")
    source = ROOT / "dist" / (match.group(1).strip() + ".exe")
    if not source.is_file():
        raise RuntimeError("Compile installer.iss before copying the Windows website download.")
    folder = ROOT / "docs/downloads"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "Freeglide-Setup.exe"
    shutil.copy2(source, target)
    print(f"Published current Windows installer to {target.relative_to(ROOT)} ({target.stat().st_size / 1_000_000:.1f} MB).")


if __name__=="__main__":
    verify()
    notices()
    website_installer()
