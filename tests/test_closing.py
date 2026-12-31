import pytest
import pywintypes

from gesture_control.actions import ActionError
from gesture_control.actions.apps import AppCloser
from gesture_control.actions.windows import Window

OWN_PROCESS, TERMINAL_WINDOW = 500, 900


def window(handle: int = 1, title: str = "Untitled - Notepad", **details) -> Window:
    details = {"process_id": 10, "program": r"C:\Windows\notepad.exe", "app_id": ""} | details
    return Window(handle, title, **details)


def edge() -> Window:
    # Edge really has an invisible character between these words.
    return window(title="Cats - YouTube - Microsoft\u200b Edge", program=r"C:\Edge\msedge.exe")


class FakeWindows:
    def __init__(self, front: Window | None) -> None:
        self.front = front
        self.keys_held = False
        self.allowed = True
        self.did: list[str] = []

    def front_window(self) -> Window | None:
        return self.front

    def own_processes(self) -> set[int]:
        return {OWN_PROCESS}

    def terminal_window(self) -> int:
        return TERMINAL_WINDOW

    def other_keys_held(self) -> bool:
        return self.keys_held

    def ask_to_close(self, target: Window) -> None:
        if not self.allowed:
            raise pywintypes.error(5, "PostMessage", "Access is denied.")
        self.did.append(f"asked {target.handle}")

    def close_browser_tab(self) -> None:
        self.did.append("closed tab")


def test_an_app_is_asked_to_close():
    api = FakeWindows(window())
    closer = AppCloser(None, api)

    assert closer.close(closer.find_target()) == "Asked Notepad to close"
    assert api.did == ["asked 1"]


def test_only_the_tab_closes_in_a_browser():
    api = FakeWindows(edge())
    closer = AppCloser(None, api)

    assert closer.close(closer.find_target()) == "Closed a tab in Microsoft Edge"
    assert api.did == ["closed tab"]


@pytest.mark.parametrize(
    ("front", "reason"),
    [
        (None, "No app is in front"),
        (window(kind="Progman"), "Windows itself"),
        (window(kind="WorkerW"), "Windows itself"),
        (window(kind="Shell_TrayWnd"), "Windows itself"),
        (window(kind="Windows.UI.Core.CoreWindow"), "Windows itself"),
        (window(process_id=OWN_PROCESS), "runs in this window"),
        (window(TERMINAL_WINDOW), "runs in this window"),
    ],
)
def test_protected_windows_are_refused(front, reason):
    with pytest.raises(ActionError, match=reason):
        AppCloser(None, FakeWindows(front)).find_target()


def test_the_window_the_app_was_started_from_is_refused():
    terminal, other = window(1, "Terminal"), window(2)
    api = FakeWindows(terminal)
    closer = AppCloser(terminal, api)

    with pytest.raises(ActionError, match="runs in this window"):
        closer.find_target()
    api.front = other
    assert closer.find_target() is other


def test_file_explorer_may_be_closed():
    explorer = window(title="Downloads - File Explorer", kind="CabinetWClass")

    assert AppCloser(None, FakeWindows(explorer)).find_target() is explorer


@pytest.mark.parametrize("now_in_front", [window(2, "New message - Chat"), None])
def test_nothing_closes_when_the_front_window_changed(now_in_front):
    api = FakeWindows(window())
    closer = AppCloser(None, api)
    target = closer.find_target()
    api.front = now_in_front

    with pytest.raises(ActionError):
        closer.close(target)
    assert api.did == []


def test_a_held_key_stops_the_tab_from_closing():
    api = FakeWindows(edge())
    api.keys_held = True
    closer = AppCloser(None, api)

    with pytest.raises(ActionError, match="keyboard"):
        closer.close(closer.find_target())
    assert api.did == []


def test_a_window_with_more_rights_is_explained():
    api = FakeWindows(window())
    api.allowed = False
    closer = AppCloser(None, api)

    with pytest.raises(ActionError, match="doesn't allow closing Notepad"):
        closer.close(closer.find_target())


@pytest.mark.parametrize(
    ("title", "name"),
    [
        ("Untitled - Notepad", "Notepad"),
        ("Calculator", "Calculator"),
        ("", "notepad"),
        ("A very long window title without an end", "A very long window titl..."),
    ],
)
def test_short_names(title, name):
    assert window(title=title).short_name == name
