#!/usr/bin/env bash
# Install the bot on Ubuntu 22.04/24.04 arm64 (Oracle Cloud Always Free A1 works).
# Run as a user with sudo:  bash install.sh
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/tg3d-bot}"
KIT_DIR="${KIT_DIR:-/opt/maven-3d-v2}"
SRC_DIR="$(cd "$(dirname "$0")" && pwd)"

echo "== architecture: $(uname -m)  (aarch64 or x86_64 both work)"
if [ "$(uname -m)" != "aarch64" ] && [ "$(uname -m)" != "x86_64" ]; then
  echo "this script expects a 64-bit ARM or x86 Linux box"; exit 1
fi

echo "== apt packages"
sudo apt-get update
sudo apt-get install -y python3 python3-venv python3-pip ffmpeg xvfb curl unzip \
  fonts-noto-core fonts-noto-color-emoji \
  libnss3 libatk1.0-0 libatk-bridge2.0-0 libcups2 libdrm2 libxkbcommon0 \
  libxcomposite1 libxdamage1 libxfixes3 libxrandr2 libgbm1 libasound2t64 \
  || sudo apt-get install -y libasound2

echo "== node 22"
if ! command -v node >/dev/null || [ "$(node -v | cut -c2-3)" -lt 20 ]; then
  curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash -
  sudo apt-get install -y nodejs
fi
node -v

echo "== the kit"
if [ ! -d "$KIT_DIR" ]; then
  sudo mkdir -p "$(dirname "$KIT_DIR")"
  sudo unzip -q "$SRC_DIR/maven-3d-v2.zip" -d "$(dirname "$KIT_DIR")"
fi
sudo chown -R "$USER":"$USER" "$KIT_DIR"
cd "$KIT_DIR"
npm ci --no-audit --no-fund
npx playwright install --with-deps chromium

echo "== the bot"
sudo mkdir -p "$APP_DIR"
sudo chown -R "$USER":"$USER" "$APP_DIR"
rsync -a --exclude projects --exclude .venv --exclude jobs.sqlite3 "$SRC_DIR"/ "$APP_DIR"/
cd "$APP_DIR"
python3 -m venv .venv
./.venv/bin/pip install --upgrade pip
./.venv/bin/pip install -r requirements.txt
[ -f .env ] || cp .env.example .env
mkdir -p projects logs

echo "== linux chromium patch for the kit (idempotent)"
KIT_DIR="$KIT_DIR" ./.venv/bin/python - <<'PY'
import os, sys, pathlib
sys.path.insert(0, os.getcwd())
from bot import kit
kd = pathlib.Path(os.environ["KIT_DIR"])
for f in (kit.patch_render, kit.patch_core, kit.patch_build):
    print(f.__name__, "patched" if f(kd) else "already patched")
PY

echo "== service user"
id -u tg3d >/dev/null 2>&1 || sudo useradd -r -m -d /home/tg3d -s /bin/bash tg3d
sudo chown -R tg3d:tg3d "$APP_DIR" "$KIT_DIR"

echo "== systemd"
sudo cp systemd/telegram-3d-bot.service /etc/systemd/system/
sudo sed -i "s#WorkingDirectory=.*#WorkingDirectory=$APP_DIR#;s#EnvironmentFile=.*#EnvironmentFile=$APP_DIR/.env#;s#ExecStart=.*#ExecStart=$APP_DIR/.venv/bin/python $APP_DIR/run.py#" /etc/systemd/system/telegram-3d-bot.service
sudo systemctl daemon-reload
sudo systemctl enable telegram-3d-bot

cat <<TXT

Installed. Last step: put the token in $APP_DIR/.env

  sudo nano $APP_DIR/.env
  # TELEGRAM_BOT_TOKEN=...      (from @BotFather)
  # ALLOWED_USER_IDS=...        (your numeric id)
  # GEMINI_API_KEY=...          (only for the Orus voice)

Then:  sudo systemctl start telegram-3d-bot && tail -f $APP_DIR/logs/supervisor.log

The service runs run.py, the supervisor: it restarts the bot if it stops.
TXT
