"""His own voice: one voice note per line, in order, so line n is note n.

No transcription is involved, which is the point: every line's timing comes from its
own audio, so captions and cuts land on the real take.
"""
import logging
import shutil
import subprocess
import time
import wave
from pathlib import Path

from . import config

log = logging.getLogger(__name__)

SESSIONS = {}


def _ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *[str(a) for a in args]], check=True)


def start(chat_id, idea, seconds, lines):
    cancel(chat_id)
    folder = config.WORK_DIR / "voice" / ("%s-%d" % (chat_id, int(time.time())))
    folder.mkdir(parents=True, exist_ok=True)
    SESSIONS[chat_id] = {"idea": idea, "seconds": int(seconds), "lines": list(lines),
                         "folder": folder, "files": []}
    return SESSIONS[chat_id]


def get(chat_id):
    return SESSIONS.get(chat_id)


def cancel(chat_id):
    session = SESSIONS.pop(chat_id, None)
    if session:
        shutil.rmtree(session["folder"], ignore_errors=True)
    return bool(session)


def add(chat_id, source, n):
    """Convert one incoming note and store it as line n (0-based)."""
    session = SESSIONS[chat_id]
    dst = session["folder"] / ("line_%02d.wav" % n)
    _ffmpeg("-i", source, "-ar", 48000, "-ac", 1, "-c:a", "pcm_s16le", dst)
    with wave.open(str(dst)) as w:
        seconds = w.getnframes() / float(w.getframerate())
    session["files"].append(dst)
    return len(session["files"]), seconds


def missing(chat_id):
    session = SESSIONS.get(chat_id)
    return None if not session else max(0, len(session["lines"]) - len(session["files"]))


def ready(chat_id):
    return missing(chat_id) == 0


def take(chat_id):
    """Hand the finished set to the job and close the session."""
    session = SESSIONS.pop(chat_id)
    return [str(p) for p in session["files"]], session["idea"], session["seconds"]
