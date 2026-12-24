import asyncio
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, AsyncMock, patch
import threading

from google.genai import types
from glide.engine.live import Live, Reconnect
from glide.engine.tools import config, action
from glide.engine.task import Task
from glide.control.guard import Stopped
from glide.settings import Settings


class Session:
    def __init__(self, events):
        self.events = events
        self.send_realtime_input = AsyncMock()
        self.send_tool_response = AsyncMock()
        self.send_client_content = AsyncMock()

    async def receive(self):
        for msg in self.events:
            yield msg
        await asyncio.sleep(10)


class LiveTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.bar = Mock(cfg=Settings(screen=True,control=True), pending=None, display=(1,2),
                        target_name="",context="",key="fake")
        self.bar.lite.isChecked.return_value = False
        self.bar.practice.isChecked.return_value = False
        self.t = self.bar.task = Task(self.bar,"open notes",False)
        self.live = Live(self.t)
        self.call = types.FunctionCall(name="open_app",id="a",args=dict(target="Notes",risk="none",app="Notes"))

    def test_config(self):
        cfg = config(self.bar.cfg)
        self.assertEqual(cfg.thinking_config.thinking_level.value,"MINIMAL")
        self.assertEqual(len(cfg.tools[0].function_declarations),13)
        self.assertEqual(action(self.call)["action"],"open_app")
        with self.assertRaises(ValueError):
            action(types.FunctionCall(name="click",args={"x":1,"y":2}))

    async def test_text_turn(self):
        session = Session([types.LiveServerMessage(server_content={"output_transcription":{"text":"Hello"},
                            "turn_complete":True,"model_turn":{"parts":[{"inline_data":{"mime_type":"audio/pcm","data":b"test"}}]}})])
        with patch("glide.engine.live.capture",return_value=(Mock(),b"test")),patch.object(self.live.media,"play") as play:
            await asyncio.wait_for(self.live.connected(session,False),2)
            play.assert_not_called()
            self.assertEqual(self.live.reply,"Hello")
            self.assertEqual(session.send_realtime_input.await_count,2)

    async def test_goaway(self):
        with patch("glide.engine.live.capture",return_value=(Mock(),b"test")):
            with self.assertRaises(Reconnect):
                await self.live.connected(Session([types.LiveServerMessage(go_away={})]),False)

    async def test_resume_no(self):
        s = Session([])
        with patch.object(self.t,"prompt",return_value=False):
            await self.live.connected(s,True)
        self.assertFalse(s.send_client_content.call_args.kwargs["turn_complete"])
        s.send_realtime_input.assert_not_called()

    async def test_cancellation(self):
        self.live.jobs = asyncio.Queue()
        self.live.busy = False
        self.live.session = Session([])
        self.live.last_frame = (Mock(),b"before",0)
        self.live.jobs.put_nowait((self.call,0,0,self.live.last_frame))
        self.live.cancel()
        worker = asyncio.create_task(self.live.act())
        await asyncio.sleep(.04)
        worker.cancel()
        await asyncio.gather(worker,return_exceptions=True)
        self.live.session.send_tool_response.assert_not_called()

    def test_voice_stop(self):
        with self.assertRaises(Stopped):
            self.live.transcript("Stop!")
        self.assertTrue(self.t.stop.is_set())
