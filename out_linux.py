"""Linux output: virtual mouse and keyboard through /dev/uinput. Works on X11 and Wayland.

The pointer is an absolute device, like a tablet: the desktop stretches its range over all screens,
so the screen size is not needed. Needs write access to /dev/uinput (see README).
"""
from evdev import AbsInfo, UInput
from evdev import ecodes as e

SIZE = (1920, 1080)        # virtual pixels the pointer range is split into; not the real screen size
PX_PER_NOTCH = 50          # scroll pixels per mouse-wheel notch

_BUTTON = {"down": (e.BTN_LEFT, 1), "up": (e.BTN_LEFT, 0), "rdown": (e.BTN_RIGHT, 1), "rup": (e.BTN_RIGHT, 0)}
ACTIONS = {  # key combos; the desktop's default shortcuts (GNOME and KDE agree on these)
    "zoom_in": [e.KEY_LEFTCTRL, e.KEY_EQUAL], "zoom_out": [e.KEY_LEFTCTRL, e.KEY_MINUS],
    "back": [e.KEY_LEFTALT, e.KEY_LEFT], "forward": [e.KEY_LEFTALT, e.KEY_RIGHT],
    "space_left": [e.KEY_LEFTCTRL, e.KEY_LEFTALT, e.KEY_LEFT], "space_right": [e.KEY_LEFTCTRL, e.KEY_LEFTALT, e.KEY_RIGHT],
    "overview": [e.KEY_LEFTMETA], "app_windows": [],
}

_ptr = _kbd = None
_wheel = [0.0, 0.0]        # hi-res units (120 per notch) not yet sent as whole notches: (y, x)


def displays():
    return [(0, 0, SIZE[0] - 1, SIZE[1] - 1)]


def check():
    global _ptr, _kbd
    try:
        _ptr = UInput({
            e.EV_KEY: [e.BTN_LEFT, e.BTN_RIGHT, e.BTN_MIDDLE],
            e.EV_ABS: [(e.ABS_X, AbsInfo(0, 0, SIZE[0] - 1, 0, 0, 0)), (e.ABS_Y, AbsInfo(0, 0, SIZE[1] - 1, 0, 0, 0))],
            e.EV_REL: [e.REL_WHEEL, e.REL_HWHEEL, e.REL_WHEEL_HI_RES, e.REL_HWHEEL_HI_RES],
        }, name="airpinch pointer")
        _kbd = UInput({e.EV_KEY: sorted({k for combo in ACTIONS.values() for k in combo})}, name="airpinch keyboard")
    except (PermissionError, FileNotFoundError) as err:
        raise SystemExit(f"Cannot open /dev/uinput ({err}). Run:  sudo modprobe uinput && sudo setfacl -m u:$USER:rw /dev/uinput")


def mouse(kind, xy, clicks=1):  # clicks: Linux desktops count double clicks themselves
    if kind in _BUTTON:
        _ptr.write(e.EV_KEY, *_BUTTON[kind])
    else:
        _ptr.write(e.EV_ABS, e.ABS_X, int(xy[0]))
        _ptr.write(e.EV_ABS, e.ABS_Y, int(xy[1]))
    _ptr.syn()


def scroll(dy, dx):
    """Pixels; positive dy goes up the page, positive dx to the left (same as macOS)."""
    for i, (hi, lo, px) in enumerate([(e.REL_WHEEL_HI_RES, e.REL_WHEEL, dy), (e.REL_HWHEEL_HI_RES, e.REL_HWHEEL, -dx)]):
        units = int(px * 120 / PX_PER_NOTCH)
        if not units:
            continue
        _ptr.write(e.EV_REL, hi, units)
        _wheel[i] += units
        notches = int(_wheel[i] / 120)  # old apps only read whole notches
        if notches:
            _ptr.write(e.EV_REL, lo, notches)
            _wheel[i] -= notches * 120
    _ptr.syn()


def action(name):
    combo = ACTIONS[name]
    for k in combo:
        _kbd.write(e.EV_KEY, k, 1)
    for k in reversed(combo):
        _kbd.write(e.EV_KEY, k, 0)
    _kbd.syn()
