"""One house style for every message the bot sends.

One emoji per line, the same emoji for the same meaning everywhere, short lines.
"""
NAME = "BLOX STUDIO"
WELCOME = "✨"
BALANCE = "💰"
FILM = "🎥"
GIFT = "🎁"
LINK = "🔗"
WAIT = "⏳"
DONE = "✅"
WARN = "⚠️"
IDEA = "🔥"
VOICE = "🎙"
POINTS = "🪙"
GROUP = "📣"
ID = "🆔"
RULE = "📜"
GLOBE = "🌐"
KEY = "🔑"
SCENE = "🎬"


def _site_block(site):
    """The site's address, label then link, or nothing at all: never a label without one."""
    site = (site or "").strip()
    return ["%s موقعنا" % GLOBE, site] if site else []


def _activation_block(username):
    """Where an account is activated: the handle as a link, or no line at all."""
    handle = (username or "").strip().lstrip("@")
    return ["%s تفعيل الحساب يتم عند بوت التفعيل:" % KEY, "https://t.me/%s" % handle] if handle else []


def _invite_block(link):
    link = (link or "").strip()
    return ["%s رابط الدعوة الخاص بك:" % LINK, link] if link else []


def welcome_caption(balance_text, grant_text, link, bonus_text, site="", activation=""):
    """The first /start caption: the same block as /me, but no name and no ID line."""
    lines = ["%s أهلاً بك في %s" % (WELCOME, NAME), ""]
    site_lines = _site_block(site)
    if site_lines:
        lines += site_lines + [""]
    activation_lines = _activation_block(activation)
    if activation_lines:
        lines += activation_lines + [""]
    lines += [
        "%s محاولاتك الحالية: %s" % (BALANCE, balance_text),
        "%s لكل فيلم ثمن بالمحاولات" % FILM,
        "%s المنحة اليومية: %s كل يوم" % (GIFT, grant_text),
        "",
        "%s هل تريد ربح المزيد؟" % IDEA,
        "ادعُ صديقك عبر رابطك الخاص، وعندما يشاهد أول فيلم له، ستحصل على %s مجاناً!" % bonus_text,
    ]
    invite = _invite_block(link)
    if invite:
        lines += [""] + invite
    return "\n".join(lines)


def welcome(name, balance_text, grant_text, link, user_id=None, bonus_text=None, site="",
            activation=""):
    """/me: the name in the greeting as a profile link, and the ID line at the end."""
    import html

    shown = html.escape(name or "صديقي")
    if user_id:
        shown = '<a href="tg://user?id=%s">%s</a>' % (str(user_id), shown)
    bonus_text = bonus_text or "5 محاولات"
    lines = ["%s أهلاً بك %s في %s" % (WELCOME, shown, NAME), ""]
    site_lines = _site_block(site)
    if site_lines:
        lines += site_lines + [""]
    activation_lines = _activation_block(activation)
    if activation_lines:
        lines += activation_lines + [""]
    lines += [
        "%s محاولاتك الحالية: %s" % (BALANCE, balance_text),
        "%s لكل فيلم ثمن بالمحاولات" % FILM,
        "%s المنحة اليومية: %s كل يوم" % (GIFT, grant_text),
        "",
        "%s هل تريد ربح المزيد؟" % IDEA,
        "ادعُ صديقك عبر رابطك الخاص، وعندما يشاهد أول فيلم له، ستحصل على %s مجاناً!" % bonus_text,
    ]
    invite = _invite_block(link)
    if invite:
        lines += [""] + invite
    return "\n".join(lines)


def idea_list(page, total):
    return "%s هذه الأفكار (%d من %d). اختر واحدة:" % (FILM, page, total)


def idea_detail(n, title, place, rule, happens):
    return "\n".join([
        "%s %d · %s" % (FILM, n, title),
        "%s المكان: %s" % (IDEA, place),
        "%s القاعدة: %s" % (RULE, rule),
        "%s ما يحدث: %s" % (SCENE, happens),
        "",
        "%s كم ثانية؟" % (WAIT),
    ])


def voice_caption(intro, label, i, total):
    return "\n".join([
        "%s %s" % (VOICE, intro),
        "",
        "%s %s" % (POINTS, label),
        "%s الصوت %d من %d" % (WAIT, i, total),
    ])


def stills_gate(wait, frames):
    return "\n".join([
        "%s هذه لقطات من الفيلم قبل الرندر الكامل، وتحت كل لقطة سطرها." % (FILM),
        "الرندر يستهلك محاولة واحدة عند البدء.",
        "%s الرندر الكامل: نحو %s (%d إطاراً)." % (WAIT, wait, frames),
        "",
        "%s نكمل؟" % (DONE),
    ])


