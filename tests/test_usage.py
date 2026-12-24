import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from glide.settings import Settings
from glide.usage import Budget
from glide.control.screen import capture
from glide.control.guard import Watcher, Guard
import threading


class UsageTests(unittest.TestCase):
    def test_thresholds_and_restart(self):
        cfg = Settings(requests=100)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"usage.json"
            b = Budget(path)
            events=[]
            for i in range(100):
                if i==51:
                    b = Budget(path)
                v = b.count(cfg, calls=1)
                if v:
                    events.append(v)
            self.assertEqual(events, list(range(10,101,10)))
            b.day = "2000-01-01"
            self.assertEqual(b.percent(cfg),0)

    def test_time(self):
        b = Budget()
        cfg = Settings(minutes=1)
        self.assertEqual(b.count(cfg,seconds=30),50)
        self.assertIsNone(b.count(cfg,seconds=1))
        self.assertEqual(b.count(cfg,seconds=29),100)

    def test_private(self):
        ui = Mock(cfg=Settings(private="example.exe"))
        with patch("glide.control.windows.windows",return_value=[("Inbox","Example.exe",0,0,1)]), \
             patch("glide.control.screen.mss.mss") as grab:
            with self.assertRaises(ValueError):
                capture(ui)
            grab.assert_not_called()

    def test_input(self):
        guard = Guard(threading.Event())
        w = Watcher.__new__(Watcher)
        w.ui = Mock(task=Mock(guard=guard,stop=guard.stop), pending=None)
        w.ui.inside.return_value = False
        w.move(32,10,True)
        self.assertEqual(guard.generation,0)
        w.move(32,10,False)
        self.assertEqual(guard.generation,1)
