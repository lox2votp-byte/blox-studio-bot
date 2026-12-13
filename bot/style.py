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
SCENE = "🎬"


def welcome_caption(balance_text, grant_text, link, bonus_text):
    """The first /start caption: the same block as /me, but no name and no ID line."""
    return "\n".join([
        "%s أهلاً بك في %s" % (WELCOME, NAME),
        "",
        "%s محاولاتك الحالية: %s" % (BALANCE, balance_text),
        "%s لكل فيلم ثمن بالمحاولات" % FILM,
        "%s المنحة اليومية: %s كل يوم" % (GIFT, grant_text),
        "",
        "%s هل تريد ربح المزيد؟" % IDEA,
        "ادعُ صديقك عبر رابطك الخاص، وعندما يشاهد أول فيلم له، ستحصل على %s مجاناً!" % bonus_text,
        "",
        "%s رابط الدعوة الخاص بك:" % LINK,
        link or "",
    ])


def welcome(name, balance_text, grant_text, link, user_id=None):
    """/me: the name in the greeting as a profile link, and the ID line at the end."""
    import html

    shown = html.escape(name or "صديقي")
    if user_id:
        shown = '<a href="tg://user?id=%s">%s</a>' % (str(user_id), shown)
    return "\n".join([
        "%s أهلاً بك %s في %s" % (WELCOME, shown, NAME),
        "",
        "🫵 محاولاتك الحالية: %s" % balance_text,
        "%s لكل فيلم ثمن بالمحاولات" % FILM,
        "%s المنحة اليومية: %s كل يوم" % (GIFT, grant_text),
        "",
        "%s هل تريد ربح المزيد؟" % IDEA,
        "ادعُ صديقك عبر رابطك الخاص، وعندما يشاهد أول فيلم له، ستحصل على 5 محاولات مجاناً!",
        "",
        "%s رابط الدعوة الخاص بك:" % LINK,
        link or "",
    ])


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
    return "\n".join([
        "كـود %d مـحـاولات مـجـانـا @%s" % (int(value), username),
        "• الكود : %s" % code,
        "• اذهـب الـى بـوت تـصـمـيـم",
        "• اضـغـط اسـتـخـدام كـود يـتـم شـحـن مـحـاولات",
        "• مدة كود %s" % validity(minutes),
        "",
        "<blockquote>#شـارك رابـط الدعـوة لاصـدقـائـك لـكـل شـخـص يـقـوم بـالدخـول "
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
        "%s الرندر يمشي على خادم GitHub" % (WAIT),
        "%s الوقت المتوقع: نحو %d دقيقة" % (WAIT, int(minutes)),
        "%s نرسل الفيلم هنا ملي يسالي" % (DONE),
    ])


def remote_timeout():
    return "%s ما وصلنيش جواب من خادم الرندر\n%s جرّب مرة أخرى" % (WARN, WAIT)


def remote_failed(error):
    lines = ["%s لم يكتمل الفيديو على الخادم" % (WARN)]
    if error:
        lines.append(str(error)[:300])
    lines.append("%s جرّب مرة أخرى" % (WAIT))
    return "\n".join(lines)


def refusal_owner_only():
    return "%s هذا الزر لصاحب البوت فقط" % WARN


def code_limit(limit):
    return "\n".join([
        "%s وصلت حدّ الأكواد السريعة اليوم: %d" % (WARN, limit),
        "%s يعود الحدّ غداً" % (GIFT),
    ])
