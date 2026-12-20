"""
bot.py — Telegram transport layer for ABCD.

Intentionally minimal: this file only knows how to talk to Telegram and
delegates all image logic to processor.py / layout.py. There is no
command handling, no menus, no settings — any non-photo message just
gets a one-line nudge to send a photo, per spec.
"""

from __future__ import annotations

import asyncio
import io
import logging
import os
import tempfile
import uuid

from telegram import Update
from telegram.constants import ChatAction
from telegram.ext import (
    Application,
    ContextTypes,
    MessageHandler,
    filters,
)

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

import config
import layout
import processor
from processor import ImageProcessingError
from version import version_string

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
)
# Keep third-party HTTP libraries quiet; never log photo bytes or chat text.
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("abcd")

SEND_PHOTO_PROMPT = "Send me a photo."
PROCESSING_ERROR_MESSAGE = "Sorry, I couldn't process that photo. Please try again."
FILE_TOO_LARGE_MESSAGE = "That photo is too large for me to process. Please send a smaller one."


def _render_card_sync(photo_bytes: bytes) -> tuple[io.BytesIO, str]:
    """CPU-bound work: decode, process, composite, encode. Runs in a thread."""
    theme = processor.get_today_theme()
    date_str = processor.format_display_date()

    img = processor.load_image_from_bytes(photo_bytes)
    processed = processor.process_image(img, theme)
    card = layout.build_card(processed, theme, date_str)

    buf = io.BytesIO()
    card.save(buf, format="JPEG", quality=config.JPEG_QUALITY, optimize=True)
    buf.seek(0)
    return buf, theme.label


async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    if message is None or not message.photo:
        return

    # Telegram sends multiple resolutions; the last entry is the largest.
    largest = message.photo[-1]

    if largest.file_size and largest.file_size > config.MAX_INPUT_FILE_SIZE_BYTES:
        await message.reply_text(FILE_TOO_LARGE_MESSAGE)
        return

    chat_id = message.chat_id
    tmp_path = None
    try:
        await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.UPLOAD_PHOTO)

        tg_file = await context.bot.get_file(largest.file_id)

        # Download to a uniquely named temp file, then read into memory.
        # Processing itself happens purely in memory (see _render_card_sync).
        fd, tmp_path = tempfile.mkstemp(prefix="abcd_", suffix=".jpg")
        os.close(fd)
        await tg_file.download_to_drive(custom_path=tmp_path)

        with open(tmp_path, "rb") as f:
            photo_bytes = f.read()

        if len(photo_bytes) > config.MAX_INPUT_FILE_SIZE_BYTES:
            await message.reply_text(FILE_TOO_LARGE_MESSAGE)
            return

        buf, caption = await asyncio.to_thread(_render_card_sync, photo_bytes)
        await message.reply_photo(photo=buf, caption=caption)

    except ImageProcessingError:
        logger.warning("Image processing failed for chat %s", chat_id)
        await message.reply_text(PROCESSING_ERROR_MESSAGE)
    except Exception:  # noqa: BLE001 - never let one bad photo crash the bot
        logger.exception("Unexpected error handling photo for chat %s", chat_id)
        await message.reply_text(PROCESSING_ERROR_MESSAGE)
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                logger.warning("Could not remove temp file %s", tmp_path)


async def handle_other(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    if message is None:
        return
    await message.reply_text(SEND_PHOTO_PROMPT)


async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.exception("Unhandled exception while processing update", exc_info=context.error)
    if isinstance(update, Update) and update.effective_message is not None:
        try:
            await update.effective_message.reply_text(PROCESSING_ERROR_MESSAGE)
        except Exception:  # noqa: BLE001
            pass


def build_application() -> Application:
    if not config.TELEGRAM_BOT_TOKEN:
        raise RuntimeError(
            "TELEGRAM_BOT_TOKEN is not set. Copy .env.example to .env and fill it in, "
            "or set the environment variable directly."
        )

    application = Application.builder().token(config.TELEGRAM_BOT_TOKEN).build()
    application.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    application.add_handler(MessageHandler(~filters.PHOTO, handle_other))
    application.add_error_handler(on_error)
    return application


def main() -> None:
    # Decode any base64-shipped assets (no-op once real binaries are in
    # the tree). Imported here so --help-style imports stay side-effect free.
    from tools.materialize_assets import ensure_assets

    ensure_assets()
    application = build_application()
    logger.info("%s is starting (polling mode)...", version_string())
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
