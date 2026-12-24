"""Physical-input arbitration. Discard old decisions after a takeover."""
import threading
import time

from pynput import keyboard, mouse


class Stopped(Exception):
    pass


class TakenOver(Exception):
    pass


class Guard:
    def __init__(self, stop, clock=time.monotonic):
        self.stop = stop
        self.clock = clock
        self.generation = self.snapshot = 0
        self.until = 0
        self.expected = None
        self.last_escape = None

    def escape(self):
        now = self.clock()
        if self.last_escape is not None and now - self.last_escape <= 1:
            self.stop.set()
            return True
        self.last_escape = now
        return False

    def takeover(self, delay=1.25):
        self.generation += 1
        self.until = self.clock() + delay

    def fresh(self):
        while self.clock() < self.until:
            if self.stop.wait(.04):
                raise Stopped
        self.snapshot = self.generation
        self.check()

    def check(self):
        if self.stop.is_set():
            raise Stopped
        if self.snapshot != self.generation or self.clock() < self.until:
            raise TakenOver


class Watcher:
    def __init__(self, ui):
        self.ui = ui
        self.pressed = set()
        spec = ui.cfg.shortcut.lower().replace(" ", "").replace("win", "cmd")
        self.hot = keyboard.HotKey(keyboard.HotKey.parse("+".join(
            f"<{p}>" if len(p)>1 else p for p in spec.split("+"))), self.toggle)
        self.k = keyboard.Listener(on_press=self.key, on_release=self.release)
        self.m = mouse.Listener(on_move=self.move, on_click=self.click, on_scroll=self.scroll)
        self.k.start()
        self.m.start()

    def close(self):
        self.k.stop()
        self.m.stop()

    def toggle(self):
        if self.ui.task:
            self.ui.task.stop.set()
        self.ui.post(self.ui.toggle)

    def pause(self, force=False):
        task = self.ui.task
        if task and (force or not self.ui.pending) and not task.stop.is_set():
            task.guard.takeover()
            if self.ui.pending:
                self.ui.post(lambda: self.ui.answer(False) if self.ui.task is task else None)
            self.ui.post(lambda: self.ui.status("Paused", "You took over · waiting for idle")
                         if self.ui.task is task and not self.ui.choice else None)

    def key(self, key, injected=False):
        if injected:
            return
        fresh = key not in self.pressed
        self.pressed.add(key)
        if key is not None and fresh:
            self.hot.press(self.k.canonical(key))
        task = self.ui.task
        if key == keyboard.Key.f8:
            if fresh and self.ui.pending and time.monotonic() >= self.ui.allow_at:
                pending = self.ui.pending
                self.ui.post(lambda: self.ui.answer(True) if self.ui.pending is pending else None)
        elif key == keyboard.Key.esc and task:
            if fresh and task.guard.escape():
                self.ui.post(self.ui.halt)
        elif task and not self.ui.editing:
            self.pause(True)

    def release(self, key, injected=False):
        if not injected and key is not None:
            self.pressed.discard(key)
            self.hot.release(self.k.canonical(key))

    def move(self, x, y, injected=False):
        task = self.ui.task
        if injected or not task:
            return
        if task.guard.expected == (x, y):
            task.guard.expected = None
            return
        if not self.ui.inside(x,y):
            self.pause()

    def click(self,x,y,button,pressed,injected=False):
        if pressed and not injected and not self.ui.inside(x,y):
            self.pause(True)

    def scroll(self,x,y,dx,dy,injected=False):
        if not injected and not self.ui.inside(x,y):
            self.pause(True)
