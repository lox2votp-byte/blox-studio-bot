"""One film on a runner: the same code the bot uses, without the polling loop.

    python -m bot.render_once --mode film  --file-id <tg file_id> --chat-id <id> [--note-id N]
    python -m bot.render_once --mode stills --file-id <tg file_id> --chat-id <id> --times 1.2,3.4

The job itself rides in the tarball as job.json, next to the project. The workflow names
that file (--job-file job.json, inside the unpacked project) and passes --job-id, so a
runner that somehow got a project without the file still knows which job it holds.

The GitHub Actions workflow calls this. It downloads the project the bot uploaded,
renders it with the same pipeline functions the bot uses locally, sends the result to
the chat, and writes the outcome to the state branch so the bot can mirror it.
"""
import argparse
import asyncio
import base64
import json
import logging
import os
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import config, deliver, hygiene, kit, pipeline, remote, style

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


# --------------------------------------------------------------- the project itself

PROJECT_KEY_HEADER = "X-Render-Key"
GZIP_MAGIC = b"\x1f\x8b"
# Cloudflare in front of the app answers a bare urllib request with an HTML block page,
# before the app ever sees the key. A browser-shaped request reaches the app.
PROJECT_USER_AGENT = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
                      "Chrome/122.0 Safari/537.36 BLOX-STUDIO-render/1.0")


class ProjectError(RuntimeError):
    """The project did not arrive. Raised off the event loop, turned into one line."""


def _printable(data, limit=300):
    """A short printable head of a response, so a failure line says what came back."""
    text = data[:limit].decode("utf-8", "replace")
    return "".join(c if 32 <= ord(c) < 127 else " " for c in text).strip()


def fetch_project(url, dest, key="", header=PROJECT_KEY_HEADER, max_mb=300, timeout=180):
    """Download the project tarball from the app over HTTPS.

    The app packs the same bytes the bot used to upload, so a film whose project is over
    the Bot API's 20 MB download ceiling is no longer stuck: the runner reads it here.
    """
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, method="GET")
    req.add_header("User-Agent", PROJECT_USER_AGENT)
    req.add_header("Accept", "application/gzip, application/x-gzip, application/octet-stream, */*")
    # no gzip transfer encoding: the body is already a gzip tarball, and urllib does not
    # decompress what it receives
    req.add_header("Accept-Encoding", "identity")
    if key:
        req.add_header(header, key)
    limit = max(1, int(max_mb)) * 1024 * 1024
    written = 0
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = int(getattr(resp, "status", 200) or 200)
            ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip()
            with open(dest, "wb") as fh:
                while True:
                    chunk = resp.read(1 << 20)
                    if not chunk:
                        break
                    written += len(chunk)
                    if written > limit:
                        raise ProjectError("project download stopped: over %d MB" % int(max_mb))
                    fh.write(chunk)
    except urllib.error.HTTPError as exc:
        try:
            head = _printable(exc.read(400))
        except Exception:
            head = ""
        ctype = ((exc.headers or {}).get("Content-Type") or "").split(";")[0].strip().lower()
        html = head.startswith("<") or "html" in ctype
        if html:
            # the app answers JSON, so HTML never came from it: something in front
            # refused the request before the key was ever looked at
            why = ("blocked before the app (an HTML page came back, not the app's JSON - a "
                   "proxy or Cloudflare in front of it refused the request)")
        else:
            why = {401: "the render key is missing or wrong",
                   403: "the render key was refused",
                   404: "no project is stored under that id",
                   500: "the app failed while packing the project"}.get(
                       exc.code, "the app refused the download")
        raise ProjectError("project download failed: HTTP %s, %s%s" % (
            exc.code, why, (" [%s]" % head) if head else ""))
    except urllib.error.URLError as exc:
        raise ProjectError("project download failed: cannot reach %s (%s)" % (url, exc.reason))
    log.info("project downloaded: %d bytes, HTTP %s, Content-Type %s",
             written, status, ctype or "?")
    return dest


def verify_tarball(archive):
    """A real gzip tarball, or stop here: an error page is never unpacked as a project."""
    archive = Path(archive)
    size = archive.stat().st_size if archive.exists() else 0
    if not size:
        raise SystemExit("the project download is empty: nothing to unpack")
    with open(archive, "rb") as fh:
        magic = fh.read(2)
    if magic != GZIP_MAGIC:
        head = ""
        try:
            head = _printable(archive.read_bytes()[:400])
        except Exception:
            pass
        raise SystemExit("the project is not a gzip tarball (%d bytes, starts %r)%s" % (
            size, magic, (": " + head) if head else ""))
    try:
        with tarfile.open(archive, "r:gz") as tf:
            members = tf.getmembers()
    except Exception as exc:  # TarError, EOFError on a cut download, zlib errors, ...
        raise SystemExit("the project tarball is damaged (%d bytes): %s: %s"
                         % (size, type(exc).__name__, exc))
    if not members:
        raise SystemExit("the project tarball is empty (%d bytes)" % size)
    log.info("project tarball ok: %d members, %d bytes", len(members), size)
    return archive


