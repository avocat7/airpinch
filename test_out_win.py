"""Sends real events on Windows and checks what the system and a real window received. Moves the cursor while it runs."""
import ctypes
import sys
import time
from ctypes import wintypes

import pytest

if sys.platform != "win32":
    pytest.skip("Windows only", allow_module_level=True)

import tkinter as tk

import out_win


def cursor():
    p = wintypes.POINT()
    assert ctypes.windll.user32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


@pytest.fixture(scope="module")  # one window for all tests: Tk does not always survive being started again
def window():
    root = tk.Tk()
    root.geometry("500x400+100+100")
    root.attributes("-topmost", True)
    events = []
    for name in ("<ButtonPress-1>", "<Double-Button-1>", "<B1-Motion>", "<ButtonRelease-1>", "<ButtonPress-3>", "<ButtonRelease-3>",
                 "<Control-equal>", "<Control-minus>", "<Alt-Left>", "<Alt-Right>"):
        root.bind(name, lambda e, name=name: events.append(name))
    root.bind("<MouseWheel>", lambda e: events.append(("wheel", e.delta)))

    def pump(s=0.3):
        end = time.time() + s
        while time.time() < end:
            root.update()
            time.sleep(0.005)
        got = events[:]
        events.clear()
        return got

    pump(1)
    out_win.mouse("move", (300, 300))
    pump()
    yield pump
    root.destroy()


def test_cursor_reaches_every_pixel():
    x0, y0, x1, y1 = out_win.displays()[0]
    assert (x0, y0) == (0, 0) and x1 > 600 and y1 > 400
    points = [(x, y0 + 7) for x in range(x0, x1 + 1, 7)] + [(x0 + 7, y) for y in range(y0, y1 + 1, 7)] + [(x0, y0), (x1, y0), (x0, y1), (x1, y1)]
    for p in points:
        out_win.mouse("move", p)
        assert cursor() == p


def test_click_double_click_and_right_click(window):
    out_win.mouse("down", (300, 300)); out_win.mouse("up", (300, 300))
    assert window(0.1) == ["<ButtonPress-1>", "<ButtonRelease-1>"]
    out_win.mouse("move", (308, 306))                                    # the hand drifts between two pinches
    out_win.mouse("down", (308, 306), 2); out_win.mouse("up", (308, 306), 2)
    assert "<Double-Button-1>" in window()
    out_win.mouse("rdown", (300, 300)); out_win.mouse("rup", (300, 300))
    assert window() == ["<ButtonPress-3>", "<ButtonRelease-3>"]


def test_drag(window):
    out_win.mouse("down", (200, 300)); out_win.mouse("drag", (250, 320)); out_win.mouse("up", (260, 320))
    got = window()
    assert got[0] == "<ButtonPress-1>" and "<B1-Motion>" in got and got[-1] == "<ButtonRelease-1>"
    assert cursor() == (260, 320)


def test_scroll_adds_up_small_steps(window):
    window()
    for _ in range(100):
        out_win.scroll(2, 0)
    assert sum(d for _, d in window()) == 240                            # 200 px = 2 notches, up the page
    for _ in range(100):
        out_win.scroll(-2, 0)
    assert sum(d for _, d in window()) == -240


def test_shortcuts(window):
    out_win.mouse("down", (300, 300)); out_win.mouse("up", (300, 300))   # focus
    window()
    for name, seen in (("zoom_in", "<Control-equal>"), ("zoom_out", "<Control-minus>"), ("back", "<Alt-Left>"), ("forward", "<Alt-Right>")):
        out_win.action(name)
        assert window() == [seen]
    for vk in (0x10, 0x11, 0x12, 0x5B):
        assert not ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000    # no key stays pressed
