"""Ideas that never run out, built from the kit's own parts when there is no key.

Every combination is something the kit can actually render: a real location, a
figure on a real mark, a light that changes at a known second. No material the kit
does not have, no rule that only exists in the voice.
"""
import itertools
import json
import logging
import random

from . import config, director, kit

log = logging.getLogger(__name__)

PLACES = {
    "breakwater": {"ar": "رصيف الميناء", "marks": ["jetty", "lantern", "stair"],
                   "looks": ("brineMoon", "signalNight"), "beds": ["waves", "wind"]},
    "nightPlatform": {"ar": "رصيف محطة مهجورة", "marks": ["platform", "bench", "tunnel"],
                      "looks": ("signalNight", "sodium"), "beds": ["hum", "steps"]},
    "tenementStairs": {"ar": "درج عمارة قديمة", "marks": ["entry", "landing", "upper"],
                       "looks": ("ironBlue", "sodium"), "beds": ["steps", "hum"]},
    "pictureHouse": {"ar": "سينما قديمة", "marks": ["aisle", "screen", "frontRow"],
                     "looks": ("signalNight", "sodium"), "beds": ["hum", "click"]},
    "shutterBazaar": {"ar": "سوق مغلق ليلاً", "marks": ["lane", "shutter", "passage"],
                      "looks": ("sodium", "signalNight"), "beds": ["steps", "wind"]},
    "cliffCemetery": {"ar": "مقبرة على الجرف", "marks": ["path", "stones", "arch"],
                      "looks": ("dustDusk", "brineMoon"), "beds": ["wind", "hum"]},
    "cablehouse": {"ar": "محطة التلفريك", "marks": ["lift", "terrace", "drop"],
                   "looks": ("dustDusk", "sodium"), "beds": ["hum", "click"]},
    "serviceTunnel": {"ar": "نفق صيانة", "marks": ["entrance", "elbow", "warning"],
                      "looks": ("glassRain", "sodium"), "beds": ["hum", "steps"]},
}

# a visible event the kit renders: a figure, a light, or a change of light
EVENTS = [
    {"key": "figure", "rule": "شكل واحد يقف في {mark_ar}، ولا يتحرك أبداً.",
     "happens": "اقتربتُ، فالتفت إليّ قبل أن أصل."},
    {"key": "gone", "rule": "كل من يدخل {place} يُرى مرة واحدة فقط.",
     "happens": "عدتُ أنظر، فلم يكن هناك أحد."},
    {"key": "light", "rule": "ضوء {place} يشتعل قبل أن يلمسه أحد.",
     "happens": "رفعتُ يدي إلى المفتاح، فكان الضوء قد سبقني."},
    {"key": "dark", "rule": "في {place} ينطفئ الضوء لثانية واحدة كل ليلة.",
     "happens": "في الثانية التي انطفأ فيها، سمعتُ نفَساً قريباً."},
    {"key": "double", "rule": "في {place} يظهر شخصان حيث كان واحد.",
     "happens": "عددتُهما، فكانا ثلاثة."},
]

MARK_AR = {"jetty": "الرصيف", "lantern": "الفانوس", "stair": "الدرج", "platform": "الرصيف",
           "bench": "المقعد", "tunnel": "النفق", "entry": "المدخل", "landing": "البسطة",
           "upper": "الطابق الأعلى", "aisle": "الممر", "screen": "الشاشة", "frontRow": "الصف الأول",
           "lane": "الزقاق", "shutter": "الشبّاك", "passage": "الممر", "path": "الممر",
           "stones": "القبور", "arch": "القوس", "lift": "العربة", "terrace": "المطل",
           "drop": "الهاوية", "entrance": "المدخل", "elbow": "المنعطف", "warning": "الإنذار"}


def _slug(loc, event, n):
    return "comb-%s-%s-%d" % (loc.lower(), event, n)


