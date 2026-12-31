import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from gesture_control.actions import ActionError, media, performer
from gesture_control.actions.media import Status, Video
from gesture_control.actions.performer import Performer
from gesture_control.config import Action, ActionKind

START = datetime(2026, 1, 1, tzinfo=UTC)


class FakeSession:
    """A video of 100 seconds that behaves like a browser's media session."""

    def __init__(
        self, app: str = "MSEdge", status: Status = Status.PLAYING, position: float = 50
    ) -> None:
        self.source_app_user_model_id = app
        self.status = status
        self.position = position
        self.length = 100.0
        self.updated = START
        self.can_skip = True
        self.accepts = True
        self.asked: list[str | float] = []

    def get_playback_info(self) -> SimpleNamespace:
        controls = SimpleNamespace(is_playback_position_enabled=self.can_skip)
        rate = 1.0 if self.status == Status.PLAYING else 0.0
        return SimpleNamespace(playback_status=self.status, playback_rate=rate, controls=controls)

    def get_timeline_properties(self) -> SimpleNamespace:
        return SimpleNamespace(
            position=timedelta(seconds=self.position),
            start_time=timedelta(0),
            end_time=timedelta(seconds=self.length),
            last_updated_time=self.updated,
        )

    async def try_pause_async(self) -> bool:
        self.asked.append("pause")
        return self.accepts

    async def try_play_async(self) -> bool:
        self.asked.append("play")
        return self.accepts

    async def try_change_playback_position_async(self, ticks: int) -> bool:
        self.asked.append(ticks / 10_000_000)
        return self.accepts


class Clock:
    def __init__(self, seconds: float = 0) -> None:
        self.seconds = seconds

    def __call__(self) -> datetime:
        return START + timedelta(seconds=self.seconds)


def video(*sessions: FakeSession, clock: Clock | None = None, current: int = 0) -> Video:
    async def request() -> tuple[FakeSession | None, list[FakeSession]]:
        return (sessions[current] if sessions else None), list(sessions)

    return Video(request, clock or Clock())


def test_a_playing_video_is_paused_and_a_paused_one_is_played():
    playing, paused = FakeSession(), FakeSession(status=Status.PAUSED)

    assert video(playing).play_or_pause() == "Paused"
    assert video(paused).play_or_pause() == "Playing"
    assert (playing.asked, paused.asked) == (["pause"], ["play"])


def test_skipping_adds_the_time_since_the_last_update():
    session = FakeSession(position=50)

    video(session, clock=Clock(4)).skip(10)

    assert session.asked == [64]


def test_a_paused_video_does_not_move_on():
    session = FakeSession(position=50, status=Status.PAUSED)

    video(session, clock=Clock(500)).skip(-10)

    assert session.asked == [40]


@pytest.mark.parametrize(("position", "seconds", "expected"), [(4, -10, 0), (95, 10, 100)])
def test_skipping_stops_at_the_start_and_the_end(position, seconds, expected):
    session = FakeSession(position=position)

    video(session).skip(seconds)

    assert session.asked == [expected]


def test_repeated_skips_add_up_before_the_browser_reports_its_new_position():
    session, clock = FakeSession(position=20), Clock()
    player = video(session, clock=clock)

    player.skip(10)
    clock.seconds = 0.8
    player.skip(10)

    assert session.asked == [30, 40.8]


def test_a_new_position_from_the_browser_wins_over_the_last_skip():
    session, clock = FakeSession(position=20), Clock()
    player = video(session, clock=clock)

    player.skip(10)
    session.position, session.updated = 60, START + timedelta(seconds=1)
    clock.seconds = 1
    player.skip(10)

    assert session.asked == [30, 70]


def test_a_very_old_update_does_not_skip_to_the_end():
    session = FakeSession(position=50)
    session.updated = datetime(1601, 1, 1, tzinfo=UTC)

    video(session).skip(10)

    assert session.asked == [60]


def test_the_playing_browser_wins_and_music_apps_are_left_alone():
    music = FakeSession("Spotify.exe")
    paused = FakeSession("Chrome", Status.PAUSED)
    playing = FakeSession("MSEdge")

    video(music, paused, playing).play_or_pause()

    assert (music.asked, paused.asked, playing.asked) == ([], [], ["pause"])


@pytest.mark.parametrize("sessions", [[], [FakeSession("Spotify.exe")]])
def test_no_video_is_explained(sessions):
    with pytest.raises(ActionError, match="No video is open"):
        video(*sessions).play_or_pause()


def test_a_live_video_can_not_be_skipped():
    live = FakeSession()
    live.length = 0

    with pytest.raises(ActionError, match="can't be skipped"):
        video(live).skip(10)


def test_a_refusal_is_explained():
    session = FakeSession()
    session.accepts = False

    with pytest.raises(ActionError, match="refused"):
        video(session).play_or_pause()


def test_a_browser_that_never_answers_is_given_up_on(monkeypatch):
    monkeypatch.setattr(media, "_WAIT_SECONDS", 0.05)

    async def never() -> tuple[None, list]:
        await asyncio.sleep(60)
        return None, []

    with pytest.raises(ActionError, match="didn't answer"):
        Video(never).play_or_pause()


def test_volume_and_mute_press_their_own_key(monkeypatch):
    pressed = []
    for name in ("press_volume_up", "press_volume_down", "press_mute"):
        monkeypatch.setattr(performer, name, lambda name=name: pressed.append(name))
    actions = Performer(10, video())

    for kind in (ActionKind.VOLUME_UP, ActionKind.VOLUME_DOWN, ActionKind.MUTE):
        actions.perform(Action(kind))

    assert pressed == ["press_volume_up", "press_volume_down", "press_mute"]