def refresh_engine(proj):
    """A prepared project carries its own web/core.js, so an older film keeps the engine
    it was packed with. When the kit's engine is newer - it has the shot-span fix - the
    project's copy is replaced and the older film renders with the fixed engine. Never
    the other way round: a kit without the fix leaves the project alone.
    """
    kit = os.environ.get("KIT_DIR") or ""
    if not kit:
        return False
    src = Path(kit) / "engine" / "core.js"
    dst = Path(proj) / "web" / "core.js"
    try:
        text = src.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return False
    if "const SPAN" not in text:
        log.warning("the kit engine at %s has no shot-span fix; keeping the project's own "
                    "core.js", src)
        return False
    if not dst.exists():
        return False
    try:
        if dst.read_text(encoding="utf-8", errors="replace") == text:
            return False
        dst.write_text(text, encoding="utf-8")
        log.info("project engine refreshed from the kit (%s)", src)
        return True
    except Exception:
        log.warning("could not refresh the project engine", exc_info=True)
        return False


def unpack(archive, workdir):
    verify_tarball(archive)
    with tarfile.open(archive, "r:gz") as tf:
        try:
            tf.extractall(workdir, filter="data")
        except TypeError:  # python < 3.11.4 has no extraction filters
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


def write_state(job_id, payload, queue="bot"):
    """Commit the job's state file to the state branch, creating the branch if needed.

    The queue is in the file name: the bot's poll and the site's watch each read only
    their own queue, so one film can never finish or fail another.
    """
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
    path = "%s/%s" % (remote.STATE_DIR, remote.state_name(job_id, queue))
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


def write_preview(job_id, payload, queue="bot"):
    """The preview's own file: the stills' ids for the site, and no job phase at all.

    It is not the job's state and nothing reads it as one: a preview cannot be mistaken
    for an approval, and a missing preview file only means the site shows no stills.
    """
    if not (config.GITHUB_TOKEN and config.GITHUB_REPO):
        return False
    api = "https://api.github.com/repos/" + config.GITHUB_REPO
    branch = config.RENDER_STATE_BRANCH
    try:
        _gh("GET", "%s/git/ref/heads/%s" % (api, branch))
    except urllib.error.HTTPError:
        try:
            base = _gh("GET", "%s/git/ref/heads/%s" % (api, config.GITHUB_REF))
            _gh("POST", "%s/git/refs" % api,
                {"ref": "refs/heads/" + branch, "sha": ref_sha(base)})
        except Exception:
            log.warning("could not create the %s branch", branch, exc_info=True)
            return False
    path = "%s/preview-%s" % (remote.STATE_DIR, remote.state_name(job_id, queue))
    body = json.dumps(payload, ensure_ascii=False, indent=1)
    url = "%s/contents/%s" % (api, path)
    sha = None
    try:
        sha = _gh("GET", "%s?ref=%s" % (url, branch)).get("sha")
    except urllib.error.HTTPError:
        pass
    out = {"message": "preview for job %s" % job_id,
           "content": base64.b64encode(body.encode("utf-8")).decode("ascii"),
           "branch": branch}
    if sha:
        out["sha"] = sha
    _gh("PUT", url, out)
    log.info("preview written: %s", path)
    return True


def ref_sha(answer):
    return (answer or {}).get("object", {}).get("sha")


# ------------------------------------------------------------------------- the two modes

