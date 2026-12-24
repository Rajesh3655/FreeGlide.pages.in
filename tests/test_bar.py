import unittest
import threading
from unittest.mock import patch
from PySide6.QtTest import QTest
from glide.ui.app import Bar, application, Task


class BarTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = application()

    def setUp(self):
        self.bar = Bar()
        self.bar.key = "test-only"
        self.bar.reveal()
        self.app.processEvents()

    def tearDown(self):
        self.bar.halt()
        self.bar.hide()
        self.bar.deleteLater()
        self.app.processEvents()

    def test_approval(self):
        w = self.bar
        task = w.task = Task(w, "test", False)
        event = threading.Event()
        w.confirm(task, {"action":"click", "target":"Send"}, event)
        w.answer(True)
        self.assertFalse(event.is_set())
        w.no.click()
        self.assertTrue(event.is_set())
        self.assertFalse(task.approved)

    def test_requests(self):
        w = self.bar
        with patch("glide.engine.task.capture", return_value=(None, b"dummy")), \
             patch("glide.engine.task.Desktop") as desktop, patch("glide.engine.task.record", return_value=b"test"), \
             patch("glide.engine.task.speak") as speak, patch("glide.engine.task.ask_model") as model:
            for voice in (False, True):
                model.return_value = {"action":"done", "say":"Finished", "heard":"hello"}
                w.start("hello", voice)
                for _ in range(100):
                    QTest.qWait(10)
                    if not w.task:
                        break
                self.assertEqual(w.detail.text(), "Finished")
            speak.assert_called_once_with("Finished")
            w.practice.setChecked(True)
            model.return_value = {"action":"open_app", "app":"Notepad"}
            w.start("open notepad", False)
            for _ in range(100):
                QTest.qWait(10)
                if not w.task:
                    break
            self.assertIn("Practice", w.detail.text())
            desktop.return_value.execute.assert_not_called()
