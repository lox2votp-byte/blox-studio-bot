"""Telegram front end: /start lists ideas as buttons, a tap picks one and its length."""
import asyncio
import json
import logging
import sys

from telegram import ForceReply, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    ChatMemberHandler,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from . import __version__
from . import botlog, codes, combinator, config, gate, health, hygiene, kit, limits, points, remote, style, idea_gen, ideas, llm, plan, recording, samples, store, voice, voices, worker
from .webapp import auth as webauth, db as webdb, tg as webtg
from .webapp import start as start_webapp

logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s %(message)s", level=logging.INFO)
# httpx logs the full request URL at INFO, and the bot token sits in that URL
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("telegram").setLevel(logging.WARNING)
log = logging.getLogger("bot")


def _same_chat(one, other):
    return gate.same_chat(one, other)


def activation_checks(chat):
    """Does the activation bot own the membership check for this chat?"""
    return gate.activation_checks(chat)


async def membership(context, user_id):
    """(missing, detail): every required chat the person is not in, not just the first."""
    return await gate.missing(user_id)


async def gate_keyboard(context, missing):
    """One named button per missing chat with its own link, then a single «تحققت»."""
    rows = []
    for item in await gate.describe_all(missing):
        if item.get("url"):
            rows.append([InlineKeyboardButton(item["label"], url=item["url"], style="primary")])
        else:
            log.warning("gate: no link for %s", item.get("chat"))
    rows.append([InlineKeyboardButton("تحققت", callback_data="gate:check", style="success")])
    return InlineKeyboardMarkup(rows)


async def guard(update, context):
    """Every private-chat entry point passes here: /start, taps, and typed requests.

    REQUIRED_CHATS empty means the gate is off. A failed check lets the person
    through: a Telegram hiccup must not lock him out of his own films.
    """
    user = update.effective_user
    if not user:
        return False
    if update.effective_chat and update.effective_chat.type != "private":
        return False         # silence in groups: only the code is ever posted there
    if gate.enabled():
        state = await gate.report(user.id)
        if state.get("detail"):
            log.warning("gate: %s", state["detail"])
        elif not state["ok"]:
            await update.effective_message.reply_text(
                style.gate(len(state["missing"])),
                reply_markup=await gate_keyboard(context, state["missing"]))
            return False
    if not config.ALLOWED:
        return True
    if user.id in config.ALLOWED or config.LOCAL_TEST_ALLOW_ANY:
        return True
    log.warning("refused user %s (whitelist is set)", user.id)
    await update.effective_message.reply_text(
        "هذا البوت مخصّص لمستخدمين محدّدين الآن."
    )
    return False


