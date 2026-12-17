"""Pixel fonts drawn from scratch for Tessera.

``big``   is 5 pixels wide and 7 tall, so letters fill the whole graph height.
``small`` is 3 pixels wide and 5 tall, sitting on rows 1-5, so about 13
characters fit in one year instead of 8.

Both fonts are original to this project and dedicated to the public domain
along with the rest of the code.
"""

from __future__ import annotations

from typing import Dict, List, Sequence

from .grid import HEIGHT, Grid, hconcat

Glyphs = Dict[str, List[str]]


def _g(spec: str) -> List[str]:
    """Split a space-separated glyph spec into rows."""
    return spec.split()


BIG: Glyphs = {
    "A": _g(".###. #...# #...# ##### #...# #...# #...#"),
    "B": _g("####. #...# #...# ####. #...# #...# ####."),
    "C": _g(".###. #...# #.... #.... #.... #...# .###."),
    "D": _g("####. #...# #...# #...# #...# #...# ####."),
    "E": _g("##### #.... #.... ####. #.... #.... #####"),
    "F": _g("##### #.... #.... ####. #.... #.... #...."),
    "G": _g(".###. #...# #.... #.### #...# #...# .###."),
    "H": _g("#...# #...# #...# ##### #...# #...# #...#"),
    "I": _g("### .#. .#. .#. .#. .#. ###"),
    "J": _g("..### ...#. ...#. ...#. ...#. #..#. .##.."),
    "K": _g("#...# #..#. #.#.. ##... #.#.. #..#. #...#"),
    "L": _g("#.... #.... #.... #.... #.... #.... #####"),
    "M": _g("#...# ##.## #.#.# #.#.# #...# #...# #...#"),
    "N": _g("#...# #...# ##..# #.#.# #..## #...# #...#"),
    "O": _g(".###. #...# #...# #...# #...# #...# .###."),
    "P": _g("####. #...# #...# ####. #.... #.... #...."),
    "Q": _g(".###. #...# #...# #...# #.#.# #..#. .##.#"),
    "R": _g("####. #...# #...# ####. #.#.. #..#. #...#"),
    "S": _g(".#### #.... #.... .###. ....# ....# ####."),
    "T": _g("##### ..#.. ..#.. ..#.. ..#.. ..#.. ..#.."),
    "U": _g("#...# #...# #...# #...# #...# #...# .###."),
    "V": _g("#...# #...# #...# #...# #...# .#.#. ..#.."),
    "W": _g("#...# #...# #...# #.#.# #.#.# #.#.# .#.#."),
    "X": _g("#...# #...# .#.#. ..#.. .#.#. #...# #...#"),
    "Y": _g("#...# #...# .#.#. ..#.. ..#.. ..#.. ..#.."),
    "Z": _g("##### ....# ...#. ..#.. .#... #.... #####"),
    "0": _g(".###. #...# #..## #.#.# ##..# #...# .###."),
    "1": _g(".#. ##. .#. .#. .#. .#. ###"),
    "2": _g(".###. #...# ....# ...#. ..#.. .#... #####"),
    "3": _g("##### ...#. ..#.. ...#. ....# #...# .###."),
    "4": _g("...#. ..##. .#.#. #..#. ##### ...#. ...#."),
    "5": _g("##### #.... ####. ....# ....# #...# .###."),
    "6": _g("..##. .#... #.... ####. #...# #...# .###."),
    "7": _g("##### ....# ...#. ..#.. .#... .#... .#..."),
    "8": _g(".###. #...# #...# .###. #...# #...# .###."),
    "9": _g(".###. #...# #...# .#### ....# ...#. .##.."),
    " ": _g("... ... ... ... ... ... ..."),
    "!": _g("# # # # # . #"),
    "?": _g(".###. #...# ....# ...#. ..#.. ..... ..#.."),
    ".": _g(". . . . . . #"),
    ",": _g(".. .. .. .. .. .# #."),
    ":": _g(". . # . . # ."),
    ";": _g(".. .. .# .. .. .# #."),
    "'": _g("# # . . . . ."),
    '"': _g("#.# #.# ... ... ... ... ..."),
    "-": _g("... ... ... ### ... ... ..."),
    "+": _g("... ... .#. ### .#. ... ..."),
    "=": _g("... ... ### ... ### ... ..."),
    "_": _g("..... ..... ..... ..... ..... ..... #####"),
    "/": _g("....# ....# ...#. ..#.. .#... #.... #...."),
    "(": _g(".# #. #. #. #. #. .#"),
    ")": _g("#. .# .# .# .# .# #."),
    "<": _g("...# ..#. .#.. #... .#.. ..#. ...#"),
    ">": _g("#... .#.. ..#. ...# ..#. .#.. #..."),
    "#": _g(".#.#. .#.#. ##### .#.#. ##### .#.#. .#.#."),
    "*": _g("..... #.#.# .###. ##### .###. #.#.# ....."),
    "@": _g(".###. #...# #.### #.#.# #.### #.... .###."),
    "&": _g(".##.. #..#. #.#.. .#... #.#.# #..#. .##.#"),
    "$": _g("..#.. .#### #.#.. .###. ..#.# ####. ..#.."),
    "%": _g("##..# ##..# ...#. ..#.. .#... #..## #..##"),
    "♥": _g(".##.##. ####### ####### .#####. ..###.. ...#... ......."),
}

