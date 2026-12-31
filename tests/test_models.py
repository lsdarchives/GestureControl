import hashlib
import urllib.error
from pathlib import Path

import pytest

from gesture_control.models import Model, ModelError, ensure_model

GOOD_FILE = b"the real model"
MODEL = Model(
    filename="hand.task",
    url="https://example.com/hand.task",
    sha256=hashlib.sha256(GOOD_FILE).hexdigest(),
)


def no_download(url: str) -> bytes:
    raise AssertionError("nothing should be downloaded")


def test_downloads_a_missing_model(tmp_path):
    path = ensure_model(MODEL, tmp_path / "models", lambda url: GOOD_FILE)

    assert path.read_bytes() == GOOD_FILE
    assert [file.name for file in path.parent.iterdir()] == ["hand.task"]


def test_reuses_a_model_that_is_already_there(tmp_path):
    (tmp_path / "hand.task").write_bytes(GOOD_FILE)

    assert ensure_model(MODEL, tmp_path, no_download) == tmp_path / "hand.task"


def test_replaces_a_damaged_model(tmp_path):
    (tmp_path / "hand.task").write_bytes(b"only half of the mod")

    assert ensure_model(MODEL, tmp_path, lambda url: GOOD_FILE).read_bytes() == GOOD_FILE


def test_refuses_a_file_that_is_not_the_expected_model(tmp_path):
    with pytest.raises(ModelError, match="isn't the expected file"):
        ensure_model(MODEL, tmp_path, lambda url: b"something else")

    assert list(tmp_path.iterdir()) == []


def test_explains_a_failed_download(tmp_path):
    def offline(url: str) -> bytes:
        raise urllib.error.URLError("no connection")

    with pytest.raises(ModelError, match="Check your internet connection"):
        ensure_model(MODEL, tmp_path, offline)


def test_explains_a_folder_that_cannot_be_created(tmp_path):
    blocked = tmp_path / "models"
    blocked.write_bytes(b"a file where the folder should go")

    with pytest.raises(ModelError, match="Couldn't save hand.task in"):
        ensure_model(MODEL, blocked, lambda url: GOOD_FILE)


@pytest.mark.parametrize("step", ["write_bytes", "replace"])
def test_explains_a_model_that_cannot_be_saved(tmp_path, monkeypatch, step):
    def refuse(*_: object) -> None:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(Path, step, refuse)

    with pytest.raises(ModelError, match="Couldn't save hand.task in .*Permission denied"):
        ensure_model(MODEL, tmp_path, lambda url: GOOD_FILE)

    assert not (tmp_path / "hand.task").exists()


def test_explains_a_model_that_cannot_be_read(tmp_path, monkeypatch):
    (tmp_path / "hand.task").write_bytes(GOOD_FILE)

    def refuse(*_: object) -> bytes:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(Path, "read_bytes", refuse)

    with pytest.raises(ModelError, match="Couldn't read .*Permission denied"):
        ensure_model(MODEL, tmp_path, no_download)
