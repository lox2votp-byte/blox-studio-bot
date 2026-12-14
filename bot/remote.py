"""Remote rendering: hand a film to a GitHub Actions runner.

The bot on a small host keeps the chat, the ideas, the voice and the queue; the frames
and the encode happen on a runner, which sends the film to the chat itself and writes
the outcome to a small file in the repo. The bot polls that file and mirrors it into
its own database, so the shared state is: the bot's SQLite for the queue and balances,
plus one JSON per job on the state branch for what the runner did.

Nothing renders here when RENDER_MODE=remote.
"""
import asyncio
import datetime
import json
import logging
import tarfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import config, style, store

log = logging.getLogger(__name__)

STATE_DIR = "state"


def state_name(job_id, queue="bot"):
    """The state file for one job. The queue is in the name so the two queues can never
    read each other's outcome, whatever their ids happen to be."""
    return "%s-%d.json" % (queue or "bot", int(job_id))


def legacy_state_name(job_id):
    """The name 13.18 and earlier wrote. Read as a fallback so a film already in flight
    when this version deploys still finishes."""
    return "job-%d.json" % int(job_id)


def enabled():
    return config.RENDER_MODE == "remote"


def configured():
    return bool(config.GITHUB_TOKEN and config.GITHUB_REPO)


# --------------------------------------------------------------------------- github

def _request(method, url, payload=None, raw=None, content_type="application/json"):
    data = raw if raw is not None else (json.dumps(payload).encode() if payload is not None else None)
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", "Bearer " + config.GITHUB_TOKEN)
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    if data is not None:
        req.add_header("Content-Type", content_type)
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = resp.read()
    return json.loads(body) if body.strip() else {}


def dispatch(inputs):
    """workflow_dispatch on the render workflow. Returns the API answer (usually empty)."""
    url = "https://api.github.com/repos/%s/actions/workflows/%s/dispatches" % (
        config.GITHUB_REPO, config.GITHUB_WORKFLOW)
    return _request("POST", url, {"ref": config.GITHUB_REF, "inputs": inputs})


def _read_state_file(name, job_id):
    url = "https://api.github.com/repos/%s/contents/%s/%s?ref=%s" % (
        config.GITHUB_REPO, STATE_DIR, name, config.RENDER_STATE_BRANCH)
    try:
        answer = _request("GET", url)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return {}
        log.warning("state read failed for job %s (%s): %s", job_id, name, exc)
        return {}
    except Exception as exc:
        log.warning("state read failed for job %s (%s): %s", job_id, name, exc)
        return {}
    import base64

    try:
        return json.loads(base64.b64decode(answer.get("content", "")).decode("utf-8"))
    except Exception:
        return {}


def other_queue(queue):
    return "bot" if (queue or "bot") == "web" else "web"


def read_state(job_id, queue="bot"):
    """The runner's report for one job, or {} when it has not written one yet.

    Three names are tried in order: the queue's own file, the other queue's name, then the
    pre-13.19 name. The middle one costs nothing and covers a disagreement with the runner
    about which prefix a run writes, and the last keeps a film that was already running
    when this version deployed from being left behind.
    """
    for name in (state_name(job_id, queue), state_name(job_id, other_queue(queue)),
                 legacy_state_name(job_id)):
        found = _read_state_file(name, job_id)
        if found:
            return found
    return {}


# ------------------------------------------------------------------------- the hand-off

JOB_FILE = "job.json"


