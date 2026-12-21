"""macOS output: Quartz mouse, scroll and keyboard events. Needs Accessibility permission."""
import ctypes

import Quartz as Q

_MOUSE = {
    "move": (Q.kCGEventMouseMoved, Q.kCGMouseButtonLeft),
    "down": (Q.kCGEventLeftMouseDown, Q.kCGMouseButtonLeft),
    "up": (Q.kCGEventLeftMouseUp, Q.kCGMouseButtonLeft),
    "drag": (Q.kCGEventLeftMouseDragged, Q.kCGMouseButtonLeft),
    "rdown": (Q.kCGEventRightMouseDown, Q.kCGMouseButtonRight),
    "rup": (Q.kCGEventRightMouseUp, Q.kCGMouseButtonRight),
}
_CMD, _ARROW = Q.kCGEventFlagMaskCommand, Q.kCGEventFlagMaskControl | Q.kCGEventFlagMaskSecondaryFn | Q.kCGEventFlagMaskNumericPad  # arrows carry fn+numpad; Mission Control matches on them
ACTIONS = {  # (key code, modifier flags)
    "zoom_in": (24, _CMD), "zoom_out": (27, _CMD),
    "back": (33, _CMD), "forward": (30, _CMD),
    "space_left": (123, _ARROW), "space_right": (124, _ARROW),
    "overview": (126, _ARROW), "app_windows": (125, _ARROW),
}


def displays():
    _, ids, n = Q.CGGetActiveDisplayList(16, None, None)
    return [(b.origin.x, b.origin.y, b.origin.x + b.size.width - 1, b.origin.y + b.size.height - 1)
            for b in (Q.CGDisplayBounds(d) for d in ids[:n])]


def check():
    lib = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
    if not lib.AXIsProcessTrusted():
        print("Accessibility is off: the cursor will not move. System Settings -> Privacy & Security -> Accessibility -> add your terminal.")


def _post(event):
    Q.CGEventPost(Q.kCGHIDEventTap, event)


def mouse(kind, xy, clicks=1):
    kind, button = _MOUSE[kind]
    e = Q.CGEventCreateMouseEvent(None, kind, tuple(map(float, xy)), button)
    Q.CGEventSetIntegerValueField(e, Q.kCGMouseEventClickState, clicks)  # macOS reads double clicks from this
    _post(e)


def scroll(dy, dx):
    """Pixels; positive dy goes up the page, positive dx to the left."""
    _post(Q.CGEventCreateScrollWheelEvent(None, Q.kCGScrollEventUnitPixel, 2, int(dy), int(dx)))


def action(name):
    code, flags = ACTIONS[name]
    for down in (True, False):
        e = Q.CGEventCreateKeyboardEvent(None, code, down)
        Q.CGEventSetFlags(e, flags)
        _post(e)
