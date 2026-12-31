"""Works out hand signs from the 21 hand points.

This is plain maths with no camera or MediaPipe code, so it can be tested on its own.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import NamedTuple

# MediaPipe's numbers for the points we use.
WRIST = 0
INDEX_MIDDLE_JOINT = 6
INDEX_TIP = 8
# Middle joint and tip of the middle, ring and little fingers.
OTHER_FINGERS = ((10, 12), (14, 16), (18, 20))

# How close the finger must be to the mouth, measured in face widths.
LIPS_LIMIT = 0.22


class Point(NamedTuple):
    x: float
    y: float
    z: float = 0.0


@dataclass(frozen=True)
class Mouth:
    """Where the mouth is in the picture, and how wide the face is. All values are 0 to 1."""

    x: float
    y: float
    face_width: float


def finger_to_mouth(points: Sequence[Point], mouth: Mouth, height_ratio: float) -> float:
    """Return the gap between the index finger and the mouth, in face widths.

    Measuring in face widths gives the same answer whether you sit near or far.
    height_ratio is the picture's height divided by its width.
    """
    tip, joint = points[INDEX_TIP], points[INDEX_MIDDLE_JOINT]
    # A finger on the lips covers them, so measure to the whole finger and not just its tip.
    gap = _distance_to_line(
        (mouth.x, mouth.y * height_ratio),
        (tip.x, tip.y * height_ratio),
        (joint.x, joint.y * height_ratio),
    )
    return gap / mouth.face_width


def finger_on_lips(points: Sequence[Point], mouth: Mouth, height_ratio: float) -> bool:
    """Return True for the "shh" sign: only the index finger points up, across the lips."""
    return (
        index_points_up(points, height_ratio)
        and other_fingers_folded(points, height_ratio)
        and finger_to_mouth(points, mouth, height_ratio) <= LIPS_LIMIT
    )


def index_points_up(points: Sequence[Point], height_ratio: float) -> bool:
    """Return True if the index finger is closer to upright than to sideways."""
    tip, joint = points[INDEX_TIP], points[INDEX_MIDDLE_JOINT]
    return (joint.y - tip.y) * height_ratio > abs(tip.x - joint.x)


def other_fingers_folded(points: Sequence[Point], height_ratio: float) -> bool:
    """Return True if the middle, ring and little fingers are folded into the palm."""
    # Folding a finger brings its tip closer to the wrist than its middle joint is.
    # Unlike comparing heights, this still works when the hand is tilted.
    wrist = points[WRIST]
    return all(
        _distance(points[tip], wrist, height_ratio) < _distance(points[joint], wrist, height_ratio)
        for joint, tip in OTHER_FINGERS
    )


def _distance(a: Point, b: Point, height_ratio: float) -> float:
    return math.hypot(a.x - b.x, (a.y - b.y) * height_ratio)


def _distance_to_line(
    point: tuple[float, float], start: tuple[float, float], end: tuple[float, float]
) -> float:
    """Return the shortest distance from a point to the line between start and end."""
    line_x, line_y = end[0] - start[0], end[1] - start[1]
    length_squared = line_x**2 + line_y**2
    if length_squared == 0:
        return math.dist(point, start)
    along = ((point[0] - start[0]) * line_x + (point[1] - start[1]) * line_y) / length_squared
    along = max(0.0, min(1.0, along))
    return math.dist(point, (start[0] + along * line_x, start[1] + along * line_y))
