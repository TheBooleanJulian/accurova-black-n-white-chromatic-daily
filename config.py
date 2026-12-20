"""
config.py — Central configuration for ABCD (Accurova BnW Chromatic Daily).

Everything that a deployer or future maintainer might want to tune lives
here: canvas dimensions, timezone, brand colours, fonts, and limits.
Nothing in processor.py / layout.py / bot.py should hardcode a number
that belongs here.
"""

from __future__ import annotations

import os
from pathlib import Path

# --------------------------------------------------------------------------
# Paths
# --------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"

FONT_TITLE = FONTS_DIR / "LiberationSerif-Italic.ttf"     # elegant italic title
FONT_DAY = FONTS_DIR / "LiberationSans-Bold.ttf"          # bold day name
FONT_DATE = FONTS_DIR / "LiberationSans-Regular.ttf"      # regular date

# Accurova logo, footer icon (bottom-right). Stored as a greyscale alpha
# mask (white glyph = opaque, black background = transparent) derived once
# from the brand asset, so the footer can tint it any colour at runtime —
# see CAMERA_ICON_COLOR below and _load_icon() in layout.py.
ACCUROVA_ICON_MASK = ASSETS_DIR / "accurova_icon_mask.png"

# --------------------------------------------------------------------------
# Telegram
# --------------------------------------------------------------------------
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")

# Max accepted upload size, in bytes. Telegram photos are already
# server-compressed, but forwarded "as file" images or documents could be
# large — reject anything above this to keep processing predictable.
MAX_INPUT_FILE_SIZE_BYTES = 20 * 1024 * 1024  # 20 MB

# --------------------------------------------------------------------------
# Timezone
# --------------------------------------------------------------------------
# The weekday and date driving the whole bot must always be computed in
# this timezone, never the host server's local time.
TIMEZONE_NAME = os.environ.get("ABCD_TIMEZONE", "Asia/Singapore")

# --------------------------------------------------------------------------
# Canvas / layout
# --------------------------------------------------------------------------
CANVAS_WIDTH = 1600

# Fractions of the canvas height given to the photo area vs. the footer.
# The photo area's actual height is derived from the photo's own aspect
# ratio (contain-fit), these fractions only set the *canvas* proportions
# for a photo whose aspect ratio matches the reference (~16:9-ish), which
# is why we compute an initial canvas height from these ratios and then
# adjust the photo-area height per-image in layout.py.
PHOTO_AREA_HEIGHT_FRACTION = 0.78
FOOTER_HEIGHT_FRACTION = 1.0 - PHOTO_AREA_HEIGHT_FRACTION

# Reference canvas height used only to establish the base footer height in
# pixels (footer height is then held constant regardless of photo aspect
# ratio, so tall or wide photos don't distort the footer).
REFERENCE_CANVAS_HEIGHT = 1250
FOOTER_HEIGHT_PX = int(REFERENCE_CANVAS_HEIGHT * FOOTER_HEIGHT_FRACTION)
PHOTO_AREA_MIN_HEIGHT_PX = int(REFERENCE_CANVAS_HEIGHT * PHOTO_AREA_HEIGHT_FRACTION)

# Margins around the photo within its designated area (white border look).
PHOTO_MARGIN_TOP = 24
PHOTO_MARGIN_SIDES = 24

# Footer internal padding / typographic layout.
FOOTER_PADDING_LEFT = 48
FOOTER_PADDING_RIGHT = 48
FOOTER_TITLE_SIZE = 40
FOOTER_DAY_SIZE = 52
FOOTER_DATE_SIZE = 34
FOOTER_TITLE_TOP_OFFSET = 28
FOOTER_DAY_TOP_OFFSET = 84
FOOTER_DATE_TOP_OFFSET = 156
COLOR_DOT_DIAMETER = 34
COLOR_DOT_TEXT_GAP = 18

CAMERA_ICON_SIZE = 84

BACKGROUND_COLOR = (255, 255, 255)
TITLE_TEXT_COLOR = (60, 60, 60)
DAY_TEXT_COLOR = (20, 20, 20)
DATE_TEXT_COLOR = (90, 90, 90)
CAMERA_ICON_COLOR = (20, 20, 20)

# --------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------
JPEG_QUALITY = 92

# --------------------------------------------------------------------------
# Selective-colour processing
# --------------------------------------------------------------------------
# Skin-tone protection (see colors.DayTheme.exclude_skin and
# processor._skin_exclusion_mask) is implemented but OFF by default: it's a
# deliberate product decision that skin should be treated like any other
# subject matter and keep its natural colour on days whose target hue is
# nearby (Scarlet, Mandarin, Topaz), rather than being desaturated. Flip
# this to True to re-enable it; no other code changes needed.
ENABLE_SKIN_PROTECTION = False

# Feather radius (Gaussian blur sigma, in px at processing resolution) used
# to soften the boundary between colour-retained and desaturated regions.
MASK_FEATHER_RADIUS = 4

# Pixels below this saturation (0-255, OpenCV scale) are always treated as
# neutral/grey and excluded from the colour mask regardless of hue, so
# desaturated backgrounds never get an accidental colour cast. Below this
# floor the mask is 0; it ramps up to full strength over
# SATURATION_RAMP_WIDTH more units, so a real-world, slightly muted object
# (a faded red car, weathered signage) still keeps most of its colour
# instead of needing near-neon saturation to register at all.
GLOBAL_MIN_SATURATION = 10
SATURATION_RAMP_WIDTH = 35

# Pixels below/above this value (brightness, 0-255) are excluded from the
# colour mask — very dark pixels produce noisy/unreliable hue estimates,
# and near-blown-out highlights carry little real colour information.
# Each ramps to full strength over VALUE_RAMP_WIDTH more units.
GLOBAL_MIN_VALUE = 8
GLOBAL_MAX_VALUE = 254
VALUE_RAMP_WIDTH = 30

# Internal processing is done at a capped working resolution for speed,
# then the mask is upscaled back to full size. This keeps runtime
# predictable on large photos without visibly affecting mask quality.
MAX_PROCESSING_DIMENSION = 1800
