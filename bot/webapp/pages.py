"""The pages. Plain HTML, no build step, no framework: one file, Arabic, RTL."""
import html
import json
from urllib.parse import quote

from .. import config
from . import settings

NAME = "BLOX STUDIO"


def _version():
    """The project VERSION, for the cache-busting query and /healthz.

    Bumped by the build, so a browser never keeps an old style.css or app.js after a
    deploy that changed them.
    """
    try:
        return (config.ROOT / "VERSION").read_text(encoding="utf-8").strip() or "9"
    except Exception:
        return "9"


VERSION = _version()


def esc(text):
    return html.escape(str(text or ""))


def _head(title):
    return (
        "<!doctype html><html lang=\"ar\" dir=\"rtl\"><head>"
        "<meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1,viewport-fit=cover\">"
        "<meta name=\"theme-color\" content=\"#070a1f\">"
        "<title>%s</title>"
        "<link rel=\"icon\" href=\"/static/favicon.ico\" sizes=\"any\">"
        "<link rel=\"icon\" type=\"image/png\" sizes=\"192x192\" href=\"/static/icon-192.png\">"
        "<link rel=\"apple-touch-icon\" href=\"/static/apple-touch-icon.png\">"
        "<link rel=\"stylesheet\" href=\"/static/style.css?v=%s\">"
        "</head><body><div class=\"wrap\">" % (esc(title), esc(VERSION))
    )


def _brand():
    return (
        "<div class=\"brand\">"
        "<img src=\"/static/logo-96.png\" alt=\"\">"
        "<div><div class=\"wordmark\">%s</div>"
        "<div class=\"sub\">فيديوهات 3D عمودية بالعربية</div></div>"
        "</div>" % NAME
    )


TG_ICON = ("<svg viewBox=\"0 0 24 24\" width=\"20\" height=\"20\" fill=\"currentColor\" "
           "aria-hidden=\"true\"><path d=\"M21.9 4.3 18.6 20c-.2 1-.9 1.3-1.7.8l-4.7-3.5-2.3 2.2"
           "c-.3.3-.5.5-1 .5l.4-4.8 8.7-7.9c.4-.3-.1-.5-.6-.2L6.6 13.3 2 11.9c-1-.3-1-1 .2-1.5"
           "l18.3-7c.8-.3 1.6.2 1.4 1.4z\"/></svg>")
WA_ICON = ("<svg viewBox=\"0 0 24 24\" width=\"20\" height=\"20\" fill=\"currentColor\" "
           "aria-hidden=\"true\"><path d=\"M12 2a10 10 0 0 0-8.6 15L2 22l5.2-1.4A10 10 0 1 0 12 2zm0 18"
           "a8 8 0 0 1-4.1-1.1l-.3-.2-3 .8.8-2.9-.2-.3A8 8 0 1 1 12 20zm4.5-5.8c-.2-.1-1.4-.7-1.6-.8"
           "-.2-.1-.4-.1-.6.1l-.8 1c-.1.2-.3.2-.5.1a6.5 6.5 0 0 1-3.2-2.8c-.1-.2 0-.4.1-.5l.4-.5"
           "c.1-.2.1-.3 0-.5l-.7-1.6c-.2-.4-.4-.4-.6-.4h-.5c-.2 0-.5.1-.7.4-.3.3-.9.9-.9 2.1s.9 2.4 1 2.6"
           "c.1.2 1.7 2.7 4.2 3.7 1.5.6 2.1.7 2.9.6.5-.1 1.4-.6 1.6-1.1.2-.6.2-1 .1-1.1-.1-.2-.2-.2-.4-.3z"
           "\"/></svg>")
EM_ICON = ("<svg viewBox=\"0 0 24 24\" width=\"20\" height=\"20\" fill=\"none\" stroke=\"currentColor\" "
           "stroke-width=\"1.9\" aria-hidden=\"true\"><rect x=\"2.5\" y=\"5\" width=\"19\" height=\"14\" "
           "rx=\"2.5\"/><path d=\"m3 6.5 9 6.5 9-6.5\"/></svg>")


