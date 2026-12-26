"""Rebuild lifetime XP from scheduled answers, including synced and deleted cards."""

from datetime import date, datetime, timedelta
from hashlib import blake2s
from math import isqrt

# Each four-day block contains every kind. Each sixteen-day cycle contains
# all sixteen (kind, difficulty) pairs, independent of study activity.
TARGETS = {
    "new": (10, 15, 20, 25),
    "reviews": (20, 40, 60, 90),
    "practice": (15, 20, 25, 30),
    "minutes": (20, 30, 45, 60),
}
BONUSES = {
    "new": (20, 35, 50, 65),
    "reviews": (20, 45, 75, 120),
    "practice": (30, 45, 60, 75),
    "minutes": (40, 65, 105, 150),
}
POINTS = {"new": 3, "reviews": 2, "learning": 1, "relearning": 1}


def challenge(day):
    block, slot = divmod(day.toordinal(), 4)
    cycle, round_index = divmod(block, 4)

    def order(kind):
        return blake2s(f"{block}/{kind}".encode(), digest_size=8).digest()

    kind = sorted(TARGETS, key=order)[slot]
    difficulty = (round_index + cycle + tuple(TARGETS).index(kind)) % 4
    return kind, TARGETS[kind][difficulty], BONUSES[kind][difficulty]


def _activity(col, cutoff, start=0):
    # Only the first learning answer in a card's history earns the new-card rate.
    rows = col.db.all("""
        select date(r.id/1000, 'unixepoch', 'localtime', ?),
               sum(case when r.type=0 then not exists (
                   select 1 from revlog p where p.cid=r.cid and p.id<r.id
                   and p.type in (0,1,2,3) and p.ease between 1 and 4
               ) else 0 end),
               sum(r.type=1), sum(r.type=0), sum(r.type=2),
               sum(min(r.time,60000))
        from revlog r
        where r.type in (0,1,2) and r.ease between 1 and 4 and r.id>=? and r.id<?
        group by 1
        """, f"-{cutoff.hour} hours", start, int(cutoff.timestamp() * 1000))
    for stamp, new, reviews, learning, relearning, ms in rows:
        yield date.fromisoformat(stamp), dict(
            new=new, reviews=reviews, learning=learning-new, relearning=relearning,
            practice=learning-new+relearning, minutes=ms // 60000,
        )


def _daily(day, counts):
    kind, target, bonus = challenge(day)
    return dict(kind=kind, target=target, bonus=bonus, progress=counts.get(kind, 0))


def history(col, before=None):
    """Return up to two weeks, newest first, including today and missed days."""
    cutoff = datetime.fromtimestamp(col.sched.day_cutoff)
    today = cutoff.date() - timedelta(days=1)
    tomorrow = cutoff.date()
    end = min(date.fromisoformat(before), tomorrow) if before else tomorrow
    first = col.db.scalar("""
        select date(id/1000, 'unixepoch', 'localtime', ?) from revlog
        where type in (0,1,2) and ease between 1 and 4 order by id limit 1
        """, f"-{cutoff.hour} hours")
    if not first:
        days = [] if before else [dict(date=today.isoformat(), **_daily(today, {}))]
        return dict(days=days, before=None)
    oldest = date.fromisoformat(first)
    if before and end <= oldest:
        return dict(days=[], before=None)
    oldest = min(oldest, today)
    start = max(oldest, end - timedelta(days=14))
    # Convert local boundaries separately so DST changes preserve study days.
    lower = datetime.combine(start, cutoff.time())
    upper = datetime.combine(end, cutoff.time())
    activity = dict(_activity(col, upper, int(lower.timestamp() * 1000)))
    days = []
    while end > start:
        end -= timedelta(days=1)
        days.append(dict(date=end.isoformat(), **_daily(end, activity.get(end, {}))))
    return dict(days=days, before=start.isoformat() if start > oldest else None)


def summary(col):
    cutoff = datetime.fromtimestamp(col.sched.day_cutoff)
    today = cutoff.date() - timedelta(days=1)
    points = dict.fromkeys(POINTS, 0)
    points["challenges"] = 0
    completed = 0
    daily = _daily(today, {})
    for day, counts in _activity(col, cutoff):
        for key, rate in POINTS.items():
            points[key] += counts[key] * rate
        task = _daily(day, counts)
        if task["progress"] >= task["target"]:
            completed += 1
            points["challenges"] += task["bonus"]
        if day == today:
            daily = task

    total = sum(points.values())
    level = isqrt(total // 100)
    return dict(total=total, points=points, rates=POINTS, level=level,
                floor=100 * level**2, next=100 * (level + 1)**2,
                daily=daily, completed=completed)
