#!/usr/bin/env python3
"""
set_webhook.py — point Telegram at the deployed ABCD webhook.

Reads TELEGRAM_BOT_TOKEN and TELEGRAM_WEBHOOK_SECRET from the environment
(the same values given to `sam deploy`), registers the webhook URL with
Telegram's setWebhook (including the secret_token Telegram will echo back
in the X-Telegram-Bot-Api-Secret-Token header), then prints
getWebhookInfo so the registration can be verified.

Usage:
    export TELEGRAM_BOT_TOKEN=...        # from @BotFather
    export TELEGRAM_WEBHOOK_SECRET=...   # same value as the SAM parameter
    python scripts/set_webhook.py --url https://<api-id>.execute-api.<region>.amazonaws.com/webhook
    python scripts/set_webhook.py --url ... --drop-pending-updates
    python scripts/set_webhook.py --delete   # remove webhook (back to polling)
"""

from __future__ import annotations

import argparse
import json
import os
import sys

import httpx

API_BASE = "https://api.telegram.org"


def _call(token: str, method: str, payload: dict) -> dict:
    resp = httpx.post(f"{API_BASE}/bot{token}/{method}", json=payload, timeout=20.0)
    resp.raise_for_status()
    data = resp.json()
    if not data.get("ok", False):
        raise SystemExit(f"{method} failed: {data.get('description', 'unknown error')}")
    return data.get("result", {})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", help="Deployed webhook URL (SAM WebhookUrl output)")
    parser.add_argument(
        "--drop-pending-updates",
        action="store_true",
        help="Discard queued updates when registering (clean start)",
    )
    parser.add_argument(
        "--delete",
        action="store_true",
        help="Delete the webhook instead (returns the bot to polling mode)",
    )
    args = parser.parse_args()

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    if not token:
        raise SystemExit("TELEGRAM_BOT_TOKEN is not set in the environment")

    if args.delete:
        _call(token, "deleteWebhook", {"drop_pending_updates": args.drop_pending_updates})
        print("Webhook deleted. The bot is back to polling mode.")
        return

    if not args.url:
        raise SystemExit("--url is required (or use --delete)")
    secret = os.environ.get("TELEGRAM_WEBHOOK_SECRET", "")
    if not secret:
        raise SystemExit("TELEGRAM_WEBHOOK_SECRET is not set in the environment")

    _call(
        token,
        "setWebhook",
        {
            "url": args.url,
            "secret_token": secret,
            "allowed_updates": ["message", "edited_message"],
            "drop_pending_updates": args.drop_pending_updates,
        },
    )
    print(f"Webhook registered: {args.url}")

    info = _call(token, "getWebhookInfo", {})
    print("getWebhookInfo:")
    print(json.dumps(info, indent=2))
    if info.get("url") != args.url:
        raise SystemExit("WARNING: Telegram reports a different webhook URL than requested")
    if info.get("last_error_message"):
        print(f"Note: last delivery error: {info['last_error_message']}")


if __name__ == "__main__":
    sys.exit(main())
