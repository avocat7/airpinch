"""airpinch: control the computer with your hands in the air: webcam -> MediaPipe landmarks -> mouse/keyboard events (macOS, Windows, Linux).

Gestures (one hand):
  index finger up (middle may be up too)   move the cursor
  + quick thumb-index pinch    left click (twice = double click, three times = triple)
  + thumb-index pinch and move scroll: the page follows the hand; release, move back, pinch again to keep going
  + quick thumb-middle pinch   right click
  + thumb-middle pinch and move  drag / select (left button held)
  index + middle + ring up   swipe left/right = Back / Forward
  open palm, fast swipe      left/right = switch desktop, up = Mission Control / Task View / Activities, down = app windows (mac), show desktop (Windows)
  fist / hand down           nothing, rest
Two hands:
  both index fingers up, spread / bring together   zoom in / out (Cmd/Ctrl + and -)
  both open palms, hold 1 s        pause / resume everything

macOS: allow Camera and Accessibility for the terminal app that runs this. Windows: nothing to set up. Linux: needs write access to /dev/uinput.
"""
import argparse
import math
import sys
import threading
import time
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision

if sys.platform == "darwin":
    import out_mac as out
elif sys.platform == "win32":
    import out_win as out
else:
    import out_linux as out

MODEL = Path(__file__).with_name("hand_landmarker.task")

# Tuning. Pinch values are thumb-finger tip distance divided by palm length (wrist -> middle knuckle).
PINCH_DOWN, PINCH_UP = 0.30, 0.42   # hysteresis, so a held pinch does not flicker
PINCH_MARGIN = 0.15                 # a middle pinch counts only if the middle tip is this much closer to the thumb than the index tip
RECENTER = 1500                     # screen px of hand travel that shrink the cursor's leftover offset from the hand ~2.7x (slow: no sideways drift)
FREEZE = 0.50                       # cursor stops while the thumb approaches, so the click lands where you aimed
DRAG_MOVE = 40                      # screen px a pinch must travel to become a drag instead of a click
DOUBLE_CLICK = 0.5                  # s between pinch releases that still counts as a double click
BOX = (0.20, 0.80, 0.25, 0.75)      # part of the camera frame (x0, x1, y0, y1) the index knuckle maps to the whole screen
GLIDE_HZ, GLIDE_TAU = 120, 0.025    # cursor updates/s eased between ~30 fps camera frames; s to cover 63% of the gap. 0 Hz = off
SCROLL_GAIN = 1.0                   # scroll px per px the pinched fingers move (in screen terms, like the cursor); negative reverses
PAUSE_HOLD = 1.0                    # s both palms must be held open to pause / resume
SWIPE_DIST, SWIPE_TIME, SWIPE_COOLDOWN = 0.22, 0.35, 0.9  # frame fraction, s, s
ZOOM_STEP = 1.15                    # hand distance ratio per Cmd+/Cmd- press
STABLE_FRAMES = 3                   # a pose must repeat this many frames before the mode switches

FINGERS = {"index": (5, 6, 8), "middle": (9, 10, 12), "ring": (13, 14, 16), "pinky": (17, 18, 20)}
CONNECTIONS = [(c.start, c.end) for c in vision.HandLandmarksConnections.HAND_CONNECTIONS]


class OneEuro:
    """One Euro filter: strong smoothing when the hand is still, little lag when it moves fast."""

    def __init__(self, min_cutoff=0.5, beta=0.01, d_cutoff=1.0):
        self.min_cutoff, self.beta, self.d_cutoff = min_cutoff, beta, d_cutoff
        self.x = self.dx = self.t = None

    @staticmethod
    def _alpha(cutoff, dt):
        r = 2 * math.pi * cutoff * dt
        return r / (r + 1)

    def __call__(self, x, t):
        x = np.asarray(x, float)
        if self.t is None or t - self.t > 0.5:  # first sample, or the hand was gone: start fresh
            self.x, self.dx, self.t = x, np.zeros_like(x), t
            return x
        dt = max(t - self.t, 1e-3)
        self.t = t
        dx = (x - self.x) / dt
        self.dx += self._alpha(self.d_cutoff, dt) * (dx - self.dx)
        cutoff = self.min_cutoff + self.beta * np.linalg.norm(self.dx)
        self.x = self.x + self._alpha(cutoff, dt) * (x - self.x)
        return self.x


