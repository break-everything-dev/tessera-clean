"""Drawing a page the way GitHub would: in the terminal, or as an SVG file."""

from __future__ import annotations

import datetime as dt
import os
import shutil
from typing import Dict, List, Optional

from .calendar import Page

# GitHub's own shade colours, light and dark themes.
PALETTES = {
    "light": ["#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39"],
    "dark": ["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"],
}
ASCII_RAMP = " .:*#"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
DAY_LABELS = ["", "Mon", "", "Wed", "", "Fri", ""]


def _rgb(hexcolor: str):
    h = hexcolor.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def month_columns(page: Page):
    """(column, month name) pairs: a month is labelled where its first Sunday falls."""
    out = []
    for c in range(page.ncols):
        d = page.date_of(c, 0)
        if c == 0 or d.month != page.date_of(c - 1, 0).month:
            out.append((c, MONTHS[d.month - 1]))
    # Drop a label squeezed against the next one (GitHub does the same).
    return [(c, m) for i, (c, m) in enumerate(out)
            if i + 1 >= len(out) or out[i + 1][0] - c >= 3]


def _month_row(page: Page, cell: int) -> str:
    out = [" "] * (page.ncols * cell + 4)
    for c, name in month_columns(page):
        pos = c * cell
        if all(ch == " " for ch in out[max(0, pos - 1):pos + len(name)]):
            out[pos:pos + len(name)] = list(name)
    return "".join(out).rstrip()


def terminal(page: Page, levels: Dict[dt.date, int], theme: str = "dark",
             color: Optional[bool] = None, compact: Optional[bool] = None,
             extra: Optional[Dict[dt.date, int]] = None) -> str:
    """Render a page as text. ``extra`` overlays other levels (e.g. real activity)."""
    if color is None:
        color = "NO_COLOR" not in os.environ and os.environ.get("TERM") != "dumb"
    if compact is None:
        compact = shutil.get_terminal_size((120, 24)).columns < page.ncols * 2 + 6
    cell = 1 if compact else 2
    palette = PALETTES[theme]
    lines = [f"    {_month_row(page, cell)}"]
    for row in range(7):
        parts = [f"{DAY_LABELS[row]:<4}"]
        for col in range(page.ncols):
            d = page.date_of(col, row)
            if not page.is_visible(d):
                parts.append(" " * cell)
                continue
            v = levels.get(d, 0)
            if extra and not v:
                v = extra.get(d, 0)
            glyph = "■" + (" " if cell == 2 else "")
            if color:
                r, g, b = _rgb(palette[v])
                parts.append(f"\x1b[38;2;{r};{g};{b}m{glyph}\x1b[0m")
            else:
                parts.append(ASCII_RAMP[v] + (" " if cell == 2 else ""))
        lines.append("".join(parts).rstrip())
    lines.append(f"    {page.label:<20}Less " + (
        "".join(f"\x1b[38;2;{';'.join(map(str, _rgb(c)))}m■\x1b[0m " for c in palette)
        if color else ASCII_RAMP.replace(" ", "_") + " ") + "More")
    return "\n".join(lines)


def svg(pages: List[Page], levels: Dict[dt.date, int], theme: str = "light",
        title: Optional[str] = None) -> str:
    """An SVG picture of one or more pages stacked vertically."""
    size, gap = 10, 3
    pitch = size + gap
    left, top = 34, 24
    panel_h = top + 7 * pitch + 22
    width = left + max(p.ncols for p in pages) * pitch + 10
    height = panel_h * len(pages) + (24 if title else 0)
    palette = PALETTES[theme]
    text_color = "#57606a" if theme == "light" else "#8b949e"
    bg = "#ffffff" if theme == "light" else "#0d1117"
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="-apple-system, Segoe UI, Helvetica, '
        f'Arial, sans-serif" font-size="9">',
        f'<rect width="100%" height="100%" fill="{bg}"/>',
    ]
    y0 = 0
    if title:
        out.append(f'<text x="{left}" y="16" font-size="12" fill="{text_color}">{_esc(title)}</text>')
        y0 = 24
    for page in pages:
        for c, name in month_columns(page):
            out.append(f'<text x="{left + c * pitch}" y="{y0 + 14}" '
                       f'fill="{text_color}">{name}</text>')
        for r, label in enumerate(DAY_LABELS):
            if label:
                out.append(f'<text x="2" y="{y0 + top + r * pitch + 8}" '
                           f'fill="{text_color}">{label}</text>')
        for c in range(page.ncols):
            for r in range(7):
                d = page.date_of(c, r)
                if not page.is_visible(d):
                    continue
                v = levels.get(d, 0)
                out.append(f'<rect x="{left + c * pitch}" y="{y0 + top + r * pitch}" '
                           f'width="{size}" height="{size}" rx="2" fill="{palette[v]}">'
                           f'<title>{d.isoformat()}</title></rect>')
        out.append(f'<text x="{left}" y="{y0 + top + 7 * pitch + 12}" '
                   f'fill="{text_color}">{_esc(page.label)}</text>')
        y0 += panel_h
    out.append("</svg>")
    return "\n".join(out)


def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
