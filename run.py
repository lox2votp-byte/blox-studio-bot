#!/usr/bin/env python3
"""Supervisor: keeps the bot up on any host, with nobody watching.

    python3 run.py          # foreground; systemd, Docker, Railway or a plain shell

It starts `python -m bot.main` as a child and watches it three ways:
  - the child exits: restart it, with a short backoff, and log the exit code
  - the child stops beating (hung, not dead): stop it and restart it
  - the child keeps dying fast: pause, so a crash loop cannot hammer Telegram

Every restart is one line in logs/supervisor.log and on stdout, with the reason.
The bot itself keeps its state on disk, so a restart loses nothing: the queue is
requeued from the database and the code loop continues from its last post time.
"""
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOG = ROOT / "logs" / "supervisor.log"
CHILD = [sys.executable, "-m", "bot.main"]

BACKOFF = [2, 5, 15, 30, 60]   # seconds to wait before each restart, in order
RAPID = 60                     # a child that dies sooner than this died too fast
RAPID_CAP = 6                  # this many fast deaths in a row is a crash loop
CRASH_PAUSE = 180              # so pause this long before trying again
HEALTH_EVERY = 30              # seconds between health checks of a live child
HEALTH_FAILS = 3               # consecutive bad checks before it counts as hung
STOP_GRACE = 20                # seconds to let a child shut down before killing it

_stopping = False
_child = None


def log(message):
    line = "%s supervisor %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), message)
    print(line, flush=True)
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except Exception:
        pass


def _stop_signal(signum, _frame):
    global _stopping
    _stopping = True
    log("received %s, stopping the child" % signal.Signals(signum).name)
    if _child is not None and _child.poll() is None:
        _stop_child(_child)


def _stop_child(proc):
    """Ask nicely, then insist: a stuck Chromium must not hold the whole bot."""
    try:
        proc.terminate()
        proc.wait(timeout=STOP_GRACE)
    except subprocess.TimeoutExpired:
        log("child pid %d ignored the stop request, killing it" % proc.pid)
        try:
            proc.kill()
            proc.wait(timeout=10)
        except Exception:
            pass
    except Exception:
        pass


def _problems():
    """The same check `python -m bot.health` runs, in this process."""
    try:
        from bot import health

        return health.check()
    except Exception as exc:
        return ["health check failed: %s: %s" % (type(exc).__name__, exc)]


def _supervise_once():
    """Run one child until it exits or looks hung. Returns (exit code, seconds lived)."""
    global _child
    started = time.time()
    _child = subprocess.Popen(CHILD, cwd=str(ROOT))
    log("child started, pid %d" % _child.pid)
    next_check = started + HEALTH_EVERY
    fails = 0
    while True:
        code = _child.poll()
        if code is not None:
            return code, time.time() - started
        if _stopping:
            return _child.poll(), time.time() - started
        if time.time() >= next_check:
            next_check = time.time() + HEALTH_EVERY
            problems = _problems()
            if problems:
                fails += 1
                log("child pid %d unhealthy (%d/%d): %s"
                    % (_child.pid, fails, HEALTH_FAILS, "; ".join(problems)))
                if fails >= HEALTH_FAILS:
                    log("child pid %d looks hung, stopping it to restart it" % _child.pid)
                    _stop_child(_child)
                    return _child.poll(), time.time() - started
            elif fails:
                fails = 0
                log("child pid %d healthy again" % _child.pid)
        time.sleep(1)


def main():
    signal.signal(signal.SIGTERM, _stop_signal)
    signal.signal(signal.SIGINT, _stop_signal)
    try:
        signal.signal(signal.SIGHUP, signal.SIG_IGN)
    except Exception:
        pass
    log("supervisor up, pid %d, python %s" % (os.getpid(), sys.version.split()[0]))
    rapid = 0
    while not _stopping:
        code, lived = _supervise_once()
        if _stopping:
            log("supervisor stopping, child exit %s" % code)
            break
        fast = lived < RAPID
        log("child exited: code %s after %.0fs%s"
            % (code, lived, " (fast, counted)" if fast else ""))
        rapid = rapid + 1 if fast else 0
        if rapid >= RAPID_CAP:
            log("crash loop: %d fast exits in a row, pausing %ds before the next try"
                % (rapid, CRASH_PAUSE))
            for _ in range(CRASH_PAUSE):
                if _stopping:
                    break
                time.sleep(1)
            rapid = 0
            continue
        delay = BACKOFF[min(max(rapid, 1) - 1, len(BACKOFF) - 1)]
        log("restarting in %ds" % delay)
        for _ in range(delay):
            if _stopping:
                break
            time.sleep(1)
    log("supervisor stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
