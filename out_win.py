"""Windows output: mouse, wheel and keyboard events through SendInput. Needs no extra packages and no permission.

Windows does not let a normal program click or type into windows that run as administrator (see README).
"""
import ctypes
from ctypes import wintypes as w

PX_PER_NOTCH = 100         # scroll pixels per mouse-wheel notch (browsers move the page about 100 px per notch)
SNAP = 40                  # px: a second click this close lands on the first; Windows drops a double click that moved over ~2 px

_user = ctypes.WinDLL("user32", use_last_error=True)
_ULONG_PTR = ctypes.c_size_t


class _Mouse(ctypes.Structure):
    _fields_ = [("dx", w.LONG), ("dy", w.LONG), ("data", w.DWORD), ("flags", w.DWORD), ("time", w.DWORD), ("extra", _ULONG_PTR)]


class _Key(ctypes.Structure):
    _fields_ = [("vk", w.WORD), ("scan", w.WORD), ("flags", w.DWORD), ("time", w.DWORD), ("extra", _ULONG_PTR)]


class _Union(ctypes.Union):
    _fields_ = [("mouse", _Mouse), ("key", _Key)]


class _Input(ctypes.Structure):
    _fields_ = [("type", w.DWORD), ("u", _Union)]


_MONITORENUMPROC = ctypes.WINFUNCTYPE(w.BOOL, w.HMONITOR, w.HDC, ctypes.POINTER(w.RECT), w.LPARAM)
_user.EnumDisplayMonitors.argtypes = [w.HDC, ctypes.POINTER(w.RECT), _MONITORENUMPROC, w.LPARAM]
_user.SendInput.argtypes = [w.UINT, ctypes.POINTER(_Input), ctypes.c_int]
_user.SendInput.restype = w.UINT

# Real pixels on scaled (125 %, 150 %...) screens. Must run before the first window opens.
try:
    _user.SetProcessDpiAwarenessContext.argtypes = [w.HANDLE]
    _user.SetProcessDpiAwarenessContext(-4)  # per monitor, v2
except AttributeError:  # before Windows 10 1703
    _user.SetProcessDPIAware()

_MOVE = 0x0001 | 0x8000 | 0x4000  # MOVE | ABSOLUTE | VIRTUALDESK
_LEFT, _RIGHT = (0x0002, 0x0004), (0x0008, 0x0010)  # (down, up)
_WHEEL, _HWHEEL = 0x0800, 0x1000
_CTRL, _ALT, _WIN, _TAB, _LEFT_KEY, _RIGHT_KEY = 0x11, 0x12, 0x5B, 0x09, 0x25, 0x27
_EXTENDED = {_WIN, _LEFT_KEY, _RIGHT_KEY}  # without the flag the arrows are numpad keys
ACTIONS = {
    "zoom_in": [_CTRL, 0xBB], "zoom_out": [_CTRL, 0xBD],  # the = and - keys on every layout
    "back": [_ALT, _LEFT_KEY], "forward": [_ALT, _RIGHT_KEY],
    "space_left": [_CTRL, _WIN, _LEFT_KEY], "space_right": [_CTRL, _WIN, _RIGHT_KEY],
    "overview": [_WIN, _TAB], "app_windows": [_WIN, ord("D")],  # Task View / show desktop, like a trackpad swipe
}

_wheel = [0, 0]            # scroll not sent yet, in 1/120 px so that whole pixels add up exactly: (y, x)
_down_at = None            # where the left button last went down


def displays():
    rects = []

    def add(_monitor, _dc, r, _data):
        r = r.contents
        rects.append((r.left, r.top, r.right - 1, r.bottom - 1))
        return True

    _user.EnumDisplayMonitors(None, None, _MONITORENUMPROC(add), 0)
    return sorted(rects, key=lambda r: r[:2] != (0, 0))  # the main screen starts at (0, 0) and goes first


def check():
    ctypes.WinDLL("winmm").timeBeginPeriod(1)  # Windows sleeps in ~16 ms steps by default, too coarse for the 120 Hz glide


def _send(*inputs):
    if _user.SendInput(len(inputs), (_Input * len(inputs))(*inputs), ctypes.sizeof(_Input)) != len(inputs):
        # The lock screen and admin prompts refuse input for a while. Carry on: it works again afterwards.
        ctypes.set_last_error(0)


def _mouse(flags, dx=0, dy=0, data=0):
    return _Input(0, _Union(mouse=_Mouse(dx, dy, data & 0xFFFFFFFF, flags, 0, 0)))


def _key(vk, up):
    flags = (0x0001 if vk in _EXTENDED else 0) | (0x0002 if up else 0)
    return _Input(1, _Union(key=_Key(vk, _user.MapVirtualKeyW(vk, 0), flags, 0, 0)))


def _absolute(xy):
    """Pixels -> 0..65535 over the box around all screens, rounded up so Windows' rounding down gives the same pixel."""
    left, top, width, height = (_user.GetSystemMetrics(i) for i in (76, 77, 78, 79))
    return tuple(-(-(int(round(v)) - start) * 65536 // size) for v, start, size in ((xy[0], left, width), (xy[1], top, height)))


def mouse(kind, xy, clicks=1):  # Windows counts double clicks itself, from the time and distance between them
    global _down_at
    x, y = float(xy[0]), float(xy[1])
    if kind in ("down", "up") and clicks > 1 and _down_at and max(abs(x - _down_at[0]), abs(y - _down_at[1])) <= SNAP:
        x, y = _down_at
    elif kind == "down":
        _down_at = (x, y)
    flags = _MOVE
    if kind in ("down", "up", "rdown", "rup"):
        # SendInput presses physical buttons, so honour "swap left and right buttons" (metric 23)
        left = kind in ("down", "up")
        flags |= (_LEFT if left != bool(_user.GetSystemMetrics(23)) else _RIGHT)[kind.endswith("up")]
    _send(_mouse(flags, *_absolute((x, y))))


def scroll(dy, dx):
    """Pixels; positive dy goes up the page, positive dx to the left (same as macOS)."""
    for i, (flag, px) in enumerate([(_WHEEL, dy), (_HWHEEL, -dx)]):
        _wheel[i] += px * 120
        units = int(_wheel[i] / PX_PER_NOTCH)  # 120 per notch
        if units:
            _send(_mouse(flag, data=units))
            _wheel[i] -= units * PX_PER_NOTCH


def action(name):
    combo = ACTIONS[name]
    _send(*[_key(k, False) for k in combo], *[_key(k, True) for k in reversed(combo)])
