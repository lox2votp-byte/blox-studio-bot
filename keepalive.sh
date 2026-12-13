#!/bin/sh
# Sandbox helper only: this box drops background processes, so this is what we keep
# re-launching. On a real host use ./start.sh, the systemd unit or the Dockerfile.
cd /downloads/telegram-3d-bot || exit 1
exec ./.venv/bin/python run.py
