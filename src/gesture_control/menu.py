"""The app menu: which app the hand is over, and for how long. The drawing is in overlay.py."""

import math
from typing import NamedTuple

COLUMNS = 5
MAX_APPS = 10
# The tiles sit at the top of the picture, so a hand held in the middle isn't over one by accident.
ROW_HEIGHT = 0.24
# The hand may already be over a tile when the menu opens. Nothing counts until it has moved this
# far, as part of the picture, so an app never opens without being pointed at.
MOVE_DISTANCE = 0.1


class Tile(NamedTuple):
    """A tile's place in the picture. All values are 0 to 1."""

    left: float
    top: float
    right: float
    bottom: float


def tiles(count: int) -> list[Tile]:
    """Return the place of each app's tile, in rows of up to five."""
    columns = min(count, COLUMNS)
    return [
        Tile(
            left=(number % COLUMNS) / columns,
            top=(number // COLUMNS) * ROW_HEIGHT,
            right=(number % COLUMNS + 1) / columns,
            bottom=(number // COLUMNS + 1) * ROW_HEIGHT,
        )
        for number in range(count)
    ]


class Menu:
    """Picks an app once the hand has stayed over its tile long enough."""

    def __init__(self, app_count: int, hold: float, timeout: float, now: float) -> None:
        self._tiles = tiles(app_count)
        self._hold = hold
        self._first_place: tuple[float, float] | None = None
        self._moved = False
        self._ends_at = now + timeout
        self._since = now
        self.hovered: int | None = None
        self.progress = 0.0

    def update(self, pointer: tuple[float, float] | None, now: float) -> int | None:
        """Return the number of the chosen app, or None if there is no choice yet."""
        if pointer and not self._moved:
            self._first_place = self._first_place or pointer
            self._moved = math.dist(pointer, self._first_place) >= MOVE_DISTANCE
        hovered = self._tile_at(pointer) if pointer and self._moved else None
        if hovered != self.hovered:
            self.hovered, self._since = hovered, now
        self.progress = 0.0 if hovered is None else min(1.0, (now - self._since) / self._hold)
        return hovered if self.progress >= 1 else None

    def expired(self, now: float) -> bool:
        """Return True when time is up. A hand that is over an app may finish choosing."""
        return now >= self._ends_at and self.hovered is None

    def _tile_at(self, pointer: tuple[float, float]) -> int | None:
        x, y = pointer
        for number, tile in enumerate(self._tiles):
            if tile.left <= x < tile.right and tile.top <= y < tile.bottom:
                return number
        return None
