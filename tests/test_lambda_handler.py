"""Unit tests for lambda_handler.py: webhook auth, photo flow, fallbacks.

The Telegram Bot API is faked with an httpx MockTransport, so no network
is touched. The image pipeline (processor + layout) runs for real on a
tiny generated JPEG, exactly as in production.
"""

from __future__ import annotations

import io
import json
from urllib.parse import parse_qs

import httpx
import pytest
from PIL import Image

import config
import lambda_handler
import processor

TEST_TOKEN = "test-token"
TEST_SECRET = "test-secret"
CHAT_ID = 4242


def _tiny_jpeg() -> bytes:
    img = Image.new("RGB", (160, 120), (210, 90, 40))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


class FakeTelegram:
    """Records Bot API calls and serves canned responses."""

    def __init__(self, photo_bytes: bytes):
        self.photo_bytes = photo_bytes
        self.calls: list[tuple[str, httpx.Request]] = []

    def handle(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.calls.append((path, request))
        if path.endswith("/getFile"):
            return httpx.Response(
                200,
                json={"ok": True, "result": {"file_path": "photos/file_1.jpg", "file_size": len(self.photo_bytes)}},
            )
        if "/file/bot" in path:
            return httpx.Response(200, content=self.photo_bytes)
        return httpx.Response(200, json={"ok": True, "result": {}})

    def methods(self) -> list[str]:
        return [p.rsplit("/", 1)[-1] for p, _ in self.calls]

    def calls_for(self, method: str) -> list[httpx.Request]:
        return [r for p, r in self.calls if p.endswith(f"/{method}")]

    def sent_texts(self) -> list[str]:
        texts = []
        for req in self.calls_for("sendMessage"):
            form = parse_qs(req.content.decode())
            texts.append(form["text"][0])
        return texts


@pytest.fixture()
def fake_telegram(monkeypatch: pytest.MonkeyPatch) -> FakeTelegram:
    fake = FakeTelegram(_tiny_jpeg())
    client = httpx.Client(transport=httpx.MockTransport(fake.handle))
    monkeypatch.setattr(lambda_handler, "_get_client", lambda: client)
    monkeypatch.setattr(config, "TELEGRAM_BOT_TOKEN", TEST_TOKEN)
    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", TEST_SECRET)
    # Keep each test hermetic: no cold-start side effects, no dedupe bleed.
    monkeypatch.setattr(lambda_handler, "_cold_start_logged", True)
    lambda_handler._SEEN_UPDATES.clear()
    return fake


def _event(update: dict, secret: str = TEST_SECRET) -> dict:
    return {
        "headers": {"x-telegram-bot-api-secret-token": secret},
        "body": json.dumps(update),
        "isBase64Encoded": False,
    }


def _photo_update(update_id: int = 1, file_size: int = 5000) -> dict:
    return {
        "update_id": update_id,
        "message": {
            "message_id": 10,
            "chat": {"id": CHAT_ID},
            "photo": [
                {"file_id": "small-id", "file_size": 100},
                {"file_id": "big-id", "file_size": file_size},
            ],
        },
    }


def test_photo_update_returns_card(fake_telegram: FakeTelegram) -> None:
    resp = lambda_handler.handler(_event(_photo_update()))
    assert resp["statusCode"] == 200

    # Largest photo size was fetched.
    get_file = fake_telegram.calls_for("getFile")
    assert len(get_file) == 1
    assert parse_qs(get_file[0].content.decode())["file_id"] == ["big-id"]

    # Exactly one card sent back, as a JPEG, captioned with today's theme.
    send_photo = fake_telegram.calls_for("sendPhoto")
    assert len(send_photo) == 1
    body = send_photo[0].content
    assert b"\xff\xd8" in body  # JPEG magic inside the multipart payload
    assert processor.get_today_theme().label.encode() in body


def test_wrong_secret_is_rejected(fake_telegram: FakeTelegram) -> None:
    resp = lambda_handler.handler(_event(_photo_update(), secret="wrong-secret"))
    assert resp["statusCode"] == 403
    assert fake_telegram.calls == []


def test_missing_secret_env_is_a_server_error(
    fake_telegram: FakeTelegram, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("TELEGRAM_WEBHOOK_SECRET")
    resp = lambda_handler.handler(_event(_photo_update()))
    assert resp["statusCode"] == 500
    assert fake_telegram.calls == []


def test_text_message_gets_photo_prompt(fake_telegram: FakeTelegram) -> None:
    update = {
        "update_id": 2,
        "message": {"message_id": 11, "chat": {"id": CHAT_ID}, "text": "hello"},
    }
    resp = lambda_handler.handler(_event(update))
    assert resp["statusCode"] == 200
    assert fake_telegram.sent_texts() == [lambda_handler.SEND_PHOTO_PROMPT]
    assert fake_telegram.calls_for("sendPhoto") == []


def test_oversized_photo_is_rejected_before_download(fake_telegram: FakeTelegram) -> None:
    update = _photo_update(file_size=config.MAX_INPUT_FILE_SIZE_BYTES + 1)
    resp = lambda_handler.handler(_event(update))
    assert resp["statusCode"] == 200
    assert fake_telegram.sent_texts() == [lambda_handler.FILE_TOO_LARGE_MESSAGE]
    assert fake_telegram.calls_for("getFile") == []
    assert fake_telegram.calls_for("sendPhoto") == []


def test_duplicate_update_is_processed_once(fake_telegram: FakeTelegram) -> None:
    event = _event(_photo_update(update_id=77))
    assert lambda_handler.handler(event)["statusCode"] == 200
    assert lambda_handler.handler(event)["statusCode"] == 200
    assert len(fake_telegram.calls_for("sendPhoto")) == 1


def test_corrupt_image_reports_processing_error(fake_telegram: FakeTelegram) -> None:
    fake_telegram.photo_bytes = b"not an image at all"
    resp = lambda_handler.handler(_event(_photo_update()))
    assert resp["statusCode"] == 200
    assert fake_telegram.sent_texts() == [lambda_handler.PROCESSING_ERROR_MESSAGE]
    assert fake_telegram.calls_for("sendPhoto") == []