def _mailto(email):
    """The mail link, with a subject that says what the message is about."""
    return "mailto:%s?subject=%s" % (email, quote("شراء محاولات · %s" % NAME, safe=""))


def contact_block(title="هل ترغب في شراء محاولات؟", note=None):
    wa = "".join(ch for ch in settings.CONTACT_WHATSAPP if ch.isdigit())
    note = note or ("الدفع خارج الموقع. تواصل مع صاحب %s، وبعد الدفع يصلك رمز "
                    "من خمسة أحرف تُدخله هنا وتُضاف المحاولات إلى رصيدك." % NAME)
    return (
        "<div class=\"card\" id=\"buy\">"
        "<h2>%s</h2><p>%s</p>"
        "<div class=\"contact\">"
        "<a class=\"tg\" href=\"https://t.me/%s\" target=\"_blank\" rel=\"noopener\">"
        "<span class=\"ic\">%s</span><span>تيليكرام <b dir=\"ltr\">@%s</b></span></a>"
        "<a class=\"wa\" href=\"https://wa.me/%s\" target=\"_blank\" rel=\"noopener\">"
        "<span class=\"ic\">%s</span><span>واتساب <b>%s</b></span></a>"
        "<a class=\"em\" href=\"%s\">"
        "<span class=\"ic\">%s</span><span>%s</span></a>"
        "</div></div>"
        % (esc(title), esc(note), esc(settings.CONTACT_TG), TG_ICON, esc(settings.CONTACT_TG),
           esc(wa), WA_ICON, esc(settings.CONTACT_WHATSAPP_DISPLAY), esc(_mailto(settings.CONTACT_EMAIL)),
           EM_ICON, esc(settings.CONTACT_EMAIL))
    )


def _foot():
    return (
        "<div class=\"foot\">%s · كل فيلم يُنتج من فكرة ومدة<br>"
        "الصوت عربي فصيح · 1080×1920 · ترجمة في الأسفل</div>" % NAME
    )


def _password_field(fid, label, autocomplete="new-password", meter=False):
    out = ['<label class="lbl" for="%s">%s</label>' % (fid, esc(label)),
           '<input class="field" id="%s" type="password" autocomplete="%s" dir="ltr">'
           % (fid, esc(autocomplete))]
    if meter:
        out.append('<div class="meter" id="%s-meter"><i></i><i></i><i></i><i></i></div>'
                   '<div class="small muted" id="%s-note"></div>' % (fid, fid))
    return "".join(out)


KEY_ICON = ("<svg viewBox=\"0 0 24 24\" width=\"18\" height=\"18\" fill=\"none\" "
            "stroke=\"currentColor\" stroke-width=\"1.9\" aria-hidden=\"true\">"
            "<circle cx=\"8\" cy=\"8\" r=\"4.2\"/><path d=\"M11 11l9 9\"/>"
            "<path d=\"M16.5 16.5l2-2\"/></svg>")
TRASH_ICON = ("<svg viewBox=\"0 0 24 24\" width=\"18\" height=\"18\" fill=\"none\" "
              "stroke=\"currentColor\" stroke-width=\"1.9\" aria-hidden=\"true\">"
              "<path d=\"M4 7h16\"/><path d=\"M9 7V4.5h6V7\"/>"
              "<path d=\"M6.5 7l1 12.5h9L17.5 7\"/><path d=\"M10 11v5M14 11v5\"/></svg>")


BURGER_ICON = ("<svg viewBox=\"0 0 24 24\" width=\"20\" height=\"20\" fill=\"none\" "
               "stroke=\"currentColor\" stroke-width=\"2.2\" stroke-linecap=\"round\" "
               "aria-hidden=\"true\"><path d=\"M4 7h16M4 12h16M4 17h16\"/></svg>")


