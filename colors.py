"""
colors.py — Day → colour-treatment definitions for ABCD.

Two separate colour notions are kept deliberately independent, per spec:

1. Brand colour (hex) — used for the little dot in the footer.
2. HSV mask parameters — used to decide which pixels of the *photo*
   keep their colour. These are tuned for good real-world selective-colour
   results and are NOT required to visually equal the brand hex.

Hue is expressed here in normal 0-360 degrees for readability; processor.py
converts to OpenCV's 0-179 hue scale when building masks.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DayTheme:
    key: str                 # stable identifier, e.g. "scarlet"
    label: str                # "Scarlet Sunday"
    brand_hex: str             # footer dot colour
    is_monochrome: bool         # True only for Saturday
    hue_center_deg: float = 0.0   # centre of target hue (0-360)
    hue_halfwidth_deg: float = 0.0  # soft falloff half-width in degrees
    exclude_skin: bool = False     # apply YCrCb skin-tone protection


# weekday() from Python's datetime: Monday=0 ... Sunday=6
# We index this tuple by that convention for a direct lookup.
DAY_THEMES: tuple[DayTheme, ...] = (
    DayTheme(  # Monday
        key="mandarin",
        label="Mandarin Monday",
        brand_hex="#F28C28",
        is_monochrome=False,
        hue_center_deg=28,
        hue_halfwidth_deg=34,
        exclude_skin=True,
    ),
    DayTheme(  # Tuesday
        key="topaz",
        label="Topaz Tuesday",
        brand_hex="#E0B000",
        is_monochrome=False,
        hue_center_deg=48,
        hue_halfwidth_deg=32,
        exclude_skin=True,
    ),
    DayTheme(  # Wednesday
        key="wasabi",
        label="Wasabi Wednesday",
        brand_hex="#7FAE2A",
        is_monochrome=False,
        hue_center_deg=78,
        hue_halfwidth_deg=48,
    ),
    DayTheme(  # Thursday
        key="turquoise",
        label="Turquoise Thursday",
        brand_hex="#20C4C7",
        is_monochrome=False,
        hue_center_deg=185,
        hue_halfwidth_deg=44,
    ),
    DayTheme(  # Friday
        key="fuchsia",
        label="Fuchsia Friday",
        brand_hex="#D629A8",
        is_monochrome=False,
        hue_center_deg=320,
        hue_halfwidth_deg=46,
    ),
    DayTheme(  # Saturday
        key="silhouette",
        label="Silhouette Saturday",
        brand_hex="#333333",
        is_monochrome=True,
    ),
    DayTheme(  # Sunday
        key="scarlet",
        label="Scarlet Sunday",
        brand_hex="#E32636",
        is_monochrome=False,
        hue_center_deg=358,
        hue_halfwidth_deg=38,
        exclude_skin=True,
    ),
)


def theme_for_weekday(weekday_mon0: int) -> DayTheme:
    """weekday_mon0: Monday=0 .. Sunday=6 (Python's date.weekday())."""
    return DAY_THEMES[weekday_mon0]


def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]
