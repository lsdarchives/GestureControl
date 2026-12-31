from pathlib import Path

import pytest

from gesture_control.config import CONFIG_FILE, ActionKind, SettingsError, load_settings
from gesture_control.hand_shapes import Sign

GOOD = CONFIG_FILE.read_text(encoding="utf-8")


@pytest.fixture
def load(tmp_path):
    def write_and_load(text: str):
        file = tmp_path / "config.toml"
        file.write_text(text, encoding="utf-8")
        return load_settings(file)

    return write_and_load


def changed(old: str, new: str) -> str:
    assert old in GOOD
    return GOOD.replace(old, new, 1)


def test_the_included_settings_match_the_plan():
    settings = load_settings()

    assert [app.name for app in settings.apps] == [
        "YouTube",
        "VS Code",
        "WhatsApp",
        "FL Studio 2026",
        "File Explorer",
    ]
    assert settings.signs[Sign.PALM].kind is ActionKind.PLAY_PAUSE
    assert str(settings.signs[Sign.V_SIGN]) == "Open VS Code"
    assert settings.times.close_hold == 2
    assert settings.skip_seconds == 10


def test_only_volume_and_skipping_repeat():
    rules = load_settings().rules()

    repeating = {sign for sign, rule in rules.items() if rule.repeat}
    assert repeating == {Sign.THUMB_UP, Sign.THUMB_DOWN, Sign.POINT_LEFT, Sign.POINT_RIGHT}
    assert rules[Sign.PALM].hold > rules[Sign.PHONE].hold


def test_an_app_only_needs_its_name(load):
    settings = load(GOOD + '\n[[apps]]\nname = "Spotify"\n')

    assert settings.apps[-1].start_menu == "Spotify"


def test_a_sign_can_be_switched_off(load):
    assert Sign.ROCK not in load(changed('"open FL Studio 2026"', '"nothing"')).signs


def test_an_invisible_mark_at_the_start_is_fine(load):
    load("\ufeff" + GOOD)


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("hold = 0.5 ", "hold = 'long' ", "hold in .times. must be a number"),
        ("hold = 0.5 ", "hold = true ", "hold in .times. must be a number"),
        ("hold = 0.5 ", "", "hold is missing"),
        ("close_hold = 2.0", "close_hold = 0.1", "close_hold in .times. must be between 1 and 60"),
        ('"volume_up"', '"volume_upp"', 'Did you mean "volume_up"'),
        ('"volume_up"', "5", "must be text in quotes"),
        ("thumb_up =", "thum_up =", 'Did you mean "thumb_up"'),
        ("palm =", "fist =", '"fist" in .signs. isn\'t a setting'),
        ("open WhatsApp", "open WhatApp", 'Did you mean "WhatsApp"'),
        ('name = "WhatsApp"', 'name = "YouTube"', 'two apps called "YouTube"'),
        ('name = "WhatsApp"', "", "needs a name"),
        ("https://www", "www", "must start with https"),
        ("\nnew_window = true", '\nnew_window = "yes"', "must be true or false"),
        ("number = 0", "number = 0.5", "whole number"),
        ("[video]", "[vidoe]", 'Did you mean "video"'),
        ("[signs]", "[signs", "typing mistake.*line"),
    ],
)
def test_mistakes_are_explained(load, old, new, message):
    with pytest.raises(SettingsError, match=message):
        load(changed(old, new))


def test_single_brackets_for_an_app_are_explained(load):
    text = GOOD[: GOOD.index('[[apps]]\nname = "YouTube"')].replace('"open ', '"nothing" # "')

    with pytest.raises(SettingsError, match="two brackets"):
        load(text + '[apps]\nname = "YouTube"\n')


def test_too_many_apps_are_explained(load):
    extra = "".join(f'\n[[apps]]\nname = "App {number}"\n' for number in range(6))

    with pytest.raises(SettingsError, match="room for 10 apps, but there are 11"):
        load(GOOD + extra)


def test_a_missing_file_is_explained():
    with pytest.raises(SettingsError, match="no settings file"):
        load_settings(Path("does-not-exist.toml"))
