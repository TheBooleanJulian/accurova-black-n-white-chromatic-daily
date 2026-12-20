"""
lambda_handler.py — AWS Lambda webhook transport for ABCD.

Serverless counterpart to bot.py's polling transport. Telegram pushes each
update to an API Gateway HTTP API, which invokes this handler. All image
logic is delegated to processor.py / layout.py exactly as bot.py does —
this file only knows how to talk to the Telegram Bot API over HTTPS.

Flow per update:
  1. Verify the X-Telegram-Bot-Api-Secret-Token header against
     TELEGRAM_WEBHOOK_SECRET (set via setWebhook's secret_token).
  2. Photo message -> getFile -> download -> render card -> sendPhoto.
  3. Any other message -> the same one-line prompt bot.py sends.
  4. Always answer 200 for handled updates so Telegram does not retry;
     genuine processing failures are reported to the user in-chat.

Idempotency: Telegram retries webhook deliveries that time out or 5xx.
We keep a small in-memory set of recently seen update_ids per warm
container and skip duplicates. This is best-effort only (a retry landing
on a different container can still double-send); it is sufficient for v1
because a duplicate card is a cosmetic issue, not a correctness one.
"""

from __future__ import annotations

import base64
import io
import json
import logging
import os
from collections import OrderedDict

import httpx

import config
import layout
import processor
from processor import ImageProcessingError
from version import version_string

logger = logging.getLogger("abcd.lambda")
logger.setLevel(logging.INFO)
# Keep third-party HTTP libraries quiet; never log photo bytes or chat text.
logging.getLogger("httpx").setLevel(logging.WARNING)

# Mirrors bot.py's user-facing strings so both transports speak identically.
SEND_PHOTO_PROMPT = "Send me a photo."
PROCESSING_ERROR_MESSAGE = "Sorry, I couldn't process that photo. Please try again."
FILE_TOO_LARGE_MESSAGE = "That photo is too large for me to process. Please send a smaller one."

TELEGRAM_API_BASE = "https://api.telegram.org"
_HTTP_TIMEOUT = httpx.Timeout(20.0, connect=5.0)

# Bounded dedupe memory: update_id -> None, oldest evicted first.
_SEEN_UPDATES: "OrderedDict[int, None]" = OrderedDict()
_SEEN_UPDATES_MAX = 1000

_client: httpx.Client | None = None
_cold_start_logged = False


def _get_client() -> httpx.Client:
    """One HTTP client per warm container; tests patch this factory."""
    global _client
    if _client is None:
        _client = httpx.Client(timeout=_HTTP_TIMEOUT)
    return _client


def _api_url(method: str) -> str:
    return f"{TELEGRAM_API_BASE}/bot{config.TELEGRAM_BOT_TOKEN}/{method}"


def _api_post(method: str, data: dict, files: dict | None = None) -> dict:
    resp = _get_client().post(_api_url(method), data=data, files=files)
    resp.raise_for_status()
    payload = resp.json()
    if not payload.get("ok", False):
        raise RuntimeError(f"Telegram {method} failed: {payload.get('description', 'unknown')}")
    return payload.get("result", {})


def _send_message(chat_id: int, text: str) -> None:
    _api_post("sendMessage", {"chat_id": chat_id, "text": text})


def _send_chat_action(chat_id: int, action: str = "upload_photo") -> None:
    try:
        _api_post("sendChatAction", {"chat_id": chat_id, "action": action})
    except Exception:  # noqa: BLE001 - cosmetic only, never block processing
        logger.debug("sendChatAction failed for chat %s", chat_id, exc_info=True)


def _download_photo(file_id: str) -> bytes:
    file_info = _api_post("getFile", {"file_id": file_id})
    file_path = file_info["file_path"]
    url = f"{TELEGRAM_API_BASE}/file/bot{config.TELEGRAM_BOT_TOKEN}/{file_path}"
    resp = _get_client().get(url)
    resp.raise_for_status()
    return resp.content


