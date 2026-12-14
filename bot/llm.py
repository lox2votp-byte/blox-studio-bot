"""Text from a model: fresh narration, metadata, and new ideas.

Two providers, Gemini first and OpenRouter as the fallback, so a throttled Gemini does
not stall a film. Everything here is optional: with no key, or on any error, the caller
falls back to the hand-written pool and the idea's own text, so a film never depends
on the API.
"""
import json
import re
import logging
import threading
import time
import urllib.error
import urllib.request

from . import config

log = logging.getLogger(__name__)

URL = "https://openrouter.ai/api/v1/chat/completions"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GEMINI_URL = ("https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent")
# Cloudflare sits in front of both of these APIs and answers error 1010 to a request that
# sends no User-Agent, which is exactly what urllib sends by default. The key was never
# the problem: the request looked like a bot before it ever reached the provider.
UA = "BLOXSTUDIO/1.0 (+https://blox-studio-bot.fadehost.app)"


class RateLimited(RuntimeError):
    """The provider said 429. Never retried on the same provider: the next one serves."""


def gemini_model():
    """The Gemini text model: configured, or the voice model without its -tts suffix."""
    import re

    named = (getattr(config, "GEMINI_TEXT_MODEL", "") or "").strip()
    if named:
        return named
    return re.sub(r"-tts$", "", str(config.TTS_MODEL or "")).strip()


def _free_model():
    return str(config.OPENROUTER_MODEL or "").endswith(":free")


def openrouter_ready():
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


def groq_ready():
    """Groq needs only its key: the free plan carries the budget, no card."""
    return bool(config.GROQ_KEY)


def gemini_ready():
    return bool(config.GEMINI_API_KEY and gemini_model())


def providers():
    """The text providers, best first: OpenRouter, then Gemini. Only the usable ones.

    OpenRouter goes first because it answers in seconds when it answers at all, while a
    Gemini call on an exhausted key costs its whole timeout before the fallback starts.
    Which one served is still written to the log.
    """
    out = []
    if groq_ready():
        out.append(("groq", config.GROQ_MODEL))
    if openrouter_ready():
        out.append(("openrouter", config.OPENROUTER_MODEL))
    if gemini_ready():
        out.append(("gemini", gemini_model()))
    return out


def available():
    """Any provider at all: with none, the caller falls back to the built-in pool."""
    return bool(providers())


LAST = {"provider": "", "model": ""}


def last_provider():
    """Who served the last call, for a caller that has to say it in its own log line."""
    return LAST["provider"], LAST["model"]


def _chat(messages, max_tokens=900, temperature=0.8, timeout=None):
    """The first provider that answers serves. A 429 moves on instead of retrying.

    Groq goes first when its key is there, then OpenRouter, then Gemini. Which one
    served is written to the log. `timeout` caps each provider's own call, so a caller
    with a wall-clock budget passes what it can afford instead of the defaults.
    """
    chain = providers()
    if not chain:
        raise RuntimeError("لا يوجد مزوّد نصي متاح: لا مفتاح Gemini و لا OpenRouter.")
    reasons = []
    for name, model in chain:
        try:
            if name == "groq":
                text = _groq_chat(messages, max_tokens, temperature, timeout)
            elif name == "gemini":
                text = _gemini_chat(messages, max_tokens, temperature, timeout)
            else:
                text = _openrouter_chat(messages, max_tokens, temperature, timeout)
            LAST["provider"], LAST["model"] = name, model
            log.info("llm: served by %s (%s)", name, model)
            return text
        except Exception as exc:
            reasons.append("%s: %s" % (name, exc))
            log.warning("llm: %s did not answer (%s)%s", name, exc,
                        ", moving on" if name != chain[-1][0] else "")
    raise RuntimeError("تعذّر توليد النص: " + "؛ ".join(reasons))


