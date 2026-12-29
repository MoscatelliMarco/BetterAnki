"""Collection operations. No Qt calls here. Run on Anki's collection worker."""

from collections import Counter
from datetime import datetime, timedelta
from hashlib import blake2s
import re
from html import escape, unescape
import unicodedata

from anki.collection import SearchNode
from anki.notes import NoteFieldsCheckResult
from anki.utils import strip_html

if __package__:
    from . import xp
    from .forecast import scheduled_reviews
else:
    import xp
    from forecast import scheduled_reviews

# Two graphic variants per subject. Unknown topics draw from the entire set.
TOPICS = (
    "language languages vocabulary grammar english german french portuguese spanish italian lingue lingua inglese tedesco francese italiano verbo verb",
    "economics economy statistics finance business macro micro macroeconomics growth market economia statistica probability regressione price",
    "biology anatomy medicine health brain cell dna neurons biologia anatomia medicina cuore",
    "programming code python java javascript computer algorithms software swe coding programmazione codice informatica stack",
    "algebra matrix vector matrices eigenvalue calculus geometry math mathematics matematica vettori geometria equazioni",
    "art architecture history design painting arte storia architettura roman ancient",
    "literature book writing philosophy poetry books letteratura filosofia poesia storia autore",
    "music piano notes jazz musica accordo guitar chitarra chord",
    "geography travel world countries capital geography geografia capitale paese europa europe africa",
    "physics chemistry science energy quantum relativity force fisica chimica molecola energia",
    "machine learning ai data neural intelligence deep networks research model training ricerca apprendimento reti",
    "law politics government policy legal diritto legge costituzione contratto court",
    "sport sports exercise football running tennis fitness training calcio corsa allenamento",
    "psychology sociology memory education study psicologia memoria sociologia",
    "database sql databases tables query server storage index dati tabelle",
    "space astronomy stars earth planet planets universe moon astronomia luna terra stelle",
)


def words(text):
    return Counter(
        re.findall(r"[a-z]+", unicodedata.normalize("NFKD", text.casefold()))
    )


def artwork(path, sample):
    title = words(path.split("::")[-1])
    ancestors = words(" ".join(path.split("::")[:-1]))
    content = words(strip_html(sample))
    scores = [
        sum(
            10 * title[w] + ancestors[w] + min(4, content[w])
            for w in set(topic.split())
        )
        for topic in TOPICS
    ]
    seed = int.from_bytes(blake2s(path.encode(), digest_size=4).digest(), "big")
    if not max(scores):
        return seed % (2 * len(TOPICS))
    ties = [i for i, score in enumerate(scores) if score == max(scores)]
    return ties[seed % len(ties)] + (seed >> 8) % 2 * len(TOPICS)


def remember(recent, did):
    return [str(did), *(x for x in recent if x != str(did))][:5]


def history(col, deck=None, *, include_future=True):
    """Sparse local study days, including reviews of deleted cards in All."""
    cutoff = datetime.fromtimestamp(col.sched.day_cutoff)
    today = (cutoff.date() - timedelta(days=1)).isoformat()
    where = ""
    if deck:
        ids = col.decks.deck_and_child_ids(int(deck))
        where = " and c.did in (" + ",".join(map(str, ids)) + ")"
    rows = col.db.all(
        """
        select date(r.id / 1000, 'unixepoch','localtime', ?), count(*),
               sum(r.time), sum(r.type=1), sum(r.type=1 and r.ease>1),
               sum(r.ease=1), sum(r.ease=2), sum(r.ease=3), sum(r.ease=4),
               count(distinct r.cid)
          from revlog r """
        + ("join cards c on c.id=r.cid" if deck else "")
        + """
         where r.ease between 1 and 4 and r.id < ? """
        + where
        + " group by 1 order by 1",
        f"-{cutoff.hour} hours",
        int(cutoff.timestamp() * 1000),
    )
    return dict(today=today, rows=rows, future=scheduled_reviews(col, deck) if include_future else [])


