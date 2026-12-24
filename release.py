"""Developer release helper. Run after building Freeglide.spec in a dedicated venv."""
import importlib.metadata
from pathlib import Path
import sys
from PyInstaller.loader.pyimod01_archive import ZlibArchiveReader

ROOT = Path(__file__).resolve().parent


def verify():
    archive = ZlibArchiveReader(str(ROOT / "build/Freeglide/PYZ-00.pyz"))
    count = 0
    for path in sorted((ROOT / "glide").rglob("*.py")):
        module = ".".join(path.relative_to(ROOT).with_suffix("").parts).removesuffix(".__init__")
        code = archive.extract(module)
        if not code or code != compile(path.read_bytes(),code.co_filename,"exec",dont_inherit=True):
            raise RuntimeError("Rebuild required for " + module)
        count += 1
    print(f"Verified {count} packaged Python modules.")


def notices():
    folder = ROOT / "dist/Freeglide"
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


if __name__=="__main__":
    verify()
    notices()
