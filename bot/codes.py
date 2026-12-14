"""Codes posted in the group: short-lived, limited winners, worth points.

Every number lives in config. A code is valid for a few minutes, the first few
people to send it to the bot in private get the points, and nobody can use the
same code twice.
"""
import asyncio
import datetime
import logging
import random
import string
import time

from . import config, points, store, style

log = logging.getLogger(__name__)

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # no I/O/0/1: easier to read and retype


def copy_keyboard(code):
    """Copy the code in one tap. Telegram wants this button first in the first row."""
    from telegram import CopyTextButton, InlineKeyboardButton, InlineKeyboardMarkup

    return InlineKeyboardMarkup(
        [[InlineKeyboardButton("📋 نسخ الكود", copy_text=CopyTextButton(text=code),
                               style="success")]])


def group_keyboard(codes, username="BloxStudioBot"):
    """One copy button per code, then the way into the bot.

    Green copy first in its row (Telegram requires it there). The button label is the
    code itself, so a person can read it without tapping and copy it with one tap.
    """
    from telegram import CopyTextButton, InlineKeyboardButton, InlineKeyboardMarkup

    codes = [codes] if isinstance(codes, str) else list(codes or [])
    rows = [[InlineKeyboardButton(code, copy_text=CopyTextButton(text=code), style="success")]
            for code in codes]
    rows.append([InlineKeyboardButton("دخول البوت", url="https://t.me/%s" % username,
                                      style="primary")])
    return InlineKeyboardMarkup(rows)


def new_code():
    return "".join(random.choice(ALPHABET) for _ in range(config.CODE_LEN))


def group_id():
    value = store.get_setting("group_id")
    try:
        return int(value) if value else None
    except ValueError:
        return None


def set_group(chat_id, title=None):
    """Remember where the free codes go. Callers pass a group; a channel is refused here
    too, because the codes must never be posted to the public channel."""
    store.set_setting("group_id", str(chat_id))
    if title:
        store.set_setting("group_title", title)


def mint(points_value=None, minted_by=None, kind="paid"):
    """A single-use code worth real points, minted by the owner and sold outside the bot."""
    value = int(points_value or config.PAID_CODE_POINTS)
    minutes = int(config.PAID_CODE_MINUTES or 0)
    seconds = minutes * 60 if minutes > 0 else 10 * 365 * 24 * 3600
    code = new_code()
    store.code_create(code, 0, seconds, value, 1, minted_by=minted_by, kind=kind)
    try:
        from . import broadcast

        broadcast.code_minted(code, "%d نقطة" % value, style.films_text(value))
    except Exception:
        log.debug("channel post skipped", exc_info=True)
    return code, value


def create(chat_id, kind="frequent"):
    """One giveaway code: one attempt, one person, single use.

    His rule for a code that goes to the group: it is worth one attempt and belongs to
    one person. CODE_WINNERS cannot bring sharing back, and a configured value above one
    is ignored here, because a code worth several attempts in the group is the shape he
    rejected. The paid tiers are minted by `mint`, not by this.
    """
    code = new_code()
    minutes = config.CODE_DAILY_MINUTES if kind == "daily" else config.CODE_MINUTES
    value = config.CODE_DAILY_POINTS if kind == "daily" else config.CODE_POINTS
    if int(value) != 1 or int(config.CODE_WINNERS) != 1:
        log.warning("group codes are one attempt for one person: CODE_POINTS/CODE_WINNERS "
                    "(%s/%s) are ignored", value, config.CODE_WINNERS)
    store.code_create(code, chat_id, int(minutes * 60), 1, 1, kind=kind)
    return code


def redeem(code, user_id):
    """(status, points, balance_or_left). Status is one of ok/expired/full/used/unknown."""
    code = (code or "").strip().upper()
    row = store.code_get(code)
    if not row:
        return "unknown", 0, 0
    if row["expires"] and row["expires"] < time.time():
        return "expired", 0, 0
    if store.code_used_by(code, user_id):
        return "used", 0, 0
    if row["kind"] == "frequent" and \
            store.code_uses_today(user_id, "frequent") >= config.FREQ_CODE_DAILY_LIMIT:
        return "limit", 0, 0
    if row["used"] >= row["winners"]:
        return "full", 0, 0
    if not store.code_claim(code, user_id):
        return "full", 0, 0
    balance = store.points_add(user_id, row["points"])
    try:
        from . import broadcast

        broadcast.code(int(row["points"]), today=store.code_redeemers_today())
    except Exception:
        log.debug("channel post skipped", exc_info=True)
    return "ok", int(row["points"]), int(balance)