def _gemini_chat(messages, max_tokens, temperature, timeout=None):
    """One Gemini text call. A 429 is final for this provider, not something to retry."""
    prompt = "\n\n".join(str(m.get("content") or "") for m in messages if m.get("content"))
    body = json.dumps({
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"maxOutputTokens": int(max_tokens),
                             "temperature": float(temperature)},
    }).encode("utf-8")
    url = GEMINI_URL % gemini_model()
    req = urllib.request.Request(url, data=body, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("x-goog-api-key", config.GEMINI_API_KEY)
    try:
        with urllib.request.urlopen(req, timeout=float(timeout or 8)) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read()[:200].decode("utf-8", "replace")
        if exc.code == 429:
            raise RateLimited("429 too many requests")
        raise RuntimeError("HTTP %s: %s" % (exc.code, detail))
    candidates = payload.get("candidates") or []
    parts = (((candidates[0] or {}).get("content") or {}).get("parts") or []) if candidates else []
    text = "".join(str(p.get("text") or "") for p in parts if isinstance(p, dict))
    if not text:
        raise ValueError("the model returned no text")
    return text.strip()


def _groq_chat(messages, max_tokens=900, temperature=0.8, timeout=None):
    """One Groq call, OpenAI-compatible. Asks for JSON first, retries plain if refused.

    Groq's models differ in whether they accept response_format, so a 400 that names it
    is not a failure: the same request goes again without it and the caller still parses
    the JSON out of the text.
    """
    # gpt-oss spends its budget thinking before it writes: 20 tokens bought an empty
    # answer, so the floor is generous and the caller's own budget wins above it
    max_tokens = max(int(max_tokens), 1200)

    def send(json_format):
        body = {"model": config.GROQ_MODEL, "messages": messages,
                "max_tokens": int(max_tokens), "temperature": float(temperature)}
        if json_format:
            body["response_format"] = {"type": "json_object"}
        req = urllib.request.Request(
            GROQ_URL, data=json.dumps(body).encode("utf-8"),
            headers={"Authorization": "Bearer %s" % config.GROQ_KEY,
                     "Content-Type": "application/json",
                     "Accept": "application/json",
                     "User-Agent": UA},
        )
        with urllib.request.urlopen(req, timeout=float(timeout or 8)) as resp:
            return json.loads(resp.read().decode("utf-8"))

    try:
        payload = send(True)
    except urllib.error.HTTPError as exc:
        detail = exc.read()[:300].decode("utf-8", "replace")
        if exc.code == 429:
            raise RateLimited("429 too many requests")
        if exc.code != 400:
            raise RuntimeError("HTTP %s: %s" % (exc.code, detail))
        # gpt-oss-120b refuses JSON mode with "Failed to generate JSON / Failed to
        # validate JSON", which never names response_format, so a guard that waits for
        # that word never fires: any 400 gets one plain retry before the provider is
        # dropped from the chain.
        log.info("groq 400 (%s), retrying without response_format", detail[:120])
        try:
            payload = send(False)
        except urllib.error.HTTPError as exc2:
            detail2 = exc2.read()[:300].decode("utf-8", "replace")
            if exc2.code == 429:
                raise RateLimited("429 too many requests")
            raise RuntimeError("HTTP %s: %s" % (exc2.code, detail2))
    usage = payload.get("usage") or {}
    log.info("groq %s: tokens in=%s out=%s total=%s",
             payload.get("model") or config.GROQ_MODEL,
             usage.get("prompt_tokens"), usage.get("completion_tokens"),
             usage.get("total_tokens"))
    message = ((payload.get("choices") or [{}])[0] or {}).get("message") or {}
    text = message.get("content") or ""
    if not text:
        raise ValueError("the model returned no text")
    return str(text).strip()


def _openrouter_chat(messages, max_tokens=900, temperature=0.8, timeout=None):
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
            "Accept": "application/json",
            "User-Agent": UA,
        },
    )
    with urllib.request.urlopen(req, timeout=float(timeout or 8)) as resp:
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
    # content only: "reasoning" is the model thinking aloud, not its answer. Using it as
    # the answer is how prose narration and a missing idea JSON looked like success.
    text = message.get("content") or ""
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
    try:
        return json.loads(text[start:end + 1])
    except Exception:
        # a fence, a trailing comma, a stray word: take the object if it can be repaired
        body = text[start:end + 1]
        body = body.replace("\u201c", '"').replace("\u201d", '"').replace("\u2018", "'")
        body = re.sub(r",\s*([}\]])", r"\1", body)
        return json.loads(body)


