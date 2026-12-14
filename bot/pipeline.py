"""One film, in two phases.

prepare_job: voice, shot sheet, the stills he approves, and the honest wait estimate.
render_job:  the frames, the mix, the checks and the delivery.

The two phases are separate because the bot stops between them and asks him
«كمّل الفيديو» or «غيّر الفكرة».
"""
import json
import logging
import threading
import time
from pathlib import Path

from . import checks, config, director, ideas, kit, llm, plan, timing, voice, voices

log = logging.getLogger(__name__)
# the same logger under a name no local can shadow: render_job keeps its build output in a
# local called build_log, and this class of bug only shows on the happy path
LOG = logging.getLogger(__name__)


def _meta(idea, seconds, measured):
    meta = idea.get("meta", {})

    def fill(text):
        return (text or "").replace("{seconds}", str(int(round(measured)))).replace("{title}", idea["title"])

    return {
        "title": fill(meta.get("title") or idea["title"]),
        "description": fill(meta.get("description")),
        "hashtags": " ".join(meta.get("hashtags", [])),
    }


def _resumable(proj):
    need = [proj / "web" / "story.js", proj / "vo" / "voice.wav", proj / "web" / "timing.json",
            proj / "config.json"]
    if not all(p.exists() for p in need):
        return False
    frames = proj / "frames"
    return frames.exists() and any(frames.glob("f*.jpg"))


