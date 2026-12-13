"""Keep his chat clean: a message the flow is done with is deleted.

Deleting is always best effort. A message older than 48 hours, one already gone, or
one the bot has no right to touch must never break the flow it belongs to.
"""
import logging

log = logging.getLogger(__name__)


async def drop(bot, chat_id, message_id):
    if not message_id:
        return False
    try:
        await bot.delete_message(chat_id=chat_id, message_id=int(message_id))
        return True
    except Exception as exc:
        log.debug("could not delete %s in %s: %s", message_id, chat_id, exc)
        return False


async def drop_many(bot, chat_id, message_ids):
    for mid in message_ids or []:
        await drop(bot, chat_id, mid)
