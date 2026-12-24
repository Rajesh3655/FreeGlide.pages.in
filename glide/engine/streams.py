"""Bounded, memory-only duplex PCM buffers."""
import array
import queue
import threading
import time
from .audio import sd


class Streams:
    def __init__(self, task):
        self.task = task
        self.mic = self.speaker = None
        self.playing = 0
        self.lock = threading.Lock()
        self.pcm = bytearray()
        self.samples = queue.Queue(10)
        self.volume = 0

    def incoming(self, data, frames, timing, status):
        if not self.task.voice or self.task.muted or self.task.stop.is_set():
            return
        if not self.task.cfg.headphones and time.monotonic() < self.playing:
            self.volume = 0
            return
        data = bytes(data)
        self.volume = min(100, max(map(abs,array.array("h",data)),default=0)//120)
        if not self.samples.full():
            self.samples.put_nowait(data)

    def outgoing(self, buf, frames, timing, status):
        with self.lock:
            size = min(len(buf),len(self.pcm))
            if size and self.task.voice and not self.task.stop.is_set():
                buf[:size] = bytes(self.pcm[:size])
                del self.pcm[:size]
                self.playing = time.monotonic()+.28
            else:
                size = 0
            buf[size:] = bytes(len(buf)-size)

    def flush(self):
        with self.lock:
            self.pcm.clear()
        while not self.samples.empty():
            try:
                self.samples.get_nowait()
            except queue.Empty:
                break

    def play(self, data):
        if not self.task.voice or self.task.stop.is_set():
            return
        if not self.speaker:
            self.speaker = sd.RawOutputStream(samplerate=24000,channels=1,dtype="int16",
                                              blocksize=960,callback=self.outgoing)
            self.speaker.start()
        with self.lock:
            self.playing = time.monotonic()+.28
            if len(self.pcm) < 24000*2*30:
                self.pcm.extend(data)

    def listen(self, active):
        self.task.listening = active
        if active:
            if not self.mic:
                self.mic = sd.RawInputStream(device=self.task.cfg.device,samplerate=16000,channels=1,
                                             dtype="int16",blocksize=640,callback=self.incoming)
                self.mic.start()
            if not self.mic.active:
                raise RuntimeError("Microphone disconnected")
        elif self.mic:
            self.mic.close()
            self.mic = None
            self.volume = 0
            while not self.samples.empty():
                try:
                    self.samples.get_nowait()
                except queue.Empty:
                    break

    def close(self):
        for stream in (self.mic,self.speaker):
            if stream:
                try:
                    stream.abort()
                    stream.close()
                except Exception:
                    pass
        self.mic = self.speaker = None
        self.task.listening = False
        self.flush()
