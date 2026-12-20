"""
layout.py — Renders the final Accurova editorial card: photo + footer.

All positions/sizes come from config.py. The only runtime-computed
dimension is overall canvas height, which is derived from the incoming
photo's aspect ratio so photos are never cropped or stretched (contain-fit
inside a fixed-width column with a constant-height footer).
"""

from __future__ import annotations

from PIL import Image, ImageDraw, ImageFont

import config
from colors import DayTheme, hex_to_rgb


def _load_font(path, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(path), size)


_icon_mask_cache: Image.Image | None = None


def _load_icon_mask() -> Image.Image:
    """Load the bundled Accurova logo alpha mask (cached across calls)."""
    global _icon_mask_cache
    if _icon_mask_cache is None:
        _icon_mask_cache = Image.open(config.ACCUROVA_ICON_MASK).convert("L")
    return _icon_mask_cache


def _paste_accurova_icon(canvas: Image.Image, box: tuple[float, float, float, float],
                          color: tuple[int, int, int]) -> None:
    """Composite the Accurova logo, tinted `color`, into `box` (x0, y0, x1, y1).

    The bundled asset is Julian's actual Accurova greyscale alpha mask
    (assets/accurova_icon_mask.png, 953x953 from accurova-abcd.zip) —
    white glyph, black/transparent background — so it can be tinted any
    colour here and dropped cleanly onto the white footer with no
    background box. See assets/PROVENANCE.md; do not regenerate it.
    """
    x0, y0, x1, y1 = box
    size = (round(x1 - x0), round(y1 - y0))

    mask = _load_icon_mask().resize(size, Image.LANCZOS)
    icon = Image.new("RGBA", size, color + (255,))
    icon.putalpha(mask)

    canvas.paste(icon, (round(x0), round(y0)), icon)


def build_card(photo: Image.Image, theme: DayTheme, date_str: str) -> Image.Image:
    """Compose the final editorial card: photo on top, branded footer below."""
    canvas_width = config.CANVAS_WIDTH
    avail_w = canvas_width - 2 * config.PHOTO_MARGIN_SIDES

    aspect = photo.width / photo.height
    fitted_h = round(avail_w / aspect)

    # Resize with high-quality resampling; contain-fit is exact here since
    # fitted_h was derived from avail_w / aspect, so no letterboxing needed.
    photo_resized = photo.resize((avail_w, fitted_h), Image.LANCZOS)

    photo_area_height = fitted_h + 2 * config.PHOTO_MARGIN_TOP
    total_height = photo_area_height + config.FOOTER_HEIGHT_PX

    canvas = Image.new("RGB", (canvas_width, total_height), config.BACKGROUND_COLOR)
    canvas.paste(photo_resized, (config.PHOTO_MARGIN_SIDES, config.PHOTO_MARGIN_TOP))

    draw = ImageDraw.Draw(canvas)
    footer_top = photo_area_height

    title_font = _load_font(config.FONT_TITLE, config.FOOTER_TITLE_SIZE)
    day_font = _load_font(config.FONT_DAY, config.FOOTER_DAY_SIZE)
    date_font = _load_font(config.FONT_DATE, config.FOOTER_DATE_SIZE)

    # Title line.
    draw.text(
        (config.FOOTER_PADDING_LEFT, footer_top + config.FOOTER_TITLE_TOP_OFFSET),
        "Accurova BnW Chromatic Daily",
        font=title_font,
        fill=config.TITLE_TEXT_COLOR,
    )

    # Colour dot + day name line.
    dot_d = config.COLOR_DOT_DIAMETER
    day_y = footer_top + config.FOOTER_DAY_TOP_OFFSET
    day_bbox = draw.textbbox((0, 0), theme.label, font=day_font)
    day_text_h = day_bbox[3] - day_bbox[1]
    dot_cy = day_y + day_text_h / 2 - day_bbox[1]
    dot_x0 = config.FOOTER_PADDING_LEFT
    draw.ellipse(
        (dot_x0, dot_cy - dot_d / 2, dot_x0 + dot_d, dot_cy + dot_d / 2),
        fill=hex_to_rgb(theme.brand_hex),
    )
    draw.text(
        (dot_x0 + dot_d + config.COLOR_DOT_TEXT_GAP, day_y),
        theme.label,
        font=day_font,
        fill=config.DAY_TEXT_COLOR,
    )

    # Date line.
    draw.text(
        (config.FOOTER_PADDING_LEFT, footer_top + config.FOOTER_DATE_TOP_OFFSET),
        date_str,
        font=date_font,
        fill=config.DATE_TEXT_COLOR,
    )

    # Accurova logo, right-aligned, vertically centred in the footer.
    icon_size = config.CAMERA_ICON_SIZE
    icon_x1 = canvas_width - config.FOOTER_PADDING_RIGHT
    icon_x0 = icon_x1 - icon_size
    icon_y0 = footer_top + (config.FOOTER_HEIGHT_PX - icon_size) / 2
    _paste_accurova_icon(
        canvas,
        (icon_x0, icon_y0, icon_x1, icon_y0 + icon_size),
        color=config.CAMERA_ICON_COLOR,
    )

    return canvas
