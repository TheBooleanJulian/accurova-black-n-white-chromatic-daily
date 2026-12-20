# ABCD — Accurova BnW Chromatic Daily

A zero-configuration Telegram bot. Send it a photo; it returns an
Accurova-branded editorial card with that day's colour treatment applied.

```
USER → sends photo → ABCD processes it → ABCD returns finished photo.
```

No commands, no menus, no settings. That's the whole product.

## Weekly colour system

| Day       | Theme               | Treatment                     |
|-----------|----------------------|--------------------------------|
| Sunday    | Scarlet Sunday        | selective colour — red         |
| Monday    | Mandarin Monday       | selective colour — orange      |
| Tuesday   | Topaz Tuesday         | selective colour — golden yellow |
| Wednesday | Wasabi Wednesday      | selective colour — green       |
| Thursday  | Turquoise Thursday    | selective colour — cyan/aqua   |
| Friday    | Fuchsia Friday        | selective colour — magenta/pink|
| Saturday  | Silhouette Saturday   | full black & white             |

The weekday and date are always computed in **Asia/Singapore**, never the
server's local timezone (configurable via `ABCD_TIMEZONE`).

## Architecture

```
abcd/
├── bot.py            # Telegram transport layer only (python-telegram-bot, polling)
├── processor.py       # Colour science: HSV masks, optional skin protection, B&W conversion
├── layout.py           # Composes the final editorial card (photo + footer)
├── colors.py            # Day → theme definitions (brand hex + HSV mask params)
├── config.py             # All tunable constants in one place
├── requirements.txt
├── .env.example
├── assets/
│   ├── fonts/                     # Julian's bundled Liberation fonts (SIL OFL)
│   ├── accurova_icon_mask.png      # Julian's actual Accurova mask (953x953)
│   └── PROVENANCE.md               # Asset sources + SHA-256; do not regenerate the mask
├── tools/
│   └── materialize_assets.py       # Decodes .b64 asset payloads with SHA-256 checks
└── tests/
    ├── test_processor.py  # timezone/day mapping, colour-mask behaviour
    └── test_layout.py       # card sizing, aspect-ratio, footer content
```

**Design principle:** `processor.py` and `layout.py` have zero Telegram
imports. They take/return PIL images and can be tested or reused
independently of the bot transport.

### How selective colour works

For each chromatic day, `processor.py`:
1. Converts the photo to HSV.
2. Builds a **soft** mask from hue distance to the day's target hue (cosine
   falloff, not a hard cutoff), gated by saturation and value so neutral
   greys and near-black/near-white pixels are never accidentally coloured.
3. Optionally subtracts a YCrCb skin-tone mask (`config.ENABLE_SKIN_PROTECTION`,
   **off by default**: skin keeps its natural colour on warm-hue days, by design).
4. Feathers the mask spatially (Gaussian blur) for a soft edge.
5. Blends: `result = mask * original + (1 - mask) * grayscale`, so full
   tonal/luminance detail is preserved everywhere.

Saturday uses a standard luma-weighted grayscale conversion plus a very
gentle CLAHE contrast lift (not a crushed/dramatic look).

### Layout

The canvas is a fixed 1600px wide column. The footer has a **constant
pixel height** regardless of the photo's aspect ratio — the photo is
fit (never cropped or stretched) into the remaining space above it, so
a panoramic photo and a portrait-orientation photo both get identical
footer typography, just a different total canvas height.

## Install

```bash
cd abcd
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Configure the Telegram token

1. Talk to [@BotFather](https://t.me/BotFather) on Telegram, run `/newbot`,
   follow the prompts, and copy the token it gives you.
2. Copy the example env file and fill it in:
   ```bash
   cp .env.example .env
   ```
3. Edit `.env`:
   ```
   TELEGRAM_BOT_TOKEN=<your token from BotFather>
   ```
   `.env` is loaded automatically at startup if `python-dotenv` is
   installed (it's in `requirements.txt`). In production, prefer setting
   real environment variables instead of shipping a `.env` file.

## Run

```bash
python bot.py
```

The bot uses long polling — no public URL, webhook, or open port needed.
Send it a photo from Telegram to test it.

## Test

```bash
python tools/materialize_assets.py
pytest tests/ -v
```

Tests cover: each weekday's colour mapping, Asia/Singapore timezone
correctness (including a UTC-vs-SGT day-boundary case), target-hue pixels
staying coloured, off-hue and neutral pixels going monochrome, skin-tone
protection on a warm-hue day, Saturday producing pure monochrome, output
aspect-ratio preservation, and footer/card sizing.

## Deploy

Any always-on Python host works (a small VPS, Zeabur, Railway, a Raspberry
Pi, etc.) since this uses polling rather than webhooks:

1. Push the project to your host.
2. Install dependencies (`pip install -r requirements.txt`).
3. Set `TELEGRAM_BOT_TOKEN` (and optionally `ABCD_TIMEZONE`) as real
   environment variables.
4. Run `python bot.py` under a process supervisor (systemd, pm2,
   Zeabur's own process management, etc.) so it restarts if it ever exits.

## Assumptions made

- **"No user configuration" is absolute** — even `/start` was omitted. Any
  non-photo message (including commands) just gets "Send me a photo."
- Forwarded photos arrive as ordinary `message.photo` updates in Telegram's
  API, so no special-casing was needed for "forwarded" vs. "sent normally."
- Fonts are bundled (Liberation Sans/Serif, SIL Open Font License) rather
  than relying on system fonts being present, since the deploy target is
  unknown and headless Linux images often lack any TrueType fonts at all.
- The footer icon is Julian's actual Accurova mask from
  `accurova-abcd.zip` (`assets/accurova_icon_mask.png`, 953x953 greyscale
  alpha mask) — white glyph, transparent background — so it can be
  tinted any colour at runtime (`config.CAMERA_ICON_COLOR`) and
  composited cleanly onto the white footer with no background box or
  halo. It is the source of truth; do not regenerate it from an SVG or
  approximation. Provenance and SHA-256 values live in
  `assets/PROVENANCE.md`.
- Max input size is capped at 20 MB (`config.MAX_INPUT_FILE_SIZE_BYTES`) —
  generous for Telegram-compressed photos, protective against abuse.
- JPEG output at quality 92 — a reasonable "professional photography"
  quality/size tradeoff; raise `config.JPEG_QUALITY` if needed.

## Where the selective-colour algorithm may need tuning

- **Hue ranges** (`colors.py`, `hue_center_deg` / `hue_halfwidth_deg`) were
  chosen to look reasonable in testing but are exactly the kind of thing
  that benefits from eyeballing real photos per day — especially
  **Wasabi Wednesday** (green ranges are perceptually wide and can drift
  toward yellow or cyan) and **Fuchsia Friday** vs. **Scarlet Sunday**
  (both sit near the red/magenta boundary).
- **Skin exclusion** is implemented but disabled by default
  (`config.ENABLE_SKIN_PROTECTION = False`). Set it to `True` to re-enable;
  tuning lives in `_skin_exclusion_mask()` (`processor.py`).
- **`GLOBAL_MIN_SATURATION`** in `config.py` controls how "grey" a pixel
  must be to always desaturate regardless of hue — raise it if faded
  colours are being retained when they shouldn't be, lower it if
  legitimately colourful-but-muted subjects are losing their colour.
- The mask is computed at a capped working resolution
  (`MAX_PROCESSING_DIMENSION`) then upsampled for speed; on very
  high-detail photos with fine colour boundaries this could soften edges
  slightly more than computing the mask at full resolution would.
