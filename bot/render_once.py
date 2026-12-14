"""One film on a runner: the same code the bot uses, without the polling loop.

    python -m bot.render_once --mode film  --project-url <url> --project-key <key> --chat-id <id>
    python -m bot.render_once --mode stills --project-url <url> --project-key <key> --chat-id <id> --times 1.2,3.4
    python -m bot.render_once --mode film  --file-id <tg file_id> --chat-id <id> [--note-id N]

The project comes from the app over HTTPS: GET /api/render/<id>/project.tar behind the
X-Render-Key header. A file_id is still accepted as a fallback, but the Bot API lets a
bot upload 50 MB and download only 20 MB, so any project over that ceiling can never be
fetched back through get_file, and the URL is the only way in for it.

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
import hashlib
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
    if key:
        req.add_header(header, key)
    req.add_header("Accept", "application/gzip, application/x-gzip, application/octet-stream, */*")
    # a bare urllib request is answered by an HTML block page in front of the app, before
    # the key is ever looked at: the request has to look like a browser
    req.add_header("User-Agent", PROJECT_USER_AGENT)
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


# ------------------------------------------------------------- the site's own queue
# A film started on the site belongs to the site. Its delivery is the bytes landing on the
# app's disk, not a message in anyone's Telegram chat, so a site run never opens a chat.

SITE_KEY_HEADER = "X-Worker-Key"
SITE_FILM_PATH = "/api/render/%d/film"
SITE_STILL_PATH = "/api/render/%d/stills/%s"


class SiteError(RuntimeError):
    """The app did not take the film. Raised off the event loop, turned into one line."""


def site_base():
    for name in ("WEB_BASE_URL", "SITE_URL", "WEBAPP_URL"):
        val = os.environ.get(name)
        if val:
            return val.rstrip("/")
    return ""


def site_key():
    for name in ("WEB_WORKER_KEY", "RENDER_WORKER_KEY", "RENDER_KEY", "PROJECT_KEY"):
        val = os.environ.get(name)
        if val:
            return val
    return ""


def put_bytes(url, data, key="", header=SITE_KEY_HEADER, content_type="application/octet-stream",
              timeout=300):
    """Hand the bytes to the app. Returns the receipt that goes into the state file."""
    req = urllib.request.Request(url, data=data, method="PUT")
    req.add_header("Content-Type", content_type)
    req.add_header("Content-Length", str(len(data)))
    # the same edge that answers a bare GET with a block page answers a bare PUT with
    # error 1010, and the film is lost after the whole render: the upload has to look
    # like a browser too
    req.add_header("User-Agent", PROJECT_USER_AGENT)
    if key:
        req.add_header(header, key)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = int(getattr(resp, "status", 200) or 200)
            reply = _printable(resp.read(300))
    except urllib.error.HTTPError as exc:
        try:
            head = _printable(exc.read(300))
        except Exception:
            head = ""
        why = {401: "the worker key is missing or wrong", 403: "the worker key was refused",
               404: "no such render on the app", 413: "the app refused a file that size",
               507: "the app is out of disk"}.get(exc.code, "the app refused the upload")
        raise SiteError("film upload failed: HTTP %s, %s%s" % (
            exc.code, why, (" [%s]" % head) if head else ""))
    except urllib.error.URLError as exc:
        raise SiteError("film upload failed: cannot reach %s (%s)" % (url, exc.reason))
    return {"url": url, "status": status, "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(), "reply": reply}


def put_film(job_id, video, key="", base=None):
    base = (base or site_base()).rstrip("/")
    if not base:
        raise SiteError("no site to deliver to: set WEB_BASE_URL on the runner")
    data = Path(video).read_bytes()
    return put_bytes(base + SITE_FILM_PATH % int(job_id), data, key, content_type="video/mp4")


def put_stills(job_id, files, key="", base=None):
    base = (base or site_base()).rstrip("/")
    if not base:
        raise SiteError("no site to deliver to: set WEB_BASE_URL on the runner")
    out = []
    for f in files:
        f = Path(f)
        rec = put_bytes(base + SITE_STILL_PATH % (int(job_id), f.name), f.read_bytes(), key,
                        content_type="image/jpeg")
        rec["name"] = f.name
        out.append(rec)
    return out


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


def write_state(job_id, payload, queue=None):
    """Commit state/<queue>-<id>.json to the state branch, creating the branch if needed.

    Two queues share one jobs table and one id sequence, so the file carries the queue:
    a bot film's state and a site film's state never sit on the same name. With no queue
    given, a site payload (it says `site`) goes to the web file.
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
    queue = queue or ("web" if payload.get("site") else "bot")
    path = "state/%s-%d.json" % (queue, int(job_id))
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


