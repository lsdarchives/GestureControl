"""Carries out one action. It runs on the worker's thread."""

from gesture_control.actions import ActionError
from gesture_control.actions.media import Video, press_mute, press_volume_down, press_volume_up
from gesture_control.config import Action, ActionKind


class Performer:
    """Does what an action says and returns a short message about it."""

    def __init__(self, skip_seconds: float, video: Video | None = None) -> None:
        self._skip_seconds = skip_seconds
        self._video = video or Video()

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
            case ActionKind.OPEN:
                raise ActionError("Opening apps isn't built yet")
        return str(action)
