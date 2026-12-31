"""The app: reads the camera, finds the hand and shows the preview window."""

import argparse
import sys
import time
from collections import deque
from contextlib import nullcontext
from pathlib import Path

import cv2
import numpy as np

from gesture_control import overlay
from gesture_control.actions.apps import AppCloser
from gesture_control.actions.performer import Performer
from gesture_control.actions.windows import front_window
from gesture_control.actions.worker import Worker
from gesture_control.camera import Camera, CameraError
from gesture_control.config import CONFIG_FILE, Settings, SettingsError, load_settings
from gesture_control.consent import has_consent
from gesture_control.controller import Controller, Messages
from gesture_control.engine import Engine
from gesture_control.hand_shapes import (
    Sign,
    finger_on_lips,
    identify_sign,
    index_points_up,
    other_fingers_folded,
)
from gesture_control.models import FACE_MODEL, HAND_MODEL, ModelError, ensure_model
from gesture_control.preview import Preview
from gesture_control.recognizer import HandReading, HandRecognizer, MediaPipeError, MouthFinder

MIDDLE_TIP = 12  # the fingertip that picks an app in the menu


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


def sign_list(settings: Settings) -> list[tuple[str, str]]:
    """Return every sign and what it does, for the list that H shows."""
    lines = [(overlay.sign_name(sign), str(action)) for sign, action in settings.signs.items()]
    if settings.apps:
        lines.append(("Open your hand", "App menu"))
    lines.append(("Close it and hold", "Close the app in front"))
    return lines


def menu_view(
    engine: Engine, settings: Settings, pointer: tuple[float, float] | None
) -> overlay.MenuView | None:
    """Return the app menu for the preview, or None while it is closed."""
    if engine.menu is None:
        return None
    names = [app.name for app in settings.apps]
    return overlay.MenuView(names, engine.menu.hovered, engine.menu.progress, pointer)


def run(
    camera: Camera,
    hands: HandRecognizer,
    mouths: MouthFinder,
    settings: Settings,
    controller: Controller,
    messages: Messages,
) -> None:
    """Show the preview until the user presses Q or closes the window."""
    preview = Preview()
    speed = SpeedMeter()
    last_frame = last_reading = 0
    sign: Sign | None = None
    pointer: tuple[float, float] | None = None
    engine = Engine(settings.rules(), len(settings.apps), settings.timing())
    paused = showing_help = False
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
                pointer = reading.points[MIDDLE_TIP][:2] if reading.points else None
                if not paused:
                    now = time.perf_counter()
                    for event in engine.update(sign, pointer, now):
                        if not controller.handle(event):
                            engine.refuse_close(now)
            view = overlay.View(
                points=reading.points if reading else (),
                sign=sign,
                frames_per_second=speed.tick(time.perf_counter()),
                progress=engine.progress,
                closing=controller.closing.short_name if controller.closing else "",
                message=messages.current(),
                paused=paused,
                menu=menu_view(engine, settings, pointer),
                help=sign_list(settings) if showing_help else (),
            )
            preview.show(overlay.draw(frame.picture, view))

        key = preview.key()
        if key == "q" or (last_frame and not preview.is_open()):
            return
        if key == "p":
            paused = not paused
            for event in engine.reset():
                controller.handle(event)
        if key == "h":
            showing_help = not showing_help


def main() -> int:
    # Do this first, before the user can switch to another window.
    started_from = front_window()
    parser = argparse.ArgumentParser(description="Control your PC with hand signs.")
    parser.add_argument("--camera", type=int, help="camera number, instead of the one in settings")
    parser.add_argument("--config", type=Path, default=CONFIG_FILE, help="another settings file")
    parser.add_argument(
        "--dry-run", action="store_true", help="show what would happen without doing it"
    )
    options = parser.parse_args()

    try:
        settings = load_settings(options.config)
    except SettingsError as error:
        print(error)
        return 1

    if not has_consent():
        print("Stopped, because MediaPipe can't run without sending usage data.")
        return 1

    messages = Messages()
    try:
        hand_model, face_model = ensure_model(HAND_MODEL), ensure_model(FACE_MODEL)
        print("Starting the webcam... In the preview: P pauses, H lists the signs, Q quits.")
        with (
            Camera(settings.camera if options.camera is None else options.camera) as camera,
            HandRecognizer(hand_model) as hands,
            MouthFinder(face_model) as mouths,
            nullcontext() if options.dry_run else Worker(messages.say) as worker,
        ):
            performer = Performer(settings.skip_seconds)
            if worker:
                worker.submit(lambda: performer.prepare(settings.apps))
            controller = Controller(settings, messages, performer, AppCloser(started_from), worker)
            run(camera, hands, mouths, settings, controller, messages)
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
