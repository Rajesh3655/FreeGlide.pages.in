import ctypes
import io
from dataclasses import dataclass

import mss
from PIL import Image
from ..settings import OS


@dataclass(frozen=True)
class Monitor:
    left: int
    top: int
    width: int
    height: int

    def xy(self, x, y):
        fx, fy = (min(max(float(k), 0), 1000) / 1000 for k in (x, y))
        return round(self.left + fx * (self.width - 1)), round(self.top + fy * (self.height - 1))

    def contains(self, x, y):
        return self.left <= x < self.left+self.width and self.top <= y < self.top+self.height


def protect(widget):
    if OS == "Windows":
        return bool(ctypes.windll.user32.SetWindowDisplayAffinity(ctypes.c_void_p(int(widget.winId())), 0x11))
    return False


def capture(ui, number=None):
    from .windows import windows
    items = windows()
    ui.target_window = items[0][4] if items else None
    ui.target_name = " ".join(items[0][:2]) if items else ""

    masks = ui.call(ui.masks)
    with mss.mss() as grabber:
        areas = grabber.monitors[1:]
        monitors = [Monitor(*(area[k] for k in ("left", "top", "width", "height"))) for area in areas]
        if not number:
            number = next((i+1 for i,m in enumerate(monitors) if items and m.contains(*items[0][2:4])),1)
        if not 1 <= number <= len(areas):
            raise ValueError("That monitor isn't connected.")
        ui.display = (number, len(areas))
        area, monitor = areas[number-1], monitors[number-1]
        raw = grabber.grab(area)
    image = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
    for x, y, w, h in masks:
        x -= monitor.left
        y -= monitor.top
        image.paste("black", (x, y, x+w, y+h))
    image.thumbnail((1600, 1600))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=70)
    return monitor, out.getvalue()
