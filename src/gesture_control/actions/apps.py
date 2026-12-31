"""Opens apps, or brings them to the front when they are already open."""

from collections.abc import Iterable
from typing import Any

from gesture_control.actions import ActionError, windows
from gesture_control.actions.windows import BROWSERS, StartMenuApp, Window
from gesture_control.config import App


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


def _belongs_to(window: Window, app: StartMenuApp) -> bool:
    if window.app_id and window.app_id == app.app_id:
        return True
    return bool(app.program) and window.program.casefold() == app.program.casefold()