async def do_stills(bot, job, proj, args):
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto

    preview = bool(getattr(args, "preview", False))
    times = job.get("times") or [float(t) for t in (args.times or "").split(",") if t.strip()]
    if getattr(args, "shots", 0):
        times = preview_times(proj, int(args.shots)) or times
    # the times the kit will actually draw, resolved here too: the stills land on disk named
    # after them, and a caller looking for names it never asked for finds nothing and
    # reports "0 images" with the frames sitting right there
    times = kit.stills_times(proj, times)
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
    wanted = [folder / ("t_%.2f.jpg" % t) for t in times]
    files = [f for f in wanted if f.exists()]
    if not files:
        # a stills run that produced nothing is a failure, not a zero to log and carry on
        message = ("لم تُنتج أي لقطة: %s فارغ بعد %d لقطة مطلوبة (%s)"
                   % (folder, len(wanted), ", ".join("%.2f" % t for t in times)))
        log.error("%s", message)
        if not args.no_state:
            write_state(job["id"], {"phase": "failed", "error": message[:900],
                                    "site": bool(getattr(args, "site", False) or job.get("site")),
                                    "at": time.time()})
        raise SiteError(message)
    lines = job.get("lines") or []
    site = bool(getattr(args, "site", False) or job.get("site"))
    media, ids, posted = [], [], []
    if site:
        # the site's own preview: the pictures land on the app's disk, nothing goes to a chat
        try:
            posted = await asyncio.to_thread(put_stills, job["id"], files, site_key())
        except SiteError as exc:
            log.error("%s", exc)
            if not args.no_state:
                write_state(job["id"], {"phase": "failed", "error": str(exc)[:900],
                                        "site": True, "at": time.time()})
            raise
        if not posted:
            message = "لم تصل أي لقطة إلى الموقع: %d صورة جاهزة، صفر مرفوعة" % len(files)
            log.error("%s", message)
            if not args.no_state:
                write_state(job["id"], {"phase": "failed", "error": message[:900],
                                        "site": True, "at": time.time()})
            raise SiteError(message)
    else:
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
    if preview and not site:
        # a preview never writes state and never asks for approval: the job is untouched
        log.info("preview: %d stills rendered, nothing written to state", len(ids))
        return
    if not args.no_send and not site:
        gate = await bot.send_message(
            chat_id=args.chat_id,
            text=style.stills_gate(_minutes(estimate), frames),
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("كمّل الفيديو", callback_data="go:%s" % job["id"], style="success"),
                InlineKeyboardButton("غيّر الفكرة", callback_data="no:%s" % job["id"], style="danger"),
            ]]),
        )
    state = {"phase": ("preview" if preview else "awaiting"),
             "note_id": gate.message_id if gate else None,
             "estimate": estimate, "frames": frames, "times": times,
             "lines": lines, "stills_msgs": ids, "at": time.time()}
    if site:
        state["site"] = True
        state["stills"] = posted
    if not args.no_state:
        write_state(job["id"], state)
    log.info("stills done: %d images (%d on the site), %.0f frames, estimate %.0f s",
             len(files), len(posted), frames, estimate)


async def do_film(bot, job, proj, args):
    job = dict(job)
    job["out_dir"] = str(proj)
    site = bool(getattr(args, "site", False) or job.get("site"))
    note = Progress(bot, args.chat_id, args.note_id)
    loop = asyncio.get_running_loop()

    def notify(text, percent, eta=None):
        asyncio.run_coroutine_threadsafe(note(text, percent, eta), loop)
    try:
        result = await asyncio.to_thread(pipeline.render_job, job, notify)
    except Exception as exc:
        log.exception("render failed")
        if not args.no_state:
            state = {"phase": "failed", "error": str(exc)[:900], "at": time.time()}
            if site:
                state["site"] = True
            write_state(job["id"], state)
        if not args.no_send and not site:
            try:
                # the reason is a log line and the state file, never the person's text
                await bot.send_message(chat_id=args.chat_id, text=style.film_failed(""))
            except Exception:
                log.warning("could not tell the chat", exc_info=True)
        raise
    receipt = None
    if site:
        # the site's film is delivered by the bytes landing on the app's disk
        video = result.get("video")
        if not video or not Path(video).exists():
            if not args.no_state:
                write_state(job["id"], {"phase": "failed", "site": True,
                                        "error": "the render produced no film file",
                                        "at": time.time()})
            raise SiteError("the render produced no film file")
        try:
            receipt = await asyncio.to_thread(put_film, job["id"], video, site_key())
        except SiteError as exc:
            log.error("%s", exc)
            if not args.no_state:
                write_state(job["id"], {"phase": "failed", "site": True,
                                        "error": str(exc)[:900], "at": time.time()})
            raise
    elif not args.no_send:
        await deliver.send_result(bot, job, result)
        if args.note_id:
            try:
                await hygiene.drop(bot, args.chat_id, args.note_id)
            except Exception:
                pass
    if not args.no_state:
        state = {"phase": "done", "video": "" if site else str(result.get("video") or ""),
                 "sheet": "" if site else str(result.get("sheet") or ""),
                 "meta": result.get("meta"), "at": time.time()}
        if site:
            state["site"] = True
            state["film"] = receipt
        write_state(job["id"], state)
    log.info("film done: %s%s", result.get("video"),
             (" (posted to the site: %s bytes, %s)" % (receipt["bytes"], receipt["sha256"][:12])
              if receipt else ""))