def job_payload(job, mode):
    """The job as it travels with the project: every column of the row, then the hand-off.

    The row goes whole on purpose. A partial job fails minutes into a run, on a missing
    idea or a missing voice, long after the queue said the film had started: `render_job`
    reads idea, seconds, chat_id, voice and voice_files, and a film started from the bot
    carries all of them.
    """
    payload = {}
    for key, value in dict(job).items():
        try:
            json.dumps(value, ensure_ascii=False)
            payload[key] = value
        except (TypeError, ValueError):
            payload[key] = str(value)
    payload.update({
        "id": int(job["id"]),
        "mode": mode,
        "chat_id": int(_delivery_chat(job) or 0),
        "note_id": int(job.get("note_id") or 0),
        "times": [round(float(t), 2) for t in (job.get("times") or [])],
        "fps": int(config.RENDER_FPS),
        "seconds": int(job.get("seconds") or 0),
        "idea": job.get("idea") or "",
        "lines": [ln for ln in (job.get("lines") or []) if isinstance(ln, str)],
        "site": bool(job.get("web_account")),
    })
    return payload


def write_job_file(proj, payload):
    """Put job.json inside the project dir, so packing it is enough."""
    if not proj:
        raise RuntimeError(
            "the job has no project directory: it was dispatched before its folder was "
            "recorded, so there is nothing to pack")
    proj = Path(proj)
    proj.mkdir(parents=True, exist_ok=True)
    path = proj / JOB_FILE
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    return path


def tarball(proj):
    """The prepared project as one file: what the runner needs, nothing else."""
    proj = Path(proj)
    out = proj.parent / (proj.name + ".tar.gz")
    with tarfile.open(out, "w:gz") as tf:
        for sub in ("web", "vo"):
            p = proj / sub
            if p.exists():
                tf.add(p, arcname="%s/%s" % (proj.name, sub))
        for name in (JOB_FILE, "config.json", "timing.json", "shots.json", "script.txt", "cues.json"):
            p = proj / name
            if p.exists():
                tf.add(p, arcname="%s/%s" % (proj.name, name))
    size = out.stat().st_size
    log.info("project tarball %s: %d bytes", out.name, size)
    return out


TELEGRAM_FETCH_LIMIT = 20 * 1024 * 1024      # a bot cannot download a file over 20 MB


def project_link(job, queue="bot"):
    """The project over HTTPS from the site's own route.

    The runner fetches the tarball itself, so the bot API's 20 MB download ceiling no
    longer applies. The queue is in the path because a bot job and a site job both count
    from 1: an id alone could serve the wrong project. An empty string means the site is
    not set up to serve it, and the caller falls back to a Telegram file_id.
    """
    try:
        from .webapp import settings as _web

        key = _web.RENDER_KEY
    except Exception:
        key = ""
    base = str(config.SITE_URL or "").strip().rstrip("/")
    if not base or not key:
        log.warning("job %s: no WEB_BASE_URL/WEB_RENDER_KEY, the project goes through "
                    "Telegram and a project over 20 MB cannot be fetched", job.get("id"))
        return ""
    return "%s/api/render/%s/%d/project.tar" % (base, queue, int(job["id"]))


async def upload(bot, job, proj, path=None):
    """Send the project to the render-log chat and return the file id the runner fetches.

    Any non-zero id is accepted: a private chat, a group or a channel. The destination is
    never judged by its shape, only the send itself can fail, and the sentence below names
    the real cause when nothing is configured.
    """
    chat = config.RENDER_LOG_CHAT_ID
    if not chat:
        raise RuntimeError(
            "RENDER_LOG_CHAT_ID غير مضبوط في البيئة. عيّن معرّف المحادثة التي يُرسل إليها "
            "مشروع الرندر: محادثتك مع البوت، أو مجموعة، أو قناة. أي معرّف غير صفري مقبول.")
    path = Path(path) if path else tarball(proj)
    try:
        with open(path, "rb") as fh:
            msg = await bot.send_document(
                chat_id=chat, document=fh,
                filename="%s.tar.gz" % Path(proj).name,
                caption="مشروع الرندر للفيلم %s" % job["id"],
            )
    except Exception as exc:
        detail = getattr(exc, "message", None) or str(exc) or exc.__class__.__name__
        raise RuntimeError("تعذّر إرسال مشروع الرندر إلى %s: %s"
                           % (chat, " ".join(str(detail).split())[:300]))
    log.info("job %s uploaded to the render log as %s", job["id"], msg.document.file_id)
    return msg.document.file_id