def progress(percent, stage, eta=None):
    bar_len = 12
    filled = max(0, min(bar_len, int(round(bar_len * percent / 100.0))))
    bar = "█" * filled + "░" * (bar_len - filled)
    lines = ["%s %s %d%%" % (WAIT, bar, int(percent)), "%s %s" % (FILM, stage)]
    if eta:
        lines.append("%s الباقي: نحو %s" % (WAIT, eta))
    return "\n".join(lines)


def delivery(title, description, hashtags, seconds):
    return "\n".join([
        "%s %s" % (DONE, title),
        "",
        "%s %s" % (FILM, description),
        "%s %d ثانية" % (WAIT, int(round(seconds))),
        "",
        hashtags,
    ])


def refusal_points(cost, have, missing, when):
    return "\n".join([
        "%s هذا الفيلم يحتاج %s" % (WARN, cost),
        "%s رصيدك: %s" % (BALANCE, have),
        "%s ينقصك: %s" % (POINTS, missing),
        "%s المنحة القادمة: %s" % (GIFT, when),
    ])


def refusal_daily(cap):
    return "%s وصلت حدّ اليوم: %d فيلم\n%s يعود الحدّ غداً" % (WARN, cap, GIFT)


def refusal_queue(queued, wait):
    return "\n".join([
        "%s الطابور ممتلئ الآن (%d فيلم)" % (WARN, queued),
        "%s الوقت المتوقع: نحو %s" % (WAIT, wait),
        "%s جرّب بعد قليل" % (DONE),
    ])


def refusal_busy(idea):
    return "\n".join([
        "%s لديك فيلم في الانتظار: %s" % (WARN, idea),
        "%s انتظر انتهاءه أو أرسل /cancel" % (WAIT),
    ])


def refusal_group():
    return "%s هذا البوت لأعضاء المجموعة\n%s انضم أولاً ثم أرسل /start" % (WARN, LINK)


def refusal_member_check():
    return "\n".join([
        "%s لا أستطيع التحقّق من عضويتك الآن" % (WARN),
        "%s البوت ليس مشرفاً في المجموعة" % (IDEA),
    ])


def validity(minutes):
    """30 seconds reads as seconds; never print «0 دقائق»."""
    seconds = int(round(float(minutes) * 60))
    if seconds < 60:
        return "%d ثانية" % seconds
    m = int(round(seconds / 60.0))
    if m == 1:
        return "دقيقة واحدة"
    if m == 2:
        return "دقيقتان"
    if 3 <= m <= 10:
        return "%d دقائق" % m
    return "%d دقيقة" % m


def code_announce(code, minutes, value, username="BloxStudioBot"):
    """His wording, HTML so the invite line reads as a quote, live code and lifetime."""
    # «1 محاولات» is wrong Arabic: the count goes through the same agreement as everywhere
    count = "%d مـحـاولات" % int(value) if 3 <= int(value) <= 10 else None
    if count is None:
        count = {1: "مـحـاولة واحـدة", 2: "مـحـاولتـان"}.get(int(value)) or ("%d مـحـاولة" % int(value))
    return "\n".join([
        "كـود %s مـجـانـا @%s" % (count, username),
        "• الكود : %s" % code,
        "• اذهـب الـى بـوت",
        "• اضـغـط اسـتـبـدال الـكـود يـتـم شـحـن مـحـاولات",
        "• صالح لمدة %s" % validity(minutes),
        "<blockquote>👇 #شـارك رابـط الدعـوة لاصـدقـائـك لـكـل شـخـص يـقـوم بـالدخـول "
        "سـتـحـصـل عـلـى مـحـاولات مـجـانـاً ❤️</blockquote>",
    ])


def code_ok(points_text, balance_text):
    return "\n".join([
        "%s تمّت الإضافة" % (DONE),
        "%s أضفت: %s" % (POINTS, points_text),
        "%s رصيدك: %s" % (BALANCE, balance_text),
    ])


def code_used():
    return "%s هذا الرمز مستخدم منك من قبل\n%s كل رمز مرة واحدة لكل شخص" % (WARN, WAIT)


def code_expired():
    return "%s انتهت صلاحية هذا الرمز\n%s الرمز الجديد في المجموعة" % (WARN, WAIT)


def code_full():
    return "%s سبقك آخرون إلى هذا الرمز\n%s اكتمل عدد الفائزين" % (WARN, WAIT)


def code_unknown():
    return "%s لا أعرف هذا الرمز\n%s تأكد من الحروف، أو انتظر الرمز القادم" % (WARN, WAIT)


def paid_code(code, value_text, price):
    return "\n".join([
        "%s رمز مدفوع جديد: %s" % (POINTS, code),
        "%s القيمة: %s" % (GIFT, value_text),
        "%s السعر: %s دولاراً" % (BALANCE, price),
        "",
        "%s رسالة جاهزة للمشتري:" % (LINK),
        "«رمزك: %s" % code,
        "أرسله لي في الخاص، ويُضاف %s إلى رصيدك." % value_text,
        "الرمز لمرة واحدة فقط.»",
    ])


