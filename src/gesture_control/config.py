"""Loads config.toml and checks it, so a mistake gives a clear message instead of a crash."""

import difflib
import tomllib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, fields
from enum import StrEnum
from pathlib import Path
from typing import Any

from gesture_control.engine import Rule, Timing
from gesture_control.hand_shapes import Sign
from gesture_control.menu import MAX_APPS

CONFIG_FILE = Path(__file__).with_name("config.toml")

# These two only make movements: opening and closing the hand.
_NOT_SETTABLE = (Sign.UNKNOWN, Sign.FIST)
# Closing an app must always leave time to cancel.
_SHORTEST_CLOSE = 1.0


class SettingsError(ValueError):
    """The settings file is missing or has a mistake in it."""


class ActionKind(StrEnum):
    PLAY_PAUSE = "play_pause"
    SKIP_FORWARD = "skip_forward"
    SKIP_BACK = "skip_back"
    VOLUME_UP = "volume_up"
    VOLUME_DOWN = "volume_down"
    MUTE = "mute"
    OPEN = "open"


_NAMES = {
    ActionKind.PLAY_PAUSE: "Play or pause",
    ActionKind.SKIP_FORWARD: "Skip forward",
    ActionKind.SKIP_BACK: "Skip back",
    ActionKind.VOLUME_UP: "Volume up",
    ActionKind.VOLUME_DOWN: "Volume down",
    ActionKind.MUTE: "Mute or unmute",
}


@dataclass(frozen=True)
class App:
    name: str  # shown in the menu
    start_menu: str = ""  # its name in the Start menu
    link: str = ""  # a website to open instead
    new_window: bool = False


@dataclass(frozen=True)
class Action:
    kind: ActionKind
    app: App | None = None  # only for opening an app

    def __str__(self) -> str:
        return f"Open {self.app.name}" if self.app else _NAMES[self.kind]


@dataclass(frozen=True)
class Times:
    hold: float
    palm_hold: float
    close_hold: float
    menu_hold: float
    menu_timeout: float
    volume_repeat: float
    skip_repeat: float


@dataclass(frozen=True)
class Settings:
    signs: Mapping[Sign, Action]
    apps: tuple[App, ...]
    times: Times
    skip_seconds: float
    camera: int

    def rules(self) -> dict[Sign, Rule]:
        """Return how long to hold each sign and how often it repeats."""
        repeats = {
            ActionKind.VOLUME_UP: self.times.volume_repeat,
            ActionKind.VOLUME_DOWN: self.times.volume_repeat,
            ActionKind.SKIP_FORWARD: self.times.skip_repeat,
            ActionKind.SKIP_BACK: self.times.skip_repeat,
        }
        return {
            sign: Rule(
                hold=self.times.palm_hold if sign is Sign.PALM else self.times.hold,
                repeat=repeats.get(action.kind),
            )
            for sign, action in self.signs.items()
        }

    def timing(self) -> Timing:
        times = self.times
        return Timing(times.close_hold, times.menu_hold, times.menu_timeout)


def load_settings(path: Path = CONFIG_FILE) -> Settings:
    """Read and check the settings. Raise SettingsError with a clear message for any mistake."""
    try:
        # Some Windows editors start the file with an invisible mark, which utf-8-sig skips.
        data = tomllib.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise SettingsError(f"There is no settings file at {path}") from None
    except (OSError, UnicodeDecodeError) as error:
        raise SettingsError(f"Couldn't read {path}: {error}") from error
    except tomllib.TOMLDecodeError as error:
        raise SettingsError(f"{path.name} has a typing mistake: {error}") from error

    try:
        return _check(data)
    except SettingsError as error:
        raise SettingsError(f"{path.name}: {error}") from error


def _check(data: dict[str, Any]) -> Settings:
    _known_keys(data, ("signs", "times", "video", "camera", "apps"), "the file")
    apps = _check_apps(data.get("apps", []))
    times = _section(data, "times")
    names = [field.name for field in fields(Times)]
    _known_keys(times, names, "[times]")
    video, camera = _section(data, "video"), _section(data, "camera")
    _known_keys(video, ("skip_seconds",), "[video]")
    _known_keys(camera, ("number",), "[camera]")

    lowest = {"close_hold": _SHORTEST_CLOSE}
    return Settings(
        signs=_check_signs(_section(data, "signs"), apps),
        apps=apps,
        times=Times(
            **{name: _number(times, name, "[times]", lowest.get(name, 0.05), 60) for name in names}
        ),
        skip_seconds=_number(video, "skip_seconds", "[video]", 1, 600),
        camera=_camera_number(camera),
    )


