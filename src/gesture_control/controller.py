"""Connects the engine's events to actions, and keeps the message shown in the preview."""

import time
from collections.abc import Callable

from gesture_control.config import Action, ActionKind, Settings
from gesture_control.engine import Event, EventKind

MESSAGE_SECONDS = 3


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
    """Carries out what the engine decides. In a dry run it only says what would happen."""

    def __init__(self, settings: Settings, messages: Messages) -> None:
        self._settings = settings
        self._messages = messages

    def handle(self, event: Event) -> None:
        match event.kind:
            case EventKind.SIGN if event.sign in self._settings.signs:
                self._do(self._settings.signs[event.sign])
            case EventKind.APP_CHOSEN if event.app is not None:
                self._do(Action(ActionKind.OPEN, self._settings.apps[event.app]))
            case EventKind.CLOSE_NOW:
                self._would("Close the app in front")
            case EventKind.CLOSE_CANCELLED:
                self._messages.say("Cancelled, nothing was closed")

    def _do(self, action: Action) -> None:
        self._would(str(action))

    def _would(self, what: str) -> None:
        print(f"Dry run: {what}")
        self._messages.say(f"Dry run: {what}")