class Glide:
    """Sends the cursor toward the latest target GLIDE_HZ times a second, so it glides between camera frames instead of stepping."""

    def __init__(self):
        self.pos = self.target = None
        self.kind = "move"
        self.lock, self.hz = threading.Lock(), GLIDE_HZ
        if self.hz:
            threading.Thread(target=self._loop, daemon=True).start()

    def to(self, xy, kind="move"):
        with self.lock:
            self.target, self.kind = np.array(xy, float), kind
            if not self.hz:
                self.pos = self.target
                out.mouse(kind, self.pos)

    def press(self, kind, xy, clicks=1):
        """A button event lands exactly at xy, and no glide step slips in between."""
        with self.lock:
            self.pos = self.target = np.array(xy, float)
            self.kind = "drag" if kind == "down" else "move"
            out.mouse(kind, self.pos, clicks)

    def _loop(self):
        k = 1 - math.exp(-1 / (self.hz * GLIDE_TAU))
        while True:
            time.sleep(1 / self.hz)
            with self.lock:
                if self.target is None:
                    continue
                d = self.target - (self.target if self.pos is None else self.pos)
                if self.pos is not None and not d.any():
                    continue
                self.pos = self.target.copy() if np.abs(d).max() < 0.5 else self.pos + d * k
                out.mouse(self.kind, self.pos)


def dist(a, b):
    return float(np.linalg.norm(a - b))


def pose(p):
    """p: (21, 3) landmarks in pixel-like units -> (fingers up set, palm length)."""
    palm = dist(p[0], p[9])
    up = {name for name, (mcp, pip, tip) in FINGERS.items() if dist(p[0], p[tip]) > dist(p[0], p[pip]) * 1.15}
    if dist(p[4], p[17]) > palm * 0.9:  # thumb tip far from the pinky knuckle
        up.add("thumb")
    return up, palm


def mode_of(up):
    if {"index", "middle", "ring", "pinky"} <= up:
        return "palm"
    if {"index", "middle", "ring"} <= up:
        return "three"
    if "ring" in up or "pinky" in up:
        return "idle"
    if "index" in up:
        return "point"
    return "idle"


# ---------- camera ----------

def open_camera(index, width, height):
    """An opened cv2.VideoCapture, or None."""
    # Windows: DirectShow opens at once where the default (Media Foundation) can take half a minute, but a few cameras only work with the latter.
    for api in (cv2.CAP_DSHOW, cv2.CAP_MSMF) if sys.platform == "win32" else (cv2.CAP_ANY,):
        cap = cv2.VideoCapture(index, api)
        if cap.isOpened():
            if api == cv2.CAP_DSHOW:  # uncompressed 720p does not fit through USB 2 at 30 fps
                cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
            cap.set(cv2.CAP_PROP_FPS, 60)
            if sys.platform != "win32" or cap.read()[0]:  # DirectShow may open a camera and then give no picture
                return cap
        cap.release()
    return None


class LatestFrame:
    """Reads the camera on a thread and keeps only the newest frame, so lag never builds up."""

    def __init__(self, index, width, height):
        self.cap = open_camera(index, width, height)
        if self.cap is None:
            raise SystemExit(f"Cannot open camera {index}. On macOS allow Camera access for your terminal; on Windows close other apps that use the camera "
                             "and allow desktop apps under Settings -> Privacy & security -> Camera; on Linux check --camera and that you are in the video group.")
        self.frame, self.t, self.cond, self.running = None, 0.0, threading.Condition(), True
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while self.running:
            ok, f = self.cap.read()
            if ok:
                with self.cond:
                    self.frame, self.t = cv2.flip(f, 1), time.perf_counter()  # monotonic() has ~16 ms steps on Windows
                    self.cond.notify()

    def read(self):
        with self.cond:
            self.cond.wait_for(lambda: self.frame is not None, timeout=2)
            f, t, self.frame = self.frame, self.t, None
            return f, t

    def close(self):
        self.running = False
        self.cap.release()


# ---------- gesture state machine ----------

