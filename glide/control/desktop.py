import time
import math
import re
import subprocess
import webbrowser
from pynput import keyboard, mouse
from ..settings import OS
K = keyboard.Key
KEYS = {"ctrl": K.ctrl, "control": K.ctrl, "alt": K.alt, "option": K.alt, "shift": K.shift,
        "cmd": K.cmd, "command": K.cmd, "win": K.cmd, "super": K.cmd, "meta": K.cmd,
        "enter": K.enter, "return": K.enter, "tab": K.tab, "esc": K.esc, "escape": K.esc,
        "space": K.space, "backspace": K.backspace, "delete": K.delete, "del": K.delete,
        "up": K.up, "down": K.down, "left": K.left, "right": K.right, "home": K.home, "end": K.end,
        "pageup": K.page_up, "pagedown": K.page_down, **{f"f{i}": getattr(K, f"f{i}") for i in range(1, 13)}}


from .guard import Stopped, TakenOver
from .windows import restore
from .screen import capture


def parse_keys(text):
    keys = []
    for part in [p.strip().lower() for p in text.split("+") if p.strip()]:
        if part not in KEYS and len(part) != 1:
            raise ValueError(f"unknown key {part}")
        keys.append(KEYS.get(part, part))
    if not keys:
        raise ValueError("no key given")
    return keys



class Desktop:
    def __init__(self, ui, stop, guard):
        self.guard = guard
        self.ui, self.stop = ui, stop
        self.mouse, self.kb = mouse.Controller(), keyboard.Controller()
        self.expected = None

    def xy(self, a):
        return self.monitor.xy(a["x"], a["y"])

    def check_takeover(self):
        self.guard.check()

    def pause(self, stop, seconds):
        self.guard.check()
        if stop.wait(seconds):
            raise Stopped
        self.guard.check()

    def glide(self, point):
        x, y = point
        self.ui.call(lambda: self.ui.away(x, y))
        px, py = self.mouse.position
        duration = {"Deliberate":.85, "Balanced":.44, "Fast":.18}[self.ui.cfg.speed]
        steps = 1 if self.ui.cfg.reduced else int(duration*50)
        for i in range(1, steps+1):
            t = (1-math.cos(math.pi*i/steps))/2
            dest = (round(px+(x-px)*t), round(py+(y-py)*t))
            self.guard.check()
            self.ui.call(lambda: self.ui.overlay.cursor(*dest))
            self.guard.check()
            self.guard.expected = dest
            self.mouse.position = dest
            self.pause(self.stop, duration/steps)
        if math.dist(self.mouse.position, point)>3:
            self.guard.takeover()
            raise TakenOver

    def click(self, a, stop, button=mouse.Button.left, count=1):
        self.glide(self.xy(a))
        self.guard.check()
        self.mouse.click(button, count)

    def press(self, keys):
        down = []
        try:
            for key in keys:
                self.guard.check()
                self.kb.press(key)
                down.append(key)
        finally:
            for key in reversed(down):
                self.kb.release(key)

    def paste(self, text, stop):
        from PySide6.QtWidgets import QApplication
        clipboard = QApplication.clipboard()
        old = self.ui.call(clipboard.text)
        self.ui.call(lambda: clipboard.setText(text))
        try:
            self.press([K.ctrl, "v"])
            self.pause(stop, 0.5)
        finally:
            self.ui.call(lambda: clipboard.setText(old))

    def type_text(self, text, stop):
        text = text.rstrip("\n")
        if OS == "Linux" and not text.isascii():  # typing other scripts key by key garbles them on Linux
            return self.paste(text, stop)
        for ch in text:
            if stop.is_set():
                raise Stopped
            self.check_takeover()
            if ch == "\n":
                self.press([K.shift, K.enter])  # a new line that does not send a chat message
            else:
                self.kb.type(ch)
            time.sleep(0.01)

    def execute(self, a, stop):
        kind, has_spot = a.get("action"), "x" in a and "y" in a
        self.guard.check()
        if kind == "draw":
            self.ui.call(lambda: self.ui.overlay.draw(*self.xy(a), a, self.monitor))
        elif kind == "clear_drawings":
            self.ui.call(self.ui.clear)
        elif kind == "drag":
            self.glide(self.xy(a))
            self.mouse.press(mouse.Button.left)
            try:
                self.glide(self.monitor.xy(a["x2"],a["y2"]))
            finally:
                self.mouse.release(mouse.Button.left)
        elif kind == "click":
            self.click(a, stop)
        elif kind == "double_click":
            self.click(a, stop, count=2)
        elif kind == "right_click":
            self.click(a, stop, button=mouse.Button.right)
        elif kind == "type":
            self.click(a, stop)
            self.pause(stop, 0.3)
            self.type_text(str(a.get("text", "")), stop)
        elif kind == "key":
            keys = parse_keys(str(a.get("keys", "")))
            if self.ui.call(self.ui.isActiveWindow) and not restore(self.ui.target_window):  # otherwise the key would land on our own window
                raise ValueError("Please focus the destination window and try again.")
            self.press(keys)
        elif kind == "scroll":
            self.glide(self.xy(a))
            self.mouse.scroll(0, max(-10, min(10, int(a.get("amount", -5)))))
        elif kind == "open_url":
            url = str(a.get("url", ""))
            if not re.match(r"https?://", url, re.I):
                raise ValueError("only web addresses can be opened")
            webbrowser.open(url)
            self.pause(stop, 2)
        elif kind == "open_app":
            self.open_app(str(a.get("app", "")).strip(), stop)
        elif kind == "wait":
            self.pause(stop, 2)
        elif kind == "point":
            x, y = self.xy(a)
            self.ui.call(lambda: self.ui.point(x, y, 5000))
        else:
            raise ValueError(f"unknown action {kind}")

    def open_app(self, name, stop):
        if not name:
            raise ValueError("no app name")
        if OS == "Darwin":
            if subprocess.run(["open", "-a", name]).returncode:
                raise ValueError(f"no app called {name}")
        else:  # open the Start menu, type the name, press Enter
            self.press([K.cmd])
            self.pause(stop, 0.8)
            self.type_text(name, stop)
            self.pause(stop, 1.0)
            self.press([K.enter])
        self.pause(stop, 2)
