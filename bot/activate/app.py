"""The activation bot: it is what issues the account.

The person opens the bot, sends their full name, and answers a captcha built from a
real photo of an animal: four names, exactly one right. On the right answer the bot
hands out a username and a password behind a «معلومات الحساب» button, and those two
values are the login on the site. A second button changes the password later.

Photos: Wikimedia Commons, resized to 640 px, licences and authors in
`animals/CREDITS.md`. They are bundled, so the bot needs no network for them.
"""
import logging
import random
import secrets
import time
from pathlib import Path

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from ..webapp import auth, db, settings

log = logging.getLogger(__name__)

BRAND = "BLOX STUDIO"


def style_name():
    return BRAND

PHOTOS = Path(__file__).resolve().parent / "animals"

# key, the name on the button, the photo
ANIMALS = [
    ("feel", "فيل", "feel.jpg"),
    ("asad", "أسد", "asad.jpg"),
    ("qit", "قط", "qit.jpg"),
    ("hisan", "حصان", "hisan.jpg"),
    ("thuban", "ثعبان", "thuban.jpg"),
    ("nasr", "نسر", "nasr.jpg"),
    ("samaka", "سمكة", "samaka.jpg"),
    ("sulahfah", "سلحفاة", "sulahfah.jpg"),
    ("jamal", "جمل", "jamal.jpg"),
    ("aqrab", "عقرب", "aqrab.jpg"),
    ("nahla", "نحلة", "nahla.jpg"),
    ("ghazal", "غزال", "ghazal.jpg"),
    ("qird", "قرد", "qird.jpg"),
    ("timsah", "تمساح", "timsah.jpg"),
    ("namir", "نمر", "namir.jpg"),
    ("zarafa", "زرافة", "zarafa.jpg"),
    ("dib", "دب", "dib.jpg"),
    ("thalab", "ثعلب", "thalab.jpg"),
    ("arnab", "أرنب", "arnab.jpg"),
    ("dalfin", "دلفين", "dalfin.jpg"),
    ("bumah", "بومة", "bumah.jpg"),
    ("difda", "ضفدع", "difda.jpg"),
    ("kharuf", "خروف", "kharuf.jpg"),
    ("baqara", "بقرة", "baqara.jpg"),
]
# six names, one of them right: a guess wins one time in six, and the wrong-try limit
# then costs a fresh picture, so guessing is not a way through
OPTIONS = 6
BY_KEY = {a[0]: a for a in ANIMALS}


def _captcha_markup(options):
    rows, row = [], []
    for animal in options:
        row.append(InlineKeyboardButton(animal[1], callback_data="cap:%s" % animal[0]))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    return InlineKeyboardMarkup(rows)


RESTART = ("انتهت هذه الجلسة. أرسل /start الآن، و سيصلك زر البدء من جديد فورًا، "
           "و تكمل من هناك.")
NO_ACCOUNT = "الحساب غير موجود. أرسل /start لتبدأ من جديد، و سيصلك زر البدء فورًا."


async def _edit(query, text, **kw):
    """Edit the screen in place, and always leave the person with an answer.

    Tapping a button whose screen already says exactly this is not an error: Telegram
    answers BadRequest «Message is not modified», the screen is right already, so nothing
    is done and nothing is logged as a failure. Any other refusal falls back to a fresh
    message, so a button never looks dead.
    """
    try:
        await query.edit_message_text(text, **kw)
        return True
    except Exception as exc:
        if "not modified" in str(exc).lower():
            return True
        log.info("edit refused (%s); answering with a new message", type(exc).__name__)
    try:
        await query.message.reply_text(text, **kw)
        return True
    except Exception:
        log.warning("could not answer the button at all", exc_info=True)
    return False


async def _edit_caption(query, text, **kw):
    """The same for a photo caption."""
    try:
        await query.edit_message_caption(text, **kw)
        return True
    except Exception as exc:
        if "not modified" in str(exc).lower():
            return True
        log.info("caption edit refused (%s); answering with a new message", type(exc).__name__)
    try:
        await query.message.reply_text(text, **kw)
        return True
    except Exception:
        log.warning("could not answer the button at all", exc_info=True)
    return False