def statistics(col, deck):
    """Keep local clock hours separate from Anki's rollover-adjusted study date."""
    from statistics import median

    cutoff = datetime.fromtimestamp(col.sched.day_cutoff)
    scope = ""
    if deck:
        ids = col.decks.deck_and_child_ids(int(deck))
        scope = " and c.did in (" + ",".join(map(str, ids)) + ")"
    hourly = col.db.all("""
        select date(r.id / 1000, 'unixepoch', 'localtime', ?),
               cast(strftime('%H', r.id / 1000, 'unixepoch', 'localtime') as integer),
               count(*), sum(r.ease>1),
               sum(r.lastIvl between 1 and 20), sum(r.lastIvl between 1 and 20 and r.ease>1),
               sum(r.lastIvl>=21), sum(r.lastIvl>=21 and r.ease>1)
          from revlog r """ + ("join cards c on c.id=r.cid" if deck else "") + """
         where r.ease between 1 and 4 and r.type in (0,1,2,3) and r.id < ?
        """ + scope + " group by 1,2 order by 1,2",
        f"-{cutoff.hour} hours", int(cutoff.timestamp() * 1000))
    counts = [0] * 7
    for category, count in col.db.all("""
        select case when queue=-1 then 5 when queue<0 then 6
                    when type=0 then 0 when type=1 then 1 when type=3 then 2
                    when ivl<21 then 3 else 4 end, count(*)
        from cards c where 1 """ + scope + " group by 1"):
        counts[category] = count
    values = col.db.list("""
        select (json_extract(data,'$.d') - 1) / 9.0 from cards c
        where case when json_valid(data) then json_extract(data,'$.d') between 1 and 10 end
        """ + scope)
    bins = [0] * 20
    for value in values:
        bins[min(19, int(value * 20))] += 1
    return dict(hourly=hourly, counts=counts, difficulty=bins,
                median=median(values) if values else None)


class DashboardCache:
    """One profile's derived data. Only the serialized collection worker reads/writes it."""

    def __init__(self):
        self.version = None
        self.values = {}

    def for_collection(self, col):
        version = (col.db.scalar("select mod from col"), col.sched.day_cutoff,
                   col.db.scalar("select max(id) from revlog"))
        if self.version != version:
            self.values = {}
            self.version = version
        return self.values


def snapshot(col, recent, *, pins=(), show_xp=False, cache=None):
    # Counts can change as a learning card becomes due without a collection
    # write. Always ask the scheduler, even on a cache hit.
    saved = cache.for_collection(col) if cache else {}
    tree = []

    def visit(node, path):
        name = path + node.name
        item = dict(
            id=str(node.deck_id),
            name=name,
            filtered=node.filtered,
            collapsed=node.collapsed,
            size=node.total_including_children,
            counts=[node.review_count, node.new_count, node.learn_count],
        )
        tree.append(item)
        if item["id"] in recent or item["id"] in pins:
            key = ("art", item["id"], name)
            if key not in saved:
                saved[key] = deck_artwork(col, node.deck_id, name)
            item["art"] = saved[key]
        for child in node.children:
            visit(child, name + "::")

    def deck_artwork(col, did, name):
        ids = col.decks.deck_and_child_ids(did)
        fields = col.db.list(
            """
            select substr(n.flds,1,700) from cards c join notes n on n.id=c.nid
            where c.did in ("""
            + ",".join(map(str, ids))
            + ") order by c.id limit 24"
        )
        return artwork(name, " ".join(fields))

    for root in col.sched.deck_due_tree().children:
        visit(root, "")
    models = [
        dict(
            id=str(m.id),
            name=m.name,
            fields=col.models.field_names(col.models.get(m.id)),
        )
        for m in col.models.all_names_and_ids()
    ]
    if "history" not in saved:
        saved["history"] = history(col)
    if show_xp and "xp" not in saved:
        saved["xp"] = xp.summary(col)
    return dict(
        revision=col.db.scalar("select mod from col"),
        tree=tree,
        recent=recent,
        tags=sorted(col.tags.all(), key=str.casefold),
        current=str(col.decks.get_current_id()),
        history=saved["history"],
        xp=saved["xp"] if show_xp else None,
        models=models,
        model=str(col.models.current()["id"]),
    )