SMALL: Glyphs = {
    "A": _g(".#. #.# ### #.# #.#"),
    "B": _g("##. #.# ##. #.# ##."),
    "C": _g(".## #.. #.. #.. .##"),
    "D": _g("##. #.# #.# #.# ##."),
    "E": _g("### #.. ##. #.. ###"),
    "F": _g("### #.. ##. #.. #.."),
    "G": _g(".## #.. #.# #.# .##"),
    "H": _g("#.# #.# ### #.# #.#"),
    "I": _g("### .#. .#. .#. ###"),
    "J": _g("..# ..# ..# #.# .#."),
    "K": _g("#.# #.# ##. #.# #.#"),
    "L": _g("#.. #.. #.. #.. ###"),
    "M": _g("#.# ### ### #.# #.#"),
    "N": _g("##. #.# #.# #.# #.#"),
    "O": _g(".#. #.# #.# #.# .#."),
    "P": _g("##. #.# ##. #.. #.."),
    "Q": _g(".#. #.# #.# ##. .##"),
    "R": _g("##. #.# ##. #.# #.#"),
    "S": _g(".## #.. .#. ..# ##."),
    "T": _g("### .#. .#. .#. .#."),
    "U": _g("#.# #.# #.# #.# ###"),
    "V": _g("#.# #.# #.# #.# .#."),
    "W": _g("#.# #.# ### ### #.#"),
    "X": _g("#.# #.# .#. #.# #.#"),
    "Y": _g("#.# #.# .#. .#. .#."),
    "Z": _g("### ..# .#. #.. ###"),
    "0": _g("### #.# #.# #.# ###"),
    "1": _g(".#. ##. .#. .#. ###"),
    "2": _g("##. ..# .#. #.. ###"),
    "3": _g("##. ..# .#. ..# ##."),
    "4": _g("#.# #.# ### ..# ..#"),
    "5": _g("### #.. ##. ..# ##."),
    "6": _g(".## #.. ### #.# ###"),
    "7": _g("### ..# .#. .#. .#."),
    "8": _g("### #.# ### #.# ###"),
    "9": _g("### #.# ### ..# ##."),
    " ": _g(".. .. .. .. .."),
    "!": _g("# # # . #"),
    "?": _g("##. ..# .#. ... .#."),
    ".": _g(". . . . #"),
    ",": _g(".. .. .. .# #."),
    ":": _g(". # . # ."),
    "'": _g("# # . . ."),
    "-": _g("... ... ### ... ..."),
    "+": _g("... .#. ### .#. ..."),
    "=": _g("... ### ... ### ..."),
    "/": _g("..# ..# .#. #.. #.."),
    "♥": _g("#.# ### ### .#. ..."),
}

FONTS: Dict[str, Glyphs] = {"big": BIG, "small": SMALL}
# Rows the small font sits on (it is 5 tall, the graph is 7).
_TOP = {"big": 0, "small": 1}


class UnsupportedCharacter(ValueError):
    pass


def glyph(ch: str, font: str = "big", level: int = 4) -> Grid:
    glyphs = FONTS[font]
    key = ch.upper() if ch not in glyphs else ch
    if key not in glyphs:
        supported = "".join(sorted(glyphs))
        raise UnsupportedCharacter(
            f"the {font} font has no {ch!r}; supported characters: {supported}"
        )
    return Grid.from_strings(glyphs[key], level=level, top=_TOP[font])


def text_width(text: str, font: str = "big", spacing: int = 1) -> int:
    if not text:
        return 0
    return sum(len(FONTS[font][_key(c, font)][0]) for c in text) + spacing * (len(text) - 1)


