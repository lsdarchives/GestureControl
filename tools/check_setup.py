"""Checks that the webcam and MediaPipe work on this PC, and how fast they run.

It takes under a minute, shows a preview window and never saves any pictures.
MediaPipe sends usage data to Google, so the first run asks for your permission.
Run it with: uv run python tools/check_setup.py
"""

import argparse
import statistics
import sys
import time
from collections import Counter
from collections.abc import Callable

import cv2
import numpy as np
import psutil

from gesture_control.consent import has_consent
from gesture_control.hand_shapes import (
    LIPS_LIMIT,
    finger_on_lips,
    finger_to_mouth,
    index_points_up,
    other_fingers_folded,
)
from gesture_control.models import FACE_MODEL, HAND_MODEL, ModelError, ensure_model
from gesture_control.recognizer import HandReading, HandRecognizer, MediaPipeError, MouthFinder

WINDOW = "Setup check"
WIDTH, HEIGHT = 640, 480
TARGET_PER_SECOND = 15
SPEED_SECONDS = 30
MIN_HAND_SECONDS = 5
GET_READY_SECONDS = 4
LIPS_SECONDS = 15


class Stopped(Exception):
    """The user closed the window or pressed Q."""


def open_camera(index: int) -> cv2.VideoCapture | None:
    """Open the webcam, or return None if it can't send a picture."""
    # DirectShow usually starts faster than Media Foundation, so try it first.
    for backend in (cv2.CAP_DSHOW, cv2.CAP_MSMF):
        camera = cv2.VideoCapture(index, backend)
        camera.set(cv2.CAP_PROP_FRAME_WIDTH, WIDTH)
        camera.set(cv2.CAP_PROP_FRAME_HEIGHT, HEIGHT)
        if camera.isOpened() and camera.read()[0]:
            return camera
        camera.release()
    return None


def draw_preview(picture: np.ndarray, title: str, hint: str, reading: HandReading | None) -> None:
    """Draw the instructions and the hand points onto the picture."""
    height, width = picture.shape[:2]
    for point in reading.points if reading else ():
        cv2.circle(picture, (int(point.x * width), int(point.y * height)), 4, (80, 220, 80), -1)
    cv2.rectangle(picture, (0, 0), (width, 70), (30, 30, 30), -1)
    white, grey, font = (255, 255, 255), (190, 190, 190), cv2.FONT_HERSHEY_SIMPLEX
    cv2.putText(picture, title, (12, 30), font, 0.75, white, 2, cv2.LINE_AA)
    cv2.putText(picture, hint, (12, 57), font, 0.55, grey, 1, cv2.LINE_AA)


def watch(
    camera: cv2.VideoCapture,
    hands: HandRecognizer,
    seconds: float,
    title: str,
    on_reading: Callable[[HandReading, np.ndarray], None] = lambda reading, picture: None,
) -> int:
    """Show the preview, passing on every new hand reading. Return how many pictures were sent."""
    last_number = sent = 0
    end = time.perf_counter() + seconds
    while (left := end - time.perf_counter()) > 0:
        worked, picture = camera.read()
        if not worked:
            raise ConnectionError("The webcam stopped sending pictures.")
        picture = cv2.flip(picture, 1)  # like a mirror, so left and right feel natural
        picture_rgb = cv2.cvtColor(picture, cv2.COLOR_BGR2RGB)
        hands.submit(picture_rgb)
        sent += 1

        reading = hands.latest()
        if reading and reading.number != last_number:
            last_number = reading.number
            on_reading(reading, picture_rgb)

        draw_preview(picture, title, f"{left:.0f} seconds left. Press Q to stop.", reading)
        cv2.imshow(WINDOW, picture)
        pressed_q = cv2.waitKey(1) & 0xFF in (ord("q"), ord("Q"))  # Q with Caps Lock on
        if pressed_q or cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
            raise Stopped
    return sent


