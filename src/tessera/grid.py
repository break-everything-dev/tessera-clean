"""The pixel canvas: a 7-row grid where every cell holds a shade from 0 to 4.

Row 0 is Sunday and row 6 is Saturday, the same order GitHub uses.
Level 0 is an empty square; level 4 is the darkest green.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, List, Sequence

HEIGHT = 7
MAX_LEVEL = 4

# Characters accepted in text-art files and inline bitmaps.
CHAR_LEVELS = {
    " ": 0, ".": 0, "0": 0,
    "1": 1, ":": 1, "-": 1,
    "2": 2, "+": 2, "=": 2,
    "3": 3, "*": 3, "%": 3,
    "4": 4, "#": 4, "@": 4,
}


@dataclass
class Grid:
    """A rectangular block of levels, always HEIGHT rows tall."""

    rows: List[List[int]] = field(default_factory=lambda: [[] for _ in range(HEIGHT)])

    def __post_init__(self) -> None:
        if len(self.rows) != HEIGHT:
            raise ValueError(f"a grid needs exactly {HEIGHT} rows, got {len(self.rows)}")
        widths = {len(r) for r in self.rows}
        if len(widths) > 1:
            raise ValueError(f"all rows must be the same width, got widths {sorted(widths)}")
        for row in self.rows:
            for v in row:
                if not 0 <= v <= MAX_LEVEL:
                    raise ValueError(f"levels must be 0..{MAX_LEVEL}, got {v}")

    # -- construction -------------------------------------------------------
    @classmethod
    def blank(cls, width: int) -> "Grid":
        return cls([[0] * width for _ in range(HEIGHT)])

    @classmethod
    def from_strings(cls, lines: Sequence[str], level: int | None = None,
                     top: int = 0) -> "Grid":
        """Build a grid from text rows.

        With ``level`` set, any non-blank character ('#', digits, ...) is drawn
        at that level. Without it, characters map through CHAR_LEVELS. Fewer
        than 7 lines are placed starting at row ``top``; short lines are
        padded on the right.
        """
        lines = list(lines)
        if top + len(lines) > HEIGHT:
            raise ValueError(f"art is {len(lines)} rows tall; the graph only has {HEIGHT}")
        width = max((len(line) for line in lines), default=0)
        rows = [[0] * width for _ in range(HEIGHT)]
        for y, line in enumerate(lines):
            for x, ch in enumerate(line):
                if ch not in CHAR_LEVELS:
                    raise ValueError(
                        f"unknown character {ch!r} on line {y + 1}; use digits 0-4 or one of "
                        + " ".join(repr(c) for c in CHAR_LEVELS)
                    )
                v = CHAR_LEVELS[ch]
                if level is not None and v:
                    v = level
                rows[top + y][x] = v
        return cls(rows)

    # -- properties ---------------------------------------------------------
    @property
    def width(self) -> int:
        return len(self.rows[0])

    @property
    def height(self) -> int:
        return HEIGHT

    def __getitem__(self, xy: tuple) -> int:
        x, y = xy
        return self.rows[y][x]

    def cells(self) -> Iterable[tuple]:
        """Yield (x, y, level) for every non-empty cell."""
        for y, row in enumerate(self.rows):
            for x, v in enumerate(row):
                if v:
                    yield x, y, v

    def count(self) -> int:
        return sum(1 for _ in self.cells())

    def histogram(self) -> List[int]:
        hist = [0] * (MAX_LEVEL + 1)
        for row in self.rows:
            for v in row:
                hist[v] += 1
        return hist

    # -- editing ------------------------------------------------------------
    def copy(self) -> "Grid":
        return Grid([list(r) for r in self.rows])

    def stamp(self, other: "Grid", x: int, opaque: bool = False) -> "Grid":
        """Draw ``other`` onto this grid with its left edge at column ``x``.

        Empty cells of ``other`` are transparent unless ``opaque`` is set.
        Cells falling outside this grid are clipped.
        """
        for oy in range(HEIGHT):
            for ox in range(other.width):
                tx = x + ox
                if 0 <= tx < self.width:
                    v = other.rows[oy][ox]
                    if v or opaque:
                        self.rows[oy][tx] = v
        return self

    def slice(self, start: int, stop: int) -> "Grid":
        return Grid([row[start:stop] for row in self.rows])

    def trimmed(self) -> "Grid":
        """Drop empty columns at both ends."""
        used = [x for x in range(self.width) if any(self.rows[y][x] for y in range(HEIGHT))]
        if not used:
            return Grid.blank(0)
        return self.slice(used[0], used[-1] + 1)

    def recolor(self, mapping) -> "Grid":
        """Return a copy with each non-zero level passed through ``mapping(x, y, level)``."""
        out = self.copy()
        for x, y, v in self.cells():
            out.rows[y][x] = mapping(x, y, v)
        return out

    def to_strings(self, chars: str = ".1234") -> List[str]:
        return ["".join(chars[v] for v in row) for row in self.rows]


def hconcat(grids: Sequence[Grid], gap: int = 1) -> Grid:
    """Place grids side by side with ``gap`` empty columns between them."""
    grids = [g for g in grids]
    if not grids:
        return Grid.blank(0)
    width = sum(g.width for g in grids) + gap * (len(grids) - 1)
    out = Grid.blank(width)
    x = 0
    for g in grids:
        out.stamp(g, x)
        x += g.width + gap
    return out
