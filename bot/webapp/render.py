"""From "an idea and a duration" to a finished film, on a box that cannot render.

The free box runs the site, the queue and the voice (all cheap, no browser). The
frames need Chromium, which needs about 600 MB, so a worker on another machine pulls
the prepared project over HTTP, renders it with the same kit and the same
pipeline.render_job the bot uses, and uploads the film back. The site then serves it
and sends it to the person's Telegram.
"""
import asyncio
import io
import json
import logging
import os
import re
import tarfile
import threading
import time
from pathlib import Path

from .. import config, pipeline, points, remote, style
from . import db, settings, tg

log = logging.getLogger(__name__)

FILM_DIR = config.WORK_DIR / "web"
# the same members remote.tarball() packs: a missing vo renders the film silent
TAR_MEMBERS = ("job.json", "config.json", "timing.json", "shots.json", "script.txt",
               "cues.json", "vo", "web", "sfx")


def preview_enabled():
    """Can this box show the shots before the render? Only with a runner to draw them."""
    return bool(config.WEB_PREVIEW) and remote.enabled() and remote.configured()


def charge(job, why=""):
    """Take the film's attempts. Once per job, and only when the render really starts."""
    from .. import store as _store

    if job.get("charged") or _store.get_setting("charged_%d" % int(job["id"])):
        return 0
    who = job.get("user_id") or job.get("web_account")
    try:
        cost = points.cost_for(job["seconds"])
    except Exception:
        cost = 0
    if not who or not cost or points.is_owner(who):
        _store.set_setting("charged_%d" % int(job["id"]), str(time.time()))
        return 0
    ok, why_not = points.can_afford(who, job["seconds"])
    if not ok:
        raise RuntimeError(why_not)
    points.charge(who, job["seconds"])
    _store.set_setting("charged_%d" % int(job["id"]), str(time.time()))
    log.info("web: job %s charged %s attempt(s)%s", job["id"], cost,
             (" (%s)" % why) if why else "")
    return cost


def _still_time(name):
    """The film time a still was rendered at, from its name: t_1.20.jpg -> 1.2."""
    m = re.match(r"^t_(\d+(?:\.\d+)?)\.jpg$", name or "")
    return float(m.group(1)) if m else None


def shots_for(job):
    """The preview stills on this disk, in film order.

    Two names are read: the runner PUTs `job-<id>-t_<sec>.jpg`, and the older chat route
    kept `job-<id>-shot-<n>.jpg`. Time wins, so the page shows the beats in order however
    they arrived.
    """
    folder = FILM_DIR
    found = []
    for i in range(1, 9):
        path = folder / ("job-%04d-shot-%d.jpg" % (int(job["id"]), i))
        if path.exists():
            found.append(((float(i), i), str(path)))
    for path in folder.glob("job-%04d-t_*.jpg" % int(job["id"])):
        when = _still_time(path.name.split("-", 2)[-1])
        if when is None:
            continue
        found.append(((when, 100 + int(when)), str(path)))
    found.sort(key=lambda pair: pair[0])
    return [path for _, path in found][:8]


def _refund(job, why):
    """A film that never rendered should not cost an attempt."""
    try:
        cost = points.cost_for(job["seconds"])
        who = job.get("user_id") or job.get("web_account")
        if cost and who and not points.is_owner(who):
            from .. import store

            store.points_add(who, cost)
            log.info("refunded %s point(s) for job %s (%s)", cost, job["id"], why)
            return cost
    except Exception:
        log.exception("refund failed for job %s", job.get("id"))
    return 0


def _announce_failure(job, back):
    """One channel line per failed film, and it carries the return of the attempt."""
    try:
        from .. import broadcast

        broadcast.film_failed(job.get("seconds"), back)
    except Exception:
        log.debug("channel post skipped", exc_info=True)


def _bot_and_loop():
    """The film bot and its loop, when the site runs inside it. (None, None) otherwise."""
    try:
        from . import tg

        app = tg._state.get("app")
        loop = tg._state.get("loop")
        if app is None or loop is None or not loop.is_running():
            return None, None
        return app.bot, loop
    except Exception:
        return None, None


