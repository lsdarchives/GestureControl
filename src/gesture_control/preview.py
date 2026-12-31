"""The preview window itself: always on top, in the bottom right corner."""

import cv2
import numpy as np
import win32api
import win32con
import win32gui

TITLE = "Gesture Control"
_WINDOW_CLASS = "Main HighGUI class"  # what OpenCV calls its windows
_MARGIN = 12


class Preview:
    """Shows pictures. When their size changes, the bottom right corner stays in place."""

    def __init__(self) -> None:
        cv2.namedWindow(TITLE, cv2.WINDOW_AUTOSIZE)
        cv2.setWindowProperty(TITLE, cv2.WND_PROP_TOPMOST, 1)
        self.handle = win32gui.FindWindow(_WINDOW_CLASS, TITLE)
        self._size: tuple[int, ...] | None = None

    def show(self, picture: np.ndarray) -> None:
        if picture.shape == self._size or not self.handle:
            cv2.imshow(TITLE, picture)
            return
        work_area = win32api.GetMonitorInfo(
            win32api.MonitorFromWindow(self.handle, win32con.MONITOR_DEFAULTTONEAREST)
        )["Work"]
        if self._size is None:
            right, bottom = work_area[2] - _MARGIN, work_area[3] - _MARGIN
        else:
            _, _, right, bottom = win32gui.GetWindowRect(self.handle)
        cv2.imshow(TITLE, picture)
        self._size = picture.shape
        left, top, new_right, new_bottom = win32gui.GetWindowRect(self.handle)
        x = max(work_area[0], right - (new_right - left))
        y = max(work_area[1], bottom - (new_bottom - top))
        flags = win32con.SWP_NOSIZE | win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE
        win32gui.SetWindowPos(self.handle, 0, x, y, 0, 0, flags)

    def key(self) -> str:
        """Return the pressed key in lower case, or "" if there is none."""
        code = cv2.waitKey(1)
        return "" if code < 0 else chr(code & 0xFF).lower()

    def is_open(self) -> bool:
        return cv2.getWindowProperty(TITLE, cv2.WND_PROP_VISIBLE) >= 1
