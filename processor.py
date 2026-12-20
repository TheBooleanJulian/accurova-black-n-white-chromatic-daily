"""
processor.py — All image-processing logic for ABCD.

Deliberately has zero Telegram imports: this module takes bytes/PIL images
in and returns a processed PIL image out, so it can be unit-tested and
reused independently of the bot transport layer.

Pipeline for a chromatic (non-Saturday) day:
    original (BGR)
    -> resize down to a capped working resolution for mask calculation
    -> HSV
    -> soft hue-distance mask (handles hue wraparound, e.g. red at 0/360)
    -> soft saturation / value gating (avoids grey noise & crushed blacks)
    -> skin-tone exclusion (YCrCb heuristic) to protect skin from false
       positives on warm-hue days (scarlet, mandarin, topaz)
    -> spatial feather (Gaussian blur) for a soft edge
    -> upsample mask back to full resolution
    -> blend: mask*original + (1-mask)*grayscale, preserving full detail

Pipeline for Saturday:
    original (BGR) -> weighted luma grayscale -> gentle CLAHE contrast lift
"""

from __future__ import annotations

import io
from datetime import date, datetime
from zoneinfo import ZoneInfo

import cv2
import numpy as np
from PIL import Image, ImageOps

import config
from colors import DayTheme, theme_for_weekday


class ImageProcessingError(Exception):
    """Raised when a photo cannot be decoded or processed."""


# --------------------------------------------------------------------------
# Time / theme resolution
# --------------------------------------------------------------------------
def get_singapore_now() -> datetime:
    return datetime.now(ZoneInfo(config.TIMEZONE_NAME))


def get_today_theme(now: datetime | None = None) -> DayTheme:
    now = now or get_singapore_now()
    return theme_for_weekday(now.weekday())


def format_display_date(now: datetime | None = None) -> str:
    now = now or get_singapore_now()
    # D MMM YYYY, e.g. "6 Sep 2026" — no leading zero on the day.
    return f"{now.day} {now.strftime('%b')} {now.year}"


# --------------------------------------------------------------------------
# Loading
# --------------------------------------------------------------------------
def load_image_from_bytes(data: bytes) -> Image.Image:
    """Decode bytes into a correctly-oriented RGB PIL image, or raise."""
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception as exc:  # noqa: BLE001 - want to convert any decode failure
        raise ImageProcessingError("Could not decode image") from exc

    # Respect EXIF orientation (phone photos are frequently stored rotated
    # with only an orientation tag set).
    img = ImageOps.exif_transpose(img)

    if img.mode != "RGB":
        img = img.convert("RGB")

    return img


def _pil_to_bgr(img: Image.Image) -> np.ndarray:
    return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)


def _bgr_to_pil(bgr: np.ndarray) -> Image.Image:
    return Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))


# --------------------------------------------------------------------------
# Mask math helpers
# --------------------------------------------------------------------------
def _smooth_falloff(distance: np.ndarray, halfwidth: float) -> np.ndarray:
    """Cosine ease from 1.0 (distance=0) to 0.0 (distance>=halfwidth)."""
    t = np.clip(distance / halfwidth, 0.0, 1.0)
    return (np.cos(t * np.pi) + 1.0) * 0.5


def _smooth_ramp(value: np.ndarray, low: float, high: float) -> np.ndarray:
    """0 below `low`, 1 above `high`, smooth cosine ease between."""
    t = np.clip((value - low) / max(high - low, 1e-6), 0.0, 1.0)
    return (1.0 - np.cos(t * np.pi)) * 0.5


def _skin_exclusion_mask(bgr: np.ndarray) -> np.ndarray:
    """Soft [0,1] mask of pixels that look like skin (1 = skin-like).

    Cr alone overlaps heavily with moderately-saturated reds/pinks (a muted
    red paint swatch and a light skin tone can land on nearly the same Cr
    value), so Cb does the real discriminating there: biological skin has a
    yellow undertone (lower Cb) that flat red/pink pigment usually lacks.

    Separately, a *vivid, highly-saturated* orange (backlit signage, brand
    plastic, paint) can sit squarely inside the classic Cr/Cb skin locus on
    both axes even though it looks nothing like skin — real skin, even
    under strong or warm lighting, essentially never exceeds ~S 130-150 on
    OpenCV's 0-255 scale, while a saturated brand orange easily reads
    S 180-200+. A saturation ceiling on the skin condition itself catches
    this case that Cr/Cb narrowing alone can't: it doesn't matter how
    skin-like the chrominance looks if the pixel is far more saturated
    than skin ever is.
    """
    ycrcb = cv2.cvtColor(bgr, cv2.COLOR_BGR2YCrCb).astype(np.float32)
    hsv_s = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV).astype(np.float32)[:, :, 1]

    # Real facial skin has heavy pixel-to-pixel chrominance/saturation noise
    # — specular shine, stubble, blemishes, blood vessels near the surface —
    # that a genuinely flat material (backlit plastic signage) doesn't have.
    # Measured directly on a real face: saturation swung from 87 to 201
    # within a 140px patch of clearly-continuous skin. Testing the raw,
    # noisy per-pixel value against a hard ceiling makes neighbouring skin
    # pixels flicker in and out of "protected" almost at random — that's
    # the patchiness. Smoothing chrominance and saturation over a small
    # neighbourhood first makes the skin decision track the *material*
    # rather than this local noise, while a truly uniform, flat-coloured
    # object's local average is unaffected by the same blur.
    blur = lambda a: cv2.GaussianBlur(a, (0, 0), sigmaX=6)
    cr = blur(ycrcb[:, :, 1])
    cb = blur(ycrcb[:, :, 2])
    s = blur(hsv_s)

    cr_alpha = _smooth_ramp(cr, 128, 133) * _smooth_ramp(-cr, -178, -173)
    cb_alpha = _smooth_ramp(cb, 74, 79) * _smooth_ramp(-cb, -116, -110)

    # A vivid, highly-saturated orange (backlit signage, brand plastic,
    # paint) can sit squarely inside the classic Cr/Cb skin locus on both
    # axes even though it looks nothing like skin — real skin's locally
    # averaged saturation essentially never exceeds ~150-170 on OpenCV's
    # 0-255 scale, while a saturated brand orange's local average easily
    # reads 180-200+. This ceiling is what separates the two materials.
    skin_sat_alpha = _smooth_ramp(-s, -175, -155)

    # Cap the maximum suppression short of total, so even a high-confidence
    # skin match keeps a faint hint of tone rather than going flat grey.
    return (cr_alpha * cb_alpha * skin_sat_alpha) * 0.92


