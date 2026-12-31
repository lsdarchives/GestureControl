# Gesture Control

Control your Windows PC with hand signs and a webcam. Pause YouTube, change the volume, and open or close apps without touching the keyboard. Built with Python, MediaPipe and OpenCV.

**Status:** v1 is built and is now being tested with a real webcam on the `v1` branch.

## Hand signs

**Video and sound**

| Sign | Action |
|---|---|
| ✋ Hold up your palm, like "stop" | Pause. Show it again to play |
| 👉 👈 Point right or left | Skip forward or back 10 seconds, repeating while you hold it |
| 👍 👎 Thumb up or down | Volume up or down, repeating while you hold it |
| 🤫 Finger on your lips | Mute. Do it again to unmute |

**Apps**

| Sign | Action |
|---|---|
| ✊ → 🖐 Open your hand | Opens the app menu. Move your fingertips over an app and keep them there for a second |
| 🖐 → ✊ Close your hand and hold for 2 seconds | Closes the app in front, or only the current tab in a browser |
| 🤙 Phone sign | WhatsApp |
| 🤘 Rock sign | FL Studio 2026 |
| ✌️ V sign | VS Code |

An app that is already open comes to the front instead of opening twice. You can change every sign except opening and closing your hand.

## Try it

You need Windows, a webcam and [uv](https://docs.astral.sh/uv/getting-started/installation/), which also installs the right Python version.

```powershell
git clone --branch v1 https://github.com/lsdarchives/GestureControl.git
cd GestureControl
uv sync
uv run gesture-control --dry-run
```

`--dry-run` shows what each sign would do without doing it. When you're happy with it, start the app for real:

```powershell
uv run gesture-control
```

The first run asks for your permission (see [Privacy](#privacy)) and downloads two small models, about 9 MB together. A small preview window then stays on top of your other windows. Click it to use these keys:

| Key | What it does |
|---|---|
| `P` | Pause or resume gesture control |
| `H` | Show the list of signs |
| `Q` | Quit |

If something doesn't work, `uv run python tools/check_setup.py` checks your webcam, MediaPipe and the speed in under a minute.

## Settings

Signs, apps and hold times are in [`config.toml`](src/gesture_control/config.toml). To add an app to the menu, use its name from the Start menu:

```toml
[[apps]]
name = "Spotify"
```

To open it with a sign, change that sign's line in the `[signs]` part:

```toml
rock = "open Spotify"
```

Restart the app to use your changes. If there is a mistake in the file, the app tells you what to fix.

## How it avoids accidents

- A sign only counts after you hold it for about half a second.
- Closing only starts if your open palm came first, so resting your chin on your fist does nothing.
- Before closing, a two-second countdown names the app. Opening or lowering your hand cancels it.
- Apps are asked to close the normal way, so they can still offer to save your work.
- If another window comes to the front during the countdown, nothing closes.
- It never closes the desktop, the taskbar, its own preview or the window it was started from.

## Privacy

Your webcam pictures stay on your PC and are never saved. MediaPipe, the Google library that finds your hand, does send Google data about its performance and how it is used ([privacy policy](https://policies.google.com/privacy)). The app can't turn this off, so it asks for your permission before MediaPipe first starts.

## Accuracy

Not measured yet. The results of the webcam test will go here. To measure it with your own hand, which takes about a minute, run:

```powershell
uv run python tools/measure_accuracy.py
```

## Known limits

- It only runs on Windows, and follows one hand at a time.
- Windows' Smart App Control blocks MediaPipe where it is switched on.
- The video signs control whatever is playing in the browser, because Windows doesn't say which website it is.
- YouTube only comes to the front if its tab is the one in view. Otherwise it opens in a new tab.
- Windows doesn't let it close apps that run as administrator.
- A webcam sends fewer pictures in dim light, which makes the app slower to react.

## How it works

```mermaid
flowchart LR
    A[Webcam] --> B[MediaPipe finds<br>21 hand points]
    B --> C[Which sign is it?]
    C --> D[Holds, movements<br>and countdown]
    D --> E[Action in Windows]
```

| Part | Job |
|---|---|
| [`camera.py`](src/gesture_control/camera.py) | Reads the webcam in the background and keeps only the newest picture |
| [`recognizer.py`](src/gesture_control/recognizer.py) | Runs MediaPipe's hand and face models |
| [`hand_shapes.py`](src/gesture_control/hand_shapes.py) | Works out the sign, including the ones MediaPipe doesn't know, from finger angles |
| [`engine.py`](src/gesture_control/engine.py), [`menu.py`](src/gesture_control/menu.py) | Decide when a sign counts. They use no camera or Windows code, so the tests run them with a fake clock |
| [`actions/`](src/gesture_control/actions) | Control the video, volume and apps on a separate thread, so the camera never freezes |
| [`overlay.py`](src/gesture_control/overlay.py), [`preview.py`](src/gesture_control/preview.py) | Draw and place the preview window |

To run the tests and the style check:

```powershell
uv run pytest
uv run ruff check .
```

## Versions

Each version has its own branch, with one commit per step.

| Branch | Adds | Status |
|---|---|---|
| `v1` | Hand signs for YouTube, volume and apps | In testing |
| `v2` | Hand mouse and floating keyboard | Planned |
| `v3` | WhatsApp control | Planned |
| `v4` | Training your own signs | Planned |
| `v5` | System tray app and installer | Planned |

## Licence

[MIT](LICENSE)
