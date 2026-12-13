"""OpenRouter: fresh narration, metadata, and new ideas when a key is present.

Everything here is optional. With no key, or on any error, the caller falls back to
the hand-written pool and the idea's own text, so a film never depends on the API.
"""
import json
import logging
import urllib.error
import urllib.request

from . import config

log = logging.getLogger(__name__)

URL = "https://openrouter.ai/api/v1/chat/completions"


def _free_model():
    return str(config.OPENROUTER_MODEL or "").endswith(":free")


def available():
    """A key alone is not enough: without an explicit opt-in only free models run."""
    if not config.OPENROUTER_KEY:
        return False
    if not _free_model() and not config.OPENROUTER_ALLOW_PAID:
        log.warning(
            "openrouter model %r is not a free model; set OPENROUTER_ALLOW_PAID=1 to use it "
            "with a key that has a credit limit. Falling back to the built-in pool.",
            config.OPENROUTER_MODEL,
        )
        return False
    return True


def _chat(messages, max_tokens=900, temperature=0.8):
    body = json.dumps({
        "model": config.OPENROUTER_MODEL,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
    }).encode("utf-8")
    req = urllib.request.Request(
        URL,
        data=body,
        headers={
            "Authorization": "Bearer %s" % config.OPENROUTER_KEY,
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/telegram-3d-bot",
            "X-Title": "telegram-3d-bot",
        },
    )
    with urllib.request.urlopen(req, timeout=8) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    usage = payload.get("usage") or {}
    log.info(
        "openrouter %s: tokens in=%s out=%s total=%s cost=%s",
        payload.get("model") or config.OPENROUTER_MODEL,
        usage.get("prompt_tokens"),
        usage.get("completion_tokens"),
        usage.get("total_tokens"),
        usage.get("total_cost", usage.get("cost", "n/a")),
    )
    message = ((payload.get("choices") or [{}])[0] or {}).get("message") or {}
    text = message.get("content") or message.get("reasoning") or ""
    if isinstance(text, list):   # some providers return content parts
        text = "".join(str(p.get("text", "")) if isinstance(p, dict) else str(p) for p in text)
    if not text:
        raise ValueError("the model returned no text")
    return str(text).strip()


def _json_block(text):
    """Models like to wrap JSON in a fence or add a sentence; take the object."""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("no JSON object in the reply")
    return json.loads(text[start:end + 1])


def write_lines(idea, beats, seconds):
    """Fresh Modern Standard Arabic narration, one line per shot, same length budget."""
    target = int(round(seconds * config.WORDS_PER_SECOND))
    rule = idea.get("rule", "")
    blurb = idea.get("blurb", "")
    shape = "\n".join("%d. %s" % (i + 1, b["text"]) for i, b in enumerate(beats))
    prompt = (
        "أنت كاتب قصص رعب قصيرة بالعربية الفصحى لأفلام عمودية.\n"
        "اكتب سرداً جديداً لنفس الفكرة، سطراً واحداً لكل لقطة، بنفس عدد الأسطر المطلوب.\n"
        "القاعدة الثابتة: %s\nالملخص: %s\n"
        "الأسطر الحالية (لا تنسخها، اكتب صياغة جديدة بنفس البنية):\n%s\n\n"
        "الشروط: فصحى فقط بلا دارجة، جمل قصيرة، كل سطر بين 5 و12 كلمة، "
        "المجموع نحو %d كلمة، آخر سطرين يحملان الكشف والنتيجة، بلا أسماء أعلام جديدة.\n"
        "أعد JSON فقط بالشكل: {\"lines\": [\"...\", \"...\"]} بعدد %d سطراً."
    ) % (rule, blurb, shape, target, len(beats))
    try:
        data = _json_block(_chat([{"role": "user", "content": prompt}], max_tokens=700))
        lines = [str(x).strip() for x in data.get("lines", []) if str(x).strip()]
        if len(lines) != len(beats):
            log.info("openrouter: %d lines for %d shots, keeping the pool text", len(lines), len(beats))
            return None
        if any(len(line.split()) < 3 for line in lines):
            return None
        return lines
    except Exception as exc:
        log.warning("openrouter lines failed: %s", exc)
        return None


def write_meta(idea, lines):
    """Title, description and hashtags for the finished film."""
    prompt = (
        "هذه أسطر فيلم رعب قصير بالعربية الفصحى:\n%s\n\n"
        "اكتب عنواناً قصيراً بلا مبالغة، ووصفاً في سطرين يذكر المكان والقاعدة وما يحدث، "
        "وخمسة هاشتاغات عربية مناسبة. أعد JSON فقط بالشكل: "
        "{\"title\": \"...\", \"description\": \"...\", \"hashtags\": [\"#...\"]}"
    ) % "\n".join(lines)
    try:
        data = _json_block(_chat([{"role": "user", "content": prompt}], max_tokens=500, temperature=0.7))
        title = str(data.get("title", "")).strip()
        desc = str(data.get("description", "")).strip()
        tags = [str(t).strip() for t in data.get("hashtags", []) if str(t).strip()]
        if not title or not desc:
            return None
        return {"title": title, "description": desc, "hashtags": " ".join(tags[:6])}
    except Exception as exc:
        log.warning("openrouter meta failed: %s", exc)
        return None