# ------------------------------------------------------------------ the sound cues

def _cue_names(path):
    """The names a cue file may be found under: its path inside a library, else its name."""
    p = str(path or "")
    if p.startswith("LIB:"):
        p = p[4:]
    p = p.replace("\\", "/")
    return [n for n in (p, p.rsplit("/", 1)[-1]) if n]


def resolve_cues(proj, sfx_dir=None):
    """Point every cue at a file this machine actually has.

    A project prepared on the app carries the app's own absolute paths
    (/data/app/sfx/hum.mp3); a stock project carries LIB: paths into the library of the
    machine that built it. Neither path exists on a runner, and mix.py opens every cue
    with check=True, so one missing file fails the whole film. Look each file up by name
    in the project's own sfx/ and then in the kit's sfx/, rewrite the path, and drop a cue
    that is still missing with a log line instead of losing the film.
    """
    cues_path = Path(proj) / "cues.json"
    summary = {"cues": 0, "kept": 0, "resolved": 0, "dropped": 0}
    if not cues_path.exists():
        return summary
    try:
        payload = json.loads(cues_path.read_text(encoding="utf-8"))
    except Exception as exc:
        log.warning("cues.json in %s is not readable (%s): the film runs without cues", proj, exc)
        return summary
    roots = [Path(proj) / "sfx", Path(sfx_dir or config.SFX_DIR)]
    changed = False

    def fix(cue):
        """Rewrite one cue in place. True keeps it, False drops it."""
        name = cue.get("file") or ""
        if not name:
            return True
        raw = str(name)
        here = Path(raw) if Path(raw).is_absolute() else Path(proj) / raw
        if here.exists():
            return True
        for candidate in _cue_names(raw):
            for root in roots:
                found = root / candidate
                if found.exists():
                    cue["file"] = str(found)
                    log.info("cue %s resolved to %s", raw, found)
                    return "resolved"
        log.warning("cue dropped, no file on this machine: %s (%s)", raw, cue.get("note") or "?")
        return False

    kept = []
    for cue in payload.get("cues") or []:
        summary["cues"] += 1
        got = fix(cue)
        if got is False:
            summary["dropped"] += 1
            changed = True
        else:
            if got == "resolved":
                summary["resolved"] += 1
                changed = True
            else:
                summary["kept"] += 1
            kept.append(cue)
    payload["cues"] = kept
    music = payload.get("music")
    if isinstance(music, dict) and music.get("file"):
        if fix(music) is False:
            log.warning("the music bed is missing: the film runs without it")
            payload.pop("music", None)
        else:
            changed = True
    if changed:
        cues_path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    log.info("cues: %d kept, %d resolved from this machine, %d dropped",
             summary["kept"], summary["resolved"], summary["dropped"])
    return summary


def read_job(proj, work, job_file="", job_id=0, chat_id=0, times="", fps=0,
             mode="", queue="bot", idea="", seconds=0):
    """The job for this run: the file that travels with the project, or the workflow inputs.

    --job-file may be absolute or a name inside the unpacked project. With no file at all
    the inputs are enough, so a missing job.json can no longer stop a render.
    """
    wanted = []
    if job_file:
        path = Path(job_file)
        wanted.append(path if path.is_absolute() else Path(proj) / job_file)
    wanted += [Path(proj) / "job.json", Path(proj).parent / "job.json", Path(work) / "job.json"]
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
        if (mode or "") == "film" and not (idea or ""):
            raise SystemExit("no job.json and no --idea: a film needs the idea it renders")
        log.warning("no job.json in the project: job %s comes from the workflow inputs", job_id)
        return {"id": int(job_id), "chat_id": int(chat_id or 0),
                "mode": mode or "", "queue": queue or "bot",
                "idea": idea or "", "seconds": int(seconds or 0),
                "times": [float(t) for t in (times or "").split(",") if t.strip()],
                "fps": int(fps or 0), "source": "workflow inputs"}
    raise SystemExit("no job.json and no --job-id: the runner does not know which job this is")


