"""Points: the economy that keeps a small box fair and makes the cost visible.

Every number lives in config, so he can tune the economy without touching code.
Balances are stored per user id on disk, so a restart never resets anyone.
"""
import datetime
import time

from . import config, store, style

DAY = "%Y-%m-%d"


def word(n):
    """Arabic counting for محاولة: 1 محاولة, 2 محاولتان, 3-10 محاولات, 11+ محاولة."""
    n = int(n)
    if n == 1:
        return "محاولة واحدة"
    if n == 2:
        return "محاولتان"
    if 3 <= n <= 10:
        return "%d محاولات" % n
    return "%d محاولة" % n


def cost_for(seconds):
    """The price of a film, by its length, from the configured table."""
    table = config.POINTS_COST_TABLE
    if not table:
        return 1
    best = min(table, key=lambda k: abs(int(k) - int(seconds)))
    return int(table[best])


def _today():
    return datetime.date.today().strftime(DAY)


def balance(user_id):
    return store.points_balance(user_id)


def is_owner(user_id):
    return str(user_id) in config.OWNER_IDS


def grant_if_due(user_id):
    """The daily grant, once a day, at the first thing the user does that day."""
    if is_owner(user_id):
        return 0
    row = store.points_row(user_id)
    today = _today()
    if row and row["last_grant"] == today:
        return 0
    store.points_add(user_id, config.POINTS_DAILY_GRANT, grant_day=today)
    return config.POINTS_DAILY_GRANT


def next_grant_text():
    tomorrow = datetime.date.today() + datetime.timedelta(days=1)
    return "غداً (%s)" % tomorrow.strftime(DAY)


def can_afford(user_id, seconds):
    """(ok, message). The refusal says the exact shortfall and when the grant lands."""
    if is_owner(user_id):
        return True, ""
    cost = cost_for(seconds)
    have = balance(user_id)
    if have >= cost:
        return True, ""
    return False, style.refusal_points(word(cost), word(have), word(cost - have), next_grant_text())


def charge(user_id, seconds):
    if is_owner(user_id):
        return 0
    return store.points_spend(user_id, cost_for(seconds))


def refund(job, reason=""):
    """Give back what a failed film cost him. Once per job, and never for the owner."""
    def field(name, default=None):
        try:
            value = job[name]
        except Exception:
            value = default
        return value if value is not None else default

    try:
        job_id = int(field("id"))
    except Exception:
        return 0
    if store.get_setting("refunded_%d" % job_id):
        return 0
    # a site film has no chat and no Telegram user: the account is the payer
    who = field("user_id") or field("chat_id") or field("web_account")
    if not who or is_owner(who):
        return 0
    try:
        cost = cost_for(int(field("seconds") or 0))
    except Exception:
        cost = 0
    if cost <= 0:
        return 0
    try:
        who = int(who)
    except (TypeError, ValueError):
        who = str(who)          # a site account id like w-1a2b3c4d
    store.points_add(who, cost)
    store.set_setting("refunded_%d" % job_id, str(time.time()))
    return cost


def invite_bonus(new_user_id, inviter_id):
    """A new user joining through someone's link pays that someone once."""
    if not inviter_id or str(inviter_id) == str(new_user_id):
        return 0
    if store.points_row(new_user_id) is not None:
        return 0           # not new: no bonus, no loop
    store.points_add(inviter_id, config.POINTS_INVITE_BONUS)
    store.points_set_inviter(new_user_id, inviter_id)
    return config.POINTS_INVITE_BONUS


def balance_line(user_id):
    if is_owner(user_id):
        return style.balance_line("غير محدود")
    return style.balance_line(word(balance(user_id)))
