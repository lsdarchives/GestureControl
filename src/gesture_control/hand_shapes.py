"""Works out hand signs from the 21 hand points.

This is plain maths with no camera or MediaPipe code, so it can be tested on its own.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import NamedTuple

# MediaPipe's numbers for the points we use.
WRIST = 0
THUMB_KNUCKLE, THUMB_JOINT, THUMB_TIP = 2, 3, 4
INDEX_KNUCKLE = 5
INDEX_MIDDLE_JOINT = 6
INDEX_TIP = 8
MIDDLE_KNUCKLE = 9
# Middle joint and tip of the middle, ring and little fingers.
OTHER_FINGERS = ((10, 12), (14, 16), (18, 20))

# How close the finger must be to the mouth, measured in face widths.
LIPS_LIMIT = 0.22

# Knuckle, middle joint and tip of the index, middle, ring and little fingers.
FINGERS = ((5, 6, 8), (9, 10, 12), (13, 14, 16), (17, 18, 20))
# On MediaPipe's sample photos, straight fingers measure 140 to 169 degrees at the middle joint
# and folded ones 27 to 99. Anything in between counts as neither.
STRAIGHT_ANGLE = 140
FOLDED_ANGLE = 110
# A thumb that sticks out is straight, and its tip is far from the index knuckle in palm lengths.
THUMB_ANGLE = 145
THUMB_REACH = 0.55
# MediaPipe's own label only counts when it is at least this sure.
MIN_SCORE = 0.5


class Sign(StrEnum):
    UNKNOWN = "unknown"
    PALM = "palm"
    FIST = "fist"
    POINT_RIGHT = "point_right"
    POINT_LEFT = "point_left"
    THUMB_UP = "thumb_up"
    THUMB_DOWN = "thumb_down"
    FINGER_ON_LIPS = "finger_on_lips"
    PHONE = "phone"
    ROCK = "rock"
    V_SIGN = "v_sign"


_MEDIAPIPE_SIGNS = {
    "Open_Palm": Sign.PALM,
    "Closed_Fist": Sign.FIST,
    "Thumb_Up": Sign.THUMB_UP,
    "Thumb_Down": Sign.THUMB_DOWN,
    "Victory": Sign.V_SIGN,
    "ILoveYou": Sign.ROCK,  # the rock sign with the thumb out
}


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


def identify_sign(
    label: str,
    score: float,
    points: Sequence[Point],
    world_points: Sequence[Point],
    height_ratio: float,
) -> Sign:
    """Return the sign the hand makes. The finger on the lips needs finger_on_lips instead.

    points are positions in the picture and world_points are real sizes in metres. MediaPipe
    doesn't know the phone, rock and sideways pointing signs, so those are checked here first.
    """
    index, middle, ring, little = (_finger_angle(world_points, finger) for finger in FINGERS)
    if middle < FOLDED_ANGLE and ring < FOLDED_ANGLE:
        if index > STRAIGHT_ANGLE and little > STRAIGHT_ANGLE:
            return Sign.ROCK
        if index < FOLDED_ANGLE and little > STRAIGHT_ANGLE and _thumb_out(world_points):
            return Sign.PHONE
        if index > STRAIGHT_ANGLE and little < FOLDED_ANGLE:
            return _pointing_direction(points, height_ratio)
    return _MEDIAPIPE_SIGNS.get(label, Sign.UNKNOWN) if score >= MIN_SCORE else Sign.UNKNOWN


def _pointing_direction(points: Sequence[Point], height_ratio: float) -> Sign:
    """Return left or right, or unknown when the finger is too far from level."""
    knuckle, tip = points[INDEX_KNUCKLE], points[INDEX_TIP]
    sideways = tip.x - knuckle.x
    if abs(sideways) <= 1.5 * abs(tip.y - knuckle.y) * height_ratio:
        return Sign.UNKNOWN
    return Sign.POINT_RIGHT if sideways > 0 else Sign.POINT_LEFT


def _finger_angle(world_points: Sequence[Point], finger: tuple[int, int, int]) -> float:
    return _angle(*(world_points[number] for number in finger))


def _thumb_out(world_points: Sequence[Point]) -> bool:
    knuckle, joint, tip = (world_points[n] for n in (THUMB_KNUCKLE, THUMB_JOINT, THUMB_TIP))
    palm_length = math.dist(world_points[WRIST], world_points[MIDDLE_KNUCKLE])
    reach = math.dist(tip, world_points[INDEX_KNUCKLE])
    return _angle(knuckle, joint, tip) > THUMB_ANGLE and reach > THUMB_REACH * palm_length


def _angle(start: Point, corner: Point, end: Point) -> float:
    """Return the angle at the corner in degrees: 180 is a straight line."""
    a = [s - c for s, c in zip(start, corner, strict=True)]
    b = [e - c for e, c in zip(end, corner, strict=True)]
    size = math.hypot(*a) * math.hypot(*b)
    if size == 0:
        return 0.0
    cosine = sum(x * y for x, y in zip(a, b, strict=True)) / size
    return math.degrees(math.acos(max(-1.0, min(1.0, cosine))))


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
