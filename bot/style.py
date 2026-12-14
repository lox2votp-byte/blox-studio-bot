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
# the first /start block: the shape he asked for, kept as constants so the caption and any
# future message cannot drift apart
WELCOME_HEAD = "❍ 𝐖𝐄𝐋𝐂𝐎𝐌𝐄 𝐓𝐎 𝐁𝐋𝐎𝐗 𝐒𝐓𝐔𝐃𝐈𝐎 ❍"
WELCOME_TAGLINE = "🎬 فكرة واحدة • مدّة تختارها • فيلم عمودي جاهز للنشر"
WELCOME_RULE = "─" * 20
WELCOME_PICK = "اخـتـر مـن الـزر الاسـفـل ⬇️"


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
    """The first /start caption: his header block, then only the lines that carry a rule.

    The header, the tagline and the closing pick line are the shape he asked for. Between
    them sit the lines that are not decoration: where the account is activated, the
    balance, what a film costs, the daily grant, and the invite link with the one line
    that says what it is for. No owner line, and no name of another bot beyond the
    activation handle that the activation itself needs.
    """
    lines = [WELCOME_HEAD, "", WELCOME_TAGLINE, ""]
    activation_lines = _activation_block(activation)
    if activation_lines:
        lines += activation_lines + [""]
    lines += [
        "%s محاولاتك الحالية: %s" % (BALANCE, balance_text),
        "%s لكل فيلم ثمن بالمحاولات" % FILM,
        "%s المنحة اليومية: %s كل يوم" % (GIFT, grant_text),
    ]
    invite = _invite_block(link)
    if invite:
        lines += [
            "",
            "%s هل تريد ربح المزيد؟" % IDEA,
            "ادعُ صديقك عبر رابطك الخاص، وعندما يشاهد أول فيلم له، ستحصل على %s مجاناً!" % bonus_text,
        ] + invite
    site_lines = _site_block(site)
    if site_lines:
        lines += [""] + site_lines
    lines += ["", WELCOME_RULE, WELCOME_PICK]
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


def code_announce(codes, minutes, value=1, username="BloxStudioBot"):
    """The giveaway message: what the code gives, once, and where to redeem it.

    Takes one code or several. Several are several one-attempt codes in one message,
    never one code shared between people: the line says how many there are and that
    each one is for one person.
    """
    codes = [codes] if isinstance(codes, str) else list(codes or [])
    # «1 محاولات» is wrong Arabic: the count goes through the same agreement as everywhere
    count = "%d مـحـاولات" % int(value) if 3 <= int(value) <= 10 else None
    if count is None:
        count = {1: "مـحـاولة واحـدة", 2: "مـحـاولتـان"}.get(int(value)) or ("%d مـحـاولة" % int(value))
    headline = "كـود مـجـانـا @%s" % username
    if len(codes) > 1:
        headline = "كـود مـجـانـا @%s · %d رموز" % (username, len(codes))
    lines = [headline]
    for code in codes:
        lines.append("• الكود : %s" % code)
    if len(codes) > 1:
        lines.append("• كـل رمـز يـعـطـي %s، ولـشـخـص واحـد" % count)
    else:
        lines.append("• هـذا الـرمـز يـعـطـي %s" % count)
    lines += [
        "• يُـسـتـخـدم مـرة واحـدة فـقـط",
        "• اذهـب الـى بـوت",
        "• اضـغـط اسـتـبـدال الـكـود يـتـم شـحـن مـحـاولات",
        "• صالح لمدة %s" % validity(minutes),
        "<blockquote>👇 #شـارك رابـط الدعـوة لاصـدقـائـك لـكـل شـخـص يـقـوم بـالدخـول "
        "سـتـحـصـل عـلـى مـحـاولات مـجـانـاً ❤️</blockquote>",
    ]
    return "\n".join(lines)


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


# ---- the prices, in one place -------------------------------------------------------
# His four packages, confirmed by him: 100 = 10, 300 = 30, 500 = 100, 900 = 300 dollars.
# The curve is deliberate (the small packages are the cheapest per point and the big ones
# are not), so nothing may "fix" it, and no per-point comparison is shown anywhere.
# The shop page and the owner's mint buttons both read these constants, so a price change
# is one edit here and the two can never drift apart again.
SHOP_PRICE_100 = 10
SHOP_PRICE_300 = 30
SHOP_PRICE_500 = 100
SHOP_PRICE_900 = 300

# the shop: all four packages, in the order the page shows them
SHOP_TIERS = ((100, SHOP_PRICE_100), (300, SHOP_PRICE_300),
              (500, SHOP_PRICE_500), (900, SHOP_PRICE_900))
# the owner's mint buttons: the same three big tiers at the same prices. 300 is not a
# mint button, so it is deliberately not in this row.
CODE_TIERS = ((100, SHOP_PRICE_100), (500, SHOP_PRICE_500), (900, SHOP_PRICE_900))
# what one point buys: the film length that costs exactly one point
FILM_SECONDS = 20


