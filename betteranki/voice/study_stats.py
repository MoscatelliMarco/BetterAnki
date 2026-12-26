"""Small, read-only summaries of the same study days and charts as Stats."""

from datetime import date, datetime, timedelta
import re

DAY = timedelta(days=1)
METRICS = ("summary", "reviews", "ratings", "recall", "hourly", "retention",
           "forecast", "scheduled", "cards", "difficulty", "mcp")
PERIODS = ("today", "yesterday", "this_week", "last_week", "last_7_days",
           "this_month", "last_month", "all_time", "tomorrow", "next_week")


def study_day(col):
    return datetime.fromtimestamp(col.sched.day_cutoff).date() - DAY


def dates(today, args, earliest=None):
    period = args.get("period", "today")
    monday = today - today.weekday() * DAY
    month = today.replace(day=1)
    if args.get("start") or args.get("end"):
        try:
            first = date.fromisoformat(args.get("start") or args["end"])
            last = date.fromisoformat(args.get("end") or args["start"])
        except ValueError:
            raise ValueError("Please give the start and end dates as YYYY-MM-DD.") from None
        if first > last:
            raise ValueError("The start date must come before the end date.")
        return first, last
    return {
        "today": (today, today),
        "yesterday": (today - DAY, today - DAY),
        "this_week": (monday, today),
        "last_week": (monday - 7 * DAY, monday - DAY),
        "last_7_days": (today - 6 * DAY, today),
        "this_month": (month, today),
        "last_month": ((month - DAY).replace(day=1), month - DAY),
        "all_time": (earliest or today, today),
        "tomorrow": (today + DAY, today + DAY),
        "next_week": (monday + 7 * DAY, monday + 13 * DAY),
    }[period]


def named_dates(words, today):
    months = ("january february march april may june july august september october november december").split()
    month = "(" + "|".join(months) + ")"
    day = r"(\d{1,2})(?:st|nd|rd|th)?"
    found = []
    for match in re.finditer(r"\b(?:" + month + " " + day + "|" + day + r" (?:of )?" + month
                             + r")(?:,? (\d{4}))?\b", words):
        year = int(match[5] or today.year)
        number = months.index(match[1] or match[4]) + 1
        found.append(f"{year:04}-{number:02}-{int(match[2] or match[3]):02}")
    return found


