"""Downloads the MediaPipe models on first run and checks they are the expected files."""

import hashlib
import http.client
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

MODELS_DIR = Path(__file__).resolve().parents[2] / "models"
_BASE_URL = "https://storage.googleapis.com/mediapipe-models"


class ModelError(RuntimeError):
    """A model couldn't be downloaded, read or saved, or isn't the file we expected."""


@dataclass(frozen=True)
class Model:
    filename: str
    url: str
    sha256: str


HAND_MODEL = Model(
    filename="gesture_recognizer.task",
    url=f"{_BASE_URL}/gesture_recognizer/gesture_recognizer/float16/1/gesture_recognizer.task",
    sha256="97952348cf6a6a4915c2ea1496b4b37ebabc50cbbf80571435643c455f2b0482",
)
FACE_MODEL = Model(
    filename="blaze_face_short_range.tflite",
    url=f"{_BASE_URL}/face_detector/blaze_face_short_range/float16/1/blaze_face_short_range.tflite",
    sha256="b4578f35940bf5a1a655214a1cce5cab13eba73c1297cd78e1a04c2380b0152f",
)


def _download(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=60) as response:
        return response.read()


def ensure_model(
    model: Model,
    folder: Path = MODELS_DIR,
    download: Callable[[str], bytes] = _download,
) -> Path:
    """Return the model's path, downloading it first if it is missing or damaged."""
    path = folder / model.filename
    try:
        if path.is_file() and _matches(path.read_bytes(), model):
            return path
    except OSError as error:
        raise ModelError(f"Couldn't read {path}: {error.strerror or error}") from error

    print(f"Downloading {model.filename}...")
    try:
        data = download(model.url)
    except (OSError, http.client.HTTPException) as error:
        raise ModelError(
            f"Couldn't download {model.filename}. Check your internet connection and try again."
        ) from error
    if not _matches(data, model):
        raise ModelError(
            f"The downloaded {model.filename} isn't the expected file, so it wasn't saved."
        )

    # Save under a temporary name first, so an interrupted save can't leave a broken model.
    partial = path.with_name(path.name + ".part")
    try:
        folder.mkdir(parents=True, exist_ok=True)
        partial.write_bytes(data)
        partial.replace(path)
    except OSError as error:
        raise ModelError(
            f"Couldn't save {model.filename} in {folder}: {error.strerror or error}"
        ) from error
    return path


def _matches(data: bytes, model: Model) -> bool:
    return hashlib.sha256(data).hexdigest() == model.sha256
