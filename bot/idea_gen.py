"""Ask OpenRouter for new ideas in the kit's own world, and validate them before use."""
import json
import logging
import pathlib
import re

from . import config, director, kit, llm

log = logging.getLogger(__name__)

LOCATIONS = {
    "breakwater": "منارة وميناء ليلي (marks: jetty, lantern, stair)",
    "nightPlatform": "رصيف محطة قطار مهجورة (platform, bench, tunnel)",
    "glasshouse": "بيت زجاجي على الساحل (aisle, beds, glass)",
    "tenementStairs": "درج عمارة قديمة (entry, landing, upper)",
    "pictureHouse": "سينما قديمة (aisle, screen, frontRow)",
    "shutterBazaar": "سوق مغلق ليلاً (lane, shutter, passage)",
    "cliffCemetery": "مقبرة على الجرف (path, stones, arch)",
    "basaltCistern": "صهريج حجري تحت الأرض (ledge, well, columns)",
    "cablehouse": "محطة تلفريك (lift, terrace, drop)",
    "serviceTunnel": "نفق صيانة (entrance, elbow, warning)",
}


def _slug(title, n):
    base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:24]
    return "gen-%s-%d" % (base or "idea", n)


def vocabulary(kit_dir=None):
    """Every location the kit really has, with its look and its own marks.

    Read from the kit itself, never described in prose: a model told "upper" for the
    picture house writes "upper", and the film dies two hours into a render.
    """
    out = {}
    for loc, blurb in LOCATIONS.items():
        marks, look = kit.marks_for(kit_dir or config.KIT_DIR, loc)
        if marks:
            out[loc] = {"marks": sorted(marks), "look": look, "blurb": blurb}
    return out


def _prompt(count, vocab, cast, monsters):
    rows = []
    for loc, item in vocab.items():
        rows.append("- %s: %s · العلامات المسموحة: %s"
                    % (loc, item["blurb"], ", ".join(item["marks"])))
    return (
        "أنت كاتب أفكار أفلام رعب قصيرة عمودية (30 ثانية) بالعربية الفصحى.\n"
        "اكتب %d أفكار أصلية، كل فكرة داخل مكان واحد من هذه الأماكن فقط:\n%s\n\n"
        "الشخصيات المتاحة: %s\nالمخلوقات المتاحة (اختيارية): %s\n\n"
        "كل فكرة: قاعدة واضحة تُقال في السطر الأول، وتفصيل مادي واحد يتغير معناه في النهاية، "
        "و6 أسطر فصحى قصيرة (5 إلى 12 كلمة للسطر)، بلا أسماء أعلام.\n"
        "الأماكن و علاماتها مأخوذة من محرك الرندر: استخدم اسم المكان و اسم العلامة كما هما "
        "بالضبط، و لا تخترع اسمًا غير مذكور.\n"
        "أعد JSON فقط:\n"
        "{\"ideas\": [{\"title\": \"...\", \"location\": \"breakwater\", \"rule\": \"...\", "
        "\"blurb\": \"المكان: ... القاعدة: ... ما يحدث: ...\", \"cast\": \"cableTech\", "
        "\"monster\": \"veilWidow\" أو null, \"lines\": [\"...\", \"...\", \"...\", \"...\", \"...\", \"...\"]}]}"
    ) % (count, "\n".join(rows), ", ".join(cast), ", ".join(monsters))


def _repair_prompt(prompt, problems, vocab):
    """The second ask: the same brief, plus exactly what was wrong, and the real names."""
    names = "\n".join("- %s: %s" % (loc, ", ".join(item["marks"])) for loc, item in vocab.items())
    return (
        "%s\n\n"
        "جوابك السابق رُفض لهذه الأسباب:\n%s\n\n"
        "أسماء العلامات المسموحة لكل مكان، كما هي في المحرك:\n%s\n\n"
        "أعد كتابة الأفكار بحيث لا تظهر أي علامة غير هذه، و أعد JSON فقط."
        % (prompt, "\n".join("- %s" % p for p in problems[:6]), names)
    )