async def _expire(bot, chat_id, message_id, seconds):
    """A code message removes itself when its code stops working."""
    await asyncio.sleep(max(1, seconds))
    from . import hygiene

    await hygiene.drop(bot, chat_id, message_id)


async def announce(bot, kind="frequent", count=1):
    """Post one message carrying one or more giveaway codes. True only when sent.

    Several codes are several one-attempt codes in one message, never one code shared
    between people: each carries one attempt and belongs to one person.
    """
    gid = group_id()
    if not gid:
        return False
    count = max(1, int(count or 1))
    made = [create(gid, kind) for _ in range(count)]
    minutes = config.CODE_DAILY_MINUTES if kind == "daily" else config.CODE_MINUTES
    username = store.get_setting("bot_username") or "BloxStudioBot"
    try:
        msg = await bot.send_message(
            chat_id=gid,
            text=style.code_announce(made, minutes, 1, username),
            parse_mode="HTML",
            reply_markup=group_keyboard(made, username),
        )
        store.set_setting("last_%s_code_at" % kind, time.time())
        log.info("%s code posted in %s (%d code(s))", kind, gid, len(made))
        try:
            from . import broadcast

            broadcast.new_code(1, minutes, kind)
        except Exception:
            log.debug("channel post skipped", exc_info=True)
        asyncio.create_task(_expire(bot, gid, msg.message_id, int(minutes * 60)))
        return True
    except Exception as exc:
        log.warning("could not post a code in %s: %s", gid, exc)
        return False


async def daily_loop(bot):
    """One code in the morning and one in the evening, every day."""
    while True:
        now = datetime.datetime.now()
        hours = sorted({config.CODE_MORNING_HOUR, config.CODE_EVENING_HOUR})
        nxt = None
        for h in hours:
            at = now.replace(hour=h, minute=0, second=0, microsecond=0)
            if at > now:
                nxt = at
                break
        if nxt is None:
            nxt = (now + datetime.timedelta(days=1)).replace(
                hour=hours[0], minute=0, second=0, microsecond=0)
        await asyncio.sleep(max(30, (nxt - now).total_seconds()))
        try:
            await announce(bot, "daily")
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("daily code failed")


async def loop(bot):
    """Post a frequent code on a fixed cadence.

    The clock is anchored on this process's own monotonic timer the moment a post
    starts and succeeds. The stored timestamp is read once, on the first pass, so a
    restart keeps the cadence instead of restarting it. Reading the store on every pass
    is what floods: a stale or not-yet-written value makes "interval - elapsed"
    negative, the sleep drops to its floor, and a 30 second cadence becomes 7 a minute.
    """
    anchor = None            # monotonic time the last successful post started
    while True:
        try:
            # float minutes: 0.5 = 30 s. uniform, so a range like 0.5..1.5 still works
            interval = random.uniform(config.CODE_INTERVAL_MIN, config.CODE_INTERVAL_MAX) * 60
            if interval < 10.0:
                log.warning("CODE_INTERVAL_* works out to %.2f s, clamped to 10 s", interval)
                interval = 10.0
            if anchor is None:
                last = 0.0
                try:
                    last = float(store.get_setting("last_frequent_code_at") or 0.0)
                except (TypeError, ValueError):
                    last = 0.0
                due = interval - (time.time() - last) if 0 < last <= time.time() else 10.0
                wait = max(2.0, min(interval, due))
            else:
                wait = max(2.0, interval - (time.monotonic() - anchor))
            await asyncio.sleep(wait)
            started = time.monotonic()   # cadence is start to start, not after the send
            if await announce(bot):
                anchor = started
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("code loop error")
            await asyncio.sleep(20)
