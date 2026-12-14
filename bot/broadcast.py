"""The public channel: live activity, in short Modern Standard Arabic.

Off unless CHANNEL_ID is set. Every post goes through a queue drained by one thread,
so a slow or rate-limited Telegram call can never hold up the site or a render.

Nothing private goes out: a first name at most, never a username, a password, a phone
number or a film title.
"""
import json
import logging
import os
import queue
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

log = logging.getLogger(__name__)

NAME = "BLOX STUDIO"
DEFAULT_SITE_URL = "https://blox-studio-bot.fadehost.app"
# how long to leave between two posts, so a busy evening cannot trip the rate limit
GAP_SECONDS = 4.0
MAX_QUEUE = 200

CHANNEL_ID = os.environ.get("CHANNEL_ID", "").strip()


def _pick_token():
    """(token, who). Which bot posts to the channel, and no secret of its own needed.

    `CHANNEL_BOT=activation` posts as the activation bot, whose token is already in the
    environment for the sign-up flow. A dedicated `CHANNEL_BOT_TOKEN` is used when the
    switch is empty; when both are set the switch wins. The film bot is the default.
    """
    dedicated = os.environ.get("CHANNEL_BOT_TOKEN", "").strip()
    activation = (os.environ.get("ACTIVATION_BOT_TOKEN", "").strip()
                  or os.environ.get("ACTVATION_BOT_TOKEN", "").strip())
    film = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    choice = os.environ.get("CHANNEL_BOT", "").strip().lower()
    if choice in ("activation", "activate", "signup"):
        if activation:
            return activation, "activation"
        log.warning("channel: CHANNEL_BOT=activation but no activation token is set; "
                    "falling back to the film bot")
    if dedicated:
        return dedicated, "dedicated"
    return film, "film"


TOKEN, WHO = _pick_token()

_queue = queue.Queue(maxsize=MAX_QUEUE)
_announced = [False]
_thread = None
_lock = threading.Lock()


def enabled():
    return bool(CHANNEL_ID and TOKEN)


def who():
    """Which bot posts: 'activation', 'dedicated' or 'film'. For the deploy line."""
    return WHO


def _worker():
    while True:
        text = _queue.get()
        try:
            _send(text)
        except Exception:
            log.warning("channel: could not post", exc_info=True)
        finally:
            _queue.task_done()
        time.sleep(GAP_SECONDS)