def _account_buttons(token, forgot=False):
    rows = [
        [InlineKeyboardButton("معلومات الحساب", callback_data="creds:%s" % token, style="success")],
        [InlineKeyboardButton("تغيير كلمة المرور", callback_data="pw:%s" % token, style="primary")],
    ]
    if forgot:
        rows.append([InlineKeyboardButton("نسيت كلمة المرور",
                                          callback_data="forgot:%s" % token)])
    rows.append([InlineKeyboardButton("حذف الحساب", callback_data="del:%s" % token,
                                      style="danger")])
    return InlineKeyboardMarkup(rows)


def _creds_text(row, account=None):
    username = row.get("username") or (account or {}).get("username") or ""
    password = row.get("password")
    lines = ["🔑 معلومات الحساب", "", "اسم المستخدم:", "`%s`" % username]
    if password:
        lines += ["كلمة السر:", "`%s`" % password, "", "ادخل بهما في الموقع."]
    else:
        lines += ["", "كلمة السر لا تُعرض من هنا. إن نسيتها، اضغط «نسيت كلمة المرور» "
                      "لتصدر لك واحدة جديدة، ثم ادخل بها في الموقع."]
    lines += [
        "",
        "يمكنك تغيير كلمة السر من الزر أدناه أو من صفحة الحساب.",
        "",
        "لا تشارك هذه البيانات مع أحد.",
    ]
    return "\n".join(lines)


_DIACRITICS = dict.fromkeys(range(0x064B, 0x0653))


def _same_name(given, stored):
    """Arabic-tolerant compare: harakat, tatweel, alef and ta-marbuta forms, spacing."""
    def key(value):
        value = (value or "").strip().lower().replace("\u0640", "")
        value = value.translate(_DIACRITICS)
        for src, dst in (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ٱ", "ا"),
                         ("ى", "ي"), ("ة", "ه")):
            value = value.replace(src, dst)
        return " ".join(value.split())

    wanted = key(stored)
    return bool(wanted) and key(given) == wanted


def _mine(row, chat_id):
    """A button only works in the chat it was issued to."""
    owner = row.get("tg_id") if row else None
    return not owner or str(owner) == str(chat_id)


async def _ask_name(bot, chat_id, token):
    db.activation_set(token, tg_id=str(chat_id), step="name")
    await bot.send_message(chat_id=chat_id,
                           text="✍️ أرسل اسمك الكامل في رسالة واحدة، و نكمل.")


async def _send_captcha(bot, chat_id, token, note="", reset_tries=False):
    row = db.activation(token)
    if not row:
        await bot.send_message(chat_id=chat_id, text=RESTART)
        return
    if row.get("locked_until") and row["locked_until"] > time.time():
        left = int((row["locked_until"] - time.time()) / 60) + 1
        await bot.send_message(chat_id=chat_id,
                               text="⏳ توقف مؤقت بعد محاولات كثيرة.\nارجع بعد %d دقيقة." % left)
        return
    if db.events_count("captcha", str(chat_id), 600) >= 40:
        await bot.send_message(chat_id=chat_id,
                               text="⏳ محاولات كثيرة في وقت قصير.\nارجع بعد عشر دقائق.")
        return
    options = random.sample(ANIMALS, min(OPTIONS, len(ANIMALS)))
    correct = random.choice(options)
    # never the same animal twice in a row for the same person: a repeat reads as a bug
    previous = (row or {}).get("animal")
    for _ in range(4):
        if correct[0] != previous:
            break
        options = random.sample(ANIMALS, min(OPTIONS, len(ANIMALS)))
        correct = random.choice(options)
    if reset_tries:
        db.activation_set(token, animal=correct[0], tries=0, step="captcha")
    else:
        db.activation_set(token, animal=correct[0], step="captcha")
    caption = "\n".join(filter(None, [
        note,
        "🐾 أي حيوان في الصورة؟",
        "",
        "اختر الاسم الصحيح من الأزرار.",
    ]))
    photo = PHOTOS / correct[2]
    with open(photo, "rb") as fh:
        await bot.send_photo(chat_id=chat_id, photo=fh, caption=caption,
                             reply_markup=_captcha_markup(options))
    db.event_add("captcha", str(chat_id))
    log.info("activation %s: captcha round (%s)", token[:6], correct[0])


