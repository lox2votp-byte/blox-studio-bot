# Deploying the bot

Everything a host needs. The bot is a Python Telegram bot that renders 3D shorts
locally with the maven-3d-v2 kit, so the host must be a real machine or container
with Node, Chromium and ffmpeg. It does not call a video API.

## 1. What the host needs

- **Python 3.10 or newer** (built and tested on 3.10.12). `python3 -m venv` must work.
- **Node 18 or newer + npm**: the kit's renderer is `node scripts/render.mjs`.
- **ffmpeg** (mix and encode), **Chromium for Playwright**, and the **Noto fonts**
  that draw the Arabic captions and emoji. Missing fonts render empty boxes.
- **RAM: 2 GB.** Measured peak of one render: 1288 MB (Node + headless Chromium on
  SwiftShader, CPU rendering). ffmpeg peaks at 463 MB, so 2 GB is the real floor.
- **CPU: 2 vCPU recommended.** One full core is the minimum; renders are CPU bound.
- **Disk: 3 GB free.** One job peaks near 230 MB of frames plus a ~40 MB film.

A 256 MB / 0.25 vCPU free tier cannot run it: the render alone needs ~1.3 GB and a
whole core. Free tiers that hibernate or cap CPU will drop the render mid-film.

## 2. Install on a plain Linux box

```sh
sudo apt-get update
sudo apt-get install -y python3 python3-venv python3-pip ffmpeg nodejs npm \
  fonts-noto-core fonts-noto-color-emoji ca-certificates curl git
```

```sh
# the bot
sudo mkdir -p /opt/tg3d-bot && sudo chown "$USER" /opt/tg3d-bot
# unzip the project into /opt/tg3d-bot, then:
cd /opt/tg3d-bot
python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt

# the 3D kit, at the path KIT_DIR points to
sudo mkdir -p /opt/maven-3d-v2 && sudo chown "$USER" /opt/maven-3d-v2
# unzip the kit into /opt/maven-3d-v2, then:
cd /opt/maven-3d-v2 && npm install --omit=dev && npx playwright install --with-deps chromium

# configuration, then put the secrets in it
cd /opt/tg3d-bot && cp .env.example .env && chmod 600 .env
```

Start it:

```sh
cd /opt/tg3d-bot && ./start.sh
```

`start.sh` runs `run.py`, the supervisor: it starts the bot as a child, restarts it
on any exit (2 s, 5 s, 15 s, 30 s, 60 s backoff), restarts it if it stops beating,
and pauses 3 minutes after 6 fast crashes in a row so a crash loop cannot hammer
Telegram. Every restart is one line in `logs/supervisor.log` with the exit code.

Keep it running after logout:

```sh
# systemd (VPS)
sudo cp systemd/telegram-3d-bot.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now telegram-3d-bot
```

```sh
# Docker (anywhere with Docker; restart: unless-stopped covers crash and reboot)
docker compose up -d --build
```

Both wrap the same supervisor. On Railway, Fly.io, Render, FadeHost or similar, the
start command is `./start.sh` (or `python3 run.py`), and the process must not be
expected to listen on a port.

## 3. Environment variables

Secrets are marked. Never commit them and never paste them in a chat; they come from
the vault. Everything else has a working default in `bot/config.py`.

