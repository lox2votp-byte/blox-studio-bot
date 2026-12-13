"""Writes the idea files in content/ideas/.

Camera points are world coordinates for the location set built at (0, 0), taken
from the staging marks the kit publishes in engine/kits/harbor-locations.js.
Run:  python3 content/make_ideas.py
"""
import json
import pathlib

OUT = pathlib.Path(__file__).resolve().parent / "ideas"
WPS = 1.35  # measured on the approved calm Modern Standard Arabic take: 39 words in 29.0 s


def C(cam, move, tgt, deg=42, ap=.0016, **kw):
    d = {"camAbs": list(cam), "move": list(move), "tgtAbs": list(tgt), "deg": deg, "ap": ap}
    d.update(kw)
    return d


def H(cast, mark, off, rot, pose, over=None, **kw):
    d = {"cast": cast, "mark": mark, "off": list(off), "rot": rot, "pose": pose}
    if over:
        d.update(over)
    d.update(kw)
    return d


def W(speed, amp):
    return {"walk": [speed, amp]}


IDEAS = {}

IDEAS["almanara"] = dict(
    slug="almanara", title="المنارة", location="breakwater",
    rule="منارة في الميناء لم تنطفئ قط، وحارسها لم يُرَ يوماً.",
    beds=["waves", "wind"],
    presets={
        "wide": C([11, 4.2, 12], [-1.2, .2, -1.8], [0, 6.5, -20], 46, .0007),
        "lamp": C([3.4, 15.4, -33], [-.4, 0, -1.0], [0, 13.6, -45], 36, .0016),
        "stair": C([7.0, 5.6, -32.5], [-.5, 1.6, -1.2], [0.6, 3.4, -39.5], 46, .0018),
        "deck": C([8.0, 15.6, -35], [-.9, 0, -1.3], [0.2, 15.0, -42.4], 44, .0012),
        "face": C([2.6, 17.0, -39.8], [-.2, .05, -.5], [-0.5, 16.9, -43.1], 34, .0030),
        "final": C([9.0, 15.0, -33.5], [-.7, .2, -1.4], [0.4, 14.2, -42.6], 44, .0012),
    },
    beats=[
        {"text": "في الميناء منارة لم تنطفئ قط.", "essential": True, "cam": "wide", "look": "brineMoon",
         "lantern": .95, "sfx": "waves",
         "hero": H("cableTech", "jetty", [-0.56, 0, -2.0], 2.95, {"e": "neutral", "hy": .06})},
        {"text": "حارسها لم يُرَ يوماً.", "essential": False, "cam": "lamp", "look": "brineMoon", "lantern": .92,
         "hero": H("cableTech", "jetty", [-0.4, 0, -4.0], 3.0, {"e": "neutral", "hy": .06})},
        {"text": "صعدتُ إلى الأعلى لأشكره.", "essential": False, "cam": "stair", "look": "brineMoon",
         "lantern": .95, "sfx": "steps",
         "hero": H("cableTech", "jetty", [0, 0, -8.0], 3.05, {"e": "neutral", "hx": -.10}, W(5.5, .45))},
        {"text": "على الطريق، كان ظلي يمشي قبلي.", "essential": False, "cam": "stair", "look": "brineMoon",
         "lantern": .70,
         "hero": H("cableTech", "jetty", [0, 0, -13.0], 3.1, {"e": "worried", "hy": .12}, W(4.5, .32))},
        {"text": "وجدتُ رجلاً واقفاً في الغرفة العلوية.", "essential": True, "cam": "deck",
         "look": "brineMoon", "lantern": .92,
         "hero": H("cableTech", "lantern", [1.52, -1.28, 3.55], -2.67, {"e": "worried", "hy": .2, "hx": -.06}),
         "other": H("watchman", "lantern", [-0.58, -1.27, 1.75], 0.45, {"e": "blank", "hx": .09},
                    {"overrides": {"face": "blank", "shirt": "#444b48"}})},
        {"text": "لم يكن له وجه، كان ضوءاً فقط.", "essential": True, "cam": "face", "look": "brineMoon",
         "lantern": .72,
         "other": H("watchman", "lantern", [-0.51, -1.25, 1.92], 0.25, {"e": "blank", "hx": -.05, "hy": .12},
                    {"overrides": {"face": "blank", "shirt": "#444b48"}})},
        {"text": "قال: كنت أنتظرك، لتُشعلها من جديد.", "essential": True, "cam": "final", "look": "brineMoon",
         "lantern": .35, "sfx": "click",
         "hero": H("cableTech", "lantern", [1.24, -1.28, 3.24], -2.2, {"e": "shock", "hy": .06}),
         "other": H("watchman", "lantern", [-0.53, -1.28, 1.70], 0.18, {"e": "blank", "hx": -.05},
                    {"overrides": {"face": "blank", "shirt": "#444b48"}})},
    ],
    meta={"title": "المنارة — في الميناء منارة لم تنطفئ قط",
          "description": "حارسها لم يُرَ يوماً. صعد بطلنا ليشكره، فوجد من ينتظر أن يُشعلها من جديد. "
                         "فيلم قصير {seconds} ثانية داخل ميناء ليلي، بصوت راوٍ واحد وبلا موسيقى.",
          "hashtags": ["#المنارة", "#قصص_قصيرة", "#رعب_ليلي", "#3D", "#shorts"]},
)