STATES = {
    "": "",
    "Due": "is:due",
    "New": "is:new",
    "Learning": "is:learn",
    "Review": "is:review",
    "Suspended": "is:suspended",
    "Buried": "is:buried",
}
TODAY = {
    "": "",
    "Due": "prop:due=0",
    "Added": "added:1",
    "Edited": "edited:1",
    "Studied": "rated:1",
    "First Review": "introduced:1",
    "Rescheduled": "resched:1",
    "Again": "rated:1:1",
    "Overdue": "is:due -prop:due=0",
}
DEFAULT_FLAGS = (
    (1, "Red"),
    (2, "Orange"),
    (3, "Green"),
    (4, "Blue"),
    (5, "Pink"),
    (6, "Turquoise"),
    (7, "Purple"),
)
SORTS = {
    "field": "n.sfld collate nocase",
    "state": "case when c.queue in (1,3,4) then 1 when c.queue=2 and c.due>{today} then 3 else c.queue end",
    "deck": "(select name from decks where id=c.did) collate nocase",
}
PAGE = 50


# Keep TeX out of Markdown's escape and emphasis rules. The WebView only
# typesets delimited text in previews, never the editable source or code.
_MARKUP = re.compile(
    r"(?P<code><(?:code|pre)\b[^>]*>.*?</(?:code|pre)>|```.*?```|`[^`\n]*`)"
    r"|(?P<math>\\\(.*?\\\)|\\\[.*?\\\]|\$\$.+?\$\$|(?<![\\$])\$(?![\s$])[^$\n]+?(?<!\s)\$(?![\d$]))",
    re.DOTALL | re.IGNORECASE,
)


def preview(col, value):
    """Render only for display. The client rebuilds an allowlisted DOM."""

    def protect(expr):
        trim = 1 if expr.startswith("$") and not expr.startswith("$$") else 2
        tex = unescape(expr[trim:-trim].strip())
        return '<span class="ba-tex">' + escape(tex) + "</span>"

    # Markdown escapes backslashes even inside inline spans. Replace whole
    # expressions with tokens first, then insert the text after rendering.
    formulas = []

    def token(match):
        if match["code"]:
            return match[0]
        formulas.append(protect(match["math"]))
        return f"\ue000{len(formulas) - 1}\ue001"

    html = col.render_markdown(_MARKUP.sub(token, value), sanitize=False)
    return re.sub(
        r"\ue000(\d{1,6})\ue001",
        lambda m: formulas[int(m[1])] if int(m[1]) < len(formulas) else m[0],
        html,
    )


def toughest_cards(col, cache=None):
    saved = cache.for_collection(col) if cache else {}
    if "toughest" in saved:
        return saved["toughest"]
    # Rank scheduled reviews only. Learning retries are not separate lapses.
    # Anki recognizes read-only queries by their leading SELECT. Starting
    # with WITH would clear undo when Native loads the last card overview.
    saved["toughest"] = col.db.list("""
        select cid from (with recent as (
            select cid, ease, row_number() over (partition by cid order by r.id desc) as n
            from revlog r join cards c on c.id=r.cid
            where r.type=1 and r.ease between 1 and 4
        ), scores as (
            select cid, avg(ease=1) as rate, count(*) as attempts
            from recent where n<=20 group by cid
        ), ranked as (
            select cid, rate, row_number() over (order by rate desc, attempts desc, cid) as pos,
                   count(*) over () as total from scores
        )
        select cid from ranked where rate>0 and pos <= (total+19)/20)
    """)
    return saved["toughest"]


def _due_today(col, did):
    # Anki adds the learn-ahead window to "now" for intraday cards.
    # End that window at rollover, retaining the scheduler's daily limits.
    now = col.sched.day_cutoff - col.get_config("collapseTime", 1200)
    tree = col._backend.deck_tree(now=now)
    node = col.decks.find_deck_in_tree(tree, did)
    return [node.review_count, node.learn_count, node.new_count]