def _key(ch: str, font: str) -> str:
    glyphs = FONTS[font]
    key = ch if ch in glyphs else ch.upper()
    if key not in glyphs:
        glyph(ch, font)  # raises with a helpful message
    return key


def shade_for(index: int, shade: str) -> int:
    """Level for the index-th visible character under a shading style."""
    if shade == "cycle":
        return (2, 3, 4)[index % 3]
    if shade == "pulse":
        return (1, 2, 3, 4, 3, 2)[index % 6]
    if shade not in ("1", "2", "3", "4"):
        raise ValueError("--shade must be 1-4, 'cycle' or 'pulse'")
    return int(shade)


def render(text: str, font: str = "big", shade: str = "4", spacing: int = 1) -> Grid:
    """Render a line of text as a grid."""
    if font not in FONTS:
        raise ValueError(f"unknown font {font!r}; choose from {', '.join(FONTS)}")
    parts = []
    visible = 0
    for ch in text:
        level = shade_for(visible, shade)
        parts.append(glyph(ch, font, level))
        if not ch.isspace():
            visible += 1
    return hconcat(parts, gap=spacing)


def _pack_words(text: str, widths: Sequence[int], font: str, spacing: int) -> List[List[str]]:
    """Fill pages word by word; raises ValueError if a page overflows."""
    pages: List[List[str]] = [[] for _ in widths]
    page = 0

    def fits(chars: List[str], p: int) -> bool:
        return text_width("".join(chars), font, spacing) <= widths[p]

    for word in text.split(" "):
        if not word:
            continue
        candidate = pages[page] + ([" "] if pages[page] else []) + list(word)
        if fits(candidate, page):
            pages[page] = candidate
            continue
        if pages[page]:
            page += 1
        if page >= len(widths) or not fits(list(word), page):
            raise ValueError("doesn't fit word by word")
        pages[page] = list(word)
    return pages


def _pack_chars(text: str, widths: Sequence[int], font: str, spacing: int) -> List[List[str]]:
    """Fill pages character by character, breaking words where needed."""
    pages: List[List[str]] = [[] for _ in widths]
    page = 0
    for i, ch in enumerate(text):
        if ch == " " and not pages[page]:
            continue  # no leading spaces on a fresh page
        candidate = pages[page] + [ch]
        if text_width("".join(candidate), font, spacing) <= widths[page]:
            pages[page] = candidate
            continue
        page += 1
        if page >= len(widths):
            if ch == " " and not text[i:].strip():
                break  # only trailing spaces were left over
            raise ValueError("doesn't fit")
        if ch == " ":
            continue
        if text_width(ch, font, spacing) > widths[page]:
            raise ValueError("doesn't fit")
        pages[page] = [ch]
    for chars in pages:
        while chars and chars[-1] == " ":
            chars.pop()
    return pages


def render_pages(text: str, widths: Sequence[int], font: str = "big",
                 shade: str = "4", spacing: int = 1) -> List[Grid]:
    """Lay text out over several pages (years), never splitting a character.

    Whole words are kept on one page when the text still fits that way;
    otherwise words break between characters. Returns one grid per page,
    empty for unused pages. Raises ValueError if the text can't fit at all.
    """
    if not widths:
        raise ValueError("no pages to draw on")
    for ch in text:
        _key(ch, font)  # fail early on unsupported characters
    try:
        pages = _pack_words(text, widths, font, spacing)
    except ValueError:
        try:
            pages = _pack_chars(text, widths, font, spacing)
        except ValueError:
            raise ValueError(_too_long(text, font, widths)) from None
    out = []
    offset = 0  # shading carries across pages so 'cycle' doesn't restart each year
    for chars in pages:
        parts = []
        for ch in chars:
            parts.append(glyph(ch, font, shade_for(offset, shade)))
            if not ch.isspace():
                offset += 1
        out.append(hconcat(parts, gap=spacing) if parts else Grid.blank(0))
    return out


def _too_long(text: str, font: str, widths: Sequence[int]) -> str:
    need = text_width(text, font)
    have = sum(widths)
    tips = ["spread it over more years, e.g. --where 2015-2018"]
    if font == "big":
        tips.insert(0, "try --font small")
    if need <= have:
        return (f"{text!r} doesn't quite fit in {len(widths)} year(s) once it's split "
                f"between them (letters can't be cut in half); " + " or ".join(tips) + ".")
    return (f"{text!r} needs about {need} columns but only {have} fit in "
            f"{len(widths)} year(s); " + " or ".join(tips) + ".")


def charset(font: str = "big") -> str:
    return "".join(sorted(FONTS[font]))