COINS_ICON = ("<svg viewBox=\"0 0 24 24\" width=\"18\" height=\"18\" fill=\"none\" "
              "stroke=\"currentColor\" stroke-width=\"1.9\" aria-hidden=\"true\">"
              "<ellipse cx=\"12\" cy=\"6.5\" rx=\"7\" ry=\"3\"/>"
              "<path d=\"M5 6.5v5c0 1.7 3.1 3 7 3s7-1.3 7-3v-5\"/>"
              "<path d=\"M5 11.5v5c0 1.7 3.1 3 7 3s7-1.3 7-3v-5\"/></svg>")
FILM_ICON = ("<svg viewBox=\"0 0 24 24\" width=\"18\" height=\"18\" fill=\"none\" "
             "stroke=\"currentColor\" stroke-width=\"1.9\" aria-hidden=\"true\">"
             "<rect x=\"2.5\" y=\"5\" width=\"19\" height=\"14\" rx=\"3\"/>"
             "<path d=\"M2.5 9h19M2.5 15h19M7 5v14M17 5v14\"/></svg>")
NEW_ICON = ("<svg viewBox=\"0 0 24 24\" width=\"18\" height=\"18\" fill=\"none\" "
            "stroke=\"currentColor\" stroke-width=\"1.9\" aria-hidden=\"true\">"
            "<path d=\"M12 5v14M5 12h14\"/></svg>")
CART_ICON = ("<svg viewBox=\"0 0 24 24\" width=\"18\" height=\"18\" fill=\"none\" "
             "stroke=\"currentColor\" stroke-width=\"1.9\" aria-hidden=\"true\">"
             "<path d=\"M3 4h2.2l2.4 11.2h10.1L20 7H6.2\"/>"
             "<circle cx=\"9.5\" cy=\"19\" r=\"1.5\"/><circle cx=\"17.5\" cy=\"19\" r=\"1.5\"/>"
             "</svg>")


def nav_entries(current=""):
    """The site's navigation: five entries, each its own page."""
    return [
        ("new", "فيديو جديد", "/new", NEW_ICON),
        ("films", "فيديوهاتك", "/videos", FILM_ICON),
        ("credits", "المحاولات", "/attempts", COINS_ICON),
        ("account", "الحساب", "/account", KEY_ICON),
        ("buy", "شراء محاولات", "/buy", CART_ICON),
    ]


def landing_cards(current="app"):
    """The landing page: the menu itself, as large cards, and nothing else."""
    out = []
    for key, label, href, icon in nav_entries(current):
        out.append(
            '<a class="entry" href="%s"><span class="ic">%s</span>'
            '<span class="t">%s</span><span class="ch">‹</span></a>' % (href, icon, esc(label)))
    return ["<div class=\"entries\">" + "".join(out) + "</div>"]


def hamburger():
    """The ☰ in the header. One tap opens the account menu, one more closes it."""
    return (
        "<button class=\"burger\" id=\"menuBtn\" type=\"button\" aria-label=\"القائمة\" "
        "aria-haspopup=\"menu\" aria-expanded=\"false\" aria-controls=\"menuSheet\">%s</button>"
        % BURGER_ICON
    )


def menu_sheet(current=""):
    """The menu behind it: the four pages, with the current one marked."""
    rows = []
    for key, label, href, icon in nav_entries(current):
        on = ' class="on" aria-current="page"' if key == current else ""
        rows.append('<a role="menuitem" href="%s"%s><span class="ic">%s</span>'
                    '<span class="t">%s</span><span class="ch">‹</span></a>'
                    % (href, on, icon, esc(label)))
    return (
        "<div class=\"scrim\" id=\"menuScrim\" hidden></div>"
        "<div class=\"sheet\" id=\"menuSheet\" role=\"menu\" aria-label=\"القائمة\" hidden>"
        "<div class=\"sheet-h\">القائمة</div>" + "".join(rows) + "</div>"
    )