def _delivery_chat(job):
    """Where the runner sends the finished film.

    A bot film goes to its own chat. A site film has no chat at all: the runner PUTs the
    film and its stills to the site with the worker key, so nothing about a film made on
    the site is ever sent to Telegram, not to a log chat and not to his DM.
    """
    if job.get("web_account"):
        return 0
    chat = job.get("chat_id") or 0
    if chat:
        return chat
    return config.RENDER_LOG_CHAT_ID or config.OWNER_ID or 0


def fetch_file(file_id, dest):
    """Download one Telegram file onto this box. Used for the preview stills."""
    import urllib.parse

    token = config.TOKEN
    if not (token and file_id):
        return None
    api = "https://api.telegram.org/bot%s/" % token
    try:
        with urllib.request.urlopen(api + "getFile?" + urllib.parse.urlencode({"file_id": file_id}),
                                    timeout=30) as resp:
            answer = json.loads(resp.read())
        if not answer.get("ok"):
            log.warning("file lookup failed: %s", answer.get("description"))
            return None
        path_on_telegram = answer["result"]["file_path"]
        urllib.request.urlretrieve(
            "https://api.telegram.org/file/bot%s/%s" % (token, path_on_telegram), str(dest))
        return str(dest)
    except Exception as exc:
        log.warning("could not download %s: %s", file_id, exc)
        return None


def _fetch_film(file_id, job_id):
    """Download a remotely rendered film onto this box. Returns the path, or None.

    Plain HTTPS with the bot token: no client, no event loop, so it runs happily in the
    poll thread.
    """
    import urllib.parse

    token = config.TOKEN
    if not (token and file_id):
        return None
    api = "https://api.telegram.org/bot%s/" % token
    query = urllib.parse.urlencode({"file_id": file_id})
    try:
        with urllib.request.urlopen(api + "getFile?" + query, timeout=30) as resp:
            answer = json.loads(resp.read())
        if not answer.get("ok"):
            log.warning("render file lookup failed: %s", answer.get("description"))
            return None
        path_on_telegram = answer["result"]["file_path"]
        folder = config.WORK_DIR / "web"
        folder.mkdir(parents=True, exist_ok=True)
        dest = folder / ("job-%d.mp4" % int(job_id))
        urllib.request.urlretrieve(
            "https://api.telegram.org/file/bot%s/%s" % (token, path_on_telegram), dest)
        log.info("job %s: film pulled back to %s", job_id, dest)
        return str(dest)
    except Exception as exc:
        log.warning("could not pull film %s back: %s", job_id, exc)
        return None


def run_key(job_id, queue="bot"):
    """The settings key that remembers a job's workflow run.

    A site film and a bot film both count from 1 in their own tables, so the site's
    runs are kept under their own key instead of overwriting a bot job's run.
    """
    if queue == "web":
        return "remote_run_web_%d" % int(job_id)
    return "remote_run_%d" % int(job_id)


def read_preview(job_id, queue="bot"):
    """The preview's own file: the stills' ids, or {} when there is no preview.

    Same tolerance as read_state: the queue's own name, then the other one.
    """
    for name in (state_name(job_id, queue), state_name(job_id, other_queue(queue))):
        found = _read_state_file("preview-" + name, job_id)
        if found:
            return found
    return {}