def _lines_from_text(text, wanted):
    """The narration when the model answers in plain lines instead of JSON.

    "no JSON object in the reply" used to lose a perfectly good answer: if the reply is
    clearly the lines (numbered, bulleted, or one per line), take them.
    """
    rows = []
    for raw in str(text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        line = re.sub(r"^\s*(?:[-*•]|\d+[.)\u0660-\u0669]*)\s*", "", line)
        line = line.strip().strip('"').strip("«»").strip()
        if len(line.split()) >= 3:
            rows.append(line)
    if wanted and len(rows) > wanted:
        rows = rows[:wanted]
    return rows


# only sentence ends: the Arabic comma is a pause inside a sentence, and splitting on it
# turned one line into two and made a five-shot paragraph look like six
SENTENCE_END = re.compile(r"(?<=[.!?\u061f])\s+")


def _sentences(rows, wanted):
    """Split a paragraph into the lines the shots need.

    The free model answered with one paragraph for five shots, and the whole narration was
    thrown away for the pool text because one line is not five. A paragraph is still the
    narration: split on sentence ends first, then on the Arabic comma, and keep the order.
    """
    out = list(rows)
    for splitter in (SENTENCE_END, re.compile(r"(?<=\u060c)\s*")):
        if len(out) >= wanted:
            break
        grown = []
        for row in out:
            parts = [x.strip() for x in splitter.split(row) if x.strip()]
            grown.extend(parts if len(parts) > 1 else [row])
        out = grown
    return out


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
        "المجموع نحو %d كلمة، آخر سطرين يحملان الكشف والنتيجة، بلا أسماء أعلام جديدة، "
        "بلا تشكيل (اكتب الكلمات بلا حركات).\n"
        "أعد JSON فقط بالشكل: {\"lines\": [\"...\", \"...\"]} بعدد %d سطراً."
    ) % (rule, blurb, shape, target, len(beats))
    try:
        answer = _chat([{"role": "user", "content": prompt}], max_tokens=700)
        try:
            data = _json_block(answer)
            lines = [str(x).strip() for x in data.get("lines", []) if str(x).strip()]
        except Exception:
            # not JSON: take the lines themselves rather than lose the narration
            lines = _lines_from_text(answer, len(beats))
            log.info("llm: narration came as plain lines (%d), not JSON", len(lines))
        if len(lines) != len(beats):
            # a paragraph is not a failure: split it into the lines the shots need
            spread = _sentences(lines, len(beats))
            if len(spread) >= len(beats):
                spread = spread[:len(beats)]
                log.info("llm: %d lines for %d shots, split into %d", len(lines), len(beats), len(spread))
                lines = spread
            else:
                log.info("llm: %d lines for %d shots after splitting, keeping the pool text",
                         len(spread), len(beats))
                return None
        if any(len(line.split()) < 3 for line in lines):
            log.info("llm: a line is shorter than three words, keeping the pool text")
            return None
        return lines
    except Exception as exc:
        log.warning("llm lines failed: %s", exc)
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


# ---------------------------------------------------------------- ideas for one word

_IDEA_PROMPT = (
    "أنت كاتب أفلام رعب قصيرة عمودية بالعربية الفصحى لاستوديو BLOX STUDIO.\n"
    "الزائر كتب: «%s»\n\n"
    "هذه أفكار الاستوديو الجاهزة، وكل واحدة منها مكان حقيقي في محرك الرندر:\n%s\n\n"
    "اختر %d منها فقط، وأعد كتابة عنوانها وملخصها بحيث تكون مستوحاة من كلمة الزائر، "
    "مع البقاء في مكان الفكرة نفسه و على قاعدتها.\n"
    "العنوان: من ثلاث إلى خمس كلمات، بلا مبالغة.\n"
    "الملخص: جملتان بالفصحى، المكان ثم القاعدة ثم ما يحدث، بلا أسماء أعلام، "
    "وبلا مكان أو علامة غير مذكورة في اللائحة.\n"
    "أعد JSON فقط بالشكل: "
    "{\"ideas\": [{\"slug\": \"...\", \"title\": \"...\", \"blurb\": \"...\"}]}"
)


def _idea_pool():
    """The catalog, imported here so this module keeps its single dependency on config."""
    from . import ideas as _ideas

    return _ideas.catalog()


def _idea_rows(pool):
    rows = []
    for idea in pool:
        rows.append("- %s: %s — %s · %s" % (
            idea["slug"], idea.get("title", ""), idea.get("place", ""),
            (idea.get("blurb") or idea.get("rule") or "").strip()))
    return "\n".join(rows)


_FENCE = re.compile(r"```(?:json|JSON)?\s*(.+?)```", re.S)


def _objects(text):
    """Every top-level {...} in a reply, braces balanced and strings respected."""
    out, depth, start, in_str, esc = [], 0, -1, False, False
    for i, ch in enumerate(text):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}" and depth:
            depth -= 1
            if depth == 0 and start >= 0:
                out.append(text[start:i + 1])
                start = -1
    return out


def _json_any(text):
    """The JSON in a reply even when it is fenced or wrapped in a sentence.

    The free OpenRouter model answers in prose around its JSON, and often inside a
    code fence. "no JSON object in the reply" threw that away and lost a usable
    answer, so a fenced block is read first, then every balanced object in order.
    """
    raw = str(text or "")
    for match in _FENCE.finditer(raw):
        try:
            return json.loads(match.group(1).strip())
        except Exception:
            continue
    for candidate in _objects(raw):
        try:
            return json.loads(candidate)
        except Exception:
            try:
                return _json_block(candidate)
            except Exception:
                continue
    return _json_block(raw)      # last: the old behaviour, so the error reads the same


