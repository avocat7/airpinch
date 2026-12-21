<p align="center">
  <img src="assets/banner.png" alt="airpinch: control your computer with your hand in the air" width="100%">
</p>

<p align="center">
  <a href="https://github.com/avocat7/airpinch/actions/workflows/tests.yml"><img src="https://github.com/avocat7/airpinch/actions/workflows/tests.yml/badge.svg" alt="tests"></a>
  <img src="https://img.shields.io/badge/python-3.9%E2%80%933.12-blue" alt="Python 3.9–3.12">
  <img src="https://img.shields.io/badge/platform-macOS%20%7C%20Linux-lightgrey" alt="macOS | Linux">
  <a href="LICENSE"><img src="https://img.shields.io/github/license/avocat7/airpinch" alt="MIT license"></a>
</p>

**Control your computer with your hand in the air: just a webcam, no extra hardware.**

Point with your index finger to move the cursor, pinch to click, pinch and move to scroll. It runs on macOS and Linux (X11 and Wayland), entirely on your machine: frames from the camera never leave it.

- 🤏 **Native-feeling gestures:** click, double click, scroll, right click, drag, back/forward, desktops, zoom
- 🎯 **Precise:** the cursor holds still while you pinch, so you can hit small buttons
- 🧈 **Smooth:** jitter filtering plus 120 Hz cursor gliding between camera frames
- 🔒 **Private:** no network, no account, no telemetry; about 500 lines of Python you can read in one sitting

![The preview window in each gesture state](assets/gestures.png)

## Quick start

You need Python **3.9–3.12** (MediaPipe has no wheels for newer versions yet) and a webcam.

### macOS

```bash
git clone https://github.com/avocat7/airpinch && cd airpinch
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python airpinch.py
```

The first time, macOS asks to give your terminal **Camera** access. Also turn it on under **System Settings → Privacy & Security → Accessibility** for your terminal, or the cursor will not move.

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

| Gesture | Action |
|---|---|
| ☝️ Index finger up (middle may be up too) | move the cursor |
| 🤏 Thumb + index pinch | left click; twice = double click, three times = triple |
| 🤏 Thumb + index pinch and move | scroll: the page follows your fingers. Release, move back, pinch again to keep going |
| Thumb + middle pinch | right click |
| Thumb + middle pinch and move | select / drag (left button held) |
| Three fingers up, swipe | right = Back, left = Forward |
| 🖐 Open palm, quick swipe | left/right = switch desktop, up = Mission Control, down = app windows |
| ✊ Fist or hand down | nothing, rest |
| Both hands, index fingers up, spread / bring together | zoom in / out |
| 🖐🖐 Both palms open for 1 s | pause / resume |

On Linux, zoom is Ctrl+/Ctrl−, Back/Forward is Alt+←/→, desktops are Ctrl+Alt+←/→, palm up presses Super, and there is no palm-down swipe.

## Options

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

Webcam → [MediaPipe Hand Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker) (21 points per hand) → a small gesture state machine → native mouse events (Quartz on macOS, `/dev/uinput` on Linux). A One Euro filter removes jitter without adding lag to fast moves. Recognition takes ~5 ms a frame on an Apple M4.

| File | What |
|---|---|
| [airpinch.py](airpinch.py) | camera, gesture recognition, cursor |
| [out_mac.py](out_mac.py) / [out_linux.py](out_linux.py) | mouse, scroll and keyboard events per platform |
| [test_airpinch.py](test_airpinch.py) | tests: `.venv/bin/pip install pytest && .venv/bin/python -m pytest -q` |

## Privacy

airpinch makes no network requests. Camera frames are processed in memory and never saved, unless you pass `--log`, which writes only the recognised gesture per frame (text, no images).

## Troubleshooting

- **The cursor does not move (macOS):** give your terminal Accessibility access, then restart the terminal.
- **"Cannot open camera":** allow Camera access for the terminal, or try `--camera 1` if you have several cameras.
- **`pip install` fails on mediapipe:** check `python --version`; it must be 3.9–3.12.
- **Gestures misfire:** run with the preview (the default) and watch the status pill and the `pinch` values, then see [Tuning](#tuning).

Found a bug or have an idea? [Open an issue](https://github.com/avocat7/airpinch/issues). Pull requests are welcome; run the tests first.

## License

[MIT](LICENSE). The bundled `hand_landmarker.task` model is by Google, from [MediaPipe](https://github.com/google-ai-edge/mediapipe), under the Apache License 2.0.
