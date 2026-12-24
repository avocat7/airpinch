<p align="center">
  <img src="assets/banner.svg" alt="airpinch: your webcam is now a trackpad. Point to move, pinch to click, pinch and pull to scroll." width="100%">
</p>

<p align="center">
  <a href="https://github.com/avocat7/airpinch/actions/workflows/tests.yml"><img src="https://github.com/avocat7/airpinch/actions/workflows/tests.yml/badge.svg" alt="tests"></a>
  <img src="https://img.shields.io/badge/python-3.9%E2%80%933.12-blue" alt="Python 3.9–3.12">
  <img src="https://img.shields.io/badge/platform-macOS%20%7C%20Windows%20%7C%20Linux-lightgrey" alt="macOS | Windows | Linux">
  <a href="LICENSE"><img src="https://img.shields.io/github/license/avocat7/airpinch" alt="MIT license"></a>
</p>

Lean back, raise a hand, and use your computer from across the desk. airpinch turns the webcam you already have into a trackpad: point to move the cursor, pinch to click, pinch and pull to scroll the page like a sheet of paper.

Handy when your hands are covered in flour and the recipe is on screen, when you're eating and reading, when you present without a clicker. Or just to show your friends.

It's about 500 lines of Python for macOS, Windows and Linux. Nothing goes over the network, so you can read all of it before you run it.

## Quick start

You need Python **3.9–3.12** (MediaPipe has no wheels for newer versions yet) and a webcam.

### macOS

```bash
git clone https://github.com/avocat7/airpinch && cd airpinch
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python airpinch.py
```

The first time, macOS asks to give your terminal **Camera** access. Also turn it on under **System Settings → Privacy & Security → Accessibility** for your terminal, or the cursor will not move.

### Windows