def deck_overview(col, deck, cache=None):
    did = int(deck)
    if not col.decks.name_if_exists(did):
        raise ValueError("Missing deck")
    # This page shows card types and study-day totals. Keep just the last
    # deck's history to bound memory when browsing many subdecks.
    saved = cache.for_collection(col) if cache else {}
    if saved.get("overview", {}).get("id") == str(did):
        return dict(saved["overview"], due=_due_today(col, did))
    ids = ",".join(map(str, col.decks.deck_and_child_ids(did)))
    review, learning, new = col.db.first(f"""
        select count(*) filter (where type=2), count(*) filter (where type in (1,3)),
               count(*) filter (where type=0)
        from cards where did in ({ids})
    """)
    # Keep Browse's collection-wide ranking, then narrow it to this deck.
    hardest = ",".join(map(str, toughest_cards(col, cache))) or "0"
    tough = col.db.scalar(f"select count(*) from cards where did in ({ids}) and id in ({hardest})")
    cutoff = datetime.fromtimestamp(col.sched.day_cutoff)
    passed, attempts, finished = col.db.first(f"""
        select count(*) filter (where r.lastIvl>=1 and r.ease>1),
               count(*) filter (where r.lastIvl>=1),
               count(distinct r.cid) filter (where r.id>=? and
                   ((c.queue=2 or c.queue=3) and c.due>? or c.queue=1 and c.due>=?))
        from revlog r join cards c on c.id=r.cid
        where c.did in ({ids}) and r.ease between 1 and 4 and r.type in (0,1,2,3) and r.id<?
    """, int((cutoff - timedelta(days=1)).timestamp() * 1000), col.sched.today,
        col.sched.day_cutoff, col.sched.day_cutoff * 1000)
    saved["overview"] = dict(id=str(did), counts=[review, learning, new], passed=passed,
                             attempts=attempts, tough=tough, finished=finished, history=history(col, did))
    return dict(saved["overview"], due=_due_today(col, did))


def browse_meta(col, cache=None):
    saved = cache.for_collection(col) if cache else {}
    if "browse_meta" in saved:
        return saved["browse_meta"]
    labels = col.get_config("flagLabels") or {}
    flags = [
        dict(
            id=str(index),
            name=labels.get(str(index)) or default,
            custom=bool(labels.get(str(index))),
        )
        for index, default in DEFAULT_FLAGS
    ]
    notetypes = [
        dict(
            id=str(model["id"]),
            name=model["name"],
            templates=[
                dict(ord=int(tpl["ord"]), name=tpl["name"])
                for tpl in model.get("tmpls", ())
            ],
        )
        for model in sorted(col.models.all(), key=lambda m: m["name"].casefold())
    ]
    tags = sorted(col.tags.all(), key=str.casefold)
    saved["browse_meta"] = dict(flags=flags, notetypes=notetypes, tags=tags)
    return saved["browse_meta"]


