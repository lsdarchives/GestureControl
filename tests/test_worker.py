import threading

from gesture_control.actions import ActionError
from gesture_control.actions.worker import MAX_WAITING, Worker


class Said:
    """Collects messages and can wait for the next one."""

    def __init__(self) -> None:
        self.messages: list[str] = []
        self._new = threading.Semaphore(0)

    def __call__(self, message: str) -> None:
        self.messages.append(message)
        self._new.release()

    def wait(self) -> None:
        assert self._new.acquire(timeout=5)


def test_actions_run_on_another_thread_and_report_back():
    said = Said()
    with Worker(said) as worker:
        worker.submit(lambda: threading.current_thread().name)
        said.wait()

    assert said.messages == ["actions"]


def test_a_failing_action_does_not_stop_the_next_one(capsys):
    def expected() -> str:
        raise ActionError("No video is open in a browser")

    def unexpected() -> str:
        raise ValueError("a bug")

    said = Said()
    with Worker(said) as worker:
        for action in (expected, unexpected, lambda: "Paused"):
            worker.submit(action)
            said.wait()

    assert said.messages == [
        "No video is open in a browser",
        "That didn't work, see the terminal",
        "Paused",
    ]
    assert "a bug" in capsys.readouterr().err


def test_a_busy_worker_refuses_more_and_drops_the_rest_when_closing():
    said, started, finish = Said(), threading.Event(), threading.Event()

    def slow() -> str:
        started.set()
        finish.wait(5)
        return "slow"

    worker = Worker(said)
    worker.submit(slow)
    started.wait(5)
    accepted = [worker.submit(lambda: "waiting") for _ in range(MAX_WAITING + 1)]
    worker._stopping.set()
    finish.set()
    worker.close()

    assert accepted == [True] * MAX_WAITING + [False]
    assert said.messages == ["slow"]