def _send(text):
    payload = urllib.parse.urlencode({
        "chat_id": CHANNEL_ID,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": "true",
    }).encode()
    if not _announced[0]:
        _announced[0] = True
        log.info("channel: posting to %s as the %s bot", CHANNEL_ID, WHO)
    url = "https://api.telegram.org/bot%s/sendMessage" % TOKEN
    req = urllib.request.Request(url, data=payload, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            body = json.loads(response.read())
    except urllib.error.HTTPError as exc:
        detail = exc.read()[:200]
        log.warning("channel: telegram refused the post (%s): %s", exc.code, detail)
        return False
    if not body.get("ok"):
        log.warning("channel: telegram said no: %s", body.get("description"))
        return False
    return True


def site_url():
    """The site's own address, from WEB_BASE_URL through config, so a new domain is one
    variable and no code change."""
    from . import config

    return (getattr(config, "SITE_URL", "") or DEFAULT_SITE_URL).rstrip("/")


def post(text):
    """Queue one message. Returns False when the channel is off.

    The site's link goes on its own line at the end of every post, so one place adds it
    and no event can be written without it.
    """
    global _thread
    if not enabled() or not text:
        return False
    link = site_url()
    if link:
        text = "%s\n\n%s" % (text.strip(), link)
    with _lock:
        if _thread is None:
            _thread = threading.Thread(target=_worker, name="channel", daemon=True)
            _thread.start()
    try:
        _queue.put_nowait(text.strip())
        return True
    except queue.Full:
        # a burst bigger than this is not worth holding the site for
        log.warning("channel: queue full, dropping one post")
        return False


# ---------------------------------------------------------------- the events
#
# One template for all of them: a short headline with one emoji, the one detail that
# matters on its own line, a quiet closing line with the brand, then the site link last.
# The blank lines are part of the design: they are what keeps a post from reading as a
# wall of text in the channel.

def _compose(headline, detail="", closing=NAME):
    lines = [headline]
    if detail:
        lines += ["", detail]
    if closing:
        lines += ["", closing]
    return "\n".join(lines)


def account():
    """A new account joined. No name, no username, no phone: nothing that identifies him."""
    return post(_compose("✨ انضم عضو جديد",
                         "الحساب جاهز، ويمكنه إنشاء الأفلام الآن"))


def film(seconds):
    """A film finished. No title: it may not be his to publish."""
    return post(_compose("🎥 فيلم جديد جاهز", "المدة: %s" % duration(seconds)))


def film_started(seconds):
    """A film was asked for and is on its way. No idea, no title, no owner."""
    return post(_compose("🎬 بدأ إنتاج فيلم جديد", "المدة: %s" % duration(seconds)))


def film_failed(seconds, refunded=0):
    """A film did not finish. The attempt goes back, and the line says so once."""
    detail = "المدة: %s" % duration(seconds)
    if int(refunded or 0):
        detail += " · أُعيدت المحاولة"
    return post(_compose("⚠️ لم يكتمل فيلم", detail))


def refunded(attempts_back):
    """A film was called off and its attempt went back. Nothing else about it."""
    detail = ("أُعيدت %s" % attempts(attempts_back)) if int(attempts_back or 0) else ""
    return post(_compose("↩️ أُلغي فيلم قبل بدئه", detail))


def code(points_value, today=None):
    """Someone redeemed a code: the points that were added, and today's count.

    Worded as points added, never as a sale: a code can be given away, and the post
    does not know how it left his hands.
    """
    detail = "أُضيفت %s" % attempts(points_value)
    if today:
        detail += " · استخدمه اليوم %s" % people(today)
    return post(_compose("🪙 استُخدم رمز", detail))


def new_code(points_value, minutes, kind="frequent"):
    """A new code went out, posted only when the terms are new.

    The frequent code is reissued on a short cadence, and posting every one of them would
    turn the channel into a code feed. So: one post for the daily code, and one whenever
    the value or the window changes. Nothing here is on a timer of its own.
    """
    from . import store

    stamp = "%s|%s" % (int(points_value or 0), int(minutes or 0))
    key = "channel_code_terms_%s" % ("daily" if kind == "daily" else "frequent")
    if kind != "daily" and store.get_setting(key) == stamp:
        return False
    store.set_setting(key, stamp)
    window = "%d دقيقة" % int(minutes) if int(minutes or 0) == 1 else "%d دقائق" % int(minutes or 0)
    return post(_compose("🆕 رمز جديد في المجموعة",
                         "القيمة: %s · صالح %s" % (attempts(points_value), window)))


def code_minted(code, value_text, films_line):
    """A code was made: the code itself, what it gives, and how to use it once.

    Not a sale. He can mint a code long before anyone pays for it, so the post says
    what the code gives and nothing about money, and carries no name at all.
    """
    from . import style

    return post(_compose("%s رمز جديد" % style.POINTS,
                         style.code_body(code, value_text, films_line)))


def update(text):
    """A note he writes himself, posted as it is, inside the same template."""
    return post(_compose("📣 إعلان", (text or "").strip()[:900]))


def account_deleted():
    """An account was deleted on its owner's request. Nothing that identifies him."""
    return post(_compose("👋 حُذف حساب بطلب صاحبه"))


# ---------------------------------------------------------------- wording

def escape(text):
    return (text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def attempts(n):
    n = int(n or 0)
    if n == 1:
        return "محاولة واحدة"
    if n == 2:
        return "محاولتان"
    if 3 <= n <= 10:
        return "%d محاولات" % n
    return "%d محاولة" % n


def people(n):
    """Arabic counting for people: شخص واحد, شخصان, 3-10 أشخاص, 11+ شخصًا."""
    n = int(n or 0)
    if n == 1:
        return "شخص واحد"
    if n == 2:
        return "شخصان"
    if 3 <= n <= 10:
        return "%d أشخاص" % n
    return "%d شخصًا" % n


def duration(seconds):
    seconds = int(round(float(seconds or 0)))
    if seconds < 60:
        return "%d ثانية" % seconds
    minutes = seconds // 60
    rest = seconds % 60
    if not rest:
        return "%d دقيقة" % minutes
    return "%d دقيقة و%d ثانية" % (minutes, rest)
