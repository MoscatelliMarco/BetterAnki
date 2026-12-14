import sys
import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timedelta

from anki.collection import Collection
import anki.lang

anki.lang.set_lang("en_US")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "betteranki"))
import collection as db  # noqa: E402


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
        snapshot = db.snapshot(self.col, [str(self.root)])
        self.assertEqual(
            next(d for d in snapshot["tree"] if d["id"] == str(self.root))["size"], 2
        )

    def test_art(self):
        self.assertEqual(db.artwork("General", "matrix algebra") % 16, 4)
        self.assertEqual(db.artwork("Italian", "") % 16, 0)
        self.assertEqual(db.artwork("General", "zzz"), db.artwork("General", "zzz"))
        self.assertEqual(db.remember(list("12345"), 3), list("31245"))
        self.assertEqual(db.remember(list("12345"), 6), list("61234"))


if __name__ == "__main__":
    unittest.main()