IDEAS["alkursi"] = dict(
    slug="alkursi", title="الدرجة الزائدة", location="tenementStairs",
    rule="في درج العمارة القديمة درجة زائدة لا تُرى إلا في الليل.",
    beds=["hum", "wind"],
    monster={"id": "veilWidow", "mark": "upper", "off": [0.6, 0, -1.2], "rot": 0.4, "alert": [0.15, 0.85]},
    presets={
        "wide": C([10, 5.0, 12], [-1.0, .3, -1.6], [-1, 6.0, -4], 46, .0008),
        "steps": C([3.4, 1.9, 8.4], [0, 1.2, -1.0], [0, 1.2, 2.0], 34, .0022),
        "face": C([-0.6, 7.6, -1.2], [.2, 0, -.5], [-2.7, 7.9, -4.2], 36, .0032),
        "up": C([-1.0, 5.4, 4.6], [0, 1.0, -1.0], [2.0, 8.6, -0.5], 44, .0014),
    },
    beats=[
        {"text": "في درج العمارة القديمة درجةٌ زائدة، لا تُرى إلا في الليل.", "essential": True,
         "cam": "wide", "look": "ironBlue", "sfx": "hum",
         "hero": H("harborMedic", "entry", [0.4, 0, 1.2], 3.0, {"e": "neutral", "hy": .14})},
        {"text": "عدَدتُها سبعاً، وكل مرة أجدها ثمانياً.", "essential": False, "cam": "steps",
         "look": "ironBlue", "sfx": "steps",
         "hero": H("harborMedic", "entry", [-0.6, 0, 0.2], 3.0, {"e": "worried", "hx": .18})},
        {"text": "قالت الطبيبة: لا تُعِدَّها مرة أخرى.", "essential": False, "cam": "face",
         "look": "windowWarm",
         "hero": H("harborMedic", "landing", [0, 0, 0.6], 0.72, {"e": "worried", "hy": .10})},
        {"text": "من يعيد العدّ يجد الدرجة تحت قدميه.", "essential": True, "cam": "up", "look": "ironBlue",
         "alert": [0.1, 0.35],
         "hero": H("harborMedic", "landing", [0.3, 0, 0.9], 2.9, {"e": "scared", "hx": -.10})},
        {"text": "سمعتُ وطأة خطوة فوق رأسي، ولم يكن هناك أحد.", "essential": False, "cam": "up",
         "look": "ironBlue", "alert": [0.3, 0.75], "sfx": "steps",
         "hero": H("harborMedic", "landing", [0, 0, 0.4], 2.9, {"e": "scared", "hy": .22})},
        {"text": "على الدرجة الزائدة كتبتُ اسمي بالطبشور.", "essential": True, "cam": "steps",
         "look": "windowWarm", "alert": [0.6, 1.0],
         "hero": H("harborMedic", "entry", [-0.2, 0, 1.0], 3.1, {"e": "determined", "hx": .20})},
        {"text": "في الصباح كان الاسم مكتوباً، والطبشور في يدي.", "essential": True, "cam": "wide",
         "look": "paperDay", "alert": [0.0, 0.0],
         "hero": H("harborMedic", "entry", [0.4, 0, 1.2], 3.0, {"e": "shock", "hy": .10})},
    ],
    meta={"title": "الدرجة الزائدة — لا تَعُدّها",
          "description": "درج قديم فيه درجة واحدة زيادة، ما تبان غير بالليل. طبيبة المستوصف عدّتها، "
                         "والعدّ ما بقاش يتوقف. {seconds} ثانية.",
          "hashtags": ["#الدرجة_الزايدة", "#قصص_قصيرة", "#رعب", "#3D", "#shorts"]},
)