def _bounded(fn, seconds, *args, **kwargs):
    """A provider that never answers must not hold the request: run it, wait, walk away.

    The socket timeouts cover a slow server; they do not cover a stuck DNS lookup or a
    TLS handshake that stalls. This puts a wall-clock lid on the whole call.
    """
    box = {}

    def run():
        try:
            box["value"] = fn(*args, **kwargs)
        except Exception as exc:      # noqa: BLE001  (re-raised on the caller's thread)
            box["error"] = exc

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    worker.join(max(0.1, float(seconds)))
    if worker.is_alive():
        raise TimeoutError("the model did not answer within %.1fs" % float(seconds))
    if "error" in box:
        raise box["error"]
    return box.get("value")


def _pick_ideas(text, by_slug, count, taken=()):
    """The ideas the reply named that the catalog really has, and why the rest went.

    A slug the catalog does not have is dropped, never passed on: the pipeline renders
    the catalog idea, so a made-up one would fail at prepare time, after the visitor
    already pressed the button.
    """
    picked, problems = [], []
    try:
        data = _json_any(text)
    except Exception as exc:
        return picked, ["no JSON in the reply: %s" % exc]
    for raw in (data.get("ideas") or []):
        if not isinstance(raw, dict):
            continue
        slug = str(raw.get("slug") or "").strip()
        if slug not in by_slug:
            problems.append("unknown idea %r" % (slug,))
            continue
        if slug in taken or any(p["slug"] == slug for p in picked):
            continue
        title = str(raw.get("title") or "").strip()[:40]
        blurb = str(raw.get("blurb") or "").strip()
        if not title or not blurb:
            problems.append("%s: empty title or blurb" % slug)
            continue
        picked.append({"slug": slug, "title": title, "blurb": blurb})
        if len(picked) >= count:
            break
    return picked, problems


def ideas_for(word, count=3, catalog=None, budget=10.0):
    """`count` of the pool's own ideas, rewritten in the theme of one word.

    The model writes the words only: each slug it returns must already be in the
    catalog, because the pipeline renders the catalog idea, not the sentence. When the
    reply is short or names something we do not have, one repair ask spells out the
    slugs that are allowed, but only if there is time left in the budget.

    `budget` is wall-clock seconds for the whole call, both providers included: a dead
    provider must cost the person a few seconds, not two minutes, because the caller
    has a catalog to fall back on.
    """
    word = " ".join(str(word or "").split())[:40]
    if not word:
        raise ValueError("لا توجد كلمة.")
    pool = list(catalog if catalog is not None else _idea_pool())
    if not pool:
        raise RuntimeError("لا توجد أفكار في الكتالوج.")
    by_slug = {i["slug"]: i for i in pool}
    count = max(1, min(int(count or 3), len(pool)))
    deadline = time.monotonic() + max(3.0, float(budget))

    def left():
        return deadline - time.monotonic()

    prompt = _IDEA_PROMPT % (word, _idea_rows(pool), count)
    # half the budget per provider, so Gemini timing out still leaves OpenRouter a turn
    per = max(2.0, min(5.0, left() / 2.0))
    text = _bounded(_chat, left(), [{"role": "user", "content": prompt}],
                    max_tokens=800, temperature=0.9, timeout=per)
    picked, problems = _pick_ideas(text, by_slug, count)
    if len(picked) < count and left() >= 4.0:
        taken = [p["slug"] for p in picked]
        left_slugs = [s for s in by_slug if s not in taken]
        ask = ("%s\n\nجوابك السابق رُفض: %s\nاختر %d من هذه الأسماء فقط: %s\nأعد JSON فقط."
               % (prompt, "؛ ".join(problems[:4]) or "أفكار ناقصة",
                  count - len(picked), ", ".join(left_slugs)))
        try:
            more, _ = _pick_ideas(
                _bounded(_chat, max(1.0, left() - 0.5),
                         [{"role": "user", "content": ask}],
                         max_tokens=800, temperature=0.7,
                         timeout=max(2.0, min(5.0, left() - 1.0))),
                by_slug, count - len(picked), taken)
            picked.extend(more)
        except Exception as exc:
            log.warning("ideas_for repair skipped or failed: %s", exc)
    if not picked:
        raise RuntimeError("لم يُعد النموذج فكرة من الكتالوج.")
    return picked
