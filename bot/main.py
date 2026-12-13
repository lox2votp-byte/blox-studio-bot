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

from . import botlog, codes, combinator, config, health, hygiene, kit, limits, points, remote, style, idea_gen, ideas, llm, plan, recording, samples, store, voice, voices, worker

logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s %(message)s", level=logging.INFO)
# httpx logs the full request URL at INFO, and the bot token sits in that URL
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("telegram").setLevel(logging.WARNING)
log = logging.getLogger("bot")


async def member_state(context, user_id):
    """(state, detail): state is True/False/None. None means the bot could not check."""
    gid = codes.group_id()
    if not config.REQUIRE_GROUP or not gid:
        return True, None
    try:
        m = await context.bot.get_chat_member(chat_id=gid, user_id=user_id)
        return m.status in ("member", "administrator", "creator", "restricted"), None
    except Exception as exc:
        return None, str(exc)


async def join_button(context):
    gid = codes.group_id()
    try:
        chat = await context.bot.get_chat(gid)
        link = chat.invite_link
        if not link:
            link = (await context.bot.create_chat_invite_link(chat_id=gid)).invite_link
        return InlineKeyboardMarkup([[InlineKeyboardButton("انضم إلى المجموعة", url=link,
                                                           style="primary")]])
    except Exception:
        return None


async def guard(update, context):
    """Open to everyone by default; a whitelist is used only when one is configured.

    Fairness comes from the caps in limits.py, not from a closed door.
    """
    user = update.effective_user
    if not user:
        return False
    if update.effective_chat and update.effective_chat.type != "private":
        return False         # silence in groups: only the code is ever posted there
    state, detail = await member_state(context, user.id)
    if state is False:
        markup = await join_button(context)
        await update.effective_message.reply_text(style.refusal_group(), reply_markup=markup)
        return False
    if state is None:
        log.warning("cannot check group membership: %s", detail)
        await update.effective_message.reply_text(style.refusal_member_check())
    if not config.ALLOWED:
        return True
    if user.id in config.ALLOWED or config.LOCAL_TEST_ALLOW_ANY:
        return True
    log.warning("refused user %s (whitelist is set)", user.id)
    await update.effective_message.reply_text(
        "هذا البوت مخصّص لمستخدمين محدّدين الآن."
    )
    return False


def menu_keyboard(user):
    """The /start menu: no idea list, one button per row, full width."""
    rows = [[InlineKeyboardButton("أفكار أخرى", callback_data="p:0", style="success")]]
    if points.is_owner(user.id):
        rows.append([InlineKeyboardButton("إنشاء كود", callback_data="mint", style="primary")])
    else:
        rows.append([InlineKeyboardButton("شراء محاولات", callback_data="buy", style="success")])
    rows.append([InlineKeyboardButton("استبدال الكود", callback_data="redeem", style="primary")])
    return InlineKeyboardMarkup(rows)


def idea_keyboard(catalog, index=0, extra=None):
    items, index, total = ideas.page(catalog, index)
    start = index * ideas.PAGE_SIZE
    rows = []
    for offset, idea in enumerate(items):
        n = start + offset + 1
        rows.append([InlineKeyboardButton("%d · %s" % (n, idea["title"]), callback_data="i:%d" % n)])
    if total > 1:
        rows.append([InlineKeyboardButton("أفكار أخرى", callback_data="p:%d" % (index + 1),
                                          style="success")])
    for row in extra or []:
        rows.append(row)
    return InlineKeyboardMarkup(rows)


def idea_text(n, idea):
    return style.idea_detail(n, idea["title"], idea.get("place", ""),
                             idea.get("rule", ""), idea.get("happens", ""))


def duration_keyboard(index, idea):
    durs = [config.TEST_SECONDS] if config.TEST_MODE else idea.get("durations", [20, 30])
    row = [InlineKeyboardButton("%d ثانية · %s" % (s, points.word(points.cost_for(s))),
                                callback_data="d:%d:%d" % (index, s)) for s in durs]
    return InlineKeyboardMarkup([
        row,
        [InlineKeyboardButton("استمع للأصوات", callback_data="s:0:%d" % index, style="primary")],
        [InlineKeyboardButton("استخدم صوتي", callback_data="v:%d" % index, style="success")],
        [InlineKeyboardButton("رجوع للأفكار", callback_data="menu", style="danger")],
    ])