def _check_apps(entries: Any) -> tuple[App, ...]:
    if not isinstance(entries, list) or not all(isinstance(entry, dict) for entry in entries):
        raise SettingsError("write each app under its own [[apps]] line, with two brackets.")
    if len(entries) > MAX_APPS:
        raise SettingsError(f"the menu has room for {MAX_APPS} apps, but there are {len(entries)}.")

    apps: dict[str, App] = {}
    for number, entry in enumerate(entries, start=1):
        where = f"app {number}"
        _known_keys(entry, [field.name for field in fields(App)], where)
        name = _text(entry, "name", where)
        if not name:
            raise SettingsError(f'{where} needs a name, such as name = "Spotify".')
        if name.casefold() in apps:
            raise SettingsError(f'there are two apps called "{name}".')
        link = _text(entry, "link", name)
        if link and not link.startswith(("https://", "http://")):
            raise SettingsError(f'the link for "{name}" must start with https://')
        new_window = entry.get("new_window", False)
        if not isinstance(new_window, bool):
            raise SettingsError(f'new_window for "{name}" must be true or false.')
        start_menu = _text(entry, "start_menu", name) or name
        apps[name.casefold()] = App(name, start_menu, link, new_window)
    return tuple(apps.values())


def _check_signs(entries: dict[str, Any], apps: tuple[App, ...]) -> dict[Sign, Action]:
    _known_keys(entries, [sign for sign in Sign if sign not in _NOT_SETTABLE], "[signs]")
    signs = {}
    for name in entries:
        action = _check_action(_text(entries, name, "[signs]"), name, apps)
        if action:
            signs[Sign(name)] = action
    return signs


def _check_action(text: str, sign: str, apps: tuple[App, ...]) -> Action | None:
    if text == "nothing":
        return None
    first, _, app_name = text.partition(" ")
    if first == ActionKind.OPEN:
        app_name = app_name.strip()
        for app in apps:
            if app.name.casefold() == app_name.casefold():
                return Action(ActionKind.OPEN, app)
        hint = _suggestion(app_name, [app.name for app in apps])
        raise SettingsError(f'{sign} opens "{app_name}", which isn\'t in the app list.{hint}')
    choices = [kind.value for kind in ActionKind if kind is not ActionKind.OPEN]
    if text not in choices:
        hint = _suggestion(text, [*choices, "nothing"])
        raise SettingsError(f'{sign} has an unknown action "{text}".{hint}')
    return Action(ActionKind(text))


def _section(data: dict[str, Any], name: str) -> dict[str, Any]:
    section = data.get(name)
    if not isinstance(section, dict):
        raise SettingsError(f"the [{name}] part is missing.")
    return section


def _known_keys(entries: dict[str, Any], known: Iterable[str], where: str) -> None:
    known = list(known)
    for key in entries:
        if key not in known:
            raise SettingsError(f'"{key}" in {where} isn\'t a setting.{_suggestion(key, known)}')


def _suggestion(word: str, known: Iterable[str]) -> str:
    close = difflib.get_close_matches(word, list(known), n=1)
    return f' Did you mean "{close[0]}"?' if close else ""


def _text(entries: dict[str, Any], key: str, where: str) -> str:
    value = entries.get(key, "")
    if not isinstance(value, str):
        raise SettingsError(f"{key} in {where} must be text in quotes.")
    return value.strip()


def _number(entries: dict[str, Any], key: str, where: str, lowest: float, highest: float) -> float:
    if key not in entries:
        raise SettingsError(f"{key} is missing from {where}.")
    value = entries[key]
    # In Python, true and false also count as numbers.
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise SettingsError(f"{key} in {where} must be a number.")
    if not lowest <= value <= highest:
        raise SettingsError(f"{key} in {where} must be between {lowest:g} and {highest:g}.")
    return float(value)


def _camera_number(entries: dict[str, Any]) -> int:
    value = _number(entries, "number", "[camera]", 0, 20)
    if not value.is_integer():
        raise SettingsError("number in [camera] must be a whole number.")
    return int(value)
