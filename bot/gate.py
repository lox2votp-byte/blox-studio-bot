"""The join gate, in one place so the bot and the site cannot disagree.

Every chat in REQUIRED_CHATS must pass, all of them, not the first. Each chat is asked
of the bot that is an admin there: the activation bot for the chats listed in
GATE_ACTIVATION_CHATS (channels), the film bot for the rest (groups). A chat nobody can
check fails open and says why in the log: our own misconfiguration must never lock a
person out of his films.
"""
import asyncio
import json
import logging
import urllib.parse
import urllib.request

from . import config

log = logging.getLogger(__name__)

JOINED = ("member", "administrator", "creator")
BUTTON = "انضم إلى %s"


def enabled():
    return bool(config.REQUIRED_CHATS)


def required():
    return list(config.REQUIRED_CHATS)


def same_chat(one, other):
    return str(one).strip().lstrip("@").lower() == str(other).strip().lstrip("@").lower()


def activation_checks(chat):
    """Does the activation bot own the membership check for this chat?"""
    return any(same_chat(chat, listed) for listed in config.GATE_ACTIVATION_CHATS)


def _activation_token():
    from .webapp import settings

    return settings.ACTIVATION_TOKEN


def token_for(chat):
    """(token, who). The bot that can see this chat, or (None, why not)."""
    if activation_checks(chat):
        token = _activation_token()
        if not token:
            return None, "the activation bot owns %s but no activation token is set" % chat
        return token, "activation"
    token = config.TOKEN
    if not token:
        return None, "no film bot token to check %s" % chat
    return token, "film"


async def call(token, method, **params):
    """One raw Telegram call. No client and no loop, so the bot and the site share it."""
    url = "https://api.telegram.org/bot%s/%s" % (token, method)
    payload = urllib.parse.urlencode(params).encode()

    def go():
        req = urllib.request.Request(url, data=payload, method="POST")
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read())

    answer = await asyncio.to_thread(go)
    if not answer.get("ok"):
        raise RuntimeError(answer.get("description") or "telegram said no")
    return answer.get("result") or {}


async def joined(chat, user_id):
    """Is this person in that chat? Raises when the check itself cannot be made."""
    token, who = token_for(chat)
    if not token:
        raise RuntimeError(who)
    result = await call(token, "getChatMember", chat_id=chat, user_id=user_id)
    if result.get("status") in JOINED:
        return True
    return bool(result.get("is_member"))


async def missing(user_id):
    """(missing, detail). Every chat is checked; detail means the check failed, not the person.

    One unanswerable chat stops the whole gate from blocking: we return no missing list and
    the reason, and the caller lets the person through.
    """
    if not user_id:
        return [], "no Telegram id to check"
    out = []
    for chat in required():
        try:
            if not await joined(chat, user_id):
                out.append(chat)
        except Exception as exc:
            return [], "could not check %s: %s" % (chat, exc)
    return out, None


async def describe(chat):
    """{chat, label, url, kind} for one chat, from the bot that can see it."""
    token, who = token_for(chat)
    info, url = {}, None
    if str(chat).startswith("@"):
        url = "https://t.me/%s" % str(chat).lstrip("@")
    if token:
        try:
            info = await call(token, "getChat", chat_id=chat)
        except Exception:
            log.warning("gate: %s could not read %s", who, chat, exc_info=True)
        if info:
            url = info.get("invite_link") or url
            if not url and info.get("username"):
                url = "https://t.me/%s" % info["username"]
            if not url:
                try:
                    made = await call(token, "createChatInviteLink", chat_id=chat)
                    url = made.get("invite_link")
                except Exception:
                    log.warning("gate: no invite link for %s", chat, exc_info=True)
    kind = "group" if (info.get("type") in ("group", "supergroup")) else "channel"
    title = (info.get("title") or "").strip() or str(chat).lstrip("@")
    return {"chat": chat, "kind": kind, "title": title, "url": url,
            "label": BUTTON % title}


async def describe_all(chats):
    """One entry per chat, in the order REQUIRED_CHATS lists them."""
    return [await describe(chat) for chat in chats]


async def report(user_id):
    """Everything a caller needs to draw the gate: ok, missing, buttons, reason."""
    if not enabled():
        return {"on": False, "ok": True, "missing": [], "buttons": []}
    gone, detail = await missing(user_id)
    if detail:
        log.warning("gate: %s", detail)
        return {"on": True, "ok": True, "missing": [], "buttons": [], "detail": detail}
    if not gone:
        return {"on": True, "ok": True, "missing": [], "buttons": []}
    return {"on": True, "ok": False, "missing": gone,
            "buttons": await describe_all(gone)}
