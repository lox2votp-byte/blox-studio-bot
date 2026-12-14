"""Settings for the web front, read from the same .env as the bot.

Everything has a safe default, so the site starts with no extra configuration.
The two secrets are the only things that must be set on a public host:
WEB_SECRET (session signing) and WEB_RENDER_KEY (render worker).
"""
import os
import secrets
from pathlib import Path

HERE = Path(__file__).resolve().parent
STATIC = HERE / "static"


def _s(name, default=""):
    return os.environ.get(name, default).strip()


def _i(name, default):
    try:
        return int(float(_s(name, str(default))))
    except ValueError:
        return int(default)


def _b(name, default=False):
    return _s(name, "1" if default else "0").lower() in ("1", "true", "yes", "on")


ENABLED = _b("WEB_ENABLED", True)
HOST = _s("WEB_HOST", "0.0.0.0")
PORT = _i("WEB_PORT", 8080)
# the public address, used for links we hand out (invite, deep links). No trailing slash.
BASE_URL = _s("WEB_BASE_URL", "").rstrip("/")
# a shared secret for the render worker; empty means the render API is closed
RENDER_KEY = _s("WEB_RENDER_KEY")
# how long a login code lives, and how many sends one phone may ask for per hour
OTP_MINUTES = _i("WEB_OTP_MINUTES", 5)
OTP_LENGTH = _i("WEB_OTP_LENGTH", 6)
SENDS_PER_HOUR = _i("WEB_SENDS_PER_HOUR", 5)
VERIFY_ATTEMPTS = _i("WEB_VERIFY_ATTEMPTS", 5)
# a new account gets this many attempts once, on top of the daily grant
SIGNUP_BONUS = _i("WEB_SIGNUP_BONUS", 1)
SESSION_DAYS = _i("WEB_SESSION_DAYS", 30)
# where the prepared projects and finished films live: the bot's own WORK_DIR
from .. import config as _config  # noqa: E402  (bot.config loads .env first)

WORK_DIR = _config.WORK_DIR
# how long a phone-binding link stays usable
LINK_MINUTES = _i("WEB_LINK_MINUTES", 15)
# the contact block: buy attempts from a person, never from the site.
# These three are the only place the contacts are written, and he confirmed them:
# Telegram @Lox_2_v, this Gmail, and 0706228578 as +212706228578. Nothing else of his
# goes on the page: no address, no card details, no second number.
CONTACT_TG = _s("CONTACT_TELEGRAM", "Lox_2_v")
CONTACT_EMAIL = _s("CONTACT_EMAIL", "ossamaelbouhali53@gmail.com")
CONTACT_WHATSAPP = _s("CONTACT_WHATSAPP", "212706228578")
CONTACT_WHATSAPP_DISPLAY = _s("CONTACT_WHATSAPP_DISPLAY", "0706228578")
# the mini app (page /shop): how long a Telegram WebApp signature stays usable
SHOP_INITDATA_MINUTES = _i("WEB_SHOP_INITDATA_MINUTES", 1440)
# the bot's username, filled at start from the running bot; this is the fallback
BOT_USERNAME = _s("WEB_BOT_USERNAME", "BloxStudioBot")


def secret():
    """The session/OTP key: from .env, or one generated once and kept in the database."""
    value = _s("WEB_SECRET")
    if value:
        return value.encode()
    from . import db

    stored = db.setting("web_secret")
    if not stored:
        stored = secrets.token_urlsafe(32)
        db.set_setting("web_secret", stored)
    return stored.encode()


def base_url():
    return BASE_URL


def public_url(path=""):
    if BASE_URL:
        return BASE_URL + path
    return path


# ---- the second bot: activation only ----
# its token, from the vault, never from the code. ACTIVATION_BOT_TOKEN is the name;
# the misspelling ACTVATION_BOT_TOKEN is accepted too, so a typo cannot break a deploy
ACTIVATION_TOKEN = _s("ACTIVATION_BOT_TOKEN") or _s("ACTVATION_BOT_TOKEN")
ACTIVATION_USERNAME = _s("ACTIVATION_BOT_USERNAME")
# how long the activation link stays useful, and how long the code it issues lives
ACTIVATION_TOKEN_MINUTES = _i("ACTIVATION_TOKEN_MINUTES", 60)
ACTIVATION_CODE_MINUTES = _i("ACTIVATION_CODE_MINUTES", 30)
# attempts: login, activation code, password change, and signup per address
LOGIN_ATTEMPTS = _i("WEB_LOGIN_ATTEMPTS", 10)
ACTIVATE_ATTEMPTS = _i("WEB_ACTIVATE_ATTEMPTS", 6)
PASSWORD_ATTEMPTS = _i("WEB_PASSWORD_ATTEMPTS", 6)
SIGNUPS_PER_HOUR = _i("WEB_SIGNUPS_PER_HOUR", 5)
# the captcha: wrong answers before a new animal, rounds before a pause
CAPTCHA_TRIES = _i("ACTIVATION_CAPTCHA_TRIES", 2)
CAPTCHA_ROUNDS = _i("ACTIVATION_CAPTCHA_ROUNDS", 3)
CAPTCHA_PAUSE_MINUTES = _i("ACTIVATION_CAPTCHA_PAUSE_MINUTES", 10)
