import time

import numpy as np

import airpinch
from airpinch import Controller, OneEuro, mode_of, pose


def hand(up):
    """Synthetic hand, wrist at the origin, fingers pointing up (-y). Curled fingers fold back toward the palm."""
    p = np.zeros((21, 3))
    for i, x in enumerate([-40, -15, 10, 35]):          # index, middle, ring, pinky
        mcp, pip, dip, tip = 5 + 4 * i, 6 + 4 * i, 7 + 4 * i, 8 + 4 * i
        p[mcp] = (x, -100, 0)
        p[pip] = (x, -140, 0)
        straight = ["index", "middle", "ring", "pinky"][i] in up
        p[dip] = (x, -170, 0) if straight else (x, -120, -20)
        p[tip] = (x, -195, 0) if straight else (x, -100, -25)
    p[1:5] = [(-50, -30, 0), (-70, -50, 0), (-90, -70, 0), (-110, -90, 0)] if "thumb" in up else \
             [(-40, -30, 0), (-35, -55, 0), (-20, -75, 0), (-5, -80, 0)]
    return p


def test_modes():
    assert mode_of(pose(hand({"index"}))[0]) == "point"
    assert mode_of(pose(hand({"index", "middle"}))[0]) == "point"
    assert mode_of(pose(hand({"index", "middle", "ring", "pinky", "thumb"}))[0]) == "palm"
    assert mode_of(pose(hand({"index", "middle", "ring"}))[0]) == "three"
    assert mode_of(pose(hand(set()))[0]) == "idle"


def test_one_euro_smooths_jitter_and_follows_moves():
    f = OneEuro()
    rng = np.random.default_rng(0)
    still = [f((500 + rng.normal(0, 4), 300), t / 30)[0] for t in range(60)]
    assert np.std(still[30:]) < 1.5                          # +-4 px jitter is mostly gone
    for t in range(60, 75):                                  # fast move to x=1500
        out = f((1500, 300), t / 30)
    assert abs(out[0] - 1500) < 20                           # caught up within half a second


def recorder(monkeypatch):
    events = []
    monkeypatch.setattr(airpinch, "GLIDE_HZ", 0)    # cursor moves sent at once, no thread
    monkeypatch.setattr(airpinch.out, "mouse", lambda kind, xy, clicks=1: events.append((kind, clicks)))
    monkeypatch.setattr(airpinch.out, "scroll", lambda dy, dx: events.append(("scroll", dy)))
    return events


def test_pinches(monkeypatch):
    ev = recorder(monkeypatch)
    c = Controller()
    c.cursor = np.array([100.0, 100.0])
    here, far, low = np.array([100.0, 100.0]), np.array([300.0, 100.0]), np.array([100.0, 300.0])
    no = {"index": False, "middle": False}
    pi = lambda v: {"index": v, "middle": 0.6}      # thumb-index pinch value
    pm = lambda v: {"index": 0.6, "middle": v}      # thumb-middle pinch value
    tap = lambda t0: (c.point(here, pi(0.1), no, t0), c.point(here, pi(0.5), no, t0 + 0.15))

    tap(0.0)
    assert ev == [("down", 1), ("up", 1)]
    ev.clear(); tap(0.3)
    assert ev[-1] == ("up", 2)                         # double click

    ev.clear(); c.point(here, pm(0.1), no, 5.0); c.point(here, pm(0.5), no, 5.2)
    assert [k for k, _ in ev] == ["rdown", "rup"]      # thumb-middle tap = right click

    ev.clear(); c.point(here, pm(0.1), no, 9.0); c.point(far, pm(0.1), no, 9.1); c.point(far, pm(0.5), no, 9.2)
    assert [k for k, _ in ev] == ["down", "drag", "up"]  # thumb-middle + move = drag

    ev.clear(); c.point(here, pi(0.1), no, 10.0); c.point(low, pi(0.1), no, 10.1)
    c.point(low + (0, 50), pi(0.1), no, 10.2); c.point(low, pi(0.5), no, 10.3)
    assert {k for k, _ in ev} == {"scroll"} and sum(dy for _, dy in ev) == 250 * airpinch.SCROLL_GAIN  # follows the hand, no click

    ev.clear(); c.point(here, pi(0.1), no, 12.0); c.point(here, pi(0.1), {"index": True, "middle": False}, 12.1); c.point(here, pi(0.5), no, 12.2)
    assert not [e for e in ev if e[0] != "move"]       # closing into a fist never clicks

    ev.clear(); c.point(here, {"index": 0.25, "middle": 0.2}, no, 13.0); c.point(here, pi(0.5), no, 13.1)
    assert not [e for e in ev if e[0] != "move"]       # middle only a bit closer than index: no right click

    ev.clear(); c.point(here, {"index": 0.1, "middle": 0.2}, no, 13.5); c.point(here, pi(0.5), no, 13.6)
    assert [k for k, _ in ev] == ["down", "up"]        # a half-bent middle near the thumb does not block an index click

    ev.clear(); c.point(here, pm(0.1), {"index": False, "middle": True}, 14.0); c.point(here, pm(0.5), no, 14.1)
    assert not [e for e in ev if e[0] != "move"]       # thumb resting on a curled middle finger is not a pinch


def test_glide_eases_to_the_target(monkeypatch):
    sent = []
    monkeypatch.setattr(airpinch.out, "mouse", lambda kind, xy, clicks=1: sent.append(np.array(xy)))
    g = airpinch.Glide()
    g.to((0, 0)); time.sleep(0.05); g.to((300, 0)); time.sleep(0.3)
    xs = [p[0] for p in sent]
    assert xs[-1] == 300 and len({x for x in xs if 0 < x < 300}) > 3   # got there through in-between steps


def test_preview_draws_every_state(monkeypatch):
    recorder(monkeypatch)
    c = Controller()
    frame = np.zeros((540, 960, 3), np.uint8)
    lm = hand({"index"}) / 400 + (0.5, 0.8, 0)
    for pinch in (None, {"f": "index", "moved": True}, {"f": "middle", "moved": False}):
        c.pinch = pinch
        assert airpinch.draw(frame, [lm], c).shape == frame.shape
    c.pinch, c.paused = None, True
    assert airpinch.draw(frame, [], c).shape == frame.shape


def test_cursor_does_not_jump_after_a_scroll(monkeypatch):
    recorder(monkeypatch)
    c = Controller()
    c.cursor = np.array([500.0, 300.0])
    no, open_, pinched = {"index": False, "middle": False}, {"index": 0.8, "middle": 0.8}, {"index": 0.1, "middle": 0.8}
    c.point(np.array([500.0, 300.0]), open_, no, 0.0)
    c.point(np.array([500.0, 300.0]), pinched, no, 0.1)            # grab
    c.point(np.array([500.0, 700.0]), pinched, no, 0.2)            # scroll: hand moves 400 px down
    c.point(np.array([500.0, 700.0]), open_, no, 0.3)              # release
    c.point(np.array([500.0, 700.0]), open_, no, 0.4)
    assert np.allclose(c.cursor, (500, 300))                       # stays where it was
    c.point(np.array([520.0, 700.0]), open_, no, 0.5)
    assert c.cursor[0] == 520 and 300 < c.cursor[1] < 310         # moves with the hand (20 px), drifting back under it
