"""Draws the preview window. Labels are plain text, because OpenCV can't draw emoji."""

from collections.abc import Sequence
from dataclasses import dataclass

import cv2
import mediapipe as mp
import numpy as np

from gesture_control.hand_shapes import Point, Sign

WIDTH = 400
BAR_HEIGHT = 44

WHITE = (255, 255, 255)
GREY = (185, 185, 185)
DARK = (32, 28, 26)
GREEN = (120, 210, 90)
RED = (80, 80, 235)
AMBER = (70, 180, 250)

_FONT = cv2.FONT_HERSHEY_SIMPLEX
_HAND_LINES = [
    (line.start, line.end) for line in mp.tasks.vision.HandLandmarksConnections.HAND_CONNECTIONS
]


@dataclass(frozen=True)
class View:
    """Everything the preview shows for one picture."""

    points: Sequence[Point] = ()
    sign: Sign | None = None  # None when no hand is in view
    frames_per_second: float = 0.0
    progress: float = 0.0  # how far the current hold is, 0 to 1
    closing: bool = False
    message: str = ""  # what happened last
    paused: bool = False
    help: Sequence[tuple[str, str]] = ()  # signs and what they do, while the list is open


def draw(picture: np.ndarray, view: View) -> np.ndarray:
    """Return a new picture for the preview window. The camera's picture isn't changed."""
    height = round(WIDTH * picture.shape[0] / picture.shape[1])
    canvas = cv2.resize(picture, (WIDTH, height), interpolation=cv2.INTER_AREA)
    _draw_hand(canvas, view.points)
    if view.help:
        _draw_help(canvas, view.help)
    _draw_bar(canvas, view)
    return canvas


def sign_name(sign: Sign | None) -> str:
    """Return a sign's name for people, such as "Point right"."""
    if sign is None:
        return "No hand"
    if sign is Sign.UNKNOWN:
        return "Hand found"
    return sign.value.replace("_", " ").capitalize()


def _draw_hand(canvas: np.ndarray, points: Sequence[Point]) -> None:
    height, width = canvas.shape[:2]
    spots = [(round(point.x * width), round(point.y * height)) for point in points]
    if not spots:
        return
    for start, end in _HAND_LINES:
        cv2.line(canvas, spots[start], spots[end], GREEN, 2, cv2.LINE_AA)
    for spot in spots:
        cv2.circle(canvas, spot, 3, WHITE, -1, cv2.LINE_AA)


def _draw_help(canvas: np.ndarray, lines: Sequence[tuple[str, str]]) -> None:
    height, width = canvas.shape[:2]
    _shade(canvas, 0, 0, width, height - BAR_HEIGHT)
    for number, (sign, action) in enumerate(lines):
        y = 22 + 21 * number
        _text(canvas, sign, (12, y), 0.42, WHITE)
        _text(canvas, action, (width // 2 - 30, y), 0.42, GREY)


def _draw_bar(canvas: np.ndarray, view: View) -> None:
    height, width = canvas.shape[:2]
    top = height - BAR_HEIGHT
    _shade(canvas, 0, top, width, height)
    if view.paused:
        _text(canvas, "Paused - press P to go on", (12, height - 16), 0.55, AMBER)
    else:
        _text(canvas, sign_name(view.sign), (12, height - 16), 0.55, WHITE)
    _text_right(canvas, f"{view.frames_per_second:.0f} fps", height - 16, 0.42, GREY)
    if view.progress > 0:
        colour = RED if view.closing else GREEN
        cv2.rectangle(canvas, (0, top - 4), (round(width * view.progress), top), colour, -1)
    if view.message and not view.help:
        _shade(canvas, 0, 0, width, 30)
        _text(canvas, view.message, (12, 20), 0.45, WHITE)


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
