"""The bridge to the running Telegram bot: one process, one token, no second bot.

The web server runs in a thread beside the bot's asyncio loop, so anything it wants
to send is scheduled onto that loop. With no bot attached (local test, DRY_RUN) the
message is written to web_outbox.jsonl instead of being sent, so the flow can be
tested end to end without a token.
"""
import asyncio
import json
import logging
import os
import time

from .. import config
from . import settings

log = logging.getLogger(__name__)

_state = {"app": None, "loop": None, "username": None}


def attach(app, loop=None):
    _state["app"] = app
    _state["loop"] = loop or asyncio.get_event_loop()
    try:
        _state["username"] = app.bot.username
    except Exception:
        _state["username"] = None
    log.info("web: telegram attached as @%s", _state["username"] or "?")


def attached():
    return _state["app"] is not None


def username():
    return _state["username"] or settings.BOT_USERNAME


def start_link(token):
    return "https://t.me/%s?start=web_%s" % (username(), token)


def _fake(kind, payload):
    """No bot here: keep the message where a test can read it."""
    path = config.ROOT / "web_outbox.jsonl"
    try:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts": time.time(), "kind": kind, **payload},
                                ensure_ascii=False) + "\n")
    except Exception:
        log.warning("could not write the fake outbox")


def send(chat_id, text, markup=None):
    """Send a message as the bot. Returns True when it left."""
    if not attached():
        _fake("message", {"chat_id": chat_id, "text": text})
        log.info("web(no bot): message to %s: %s", chat_id, text.splitlines()[0][:80])
        return True
    app, loop = _state["app"], _state["loop"]

    async def go():
        return await app.bot.send_message(chat_id=int(chat_id), text=text, reply_markup=markup)

    try:
        fut = asyncio.run_coroutine_threadsafe(go(), loop)
        fut.result(timeout=20)
        return True
    except Exception as exc:
        log.warning("web: telegram send failed: %s", exc)
        return False


def send_photo(chat_id, path, caption=""):
    """One still, for the preview. Returns True when it left."""
    if not attached():
        _fake("photo", {"chat_id": chat_id, "path": str(path), "caption": caption})
        return True
    app, loop = _state["app"], _state["loop"]

    async def go():
        with open(path, "rb") as fh:
            return await app.bot.send_photo(chat_id=int(chat_id), photo=fh,
                                            caption=caption[:1024])

    try:
        fut = asyncio.run_coroutine_threadsafe(go(), loop)
        fut.result(timeout=60)
        return True
    except Exception as exc:
        log.warning("web: telegram photo send failed: %s", exc)
        return False


def send_video(chat_id, path, caption=""):
    if not attached():
        _fake("video", {"chat_id": chat_id, "path": str(path), "caption": caption})
        return True
    app, loop = _state["app"], _state["loop"]

    async def go():
        with open(path, "rb") as fh:
            return await app.bot.send_video(chat_id=int(chat_id), video=fh,
                                            caption=caption[:1024],
                                            supports_streaming=True,
                                            width=1080, height=1920)

    try:
        fut = asyncio.run_coroutine_threadsafe(go(), loop)
        fut.result(timeout=300)
        return True
    except Exception as exc:
        log.warning("web: telegram video send failed: %s", exc)
        return False