def _prepare(job):
    def notify(text, percent=None, eta=None):
        db.job_status(job["id"], "webprep", step=text, progress=percent)

    log.info("web: preparing job %s (%s, %ss)", job["id"], job["idea"], job["seconds"])
    try:
        prep = pipeline.prepare_job(dict(job), notify, stills=False)
    except Exception as exc:
        log.exception("web: prepare failed for job %s", job["id"])
        db.job_finish(job["id"], error=str(exc)[:1500])
        back = _refund(job, "prepare failed")
        _announce_failure(job, back)
        if job.get("chat_id"):
            from .. import style as _style

            text = _style.film_failed(points.word(back) if back else "")
            tg.send(job["chat_id"], text)
        return
    try:
        db.job_set_out_dir(job["id"], prep["proj"])
    except Exception:
        log.debug("could not record the project dir for job %s", job["id"], exc_info=True)
    # the job goes into the project before it is packed: a runner never has to be told
    # which job it is holding, and a worker pulling project.tar gets the same file
    try:
        remote.write_job_file(prep["proj"], remote.job_payload(job, "film"))
    except Exception:
        log.warning("web: could not write job.json for job %s", job["id"], exc_info=True)
    if remote.enabled():
        # RENDER_MODE=remote: no worker polls this site, so hand the film to the same
        # upload-and-dispatch path the bot uses. A site film and a bot film end identical.
        # The stills go first when a preview is possible: he sees the shots, then decides.
        bot, loop = _bot_and_loop()
        if bot is None:
            db.job_status(job["id"], "web", step="في الانتظار، بانتظار الرندر", progress=35,
                          phase="render", prep=prep)
            log.warning("web: job %s prepared but no bot is attached to dispatch it", job["id"])
            return
        mode = "stills" if preview_enabled() else "film"
        try:
            future = asyncio.run_coroutine_threadsafe(
                remote.start(bot, dict(job), prep["proj"], mode, queue="web",
                             preview=(mode == "stills"),
                             shots=int(config.WEB_PREVIEW_SHOTS)), loop)
            future.result(timeout=120)
            if mode == "stills":
                db.job_status(job["id"], "webstills", step="نرسم اللقطات", progress=30,
                              phase="stills", prep=prep)
                log.info("web: job %s: drawing the preview stills", job["id"])
            else:
                charge(job, "start")     # no preview on this box: the render starts now
                db.job_status(job["id"], "webrunning", step="الرندر بدأ على الخادم",
                              progress=40, phase="remote", prep=prep)
                log.info("web: job %s dispatched to the runner", job["id"])
            return
        except Exception as exc:
            log.exception("web: could not dispatch job %s", job["id"])
            db.job_finish(job["id"], error="تعذّر إرسال الفيلم إلى الخادم: %s" % exc)
            back = _refund(job, "dispatch failed")
            _announce_failure(job, back)
            if job.get("chat_id"):
                from .. import style as _style

                text = _style.film_failed("")
                if back:
                    text += "\n\nأعدنا إليك %s." % points.word(back)
                tg.send(job["chat_id"], text)
            return
    db.job_status(job["id"], "web", step="في الانتظار، بانتظار الرندر", progress=35,
                  phase="render", prep=prep)
    log.info("web: job %s prepared, waiting for a render worker", job["id"])


def _reap():
    """A worker that stopped answering gives the film back to the queue.

    A film on a runner is not a worker on this box: the runner has its own six-hour
    ceiling and the watch thread ends the film the moment the run concludes, so it is
    never re-queued behind its own back.
    """
    limit = max(10, config.RENDER_TIMEOUT_MIN) * 60
    on_runner = max(limit, int(config.RENDER_WEB_TIMEOUT_MIN)) * 60
    for job in db.jobs_running():
        started = job.get("started") or 0
        mine = on_runner if (job.get("phase") or "") == "remote" else limit
        if started and time.time() - started > mine:
            db.job_release(job["id"], "توقف العامل، إعادة إلى الطابور")
            log.warning("web: job %s released after %ds", job["id"], time.time() - started)


