from __future__ import annotations

import logging
import time

import requests

from src.config import Config

log = logging.getLogger(__name__)

_TEST_MESSAGE = (
    "Screen Coach test alert - your phone is connected. "
    "Code fragments will look like `def insert(self, n):`"
)


class NotifierError(Exception):
    pass


def _send(text: str, cfg: Config) -> None:
    url = f"https://api.telegram.org/bot{cfg.telegram_bot_token}/sendMessage"
    payload = {
        "chat_id": cfg.telegram_chat_id,
        "text": text,
        "parse_mode": "Markdown",
        "disable_web_page_preview": True,
    }
    resp = requests.post(url, json=payload, timeout=10)
    if resp.status_code != 200:
        raise NotifierError(f"telegram {resp.status_code}: {resp.text[:200]}")


def send(text: str, cfg: Config) -> None:
    """Send a Telegram message. One retry on transient failure."""
    try:
        _send(text, cfg)
        return
    except (requests.RequestException, NotifierError) as e:
        log.warning("telegram send failed, retrying once: %s", e)
        time.sleep(1.0)
    try:
        _send(text, cfg)
    except (requests.RequestException, NotifierError) as e:
        raise NotifierError(str(e)) from e


def send_test_message(cfg: Config) -> None:
    """Used by the tray 'Send test alert' menu item. No model call."""
    send(_TEST_MESSAGE, cfg)