def voice_duration_keyboard(index, idea):
    durs = [config.TEST_SECONDS] if config.TEST_MODE else idea.get("durations", [20, 30])
    row = [InlineKeyboardButton("%d ثانية · %s" % (s, points.word(points.cost_for(s))),
                                callback_data="vs:%d:%d" % (index, s)) for s in durs]
    return InlineKeyboardMarkup([row, [InlineKeyboardButton("إلغاء", callback_data="vx")]])


def voice_picker(index, seconds):
    rows = [[InlineKeyboardButton(voice.VOICES[k]["label"], callback_data="b:%d:%d:%s" % (index, seconds, k))]
            for k in ("calm", "clear", "female")]
    rows.append([InlineKeyboardButton("استخدم صوتي", callback_data="vs:%d:%d" % (index, seconds), style="success")])
    rows.append([InlineKeyboardButton("رجوع", callback_data="i:%d" % index)])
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
    if context.args:
        try:
            inviter = int(str(context.args[0]).strip())
        except ValueError:
            inviter = None
    if inviter:
        bonus = points.invite_bonus(user.id, inviter)
        if bonus:
            log.info("invite bonus: %s point(s) to %s", bonus, inviter)
    points.grant_if_due(user.id)
    catalog = ideas.catalog()
    if not catalog:
        await update.effective_message.reply_text("لا توجد أفكار في مجلد content/ideas.")
        return
    username = getattr(context.bot, "username", None)
    link = ("https://t.me/%s?start=%d" % (username, user.id)) if username else None
    store.set_pref(user.id, "link", link or "")
    # one live menu on screen: the previous one is deleted, never left orphaned above
    prev = store.get_pref(user.id, "menu_msg", 0)
    if prev:
        await hygiene.drop(context.bot, update.effective_chat.id, prev)
    # the welcome block rides with the photo as its caption, on the first /start only
    balance_text = "غير محدود" if points.is_owner(user.id) else points.word(points.balance(user.id))
    caption = style.welcome_caption(
        balance_text,
        points.word(config.POINTS_DAILY_GRANT),
        link or "",
        points.word(config.POINTS_INVITE_BONUS),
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


async def me_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Balance, daily grant and the invite link live here, so /start stays a clean list."""
    if not await guard(update, context):
        return
    user = update.effective_user
    points.grant_if_due(user.id)
    balance_text = "غير محدود" if points.is_owner(user.id) else points.word(points.balance(user.id))
    link = store.get_pref(user.id, "link", "") or ""
    await update.effective_message.reply_text(
        style.welcome((user.first_name or "صديقي").strip(), balance_text,
                      points.word(config.POINTS_DAILY_GRANT), link, user.id)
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
    store.cancel(active["id"])
    await update.effective_message.reply_text("أُلغي الفيديو %d من الانتظار." % active["id"])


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
        await context.bot.send_message(chat_id=chat, text=style.buy_text(config.OWNER_CONTACT))
        return

    if data == "mint":
        await ack(query)
        if not points.is_owner(query.from_user.id):
            await context.bot.send_message(chat_id=chat, text=style.refusal_owner_only())
            return
        code, value = codes.mint(config.PAID_CODE_POINTS, minted_by=query.from_user.id)
        log.info("minted a paid code from the button")
        await context.bot.send_message(
            chat_id=chat, text=style.paid_code(code, points.word(value), config.PAID_CODE_PRICE),
            reply_markup=codes.copy_keyboard(code))
        return

    if data.startswith("go:"):
        job_id = int(data.split(":")[1])
        job = store.get(job_id)
        if not job or job["status"] != "awaiting":
            await query.edit_message_text("هذا الفيديو ليس بانتظار موافقتك.")
            return
        store.approve(job_id)
        try:
            prep = json.loads(job.get("prep") or "{}")
        except Exception:
            prep = {}
        await hygiene.drop_many(context.bot, chat, prep.get("stills_msgs"))
        if remote.enabled():
            await query.edit_message_text(
                "استلمت الموافقة. الفيلم راح للخادم، ونرسل لك الفيديو هنا ملي يسالي."
            )
        else:
            await query.edit_message_text(
                "بدأ الرندر الكامل. سأحدّث هذه الرسالة كل نصف دقيقة، وسأرسل الفيديو عند الانتهاء."
            )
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
            "عندما تنتهي، عيّر على «تم، اصنع الفيديو»."
            % (idea["title"], seconds, len(lines), len(lines), script_text(lines)),
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("تم، اصنع الفيديو", callback_data="vd:%d" % index)],
                [InlineKeyboardButton("إلغاء", callback_data="vx")],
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
        points.charge(query.from_user.id, seconds)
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
        points.charge(query.from_user.id, seconds)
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
            "وصلت كل الأسطر (%d). عيّر على «تم، اصنع الفيديو» في الرسالة السابقة." % total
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
            "استلمت السطر %d من %d. اكتمل التسجيل، عيّر على «تم، اصنع الفيديو»."
            % (count, total)
        )



async def on_group(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """The bot works out its own group from the update; nobody types a chat id."""
    chat = update.effective_chat
    if not chat or chat.type == "private":
        return
    known = codes.group_id()
    if known != chat.id:
        codes.set_group(chat.id, chat.title)
        log.info("group saved: %s (%s)", chat.id, chat.title)


async def on_my_chat_member(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Being added to (or promoted in) a group is enough to learn the chat id."""
    chat = update.effective_chat
    member = update.my_chat_member
    if not chat or not member:
        return
    status = member.new_chat_member.status if member.new_chat_member else None
    if chat.type != "private" and status in ("member", "administrator"):
        if codes.group_id() != chat.id:
            codes.set_group(chat.id, chat.title)
            log.info("group saved from my_chat_member: %s (%s)", chat.id, chat.title)
        # silent here on purpose: the group only ever receives codes



async def code_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Owner only: mint a single-use code worth points, sold outside the bot."""
    user = update.effective_user
    if not points.is_owner(user.id):
        await update.effective_message.reply_text(style.refusal_owner_only())
        return
    value = config.PAID_CODE_POINTS
    if context.args:
        try:
            value = int(str(context.args[0]).strip())
        except ValueError:
            value = config.PAID_CODE_POINTS
    code, value = codes.mint(value, minted_by=user.id)
    log.info("minted a paid code for %s point(s)", value)
    await update.effective_message.reply_text(
        "رمز مدفوع جديد: %s\nالقيمة: %s\nالسعر المعلن: %s دولاراً\n\n"
        "رسالة جاهزة للمشتري:\n\n"
        "«رمزك: %s\nأرسله لي في الخاص، ويُضاف %s إلى رصيدك. الرمز لمرة واحدة فقط.»"
        % (code, points.word(value), config.PAID_CODE_PRICE, code, points.word(value))
    )


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await guard(update, context):
        return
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
            "عندك فيديوان في الانتظار. انتظر واحداً منهما أو أرسل /cancel."
        )
        return
    job_id = store.enqueue(chat, update.effective_user.id, idea["slug"], int(seconds))
    ahead = store.queued_count() - 1
    extra = (" ويسبقه %d في الانتظار." % ahead) if ahead > 0 else ""
    await update.effective_message.reply_text(
        "تم: «%s» · %d ثانية · رقم الفيديو %d.%s\nسيبدأ الآن."
        % (idea["title"], seconds, job_id, extra)
    )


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

    app.post_init = post_init
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("me", me_cmd))
    app.add_handler(CommandHandler("status", status))
    app.add_handler(CommandHandler("cancel", cancel))
    app.add_handler(CommandHandler("code", code_cmd))
    app.add_handler(CallbackQueryHandler(on_callback))
    app.add_handler(ChatMemberHandler(on_my_chat_member, ChatMemberHandler.MY_CHAT_MEMBER))
    app.add_handler(MessageHandler(filters.ChatType.GROUPS & ~filters.COMMAND, on_group))
    app.add_handler(MessageHandler(filters.VOICE | filters.AUDIO, on_voice))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    log.info("bot up; %s, kit %s", ("whitelist of %d" % len(config.ALLOWED)) if config.ALLOWED else "open to everyone", config.KIT_DIR)
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
