"""Job store: one SQLite file, one render at a time."""
import json
import sqlite3
import time
import time
from pathlib import Path

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
  id        INTEGER PRIMARY KEY AUTOINCREMENT,
  chat_id   INTEGER NOT NULL,
  user_id   INTEGER NOT NULL,
  idea      TEXT NOT NULL,
  seconds   INTEGER NOT NULL,
  status    TEXT NOT NULL DEFAULT 'queued',
  step      TEXT NOT NULL DEFAULT '',
  progress  INTEGER NOT NULL DEFAULT 0,
  out_dir   TEXT,
  note_id   INTEGER,
  resume    INTEGER NOT NULL DEFAULT 0,
  voice_files TEXT,
  voice     TEXT,
  phase     TEXT,
  prep      TEXT,
  video     TEXT,
  sheet     TEXT,
  meta      TEXT,
  error     TEXT,
  created   REAL NOT NULL,
  started   REAL,
  finished  REAL
);
CREATE INDEX IF NOT EXISTS jobs_status ON jobs(status, id);
CREATE TABLE IF NOT EXISTS prefs (
  chat_id INTEGER NOT NULL,
  key     TEXT NOT NULL,
  value   TEXT,
  PRIMARY KEY (chat_id, key)
);
CREATE TABLE IF NOT EXISTS bot_msgs (
  chat_id    INTEGER NOT NULL,
  message_id INTEGER NOT NULL,
  ts         REAL NOT NULL,
  PRIMARY KEY (chat_id, message_id)
);
CREATE TABLE IF NOT EXISTS settings (
  key   TEXT PRIMARY KEY,
  value TEXT
);
CREATE TABLE IF NOT EXISTS codes (
  code      TEXT PRIMARY KEY,
  chat_id   INTEGER,
  created   REAL NOT NULL,
  expires   REAL NOT NULL,
  points    INTEGER NOT NULL,
  winners   INTEGER NOT NULL,
  used      INTEGER NOT NULL DEFAULT 0,
  minted_by TEXT,
  kind      TEXT
);
CREATE TABLE IF NOT EXISTS code_uses (
  code    TEXT NOT NULL,
  user_id TEXT NOT NULL,
  ts      REAL NOT NULL,
  PRIMARY KEY (code, user_id)
);
CREATE TABLE IF NOT EXISTS points (
  user_id    TEXT PRIMARY KEY,
  balance    INTEGER NOT NULL DEFAULT 0,
  last_grant TEXT,
  invited_by TEXT
);
CREATE TABLE IF NOT EXISTS user_days (
  user_id TEXT NOT NULL,
  day     TEXT NOT NULL,
  count   INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (user_id, day)
);
"""


def _db():
    path = config.DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init():
    with _db() as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS user_days("
            "user_id TEXT NOT NULL, day TEXT NOT NULL, count INTEGER NOT NULL DEFAULT 0, "
            "PRIMARY KEY(user_id, day))"
        )
        conn.executescript(SCHEMA)
        cols = [r[1] for r in conn.execute("PRAGMA table_info(jobs)").fetchall()]
        if "note_id" not in cols:
            conn.execute("ALTER TABLE jobs ADD COLUMN note_id INTEGER")
        if "resume" not in cols:
            conn.execute("ALTER TABLE jobs ADD COLUMN resume INTEGER NOT NULL DEFAULT 0")
        if "voice_files" not in cols:
            conn.execute("ALTER TABLE jobs ADD COLUMN voice_files TEXT")
        if "voice" not in cols:
            conn.execute("ALTER TABLE jobs ADD COLUMN voice TEXT")
        if "phase" not in cols:
            conn.execute("ALTER TABLE jobs ADD COLUMN phase TEXT")
        if "prep" not in cols:
            conn.execute("ALTER TABLE jobs ADD COLUMN prep TEXT")


def set_pref(chat_id, key, value):
    with _db() as conn:
        conn.execute("INSERT OR REPLACE INTO prefs(chat_id,key,value) VALUES(?,?,?)",
                     (chat_id, key, value))


def get_pref(chat_id, key, default=None):
    with _db() as conn:
        row = conn.execute("SELECT value FROM prefs WHERE chat_id=? AND key=?",
                           (chat_id, key)).fetchone()
        return row["value"] if row else default


def enqueue(chat_id, user_id, idea, seconds, note_id=None, voice_files=None, voice=None):
    """Queue a film. `voice` is checked against the catalog; unknown ids are dropped."""
    from . import voices as _voices

    voice = _voices.normalize(voice) or None
    from . import broadcast

    broadcast.film_started(seconds)
    with _db() as conn:
        cur = conn.execute(
            "INSERT INTO jobs(chat_id,user_id,idea,seconds,note_id,voice_files,voice,created) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (chat_id, user_id, idea, seconds, note_id,
             json.dumps(voice_files, ensure_ascii=False) if voice_files else None,
             voice, time.time()),
        )
        return cur.lastrowid


def next_queued():
    with _db() as conn:
        row = conn.execute(
            "SELECT * FROM jobs WHERE status='queued' ORDER BY id LIMIT 1"
        ).fetchone()
        return dict(row) if row else None


def get(job_id):
    with _db() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        return dict(row) if row else None


# the web front keeps its own statuses in the same table: a film is a film
ACTIVE = "('queued','running','awaiting','webprep','web','webrunning','remote')"


def active_for(chat_id):
    with _db() as conn:
        row = conn.execute(
            "SELECT * FROM jobs WHERE chat_id=? AND status IN %s ORDER BY id LIMIT 1" % ACTIVE,
            (chat_id,),
        ).fetchone()
        return dict(row) if row else None


def active_count(chat_id):
    with _db() as conn:
        return conn.execute(
            "SELECT count(*) FROM jobs WHERE chat_id=? AND status IN %s" % ACTIVE,
            (chat_id,),
        ).fetchone()[0]


def queued_count():
    with _db() as conn:
        return conn.execute("SELECT count(*) FROM jobs WHERE status='queued'").fetchone()[0]


def mark_running(job_id, out_dir):
    with _db() as conn:
        conn.execute(
            "UPDATE jobs SET status='running', started=?, out_dir=?, resume=0 WHERE id=?",
            (time.time(), str(out_dir), job_id),
        )


def step(job_id, text, progress=None):
    with _db() as conn:
        if progress is None:
            conn.execute("UPDATE jobs SET step=? WHERE id=?", (text, job_id))
        else:
            conn.execute(
                "UPDATE jobs SET step=?, progress=? WHERE id=?", (text, int(progress), job_id)
            )


def set_remote(job_id, phase):
    """Handed to a runner: not running here, so a restart must not requeue it."""
    with _db() as conn:
        conn.execute(
            "UPDATE jobs SET status='remote', phase=?, step=?, started=? WHERE id=?",
            (phase, "الرندر على الخادم", time.time(), job_id),
        )


def remote_jobs():
    """Plain dicts: the poll loop and the refund read keys with .get()."""
    with _db() as conn:
        return [dict(row) for row in conn.execute(
            "SELECT * FROM jobs WHERE status='remote' ORDER BY id"
        ).fetchall()]


def set_awaiting(job_id, prep, note_id=None):
    with _db() as conn:
        conn.execute(
            "UPDATE jobs SET status='awaiting', phase='render', prep=?, step='بانتظار موافقتك', "
            "progress=35, note_id=COALESCE(?, note_id) WHERE id=?",
            (json.dumps(prep, ensure_ascii=False), note_id, job_id),
        )


def approve(job_id):
    with _db() as conn:
        conn.execute(
            "UPDATE jobs SET status='queued', step='موافقتك وصلت' WHERE id=? AND status='awaiting'",
            (job_id,))


def drop(job_id):
    with _db() as conn:
        conn.execute("UPDATE jobs SET status='canceled', finished=?, step='أُلغي' WHERE id=?",
                     (time.time(), job_id))


def _ensure_user_days(conn):
    conn.execute(
        "CREATE TABLE IF NOT EXISTS user_days("
        "user_id TEXT NOT NULL, day TEXT NOT NULL, count INTEGER NOT NULL DEFAULT 0, "
        "PRIMARY KEY(user_id, day))"
    )


def user_day_count(user_id):
    with _db() as conn:
        _ensure_user_days(conn)
        row = conn.execute(
            "SELECT count FROM user_days WHERE user_id=? AND day=date('now')", (str(user_id),)
        ).fetchone()
        return int(row[0]) if row else 0


def note_user_job(user_id):
    with _db() as conn:
        _ensure_user_days(conn)
        conn.execute(
            "INSERT INTO user_days(user_id, day, count) VALUES(?, date('now'), 1) "
            "ON CONFLICT(user_id, day) DO UPDATE SET count=count+1", (str(user_id),)
        )


def _ensure_points(conn):
    conn.execute(
        "CREATE TABLE IF NOT EXISTS points(user_id TEXT PRIMARY KEY, balance INTEGER NOT NULL "
        "DEFAULT 0, last_grant TEXT, invited_by TEXT)"
    )


def points_row(user_id):
    with _db() as conn:
        _ensure_points(conn)
        return conn.execute("SELECT * FROM points WHERE user_id=?", (str(user_id),)).fetchone()


def points_balance(user_id):
    row = points_row(user_id)
    return int(row["balance"]) if row else 0


def points_add(user_id, amount, grant_day=None):
    with _db() as conn:
        _ensure_points(conn)
        conn.execute(
            "INSERT INTO points(user_id, balance, last_grant) VALUES(?,?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET balance = balance + ?, "
            "last_grant = COALESCE(?, last_grant)",
            (str(user_id), int(amount), grant_day, int(amount), grant_day),
        )
        return conn.execute("SELECT balance FROM points WHERE user_id=?", (str(user_id),)).fetchone()[0]


def points_spend(user_id, amount):
    with _db() as conn:
        _ensure_points(conn)
        row = conn.execute("SELECT balance FROM points WHERE user_id=?", (str(user_id),)).fetchone()
        if not row or row[0] < amount:
            return None
        conn.execute("UPDATE points SET balance = balance - ? WHERE user_id=?",
                     (int(amount), str(user_id)))
        return conn.execute("SELECT balance FROM points WHERE user_id=?", (str(user_id),)).fetchone()[0]


def points_set_inviter(user_id, inviter_id):
    with _db() as conn:
        _ensure_points(conn)
        conn.execute("UPDATE points SET invited_by=? WHERE user_id=?", (str(inviter_id), str(user_id)))


def _ensure_codes(conn):
    conn.execute("CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS codes(code TEXT PRIMARY KEY, chat_id INTEGER, "
                 "created REAL NOT NULL, expires REAL NOT NULL, points INTEGER NOT NULL, "
                 "winners INTEGER NOT NULL, used INTEGER NOT NULL DEFAULT 0)")
    conn.execute("CREATE TABLE IF NOT EXISTS code_uses(code TEXT NOT NULL, user_id TEXT NOT NULL, "
                 "ts REAL NOT NULL, PRIMARY KEY (code, user_id))")


def _ensure_bot_msgs(conn):
    conn.execute("CREATE TABLE IF NOT EXISTS bot_msgs(chat_id INTEGER NOT NULL, "
                 "message_id INTEGER NOT NULL, ts REAL NOT NULL, "
                 "PRIMARY KEY (chat_id, message_id))")


def bot_msg_note(chat_id, message_id, ts):
    with _db() as conn:
        _ensure_bot_msgs(conn)
        conn.execute("INSERT OR IGNORE INTO bot_msgs(chat_id, message_id, ts) VALUES(?,?,?)",
                     (int(chat_id), int(message_id), float(ts)))


def bot_msgs_over(chat_id, cap):
    """The oldest rows beyond the cap, oldest first."""
    with _db() as conn:
        _ensure_bot_msgs(conn)
        rows = conn.execute(
            "SELECT message_id FROM bot_msgs WHERE chat_id=? ORDER BY ts ASC, message_id ASC",
            (int(chat_id),)).fetchall()
        over = len(rows) - int(cap)
        return rows[:over] if over > 0 else []


def bot_msgs_forget(chat_id, message_id):
    with _db() as conn:
        _ensure_bot_msgs(conn)
        conn.execute("DELETE FROM bot_msgs WHERE chat_id=? AND message_id=?",
                     (int(chat_id), int(message_id)))


def active_jobs(chat_id):
    with _db() as conn:
        return conn.execute(
            "SELECT * FROM jobs WHERE chat_id=? AND status IN ('queued','running','awaiting')",
            (int(chat_id),)).fetchall()


def get_setting(key, default=None):
    with _db() as conn:
        _ensure_codes(conn)
        row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row[0] if row else default


def set_setting(key, value):
    with _db() as conn:
        _ensure_codes(conn)
        conn.execute("INSERT INTO settings(key, value) VALUES(?,?) "
                     "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))


def _ensure_code_columns(conn):
    cols = {r[1] for r in conn.execute("PRAGMA table_info(codes)")}
    if "minted_by" not in cols:
        conn.execute("ALTER TABLE codes ADD COLUMN minted_by TEXT")
    if "kind" not in cols:
        conn.execute("ALTER TABLE codes ADD COLUMN kind TEXT")


def code_create(code, chat_id, seconds, points_value, winners, minted_by=None, kind="group"):
    with _db() as conn:
        _ensure_codes(conn)
        _ensure_code_columns(conn)
        now = time.time()
        conn.execute("INSERT INTO codes(code, chat_id, created, expires, points, winners, "
                     "minted_by, kind) VALUES(?,?,?,?,?,?,?,?)",
                     (code, int(chat_id), now, now + seconds, int(points_value), int(winners),
                      str(minted_by) if minted_by else None, kind))


def codes_list(limit=20):
    with _db() as conn:
        _ensure_codes(conn)
        _ensure_code_columns(conn)
        return conn.execute(
            "SELECT code, points, winners, used, created, minted_by, kind FROM codes "
            "ORDER BY created DESC LIMIT ?", (int(limit),)).fetchall()


def code_get(code):
    with _db() as conn:
        _ensure_codes(conn)
        _ensure_code_columns(conn)
        return conn.execute("SELECT * FROM codes WHERE code=?", (str(code).upper(),)).fetchone()


def code_used_by(code, user_id):
    with _db() as conn:
        _ensure_codes(conn)
        return conn.execute("SELECT 1 FROM code_uses WHERE code=? AND user_id=?",
                            (str(code).upper(), str(user_id))).fetchone() is not None


def code_uses_today(user_id, kind="frequent"):
    with _db() as conn:
        _ensure_codes(conn)
        row = conn.execute(
            "SELECT count(*) FROM code_uses u JOIN codes c ON c.code = u.code "
            "WHERE u.user_id=? AND date(u.ts, 'unixepoch') = date('now') AND c.kind=?",
            (str(user_id), str(kind))).fetchone()
        return int(row[0]) if row else 0


def code_redeemers_today():
    """How many different people redeemed any code today. A count, never a list."""
    with _db() as conn:
        _ensure_codes(conn)
        row = conn.execute(
            "SELECT count(DISTINCT user_id) FROM code_uses "
            "WHERE date(ts, 'unixepoch', 'localtime') = date('now', 'localtime')").fetchone()
        return int(row[0]) if row else 0


def code_claim(code, user_id):
    """One transaction: either this user gets a slot or the code is full."""
    with _db() as conn:
        _ensure_codes(conn)
        row = conn.execute("SELECT used, winners FROM codes WHERE code=?", (str(code).upper(),)).fetchone()
        if not row or row[0] >= row[1]:
            return False
        try:
            conn.execute("INSERT INTO code_uses(code, user_id, ts) VALUES(?,?,?)",
                         (str(code).upper(), str(user_id), time.time()))
        except Exception:
            return False
        conn.execute("UPDATE codes SET used = used + 1 WHERE code=?", (str(code).upper(),))
        return True


def count_open():
    """A cheap read that proves the queue file opens: the health check uses it."""
    with _db() as conn:
        return conn.execute(
            "SELECT count(*) FROM jobs WHERE status IN ('queued','running','awaiting')"
        ).fetchone()[0]


def finish(job_id, video=None, sheet=None, meta=None, error=None):
    status = "failed" if error else "done"
    with _db() as conn:
        conn.execute(
            "UPDATE jobs SET status=?, finished=?, video=?, sheet=?, meta=?, error=? WHERE id=?",
            (
                status,
                time.time(),
                str(video) if video else None,
                str(sheet) if sheet else None,
                json.dumps(meta, ensure_ascii=False) if meta else None,
                error,
                job_id,
            ),
        )


def cancel(job_id):
    """Cancel a waiting film and return its row, or None when there was nothing to cancel.

    Returning the row is what lets the caller refund the attempts and say what happened;
    False used to hide both.
    """
    with _db() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        # "remote" is a film on a runner: canceling it here stops us mirroring it, which is
        # the only stop we have without calling GitHub. A local "running" render is left be.
        if not row or row["status"] not in ("queued", "remote"):
            return None
        conn.execute(
            "UPDATE jobs SET status='canceled', finished=?, step='canceled' WHERE id=?",
            (time.time(), job_id),
        )
        return dict(row)


def requeue_stale():
    """A restart interrupts a render; put that job back at the front of the queue."""
    with _db() as conn:
        rows = conn.execute("SELECT id FROM jobs WHERE status='running'").fetchall()
        for row in rows:
            conn.execute(
                "UPDATE jobs SET status='queued', step='استئناف بعد إعادة التشغيل', "
                "resume=1 WHERE id=?",
                (row["id"],),
            )
        return [r["id"] for r in rows]


def recent(chat_id, limit=5):
    with _db() as conn:
        rows = conn.execute(
            "SELECT * FROM jobs WHERE chat_id=? ORDER BY id DESC LIMIT ?", (chat_id, limit)
        ).fetchall()
        return [dict(r) for r in rows]