def start_film(job_id, account_id):
    """«ابدأ الرندر»: charge the attempt, then hand the prepared film to the runner."""
    job = db.job(job_id)
    if not job or str(job.get("web_account")) != str(account_id):
        return None, "لا يوجد فيلم بهذا الرقم."
    if job["status"] not in ("webawait", "web", "failed"):
        return None, "هذا الفيلم ليس بانتظار قرارك الآن."
    if job["status"] == "failed":
        # a film that failed can be rendered again from the same project, and the retry
        # pays again: the failed attempt went back to the person when it failed
        db.job_status(job_id, "webawait", step="إعادة الرندر", progress=30, error="")
        job = db.job(job_id) or job
    # nothing is taken from the person until this box can actually start the film: a
    # start that cannot happen must never cost an attempt
    bot, loop = _bot_and_loop()
    if bot is None:
        return None, "الخادم غير جاهز الآن. أعد المحاولة بعد قليل."
    proj = project_dir(job)
    if not (proj / "config.json").exists():
        fail(job_id, "مشروع الفيلم لم يعد على القرص")
        return None, "مشروع الفيلم لم يعد على القرص."
    try:
        charge(job, "start")
    except Exception as exc:
        return None, str(exc)
    prep = {"proj": str(proj)}
    try:
        future = asyncio.run_coroutine_threadsafe(
            remote.start(bot, dict(job), str(proj), "film", queue="web"), loop)
        future.result(timeout=120)
    except Exception as exc:
        log.exception("web: could not start job %s", job_id)
        fail(job_id, "تعذّر بدء الرندر: %s" % exc)
        return None, "تعذّر بدء الرندر الآن. جرّب مرة أخرى."
    db.job_status(job_id, "webrunning", step="الرندر بدأ على الخادم", progress=40,
                  phase="remote", prep=prep)
    log.info("web: job %s started by its owner", job_id)
    return db.job(job_id), ""


def back_to_edit(job_id, account_id):
    """«رجوع للتعديل»: nothing was charged, so nothing to refund: the film is called off."""
    job = db.job(job_id)
    if not job or str(job.get("web_account")) != str(account_id):
        return None, "لا يوجد فيلم بهذا الرقم."
    if job["status"] not in ("webawait", "web", "webstills", "failed"):
        return None, "هذا الفيلم ليس بانتظار قرارك الآن."
    db.job_status(job_id, "canceled", step="أُلغي: رجوع للتعديل")
    log.info("web: job %s went back to editing", job_id)
    return db.job(job_id), ""


def _still_ok(path):
    """Is this still a picture of something, or an empty frame?

    A preview he cannot see is worse than no preview: an almost-black frame with no
    detail is not the film, and approving it would be approving nothing. ffmpeg reports
    the average brightness and how much the pixels vary; a real scene has both.
    """
    import subprocess

    try:
        out = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(path), "-vf", "signalstats,metadata=print",
             "-f", "null", "-"],
            capture_output=True, text=True, timeout=60).stderr
    except Exception:
        return True                       # cannot judge it: do not block on our own check
    luma = None
    for line in out.splitlines():
        if "lavfi.signalstats.YAVG" in line:
            try:
                luma = float(line.rsplit("=", 1)[-1])
            except ValueError:
                pass
    if luma is None:
        return True
    return luma >= 12.0


def save_still(job_id, name, data):
    """A worker PUT a preview still: keep it where the film page looks for it.

    `name` is the runner's own file name (t_1.20.jpg) or, from the older route, a shot
    number. A near-black frame is refused, the same guard the chat route had, so a broken
    still never reaches the page. Returns the path, or None when it was refused.
    """
    FILM_DIR.mkdir(parents=True, exist_ok=True)
    name = str(name or "")
    if name.isdigit():
        stored = "job-%04d-shot-%d.jpg" % (int(job_id), int(name))
    elif _still_time(name) is not None:
        stored = "job-%04d-%s" % (int(job_id), name)
    else:
        stored = "job-%04d-shot-%s.jpg" % (int(job_id), name.replace(".jpg", "")[:40])
    path = FILM_DIR / stored
    if isinstance(data, (bytes, bytearray)):
        tmp = path.with_suffix(".part")
        with open(tmp, "wb") as fh:
            fh.write(data)
        os.replace(tmp, path)
    else:
        os.replace(str(data), path)
    if not _still_ok(path):
        log.warning("web: job %s: still %s came back empty (near-black), not shown",
                    job_id, name)
        try:
            path.unlink()
        except OSError:
            pass
        return None
    log.info("web: job %s: still %s uploaded by the runner", job_id, name)
    return str(path)