def _topbar(sub, current=""):
    """The header of every signed-in page: the menu, the brand, the page name, exit."""
    return (
        "<div class=\"brand\">" + hamburger() +
        "<img src=\"/static/logo-96.png\" alt=\"\">"
        "<div style=\"flex:1\"><div class=\"wordmark\">%s</div>"
        "<div class=\"sub\">%s</div></div>"
        "<a class=\"pill\" href=\"/logout\" style=\"text-decoration:none\">خروج</a>"
        "</div>" % (NAME, esc(sub))
    )


def _page(title, current, sub, cards, data, back=None):
    """One signed-in page: header, its cards, the menu, the toast, the script."""
    body = [_topbar(sub, current)] + list(cards)
    if back:
        body.append('<a class="btn ghost" href="%s">%s</a>' % (esc(back[0]), esc(back[1])))
    body += [
        _foot(),
        "</div>",
        menu_sheet(current),
        '<div class="toast" id="toast"></div>',
        "<script>window.BLOX=%s;</script>" % json.dumps(
            dict({"page": current}, **data), ensure_ascii=False),
        "<script src=\"/static/app.js?v=%s\"></script></body></html>" % VERSION,
    ]
    return _head(title + " · " + NAME) + "".join(body)


def password_page(account):
    """Its own page: the change-password form, with the meter and the confirm field."""
    name = account.get("full_name") or account.get("display") or "صاحبي"
    cards = [
        "<div class=\"card\">",
        "<h2>تغيير كلمة المرور</h2>",
        "<p>التغيير يحتاج كلمة السر الحالية، و بعد التغيير تُغلق كل الجلسات الأخرى.</p>",
        _password_field("old", "كلمة السر الحالية", autocomplete="current-password"),
        '<div style="height:10px"></div>',
        _password_field("new", "كلمة السر الجديدة", meter=True),
        '<div style="height:10px"></div>',
        _password_field("new2", "تأكيد كلمة السر الجديدة"),
        '<div style="height:14px"></div>',
        '<button class="btn" id="passBtn">غيّر كلمة السر</button>',
        "</div>",
    ]
    return _page("كلمة المرور", "account", name, cards, {},
                 back=("/account", "رجوع إلى الحساب"))


def delete_page(account):
    """Its own page: the warning, then the current password, then it is gone."""
    name = account.get("full_name") or account.get("display") or "صاحبي"
    cards = [
        "<div class=\"card\" style=\"border-color:rgba(255,92,108,.45)\">",
        "<h2 style=\"color:#ff9aa5\">حذف الحساب</h2>",
        "<p>هذا الإجراء لا يمكن التراجع عنه: يُحذف الحساب، و كل المحاولات المتبقية فيه، و "
        "كل الفيديوهات و ملفاتها من الخادم. لا يبقى شيء يمكن استرجاعه.</p>",
        '<label class="lbl" for="delpass">كلمة السر الحالية للتأكيد</label>',
        '<input class="field" id="delpass" type="password" autocomplete="current-password" dir="ltr">',
        '<div style="height:12px"></div>',
        '<button class="btn pink" id="delBtn">حذف الحساب نهائيًا</button>',
        "</div>",
    ]
    return _page("حذف الحساب", "account", name, cards, {},
                 back=("/account", "رجوع بلا حذف"))