def _build_color_alpha(bgr: np.ndarray, theme: DayTheme) -> np.ndarray:
    """Returns a float32 [0,1] alpha map: 1 = keep colour, 0 = desaturate."""
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV).astype(np.float32)
    h, s, v = hsv[:, :, 0] * 2.0, hsv[:, :, 1], hsv[:, :, 2]  # h now in 0-360

    diff = np.abs(h - theme.hue_center_deg)
    hue_distance = np.minimum(diff, 360.0 - diff)
    hue_alpha = _smooth_falloff(hue_distance, theme.hue_halfwidth_deg)

    sat_alpha = _smooth_ramp(s, config.GLOBAL_MIN_SATURATION,
                              config.GLOBAL_MIN_SATURATION + config.SATURATION_RAMP_WIDTH)
    val_alpha = _smooth_ramp(v, config.GLOBAL_MIN_VALUE,
                              config.GLOBAL_MIN_VALUE + config.VALUE_RAMP_WIDTH) * \
        _smooth_ramp(-v, -config.GLOBAL_MAX_VALUE,
                     -(config.GLOBAL_MAX_VALUE - config.VALUE_RAMP_WIDTH))

    alpha = hue_alpha * sat_alpha * val_alpha

    if theme.exclude_skin and config.ENABLE_SKIN_PROTECTION:
        skin_alpha = 1.0 - _skin_exclusion_mask(bgr)
        alpha = alpha * skin_alpha

    # A continuous surface (a lit sign, a painted panel) rarely has uniform
    # saturation/value across every pixel — small reflections, texture, and
    # JPEG noise cause the raw per-pixel alpha to flicker above and below
    # the gating thresholds, producing a "patchy"/speckled look inside what
    # should read as one solid coloured region. A greyscale morphological
    # close (dilate then erode) bridges those small pinhole gaps before the
    # softening blur, without moving the actual outer edge of the mask.
    close_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    alpha = cv2.morphologyEx(alpha, cv2.MORPH_CLOSE, close_kernel)

    alpha = cv2.GaussianBlur(alpha, (0, 0), sigmaX=config.MASK_FEATHER_RADIUS)
    return np.clip(alpha, 0.0, 1.0)


def _working_scale(height: int, width: int) -> float:
    longest = max(height, width)
    if longest <= config.MAX_PROCESSING_DIMENSION:
        return 1.0
    return config.MAX_PROCESSING_DIMENSION / float(longest)


def apply_selective_color(bgr: np.ndarray, theme: DayTheme) -> np.ndarray:
    h, w = bgr.shape[:2]
    scale = _working_scale(h, w)

    small = bgr if scale == 1.0 else cv2.resize(
        bgr, (max(1, int(w * scale)), max(1, int(h * scale))),
        interpolation=cv2.INTER_AREA,
    )

    alpha_small = _build_color_alpha(small, theme)
    alpha = alpha_small if scale == 1.0 else cv2.resize(
        alpha_small, (w, h), interpolation=cv2.INTER_LINEAR
    )

    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    gray_bgr = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR).astype(np.float32)

    alpha_3ch = alpha[:, :, None]
    blended = bgr.astype(np.float32) * alpha_3ch + gray_bgr * (1.0 - alpha_3ch)
    return np.clip(blended, 0, 255).astype(np.uint8)


def apply_monochrome(bgr: np.ndarray) -> np.ndarray:
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    # Gentle contrast lift only — CLAHE with a low clip limit avoids the
    # "crushed/dramatic" look the spec explicitly warns against.
    clahe = cv2.createCLAHE(clipLimit=1.5, tileGridSize=(8, 8))
    gray = clahe.apply(gray)
    return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)


# --------------------------------------------------------------------------
# Public entry point
# --------------------------------------------------------------------------
def process_image(img: Image.Image, theme: DayTheme) -> Image.Image:
    """Apply the day's colour treatment. Returns an RGB PIL image, same
    dimensions and aspect ratio as the input."""
    try:
        bgr = _pil_to_bgr(img)
        if theme.is_monochrome:
            result_bgr = apply_monochrome(bgr)
        else:
            result_bgr = apply_selective_color(bgr, theme)
        return _bgr_to_pil(result_bgr)
    except ImageProcessingError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise ImageProcessingError("Failed during image processing") from exc
