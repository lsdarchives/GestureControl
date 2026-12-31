import math

import pytest

from gesture_control.hand_shapes import (
    INDEX_MIDDLE_JOINT,
    INDEX_TIP,
    OTHER_FINGERS,
    WRIST,
    Mouth,
    Point,
    Sign,
    finger_on_lips,
    finger_to_mouth,
    identify_sign,
)

HEIGHT_RATIO = 480 / 640
MOUTH = Mouth(x=0.5, y=0.6, face_width=0.2)


def index_finger(
    tip: tuple[float, float], joint: tuple[float, float], unfolded: tuple[int, ...] = ()
) -> list[Point]:
    """Return 21 hand points with the index finger as given and the other fingers folded.

    unfolded lists the other fingers to stretch out: 0 is the middle finger, 2 the little one.
    """
    points = [Point(0.5, 0.95)] * 21
    points[WRIST] = Point(0.5, 0.95)
    for number, (other_joint, other_tip) in enumerate(OTHER_FINGERS):
        x = 0.54 + 0.03 * number
        points[other_joint] = Point(x, 0.72)
        points[other_tip] = Point(x, 0.58 if number in unfolded else 0.82)
    points[INDEX_TIP] = Point(*tip)
    points[INDEX_MIDDLE_JOINT] = Point(*joint)
    return points


def test_finger_across_the_lips():
    assert finger_on_lips(index_finger((0.5, 0.55), (0.5, 0.7)), MOUTH, HEIGHT_RATIO)


def test_finger_slightly_to_one_side_still_counts():
    assert finger_on_lips(index_finger((0.53, 0.55), (0.53, 0.7)), MOUTH, HEIGHT_RATIO)


def test_finger_raised_beside_the_face_does_not_count():
    assert not finger_on_lips(index_finger((0.75, 0.55), (0.75, 0.7)), MOUTH, HEIGHT_RATIO)


def test_finger_pointing_down_over_the_lips_does_not_count():
    assert not finger_on_lips(index_finger((0.5, 0.7), (0.5, 0.55)), MOUTH, HEIGHT_RATIO)


def test_sideways_finger_over_the_lips_does_not_count():
    assert not finger_on_lips(index_finger((0.45, 0.595), (0.58, 0.6)), MOUTH, HEIGHT_RATIO)


def test_slightly_tilted_finger_still_counts():
    assert finger_on_lips(index_finger((0.47, 0.55), (0.53, 0.7)), MOUTH, HEIGHT_RATIO)


def test_open_hand_over_the_mouth_does_not_count():
    points = index_finger((0.5, 0.55), (0.5, 0.7), unfolded=(0, 1, 2))

    assert not finger_on_lips(points, MOUTH, HEIGHT_RATIO)


@pytest.mark.parametrize("finger", [0, 1, 2])
def test_one_more_finger_stretched_out_does_not_count(finger):
    points = index_finger((0.5, 0.55), (0.5, 0.7), unfolded=(finger,))

    assert not finger_on_lips(points, MOUTH, HEIGHT_RATIO)


def test_sitting_further_away_gives_the_same_answer():
    near = finger_to_mouth(index_finger((0.6, 0.55), (0.6, 0.7)), MOUTH, HEIGHT_RATIO)
    far_mouth = Mouth(x=0.5, y=0.6, face_width=0.1)
    far = finger_to_mouth(index_finger((0.55, 0.575), (0.55, 0.65)), far_mouth, HEIGHT_RATIO)

    assert near == pytest.approx(far)


def test_a_finger_seen_end_on_does_not_crash():
    points = index_finger((0.5, 0.6), (0.5, 0.6))

    assert finger_to_mouth(points, MOUTH, HEIGHT_RATIO) == 0


INDEX, MIDDLE, RING, LITTLE = range(4)


def hand(*straight: int, thumb_out: bool = False, turn: float = 0) -> list[Point]:
    """Return 21 points of a hand with the given fingers straight and the others folded.

    turn rotates the hand clockwise in degrees: 0 points the fingers up, 90 to the right.
    """
    points = [Point(0, 0)] * 21
    points[1:5] = [Point(-0.02, -0.02), Point(-0.03, -0.04), Point(-0.03, -0.06), Point(0, -0.07)]
    if thumb_out:
        points[3:5] = [Point(-0.06, -0.06), Point(-0.09, -0.08)]
    for finger in range(4):
        x = -0.03 + 0.02 * finger
        ends = (-0.12, -0.14, -0.16) if finger in straight else (-0.12, -0.10, -0.08)
        knuckle = 5 + 4 * finger
        points[knuckle : knuckle + 4] = [Point(x, -0.09), *(Point(x, y, 0.01) for y in ends)]
        if finger not in straight:
            points[knuckle + 3] = Point(x, -0.09, 0.02)
    angle = math.radians(turn)
    return [
        Point(
            p.x * math.cos(angle) - p.y * math.sin(angle),
            p.x * math.sin(angle) + p.y * math.cos(angle),
            p.z,
        )
        for p in points
    ]


def sign_of(points: list[Point], label: str = "None", score: float = 0.9) -> Sign:
    return identify_sign(label, score, points, points, 1.0)


@pytest.mark.parametrize("turn", [-30, 0, 30])
def test_rock_with_the_thumb_in_or_out(turn):
    assert sign_of(hand(INDEX, LITTLE, turn=turn)) is Sign.ROCK
    assert sign_of(hand(INDEX, LITTLE, thumb_out=True, turn=turn)) is Sign.ROCK


@pytest.mark.parametrize("turn", [-60, 0, 60])
def test_phone_needs_the_thumb_out(turn):
    assert sign_of(hand(LITTLE, thumb_out=True, turn=turn)) is Sign.PHONE
    assert sign_of(hand(LITTLE, turn=turn)) is Sign.UNKNOWN


@pytest.mark.parametrize("tilt", [-25, 0, 25])
def test_pointing_sideways(tilt):
    assert sign_of(hand(INDEX, turn=90 + tilt)) is Sign.POINT_RIGHT
    assert sign_of(hand(INDEX, turn=-90 + tilt)) is Sign.POINT_LEFT


@pytest.mark.parametrize("turn", [0, 45, -45, 180])
def test_pointing_up_down_or_diagonally_is_no_sign(turn):
    assert sign_of(hand(INDEX, turn=turn), label="Pointing_Up") is Sign.UNKNOWN


@pytest.mark.parametrize(
    ("label", "sign"),
    [
        ("Open_Palm", Sign.PALM),
        ("Closed_Fist", Sign.FIST),
        ("Thumb_Up", Sign.THUMB_UP),
        ("Thumb_Down", Sign.THUMB_DOWN),
        ("Victory", Sign.V_SIGN),
        ("ILoveYou", Sign.ROCK),
        ("None", Sign.UNKNOWN),
        ("", Sign.UNKNOWN),
    ],
)
def test_other_signs_use_the_mediapipe_label(label, sign):
    assert sign_of(hand(), label) is sign


def test_an_unsure_label_does_not_count():
    assert sign_of(hand(), "Closed_Fist", score=0.4) is Sign.UNKNOWN


def test_our_shapes_win_over_the_mediapipe_label():
    assert sign_of(hand(INDEX, LITTLE), "Open_Palm") is Sign.ROCK