def login_page(activation_link="#", activation_bot="bot", deleted=False):
    body = [
        _brand(),
        "<div class=\"hero\"><img src=\"/static/hero.jpg\" alt=\"\"></div>",
        "<h1 style=\"margin:2px 2px 14px\">أنشئ فيديو <span class=\"gold\">3D</span> من فكرة واحدة</h1>",
        ("<div class=\"card\" style=\"border-color:rgba(61,220,132,.45)\">"
         "<p style=\"margin:0\">✅ تم حذف حسابك و محاولاتك و فيديوهاتك. يمكنك إنشاء حساب "
         "جديد من بوت التفعيل.</p></div>") if deleted else "",
        "<div class=\"card\">",
        "<img class=\"avatar\" src=\"/static/logo.png\" alt=\"BLOX STUDIO\" width=\"512\" height=\"512\">",
        "<h2>تسجيل الدخول</h2>",
        "<p>اسم المستخدم و كلمة السر. الحساب يُفعّل مرة واحدة عبر بوت التفعيل.</p>",
        '<label class="lbl" for="user">اسم المستخدم</label>',
        '<input class="field" id="user" type="text" autocomplete="username" dir="ltr" spellcheck="false">',
        '<div style="height:10px"></div>',
        _password_field("pass", "كلمة السر", autocomplete="current-password"),
        '<p style="margin:8px 0 0;font-size:13px;opacity:.75">نسيت كلمة السر؟ افتح بوت '
        "التفعيل و اضغط «نسيت كلمة المرور» ليصدر لك واحدة جديدة.</p>",
        '<div style="height:14px"></div>',
        '<button class="btn" id="loginBtn">دخول</button>',
        "</div>",
        "<div class=\"card\">",
        "<h2>ليس لديك حساب؟</h2>",
        "<p>الحساب يُنشأ في بوت التفعيل: الاسم الكامل، ثم سؤال حيوان، ثم يعطيك البوت "
        "اسم المستخدم و كلمة السر. أدخلهما هنا.</p>",
        '<a class="btn ghost" href="%s" target="_blank" rel="noopener">'
        "افتح بوت التفعيل @%s</a>" % (esc(activation_link), esc(activation_bot)),
        "</div>",
        contact_block(),
        _foot(),
        "</div>",
        '<div class="toast" id="toast"></div>',
        "<script>window.BLOX={page:'login'};</script>",
        "<script src=\"/static/app.js?v=%s\"></script></body></html>" % VERSION,
    ]
    return _head("دخول · " + NAME) + "".join(body)


def app_page(account, daily_cap, bot_username="", balance_num="", grant_text=""):
    """The dashboard, as it was: the balance, the film form, the films, the code, the buy block.

    The menu sits on top of it as navigation; it does not replace the page.
    """
    name = account.get("full_name") or account.get("display") or "صاحبي"
    cards = [
        ("<div class=\"card\">"
         "<div class=\"balrow\">"
         "<div class=\"balnum\"><span id=\"bal\">%s</span>"
         "<span class=\"balword\" id=\"balword\"></span></div>"
         "<div class=\"pill\" id=\"grantPill\">%s</div>"
         "</div></div>") % (esc(balance_num), esc(grant_text)),
        "<div class=\"card\">",
        "<h2>فيلم جديد</h2>",
        "<p>اختر فكرة ومدة ثم أرسل. يُنتج الفيلم ويظهر هنا.</p>",
        "<div class=\"ideas\" id=\"ideas\"></div>",
        "<div class=\"chips\" id=\"durations\"></div>",
        "<div class=\"price\"><span>ثمن الفيلم</span><b id=\"cost\">-</b></div>",
        "<button class=\"btn\" id=\"makeBtn\">أنشئ الفيلم</button>",
        "</div>",
        "<div class=\"card\">",
        "<h2>فيديوهاتك</h2>",
        "<div id=\"films\"><p class=\"small muted\">جارٍ التحميل...</p></div>",
        "</div>",
        "<div class=\"card\">",
        "<h2>المحاولات</h2>",
        "<p>لديك رمز؟ أدخله هنا. تُنشر الرموز في المجموعة، ويصلك الرمز المدفوع من صاحب الموقع.</p>",
        "<div class=\"row\">",
        "<input class=\"field\" id=\"code\" placeholder=\"ABC23\" maxlength=\"8\" "
        "style=\"text-transform:uppercase;direction:ltr;text-align:center;font-weight:800\">",
        "<button class=\"btn sm\" id=\"redeemBtn\" style=\"width:auto;padding:14px 18px\">إدخال</button>",
        "</div>",
        "</div>",
        contact_block(),
    ]
    return _page("القائمة", "app", name, cards,
                 {"daily_cap": daily_cap, "bot": bot_username, "grant": grant_text})