def browse(col, req, audit_cache=None, cache=None):
    terms = []
    if did := req.get("deck"):
        name = col.decks.name_if_exists(int(did))
        if not name:
            raise ValueError("Missing deck")
        terms.append(SearchNode(deck=name))
    if state := STATES[req["state"]]:
        terms.append(state)
    if today := TODAY.get(req.get("today", "")):
        terms.append(today)
    flag = str(req.get("flag", ""))
    if flag == "any":
        terms.append("-flag:0")
    elif flag in ("0", "1", "2", "3", "4", "5", "6", "7"):
        terms.append(f"flag:{flag}")
    if mid := req.get("notetype"):
        if str(mid).isdigit() and (model := col.models.get(int(mid))):
            terms.append(SearchNode(note=model["name"]))
            tpl = req.get("template")
            if tpl is not None and str(tpl).isdigit():
                terms.append(SearchNode(template=int(tpl)))
    if tag := req.get("tag"):
        terms.append(SearchNode(tag=tag))
    if q := req["query"].strip():
        if ":" in q or q.startswith(('"', "-", "(")):
            terms.append(q)
        else:
            plain = SearchNode(literal_text=q)
            if re.fullmatch(r"[\w-]+", q):
                terms.append(col.group_searches(plain, f"tag:*{q}*", joiner="OR"))
            else:
                terms.append(plain)
    checks = req.get("checks", [])
    matches = []
    for key in ("duplicates", "inconsistencies"):
        if key in checks:
            if __package__:
                from .quality import flagged_notes
            else:
                from quality import flagged_notes
            flagged = flagged_notes(col, key, audit_cache)
            prefix = "cid:" if key == "duplicates" else "nid:"
            matches.append(prefix + (",".join(map(str, flagged)) or "0"))
    if "toughest" in checks:
        matches.append("cid:" + (",".join(map(str, toughest_cards(col, cache))) or "0"))
    if matches:
        terms.append(col.group_searches(*matches, joiner="OR"))
    query = col.build_search_string(*terms) if terms else ""
    order = (
        SORTS[req["sort"]].format(today=int(col.sched.today))
        + (" desc" if req["desc"] else " asc")
        + ", c.id asc"
    )
    ids = col.find_cards(query, order=order)
    size = req.get("size", PAGE)
    if size not in (25, 50, 100, 250):
        size = PAGE
    page = max(0, min(int(req["page"]), (len(ids) - 1) // size))
    subset = ids[page * size : (page + 1) * size]
    cards = []
    if subset:
        rows = col.db.all(
            """
            select c.id, n.sfld, c.did, c.queue, c.due, n.mid, n.flds, c.flags
            from cards c join notes n on n.id=c.nid where c.id in ("""
            + ",".join(map(str, subset))
            + ")"
        )
        lookup = {r[0]: r[1:] for r in rows}
        today = col.sched.today
        sort_fields = {}
        for cid in subset:
            field, did, queue, due, mid, fields, flags = lookup[cid]
            if mid not in sort_fields:
                sort_fields[mid] = col.models.sort_idx(col.models.get(mid))
            source = fields.split("\x1f")[sort_fields[mid]]
            status = {
                -1: "Suspended",
                0: "New",
                1: "Learning",
                3: "Learning",
                4: "Learning",
                2: "Due" if due <= today else "Review",
            }.get(queue, "Buried")
            cards.append(
                dict(
                    id=str(cid),
                    field=strip_html(str(field))[:500],
                    deck=str(did),
                    state=status,
                    flag=int(flags) & 7,
                    preview=preview(col, source[:4096]),
                )
            )
    return dict(total=len(ids), page=page, size=size, cards=cards, search=query,
                meta=browse_meta(col, cache),
                initial=editor(col, subset[0]) if subset and req.get("initial") else None)


def revision(card, note):
    return blake2s(
        repr((note.id, note.mid, note.fields, note.tags, card.did, card.odid)).encode()
    ).hexdigest()


def editor(col, cid):
    card = col.get_card(int(cid))
    note = card.note()
    return dict(
        id=str(card.id),
        deck=str(card.did),
        model=str(note.mid),
        fields=note.fields,
        previews=[preview(col, field) for field in note.fields],
        tags=" ".join(note.tags),
        filtered=bool(card.odid),
        revision=revision(card, note),
    )


def change_tag(col, req):
    tag = req["tag"]
    if not tag or any(c.isspace() for c in tag):
        raise ValueError("Invalid tag")
    if req["action"] == "delete":
        return col.tags.remove(tag)
    if req["action"] != "rename":
        raise ValueError("Invalid tag action")
    name = req["name"]
    if any(c.isspace() for c in name) or not all(name.split("::")):
        raise ValueError("Enter a tag without spaces or empty levels.")
    return col.tags.rename(tag, name)


def write_note(col, req):
    did = int(req["deck"])
    deck = col.decks.get(did, default=False)
    if req.get("id"):
        card = col.get_card(int(req["id"]))
        note = card.note()
        if revision(card, note) != req["revision"]:
            raise ValueError("conflict")
        moving = did != card.did
    else:
        model = col.models.get(int(req["model"]))
        if not model:
            raise ValueError("conflict")
        note = col.new_note(model)
        moving = False
    if (
        not deck
        or (deck["dyn"] and (not req.get("id") or moving))
        or (moving and card.odid)
    ):
        raise ValueError("invalidDeck")
    if len(req["fields"]) != len(note.fields) or str(note.mid) != req["model"]:
        raise ValueError("conflict")
    note.fields[:] = req["fields"]
    note.tags = col.tags.split(req["tags"])
    check = note.fields_check()
    if check == NoteFieldsCheckResult.EMPTY:
        raise ValueError("empty")
    if check not in (NoteFieldsCheckResult.NORMAL, NoteFieldsCheckResult.DUPLICATE):
        raise ValueError("cloze")
    if not req.get("id"):
        if check == NoteFieldsCheckResult.DUPLICATE and not req.get("duplicate"):
            raise ValueError("duplicate")
        return col.add_note(note, did)
    if moving:
        undo = col.add_custom_undo_entry("BetterAnki")
        col.set_deck([card.id], did)
        col.update_note(note)
        return col.merge_undo_entries(undo)
    return col.update_note(note)