async def start(bot, job, proj, mode, queue="bot", preview=False, shots=0):
    """Upload the project, dispatch the workflow, and mark the job remote.

    `queue` says whose job this is: "bot" for the film bot's own queue, "web" for a
    film started on the site. Only the bot's queue is marked here; the site keeps its
    own row, and its pump follows the run.
    """
    try:
        from . import kit as _kit

        _kit.refresh_engine(proj)
    except Exception:
        log.warning("job %s: could not refresh the engine from the kit", job.get("id"),
                    exc_info=True)
    write_job_file(proj, job_payload(job, mode))
    # the project goes over HTTPS when the site can serve it; a Telegram upload stays as
    # a fallback only while the tarball is small enough for a bot to download again
    url = project_link(job, queue)
    if url:
        # the runner fetches the project itself; Telegram is not touched at all
        log.info("job %s: project goes over HTTPS (%s)", job["id"], url)
        file_id = ""
    elif queue == "web":
        # a site film has no chat to fall back to, and it must not get one
        raise RuntimeError("فيلم الموقع يحتاج WEB_BASE_URL وWEB_RENDER_KEY ليأخذ المشروع، "
                           "ولا يُرسل مشروع فيلم الموقع إلى تيليكرام.")
    else:
        file_id = await upload(bot, job, proj)
    inputs = {
        "mode": mode,
        "job_id": str(job["id"]),
        "project_url": url,
        "file_id": file_id,
        "chat_id": str(_delivery_chat(job)),
        "note_id": str(job.get("note_id") or ""),
        "times": ",".join("%.2f" % t for t in (job.get("times") or [])),
        "fps": str(int(config.RENDER_FPS)),
        "queue": queue,
        "run_name": run_name(job["id"], queue),
        "preview": "true" if preview else "false",
        # a site film is delivered by PUT, never to a chat, and the workflow says so
        "site": "true" if job.get("web_account") else "false",
        "shots": str(int(shots or 0)),
    }
    started_at = datetime.datetime.now(datetime.timezone.utc).timestamp()
    await asyncio.to_thread(dispatch, inputs)
    if queue != "web":
        store.set_remote(job["id"], mode)
    try:
        await asyncio.sleep(4)
        run_id = await asyncio.to_thread(_latest_run_id, started_at, run_name(job["id"], queue))
        if run_id:
            store.set_setting(run_key(job["id"], queue), str(run_id))
            log.info("job %s: workflow run %s", job["id"], run_id)
    except Exception:
        log.warning("could not record the workflow run for job %s", job["id"], exc_info=True)
    log.info("job %s dispatched to %s (%s)", job["id"], config.GITHUB_REPO, mode)


def eta_text():
    return style.remote_wait(config.RENDER_ETA_MIN)


# ------------------------------------------------------------------------ the poll loop

def run_name(job_id, queue="bot"):
    """The name the workflow gives its run, so a job can find its own run by name."""
    return "job-%s-%s" % (job_id, queue)


def _latest_run_id(after_epoch, name=""):
    """The workflow run this dispatch created.

    Matched by the run's name (`job-<id>-<queue>`) first: two dispatches in the same
    minute, a site film and a bot film, each still find their own run. The time window
    stays only as a fallback for a workflow that has no run-name yet.
    """
    url = ("https://api.github.com/repos/%s/actions/workflows/%s/runs"
           "?event=workflow_dispatch&per_page=20" % (config.GITHUB_REPO, config.GITHUB_WORKFLOW))
    answer = _request("GET", url)
    newest = None
    for run in answer.get("workflow_runs") or []:
        if name and run.get("name") == name:
            return run.get("id")
        created = run.get("created_at") or ""
        try:
            stamp = datetime.datetime.fromisoformat(created.replace("Z", "+00:00")).timestamp()
        except Exception:
            stamp = 0
        if newest is None and stamp >= after_epoch - 60:
            newest = run.get("id")
    if name:
        log.warning("no run named %s yet; falling back to the newest dispatch", name)
    return newest


def run_state(job_id, queue="bot"):
    """(status, conclusion, url, run_id) of the job's workflow run, or None."""
    run_id = store.get_setting(run_key(job_id, queue))
    if not run_id:
        return None
    try:
        answer = _request("GET", "https://api.github.com/repos/%s/actions/runs/%s"
                                 % (config.GITHUB_REPO, run_id))
    except Exception as exc:
        log.debug("run state failed for job %s: %s", job_id, exc)
        return None
    return (answer.get("status"), answer.get("conclusion"),
            answer.get("html_url") or "", answer.get("id"))


