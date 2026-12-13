# The bot renders 3D frames locally: it needs Node, headless Chromium and ffmpeg
# inside the image, not just Python. One image, runs anywhere Docker runs.
FROM node:20-bookworm-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DEBIAN_FRONTEND=noninteractive \
    KIT_DIR=/opt/maven-3d-v2

# ffmpeg for the mix and the encode; the Noto fonts are what draw the Arabic
# captions and emoji, and Chromium needs its own shared libraries
RUN apt-get update && apt-get install -y --no-install-recommends \
      python3 python3-venv python3-pip \
      ffmpeg ca-certificates curl \
      fonts-noto-core fonts-noto-color-emoji fonts-noto-extra \
    && rm -rf /var/lib/apt/lists/*

# the 3D kit, with its own node modules and the browser it renders in
COPY kit/ /opt/maven-3d-v2/
RUN cd /opt/maven-3d-v2 && npm install --omit=dev \
    && npx playwright install --with-deps chromium

WORKDIR /app
COPY requirements.txt ./
RUN python3 -m venv /app/.venv && /app/.venv/bin/pip install -r requirements.txt

COPY . .
RUN mkdir -p /app/data /app/logs

# the database and the films live here, so mount a volume on /app/data
ENV DB_PATH=/app/data/jobs.sqlite3 \
    WORK_DIR=/app/data/projects

# no inbound port: the bot is pure long polling
CMD ["/app/.venv/bin/python", "run.py"]
