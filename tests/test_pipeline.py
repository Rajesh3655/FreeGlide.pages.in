"""Run the real SDK serializer and response parser with a fake socket and in-memory display."""
import asyncio
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch, Mock

from glide.control.screen import capture, different
from glide.engine.task import Task
from glide.engine.live import Live
from glide.settings import Settings


class Pipeline(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.bar = Mock(cfg=Settings(screen=True,control=True),pending=None,choice=None,context="",key="test-only",
                        target_name="", editing=False)
        self.bar.practice.isChecked.return_value = False
        self.bar.lite.isChecked.return_value = False
        self.bar.call.side_effect = lambda fn: fn()
        self.bar.masks.return_value = []
        self.bar.count.return_value = None
        self.t = self.bar.task = Task(self.bar,"open Notes",False)
        self.ui_windows = [("Example","Notes",20,20,1)]
        self.displays = [None,dict(left=0,top=0,width=160,height=90),dict(left=-200,top=0,width=200,height=150)]

    def raw(self,grey):
        return SimpleNamespace(size=(160,90), bgra=bytes([grey,grey,grey,255])*(160*90))

    def test_different(self):
        with patch("glide.control.windows.windows",return_value=self.ui_windows), patch("mss.mss") as mock:
            cap = mock.return_value.__enter__.return_value
            cap.monitors = self.displays
            cap.grab.side_effect = [self.raw(0), self.raw(252)]
            m, first = capture(self.bar)
            n, second = capture(self.bar,2)
            self.assertEqual(m.width,160)
            self.assertEqual(n.left,-200)
            self.assertFalse(different(first, first))
            self.assertTrue(different(first, second))

    async def test_sdk_round_trip(self):
        sent = []
        replies = asyncio.Queue()

        async def send(data):
            msg = json.loads(data)
            sent.append(msg)
            if "setup" in msg:
                await replies.put({"setupComplete":{}})
            elif "text" in msg.get("realtime_input",{}):
                await replies.put({"toolCall":{"functionCalls":[{
                    "id":"t1","name":"open_app","args":{"app":"Notes","risk":"none","target":"Notes"}}]}})
            elif "tool_response" in msg:
                await replies.put({"serverContent":{"outputTranscription":{"text":"Notes is open."},"turnComplete":True}})

        async def recv(**kwargs):
            return json.dumps(await replies.get()).encode()

        with patch("glide.control.windows.windows",return_value=self.ui_windows), patch("mss.mss") as grab, \
             patch("google.genai.live.ws_connect") as connect, patch("glide.engine.live.Desktop") as desktop:
            cap = grab.return_value.__enter__.return_value
            cap.monitors = self.displays
            cap.grab.side_effect = lambda area:self.raw(245 if desktop.return_value.execute.called else 0)
            ws = connect.return_value.__aenter__.return_value
            ws.recv.side_effect = recv
            ws.send.side_effect = send
            live = Live(self.t)
            await asyncio.wait_for(live.run(),timeout=30)
            self.assertEqual(live.reply,"Notes is open.")
            self.assertEqual(desktop.return_value.execute.call_count,1)
            self.assertEqual(self.t.history,["open app Notes"])
            self.assertEqual(sent[0]["setup"]["model"],"models/gemini-live-1")
            self.assertGreaterEqual(sum("video" in s.get("realtime_input",{}) for s in sent),2)
            self.assertEqual(sum("tool_response" in s for s in sent),1)
