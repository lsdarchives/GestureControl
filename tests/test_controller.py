from gesture_control.config import load_settings
from gesture_control.controller import MESSAGE_SECONDS, Controller, Messages
from gesture_control.engine import Event, EventKind
from gesture_control.hand_shapes import Sign


def test_messages_disappear():
    now = [10.0]
    messages = Messages(clock=lambda: now[0])

    messages.say("Mute or unmute")
    assert messages.current() == "Mute or unmute"
    now[0] += MESSAGE_SECONDS
    assert messages.current() == ""


def test_a_dry_run_says_what_would_happen(capsys):
    controller = Controller(load_settings(), Messages())

    controller.handle(Event(EventKind.SIGN, sign=Sign.PALM))
    controller.handle(Event(EventKind.APP_CHOSEN, app=0))
    controller.handle(Event(EventKind.CLOSE_NOW))

    assert capsys.readouterr().out.splitlines() == [
        "Dry run: Play or pause",
        "Dry run: Open YouTube",
        "Dry run: Close the app in front",
    ]
