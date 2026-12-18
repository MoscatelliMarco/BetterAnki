"""Twenty-one Anki study days of expected answer events and active answer time."""

from collections import Counter, defaultdict
from datetime import datetime, timedelta
from functools import lru_cache
from math import log2

DAYS = 21
KNOWN, FORGOTTEN, NEW, PRACTICE, RELEARN = range(5)


def answer_speeds(timings):
    total_ms = sum(s[0] for s in timings)
    samples = sum(s[1] for s in timings)
    fallback = total_ms / samples if samples else 10000
    return [ms / n if n else fallback for ms, n in timings]


def scheduled_reviews(col, deck=None):
    """Sparse [days from today, scheduled answers, expected ms] without simulated repeats."""
    cutoff = datetime.fromtimestamp(col.sched.day_cutoff)
    today = col.sched.today
    scope = ""
    if deck:
        ids = col.decks.deck_and_child_ids(int(deck))
        scope = " and c.did in (" + ",".join(map(str, ids)) + ")"
    # Intraday learning uses Unix seconds, review and interday learning use study days.
    pending = col.db.all("""
        select c.due-?, case when c.queue=2 then 0 when c.type=3 then 2 else 1 end,
               count(*) from cards c where c.queue in (2,3) and c.due>?"""
        + scope + " group by 1,2", today, today)
    rollover = timedelta(hours=cutoff.hour, minutes=cutoff.minute)
    start = cutoff.date() - timedelta(days=1)
    for due, kind in col.db.all("""
            select c.due,c.type from cards c where c.queue=1 and c.due>=?"""
            + scope, int(cutoff.timestamp())):
        day = ((datetime.fromtimestamp(due) - rollover).date() - start).days
        pending.append((day, 2 if kind == 3 else 1, 1))
    if not pending:
        return []

    # Future ratings are unknown. Pool remembered and forgotten review durations.
    timings = [[0., 0.] for _ in range(3)]
    for date, kind, ms, count in col.db.all("""
        select date(r.id/1000,'unixepoch','localtime',?),
               case r.type when 0 then 1 when 2 then 2 else 0 end,
               sum(r.time),count(*) from revlog r join cards c on c.id=r.cid
         where r.id>=? and r.id<? and r.time>0 and r.ease between 1 and 4
           and r.type in (0,1,2,3)""" + scope + " group by 1,2",
        f"-{int(rollover.total_seconds())} seconds",
        int((cutoff - timedelta(days=85)).timestamp()*1000), int(cutoff.timestamp()*1000)):
        day = (datetime.fromisoformat(date).date() - start).days
        weight = 2 ** (day / 28)
        timings[kind][0] += ms * weight
        timings[kind][1] += count * weight
    speeds = answer_speeds(timings)
    days = defaultdict(lambda: [0, 0.])
    for day, kind, count in pending:
        days[day][0] += count
        days[day][1] += count * speeds[kind]
    return [[day, count, round(ms)] for day, (count, ms) in sorted(days.items())]