async def on_gate(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """«تحققت»: re-check, and only then carry on into the normal start flow."""
    query = update.callback_query
    user = query.from_user
    state = await gate.report(user.id)
    missing, detail = state.get("missing") or [], state.get("detail")
    if detail:
        await query.answer(style.gate_retry(), show_alert=True)
        return
    if missing:
        await query.answer("لم تكتمل الشروط بعد.", show_alert=True)
        try:
            await query.edit_message_reply_markup(
                reply_markup=await gate_keyboard(context, missing))
        except Exception:
            pass
        return
    await query.answer("تم التحقق.")
    try:
        await query.edit_message_text(style.gate_ok())
    except Exception:
        pass
    await start(update, context)


def shop_url():
    """The mini app's address, built from the one site URL the bot already uses."""
    return "%s/shop" % (config.SITE_URL or "").rstrip("/")


def contact_link(with_text=True, value=None, price=None):
    """The chat with the owner, and the message already written when a bot can pass it.

    A bot cannot prefill a message itself: the t.me link with ?text= is the mechanism, and
    the person only presses send. With a package given, the message names it. The link is
    built by `webapp.shop.links`, the same function the shop page uses, so a button and the
    page's row for one package are the same link.
    """
    from .webapp import shop as web_shop

    made = web_shop.links(value, price)
    return made["tg"] if with_text else made["tg_plain"]


def packages_keyboard(private=True, deep=True):
    """His charging message, then one button per package, then the shop page.

    Each package button is a t.me link carrying the message ready to send, so pressing it
    opens the chat with the owner and nothing else to type. The last button opens the
    mini app for anyone who wants the full page.
    """
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

    rows = [[InlineKeyboardButton("%s %d نقطة = %s" % (TIER_EMOJI[i % len(TIER_EMOJI)], value, style.price_text(price)),
                                  url=contact_link(deep, value, price), style=styled("success"))]
            for i, (value, price) in enumerate(style.SHOP_TIERS)]
    page = shop_url()
    if private:
        try:
            rows.append([InlineKeyboardButton("🛍️ صفحة الشراء",
                                              web_app=WebAppInfo(url=page), style="success")])
        except Exception as exc:
            log.warning("web_app button unavailable (%s: %s); using the plain link",
                        type(exc).__name__, exc)
            rows.append([InlineKeyboardButton("🛍️ صفحة الشراء", url=page, style="success")])
    else:
        rows.append([InlineKeyboardButton("🛍️ صفحة الشراء", url=page, style="success")])
    return InlineKeyboardMarkup(rows)


async def send_shop(update, context):
    """His charging message, the four packages as buttons, then the shop page."""
    chat = update.effective_chat
    private = (getattr(chat, "type", "") or "private") == "private"
    text = style.charge_text()
    try:
        await context.bot.send_message(chat_id=chat.id, text=text,
                                       reply_markup=packages_keyboard(private, deep=True),
                                       disable_web_page_preview=True)
    except Exception as exc:
        # a client that refuses the link with text, or the web_app button: the same chat
        # opens without the message written, and the page link goes in the text
        log.warning("the package buttons were refused (%s: %s); sending plain chat links",
                    type(exc).__name__, exc)
        await context.bot.send_message(
            chat_id=chat.id, text="%s\n%s" % (text, shop_url()),
            reply_markup=packages_keyboard(private, deep=False),
            disable_web_page_preview=True)


async def shop_cmd(update, context: ContextTypes.DEFAULT_TYPE):
    """/shop: the same message from a typed command, for a group or an old client."""
    if not await guard(update, context):
        return
    await send_shop(update, context)


# Telegram has no button colour, so every button leads with a symbol that says what it is.
# An idea keeps the same symbol every time it appears: the six in the catalog have their
# own, and a new title gets a stable one from the pool that nothing else on that keyboard
# is already using, so two ideas never look alike.
IDEA_EMOJI = {
    "المنارة": "🗼",
    "الدرجة الزائدة": "🎢",
    "المفتاح": "🔑",
    "آخر قطار": "🚂",
    "القوس": "🏹",
    "العربة": "🛒",
}
IDEA_POOL = ("👻", "🌙", "🚪", "🕯️", "🪞", "🐍",
             "⚰️", "🏚️", "🩸", "🎭", "🌊", "🕰️",
             "🪓", "🧿", "🕳️", "🔦")
DURATION_EMOJI = ("⏱️", "⏳", "⌛")
VOICE_EMOJI = {"calm": "🌙", "clear": "🔔", "female": "👩"}
TIER_EMOJI = ("💠", "💎", "👑", "🏆")


def idea_emoji(title, used):
    """One symbol per idea, stable for a title, never twice on the same keyboard."""
    title = (title or "").strip()
    mark = IDEA_EMOJI.get(title)
    if not mark or mark in used:
        start = sum(ord(c) for c in title) % len(IDEA_POOL)
        for step in range(len(IDEA_POOL)):
            candidate = IDEA_POOL[(start + step) % len(IDEA_POOL)]
            if candidate not in used:
                mark = candidate
                break
    used.add(mark)
    return mark


# The only three button styles the Bot API takes. This library (22.8) ships exactly these
# names as KeyboardButtonStyle.PRIMARY/SUCCESS/DANGER and passes them through untouched
# (BLUE/GREEN/RED are aliases of the same strings). Every style goes through this check so
# a typo fails here, loudly, instead of leaving a button quietly uncoloured.
BUTTON_STYLES = ("primary", "success", "danger")


def styled(name):
    if name not in BUTTON_STYLES:
        raise ValueError("unknown button style %r; use one of %s"
                         % (name, ", ".join(BUTTON_STYLES)))
    return name


def menu_keyboard(user):
    """The /start menu: no idea list, one button per row, full width.

    «شراء محاولات» sends the charging message with the four packages as buttons, so the
    first tap shows the prices and the second opens the chat with the message written. The
    shop page is the last button on that message.

    Colour: primary for the path that moves a film forward, success for anything that
    spends or adds attempts, danger only for a cancel. One colour per row, never a mix.
    """
    rows = [[InlineKeyboardButton("🎲 أفكار أخرى", callback_data="p:0",
                                  style=styled("primary"))]]
    if points.is_owner(user.id):
        rows.append([InlineKeyboardButton("🎬 إنشاء كود", callback_data="mint",
                                          style=styled("primary"))])
    rows.append([InlineKeyboardButton("💳 شراء محاولات", callback_data="buy",
                                      style=styled("success"))])
    rows.append([InlineKeyboardButton("🎟️ استبدال الكود", callback_data="redeem",
                                      style=styled("success"))])
    if config.STOCK_ON:
        rows.append([InlineKeyboardButton("🎁 فيديوهات جاهزة", callback_data="stock:get",
                                          style=styled("primary"))])
    return InlineKeyboardMarkup(rows)


def mint_keyboard():
    """The owner's three values, one button per row, full width: money, so green."""
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup

    rows = [[InlineKeyboardButton("%s %d نقطة = %d دولار" % (TIER_EMOJI[i % len(TIER_EMOJI)], value, price),
                                  callback_data="mint:%d" % value, style=styled("success"))]
            for i, (value, price) in enumerate(style.CODE_TIERS)]
    return InlineKeyboardMarkup(rows)


def idea_keyboard(catalog, index=0, extra=None):
    items, index, total = ideas.page(catalog, index)
    start = index * ideas.PAGE_SIZE
    rows = []
    used = set()
    for offset, idea in enumerate(items):
        n = start + offset + 1
        rows.append([InlineKeyboardButton("%s %d · %s" % (idea_emoji(idea["title"], used), n,
                                                             idea["title"]),
                                          callback_data="i:%d" % n, style=styled("primary"))])
    if total > 1:
        rows.append([InlineKeyboardButton("🎲 أفكار أخرى", callback_data="p:%d" % (index + 1),
                                          style=styled("primary"))])
    for row in extra or []:
        rows.append(row)
    return InlineKeyboardMarkup(rows)


def idea_text(n, idea):
    return style.idea_detail(n, idea["title"], idea.get("place", ""),
                             idea.get("rule", ""), idea.get("happens", ""))


def duration_keyboard(index, idea):
    durs = [config.TEST_SECONDS] if config.TEST_MODE else idea.get("durations", [20, 30])
    row = [InlineKeyboardButton("%s %d ثانية · %s" % (DURATION_EMOJI[i % len(DURATION_EMOJI)], s,
                                                       points.word(points.cost_for(s))),
                                callback_data="d:%d:%d" % (index, s), style=styled("primary"))
           for i, s in enumerate(durs)]
    return InlineKeyboardMarkup([
        row,
        [InlineKeyboardButton("🎧 استمع للأصوات", callback_data="s:0:%d" % index,
                              style=styled("primary"))],
        [InlineKeyboardButton("🎙️ استخدم صوتي", callback_data="v:%d" % index,
                              style=styled("primary"))],
        [InlineKeyboardButton("↩️ رجوع للأفكار", callback_data="menu")],
    ])


def voice_duration_keyboard(index, idea):
    durs = [config.TEST_SECONDS] if config.TEST_MODE else idea.get("durations", [20, 30])
    row = [InlineKeyboardButton("%s %d ثانية · %s" % (DURATION_EMOJI[i % len(DURATION_EMOJI)], s,
                                                       points.word(points.cost_for(s))),
                                callback_data="vs:%d:%d" % (index, s), style=styled("primary"))
           for i, s in enumerate(durs)]
    return InlineKeyboardMarkup([row, [InlineKeyboardButton("✖️ إلغاء", callback_data="vx",
                                                          style=styled("danger"))]])


def voice_picker(index, seconds):
    rows = [[InlineKeyboardButton("%s %s" % (VOICE_EMOJI[k], voice.VOICES[k]["label"]),
                                  callback_data="b:%d:%d:%s" % (index, seconds, k),
                                  style=styled("primary"))]
            for k in ("calm", "clear", "female")]
    rows.append([InlineKeyboardButton("🎙️ استخدم صوتي", callback_data="vs:%d:%d" % (index, seconds),
                                      style=styled("primary"))])
    rows.append([InlineKeyboardButton("↩️ رجوع", callback_data="i:%d" % index)])
    return InlineKeyboardMarkup(rows)


def script_text(lines):
    return "\n".join("%d. %s" % (i + 1, line) for i, line in enumerate(lines))



async def ack(query, text=None):
    """A tap that arrived late must not raise: the button still works."""
    try:
        await query.answer(text) if text else await query.answer()
    except Exception:
        pass



def seen_slugs(chat):
    try:
        return json.loads(store.get_pref(chat, "seen", "[]")) or []
    except Exception:
        return []


def mark_seen(chat, slug):
    seen = seen_slugs(chat)
    if slug not in seen:
        seen.append(slug)
        store.set_pref(chat, "seen", json.dumps(seen[-200:]))


VOICE_INTRO = "أنا BloxStudioBot، مساعدك في إنشاء فيديوهات 3D. اختر هذا الصوت إذا أعجبك."


async def send_sample(context, chat, index, idea_index=0):
    """One voice note at a time; the previous one is deleted so the chat stays clean."""
    cat = await asyncio.to_thread(voices.catalog)
    total = len(cat)
    i = index % total
    v = cat[i]
    prev = store.get_pref(chat, "vmsg", None)
    if prev:
        try:
            await context.bot.delete_message(chat_id=chat, message_id=int(prev))
        except Exception:
            pass
    path = await asyncio.to_thread(samples.ensure, v["key"])
    with open(path, "rb") as fh:
        msg = await context.bot.send_voice(
            chat_id=chat, voice=fh,
            caption=style.voice_caption(VOICE_INTRO, v["label"], i + 1, total),
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("التالي", callback_data="sn:%d:%d" % (i + 1, idea_index),
                                     style="primary"),
                InlineKeyboardButton("اختيار", callback_data="vp:%s:%d" % (v["key"], idea_index),
                                     style="success"),
            ]]),
        )
    store.set_pref(chat, "vmsg", msg.message_id)
    return msg


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    log.info("/start from %s", update.effective_user and update.effective_user.id)
    if not await guard(update, context):
        return
    user = update.effective_user
    # an invite link carries the inviter's id: the new user's first /start pays them once
    inviter = None
    web_token = None
    if context.args:
        arg = str(context.args[0]).strip()
        if arg.startswith("web_"):
            # the site asked this person to prove the phone is theirs
            web_token = arg[4:]
            store.set_pref(user.id, "web_link", web_token)
        else:
            try:
                inviter = int(arg)
            except ValueError:
                inviter = None
    if inviter:
        bonus = points.invite_bonus(user.id, inviter)
        if bonus:
            log.info("invite bonus: %s point(s) to %s", bonus, inviter)
    if web_token:
        await update.effective_message.reply_text(
            style.web_share_number(), reply_markup=contact_keyboard())
    points.grant_if_due(user.id)
    catalog = ideas.catalog()
    if not catalog:
        await update.effective_message.reply_text("لا توجد أفكار في مجلد content/ideas.")
        return
    link = await invite_link(context, user.id)
    # one live menu on screen: the previous one is deleted, never left orphaned above
    prev = store.get_pref(user.id, "menu_msg", 0)
    if prev:
        await hygiene.drop(context.bot, update.effective_chat.id, prev)
    # the welcome block rides with the photo as its caption, on the first /start only
    balance_text = "غير محدود" if points.is_owner(user.id) else points.word(points.balance(user.id))
    caption = style.welcome_caption(
        balance_text,
        points.word(config.POINTS_DAILY_GRANT),
        link,
        points.word(config.POINTS_INVITE_BONUS),
        site=config.SITE_URL,
        activation=config.ACTIVATION_BOT_USERNAME,
    )
    # prefs are text, so "0" is truthy: compare the value, never its truthiness
    first_time = str(store.get_pref(user.id, "welcomed", "0")) != "1"
    if len(caption) > 1024:
        # Telegram caps a caption at 1024: say so, and send one complete text message
        log.warning("welcome caption is %d chars, over the 1024 limit; sending it as text",
                    len(caption))
        first_time = False
    msg = None
    if first_time:
        try:
            with open(config.WELCOME_IMAGE, "rb") as fh:
                msg = await update.effective_message.reply_photo(
                    photo=fh,
                    caption=caption,
                    parse_mode="HTML",
                    reply_markup=menu_keyboard(user),
                )
            store.set_pref(user.id, "welcomed", "1")
        except Exception as exc:
            # never send nothing: log the failure and fall back to the text menu
            log.warning("welcome photo failed (%s: %s); sending the text instead",
                        type(exc).__name__, exc)
            msg = None
    if msg is None:
        msg = await update.effective_message.reply_text(
            caption,
            parse_mode="HTML",
            disable_web_page_preview=True,
            reply_markup=menu_keyboard(user),
        )
    store.set_pref(user.id, "menu_msg", msg.message_id)