Windows 10 or 11, 64-bit. In PowerShell, with [Python 3.12](https://www.python.org/downloads/) and [Git](https://git-scm.com/download/win) installed:

```powershell
git clone https://github.com/avocat7/airpinch; cd airpinch
py -3.12 -m venv .venv; .venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python airpinch.py
```

Without Python: open the latest green run under [Actions](https://github.com/avocat7/airpinch/actions/workflows/tests.yml) (you need to be signed in to GitHub), download **airpinch-windows** from its Artifacts, unzip it and start `airpinch.exe`. The app is not signed, so SmartScreen may ask first: **More info → Run anyway**.

### Linux

```bash
sudo apt install python3-venv python3-dev gcc        # Fedora: sudo dnf install python3-devel gcc
git clone https://github.com/avocat7/airpinch && cd airpinch
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
sudo modprobe uinput && sudo setfacl -m u:$USER:rw /dev/uinput   # virtual mouse; lasts until reboot
.venv/bin/python airpinch.py
```

If `import cv2` complains about `libGL.so.1`, run `sudo apt install libgl1 libglib2.0-0`. If the camera does not open, add yourself to the `video` group or try `--camera 1`.

Quit with `q` in the preview window or Ctrl+C.

## Gestures

Keep your index finger up, the way you'd point at something.

| Do this | It does |
|---|---|
| Move your hand | moves the cursor |
| Touch thumb to index, let go | click (twice: double click) |
| Touch thumb to index and pull | scroll; let go, move back, pinch again to keep going |
| Touch thumb to middle finger, let go | right click |
| Touch thumb to middle finger and move | drag, select text |
| Three fingers up, swipe | right = Back, left = Forward |
| Open palm, swipe left / right | switch desktops |
| Open palm, swipe up / down | Mission Control / app windows |
| Both index fingers up, spread or bring together | zoom in / out |
| Both palms open for a second | pause / resume |
| Fist or hand down | nothing, your hand rests |

On Windows, zoom is Ctrl+/Ctrl−, Back/Forward is Alt+←/→, desktops are Ctrl+Win+←/→, a palm swipe up opens Task View (Win+Tab) and down shows the desktop (Win+D).

On Linux, zoom is Ctrl+/Ctrl−, Back/Forward is Alt+←/→, desktops are Ctrl+Alt+←/→, a palm swipe up presses Super, and there is no palm swipe down.

## Options

On Windows, write `.venv\Scripts\python` instead of `.venv/bin/python`.

```bash
.venv/bin/python airpinch.py --no-preview     # no camera window, lower CPU
.venv/bin/python airpinch.py --display 0      # main screen only (default: the cursor spans all monitors)
.venv/bin/python airpinch.py --camera 1       # another camera
.venv/bin/python airpinch.py --log log.txt    # record how every frame was read, to tune or report a bug
```

## Why it feels the way it does

- **A click fires when you release the pinch**, not when your fingers meet. Closing your hand into a fist is never a click, and while you hold a pinch you can still decide whether to scroll or drag.
- **The cursor follows your index knuckle**, not the fingertip. The tip bends when you pinch, the knuckle stays put, so clicks land on small buttons. The cursor also freezes while your thumb closes in.
- **No jump after a pinch.** When you release a scroll or a click, the cursor carries on from where it stopped instead of leaping to where your hand now is, like lifting a mouse. It drifts back under your hand gradually as you move.
- **The cursor glides.** The camera delivers ~30 frames a second; the cursor is updated 120 times a second and eased between frames.
- **Index and middle are never confused.** If both are near the thumb, nothing happens until one is clearly closer. A thumb resting on a curled middle finger is not a pinch.

## Tuning

Every threshold is a constant at the top of [airpinch.py](airpinch.py). The preview window shows the current mode and `pinch i 0.xx m 0.xx`, the thumb's distance to the index and middle fingertips.

| Problem | Change |
|---|---|
| Clicks do not register / clicks by themselves | raise / lower `PINCH_DOWN` (default 0.30) |
| Hard to reach the screen edges | shrink `BOX` (the grey frame in the preview is the whole screen) |
| Cursor jittery / laggy | `OneEuro(min_cutoff, beta)` in `Controller`: lower `min_cutoff` = calmer, higher `beta` = snappier |
| A click turns into a scroll or drag | raise `DRAG_MOVE` |
| Right click fires instead of a left click / right click hard to trigger | raise / lower `PINCH_MARGIN` |
| Cursor smooth but behind | lower `GLIDE_TAU`; `GLIDE_HZ = 0` turns gliding off |
| Scroll too slow or fast / wrong direction | `SCROLL_GAIN`; negative reverses it |
| Cursor drifts sideways after a scroll / stays off from the hand too long | raise / lower `RECENTER` |

## How it works

Webcam → [MediaPipe Hand Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker) (21 points per hand) → a small gesture state machine → native mouse events (Quartz on macOS, `SendInput` on Windows, `/dev/uinput` on Linux). A One Euro filter removes jitter without adding lag to fast moves. Recognition takes ~5 ms a frame on an Apple M4.

| File | What |
|---|---|
| [airpinch.py](airpinch.py) | camera, gesture recognition, cursor |
| [out_mac.py](out_mac.py) / [out_win.py](out_win.py) / [out_linux.py](out_linux.py) | mouse, scroll and keyboard events per platform |
| [test_airpinch.py](test_airpinch.py), [test_out_win.py](test_out_win.py) (Windows; moves your cursor) | tests: `.venv/bin/pip install pytest && .venv/bin/python -m pytest -q` |

## Privacy

airpinch makes no network requests. Camera frames are processed in memory and never saved, unless you pass `--log`, which writes only the recognised gesture per frame (text, no images).

## Troubleshooting

- **The cursor does not move (macOS):** give your terminal Accessibility access, then restart the terminal.
- **Clicks do nothing in some windows (Windows):** those programs run as administrator (Task Manager, installers). Start airpinch from an administrator terminal to control them.
- **`DLL load failed` (Windows):** install the [Visual C++ Redistributable](https://aka.ms/vs/17/release/vc_redist.x64.exe).
- **"Cannot open camera":** allow Camera access for the terminal (on Windows: Settings → Privacy & security → Camera → let desktop apps access your camera), close other apps that use it, or try `--camera 1` if you have several cameras.
- **`pip install` fails on mediapipe:** check `python --version`; it must be 3.9–3.12.
- **Gestures misfire:** run with the preview (the default) and watch the status pill and the `pinch` values, then see [Tuning](#tuning).

Found a bug or have an idea? [Open an issue](https://github.com/avocat7/airpinch/issues). Pull requests are welcome; run the tests first.

## License

[MIT](LICENSE). The bundled `hand_landmarker.task` model is by Google, from [MediaPipe](https://github.com/google-ai-edge/mediapipe), under the Apache License 2.0.
