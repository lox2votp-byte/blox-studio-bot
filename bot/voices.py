"""Every Arabic voice the engine actually has, named by accent and gender."""
import asyncio
import json
import logging

from . import config

log = logging.getLogger(__name__)

ACCENTS = {
    "SA": "سعودي", "EG": "مصري", "MA": "مغربي", "AE": "إماراتي", "DZ": "جزائري",
    "IQ": "عراقي", "JO": "أردني", "KW": "كويتي", "LB": "لبناني", "LY": "ليبي",
    "OM": "عماني", "QA": "قطري", "SY": "سوري", "TN": "تونسي", "YE": "يمني", "BH": "بحريني",
}
GENDER = {"Male": "صوت رجل", "Female": "صوت امرأة"}

SAMPLE_LINE = "أنا BloxStudioBot، مساعدك في إنشاء فيديوهات 3D. اختر هذا الصوت إذا أعجبك."

GEMINI = [
    ("Orus", "صوت رجل · ثابت"), ("Charon", "صوت رجل · واضح"), ("Puck", "صوت رجل · حيوي"),
    ("Fenrir", "صوت رجل · عميق"), ("Enceladus", "صوت رجل · خشن"), ("Iapetus", "صوت رجل · بطيء"),
    ("Umbriel", "صوت رجل · هامس"), ("Algieba", "صوت رجل · دافئ"), ("Algenib", "صوت رجل · جاف"),
    ("Rasalgethi", "صوت رجل · واسع"), ("Alnilam", "صوت رجل · صلب"), ("Schedar", "صوت رجل · متوازن"),
    ("Gacrux", "صوت رجل · ندي"), ("Achird", "صوت رجل · ودود"), ("Zubenelgenubi", "صوت رجل · خفيف"),
    ("Sadaltager", "صوت رجل · حكيم"), ("Sadachbia", "صوت رجل · ساخر"),
    ("Kore", "صوت امرأة · هادئ"), ("Aoede", "صوت امرأة · خفيف"), ("Leda", "صوت امرأة · شابة"),
    ("Zephyr", "صوت امرأة · مشرق"), ("Callirrhoe", "صوت امرأة · ناعم"), ("Autonoe", "صوت امرأة · صافي"),
    ("Despina", "صوت امرأة · رقيق"), ("Erinome", "صوت امرأة · جاد"), ("Laomedeia", "صوت امرأة · حيوي"),
    ("Achernar", "صوت امرأة · رحب"), ("Pulcherrima", "صوت امرأة · أنيق"), ("Vindemiatrix", "صوت امرأة · حزين"),
    ("Sulafat", "صوت امرأة · دافئ"),
]

_cache = None


def catalog():
    """Every voice the bot can actually speak with, tagged with its engine.

    Gemini first when a key is present (that is the voice the films use);
    the built-in engine follows, and is the whole list when there is no key.
    """
    global _cache
    if _cache is not None:
        return _cache
    out = []
    if config.GEMINI_API_KEY:
        out = [{"key": k, "label": "Gemini · " + lbl, "engine": "gemini"} for k, lbl in GEMINI]
    edge = _edge_catalog()
    tag = "احتياطي · " if out else "المحرك الاحتياطي · "
    for v in edge:
        out.append({"key": v["key"], "label": tag + v["label"], "engine": "edge"})
    _cache = out
    return _cache


def engine_of(key):
    for v in catalog():
        if v["key"] == key:
            return v.get("engine") or "edge"
    return "gemini" if config.GEMINI_API_KEY else "edge"


async def _list_edge():
    """Every Arabic voice the built-in engine offers, asked of the engine itself."""
    import edge_tts

    listed = await edge_tts.list_voices()
    out = []
    for item in listed:
        name = item.get("ShortName") or ""
        locale = item.get("Locale") or ""
        if not name or not locale.startswith("ar-"):
            continue
        gender = "امرأة" if (item.get("Gender") or "").lower().startswith("f") else "رجل"
        out.append({"key": name, "label": "%s · صوت %s" % (_AREA.get(locale, locale), gender)})
    if not out:
        raise RuntimeError("the engine listed no Arabic voice")
    return out


def _edge_catalog():
    path = config.SAMPLE_DIR / "voices.json"
    data = None
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            data = None
    if not data:
        try:
            data = asyncio.run(_list_edge())
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        except Exception as exc:
            log.warning("could not list the engine voices: %s", exc)
            data = [{"key": "ar-SA-HamedNeural", "label": "سعودي · صوت رجل"}]
    return data


# the three friendly names the bot's own picker uses, mapped in voice.py
SHORT = {"calm", "clear", "female"}

_AREA = {
    "ar-SA": "سعودي", "ar-EG": "مصري", "ar-MA": "مغربي", "ar-DZ": "جزائري",
    "ar-TN": "تونسي", "ar-LY": "ليبي", "ar-AE": "إماراتي", "ar-QA": "قطري",
    "ar-KW": "كويتي", "ar-BH": "بحريني", "ar-OM": "عماني", "ar-JO": "أردني",
    "ar-LB": "لبناني", "ar-SY": "سوري", "ar-IQ": "عراقي", "ar-PS": "فلسطيني",
    "ar-YE": "يمني", "ar-SD": "سوداني",
}


def ids():
    """Every voice id the pipeline can actually speak with."""
    return [item["key"] for item in catalog()]


def default_id():
    """Today's voice: TTS_VOICE when it is a real id, otherwise the first one."""
    wanted = (config.TTS_VOICE or "").strip()
    return normalize(wanted) or (ids()[0] if ids() else None)


def normalize(key):
    """A usable voice id, or None. Accepts a full id in any case, or calm/clear/female."""
    if key is None:
        return None
    text = str(key).strip()
    if not text:
        return None
    if text in SHORT:
        return text
    for item in catalog():
        if item["key"] == text:
            return item["key"]
    low = text.lower()
    for item in catalog():
        if item["key"].lower() == low:
            return item["key"]
    return None


def describe():
    """What a web form needs to draw a voice picker: id, label, engine, gender, accent."""
    out = []
    for item in catalog():
        label_text = item["label"]
        engine = item.get("engine") or "edge"
        gender = "male" if "رجل" in label_text else ("female" if "امرأة" in label_text else "")
        accent = ""
        for code, name in ACCENTS.items():
            if name in label_text:
                accent = code
                break
        out.append({"id": item["key"], "label": label_text, "engine": engine,
                    "gender": gender, "accent": accent})
    return out


def label(key):
    for v in catalog():
        if v["key"] == key:
            return v["label"]
    return key


def page(index, size=5):
    items = catalog()
    total = max(1, (len(items) + size - 1) // size)
    index = index % total
    return items[index * size:(index + 1) * size], index, total