def pick_stills(lines):
    """Opening wide, the rule, the middle, the reveal, the payoff."""
    n = len(lines)
    wanted = [0, 1, n // 2, n - 2, n - 1]
    out = []
    for i in wanted:
        if 0 <= i < n and i not in out:
            out.append(i)
    return out


def prepare_job(job, notify, stills=True):
    idea = ideas.get(job["idea"])
    if not idea:
        raise RuntimeError("unknown idea: %s" % job["idea"])

    problems = director.check_marks(idea, config.KIT_DIR)
    if problems:
        raise RuntimeError("الفكرة لا تطابق الأدوات:\n- " + "\n- ".join(problems))

    beats = plan.select(idea, job["seconds"], config.WORDS_PER_SECOND)
    if config.LLM_STORY and llm.available():
        notify("النص", 3)
        fresh = llm.write_lines(idea, beats, job["seconds"])
        if fresh:
            for beat, text in zip(beats, fresh):
                beat["text"] = text
    lines = [b["text"] for b in beats]

    proj = config.WORK_DIR / ("job-%04d-%s" % (job["id"], idea["slug"]))
    resuming = bool(job.get("resume")) and _resumable(proj)
    notify("التجهيز", 4)
    proj = director.skeleton(proj, config.RENDER_FPS, fresh=not resuming)

    takes = json.loads(job["voice_files"]) if job.get("voice_files") else None
    # the job's own voice, checked against the catalog; anything unknown falls back to today's
    asked = job.get("voice")
    voice_key = voices.normalize(asked) or voices.default_id()
    if asked and voices.normalize(asked) is None:
        LOG.warning("job %s asked for unknown voice %r; using %s", job.get("id"), asked, voice_key)
    notify("الصوت", 8)
    timed, total, _wav = voice.speak(lines, proj, on_step=notify, files=takes,
                                     voice_key=voice_key)

    notify("اللقطات", 30)
    shot_plan = director.finish(idea, beats, proj, timed, total)

    picks = pick_stills(shot_plan["lines"])
    times = [round((shot_plan["lines"][i]["start"] + shot_plan["lines"][i]["end"]) / 2.0, 2)
             for i in picks]
    if not stills:
        # remote mode: the stills are rendered by the runner, so only the plan travels
        return {
            "proj": str(proj),
            "voice": voice_key,
            "stills": [],
            "times": times,
            "lines": [shot_plan["lines"][i] and lines[i] for i in picks],
            "estimate": None,
            "frames": max(1, int(round(shot_plan["end"] * int(config.RENDER_FPS)))),
            "end": shot_plan["end"],
        }
    notify("لقطات المراجعة", 34)
    times = kit.stills_times(proj, times)   # the names on disk are these times, not the asked-for ones
    stills_log = kit.stills(proj, times)
    rate = kit.rate_ms(stills_log) or 3600.0
    fps = int(config.RENDER_FPS)
    frames = max(1, int(round(shot_plan["end"] * fps)))
    estimate = frames * rate / 1000.0

    folder = proj / "check" / "stills"
    files = []
    for t in times:
        p = folder / ("t_%.2f.jpg" % t)
        if p.exists():
            files.append(str(p))
    return {
        "proj": str(proj),
        "voice": voice_key,
        "stills": files,
        "times": times,
        "lines": [shot_plan["lines"][i] and lines[i] for i in picks],
        "estimate": estimate,
        "frames": frames,
        "end": shot_plan["end"],
    }


def render_job(job, notify):
    idea = ideas.get(job["idea"])
    proj = Path(job["out_dir"] or (config.WORK_DIR / ("job-%04d-%s" % (job["id"], job["idea"]))))
    if not (proj / "config.json").exists():
        raise RuntimeError("لا يوجد مشروع جاهز لهذا الفيديو: %s" % proj)
    cfg = json.loads((proj / "config.json").read_text(encoding="utf-8"))
    fps = int(cfg.get("fps") or config.RENDER_FPS)
    shots = json.loads((proj / "shots.json").read_text(encoding="utf-8")) if (proj / "shots.json").exists() else {}
    end = float(shots.get("end") or 0) or 30.0
    expected = max(1, int(round(end * fps)))
    resuming = _resumable(proj)
    notify("الإطارات %d/%d" % (kit.frame_count(proj), expected), 36)

    stop = threading.Event()
    started = time.time()

    def watch():
        while not stop.wait(25):
            done = kit.frame_count(proj)
            elapsed = max(1.0, time.time() - started)
            rate = done / elapsed if done else 0
            eta = (expected - done) / rate if rate > 0.02 else None
            notify("الإطارات %d/%d" % (done, expected), 36 + int(52 * min(1.0, done / expected)), eta)

    watcher = threading.Thread(target=watch, daemon=True)
    watcher.start()
    try:
        if resuming:
            build_log = kit.resume(proj, fps, end, timeout=6 * 3600)
        else:
            build_log = kit.build(proj, "all", timeout=6 * 3600)
    finally:
        stop.set()

    video = proj / ("%s.mp4" % proj.name)
    if not video.exists():
        found = sorted(proj.glob("*.mp4"), key=lambda p: p.stat().st_mtime)
        if not found:
            raise RuntimeError("انتهى الرندر بلا ملف فيديو\n" + (build_log or "")[-1200:])
        video = found[-1]

    notify("الفحص", 92)
    # shots.json is written by the render itself, so the copy read before the build is empty
    # on a fresh film: the per-shot floor then silently never applies and the failure cannot
    # name a single shot. Re-read it here, where it exists.
    try:
        shots = json.loads((proj / "shots.json").read_text(encoding="utf-8")) or shots
    except (OSError, ValueError):
        pass
    measured = checks.verify(video, fps=fps, shots=shots.get("shots") or [])
    if not measured.get("ok_luma", True):
        raise RuntimeError(
            "لم يجتز الفيديو الفحص: أدنى سطوع %s (الحد 30)، %s إطاراً تحت الحد، فواصل سوداء %s"
            % (measured.get("min_luma"), measured.get("below"), measured.get("black_gaps"))
        )
    if not measured.get("ok_motion", True):
        per_shot = measured.get("shots") or []
        if per_shot:
            detail = "لقطات ساكنة %s، الحركة لكل لقطة %s" % (
                measured.get("still_shots"),
                ", ".join("%d raw %.2f norm %.2f luma %.0f" % (
                    s["shot"], s["motion"] or 0, s.get("motion_norm") or 0, s.get("luma") or 0)
                    for s in per_shot))
        else:
            # a gate that cannot name what it refused costs another render to understand
            detail = "لا توجد قائمة لقطات"
        raise RuntimeError(
            "لم يجتز الفيديو فحص الحركة: متوسط التغيّر %.2f (الحد %.2f)، %d عيّنة عند %d لقطة/ثانية، %s"
            % (measured.get("motion") or 0, checks.MIN_MOTION,
               measured.get("motion_frames") or 0, measured.get("motion_fps") or 0, detail)
        )

    # the ruler, in the log, on every film: half of a long afternoon went on a number that
    # looked like a property of the film when it was a property of the sampler
    LOG.info("gate: motion %.2f norm %.2f luma %.1f over %d samples at %d fps (film %s fps), "
             "floor %.2f, stillest shot %s of %d",
             measured.get("motion") or 0, measured.get("motion_norm") or 0,
             measured.get("luma") or 0, measured.get("motion_frames") or 0,
             measured.get("motion_fps") or 0, measured.get("film_fps") or "?",
             checks.MIN_MOTION, measured.get("motion_min"),
             len(measured.get("shots") or []))
    # every shot, three numbers: raw motion (the one the floor judges), the same motion
    # normalised to full contrast, and the shot's mean luma, so a still shot and a dark
    # shot can be told apart without another render
    for shot in measured.get("shots") or []:
        LOG.info("gate: shot %d %.2fs-%.2fs motion %.2f norm %.2f luma %.1f",
                 shot["shot"], shot.get("start") or 0, shot.get("end") or 0,
                 shot.get("motion") or 0, shot.get("motion_norm") or 0, shot.get("luma") or 0)

    texts = [ln for ln in (proj / "script.txt").read_text(encoding="utf-8").splitlines() if ln.strip()]
    seconds_real = measured.get("seconds") or end
    meta = None
    if config.LLM_STORY and llm.available():
        notify("العنوان والوصف", 95)
        meta = llm.write_meta(idea, texts) if idea else None
    if not meta:
        meta = _meta(idea, job["seconds"], seconds_real)
    meta["measured"] = measured
    meta["fps"] = fps
    meta["beats"] = len(texts)
    meta["engine"] = "voice" if job.get("voice_files") else (job.get("voice") or config.TTS_ENGINE)
    meta["voice"] = ("his own recording" if job.get("voice_files")
                     else (voices.normalize(job.get("voice")) or voices.default_id()))

    sheet = proj / "check" / "shots.jpg"
    if not sheet.exists():
        alt = proj / "check" / "final.jpg"
        sheet = alt if alt.exists() else None
    if not config.KEEP_FRAMES:
        import shutil

        shutil.rmtree(proj / "frames", ignore_errors=True)
    # his own recordings belong to this job only: keep the finished film and its
    # metadata, drop the raw takes and the mixed narration
    if job.get("voice_files"):
        import shutil

        shutil.rmtree(proj / "vo", ignore_errors=True)
        takes = config.WORK_DIR / "voice"
        for folder in takes.glob("%s-*" % job["chat_id"]):
            shutil.rmtree(folder, ignore_errors=True)
        LOG.info("removed the uploaded voice takes for job %s", job["id"])
    notify("التركيب", 100)
    return {"video": video, "sheet": sheet, "meta": meta, "seconds": seconds_real, "project": proj}
