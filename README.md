# Snap Mic

[Tiếng Việt](README.vi.md)

> Want hand gestures through the camera too (scrolling, shortcuts, settings UI)? See [Hand Scroll](handscroll/README.md).

Control the Claude Desktop (Code tab) microphone with your hands. macOS only, everything runs on your Mac.

| You do | What happens |
|---|---|
| Snap your fingers once | Toggle mic (Cmd+D) |
| Say "submit" at the end of a sentence (may be followed by okay / ok), then pause about 1 s | Stops the mic if recording, then presses Enter |
| Clap (not reliably detected yet) | Same as above |
| Hand gesture on camera (`handscroll/` app, two fingers by default) | Toggle mic |

## Install

You need macOS 14.2 or later (tested only on macOS 27, Apple Silicon), the Claude Desktop app and Apple's command line tools.

```bash
xcode-select --install   # skip if you already have Xcode
git clone https://github.com/nguyenkhang-gif/snap-mic.git
cd snap-mic
sh snapmic.sh start
```

The first time, macOS asks for **Microphone** and **Accessibility** access for your terminal app. Enable both in
System Settings → Privacy & Security, then run the command again. Claude's dictation shortcut must be the default (Cmd+D).

This tool presses keys in the Claude app, so read `snapmic.swift` before running it.

## Commands

```bash
./snapmic.sh start     # compile if needed, then run in the background (no Dock icon)
./snapmic.sh stop
./snapmic.sh dry-run   # only print what it hears
./snapmic.sh status    # permissions, Claude's mic state, cursor
```

Background log: `snapmic.log` (never contains what is in the input box). The orange mic dot in the menu bar comes from macOS.

Snapping while another app is in front brings Claude forward and starts the mic (change the target with `focusBundle`).

The mic stays open while you have used the keyboard or mouse in the last 3 minutes. After being away,
touch the mouse before snapping.

Safety: keys are pressed only while Claude is in front; Enter is pressed only if Claude recorded in the last 30 s
and the cursor is in the input box.

Too sensitive or not enough: tune `minPeak`, `minConfidence`, `cooldown`, `submitPause` at the top of `snapmic.swift`.
The tool restarts itself when you change microphones.
