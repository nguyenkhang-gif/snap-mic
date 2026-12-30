# Hand Scroll

[Tiếng Việt](README.vi.md)

A macOS app that lets you scroll, send shortcuts and toggle the Claude Desktop mic with hand gestures.
Everything runs on your Mac; the camera feed never leaves it.

## Gestures

| Gesture | What happens |
|---|---|
| **L shape**: thumb sideways, index pointing up / down, other three folded | Scrolls under the mouse pointer (scrolling hand) |
| ✌️ Two fingers | Your mapped action (default, right hand: toggle mic) |
| Three fingers (index, middle, ring) | Your mapped action |
| 🖐 Open palm, thumb out | Your mapped action |
| 🤘 Index + little finger | Your mapped action |
| 👍 Thumbs up | Your mapped action |
| Finger snap | Toggle mic (see [Snap Mic](../README.md)) |
| Say "submit" at the end of a sentence | Send |

Each hand has its own mapping, so there are 10 slots. Hold a gesture for 0.3 s to run it once;
lower it for 0.5 s before it can run again.

**Actions:** toggle mic, Enter, Escape, Space, Copy, Paste, Undo, Mission Control, desktop left / right.
Except "toggle mic", they are sent to whichever app is in front, so map Enter with care.

## Install

You need macOS, Apple's Command Line Tools (`xcode-select --install`) and Python 3.
The mic features also need the Claude Desktop app.
Tested only on a MacBook M2 with macOS 27 and Python 3.13.

```bash
git clone https://github.com/nguyenkhang-gif/snap-mic.git
cd snap-mic/handscroll
./run.sh start
```

The first run creates `.venv`, installs the libraries and builds `Hand Scroll.app`. Then give **Hand Scroll** permission:

1. **Camera** and **Microphone**: click Allow when macOS asks.
2. **Accessibility**: System Settings → Privacy & Security → Accessibility, enable Hand Scroll.
3. `./run.sh stop && ./run.sh start`

The app is ad-hoc signed, so after **rebuilding** or moving the folder you have to grant access again:
`tccutil reset Accessibility local.khang.handscroll`, then enable it again.

## Use

- Settings and preview: menu bar or Dock icon (also at http://127.0.0.1:8801). Saved in `config.json`.
- Quitting (⌘Q) stops the camera and snap detection. Closing the window keeps the app running.
- Commands: `./run.sh start | stop | build | log | selftest | mediapipe`

## Detection engine

The default is Apple's Vision framework. MediaPipe is optional (`./run.sh mediapipe`).
In a test on 2026-12-30, telling a real pinch from two overlapping fingers scored 68% with Vision and 62% with MediaPipe,
and MediaPipe used about 4.6x the CPU. See `compare.py`.
