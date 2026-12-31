import pytest

from gesture_control.hand_shapes import (
    INDEX_MIDDLE_JOINT,
    INDEX_TIP,
    OTHER_FINGERS,
    WRIST,
    Mouth,
    Point,
    finger_on_lips,
    finger_to_mouth,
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
