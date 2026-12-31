"""The app: reads the camera, finds the hand and shows the preview window."""

import argparse
import sys
import time
from collections import deque

import cv2

from gesture_control import overlay
from gesture_control.camera import Camera, CameraError
from gesture_control.consent import has_consent
from gesture_control.models import HAND_MODEL, ModelError, ensure_model
from gesture_control.recognizer import HandRecognizer, MediaPipeError

WINDOW = "Gesture Control"


class SpeedMeter:
    """Measures frames per second over the last second or so."""

    def __init__(self) -> None:
        self._times: deque[float] = deque(maxlen=30)

    def tick(self, now: float) -> float:
        self._times.append(now)
        passed = now - self._times[0]
        return (len(self._times) - 1) / passed if passed > 0 else 0.0


def run(camera: Camera, hands: HandRecognizer) -> None:
    """Show the preview until the user presses Q or closes the window."""
    cv2.namedWindow(WINDOW, cv2.WINDOW_AUTOSIZE)
    cv2.setWindowProperty(WINDOW, cv2.WND_PROP_TOPMOST, 1)
    speed = SpeedMeter()
    last_frame = 0
    while True:
        frame = camera.next_frame(last_frame)
        if frame:
            last_frame = frame.number
            hands.submit(cv2.cvtColor(frame.picture, cv2.COLOR_BGR2RGB))
            reading = hands.latest()
            view = overlay.View(
                points=reading.points if reading else (),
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
        model = ensure_model(HAND_MODEL)
        print("Starting the webcam...")
        with Camera(options.camera) as camera, HandRecognizer(model) as hands:
            run(camera, hands)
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