IDEAS["alqitar"] = dict(
    slug="alqitar", title="آخر قطار", location="nightPlatform",
    rule="آخر قطار في هذه المحطة لا يتوقف إلا لمن ماتوا.",
    beds=["hum", "wind"],
    monster={"id": "knuckleWalker", "mark": "tunnel", "off": [0.4, 0.2, 1.6], "rot": 0.2, "alert": [0.0, 0.8]},
    presets={
        "wide": C([12, 3.6, 14], [-1.2, .2, -1.6], [0, 4.4, -18], 46, .0008),
        "bench": C([9.0, 3.2, -4.0], [-.5, 0, -.8], [4.7, 2.8, -9], 38, .0028),
        "signal": C([3.6, 4.2, -5.5], [0, .2, -1.0], [-2.0, 3.4, -24], 36, .0016),
        "arrive": C([8.0, 4.2, -19], [-1.2, 0, -1.6], [-3.0, 3.0, -34], 40, .0014),
    },
    beats=[
        {"text": "آخر قطار في هذه المحطة لا يتوقف إلا لمن ماتوا.", "essential": True, "cam": "wide",
         "look": "signalNight", "sfx": "hum",
         "hero": H("nightConductor", "platform", [-1.2, 0, 1.4], 3.0, {"e": "neutral", "hy": .16})},
        {"text": "الرصيف خالٍ، والمسافرون يقفون صفاً بلا حقائب.", "essential": False, "cam": "bench",
         "look": "signalNight",
         "hero": H("nightConductor", "bench", [1.0, 0, -0.4], 3.0, {"e": "worried", "hy": -.12})},
        {"text": "قالت المُحصّلة: لا تشترِ تذكرة، أنت لست منهم.", "essential": False, "cam": "signal",
         "look": "sodium",
         "hero": H("nightConductor", "platform", [0.2, 0, 0.6], 3.2, {"e": "worried", "hx": .10})},
        {"text": "الضوء الأخير في نهاية الرصيف بدأ يقترب.", "essential": True, "cam": "arrive",
         "look": "signalNight", "alert": [0.0, 0.4],
         "hero": H("nightConductor", "platform", [-0.8, 0, 1.0], 3.1, {"e": "scared", "hy": .18})},
        {"text": "نظرتُ إلى يدي، فوجدتُ الطين عليها.", "essential": False, "cam": "bench",
         "look": "sodium", "alert": [0.4, 0.6],
         "hero": H("nightConductor", "bench", [0.6, 0, 0.2], 3.0, {"e": "scared", "hx": .24})},
        {"text": "القطار وقف، وفُتح باب واحد فقط.", "essential": True, "cam": "arrive",
         "look": "signalNight", "alert": [0.5, 0.9],
         "hero": H("nightConductor", "platform", [-0.4, 0, 0.8], 3.0, {"e": "shock", "hy": .10})},
        {"text": "قالت: اركب. قلتُ: أنا لم أمت. قالت: لا يهم.", "essential": True, "cam": "wide",
         "look": "signalNight", "alert": [0.9, 1.0],
         "hero": H("nightConductor", "platform", [-1.0, 0, 1.2], 3.0, {"e": "shock", "hy": -.06})},
    ],
    meta={"title": "آخر قطار — لا يتوقف إلا لمن ماتوا",
          "description": "محطة خاوية، مُحصّلة، وقطار أخير ما كيوقفش لغير الموتى. {seconds} ثانية من الرعب الهادي.",
          "hashtags": ["#آخر_قطار", "#قصص_قصيرة", "#رعب", "#3D", "#shorts"]},
)

