"""Measures how often each hand sign is recognised, and prints a table for the README.

It takes about a minute, does nothing on the PC and never saves any pictures.
Run it with: uv run python tools/measure_accuracy.py
"""

import argparse
import random
import sys
import time
from collections import Counter
from collections.abc import Mapping

import cv2

from gesture_control.app import SpeedMeter, find_sign
from gesture_control.camera import Camera, CameraError
from gesture_control.consent import has_consent
from gesture_control.hand_shapes import Sign
from gesture_control.models import FACE_MODEL, HAND_MODEL, ModelError, ensure_model
from gesture_control.overlay import View, draw, sign_name
from gesture_control.preview import Preview
from gesture_control.recognizer import HandRecognizer, MediaPipeError, MouthFinder

GET_READY_SECONDS = 2.5
MEASURE_SECONDS = 3.0
HINTS = {
    Sign.PALM: "all fingers up, like stop",
    Sign.PHONE: "thumb and little finger out",
    Sign.ROCK: "index and little finger up",
    Sign.V_SIGN: "index and middle finger up",
}

Results = Mapping[Sign, Counter[Sign | None]]


class Stopped(Exception):
    """The user closed the window or pressed Q."""


def table(results: Results) -> str:
    """Return the results as a Markdown table, with the most common mistake for each sign."""
    lines = ["| Sign | Recognised | Most common mistake |", "|---|---|---|"]
    right = total = 0
    for sign, seen in results.items():
        mistakes = Counter({other: count for other, count in seen.items() if other != sign})
        worst = mistakes.most_common(1)
        mistake = f"{sign_name(worst[0][0])} ({worst[0][1] / seen.total():.0%})" if worst else "-"
        share = f"{seen[sign] / seen.total():.0%}" if seen else "not measured"
        lines.append(f"| {sign_name(sign)} | {share} | {mistake} |")
        right += seen[sign]
        total += seen.total()
    lines.append(f"| **All signs** | **{right / total if total else 0:.0%}** | |")
    return "\n".join(lines)


def measure(camera: Camera, hands: HandRecognizer, mouths: MouthFinder) -> Results:
    """Ask for each sign in a random order and count what is recognised."""
    signs = [sign for sign in Sign if sign is not Sign.UNKNOWN]
    results: dict[Sign, Counter[Sign | None]] = {sign: Counter() for sign in signs}
    preview, speed = Preview(), SpeedMeter()
    last_frame = last_reading = 0
    seen: Sign | None = None
    for number, wanted in enumerate(random.sample(signs, len(signs)), start=1):
        hint = f" ({HINTS[wanted]})" if wanted in HINTS else ""
        started = time.perf_counter()
        while (passed := time.perf_counter() - started) < GET_READY_SECONDS + MEASURE_SECONDS:
            measuring = passed >= GET_READY_SECONDS
            frame = camera.next_frame(last_frame)
            if frame is None:
                continue
            last_frame = frame.number
            picture_rgb = cv2.cvtColor(frame.picture, cv2.COLOR_BGR2RGB)
            hands.submit(picture_rgb)
            reading = hands.latest()
            if reading and reading.number != last_reading:
                last_reading = reading.number
                seen = find_sign(reading, picture_rgb, mouths)
                if measuring:
                    results[wanted][seen] += 1
            view = View(
                points=reading.points if reading else (),
                sign=seen,
                frames_per_second=speed.tick(time.perf_counter()),
                progress=(passed - GET_READY_SECONDS) / MEASURE_SECONDS if measuring else 0,
                message=f"{number}/{len(signs)} {sign_name(wanted)}{hint}",
            )
            preview.show(draw(frame.picture, view))
            if preview.key() == "q" or not preview.is_open():
                raise Stopped
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Measure how well each sign is recognised.")
    parser.add_argument("--camera", type=int, default=0, help="camera number, usually 0")
    camera_number = parser.parse_args().camera
    if not has_consent():
        print("Stopped, because MediaPipe can't run without sending usage data.")
        return 1

    try:
        hand_model, face_model = ensure_model(HAND_MODEL), ensure_model(FACE_MODEL)
        print("Make each sign the preview asks for, and hold it while the green bar fills.")
        with (
            Camera(camera_number) as camera,
            HandRecognizer(hand_model) as hands,
            MouthFinder(face_model) as mouths,
        ):
            results = measure(camera, hands, mouths)
    except (CameraError, MediaPipeError, ModelError) as error:
        print(error)
        return 1
    except (Stopped, KeyboardInterrupt):
        print("Stopped before the end, so there are no results.")
        return 1
    finally:
        cv2.destroyAllWindows()
    print("\n" + table(results))
    return 0


if __name__ == "__main__":
    sys.exit(main())
