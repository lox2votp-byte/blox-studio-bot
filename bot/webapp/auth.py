"""Accounts: a username and a password, activated once through the second bot.

Signing up creates a *pending* account. It becomes usable only after the person
proves they are a person: the site sends them to the activation bot, the bot asks
for their full name and runs a small animal captcha, and only the right answer makes
it print an activation code (like `oMl61pv6xh$jnnW`). Entering that code on the site
activates the account.

The phone-code login that came before is kept in phone_login.py, unwired, with the
three routes it needs written down there.
"""
import hashlib
import hmac
import logging
import re
import secrets
import string
import time

from . import db, settings

log = logging.getLogger(__name__)

USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,20}$")
SYMBOLS = "$#%&*!?@+="
CODE_LEN = 13


# ---------------------------------------------------------------- phone helpers
# kept because the film bot binds a phone to a chat; the site itself does not ask for one

PHONE_RE = re.compile(r"^\+[1-9]\d{6,14}$")


def normalize(raw):
    """Digits in, E.164 out. Strips 00, spaces, dashes and a leading trunk zero."""
    digits = re.sub(r"\D", "", raw or "")
    if digits.startswith("00"):
        digits = digits[2:]
    return "+" + digits if digits else ""


def from_parts(dial, national):
    dial = re.sub(r"\D", "", dial or "")
    nat = re.sub(r"\D", "", national or "")
    if not dial or not nat:
        return ""
    nat = nat.lstrip("0")
    if dial == "1" and len(nat) > 10 and nat.startswith("1"):
        nat = nat[1:]
    return normalize("+" + dial + nat)


def valid(phone):
    return bool(PHONE_RE.match(phone or ""))


def mask(phone):
    if len(phone) < 7:
        return phone
    return phone[:4] + " ••• ••• " + phone[-3:]


def from_contact(raw):
    """The phone Telegram hands over when someone presses «share my number»."""
    return normalize("+" + re.sub(r"\D", "", raw or ""))


# ---------------------------------------------------------------- passwords

def password_problem(password):
    """The one sentence to show when a password will not do, or '' when it will."""
    password = password or ""
    if len(password) < 8:
        return "كلمة السر قصيرة: 8 أحرف على الأقل."
    if not re.search(r"[A-Za-z]", password):
        return "كلمة السر تحتاج حرفًا واحدًا على الأقل."
    if not re.search(r"\d", password):
        return "كلمة السر تحتاج رقمًا واحدًا على الأقل."
    if len(password) > 200:
        return "كلمة السر طويلة أكثر من اللازم."
    return ""


def strength(password):
    """0 to 4, for the meter under the field. Never blocks anything on its own."""
    password = password or ""
    if not password:
        return 0
    score = 0
    if len(password) >= 8:
        score += 1
    if len(password) >= 12:
        score += 1
    if re.search(r"[a-z]", password) and re.search(r"[A-Z]", password):
        score += 1
    if re.search(r"\d", password) and re.search(r"[^A-Za-z0-9]", password):
        score += 1
    return min(4, score)


def hash_password(password):
    """scrypt, per-user salt, stdlib only: no dependency to install on a free box."""
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2 ** 14, r=8, p=1,
                            dklen=32, maxmem=64 * 1024 * 1024)
    return "scrypt$%d$%d$%d$%s$%s" % (2 ** 14, 8, 1, salt.hex(), digest.hex())


def check_password(password, stored):
    try:
        algo, n, r, p, salt, digest = (stored or "").split("$")
        if algo != "scrypt":
            return False
        got = hashlib.scrypt((password or "").encode("utf-8"), salt=bytes.fromhex(salt),
                             n=int(n), r=int(r), p=int(p), dklen=len(bytes.fromhex(digest)),
                             maxmem=64 * 1024 * 1024)
        return hmac.compare_digest(got.hex(), digest)
    except Exception:
        return False


def valid_username(username):
    return bool(USERNAME_RE.match(username or ""))


# ---------------------------------------------------------------- sign up / sign in

def make_password():
    """`oMl61pv6xh$jnnW`: mixed case, at least one digit, two symbols, easy to retype."""
    alphabet = string.ascii_letters + string.digits
    body = [secrets.choice(string.ascii_lowercase),
            secrets.choice(string.ascii_uppercase),
            secrets.choice(string.digits)]
    body += [secrets.choice(alphabet) for _ in range(CODE_LEN - 5)]
    for _ in range(2):
        body.insert(secrets.randbelow(len(body) + 1), secrets.choice(SYMBOLS))
    secrets.SystemRandom().shuffle(body)
    return "".join(body)