IDEAS["albayt"] = dict(
    slug="albayt", title="النافذة", location="glasshouse",
    rule="في البيت الزجاجي نافذة واحدة لا يتكوّن عليها البخار أبداً.",
    beds=["wind", "hum"],
    presets={
        "wide": C([9, 4.2, 9], [-1.0, .2, -1.4], [-1, 5.0, -10], 46, .0008),
        "pane": C([2.6, 6.4, -10.0], [-.2, 0, -.9], [0, 5.2, -16], 34, .0014),
        "face": C([-0.2, 5.6, -2.6], [.2, 0, -.5], [-3.2, 5.7, -7], 36, .0032),
        "hand": C([1.4, 6.0, -12.6], [-.1, 0, -.5], [0, 5.4, -16], 32, .0012),
    },
    beats=[
        {"text": "في البيت الزجاجي نافذة واحدة لا يتكوّن عليها البخار أبداً.", "essential": True,
         "cam": "wide", "look": "glassRain", "sfx": "wind",
         "hero": H("glasshouseKeeper", "aisle", [0.6, 0, 1.4], 3.0, {"e": "neutral", "hy": .12})},
        {"text": "كل ليلة أمسح الباقي، وأتركها هي.", "essential": False, "cam": "pane",
         "look": "glassRain",
         "hero": H("glasshouseKeeper", "aisle", [-0.4, 0, 0.8], 3.0, {"e": "neutral", "hx": .10})},
        {"text": "قالت الحارسة: تلك النافذة تتنفس.", "essential": False, "cam": "face",
         "look": "windowWarm",
         "hero": H("glasshouseKeeper", "beds", [0.2, 0, 0.5], 0.62, {"e": "worried", "hy": .08})},
        {"text": "الليلة وجدتُ عليها أثر كفٍّ من الداخل.", "essential": True, "cam": "hand",
         "look": "glassRain",
         "hero": H("glasshouseKeeper", "aisle", [-0.6, 0, -2.0], 3.0, {"e": "worried", "hx": .20})},
        {"text": "الكف صغير، ككف طفل.", "essential": False, "cam": "hand", "look": "glassRain",
         "hero": H("glasshouseKeeper", "aisle", [-0.4, 0, -2.4], 3.0, {"e": "scared", "hx": .18})},
        {"text": "ثم ظهر أثر ثانٍ، أكبر، بجانبه.", "essential": True, "cam": "pane",
         "look": "glassRain",
         "hero": H("glasshouseKeeper", "aisle", [-0.5, 0, -2.6], 3.0, {"e": "scared", "hy": .06})},
        {"text": "فتحتُ الباب. لم يكن في الداخل أحد، وكان البخار على كل نافذة.", "essential": True,
         "cam": "wide", "look": "glassRain",
         "hero": H("glasshouseKeeper", "aisle", [0.2, 0, 1.0], 3.0, {"e": "shock", "hy": .04})},
    ],
    meta={"title": "النافذة — نافذة واحدة لا يتكوّن عليها البخار",
          "description": "بيت زجاجي، حارسة، ونافذة واحدة ناشفة ديما. الليلة ظهر عليها أثر كف من الداخل. "
                         "{seconds} ثانية.",
          "hashtags": ["#النافذة", "#قصص_قصيرة", "#رعب", "#3D", "#shorts"]},
)

