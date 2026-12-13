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
import tarfile
import threading
import time
from pathlib import Path

from .. import config, pipeline, points, remote, style
from . import db, settings, tg

log = logging.getLogger(__name__)

FILM_DIR = config.WORK_DIR / "web"
TAR_MEMBERS = ("job.json", "config.json", "shots.json", "script.txt", "cues.json", "web", "vo")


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
            text = "تعذّر تجهيز الفيلم.\n\n%s" % str(exc)[:400]
            if back:
                text += "\n\nأعدنا إليك %s." % points.word(back)
            tg.send(job["chat_id"], text)
        return
    # the job goes into the project before it is packed: a runner never has to be told
    # which job it is holding, and a worker pulling project.tar gets the same file
    try:
        remote.write_job_file(prep["proj"], remote.job_payload(job, "film"))
    except Exception:
        log.warning("web: could not write job.json for job %s", job["id"], exc_info=True)
    if remote.enabled():
        # RENDER_MODE=remote: no worker polls this site, so hand the film to the same
        # upload-and-dispatch path the bot uses. A site film and a bot film end identical.
        bot, loop = _bot_and_loop()
        if bot is None:
            db.job_status(job["id"], "web", step="في الانتظار، بانتظار الرندر", progress=35,
                          phase="render", prep=prep)
            log.warning("web: job %s prepared but no bot is attached to dispatch it", job["id"])
            return
        try:
            future = asyncio.run_coroutine_threadsafe(
                remote.start(bot, dict(job), prep["proj"], "film", queue="web"), loop)
            future.result(timeout=120)
            db.job_status(job["id"], "webrunning", step="الرندر بدأ على الخادم", progress=40,
                          phase="remote", prep=prep)
            log.info("web: job %s dispatched to the runner", job["id"])
            return
        except Exception as exc:
            log.exception("web: could not dispatch job %s", job["id"])
            db.job_finish(job["id"], error="تعذّر إرسال الفيلم إلى الخادم: %s" % exc)
            back = _refund(job, "dispatch failed")
            _announce_failure(job, back)
            if job.get("chat_id"):
                text = "تعذّر إرسال الفيلم إلى الخادم.\n\n%s" % str(exc)[:400]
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


def _watch_remote():
    """Follow the runner for every dispatched site film.

    Three outcomes, and none of them waits for the timeout: the runner says done and the
    film is pulled onto this disk, the runner says failed, or the workflow run ends
    without writing any state at all, which is a failure of its own.
    """
    for job in db.jobs_running():
        if (job.get("phase") or "") != "remote":
            continue
        job_id = job["id"]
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
        if phase == "done":
            local = remote.fetch_film(state.get("video_file_id"), job_id)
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
    if job.get("out_dir"):
        return Path(job["out_dir"])
    return config.WORK_DIR / ("job-%04d-%s" % (job["id"], job["idea"]))


def tar_bytes(job):
    """The prepared project, ready for a machine that has Chromium."""
    root = project_dir(job)
    if not (root / "config.json").exists():
        raise RuntimeError("the project is not prepared yet")
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name in TAR_MEMBERS:
            path = root / name
            if not path.exists():
                continue
            tar.add(str(path), arcname=name)
    buf.seek(0)
    return buf.getvalue()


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
            "project": "/api/render/%d/project.tar" % job["id"],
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
    if job.get("chat_id"):
        tg.send_video(job["chat_id"], path, _caption(job, meta))
    return path


def fail(job_id, error):
    job = db.job(job_id)
    if not job:
        return False
    db.job_finish(job_id, error=(error or "render failed")[:1500])
    back = _refund(job, "render failed")
    _announce_failure(job, back)
    if job.get("chat_id"):
        text = "لم يكتمل الفيلم في الرندر.\n\n%s" % (error or "")[:400]
        if back:
            text += "\n\nأعدنا إليك %s." % points.word(back)
        tg.send(job["chat_id"], text)
    return True