async def on_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    if chat.type != "private":
        return
    chat_id = chat.id
    user = update.effective_user

    existing = db.account_by_tg(chat_id)
    if existing:
        # never a dead end: the account panel is built from the account itself, so it
        # exists even when the activation row is gone or came from an older build
        row = db.activation_panel(existing, chat_id)
        await update.effective_message.reply_text(
            "لديك حساب بالفعل.\n\n"
            "«معلومات الحساب» يعرض اسم المستخدم و كلمة السر، و «تغيير كلمة المرور» يغيّرها، "
            "و «نسيت كلمة المرور» يصدر لك واحدة جديدة إن نسيتها.",
            reply_markup=_account_buttons(row["token"], forgot=True))
        return

    if db.events_count("actstart", str(chat_id), 3600) >= 5:
        await update.effective_message.reply_text("⏳ محاولات كثيرة. ارجع بعد ساعة.")
        return
    db.event_add("actstart", str(chat_id))

    token = secrets.token_urlsafe(12)
    db.activation_new(token, "pending", settings.ACTIVATION_TOKEN_MINUTES * 60)
    db.activation_set(token, tg_id=str(chat_id), tg_name=(user.full_name if user else "") or "")
    await update.effective_message.reply_text(
        "أهلًا بك في بوت التفعيل.\n\nسؤالان فقط: اسمك، ثم صورة حيوان. بعدها يعطيك البوت "
        "اسم المستخدم و كلمة السر للدخول إلى الموقع.")
    await _ask_name(context.bot, chat_id, token)


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    text = (update.effective_message.text or "").strip()

    row = db.activation_for_tg(chat_id, steps=("name",))
    if row:
        if len(text) < 3 or len(text) > 60 or not any(ch.isalpha() for ch in text):
            await update.effective_message.reply_text("اكتب اسمك الكامل، من 3 إلى 60 حرفًا.")
            return
        db.activation_set(row["token"], full_name=text, tg_name=text, step="captcha")
        await _send_captcha(context.bot, chat_id, row["token"])
        return

    row = db.activation_for_tg(chat_id, steps=("del_pw",))
    if row:
        account = db.account(row["account"]) or db.account_by_tg(chat_id)
        if not account:
            await update.effective_message.reply_text(NO_ACCOUNT)
            return
        error, removed = auth.delete_account(account, text)
        if not error:
            try:
                from .. import broadcast

                broadcast.account_deleted()
            except Exception:
                log.debug("channel post skipped", exc_info=True)
        if error:
            await update.effective_message.reply_text("❌ %s" % error)
            return
        await update.effective_message.reply_text(
            "✅ تم حذف الحساب.\n\nحُذف الحساب و كل محاولاته و فيديوهاته (%d ملفًا).\n"
            "يمكنك البدء من جديد بالأمر /start." % len(removed))
        return

    row = db.activation_for_tg(chat_id, steps=("reset_name",))
    if row:
        account = db.account(row["account"]) or db.account_by_tg(chat_id)
        if not account:
            await update.effective_message.reply_text(NO_ACCOUNT)
            return
        if str(account.get("tg_id") or "") != str(chat_id):
            # a reset is only for the Telegram account that created the account
            await update.effective_message.reply_text(
                "هذا الحساب غير مربوط بهذا الحساب في تيليجرام، فلا يمكن استرجاع كلمة السر "
                "من هنا.\nتواصل مع صاحب الموقع.")
            return
        if db.events_count("forgot_name", account["user_id"], 900) >= 5:
            await update.effective_message.reply_text(
                "⏳ أسماء خاطئة كثيرة. انتظر ربع ساعة ثم أعد المحاولة.")
            return
        if not _same_name(text, account.get("full_name") or ""):
            db.event_add("forgot_name", account["user_id"])
            await update.effective_message.reply_text(
                "❌ الاسم لا يطابق الاسم المسجل.\nأعد إرساله كما سجلته، أو أرسل /cancel.")
            return
        fresh = auth.make_password()
        auth.set_password(account, fresh)
        db.activation_set(row["token"], step="done", password=fresh,
                          username=row.get("username") or account["username"])
        log.info("activation: password reset for %s", account["user_id"])
        await update.effective_message.reply_text(
            "✅ الاسم مطابق، و أُصدرت كلمة سر جديدة.\n\n"
            "كلمة السر القديمة لم تعد تعمل، و كل الجلسات المفتوحة أُغلقت.\n"
            "كلمة السر الجديدة خلف زر «معلومات الحساب».",
            reply_markup=_account_buttons(row["token"]))
        return

    row = db.activation_for_tg(chat_id, steps=("pw_old", "pw_new"))
    if not row:
        await update.effective_message.reply_text(RESTART)
        return
    account = db.account(row["account"]) or db.account_by_tg(chat_id)
    if not account:
        await update.effective_message.reply_text("الحساب غير موجود. تواصل مع صاحب الموقع.")
        return

    if row.get("step") == "pw_old":
        if db.events_count("pwbot", account["user_id"], 900) >= settings.PASSWORD_ATTEMPTS:
            # keep the step, so every further message gets the same answer instead of a reset
            await update.effective_message.reply_text(
                "⏳ محاولات كثيرة لتغيير كلمة السر. انتظر ربع ساعة ثم اضغط الزر من جديد.")
            return
        if not auth.check_password(text, account["pass_hash"]):
            db.event_add("pwbot", account["user_id"])
            await update.effective_message.reply_text("❌ كلمة السر الحالية غير صحيحة. أعد المحاولة.")
            return
        db.activation_set(row["token"], step="pw_new")
        await update.effective_message.reply_text(
            "✅ صحيحة.\n\nأرسل كلمة السر الجديدة: 8 أحرف على الأقل، مع حرف و رقم.")
        return

    problem = auth.password_problem(text)
    if problem:
        await update.effective_message.reply_text("⚠️ %s" % problem)
        return
    if auth.check_password(text, account["pass_hash"]):
        await update.effective_message.reply_text("هذه هي كلمة السر الحالية. أرسل واحدة جديدة.")
        return
    auth.set_password(account, text)
    db.activation_set(row["token"], step="done")
    strength = ["ضعيفة", "مقبولة", "جيدة", "قوية"][max(0, auth.strength(text) - 1)]
    await update.effective_message.reply_text(
        "✅ تم تغيير كلمة السر.\n\nكلمة السر الجديدة:\n`%s`\n\nالقوة: %s\n"
        "كل الجلسات الأخرى أُغلقت، فادخل من جديد في الموقع." % (text, strength),
        parse_mode="Markdown")


