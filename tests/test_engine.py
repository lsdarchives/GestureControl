import subprocess
import sys

import pytest

from gesture_control.engine import MAX_PAUSE, Engine, Event, EventKind, Mode, Rule, Timing
from gesture_control.hand_shapes import Sign

STEP = 1 / 30
RULES = {
    Sign.PALM: Rule(hold=0.8),
    Sign.THUMB_UP: Rule(hold=0.5, repeat=0.2),
    Sign.PHONE: Rule(hold=0.5),
}
MIDDLE = (0.5, 0.6)  # not over any tile


class Player:
    """Shows signs to the engine at 30 readings a second, with a fake clock."""

    def __init__(self, apps: int = 5) -> None:
        self.engine = Engine(RULES, apps, Timing())
        self.now = 100.0
        self.events: list[Event] = []

    def show(
        self, sign: Sign | None, seconds: float, pointer: tuple[float, float] = MIDDLE
    ) -> list[Event]:
        events: list[Event] = []
        for _ in range(round(seconds / STEP)):
            self.now += STEP
            events += self.engine.update(sign, pointer if sign else None, self.now)
        self.events += events
        return events

    def kinds(self) -> list[EventKind]:
        return [event.kind for event in self.events]


@pytest.fixture
def player() -> Player:
    return Player()


def signs(events: list[Event]) -> list[Sign | None]:
    return [event.sign for event in events if event.kind is EventKind.SIGN]


# Holding signs


def test_a_sign_counts_once_after_its_hold(player):
    assert signs(player.show(Sign.PHONE, 0.4)) == []
    assert signs(player.show(Sign.PHONE, 0.2)) == [Sign.PHONE]
    assert signs(player.show(Sign.PHONE, 3)) == []


def test_lowering_the_hand_and_showing_it_again_counts_again(player):
    player.show(Sign.PHONE, 1)
    player.show(None, 0.6)

    assert signs(player.show(Sign.PHONE, 1)) == [Sign.PHONE]


def test_volume_repeats_while_held(player):
    events = signs(player.show(Sign.THUMB_UP, 1.6))

    assert 5 <= len(events) <= 6  # one at 0.5 s, then one every 0.2 s


@pytest.mark.parametrize("flicker", [Sign.UNKNOWN, Sign.FIST, None])
def test_a_short_flicker_does_not_restart_the_hold(player, flicker):
    player.show(Sign.PHONE, 0.3)
    player.show(flicker, 0.07)

    assert signs(player.show(Sign.PHONE, 0.25)) == [Sign.PHONE]


@pytest.mark.parametrize("gone", [Sign.UNKNOWN, None])
def test_losing_sight_of_a_held_palm_does_not_pause_twice(player, gone):
    player.show(Sign.PALM, 1)
    player.show(gone, 0.3)
    player.show(Sign.PALM, 2)

    assert signs(player.events) == [Sign.PALM]


def test_signs_that_keep_changing_never_count(player):
    for _ in range(20):
        player.show(Sign.PHONE, 0.07)
        player.show(Sign.THUMB_UP, 0.07)

    assert player.events == []


def test_a_sign_without_an_action_does_nothing(player):
    assert player.show(Sign.V_SIGN, 3) == []


# Closing the hand


def test_palm_then_fist_closes_after_the_countdown(player):
    player.show(Sign.PALM, 0.5)
    player.show(Sign.FIST, 1.9)
    assert player.kinds() == [EventKind.CLOSE_STARTED]
    assert 0.8 < player.engine.progress < 1

    player.show(Sign.FIST, 3)
    assert player.kinds() == [EventKind.CLOSE_STARTED, EventKind.CLOSE_NOW]


def test_a_half_open_hand_between_palm_and_fist_is_fine(player):
    player.show(Sign.PALM, 0.5)
    player.show(Sign.UNKNOWN, 0.4)
    player.show(Sign.FIST, 2.2)

    assert EventKind.CLOSE_NOW in player.kinds()


def test_closing_the_hand_smoothly_does_not_pause_the_video(player):
    player.show(Sign.PALM, 0.6)
    player.show(Sign.UNKNOWN, 0.2)
    player.show(Sign.FIST, 2.5)

    assert signs(player.events) == []


def test_a_fist_without_a_palm_never_closes(player):
    player.show(Sign.UNKNOWN, 1)

    assert player.show(Sign.FIST, 10) == []


def test_a_fist_long_after_the_palm_does_not_close(player):
    player.show(Sign.PALM, 0.5)
    player.show(None, 1)

    assert player.show(Sign.FIST, 5) == []


def test_a_palm_that_only_flashed_by_does_not_count(player):
    player.show(Sign.PALM, 0.2)

    assert player.show(Sign.FIST, 5) == []


