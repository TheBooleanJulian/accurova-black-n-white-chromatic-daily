#!/usr/bin/env python3
"""Generate assets/accurova_icon_mask.png from the Accurova camera mark.

The mask is a greyscale alpha mask (white glyph = opaque, black =
transparent) derived from the Accurova camera mark in the workspace brand
asset `accurova-stacked.svg` (photobooth sponsor lockup, recreated from
the horizontal brand placeholder). Geometry below mirrors that SVG's
camera-mark group exactly (212x194 local units):

  - top plate:  rect (72, 0) 68x34, rx 8
  - body:       rect (0, 26) 212x168, rx 26
  - lens ring:  circle (106, 110) r 58  (cutout)
  - lens core:  circle (106, 110) r 40  (glyph)
  - lens dot:   circle (106, 110) r 17  (cutout)
  - flash dot:  circle (178, 52) r 9    (cutout)

Rendered at 4x supersampling, downscaled to 512x512 with the glyph
centred and padded to ~78% of the frame (layout.py resizes to 84x84).

Usage: python tools/make_icon_mask.py [output_path]
Requires Pillow only.
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw

OUT_SIZE = 512
SUPERSAMPLE = 4
GLYPH_FRACTION = 0.78  # glyph width as a fraction of the canvas

# Camera-mark geometry in SVG local units (width 212, height 194).
MARK_W, MARK_H = 212.0, 194.0


def render_mask(size: int = OUT_SIZE) -> Image.Image:
    ss = size * SUPERSAMPLE
    img = Image.new("L", (ss, ss), 0)
    draw = ImageDraw.Draw(img)

    glyph_w = ss * GLYPH_FRACTION
    scale = glyph_w / MARK_W
    glyph_h = MARK_H * scale
    ox = (ss - glyph_w) / 2
    oy = (ss - glyph_h) / 2

    def x(v: float) -> float:
        return ox + v * scale

    def y(v: float) -> float:
        return oy + v * scale

    def r(v: float) -> float:
        return v * scale

    # Glyph (white): top plate + body + lens core.
    draw.rounded_rectangle([x(72), y(0), x(72 + 68), y(34)], radius=r(8), fill=255)
    draw.rounded_rectangle([x(0), y(26), x(212), y(26 + 168)], radius=r(26), fill=255)
    draw.ellipse([x(106 - 40), y(110 - 40), x(106 + 40), y(110 + 40)], fill=255)

    # Cutouts (black): lens ring gap, lens centre dot, flash dot.
    # Ring gap = area between r58 and r40 circles.
    draw.ellipse([x(106 - 58), y(110 - 58), x(106 + 58), y(110 + 58)], fill=0)
    draw.ellipse([x(106 - 40), y(110 - 40), x(106 + 40), y(110 + 40)], fill=255)
    draw.ellipse([x(106 - 17), y(110 - 17), x(106 + 17), y(110 + 17)], fill=0)
    draw.ellipse([x(178 - 9), y(52 - 9), x(178 + 9), y(52 + 9)], fill=0)

    return img.resize((size, size), Image.LANCZOS)


def main() -> None:
    default_out = Path(__file__).resolve().parent.parent / "assets" / "accurova_icon_mask.png"
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else default_out
    out.parent.mkdir(parents=True, exist_ok=True)
    render_mask().save(out, format="PNG")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
