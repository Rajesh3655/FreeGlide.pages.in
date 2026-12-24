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
        self.bar.lite.setChecked(True)
        self.bar.cfg.screen = self.bar.cfg.control = self.bar.cfg.microphone = True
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
            speak.assert_called_once()
            self.assertEqual(speak.call_args.args[0],"Finished")
            w.practice.setChecked(True)
            model.return_value = {"action":"open_app", "app":"Notepad"}
            w.start("open notepad", False)
            for _ in range(100):
                QTest.qWait(10)
                if not w.task:
                    break
            self.assertIn("Practice", w.detail.text())
            desktop.return_value.execute.assert_not_called()

    def test_permissions(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from glide.settings import Settings
        from glide.ui.setup import Setup, Preferences
        w = self.bar
        w.cfg = Settings()
        with TemporaryDirectory() as tmp, patch("glide.settings.HOME", Path(tmp)), patch("glide.ui.setup.probe") as probe:
            wiz = Setup(w)
            wiz.show()
            self.app.processEvents()
            wiz.grant()
            self.assertEqual(wiz.kind, "key")
            self.assertTrue(wiz.connections.isVisible())
            self.assertEqual(wiz.connections.provider.currentData(), "gemini")
            self.assertTrue(wiz.connections.key.isVisible())
            wiz.next()
            self.assertEqual(wiz.kind, "screen")
            wiz.next()
            wiz.next()
            wiz.next()
            probe.assert_not_called()
            wiz.next()
            self.assertTrue(Settings.read().setup)
            self.assertFalse(Settings.read().control)
            prefs = Preferences(w)
            prefs.show()
            self.app.processEvents()
            prefs.reject()

    def test_ai_model_and_voice_settings(self):
        from glide.settings import Settings
        from glide.ui.setup import Preferences
        w = self.bar
        w.cfg = Settings()
        prefs = Preferences(w)
        self.assertEqual(prefs.tabs.tabText(0).replace("&&", "&"), "AI & Models")
        self.assertEqual(prefs.provider.currentData(), "gemini")
        self.assertGreaterEqual(prefs.model.count(), 2)
        self.assertTrue(prefs.model.isEnabled())
        self.assertEqual(prefs.tabs.tabText(3), "Voice")
        prefs.provider.setCurrentIndex(prefs.provider.findData("chatgpt"))
        self.assertFalse(prefs.model.isEnabled())
        prefs.reject()

    def test_voice_waveform_receives_live_levels(self):
        self.bar.draft.amplitude(64)
        self.assertEqual(self.bar.draft.levels[-1], 64)
        self.bar.draft.amplitude(18)
        self.assertEqual(list(self.bar.draft.levels)[-2:], [64, 18])
        self.bar.draft.amplitude(None)
        self.assertFalse(self.bar.draft.levels)


    def test_teach(self):
        from unittest.mock import Mock
        from glide.control.screen import Monitor
        w = self.bar
        t = w.task = Task(w, "Show me where the download button is", False)
        t.desktop = Mock()
        t.desktop.xy.return_value = (200,300)
        self.assertFalse(t.action(dict(action="click", target="Download",x=100,y=100,risk="none")))
        t.desktop.execute.assert_not_called()
        for k in ("note","freehand","arrow","highlight","circle","caption","pointer"):
            w.overlay.draw(200,300,dict(kind=k, text="Here",x2=500,y2=500),Monitor(0,0,600,800))
        w.overlay.cursor(100,100)
        QTest.qWait(100)
        w.clear()
        self.assertFalse(w.overlay.layers)


    def test_continue_keeps_draft(self):
        from PySide6.QtCore import Qt
        w = self.bar
        w.draft.setPlainText("do this later")
        w.notice(50, True)
        QTest.qWait(60)
        QTest.keyClick(w.positive, Qt.Key_Return)
        self.app.processEvents()
        self.assertFalse(w.prompt_row.isVisible())
        self.assertEqual(w.draft.toPlainText(),"do this later")

    def test_practice_without_permission(self):
        w = self.bar
        w.cfg.control = False
        t = w.task = Task(w,"open Notes",False)
        self.assertTrue(t.practice)
        self.assertFalse(t.action(dict(action="open_app",app="Notes",risk="none",target="Notes")))

    def test_approval_waits_for_physical_input(self):
        from glide.control.guard import Watcher
        from pynput.keyboard import Key
        from unittest.mock import Mock
        w = self.bar
        t = w.task = Task(w,"send",False)
        event = threading.Event()
        w.confirm(t,dict(action="click",target="Send"),event)
        watcher = Watcher.__new__(Watcher)
        watcher.ui, watcher.pressed, watcher.k, watcher.hot = w, set(), Mock(), Mock()
        self.assertFalse(w.yes.isEnabled())
        QTest.qWait(3450)
        self.assertTrue(w.yes.isEnabled())
        watcher.key(Key.f8,True)
        self.app.processEvents()
        self.assertFalse(event.is_set())
        watcher.key(Key.f8,False)
        self.app.processEvents()
        self.assertTrue(event.is_set())
        self.assertTrue(t.approved)

