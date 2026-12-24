"""Loading pictures: PNG files (decoded here, no dependencies) and text art.

Darker pixels become darker greens. A PNG that is exactly 7 pixels tall is
used pixel for pixel, so you can draw a 51 x 7 image in any paint program
and get exactly what you drew. Anything taller is shrunk to 7 rows.

If Pillow happens to be installed, other formats (JPEG, GIF, WebP, ...) work
too; Tessera itself never needs it.
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

from .grid import HEIGHT, Grid

RGBA = Tuple[int, int, int, int]
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}


class ImageError(ValueError):
    pass


# --------------------------------------------------------------------------
# PNG decoding
# --------------------------------------------------------------------------
def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def _unfilter(raw: bytes, height: int, stride: int, bpp: int) -> List[bytearray]:
    rows: List[bytearray] = []
    prev = bytearray(stride)
    pos = 0
    for _ in range(height):
        if pos + 1 + stride > len(raw):
            raise ImageError("PNG data ends early")
        ftype = raw[pos]
        line = bytearray(raw[pos + 1:pos + 1 + stride])
        pos += 1 + stride
        if ftype == 0:
            pass
        elif ftype == 1:
            for i in range(bpp, stride):
                line[i] = (line[i] + line[i - bpp]) & 0xFF
        elif ftype == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 0xFF
        elif ftype == 3:
            for i in range(stride):
                left = line[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif ftype == 4:
            for i in range(stride):
                left = line[i - bpp] if i >= bpp else 0
                upleft = prev[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + _paeth(left, prev[i], upleft)) & 0xFF
        else:
            raise ImageError(f"unknown PNG filter type {ftype}")
        rows.append(line)
        prev = line
    return rows


def _samples(line: bytes, count: int, depth: int) -> List[int]:
    """Raw sample values (16-bit samples stay 16-bit)."""
    if depth == 8:
        return list(line[:count])
    if depth == 16:
        return [(line[2 * i] << 8) | line[2 * i + 1] for i in range(count)]
    out = []
    per_byte = 8 // depth
    mask = (1 << depth) - 1
    for i in range(count):
        byte = line[i // per_byte]
        shift = 8 - depth * (i % per_byte + 1)
        out.append((byte >> shift) & mask)
    return out


def decode_png(data: bytes) -> Tuple[int, int, List[RGBA]]:
    """Decode a non-interlaced PNG into (width, height, RGBA pixels)."""
    try:
        return _decode_png(data)
    except ImageError:
        raise
    except (struct.error, IndexError, ValueError) as e:
        raise ImageError(f"PNG is damaged: {e}") from None


def _decode_png(data: bytes) -> Tuple[int, int, List[RGBA]]:
    if not data.startswith(PNG_SIGNATURE):
        raise ImageError("not a PNG file")
    pos = len(PNG_SIGNATURE)
    ihdr = None
    palette: List[Tuple[int, int, int]] = []
    trns = b""
    idat = bytearray()
    while pos + 8 <= len(data):
        length, ctype = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            ihdr = struct.unpack(">IIBBBBB", body)
        elif ctype == b"PLTE":
            palette = [tuple(body[i:i + 3]) for i in range(0, len(body) - 2, 3)]
        elif ctype == b"tRNS":
            trns = bytes(body)
        elif ctype == b"IDAT":
            idat += body
        elif ctype == b"IEND":
            break
    if ihdr is None:
        raise ImageError("PNG has no header")
    width, height, depth, color, _comp, _filt, interlace = ihdr
    if interlace:
        raise ImageError("interlaced PNGs aren't supported; re-save without interlacing "
                         "or install Pillow")
    if color not in _CHANNELS:
        raise ImageError(f"unsupported PNG colour type {color}")
    channels = _CHANNELS[color]
    bits = channels * depth
    stride = (width * bits + 7) // 8
    bpp = max(1, bits // 8)
    try:
        raw = zlib.decompress(bytes(idat))
    except zlib.error as e:
        raise ImageError(f"PNG data is damaged: {e}")
    lines = _unfilter(raw, height, stride, bpp)
    if width * height > 40_000_000:
        raise ImageError("that image is enormous; shrink it first")
    maxval = (1 << depth) - 1

    def scale(v: int) -> int:
        if depth == 16:
            return v >> 8
        return v * 255 // maxval if depth < 8 else v

    pixels: List[RGBA] = []
    for line in lines:
        s = _samples(line, width * channels, depth)
        for i in range(width):
            px = s[i * channels:(i + 1) * channels]
            if color == 0:
                g = scale(px[0])
                key = struct.unpack(">H", trns[:2])[0] if len(trns) >= 2 else None
                a = 0 if key is not None and px[0] == key else 255
                pixels.append((g, g, g, a))
            elif color == 2:
                a = 255
                if len(trns) >= 6 and tuple(px) == struct.unpack(">HHH", trns[:6]):
                    a = 0
                pixels.append((scale(px[0]), scale(px[1]), scale(px[2]), a))
            elif color == 3:
                idx = px[0]
                if idx >= len(palette):
                    raise ImageError("PNG palette index out of range")
                r, g, b = palette[idx]
                a = trns[idx] if idx < len(trns) else 255
                pixels.append((r, g, b, a))
            elif color == 4:
                g = scale(px[0])
                pixels.append((g, g, g, scale(px[1])))
            else:
                pixels.append((scale(px[0]), scale(px[1]), scale(px[2]), scale(px[3])))
    return width, height, pixels


def _load_with_pillow(path: Path) -> Tuple[int, int, List[RGBA]]:
    try:
        from PIL import Image  # type: ignore
    except ImportError:
        raise ImageError(f"{path.name}: only PNG and .txt art work out of the box; "
                         "install Pillow for other formats (pip install pillow)")
    try:
        with Image.open(path) as im:
            im = im.convert("RGBA")
            get = getattr(im, "get_flattened_data", None) or im.getdata
            return im.width, im.height, [tuple(p) for p in get()]
    except (OSError, ValueError) as e:
        raise ImageError(f"{path.name}: can't read this image ({e})") from None


# --------------------------------------------------------------------------
# turning pixels into shades
# --------------------------------------------------------------------------
def darkness(px: RGBA) -> float:
    """0.0 for white (or transparent), 1.0 for black."""
    r, g, b, a = px
    alpha = a / 255
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    lum = lum * alpha + 255 * (1 - alpha)  # composite over white
    return 1 - lum / 255


def quantize(value: float, cutoff: float = 0.12) -> int:
    """Map darkness 0..1 to a level 0..4; below ``cutoff`` stays empty."""
    if value < cutoff:
        return 0
    return 1 + min(3, int((value - cutoff) / (1 - cutoff) * 4))


def to_grid(width: int, height: int, pixels: Sequence[RGBA], out_width: Optional[int] = None,
            invert: bool = False, cutoff: float = 0.12) -> Grid:
    if width == 0 or height == 0:
        raise ImageError("the image is empty")
    if out_width is None:
        out_width = width if height == HEIGHT else max(1, round(width * HEIGHT / height))
    dark = [darkness(p) for p in pixels]
    if invert:
        alpha_aware = [1 - d if p[3] else 0.0 for d, p in zip(dark, pixels)]
        dark = alpha_aware
    rows = []
    for oy in range(HEIGHT):
        y0, y1 = oy * height / HEIGHT, (oy + 1) * height / HEIGHT
        row = []
        for ox in range(out_width):
            x0, x1 = ox * width / out_width, (ox + 1) * width / out_width
            total = weight = 0.0
            for sy in range(int(y0), min(height, int(y1 + 0.9999))):
                wy = min(sy + 1, y1) - max(sy, y0)
                if wy <= 0:
                    continue
                for sx in range(int(x0), min(width, int(x1 + 0.9999))):
                    wx = min(sx + 1, x1) - max(sx, x0)
                    if wx <= 0:
                        continue
                    total += dark[sy * width + sx] * wx * wy
                    weight += wx * wy
            row.append(quantize(total / weight if weight else 0.0, cutoff))
        rows.append(row)
    return Grid(rows)


def is_text_art(path: str) -> bool:
    return Path(path).suffix.lower() in (".txt", ".art")


def load(path: str, width: Optional[int] = None, invert: bool = False,
         cutoff: float = 0.12) -> Grid:
    """Load a PNG (or, with Pillow, any image) or a .txt art file."""
    if not 0 <= cutoff < 1:
        raise ImageError("--cutoff must be at least 0 and below 1")
    if width is not None and width < 1:
        raise ImageError("--width must be at least 1")
    p = Path(path)
    if not p.is_file():
        raise ImageError(f"{path}: no such file")
    if is_text_art(path):
        lines = [line.rstrip("\n") for line in p.read_text(encoding="utf-8").splitlines()]
        while lines and not lines[-1].strip():
            lines.pop()
        return Grid.from_strings(lines)
    data = p.read_bytes()
    if data.startswith(PNG_SIGNATURE):
        try:
            w, h, px = decode_png(data)
        except ImageError:
            w, h, px = _load_with_pillow(p)
    else:
        w, h, px = _load_with_pillow(p)
    return to_grid(w, h, px, out_width=width, invert=invert, cutoff=cutoff)


def encode_png(width: int, height: int, pixels: Sequence[RGBA]) -> bytes:
    """Write a simple RGBA PNG (used by the tests)."""
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        for x in range(width):
            raw.extend(pixels[y * width + x])

    def chunk(kind: bytes, body: bytes) -> bytes:
        return (struct.pack(">I", len(body)) + kind + body
                + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF))

    return (PNG_SIGNATURE
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(raw)))
            + chunk(b"IEND", b""))
