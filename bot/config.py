"""Configuration: everything comes from the environment (.env next to the project)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_env(path):
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))


_load_env(ROOT / ".env")


def _s(name, default=""):
    return os.environ.get(name, default).strip()


def _f(name, default):
    try:
        return float(_s(name, str(default)))
    except ValueError:
        return float(default)


def _i(name, default):
    try:
        return int(float(_s(name, str(default))))
    except ValueError:
        return int(default)


def _ids(name):
    out = set()
    for part in _s(name).replace(" ", "").split(","):
        if part:
            try:
                out.add(int(part))
            except ValueError:
                pass
    return out


TOKEN = _s("TELEGRAM_BOT_TOKEN")
# an empty whitelist means the bot is open to everyone; fairness comes from the caps
ALLOWED = _ids("ALLOWED_USER_IDS")
OWNER_ID = _s("OWNER_ID", "8944367370")
# one or more owner accounts, comma separated
OWNER_IDS = {p.strip() for p in str(OWNER_ID).replace(";", ",").split(",") if p.strip()}


def _first_owner_id():
    """OWNER_ID may be a list; a chat id must be one number."""
    for part in str(OWNER_ID).replace(";", ",").split(","):
        part = part.strip()
        if part:
            try:
                return int(part)
            except ValueError:
                continue
    return 0


# where a stock film is delivered and who it is booked to
STOCK_CHAT_ID = _i("STOCK_CHAT_ID", _first_owner_id())
OWNER_CONTACT = _s("OWNER_CONTACT", "")
# the points economy: every number lives here, none in the code
POINTS_DAILY_GRANT = _i("POINTS_DAILY_GRANT", 3)
# group codes: length, validity, value, how many people can use one, and how often
CODE_LEN = _i("CODE_LEN", 5)
CODE_MINUTES = _f("CODE_MINUTES", 5)
# a group code is worth one attempt, for one person, used once (his decision)
CODE_POINTS = _i("CODE_POINTS", 1)
CODE_DAILY_POINTS = _i("CODE_DAILY_POINTS", 1)
CODE_DAILY_MINUTES = _f("CODE_DAILY_MINUTES", 5)
CODE_MORNING_HOUR = _i("CODE_MORNING_HOUR", 8)
CODE_EVENING_HOUR = _i("CODE_EVENING_HOUR", 20)
# one person cannot farm the frequent codes all day
FREQ_CODE_DAILY_LIMIT = _i("FREQ_CODE_DAILY_LIMIT", 20)
# one code, one person: a shared code is the shape he rejected
CODE_WINNERS = _i("CODE_WINNERS", 1)
# a float: 0.5 means every 30 seconds, 1.5 every 90 seconds, 20 every 20 minutes
CODE_INTERVAL_MIN = _f("CODE_INTERVAL_MIN", 0.5)
CODE_INTERVAL_MAX = _f("CODE_INTERVAL_MAX", 0.5)
# paid codes: he sells points outside the bot and hands over a single-use code
PAID_CODE_POINTS = _i("PAID_CODE_POINTS", 100)
PAID_CODE_PRICE = _s("PAID_CODE_PRICE", "6")
PAID_CODE_MINUTES = _i("PAID_CODE_MINUTES", 0)   # 0 = never expires
# the group gate: a user must be a member of his group before making films
# the chats a person must be in before using the bot: @channel or -100..., comma
# separated. Empty means the gate is off.
REQUIRED_CHATS = [p.strip() for p in _s("REQUIRED_CHATS").replace(" ", "").split(",")
                  if p.strip()]
# which of those chats the activation bot checks instead of the film bot. It matters for a
# channel the film bot is not an admin in: getChatMember fails there, and a failed check
# lets everyone through. The activation bot is the channel's admin, so it can answer.
GATE_ACTIVATION_CHATS = [p.strip() for p in
                         _s("GATE_ACTIVATION_CHATS").replace(" ", "").split(",") if p.strip()]
REQUIRE_GROUP = _s("REQUIRE_GROUP", "1") in ("1", "true", "yes")
POINTS_INVITE_BONUS = _i("POINTS_INVITE_BONUS", 5)
POINTS_COST = _s("POINTS_COST", "20:1,30:2,40:3")
POINTS_COST_TABLE = {}
for _pair in POINTS_COST.split(","):
    if ":" in _pair:
        _k, _v = _pair.split(":", 1)
        try:
            POINTS_COST_TABLE[int(_k.strip())] = int(_v.strip())
        except ValueError:
            pass
DAILY_CAP = _i("DAILY_CAP", 2)
QUEUE_CAP = _i("QUEUE_CAP", 12)
# a private chat never holds more than this many bot messages
CHAT_MESSAGE_CAP = _i("CHAT_MESSAGE_CAP", 100)

def _kit_dir():
    """Where the kit lives.

    Three shapes are in use: an explicit KIT_DIR, /opt/maven-3d-v2 from install.sh, and a
    deploy that unpacks the kit into the app's own root (his box: /app/engine/core.js,
    /app/scripts/new.py). An empty KIT_DIR must not mean "the current directory", so the
    first path that actually looks like the kit wins, and the app root is checked last.
    """
    candidates = []
    env = _s("KIT_DIR", "").strip()
    if env:
        candidates.append(Path(env))
    candidates += [Path("/opt/maven-3d-v2"), ROOT]
    for path in candidates:
        try:
            path = path.resolve()
        except Exception:
            continue
        if (path / "scripts" / "new.py").exists() or (path / "engine" / "core.js").exists():
            return path
    return Path("/opt/maven-3d-v2")


KIT_DIR = _kit_dir()
WORK_DIR = Path(_s("WORK_DIR", str(ROOT / "projects"))).resolve()
DB_PATH = Path(_s("DB_PATH", str(ROOT / "jobs.sqlite3"))).resolve()
CONTENT_DIR = Path(_s("CONTENT_DIR", str(ROOT / "content"))).resolve()
# the welcome photo: sent once, with the welcome text as its caption
WELCOME_IMAGE = Path(_s("WELCOME_IMAGE", str(ROOT / "assets" / "welcome.jpg"))).resolve()
# the site's address, in the welcome block and in every channel post. WEB_BASE_URL wins,
# so a new domain is one variable; the fallback only keeps the link from disappearing.
SITE_URL = (_s("WEB_BASE_URL", "").strip().rstrip("/")
            or "https://blox-studio-bot.fadehost.app")
# the bot that issues accounts: named in the welcome so a new person knows where to go
ACTIVATION_BOT_USERNAME = _s("ACTIVATION_BOT_USERNAME", "").strip().lstrip("@")

GEMINI_API_KEY = _s("GEMINI_API_KEY")
# the Gemini model that writes text (idea, script, metadata). Empty = derived from the
# voice model by dropping its -tts suffix, so Gemini stays first without extra config.
GEMINI_TEXT_MODEL = _s("GEMINI_TEXT_MODEL")
# Groq: OpenAI-compatible, free plan with a real daily budget. Absent key = not used.
GROQ_KEY = _s("GROQ_API_KEY")
GROQ_MODEL = _s("GROQ_MODEL", "openai/gpt-oss-120b")

OPENROUTER_KEY = _s("OPENROUTER_API_KEY")
OPENROUTER_MODEL = _s("OPENROUTER_MODEL", "nvidia/nemotron-3-ultra-550b-a55b:free")
# paid models are off unless he says otherwise; the key itself should also carry a
# credit limit set on OpenRouter's side
OPENROUTER_ALLOW_PAID = _s("OPENROUTER_ALLOW_PAID", "0") in ("1", "true", "yes")
# fresh narration and metadata per film when a key is present
LLM_STORY = _s("LLM_STORY", "1") in ("1", "true", "yes")
TTS_ENGINE = _s("TTS_ENGINE", "gemini" if GEMINI_API_KEY else "edge").lower()
TTS_MODEL = _s("TTS_MODEL", "gemini-3.8-flash-tts")
TTS_VOICE = _s("TTS_VOICE", "Orus")
TTS_TIMEOUT_SECONDS = _i("TTS_TIMEOUT_SECONDS", 45)
TTS_STYLE = _s(
    "TTS_STYLE",
    "Calm, unhurried Modern Standard Arabic narration: low and even, a small breath "
    "before the last sentence, no excitement, no shouting.",
)
EDGE_VOICE = _s("EDGE_VOICE", "ar-SA-HamedNeural")
EDGE_RATE = _s("EDGE_RATE", "+6%")

LANG = _s("LANG_CODE", "ar")
# TEST_MODE renders small and quick so a whole film finishes in minutes on this box.
# Real quality settings stay for the server; nothing else in the flow changes.
TEST_MODE = _s("TEST_MODE", "0") in ("1", "true", "yes")
TEST_SECONDS = _i("TEST_SECONDS", 15)
TEST_BEATS = _i("TEST_BEATS", 4)
# the render profile: "normal" (default, full quality) or "light" (fits a small box:
# a smaller 3D drawing buffer, no shadows, no bloom, fewer frames, a cheaper encode).
# The film still comes out 1080x1920 with sharp captions; only the 3D softens.
# where the frames are drawn: "local" (this machine) or "remote" (a GitHub Actions
# runner). In remote mode the bot never renders here, it dispatches a workflow.
RENDER_MODE = _s("RENDER_MODE", "local").strip().lower()
GITHUB_TOKEN = _s("GITHUB_TOKEN")
GITHUB_REPO = _s("GITHUB_REPO")
GITHUB_WORKFLOW = _s("GITHUB_WORKFLOW", "render.yml")
GITHUB_REF = _s("GITHUB_REF_NAME", "main")
RENDER_STATE_BRANCH = _s("RENDER_STATE_BRANCH", "render-state")
# where the project tarball is handed to the runner: any non-zero id the bot can post
# to, a private chat, a group or a channel. Its shape is never checked.
RENDER_LOG_CHAT_ID = _i("RENDER_LOG_CHAT_ID", 0)
RENDER_ETA_MIN = _i("RENDER_ETA_MIN", 45)
RENDER_TIMEOUT_MIN = _i("RENDER_TIMEOUT_MIN", 60)
# a film on a runner is not a worker on this box: it gets the runner's own ceiling
RENDER_WEB_TIMEOUT_MIN = _i("RENDER_WEB_TIMEOUT_MIN", 360)
# show the shots before the render on the site, when a runner can draw them
WEB_PREVIEW = _s("WEB_PREVIEW", "1") in ("1", "true", "yes")
# five shots: about 35-50 seconds of rendering, and enough to judge the film
WEB_PREVIEW_SHOTS = _i("WEB_PREVIEW_SHOTS", 5)
# ready-made films: a small stock, refilled by his own kit, never downloaded
STOCK_ON = _s("STOCK_ON", "1") in ("1", "true", "yes")
STOCK_TARGET = _i("STOCK_TARGET", 5)
STOCK_VOICE = _s("STOCK_VOICE", "")
# what one stock film is assumed to cost on a runner, and the stock's own monthly slice
STOCK_FILM_MINUTES = _i("STOCK_FILM_MINUTES", 60)
STOCK_BUDGET_MIN = _i("STOCK_BUDGET_MIN", 600)
RENDER_POLL_SECONDS = _i("RENDER_POLL_SECONDS", 20)

RENDER_PROFILE = _s("RENDER_PROFILE", "normal").strip().lower()
LIGHT = RENDER_PROFILE == "light"
RENDER_FPS = _i("RENDER_FPS", (20 if LIGHT else (12 if TEST_MODE else 60)))
# the 3D drawing buffer as a fraction of the 1080x1920 frame
RENDER_SCALE = _f("RENDER_SCALE", 0.35 if LIGHT else 1.0)
# extra Chromium flags for the renderer; single-process is the big memory saver
CHROME_FLAGS = _s("CHROME_FLAGS", "--single-process --no-sandbox --disable-dev-shm-usage "
                                  "--js-flags=--max-old-space-size=128" if LIGHT else "")
# the encode: preset, quality, output height (0 = keep the frame height) and threads
ENCODE_PRESET = _s("ENCODE_PRESET", "medium" if LIGHT else "slow")
ENCODE_CRF = _i("ENCODE_CRF", 20 if LIGHT else 18)
ENCODE_HEIGHT = _i("ENCODE_HEIGHT", 1280 if LIGHT else 0)
ENCODE_THREADS = _i("ENCODE_THREADS", 1 if LIGHT else 0)
# render at a fraction of 1080x1920 (the kit accepts ?res=); 0.65 is a good speed/quality trade
RENDER_RES = _f("RENDER_RES", 0.5 if TEST_MODE else 1.0)
LEAD = _f("LEAD_SECONDS", 0.12)
GAP = _f("LINE_GAP_SECONDS", 0.30)
TAIL = _f("TAIL_SECONDS", 0.60)
WORDS_PER_SECOND = _f("WORDS_PER_SECOND", 1.35)
MAX_VIDEO_MB = _f("MAX_VIDEO_MB", 48.0)
KEEP_FRAMES = _s("KEEP_FRAMES", "0") in ("1", "true", "yes")
DRY_RUN = _s("DRY_RUN", "0") in ("1", "true", "yes")
# local testing only: lets any Telegram user talk to the bot. Never set this on a server.
LOCAL_TEST_ALLOW_ANY = _s("LOCAL_TEST_ALLOW_ANY", "0") in ("1", "true", "yes")
SFX_DIR = Path(_s("SFX_DIR", str(ROOT / "sfx"))).resolve()
SAMPLE_DIR = Path(_s("SAMPLE_DIR", str(ROOT / "samples"))).resolve()


def problems():
    """Return the reasons the bot must not start, in plain words."""
    out = []
    if not TOKEN:
        out.append("TELEGRAM_BOT_TOKEN is empty. Put the token from @BotFather in .env.")
    # the bot is open by default now; the caps in limits.py keep the box fair
    if not DAILY_CAP or DAILY_CAP < 1:
        out.append("DAILY_CAP must be at least 1.")
    if not (KIT_DIR / "scripts" / "new.py").exists():
        out.append("KIT_DIR does not look like the maven-3d-v2 kit: %s" % KIT_DIR)
    return out
