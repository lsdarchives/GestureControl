import pytest

from gesture_control.actions import ActionError
from gesture_control.actions.apps import AppOpener
from gesture_control.actions.windows import StartMenuApp, Window
from gesture_control.config import App

CODE = r"C:\Apps\VS Code\Code.exe"
EDGE = r"C:\Program Files\Edge\msedge.exe"
VS_CODE = App("VS Code", start_menu="Visual Studio Code")
WHATSAPP = App("WhatsApp", start_menu="WhatsApp")
EXPLORER = App("File Explorer", start_menu="File Explorer", new_window=True)
YOUTUBE = App("YouTube", start_menu="YouTube", link="https://www.youtube.com")


class FakeWindows:
    """Stands in for actions/windows.py and remembers what was asked."""

    def __init__(self, *windows: Window) -> None:
        self.windows = list(windows)
        self.allows_front = True
        self.look_ups = 0
        self.front: list[int] = []
        self.started: list[str] = []

    def start_menu_apps(self) -> list[StartMenuApp]:
        self.look_ups += 1
        return [
            StartMenuApp("Visual Studio Code", "Microsoft.VisualStudioCode", CODE),
            StartMenuApp("WhatsApp", "WhatsApp!App", ""),
            StartMenuApp("File Explorer", "Microsoft.Windows.Explorer", ""),
            StartMenuApp("FL Studio 20", "fl20", r"C:\FL\2025\FL64.exe"),
            StartMenuApp("FL Studio 2026", "fl2026", r"C:\FL\2026\FL64.exe"),
        ]

    def open_windows(self) -> list[Window]:
        return self.windows

    def bring_to_front(self, window: Window) -> bool:
        self.front.append(window.handle)
        return self.allows_front

    def start(self, target: str) -> None:
        self.started.append(target)


def window(handle: int, program: str = "", app_id: str = "", title: str = "A window") -> Window:
    return Window(handle, title, process_id=handle, program=program, app_id=app_id)


def test_an_app_that_is_closed_is_opened():
    api = FakeWindows(window(1, EDGE))

    assert AppOpener(api).open(VS_CODE) == "Opening VS Code"
    assert api.started == [r"shell:AppsFolder\Microsoft.VisualStudioCode"]


def test_an_open_app_comes_to_the_front_instead_of_opening_twice():
    api = FakeWindows(window(1, EDGE), window(2, CODE.upper()), window(3, CODE))

    assert AppOpener(api).open(VS_CODE) == "Switched to VS Code"
    assert (api.front, api.started) == ([2], [])


def test_a_store_app_is_found_by_its_app_id():
    api = FakeWindows(window(1, EDGE), window(2, r"C:\WindowsApps\WhatsApp.exe", "WhatsApp!App"))

    AppOpener(api).open(WHATSAPP)

    assert api.front == [2]


def test_windows_without_a_known_program_never_match_a_store_app():
    api = FakeWindows(window(1))

    AppOpener(api).open(WHATSAPP)

    assert (api.front, api.started) == ([], [r"shell:AppsFolder\WhatsApp!App"])


def test_file_explorer_always_opens_a_new_window():
    api = FakeWindows(window(1, r"C:\Windows\explorer.exe", "Microsoft.Windows.Explorer"))

    AppOpener(api).open(EXPLORER)

    assert (api.front, len(api.started)) == ([], 1)


def test_a_website_that_is_in_view_comes_to_the_front():
    api = FakeWindows(
        window(1, CODE, title="youtube.py - Visual Studio Code"),
        window(2, EDGE, title="A song - YouTube - Microsoft Edge"),
    )

    AppOpener(api).open(YOUTUBE)

    assert (api.front, api.started) == ([2], [])


def test_a_website_that_is_not_in_view_is_opened():
    api = FakeWindows(window(1, EDGE, title="News - Microsoft Edge"))

    AppOpener(api).open(YOUTUBE)

    assert api.started == ["https://www.youtube.com"]


def test_part_of_a_name_is_enough_when_only_one_app_matches():
    api = FakeWindows()

    AppOpener(api).open(App("Code", start_menu="studio code"))

    assert api.started == [r"shell:AppsFolder\Microsoft.VisualStudioCode"]


def test_an_exact_name_wins_and_an_unclear_one_is_refused():
    api = FakeWindows()
    opener = AppOpener(api)

    opener.open(App("FL", start_menu="FL Studio 20"))
    assert api.started == [r"shell:AppsFolder\fl20"]
    with pytest.raises(ActionError, match="Several apps match"):
        opener.open(App("FL", start_menu="FL Studio"))


def test_missing_apps_are_named_at_startup(capsys):
    api = FakeWindows()
    opener = AppOpener(api)

    assert opener.check([VS_CODE, YOUTUBE]) == "Ready"
    assert opener.check([VS_CODE, App("Spotify", start_menu="Spotify")]) == "Not found: Spotify"
    assert "isn't in the Start menu" in capsys.readouterr().out
    assert api.look_ups == 1


def test_windows_keeping_an_app_behind_is_explained():
    api = FakeWindows(window(1, CODE))
    api.allows_front = False

    with pytest.raises(ActionError, match="kept VS Code in the background"):
        AppOpener(api).open(VS_CODE)


def test_an_app_that_does_not_start_is_explained():
    api = FakeWindows()

    def fail(target: str) -> None:
        raise OSError("not found")

    api.start = fail

    with pytest.raises(ActionError, match="Couldn't open VS Code"):
        AppOpener(api).open(VS_CODE)