def new_page(account, voices, default_voice):
    """«فيديو جديد»: the idea, a fresh idea on demand, the duration, the voice."""
    name = account.get("full_name") or account.get("display") or "صاحبي"
    groups = [("gemini", "أصوات Gemini · فصحى"), ("edge", "أصوات بلهجات عربية · مجانية")]
    picker = ['<div class="voices" id="voices" data-default="%s">' % esc(default_voice)]
    for engine, title in groups:
        items = [v for v in voices if v.get("engine") == engine]
        if not items:
            continue
        picker.append('<div class="vgroup"><div class="vtitle">%s · %d صوتًا</div>'
                      % (esc(title), len(items)))
        for v in items:
            on = " on" if v["id"] == default_voice else ""
            # the group title already says which engine it is: keep only the voice's own words
            label = v.get("label") or v["id"]
            for prefix in ("المحرك الاحتياطي · ", "احتياطي · ", "Gemini · "):
                if label.startswith(prefix):
                    label = label[len(prefix):]
            picker.append(
                '<div class="voice%s" data-key="%s" role="button" tabindex="0">'
                '<span class="vname">%s</span>'
                '<span class="vhint" aria-live="polite">جارٍ تجهيز المقطع…</span>'
                '<button class="vplay" type="button" data-play="%s" aria-label="اسمع هذا الصوت">'
                '<svg viewBox="0 0 24 24" width="15" height="15" fill="currentColor" '
                'aria-hidden="true"><path d="M8 5v14l11-7z"/></svg></button></div>'
                % (on, esc(v["id"]), esc(label), esc(v["id"])))
        picker.append("</div>")
    picker.append("</div>")

    cards = [
        "<div class=\"card\">",
        "<h2>فيلم جديد</h2>",
        "<p>اختر فكرة ومدة وصوتًا، ثم أرسل. يُنتج الفيلم ويظهر في «فيديوهاتك».</p>",
        '<button class="btn ghost sm" id="ideaBtn" style="margin-bottom:10px">'
        'فكرة جديدة بالذكاء الاصطناعي</button>',
        '<div class="ideas" id="ideas"></div>',
        '<div class="chips" id="durations"></div>',
        '<div class="price"><span>ثمن الفيلم</span><b id="cost">-</b></div>',
        "</div>",
        "<div class=\"card\">",
        "<h2>الصوت</h2>",
        "<p>اختر صوت السرد. زر التشغيل يسمعك مقطعًا قصيرًا قبل الاختيار.</p>",
        "".join(picker),
        "</div>",
        "<div class=\"card\">",
        '<button class="btn" id="makeBtn">أنشئ الفيلم</button>',
        "</div>",
    ]
    return _page("فيديو جديد", "new", name, cards,
                 {"voice": default_voice, "voice_count": len(voices)})


def account_page(account):
    """«الحساب»: the two buttons, each opening its own page."""
    name = account.get("full_name") or account.get("display") or "صاحبي"
    cards = [
        "<div class=\"card\">",
        "<h2>الحساب</h2>",
        "<p>اسم المستخدم: <b dir=\"ltr\">%s</b></p>"
        "<p>كلمة المرور لا تُعرض هنا. يمكنك تغييرها، أو حذف الحساب.</p>"
        "<div class=\"menu\">"
        "<a href=\"/account/password\"><span class=\"ic\">%s</span>"
        "<span class=\"t\">تغيير كلمة المرور</span><span class=\"ch\">‹</span></a>"
        "<a class=\"danger\" href=\"/account/delete\"><span class=\"ic\">%s</span>"
        "<span class=\"t\">حذف الحساب</span><span class=\"ch\">‹</span></a>"
        "</div></div>" % (esc(account.get("display") or account.get("username") or ""),
                          KEY_ICON, TRASH_ICON),
    ]
    return _page("الحساب", "account", name, cards, {})


