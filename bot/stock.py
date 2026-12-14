"""Ready-made films: a small stock, one per person, refilled when it runs low.

The films are made by his own kit through the normal render path, never downloaded from
anywhere: a stock of finished mp4s already delivered to the delivery chat, each with its
idea, duration and voice. A film is handed out once and never to a second person.

The replenisher is deliberately timid: it keeps at most STOCK_TARGET films, and it stops
when the stock renders this month have used STOCK_BUDGET_MIN runner minutes, so a stock
film can never eat the budget his own films need.
"""
import json
import logging
import time

from . import config, store

log = logging.getLogger(__name__)


def init():
    with store._db() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS stock(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id INTEGER,
            idea TEXT NOT NULL,
            seconds INTEGER NOT NULL,
            voice TEXT,
            path TEXT,
            file_id TEXT,
            chat_id INTEGER,
            message_id INTEGER,
            created REAL NOT NULL,
            taken_by TEXT,
            taken_at REAL
        )""")
        conn.execute("CREATE INDEX IF NOT EXISTS stock_free ON stock(taken_by, id)")


def _row(r):
    return dict(r) if r is not None else None


def count():
    """Films in stock that nobody has taken yet."""
    init()
    with store._db() as conn:
        row = conn.execute("SELECT count(*) FROM stock WHERE taken_by IS NULL").fetchone()
        return int(row[0]) if row else 0


def measured_minutes(job_id):
    """What a finished film really cost on the runner, in minutes."""
    init()
    with store._db() as conn:
        row = conn.execute("SELECT started, finished FROM jobs WHERE id=?",
                           (int(job_id),)).fetchone()
    if not row or not row["started"] or not row["finished"]:
        return None
    return round((row["finished"] - row["started"]) / 60.0, 1)


def add(job, video, file_id="", message_id=0):
    """One finished film joins the stock. Its idea, duration and voice travel with it."""
    init()
    with store._db() as conn:
        conn.execute(
            "INSERT INTO stock(job_id, idea, seconds, voice, path, file_id, chat_id, "
            "message_id, created) VALUES(?,?,?,?,?,?,?,?,?)",
            (int(job["id"]), job.get("idea") or "", int(job.get("seconds") or 0),
             job.get("voice") or "", str(video or ""), file_id or "",
             int(job.get("chat_id") or 0), int(message_id or 0), time.time()))
    log.info("stock: job %s added (%s, %ss)", job["id"], job.get("idea"), job.get("seconds"))
    log.info("stock: job %s took %s runner minutes (budget assumes %s)",
             job["id"], measured_minutes(job["id"]), config.STOCK_FILM_MINUTES)


def take(user_id):
    """The next film for this person, or None. One film is never handed out twice."""
    init()
    with store._db() as conn:
        row = conn.execute(
            "SELECT * FROM stock WHERE taken_by IS NULL ORDER BY id LIMIT 1").fetchone()
        if not row:
            return None
        conn.execute("UPDATE stock SET taken_by=?, taken_at=? WHERE id=? AND taken_by IS NULL",
                     (str(user_id), time.time(), row["id"]))
        fresh = conn.execute("SELECT * FROM stock WHERE id=?", (row["id"],)).fetchone()
        if not fresh or str(fresh["taken_by"]) != str(user_id):
            return None          # someone else got it in the same breath
        log.info("stock: film %s handed to %s", fresh["id"], user_id)
        return _row(fresh)


def taken_by(user_id):
    """How many films this person has already taken, so he gets one, not the shelf."""
    init()
    with store._db() as conn:
        row = conn.execute("SELECT count(*) FROM stock WHERE taken_by=?",
                           (str(user_id),)).fetchone()
        return int(row[0]) if row else 0


def release(stock_id):
    """A film nobody received goes back to the stock."""
    init()
    with store._db() as conn:
        conn.execute("UPDATE stock SET taken_by=NULL, taken_at=NULL WHERE id=?",
                     (int(stock_id),))
    log.info("stock: film %s back in stock", stock_id)


# ------------------------------------------------------------------ the replenisher

def _month_start():
    import datetime

    now = datetime.datetime.now()
    return datetime.datetime(now.year, now.month, 1).timestamp()


def minutes_this_month():
    """Runner minutes this month's stock renders have used, by the per-film estimate."""
    init()
    with store._db() as conn:
        row = conn.execute("SELECT count(*) FROM stock WHERE created >= ?",
                           (_month_start(),)).fetchone()
        made = int(row[0]) if row else 0
    return made * int(config.STOCK_FILM_MINUTES)


