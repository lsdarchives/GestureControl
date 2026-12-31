# Project instructions

## Overview
Gesture Control turns hand signs seen by a webcam into Windows actions: YouTube playback, volume, and opening and closing apps. Windows only.

## Stack
Python 3.12 (managed by uv), MediaPipe Tasks 1.5.0, OpenCV, PyWinRT, pywin32 and psutil. Tests use pytest. Ruff lints and formats.

## Commands
- Install: `uv sync`
- Run: `uv run gesture-control`
- Build: `uv build`
- Test: `uv run pytest`
- Lint: `uv run ruff check .`

## Conventions
- Code style: `uv run ruff format .`, type hints on functions, and short comments that explain why rather than what.
- Branches: one per version (`v1`, `v2`, ...), started from `main`.
- Commits: one per step, such as `v1 step 3: add hand tracking window`. Fixes between steps: `v1 fix: ...`.
- Keep the camera, the gesture logic and the Windows actions apart. `hand_shapes.py` and `engine.py` must not import OpenCV, MediaPipe or Windows packages, so they can be tested without a camera.

## Don't
- Don't touch: `models/` (downloaded on first run), or `uv.lock` by hand
- Never commit secrets or .env files
- Don't add `opencv-python`. MediaPipe installs `opencv-contrib-python`, and both provide `cv2`.
- Don't use `mp.solutions`. It no longer exists in MediaPipe 1.x.
- Don't save or upload webcam images.
- Don't track more than one hand. MediaPipe can crash with several: https://github.com/google-ai-edge/mediapipe/issues/6396