def forecast(col, deck=None):
    cutoff = datetime.fromtimestamp(col.sched.day_cutoff)
    rollover = timedelta(hours=cutoff.hour, minutes=cutoff.minute)
    today = (cutoff - timedelta(days=1)).date()
    def day_of(stamp):
        return ((datetime.fromtimestamp(stamp) - rollover).date() - today).days

    scope = ""
    if deck:
        ids = col.decks.deck_and_child_ids(int(deck))
        scope = " and c.did in (" + ",".join(map(str, ids)) + ")"
    # Include the preceding answer even if it falls outside the training window.
    since = int((cutoff - timedelta(days=85)).timestamp() * 1000)
    logs = col.db.all("""
        select r.cid, r.id, r.type, r.ease, r.ivl, r.lastIvl, r.time,
          lead(r.id) over w, lead(r.type) over w,
          case when lag(r.id) over w is null then
            (select max(p.id) from revlog p where p.cid=r.cid and p.id<?
             and p.ease between 1 and 4 and p.type in (0,1,2,3))
          else lag(r.id) over w end
        from revlog r join cards c on c.id=r.cid
        where r.id>=? and r.ease between 1 and 4 and r.type in (0,1,2,3)
        """ + scope + " window w as (partition by r.cid order by r.id) order by r.cid,r.id", since, since)
    daily = Counter()
    timings = [[0., 0.] for _ in range(5)]
    transitions = [Counter() for _ in range(5)]
    reviews = defaultdict(lambda: [Counter(), Counter()])
    oldest = 0

    def coordinates(elapsed, planned):
        return log2(1 + max(0, elapsed)), log2(1 + max(0, planned))

    for cid, stamp, kind, ease, interval, prior, ms, following, next_type, prev in logs:
        day = day_of(stamp / 1000)
        oldest = min(day, oldest)
        weight = 2 ** (day / 28)
        if kind == 0:
            category = PRACTICE if prev else NEW
        elif kind == 2:
            category = RELEARN
        else:
            category = FORGOTTEN if ease == 1 else KNOWN
        if category == NEW:
            daily[day] += 1
        if ms > 0:
            timings[category][0] += ms * weight
            timings[category][1] += weight
        if category in (KNOWN, FORGOTTEN):
            elapsed = day - day_of(prev / 1000) if prev else max(1, prior)
            x, y = coordinates(elapsed, prior)
            bucket = reviews[round(x * 2), round(y * 2)][category]
        if following and (next_type == 2 or (next_type == 0 and category in (NEW, PRACTICE))):
            next_kind = PRACTICE if next_type == 0 else RELEARN
            outcome = (next_kind, min(DAYS, day_of(following / 1000) - day))
        elif interval > 0:
            outcome = ("review", min(interval, DAYS))
        else:
            next_kind = PRACTICE if category in (NEW, PRACTICE) else RELEARN
            outcome = (next_kind, max(0, min(DAYS, day_of(stamp / 1000 - interval) - day)))
        transitions[category][outcome] += weight
        if category in (KNOWN, FORGOTTEN):
            bucket[outcome] += weight

    @lru_cache(maxsize=4096)
    def review_model(elapsed, planned):
        x, y = coordinates(elapsed, planned)
        outcomes = [Counter(), Counter()]
        for (bx, by), categories in reviews.items():
            w = 2 ** (-2 * (abs(x - bx / 2) + abs(y - by / 2)))
            for category, counts in enumerate(categories):
                for outcome, frequency in counts.items():
                    outcomes[category][outcome] += w * frequency
        known, forgotten = (sum(counts.values()) for counts in outcomes)
        rate = (forgotten + .2) / (known + forgotten + 2)
        return rate, outcomes

    work = [[0.] * 5 for _ in range(DAYS)]
    scheduled = [Counter() for _ in range(DAYS)]
    today_number = col.sched.today
    tree = col.sched.deck_due_tree(int(deck)) if deck else col.sched.deck_due_tree()
    paths = {}
    new_limits, review_limits = {}, {}

    def visit(node, parents):
        did = node.deck_id
        path = (*parents, did)
        paths[did] = path
        settings = col.decks.get(did)
        if node.filtered:
            new_limit = review_limit = float("inf")
        else:
            config = col.decks.config_dict_for_deck_id(did)
            new_limit = settings.get("newLimit")
            review_limit = settings.get("reviewLimit")
            if new_limit is None:
                new_limit = config["new"]["perDay"]
            if review_limit is None:
                review_limit = config["rev"]["perDay"]
        new_limits[did] = [node.new_count] + [new_limit] * (DAYS - 1)
        review_limits[did] = [node.review_count] + [review_limit] * (DAYS - 1)
        for child in node.children:
            visit(child, path)

    for node in ([tree] if deck else tree.children):
        visit(node, ())

    # Reserve capacity at every ancestor so a parent and its subdecks
    # cannot collectively exceed the parent's daily limit.
    def reserve(limits, did, day, desired):
        amount = min(desired, *(limits[parent][day] for parent in paths[did]))
        for parent in paths[did]:
            limits[parent][day] -= amount
        return amount

    stock = dict(col.db.all("select c.did,count(*) from cards c where c.queue=0" +
                             scope + " group by c.did"))
    pending = col.db.all("""
        select c.did,c.queue,c.type,c.due,c.ivl,
          case when c.queue=2 then (select max(r.id) from revlog r where r.cid=c.id
            and r.ease between 1 and 4 and r.type in (0,1,2,3)) end
        from cards c where (c.queue=1 or (c.queue in (2,3) and c.due<?))"""
        + scope + " order by c.due,c.id", today_number + DAYS)
    for did, queue, typ, due, ivl, previous in pending:
        day = max(0, day_of(due) if queue == 1 else due - today_number)
        if queue == 2:
            for target in range(day, DAYS):
                if reserve(review_limits, did, target, 1):
                    elapsed = target - day_of(previous / 1000) if previous else ivl + target + today_number - due
                    scheduled[target][elapsed, ivl] += 1
                    break
        elif day < DAYS:
            work[day][RELEARN if typ == 3 else PRACTICE] += 1

    for day in range(DAYS):
        weights = [(d, 2 ** (d / 28) * (3 if (d - day) % 7 == 0 else 1))
                   for d in range(max(-84, oldest), 0)]
        capacity = {did: reserve(new_limits, did, day, amount) for did, amount in stock.items()}
        limit = sum(capacity.values())
        if not limit:
            continue
        if weights:
            pace = sum(daily[d] * w for d, w in weights) / sum(w for _, w in weights)
            count = min(limit, max(0., pace - (daily[0] if day == 0 else 0)))
        else:
            count = limit
        work[day][NEW] += count
        for did, amount in capacity.items():
            stock[did] -= amount * count / limit

    defaults = [{}, {(RELEARN, 0): 1}, {(PRACTICE, 0): 1}, {}, {}]
    for category, counts in enumerate(transitions):
        # One terminating pseudo-observation keeps sparse same-day loops finite.
        if not counts:
            counts.update(defaults[category])
        if not counts or counts.get((category, 0), 0):
            counts["stop", DAYS] += 1
    speeds = answer_speeds(timings)

    def propagate(day, category, amount, counts):
        denom = sum(counts.values())
        for (dest, delay), frequency in counts.items():
            target = day + delay
            if target >= DAYS or (dest == category and delay == 0):
                continue
            events = amount * frequency / denom
            if dest == "review":
                scheduled[target][delay, delay] += events
            else:
                work[target][dest] += events

    for day, row in enumerate(work):
        for (elapsed, planned), count in scheduled[day].items():
            lapse, outcomes = review_model(elapsed, planned)
            for category, probability in ((KNOWN, 1 - lapse), (FORGOTTEN, lapse)):
                amount = count * probability
                row[category] += amount
                propagate(day, category, amount, outcomes[category] or transitions[category])
        # Solve same-day practice loops before sending follow-ups to later days.
        for category in (NEW, PRACTICE, RELEARN):
            counts = transitions[category]
            loop = counts.get((category, 0), 0) / sum(counts.values())
            row[category] /= 1 - loop
            propagate(day, category, row[category], counts)
    return [dict(count=row, time=[count * speed for count, speed in zip(row, speeds)]) for row in work]
