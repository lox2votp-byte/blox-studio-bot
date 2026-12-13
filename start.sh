#!/bin/sh
# One line to start the bot anywhere: the supervisor runs it and restarts it.
#   ./start.sh            (plain box, VPS, Railway start command, FadeHost, Docker CMD)
cd "$(dirname "$0")" || exit 1
if [ -x ./.venv/bin/python ]; then
  exec ./.venv/bin/python run.py
fi
exec python3 run.py