def films_text(points):
    """What a number of points buys, in films: one point, one 20-second film."""
    return "%d فيلم من %d ثانية" % (int(points), FILM_SECONDS)


def mint_menu():
    """The owner's three values. Nothing is made until he picks one."""
    return "\n".join([
        "%s إنشاء رمز" % (POINTS,),
        "",
        "%s اختر القيمة، ويصدر رمز واحد لمرة واحدة." % (GIFT,),
        "%s الدفع خارج البوت، وأنت تسلّم الرمز." % (LINK,),
    ])


def code_body(code, value_text, films_line):
    """The facts of one code: the code itself, what it is worth, and how to use it once.

    One wording for the group post and for the DM he gets, so the two can never
    disagree about a code. Nothing here says a code was sold: he can mint one long
    before anyone pays for it.
    """
    return "\n".join([
        "<code>%s</code>" % code,
        "",
        "%s هذا الرمز يعطي %s، أي %s" % (GIFT, value_text, films_line),
        "%s يُستخدم مرة واحدة فقط" % KEY,
        "%s أرسله إلى البوت في تيليكرام، الأمر:" % RULE,
        "/code",
    ])


def code_share(code, value_text, films_line, site=""):
    """The whole message for whoever gets the code: the same words as the group."""
    lines = ["%s رمز جديد" % POINTS, "", code_body(code, value_text, films_line), "", NAME]
    if site:
        lines += ["", site]
    return "\n".join(lines)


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


def price_text(price):
    """A package price as it reads on a phone: 10 دولار."""
    return "%d دولار" % int(price)


def charge_text():
    """His own wording for charging a package, with the four tiers and their prices.

    One message, emoji where he put them, prices from SHOP_TIERS so the bot and the shop
    page can never disagree.
    """
    lines = [
        "أهلاً بك في %s 👋✨" % NAME,
        "",
        "يسعدنا خدمتك ❤️",
        "",
        "💎 لشحن الباقة، المرجو اختيار الباقة:",
        "",
    ]
    marks = ("⭐", "🔥", "👑", "💎")
    for mark, (value, price) in zip(marks, SHOP_TIERS):
        lines.append("%s %d نقطة = %s" % (mark, value, price_text(price)))
    lines += [
        "",
        "📩 اختر الباقة المناسبة لك،",
        "وسيتم التواصل معك لإتمام الشحن في أسرع وقت ⚡",
    ]
    return "\n".join(lines)


def contact_message(value=None, price=None):
    """The message that opens already written, naming the package when one is known.

    His words, line for line: the second line carries the package's points and price next
    to the 💎, so he knows what the person wants before they type anything.
    """
    if value is None:
        want = "أريد شحن الباقة 💎"
    else:
        want = "أريد شحن الباقة 💎 %d نقطة · %s" % (int(value), price_text(price))
    return "\n".join([
        "👋 أهلاً وسهلاً",
        "",
        want,
        "ممكن تفاصيل الشحن من فضلك؟",
        "",
        "شكراً لك ❤️",
    ])


def remote_wait(minutes):
    return "\n".join([
        "%s الرندر يعمل على خادم GitHub" % (WAIT),
        "%s الوقت المتوقع: نحو %d دقيقة" % (WAIT, int(minutes)),
        "%s نرسل الفيلم هنا عند الانتهاء" % (DONE),
    ])


def remote_timeout():
    return "%s لم يصل جواب من خادم الرندر\n%s جرّب مرة أخرى" % (WARN, WAIT)


def remote_late(minutes):
    """The clock passed and the runner did not: say plainly that it is still drawing.

    A person reads one line in his own language: nothing was lost, no attempt was
    taken, and the film is still coming. The bot keeps listening for it, so this line
    is never the last word on a film that is still alive.
    """
    return "\n".join([
        "%s الرندر مازال يعمل على خادم GitHub" % (WAIT),
        "%s مرّت %d دقيقة، والفيلم مازال يُرسم" % (WAIT, int(minutes)),
        "%s نرسل الفيلم هنا عند الانتهاء، ولم تُخصم أي محاولة" % (DONE),
    ])


def film_failed(returned=""):
    """The one failure line a person sees: his language, no internal reason.

    An operator's reason ("cancelled: old engine, would fail the gate") is for the log. A
    person reads what happened to their attempt and what they can do, nothing else.
    """
    lines = ["%s لم يكتمل الفيلم في الرندر" % (WARN)]
    if returned:
        lines.append("%s أعدنا إليك: %s" % (POINTS, returned))
    lines.append("%s جرّب مرة أخرى" % (WAIT))
    return "\n".join(lines)


def remote_failed(error="", refunded=""):
    """Kept for callers that hold an internal reason: it is logged, never printed."""
    return film_failed(refunded)


def remote_no_result(conclusion="", run_url=""):
    """The run ended without writing a state file: say so, and how to see the run.

    `conclusion` is the runner's own word for how it ended ("cancelled", "failure") and it
    stays in the log; the person reads Arabic only.
    """
    lines = [
        "%s انتهى الخادم بلا نتيجة" % (WARN),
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