@pytest.mark.parametrize("after", [Sign.PALM, Sign.UNKNOWN, None, Sign.THUMB_UP])
def test_opening_or_lowering_the_hand_cancels(player, after):
    player.show(Sign.PALM, 0.5)
    player.show(Sign.FIST, 1.5)
    player.show(after, 0.45)

    assert player.kinds() == [EventKind.CLOSE_STARTED, EventKind.CLOSE_CANCELLED]


def test_a_cancelled_close_does_not_open_the_menu_or_pause(player):
    player.show(Sign.PALM, 0.5)
    player.show(Sign.FIST, 1)
    player.show(Sign.UNKNOWN, 0.2)
    player.show(Sign.PALM, 5)

    assert player.kinds() == [EventKind.CLOSE_STARTED, EventKind.CLOSE_CANCELLED]


def test_the_countdown_survives_a_short_flicker(player):
    player.show(Sign.PALM, 0.5)
    player.show(Sign.FIST, 1)
    player.show(Sign.UNKNOWN, 0.2)
    player.show(Sign.FIST, 1)

    assert EventKind.CLOSE_NOW in player.kinds()


def test_the_countdown_never_finishes_while_the_fist_is_out_of_sight(player):
    player.show(Sign.PALM, 0.5)
    player.show(Sign.FIST, 1.8)
    player.show(None, 3)

    assert EventKind.CLOSE_NOW not in player.kinds()


def test_a_long_pause_between_readings_cancels_the_countdown(player):
    player.show(Sign.PALM, 0.5)
    player.show(Sign.FIST, 1.5)
    player.now += MAX_PAUSE + 1
    player.show(Sign.FIST, 3)

    assert player.kinds() == [EventKind.CLOSE_STARTED, EventKind.CLOSE_CANCELLED]


def test_a_refused_close_stops_the_countdown(player):
    player.show(Sign.PALM, 0.5)
    player.show(Sign.FIST, 0.3)
    player.engine.refuse_close(player.now)
    player.show(Sign.FIST, 5)

    assert player.kinds() == [EventKind.CLOSE_STARTED]


def test_one_fist_closes_only_one_window(player):
    player.show(Sign.PALM, 0.5)
    player.show(Sign.FIST, 20)

    assert player.kinds().count(EventKind.CLOSE_NOW) == 1


# The app menu


def open_menu(player: Player) -> None:
    player.show(Sign.FIST, 0.5)
    player.show(Sign.PALM, 0.2)
    assert player.kinds() == [EventKind.MENU_OPENED]


def test_opening_the_hand_opens_the_menu_without_pausing(player):
    open_menu(player)
    player.show(Sign.PALM, 2)

    assert player.engine.mode is Mode.MENU
    assert signs(player.events) == []


def test_a_short_fist_does_not_open_the_menu(player):
    player.show(Sign.FIST, 0.2)
    player.show(Sign.PALM, 0.4)

    assert player.events == []


def test_keeping_the_hand_over_an_app_chooses_it_once(player):
    open_menu(player)
    player.show(Sign.PALM, 0.7)
    events = player.show(Sign.PALM, 5, pointer=(0.5, 0.1))

    assert events == [Event(EventKind.APP_CHOSEN, app=2)]


def test_the_menu_times_out(player):
    open_menu(player)
    player.show(Sign.PALM, 6)

    assert player.kinds() == [EventKind.MENU_OPENED, EventKind.MENU_CLOSED]


def test_a_fist_only_closes_the_menu(player):
    open_menu(player)
    player.show(Sign.PALM, 0.5)
    player.show(Sign.FIST, 5)

    assert player.kinds() == [EventKind.MENU_OPENED, EventKind.MENU_CLOSED]


def test_opening_the_hand_after_closing_the_menu_does_not_open_it_again(player):
    open_menu(player)
    player.show(Sign.FIST, 0.6)
    player.show(Sign.PALM, 0.5)

    assert player.kinds() == [EventKind.MENU_OPENED, EventKind.MENU_CLOSED]


def test_without_apps_there_is_no_menu():
    player = Player(apps=0)
    player.show(Sign.FIST, 0.5)
    player.show(Sign.PALM, 0.4)

    assert player.events == []


def test_reset_closes_the_menu_and_forgets_the_hand(player):
    open_menu(player)

    assert player.engine.reset() == [Event(EventKind.MENU_CLOSED)]
    assert player.engine.mode is Mode.READY


def test_the_gesture_logic_needs_no_camera_or_windows_packages():
    code = (
        "import sys, gesture_control.engine;"
        "bad = {'cv2', 'mediapipe', 'win32api', 'win32gui', 'winrt'} & set(sys.modules);"
        "sys.exit(', '.join(bad) or 0)"
    )

    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)

    assert result.returncode == 0, result.stderr


def test_a_hand_that_opens_over_an_app_and_stays_still_opens_nothing(player):
    over_an_app = (0.5, 0.1)
    player.show(Sign.FIST, 0.5, over_an_app)
    player.show(Sign.PALM, 8, over_an_app)

    assert player.kinds() == [EventKind.MENU_OPENED, EventKind.MENU_CLOSED]