def credits_page(account, balance_num, grant_text):
    """«المحاولات»: the balance, the daily grant, and a code to redeem."""
    name = account.get("full_name") or account.get("display") or "صاحبي"
    cards = [
        ("<div class=\"card\">"
         "<div class=\"balrow\">"
         "<div class=\"balnum\"><span id=\"bal\">%s</span>"
         "<span class=\"balword\" id=\"balword\"></span></div>"
         "<div class=\"pill\" id=\"grantPill\">%s</div>"
         "</div></div>") % (esc(balance_num), esc(grant_text)),
        "<div class=\"card\">",
        "<h2>إدخال رمز</h2>",
        "<p>لديك رمز؟ أدخله هنا. تُنشر الرموز في المجموعة، ويصلك الرمز المدفوع من صاحب الموقع.</p>",
        "<div class=\"row\">",
        "<input class=\"field\" id=\"code\" placeholder=\"ABC23\" maxlength=\"8\" "
        "style=\"text-transform:uppercase;direction:ltr;text-align:center;font-weight:800\">",
        "<button class=\"btn sm\" id=\"redeemBtn\" style=\"width:auto;padding:14px 18px\">إدخال</button>",
        "</div>",
        "</div>",
    ]
    return _page("المحاولات", "credits", name, cards, {})


def films_page(account):
    """«فيديوهاتك»: the list, and nothing else."""
    name = account.get("full_name") or account.get("display") or "صاحبي"
    cards = [
        "<div class=\"card\">",
        "<h2>فيديوهاتك</h2>",
        "<div id=\"films\"><p class=\"small muted\">جارٍ التحميل...</p></div>",
        "</div>",
    ]
    return _page("فيديوهاتك", "films", name, cards, {})


def film_page(account, job, title):
    """One film: its state, its preview stills, and the two decisions."""
    name = account.get("full_name") or account.get("display") or "صاحبي"
    cards = [
        '<div class="card" id="filmCard" data-id="%d">' % int(job["id"]),
        "<h2>%s</h2>" % esc(title),
        '<p class="small muted" id="filmState">جارٍ التحميل…</p>',
        '<div class="bar"><i id="filmBar" style="width:0%%"></i></div>',
        '<div class="shots" id="filmShots" hidden></div>',
        '<p class="small muted" id="filmHint" hidden>هذه لقطات من الفيلم قبل الرندر. '
        "الرندر يستهلك محاولة واحدة عند البدء.</p>",
        '<div class="row" id="filmActions" hidden>',
        '<button class="btn" id="startBtn">ابدأ الرندر</button>',
        '<button class="btn ghost" id="backBtn">رجوع للتعديل</button>',
        "</div>",
        '<p class="small muted" id="filmCost"></p>',
        '<video id="filmVideo" class="film" controls playsinline hidden></video>',
        '<p class="small muted" id="filmError" hidden></p>',
        "</div>",
    ]
    return _page("الفيلم", "film", name, cards, {"job": int(job["id"])})


SHOP_JS = """
<script>
(function () {
  var tg = window.Telegram && window.Telegram.WebApp;
  if (!tg || !tg.initData) { return; }
  try { tg.ready(); tg.expand(); } catch (e) {}
  var box = document.getElementById("shopMe");
  if (!box) { return; }
  fetch("/api/shop/me", {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({initData: tg.initData})
  }).then(function (r) { return r.json(); }).then(function (d) {
    if (!d || !d.ok) { return; }
    document.getElementById("shopBalance").textContent =
      d.unlimited ? "غير محدود" : (d.balance + " نقطة");
    if (d.site_text) {
      var line = document.getElementById("shopSite");
      line.textContent = d.site_text;
      line.hidden = false;
    }
    box.hidden = false;
  }).catch(function () {});
})();
</script>
"""


