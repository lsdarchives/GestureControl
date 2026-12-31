import pytest

from gesture_control import controller as controller_module
from gesture_control.actions import ActionError
from gesture_control.actions.windows import Window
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


NOTEPAD = Window(7, "Untitled - Notepad", process_id=70, program="notepad.exe", app_id="")


class FakeCloser:
    """Has Notepad in front, unless the window in front is protected."""

    def __init__(self, protected: bool = False) -> None:
        self.protected = protected
        self.closed: list[Window] = []

    def find_target(self) -> Window:
        if self.protected:
            raise ActionError("Windows itself can't be closed")
        return NOTEPAD

    def close(self, target: Window) -> str:
        self.closed.append(target)
        return "Closed"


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
    controller = Controller(load_settings(), Messages(), FakePerformer(), FakeCloser(), worker=None)

    controller.handle(Event(EventKind.SIGN, sign=Sign.PALM))
    controller.handle(Event(EventKind.APP_CHOSEN, app=0))
    controller.handle(Event(EventKind.CLOSE_STARTED))
    controller.handle(Event(EventKind.CLOSE_NOW))

    assert capsys.readouterr().out.splitlines() == [
        "Dry run: Play or pause",
        "Dry run: Open YouTube",
        "Dry run: Close Notepad",
    ]


def test_signs_do_their_action():
    performer = FakePerformer()
    controller = Controller(load_settings(), Messages(), performer, FakeCloser(), InstantWorker())

    controller.handle(Event(EventKind.SIGN, sign=Sign.THUMB_UP))
    controller.handle(Event(EventKind.APP_CHOSEN, app=1))

    assert performer.done == ["Volume up", "Open VS Code"]


def test_a_busy_worker_is_reported():
    messages = Messages()
    controller = Controller(
        load_settings(), messages, FakePerformer(), FakeCloser(), InstantWorker(busy=True)
    )

    controller.handle(Event(EventKind.SIGN, sign=Sign.PALM))

    assert messages.current() == "Still busy with the last action"


def closing_controller(closer: FakeCloser, messages: Messages, worker=None) -> Controller:
    return Controller(load_settings(), messages, FakePerformer(), closer, worker or InstantWorker())


def test_the_countdown_closes_the_window_that_was_in_front():
    closer = FakeCloser()
    controller = closing_controller(closer, Messages())

    assert controller.handle(Event(EventKind.CLOSE_STARTED))
    assert controller.closing is NOTEPAD
    controller.handle(Event(EventKind.CLOSE_NOW))

    assert (closer.closed, controller.closing) == ([NOTEPAD], None)


def test_a_protected_window_stops_the_countdown():
    messages = Messages()
    controller = closing_controller(FakeCloser(protected=True), messages)

    assert not controller.handle(Event(EventKind.CLOSE_STARTED))
    assert messages.current() == "Windows itself can't be closed"


def test_a_cancelled_countdown_closes_nothing():
    closer = FakeCloser()
    controller = closing_controller(closer, Messages())

    controller.handle(Event(EventKind.CLOSE_STARTED))
    controller.handle(Event(EventKind.CLOSE_CANCELLED))
    controller.handle(Event(EventKind.CLOSE_NOW))

    assert closer.closed == []


def test_a_close_that_waited_too_long_is_dropped(monkeypatch):
    waiting = []

    class LateWorker:
        def submit(self, action) -> bool:
            waiting.append(action)
            return True

    closer = FakeCloser()
    controller = closing_controller(closer, Messages(), LateWorker())
    monkeypatch.setattr(controller_module, "CLOSE_DEADLINE", -1)
    controller.handle(Event(EventKind.CLOSE_STARTED))
    controller.handle(Event(EventKind.CLOSE_NOW))

    with pytest.raises(ActionError, match="took too long"):
        waiting[0]()
    assert closer.closed == []
