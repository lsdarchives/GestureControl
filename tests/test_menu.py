import pytest

from gesture_control.menu import Menu, tiles


@pytest.mark.parametrize("count", [1, 3, 5, 8, 10])
def test_tiles_stay_in_the_picture_and_never_overlap(count):
    places = tiles(count)

    assert len(places) == count
    assert all(0 <= t.left < t.right <= 1 and 0 <= t.top < t.bottom <= 0.5 for t in places)
    for number, a in enumerate(places):
        for b in places[number + 1 :]:
            apart = a.right <= b.left or b.right <= a.left or a.bottom <= b.top or b.bottom <= a.top
            assert apart


def open_menu() -> Menu:
    """Return a menu that opened with the hand in the middle of the picture."""
    menu = Menu(5, hold=1, timeout=5, now=0)
    menu.update((0.5, 0.6), 0)
    return menu


def test_an_app_is_chosen_after_the_hold():
    menu = open_menu()

    assert menu.update((0.1, 0.1), 2) is None
    assert menu.update((0.1, 0.1), 2.9) is None
    assert menu.progress == pytest.approx(0.9)
    assert menu.update((0.1, 0.1), 3) == 0


def test_an_app_already_under_the_hand_does_not_open_by_itself():
    menu = Menu(5, hold=1, timeout=5, now=0)

    assert menu.update((0.1, 0.1), 0) is None
    assert menu.update((0.12, 0.11), 4) is None  # a hand is never perfectly still
    assert menu.hovered is None
    assert menu.expired(5)


def test_an_app_already_under_the_hand_opens_after_moving_away_and_back():
    menu = Menu(5, hold=1, timeout=5, now=0)

    menu.update((0.1, 0.1), 0)
    menu.update((0.1, 0.4), 1)
    menu.update((0.1, 0.1), 2)
    assert menu.update((0.1, 0.1), 3) == 0


def test_moving_to_another_app_starts_the_hold_again():
    menu = open_menu()

    menu.update((0.1, 0.1), 1)
    assert menu.update((0.3, 0.1), 2.5) is None
    assert menu.hovered == 1


def test_time_runs_out_unless_an_app_is_being_chosen():
    menu = open_menu()

    menu.update((0.1, 0.1), 4.5)
    assert not menu.expired(5.1)
    menu.update((0.1, 0.9), 5.2)
    assert menu.expired(5.2)