class Controller:
    def __init__(self, display=None):
        rects = out.displays()
        self.rects = np.array(rects if display is None else [rects[display]], float)
        self.lo, self.hi = self.rects[:, :2].min(0), self.rects[:, 2:].max(0)
        self.filter = OneEuro()
        self.grip_filter = OneEuro(min_cutoff=1.5, beta=0.05)  # the pinch point, for scrolling: snappier than the cursor, so the page keeps up
        self.cursor = None              # where the cursor is headed (Glide eases the real one there)
        self.offset = np.zeros(2)       # cursor minus hand: lets the cursor resume where it stopped instead of jumping to the hand
        self.held, self.last_tip = False, None  # held: the cursor was frozen (pinch, freeze, other mode) since it last moved
        self.glide = Glide()
        self.mode, self.pending, self.pending_n = "idle", "idle", 0
        self.pinch = None               # the pinch in progress: start time, tip, cursor, drag/done flags
        self.clicks, self.last_click_t = 0, -9.0
        self.scroll_acc = np.zeros(2)   # sub-pixel scroll left over between frames
        self.trail = []                 # (t, palm centre) for swipes
        self.swipe_until = 0.0
        self.zoom_ref = None
        self.paused, self.palms_since, self.palms_latched = False, None, False
        self.info = ""

    def to_screen(self, x, y):
        """Camera BOX -> the box around all displays (may land in a gap between them; see on_screen)."""
        x0, x1, y0, y1 = BOX
        return self.lo + np.clip([(x - x0) / (x1 - x0), (y - y0) / (y1 - y0)], 0, 1) * (self.hi - self.lo)

    def on_screen(self, xy):
        """Nearest point that is on a display."""
        c = np.clip(xy, self.rects[:, :2], self.rects[:, 2:])
        return c[np.argmin(np.linalg.norm(c - xy, axis=1))]

    def release_all(self):
        if self.pinch and self.pinch["moved"] and self.pinch["f"] == "middle":
            self.glide.press("up", self.cursor)
        self.pinch = None

    def update(self, hands, t, w, h):
        """hands: list of (21, 3) normalized landmarks."""
        scale = np.array([w, h, w])
        pts = [lm * scale for lm in hands]
        if len(pts) == 2 and self.pause_gesture(pts, t):
            return
        if self.paused:
            self.info = "PAUSED  (hold both palms open 1 s to resume)"
            return
        if len(pts) == 2:
            self.release_all()
            self.two_hands(pts)
            return
        self.zoom_ref = None
        if not pts:
            self.release_all()
            self.mode, self.trail = "idle", []
            self.info = "no hand"
            return
        self.one_hand(pts[0], hands[0], t, w)

    def pause_gesture(self, pts, t):
        """Both palms open and held: toggle pause. True while the gesture is being held."""
        if not all(mode_of(pose(p)[0]) == "palm" for p in pts):
            self.palms_since, self.palms_latched = None, False
            return False
        if self.palms_since is None:
            self.palms_since = t
        if not self.palms_latched and t - self.palms_since >= PAUSE_HOLD:
            self.paused, self.palms_latched = not self.paused, True  # latch: one toggle per hold
            self.release_all()
        self.info = f"both palms {min(t - self.palms_since, PAUSE_HOLD):.1f}/{PAUSE_HOLD:.0f} s -> {'resume' if self.paused else 'pause'}"
        return True

    def two_hands(self, pts):
        if not all("index" in pose(p)[0] for p in pts):
            self.zoom_ref, self.info = None, "2 hands: raise both index fingers, spread = zoom"
            return
        d = dist(pts[0][8], pts[1][8])
        if self.zoom_ref is None:
            self.zoom_ref = d
        elif d > self.zoom_ref * ZOOM_STEP:
            out.action("zoom_in")
            self.zoom_ref = d
        elif d < self.zoom_ref / ZOOM_STEP:
            out.action("zoom_out")
            self.zoom_ref = d
        self.info = f"zoom  {d / self.zoom_ref:.2f} (step at {ZOOM_STEP} / {1 / ZOOM_STEP:.2f})"

    def one_hand(self, p, norm, t, w):
        up, palm = pose(p)
        seen = mode_of(up)
        # Debounce: a single misread frame must not flip modes. A pinch bends the index, so it keeps its mode.
        pinch = {"index": dist(p[4], p[8]) / palm, "middle": dist(p[4], p[12]) / palm}
        if self.pinch or (self.mode == "point" and min(pinch.values()) < FREEZE):
            seen = self.mode
        if seen == self.pending:
            self.pending_n += 1
        else:
            self.pending, self.pending_n = seen, 1
        if self.pending_n >= STABLE_FRAMES and self.pending != self.mode:
            self.mode, self.trail = self.pending, []

        # The cursor follows the index knuckle: it stays put while the fingertip bends to pinch, so clicks land where aimed.
        tip = self.on_screen(self.filter(self.to_screen(*norm[5, :2]), t))
        # Scroll follows the pinch point, not the index tip (it dips as it closes on the thumb), and is not clipped to the screen.
        x0, x1, y0, y1 = BOX
        mid = (norm[4, :2] + norm[8, :2]) / 2
        grip = self.grip_filter(self.lo + (mid - (x0, y0)) / (x1 - x0, y1 - y0) * (self.hi - self.lo), t)
        if self.cursor is None:
            self.cursor = tip
        # tip folded back past its middle joint: a fist (thumb resting on the finger), not a pinch
        curled = {"index": dist(p[0], p[8]) < dist(p[0], p[6]), "middle": dist(p[0], p[12]) < dist(p[0], p[10])}
        self.info = f"{self.mode} [{' '.join(sorted(up))}]  pinch i {pinch['index']:.2f} m {pinch['middle']:.2f}"

        if self.mode == "point":
            self.point(tip, pinch, curled, t, grip)
            return
        self.held = True
        if self.mode in ("palm", "three"):
            self.swipe(norm, t)

    def point(self, tip, pinch, curled, t, grip=None):
        """pinch, curled: per finger ("index", "middle"). Thumb+index: click, or move = scroll. Thumb+middle: right click, or move = drag."""
        grip = tip if grip is None else grip
        s = self.pinch
        if s is None:
            f = min(pinch, key=pinch.get)
            # Index is the main finger: a half-bent middle near the thumb must not block clicks and scrolls.
            # A middle pinch (right click) needs a clear lead, so an index pinch is never read as one.
            clear = f == "index" or curled["index"] or pinch["index"] - pinch["middle"] > PINCH_MARGIN
            if pinch[f] < PINCH_DOWN and clear and not curled[f]:
                self.pinch = {"f": f, "tip": tip, "last": grip, "at": self.cursor.copy(), "moved": False}
                self.held = True
            elif min(pinch.values()) > FREEZE:
                if self.held or self.last_tip is None:  # after a pinch or a freeze: carry on from where the cursor is, no jump
                    self.offset, self.held = self.cursor - tip, False
                else:  # and drift back under the hand as it moves, so the hand-to-screen mapping returns
                    self.offset *= math.exp(-dist(tip, self.last_tip) / RECENTER)
                self.last_tip = tip
                self.cursor = self.on_screen(tip + self.offset)
                self.offset = self.cursor - tip  # pushing past a screen edge drags the offset along, like a mouse
                self.glide.to(self.cursor)
            else:
                self.held = True
            return
        f = s["f"]
        if curled[f]:  # the hand closed into a fist: cancel, do not click
            self.release_all()
            return
        if pinch[f] > PINCH_UP:  # released
            if s["moved"]:
                if f == "middle":
                    self.glide.press("up", self.cursor)
            elif f == "index":
                self.clicks = min(self.clicks + 1, 3) if t - self.last_click_t < DOUBLE_CLICK else 1
                self.last_click_t = t
                self.glide.press("down", self.cursor, self.clicks)
                self.glide.press("up", self.cursor, self.clicks)
            else:
                self.glide.press("rdown", self.cursor)
                self.glide.press("rup", self.cursor)
            self.pinch = None
            return
        if not s["moved"] and dist(tip, s["tip"]) > DRAG_MOVE:
            s["moved"], self.scroll_acc = True, np.zeros(2)
            if f == "middle":
                self.glide.press("down", self.cursor)
        if not s["moved"]:
            self.info += "  release = " + ("click" if f == "index" else "right click") + ", move = " + ("scroll" if f == "index" else "drag")
        elif f == "index":
            # hand down -> content down (grab the page); wheel: +dy goes up the page, +dx to the left
            self.scroll_acc += (grip - s["last"]) * SCROLL_GAIN
            step = np.trunc(self.scroll_acc)
            if step.any():
                out.scroll(step[1], step[0])
                self.scroll_acc -= step
            self.info += "  scroll"
        else:
            self.cursor = self.on_screen(s["at"] + tip - s["tip"])  # relative: no jump
            self.glide.to(self.cursor, "drag")
            self.info += "  drag"
        s["last"] = grip

    def swipe(self, norm, t):
        c = norm[[0, 5, 9, 13, 17], :2].mean(0)
        self.trail = [(tt, cc) for tt, cc in self.trail if t - tt < SWIPE_TIME] + [(t, c)]
        if t < self.swipe_until:
            return
        dx, dy = c - self.trail[0][1]
        if max(abs(dx), abs(dy)) < SWIPE_DIST:
            return
        if self.mode == "three":
            if abs(dx) > abs(dy):
                out.action("back" if dx > 0 else "forward")  # hand right = Back, like a trackpad
        elif abs(dx) > abs(dy):
            out.action("space_right" if dx < 0 else "space_left")  # like a trackpad: push the desktop away
        else:
            out.action("overview" if dy < 0 else "app_windows")
        self.swipe_until, self.trail = t + SWIPE_COOLDOWN, []


