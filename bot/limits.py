"""Fairness instead of a closed door: caps that keep a small box usable for everyone.

The owner is exempt so he can always test. Counters live in the queue database, so a
restart does not hand anybody a fresh allowance.
"""
from . import config, points, store, style

SECONDS_PER_FRAME = 5.0   # measured on this box at 1080x1920, SwiftShader


def _film_minutes(seconds):
    return max(1, int(round(seconds * config.RENDER_FPS * SECONDS_PER_FRAME / 60.0)))


def _wait_text(films_ahead, seconds=30):
    minutes = films_ahead * _film_minutes(seconds)
    if minutes < 60:
        return "%d دقيقة" % minutes
    hours, rest = divmod(minutes, 60)
    return "%d ساعة و%d دقيقة" % (hours, rest) if rest else "%d ساعة" % hours


def check(chat, user_id, seconds=30):
    """(ok, message). A refusal is a sentence he can act on, in MSA."""
    if points.is_owner(user_id):
        return True, ""
    active = store.active_for(chat)
    if active:
        return False, style.refusal_busy(active["idea"])
    used = store.user_day_count(user_id)
    if used >= config.DAILY_CAP:
        return False, style.refusal_daily(config.DAILY_CAP)
    queued = store.queued_count()
    if queued >= config.QUEUE_CAP:
        return False, style.refusal_queue(queued, _wait_text(queued + 1, seconds))
    return True, ""


def note(chat, user_id):
    """Count the film against today's allowance, once it is actually queued."""
    if not points.is_owner(user_id):
        store.note_user_job(user_id)
