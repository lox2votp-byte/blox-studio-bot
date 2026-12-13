"""The status line the user sees while a film renders: a bar, the stage, the time left."""

from . import style

BAR_CELLS = 10
FILLED = "▰"
EMPTY = "▱"


def bar(percent):
    percent = max(0, min(100, int(percent or 0)))
    filled = int(round(percent / 100.0 * BAR_CELLS))
    filled = max(0, min(BAR_CELLS, filled))
    return FILLED * filled + EMPTY * (BAR_CELLS - filled)


def _plural(n, one, two, few, many):
    """Arabic counting: 1, 2, 3-10 and 11+ each take a different word."""
    if n == 1:
        return one
    if n == 2:
        return two
    if 3 <= n <= 10:
        return "%d %s" % (n, few)
    return "%d %s" % (n, many)


def minutes_text(n):
    return _plural(n, "دقيقة", "دقيقتان", "دقائق", "دقيقة")


def hours_text(n):
    return _plural(n, "ساعة", "ساعتان", "ساعات", "ساعة")


def human_eta(seconds):
    if seconds is None:
        return None
    seconds = int(max(0, seconds))
    if seconds < 45:
        return None
    minutes = int(round(seconds / 60.0))
    if minutes < 60:
        return minutes_text(minutes)
    hours, rest = divmod(minutes, 60)
    if rest == 0:
        return hours_text(hours)
    return "%s و%s" % (hours_text(hours), minutes_text(rest))


def progress_text(state):
    """state: {percent, stage, eta} -> the whole message body."""
    percent = max(0, min(100, int(state.get("percent") or 0)))
    stage = (state.get("stage") or "").strip() or "التجهيز"
    if percent >= 100:
        return style.progress(100, "التركيب", None)
    eta = human_eta(state.get("eta"))
    if not eta and state.get("eta") is not None:
        eta = "أقل من دقيقة"
    return style.progress(percent, stage, eta)