def status(ctl):
    """(label, BGR accent colour) for the preview."""
    if ctl.palms_since is not None:
        return "HOLD TO " + ("RESUME" if ctl.paused else "PAUSE"), (90, 90, 240)
    if ctl.paused:
        return "PAUSED", (90, 90, 240)
    if ctl.zoom_ref is not None:
        return "ZOOM", (80, 220, 255)
    if ctl.pinch:
        return {("index", False): ("CLICK", (120, 230, 120)), ("index", True): ("SCROLL", (255, 140, 200)),
                ("middle", False): ("RIGHT CLICK", (60, 170, 255)), ("middle", True): ("DRAG", (60, 170, 255))}[ctl.pinch["f"], ctl.pinch["moved"]]
    return {"point": ("CURSOR", (255, 191, 64)), "palm": ("SWIPE", (235, 235, 235)),
            "three": ("BACK / FORWARD", (235, 235, 235))}.get(ctl.mode, ("REST", (170, 170, 170)))


def rounded(img, p0, p1, r, color):
    (x0, y0), (x1, y1) = p0, p1
    cv2.rectangle(img, (x0 + r, y0), (x1 - r, y1), color, -1, cv2.LINE_AA)
    cv2.rectangle(img, (x0, y0 + r), (x1, y1 - r), color, -1, cv2.LINE_AA)
    for c in ((x0 + r, y0 + r), (x1 - r, y0 + r), (x0 + r, y1 - r), (x1 - r, y1 - r)):
        cv2.circle(img, c, r, color, -1, cv2.LINE_AA)