def build(loc, event, cast, n):
    """One idea in the pool's own shape, staged only on marks this set really has."""
    place = PLACES[loc]
    marks = [m for m in place["marks"] if m in kit.marks_for(config.KIT_DIR, loc)[0]]
    if not marks:
        return None
    a = marks[0]
    b = marks[1] if len(marks) > 1 else marks[0]
    look, look2 = place["looks"]
    mark_ar = MARK_AR.get(b, MARK_AR.get(a, "المكان"))
    rule = event["rule"].format(place=place["ar"], mark_ar=mark_ar)
    happens = event["happens"]
    title = "%s: %s" % (place["ar"], mark_ar)
    lines = [
        rule,
        "كنتُ أمرّ من هنا كل ليلة، ولم أرَ شيئاً.",
        "الليلة توقفتُ، لأن الضوء كان مختلفاً.",
        happens,
        "لم أتحرك، ولم أُطفئ الضوء.",
        "وفي الصباح كان المكان كما تركتُه تماماً.",
    ]
    hero = lambda mark, rot: {"cast": cast, "mark": mark, "off": [0, 0, 0], "rot": rot,
                              "pose": {"e": "neutral", "hy": 0.1}}
    beats = [
        {"text": lines[0], "essential": True, "cam": "wide", "look": look, "hero": hero(a, 3.0)},
        {"text": lines[1], "essential": False, "cam": "near", "look": look, "hero": hero(a, 3.0)},
        {"text": lines[2], "essential": False, "cam": "face", "look": look2, "hero": hero(b, 0.6)},
        {"text": lines[3], "essential": True, "cam": "near", "look": look2, "alert": [0.2, 0.6], "hero": hero(b, 3.0)},
        {"text": lines[4], "essential": True, "cam": "face", "look": look, "alert": [0.6, 1.0], "hero": hero(b, 0.5)},
        {"text": lines[5], "essential": True, "cam": "wide", "look": look, "hero": hero(a, 3.0)},
    ]
    ess = sum(len(x["text"].split()) for x in beats if x["essential"]) / config.WORDS_PER_SECOND
    hi = sum(len(x["text"].split()) for x in beats) / config.WORDS_PER_SECOND
    durations = sorted({max(15, int(round(v / 5.0) * 5)) for v in (ess, (ess + hi) / 2, hi)})
    return {
        "slug": _slug(loc, event["key"], n), "title": title, "location": loc,
        "rule": rule, "place": place["ar"], "happens": happens,
        "durations": durations, "beds": place["beds"], "order": 600,
        "presets": {
            "wide": {"mode": "behind", "back": 15, "up": 4.8, "move": [0, 0, -2.5], "deg": 48, "ap": .0008},
            "near": {"mode": "behind", "back": 9.5, "up": 3.3, "move": [0, 0, -1.5], "deg": 40, "ap": .0018},
            "face": {"mode": "face", "dist": 4.8, "side": .9, "up": .15, "move": [0, 0, -.6], "deg": 34, "ap": .0030},
        },
        "beats": beats,
        "meta": {"title": "%s — %s" % (place["ar"], mark_ar),
                 "description": "%s فيلم قصير {seconds} ثانية." % rule,
                 "hashtags": ["#%s" % loc, "#قصص_قصيرة", "#رعب", "#3D", "#shorts"]},
        "generated": True,
    }


def batch(count=6, seen=()):
    """Write `count` new combinations the kit can render, skipping what he has seen."""
    cast = sorted(kit.cast_available(config.KIT_DIR))
    if not cast:
        return 0
    out_dir = config.CONTENT_DIR / "generated"
    out_dir.mkdir(parents=True, exist_ok=True)
    have = {p.stem for p in out_dir.glob("*.json")}
    written = 0
    pairs = list(itertools.product(PLACES, [e["key"] for e in EVENTS]))
    random.shuffle(pairs)
    for loc, key in pairs:
        if written >= count:
            break
        event = next(e for e in EVENTS if e["key"] == key)
        for n in range(1, 40):
            slug = _slug(loc, key, n)
            if slug in have or slug in seen:
                continue
            idea = build(loc, event, cast[n % len(cast)], n)
            if not idea:
                break
            if director.check_marks(idea, config.KIT_DIR):
                break
            (out_dir / (slug + ".json")).write_text(
                json.dumps(idea, ensure_ascii=False, indent=1), encoding="utf-8")
            have.add(slug)
            written += 1
            break
    log.info("combinator: wrote %d ideas", written)
    return written
