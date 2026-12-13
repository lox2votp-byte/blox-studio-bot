"""One film on a runner: the same code the bot uses, without the polling loop.

    python -m bot.render_once --mode film  --file-id <tg file_id> --chat-id <id> [--note-id N]
    python -m bot.render_once --mode stills --file-id <tg file_id> --chat-id <id> --times 1.2,3.4

The GitHub Actions workflow calls this. It downloads the project the bot uploaded,
renders it with the same pipeline functions the bot uses locally, sends the result to
the chat, and writes the outcome to the state branch so the bot can mirror it.
"""
import argparse
import asyncio
import base64
import json
import logging
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import config, deliver, hygiene, kit, pipeline, style

logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s %(message)s", level=logging.INFO)
# the bot token sits in every request URL: keep httpx and telegram quiet on a runner
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("telegram").setLevel(logging.WARNING)
log = logging.getLogger("render_once")


# ------------------------------------------------------------------ telegram plumbing

async def download(bot, file_id, dest):
    f = await bot.get_file(file_id)
    await f.download_to_drive(str(dest))
    return dest


def unpack(archive, workdir):
    with tarfile.open(archive, "r:gz") as tf:
        tf.extractall(workdir)
    roots = [p for p in Path(workdir).iterdir() if p.is_dir()]
    if not roots:
        raise RuntimeError("المشروع غير موجود في الملف")
    return roots[0]


class Progress:
    """Edit one message in the chat, never more often than every few seconds."""

    def __init__(self, bot, chat_id, note_id, every=20):
        self.bot, self.chat_id, self.note_id, self.every = bot, chat_id, note_id, every
        self.last, self.last_text = 0.0, ""

    async def __call__(self, text, percent, eta=None):
        if not self.note_id:
            return
        now = time.time()
        if now - self.last < self.every:
            return
        body = style.progress(percent, text, eta)
        if body == self.last_text:
            return
        self.last, self.last_text = now, body
        try:
            await self.bot.edit_message_text(chat_id=self.chat_id, message_id=self.note_id, text=body)
        except Exception:
            log.debug("progress edit failed", exc_info=True)


# -------------------------------------------------------------------- the state branch

def _gh(method, url, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", "Bearer " + config.GITHUB_TOKEN)
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = resp.read()
    return json.loads(body) if body.strip() else {}


def write_state(job_id, payload):
    """Commit state/job-<id>.json to the state branch, creating the branch if needed."""
    if not (config.GITHUB_TOKEN and config.GITHUB_REPO):
        log.warning("no GITHUB_TOKEN/GITHUB_REPO: state not written")
        return False
    api = "https://api.github.com/repos/" + config.GITHUB_REPO
    branch = config.RENDER_STATE_BRANCH
    try:
        _gh("GET", "%s/git/ref/heads/%s" % (api, branch))
    except urllib.error.HTTPError:
        base = config.GITHUB_REF
        try:
            ref = _gh("GET", "%s/git/ref/heads/%s" % (api, base))
            _gh("POST", "%s/git/refs" % api,
                {"ref": "refs/heads/" + branch, "sha": ref["object"]["sha"]})
            log.info("created the %s branch", branch)
        except Exception:
            log.warning("could not create the %s branch", branch, exc_info=True)
            return False
    path = "state/job-%d.json" % int(job_id)
    body = json.dumps(payload, ensure_ascii=False, indent=1)
    url = "%s/contents/%s" % (api, path)
    sha = None
    try:
        sha = _gh("GET", "%s?ref=%s" % (url, branch)).get("sha")
    except urllib.error.HTTPError:
        pass
    payload_out = {"message": "render state for job %s" % job_id,
                   "content": base64.b64encode(body.encode("utf-8")).decode("ascii"),
                   "branch": branch}
    if sha:
        payload_out["sha"] = sha
    _gh("PUT", url, payload_out)
    log.info("state written: %s", path)
    return True


# ------------------------------------------------------------------------- the two modes

async def do_stills(bot, job, proj, args):
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto

    times = job.get("times") or [float(t) for t in (args.times or "").split(",") if t.strip()]
    note = Progress(bot, args.chat_id, args.note_id, every=10)
    await note("اللقطات", 10)
    log_text = await asyncio.to_thread(kit.stills, proj, times)
    rate = kit.rate_ms(log_text) or 3600.0
    shots = {}
    try:
        shots = json.loads((Path(proj) / "shots.json").read_text(encoding="utf-8"))
    except Exception:
        pass
    end = float(shots.get("end") or job.get("seconds") or 15)
    frames = max(1, int(round(end * int(args.fps or config.RENDER_FPS))))
    estimate = frames * rate / 1000.0

    folder = Path(proj) / "check" / "stills"
    files = [folder / ("t_%.2f.jpg" % t) for t in times]
    files = [f for f in files if f.exists()]
    lines = job.get("lines") or []
    media, ids = [], []
    for i, f in enumerate(files):
        cap = lines[i] if i < len(lines) and isinstance(lines[i], str) else ""
        media.append(InputMediaPhoto(open(f, "rb").read(), caption=cap[:1024]))
    if media and not args.no_send:
        try:
            sent = await bot.send_media_group(chat_id=args.chat_id, media=media)
            ids = [m.message_id for m in sent]
        except Exception:
            log.exception("stills could not be sent")
    gate = None
    if not args.no_send:
        gate = await bot.send_message(
            chat_id=args.chat_id,
            text=style.stills_gate(_minutes(estimate), frames),
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("كمّل الفيديو", callback_data="go:%s" % job["id"], style="success"),
                InlineKeyboardButton("غيّر الفكرة", callback_data="no:%s" % job["id"], style="danger"),
            ]]),
        )
    state = {"phase": "awaiting", "note_id": gate.message_id if gate else None,
             "estimate": estimate, "frames": frames, "times": times,
             "lines": lines, "stills_msgs": ids, "at": time.time()}
    if not args.no_state:
        write_state(job["id"], state)
    log.info("stills done: %d images, %.0f frames, estimate %.0f s", len(ids), frames, estimate)