async def poll_loop(bot):
    """Mirror the runner's reports into the database, once every POLL seconds."""
    loop = asyncio.get_running_loop()
    while True:
        try:
            await asyncio.to_thread(_poll_once, bot, loop)
        except Exception:
            log.warning("remote poll failed", exc_info=True)
        await asyncio.sleep(config.RENDER_POLL_SECONDS)


def _fail(bot, loop, job, error, text):
    """Mark the job failed, give his attempts back, and tell him once."""
    store.finish(job["id"], error=error)
    try:
        from . import points as _points

        back = _points.refund(job)
        from . import broadcast

        broadcast.film_failed(job.get("seconds"), back)
        if back:
            text = text + "\n%s أعدنا إليك: %s" % (style.POINTS, _points.word(back))
    except Exception:
        log.warning("refund failed for job %s", job["id"], exc_info=True)
    _tell(bot, loop, job["chat_id"], text)


def _poll_once(bot, loop):
    for job in store.remote_jobs():
        state = read_state(job["id"]) or {}
        phase = state.get("phase")
        if not phase:
            run = run_state(job["id"])
            if run and run[0] == "completed":
                state = read_state(job["id"]) or {}
                phase = state.get("phase")
                if not phase:
                    log.info("job %s: run %s finished %s with no state", job["id"], run[3], run[1])
                    _fail(bot, loop, job,
                          "انتهى الخادم بلا نتيجة: %s" % (run[1] or "?"),
                          style.remote_no_result(run[1], run[2]))
                    continue
            if not phase:
                if time.time() - float(job.get("started") or job["created"]) > config.RENDER_TIMEOUT_MIN * 60:
                    _fail(bot, loop, job, "انتهت مهلة الرندر على الخادم", style.remote_timeout())
                continue
        if phase == "awaiting":
            prep = {"stills": [], "times": state.get("times") or [],
                    "lines": state.get("lines") or [], "estimate": state.get("estimate"),
                    "frames": state.get("frames"), "stills_msgs": state.get("stills_msgs") or []}
            store.set_awaiting(job["id"], prep, note_id=state.get("note_id"))
            log.info("job %s: stills are up, waiting for his tap", job["id"])
        elif phase == "done":
            video = state.get("video")
            if job.get("web_account"):
                # a site film is watched on the site: keep a copy on this disk
                local = _fetch_film(state.get("video_file_id"), job["id"])
                if local:
                    video = local
                else:
                    log.warning("job %s: rendered but the film did not come back", job["id"])
            store.finish(job["id"], video=video, sheet=state.get("sheet"),
                         meta=state.get("meta"))
            who = job.get("user_id") or job.get("web_account") or job.get("chat_id")
            try:
                from . import points as _points

                # a site film has no chat, so the note has nowhere to go: the page shows
                # the balance, and nothing is sent to anyone
                if job.get("chat_id") and not _points.is_owner(who):
                    _tell(bot, loop, job["chat_id"],
                          style.delivered_note(_points.balance_line(who).split(":", 1)[-1].strip()))
            except Exception:
                log.debug("balance note failed", exc_info=True)
            log.info("job %s: runner reported done", job["id"])
        elif phase == "failed":
            _fail(bot, loop, job, (state.get("error") or "فشل الرندر")[:1500],
                  style.remote_failed(state.get("error")))


fetch_film = _fetch_film
_run_state = run_state  # the old private name, kept for callers that imported it


def _tell(bot, loop, chat_id, text):
    """Send one line from the poll thread, through the loop that owns the bot."""
    async def go():
        try:
            await bot.send_message(chat_id=chat_id, text=text)
        except Exception:
            log.warning("could not tell chat %s", chat_id, exc_info=True)

    try:
        if loop is not None and loop.is_running():
            asyncio.run_coroutine_threadsafe(go(), loop)
        else:
            asyncio.run(go())
    except Exception:
        log.warning("could not queue the message to chat %s", chat_id, exc_info=True)