def make_username(taken=None):
    """Short, lowercase, easy to read out loud: blox7k3m2q."""
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
    for _ in range(20):
        name = "blox" + "".join(secrets.choice(alphabet) for _ in range(6))
        if not db.account_by_username(name):
            return name
    raise RuntimeError("could not find a free username")


def create_account(full_name, tg_id=None, tg_username=None):
    """Called by the activation bot after the captcha: the credentials ARE the account.

    Returns {account, username, password}. The password is shown to the person once,
    in the bot, behind a button; only its scrypt hash is stored on the account.
    """
    username = make_username()
    password = make_password()
    account = db.account_new(username, username, hash_password(password), (full_name or "").strip())
    db.account_activate(account["user_id"], tg_id, tg_username)
    fresh = db.account(account["user_id"])
    _grant(fresh["user_id"], fresh)
    log.info("activation bot created account %s", account["user_id"])
    try:
        from .. import broadcast

        broadcast.account()
    except Exception:
        log.debug("channel post skipped", exc_info=True)
    return {"account": fresh, "username": username, "password": password}


def login(username, password, ip=""):
    """(account, error). A pending account gets a sentence pointing at the activation."""
    username = (username or "").strip().lower()
    key = username or "?"
    if db.events_count("login", key, 900) >= settings.LOGIN_ATTEMPTS:
        return None, "محاولات دخول كثيرة على هذا الاسم. انتظر ربع ساعة."
    if db.events_count("login_ip", ip or "?", 900) >= settings.LOGIN_ATTEMPTS * 3:
        return None, "محاولات كثيرة من هذا العنوان. انتظر ربع ساعة."
    account = db.account_by_username(username)
    if not account or not check_password(password, account["pass_hash"]):
        db.event_add("login", key)
        db.event_add("login_ip", ip or "?")
        return None, "اسم المستخدم أو كلمة السر غير صحيحة."
    if account["status"] != "active":
        return None, "الحساب موقوف. تواصل مع صاحب الموقع."
    db.account_touch_login(account["user_id"])
    _grant(account["user_id"], account)
    return account, None


def _grant(user_id, account):
    """The daily grant, plus the signup bonus once, on the same points table as the bot."""
    try:
        from .. import config, store

        if not store.points_row(user_id):
            store.points_add(user_id, config.POINTS_DAILY_GRANT + settings.SIGNUP_BONUS)
            return
        import datetime

        today = datetime.date.today().strftime("%Y-%m-%d")
        row = store.points_row(user_id)
        if row and row["last_grant"] != today:
            store.points_add(user_id, config.POINTS_DAILY_GRANT, grant_day=today)
    except Exception:
        log.exception("could not apply the grant")


def change_password(account, old, new):
    """Only lands when the old password is right; the meter is only advice."""
    if db.events_count("password", account["user_id"], 900) >= settings.PASSWORD_ATTEMPTS:
        return "محاولات كثيرة لتغيير كلمة السر. انتظر ربع ساعة."
    if not check_password(old or "", account["pass_hash"]):
        db.event_add("password", account["user_id"])
        return "كلمة السر الحالية غير صحيحة."
    problem = password_problem(new)
    if problem:
        return problem
    if old and new and old == new:
        return "كلمة السر الجديدة هي نفسها الحالية."
    set_password(account, new)
    return ""


def set_password(account, new):
    """Write a new password and close every other session, the same on the site and in the bot."""
    db.account_set_password(account["user_id"], hash_password(new))
    db.session_drop_user(account["user_id"])
    log.info("password changed for %s", account["user_id"])


def delete_account(account, password):
    """(error, removed_files). The password is the only confirmation there is."""
    import shutil
    from pathlib import Path

    if db.events_count("delete", account["user_id"], 900) >= settings.PASSWORD_ATTEMPTS:
        return "محاولات كثيرة. انتظر ربع ساعة ثم أعد المحاولة.", []
    if not check_password(password or "", account["pass_hash"]):
        db.event_add("delete", account["user_id"])
        return "كلمة السر غير صحيحة. لم يُحذف شيء.", []
    paths = db.account_delete(account["user_id"])
    removed = 0
    for path in paths:
        try:
            target = Path(path)
            if target.is_dir():
                shutil.rmtree(target, ignore_errors=True)
                removed += 1
            elif target.exists():
                target.unlink()
                removed += 1
        except Exception:
            log.warning("could not remove %s", path, exc_info=True)
    log.info("account %s deleted, %d files removed", account["user_id"], removed)
    return "", paths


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
    return db.account(row["user_id"])