def can_spend():
    """Is there room in the stock's own slice of the runner budget?"""
    return minutes_this_month() + int(config.STOCK_FILM_MINUTES) <= int(config.STOCK_BUDGET_MIN)


def needs_one():
    return count() < int(config.STOCK_TARGET) and can_spend()


ACTIVE = ("queued", "running", "remote", "awaiting")


def active_jobs():
    """The stock jobs that hold a slot right now, with their status and age."""
    init()
    out = []
    with store._db() as conn:
        rows = conn.execute(
            "SELECT id, status, started, created FROM jobs WHERE status IN "
            "('queued','running','remote','awaiting') ORDER BY id").fetchall()
    for row in rows:
        if not store.get_setting("stock_job_%d" % int(row["id"])):
            continue
        since = row["started"] or row["created"] or 0
        out.append({"id": int(row["id"]), "status": row["status"],
                    "minutes": round((time.time() - float(since)) / 60.0, 1) if since else None})
    return out


def age_out():
    """A stock job that sat on a runner far longer than a film can take frees its slot.

    The bot queue's own reaper uses the same ceiling; a stock film that never came back
    would otherwise hold the only slot forever, and the replenisher would look broken.
    """
    limit = max(10, int(config.RENDER_TIMEOUT_MIN)) * 60
    aged = []
    for job in active_jobs():
        if job["minutes"] is None or job["minutes"] * 60 <= limit:
            continue
        log.warning("stock: job %s has been %s for %s minutes, older than %s, giving up on it",
                    job["id"], job["status"], job["minutes"], config.RENDER_TIMEOUT_MIN)
        try:
            store.finish(job["id"], error="انتهت مهلة فيلم المخزون")
        except Exception:
            log.warning("stock: could not close job %s", job["id"], exc_info=True)
        aged.append(job["id"])
    return aged


def replenish():
    """Queue one stock film when the stock is low and the budget allows. One at a time."""
    init()
    if not config.STOCK_ON:
        log.debug("stock: off (STOCK_ON=0)")
        return 0
    from . import remote as _remote

    if not _remote.enabled():
        # a stock film needs the runner; without it the job would sit at a gate
        log.info("stock: not refilling, RENDER_MODE is not remote")
        return 0
    aged = age_out()
    if aged:
        log.info("stock: closed %s and looking again", ", ".join(str(i) for i in aged))
    busy = active_jobs()
    in_stock = count()
    target = int(config.STOCK_TARGET)
    if busy:
        job = busy[0]
        log.info("stock: job %s is filling the stock (status %s, %s minutes in), not "
                 "refilling", job["id"], job["status"], job["minutes"])
        return 0
    if in_stock >= target:
        log.debug("stock: %s of %s films in stock, nothing to do", in_stock, target)
        return 0
    if not can_spend():
        log.info("stock: at %s of %s runner minutes this month, not refilling",
                 minutes_this_month(), config.STOCK_BUDGET_MIN)
        return 0
    idea, seconds = _next_film()
    if not idea:
        log.info("stock: no idea available to fill the stock with")
        return 0
    chat = int(config.STOCK_CHAT_ID or 0)
    if not chat:
        log.warning("stock: no STOCK_CHAT_ID and no usable OWNER_ID, not refilling")
        return 0
    job_id = store.enqueue(chat, chat, idea, seconds, voice=config.STOCK_VOICE or None)
    store.set_setting("stock_job_%d" % job_id, "1")
    # the folder the normal path records when it starts: a stock job is dispatched with it
    out_dir = config.WORK_DIR / ("job-%04d-%s" % (job_id, idea))
    try:
        with store._db() as conn:
            conn.execute("UPDATE jobs SET out_dir=? WHERE id=?", (str(out_dir), int(job_id)))
    except Exception:
        log.warning("stock: could not record the project dir for job %s", job_id, exc_info=True)
    log.info("stock: queued job %s (%s, %ss) to refill", job_id, idea, seconds)
    return job_id


def in_progress():
    """Stock films queued or rendering right now."""
    return len(active_jobs())


def is_stock_job(job_id):
    return bool(store.get_setting("stock_job_%d" % int(job_id)))


def _next_film():
    """A ready idea and a duration for the next stock film: the pool, cycled."""
    from . import ideas as _ideas

    pool = [i for i in _ideas.catalog() if i.get("beats")]
    if not pool:
        return None, 0
    done = {row["idea"] for row in _all()}
    for idea in pool:
        if idea["slug"] not in done:
            return idea["slug"], int((idea.get("durations") or [20])[0])
    idea = pool[int(time.time()) % len(pool)]
    return idea["slug"], int((idea.get("durations") or [20])[0])


def _all():
    init()
    with store._db() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM stock ORDER BY id")]
