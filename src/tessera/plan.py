"""Turning a picture into a plan: which day gets which shade, and how many commits.

How GitHub picks a shade isn't documented precisely. Its staff have said the
cut-offs are worked out per user from the last 365 days, using quartiles
after outliers are removed. In practice, shades track how a day compares to
your busiest days, so Tessera gives each shade a commit count from a ladder
whose rungs sit in the middle of the four bands:

    shade 1 -> 1 x unit, shade 2 -> 3 x unit, shade 3 -> 5 x unit, shade 4 -> 8 x unit

The unit is how many commits one rung is worth. Your real commits share the
graph with the art, so the unit should be at least half your busiest real
day; then real activity shows up as the faintest shade and the art keeps its
shape. ``tessera verify`` reads back what GitHub actually drew.
"""

from __future__ import annotations

import datetime as dt
import json
import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

from .calendar import ROLLING, Page
from .grid import Grid

DEFAULT_LADDER = (1, 3, 5, 8)
DEFAULT_UNIT = 2
ALIGNS = ("left", "center", "right")


def parse_ladder(text: str) -> tuple:
    parts = tuple(int(p) for p in text.replace(" ", "").split(","))
    if len(parts) != 4 or any(p < 1 for p in parts) or list(parts) != sorted(set(parts)):
        raise ValueError("--ladder needs four rising whole numbers, e.g. 1,3,5,8")
    return parts


def unit_for_baseline(busiest_real_day: int, ladder: Sequence[int] = DEFAULT_LADDER) -> int:
    """Smallest unit that keeps the busiest real day in the faintest band."""
    band = ladder[-1] / 4  # top of shade 1, in units
    return max(1, math.ceil(busiest_real_day / band))


def split_for_pages(grid: Grid, pages: Sequence[Page]) -> List[Grid]:
    """Cut a wide picture into consecutive chunks, one per page."""
    out = []
    x = 0
    for i, p in enumerate(pages):
        if x >= grid.width:
            out.append(Grid.blank(0))
            continue
        chunk = grid.slice(x, min(grid.width, x + p.width))
        out.append(chunk)
        x += chunk.width
    if x < grid.width:
        total = sum(p.width for p in pages)
        raise ValueError(
            f"the picture is {grid.width} columns wide but only {total} full weeks are "
            f"available; pick more years with --where, e.g. --where 2014-2016, or use --width"
        )
    return out


@dataclass
class Placement:
    page: Page
    grid: Grid
    offset: int  # columns from the first usable column

    def cells(self):
        """Yield (date, level) for each painted square."""
        usable = self.page.usable
        for x, y, v in self.grid.cells():
            col = usable[self.offset + x]
            yield self.page.date_of(col, y), v


def place(pages: Sequence[Page], grids: Sequence[Grid], align: Optional[str] = None,
          offset: Optional[int] = None) -> List[Placement]:
    placements = []
    for page, grid in zip(pages, grids):
        room = page.width - grid.width
        if room < 0:
            raise ValueError(
                f"{page.label}: the picture is {grid.width} columns wide but only "
                f"{page.width} full weeks are free"
            )
        if offset is not None:
            if not 0 <= offset <= room:
                raise ValueError(f"{page.label}: --offset must be between 0 and {room}")
            off = offset
        else:
            a = align or ("right" if page.label == ROLLING else "center")
            if a not in ALIGNS:
                raise ValueError(f"--align must be one of {', '.join(ALIGNS)}")
            off = {"left": 0, "center": room // 2, "right": room}[a]
        placements.append(Placement(page, grid, off))
    return placements


def negative(placements: Sequence[Placement], fill: int = 4) -> Dict[dt.date, int]:
    """Invert a drawing: every paintable day of each page gets the ``fill``
    shade, and the drawing is cut out of it. A square drawn at shade ``v``
    ends up at ``fill - v``, so full-strength letters become empty squares
    and paler letters leave a faint green ghost.
    """
    if not 1 <= fill <= 4:
        raise ValueError("--fill must be 1-4")
    drawn: Dict[dt.date, int] = {}
    for pl in placements:
        for d, v in pl.cells():
            drawn[d] = max(drawn.get(d, 0), v)
    levels: Dict[dt.date, int] = {}
    for pl in placements:
        page = pl.page
        for col in range(page.ncols):
            for row in range(7):
                d = page.date_of(col, row)
                if page.is_paintable(d):
                    v = max(0, fill - drawn.get(d, 0))
                    if v:
                        levels[d] = v
    return levels


@dataclass
class Plan:
    placements: List[Placement]
    unit: int = DEFAULT_UNIT
    ladder: tuple = DEFAULT_LADDER
    levels: Dict[dt.date, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.levels:
            for pl in self.placements:
                for d, v in pl.cells():
                    self.levels[d] = v

    def count_for(self, level: int) -> int:
        return self.ladder[level - 1] * self.unit

    @property
    def counts(self) -> Dict[dt.date, int]:
        return {d: self.count_for(v) for d, v in sorted(self.levels.items())}

    @property
    def total_commits(self) -> int:
        return sum(self.counts.values())

    def summary(self) -> str:
        if not self.levels:
            return "nothing to paint"
        days = sorted(self.levels)
        per_level = [0] * 5
        for v in self.levels.values():
            per_level[v] += 1
        rungs = ", ".join(
            f"shade {lv}: {per_level[lv]} days x {self.count_for(lv)}" for lv in range(1, 5)
            if per_level[lv]
        )
        return (f"{len(days)} squares from {days[0]} to {days[-1]}, "
                f"{self.total_commits} commits ({rungs})")

    # -- saved alongside the art repo so `verify` knows what was intended --
    def to_json(self) -> str:
        return json.dumps({
            "version": 1,
            "unit": self.unit,
            "ladder": list(self.ladder),
            "pages": [pl.page.label for pl in self.placements],
            "levels": {d.isoformat(): v for d, v in sorted(self.levels.items())},
        }, indent=2)

    @classmethod
    def from_json(cls, text: str) -> "Plan":
        data = json.loads(text)
        levels = {dt.date.fromisoformat(k): int(v) for k, v in data["levels"].items()}
        plan = cls([], unit=int(data["unit"]), ladder=tuple(data["ladder"]), levels=levels)
        plan.page_labels = list(data.get("pages", []))
        return plan
