import threading
import unittest
from unittest.mock import patch, Mock

from glide.safety import needs_ok, validate
from glide.control.desktop import parse_keys, K
from glide.control.screen import Monitor


class Core(unittest.TestCase):
    def test_safety(self):
        for action in [dict(action="click", target="Send"), dict(action="key", keys="win+r"),
                       dict(action="type", target="PowerShell"), dict(action="open_app", app="cmd"),
                       dict(action="click", target="Account settings"), dict(action="key", keys="shift+del")]:
            self.assertTrue(needs_ok(dict(**action, risk="none")))
        self.assertFalse(needs_ok(dict(action="click", target="New tab", risk="none")))
        self.assertTrue(needs_ok(dict(action="click", target="New tab", risk="pay")))

    def test_secrets(self):
        for target, text in [("OTP", "abc"), ("Field", "123456"), ("Card number", "abc"),
                             ("Text", "4242 4242 4242 4242"), ("Password", "secret")]:
            with self.assertRaises(ValueError):
                validate(dict(action="type", text=text, target=target))

    def test_keys(self):
        self.assertEqual(parse_keys("Control + shift + A"), [K.ctrl, K.shift, "a"])
        self.assertEqual(parse_keys("win+F4"), [K.cmd, K.f4])
        for s in ("", "ctrl+unknown"):
            with self.assertRaises(ValueError):
                parse_keys(s)

    def test_coordinates(self):
        a, b = Monitor(0, 0, 1920, 1080), Monitor(-2560, -200, 2560, 1440)
        self.assertEqual(a.xy(1000, 1000), (1919, 1079))
        self.assertEqual(b.xy(0, 0), (-2560, -200))
        self.assertEqual(b.xy(1000, 1000), (-1, 1239))
        self.assertEqual(b.xy(-10, 1005), (-2560, 1239))

    def test_key_migration(self):
        import tempfile
        from pathlib import Path
        from glide.settings import load_key
        with tempfile.TemporaryDirectory() as folder, patch("keyring.set_password"), patch("keyring.get_password") as get:
            path = Path(folder)/"test"
            path.write_text("dummy")
            with patch("glide.settings.KEY_FILE", path):
                get.return_value = "other"
                with self.assertRaises(RuntimeError):
                    load_key()
                self.assertTrue(path.exists())
                get.return_value = "dummy"
                self.assertEqual(load_key(),"dummy")
                self.assertFalse(path.exists())


    def test_takeover_and_stop(self):
        from glide.control.guard import Guard, TakenOver, Stopped
        now = [1]
        g = Guard(threading.Event(), lambda:now[0])
        g.fresh()
        g.takeover()
        with self.assertRaises(TakenOver):
            g.check()
        now[0] = 4
        with self.assertRaises(TakenOver):
            g.check()
        g.fresh()
        g.check()
        self.assertFalse(g.escape())
        now[0] += 1.1
        self.assertFalse(g.escape())
        now[0] += .95
        self.assertTrue(g.escape())
        with self.assertRaises(Stopped):
            g.fresh()