def _render_card(photo_bytes: bytes) -> tuple[bytes, str]:
    """Decode, process, composite, encode. Mirrors bot._render_card_sync."""
    theme = processor.get_today_theme()
    date_str = processor.format_display_date()

    img = processor.load_image_from_bytes(photo_bytes)
    processed = processor.process_image(img, theme)
    card = layout.build_card(processed, theme, date_str)

    buf = io.BytesIO()
    card.save(buf, format="JPEG", quality=config.JPEG_QUALITY, optimize=True)
    return buf.getvalue(), theme.label


def _already_seen(update_id: int | None) -> bool:
    if update_id is None:
        return False
    if update_id in _SEEN_UPDATES:
        return True
    _SEEN_UPDATES[update_id] = None
    while len(_SEEN_UPDATES) > _SEEN_UPDATES_MAX:
        _SEEN_UPDATES.popitem(last=False)
    return False


def _handle_photo(message: dict) -> None:
    chat_id = message["chat"]["id"]
    # Telegram sends multiple resolutions; the last entry is the largest.
    largest = message["photo"][-1]

    file_size = largest.get("file_size")
    if file_size and file_size > config.MAX_INPUT_FILE_SIZE_BYTES:
        _send_message(chat_id, FILE_TOO_LARGE_MESSAGE)
        return

    try:
        _send_chat_action(chat_id)
        photo_bytes = _download_photo(largest["file_id"])

        if len(photo_bytes) > config.MAX_INPUT_FILE_SIZE_BYTES:
            _send_message(chat_id, FILE_TOO_LARGE_MESSAGE)
            return

        card_bytes, caption = _render_card(photo_bytes)
        _api_post(
            "sendPhoto",
            {"chat_id": chat_id, "caption": caption},
            files={"photo": ("card.jpg", card_bytes, "image/jpeg")},
        )
    except ImageProcessingError:
        logger.warning("Image processing failed for chat %s", chat_id)
        _send_message(chat_id, PROCESSING_ERROR_MESSAGE)
    except Exception:  # noqa: BLE001 - never let one bad photo 5xx the webhook
        logger.exception("Unexpected error handling photo for chat %s", chat_id)
        try:
            _send_message(chat_id, PROCESSING_ERROR_MESSAGE)
        except Exception:  # noqa: BLE001
            logger.exception("Could not send error message to chat %s", chat_id)


def _handle_update(update: dict) -> None:
    if _already_seen(update.get("update_id")):
        logger.info("Skipping duplicate update %s", update.get("update_id"))
        return

    message = update.get("message") or update.get("edited_message")
    if not message:
        return  # channel posts, callbacks, etc. — nothing to do

    if message.get("photo"):
        _handle_photo(message)
    else:
        _send_message(message["chat"]["id"], SEND_PHOTO_PROMPT)


def _response(status: int, body: str = "ok") -> dict:
    return {
        "statusCode": status,
        "headers": {"content-type": "text/plain"},
        "body": body,
    }


def handler(event: dict, context: object = None) -> dict:
    """API Gateway HTTP API (payload format 2.0) entry point."""
    global _cold_start_logged
    if not _cold_start_logged:
        from tools.materialize_assets import ensure_assets

        ensure_assets()
        logger.info("%s is starting (lambda webhook mode)...", version_string())
        _cold_start_logged = True

    # --- Authenticate: Telegram echoes the secret we registered. ---
    expected_secret = os.environ.get("TELEGRAM_WEBHOOK_SECRET", "")
    if not expected_secret:
        logger.error("TELEGRAM_WEBHOOK_SECRET is not set; refusing webhook calls")
        return _response(500, "webhook secret not configured")

    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    if headers.get("x-telegram-bot-api-secret-token") != expected_secret:
        logger.warning("Rejected webhook call with bad secret token")
        return _response(403, "forbidden")

    # --- Parse the update. ---
    body = event.get("body") or ""
    if event.get("isBase64Encoded"):
        body = base64.b64decode(body).decode("utf-8")
    try:
        update = json.loads(body)
    except (ValueError, TypeError):
        logger.warning("Rejected webhook call with unparseable body")
        return _response(400, "bad request")

    try:
        _handle_update(update)
    except Exception:  # noqa: BLE001 - ack anyway; Telegram retries only add noise
        logger.exception("Unhandled error processing update %s", update.get("update_id"))

    return _response(200)
