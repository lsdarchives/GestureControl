"""Carries out one action. It runs on the worker's thread."""

from collections.abc import Iterable

from gesture_control.actions.apps import AppOpener
from gesture_control.actions.media import Video, press_mute, press_volume_down, press_volume_up
from gesture_control.config import Action, ActionKind, App


class Performer:
    """Does what an action says and returns a short message about it."""

    def __init__(
        self, skip_seconds: float, video: Video | None = None, opener: AppOpener | None = None
    ) -> None:
        self._skip_seconds = skip_seconds
        self._video = video or Video()
        self._opener = opener or AppOpener()

    def prepare(self, apps: Iterable[App]) -> str:
        """Look up the apps at startup. Return "Ready", or which ones are missing."""
        return self._opener.check(apps)

    def perform(self, action: Action) -> str:
        match action.kind:
            case ActionKind.PLAY_PAUSE:
                return self._video.play_or_pause()
            case ActionKind.SKIP_FORWARD:
                return self._video.skip(self._skip_seconds)
            case ActionKind.SKIP_BACK:
                return self._video.skip(-self._skip_seconds)
            case ActionKind.VOLUME_UP:
                press_volume_up()
            case ActionKind.VOLUME_DOWN:
                press_volume_down()
            case ActionKind.MUTE:
                press_mute()
            case ActionKind.OPEN if action.app:
                return self._opener.open(action.app)
        return str(action)