async def do_stills(bot, job, proj, args):
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto

    preview = bool(getattr(args, "preview", False))
    times = job.get("times") or [float(t) for t in (args.times or "").split(",") if t.strip()]
    if getattr(args, "shots", 0):
        times = preview_times(proj, int(args.shots)) or times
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
    media, ids, file_ids = [], [], []
    for i, f in enumerate(files):
        cap = lines[i] if i < len(lines) and isinstance(lines[i], str) else ""
        media.append(InputMediaPhoto(open(f, "rb").read(), caption=cap[:1024]))
    if media and not args.no_send:
        try:
            sent = await bot.send_media_group(chat_id=args.chat_id, media=media)
            ids = [m.message_id for m in sent]
            # the file ids are how the site pulls the stills onto its own disk
            file_ids = [(m.photo[-1].file_id if getattr(m, "photo", None) else "")
                        for m in sent]
        except Exception:
            log.exception("stills could not be sent")
    gate = None
    if preview:
        # a preview never asks for approval and never touches the job row: the site reads
        # the file ids from a preview file of its own, and nothing else can see it
        log.info("preview: %d stills rendered for job %s", len(file_ids), job["id"])
        if not args.no_state and file_ids:
            write_preview(job["id"], {"file_ids": file_ids, "times": times,
                                      "lines": lines, "at": time.time()},
                          _queue(job, args))
        return
    if not args.no_send:
        gate = await bot.send_message(
            chat_id=args.chat_id,
            text=style.stills_gate(_minutes(estimate), frames),
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("ابدأ الرندر", callback_data="go:%s" % job["id"], style="success"),
                InlineKeyboardButton("رجوع للتعديل", callback_data="no:%s" % job["id"], style="danger"),
            ]]),
        )
    state = {"phase": "awaiting", "note_id": gate.message_id if gate else None,
             "estimate": estimate, "frames": frames, "times": times,
             "lines": lines, "stills_msgs": ids, "stills_file_ids": file_ids,
             "at": time.time()}
    if not args.no_state:
        write_state(job["id"], state, _queue(job, args))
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
            write_state(job["id"], {"phase": "failed", "error": str(exc)[:900],
                                    "at": time.time()}, _queue(job, args))
        if not args.no_send:
            try:
                await bot.send_message(chat_id=args.chat_id,
                                       text="لم يكتمل الفيديو.\n\n%s" % str(exc)[:900])
            except Exception:
                log.warning("could not tell the chat", exc_info=True)
        raise
    sent = None
    if not args.no_send:
        if job.get("site"):
            # a site film goes to the delivery chat as a file, so the site can pull it
            # back by file id. It never takes the bot's own delivery path, which writes
            # to whoever the job's chat is.
            sent = await deliver.send_site_film(bot, job["chat_id"], Path(result["video"]))
        else:
            sent = await deliver.send_result(bot, job, result)
        if args.note_id:
            try:
                await hygiene.drop(bot, args.chat_id, args.note_id)
            except Exception:
                pass
    if not args.no_state:
        # the file id is how the site pulls a remotely rendered film back to its own disk
        file_id = ""
        try:
            file_id = getattr(getattr(sent, "video", None), "file_id", "") or ""
        except Exception:
            file_id = ""
        write_state(job["id"], {"phase": "done", "video": str(result.get("video") or ""),
                                "video_file_id": file_id,
                                "sheet": str(result.get("sheet") or ""),
                                "meta": result.get("meta"), "at": time.time()},
                    _queue(job, args))
    log.info("film done: %s", result.get("video"))


def read_job(proj, work, job_file="", job_id=0, chat_id=0, times="", fps=0,
             mode="film", queue="bot", idea="", seconds=0):
    """The job for this run: the file that travels with the project, or the workflow inputs.

    --job-file may be absolute or a name inside the unpacked project. With no file at all
    the inputs are enough, so a missing job.json can no longer stop a render, but a film
    still needs its idea and its duration: without them `render_job` fails minutes in, so
    the run refuses at the start instead.
    """
    wanted = []
    if job_file:
        path = Path(job_file)
        wanted.append(path if path.is_absolute() else Path(proj) / job_file)
    # then the file in the project itself, then one in the work dir. Never the project's
    # parent: a work dir can hold more than one project, and the wrong job.json is worse
    # than none.
    wanted += [Path(proj) / "job.json", Path(work) / "job.json"]
    for candidate in wanted:
        if not candidate.exists():
            continue
        try:
            job = json.loads(candidate.read_text(encoding="utf-8"))
        except Exception as exc:
            log.warning("could not read %s: %s", candidate, exc)
            continue
        if isinstance(job, dict) and job.get("id"):
            log.info("job %s read from %s", job["id"], candidate)
            return job
    if job_id:
        if mode == "film" and not (idea and int(seconds or 0)):
            raise SystemExit(
                "no job.json for job %s, and no --idea/--seconds: a film cannot be rendered "
                "without its idea and its duration" % job_id)
        log.warning("no job.json in the project: job %s comes from the workflow inputs", job_id)
        return {"id": int(job_id), "chat_id": int(chat_id or 0),
                "times": [float(t) for t in (times or "").split(",") if t.strip()],
                "fps": int(fps or 0), "idea": idea, "seconds": int(seconds or 0),
                "queue": queue, "mode": mode, "source": "workflow inputs"}
    raise SystemExit("no job.json and no --job-id: the runner does not know which job this is")


