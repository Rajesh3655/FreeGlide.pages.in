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


class Stopped(Exception):
    pass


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
    def __init__(self, ui, stop):
        self.ui, self.stop = ui, stop
        self.mouse, self.kb = mouse.Controller(), keyboard.Controller()
        self.expected = None

    def xy(self, a):
        return self.monitor.xy(a["x"], a["y"])

    def pause(self, stop, seconds):
        if stop.wait(seconds):
            raise Stopped

    def check_takeover(self):
        if self.expected and math.dist(self.mouse.position, self.expected) > 40:
            raise Stopped("You moved the mouse, so I stopped.")

    def click(self, a, stop, button=mouse.Button.left, count=1):
        x, y = self.xy(a)
        self.ui.call(lambda: self.ui.away(x, y))
        self.ui.call(lambda: self.ui.point(x, y, 400))  # show where, then click
        self.pause(stop, 0.6)
        self.check_takeover()
        self.ui.call(self.ui.clear)  # a leftover ring must not swallow the click
        self.mouse.position = (x, y)
        time.sleep(0.1)
        self.expected = self.mouse.position
        self.mouse.click(button, count)

    def press(self, keys):
        if K.esc in keys:
            self.ignore_esc_until = time.time() + 0.5
        down = []
        try:
            for key in keys:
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
        if kind == "click":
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
            if self.ui.call(self.ui.isActiveWindow):  # otherwise the key would land on our own window
                if not has_spot:
                    raise ValueError("give x,y inside the window that should get the key")
                self.click(a, stop)
            self.press(keys)
        elif kind == "scroll":
            self.mouse.position = self.xy(a)
            self.expected = self.mouse.position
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
