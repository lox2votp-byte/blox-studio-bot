"""THE PREVIOUS LOGIN DESIGN, KEPT FOR RESTORING IT.

Phone number + a code delivered in Telegram. Not wired into the site any more: the
site now signs up with a username and a password and activates through the second
bot (see auth.py). To bring this back, add the three routes it needs in routes.py:
/api/auth/start, /api/auth/link and /api/auth/verify, and point the login page at them.

The phone helpers it shares with the new design (normalize, from_parts, valid, mask,
from_contact) still live in auth.py, because the film bot uses them.

Original docstring:
Login: a phone number, and a code that arrives in Telegram.

Why Telegram and not SMS: an SMS gateway costs money per message and needs a card,
and Telegram is where the bot already talks to these people. Telegram cannot message
a number that never started the bot, so the phone is bound first, once, by pressing
"share my number" in the bot. After that the code goes to that chat, and the phone
is a real, verified identity rather than a typed string.
"""
import hashlib
import hmac
import logging
import re
import secrets
import time

from .. import config, points
from . import db, settings, tg

log = logging.getLogger(__name__)

PHONE_RE = re.compile(r"^\+[1-9]\d{6,14}$")


def normalize(raw):
    """Digits in, E.164 out. Strips 00, spaces, dashes and a leading trunk zero."""
    digits = re.sub(r"\D", "", raw or "")
    if digits.startswith("00"):
        digits = digits[2:]
    return "+" + digits if digits else ""


def from_parts(dial, national):
    """Country dial code + what the user typed, as one E.164 number."""
    dial = re.sub(r"\D", "", dial or "")
    nat = re.sub(r"\D", "", national or "")
    if not dial or not nat:
        return ""
    nat = nat.lstrip("0")
    if dial == "1" and len(nat) > 10 and nat.startswith("1"):
        nat = nat[1:]           # 1 (555) 010-1234 typed with the country code
    return normalize("+" + dial + nat)


def valid(phone):
    return bool(PHONE_RE.match(phone or ""))


def mask(phone):
    """+212 7•• ••• 578: enough to recognise, not enough to reuse."""
    if len(phone) < 7:
        return phone
    return phone[:4] + " ••• ••• " + phone[-3:]


def _hash(phone, code):
    msg = ("%s|%s" % (phone, code)).encode()
    return hmac.new(settings.secret(), msg, hashlib.sha256).hexdigest()


def new_code():
    length = max(4, min(8, settings.OTP_LENGTH))
    return "".join(str(secrets.randbelow(10)) for _ in range(length))


# ---------------------------------------------------------------- start

def start(phone, ip=""):
    """Begin a login. Returns what the page should do next."""
    if not valid(phone):
        return {"ok": False, "error": "الرقم غير صحيح. اختر الدولة واكتب الرقم دون صفر في البداية."}
    if db.events_count("send", phone, 3600) >= settings.SENDS_PER_HOUR:
        return {"ok": False, "error": "طلبت أكوادًا كثيرة. انتظر ساعة ثم أعد المحاولة."}
    user = db.user_by_phone(phone)
    if not user:
        # not linked to Telegram yet: hand out a one-time deep link
        token = secrets.token_urlsafe(12)
        db.link_new(token, phone, settings.LINK_MINUTES * 60)
        url = tg.start_link(token)
        return {
            "ok": True,
            "mode": "link",
            "token": token,
            "url": url,
            "phone_masked": mask(phone),
            "seconds": settings.LINK_MINUTES * 60,
        }
    sent, detail = _send_code(user, phone)
    if not sent:
        return {"ok": False, "error": detail}
    return {
        "ok": True,
        "mode": "code",
        "phone": phone,
        "phone_masked": mask(phone),
        "seconds": settings.OTP_MINUTES * 60,
        "length": settings.OTP_LENGTH,
    }


def _send_code(user, phone):
    code = new_code()
    db.otp_new(user["user_id"], phone, _hash(phone, code), settings.OTP_MINUTES * 60)
    text = "\n".join([
        "🔐 كود دخول BLOX STUDIO",
        "",
        "الكود: %s" % code,
        "⏳ صالح لمدة %d دقائق" % settings.OTP_MINUTES,
        "",
        "إن لم تطلب هذا الكود فتجاهله.",
    ])
    ok = tg.send(user["chat_id"] or user["user_id"], text)
    if not ok:
        return False, "تعذّر إرسال الكود عبر تيليكرام. افتح البوت وأرسل /start ثم أعد المحاولة."
    db.event_add("send", phone)
    log.info("login code sent to user %s", user["user_id"])
    return True, ""


def link_status(token):
    """Polled by the page while the user shares their number in the bot."""
    row = db.link_get(token)
    if not row:
        return {"ok": False, "error": "الرابط غير صحيح."}
    if row["used"]:
        phone = row["phone"]
        user = db.user_by_phone(phone)
        if not user:
            return {"ok": False, "error": "لم أجد الحساب. ابدأ من جديد."}
        sent, detail = _send_code(user, phone)
        if not sent:
            return {"ok": False, "error": detail}
        return {"ok": True, "bound": True, "mode": "code", "phone": phone,
                "phone_masked": mask(phone), "length": settings.OTP_LENGTH,
                "seconds": settings.OTP_MINUTES * 60}
    if row["expires"] < time.time():
        return {"ok": False, "error": "انتهت صلاحية الرابط. أعد طلب الكود.", "expired": True}
    return {"ok": True, "bound": False}


# ---------------------------------------------------------------- verify

def verify(phone, code):
    """(user_id, error). On success a session is created by the caller."""
    phone = normalize(phone)
    if not valid(phone):
        return None, "الرقم غير صحيح."
    row = db.otp_latest(phone)
    if not row:
        return None, "لا يوجد كود لهذا الرقم. اطلب كودًا جديدًا."
    if row["expires"] < time.time():
        return None, "انتهت صلاحية الكود. اطلب كودًا جديدًا."
    if row["tries"] >= settings.VERIFY_ATTEMPTS:
        return None, "محاولات كثيرة على هذا الكود. اطلب كودًا جديدًا."
    code = re.sub(r"\D", "", code or "")
    if not hmac.compare_digest(row["hash"], _hash(phone, code)):
        db.otp_bump(row["id"])
        left = settings.VERIFY_ATTEMPTS - db.otp_latest(phone)["tries"]
        return None, "الكود غير صحيح. بقيت لك %d محاولات." % max(0, left)
    db.otp_use(row["id"])
    user_id = row["user_id"]
    user = db.user_by_id(user_id)
    _welcome_back(user_id, user)
    return user_id, None


def _welcome_back(user_id, user):
    """Daily grant, plus the one-time signup bonus for a new account."""
    try:
        points.grant_if_due(user_id)
        if user and not user.get("logins"):
            if settings.SIGNUP_BONUS:
                from .. import store

                store.points_add(user_id, settings.SIGNUP_BONUS)
        db.touch_login(user_id)
    except Exception:
        log.exception("could not apply the grant")


# ---------------------------------------------------------------- sessions

def new_session(user_id, ua=""):
    token = secrets.token_urlsafe(32)
    db.session_new(token, user_id, settings.SESSION_DAYS * 86400, ua)
    return token


def user_from_token(token):
    if not token:
        return None
    row = db.session_get(token)
    if not row:
        return None
    return db.user_by_id(row["user_id"])


def from_contact(raw):
    """The phone Telegram hands over when someone presses «share my number»."""
    return normalize("+" + re.sub(r"\D", "", raw or ""))
