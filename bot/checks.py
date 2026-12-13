"""Measure the finished film: duration, size, mean luma per frame, black gaps.

The house rules for these reels: no frame below mean luma 30 and no black gap
longer than 0.3 s. A film that breaks them is not delivered.
"""
import re
import subprocess
from pathlib import Path

MIN_LUMA = 30.0
MAX_BLACK = 0.3


def _stderr(args):
    return subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", *[str(a) for a in args]],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    ).stderr


def probe(path):
    out = _stderr(["-i", path])
    dur = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", out)
    size = re.search(r"Video:.*?(\d{2,5})x(\d{2,5})", out)
    seconds = None
    if dur:
        seconds = int(dur.group(1)) * 3600 + int(dur.group(2)) * 60 + float(dur.group(3))
    return {
        "seconds": seconds,
        "width": int(size.group(1)) if size else None,
        "height": int(size.group(2)) if size else None,
        "mb": round(Path(path).stat().st_size / (1024 * 1024), 2) if Path(path).exists() else None,
    }


def luma_and_black(path):
    out = _stderr(
        [
            "-i", path,
            "-vf", "scale=136:240,signalstats,metadata=print:key=lavfi.signalstats.YAVG,"
                   "blackdetect=d=%s:pix_th=0.10" % MAX_BLACK,
            "-an", "-f", "null", "-",
        ]
    )
    values = [float(v) for v in re.findall(r"lavfi\.signalstats\.YAVG=([\d.]+)", out)]
    gaps = re.findall(r"black_start:([\d.]+)\s+black_end:([\d.]+)", out)
    return {
        "frames": len(values),
        "min_luma": round(min(values), 2) if values else None,
        "below": sum(1 for v in values if v < MIN_LUMA),
        "black_gaps": [[round(float(a), 2), round(float(b), 2)] for a, b in gaps],
    }


def verify(path):
    info = probe(path)
    luma = luma_and_black(path)
    info.update(luma)
    info["ok"] = bool(
        info.get("frames")
        and info.get("min_luma") is not None
        and info["min_luma"] >= MIN_LUMA
        and not info["black_gaps"]
    )
    return info


def shrink(src, dst, max_mb):
    """Telegram refuses bot uploads over 50 MB; re-encode smaller instead of failing."""
    subprocess.run(
        [
            "ffmpeg", "-v", "error", "-y", "-i", str(src),
            "-vf", "scale=720:1280:flags=lanczos", "-c:v", "libx264", "-crf", "26",
            "-preset", "medium", "-c:a", "aac", "-b:a", "128k",
            "-movflags", "+faststart", str(dst),
        ],
        check=True,
    )
    return dst