def _repair_marks(idea, marks, notes):
    """Put the idea's marks back inside the location's own names, and keep the idea.

    The model invents a mark now and then ("upper" in the cinema, "tunnel" on the
    breakwater). One wrong name is no reason to throw away a good idea: the mark is
    replaced with the location's first real one, and the substitution is logged.
    """
    good = list(marks) or []
    fallback = good[0] if good else None

    def fix(value):
        if not value or value in good:
            return value
        if not fallback:
            return None
        notes.append("%s -> %s" % (value, fallback))
        return fallback

    for beat in idea.get("beats") or []:
        for holder in (beat.get("hero"), beat.get("other")):
            if isinstance(holder, dict) and "mark" in holder:
                fixed = fix(holder.get("mark"))
                if fixed:
                    holder["mark"] = fixed
                else:
                    holder.pop("mark", None)
    for preset in (idea.get("presets") or {}).values():
        for key in ("mark", "tgtMark"):
            if preset.get(key):
                fixed = fix(preset[key])
                if fixed:
                    preset[key] = fixed
                else:
                    preset.pop(key, None)
    if isinstance(idea.get("monster"), dict) and idea["monster"].get("mark"):
        fixed = fix(idea["monster"]["mark"])
        if fixed:
            idea["monster"]["mark"] = fixed
        else:
            idea["monster"].pop("mark", None)
    return idea


def _accept(data, vocab, cast, monsters, out_dir, count, written, problems):
    """Validate what came back, write what passes, collect why the rest did not."""
    for raw in (data.get("ideas") or [])[:count]:
        try:
            loc = raw.get("location")
            if loc not in vocab:
                problems.append("unknown location %r" % (loc,))
                continue
            lines = [str(x).strip() for x in raw.get("lines", [])][:6]
            if len(lines) != 6:
                problems.append("%s: needs exactly 6 lines, got %d" % (loc, len(lines)))
                continue
            monster = raw.get("monster") if raw.get("monster") in monsters else None
            idea = _assemble(raw, loc, lines, vocab[loc]["marks"], monster, cast)
            found = director.check_marks(idea, config.KIT_DIR)
            if found:
                # repair first: a mark the location does not have is replaced, not fatal
                notes = []
                real, _look = kit.marks_for(config.KIT_DIR, loc)
                idea = _repair_marks(idea, sorted(real), notes)
                if notes:
                    log.info("idea %r: marks repaired (%s)", raw.get("title"),
                             ", ".join(sorted(set(notes))))
                found = director.check_marks(idea, config.KIT_DIR)
            if found:
                problems.extend(found)
                continue
            written += 1
            path = out_dir / (_slug(str(raw.get("title", "")), written) + ".json")
            path.write_text(json.dumps(idea, ensure_ascii=False, indent=1), encoding="utf-8")
        except Exception as exc:
            problems.append("could not assemble one idea: %s" % exc)
    return written


def generate(count=6):
    """Write validated idea files into content/generated.

    Returns {"written": n, "provider": ..., "error": ...}: never a bare zero, so the
    caller can say what actually happened instead of "the provider did not answer".
    """
    result = {"written": 0, "provider": "", "error": ""}
    if not llm.available():
        result["error"] = "لا يوجد مزوّد نصي متاح: لا مفتاح Gemini و لا OpenRouter."
        return result
    vocab = vocabulary()
    cast = sorted(kit.cast_available(config.KIT_DIR))
    monsters = sorted(kit.monsters_available(config.KIT_DIR))
    if not vocab or not cast:
        # the kit is what the vocabulary comes from: without it, no idea can be checked
        result["error"] = ("لا يوجد كيت رندر في %s: منه تُقرأ أسماء الأماكن و العلامات، "
                           "فلا يمكن كتابة فكرة صالحة." % config.KIT_DIR)
        log.warning("idea generation skipped: no kit at %s", config.KIT_DIR)
        return result

    prompt = _prompt(count, vocab, cast, monsters)
    out_dir = config.CONTENT_DIR / "generated"
    out_dir.mkdir(parents=True, exist_ok=True)
    problems, written = [], 0
    try:
        text = llm._chat([{"role": "user", "content": prompt}], max_tokens=2600, temperature=0.95)
        result["provider"] = "%s/%s" % llm.last_provider()
        written = _accept(llm._json_block(text), vocab, cast, monsters, out_dir, count,
                          written, problems)
    except Exception as exc:
        problems.append("the first answer failed: %s" % exc)
        log.warning("idea generation failed: %s", exc)

    if written == 0 and problems:
        # one repair attempt, with the rejection fed back: the model can fix a name it
        # got wrong, but only if it is told which name
        log.info("idea generation rejected: %s; retrying once with the reasons", problems[:3])
        try:
            text = llm._chat([{"role": "user", "content": _repair_prompt(prompt, problems, vocab)}],
                             max_tokens=2600, temperature=0.7)
            result["provider"] = "%s/%s" % llm.last_provider()
            written = _accept(llm._json_block(text), vocab, cast, monsters, out_dir, count,
                              written, problems)
        except Exception as exc:
            problems.append("the repair answer failed: %s" % exc)
            log.warning("idea repair failed: %s", exc)

    result["written"] = written
    if written:
        log.info("idea generation: %d idea(s) written by %s", written, result["provider"])
    else:
        result["error"] = "لم تُقبل أي فكرة: %s" % "؛ ".join(problems[:3] or ["جواب فارغ"])
        log.warning("idea generation produced nothing via %s: %s",
                    result["provider"] or "no provider", problems[:3] or ["empty answer"])
    return result