def _pull_stills(job, file_ids):
    """Bring the runner's stills onto this disk, so the film's page can show them."""
    job_id = int(job["id"])
    FILM_DIR.mkdir(parents=True, exist_ok=True)
    out = []
    for i, file_id in enumerate(list(file_ids)[:8], 1):
        if not file_id:
            continue
        path = FILM_DIR / ("job-%04d-shot-%d.jpg" % (job_id, i))
        got = remote.fetch_file(file_id, path)
        if not got:
            continue
        if not _still_ok(path):
            log.warning("web: job %s: still %d came back empty (near-black), not shown",
                        job_id, i)
            try:
                path.unlink()
            except OSError:
                pass
            continue
        out.append(str(path))
    return out


def _delivered_film(job_id, state):
    """The film the runner delivered, or None. Never a chat: the bytes are the delivery.

    The runner PUTs the film and records {url, bytes, sha256} in the state file. The copy
    on this disk is checked against that sha256; when it is missing or does not match, the
    app asks its own worker route for the bytes (the PUT may have landed on another box).
    """
    import hashlib
    import urllib.request

    film = state.get("film") or {}
    want = str(film.get("sha256") or "").lower()
    path = FILM_DIR / ("job-%04d.mp4" % int(job_id))
    if path.exists() and path.stat().st_size:
        if not want or hashlib.sha256(path.read_bytes()).hexdigest() == want:
            return str(path)
        log.warning("web: job %s: the film on disk does not match the runner's sha256", job_id)
    url = str(film.get("url") or "")
    if url:
        try:
            req = urllib.request.Request(url, headers={"X-Worker-Key": settings.RENDER_KEY or ""})
            with urllib.request.urlopen(req, timeout=300) as resp:
                data = resp.read()
            if data and (not want or hashlib.sha256(data).hexdigest() == want):
                FILM_DIR.mkdir(parents=True, exist_ok=True)
                tmp = path.with_suffix(".part")
                with open(tmp, "wb") as fh:
                    fh.write(data)
                os.replace(tmp, path)
                log.info("web: job %s: film pulled back from %s (%d bytes)", job_id, url, len(data))
                return str(path)
            log.warning("web: job %s: the film from %s did not match the sha256", job_id, url)
        except Exception:
            log.warning("web: job %s: could not pull the film from %s", job_id, url,
                        exc_info=True)
    if not state.get("site") and not film:
        # a runner from before this build may still have sent it to a chat; the app only
        # reads it back, it never asks for one
        return remote.fetch_film(state.get("video_file_id"), job_id)
    return None


