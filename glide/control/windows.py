import ctypes
import os
from ctypes import wintypes as wt
from ..settings import OS


def windows():
    """Visible titles, process, center point and native handle, front to back."""
    if OS == "Windows":
        u, k = ctypes.windll.user32, ctypes.windll.kernel32
        k.OpenProcess.restype = wt.HANDLE
        u.GetForegroundWindow.restype = wt.HWND
        foreground = u.GetForegroundWindow()
        items = []

        @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
        def visit(hwnd, _):
            h = wt.HWND(hwnd)
            pid = wt.DWORD()
            u.GetWindowThreadProcessId(h,ctypes.byref(pid))
            if pid.value == os.getpid() or not u.IsWindowVisible(h) or u.IsIconic(h):
                return True
            title = ctypes.create_unicode_buffer(512)
            r = wt.RECT()
            if not u.GetWindowTextW(h,title,512) or not u.GetWindowRect(h,ctypes.byref(r)):
                return True
            if r.right <= r.left or r.bottom <= r.top or title.value=="Program Manager":
                return True
            name = ctypes.create_unicode_buffer(1024)
            process = k.OpenProcess(0x1000,False,pid.value)
            if process:
                k.QueryFullProcessImageNameW(wt.HANDLE(process),0,name,ctypes.byref(wt.DWORD(1024)))
                k.CloseHandle(wt.HANDLE(process))
            item = (title.value, os.path.basename(name.value), (r.left+r.right)//2,(r.top+r.bottom)//2, hwnd)
            if hwnd==foreground:
                items.insert(0,item)
            else:
                items.append(item)
            return True
        u.EnumWindows(visit,0)
        return items
    if OS=="Darwin":
        import Quartz as q
        items = []
        for r in q.CGWindowListCopyWindowInfo(q.kCGWindowListOptionOnScreenOnly, q.kCGNullWindowID):
            if r["kCGWindowOwnerPID"] == os.getpid() or r["kCGWindowLayer"]:
                continue
            b = r["kCGWindowBounds"]
            items.append((r.get("kCGWindowName",""),r.get("kCGWindowOwnerName",""),
                          b["X"]+b["Width"]/2,b["Y"]+b["Height"]/2,r["kCGWindowOwnerPID"]))
        return items
    from Xlib.display import Display
    from Xlib import X
    d = Display()
    try:
        root = d.screen().root
        listing = root.get_full_property(d.intern_atom("_NET_CLIENT_LIST_STACKING"), X.AnyPropertyType)
        items = []
        for wid in reversed(listing.value if listing else []):
            w = d.create_resource_object("window",wid)
            if w.get_attributes().map_state != X.IsViewable or w.get_wm_name()=="Freeglide":
                continue
            pos = root.translate_coords(w,0,0)
            g = w.get_geometry()
            items.append((w.get_wm_name() or "", " ".join(w.get_wm_class() or []),
                          pos.x+g.width//2,pos.y+g.height//2,wid))
        return items
    finally:
        d.close()


def restore(hwnd):
    if OS=="Windows" and hwnd:
        u = ctypes.windll.user32
        u.SetForegroundWindow(wt.HWND(hwnd))
        u.GetForegroundWindow.restype = wt.HWND
        return u.GetForegroundWindow() == hwnd
    return False