def _assemble(raw, loc, lines, marks, monster, cast):
    mark_a = marks[0]
    mark_b = marks[1] if len(marks) > 1 else marks[0]
    hero = lambda mark, rot: {"cast": raw.get("cast") if raw.get("cast") in cast else cast[0],
                              "mark": mark, "off": [0, 0, 0], "rot": rot,
                              "pose": {"e": "neutral", "hy": .1}}
    looks = {"breakwater": ("brineMoon", "signalNight"), "nightPlatform": ("signalNight", "sodium"),
             "glasshouse": ("glassRain", "windowWarm"), "tenementStairs": ("ironBlue", "sodium"),
             "pictureHouse": ("signalNight", "sodium"), "shutterBazaar": ("sodium", "signalNight"),
             "cliffCemetery": ("dustDusk", "brineMoon"), "basaltCistern": ("ironBlue", "signalNight"),
             "cablehouse": ("dustDusk", "sodium"), "serviceTunnel": ("glassRain", "sodium")}
    look, look2 = looks.get(loc, ("brineMoon", "signalNight"))
    beats = [
        {"text": lines[0], "essential": True, "cam": "wide", "look": look, "hero": hero(mark_a, 3.0)},
        {"text": lines[1], "essential": False, "cam": "near", "look": look, "hero": hero(mark_a, 3.0)},
        {"text": lines[2], "essential": False, "cam": "face", "look": look2, "hero": hero(mark_b, 0.6)},
        {"text": lines[3], "essential": False, "cam": "near", "look": look, "alert": [0.15, 0.45], "hero": hero(mark_b, 3.0)},
        {"text": lines[4], "essential": True, "cam": "face", "look": look2, "alert": [0.5, 0.9], "hero": hero(mark_b, 0.5)},
        {"text": lines[5], "essential": True, "cam": "wide", "look": look, "alert": [1.0, 1.0], "hero": hero(mark_a, 3.0)},
    ]
    ess = sum(len(b["text"].split()) for b in beats if b["essential"]) / config.WORDS_PER_SECOND
    hi = sum(len(b["text"].split()) for b in beats) / config.WORDS_PER_SECOND
    durations = sorted({max(15, int(round(v / 5.0) * 5)) for v in (ess, (ess + hi) / 2, hi)})
    title = str(raw.get("title", "فكرة")).strip()[:40]
    rule = str(raw.get("rule", "")).strip()
    blurb = str(raw.get("blurb", "")).strip() or rule
    idea = {
        "slug": _slug(title, 0), "title": title, "location": loc, "rule": rule, "blurb": blurb,
        "durations": durations, "beds": ["hum", "wind"], "order": 500,
        "presets": {
            "wide": {"mode": "behind", "back": 15, "up": 4.8, "move": [0, 0, -2.5], "deg": 48, "ap": .0008},
            "near": {"mode": "behind", "back": 9.5, "up": 3.3, "move": [0, 0, -1.5], "deg": 40, "ap": .0018},
            "face": {"mode": "face", "dist": 4.8, "side": .9, "up": .15, "move": [0, 0, -.6], "deg": 34, "ap": .0030},
        },
        "beats": beats,
        "meta": {"title": "%s — %s" % (title, rule.rstrip(".")),
                 "description": "%s فيلم قصير {seconds} ثانية." % blurb,
                 "hashtags": ["#%s" % title.replace(" ", "_"), "#قصص_قصيرة", "#رعب", "#3D", "#shorts"]},
        "generated": True,
    }
    if monster:
        place = {"veilWidow": "upper", "splitAntler": "arch", "choirWall": "columns",
                 "hollowGuest": "frontRow", "knuckleWalker": "tunnel", "eaveLeech": "elbow"}[monster]
        idea["monster"] = {"id": monster, "mark": place, "off": [0.4, 0, -1.6], "rot": 0.3, "alert": [0.0, 1.0]}
    return idea
