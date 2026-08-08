"""XP, levels, streaks, achievements and unlockable themes.

All the "why come back" logic lives here so the API stays thin. Functions read and
write the users / user_solved / user_achievements tables via the db module.
"""
from datetime import date, datetime, timedelta

from . import content, db

# XP awards
XP_QUIZ = 10
XP_CHALLENGE = 40
XP_TOPIC_COMPLETE = 50
XP_DAILY_BONUS = 15

# Level titles by tier (index = level // 5, capped at last).
TITLES = [
    "Novice", "Apprentice", "Coder", "Class Builder", "OOP Adept",
    "Polymorph", "Template Mage", "C++ Wizard", "Grandmaster",
]

# Cosmetic dashboard themes unlocked by level.
THEMES = [
    {"key": "nebula", "name": "Nebula", "unlock_level": 1, "accent": "#6be3d0", "accent2": "#8b9cff"},
    {"key": "ember", "name": "Ember", "unlock_level": 3, "accent": "#f2b34b", "accent2": "#ff6b6b"},
    {"key": "aurora", "name": "Aurora", "unlock_level": 6, "accent": "#7CFFB2", "accent2": "#59c0ff"},
    {"key": "voidcore", "name": "Void Core", "unlock_level": 10, "accent": "#ff8bd0", "accent2": "#b388ff"},
]

ACHIEVEMENTS = [
    {"key": "first_steps", "name": "First Steps", "icon": "🌱", "desc": "Solve your first item."},
    {"key": "quiz_5", "name": "Quick Study", "icon": "🧠", "desc": "Answer 5 quiz questions correctly."},
    {"key": "code_runner", "name": "Code Runner", "icon": "⚡", "desc": "Pass your first coding challenge."},
    {"key": "encapsulator", "name": "Encapsulator", "icon": "🔒", "desc": "Complete the Classes & Objects topic."},
    {"key": "polymorph", "name": "Polymorph", "icon": "✦", "desc": "Complete the Polymorphism topic."},
    {"key": "streak_3", "name": "Warming Up", "icon": "🔥", "desc": "Reach a 3-day streak."},
    {"key": "streak_7", "name": "On Fire", "icon": "🔥🔥", "desc": "Reach a 7-day streak."},
    {"key": "level_5", "name": "Rising Star", "icon": "⭐", "desc": "Reach level 5."},
    {"key": "half_way", "name": "Halfway There", "icon": "🌗", "desc": "Solve half of all items."},
    {"key": "completionist", "name": "Completionist", "icon": "🏆", "desc": "Solve every item in the galaxy."},
]
ACHIEVEMENT_BY_KEY = {a["key"]: a for a in ACHIEVEMENTS}


def level_for_xp(xp: int) -> int:
    """Smoothly rising curve: each level n needs 100*n more XP than the last."""
    level, need, acc = 1, 100, 0
    while xp >= acc + need:
        acc += need
        level += 1
        need = 100 * level
    return level


def level_bounds(xp: int):
    """Return (level, xp_into_level, xp_needed_for_next)."""
    level, need, acc = 1, 100, 0
    while xp >= acc + need:
        acc += need
        level += 1
        need = 100 * level
    return level, xp - acc, need


