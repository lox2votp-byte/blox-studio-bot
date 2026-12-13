"""Keep a private chat from filling up: once it holds 100 bot messages, the oldest go.

Every send is wrapped once at startup, so nothing has to remember to call this. Messages
a step still depends on are never deleted: the live menu, the progress line of a running
job, and a pending code prompt.
"""
import logging
import time

from . import config, store

log = logging.getLogger(__name__)

SENDERS = ("send_message", "send_voice", "send_photo", "send_video", "send_audio",
           "send_document", "send_media_group", "send_animation")


def _ids(result):
    if result is None:
        return []
    if isinstance(result, (list, tuple)):
        return [m.message_id for m in result if getattr(m, "message_id", None)]
    mid = getattr(result, "message_id", None)
    return [mid] if mid else []


def _protected(chat_id):
    keep = set()
    menu = store.get_pref(chat_id, "menu_msg", 0)
    if menu:
        keep.add(int(menu))
    prompt = store.get_pref(chat_id, "code_prompt", 0)
    if prompt:
        keep.add(int(prompt))
    for job in store.active_jobs(chat_id):
        if job["note_id"]:
            keep.add(int(job["note_id"]))
    return keep


def prune(bot, chat_id):
    """Delete the oldest messages beyond the cap, never a protected one."""
    over = store.bot_msgs_over(chat_id, config.CHAT_MESSAGE_CAP)
    if not over:
        return 0
    keep = _protected(chat_id)
    dropped = 0
    for row in over:
        mid = int(row["message_id"])
        if mid in keep:
            continue
        try:
            import asyncio

            asyncio.create_task(bot.delete_message(chat_id=chat_id, message_id=mid))
        except Exception:
            pass
        store.bot_msgs_forget(chat_id, mid)
        dropped += 1
    if dropped:
        log.info("pruned %d old message(s) in %s", dropped, chat_id)
    return dropped


def install(bot):
    """Wrap the bot's send methods once; every message it leaves is counted."""
    for name in SENDERS:
        original = getattr(bot, name, None)
        if original is None or getattr(original, "__wrapped_by_botlog", False):
            continue

        def make(fn, label):
            async def wrapper(*args, **kwargs):
                result = await fn(*args, **kwargs)
                chat_id = kwargs.get("chat_id")
                if chat_id is None and args:
                    chat_id = args[0]
                ids = _ids(result)
                if chat_id and ids and str(chat_id).lstrip("-").isdigit():
                    for mid in ids:
                        store.bot_msg_note(int(chat_id), int(mid), time.time())
                    if int(chat_id) > 0:          # private chats only; groups get codes only
                        prune(bot, int(chat_id))
                return result

            wrapper.__wrapped_by_botlog = True
            wrapper.__name__ = label
            return wrapper

        try:
            object.__setattr__(bot, name, make(original, name))
        except Exception:
            log.warning("could not wrap %s", name)
    log.info("message tracking installed")
