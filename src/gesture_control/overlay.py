"""Draws the preview window. Labels are plain text, because OpenCV can't draw emoji."""

from collections.abc import Sequence
from dataclasses import dataclass

import cv2
import mediapipe as mp
import numpy as np

from gesture_control.hand_shapes import Point

WIDTH = 400
BAR_HEIGHT = 44

WHITE = (255, 255, 255)
GREY = (185, 185, 185)
DARK = (32, 28, 26)
GREEN = (120, 210, 90)

_FONT = cv2.FONT_HERSHEY_SIMPLEX
_HAND_LINES = [
    (line.start, line.end) for line in mp.tasks.vision.HandLandmarksConnections.HAND_CONNECTIONS
]


@dataclass(frozen=True)
class View:
    """Everything the preview shows for one picture."""

    points: Sequence[Point] = ()
    frames_per_second: float = 0.0


def draw(picture: np.ndarray, view: View) -> np.ndarray:
    """Return a new picture for the preview window. The camera's picture isn't changed."""
    height = round(WIDTH * picture.shape[0] / picture.shape[1])
    canvas = cv2.resize(picture, (WIDTH, height), interpolation=cv2.INTER_AREA)
    _draw_hand(canvas, view.points)
    _draw_bar(canvas, view)
    return canvas


def _draw_hand(canvas: np.ndarray, points: Sequence[Point]) -> None:
    height, width = canvas.shape[:2]
    spots = [(round(point.x * width), round(point.y * height)) for point in points]
    if not spots:
        return
    for start, end in _HAND_LINES:
        cv2.line(canvas, spots[start], spots[end], GREEN, 2, cv2.LINE_AA)
    for spot in spots:
        cv2.circle(canvas, spot, 3, WHITE, -1, cv2.LINE_AA)


def _draw_bar(canvas: np.ndarray, view: View) -> None:
    height, width = canvas.shape[:2]
    _shade(canvas, 0, height - BAR_HEIGHT, width, height)
    status = "Hand found" if view.points else "No hand"
    _text(canvas, status, (12, height - 16), 0.55, WHITE)
    _text_right(canvas, f"{view.frames_per_second:.0f} fps", height - 16, 0.42, GREY)


def _shade(canvas: np.ndarray, left: int, top: int, right: int, bottom: int) -> None:
    """Darken part of the picture, so text on it is easy to read."""
    area = canvas[top:bottom, left:right]
    area[:] = cv2.addWeighted(area, 0.25, np.full_like(area, DARK), 0.75, 0)


def _text(
    canvas: np.ndarray, text: str, place: tuple[int, int], size: float, colour: tuple[int, ...]
) -> None:
    cv2.putText(canvas, text, place, _FONT, size, colour, 1, cv2.LINE_AA)


def _text_right(
    canvas: np.ndarray, text: str, y: int, size: float, colour: tuple[int, ...]
) -> None:
    width = cv2.getTextSize(text, _FONT, size, 1)[0][0]
    _text(canvas, text, (canvas.shape[1] - width - 12, y), size, colour)