def shop_page():
    """«شراء محاولات»: the mini app page. Public, no account, no payment.

    It shows the three packages, what each buys in films, how to buy, and the three
    ways to reach the owner. A balance appears only when Telegram signs the person's
    identity, so the same page in a plain browser is complete without it.
    """
    from . import shop as _shop

    packs = []
    for amount, price in _shop.PACKAGES:
        packs.append(
            '<div class="pack">'
            '<div class="row"><b class="pts">%d نقطة</b><b class="usd">%d دولار</b></div>'
            '<div class="films">%d نقطة تعني %d فيلم من %d ثانية</div>'
            "</div>" % (amount, price, amount, _shop.films(amount), _shop.FILM_SECONDS))
    steps = [
        "اختر الحزمة التي تريدها من الأعلى.",
        "راسل صاحب %s من إحدى الوسائل في الأسفل، واذكر الحزمة." % NAME,
        "ادفع المبلغ بالطريقة التي يتفق عليها معك.",
        "بعد الدفع يصلك رمز من خمسة أحرف.",
        "أرسل الرمز إلى البوت في تيليكرام بالأمر "
        "<span class=\"ltr\">/code</span>، وتُضاف النقاط إلى رصيدك في البوت.",
    ]
    cards = [
        "<div class=\"card\" id=\"shopMe\" hidden>"
        "<div class=\"small muted\">رصيدك في البوت</div>"
        "<div class=\"big\" id=\"shopBalance\">—</div>"
        "<div class=\"small muted\" id=\"shopSite\" hidden></div>"
        "</div>",
        "<div class=\"card\">",
        "<h2>الحزم</h2>",
        "<p>النقاط هي عملة الأفلام: فيلم مدته %d ثانية يكلّف نقطة واحدة. "
        "الحزم ثلاث، بلا خصم ولا حزمة رابعة.</p>" % _shop.FILM_SECONDS,
        '<div class="packs">' + "".join(packs) + "</div>",
        "</div>",
        "<div class=\"card\">",
        "<h2>كيف تشتري</h2>",
        '<ol class="steps">' + "".join('<li><span class="t">%s</span></li>' % step
                                          for step in steps) + "</ol>",
        "</div>",
        contact_block("تواصل مع صاحب %s" % NAME,
                      "الدفع يجري بالاتفاق معه خارج هذه الصفحة. "
                      "لا يُطلب منك أي دفع على الموقع، ولا تُفتح هنا أي حزمة: "
                      "النقاط تُضاف إلى رصيدك بعد إدخال الرمز في البوت."),
    ]
    body = [_brand()] + cards + [
        _foot(),
        "</div>",
        '<script src="https://telegram.org/js/telegram-web-app.js"></script>',
        SHOP_JS,
        "</body></html>",
    ]
    return _head("شراء محاولات · " + NAME) + "".join(body)


def buy_page(account):
    """«شراء محاولات»: the contact block on its own page."""
    name = account.get("full_name") or account.get("display") or "صاحبي"
    return _page("شراء محاولات", "buy", name, [contact_block()], {})


def gate_page(account, buttons):
    """Every chat still missing, each with its own named link, and one «تحققت»."""
    name = account.get("full_name") or account.get("display") or "صاحبي"
    rows = []
    for item in buttons:
        if not item.get("url"):
            continue
        rows.append('<a class="join" href="%s" target="_blank" rel="noopener">'
                    '<span class="t">%s</span><span class="ch">‹</span></a>'
                    % (esc(item["url"]), esc(item.get("label") or item.get("chat"))))
    cards = [
        "<div class=\"card\">",
        "<h2>خطوة واحدة قبل الاستخدام</h2>",
        "<p>%s</p>" % esc("انضم إلى كل ما في الأسفل، ثم اضغط «تحققت». "
                          "الاشتراك في كل القنوات المطلوبة شرط لإنشاء فيلم."),
        "<div class=\"joins\">" + "".join(rows) + "</div>",
        '<div style="height:12px"></div>',
        '<button class="btn" id="gateCheckBtn">تحققت</button>',
        "</div>",
    ]
    return _page("الانضمام المطلوب", "gate", name, cards, {})


def message_page(title, text, link="/", link_text="رجوع"):
    body = [
        _brand(),
        "<div class=\"card\"><h2>%s</h2><p>%s</p>"
        "<a class=\"btn\" href=\"%s\">%s</a></div>" % (esc(title), esc(text), esc(link), esc(link_text)),
        _foot(),
        "</div></body></html>",
    ]
    return _head(title) + "".join(body)
