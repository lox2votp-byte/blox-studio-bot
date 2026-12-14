"""The web tables, in the bot's own SQLite file.

One database, one queue: an account here is the same person the bot already knows
(Telegram user id), so points, codes and films are shared instead of duplicated.
Nothing in this module touches the bot's existing tables' shape.
"""
import json
import sqlite3
import time

from .. import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS web_users (
  user_id     TEXT PRIMARY KEY,
  chat_id     INTEGER,
  phone       TEXT UNIQUE,
  tg_name     TEXT,
  tg_username TEXT,
  created     REAL NOT NULL,
  verified    REAL,
  last_login  REAL,
  logins      INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS web_links (
  token    TEXT PRIMARY KEY,
  phone    TEXT,
  created  REAL NOT NULL,
  expires  REAL NOT NULL,
  used     REAL,
  user_id  TEXT
);
CREATE TABLE IF NOT EXISTS web_otps (
  id       INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id  TEXT NOT NULL,
  phone    TEXT NOT NULL,
  hash     TEXT NOT NULL,
  created  REAL NOT NULL,
  expires  REAL NOT NULL,
  tries    INTEGER NOT NULL DEFAULT 0,
  used     REAL
);
CREATE TABLE IF NOT EXISTS web_sessions (
  token   TEXT PRIMARY KEY,
  user_id TEXT NOT NULL,
  created REAL NOT NULL,
  expires REAL NOT NULL,
  ua      TEXT
);
CREATE TABLE IF NOT EXISTS web_events (
  id   INTEGER PRIMARY KEY AUTOINCREMENT,
  kind TEXT NOT NULL,
  key  TEXT NOT NULL,
  ts   REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS web_events_key ON web_events(kind, key, ts);
CREATE TABLE IF NOT EXISTS web_settings (
  k TEXT PRIMARY KEY,
  v TEXT
);
CREATE TABLE IF NOT EXISTS web_accounts (
  user_id     TEXT PRIMARY KEY,
  username    TEXT NOT NULL UNIQUE,
  display     TEXT NOT NULL,
  pass_hash   TEXT NOT NULL,
  full_name   TEXT,
  status      TEXT NOT NULL DEFAULT 'pending',
  created     REAL NOT NULL,
  activated   REAL,
  last_login  REAL,
  logins      INTEGER NOT NULL DEFAULT 0,
  tg_id       TEXT,
  tg_username TEXT
);
CREATE TABLE IF NOT EXISTS web_activations (
  token        TEXT PRIMARY KEY,
  account      TEXT NOT NULL,
  created      REAL NOT NULL,
  expires      REAL NOT NULL,
  tg_id        TEXT,
  tg_name      TEXT,
  full_name    TEXT,
  step         TEXT,
  animal       TEXT,
  tries        INTEGER NOT NULL DEFAULT 0,
  rounds       INTEGER NOT NULL DEFAULT 0,
  code         TEXT,
  code_created REAL,
  locked_until REAL,
  username     TEXT,
  password     TEXT
);
CREATE INDEX IF NOT EXISTS web_act_account ON web_activations(account);
CREATE TABLE IF NOT EXISTS web_codes (
  code    TEXT PRIMARY KEY,
  account TEXT NOT NULL,
  created REAL NOT NULL,
  expires REAL NOT NULL,
  used    REAL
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
        conn.executescript(SCHEMA)
        cols = {r[1] for r in conn.execute("PRAGMA table_info(jobs)")}
        if "web_account" not in cols:
            conn.execute("ALTER TABLE jobs ADD COLUMN web_account TEXT")
        conn.execute("CREATE INDEX IF NOT EXISTS jobs_web_account ON jobs(web_account, id)")
        acols = {r[1] for r in conn.execute("PRAGMA table_info(web_activations)")}
        for col in ("username", "password"):
            if col not in acols:
                conn.execute("ALTER TABLE web_activations ADD COLUMN %s TEXT" % col)


# ---------------------------------------------------------------- settings

def setting(key, default=None):
    with _db() as conn:
        row = conn.execute("SELECT v FROM web_settings WHERE k=?", (key,)).fetchone()
        return row[0] if row else default


def set_setting(key, value):
    with _db() as conn:
        conn.execute("INSERT INTO web_settings(k,v) VALUES(?,?) "
                     "ON CONFLICT(k) DO UPDATE SET v=excluded.v", (key, str(value)))


# ---------------------------------------------------------------- accounts

def user_by_phone(phone):
    with _db() as conn:
        row = conn.execute("SELECT * FROM web_users WHERE phone=?", (phone,)).fetchone()
        return dict(row) if row else None


def user_by_id(user_id):
    with _db() as conn:
        row = conn.execute("SELECT * FROM web_users WHERE user_id=?", (str(user_id),)).fetchone()
        return dict(row) if row else None


def bind(user_id, chat_id, phone, name=None, username=None):
    """A verified phone for a Telegram account. One phone, one account."""
    now = time.time()
    with _db() as conn:
        existing = conn.execute("SELECT user_id FROM web_users WHERE phone=?",
                                (phone,)).fetchone()
        if existing and str(existing[0]) != str(user_id):
            # the phone moved to another Telegram account: drop the old binding,
            # the new holder of the number is the one who can receive its codes
            conn.execute("DELETE FROM web_users WHERE user_id=?", (str(existing[0]),))
        conn.execute(
            "INSERT INTO web_users(user_id,chat_id,phone,tg_name,tg_username,created,verified) "
            "VALUES(?,?,?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET "
            "chat_id=excluded.chat_id, phone=excluded.phone, tg_name=excluded.tg_name, "
            "tg_username=excluded.tg_username, verified=excluded.verified",
            (str(user_id), int(chat_id) if chat_id else None, phone, name, username, now, now))
        conn.execute("UPDATE web_links SET user_id=?, used=? WHERE phone=? AND used IS NULL",
                     (str(user_id), now, phone))
        return conn.execute("SELECT * FROM web_users WHERE user_id=?", (str(user_id),)).fetchone()


def touch_login(user_id):
    with _db() as conn:
        conn.execute("UPDATE web_users SET last_login=?, logins=logins+1 WHERE user_id=?",
                     (time.time(), str(user_id)))


# ---------------------------------------------------------------- bind links

def link_new(token, phone, seconds):
    with _db() as conn:
        conn.execute("INSERT INTO web_links(token,phone,created,expires) VALUES(?,?,?,?)",
                     (token, phone, time.time(), time.time() + seconds))


def link_get(token):
    with _db() as conn:
        row = conn.execute("SELECT * FROM web_links WHERE token=?", (token,)).fetchone()
        return dict(row) if row else None


def link_use(token, phone, user_id, chat_id, name=None, username=None):
    """Called from the bot when the user shares the number behind a link."""
    row = link_get(token)
    if not row or row["used"] or row["expires"] < time.time():
        return False, "expired"
    if row["phone"] and row["phone"] != phone:
        return False, "mismatch"
    bind(user_id, chat_id, phone, name, username)
    with _db() as conn:
        conn.execute("UPDATE web_links SET used=? WHERE token=?", (time.time(), token))
    return True, "ok"


# ---------------------------------------------------------------- one-time codes

def otp_new(user_id, phone, code_hash, seconds):
    now = time.time()
    with _db() as conn:
        conn.execute("UPDATE web_otps SET used=? WHERE phone=? AND used IS NULL", (now, phone))
        conn.execute("INSERT INTO web_otps(user_id,phone,hash,created,expires) VALUES(?,?,?,?,?)",
                     (str(user_id), phone, code_hash, now, now + seconds))


def otp_latest(phone):
    with _db() as conn:
        row = conn.execute(
            "SELECT * FROM web_otps WHERE phone=? AND used IS NULL ORDER BY id DESC LIMIT 1",
            (phone,)).fetchone()
        return dict(row) if row else None


def otp_bump(otp_id):
    with _db() as conn:
        conn.execute("UPDATE web_otps SET tries=tries+1 WHERE id=?", (otp_id,))
        return conn.execute("SELECT tries FROM web_otps WHERE id=?", (otp_id,)).fetchone()[0]


def otp_use(otp_id):
    with _db() as conn:
        conn.execute("UPDATE web_otps SET used=? WHERE id=?", (time.time(), otp_id))


# ---------------------------------------------------------------- sessions

def session_new(token, user_id, seconds, ua=""):
    with _db() as conn:
        conn.execute("INSERT INTO web_sessions(token,user_id,created,expires,ua) VALUES(?,?,?,?,?)",
                     (token, str(user_id), time.time(), time.time() + seconds, (ua or "")[:200]))


def session_get(token):
    with _db() as conn:
        row = conn.execute("SELECT * FROM web_sessions WHERE token=?", (token,)).fetchone()
        if not row:
            return None
        if row["expires"] < time.time():
            conn.execute("DELETE FROM web_sessions WHERE token=?", (token,))
            return None
        return dict(row)


def session_drop(token):
    with _db() as conn:
        conn.execute("DELETE FROM web_sessions WHERE token=?", (token,))


def session_drop_user(user_id):
    with _db() as conn:
        conn.execute("DELETE FROM web_sessions WHERE user_id=?", (str(user_id),))


# ---------------------------------------------------------------- rate limits

def events_count(kind, key, window_seconds):
    with _db() as conn:
        row = conn.execute("SELECT count(*) FROM web_events WHERE kind=? AND key=? AND ts>?",
                           (kind, str(key), time.time() - float(window_seconds))).fetchone()
        return int(row[0]) if row else 0


def event_add(kind, key):
    with _db() as conn:
        conn.execute("INSERT INTO web_events(kind,key,ts) VALUES(?,?,?)",
                     (kind, str(key), time.time()))
        # keep the table small: a day of events is plenty for every limit we use
        conn.execute("DELETE FROM web_events WHERE ts < ?", (time.time() - 86400,))


# ---------------------------------------------------------------- films (the bot's own jobs table)

WEB_STATUSES = ("webprep", "web", "webrunning")


def job(job_id):
    with _db() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id=?", (int(job_id),)).fetchone()
        return dict(row) if row else None


def jobs_for(account_id, limit=30):
    with _db() as conn:
        rows = conn.execute(
            "SELECT * FROM jobs WHERE web_account=? ORDER BY id DESC LIMIT ?",
            (str(account_id), int(limit))).fetchall()
        return [dict(r) for r in rows]


def active_for(account_id):
    with _db() as conn:
        row = conn.execute(
            "SELECT * FROM jobs WHERE web_account=? AND status IN "
            "('webprep','web','webrunning') ORDER BY id LIMIT 1",
            (str(account_id),)).fetchone()
        return dict(row) if row else None


def queue_depth():
    with _db() as conn:
        return conn.execute(
            "SELECT count(*) FROM jobs WHERE status IN ('webprep','web','webrunning','queued','running')"
        ).fetchone()[0]


def job_next_to_prepare():
    with _db() as conn:
        row = conn.execute(
            "SELECT * FROM jobs WHERE status='webprep' ORDER BY id LIMIT 1").fetchone()
        return dict(row) if row else None


def job_next_to_render():
    with _db() as conn:
        row = conn.execute(
            "SELECT * FROM jobs WHERE status='web' ORDER BY id LIMIT 1").fetchone()
        return dict(row) if row else None


def job_status(job_id, status, step=None, progress=None, phase=None, prep=None,
               error=None):
    sets, args = ["status=?"], [status]
    if step is not None:
        sets.append("step=?")
        args.append(step)
    if progress is not None:
        sets.append("progress=?")
        args.append(int(progress))
    if phase is not None:
        sets.append("phase=?")
        args.append(phase)
    if prep is not None:
        sets.append("prep=?")
        args.append(json.dumps(prep, ensure_ascii=False))
    if error is not None:
        # a retry clears the reason the last try left behind, so the page stops
        # showing a failure while the film runs again
        sets.append("error=?")
        args.append(error or None)
    args.append(int(job_id))
    with _db() as conn:
        conn.execute("UPDATE jobs SET %s WHERE id=?" % ",".join(sets), args)


def job_finish(job_id, video=None, meta=None, error=None, sheet=None):
    status = "failed" if error else "done"
    step = "لم يكتمل" if error else "جاهز"
    progress = 0 if error else 100
    with _db() as conn:
        conn.execute(
            "UPDATE jobs SET status=?, finished=?, video=?, meta=?, error=?, sheet=?, "
            "step=?, progress=? WHERE id=?",
            (status, time.time(), str(video) if video else None,
             json.dumps(meta, ensure_ascii=False) if meta else None, error,
             str(sheet) if sheet else None, step, progress, int(job_id)))


def job_cancel(job_id, account_id):
    """Cancel a film that has not been delivered, and hand its row back.

    "webprep" and "web" are both before delivery; a film already rendering on a runner
    ("webrunning"/"remote") is left alone here, since stopping it is the caller's call.
    """
    with _db() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id=?", (int(job_id),)).fetchone()
        if not row or str(row["web_account"]) != str(account_id):
            return None
        if row["status"] not in ("webprep", "web", "webrunning", "remote"):
            return None
        conn.execute("UPDATE jobs SET status='canceled', finished=?, step='أُلغي' WHERE id=?",
                     (time.time(), int(job_id)))
        fresh = conn.execute("SELECT * FROM jobs WHERE id=?", (int(job_id),)).fetchone()
        return dict(fresh)


def job_set_out_dir(job_id, out_dir):
    """Where this film's project lives, so it can be started again after the preview."""
    with _db() as conn:
        conn.execute("UPDATE jobs SET out_dir=? WHERE id=?", (str(out_dir), int(job_id)))


def job_mark_running(job_id, out_dir):
    with _db() as conn:
        conn.execute("UPDATE jobs SET status='webrunning', started=?, out_dir=?, step=? "
                     "WHERE id=?", (time.time(), str(out_dir), "الرندر بدأ", int(job_id)))


def job_release(job_id, reason="أُعيد إلى الطابور"):
    """A worker died or gave up: put the film back so another worker can take it."""
    with _db() as conn:
        conn.execute("UPDATE jobs SET status='web', step=? WHERE id=? AND status='webrunning'",
                     (reason, int(job_id)))


def jobs_running(*statuses):
    """Films that are out at a renderer: the film itself, or its preview stills."""
    wanted = statuses or ("webrunning",)
    marks = ",".join("?" * len(wanted))
    with _db() as conn:
        rows = conn.execute("SELECT * FROM jobs WHERE status IN (%s)" % marks,
                            tuple(wanted)).fetchall()
        return [dict(r) for r in rows]


# ---------------------------------------------------------------- accounts

def account_new(username, display, pass_hash, full_name=""):
    import secrets

    user_id = "w-" + secrets.token_hex(8)
    with _db() as conn:
        conn.execute(
            "INSERT INTO web_accounts(user_id,username,display,pass_hash,full_name,created) "
            "VALUES(?,?,?,?,?,?)",
            (user_id, username, display, pass_hash, full_name, time.time()))
        row = conn.execute("SELECT * FROM web_accounts WHERE user_id=?", (user_id,)).fetchone()
        return dict(row)


def account_by_username(username):
    with _db() as conn:
        row = conn.execute("SELECT * FROM web_accounts WHERE username=?",
                           (str(username).lower(),)).fetchone()
        return dict(row) if row else None


def account(user_id):
    with _db() as conn:
        row = conn.execute("SELECT * FROM web_accounts WHERE user_id=?", (str(user_id),)).fetchone()
        return dict(row) if row else None


def account_activate(user_id, tg_id=None, tg_username=None):
    with _db() as conn:
        conn.execute(
            "UPDATE web_accounts SET status='active', activated=?, tg_id=COALESCE(?, tg_id), "
            "tg_username=COALESCE(?, tg_username) WHERE user_id=?",
            (time.time(), str(tg_id) if tg_id else None, tg_username, str(user_id)))


def account_set_password(user_id, pass_hash):
    with _db() as conn:
        conn.execute("UPDATE web_accounts SET pass_hash=? WHERE user_id=?",
                     (pass_hash, str(user_id)))


def account_set_full_name(user_id, full_name):
    with _db() as conn:
        conn.execute("UPDATE web_accounts SET full_name=? WHERE user_id=?",
                     (full_name, str(user_id)))


def account_touch_login(user_id):
    with _db() as conn:
        conn.execute("UPDATE web_accounts SET last_login=?, logins=logins+1 WHERE user_id=?",
                     (time.time(), str(user_id)))


# ---------------------------------------------------------------- activation

def activation_new(token, account_id, seconds):
    with _db() as conn:
        conn.execute("INSERT INTO web_activations(token,account,created,expires,step) "
                     "VALUES(?,?,?,?,'waiting')",
                     (token, account_id, time.time(), time.time() + seconds))


def activation(token):
    with _db() as conn:
        row = conn.execute("SELECT * FROM web_activations WHERE token=?", (token,)).fetchone()
        return dict(row) if row else None


def activation_for_account(account_id):
    with _db() as conn:
        row = conn.execute(
            "SELECT * FROM web_activations WHERE account=? ORDER BY created DESC LIMIT 1",
            (str(account_id),)).fetchone()
        return dict(row) if row else None


def activation_set(token, **fields):
    if not fields:
        return
    sets = ", ".join("%s=?" % k for k in fields)
    args = list(fields.values()) + [token]
    with _db() as conn:
        conn.execute("UPDATE web_activations SET %s WHERE token=?" % sets, args)


def activation_bump(token, field="tries"):
    with _db() as conn:
        conn.execute("UPDATE web_activations SET %s=%s+1 WHERE token=?" % (field, field), (token,))
        row = conn.execute("SELECT %s FROM web_activations WHERE token=?" % field,
                           (token,)).fetchone()
        return int(row[0]) if row else 0


def code_new(code, account_id, seconds):
    with _db() as conn:
        conn.execute("INSERT INTO web_codes(code,account,created,expires) VALUES(?,?,?,?)",
                     (code, str(account_id), time.time(), time.time() + seconds))


def code_get(code):
    with _db() as conn:
        row = conn.execute("SELECT * FROM web_codes WHERE code=?", (str(code),)).fetchone()
        return dict(row) if row else None


def code_use(code):
    with _db() as conn:
        conn.execute("UPDATE web_codes SET used=? WHERE code=?", (time.time(), str(code)))


# ---------------------------------------------------------------- films belong to an account

def job_new(account_id, idea, seconds, voice=None):
    """A film the site asked for: same jobs table the bot drains, keyed by the account.

    `voice` is the id the person picked; the pipeline normalizes it again at prepare time,
    so an unknown id can only ever fall back to today's voice, never break the film.
    """
    from .. import broadcast

    broadcast.film_started(seconds)
    with _db() as conn:
        cur = conn.execute(
            "INSERT INTO jobs(chat_id,user_id,idea,seconds,voice,status,step,created,web_account) "
            "VALUES(0,0,?,?,?,'webprep',?,?,?)",
            (idea, int(seconds), (voice or None), "بانتظار التجهيز", time.time(),
             str(account_id)))
        return cur.lastrowid


def activation_for_tg(tg_id, steps=("name", "captcha")):
    """The newest activation for this Telegram chat, optionally filtered by step."""
    marks = ",".join("?" * len(steps))
    with _db() as conn:
        row = conn.execute(
            "SELECT * FROM web_activations WHERE tg_id=? AND step IN (%s) "
            "ORDER BY created DESC LIMIT 1" % marks,
            (str(tg_id),) + tuple(steps)).fetchone()
        return dict(row) if row else None


def activation_panel(account, tg_id):
    """The row the account buttons hang on, for an account that already exists.

    Created on demand: an account made by an earlier build, or one whose activation
    row is gone, still gets the same three buttons. `password` stays NULL when we no
    longer know it, and the creds screen says so instead of inventing one.
    """
    import secrets

    user_id = str(account["user_id"])
    with _db() as conn:
        row = conn.execute(
            "SELECT * FROM web_activations WHERE account=? AND tg_id=? AND step='done' "
            "ORDER BY created DESC LIMIT 1", (user_id, str(tg_id))).fetchone()
        if row:
            return dict(row)
        token = secrets.token_urlsafe(12)
        now = time.time()
        conn.execute(
            "INSERT INTO web_activations(token,account,created,expires,tg_id,step,username) "
            "VALUES(?,?,?,?,?,?,?)",
            (token, user_id, now, now + 365 * 86400, str(tg_id), "done",
             account.get("username") or ""))
        row = conn.execute("SELECT * FROM web_activations WHERE token=?", (token,)).fetchone()
        return dict(row)


def account_by_tg(tg_id):
    with _db() as conn:
        row = conn.execute("SELECT * FROM web_accounts WHERE tg_id=? ORDER BY created LIMIT 1",
                           (str(tg_id),)).fetchone()
        return dict(row) if row else None


def account_delete(account_id):
    """Everything that belongs to an account: films (rows), attempts, sessions, the row.

    The film files are removed by the caller, which knows the work directory; this
    returns the paths it should delete first.
    """
    account_id = str(account_id)
    files = []
    with _db() as conn:
        rows = conn.execute("SELECT id, video, out_dir FROM jobs WHERE web_account=?",
                            (account_id,)).fetchall()
        for row in rows:
            if row["video"]:
                files.append(row["video"])
            if row["out_dir"]:
                files.append(row["out_dir"])
        conn.execute("DELETE FROM jobs WHERE web_account=?", (account_id,))
        conn.execute("DELETE FROM web_sessions WHERE user_id=?", (account_id,))
        conn.execute("DELETE FROM web_activations WHERE account=?", (account_id,))
        conn.execute("DELETE FROM web_codes WHERE account=?", (account_id,))
        conn.execute("DELETE FROM web_accounts WHERE user_id=?", (account_id,))
        conn.execute("DELETE FROM points WHERE user_id=?", (account_id,))
        conn.execute("DELETE FROM user_days WHERE user_id=?", (account_id,))
        conn.execute("DELETE FROM prefs WHERE chat_id=?", (account_id,))
    return files
