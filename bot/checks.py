"""Measure the finished film: duration, size, mean luma per frame, black gaps.

The house rules for these reels: no frame below mean luma 30 and no black gap
longer than 0.3 s. A film that breaks them is not delivered.
"""
import re
import subprocess
from pathlib import Path

MIN_LUMA = 30.0
MAX_BLACK = 0.3
# motion: mean absolute luma difference between consecutive samples, 0-255 scale. The
# floors below were measured at 20 samples a second: a film that is a set of held pictures
# scores 0.81 over the whole film and 0.62 in its stillest shot, a film where the camera
# and the figure move scores 3.02 and 2.05. The metric is defined at that rate and at no
# other: at 60 samples a second three frames pass between samples, every difference is
# about a third of what it is at 20, and a floor of 1.6 would fail every 60 fps film by
# construction. So the sampler is pinned to MOTION_FPS whatever the film's own rate is.
MOTION_FPS = 20
MIN_MOTION = 1.6
MIN_SHOT_MOTION = 1.2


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


MIN_SPREAD = 8.0


def _samples(path, chain):
    """One ffmpeg pass, as [(pts_time, {YAVG, YMIN, YMAX})] at the pinned rate."""
    out = _stderr(["-i", path, "-vf", chain, "-an", "-f", "null", "-"])
    samples = []
    for block in re.split(r"(?=frame:\d+\s+pts:)", out):
        head = re.match(r"frame:\d+\s+pts:-?\d+\s+pts_time:(-?[\d.]+)", block)
        if not head:
            continue
        values = {}
        for key in ("YAVG", "YMIN", "YMAX"):
            found = re.search(r"lavfi\.signalstats\.%s=([\d.]+)" % key, block)
            if found:
                values[key] = float(found.group(1))
        samples.append((float(head.group(1)), values))
    return samples


def motion(path, fps=None, shots=None):
    """How much the picture changes from one sample to the next, at a fixed 20 a second.

    tblend difference turns each sample into |sample - previous|; signalstats reports its
    mean luma. The film is resampled to MOTION_FPS first, so the number means the same
    thing whether the film itself runs at 20, 30 or 60 fps: the floors were calibrated at
    20, and sampling a 60 fps film at 60 made every real film score about a third of its
    true motion and fail a floor it never should have met. `fps` is only recorded, never
    used to pick the sampling rate.

    The raw difference also shrinks with the picture's contrast, because it is a
    difference of luma: a dark close-up that moves scores lower than the same movement in
    daylight, and the gate cannot tell that apart from a shot where nothing moves. So each
    difference is paired with the luma and the luma range of the frame it came from, and
    the same difference is also reported normalised to a full 0-255 spread. Normalising a
    frame to a fixed mean and spread multiplies its differences by 255/spread (the mean
    cancels out of a difference), so the normalised number is what the movement would score
    at full contrast. Both are recorded; the floors below apply to the raw number only,
    until a film has been read with both side by side.
    """
    step = max(1, int(MOTION_FPS))
    rate = "fps=%d,scale=136:240" % step
    differenced = _samples(path, rate + ",tblend=all_mode=difference,signalstats,metadata=print")
    source = _samples(path, rate + ",signalstats,metadata=print")
    frame_stats = {round(t, 2): d for t, d in source}
    series = []
    for t, values in differenced:
        raw = values.get("YAVG")
        if raw is None:
            continue
        frame = frame_stats.get(round(t, 2)) or {}
        low, high = frame.get("YMIN"), frame.get("YMAX")
        spread = (high - low) if (low is not None and high is not None) else 255.0
        series.append((t, raw, raw * 255.0 / max(spread, MIN_SPREAD), frame.get("YAVG")))
    values = [raw for _, raw, _, _ in series]
    norms = [norm for _, _, norm, _ in series]
    lumas = [d["YAVG"] for _, d in source if "YAVG" in d]
    info = {
        "motion_fps": step,
        "film_fps": int(fps) if fps else None,
        "motion_frames": len(values),
        "motion": round(sum(values) / len(values), 2) if values else None,
        "motion_min": round(min(values), 2) if values else None,
        "motion_norm": round(sum(norms) / len(norms), 2) if norms else None,
        "motion_norm_min": round(min(norms), 2) if norms else None,
        "luma": round(sum(lumas) / len(lumas), 1) if lumas else None,
    }
    per_shot = []
    for i, span in enumerate(shots or []):
        try:
            a, b = float(span[0]), float(span[1])
        except Exception:
            continue
        inside = [(raw, norm) for t, raw, norm, _ in series if a <= t < b]
        shot_lumas = [d["YAVG"] for t, d in source if a <= t < b and "YAVG" in d]
        per_shot.append({
            "shot": i + 1,
            "start": round(a, 2),
            "end": round(b, 2),
            "motion": round(sum(r for r, _ in inside) / len(inside), 2) if inside else None,
            "motion_min": round(min(r for r, _ in inside), 2) if inside else None,
            "motion_norm": round(sum(n for _, n in inside) / len(inside), 2) if inside else None,
            "luma": round(sum(shot_lumas) / len(shot_lumas), 1) if shot_lumas else None,
        })
    info["shots"] = per_shot
    weak = [s for s in per_shot if s["motion"] is not None and s["motion"] < MIN_SHOT_MOTION]
    info["still_shots"] = [s["shot"] for s in weak]
    return info


def verify(path, fps=None, shots=None):
    info = probe(path)
    luma = luma_and_black(path)
    info.update(luma)
    info.update(motion(path, fps=fps, shots=shots))
    info["ok_luma"] = bool(
        info.get("frames")
        and info.get("min_luma") is not None
        and info["min_luma"] >= MIN_LUMA
        and not info["black_gaps"]
    )
    info["ok_motion"] = bool(
        info.get("motion") is not None
        and info["motion"] >= MIN_MOTION
        and not info.get("still_shots")
    )
    info["ok"] = info["ok_luma"] and info["ok_motion"]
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
