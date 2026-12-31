"""Opens apps, brings them to the front when they are already open, and closes them safely."""

from collections.abc import Iterable
from typing import Any

import pywintypes

from gesture_control.actions import ActionError, windows
from gesture_control.actions.windows import BROWSERS, StartMenuApp, Window
from gesture_control.config import App

# The desktop, the taskbar, and parts of Windows such as the Start menu.
_PARTS_OF_WINDOWS = {
    "Progman",
    "WorkerW",
    "Shell_TrayWnd",
    "Shell_SecondaryTrayWnd",
    "Windows.UI.Core.CoreWindow",
    "XamlExplorerHostIslandWindow",
    "TopLevelWindowForOverflowXamlIsland",
}


class AppOpener:
    """Opens the apps from the settings. api is replaced in tests."""

    def __init__(self, api: Any = windows) -> None:
        self._api = api
        self._start_menu: list[StartMenuApp] | None = None

    def check(self, apps: Iterable[App]) -> str:
        """Look up all apps now, so a wrong name shows at startup and opening is quick."""
        missing = []
        for app in apps:
            try:
                if not app.link:
                    self._look_up(app)
            except ActionError as error:
                print(f"{error}. Check start_menu for this app in config.toml.")
                missing.append(app.name)
        return f"Not found: {', '.join(missing)}" if missing else "Ready"

    def open(self, app: App) -> str:
        if app.link:
            return self._open_link(app)
        found = self._look_up(app)
        if not app.new_window:
            for window in self._api.open_windows():
                if _belongs_to(window, found):
                    return self._switch_to(window, app)
        return self._start(f"shell:AppsFolder\\{found.app_id}", app)

    def _open_link(self, app: App) -> str:
        # Windows only knows the title of the tab in view, so a tab behind it isn't found.
        if not app.new_window:
            for window in self._api.open_windows():
                if (
                    window.program_name in BROWSERS
                    and app.name.casefold() in window.title.casefold()
                ):
                    return self._switch_to(window, app)
        return self._start(app.link, app)

    def _switch_to(self, window: Window, app: App) -> str:
        if not self._api.bring_to_front(window):
            raise ActionError(f"Windows kept {app.name} in the background")
        return f"Switched to {app.name}"

    def _start(self, target: str, app: App) -> str:
        try:
            self._api.start(target)
        except OSError as error:
            raise ActionError(f"Couldn't open {app.name}") from error
        return f"Opening {app.name}"

    def _look_up(self, app: App) -> StartMenuApp:
        """Find an app by its full name, or by part of it if only one app matches."""
        if self._start_menu is None:
            self._start_menu = self._api.start_menu_apps()
        wanted = app.start_menu.casefold()
        for found in self._start_menu:
            if found.name.casefold() == wanted:
                return found
        partly = [found for found in self._start_menu if wanted in found.name.casefold()]
        if len(partly) == 1:
            return partly[0]
        if partly:
            raise ActionError(f'Several apps match "{app.start_menu}"')
        raise ActionError(f'"{app.start_menu}" isn\'t in the Start menu')


class AppCloser:
    """Closes the window in front, but never Windows itself or the window this app runs in.

    started_from is the window that was in front when the app started. Some terminals, such as
    Git Bash, can't be found from this app's process, so that window is always protected too.
    """

    def __init__(self, started_from: Window | None, api: Any = windows) -> None:
        self._api = api
        self._own_processes = api.own_processes()
        self._own_windows = {api.terminal_window()}
        if started_from:
            self._own_windows.add(started_from.handle)

    def find_target(self) -> Window:
        """Return the window that would close. Raise ActionError if it must stay open."""
        window = self._api.front_window()
        if window is None:
            raise ActionError("No app is in front")
        if window.kind in _PARTS_OF_WINDOWS:
            raise ActionError("Windows itself can't be closed")
        if window.process_id in self._own_processes or window.handle in self._own_windows:
            raise ActionError("Gesture Control runs in this window")
        return window

    def close(self, target: Window) -> str:
        """Close the window that was in front when the countdown started, or a browser's tab."""
        # Another window may have come to the front since then, such as a new message.
        if self.find_target().handle != target.handle:
            raise ActionError("Another window came to the front, so nothing was closed")
        if target.program_name in BROWSERS:
            # Together with Shift, Ctrl+W would close every tab.
            if self._api.other_keys_held():
                raise ActionError("Let go of the keyboard first")
            self._api.close_browser_tab()
            return f"Closed a tab in {target.short_name}"
        try:
            self._api.ask_to_close(target)
        except pywintypes.error as error:
            raise ActionError(f"Windows doesn't allow closing {target.short_name}") from error
        return f"Asked {target.short_name} to close"


def _belongs_to(window: Window, app: StartMenuApp) -> bool:
    if window.app_id and window.app_id == app.app_id:
        return True
    return bool(app.program) and window.program.casefold() == app.program.casefold()
