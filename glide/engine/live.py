"""One Live session, with independent receive, media and serialized action loops."""
import asyncio
import queue
import re
import time
from google import genai
from google.genai import types

from .streams import Streams
from .speech import Narrator
from ..settings import OS
from .tools import LIVE_MODEL, config, action
from ..control.desktop import Desktop
from ..control.guard import TakenOver, Stopped
from ..control.screen import capture
from ..safety import SECRET
from ..settings import MAX_STEPS


class Reconnect(Exception):
    pass


class Live:
    def __init__(self, task):
        self.t = task
        self.ui = task.ui
        self.media = Streams(task)
        self.local = Narrator(task.cfg) if OS=="Windows" and task.cfg.voice_engine=="Windows local" else None
        self.epoch = 0
        self.last_frame = None
        self.reply = self.heard = ""
        self.inflight = None
        self.steps = 0
        self.permitted = bool(task.request)
        self.half = False
        self.since = 0
        self.busy = False
        self.last_completed = None

    def cancel(self):
        self.epoch += 1
        if self.busy or self.inflight:
            self.t.guard.takeover(0)
        self.media.flush()
        if self.local:
            self.local.clear()
        self.permitted = False
        if self.ui.pending:
            self.ui.post(lambda: self.ui.answer(False) if self.ui.task is self.t else None)

    def problem(self, name):
        self.ui.post(lambda: self.ui.problem(name, self.t) if self.ui.task is self.t else None)

    async def frame(self):
        t = self.t
        epoch = t.guard.generation
        monitor, data = await asyncio.to_thread(capture, self.ui, t.number)
        t.check()
        if epoch != t.guard.generation:
            return False
        self.last_frame = (monitor,data,epoch)
        await self.session.send_realtime_input(video=types.Blob(data=data,mime_type="image/jpeg"))
        self.frame_at = time.monotonic()
        return True

    async def meter(self,calls=0,seconds=0):
        event = await asyncio.to_thread(self.t.ui.call,lambda:self.ui.count(self.t,calls,seconds))
        if event == 100:
            raise ValueError("Daily budget reached. See Settings → Usage.")
        if event == 50:
            self.half = True
            self.media.listen(False)
            if self.local:
                self.local.clear()
            self.media.flush()
            if self.busy:
                self.cancel()
            self.t.sharing = False
            if not await asyncio.to_thread(self.t.prompt,"half"):
                raise Stopped
            self.t.sharing = True
            self.half = False
            self.t.update("Listening" if self.t.voice else "Thinking")

    async def send(self):
        t = self.t
        was_on = False
        while True:
            t.check()
            if self.half:
                await asyncio.sleep(.04)
                continue
            if (not self.busy or self.ui.pending) and time.monotonic()-self.frame_at >= 1 and time.monotonic() >= t.guard.until:
                await self.frame()
            while not t.messages.empty():
                msg = t.messages.get_nowait()
                await self.meter(calls=1)
                self.cancel()
                t.request = msg
                await self.frame()
                self.steps = 0
                self.heard = self.reply = ""
                self.permitted = True
                await self.session.send_realtime_input(text=msg)
                t.update("Thinking")
            if self.local:
                if not t.voice:
                    self.local.clear()
                elif self.local.playing():
                    self.media.playing = time.monotonic()+.25
            active = t.voice and not t.muted and t.cfg.microphone
            try:
                self.media.listen(active)
            except Exception:
                self.media.close()
                t.voice = False
                self.problem("mic")
                active = False
            if not active and was_on:
                await self.session.send_realtime_input(audio_stream_end=True)
                if not t.voice:
                    self.media.flush()
            was_on = active
            if active:
                if not self.since:
                    self.since = time.monotonic()
                elapsed = time.monotonic()-self.since
                if elapsed >= 1:
                    await self.meter(seconds=elapsed)
                    self.since = time.monotonic()
                if not self.media.samples.empty():
                    chunk = self.media.samples.get_nowait()
                    await self.session.send_realtime_input(audio=types.Blob(data=chunk,mime_type="audio/pcm;rate=16000"))
                t.volume = self.media.volume
            else:
                self.since = 0
                t.volume = 0
            await asyncio.sleep(.014)

    def transcript(self, text):
        clean = text.strip().lower().strip(".,!? ")
        if clean in ("stop","freeglide stop","stop freeglide","रुको","நிறுத்து","ఆపు"):
            self.t.stop.set()
            self.ui.post(self.ui.halt)
            raise Stopped
        if self.ui.pending:
            if clean in ("no","cancel","don't","nope"):
                self.ui.post(lambda: self.ui.answer(False))
            return
        if not self.heard:
            if not self.ui.pending:
                self.cancel()
            self.steps = 0
            self.reply = ""
        self.heard += text
        self.t.request = self.heard.strip()
        self.permitted = bool(self.t.request)
        self.t.update("Listening", self.heard[-350:])

    async def receive(self):
        while True:
            async for msg in self.session.receive():
                self.t.check()
                if msg.go_away:
                    raise Reconnect
                if msg.tool_call_cancellation:
                    self.cancel()
                sc = msg.server_content
                if sc:
                    if sc.interrupted:
                        self.cancel()
                        self.reply = ""
                        self.heard = ""
                    if sc.input_transcription and sc.input_transcription.text:
                        if not self.heard and not self.ui.pending and sc.input_transcription.text.strip().lower().strip(".! ") != "stop":
                            await self.meter(calls=1)
                        self.transcript(sc.input_transcription.text)
                    if sc.output_transcription and sc.output_transcription.text:
                        self.reply += sc.output_transcription.text
                        if self.local and self.t.voice and not self.half:
                            self.local.feed(sc.output_transcription.text)
                        if not self.ui.pending:
                            self.t.update("Listening" if self.t.voice else "Thinking",self.reply[-700:])
                    if sc.model_turn and self.t.voice and not self.half and not self.local:
                        for part in sc.model_turn.parts or []:
                            if part.inline_data and part.inline_data.data and part.inline_data.mime_type.startswith("audio/"):
                                try:
                                    self.media.play(part.inline_data.data)
                                except Exception:
                                    self.t.voice = False
                                    self.problem("mic")
                    if sc.turn_complete:
                        if self.local and self.t.voice and not self.half:
                            self.local.feed("",final=True)
                        self.heard = ""
                        if not self.ui.pending:
                            self.t.update("Listening" if self.t.voice else "Ready", self.reply[-700:])
                        if not self.t.voice and self.jobs.empty() and not self.busy and not msg.tool_call and self.t.messages.empty():
                            return
                if msg.tool_call:
                    for call in msg.tool_call.function_calls or []:
                        await self.jobs.put((call,self.epoch,self.t.guard.generation,self.last_frame))

    async def act(self):
        t = self.t
        while True:
            call, epoch, generation, frame = await self.jobs.get()
            if epoch != self.epoch:
                continue
            self.busy = True
            self.inflight = call.id
            try:
                while self.half:
                    t.check()
                    await asyncio.sleep(.05)
                if not self.permitted or not t.request:
                    raise ValueError("Wait for a clear user request.")
                if frame is self.last_completed:
                    raise TakenOver
                if generation != t.guard.generation or not frame or frame[2] != generation:
                    raise TakenOver
                t.guard.snapshot = generation
                t.guard.check()
                a = action(call)
                t.desktop.monitor = frame[0]
                self.steps += 1
                if self.steps > MAX_STEPS:
                    raise RuntimeError("Step limit reached. Please review the task.")
                proceed = await asyncio.to_thread(t.action, a)
                if epoch != self.epoch:
                    continue
                if proceed:
                    self.last_completed = frame
                    await self.frame()
                    after = await asyncio.to_thread(t.verify,a,frame[1])
                    if after:
                        await self.frame()
                    result = {"result":"Executed. Check the latest frame before deciding.",
                              "display":self.ui.display[0],"displays":self.ui.display[1],"status":t.history[-1:]}
                else:
                    self.permitted = False
                    result = {"result":"Stopped or preview only. Do not act again until asked."}
            except TakenOver:
                if self.ui.pending:
                    self.ui.post(lambda: self.ui.answer(False) if self.ui.task is t else None)
                while time.monotonic() < t.guard.until:
                    t.check()
                    await asyncio.sleep(.05)
                await self.frame()
                result = {"result":"User intervened. Discard this action and inspect the fresh image. Do not replay."}
            except (ValueError, KeyError, TypeError) as exc:
                result = {"error":str(exc) if isinstance(exc,ValueError) else "Invalid tool arguments"}
                self.permitted = False
                t.update("Paused", result["error"])
            finally:
                self.busy = False
                self.inflight = None
            if epoch == self.epoch:
                await self.session.send_tool_response(function_responses=types.FunctionResponse(
                    id=call.id,name=call.name,response=result))

    async def connected(self, session, resume):
        self.session = session
        self.jobs = asyncio.Queue()
        self.busy = False
        self.frame_at = 0
        t = self.t
        t.check()
        if resume:
            t.sharing = False
            summary = f"Unfinished request: {t.request[-240:]}. Completed steps: {', '.join(t.history[-4:])[:400]}."
            if SECRET.search(summary):
                summary = "An interrupted Freeglide task needs review."
            await session.send_client_content(turns=types.Content(role="user",parts=[
                types.Part(text=summary+" Context only. Wait for explicit permission to resume.")]),turn_complete=False)
            if not await asyncio.to_thread(t.prompt,"resume"):
                return
            self.permitted = True
        t.sharing = True
        await self.frame()
        n,count = self.ui.display
        if t.request:
            await session.send_realtime_input(text=f"Display {n} of {count}. "+(
                "User approved resuming. Check current state first." if resume else
                f"Earlier request (context only): {t.context}\nCurrent request: {t.request}"))
        t.update("Listening" if t.voice else "Thinking",
                 "Speak naturally; Freeglide will recognize your voice." if t.voice else "")
        loops = [asyncio.create_task(fn()) for fn in (self.send,self.receive,self.act)]
        try:
            done, _ = await asyncio.wait(loops,return_when=asyncio.FIRST_COMPLETED)
            for future in done:
                future.result()
        finally:
            t.sharing = False
            self.cancel()
            for future in loops:
                future.cancel()
            await asyncio.gather(*loops,return_exceptions=True)
            self.media.close()

    async def run(self):
        t = self.t
        t.desktop = Desktop(self.ui,t.stop,t.guard)
        if t.request:
            await self.meter(calls=1)
        client = genai.Client(api_key=t.key)
        try:
            for attempt in range(3):
                t.check()
                t.update("Connecting", "Reconnecting…" if attempt else "Gemini Live")
                try:
                    async with client.aio.live.connect(model=LIVE_MODEL, config=config(t.cfg)) as session:
                        await self.connected(session,attempt>0)
                        return
                except (Stopped,ValueError,RuntimeError):
                    raise
                except Exception as exc:
                    t.check()
                    text = str(exc).lower()
                    if any(k in text for k in ("401","403","api key","api_key_invalid")):
                        raise PermissionError from None
                    if any(k in text for k in ("quota","429","resource_exhausted","rate limit")):
                        return self.problem("quota")
                    if any(k in text for k in ("404","not found","not supported","unavailable","1008","invalid argument")):
                        return self.problem("unavailable")
                    if attempt == 2:
                        return self.problem("offline")
                    t.update("Connecting","Reconnecting…")
                    await asyncio.sleep(.6*(attempt+1))
        finally:
            self.media.close()
            if self.local:
                self.local.close()
            await client.aio.aclose()
            client.close()