async def do_film(bot, job, proj, args):
    job = dict(job)
    job["out_dir"] = str(proj)
    note = Progress(bot, args.chat_id, args.note_id)
    loop = asyncio.get_running_loop()

    def notify(text, percent, eta=None):
        asyncio.run_coroutine_threadsafe(note(text, percent, eta), loop)
    try:
        result = await asyncio.to_thread(pipeline.render_job, job, notify)
    except Exception as exc:
        log.exception("render failed")
        if not args.no_state:
            write_state(job["id"], {"phase": "failed", "error": str(exc)[:900], "at": time.time()})
        if not args.no_send:
            try:
                await bot.send_message(chat_id=args.chat_id,
                                       text="لم يكتمل الفيديو.\n\n%s" % str(exc)[:900])
            except Exception:
                log.warning("could not tell the chat", exc_info=True)
        raise
    if not args.no_send:
        await deliver.send_result(bot, job, result)
        if args.note_id:
            try:
                await hygiene.drop(bot, args.chat_id, args.note_id)
            except Exception:
                pass
    if not args.no_state:
        write_state(job["id"], {"phase": "done", "video": str(result.get("video") or ""),
                                "sheet": str(result.get("sheet") or ""),
                                "meta": result.get("meta"), "at": time.time()})
    log.info("film done: %s", result.get("video"))


def _minutes(seconds):
    minutes = max(1, int(round((seconds or 0) / 60.0)))
    return "%d دقيقة" % minutes if minutes < 60 else "%d ساعة و%d دقيقة" % divmod(minutes, 60)


async def amain(argv=None):
    ap = argparse.ArgumentParser(description="render one film on a runner")
    ap.add_argument("--mode", choices=("stills", "film"), required=True)
    ap.add_argument("--file-id", default="", help="Telegram file_id of the project tarball")
    ap.add_argument("--project", default="", help="an already unpacked project directory")
    ap.add_argument("--job-file", default="", help="job.json inside the tarball")
    ap.add_argument("--chat-id", type=int, required=True)
    ap.add_argument("--note-id", type=int, default=0)
    ap.add_argument("--times", default="")
    ap.add_argument("--fps", type=int, default=0)
    ap.add_argument("--no-send", action="store_true")
    ap.add_argument("--no-state", action="store_true")
    args = ap.parse_args(argv)

    from telegram import Bot

    bot = Bot(config.TOKEN)
    work = Path(tempfile.mkdtemp(prefix="render-"))
    try:
        proj = Path(args.project) if args.project else None
        if proj is None:
            if not args.file_id:
                raise SystemExit("either --file-id or --project is required")
            archive = await download(bot, args.file_id, work / "project.tar.gz")
            proj = unpack(archive, work)
        job = {}
        if args.job_file:
            job = json.loads(Path(args.job_file).read_text(encoding="utf-8"))
        else:
            for candidate in (proj / "job.json", proj.parent / "job.json", work / "job.json"):
                if candidate.exists():
                    job = json.loads(candidate.read_text(encoding="utf-8"))
                    break
        if not job:
            raise SystemExit("no job.json: the runner does not know which job this is")
        job.setdefault("chat_id", args.chat_id)
        if args.mode == "stills":
            await do_stills(bot, job, proj, args)
        else:
            await do_film(bot, job, proj, args)
    finally:
        await bot.close()
    return 0


def main():
    return asyncio.run(amain())


if __name__ == "__main__":
    sys.exit(main())
