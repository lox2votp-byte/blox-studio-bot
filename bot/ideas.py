"""The numbered idea list and the choice parser."""
import json
import re

from . import config

ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


PAGE_SIZE = 6


def _load(folder):
    out = []
    if not folder.exists():
        return out
    for path in sorted(folder.glob("*.json")):
        try:
            idea = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if idea.get("slug") and idea.get("beats"):
            out.append(idea)
    return out


def catalog():
    """The hand-written pool first, then anything a generator dropped in content/generated.

    A future OpenRouter generator only has to write files with the same schema into
    content/generated; nothing else has to change.
    """
    pool = _load(config.CONTENT_DIR / "ideas") + _load(config.CONTENT_DIR / "generated")
    return sorted(pool, key=lambda i: (i.get("order", 100), i["slug"]))


def page(items, index):
    total = max(1, (len(items) + PAGE_SIZE - 1) // PAGE_SIZE)
    index = index % total
    return items[index * PAGE_SIZE:(index + 1) * PAGE_SIZE], index, total


def blurb(idea):
    return idea.get("blurb") or idea.get("rule", "")


def get(slug):
    for idea in catalog():
        if idea["slug"] == slug:
            return idea
    return None


def menu_text(ideas):
    rows = ["هذه الأفكار. اختر رقم الفكرة ثم المدة بالثواني، مثال: 6 25", ""]
    for i, idea in enumerate(ideas, 1):
        durs = "/".join(str(s) for s in idea.get("durations", [20, 30]))
        rows.append("%d. %s — %s  [%s ثانية]" % (i, idea["title"], idea["rule"], durs))
    return "\n".join(rows)


def parse(text, ideas):
    """'3 20' -> (idea, 20). Also accepts '٣ ٢٠' and the bare number."""
    raw = (text or "").translate(ARABIC_DIGITS)
    nums = [int(n) for n in re.findall(r"\d+", raw)]
    if not nums:
        return None, None
    pick = nums[0]
    if not (1 <= pick <= len(ideas)):
        return None, None
    idea = ideas[pick - 1]
    seconds = nums[1] if len(nums) > 1 else None
    allowed = idea.get("durations", [15, 20, 30])
    if seconds is None:
        return idea, None
    if seconds not in allowed:
        near = min(allowed, key=lambda s: abs(s - seconds))
        return idea, near
    return idea, seconds
