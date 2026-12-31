"""Reads hands from camera pictures with MediaPipe, and finds the mouth when a sign needs it."""

import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Self

import mediapipe as mp
import numpy as np

from gesture_control.hand_shapes import Mouth, Point

vision = mp.tasks.vision

# The face model returns six points per face. This one is the middle of the mouth.
MOUTH_POINT = 3


class MediaPipeError(RuntimeError):
    """MediaPipe couldn't start on this PC."""


@dataclass(frozen=True)
class HandReading:
    """What MediaPipe found in one picture. There are no points when no hand is in view."""

    number: int  # counts up by one for each picture that was read
    delay_ms: int  # time from sending the picture to getting this answer
    label: str = ""  # MediaPipe's name for the sign, or "None" if it doesn't know it
    score: float = 0.0
    points: tuple[Point, ...] = ()  # position in the picture, 0 to 1
    world_points: tuple[Point, ...] = ()  # real size in metres, for measuring joint angles


class HandRecognizer:
    """Reads one hand in the background, so the camera never has to wait."""

    def __init__(self, model_path: Path) -> None:
        self._lock = threading.Lock()
        self._latest: HandReading | None = None
        self._last_ms = 0
        options = vision.GestureRecognizerOptions(
            base_options=_base_options(model_path),
            running_mode=vision.RunningMode.LIVE_STREAM,
            num_hands=1,
            result_callback=self._store_result,
        )
        self._recognizer = _start(vision.GestureRecognizer, options)

    def submit(self, picture_rgb: np.ndarray) -> None:
        """Send a picture to be read. MediaPipe skips some when it can't keep up."""
        # MediaPipe refuses a time that isn't later than the one before it.
        self._last_ms = max(self._last_ms + 1, _now_ms())
        self._recognizer.recognize_async(_to_image(picture_rgb), self._last_ms)

    def latest(self) -> HandReading | None:
        """Return the newest reading, or None before the first one arrives."""
        with self._lock:
            return self._latest

    def close(self) -> None:
        self._recognizer.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _store_result(self, result: Any, _image: mp.Image, timestamp_ms: int) -> None:
        """Save a result. MediaPipe calls this from its own thread."""
        sign = result.gestures[0][0] if result.gestures else None
        with self._lock:
            self._latest = HandReading(
                number=self._latest.number + 1 if self._latest else 1,
                delay_ms=_now_ms() - timestamp_ms,
                label=sign.category_name if sign else "",
                score=sign.score if sign else 0.0,
                points=_to_points(result.hand_landmarks),
                world_points=_to_points(result.hand_world_landmarks),
            )


class MouthFinder:
    """Finds the mouth with a small face model. Only the finger-on-lips sign uses it."""

    def __init__(self, model_path: Path) -> None:
        options = vision.FaceDetectorOptions(base_options=_base_options(model_path))
        self._detector = _start(vision.FaceDetector, options)

    def find(self, picture_rgb: np.ndarray) -> Mouth | None:
        """Return the mouth of the biggest face, or None if there is no face."""
        faces = self._detector.detect(_to_image(picture_rgb)).detections
        if not faces:
            return None
        face = max(faces, key=lambda found: found.bounding_box.width)
        mouth = face.keypoints[MOUTH_POINT]
        return Mouth(mouth.x, mouth.y, face.bounding_box.width / picture_rgb.shape[1])

    def close(self) -> None:
        self._detector.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


def _base_options(model_path: Path) -> Any:
    # Sending the file's contents avoids trouble with unusual characters in folder names.
    return mp.tasks.BaseOptions(model_asset_buffer=model_path.read_bytes())


def _start(task: Any, options: Any) -> Any:
    """Create a MediaPipe task. Its DLL is loaded here, so this is where a blocked DLL fails."""
    try:
        return task.create_from_options(options)
    except (OSError, RuntimeError, ValueError) as error:
        raise MediaPipeError(
            f"MediaPipe couldn't start: {error}\n"
            "Windows may be blocking it. Check whether Smart App Control is on, under\n"
            "Windows Security > App & browser control."
        ) from error


def _to_image(picture_rgb: np.ndarray) -> mp.Image:
    return mp.Image(image_format=mp.ImageFormat.SRGB, data=picture_rgb)


def _to_points(hands: list[Any]) -> tuple[Point, ...]:
    return tuple(Point(p.x, p.y, p.z) for p in hands[0]) if hands else ()


def _now_ms() -> int:
    # Not time.monotonic: on Windows it only moves every 16 ms in Python 3.12.
    return time.perf_counter_ns() // 1_000_000
