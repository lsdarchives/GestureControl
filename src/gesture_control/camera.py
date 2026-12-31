"""Reads the webcam in the background and keeps only the newest picture."""

import threading
from types import TracebackType
from typing import NamedTuple, Self

import cv2
import numpy as np

WIDTH, HEIGHT = 640, 480


class CameraError(RuntimeError):
    """The webcam can't be opened, or stopped sending pictures."""


class Frame(NamedTuple):
    number: int  # counts up by one for each picture
    picture: np.ndarray  # mirrored, in OpenCV's blue-green-red order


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


class Camera:
    """Reads the webcam on its own thread, so slow work elsewhere never causes a delay."""

    def __init__(self, index: int = 0) -> None:
        capture = open_camera(index)
        if capture is None:
            raise CameraError(
                f"Couldn't get a picture from camera {index}. Close other apps that use it,\n"
                "and check Settings > Privacy & security > Camera."
            )
        self._capture = capture
        self._changed = threading.Condition()
        self._frame: Frame | None = None
        self._stopping = False
        self._failed = False
        self._thread = threading.Thread(target=self._read, name="camera", daemon=True)
        self._thread.start()

    def next_frame(self, after: int, timeout: float = 1.0) -> Frame | None:
        """Wait for a picture newer than the one numbered after. Return None if none comes."""
        with self._changed:
            self._changed.wait_for(lambda: self._failed or self._is_newer(after), timeout)
            if self._failed:
                raise CameraError("The webcam stopped sending pictures.")
            return self._frame if self._is_newer(after) else None

    def close(self) -> None:
        self._stopping = True
        self._thread.join(timeout=2)
        # Releasing the webcam while it is still being read can crash, so leave a stuck one alone.
        if not self._thread.is_alive():
            self._capture.release()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        _type: type[BaseException] | None,
        _error: BaseException | None,
        _trace: TracebackType | None,
    ) -> None:
        self.close()

    def _is_newer(self, after: int) -> bool:
        return self._frame is not None and self._frame.number > after

    def _read(self) -> None:
        number = 0
        while not self._stopping:
            worked, picture = self._capture.read()
            with self._changed:
                if worked:
                    number += 1
                    # Mirror it, so left and right match the user.
                    self._frame = Frame(number, cv2.flip(picture, 1))
                else:
                    self._failed = True
                self._changed.notify_all()
            if not worked:
                return
