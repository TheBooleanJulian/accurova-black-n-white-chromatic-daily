"""Unit tests for processor.py: timezone/day mapping and colour-mask logic."""

from __future__ import annotations

import colorsys
from datetime import datetime
from zoneinfo import ZoneInfo

import numpy as np
import pytest
from PIL import Image

import processor
from colors import theme_for_weekday

SGT = ZoneInfo("Asia/Singapore")

# 2024-01-01 was a Monday, so this anchor gives one clean Mon..Sun week
# for exercising every branch of the weekday -> theme mapping.
WEEK_ANCHOR = datetime(2024, 1, 1, 12, 0, tzinfo=SGT)
EXPECTED_LABELS_MON_FIRST = [
    "Mandarin Monday",
    "Topaz Tuesday",
    "Wasabi Wednesday",
    "Turquoise Thursday",
    "Fuchsia Friday",
    "Silhouette Saturday",
    "Scarlet Sunday",
]


@pytest.mark.parametrize("offset,expected_label", list(enumerate(EXPECTED_LABELS_MON_FIRST)))
def test_weekday_maps_to_correct_theme(offset: int, expected_label: str) -> None:
    from datetime import timedelta

    now = WEEK_ANCHOR + timedelta(days=offset)
    theme = processor.get_today_theme(now)
    assert theme.label == expected_label


def test_saturday_is_monochrome_flag() -> None:
    theme = theme_for_weekday(5)  # Saturday, Monday=0
    assert theme.is_monochrome is True
    assert theme.label == "Silhouette Saturday"


def test_non_saturday_is_not_monochrome() -> None:
    for i in range(7):
        if i == 5:  # Saturday
            continue
        assert theme_for_weekday(i).is_monochrome is False


def test_format_display_date_no_leading_zero() -> None:
    now = datetime(2026, 9, 6, 8, 0, tzinfo=SGT)
    assert processor.format_display_date(now) == "6 Sep 2026"


def test_asia_singapore_used_not_naive_local_time() -> None:
    # A moment that is Saturday in UTC but already Sunday in Singapore
    # (UTC+8): 2026-09-05 20:00 UTC == 2026-09-06 04:00 SGT (Sunday).
    utc_dt = datetime(2026, 9, 5, 20, 0, tzinfo=ZoneInfo("UTC"))
    sgt_dt = utc_dt.astimezone(SGT)
    theme = processor.get_today_theme(sgt_dt)
    assert theme.label == "Scarlet Sunday"


# --------------------------------------------------------------------------
# Colour mask behaviour
# --------------------------------------------------------------------------
def _solid_rgb_image(rgb: tuple[int, int, int], size: int = 64) -> Image.Image:
    arr = np.zeros((size, size, 3), dtype=np.uint8)
    arr[:, :] = rgb
    return Image.fromarray(arr, mode="RGB")


def _hue_to_rgb(hue_deg: float, sat: float = 0.85, val: float = 0.85) -> tuple[int, int, int]:
    r, g, b = colorsys.hsv_to_rgb(hue_deg / 360.0, sat, val)
    return int(r * 255), int(g * 255), int(b * 255)


def _channel_spread(arr: np.ndarray) -> float:
    """A simple 'how colourful is this' proxy: max-min across RGB, averaged."""
    return float(np.mean(arr.max(axis=-1).astype(np.int32) - arr.min(axis=-1).astype(np.int32)))


def test_target_hue_pixels_remain_colored_for_scarlet() -> None:
    theme = theme_for_weekday(6)  # Sunday -> Scarlet
    scarlet_rgb = _hue_to_rgb(theme.hue_center_deg)
    img = _solid_rgb_image(scarlet_rgb)

    result = processor.process_image(img, theme)
    result_arr = np.array(result)

    original_spread = _channel_spread(np.array(img))
    result_spread = _channel_spread(result_arr)

    # The target hue should survive with most of its original saturation.
    assert result_spread > original_spread * 0.5


def test_off_hue_pixels_become_desaturated_for_scarlet() -> None:
    theme = theme_for_weekday(6)  # Sunday -> Scarlet
    # Cyan is roughly opposite scarlet on the wheel -> should be desaturated.
    off_hue_rgb = _hue_to_rgb(185)
    img = _solid_rgb_image(off_hue_rgb)

    result = processor.process_image(img, theme)
    result_arr = np.array(result)

    assert _channel_spread(result_arr) < _channel_spread(np.array(img)) * 0.2


def test_neutral_gray_pixels_stay_neutral() -> None:
    theme = theme_for_weekday(2)  # Wednesday -> Wasabi
    img = _solid_rgb_image((128, 128, 128))

    result = processor.process_image(img, theme)
    result_arr = np.array(result)

    assert _channel_spread(result_arr) < 3  # essentially untouched grey


def test_skin_tone_keeps_color_on_mandarin_monday() -> None:
    """Skin-tone protection is implemented (see _skin_exclusion_mask) but
    intentionally disabled by default (config.ENABLE_SKIN_PROTECTION):
    skin is treated like any other subject and keeps its natural colour
    on days whose target hue is nearby, rather than being desaturated."""
    theme = theme_for_weekday(0)  # Monday -> Mandarin (warm hue overlaps skin)
    skin_rgb = (224, 172, 130)  # a typical light skin tone, warm/orange-leaning
    img = _solid_rgb_image(skin_rgb)

    result = processor.process_image(img, theme)
    result_arr = np.array(result)

    original_spread = _channel_spread(np.array(img))
    result_spread = _channel_spread(result_arr)

    # With skin protection off, this hue falls well within Mandarin's
    # range, so it should keep most of its original colour spread.
    assert result_spread > original_spread * 0.7


def test_skin_protection_available_but_disabled_by_default() -> None:
    import config

    assert config.ENABLE_SKIN_PROTECTION is False


def test_saturday_produces_monochrome_output() -> None:
    theme = theme_for_weekday(5)  # Saturday
    colorful_rgb = (200, 60, 40)
    img = _solid_rgb_image(colorful_rgb)

    result = processor.process_image(img, theme)
    result_arr = np.array(result)

    assert _channel_spread(result_arr) == 0  # perfectly gray, R == G == B everywhere


def test_output_preserves_aspect_ratio_and_size() -> None:
    theme = theme_for_weekday(3)  # Thursday -> Turquoise
    img = Image.fromarray(np.zeros((300, 500, 3), dtype=np.uint8) + 100, mode="RGB")

    result = processor.process_image(img, theme)

    assert result.size == img.size


def test_load_image_from_bytes_rejects_garbage() -> None:
    with pytest.raises(processor.ImageProcessingError):
        processor.load_image_from_bytes(b"not an image")
