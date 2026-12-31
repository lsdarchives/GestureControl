from gesture_control.config import Action, load_settings
from gesture_control.controller import MESSAGE_SECONDS, Controller, Messages
from gesture_control.engine import Event, EventKind
from gesture_control.hand_shapes import Sign


class FakePerformer:
    """Remembers what it was asked to do."""

    def __init__(self) -> None:
        self.done: list[str] = []

    def perform(self, action: Action) -> str:
        self.done.append(str(action))
        return "Done"


class InstantWorker:
    """Runs actions straight away, or refuses them when it is busy."""

    def __init__(self, busy: bool = False) -> None:
        self.busy = busy

    def submit(self, action) -> bool:
        if not self.busy:
            action()
        return not self.busy


def test_messages_disappear():
    now = [10.0]
    messages = Messages(clock=lambda: now[0])

    messages.say("Mute or unmute")
    assert messages.current() == "Mute or unmute"
    now[0] += MESSAGE_SECONDS
    assert messages.current() == ""


def test_a_dry_run_says_what_would_happen(capsys):
    controller = Controller(load_settings(), Messages(), FakePerformer(), worker=None)

    controller.handle(Event(EventKind.SIGN, sign=Sign.PALM))
    controller.handle(Event(EventKind.APP_CHOSEN, app=0))
    controller.handle(Event(EventKind.CLOSE_NOW))

    assert capsys.readouterr().out.splitlines() == [
        "Dry run: Play or pause",
        "Dry run: Open YouTube",
        "Dry run: Close the app in front",
    ]


def test_signs_do_their_action():
    performer = FakePerformer()
    controller = Controller(load_settings(), Messages(), performer, InstantWorker())

    controller.handle(Event(EventKind.SIGN, sign=Sign.THUMB_UP))
    controller.handle(Event(EventKind.APP_CHOSEN, app=1))

    assert performer.done == ["Volume up", "Open VS Code"]


def test_a_busy_worker_is_reported():
    messages = Messages()
    controller = Controller(load_settings(), messages, FakePerformer(), InstantWorker(busy=True))

    controller.handle(Event(EventKind.SIGN, sign=Sign.PALM))

    assert messages.current() == "Still busy with the last action"
