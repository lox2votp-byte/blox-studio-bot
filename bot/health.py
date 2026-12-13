"""A plain health check, for a host that can take the machine away at any time.

The bot writes a heartbeat every time the worker loop wakes. `python -m bot.health`
exits 0 when the heartbeat is recent and the database opens, 1 otherwise, so cron,
systemd or an external monitor can restart it instead of guessing.
"""
import json
import sys
import time
from pathlib import Path

from . import config, store

HEARTBEAT = config.ROOT / "heartbeat.json"
MAX_AGE = 180  # seconds


def beat(extra=None):
    payload = {"ts": time.time(), "pid": __import__("os").getpid()}
    if extra:
        payload.update(extra)
    try:
        Path(HEARTBEAT).write_text(json.dumps(payload), encoding="utf-8")
    except Exception:
        pass


def start_heartbeat_thread(every=30):
    """Beat from its own thread: the worker loop is busy during a render, the process is not."""
    import threading

    def loop():
        while True:
            beat()
            time.sleep(every)

    t = threading.Thread(target=loop, name="heartbeat", daemon=True)
    t.start()
    return t


def check():
    problems = []
    try:
        store.count_open()
    except Exception as exc:  # the queue lives on disk; if it does not open, nothing resumes
        problems.append("database: %s" % exc)
    if not Path(HEARTBEAT).exists():
        problems.append("no heartbeat file yet")
    else:
        try:
            age = time.time() - float(json.loads(Path(HEARTBEAT).read_text())["ts"])
            if age > MAX_AGE:
                problems.append("heartbeat is %.0fs old" % age)
        except Exception as exc:
            problems.append("heartbeat unreadable: %s" % exc)
    return problems


def main():
    problems = check()
    if problems:
        from . import __version__ as _v

        print("unhealthy (v%s): %s" % (_v, "; ".join(problems)))
        return 1
    from . import __version__

    print("healthy (v%s)" % __version__)
    return 0


if __name__ == "__main__":
    sys.exit(main())
