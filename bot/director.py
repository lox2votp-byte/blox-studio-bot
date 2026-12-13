"""Turn an idea + a measured voice into the kit project: script, timings, story.js, cues."""
import json
import shutil
from pathlib import Path

from . import config, kit, timing

TEMPLATE = Path(__file__).resolve().parent.parent / "templates" / "director.js"

SFX_SLOTS = {
    "waves": ("waves.mp3", -19, 0.0),
    "wind": ("wind.mp3", -23, 0.0),
    "hum": ("hum.mp3", -26, 0.0),
    "steps": ("steps.mp3", -15, 0.0),
    "click": ("click.mp3", -13, 0.0),
    "whoosh": ("whoosh.mp3", -17, 0.0),
}


def shot_for(idea, beat):
    preset = dict(idea["presets"][beat["cam"]])
    for key, val in beat.items():
        if key in ("text", "essential", "cam"):
            continue
        preset[key] = val
    return preset


def build_plan(idea, beats, timed, total):
    lines = []
    for beat, ln in zip(beats, timed):
        lines.append({"start": ln["start"], "end": ln["end"], "shot": shot_for(idea, beat)})
    plan = {
        "slug": idea["slug"],
        "location": idea["location"],
        "monster": idea.get("monster"),
        "end": round(total + 0.35, 2),
        "lines": lines,
    }
    if idea.get("prop"):
        prop = dict(idea["prop"])
        on, off = idea["prop"].get("onBeats") or [], idea["prop"].get("offBeats") or []
        if on or off:
            events = [[lines[i]["start"], 1] for i in on if i < len(lines)]
            events += [[lines[i]["start"], 0] for i in off if i < len(lines)]
            prop["events"] = sorted(events)
            prop.pop("onBeats", None)
            prop.pop("offBeats", None)
        plan["prop"] = prop
    return plan


def write_story(proj, plan):
    tpl = TEMPLATE.read_text(encoding="utf-8")
    js = tpl.replace("__PLAN__", json.dumps(plan, ensure_ascii=False, indent=1))
    (Path(proj) / "web" / "story.js").write_text(js, encoding="utf-8")
    return js


def write_cues(proj, idea, plan, total):
    """Only cues whose sound file actually exists are written; mix.py fails on a missing file."""
    sfx_dir = config.SFX_DIR
    cues = []
    for slot in idea.get("beds", []):
        name, gain, off = SFX_SLOTS[slot]
        path = sfx_dir / name
        if path.exists():
            cues.append({"t": 0.0, "file": str(path), "gain": gain, "max": round(total + 1, 2),
                         "fade": 0.8, "off": off, "note": slot})
    for line, beat in zip(plan["lines"], idea["beats"]):
        slot = beat.get("sfx")
        if not slot:
            continue
        name, gain, _ = SFX_SLOTS[slot]
        path = sfx_dir / name
        if path.exists():
            cues.append({"t": round(line["start"], 2), "file": str(path), "gain": gain,
                         "max": 2.5, "fade": 0.15, "note": slot})
    payload = {"dur": round(total + 0.35, 2), "duck_db": -15, "sfx_gain_db": 0, "cues": cues}
    (Path(proj) / "cues.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    return payload


def skeleton(proj, fps, fresh=True):
    """The kit project itself. Must run BEFORE the voice: new_project wipes the folder."""
    proj = Path(proj)
    if fresh or not (proj / "web" / "story.js").exists():
        proj = kit.new_project(proj, lang=config.LANG)
    kit.write_config(proj, Path(proj).name, fps, config.LANG)
    return proj


def prepare(idea, beats, proj, timed, total, fps, fresh=True):
    proj = skeleton(proj, fps, fresh)
    return finish(idea, beats, proj, timed, total)


def finish(idea, beats, proj, timed, total):
    proj = Path(proj)
    lines = [b["text"] for b in beats]
    (proj / "script.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    timing.write(proj / "web" / "timing.json", timing.build(timed, total, config.LANG))
    plan = build_plan(idea, beats, timed, total)
    write_story(proj, plan)
    write_cues(proj, idea, plan, total)
    return plan


def check_marks(idea, kit_dir):
    """Fail before a two-hour render if the idea names a mark the kit does not have."""
    marks, look = kit.marks_for(kit_dir, idea["location"])
    if not marks:
        return ["the kit has no location builder named %s" % idea["location"]]
    problems = []
    used = set()
    for name, preset in idea["presets"].items():
        for key in ("mark", "tgtMark"):
            if preset.get(key):
                used.add(preset[key])
    for beat in idea["beats"]:
        for holder in (beat.get("hero"), beat.get("other")):
            if holder and holder.get("mark"):
                used.add(holder["mark"])
        if beat.get("cam") not in idea["presets"]:
            problems.append("beat uses unknown camera preset %r" % beat.get("cam"))
    if idea.get("monster"):
        for key in ("mark",):
            if idea["monster"].get(key):
                used.add(idea["monster"][key])
    for mark in sorted(used - marks):
        problems.append("%s has no mark %r (it has: %s)" % (idea["location"], mark, ", ".join(sorted(marks))))
    if idea.get("monster"):
        known = kit.monsters_available(kit_dir)
        if idea["monster"].get("id") not in known:
            problems.append("the kit has no monster %r" % idea["monster"].get("id"))
    for beat in idea["beats"]:
        for holder in (beat.get("hero"), beat.get("other")):
            if holder and holder.get("cast") not in kit.cast_available(kit_dir):
                problems.append("the kit has no harbor cast %r" % (holder or {}).get("cast"))
    return problems