def check_speed(camera: cv2.VideoCapture, hands: HandRecognizer) -> bool:
    """Measure speed, delay, processor and memory use. Return True if it is fast enough."""
    # MediaPipe does much less work when no hand is in view, so only time it while it sees one.
    delays: list[int] = []
    waits: list[float] = []  # seconds between two readings in a row that both have a hand
    signs: Counter[str] = Counter()
    last_hand_time: float | None = None

    def note(reading: HandReading, _picture: np.ndarray) -> None:
        nonlocal last_hand_time
        signs[reading.label or "no hand"] += 1
        if not reading.points:
            last_hand_time = None
            return
        now = time.perf_counter()
        if last_hand_time is not None:
            waits.append(now - last_hand_time)
        last_hand_time = now
        delays.append(reading.delay_ms)

    this_app = psutil.Process()
    this_app.cpu_percent()  # the first call only starts the measurement
    sent = watch(camera, hands, SPEED_SECONDS, "1 of 2: show a few different hand signs", note)
    processor = this_app.cpu_percent() / psutil.cpu_count()

    if not signs:
        print("  Speed:          no readings came back from MediaPipe")
        return False
    camera_speed = sent / SPEED_SECONDS
    print(f"  Webcam speed:   {camera_speed:.0f} pictures a second")
    fast_enough = False
    if sum(waits) < MIN_HAND_SECONDS:
        print(f"  Speed:          not measured, a hand was in view for only {sum(waits):.0f} s")
        print("                  Check that nothing covers the webcam, and keep your hand in view.")
    else:
        speed = len(waits) / sum(waits)
        fast_enough = speed >= TARGET_PER_SECOND
        verdict = "OK" if fast_enough else "TOO SLOW"
        print(f"  Speed:          {speed:.0f} a second, target {TARGET_PER_SECOND} ({verdict})")
        # MediaPipe can't read more pictures than the webcam sends.
        if not fast_enough and speed >= 0.9 * camera_speed:
            print("                  The webcam is the slow part. Try again with more light.")
        print(f"  Delay:          {statistics.median(delays):.0f} ms")
    seen = ", ".join(f"{name} {count / signs.total():.0%}" for name, count in signs.most_common())
    print(f"  Processor use:  {processor:.0f}%")
    print(f"  Memory use:     {this_app.memory_info().rss / 1e6:.0f} MB")
    print(f"  Free memory:    {psutil.virtual_memory().available / 1e9:.1f} GB on this PC")
    print(f"  Signs seen:     {seen}")
    return fast_enough


def check_lips(camera: cv2.VideoCapture, hands: HandRecognizer, mouths: MouthFinder) -> None:
    """Try the finger-on-lips sign, and show why it is missed when it is."""
    labels: Counter[str] = Counter()
    gaps: list[float] = []
    recognised = upright = folded = 0

    def note(reading: HandReading, picture: np.ndarray) -> None:
        nonlocal recognised, upright, folded
        labels[reading.label or "no hand"] += 1
        mouth = mouths.find(picture) if reading.points else None
        if mouth:
            height_ratio = picture.shape[0] / picture.shape[1]
            gaps.append(finger_to_mouth(reading.points, mouth, height_ratio))
            upright += index_points_up(reading.points, height_ratio)
            folded += other_fingers_folded(reading.points, height_ratio)
            recognised += finger_on_lips(reading.points, mouth, height_ratio)

    watch(camera, hands, GET_READY_SECONDS, "Next: put one finger on your lips")
    watch(camera, hands, LIPS_SECONDS, "2 of 2: keep one finger on your lips", note)

    total = max(1, labels.total())
    seen = ", ".join(f"{name} {count / total:.0%}" for name, count in labels.most_common())
    print(f"  Finger on lips: recognised {recognised / total:.0%} of the time")
    print(f"    Hand and face both found {len(gaps) / total:.0%} of the time")
    if gaps:
        print(f"    Of those: finger upright {upright / len(gaps):.0%}, ", end="")
        print(f"other fingers folded {folded / len(gaps):.0%}")
        print(f"    Typical gap {statistics.median(gaps):.2f} face widths, limit {LIPS_LIMIT}")
    print(f"    MediaPipe called it: {seen}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Check the webcam, MediaPipe and speed.")
    parser.add_argument("--camera", type=int, default=0, help="camera number, usually 0")
    camera_number = parser.parse_args().camera

    if not has_consent():
        print("Stopped, because MediaPipe can't run without sending usage data.")
        return 1

    try:
        hand_model, face_model = ensure_model(HAND_MODEL), ensure_model(FACE_MODEL)
    except ModelError as error:
        print(error)
        return 1

    print("Starting the webcam...")
    started = time.perf_counter()
    camera = open_camera(camera_number)
    if camera is None:
        print(f"Couldn't get a picture from camera {camera_number}. Close other apps that use it,")
        print("and check Settings > Privacy & security > Camera.")
        return 1

    try:
        width = camera.get(cv2.CAP_PROP_FRAME_WIDTH)
        height = camera.get(cv2.CAP_PROP_FRAME_HEIGHT)
        print("\nResults")
        start_time = time.perf_counter() - started
        print(f"  Webcam:         {width:.0f}x{height:.0f}, {start_time:.1f} s to start")
        cv2.namedWindow(WINDOW)
        cv2.setWindowProperty(WINDOW, cv2.WND_PROP_TOPMOST, 1)
        with HandRecognizer(hand_model) as hands, MouthFinder(face_model) as mouths:
            fast_enough = check_speed(camera, hands)
            check_lips(camera, hands, mouths)
    except Stopped:
        print("Stopped before the end, so the results are incomplete.")
        return 1
    except (ConnectionError, MediaPipeError) as error:
        print(error)
        return 1
    finally:
        camera.release()
        cv2.destroyAllWindows()
    return 0 if fast_enough else 1


if __name__ == "__main__":
    sys.exit(main())
