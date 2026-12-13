"""Remote rendering: hand a film to a GitHub Actions runner.

The bot on a small host keeps the chat, the ideas, the voice and the queue; the frames
and the encode happen on a runner, which sends the film to the chat itself and writes
the outcome to a small file in the repo. The bot polls that file and mirrors it into
its own database, so the shared state is: the bot's SQLite for the queue and balances,
plus one JSON per job on the state branch for what the runner did.

Nothing renders here when RENDER_MODE=remote.
"""
import asyncio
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


def read_state(job_id):
    """The runner's report for one job, or {} when it has not written one yet."""
    url = "https://api.github.com/repos/%s/contents/%s/job-%d.json?ref=%s" % (
        config.GITHUB_REPO, STATE_DIR, int(job_id), config.RENDER_STATE_BRANCH)
    try:
        answer = _request("GET", url)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return {}
        log.warning("state read failed for job %s: %s", job_id, exc)
        return {}
    except Exception as exc:
        log.warning("state read failed for job %s: %s", job_id, exc)
        return {}
    import base64

    try:
        return json.loads(base64.b64decode(answer.get("content", "")).decode("utf-8"))
    except Exception:
        return {}


# ------------------------------------------------------------------------- the hand-off

def tarball(proj):
    """The prepared project as one file: what the runner needs, nothing else."""
    proj = Path(proj)
    out = proj.parent / (proj.name + ".tar.gz")
    with tarfile.open(out, "w:gz") as tf:
        for sub in ("web", "vo"):
            p = proj / sub
            if p.exists():
                tf.add(p, arcname="%s/%s" % (proj.name, sub))
        for name in ("config.json", "timing.json", "shots.json", "script.txt", "cues.json"):
            p = proj / name
            if p.exists():
                tf.add(p, arcname="%s/%s" % (proj.name, name))
    return out


async def upload(bot, job, proj):
    """Send the project to the render-log chat and return the file id the runner fetches."""
    chat = config.RENDER_LOG_CHAT_ID
    if not chat:
        raise RuntimeError("RENDER_LOG_CHAT_ID غير مضبوط: لازم قناة خاصة للرندر")
    path = tarball(proj)
    with open(path, "rb") as fh:
        msg = await bot.send_document(
            chat_id=chat, document=fh,
            filename="%s.tar.gz" % Path(proj).name,
            caption="مشروع الرندر للفيلم %s" % job["id"],
        )
    log.info("job %s uploaded to the render log as %s", job["id"], msg.document.file_id)
    return msg.document.file_id


async def start(bot, job, proj, mode):
    """Upload the project, dispatch the workflow, and mark the job remote."""
    file_id = await upload(bot, job, proj)
    inputs = {
        "mode": mode,
        "job_id": str(job["id"]),
        "file_id": file_id,
        "chat_id": str(job["chat_id"]),
        "note_id": str(job.get("note_id") or ""),
        "times": ",".join("%.2f" % t for t in (job.get("times") or [])),
        "fps": str(int(config.RENDER_FPS)),
    }
    await asyncio.to_thread(dispatch, inputs)
    store.set_remote(job["id"], mode)
    log.info("job %s dispatched to %s (%s)", job["id"], config.GITHUB_REPO, mode)


def eta_text():
    return style.remote_wait(config.RENDER_ETA_MIN)


# ------------------------------------------------------------------------ the poll loop

async def poll_loop(bot):
    """Mirror the runner's reports into the database, once every POLL seconds."""
    while True:
        try:
            await asyncio.to_thread(_poll_once, bot)
        except Exception:
            log.warning("remote poll failed", exc_info=True)
        await asyncio.sleep(config.RENDER_POLL_SECONDS)


def _poll_once(bot):
    for job in store.remote_jobs():
        state = read_state(job["id"])
        phase = (state or {}).get("phase")
        if not phase:
            if time.time() - float(job.get("started") or job["created"]) > config.RENDER_TIMEOUT_MIN * 60:
                store.finish(job["id"], error="انتهت مهلة الرندر على الخادم")
                _tell(bot, job["chat_id"], style.remote_timeout())
            continue
        if phase == "awaiting":
            prep = {"stills": [], "times": state.get("times") or [],
                    "lines": state.get("lines") or [], "estimate": state.get("estimate"),
                    "frames": state.get("frames"), "stills_msgs": state.get("stills_msgs") or []}
            store.set_awaiting(job["id"], prep, note_id=state.get("note_id"))
            log.info("job %s: stills are up, waiting for his tap", job["id"])
        elif phase == "done":
            store.finish(job["id"], video=state.get("video"), sheet=state.get("sheet"),
                         meta=state.get("meta"))
            who = job.get("user_id") or job["chat_id"]
            try:
                from . import points as _points

                if not _points.is_owner(who):
                    _tell(bot, job["chat_id"],
                          style.delivered_note(_points.balance_line(who).split(":", 1)[-1].strip()))
            except Exception:
                log.debug("balance note failed", exc_info=True)
            log.info("job %s: runner reported done", job["id"])
        elif phase == "failed":
            store.finish(job["id"], error=(state.get("error") or "فشل الرندر")[:1500])
            _tell(bot, job["chat_id"], style.remote_failed(state.get("error")))
            log.info("job %s: runner reported failed", job["id"])


def _tell(bot, chat_id, text):
    """Send one line from a thread that has no running loop of its own."""
    import asyncio as _asyncio

    async def go():
        try:
            await bot.send_message(chat_id=chat_id, text=text)
        except Exception:
            log.warning("could not tell chat %s", chat_id, exc_info=True)

    try:
        loop = _asyncio.get_event_loop()
        if loop.is_running():
            _asyncio.run_coroutine_threadsafe(go(), loop)
        else:
            loop.run_until_complete(go())
    except Exception:
        log.warning("could not queue the message to chat %s", chat_id, exc_info=True)