def draw(frame, hands, ctl):
    h, w = frame.shape[:2]
    aa, white = cv2.LINE_AA, (255, 255, 255)
    label, accent = status(ctl) if hands else ("SHOW YOUR HAND", (200, 200, 200))

    # dim everything but the area the knuckle maps to the screen, and mark its corners
    x0, x1, y0, y1 = (np.array(BOX) * (w, w, h, h)).astype(int)
    out_ = (frame * 0.6).astype(np.uint8)
    out_[y0:y1, x0:x1] = frame[y0:y1, x0:x1]
    frame = out_
    for cx, cy, sx, sy in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
        cv2.line(frame, (cx, cy), (cx + 22 * sx, cy), white, 2, aa)
        cv2.line(frame, (cx, cy), (cx, cy + 22 * sy), white, 2, aa)

    for lm in hands:
        xy = (lm[:, :2] * (w, h)).astype(int)
        P = lambda i: (int(xy[i][0]), int(xy[i][1]))
        glow = frame.copy()
        for a, b in CONNECTIONS:
            cv2.line(glow, P(a), P(b), accent, 9, aa)
        frame = cv2.addWeighted(glow, 0.35, frame, 0.65, 0)
        for a, b in CONNECTIONS:
            cv2.line(frame, P(a), P(b), white, 2, aa)
        for i in range(21):
            cv2.circle(frame, P(i), 6 if i in (4, 8, 12) else 3, accent if i in (4, 8, 12) else white, -1, aa)
        palm = max(dist(xy[0], xy[9]), 1)
        for tip in (8, 12):  # a line from the thumb that thickens as a pinch closes in; none to a curled finger
            k = 1 - dist(xy[4], xy[tip]) / palm / FREEZE
            if k > 0 and dist(xy[0], xy[tip]) > dist(xy[0], xy[tip - 2]):
                cv2.line(frame, P(4), P(tip), accent, 1 + int(4 * k), aa)
        if ctl.pinch and len(hands) == 1:
            m = tuple(int(v) for v in (xy[4] + xy[8 if ctl.pinch["f"] == "index" else 12]) // 2)
            cv2.circle(frame, m, 16, accent, 2, aa)
            cv2.circle(frame, m, 7, accent, -1, aa)

    # status pill, wordmark, tuning line
    font = cv2.FONT_HERSHEY_DUPLEX
    (tw, th), _ = cv2.getTextSize(label, font, 0.75, 1)
    over = frame.copy()
    rounded(over, (18, 18), (18 + 58 + tw, 62), 22, (24, 24, 24))
    frame = cv2.addWeighted(over, 0.65, frame, 0.35, 0)
    cv2.circle(frame, (42, 40), 8, accent, -1, aa)
    cv2.putText(frame, label, (60, 40 + th // 2), font, 0.75, white, 1, aa)
    (ww, _), _ = cv2.getTextSize("airpinch", font, 0.6, 1)
    cv2.putText(frame, "airpinch", (w - ww - 20, 46), font, 0.6, (230, 230, 230), 1, aa)
    cv2.putText(frame, ctl.info, (20, h - 18), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (190, 190, 190), 1, aa)
    if ctl.paused:
        cv2.rectangle(frame, (0, 0), (w - 1, h - 1), accent, 6)
    return frame


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--camera", type=int, default=0)
    ap.add_argument("--display", type=int, help="only this display (0 = main); default: all displays")
    ap.add_argument("--no-preview", action="store_true", help="no camera window (lower CPU)")
    ap.add_argument("--log", help="write what every frame was read as to this file, for tuning")
    args = ap.parse_args()

    out.check()
    landmarker = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
        base_options=BaseOptions(model_asset_buffer=MODEL.read_bytes()),
        running_mode=vision.RunningMode.VIDEO, num_hands=2,
        min_hand_detection_confidence=0.6, min_hand_presence_confidence=0.6, min_tracking_confidence=0.5))
    cam = LatestFrame(args.camera, 1280, 720)
    ctl = Controller(args.display)
    log = open(args.log, "w") if args.log else None
    last_ms = -1
    print("Running. Ctrl+C (or q in the preview window) to quit.")
    try:
        while True:
            frame, t = cam.read()
            if frame is None:
                continue
            last_ms = max(int(t * 1000), last_ms + 1)
            image = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            result = landmarker.detect_for_video(image, last_ms)
            hands = [np.array([[q.x, q.y, q.z] for q in lm]) for lm in result.hand_landmarks]
            h, w = frame.shape[:2]
            ctl.update(hands, t, w, h)
            if log:
                log.write(f"{t:.3f}\t{len(hands)}\t{ctl.info}\n")
            if not args.no_preview:
                cv2.imshow("airpinch", draw(cv2.resize(frame, (960, 540)), hands, ctl))
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
                if sys.platform == "win32" and cv2.getWindowProperty("airpinch", cv2.WND_PROP_VISIBLE) < 1:
                    break  # closed with the X button
    except KeyboardInterrupt:
        pass
    finally:
        ctl.release_all()
        cam.close()
        landmarker.close()


if __name__ == "__main__":
    try:
        main()
    except BaseException as err:
        if getattr(sys, "frozen", False) and getattr(err, "code", err):  # airpinch.exe: keep the window open so the error can be read
            print(err, file=sys.stderr)
            input("Press Enter to close.")
            sys.exit(1)
        raise
