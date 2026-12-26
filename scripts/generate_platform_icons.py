#!/usr/bin/env python3
"""Generate Windows (.ico) and Apple macOS (.icns) three-bar GEM application icons."""
from __future__ import annotations

import io
import struct
import sys
from pathlib import Path
from typing import Callable

import cairo
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))
from caustic.browser_icon import render_gem_browser_icon_pil  # noqa: E402

ICONS_DIR = REPO_ROOT / "src" / "caustic" / "icons"

PANEL_BAR_HEX = {"blue": "#1D4ED8", "black": "#111827", "pink": "#EC4899"}
DEFAULT_ORDER = ("blue", "black", "pink")


def _hex_rgb(h: str) -> tuple[float, float, float]:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def render_pil(size: int) -> Image.Image:
    """Render the exact three-bar GEM logo via Cairo onto a transparent RGBA Pillow image."""
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    cr = cairo.Context(surf)
    cr.set_antialias(cairo.ANTIALIAS_BEST)
    bw = size * 0.24
    bh = size * 0.80
    gap = size * 0.08
    x0 = (size - (3 * bw + 2 * gap)) / 2.0
    y0 = (size - bh) / 2.0
    r = max(1.0, bw * 0.16)
    import math

    for idx, key in enumerate(DEFAULT_ORDER):
        x = x0 + idx * (bw + gap)
        cr.new_sub_path()
        cr.arc(x + bw - r, y0 + r, r, -math.pi / 2, 0)
        cr.arc(x + bw - r, y0 + bh - r, r, 0, math.pi / 2)
        cr.arc(x + r, y0 + bh - r, r, math.pi / 2, math.pi)
        cr.arc(x + r, y0 + r, r, math.pi, 1.5 * math.pi)
        cr.close_path()
        cr.set_source_rgb(*_hex_rgb(PANEL_BAR_HEX[key]))
        cr.fill()
    buf = io.BytesIO()
    surf.write_to_png(buf)
    buf.seek(0)
    return Image.open(buf).convert("RGBA")


def build_icns(out_path: Path, renderer: Callable[[int], Image.Image] = render_pil) -> None:
    """Pack PNG-encoded icon chunks into a valid Apple ICNS container (128, 256, 512, 1024)."""
    # Apple ICNS PNG type codes: ic07 (128), ic08 (256), ic09 (512), ic10 (1024)
    chunks = bytearray()
    for code, sz in ((b"ic07", 128), (b"ic08", 256), (b"ic09", 512), (b"ic10", 1024)):
        img = renderer(sz)
        bio = io.BytesIO()
        img.save(bio, format="PNG")
        data = bio.getvalue()
        chunks += code + struct.pack(">I", 8 + len(data)) + data
    total = 8 + len(chunks)
    out_path.write_bytes(b"icns" + struct.pack(">I", total) + bytes(chunks))


def main() -> int:
    ICONS_DIR.mkdir(parents=True, exist_ok=True)
    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    outputs: list[Path] = []
    for prefix, renderer in (("gem-icon", render_pil), ("gem-browser-icon", render_gem_browser_icon_pil)):
        img256 = renderer(256)
        png_p = ICONS_DIR / f"{prefix}.png"
        ico_p = ICONS_DIR / f"{prefix}.ico"
        icns_p = ICONS_DIR / f"{prefix}.icns"
        img256.save(png_p, format="PNG")
        img256.save(ico_p, format="ICO", sizes=sizes)
        build_icns(icns_p, renderer=renderer)
        outputs.extend((png_p, ico_p, icns_p))
    for p in outputs:
        print(f"wrote {p.relative_to(REPO_ROOT)} ({p.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
