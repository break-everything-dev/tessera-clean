"""Built-in pictures.

Every picture here is either an original design made for Tessera or a
generic subject (hearts, a wave, a heartbeat trace, Game of Life gliders).
Please keep it that way: no characters, logos or sprites from games, films
or brands, so the project never has to worry about takedowns.
"""

from __future__ import annotations

import math
import random
from typing import Callable, Dict, List, Set, Tuple

from .grid import HEIGHT, Grid, hconcat

# --------------------------------------------------------------------------
# snail: Tessera's own mascot. It is slow, it leaves a trail, and the trail
# fades the further back it goes, much like a commit history.
# --------------------------------------------------------------------------
_SNAIL = [
    "...44444....4...4",
    "..4222224....3.3.",
    ".422333224....3..",
    ".423444324...444.",
    ".423333324..44444",
    ".422222224444444.",
    "3333333333333333.",
]

_FLOWER = [
    ".4.4.",
    "44344",
    ".4.4.",
    "..2..",
    "22.2.",
    ".222.",
    "..2..",
]


def snail() -> Grid:
    trail_len = 24
    trail = Grid.blank(trail_len)
    for x in range(trail_len):
        # Older slime (further left) is fainter; a few gaps make it look wet.
        if x % 7 == 3:
            continue
        trail.rows[6][x] = 1 if x < trail_len - 6 else 2
    body = Grid.from_strings(_SNAIL)
    flower = Grid.from_strings(_FLOWER)
    scene = hconcat([trail, body], gap=0)
    return hconcat([scene, flower], gap=4)


def hearts(count: int = 6) -> Grid:
    shape = [
        ".......",
        ".##.##.",
        "#######",
        "#######",
        ".#####.",
        "..###..",
        "...#...",
    ]
    return hconcat([Grid.from_strings(shape, level=(i % 4) + 1) for i in range(count)], gap=1)


def heartbeat(beats: int = 3) -> Grid:
    # One beat: flat, small bump, flat, sharp spike up and down, recovery.
    trace = [4, 4, 4, 3, 4, 4, 4, 2, 0, 6, 5, 4, 4, 4, 3, 3, 4]
    width = len(trace) * beats
    g = Grid.blank(width)
    prev = trace[0]
    for x in range(width):
        beat = x // len(trace)
        y = trace[x % len(trace)]
        level = (2, 3, 4)[min(beat, 2)] if beats <= 3 else (beat % 3) + 2
        lo, hi = sorted((prev, y))
        for yy in range(lo, hi + 1):
            g.rows[yy][x] = level
        prev = y
    return g


def wave(width: int = 51, period: float = 17.0) -> Grid:
    g = Grid.blank(width)
    for x in range(width):
        crest = 3 + 2.6 * math.sin(2 * math.pi * x / period)
        top = max(0, min(HEIGHT - 1, round(crest)))
        g.rows[top][x] = 4
        if top + 1 < HEIGHT:
            g.rows[top + 1][x] = 3
        for y in range(top + 2, HEIGHT):
            g.rows[y][x] = 2 if y == top + 2 else 1
    return g


def _life_step(cells: Set[Tuple[int, int]]) -> Set[Tuple[int, int]]:
    counts: Dict[Tuple[int, int], int] = {}
    for (x, y) in cells:
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if dx or dy:
                    k = (x + dx, y + dy)
                    counts[k] = counts.get(k, 0) + 1
    return {k for k, n in counts.items() if n == 3 or (n == 2 and k in cells)}


def gliders(frames: int = 8) -> Grid:
    """A Game of Life glider, simulated for real, one generation per frame."""
    cells = {(1, 0), (2, 1), (0, 2), (1, 2), (2, 2)}
    parts: List[Grid] = []
    for gen in range(frames):
        frame = Grid.blank(5)
        for (x, y) in cells:
            if 0 <= x < 5 and 0 <= y < HEIGHT:
                frame.rows[y][x] = min(4, 1 + gen * 4 // frames)
        parts.append(frame)
        cells = _life_step(cells)
    return hconcat(parts, gap=1)


def calibration(band: int = 11) -> Grid:
    """Equal-sized bands of all four shades, for checking calibration."""
    parts = []
    for level in (1, 2, 3, 4):
        g = Grid.blank(band)
        for y in range(HEIGHT):
            for x in range(band):
                g.rows[y][x] = level
        parts.append(g)
    return hconcat(parts, gap=1)


def mosaic(width: int = 50, seed: int = 7) -> Grid:
    """Random 2x2 tiles, the project's namesake."""
    rnd = random.Random(seed)
    g = Grid.blank(width)
    for tx in range(0, width, 2):
        for ty in range(0, HEIGHT, 2):
            level = rnd.choice((0, 1, 2, 3, 4))
            for x in range(tx, min(tx + 2, width)):
                for y in range(ty, min(ty + 2, HEIGHT)):
                    g.rows[y][x] = level
    return g


GALLERY: Dict[str, Tuple[str, Callable[[], Grid]]] = {
    "snail": ("Tessera's mascot, heading for a flower, its trail fading behind it", snail),
    "hearts": ("a row of hearts in every shade", hearts),
    "heartbeat": ("three beats of a heart monitor trace", heartbeat),
    "wave": ("an ocean wave", wave),
    "gliders": ("a Game of Life glider, eight real generations", gliders),
    "mosaic": ("random 2x2 tiles in all shades", mosaic),
    "calibration": ("equal bands of shades 1-4, for checking how GitHub shades you", calibration),
}

DEFAULT_ART = "snail"


def get(name: str) -> Grid:
    try:
        return GALLERY[name][1]()
    except KeyError:
        raise ValueError(f"no built-in art called {name!r}; try one of: {', '.join(GALLERY)}")