def _watch_remote():
    """Follow the runner for every dispatched site film, preview first.

    Nothing here waits for a timeout: the preview's stills land and the film waits for
    his word; the runner says done and the film comes back; the runner says failed; or the
    run ends without what it was asked for, which is a failure (or, for a preview, a
    reason to start the film without one).
    """
    for job in db.jobs_running("webrunning", "webstills"):
        job_id = job["id"]
        column = job.get("phase") or ""
        if column == "stills":
            preview = remote.read_preview(job_id, queue="web") or {}
            state = remote.read_state(job_id, queue="web") or {}
            on_disk = shots_for(job)
            if state.get("phase") == "failed" and state.get("site"):
                fail(job_id, (state.get("error") or "فشل تجهيز اللقطات")[:1500])
                continue
            if on_disk or preview.get("file_ids"):
                shots = on_disk or _pull_stills(job, preview["file_ids"])
                db.job_status(job_id, "webawait", step="راجع اللقطات", progress=30,
                              phase="preview",
                              prep={"shots": shots, "times": preview.get("times") or [],
                                    "lines": preview.get("lines") or []})
                log.info("web: job %s: %d stills ready for review", job_id, len(shots))
                continue
            run = remote.run_state(job_id, queue="web")
            if run and run[0] == "completed":
                # the preview never arrived: the film must still be able to run
                log.warning("web: job %s: no preview from run %s, starting the film",
                            job_id, run[3])
                started, error = start_film(job_id, job.get("web_account"))
                if error:
                    fail(job_id, error)
            continue
        if column != "remote":
            continue
        state = remote.read_state(job_id, queue="web") or {}
        phase = state.get("phase")
        if not phase:
            run = remote.run_state(job_id, queue="web")
            if run and run[0] == "completed":
                state = remote.read_state(job_id, queue="web") or {}
                phase = state.get("phase")
                if not phase:
                    log.info("web: job %s: run %s finished %s with no state",
                             job_id, run[3], run[1])
                    fail(job_id, "انتهى الخادم بلا نتيجة: %s" % (run[1] or "?"))
                    continue
            if not phase:
                continue
        if phase == "awaiting":
            shots = shots_for(job) or _pull_stills(job, state.get("stills_file_ids") or [])
            db.job_status(job_id, "webawait", step="راجع اللقطات", progress=30,
                          phase="preview",
                          prep={"shots": shots, "times": state.get("times") or [],
                                "lines": state.get("lines") or [],
                                "estimate": state.get("estimate")})
            log.info("web: job %s: %d stills ready for review", job_id, len(shots))
            continue
        if phase == "done":
            local = _delivered_film(job_id, state)
            if not local:
                log.warning("web: job %s rendered but the film did not come back", job_id)
                fail(job_id, "اكتمل الرندر على الخادم لكن الفيلم لم يصل إلى الموقع")
                continue
            save_film(job_id, local, meta=state.get("meta"))
            log.info("web: job %s done, film back on this disk", job_id)
        elif phase == "failed":
            fail(job_id, (state.get("error") or "فشل الرندر")[:1500])


def start_watch():
    """One thread watching the runner, so a site film never waits on a timeout."""
    def loop():
        while True:
            try:
                _watch_remote()
            except Exception:
                log.exception("web: remote watch error")
            time.sleep(max(10, config.RENDER_POLL_SECONDS))

    thread = threading.Thread(target=loop, name="web-remote", daemon=True)
    thread.start()
    return thread


def start_pump():
    """One thread, one film at a time, same rule as the bot's own worker."""
    def loop():
        while True:
            try:
                _reap()
                job = db.job_next_to_prepare()
                if not job:
                    time.sleep(4)
                    continue
                _prepare(job)
            except Exception:
                log.exception("web: pump error")
                time.sleep(5)

    thread = threading.Thread(target=loop, name="web-prepare", daemon=True)
    thread.start()
    if remote.enabled():
        start_watch()
    return thread


# ---------------------------------------------------------------- worker side

def project_dir(job):
    """The project folder: recorded when the job ran, else found by its id.

    The folder is WORK_DIR/job-<4 digits>-<slug>, so it is globbed, never built from the
    id and the idea (the slug can differ from the stored one).
    """
    if job.get("out_dir") and Path(job["out_dir"]).is_dir():
        return Path(job["out_dir"])
    found = sorted(config.WORK_DIR.glob("job-%04d-*" % int(job["id"])))
    if found:
        return found[0]
    return config.WORK_DIR / ("job-%04d-%s" % (job["id"], job["idea"]))


def tar_bytes(job):
    """The prepared project, ready for a machine that has Chromium."""
    root = project_dir(job)
    if not (root / "config.json").exists():
        raise RuntimeError("the project is not prepared yet")
    try:
        # a worker pulling project.tar gets the same refreshed engine a dispatch would
        from .. import kit as _kit

        _kit.refresh_engine(root)
    except Exception:
        log.warning("web: could not refresh the engine in %s", root, exc_info=True)
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name in TAR_MEMBERS:
            path = root / name
            if not path.exists():
                continue
            # wrapped in the project's own folder, exactly as remote.tarball() packs it,
            # so the runner unpacks one project root and not whichever folder came first
            tar.add(str(path), arcname="%s/%s" % (root.name, name))
    blob = buf.getvalue()
    log.info("web: project tarball for job %s: %s, %d bytes", job["id"], root.name, len(blob))
    return blob


