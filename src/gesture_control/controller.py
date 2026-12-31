"""Connects the engine's events to actions, and keeps the message shown in the preview."""

import time
from collections.abc import Callable

from gesture_control.actions import ActionError
from gesture_control.actions.apps import AppCloser
from gesture_control.actions.performer import Performer
from gesture_control.actions.windows import Window
from gesture_control.actions.worker import Worker
from gesture_control.config import Action, ActionKind, Settings
from gesture_control.engine import Event, EventKind

MESSAGE_SECONDS = 3
# Don't close a window long after the countdown, when the user may be working in it again.
CLOSE_DEADLINE = 1.0


class Messages:
    """Holds the newest message until it is old. Any thread may add one."""

    def __init__(self, clock: Callable[[], float] = time.perf_counter) -> None:
        self._clock = clock
        self._newest = ("", 0.0)

    def say(self, text: str) -> None:
        self._newest = (text, self._clock() + MESSAGE_SECONDS)

    def current(self) -> str:
        text, ends = self._newest
        return text if self._clock() < ends else ""


class Controller:
    """Carries out what the engine decides. Without a worker it only says what would happen."""

    def __init__(
        self,
        settings: Settings,
        messages: Messages,
        performer: Performer,
        closer: AppCloser,
        worker: Worker | None,
    ) -> None:
        self._settings = settings
        self._messages = messages
        self._performer = performer
        self._closer = closer
        self._worker = worker
        self.closing: Window | None = None  # what the countdown is about to close

    def handle(self, event: Event) -> bool:
        """Carry out an event. Return False if a countdown must stop."""
        match event.kind:
            case EventKind.SIGN if event.sign in self._settings.signs:
                self._do(self._settings.signs[event.sign])
            case EventKind.APP_CHOSEN if event.app is not None:
                self._do(Action(ActionKind.OPEN, self._settings.apps[event.app]))
            case EventKind.CLOSE_STARTED:
                return self._start_closing()
            case EventKind.CLOSE_NOW if self.closing:
                self._close(self.closing)
                self.closing = None
            case EventKind.CLOSE_CANCELLED:
                self.closing = None
                self._messages.say("Cancelled, nothing was closed")
        return True

    def _start_closing(self) -> bool:
        try:
            self.closing = self._closer.find_target()
        except ActionError as error:
            self._messages.say(str(error))
            return False
        return True

    def _close(self, target: Window) -> None:
        deadline = time.perf_counter() + CLOSE_DEADLINE

        def close() -> str:
            if time.perf_counter() > deadline:
                raise ActionError("That took too long, so nothing was closed")
            return self._closer.close(target)

        self._submit(f"Close {target.short_name}", close)

    def _do(self, action: Action) -> None:
        self._submit(str(action), lambda: self._performer.perform(action))

    def _submit(self, what: str, action: Callable[[], str]) -> None:
        if self._worker is None:
            print(f"Dry run: {what}")
            self._messages.say(f"Dry run: {what}")
        elif not self._worker.submit(action):
            self._messages.say("Still busy with the last action")
