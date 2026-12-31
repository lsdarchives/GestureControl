"""Decides when a sign counts: holds, repeats, opening and closing the hand, and the countdown.

It gets the sign and the time from outside, so it can be tested without a camera or a real clock.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum, auto

from gesture_control.hand_shapes import Sign
from gesture_control.menu import Menu

# How long a new sign must be seen before it replaces the old one. This hides brief flickers.
SETTLE = 0.12
# A fist or palm must be seen this long before opening or closing the hand counts.
CLEAR = 0.3
# The longest gap between the fist and the palm, while the hand is half open.
MOVE_GAP = 0.6
# A sign counts as let go after it has been gone this long.
RELEASE = 0.4
# With a longer pause between readings, nobody knows what the hand did, so start again.
MAX_PAUSE = 0.6


@dataclass(frozen=True)
class Rule:
    """How long to hold a sign, and how often it repeats while it is held."""

    hold: float
    repeat: float | None = None


@dataclass(frozen=True)
class Timing:
    close_hold: float = 2.0
    menu_hold: float = 1.0
    menu_timeout: float = 5.0


class Mode(Enum):
    READY = auto()
    IGNORING = auto()  # until the hand is lowered or makes another sign
    MENU = auto()
    CLOSING = auto()


class EventKind(Enum):
    SIGN = auto()  # a sign was held long enough
    MENU_OPENED = auto()
    MENU_CLOSED = auto()
    APP_CHOSEN = auto()
    CLOSE_STARTED = auto()
    CLOSE_CANCELLED = auto()
    CLOSE_NOW = auto()


@dataclass(frozen=True)
class Event:
    kind: EventKind
    sign: Sign | None = None
    app: int | None = None


class Engine:
    """Turns the signs seen over time into events."""

    def __init__(self, rules: Mapping[Sign, Rule], app_count: int, timing: Timing) -> None:
        self._rules = rules
        self._app_count = app_count
        self._timing = timing
        self._last_update: float | None = None
        self.menu: Menu | None = None
        self._start_again()

    def _start_again(self) -> None:
        self.mode = Mode.READY
        self.sign: Sign | None = None  # the current sign, without flickers
        self.progress = 0.0  # how far the current hold is, 0 to 1
        self.menu = None
        self._since = 0.0
        self._candidate: Sign | None = None
        self._candidate_since: float | None = None
        self._last_seen = 0.0  # when the watched sign was last seen
        self._fired: Sign | None = None  # the sign that already did its action
        self._next_repeat = 0.0
        self._ignored: Sign | None = None
        self._closing_since = 0.0
        self._palm_ended: float | None = None
        self._fist_ended: float | None = None

    def reset(self) -> list[Event]:
        """Forget everything, such as when the user pauses gesture control."""
        events = {
            Mode.MENU: [Event(EventKind.MENU_CLOSED)],
            Mode.CLOSING: [Event(EventKind.CLOSE_CANCELLED)],
        }.get(self.mode, [])
        self._start_again()
        self._last_update = None
        return events

    def refuse_close(self, now: float) -> None:
        """Stop the countdown, because this window must not be closed."""
        if self.mode is Mode.CLOSING:
            self._ignore(Sign.FIST, now)

    def update(
        self, seen: Sign | None, pointer: tuple[float, float] | None, now: float
    ) -> list[Event]:
        """Take one reading and return what happened.

        seen is None when no hand is in view. pointer is the place that picks an app in the menu.
        """
        events: list[Event] = []
        if self._last_update is not None and now - self._last_update > MAX_PAUSE:
            events = self.reset()
        self._last_update = now

        changed = self._settle(seen, now)
        if self.mode is Mode.CLOSING:
            events += self._count_down(seen, now)
        elif self.mode is Mode.MENU:
            events += self._choose_app(seen, pointer, now)
        elif self.mode is Mode.IGNORING:
            self._wait_for_change(seen, now)
        else:
            events += self._watch_hand(seen, changed, now)
        return events

    def _settle(self, seen: Sign | None, now: float) -> bool:
        """Update the current sign. Return True if it changed."""
        if seen == self.sign:
            self._candidate_since = None
            return False
        if self._candidate_since is None or seen != self._candidate:
            self._candidate, self._candidate_since = seen, now
        if now - self._candidate_since < SETTLE:
            return False

        # Remember a clear palm or fist, because the next sign may complete a movement.
        if self.mode is Mode.READY and self._candidate_since - self._since >= CLEAR:
            if self.sign is Sign.PALM:
                self._palm_ended = self._candidate_since
            elif self.sign is Sign.FIST:
                self._fist_ended = self._candidate_since
        self.sign, self._since = seen, self._candidate_since
        self._candidate_since = None
        return True

    def _watch_hand(self, seen: Sign | None, changed: bool, now: float) -> list[Event]:
        if changed and self.sign is Sign.FIST and self._just_ended(self._palm_ended):
            self.mode = Mode.CLOSING
            self._closing_since = self._since
            self._last_seen = now
            self.progress = 0.0
            return [Event(EventKind.CLOSE_STARTED)]
        if (
            changed
            and self.sign is Sign.PALM
            and self._just_ended(self._fist_ended)
            and self._app_count
        ):
            self.mode = Mode.MENU
            self.progress = 0.0
            self.menu = Menu(
                self._app_count, self._timing.menu_hold, self._timing.menu_timeout, now
            )
            return [Event(EventKind.MENU_OPENED)]
        return self._hold(seen, now)

    def _just_ended(self, ended: float | None) -> bool:
        return ended is not None and self._since - ended <= MOVE_GAP

    def _hold(self, seen: Sign | None, now: float) -> list[Event]:
        if self._fired is not None and self._let_go(self._fired, seen, now):
            self._fired = None

        self.progress = 0.0
        rule = self._rules.get(self.sign) if self.sign else None
        # Never act on a sign that isn't in the newest reading.
        if rule is None or seen != self.sign:
            return []
        if self._fired == self.sign:
            self.progress = 1.0
            if rule.repeat is None or now < self._next_repeat:
                return []
        else:
            self.progress = min(1.0, (now - self._since) / rule.hold)
            if self.progress < 1:
                return []
        self._fired = self.sign
        self._last_seen = now
        self._next_repeat = now + (rule.repeat or 0)
        return [Event(EventKind.SIGN, sign=self.sign)]

    def _let_go(self, sign: Sign, seen: Sign | None, now: float) -> bool:
        """Return True once the hand is lowered or clearly makes another sign."""
        if seen == sign:
            self._last_seen = now
        if self.sign not in (None, Sign.UNKNOWN, sign):
            return True
        return now - self._last_seen >= RELEASE

    def _ignore(self, sign: Sign, now: float) -> None:
        self.mode = Mode.IGNORING
        self.menu = None
        self.progress = 0.0
        self._ignored = sign
        self._last_seen = now
        self._fired = self._palm_ended = self._fist_ended = None

    def _wait_for_change(self, seen: Sign | None, now: float) -> None:
        if self._ignored is None or self._let_go(self._ignored, seen, now):
            self.mode = Mode.READY
            self._ignored = None
            # The new sign starts its hold now, not while it was being ignored.
            self._since = now

    def _count_down(self, seen: Sign | None, now: float) -> list[Event]:
        if self._let_go(Sign.FIST, seen, now):
            # The hand usually ends up open here. Ignore that palm, or it would pause the video.
            self._ignore(Sign.PALM, now)
            return [Event(EventKind.CLOSE_CANCELLED)]
        self.progress = min(1.0, (now - self._closing_since) / self._timing.close_hold)
        if self.progress < 1 or seen is not Sign.FIST:
            return []
        self._ignore(Sign.FIST, now)
        return [Event(EventKind.CLOSE_NOW)]

    def _choose_app(
        self, seen: Sign | None, pointer: tuple[float, float] | None, now: float
    ) -> list[Event]:
        assert self.menu is not None
        if self.sign is Sign.FIST and now - self._since >= CLEAR:
            self._ignore(Sign.FIST, now)
            return [Event(EventKind.MENU_CLOSED)]
        app = self.menu.update(pointer if seen is not None else None, now)
        if app is not None:
            self._ignore(Sign.PALM, now)
            return [Event(EventKind.APP_CHOSEN, app=app)]
        if self.menu.expired(now):
            self._ignore(Sign.PALM, now)
            return [Event(EventKind.MENU_CLOSED)]
        return []
