"""Plays, pauses and skips the video in the browser, and changes the volume."""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any, NamedTuple

import win32api
import win32con
from winrt.windows.media.control import (
    GlobalSystemMediaTransportControlsSessionManager as SessionManager,
)
from winrt.windows.media.control import (
    GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status,
)

from gesture_control.actions import ActionError

# Windows names the app that plays, not the website. Firefox uses a number as its name.
_BROWSERS = ("msedge", "chrome", "firefox", "308046b0af4a39cb", "brave", "opera", "vivaldi")
_TICKS_PER_SECOND = 10_000_000
_WAIT_SECONDS = 3
# The browser needs a moment to report its new position after a skip.
_SKIP_MEMORY = timedelta(seconds=3)


class Skip(NamedTuple):
    """The last skip, for working out where the video is before the browser reports it."""

    session: str
    target: timedelta
    time: datetime


async def _request_sessions() -> tuple[Any, list[Any]]:
    """Return the session Windows treats as current, and all sessions."""
    manager = await SessionManager.request_async()
    return manager.get_current_session(), list(manager.get_sessions())


class Video:
    """Controls the browser's video through Windows, so its window can stay in the background."""

    def __init__(
        self,
        request_sessions: Callable[[], Awaitable[tuple[Any, list[Any]]]] = _request_sessions,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._request_sessions = request_sessions
        self._now = now
        self._last_skip: Skip | None = None

    def play_or_pause(self) -> str:
        return self._run(self._play_or_pause())

    def skip(self, seconds: float) -> str:
        """Skip forward, or back if seconds is negative."""
        return self._run(self._skip(seconds))

    def _run(self, action: Any) -> str:
        async def with_time_limit() -> str:
            return await asyncio.wait_for(action, _WAIT_SECONDS)

        try:
            return asyncio.run(with_time_limit())
        except TimeoutError:
            raise ActionError("The browser didn't answer in time") from None

    async def _play_or_pause(self) -> str:
        session = await self._find_session()
        if _is_playing(session):
            worked, message = await session.try_pause_async(), "Paused"
        else:
            worked, message = await session.try_play_async(), "Playing"
        if not worked:
            raise ActionError("The browser refused that")
        return message

    async def _skip(self, seconds: float) -> str:
        session = await self._find_session()
        timeline = session.get_timeline_properties()
        length = timeline.end_time - timeline.start_time
        controls = session.get_playback_info().controls
        if not controls.is_playback_position_enabled or length <= timedelta(0):
            raise ActionError("This video can't be skipped")

        target = self._position(session, timeline) + timedelta(seconds=seconds)
        target = min(max(target, timeline.start_time), timeline.end_time)
        ticks = round(target.total_seconds() * _TICKS_PER_SECOND)
        if not await session.try_change_playback_position_async(ticks):
            raise ActionError("The browser refused to skip")
        self._last_skip = Skip(session.source_app_user_model_id, target, self._now())
        return f"Skipped {'forward' if seconds > 0 else 'back'} {abs(seconds):g} seconds"

    def _position(self, session: Any, timeline: Any) -> timedelta:
        """Return where the video is now. Windows only reports where it was at the last update."""
        now = self._now()
        position, updated = timeline.position, timeline.last_updated_time
        last = self._last_skip
        if (
            last
            and last.session == session.source_app_user_model_id
            and updated <= last.time
            and now - last.time < _SKIP_MEMORY
        ):
            position, updated = last.target, last.time
        if not _is_playing(session):
            return position
        rate = session.get_playback_info().playback_rate or 1.0
        moved = max(now - updated, timedelta(0)) * rate
        # An update that is too old to be true would skip straight to the end.
        return position + moved if position + moved <= timeline.end_time else position

    async def _find_session(self) -> Any:
        """Return the browser's session: a playing one first, then the most recent one."""
        current, sessions = await self._request_sessions()
        browsers = [session for session in sessions if _is_browser(session)]
        for session in browsers:
            if _is_playing(session):
                return session
        if current and _is_browser(current):
            return current
        if browsers:
            return browsers[0]
        raise ActionError("No video is open in a browser")


def press_volume_up() -> None:
    _press(win32con.VK_VOLUME_UP)


def press_volume_down() -> None:
    _press(win32con.VK_VOLUME_DOWN)


def press_mute() -> None:
    _press(win32con.VK_VOLUME_MUTE)


def _press(key: int) -> None:
    win32api.keybd_event(key, 0, win32con.KEYEVENTF_EXTENDEDKEY, 0)
    win32api.keybd_event(key, 0, win32con.KEYEVENTF_EXTENDEDKEY | win32con.KEYEVENTF_KEYUP, 0)


def _is_browser(session: Any) -> bool:
    name = session.source_app_user_model_id.casefold()
    return any(browser in name for browser in _BROWSERS)


def _is_playing(session: Any) -> bool:
    return session.get_playback_info().playback_status == Status.PLAYING
