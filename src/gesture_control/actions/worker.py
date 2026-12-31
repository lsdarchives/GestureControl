"""Runs actions on their own thread, so a slow one never freezes the camera."""

import queue
import threading
import traceback
from collections.abc import Callable
from typing import Self

import pythoncom

from gesture_control.actions import ActionError

# Keep the queue short, so held signs don't go on working after they are let go.
MAX_WAITING = 2


class Worker:
    """Runs one action at a time and reports how each one went."""

    def __init__(self, say: Callable[[str], None]) -> None:
        self._say = say
        self._waiting: queue.Queue[Callable[[], str]] = queue.Queue(MAX_WAITING)
        self._stopping = threading.Event()
        self._thread = threading.Thread(target=self._run, name="actions", daemon=True)
        self._thread.start()

    def submit(self, action: Callable[[], str]) -> bool:
        """Add an action, which returns the message to show. Return False if it's too busy."""
        try:
            self._waiting.put_nowait(action)
        except queue.Full:
            return False
        return True

    def close(self) -> None:
        """Stop after the current action. Actions that are still waiting are dropped."""
        self._stopping.set()
        self._thread.join(timeout=3)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _run(self) -> None:
        pythoncom.CoInitialize()  # Windows needs this on each thread that looks up apps
        try:
            while not self._stopping.is_set():
                try:
                    action = self._waiting.get(timeout=0.1)
                except queue.Empty:
                    continue
                self._say(self._try(action))
        finally:
            pythoncom.CoUninitialize()

    def _try(self, action: Callable[[], str]) -> str:
        try:
            return action()
        except ActionError as error:
            return str(error)
        except Exception:  # one broken action must not stop all the others
            traceback.print_exc()
            return "That didn't work, see the terminal"