def _minutes(seconds):
    minutes = max(1, int(round((seconds or 0) / 60.0)))
    return "%d دقيقة" % minutes if minutes < 60 else "%d ساعة و%d دقيقة" % divmod(minutes, 60)


def _flag(value):
    """A boolean flag that may arrive bare, or with true/false after it from the workflow."""
    if value is None:
        return True
    return str(value).strip().lower() not in ("", "0", "false", "no", "off")


def build_parser():
    """Every flag the workflow and the app's dispatch may pass.

    The workflow in .github/workflows/render.yml is generated from the bot's payload and
    passes --queue, --idea and --seconds on every run. Declaring them here is what keeps a
    workflow that passes them and one that does not from both working: argparse exits 2 on
    an undeclared flag, which killed every film run at line one.
    """
    ap = argparse.ArgumentParser(description="render one film on a runner")
    ap.add_argument("--mode", choices=("stills", "film"), required=True)
    ap.add_argument("--file-id", default="",
                    help="Telegram file_id of the project tarball (fallback, 20 MB ceiling)")
    ap.add_argument("--project-url", default="",
                    help="HTTPS URL of the project tarball, the app's /api/render/<id>/project.tar")
    ap.add_argument("--project-key", default="",
                    help="value of the %s header (or set PROJECT_KEY in the environment)"
                         % PROJECT_KEY_HEADER)
    ap.add_argument("--project-key-header", default=PROJECT_KEY_HEADER,
                    help="the header the app reads the key from")
    ap.add_argument("--project-max-mb", type=int, default=300,
                    help="refuse a project download bigger than this")
    ap.add_argument("--project", default="", help="an already unpacked project directory")
    ap.add_argument("--job-file", default="", help="job.json inside the unpacked project")
    ap.add_argument("--job-id", type=int, default=0, help="the job id, when no file is found")
    ap.add_argument("--chat-id", type=int, default=0,
                    help="chat to send to, when job.json does not carry one")
    ap.add_argument("--note-id", type=int, default=0)
    ap.add_argument("--times", default="")
    ap.add_argument("--fps", type=int, default=0)
    ap.add_argument("--no-send", action="store_true")
    ap.add_argument("--no-state", action="store_true")
    ap.add_argument("--site", action="store_true",
                    help="a film started on the site: deliver by PUT, never to a chat")
    # the workflow passes --preview "${{ inputs.preview }}", so this flag takes a value as
    # well as standing alone: store_true would swallow "false" as a stray argument and
    # argparse would exit 2 before anything ran
    ap.add_argument("--preview", nargs="?", const=True, default=False, type=_flag,
                    help="stills only: send the frames, no approval keyboard, no state")
    ap.add_argument("--shots", type=int, default=0,
                    help="preview: how many shots to show, taken from shots.json")
    ap.add_argument("--queue", default="bot",
                    help="whose job this is (bot or web): it names the state file <queue>-<id>.json")
    ap.add_argument("--idea", default="", help="the idea slug, when no job.json carries one")
    ap.add_argument("--seconds", type=int, default=0,
                    help="the film's length, when no job.json carries one")
    return ap


async def amain(argv=None):
    ap = build_parser()
    args = ap.parse_args(argv)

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
        job = read_job(proj, work, args.job_file, args.job_id, args.chat_id, args.times,
                       args.fps, args.mode, args.queue, args.idea, args.seconds)
        if args.mode == "film":
            # before anything renders: a cue path from another machine must not fail the mix
            resolve_cues(proj)
        site = bool(args.site or job.get("site"))
        args.site = site
        if site:
            # a site film has no chat at all: that is normal, not a failure
            args.no_send = True
            args.chat_id = 0
            job["chat_id"] = 0
            if not site_base():
                raise SystemExit("a site run needs WEB_BASE_URL: there is nowhere to deliver")
        else:
            chat_id = int(job.get("chat_id") or args.chat_id or 0)
            if not chat_id and not args.no_send:
                raise SystemExit("no chat to deliver to: pass --chat-id or put chat_id in job.json")
            job["chat_id"] = chat_id
            args.chat_id = chat_id
        try:
            if args.mode == "stills":
                await do_stills(bot, job, proj, args)
            else:
                await do_film(bot, job, proj, args)
        except SiteError as exc:
            # one line in the run log, not a traceback: the site's delivery failed
            raise SystemExit(str(exc))
    finally:
        try:
            await bot.close()
        except Exception as exc:
            # a run whose film is already delivered must not fail at shutdown: Telegram
            # flood control on the close call once turned a good film into a red run
            log.warning("bot close: %s", exc)
    return 0


def main():
    return asyncio.run(amain())


if __name__ == "__main__":
    sys.exit(main())
