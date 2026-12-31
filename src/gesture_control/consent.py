"""Asks before MediaPipe first runs, because it sends usage data to Google."""

import os
from collections.abc import Callable
from pathlib import Path

CONSENT_FILE = (
    Path(os.environ.get("LOCALAPPDATA", Path.home())) / "GestureControl" / "metrics-consent.txt"
)

NOTICE = """\
Before you start
  This app uses Google's MediaPipe to find your hand. Your webcam pictures stay on this PC,
  but MediaPipe sends Google data about its performance and how it is used.
  This app can't turn that off, so it only runs if you agree.
  Google's privacy policy: https://policies.google.com/privacy
"""


def has_consent(file: Path = CONSENT_FILE, ask: Callable[[str], str] = input) -> bool:
    """Return True if the user agrees, or agreed before. Only a yes is remembered."""
    if file.is_file():
        return True

    print(NOTICE)
    try:
        answer = ask("Do you agree? [y/N] ")
    except EOFError:  # nobody is there to answer, such as in a script
        return False
    if answer.strip().lower() not in ("y", "yes"):
        return False

    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("Agreed to MediaPipe sending usage data to Google.\n", encoding="utf-8")
    except OSError:
        print("Your answer couldn't be saved, so you'll be asked again next time.")
    return True
