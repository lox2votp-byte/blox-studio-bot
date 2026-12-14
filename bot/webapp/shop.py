"""«شراء محاولات» as a Telegram Mini App: one page, three packages, no checkout.

The page lists the packages and how to reach the owner. Nothing is paid here and no
code is made here: the code he sends is redeemed in the bot, exactly as before.
"""
import hashlib
import hmac
import json
import logging
import time
from urllib.parse import parse_qsl

from .. import config, style
from . import settings

log = logging.getLogger(__name__)

# his numbers, and the same tiers the bot's own code buttons use: one source, no drift
PACKAGES = tuple(style.CODE_TIERS)
# the film length that costs exactly one point
FILM_SECONDS = 20


def films(points):
    """How many films of FILM_SECONDS a package buys: one point, one film."""
    return int(points)


def check_init_data(init_data, max_age=None):
    """The user Telegram signed, or None.

    Telegram signs initData with the bot token: the data-check-string is the sorted
    key=value lines without the hash, the key is HMAC_SHA256("WebAppData", token) and
    the signature is HMAC_SHA256(key, data_check_string). A missing hash, a wrong one,
    or a signature older than the window is refused, so the page shows no balance
    rather than a guess. With no bot token there is nothing to check against either.
    """
    if not init_data or not config.TOKEN:
        return None
    try:
        pairs = parse_qsl(str(init_data), keep_blank_values=True)
    except Exception:
        return None
    data = {}
    for key, value in pairs:
        data[key] = value
    got = str(data.pop("hash", "") or "").strip().lower()
    if not got:
        return None
    check = "\n".join("%s=%s" % (key, data[key]) for key in sorted(data))
    secret = hmac.new(b"WebAppData", config.TOKEN.encode("utf-8"), hashlib.sha256).digest()
    want = hmac.new(secret, check.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(want, got):
        return None
    try:
        signed_at = int(data.get("auth_date") or 0)
    except (TypeError, ValueError):
        return None
    window = settings.SHOP_INITDATA_MINUTES * 60 if max_age is None else int(max_age)
    if window and signed_at and time.time() - signed_at > window:
        return None
    try:
        user = json.loads(data.get("user") or "{}")
    except Exception:
        return None
    if not isinstance(user, dict) or not user.get("id"):
        return None
    return user