async def invite_link(context, user_id):
    """The person's own invite link, built now from the bot's username.

    It used to be saved once at /start. When the username was not known at that moment
    the saved value stayed empty for good, and the welcome showed the label with nothing
    under it. Built at send time, it is either a real link or no line at all.
    """
    username = getattr(context.bot, "username", None)
    if not username:
        try:
            me = await context.bot.get_me()
            username = getattr(me, "username", None)
        except Exception:
            log.warning("could not read the bot's username for the invite link", exc_info=True)
            username = None
    link = ("https://t.me/%s?start=%d" % (username, user_id)) if username else ""
    if link:
        store.set_pref(user_id, "link", link)
    return link or store.get_pref(user_id, "link", "") or ""


async def me_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Balance, daily grant and the invite link live here, so /start stays a clean list."""
    if not await guard(update, context):
        return
    user = update.effective_user
    points.grant_if_due(user.id)
    balance_text = "غير محدود" if points.is_owner(user.id) else points.word(points.balance(user.id))
    link = await invite_link(context, user.id)
    await update.effective_message.reply_text(
        style.welcome((user.first_name or "صديقي").strip(), balance_text,
                      points.word(config.POINTS_DAILY_GRANT), link, user.id,
                      bonus_text=points.word(config.POINTS_INVITE_BONUS),
                      site=config.SITE_URL,
                      activation=config.ACTIVATION_BOT_USERNAME)
        + "\n\n" + style.identity(user.id, (user.first_name or "").strip()),
        parse_mode="HTML", disable_web_page_preview=True)


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await guard(update, context):
        return
    await update.effective_message.reply_text(
        "/start — قائمة الأفكار بأزرار\n"
        "أو اكتب الرقم والمدة: 6 25\n"
        "/status — أين وصل الإنشاء\n"
        "/cancel — إلغاء الفيديو المنتظر\n"
        "/help — هذه الرسالة"
    )


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await guard(update, context):
        return
    chat = update.effective_chat.id
    active = store.active_for(chat)
    if active:
        await update.effective_message.reply_text(
            "الفيديو %d: %s · %d%%" % (active["id"], active["step"] or "في الانتظار", active["progress"])
        )
        return
    rows = [r for r in store.recent(chat, 5) if r["status"] == "done"]
    if not rows:
        await update.effective_message.reply_text("لا يوجد فيديو الآن. أرسل /start.")
        return
    lines = ["آخر ما أنجز:"]
    for r in rows:
        lines.append("%d. %s · %s ثانية" % (r["id"], r["idea"], r["seconds"]))
    await update.effective_message.reply_text("\n".join(lines))


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await guard(update, context):
        return
    chat = update.effective_chat.id
    active = store.active_for(chat)
    if not active:
        await update.effective_message.reply_text("لا يوجد فيديو في الانتظار.")
        return
    if active["status"] == "running":
        await update.effective_message.reply_text(
            "بدأ إنشاء هذا الفيديو، ولا يمكن إيقافه في المنتصف. انتظر قليلاً."
        )
        return
    canceled = store.cancel(active["id"])
    if not canceled:
        # the film moved on between the read and the cancel: say so instead of claiming it
        await update.effective_message.reply_text(
            "لم يُلغَ شيء: الفيلم %d ليس في الانتظار الآن." % active["id"])
        return
    back = points.refund(canceled)
    try:
        from . import broadcast

        broadcast.refunded(back)
    except Exception:
        log.debug("channel post skipped", exc_info=True)
    text = "أُلغي الفيلم %d." % active["id"]
    if back:
        who = active.get("user_id") or active["chat_id"]
        text += "\nأعدنا إليك %s.\nرصيدك: %s" % (points.word(back), points.word(points.balance(who)))
    await update.effective_message.reply_text(text)


async def on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if not await guard(update, context):
        return
    catalog = ideas.catalog()
    data = query.data or ""
    chat = query.message.chat_id
    log.info("tap from %s: %s", query.from_user and query.from_user.id, data)

    if data == "menu":
        await query.edit_message_text("هذه الأفكار. اختر واحدة:", reply_markup=idea_keyboard(catalog, 0))
        return

    if data.startswith("p:"):
        index = int(data.split(":")[1])
        await ack(query)
        total = max(1, (len(catalog) + ideas.PAGE_SIZE - 1) // ideas.PAGE_SIZE)
        if index >= total:
            await query.edit_message_text("جارٍ كتابة أفكار جديدة…")
            made = 0
            if llm.available():
                # a slow model must not hold the button: a few seconds, then the
                # offline combinator answers instead
                try:
                    made = await asyncio.wait_for(
                        asyncio.to_thread(idea_gen.generate, ideas.PAGE_SIZE), timeout=6)
                    made = int((made or {}).get("written") or 0)
                except Exception:
                    made = 0
            if not made:
                made = await asyncio.to_thread(combinator.batch, ideas.PAGE_SIZE, seen_slugs(chat))
            catalog = ideas.catalog()
            total = max(1, (len(catalog) + ideas.PAGE_SIZE - 1) // ideas.PAGE_SIZE)
            index = min(index, total - 1)
            if not made and index == 0 and total == 1:
                await query.edit_message_text("لا توجد أفكار جديدة الآن. أرسل /start.")
        items, index, total = ideas.page(catalog, index)
        await query.edit_message_text(
            style.idea_list(index + 1, total),
            reply_markup=idea_keyboard(catalog, index),
        )
        return

    if data.startswith("i:"):
        index = int(data.split(":")[1])
        if not 1 <= index <= len(catalog):
            await query.edit_message_text("لم أجد هذه الفكرة. أرسل /start.")
            return
        idea = catalog[index - 1]
        mark_seen(chat, idea.get("slug", ""))
        await query.edit_message_text(
            idea_text(index, idea), reply_markup=duration_keyboard(index, idea)
        )
        return

    if data == "redeem":
        await ack(query)
        prompt = await context.bot.send_message(
            chat_id=chat, text="%s أرسل الكود الآن" % style.WAIT,
            reply_markup=ForceReply(selective=True))
        store.set_pref(chat, "await_code", 1)
        store.set_pref(chat, "code_prompt", prompt.message_id)
        return

    if data == "buy":
        await ack(query)
        await send_shop(update, context)
        return

    if data == "mint":
        await ack(query)
        if not points.is_owner(query.from_user.id):
            await context.bot.send_message(chat_id=chat, text=style.refusal_owner_only())
            return
        await context.bot.send_message(chat_id=chat, text=style.mint_menu(),
                                       reply_markup=mint_keyboard())
        return

    if data.startswith("mint:"):
        await ack(query)
        if not points.is_owner(query.from_user.id):
            await context.bot.send_message(chat_id=chat, text=style.refusal_owner_only())
            return
        try:
            value = int(data.split(":", 1)[1])
        except ValueError:
            value = 0
        price = dict(style.CODE_TIERS).get(value)
        if not price:
            await context.bot.send_message(chat_id=chat, text=style.refusal_owner_only())
            return
        code, value = codes.mint(value, minted_by=query.from_user.id)
        log.info("minted a paid code worth %s from the buttons", value)
        # the same words the group post uses, so the two can never disagree
        await context.bot.send_message(
            chat_id=chat,
            text=style.code_share(code, "%d نقطة" % value, style.films_text(value)),
            reply_markup=codes.copy_keyboard(code), parse_mode="HTML")
        await context.bot.send_message(chat_id=chat, text=style.mint_menu(),
                                       reply_markup=mint_keyboard())
        return

    if data.startswith("go:"):
        job_id = int(data.split(":")[1])
        job = store.get(job_id)
        if not job or job["status"] != "awaiting":
            await query.edit_message_text("هذا الفيديو ليس بانتظار موافقتك.")
            return
        ok, why = points.can_afford(job.get("user_id") or query.from_user.id, job["seconds"])
        if not ok:
            await query.edit_message_text(why)
            return
        points.charge(job.get("user_id") or query.from_user.id, job["seconds"])
        store.approve(job_id)
        try:
            prep = json.loads(job.get("prep") or "{}")
        except Exception:
            prep = {}
        await hygiene.drop_many(context.bot, chat, prep.get("stills_msgs"))
        if remote.enabled():
            await query.edit_message_text(
                "استلمت الموافقة. ذهب الفيلم إلى الخادم، ونرسل لك الفيديو هنا عند الانتهاء."
            )
        else:
            await query.edit_message_text(
                "بدأ الرندر الكامل. سأحدّث هذه الرسالة كل نصف دقيقة، وسأرسل الفيديو عند الانتهاء."
            )
        return

    if data.startswith("stock:get"):
        from . import stock as _stock

        if _stock.taken_by(query.from_user.id):
            await query.edit_message_text(
                "أخذت فيلمك الجاهز. لكل شخص فيلم واحد من المخزون، و الأفلام تتجدد.")
            return
        film = _stock.take(query.from_user.id)
        if not film:
            await query.edit_message_text(
                "لا يوجد فيلم جاهز الآن. نجدد المخزون قريبًا، أو أنشئ فيلمك من الأفكار.")
            return
        sent = None
        try:
            with open(film["path"], "rb") as fh:
                sent = await context.bot.send_video(
                    chat_id=chat, video=fh, supports_streaming=True,
                    caption="🎁 فيلم جاهز من %s\n🎥 %d ثانية" % (BRAND, int(film["seconds"])))
        except Exception:
            log.warning("could not send a stock film", exc_info=True)
        if sent is None:
            # hand it back: a film nobody received is not a film taken
            _stock.release(film["id"])
            await query.edit_message_text("تعذّر إرسال الفيلم الآن. جرّب بعد قليل.")
            return
        await query.edit_message_text("🎁 هذا فيلمك الجاهز. لكل شخص فيلم واحد، و نجدّد المخزون.")
        try:
            _stock.replenish()
        except Exception:
            log.debug("replenish failed", exc_info=True)
        return

    if data.startswith("wstart:") or data.startswith("wback:"):
        job_id = int(data.split(":")[1])
        from .webapp import db as _wdb
        from .webapp import render as _wrender

        row = _wdb.job(job_id)
        if not row:
            await query.edit_message_text("لا يوجد فيلم بهذا الرقم.")
            return
        owner = row.get("web_account")
        if data.startswith("wstart:"):
            job, error = await asyncio.to_thread(_wrender.start_film, job_id, owner)
            await query.edit_message_text(
                error or "بدأ الرندر. سيصلك الفيلم هنا، وتجده في صفحته على الموقع.")
        else:
            job, error = await asyncio.to_thread(_wrender.back_to_edit, job_id, owner)
            await query.edit_message_text(
                error or "أُلغي هذا الفيلم. عدّل الفكرة ثم أنشئ واحدًا جديدًا.")
        return

    if data.startswith("no:"):
        job_id = int(data.split(":")[1])
        store.drop(job_id)
        await query.edit_message_text("أُلغي هذا الفيديو. هذه الأفكار مرة أخرى:",
                                      reply_markup=idea_keyboard(ideas.catalog(), 0))
        return

    if data.startswith("s:"):
        parts = data.split(":")
        index = int(parts[1]) if len(parts) > 1 else 0
        idea_index = int(parts[2]) if len(parts) > 2 else 0
        await ack(query)
        try:
            await query.edit_message_reply_markup(reply_markup=None)
        except Exception:
            pass
        await send_sample(context, chat, index, idea_index)
        return

    if data.startswith("sn:"):
        parts = data.split(":")
        index = int(parts[1])
        idea_index = int(parts[2]) if len(parts) > 2 else 0
        await ack(query)
        await send_sample(context, chat, index, idea_index)
        return

    if data.startswith("vp:"):
        parts = data.split(":")
        key = parts[1]
        idea_index = int(parts[2]) if len(parts) > 2 else 0
        store.set_pref(chat, "voice", key)
        await ack(query, "اخترت: %s" % voices.label(key))
        await hygiene.drop(context.bot, chat, query.message and query.message.message_id)
        store.set_pref(chat, "vmsg", 0)
        catalog = await asyncio.to_thread(ideas.catalog)
        if 1 <= idea_index <= len(catalog):
            idea = catalog[idea_index - 1]
            await context.bot.send_message(
                chat_id=chat, text=idea_text(idea_index, idea),
                reply_markup=duration_keyboard(idea_index, idea))
        return

    if data.startswith("v:"):
        index = int(data.split(":")[1])
        if not 1 <= index <= len(catalog):
            await query.edit_message_text("لم أجد هذه الفكرة. أرسل /start.")
            return
        idea = catalog[index - 1]
        await query.edit_message_text(
            "«%s»\n\nاختر مدة الفيديو، وسأعطيك الأسطر لتسجيلها بصوتك:\n%s"
            % (idea["title"], ideas.blurb(idea)),
            reply_markup=voice_duration_keyboard(index, idea),
        )
        return

    if data.startswith("vs:"):
        _, index, seconds = data.split(":")
        index, seconds = int(index), int(seconds)
        idea = catalog[index - 1]
        beats = plan.select(idea, seconds, config.WORDS_PER_SECOND)
        lines = [b["text"] for b in beats]
        recording.start(chat_id, idea["slug"], seconds, lines)
        await query.edit_message_text(
            "«%s» · %d ثانية · %d أسطر.\n\n"
            "أرسل %d رسائل صوتية بالترتيب: رسالة واحدة لكل سطر، بنفس الرقم.\n"
            "لا تقرأ الأرقام، فقط السطر نفسه.\n\n%s\n\n"
            "عندما تنتهي، اضغط «تم، اصنع الفيديو»."
            % (idea["title"], seconds, len(lines), len(lines), script_text(lines)),
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("تم، اصنع الفيديو", callback_data="vd:%d" % index)],
                [InlineKeyboardButton("✖️ إلغاء", callback_data="vx")],
            ]),
        )
        return

    if data == "vx":
        recording.cancel(chat_id)
        await query.edit_message_text("أُلغي التسجيل. أرسل /start للبدء من جديد.")
        return

    if data.startswith("vd:"):
        index = int(data.split(":")[1])
        session = recording.get(chat_id)
        if not session:
            await query.edit_message_text("لا يوجد تسجيل جارٍ. أرسل /start.")
            return
        left = recording.missing(chat_id)
        if left:
            await query.answer("بقي %d من الأسطر. أرسلها أولاً." % left, show_alert=True)
            return
        files, slug, seconds = recording.take(chat_id)
        idea = ideas.get(slug) or catalog[index - 1]
        job_id = store.enqueue(chat_id, query.from_user.id, idea["slug"], seconds,
                              note_id=query.message.message_id, voice_files=files)
        await query.edit_message_text(
            "تم: «%s» · %d ثانية · رقم الفيديو %d.\nالصوت صوتك، %d تسجيلات. سيبدأ الآن."
            % (idea["title"], seconds, job_id, len(files))
        )
        return

    if data.startswith("d:"):
        _, index, seconds = data.split(":")
        index, seconds = int(index), int(seconds)
        if not 1 <= index <= len(catalog):
            await query.edit_message_text("لم أجد هذه الفكرة. أرسل /start.")
            return
        idea = catalog[index - 1]
        ok, why = limits.check(chat, query.from_user.id, seconds)
        if not ok:
            await query.edit_message_text(why)
            return
        points.grant_if_due(query.from_user.id)
        ok, why = points.can_afford(query.from_user.id, seconds)
        if not ok:
            await query.edit_message_text(why)
            return
        chosen = store.get_pref(chat, "voice", "calm")
        job_id = store.enqueue(chat, query.from_user.id, idea["slug"], seconds,
                              note_id=query.message.message_id, voice=chosen)
        limits.note(chat, query.from_user.id)
        # charged at «ابدأ الرندر», not here: the preview is free
        ahead = store.queued_count() - 1
        extra = (" ويسبقه %d في الانتظار." % ahead) if ahead > 0 else ""
        await query.edit_message_text(
            "تم: «%s» · %d ثانية · الصوت: %s · رقم الفيديو %d.%s\nسيبدأ الآن."
            % (idea["title"], seconds, voices.label(chosen), job_id, extra)
        )
        return

    if data.startswith("b:"):
        _, index, seconds, key = data.split(":")
        index, seconds = int(index), int(seconds)
        idea = catalog[index - 1]
        ok, why = limits.check(chat, query.from_user.id, seconds)
        if not ok:
            await query.edit_message_text(why)
            return
        points.grant_if_due(query.from_user.id)
        ok, why = points.can_afford(query.from_user.id, seconds)
        if not ok:
            await query.edit_message_text(why)
            return
        job_id = store.enqueue(chat, query.from_user.id, idea["slug"], seconds,
                              note_id=query.message.message_id, voice=key)
        limits.note(chat, query.from_user.id)
        # charged at «ابدأ الرندر», not here: the preview is free
        ahead = store.queued_count() - 1
        extra = (" ويسبقه %d في الانتظار." % ahead) if ahead > 0 else ""
        await query.edit_message_text(
            "تم: «%s» · %d ثانية · الصوت: %s · رقم الفيديو %d.%s\nسيبدأ الآن."
            % (idea["title"], seconds, voice.VOICES.get(key, voice.VOICES["calm"])["label"],
               job_id, extra)
        )
        return

    await query.edit_message_text("لم أفهم. أرسل /start.")


async def on_voice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await guard(update, context):
        return
    chat = update.effective_chat.id
    session = recording.get(chat)
    if not session:
        await update.effective_message.reply_text(
            "لم أطلب منك تسجيلاً الآن. أرسل /start واختر «استخدم صوتي»."
        )
        return
    total = len(session["lines"])
    if len(session["files"]) >= total:
        await update.effective_message.reply_text(
            "وصلت كل الأسطر (%d). اضغط «تم، اصنع الفيديو» في الرسالة السابقة." % total
        )
        return
    media = update.effective_message.voice or update.effective_message.audio
    n = len(session["files"])
    suffix = ".ogg" if update.effective_message.voice else ".audio"
    incoming = session["folder"] / ("in_%02d%s" % (n, suffix))
    try:
        tg_file = await media.get_file()
        await tg_file.download_to_drive(str(incoming))
        count, seconds = recording.add(chat, incoming, n)
    except Exception as exc:
        log.exception("voice note failed")
        await update.effective_message.reply_text(
            "لم أستطع قراءة هذه الرسالة الصوتية (%s). أرسل السطر %d مرة أخرى."
            % (str(exc)[:120], n + 1)
        )
        return
    left = total - count
    if left > 0:
        await update.effective_message.reply_text(
            "استلمت السطر %d من %d (%.1f ثانية). بقي %d." % (count, total, seconds, left)
        )
    else:
        await update.effective_message.reply_text(
            "استلمت السطر %d من %d. اكتمل التسجيل، اضغط «تم، اصنع الفيديو»."
            % (count, total)
        )



async def on_group(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """The bot works out its own group from the update; nobody types a chat id.

    Only a group or a supergroup can become the codes destination. A channel is a
    different kind of chat, and letting one through sends the free codes to the public
    channel: the promotion event arrives here too, so the check is on the type.
    """
    chat = update.effective_chat
    if not chat or chat.type not in ("group", "supergroup"):
        if chat and chat.type == "channel":
            log.info("ignored a message from channel %s (%s): the codes group is a group",
                     chat.id, chat.title)
        return
    known = codes.group_id()
    if known != chat.id:
        codes.set_group(chat.id, chat.title)
        log.info("group saved: %s (%s)", chat.id, chat.title)


def contact_keyboard():
    """One button, one tap: Telegram hands us the number it has verified itself."""
    from telegram import KeyboardButton, ReplyKeyboardMarkup

    return ReplyKeyboardMarkup(
        [[KeyboardButton("📱 شارك رقمي", request_contact=True)]],
        resize_keyboard=True, one_time_keyboard=True)


async def on_contact(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Bind this chat to a phone number, so the site can send it a login code."""
    if not await guard(update, context):
        return
    from telegram import ReplyKeyboardRemove

    user = update.effective_user
    message = update.effective_message
    contact = getattr(message, "contact", None)
    if contact is None:
        return
    if contact.user_id and contact.user_id != user.id:
        await message.reply_text(style.web_contact_other(),
                                 reply_markup=ReplyKeyboardRemove())
        return
    phone = webauth.from_contact(contact.phone_number)
    if not webauth.valid(phone):
        await message.reply_text(style.web_contact_bad(), reply_markup=ReplyKeyboardRemove())
        return
    token = str(store.get_pref(user.id, "web_link", "") or "")
    if token:
        ok, why = webdb.link_use(token, phone, user.id, update.effective_chat.id,
                                 user.full_name, user.username)
        store.set_pref(user.id, "web_link", "")
        if not ok:
            await message.reply_text(style.web_contact_mismatch(), reply_markup=ReplyKeyboardRemove())
            return
    else:
        webdb.bind(user.id, update.effective_chat.id, phone, user.full_name, user.username)
    log.info("web: phone bound for user %s", user.id)
    await message.reply_text(style.web_contact_ok(webauth.mask(phone)),
                             reply_markup=ReplyKeyboardRemove())


