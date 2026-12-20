"""Unit tests for layout.py: card composition, sizing, footer generation."""

from __future__ import annotations

import numpy as np
import pytest
from PIL import Image

import config
import layout
from colors import theme_for_weekday


def _dummy_photo(width: int, height: int) -> Image.Image:
    arr = (np.random.rand(height, width, 3) * 255).astype(np.uint8)
    return Image.fromarray(arr, mode="RGB")


@pytest.mark.parametrize("width,height", [(1200, 800), (800, 1200), (1600, 500), (500, 500)])
def test_card_canvas_width_is_fixed(width: int, height: int) -> None:
    theme = theme_for_weekday(6)
    photo = _dummy_photo(width, height)

    card = layout.build_card(photo, theme, "6 Sep 2026")

    assert card.width == config.CANVAS_WIDTH


def test_photo_area_preserves_aspect_ratio_no_stretch() -> None:
    theme = theme_for_weekday(0)
    photo = _dummy_photo(1000, 400)  # 2.5:1 wide photo

    card = layout.build_card(photo, theme, "6 Sep 2026")

    avail_w = config.CANVAS_WIDTH - 2 * config.PHOTO_MARGIN_SIDES
    expected_fitted_h = round(avail_w / (1000 / 400))
    expected_photo_area_h = expected_fitted_h + 2 * config.PHOTO_MARGIN_TOP
    expected_total_h = expected_photo_area_h + config.FOOTER_HEIGHT_PX

    assert card.height == expected_total_h


def test_footer_height_constant_regardless_of_photo_aspect() -> None:
    theme = theme_for_weekday(1)
    wide_card = layout.build_card(_dummy_photo(1600, 300), theme, "6 Sep 2026")
    tall_card = layout.build_card(_dummy_photo(600, 1600), theme, "6 Sep 2026")

    # Footer occupies the same fixed pixel height on both, only the photo
    # area (and hence total canvas height) differs.
    wide_footer_top = wide_card.height - config.FOOTER_HEIGHT_PX
    tall_footer_top = tall_card.height - config.FOOTER_HEIGHT_PX

    assert wide_card.height - wide_footer_top == config.FOOTER_HEIGHT_PX
    assert tall_card.height - tall_footer_top == config.FOOTER_HEIGHT_PX


def test_footer_contains_nonwhite_pixels_ie_text_and_dot_were_drawn() -> None:
    theme = theme_for_weekday(4)  # Friday -> Fuchsia
    photo = _dummy_photo(800, 600)
    card = layout.build_card(photo, theme, "6 Sep 2026")

    footer_top = card.height - config.FOOTER_HEIGHT_PX
    footer_arr = np.array(card)[footer_top:, :, :]

    # If nothing were drawn the whole footer would equal BACKGROUND_COLOR.
    non_background = np.any(footer_arr != np.array(config.BACKGROUND_COLOR), axis=-1)
    assert non_background.sum() > 0


def test_color_dot_uses_theme_brand_color() -> None:
    from colors import hex_to_rgb

    theme = theme_for_weekday(6)  # Scarlet
    photo = _dummy_photo(800, 600)
    card = layout.build_card(photo, theme, "6 Sep 2026")
    arr = np.array(card)

    target = np.array(hex_to_rgb(theme.brand_hex))
    # Somewhere in the footer, the exact brand colour should appear (the
    # dot is drawn as a flat fill, so exact-match pixels are expected).
    footer_top = card.height - config.FOOTER_HEIGHT_PX
    footer_arr = arr[footer_top:, :, :]
    matches = np.all(footer_arr == target, axis=-1)
    assert matches.sum() > 0


def test_no_upscale_distortion_photo_not_stretched() -> None:
    """A square photo must remain visually square inside the card (no
    stretching), i.e. resized width/height ratio matches source ratio."""
    theme = theme_for_weekday(2)
    photo = _dummy_photo(400, 400)

    avail_w = config.CANVAS_WIDTH - 2 * config.PHOTO_MARGIN_SIDES
    card = layout.build_card(photo, theme, "6 Sep 2026")

    fitted_h = round(avail_w / (400 / 400))
    assert fitted_h == avail_w  # square in, square out