def preview_times(proj, count):
    """The midpoints of the first `count` shots, for a preview of the film's beats."""
    try:
        shots = json.loads((Path(proj) / "shots.json").read_text(encoding="utf-8"))
        plan = shots.get("shots") or []
    except Exception:
        return []
    out = []
    for start, end in plan[:max(1, count)]:
        out.append(round((float(start) + float(end)) / 2.0, 2))
    return out


def _queue(job, args):
    return (job.get("queue") or getattr(args, "queue", "") or "bot").strip() or "bot"


def _minutes(seconds):
    minutes = max(1, int(round((seconds or 0) / 60.0)))
    return "%d دقيقة" % minutes if minutes < 60 else "%d ساعة و%d دقيقة" % divmod(minutes, 60)


async def amain(argv=None):
    ap = argparse.ArgumentParser(description="render one film on a runner")
    ap.add_argument("--mode", choices=("stills", "film"), required=True)
    ap.add_argument("--file-id", default="", help="Telegram file_id of the project tarball")
    ap.add_argument("--project-url", default="",
                    help="HTTPS url of the project tarball, preferred over --file-id")
    ap.add_argument("--project-key", default="",
                    help="value of the X-Render-Key header (or set PROJECT_KEY in the environment)")
    ap.add_argument("--project-key-header", default=PROJECT_KEY_HEADER,
                    help="the header the app reads the key from")
    ap.add_argument("--project-max-mb", type=int, default=300,
                    help="refuse a project download bigger than this")
    ap.add_argument("--project", default="", help="an already unpacked project directory")
    ap.add_argument("--job-file", default="", help="job.json inside the unpacked project")
    ap.add_argument("--job-id", type=int, default=0, help="the job id, when no file is found")
    ap.add_argument("--queue", default="bot", help="whose job this is: bot or web")
    ap.add_argument("--idea", default="", help="the idea slug, when no file is found")
    ap.add_argument("--seconds", type=int, default=0, help="the duration, when no file is found")
    ap.add_argument("--chat-id", type=int, default=0,
                    help="chat to send to, when job.json does not carry one")
    ap.add_argument("--note-id", type=int, default=0)
    ap.add_argument("--times", default="")
    ap.add_argument("--fps", type=int, default=0)
    ap.add_argument("--no-send", action="store_true")
    ap.add_argument("--no-state", action="store_true")
    ap.add_argument("--preview", nargs="?", const="true", default="",
                    help="stills only: send the frames, no approval keyboard, no state")
    ap.add_argument("--shots", type=int, default=0,
                    help="preview: how many shots to show, taken from shots.json")
    args = ap.parse_args(argv)
    args.preview = str(args.preview).strip().lower() in ("1", "true", "yes")

    from telegram import Bot

    bot = Bot(config.TOKEN)
    work = Path(tempfile.mkdtemp(prefix="render-"))
    try:
        proj = Path(args.project) if args.project else None
        if proj is None:
            archive = work / "project.tar.gz"
            if args.project_url:
                key = args.project_key or os.environ.get("PROJECT_KEY", "")
                if not key:
                    log.warning("no --project-key and no PROJECT_KEY: asking for the URL bare")
                try:
                    archive = await asyncio.to_thread(
                        fetch_project, args.project_url, archive, key,
                        args.project_key_header, args.project_max_mb)
                except ProjectError as exc:
                    raise SystemExit(str(exc))
            elif args.file_id:
                try:
                    archive = await download(bot, args.file_id, archive)
                except Exception as exc:
                    if "too big" in str(exc).lower():
                        raise SystemExit(
                            "the Bot API will not let a bot download a file over 20 MB: "
                            "pass --project-url (and --project-key) instead of --file-id")
                    raise
            else:
                raise SystemExit("no project: pass --project-url (and --project-key), "
                                 "or --file-id, or --project for an unpacked directory")
            proj = unpack(archive, work)
        refresh_engine(proj)
        job = read_job(proj, work, args.job_file, args.job_id,
                       args.chat_id, args.times, args.fps,
                       args.mode, args.queue, args.idea, args.seconds)
        chat_id = int(job.get("chat_id") or args.chat_id or 0)
        if not chat_id and not args.no_send:
            raise SystemExit("no chat to deliver to: pass --chat-id or put chat_id in job.json")
        job["chat_id"] = chat_id
        args.chat_id = chat_id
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