IDEAS["alqabr"] = dict(
    slug="alqabr", title="القوس", location="cliffCemetery",
    rule="في المقبرة قوسٌ حجري لا يمرّ تحته إلا من عُدّ من الأموات.",
    beds=["wind", "hum"],
    monster={"id": "splitAntler", "mark": "arch", "off": [0.0, 0, -2.4], "rot": 0.0,
             "alert": [0.1, 0.9], "scale": 1.1},
    presets={
        "wide": C([12, 4.5, 14], [-1.2, .2, -1.8], [0, 5.0, -12], 46, .0007),
        "stones": C([-1.2, 3.0, -3.5], [-.4, .2, -.8], [-4.5, 1.2, -8], 40, .0018),
        "arch": C([6.0, 4.6, -8.0], [-.9, .1, -1.3], [0, 3.6, -16], 38, .0016),
        "face": C([1.6, 5.2, 5.6], [.2, 0, -.5], [0, 4.7, 3], 36, .0032),
    },
    beats=[
        {"text": "في المقبرة قوسٌ حجري لا يمرّ تحته إلا من عُدّ من الأموات.", "essential": True,
         "cam": "wide", "look": "dustDusk", "sfx": "wind",
         "hero": H("lightkeeper", "path", [-0.8, 0, 1.6], 3.0, {"e": "neutral", "hy": .14})},
        {"text": "قال جدي: لا تَعُدّ القبور، فالقبور تعُدّك.", "essential": False, "cam": "stones",
         "look": "dustDusk",
         "hero": H("lightkeeper", "stones", [0.6, 0, -0.6], 3.0, {"e": "worried", "hx": .14})},
        {"text": "عدَدتُها ليلة واحدة، وكانت مئة وواحد.", "essential": False, "cam": "stones",
         "look": "dustDusk",
         "hero": H("lightkeeper", "stones", [0.2, 0, -1.2], 3.0, {"e": "worried", "hx": .20})},
        {"text": "في الصباح صارت مئة واثنتين، وفيها اسمي.", "essential": True, "cam": "face",
         "look": "dustDusk", "alert": [0.1, 0.3],
         "hero": H("lightkeeper", "path", [0, 0, 0.8], 0.73, {"e": "scared", "hx": -.12})},
        {"text": "سمعتُ حوافر ورائي، بطيئة، ثقيلة.", "essential": False, "cam": "arch",
         "look": "dustDusk", "alert": [0.3, 0.7], "sfx": "steps",
         "hero": H("lightkeeper", "path", [-0.4, 0, 1.0], 3.1, {"e": "scared", "hy": .20})},
        {"text": "وقف شيء تحت القوس، وله قرنان غير متساويين.", "essential": True, "cam": "arch",
         "look": "dustDusk", "alert": [0.6, 1.0],
         "hero": H("lightkeeper", "path", [-0.6, 0, 1.2], 3.1, {"e": "shock", "hy": .08})},
        {"text": "قال: العدّ انتهى. أنت الأخير في السجل.", "essential": True, "cam": "wide",
         "look": "dustDusk", "alert": [1.0, 1.0],
         "hero": H("lightkeeper", "path", [-0.9, 0, 1.5], 3.0, {"e": "shock", "hy": -.05})},
    ],
    meta={"title": "القوس — لا تعدّ القبور",
          "description": "مقبرة على الجرف، قوس حجري، وحارس فنار عدّ القبور مرة واحدة. {seconds} ثانية.",
          "hashtags": ["#القوس", "#قصص_قصيرة", "#رعب", "#3D", "#shorts"]},
)