| Variable | What it does | Secret |
| --- | --- | --- |
| `TELEGRAM_BOT_TOKEN` | the bot's token from @BotFather; without it nothing starts | **yes** |
| `GEMINI_API_KEY` | Google AI Studio key for the Orus voice (TTS) | **yes** |
| `OPENROUTER_API_KEY` | optional: fresh narration, titles and ideas from a free model; no key means the built-in pool | **yes** |
| `OWNER_ID` | the admin's numeric Telegram id, comma separated for more than one; owns «إنشاء كود» and the cap exemptions | no |
| `ALLOWED_USER_IDS` | whitelist of ids; empty means open to everyone | no |
| `OWNER_CONTACT` | text shown on «شراء محاولات» so buyers know who to pay | no |
| `KIT_DIR` | where the 3D kit lives (default `/opt/maven-3d-v2`) | no |
| `WORK_DIR` | where job folders go (default `<project>/projects`) | no |
| `DB_PATH` | the SQLite file (default `<project>/jobs.sqlite3`) | no |
| `CONTENT_DIR` | ideas folder (default `<project>/content`) | no |
| `WELCOME_IMAGE` | the photo sent with the first /start (default `assets/welcome.jpg`) | no |
| `TTS_ENGINE` | `gemini` (Orus) or `edge` (free fallback, no key) | no |
| `TTS_MODEL`, `TTS_VOICE` | voice model and voice name (default `gemini-3.8-flash-tts`, `Orus`) | no |
| `TTS_TIMEOUT_SECONDS` | hard timeout per spoken line (default 45) | no |
| `EDGE_VOICE`, `EDGE_RATE` | the free fallback voice and its rate | no |
| `LANG_CODE` | narration language (default `ar`) | no |
| `OPENROUTER_MODEL` | which model writes the text (default a free one) | no |
| `OPENROUTER_ALLOW_PAID` | `1` lets a paid model be used | no |
| `LLM_STORY` | `1` writes narration with the model, `0` uses the built-in lines | no |
| `RENDER_FPS` | frames per second of film (default 60; 30 halves the render time) | no |
| `RENDER_RES` | render scale (default 1.0) | no |
| `KEEP_FRAMES` | `1` keeps the JPEG frames after the film is sent (default `0`: deleted) | no |
| `WORDS_PER_SECOND` | how fast the narration is assumed to read, for timing | no |
| `MAX_VIDEO_MB` | refuse to send a film bigger than this (default 48) | no |
| `LEAD_SECONDS`, `LINE_GAP_SECONDS`, `TAIL_SECONDS` | silence before, between and after lines | no |
| `TEST_MODE`, `TEST_SECONDS`, `TEST_BEATS` | short cheap renders for testing (15 s, 4 lines) | no |
| `DRY_RUN`, `LOCAL_TEST_ALLOW_ANY` | test switches: skip the real render, skip the id checks | no |
| `POINTS_DAILY_GRANT` | free «محاولات» per day per user | no |
| `POINTS_INVITE_BONUS` | «محاولات» for the inviter when the invitee's first film lands | no |
| `POINTS_COST` | price by length, `seconds:attempts` pairs | no |
| `DAILY_CAP` | films per user per day | no |
| `QUEUE_CAP` | how many films may wait in the queue | no |
| `CHAT_MESSAGE_CAP` | bot messages kept in one private chat before old ones are dropped | no |
| `REQUIRE_GROUP` | `1` requires group membership before the bot works | no |
| `CODE_LEN`, `CODE_MINUTES`, `CODE_POINTS`, `CODE_WINNERS` | the frequent code: length, lifetime, value, how many can claim it | no |
| `CODE_INTERVAL_MIN`, `CODE_INTERVAL_MAX` | how often a frequent code is posted, in minutes | no |
| `CODE_DAILY_POINTS`, `CODE_DAILY_MINUTES` | the two daily codes' value and lifetime | no |
| `CODE_MORNING_HOUR`, `CODE_EVENING_HOUR` | the local hours the daily codes go out | no |
| `FREQ_CODE_DAILY_LIMIT` | how many frequent codes one user may claim per day | no |
| `PAID_CODE_POINTS`, `PAID_CODE_PRICE`, `PAID_CODE_MINUTES` | the codes the owner mints by hand | no |

The bot also stores the group chat id in its own database the first time it is added
to a group, so no env var is needed for that.

## 4. Where the data lives

- **Database:** `DB_PATH`, default `<project>/jobs.sqlite3` (about 80 KB). It holds the
  queue, the users' «محاولات» balances, the prefs and the code state.
- **Films and frames:** `WORK_DIR`, default `<project>/projects/job-NNNN-<idea>/`. Each
  job keeps `web/` (the story), `vo/` (voice), `check/` (stills), the frames while it
  renders, and the final `<job>.mp4`.
- **Heartbeat:** `<project>/heartbeat.json`, rewritten every 30 s; the supervisor and
  `python -m bot.health` use it to tell a live process from a wedged one.
- **Logs:** `<project>/logs/supervisor.log`; the bot itself logs to stdout.

All of it can live on a mounted volume: set `DB_PATH` and `WORK_DIR` to paths on that
volume (`docker-compose.yml` already maps both to `/app/data`). The frames are deleted
as soon as the film is sent unless `KEEP_FRAMES=1`, so the volume only grows by the
films it keeps.

## 4b. Render profiles (normal vs light)

`RENDER_PROFILE=light` swaps in a cheaper render for a small box. Measured on this
1-vCPU / 2 GB box, same project, same film:

