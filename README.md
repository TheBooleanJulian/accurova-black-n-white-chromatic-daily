# ABCD — Accurova BnW Chromatic Daily

A zero-configuration Telegram bot. Send it a photo; it returns an
Accurova-branded editorial card with that day's colour treatment applied.

<!-- tbj:badges:start · managed by thebooleanjulian-brand — edits inside are overwritten -->
[![License](https://img.shields.io/badge/license-AGPLv3%20%2F%20Commercial-00E5FF)](LICENSE)
[![thebooleanjulian.dev](https://img.shields.io/badge/by-thebooleanjulian.dev-05060D)](https://thebooleanjulian.dev)
[![Accurova](https://img.shields.io/badge/part%20of-Accurova-00E5FF)](https://accurova.com)
<!-- tbj:badges:end -->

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

## Screenshots

Demo chat with a sample picture, using a card made by the bot's own image code. It is not a capture of a real Telegram conversation.

![Demo chat: a sample picture returned in black and white with only the fuchsia flowers in colour](docs/screenshots/demo-chat.png)

## Architecture

```
abcd/
├── bot.py            # Telegram transport layer only (python-telegram-bot, polling)
├── lambda_handler.py # Serverless transport: API Gateway webhook -> same pipeline
├── processor.py       # Colour science: HSV masks, optional skin protection, B&W conversion
├── layout.py           # Composes the final editorial card (photo + footer)
├── colors.py            # Day → theme definitions (brand hex + HSV mask params)
├── config.py             # All tunable constants in one place
├── requirements.txt
├── requirements-lambda.txt  # Runtime-only deps for the Lambda image
├── Dockerfile        # Lambda container image (Python 3.12 base)
├── template.yaml     # AWS SAM: HTTP API + Lambda function
├── scripts/
│   └── set_webhook.py  # Register/remove the Telegram webhook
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

Tests cover: the Lambda webhook transport (secret-token auth, photo
flow end-to-end against a mocked Bot API, oversized/duplicate/corrupt
updates), each weekday's colour mapping, Asia/Singapore timezone
correctness (including a UTC-vs-SGT day-boundary case), target-hue pixels
staying coloured, off-hue and neutral pixels going monochrome, skin-tone
protection on a warm-hue day, Saturday producing pure monochrome, output
aspect-ratio preservation, and footer/card sizing.

## Deploy

### Production: AWS Lambda webhook (serverless)

ABCD runs in production as a Lambda container image behind an API
Gateway HTTP API. Telegram pushes each update to the webhook; nothing
polls and nothing runs between photos, so cost scales to zero (Lambda +
API Gateway per-request pricing — fractions of a cent per photo at bot
traffic levels).

Prerequisites: an AWS account, the [AWS SAM CLI](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html),
and Docker (SAM builds the container image locally).

```bash
# 1. Build the Lambda image
sam build

# 2. Deploy (guided the first time). You will be prompted for:
#      TelegramBotToken       — from @BotFather
#      TelegramWebhookSecret  — any random string, e.g. `openssl rand -hex 32`
#      BuildSha               — short commit hash for the startup log
sam deploy --guided

# 3. Register the webhook with Telegram (use the WebhookUrl output)
export TELEGRAM_BOT_TOKEN=...
export TELEGRAM_WEBHOOK_SECRET=...   # same value as the SAM parameter
python scripts/set_webhook.py --url <WebhookUrl> --drop-pending-updates
```

Then send the bot a photo — it should reply with today's card. Verify
delivery health any time with `getWebhookInfo` (the script prints it).

How it fits together:

- `lambda_handler.py` verifies Telegram's
  `X-Telegram-Bot-Api-Secret-Token` header against
  `TELEGRAM_WEBHOOK_SECRET`, downloads the largest photo size, and runs
  the exact `processor.py` → `layout.py` pipeline `bot.py` uses.
- `template.yaml` defines the HTTP API (`POST /webhook`) and the Lambda
  function (1024 MB, 30 s timeout — image processing headroom).
- `Dockerfile` builds on the AWS Lambda Python 3.12 base image with
  `requirements-lambda.txt` (runtime deps only; no polling transport).
- Duplicate deliveries are deduped per warm container by `update_id`
  (best-effort; see the note in `lambda_handler.py`).

To return to polling (e.g. for local debugging against the live bot),
run `python scripts/set_webhook.py --delete` first — Telegram will not
deliver via `getUpdates` while a webhook is registered.

### Local development: polling

Any always-on Python host works for the polling transport (a small VPS,
Railway, a Raspberry Pi, etc.):

1. Install dependencies (`pip install -r requirements.txt`).
2. Set `TELEGRAM_BOT_TOKEN` (and optionally `ABCD_TIMEZONE`) as real
   environment variables, or fill in `.env`.
3. Run `python bot.py` under a process supervisor so it restarts if it
   ever exits.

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

<!-- tbj:license:start · managed by thebooleanjulian-brand — edits inside are overwritten -->
## License

This project is dual licensed.

- **Community Edition** — [GNU Affero General Public License v3 (AGPLv3)](LICENSE). Free to use, modify, and self-host. If you distribute a modified version or run it as a network service, you must make the corresponding source available.
- **Commercial License** — for organisations that want to embed, modify, or distribute this software without AGPLv3's obligations. See [COMMERCIAL-LICENSE.md](COMMERCIAL-LICENSE.md).
<!-- tbj:license:end -->

<!-- tbj:footer:start · managed by thebooleanjulian-brand — edits inside are overwritten -->
---

<div align="center">
<sub>An <a href="https://accurova.com">Accurova</a> tool · Built by <a href="https://github.com/TheBooleanJulian">@TheBooleanJulian</a> · <a href="https://thebooleanjulian.dev">thebooleanjulian.dev</a></sub>
</div>
<!-- tbj:footer:end -->