def spoken_query(text, today):
    """Resolve unambiguous English requests locally, including small controllers without date math."""
    words = text.casefold()
    if re.search(r"\b(deck|search|ask|explain|define|compare|difference|why|change|enable|disable)\b", words):
        return
    for pattern, metric in (
        (r"m\s*c\s*p (?:tool calls?|usage|calls?)", "mcp"),
        (r"card difficulty|difficulty of (?:my |the )?cards", "difficulty"),
        (r"card counts?|how many cards (?:are|do i have|have i got)(?! (?:due|scheduled|left))", "cards"),
        (r"hourly|by hour|time of day", "hourly"),
        (r"retention", "retention"),
        (r"answer (?:buttons?|ratings?)|ratings?", "ratings"),
        (r"recall", "recall"),
        (r"scheduled reviews?|(?:cards?|reviews?) (?:are |do i have )?due", "scheduled"),
        (r"reviews? forecast|(?:upcoming|next) reviews?|forecast (?:my )?reviews?", "forecast"),
        (r"reviews?|reviewed|study time|stats|statistics", "summary"),
    ):
        if re.search(r"\b(?:" + pattern + r")\b", words):
            break
    else:
        return
    if not re.search(r"\b(my|i|me|how many|how much|what|show|stats|forecast|breakdown|ratings)\b", words):
        return
    args = {"metric": metric}
    if metric in ("mcp", "difficulty", "cards"):
        return args
    iso = re.findall(r"\b\d{4}-\d{2}-\d{2}\b", words)
    if not iso:
        iso = named_dates(words, today)
    if 1 <= len(iso) <= 2:
        args.update(start=iso[0], end=iso[-1])
        if "since " in words and len(iso) == 1:
            args["end"] = str(today)
        if iso[0] > str(today) and metric == "summary":
            args["metric"] = "forecast"
    else:
        weeks = re.search(r"\b(?:last|previous|past) (?:(\d{1,3}|two|three|four|five|six) )?weeks\b", words)
        periods = re.findall(r"\b(today|yesterday|tomorrow|(?:last|previous|this|next) (?:week|month)|"
                             r"(?:last|past) (?:7|seven) days|all time)\b", words)
        if weeks:
            token = weeks[1] or "two"
            n = int(token) if token.isdigit() else ["two", "three", "four", "five", "six"].index(token) + 2
            if not n:
                return
            monday = today - today.weekday() * DAY
            args.update(start=str(monday - n * 7 * DAY), end=str(monday - DAY), group_by="week")
        elif len(periods) == 1:
            period = periods[0].replace("previous", "last").replace("past", "last").replace("seven", "7")
            if period.replace(" ", "_") not in PERIODS:
                return
            args["period"] = period.replace(" ", "_")
        elif periods or re.search(r"\d|\b(on|in|from|since|between|last|previous|past|ago|this|next week)\b", words):
            return  # Let the controller resolve other calendar dates and comparisons.
        elif metric == "summary" and "stats" not in words and "statistics" not in words:
            return
    if args.get("period") in ("tomorrow", "next_week") and metric == "summary":
        args["metric"] = "forecast"
    if re.search(r"\b(each day|daily|by day|per day)\b", words):
        args["group_by"] = "day"
    return args


def rate(passed, total):
    return f"{100 * passed / total:.1f}% ({passed} of {total})" if total else "no eligible reviews"


def span(first, last):
    return str(first) if first == last else f"{first} through {last}"


def amount(n, unit):
    return f"{n} {unit}" + ("" if n == 1 else "s")


def remaining(col):
    decks = col.sched.deck_due_tree().children
    due = sum(d.review_count + d.learn_count + d.new_count for d in decks)
    return f"{due} remaining including new cards."


def review_summary(rows, metric):
    count, ms, scheduled, recalled, again, hard, good, easy = (
        sum(row[i] for row in rows) for i in range(1, 9)
    )
    info = [amount(count, "review"), amount(round(ms / 1000), "second") if ms < 60000
            else amount(round(ms / 60000, 1), "minute")]
    if metric in ("summary", "recall"):
        info.append("scheduled review recall " + rate(recalled, scheduled))
    if metric in ("summary", "ratings"):
        info.append(f"Again {again}, Hard {hard}, Good {good}, Easy {easy}")
    if len(rows) == 1:
        info.append(amount(rows[0][9], "card") + " studied")
    return ", ".join(info)