def identity(user_id, name=None):
    """«🆔 name · id», with the name as a profile link like the greeting."""
    import html

    if not name:
        return "%s %s" % (ID, user_id)
    shown = '<a href="tg://user?id=%s">%s</a>' % (str(user_id), html.escape(name))
    return "%s %s · %s" % (ID, shown, user_id)


def balance_line(balance_text):
    return "%s رصيدك: %s" % (BALANCE, balance_text)


def delivered_note(balance_text):
    return "%s انتهى الفيلم\n%s رصيدك: %s" % (DONE, BALANCE, balance_text)


def buy_text(contact):
    lines = [
        "%s شراء محاولات" % POINTS,
        "",
        "%s 100 محاولة مقابل 6 دولار" % GIFT,
        "%s الفيلم القصير يكلّف محاولة إلى 3 محاولات" % FILM,
        "",
        "%s الدفع خارج البوت" % LINK,
    ]
    if contact:
        lines.append("راسل صاحب البوت: %s" % contact)
    else:
        lines.append("اطلب الرمز من صاحب البوت في المجموعة.")
    lines.append("%s بعد الدفع يصلك رمز من خمسة حروف، ترسله لي هنا." % DONE)
    return "\n".join(lines)


def remote_wait(minutes):
    return "\n".join([
        "%s الرندر يعمل على خادم GitHub" % (WAIT),
        "%s الوقت المتوقع: نحو %d دقيقة" % (WAIT, int(minutes)),
        "%s نرسل الفيلم هنا عند الانتهاء" % (DONE),
    ])


def remote_timeout():
    return "%s لم يصل جواب من خادم الرندر\n%s جرّب مرة أخرى" % (WARN, WAIT)


def remote_failed(error, refunded=""):
    lines = ["%s لم يكتمل الفيديو على الخادم" % (WARN)]
    if error:
        lines.append(str(error)[:300])
    if refunded:
        lines.append("%s أعدنا إليك: %s" % (POINTS, refunded))
    lines.append("%s جرّب مرة أخرى" % (WAIT))
    return "\n".join(lines)


def remote_no_result(conclusion, run_url=""):
    """The run ended without writing a state file: say so, and how to see the run."""
    lines = [
        "%s انتهى الخادم بلا تأكيد (%s)" % (WARN, conclusion or "?"),
        "%s إن وصلك الفيلم، فلا شيء عليك" % (DONE),
        "%s وإن لم يصلك، أعد المحاولة" % (WAIT),
    ]
    if run_url:
        lines.append("%s %s" % (LINK, run_url))
    return "\n".join(lines)


def crash():
    return "⚠️ حدث خطأ غير متوقع\n⏳ جرّب مرة أخرى، وإلا أرسل /start"


def refusal_owner_only():
    return "%s هذا الزر لصاحب البوت فقط" % WARN


def code_limit(limit):
    return "\n".join([
        "%s وصلت حدّ الأكواد السريعة اليوم: %d" % (WARN, limit),
        "%s يعود الحدّ غداً" % (GIFT),
    ])


def web_share_number():
    """The site sent this person here: one tap proves the number is theirs."""
    return "\n".join([
        "%s للدخول إلى الموقع، يلزم التأكد من رقمك" % LINK,
        "%s اضغط الزر أدناه «شارك رقمي»" % DONE,
        "%s يرسل تيليكرام الرقم دون أن تكتبه" % WAIT,
    ])


def web_contact_ok(masked):
    return "\n".join([
        "%s تم ربط الرقم %s" % (DONE, masked),
        "%s عُد إلى الموقع وأكمل الدخول" % LINK,
        "%s سيصلك الكود هنا في تيليكرام" % WAIT,
    ])


def web_contact_other():
    return "\n".join([
        "%s هذا الرقم ليس رقمك" % WARN,
        "%s شارك رقم حسابك أنت" % WAIT,
    ])


def web_contact_bad():
    return "\n".join([
        "%s تعذّرت قراءة الرقم" % WARN,
        "%s أعد المحاولة من الموقع، وشارك الرقم دون تغييره" % WAIT,
    ])


def web_contact_mismatch():
    return "\n".join([
        "%s الرقم الذي شاركته ليس هو الذي كتبته في الموقع" % WARN,
        "%s عُد إلى الموقع واكتب الرقم نفسه، أو ابدأ من جديد" % LINK,
    ])


LOCK_ICON = "🔒"


def gate(count):
    """The forced-join line: short, and the buttons underneath do the work.

    It never names the chats: however many there are, the buttons carry their names.
    """
    return "\n".join([
        "%s خطوة واحدة قبل الاستخدام" % LOCK_ICON,
        "%s انضم إلى كل المحادثات المطلوبة من الأزرار تحت" % LINK,
        "%s ثم اضغط «تحققت»" % DONE,
    ])


def gate_ok():
    return "✅ تم التحقق. نبدأ."


def gate_retry():
    return "⚠️ لم أستطع التحقق الآن. حاول بعد قليل."
