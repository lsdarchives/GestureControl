"""The app menu: which app the hand is over, and for how long. The drawing is in overlay.py."""

from typing import NamedTuple

COLUMNS = 5
MAX_APPS = 10
# The tiles sit at the top of the picture, so a hand held in the middle isn't over one by accident.
ROW_HEIGHT = 0.24
# Leave a moment to read the names before a tile under the hand starts counting.
READING_TIME = 0.7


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
        self._ready_at = now + READING_TIME
        self._ends_at = now + timeout
        self._since = now
        self.hovered: int | None = None
        self.progress = 0.0

    def update(self, pointer: tuple[float, float] | None, now: float) -> int | None:
        """Return the number of the chosen app, or None if there is no choice yet."""
        hovered = self._tile_at(pointer) if pointer else None
        if hovered != self.hovered:
            self.hovered, self._since = hovered, now
        start = max(self._since, self._ready_at)
        self.progress = 0.0 if hovered is None else min(1.0, max(0.0, now - start) / self._hold)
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