def report(col, args, calls=None):
    from .. import collection
    from ..forecast import forecast, scheduled_reviews

    metric = args.get("metric", "summary")
    today = study_day(col)
    if metric == "mcp":
        calls = calls or {}
        tools = ", ".join(f"{k} {v}" for k, v in calls.items())
        return f"All time in this profile, {amount(sum(calls.values()), 'MCP tool call')}. " + (tools or "No calls recorded.")
    if metric in ("cards", "difficulty", "hourly", "retention"):
        charts = collection.statistics(col, None)
        if metric == "cards":
            counts = charts["counts"]
            labels = ("new", "learning", "relearning", "young", "mature", "suspended", "buried")
            return f"Currently {amount(sum(counts), 'card')}. " + ", ".join(f"{n} {k}" for k, n in zip(labels, counts))
        if metric == "difficulty":
            if charts["median"] is None:
                return "No cards have a recorded FSRS difficulty."
            bins = ", ".join(f"{amount(n, 'card')} at {5*i}–{5*i+5}%" for i, n in enumerate(charts["difficulty"]) if n)
            return f"Current median FSRS difficulty {charts['median']:.1%}. {bins}"
        hourly = charts["hourly"]
        first, last = dates(today, args, date.fromisoformat(hourly[0][0]) if hourly else None)
        rows = [r for r in hourly if str(first) <= r[0] <= str(last)]
        if last > today:
            raise ValueError("Pass rates are only available through today.")
        if metric == "hourly":
            hours = []
            for hour in range(24):
                group = [r for r in rows if r[1] == hour]
                if group:
                    count = sum(r[2] for r in group)
                    passes = rate(sum(r[3] for r in group), count)
                    hours.append(f"{hour:02}:00, {amount(count, 'review')}, pass rate {passes}")
            detail = ", ".join(hours) or "No reviews"
        else:
            young, yp, mature, mp = (sum(r[i] for r in rows) for i in range(4, 8))
            detail = (f"Retention {rate(yp + mp, young + mature)}. Young (1–20 days) {rate(yp, young)}, "
                      f"mature (21+ days) {rate(mp, mature)}")
        return f"{span(first, last)}. {detail}."

    if metric in ("forecast", "scheduled"):
        first, last = dates(today, args)
        if not any(args.get(k) for k in ("period", "start", "end")):
            last = today + 20 * DAY
        if first < today:
            raise ValueError("Please choose today or a future date for the forecast.")
        lines = []
        if metric == "scheduled":
            if first == today:
                lines.append("Today, " + remaining(col))
            future = [(today + n * DAY, count) for n, count, _ in scheduled_reviews(col)
                      if first <= today + n * DAY <= last]
            if last > today:
                lines.append(f"{sum(n for _, n in future)} scheduled after today in this range, excluding repeats.")
            lines.extend(f"{d}, {n} due." for d, n in future[:31])
            if len(future) > 31:
                lines.append("Only the first 31 nonempty days are listed.")
        else:
            if last > today + 20 * DAY:
                raise ValueError("The Stats forecast covers today and the next 20 study days.")
            prediction = forecast(col)
            days = prediction[(first - today).days:(last - today).days + 1]
            total = sum(sum(day["count"]) for day in days)
            minutes = sum(sum(day["time"]) for day in days) / 60000
            lines.append(f"Forecast including repeats, about {amount(round(total, 1), 'answer')} "
                         f"in {amount(round(minutes, 1), 'minute')}.")
            if first == today:
                lines.append("Today includes only remaining work.")
            for i, day in enumerate(days):
                known, forgotten, new, practice, relearn = day["count"]
                lines.append(f"{first + i*DAY}, predicted answers {sum(day['count']):.1f}, "
                             f"{known:.1f} remembered, {forgotten:.1f} forgotten, {new+practice:.1f} new or practice, "
                             f"{relearn:.1f} relearning, {sum(day['time']) / 60000:.1f} minutes.")
        return span(first, last) + ". " + "\n".join(lines)

    rows = collection.history(col, include_future=False)["rows"]
    first, last = dates(today, args, date.fromisoformat(rows[0][0]) if rows else None)
    if last > today:
        raise ValueError("Completed reviews are only available through today. Ask for the forecast for future dates.")
    rows = [row for row in rows if str(first) <= row[0] <= str(last)]
    lines = [f"{span(first, last)}. {review_summary(rows, metric)}."]
    if first == last == today:
        lines.append(remaining(col))
    size = {"day": 1, "week": 7}.get(args.get("group_by"))
    if size and (last - first).days >= size * 31:
        raise ValueError("Please choose up to 31 daily or weekly groups, or ask for the total.")
    while size and first <= last:
        end = min(first + (size - 1) * DAY, last)
        group = [r for r in rows if str(first) <= r[0] <= str(end)]
        lines.append(f"{span(first, end)}. {review_summary(group, metric)}.")
        first = end + DAY
    return "\n".join(lines)