IDEAS["alhaws"] = dict(
    slug="alhaws", title="الصدى", location="basaltCistern",
    rule="في الصهريج صدىً يعيد ما تقوله، بعد ساعة كاملة.",
    beds=["hum", "waves"],
    monster={"id": "choirWall", "mark": "columns", "off": [-1.4, 0, -3.0], "rot": 0.6, "alert": [0.0, 0.9]},
    presets={
        "wide": C([9, 3.6, 12], [-1.0, .2, -1.4], [0, 2.4, -9], 46, .0008),
        "water": C([2.4, 2.0, -7.4], [-.2, -.2, -.7], [0, -0.4, -12], 34, .0016),
        "columns": C([5.4, 3.8, -1.0], [-.8, .2, -1.2], [0, 2.4, -8], 40, .0016),
        "face": C([1.6, 3.2, 6.6], [.2, 0, -.5], [0, 2.9, 4], 36, .0032),
    },
    beats=[
        {"text": "في الصهريج صدىً يعيد ما تقوله، بعد ساعة كاملة.", "essential": True, "cam": "wide",
         "look": "ironBlue", "sfx": "hum",
         "hero": H("paperScout", "ledge", [0.5, 0, 1.4], 3.0, {"e": "neutral", "hy": .12})},
        {"text": "قلتُ: مرحباً. وسمعتُ الجواب في اليوم التالي.", "essential": False, "cam": "water",
         "look": "ironBlue",
         "hero": H("paperScout", "ledge", [1.2, 0, -2.0], 3.1, {"e": "worried", "hx": .18})},
        {"text": "قال الدليل: لا تَقُل اسمك هنا.", "essential": False, "cam": "face",
         "look": "signalNight",
         "hero": H("paperScout", "ledge", [0.2, 0, 0.6], 0.5, {"e": "worried", "hy": .08}, {"faceY": 2.9})},
        {"text": "نسيتُ، وقلتُ اسمي بصوت عالٍ.", "essential": True, "cam": "columns",
         "look": "ironBlue", "alert": [0.0, 0.3],
         "hero": H("paperScout", "columns", [-0.6, 0, 1.0], 2.9, {"e": "determined", "hx": -.10})},
        {"text": "مرّت ساعة، ثم سمعتُ اسمي من تحت الماء.", "essential": False, "cam": "water",
         "look": "signalNight", "alert": [0.3, 0.6],
         "hero": H("paperScout", "ledge", [0.8, 0, -1.6], 3.1, {"e": "scared", "hx": .20})},
        {"text": "ثم سمعتُ صوتي يقول: أنا هنا، أنا هنا.", "essential": True, "cam": "columns",
         "look": "signalNight", "alert": [0.6, 0.9],
         "hero": H("paperScout", "columns", [-0.4, 0, 0.9], 2.9, {"e": "scared", "hy": .16})},
        {"text": "نظرتُ في الماء، فلم أرَ وجهي، بل رأيتُ وجه من سيأتي بعدي.", "essential": True,
         "cam": "water", "look": "signalNight", "alert": [0.9, 1.0],
         "hero": H("paperScout", "ledge", [0.6, 0, -1.4], 3.1, {"e": "shock", "hx": .24})},
    ],
    meta={"title": "الصدى — لا تَقُل اسمك في الصهريج",
          "description": "صهريج حجري تحت الأرض، صدى كيرجع الكلام بعد ساعة، وطفل نسا ونطق سمو. {seconds} ثانية.",
          "hashtags": ["#الصدى", "#قصص_قصيرة", "#رعب", "#3D", "#shorts"]},
)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for slug, idea in IDEAS.items():
        ess = sum(len(b["text"].split()) for b in idea["beats"] if b.get("essential")) / WPS
        hi = sum(len(b["text"].split()) for b in idea["beats"]) / WPS
        mid = (ess + hi) / 2
        idea["durations"] = sorted({max(15, int(round(x / 5.0) * 5)) for x in (ess, mid, hi)})
        (OUT / (slug + ".json")).write_text(
            json.dumps(idea, ensure_ascii=False, indent=1), encoding="utf-8"
        )
        print("%-9s %-16s %-14s ess %4.1fs  all %4.1fs" % (slug, idea["location"], idea["durations"], ess, hi))


if __name__ == "__main__":
    main()
