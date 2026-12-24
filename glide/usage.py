"""Local date, listening time and requests. No media or request content."""
import datetime as dt
import json
import time
from .settings import HOME


class Budget:
    def __init__(self, path=None):
        self.path = path
        self.reset()
        if path and path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf8"))
                if self.day==data["day"]:
                    self.seconds = float(data["seconds"])
                    self.calls = int(data["calls"])
                    self.seen = int(data["seen"])
            except (OSError, ValueError, TypeError, KeyError):
                self.reset()

    def reset(self):
        self.day = dt.date.today().isoformat()
        self.calls = self.seconds = self.seen = self.saved = 0

    def percent(self, cfg):
        if self.day != dt.date.today().isoformat():
            self.reset()
        return min(100, int(100*max(self.calls/cfg.requests,self.seconds/(60*cfg.minutes))+1e-7))

    def save(self):
        if self.path:
            self.path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(dict(day=self.day,seconds=self.seconds,calls=self.calls,seen=self.seen)),encoding="utf8")
            tmp.replace(self.path)
            self.saved = time.monotonic()

    def count(self,cfg,calls=0,seconds=0):
        if self.percent(cfg) >= 100:
            return 100
        self.calls += calls
        self.seconds += seconds
        pct = self.percent(cfg)//10*10
        event = None
        if pct > self.seen:
            event = 50 if self.seen < 50 <= pct < 100 else pct
            self.seen = pct
        if calls or event or time.monotonic()-self.saved > 3:
            self.save()
        return event


def history():
    try:
        items = json.loads((HOME / "history.json").read_text(encoding="utf8"))
        return items if isinstance(items,list) else []
    except (ValueError,OSError):
        return []


def remember_history(task):
    from .safety import SECRET
    if not task.request or SECRET.search(task.request):
        return
    entry = dict(date=dt.datetime.now().strftime("%d %b %H:%M"),
                 request=task.request[:1200],actions=[s for s in task.history if not SECRET.search(s)][:30])
    HOME.mkdir(mode=0o700,parents=True,exist_ok=True)
    tmp = HOME/"history.tmp"
    tmp.write_text(json.dumps([entry]+history()[:99],ensure_ascii=False),encoding="utf8")
    tmp.replace(HOME/"history.json")
