"""The app: reads the camera, finds the hand and shows the preview window."""

import argparse
import sys
import time
from collections import deque

import cv2
import numpy as np

from gesture_control import overlay
from gesture_control.camera import Camera, CameraError
from gesture_control.consent import has_consent
from gesture_control.hand_shapes import (
    Sign,
    finger_on_lips,
    identify_sign,
    index_points_up,
    other_fingers_folded,
)
from gesture_control.models import FACE_MODEL, HAND_MODEL, ModelError, ensure_model
from gesture_control.recognizer import HandReading, HandRecognizer, MediaPipeError, MouthFinder

WINDOW = "Gesture Control"


class SpeedMeter:
    """Measures frames per second over the last second or so."""

    def __init__(self) -> None:
        self._times: deque[float] = deque(maxlen=30)

    def tick(self, now: float) -> float:
        self._times.append(now)
        passed = now - self._times[0]
        return (len(self._times) - 1) / passed if passed > 0 else 0.0


def find_sign(reading: HandReading, picture_rgb: np.ndarray, mouths: MouthFinder) -> Sign | None:
    """Return the sign in a reading, or None when no hand is in view."""
    if not reading.points:
        return None
    height_ratio = picture_rgb.shape[0] / picture_rgb.shape[1]
    # Looking for the mouth takes time, so only do it when the hand could be making this sign.
    if index_points_up(reading.points, height_ratio) and other_fingers_folded(
        reading.points, height_ratio
    ):
        mouth = mouths.find(picture_rgb)
        if mouth and finger_on_lips(reading.points, mouth, height_ratio):
            return Sign.FINGER_ON_LIPS
    return identify_sign(
        reading.label, reading.score, reading.points, reading.world_points, height_ratio
    )


def run(camera: Camera, hands: HandRecognizer, mouths: MouthFinder) -> None:
    """Show the preview until the user presses Q or closes the window."""
    cv2.namedWindow(WINDOW, cv2.WINDOW_AUTOSIZE)
    cv2.setWindowProperty(WINDOW, cv2.WND_PROP_TOPMOST, 1)
    speed = SpeedMeter()
    last_frame = last_reading = 0
    sign: Sign | None = None
    while True:
        frame = camera.next_frame(last_frame)
        if frame:
            last_frame = frame.number
            picture_rgb = cv2.cvtColor(frame.picture, cv2.COLOR_BGR2RGB)
            hands.submit(picture_rgb)
            reading = hands.latest()
            if reading and reading.number != last_reading:
                last_reading = reading.number
                sign = find_sign(reading, picture_rgb, mouths)
            view = overlay.View(
                points=reading.points if reading else (),
                sign=sign,
                frames_per_second=speed.tick(time.perf_counter()),
            )
            cv2.imshow(WINDOW, overlay.draw(frame.picture, view))

        key = cv2.waitKey(1) & 0xFF
        if key in (ord("q"), ord("Q")):
            return
        if last_frame and cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
            return


def main() -> int:
    parser = argparse.ArgumentParser(description="Control your PC with hand signs.")
    parser.add_argument("--camera", type=int, default=0, help="camera number, usually 0")
    options = parser.parse_args()

    if not has_consent():
        print("Stopped, because MediaPipe can't run without sending usage data.")
        return 1

    try:
        hand_model, face_model = ensure_model(HAND_MODEL), ensure_model(FACE_MODEL)
        print("Starting the webcam...")
        with (
            Camera(options.camera) as camera,
            HandRecognizer(hand_model) as hands,
            MouthFinder(face_model) as mouths,
        ):
            run(camera, hands, mouths)
    except (CameraError, MediaPipeError, ModelError) as error:
        print(error)
        return 1
    except KeyboardInterrupt:  # Ctrl+C is a normal way to stop
        pass
    finally:
        cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    sys.exit(main())
