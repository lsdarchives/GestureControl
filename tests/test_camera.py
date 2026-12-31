import threading

import numpy as np
import pytest

from gesture_control import camera as camera_module
from gesture_control.camera import Camera, CameraError


class FakeWebcam:
    """Sends the pictures it is given, then waits, or fails if told to."""

    def __init__(self, pictures: list[np.ndarray], then_fail: bool = False) -> None:
        self.pictures = pictures
        self.then_fail = then_fail
        self.finish = threading.Event()
        self.released = False

    def read(self) -> tuple[bool, np.ndarray | None]:
        if self.pictures:
            return True, self.pictures.pop(0)
        if not self.then_fail:
            self.finish.wait(timeout=0.05)
            return True, np.zeros((2, 2, 3), np.uint8)
        return False, None

    def release(self) -> None:
        self.released = True


@pytest.fixture
def plug_in(monkeypatch):
    def plug(webcam: FakeWebcam | None) -> None:
        monkeypatch.setattr(camera_module, "open_camera", lambda index: webcam)

    return plug


def test_pictures_are_mirrored(plug_in):
    picture = np.zeros((2, 2, 3), np.uint8)
    picture[:, 0] = 255  # white on the left
    plug_in(FakeWebcam([picture] * 3 + [picture] * 10_000))

    with Camera() as camera:
        frame = camera.next_frame(after=0)

    assert frame.picture[0, 1].tolist() == [255, 255, 255]
    assert frame.picture[0, 0].tolist() == [0, 0, 0]


def test_frames_are_always_newer(plug_in):
    plug_in(FakeWebcam([]))

    with Camera() as camera:
        first = camera.next_frame(after=0)
        second = camera.next_frame(after=first.number)

    assert second.number > first.number


def test_no_new_picture_in_time_gives_none(plug_in):
    plug_in(FakeWebcam([]))

    with Camera() as camera:
        assert camera.next_frame(after=1_000_000, timeout=0.01) is None


def test_a_webcam_that_stops_is_reported(plug_in):
    plug_in(FakeWebcam([], then_fail=True))

    with Camera() as camera, pytest.raises(CameraError, match="stopped sending"):
        camera.next_frame(after=0)


def test_a_missing_webcam_is_explained(plug_in):
    plug_in(None)

    with pytest.raises(CameraError, match="Privacy & security"):
        Camera(3)


def test_the_webcam_is_released(plug_in):
    webcam = FakeWebcam([])
    plug_in(webcam)

    with Camera():
        pass

    assert webcam.released