async def on_my_chat_member(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Being added to (or promoted in) a group is enough to learn the chat id."""
    chat = update.effective_chat
    member = update.my_chat_member
    if not chat or not member:
        return
    status = member.new_chat_member.status if member.new_chat_member else None
    if chat.type not in ("group", "supergroup"):
        # a promotion to channel administrator lands here too: it must never take over
        # the codes destination, or the free codes go out in the public channel
        if status in ("member", "administrator"):
            log.info("ignored a promotion in %s (%s): the codes group is a group, not a channel",
                     chat.id, chat.title)
        return
    if status in ("member", "administrator"):
        if codes.group_id() != chat.id:
            codes.set_group(chat.id, chat.title)
            log.info("group saved from my_chat_member: %s (%s)", chat.id, chat.title)
        # silent here on purpose: the group only ever receives codes



async def code_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Owner only: the three values, as buttons. A code is made when he picks one.

    The command used to mint immediately from an argument. It is now the way in to the
    buttons, and the buttons are the only way a code is made from the bot.
    """
    user = update.effective_user
    if not points.is_owner(user.id):
        await update.effective_message.reply_text(style.refusal_owner_only())
        return
    await update.effective_message.reply_text(style.mint_menu(), reply_markup=mint_keyboard())


async def on_error(update, context):
    """A crash must answer him, never die silently like a typo in a handler would."""
    log.exception("handler failed", exc_info=context.error)
    msg = getattr(update, "effective_message", None) if update else None
    if msg is None:
        return
    try:
        await msg.reply_text(style.crash())
    except Exception:
        pass


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await guard(update, context):
        return
    chat = update.effective_chat.id
    text = update.effective_message.text or ""
    log.info("text from %s: %r", update.effective_user.id, text[:60])
    if store.get_pref(chat, "await_code", 0):
        store.set_pref(chat, "await_code", 0)
        status, earned, balance = codes.redeem(text.strip(), update.effective_user.id)
        replies = {
            "ok": style.code_ok(points.word(earned), points.word(balance)),
            "used": style.code_used(),
            "expired": style.code_expired(),
            "full": style.code_full(),
            "unknown": style.code_unknown(),
            "limit": style.code_limit(config.FREQ_CODE_DAILY_LIMIT),
        }
        prompt = store.get_pref(chat, "code_prompt", 0)
        await hygiene.drop(context.bot, chat, prompt)
        await hygiene.drop(context.bot, chat, update.effective_message.message_id)
        await update.effective_message.reply_text(replies[status])
        return

    guess = text.strip().upper()
    if len(guess) == config.CODE_LEN and all(ch in codes.ALPHABET for ch in guess):
        status, earned, balance = codes.redeem(guess, update.effective_user.id)
        replies = {
            "ok": style.code_ok(points.word(earned), points.word(balance)),
            "used": style.code_used(),
            "expired": style.code_expired(),
            "full": style.code_full(),
            "unknown": style.code_unknown(),
            "limit": style.code_limit(config.FREQ_CODE_DAILY_LIMIT),
        }
        await update.effective_message.reply_text(replies[status])
        return
    catalog = ideas.catalog()
    idea, seconds = ideas.parse(text, catalog)
    if idea is None:
        await update.effective_message.reply_text(
            "لم أفهم. أرسل /start واختر فكرة، أو اكتب الرقم والمدة: 6 25"
        )
        return
    choices = idea.get("durations", [20, 30])
    if seconds is None:
        index = catalog.index(idea) + 1
        await update.effective_message.reply_text(
            "كم ثانية؟",
            reply_markup=duration_keyboard(index, idea),
        )
        return
    chat = update.effective_chat.id
    if store.active_count(chat) >= 2:
        await update.effective_message.reply_text(
            "لديك فيديوان في الانتظار. انتظر واحداً منهما أو أرسل /cancel."
        )
        return
    job_id = store.enqueue(chat, update.effective_user.id, idea["slug"], int(seconds))
    ahead = store.queued_count() - 1
    extra = (" ويسبقه %d في الانتظار." % ahead) if ahead > 0 else ""
    await update.effective_message.reply_text(
        "تم: «%s» · %d ثانية · رقم الفيديو %d.%s\nسيبدأ الآن."
        % (idea["title"], seconds, job_id, extra)
    )


async def post_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Owner only: one note, posted to the public channel as he wrote it."""
    user = update.effective_user
    if not points.is_owner(user.id):
        await update.effective_message.reply_text(style.refusal_owner_only())
        return
    text = " ".join(context.args or []).strip()
    if not text:
        await update.effective_message.reply_text("اكتب النص بعد الأمر: /post نص الرسالة")
        return
    from . import broadcast

    if broadcast.update(text):
        await update.effective_message.reply_text("تم إرسال المنشور إلى القناة.")
    else:
        await update.effective_message.reply_text(
            "القناة غير مفعّلة: عيّن CHANNEL_ID في البيئة أولًا.")


def main():
    problems = config.problems()
    if problems:
        print("\n".join(problems))
        sys.exit(2)
    store.init()
    health.start_heartbeat_thread()
    # the kit needs its Linux GL flags, the drawing-buffer scale and the encoder env;
    # all three patches are idempotent, and a failure must never stop the bot
    for patch in (kit.patch_render, kit.patch_core, kit.patch_build):
        try:
            if patch(config.KIT_DIR):
                log.info("kit: %s applied", patch.__name__)
        except Exception:
            log.warning("kit: %s failed", patch.__name__, exc_info=True)
    app = Application.builder().token(config.TOKEN).build()
    runner = worker.Worker(app.bot)

    async def post_init(application):
        botlog.install(application.bot)
        try:
            if application.bot.username:
                store.set_setting("bot_username", application.bot.username)
        except Exception:
            log.debug("bot username unknown", exc_info=True)
        runner.start()
        if remote.enabled():
            if not remote.configured():
                log.warning("RENDER_MODE=remote but GITHUB_TOKEN/GITHUB_REPO are not set")
            asyncio.create_task(remote.poll_loop(application.bot))
            log.info("renders go to %s (%s)", config.GITHUB_REPO, config.GITHUB_WORKFLOW)
        asyncio.create_task(codes.loop(application.bot))
        asyncio.create_task(codes.daily_loop(application.bot))
        # warm the voice list and the first samples off the event loop
        asyncio.create_task(asyncio.to_thread(voices.catalog))
        try:
            start_webapp(application, asyncio.get_running_loop())
        except Exception:
            log.exception("web: the site did not start; the bot keeps working")
        try:
            from .activate import start as start_activation

            start_activation()
        except Exception:
            log.exception("activation bot: did not start")

    app.post_init = post_init
    app.add_error_handler(on_error)
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("me", me_cmd))
    app.add_handler(CommandHandler("status", status))
    app.add_handler(CommandHandler("cancel", cancel))
    app.add_handler(CommandHandler("code", code_cmd))
    app.add_handler(CommandHandler("shop", shop_cmd))
    app.add_handler(CommandHandler("post", post_cmd))
    app.add_handler(CallbackQueryHandler(on_gate, pattern=r"^gate:check$"))
    app.add_handler(CallbackQueryHandler(on_callback))
    app.add_handler(ChatMemberHandler(on_my_chat_member, ChatMemberHandler.MY_CHAT_MEMBER))
    app.add_handler(MessageHandler(filters.ChatType.GROUPS & ~filters.COMMAND, on_group))
    app.add_handler(MessageHandler(filters.CONTACT, on_contact))
    app.add_handler(MessageHandler(filters.VOICE | filters.AUDIO, on_voice))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    log.info("bot up v%s; %s, kit %s", __version__, ("whitelist of %d" % len(config.ALLOWED)) if config.ALLOWED else "open to everyone", config.KIT_DIR)
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
