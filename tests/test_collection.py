import sys
import tempfile
import unittest
from unittest.mock import PropertyMock, patch
from pathlib import Path
from datetime import datetime, timedelta

from anki.collection import Collection
import anki.lang

anki.lang.set_lang("en_US")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "betteranki"))
import collection as db  # noqa: E402
from quality import broken_math, duplicate_cards, flagged_notes
from forecast import forecast
from facts import LANGS, catalog, ranked_facts, weights


class CollectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.col = Collection(self.temp.name + "/collection.anki2")
        self.addCleanup(self.temp.cleanup)
        self.addCleanup(self.col.close)
        self.py = self.col.decks.id("Knowledge::SWE::Python")
        self.it = self.col.decks.id("Language::Italian")
        self.root = self.col.decks.id("Knowledge")
        self.req = dict(
            model=str(self.col.models.current()["id"]),
            deck=str(self.py),
            tags="MyTag",
            fields=["Zulu", "Last"],
        )
        db.write_note(self.col, self.req)
        db.write_note(self.col, dict(self.req, fields=["Alpha", "First"]))
        db.write_note(
            self.col,
            dict(self.req, fields=["Ciao", "Hello"], deck=str(self.it), tags=""),
        )
        self.filters = dict(state="", sort="field", desc=False, page=0, query="")

    def browse(self, **args):
        return db.browse(self.col, {**self.filters, **args})["cards"]

    def test_search(self):
        self.assertEqual(
            [x["field"] for x in self.browse(deck=str(self.root))], ["Alpha", "Zulu"]
        )
        self.assertEqual(
            [x["field"] for x in self.browse(desc=True, state="New")],
            ["Zulu", "Ciao", "Alpha"],
        )
        self.assertEqual(len(self.browse(query="MyTag")), 2)
        self.assertEqual(len(self.browse(query="yTa")), 2)
        self.assertEqual(len(self.browse(query="tag:MyTag")), 2)
        self.assertEqual(len(self.browse(query="First")), 1)
        self.assertEqual(len(self.browse(state="Due")), 0)
        for sort in db.SORTS:
            self.assertEqual(len(self.browse(sort=sort)), 3)

    def test_browse_filters_and_meta(self):
        rev = self.col.models.by_name("Basic (and reversed card)")
        note = self.col.new_note(rev)
        note.fields[:2] = ["Bonjour", "Hello"]
        note.tags = ["prettify::dark"]
        self.col.add_note(note, self.it)
        c1, c2 = note.cards()
        self.col.set_user_flag_for_cards(1, [c1.id])
        self.col.set_user_flag_for_cards(4, [c2.id])
        self.col.set_config("flagLabels", {"1": "Important"})

        # Flags
        self.assertEqual([x["id"] for x in self.browse(flag="1")], [str(c1.id)])
        self.assertEqual(self.browse(flag="1")[0]["flag"], 1)
        self.assertEqual([x["id"] for x in self.browse(flag="4")], [str(c2.id)])
        self.assertEqual({x["id"] for x in self.browse(flag="any")}, {str(c1.id), str(c2.id)})
        self.assertEqual(len(self.browse(flag="0")), 3)

        # Note types and templates
        self.assertEqual({x["id"] for x in self.browse(notetype=str(rev["id"]))}, {str(c1.id), str(c2.id)})
        self.assertEqual([x["id"] for x in self.browse(notetype=str(rev["id"]), template=0)], [str(c1.id)])
        self.assertEqual([x["id"] for x in self.browse(notetype=str(rev["id"]), template=1)], [str(c2.id)])

        # Tags and Untagged
        self.assertEqual({x["id"] for x in self.browse(tag="prettify")}, {str(c1.id), str(c2.id)})
        self.assertEqual({x["id"] for x in self.browse(tag="prettify::dark")}, {str(c1.id), str(c2.id)})
        self.assertEqual(len(self.browse(tag="none")), 1)

        # Today filters: verify every option executes cleanly and matches expected cards
        now = (self.col.sched.day_cutoff - 3600) * 1000
        self.col.db.execute("update cards set type=2, queue=2, due=? where id=?", self.col.sched.today, c1.id)
        self.col.db.execute("update cards set type=2, queue=2, due=? where id=?", self.col.sched.today - 2, c2.id)
        self.col.db.execute("insert into revlog values (?,?,?,?,?,?,?,?,?)", now, c1.id, 0, 1, 1, 1, 0, 500, 0)
        self.col.db.execute("insert into revlog values (?,?,?,?,?,?,?,?,?)", now + 1, c2.id, 0, 0, 1, 2, 0, 0, 4)
        self.assertEqual([x["id"] for x in self.browse(today="Due")], [str(c1.id)])
        self.assertEqual([x["id"] for x in self.browse(today="Overdue")], [str(c2.id)])
        self.assertEqual(len(self.browse(today="Added")), 5)
        self.assertEqual(len(self.browse(today="Edited")), 5)
        self.assertEqual([x["id"] for x in self.browse(today="Studied")], [str(c1.id)])
        self.assertEqual([x["id"] for x in self.browse(today="First Review")], [str(c1.id)])
        self.assertEqual([x["id"] for x in self.browse(today="Rescheduled")], [str(c2.id)])
        self.assertEqual([x["id"] for x in self.browse(today="Again")], [str(c1.id)])

        # Browse meta
        meta = db.browse(self.col, {**self.filters})["meta"]
        self.assertEqual(meta["flags"][0], dict(id="1", name="Important", custom=True))
        self.assertEqual(meta["flags"][1], dict(id="2", name="Orange", custom=False))
        nt = next(m for m in meta["notetypes"] if m["id"] == str(rev["id"]))
        self.assertEqual([t["ord"] for t in nt["templates"]], [0, 1])
        self.assertIn("prettify::dark", meta["tags"])
        self.assertIn("MyTag", meta["tags"])

    def test_edit(self):
        card = self.browse()[0]
        note = db.editor(self.col, card["id"])
        note.update(deck=str(self.it), fields=["Changed", "Answer"])
        db.write_note(self.col, note)
        self.assertEqual(self.browse(query="Changed")[0]["deck"], str(self.it))
        with self.assertRaisesRegex(ValueError, "conflict"):
            db.write_note(self.col, note)
        self.col.undo()
        self.assertEqual(self.browse()[0], card)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            db.write_note(self.col, self.req)

    def test_xp(self):
        from datetime import date
        import xp

        cycle = [xp.challenge(date.fromordinal(800000 + i)) for i in range(16)]
        self.assertEqual(len(set(cycle)), 16)
        self.assertGreaterEqual(min(xp.TARGETS["practice"]), 15)
        self.assertGreaterEqual(min(xp.TARGETS["reviews"]), 15)
        self.assertGreaterEqual(xp.BONUSES["minutes"][0] / xp.TARGETS["minutes"][0], 2)
        for kind, targets in xp.TARGETS.items():
            rates = [b / t for t, b in zip(targets, xp.BONUSES[kind])]
            self.assertEqual(rates, sorted(rates))
            self.assertEqual(len(set(rates)), len(rates))
        for kind, target, bonus in cycle:
            self.assertEqual(bonus, xp.BONUSES[kind][xp.TARGETS[kind].index(target)])
        self.assertEqual(xp.summary(self.col)["level"], 0)
        for start in range(0, 16, 4):
            self.assertEqual({row[0] for row in cycle[start:start+4]}, set(xp.TARGETS))
        self.assertIsNone(db.snapshot(self.col, [])["xp"])
        self.assertEqual(xp.summary(self.col)["total"], 0)
        today = datetime.fromtimestamp(self.col.sched.day_cutoff).date() - timedelta(days=1)
        today_kind, today_target, today_bonus = xp.challenge(today)
        self.assertEqual(
            xp.history(self.col),
            dict(
                days=[dict(date=today.isoformat(), kind=today_kind,
                           target=today_target, progress=0, bonus=today_bonus)],
                before=None,
            ),
        )
        self.assertEqual(xp.history(self.col, today.isoformat()), dict(days=[], before=None))
        stamp = (self.col.sched.day_cutoff - 3600) * 1000
        for i, kind in enumerate([0, 0, 1, 2, 3, 4]):
            self.col.db.execute("insert into revlog values (?,?,?,?,?,?,?,?,?)",
                                stamp + i, 123, 0, 1, 1, 1, 0, 1000, kind)
        result = db.snapshot(self.col, [], show_xp=True)["xp"]
        self.assertEqual(result["points"], dict(new=3, reviews=2, learning=1,
                                                relearning=1, challenges=0))
        self.assertEqual(result["total"], 7)
        ago = next(i for i in range(1, 9)
                   if xp.challenge(today - timedelta(days=i))[0] == "reviews")
        day = today - timedelta(days=ago)
        _, target, bonus = xp.challenge(day)
        previous = int(datetime.combine(day, datetime.min.time()).replace(hour=12).timestamp()*1000)
        for i in range(target):
            self.col.db.execute("insert into revlog values (?,?,?,?,?,?,?,?,?)",
                                previous+i, 500+i, 0, 4, 1, 1, 0, 1000, 1)
        result = xp.summary(self.col)
        self.assertEqual(result["total"], 7 + 2*target + bonus)
        self.assertLessEqual(result["floor"], result["total"])
        self.assertLess(result["total"], result["next"])
        self.col.db.execute("insert into revlog values (?,?,?,?,?,?,?,?,?)",
                            previous - 20*86400000, 501, 0, 4, 1, 1, 0, 1000, 1)
        page = xp.history(self.col)
        self.assertEqual(len(page["days"]), 14)
        self.assertEqual(page["days"][0]["date"], today.isoformat())
        self.assertEqual(page["days"][ago], dict(date=day.isoformat(), kind="reviews",
                                                 target=target, progress=target, bonus=bonus))
        older = xp.history(self.col, page["before"])
        self.assertIsNone(older["before"])
        self.assertEqual([d["date"] for d in page["days"] + older["days"]],
                         [(today-timedelta(days=i)).isoformat() for i in range(0, ago+21)])
        self.col.db.execute("delete from revlog where id=?", previous)
        self.assertEqual(xp.summary(self.col)["points"]["challenges"], 0)
        self.assertEqual(xp.summary(self.col)["completed"], 0)

    def test_challenge_pages_match_lifetime_bonus(self):
        import xp

        today = datetime.fromtimestamp(self.col.sched.day_cutoff).date() - timedelta(days=1)
        start = today - timedelta(days=today.toordinal() % 16 + 16)
        for offset in range(16):
            day = start + timedelta(days=offset)
            kind, target, _ = xp.challenge(day)
            stamp = int(datetime.combine(day, datetime.min.time()).replace(hour=12).timestamp()*1000)
            answer_type = {"new": 0, "reviews": 1, "practice": 2, "minutes": 1}[kind]
            for i in range(target):
                self.col.db.execute("insert into revlog values (?,?,?,?,?,?,?,?,?)",
                                    stamp+i, stamp+i, 0, 3, 1, 1, 0, 60000, answer_type)
        page = xp.history(self.col)
        completed = []
        while True:
            completed.extend(d for d in page["days"] if d["progress"] >= d["target"])
            if not page["before"]:
                break
            page = xp.history(self.col, page["before"])
        self.assertEqual(len(completed), 16)
        self.assertEqual(xp.summary(self.col)["completed"], len(completed))
        self.assertEqual(sum(d["bonus"] for d in completed), xp.summary(self.col)["points"]["challenges"])

    def test_stats(self):
        now = datetime.fromtimestamp(self.col.sched.day_cutoff) - timedelta(
            days=400, hours=1
        )
        for i, card in enumerate(self.browse()):
            self.col.db.execute(
                "insert into revlog values (?,?,?,?,?,?,?,?,?)",
                int(now.timestamp() * 1000) + i,
                int(card["id"]),
                0,
                i + 1,
                1,
                1,
                0,
                500,
                1,
            )
        history = db.history(self.col)
        self.assertEqual(history["rows"][0][1:5], [3, 1500, 3, 2])
        self.assertEqual(db.history(self.col, self.root)["rows"][0][1], 2)
        self.assertEqual(db.history(self.col, self.it)["rows"][0][1], 1)
        charts = db.statistics(self.col, None)
        self.assertEqual(charts["hourly"][0][1:], [now.hour, 3, 2, 3, 2, 0, 0])
        self.assertEqual(charts["counts"], [3, 0, 0, 0, 0, 0, 0])
        self.assertIsNone(charts["median"])
        self.col.db.execute("""update cards set queue=-1, data='{"d":10}' where did=?""", self.it)
        charts = db.statistics(self.col, self.it)
        self.assertEqual(charts["counts"], [0, 0, 0, 0, 0, 1, 0])
        self.assertEqual(charts["median"], 1)
        self.assertEqual(charts["difficulty"][-1], 1)
        self.assertEqual(sum(db.statistics(self.col, self.root)["counts"]), 2)
        snapshot = db.snapshot(self.col, [str(self.root)])
        self.assertEqual(
            next(d for d in snapshot["tree"] if d["id"] == str(self.root))["size"], 2
        )

    def test_duplicates_follow_card_direction(self):
        def add(model, answer):
            note = self.col.new_note(self.col.models.by_name(model))
            note.fields[:2] = ["Goodbye", answer]
            self.col.add_note(note, self.py)
            return [str(card.id) for card in note.cards()]

        forward, reverse = add("Basic (and reversed card)", "Arrivederci")
        add("Basic", "Hola")
        self.assertFalse(self.browse(checks=["duplicates"]))
        copy, = add("Basic", "Arrivederci")
        matches = {card["id"] for card in self.browse(checks=["duplicates"])}
        self.assertEqual(matches, {forward, copy})
        self.assertNotIn(reverse, matches)

    def test_duplicate_numbers_and_typos(self):
        rows = []
        for n, word, percent in [(1, "one", "68.27"), (2, "two", "95.45"), (3, "three", "99.73")]:
            unit = "deviation" if n == 1 else "deviations"
            question = f"What proportion of a normal distribution falls within {word} standard {unit} of its mean?"
            answer = (f"Approximately <b>{percent}%</b> lies between μ − {n}σ and μ + {n}σ. "
                      "This is a probability, not an exact percentage guaranteed in every finite sample.")
            rows.append((n, n, question, answer))
        self.assertFalse(duplicate_cards(rows))
        rows.append((4, 4, question.replace("normal", "normall"), answer))
        rows.append((5, 5, question, answer.replace("99.73", "99.72")))
        rows.append((6, 6, question.replace("three", "3"), answer))
        self.assertEqual(duplicate_cards(rows), {3, 4})

    def test_quality_checks(self):
        rows = [(1, 1, "Which year was it?", "1999"), (2, 2, "Which year was it!", "1999"),
                (3, 3, "Cat", "Gatto"), (4, 4, "Cut", "Gatto"), (5, 5, "<b>CAT</b>", "gatto"),
                (6, 6, "Cat", "Dog"), (7, 3, "Gatto", "Cat"), (8, 3, "Gatto", "Cat"),
                (9, 9, "a" * 100, "b" * 100), (10, 10, "a" * 96 + "cccc", "b" * 99 + "c")]
        self.assertEqual(duplicate_cards(rows), {3, 5, 9, 10})
        self.assertTrue(broken_math(r"\(\frac{a}{b\)"))
        self.assertFalse(broken_math(r"\(\frac{a}{b}\)"))
        self.assertFalse(broken_math(r"\[\begin{cases}1 & \text{\(a\) and \(b\)}\end{cases}\]"))
        self.assertFalse(broken_math(r"\[\det A=0\iff\text{columns of \(A\) are dependent}\]"))
        self.assertTrue(broken_math(r"\[\text{row \(i}\]"))
        self.assertFalse(broken_math(r"\(\{a,b\}\)"))
        self.assertTrue(broken_math(r"\[x+\(i\)\]"))
        self.assertTrue(broken_math(r"\[\begin{matrix} x \end{array}\]"))
        db.write_note(self.col, dict(self.req, fields=["Sound", "[sound:missing.mp3]"]))
        self.assertEqual(len(flagged_notes(self.col, "inconsistencies")), 1)
        self.col.media.write_data("missing.mp3", b"sample")
        self.assertFalse(flagged_notes(self.col, "inconsistencies"))
        self.col.media.write_data("diagram.svg", b"<svg/>")
        db.write_note(self.col, dict(self.req, fields=["Diagram", '<img src="Diagram.svg">']))
        exists = (Path(self.col.media.dir()) / "Diagram.svg").is_file()
        self.assertEqual(bool(flagged_notes(self.col, "inconsistencies")), not exists)

    def test_facts(self):
        rows = catalog()
        self.assertTrue(rows)
        for keys, phrases in rows:
            self.assertTrue(keys)
            self.assertEqual(len(phrases), len(LANGS))
            for phrase in phrases:
                self.assertGreaterEqual(len(phrase.split()), 10)
        vocab = set().union(*(keys for keys, _ in rows))
        self.assertFalse({"the", "word", "i"} & vocab)
        scores = weights(["piano"] * 9 + ["piano <b>Euler</b>"], vocab)
        self.assertGreater(scores["euler"], scores["piano"])
        db.write_note(self.col, dict(self.req, fields=["pianoforte", "klavier"]))
        expected = next(text for keys, text in rows if "piano" in keys)
        cache = {}
        for i, lang in enumerate(LANGS):
            facts = ranked_facts(self.col, lang, cache)
            self.assertEqual(facts[0]["text"], expected[i])
            self.assertTrue(facts[0]["matched"])
            self.assertAlmostEqual(facts[0]["alpha"], len(rows) // 3)
            self.assertEqual(facts[-1]["alpha"], 1)
            self.assertFalse(facts[-1]["matched"])
            self.assertEqual(len({f["text"] for f in facts}), len(rows))
            ids = [f["id"] for f in facts]
            self.assertEqual(len(set(ids)), len(rows))
            if i == 0:
                first_ids = ids
            self.assertEqual(ids, first_ids)

    def test_overview_preserves_undo(self):
        self.col.add_custom_undo_entry("Previous review")
        previous = self.col.undo_status()
        db.deck_overview(self.col, self.py)
        self.assertEqual(self.col.undo_status(), previous)

    def test_toughest(self):
        a, b, c = [int(card["id"]) for card in self.browse()]
        for cid, grades in [(a, [1] * 10 + [3] * 20), (b, [1, 3]), (c, [3, 3])]:
            for i, grade in enumerate(grades):
                self.col.db.execute("insert into revlog values (?,?,?,?,?,?,?,?,?)",
                                    cid * 100 + i, cid, 0, grade, 5, 5, 0, 1000, 1)
        self.assertEqual(db.toughest_cards(self.col), [b])
        self.assertEqual([int(row["id"]) for row in self.browse(checks=["toughest", "duplicates"])], [b])
        self.assertFalse(self.browse(checks=["toughest"], query="Zulu"))

    def test_dashboard_cache(self):
        col = self.col
        cache = db.DashboardCache()

        def dashboard():
            return db.snapshot(col, [str(self.root)], show_xp=True, cache=cache)

        with patch.object(db, "history", wraps=db.history) as history, \
                patch.object(db.xp, "summary", wraps=db.xp.summary) as xp, \
                patch.object(db, "artwork", wraps=db.artwork) as art, \
                patch.object(col.sched, "deck_due_tree", wraps=col.sched.deck_due_tree) as counts:
            original = dashboard()
            self.assertEqual(dashboard(), original)
            self.assertEqual((history.call_count, xp.call_count, art.call_count, counts.call_count), (1, 1, 1, 2))
            self.assertFalse(db.toughest_cards(col, cache))
            cid = int(self.browse(deck=str(self.root))[0]["id"])
            now = (col.sched.day_cutoff - 3600) * 1000
            col.db.execute("insert into revlog values (?,?,?,?,?,?,?,?,?)", now, cid, 0, 1, 1, 21, 0, 500, 1)
            updated = dashboard()
            self.assertNotEqual(updated["history"], original["history"])
            self.assertEqual((history.call_count, xp.call_count, art.call_count), (2, 2, 2))
            self.assertEqual(db.toughest_cards(col, cache), [cid])
            col.db.execute("delete from revlog where id=?", now)
            self.assertEqual(dashboard()["history"], original["history"])
            self.assertFalse(db.toughest_cards(col, cache))

    def test_overview_cache_switch_and_rollover(self):
        col = self.col
        cache = db.DashboardCache()
        with patch.object(db, "history", wraps=db.history) as history:
            page = db.deck_overview(col, self.root, cache)
            self.assertEqual(db.deck_overview(col, str(self.root), cache), page)
            history.assert_called_once_with(col, self.root)
            other = db.deck_overview(col, self.it, cache)
            self.assertEqual(other["counts"], [0, 0, 1])
            self.assertEqual(history.call_count, 2)
            tomorrow = col.sched.day_cutoff + 86400
            with patch.object(type(col.sched), "day_cutoff", new_callable=PropertyMock, return_value=tomorrow):
                fresh = db.deck_overview(col, self.it, cache)
                self.assertNotEqual(other["history"]["today"], fresh["history"]["today"])
                self.assertEqual(history.call_count, 3)

    def test_overview_today(self):
        col = self.col
        a, b = [int(c["id"]) for c in self.browse(deck=str(self.root))]
        self.assertEqual(db.deck_overview(col, self.root)["due"], [0, 0, 2])
        col.db.execute("update cards set type=2, queue=2, due=? where id=?", col.sched.today, a)
        for ahead in (0, 1200):
            col.set_config("collapseTime", ahead)
            for offset, expected in ((-1, 1), (0, 0)):
                col.db.execute("update cards set type=3, queue=1, due=? where id=?",
                               col.sched.day_cutoff + offset, b)
                self.assertEqual(db.deck_overview(col, self.root)["due"], [1, expected, 0])
        col.db.execute("update cards set queue=-1 where id=?", a)
        self.assertEqual(db.deck_overview(col, self.root)["due"], [0, 0, 0])

    def test_deck_overview(self):
        col = self.col
        a, b = [int(c["id"]) for c in self.browse(deck=str(self.root))]
        other = int(self.browse(deck=str(self.it))[0]["id"])
        self.assertEqual(db.deck_overview(col, self.root)["counts"], [0, 0, 2])
        col.db.execute("update cards set type=2, queue=2, due=? where id=?", col.sched.today + 2, a)
        col.db.execute("update cards set type=3, queue=1, due=? where id=?", col.sched.day_cutoff - 10, b)
        now = (col.sched.day_cutoff - 3600) * 1000
        for i, (cid, rating, interval) in enumerate([(a, 3, 5), (a, 4, 0), (b, 1, 21), (other, 3, 3)]):
            col.db.execute("insert into revlog values (?,?,?,?,?,?,?,?,?)",
                           now + i, cid, 0, rating, 1, interval, 0, 500, 1 if interval else 0)
        page = db.deck_overview(col, self.root)
        self.assertEqual(page["counts"], [1, 1, 0])
        self.assertEqual((page["passed"], page["attempts"]), (1, 2))
        self.assertEqual(page["finished"], 1)
        self.assertEqual(page["tough"], 1)
        self.assertEqual(page["tough"], len(self.browse(deck=str(self.root), checks=["toughest"])))
        self.assertEqual(page["history"]["rows"][0][1], 3)
        self.assertEqual(page["history"]["future"][0][:2], [2, 1])
        self.assertEqual(db.deck_overview(col, self.it)["tough"], 0)

    def test_scheduled_reviews(self):
        col = self.col
        today = col.sched.today
        cutoff = datetime.fromtimestamp(col.sched.day_cutoff)
        self.assertEqual(db.history(col)["future"], [])
        a, b = [int(c["id"]) for c in self.browse(deck=str(self.root))]
        col.db.execute("update cards set type=2,queue=2,due=?", today + 1)
        col.db.execute("update cards set due=? where id=?", today + 730, b)
        self.assertEqual(db.history(col)["future"], [[1, 2, 20000], [730, 1, 10000]])
        for age, ms in [(0, 9000), (28, 3000), (85, 20000)]:
            timestamp = int((cutoff - timedelta(days=age, hours=2)).timestamp() * 1000)
            col.db.execute("insert into revlog values (?,?,?,?,?,?,?,?,?)",
                           timestamp, a, 0, 3, 5, 5, 0, ms, 1)
        self.assertEqual(db.history(col, self.root)["future"], [[1, 1, 7000], [730, 1, 7000]])
        self.assertEqual(db.history(col, self.it)["future"], [[1, 1, 10000]])
        col.db.execute("update cards set queue=-1 where did=?", self.it)
        col.db.execute("update cards set queue=1,type=1,due=? where id=?", int(cutoff.timestamp()), a)
        col.db.execute("update cards set queue=3,type=3,due=? where id=?", today + 1, b)
        self.assertEqual(db.history(col)["future"], [[1, 2, 14000]])
        col.db.execute("update cards set queue=-2 where id=?", b)
        col.db.execute("update cards set due=due-1 where id=?", a)
        self.assertEqual(db.history(col)["future"], [])

    def test_forecast(self):
        rows = forecast(self.col, self.root)
        self.assertEqual(len(rows), 21)
        self.assertEqual(rows[0]["count"], [0, 0, 2, 2, 0])
        self.assertEqual(rows[0]["time"], [0, 0, 20000, 20000, 0])
        self.assertEqual(sum(sum(row["count"]) for row in rows[1:]), 0)
        cid = int(self.browse(deck=str(self.it))[0]["id"])
        self.col.db.execute("update cards set type=2,queue=2,ivl=5,due=? where id=?",
                            self.col.sched.today + 2, cid)
        day = self.col.sched.day_cutoff - 86400
        for elapsed, ease, ms in [(10, 3, 4000), (5, 1, 9000)]:
            self.col.db.execute("insert into revlog values (?,?,?,?,?,?,?,?,?)",
                                (day - elapsed * 86400) * 1000, cid, 0, ease, 5, 5, 0, ms, 1)
        rows = forecast(self.col, self.it)
        known, forgotten, *_ = rows[2]["count"]
        self.assertAlmostEqual(known + forgotten, 1)
        self.assertGreater(forgotten, .1)
        self.assertAlmostEqual(rows[2]["time"][0], known * 4000)
        self.assertAlmostEqual(rows[2]["time"][1], forgotten * 9000)
        self.assertEqual(forecast(self.col, self.root)[2]["count"][0], 0)

    def test_forecast_distinguishes_elapsed_days(self):
        day = self.col.sched.day_cutoff - 43200
        for offset, card in enumerate(self.browse(deck=str(self.root))):
            cid = int(card["id"])
            self.col.db.execute("update cards set type=2,queue=2,ivl=5,due=? where id=?",
                                self.col.sched.today + offset, cid)
            for age, ease in [(10 + offset, 3), (5, 1 if offset else 3)]:
                self.col.db.execute("insert into revlog values (?,?,?,?,?,?,?,?,?)",
                                    (day - age * 86400) * 1000 + offset, cid,
                                    0, ease, 20, 5, 0, 1000, 1)
        rows = forecast(self.col, self.root)
        self.assertAlmostEqual(sum(rows[0]["count"][:2]), 1)
        self.assertAlmostEqual(sum(rows[1]["count"][:2]), 1)
        self.assertGreater(rows[1]["count"][1], rows[0]["count"][1])

    def test_art(self):
        self.assertEqual(db.artwork("General", "matrix algebra") % 16, 4)
        self.assertEqual(db.artwork("Italian", "") % 16, 0)
        self.assertEqual(db.artwork("General", "zzz"), db.artwork("General", "zzz"))
        self.assertEqual(db.remember(list("12345"), 3), list("31245"))
        self.assertEqual(db.remember(list("12345"), 6), list("61234"))


if __name__ == "__main__":
    unittest.main()