async def on_captcha(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    chat_id = update.effective_chat.id
    await query.answer()
    row = db.activation_for_tg(chat_id, steps=("captcha",))
    if not row:
        await _edit_caption(query, RESTART)
        return
    token = row["token"]
    if row.get("locked_until") and row["locked_until"] > time.time():
        await _edit_caption(query, "⏳ توقف مؤقت. ارجع بعد قليل.")
        return
    picked = (query.data or "").split(":", 1)[-1]
    if picked != row.get("animal"):
        tries = db.activation_bump(token, "tries")
        if tries >= settings.CAPTCHA_TRIES:
            rounds = db.activation_bump(token, "rounds")
            if rounds >= settings.CAPTCHA_ROUNDS:
                db.activation_set(token, locked_until=time.time() + settings.CAPTCHA_PAUSE_MINUTES * 60,
                                  rounds=0, tries=0)
                await _edit_caption(query, 
                    "❌ إجابات خاطئة متكررة.\n⏳ توقف مؤقت لمدة %d دقيقة."
                    % settings.CAPTCHA_PAUSE_MINUTES)
                log.warning("activation %s: paused after %d rounds", token[:6], rounds)
                return
            await _edit_caption(query, "❌ ليس هذا. صورة أخرى:")
            await _send_captcha(context.bot, chat_id, token, reset_tries=True)
            return
        await _edit_caption(query, "❌ ليس هذا. جرّب مرة أخرى:")
        await _send_captcha(context.bot, chat_id, token)
        return

    # the captcha is passed: this is where the account is born
    user = update.effective_user
    made = auth.create_account(row.get("full_name") or (user.full_name if user else "") or "صديق",
                               tg_id=chat_id, tg_username=(user.username if user else None))
    db.activation_set(token, step="done", username=made["username"],
                      password=made["password"], account=made["account"]["user_id"])
    username = (made.get("username") or "").strip() or "عضو جديد"
    await _edit_caption(query, 
        "\n".join([
            "🎉 تم إنشاء حسابك بنجاح",
            "👤 اسم المستخدم: %s" % username,
            "🎬 عبر موقع %s" % style_name(),
            "✅ حسابك جاهز الآن",
            "🔒 لا تشارك بيانات حسابك مع أحد.",
            "شكراً لثقتك بنا ❤️",
        ]),
        reply_markup=_account_buttons(token))
    log.info("activation %s: account %s created", token[:6], made["account"]["user_id"])


async def on_creds(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    token = (query.data or "").split(":", 1)[-1]
    row = db.activation(token)
    if not row or not _mine(row, update.effective_chat.id):
        await _edit(query, RESTART)
        return
    account = db.account(row["account"]) or db.account_by_tg(update.effective_chat.id)
    if not account:
        await _edit(query, NO_ACCOUNT)
        return
    await _edit(query, 
        _creds_text(row, account), parse_mode="Markdown",
        reply_markup=_account_buttons(token, forgot=not row.get("password")))


async def on_password(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    token = (query.data or "").split(":", 1)[-1]
    row = db.activation(token)
    if not row:
        await _edit(query, RESTART)
        return
    db.activation_set(token, step="pw_old")
    await _edit(query, 
        "🔒 تغيير كلمة المرور\n\nأرسل كلمة السر الحالية أولًا.")


async def on_forgot(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """The way back from «تواصل مع صاحب الموقع»: full name, then a fresh password."""
    query = update.callback_query
    await query.answer()
    chat_id = update.effective_chat.id
    token = (query.data or "").split(":", 1)[-1]
    row = db.activation(token)
    if not row or not _mine(row, chat_id):
        await _edit(query, RESTART)
        return
    account = db.account(row["account"]) or db.account_by_tg(chat_id)
    if not account:
        await _edit(query, NO_ACCOUNT)
        return
    if str(account.get("tg_id") or "") != str(chat_id):
        await _edit(query, 
            "🔒 استرجاع كلمة السر\n\nهذا الحساب غير مربوط بهذا الحساب في تيليجرام، "
            "فلا يمكن استرجاع كلمة السر من هنا.")
        return
    if db.events_count("forgot", str(chat_id), 3600) >= 3:
        await _edit(query, "⏳ طلبت الاسترجاع عدة مرات.\nارجع بعد ساعة.")
        return
    db.event_add("forgot", str(chat_id))
    db.activation_set(token, step="reset_name")
    await _edit(query, 
        "🔑 نسيت كلمة المرور\n\n"
        "أرسل الاسم الكامل الذي سجلت به في البوت.\n"
        "إن طابق الاسم، يُصدر البوت كلمة سر جديدة تظهر خلف «معلومات الحساب».\n\n"
        "للإلغاء أرسل /cancel.")


async def on_delete(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Deliberate: the warning, then the current password, then it is gone."""
    query = update.callback_query
    await query.answer()
    token = (query.data or "").split(":", 1)[-1]
    row = db.activation(token)
    if not row:
        await _edit(query, RESTART)
        return
    db.activation_set(token, step="del_pw")
    await _edit(query, 
        "⚠️ حذف الحساب\n\n"
        "هذا الإجراء لا يمكن التراجع عنه: يُحذف الحساب، و كل المحاولات المتبقية، و كل "
        "الفيديوهات و ملفاتها. لا يبقى شيء يمكن استرجاعه.\n\n"
        "للتأكيد أرسل كلمة السر الحالية.\n"
        "للإلغاء أرسل /cancel.")


async def on_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    row = db.activation_for_tg(chat_id, steps=("pw_old", "pw_new", "del_pw", "reset_name"))
    if row:
        db.activation_set(row["token"], step="done")
    await update.effective_message.reply_text("أُلغي. لم يُحذف شيء.")


async def on_error(update, context):
    log.exception("activation bot: handler failed", exc_info=context.error)
    try:
        if update and update.effective_message:
            await update.effective_message.reply_text("⚠️ حدث خطأ غير متوقع. أرسل /start من جديد.")
    except Exception:
        pass


def build():
    token = settings.ACTIVATION_TOKEN
    if not token:
        return None
    app = Application.builder().token(token).build()
    app.add_handler(CommandHandler("start", on_start))
    app.add_handler(CallbackQueryHandler(on_captcha, pattern=r"^cap:"))
    app.add_handler(CallbackQueryHandler(on_creds, pattern=r"^creds:"))
    app.add_handler(CallbackQueryHandler(on_password, pattern=r"^pw:"))
    app.add_handler(CallbackQueryHandler(on_forgot, pattern=r"^forgot:"))
    app.add_handler(CallbackQueryHandler(on_delete, pattern=r"^del:"))
    app.add_handler(CommandHandler("cancel", on_cancel))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    app.add_error_handler(on_error)
    return app