def title_for_level(level: int) -> str:
    return TITLES[min(level // 5, len(TITLES) - 1)]


def unlocked_themes(level: int):
    return [t for t in THEMES if t["unlock_level"] <= level]
def _count_solved(user_id: int) -> int:
    row = db.query("SELECT COUNT(*) AS n FROM user_solved WHERE user_id=?", (user_id,), one=True)
    return row["n"] if row else 0


def _count_solved_kind(user_id: int, kind: str) -> int:
    row = db.query("SELECT COUNT(*) AS n FROM user_solved WHERE user_id=? AND kind=?",
                   (user_id, kind), one=True)
    return row["n"] if row else 0


def _topic_completed(user_id: int, topic_id: str) -> bool:
    topic = content.TOPIC_BY_ID.get(topic_id)
    if not topic:
        return False
    row = db.query("SELECT COUNT(*) AS n FROM user_solved WHERE user_id=? AND topic_id=?",
                   (user_id, topic_id), one=True)
    return (row["n"] if row else 0) >= topic["item_count"]


def _award(user_id: int, key: str, unlocked: list):
    """Insert an achievement if new; append its metadata to `unlocked`."""
    cur = db.execute(
        "INSERT INTO user_achievements (user_id, achievement_key) VALUES (?, ?) "
        "ON CONFLICT DO NOTHING",
        (user_id, key))
    if cur.rowcount:
        unlocked.append(ACHIEVEMENT_BY_KEY[key])


def _check_achievements(user_id: int, topic_id: str | None, level: int, streak: int) -> list:
    unlocked = []
    solved = _count_solved(user_id)
    if solved >= 1:
        _award(user_id, "first_steps", unlocked)
    if _count_solved_kind(user_id, "quiz") >= 5:
        _award(user_id, "quiz_5", unlocked)
    if _count_solved_kind(user_id, "challenge") >= 1:
        _award(user_id, "code_runner", unlocked)
    if topic_id == "classes" and _topic_completed(user_id, "classes"):
        _award(user_id, "encapsulator", unlocked)
    if topic_id == "polymorphism" and _topic_completed(user_id, "polymorphism"):
        _award(user_id, "polymorph", unlocked)
    if streak >= 3:
        _award(user_id, "streak_3", unlocked)
    if streak >= 7:
        _award(user_id, "streak_7", unlocked)
    if level >= 5:
        _award(user_id, "level_5", unlocked)
    if content.TOTAL_ITEMS and solved >= content.TOTAL_ITEMS / 2:
        _award(user_id, "half_way", unlocked)
    if solved >= content.TOTAL_ITEMS:
        _award(user_id, "completionist", unlocked)
    return unlocked


def touch_streak(user_id: int) -> tuple[int, bool]:
    """Update the daily streak on activity. Returns (streak, awarded_daily_bonus)."""
    row = db.query("SELECT streak, longest_streak, last_active FROM users WHERE id=?",
                   (user_id,), one=True)
    today = date.today()
    last = None
    if row["last_active"]:
        try:
            # Stored as TEXT on both backends. str()[:10] keeps this working even
            # if a driver hands back a date object, or a longer timestamp string.
            last = datetime.strptime(str(row["last_active"])[:10], "%Y-%m-%d").date()
        except ValueError:
            last = None
    if last == today:
        return row["streak"], False  # already counted today
    streak = row["streak"] + 1 if last == today - timedelta(days=1) else 1
    longest = max(row["longest_streak"], streak)
    db.execute("UPDATE users SET streak=?, longest_streak=?, last_active=? WHERE id=?",
               (streak, longest, today.isoformat(), user_id))
    return streak, True


def record_solved(user_id: int, item_key: str, kind: str, topic_id: str) -> dict:
    """Record a correct answer / passed challenge, award XP + achievements, update level.

    Returns a summary the frontend uses to fire animations.
    """
    base_xp = XP_QUIZ if kind == "quiz" else XP_CHALLENGE
    cur = db.execute(
        "INSERT INTO user_solved (user_id, item_key, kind, topic_id) VALUES (?,?,?,?) "
        "ON CONFLICT DO NOTHING",
        (user_id, item_key, kind, topic_id))
    first_time = bool(cur.rowcount)

    streak, daily_bonus = touch_streak(user_id)
    gained = 0
    events = []
    if first_time:
        gained += base_xp
        events.append(f"+{base_xp} XP")
    if daily_bonus:
        gained += XP_DAILY_BONUS
        events.append(f"+{XP_DAILY_BONUS} daily bonus")

    topic_just_done = False
    if first_time and _topic_completed(user_id, topic_id):
        # Award the topic-complete bonus once, tracked via a sentinel solved row.
        sentinel = f"__topic_complete__:{topic_id}"
        c2 = db.execute(
            "INSERT INTO user_solved (user_id, item_key, kind, topic_id) VALUES (?,?,?,?) "
            "ON CONFLICT DO NOTHING",
            (user_id, sentinel, "bonus", topic_id))
        if c2.rowcount:
            gained += XP_TOPIC_COMPLETE
            events.append(f"+{XP_TOPIC_COMPLETE} topic complete")
            topic_just_done = True
            db.execute(
                "INSERT INTO user_progress (user_id, topic_id, completed, updated_at) "
                "VALUES (?,?,1,?) "
                "ON CONFLICT(user_id, topic_id) DO UPDATE SET completed=1, updated_at=?",
                (user_id, topic_id, db.now_text(), db.now_text()))

    urow = db.query("SELECT xp, level, coins FROM users WHERE id=?", (user_id,), one=True)
    old_level = urow["level"]
    new_xp = urow["xp"] + gained
    new_level = level_for_xp(new_xp)
    new_coins = urow["coins"] + gained // 5  # coins trickle in with XP
    theme_unlocked = None
    if new_level > old_level:
        for t in THEMES:
            if t["unlock_level"] == new_level:
                theme_unlocked = t
    db.execute("UPDATE users SET xp=?, level=?, coins=? WHERE id=?",
               (new_xp, new_level, new_coins, user_id))

    achievements = _check_achievements(user_id, topic_id, new_level, streak)

    return {
        "first_time": first_time,
        "xp_gained": gained,
        "events": events,
        "xp": new_xp,
        "level": new_level,
        "leveled_up": new_level > old_level,
        "streak": streak,
        "topic_completed": topic_just_done,
        "theme_unlocked": theme_unlocked,
        "new_achievements": achievements,
    }