| | normal | light |
| --- | --- | --- |
| peak RAM, render (node + Chromium) | 1273 MB | 604 MB |
| per frame at 1080x1920 | 7.4 s | 0.56 s (3D buffer at 0.35) |
| peak RAM, encode | 463 MB (1080p, slow, crf 18) | 221 MB (720p, medium, crf 20, 1 thread) |
| frame out | 1080x1920 | 1080x1920, film 720x1280 unless `ENCODE_HEIGHT=1920` |
| look | shadows, bloom, crisp 3D | no shadows, no bloom, softer 3D, captions still sharp |

What `light` changes: the 3D drawing buffer drops to `RENDER_SCALE` (0.35) and is scaled
up into the same 1080x1920 frame, MSAA and the half-float target are off, shadows and
bloom are off, Chromium runs `--single-process` with a 128 MB JS heap cap, and the
encode uses `medium`/crf 20 with one thread. Every knob is a separate env var if you
want to tune it.

The floor is about 600 MB: Chromium with SwiftShader alone needs 378 MB with
`--single-process` before the scene loads. A 512 MB host will be OOM-killed during the
render, so the realistic minimum is 768 MB, comfortable at 1 GB.

## 4c. Remote rendering (GitHub Actions)

`RENDER_MODE=remote` moves the frames off the bot's host. The bot keeps the chat, the
ideas, the voice, the points and the queue; a GitHub Actions runner draws the film.

The seam is one entry point, the same code the bot uses locally:
`python -m bot.render_once --mode stills|film ...` in `bot/render_once.py`. It calls
`kit.stills` and `pipeline.render_job`, then `deliver.send_result`, exactly as the worker
does, and has no polling loop and no access to the bot's database.

The hand-off, end to end:
1. The bot prepares the job locally (narration lines, voice, story, timing) and stops
   before any Chromium work. In remote mode it never renders stills or frames here.
2. It tars `web/`, `vo/`, `config.json`, `timing.json`, `shots.json`, `script.txt` and a
   `job.json`, sends the tarball to `RENDER_LOG_CHAT_ID` with the bot token, and takes
   the returned `file_id`.
3. It calls `workflow_dispatch` on `GITHUB_REPO` / `GITHUB_WORKFLOW` with
   `mode, job_id, file_id, chat_id, note_id, times, fps`, and sets the job to
   `status='remote'` (a restart never requeues it).
4. The runner checks out the repo, installs ffmpeg + the Noto fonts + the kit
   (`kit/maven-3d-v2`, `npm ci`, `npx playwright install chromium`), downloads the
   tarball with the bot token, renders, and sends the result to the chat itself.
5. The runner commits `state/job-<id>.json` to the `render-state` branch:
   `{"phase":"awaiting","note_id":..,"estimate":..,"frames":..,"times":[..],"lines":[..]}`
   or `{"phase":"done","video":..,"sheet":..,"meta":{..}}` or `{"phase":"failed","error":..}`.
6. The bot polls that file every `RENDER_POLL_SECONDS` for jobs in `status='remote'`,
   mirrors it into its SQLite (`set_awaiting`, `finish`), and sends the balance line.
   A job with no report after `RENDER_TIMEOUT_MIN` is marked failed.

What the runner needs, and the free-tier maths: a 20 s film at `RENDER_FPS=60` is 1200
frames, about 84-108 minutes on a 2-core runner, so roughly 17-22 films a month on the
2000 free minutes of a private repo. `RENDER_FPS=30` halves it (35-45 films), and a
public repo has no minute limit at all (the secrets stay in repo settings).

Repo layout the workflow assumes: this project at the root, the kit at
`kit/maven-3d-v2/`, and a `TELEGRAM_BOT_TOKEN` repo secret. The runner needs no Gemini
key: the voice is made on the bot's host before the hand-off.

## 5. Ports and inbound traffic

None. The bot is pure long polling: it calls out to `api.telegram.org`, and there is
no webhook, no inbound port, no domain and no TLS to set up. Do not configure a port
or a health check that expects an HTTP response; use the process being alive, or
`./.venv/bin/python -m bot.health` which exits 0 when the heartbeat is fresh and the
database opens.

## 6. After it starts, check these

```sh
./.venv/bin/python -m bot.health          # prints "healthy"
tail -f logs/supervisor.log               # the supervisor's own lines
```

Then in Telegram: `/start` on the bot answers with the welcome photo, the block and
the menu buttons, and a frequent code appears in the group within
`CODE_INTERVAL_MIN` minutes. Kill the bot process once to see the supervisor bring it
back: `logs/supervisor.log` shows `child exited: code ...` and `child started, pid ...`.
