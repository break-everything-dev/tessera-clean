"""What goes inside the commits.

The default is lorem ipsum: scrambled Latin descended from Cicero's
"De finibus bonorum et malorum" (45 BC), long in the public domain. You can
also pass any text file with --content, for example a public-domain book, and
each commit will carry the next line of it, so `git log --reverse` reads the
book from the start. Every line of the file is used, including any header or
licence text that came with it.
"""

from __future__ import annotations

import random
from pathlib import Path
from typing import Iterator, List

LOREM_WORDS = (
    "lorem ipsum dolor sit amet consectetur adipiscing elit sed do eiusmod tempor "
    "incididunt ut labore et dolore magna aliqua ut enim ad minim veniam quis nostrud "
    "exercitation ullamco laboris nisi ut aliquip ex ea commodo consequat duis aute "
    "irure dolor in reprehenderit in voluptate velit esse cillum dolore eu fugiat "
    "nulla pariatur excepteur sint occaecat cupidatat non proident sunt in culpa qui "
    "officia deserunt mollit anim id est laborum"
).split()

FIRST = "Lorem ipsum dolor sit amet, consectetur adipiscing elit."


def lorem(seed: int = 0) -> Iterator[str]:
    """Endless, reproducible lorem ipsum sentences."""
    rnd = random.Random(seed)
    yield FIRST
    while True:
        n = rnd.randint(5, 12)
        words = [rnd.choice(LOREM_WORDS) for _ in range(n)]
        if n > 7 and rnd.random() < 0.5:
            words[rnd.randint(2, n - 3)] += ","
        sentence = " ".join(words)
        yield sentence[0].upper() + sentence[1:] + "."


def from_file(path: str) -> Iterator[str]:
    """Lines of a text file, blank lines skipped, starting over at the end.

    The file is read straight away, so a missing or empty file is reported
    before anything is painted.
    """
    p = Path(path)
    if not p.is_file():
        raise ValueError(f"--content {path}: no such file")
    lines: List[str] = [
        line.strip() for line in p.read_text(encoding="utf-8", errors="replace").splitlines()
        if line.strip()
    ]
    if not lines:
        raise ValueError(f"--content {path} has no text in it")
    return _cycle(lines)


def _cycle(lines: List[str]) -> Iterator[str]:
    while True:
        yield from lines


def source(spec: str, seed: int = 0) -> Iterator[str]:
    if not spec or spec == "lorem":
        return lorem(seed)
    return from_file(spec)
