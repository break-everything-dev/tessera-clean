"""Where the squares are: mapping graph columns and rows to calendar dates.

A GitHub contribution graph is a grid of weeks. Each column is one week,
Sunday at the top (row 0) and Saturday at the bottom (row 6). A "page" is one
such grid as it appears on a profile:

* ``rolling`` - the default profile view, the last year up to today. Art here
  scrolls one column to the left every Sunday and eventually falls off.
* a calendar year such as ``2019`` - what you see after picking that year on
  the profile. Art here stays put forever.

Only columns whose seven days are all visible are used for drawing, so a
picture never loses its top or bottom row at the edges. Today is never
painted either: commits for today would carry times later than "now".
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import List, Optional

ROLLING = "rolling"


def days_since_sunday(d: dt.date) -> int:
    # Python: Monday=0 ... Sunday=6
    return (d.weekday() + 1) % 7


def sunday_on_or_before(d: dt.date) -> dt.date:
    return d - dt.timedelta(days=days_since_sunday(d))


@dataclass(frozen=True)
class Page:
    label: str
    first_sunday: dt.date      # top-left square of the panel
    ncols: int                 # columns drawn on the panel
    visible_from: dt.date      # first day GitHub shows on this panel
    visible_to: dt.date        # last day GitHub shows (never after today)
    paint_to: Optional[dt.date] = None  # last day Tessera may paint (before today)

    def date_of(self, col: int, row: int) -> dt.date:
        return self.first_sunday + dt.timedelta(days=7 * col + row)

    def is_visible(self, d: dt.date) -> bool:
        return self.visible_from <= d <= self.visible_to

    def is_paintable(self, d: dt.date) -> bool:
        last = self.paint_to if self.paint_to is not None else self.visible_to
        return self.visible_from <= d <= min(last, self.visible_to)

    @property
    def usable(self) -> List[int]:
        """Columns where all seven days are visible, left to right."""
        cols = []
        for c in range(self.ncols):
            if self.is_paintable(self.date_of(c, 0)) and self.is_paintable(self.date_of(c, 6)):
                cols.append(c)
        return cols

    @property
    def width(self) -> int:
        return len(self.usable)


def rolling_page(today: dt.date) -> Page:
    last_sunday = sunday_on_or_before(today)
    first = last_sunday - dt.timedelta(weeks=52)
    # GitHub shows roughly the last 365 days; staying inside that keeps us safe
    # whichever way it rounds.
    return Page(ROLLING, first, 53, today - dt.timedelta(days=364), today,
                today - dt.timedelta(days=1))


def year_page(year: int, today: dt.date) -> Page:
    if year > today.year:
        raise ValueError(f"{year} hasn't happened yet; GitHub doesn't show future years")
    if year < 1971:
        raise ValueError("years before 1971 are not supported")
    jan1 = dt.date(year, 1, 1)
    dec31 = dt.date(year, 12, 31)
    first = sunday_on_or_before(jan1)
    ncols = (dec31 - first).days // 7 + 1
    return Page(str(year), first, ncols, jan1, min(dec31, today),
                min(dec31, today - dt.timedelta(days=1)))


def parse_where(spec: str, today: dt.date) -> List[Page]:
    """Turn 'rolling', '2019', '2014-2016' or '2014,2018' into pages.

    Pages come back oldest first, which is also the reading order for text
    spread over several years.
    """
    spec = (spec or ROLLING).strip().lower()
    if spec in (ROLLING, "recent", "last-year"):
        return [rolling_page(today)]
    years: List[int] = []
    bad = ValueError(f"couldn't read --where {spec!r}; use rolling, a year (2019), "
                     "a range (2014-2016) or a list (2014,2018)")
    try:
        for part in spec.split(","):
            part = part.strip()
            if "-" in part:
                a, b = part.split("-", 1)
                lo, hi = int(a), int(b)
                if lo > hi:
                    lo, hi = hi, lo
                years.extend(range(lo, hi + 1))
            elif part:
                years.append(int(part))
    except ValueError:
        raise bad from None
    if not years:
        raise bad
    if len(set(years)) > 60:
        raise ValueError("that's more than 60 years; pick a smaller range")
    pages = [year_page(y, today) for y in sorted(set(years))]
    for p in pages:
        if not p.usable:
            raise ValueError(f"no full weeks of {p.label} have happened yet")
    return pages