def claim(worker=""):
    """Hand the next prepared film to a worker. A film whose project is missing goes
    back to preparation instead of blocking the queue."""
    for _ in range(6):
        job = db.job_next_to_render()
        if not job:
            return None
        root = project_dir(job)
        if not (root / "config.json").exists():
            log.warning("web: job %s has no project on disk, back to preparation", job["id"])
            db.job_status(job["id"], "webprep", step="إعادة التجهيز", progress=2)
            continue
        db.job_mark_running(job["id"], root)
        log.info("web: job %s claimed by %s", job["id"], worker or "a worker")
        return {
            "id": job["id"],
            "idea": job["idea"],
            "seconds": job["seconds"],
            "created": job["created"],
            "project": "/api/render/web/%d/project.tar" % job["id"],
            "fps": config.RENDER_FPS,
            "profile": config.RENDER_PROFILE,
        }
    return None


def progress(job_id, step, percent=None):
    job = db.job(job_id)
    if not job or job["status"] != "webrunning":
        return False
    db.job_status(job_id, "webrunning", step=step or "جارٍ الإنتاج",
                  progress=max(35, min(99, int(percent or 35))))
    return True


def _caption(job, meta):
    title = (meta or {}).get("title") or ""
    desc = (meta or {}).get("description") or ""
    tags = (meta or {}).get("hashtags") or ""
    measured = (meta or {}).get("measured") or {}
    lines = []
    if title:
        lines.append("✅ %s" % title)
    if desc:
        lines.append("🎥 %s" % desc)
    lines.append("⏳ %d ثانية" % int(round(measured.get("seconds") or job["seconds"])))
    if tags:
        lines.append("")
        lines.append(tags)
    return "\n".join(lines)


def save_film(job_id, data, meta=None):
    """A worker uploaded the film: keep it, close the job, hand it to Telegram.

    `data` is either the bytes or the path of the file the upload already wrote.
    """
    job = db.job(job_id)
    if not job:
        raise RuntimeError("no such job")
    FILM_DIR.mkdir(parents=True, exist_ok=True)
    path = FILM_DIR / ("job-%04d.mp4" % int(job_id))
    if isinstance(data, (str, bytes)) and not isinstance(data, (bytes, bytearray)):
        if os.path.abspath(str(data)) != os.path.abspath(str(path)):
            os.replace(data, path)
    elif isinstance(data, (bytes, bytearray)):
        tmp = path.with_suffix(".part")
        with open(tmp, "wb") as fh:
            fh.write(data)
        os.replace(tmp, path)
    else:
        os.replace(str(data), path)
    db.job_finish(job_id, video=str(path), meta=meta or {})
    log.info("web: job %s done, %s bytes", job_id, os.path.getsize(path))
    try:
        from .. import broadcast

        broadcast.film(job["seconds"])
    except Exception:
        log.debug("channel post skipped", exc_info=True)
    if job.get("chat_id") and not job.get("web_account"):
        # a bot film goes to its chat; a site film stays on the site
        tg.send_video(job["chat_id"], path, _caption(job, meta))
    return path


def fail(job_id, error):
    job = db.job(job_id)
    if not job:
        return False
    # the operator's reason is a log line and a column in the row, never the person's text
    log.warning("web: job %s failed: %s", job_id, (error or "no reason given")[:400])
    db.job_finish(job_id, error=(error or "render failed")[:1500])
    back = _refund(job, "render failed")
    if back:
        # the attempt went back to the person, so a second try pays again instead of
        # riding on the marker the first try left
        from .. import store as _store

        _store.set_setting("charged_%d" % int(job["id"]), "")
    _announce_failure(job, back)
    if job.get("chat_id"):
        from .. import style as _style

        tg.send(job["chat_id"], _style.film_failed(points.word(back) if back else ""))
    return True
