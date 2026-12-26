"""Targeted unit tests for voice action safety and deck selection logic."""

from pathlib import Path
import sys
import types
import unittest
from unittest.mock import MagicMock, patch


def load_actions():
    root = Path(__file__).resolve().parents[1]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))

    mw = MagicMock()
    mw.state = "deckBrowser"
    mw.reviewer.card = None
    mw.reviewer.state = "question"
    mw.app.activeModalWidget.return_value = None
    mw.col.decks.get_current_id.return_value = 1

    aqt = types.ModuleType("aqt")
    aqt.mw = mw
    aqt.gui_hooks = MagicMock()

    operations = types.ModuleType("aqt.operations")
    operations.CollectionOp = MagicMock()
    operations.QueryOp = MagicMock()

    qt = types.ModuleType("aqt.qt")
    qt.QTimer = MagicMock()
    qt.Qt = MagicMock()
    qt.QPoint = MagicMock()

    pyqt_core = types.ModuleType("PyQt6.QtCore")
    pyqt_core.QLocale = MagicMock()
    pyqt_core.Qt = MagicMock()
    pyqt_core.QTimer = MagicMock()

    sound = types.ModuleType("aqt.sound")
    sound.av_player = MagicMock()

    anki_mod = types.ModuleType("anki")
    anki_utils = types.ModuleType("anki.utils")
    anki_utils.strip_html = lambda s: s
    anki_mod.utils = anki_utils

    ba_pkg = types.ModuleType("betteranki")
    ba_pkg.__path__ = [str(root / "betteranki")]

    collection_mod = types.ModuleType("betteranki.collection")
    collection_mod.history = MagicMock(return_value={"rows": [], "today": None})

    lookup_mod = types.ModuleType("betteranki.lookup")
    lookup_mod.CHATS = {"ChatGPT": "https://chatgpt.com/", "Claude": "https://claude.ai/new"}
    lookup_mod.ENGINES = {"Google": "https://www.google.com/search?q="}
    lookup_mod.plain = lambda s: s

    def targets(prefs):
        if prefs.get("webSearch"):
            yield "web", prefs.get("engine", "Google")
        if prefs.get("askAI"):
            for name in lookup_mod.CHATS:
                if prefs.get("also" + name):
                    yield name, name

    lookup_mod.targets = targets

    voice_pkg = types.ModuleType("betteranki.voice")
    voice_pkg.__path__ = [str(root / "betteranki" / "voice")]

    stubs = {
        "aqt": aqt,
        "aqt.operations": operations,
        "aqt.qt": qt,
        "aqt.sound": sound,
        "PyQt6": types.ModuleType("PyQt6"),
        "PyQt6.QtCore": pyqt_core,
        "anki": anki_mod,
        "anki.utils": anki_utils,
        "betteranki": ba_pkg,
        "betteranki.collection": collection_mod,
        "betteranki.lookup": lookup_mod,
        "betteranki.voice": voice_pkg,
    }
    with patch.dict(sys.modules, stubs):
        from betteranki.voice import actions, audio

    return actions, audio, mw


actions, audio, mw = load_actions()


class SpeechTests(unittest.TestCase):
    def test_wait_for_card_then_use_selected_voice_once(self):
        owner = types.SimpleNamespace(active=True, config={"speaker": "Study voice"})
        output = audio.Audio(owner)
        tts = output.tts = MagicMock()
        speaker = MagicMock()
        speaker.name.return_value = "Study voice"
        tts.availableVoices.return_value = [speaker]
        with (
            patch.object(output, "card_audio", side_effect=[True, False]),
            patch.object(output, "speaking", return_value=False),
        ):
            output.say("Read this card")
            output.play()
            tts.say.assert_not_called()
            output.play()
            output.play()
            tts.setVoice.assert_called_once_with(speaker)
            tts.say.assert_called_once_with("Read this card")

    def test_interrupt_discards_queued_speech(self):
        output = audio.Audio(types.SimpleNamespace(active=True))
        output.tts = MagicMock()
        with patch.object(output, "speaking", return_value=True):
            output.say("Previous card")
            output.interrupt()
            output.play()
            output.tts.stop.assert_called_once()
            output.tts.say.assert_not_called()
        spoken = "The correct answer is the last item added."
        self.assertEqual(audio.remove_echo("The last item added", spoken), "")
        heard = audio.remove_echo("Last item added. Stop, show answer.", spoken)
        self.assertEqual(actions.direct(heard, False), ("show", {}))

    def test_voices_returns_four_curated_voices_and_previews_samantha_default(self):
        owner = types.SimpleNamespace(active=False, config={"speaker": "", "language": ""})
        output = audio.Audio(owner)
        tts = output.tts = MagicMock()
        tts.locale.return_value = "en_US"
        by_locale = {}
        def make_voice(name):
            v = MagicMock()
            v.name.return_value = name
            return v
        for loc, names in [
            ("en_US", ["Albert", "Bad News", "Bubbles", "Fred", "Good News", "Samantha"]),
            ("en_AU", ["Karen"]),
            ("en_IE", ["Moira"]),
            ("en_GB", ["Daniel"]),
            ("en_IN", ["Rishi"]),
        ]:
            by_locale[loc] = [make_voice(n) for n in names]
        current = ["en_US"]
        tts.setLocale.side_effect = lambda loc: current.__setitem__(0, str(loc))
        tts.availableVoices.side_effect = lambda: by_locale.get(current[0], [])
        with patch.object(audio, "QLocale", lambda tag: tag):
            result = output.voices()
            self.assertEqual(result, ["Karen", "Moira", "Daniel", "Rishi"])
            output.preview_voice("")
            self.assertEqual(tts.setVoice.call_args.args[0].name(), "Samantha")
            tts.stop.assert_called_once()
            tts.say.assert_called_once_with("The quick brown fox jumps over the lazy dog.")


class DeckObj:
    def __init__(self, did, name):
        self.id = did
        self.name = name


class FakePanel:
    def __init__(self):
        self.shown = []

    def choices(self, decks, *, selected=None):
        self.shown = list(decks)


class FakeHarness(actions.Actions):
    def __init__(self, deck_list):
        self.deck_list = list(deck_list)
        self.decks = []
        self._decks_context = None
        self.panel = FakePanel()
        self.audio = MagicMock()
        self.active = True
        self.dead = False
        self.pending = None
        self.awaiting = None
        self.last_grade = None
        self.restoring = None
        self.selection_request = None
        self.permissions = {k: True for k in actions.LABELS}
        self.permissions["get_settings"] = True
        self.permissions["update_settings"] = False
        self.config = {"enabled": True, "askDefault": ""}
        self.app_options = {"passFail": (False, True), "showFacts": (False, True)}
        self.events = []
        self.studied = []

        self.app = MagicMock()
        self.app.syncing = False
        self.app.settings_open = False
        self.app.pending_page = None
        self.app.selecting_deck = False
        self.app.lookup_panel = None
        self._prefs = {
            "passFail": False,
            "showFacts": False,
            "webSearch": True,
            "engine": "Google",
            "askAI": True,
            "alsoChatGPT": True,
            "alsoClaude": False,
        }
        self.app.prefs.side_effect = lambda: dict(self._prefs)
        self.app.conf = self._prefs
        self.app.study.side_effect = self._study
        self.set_decks(deck_list)

    def set_decks(self, deck_list):
        self.deck_list = list(deck_list)
        mw.col.decks.all_names_and_ids.return_value = [DeckObj(d, n) for d, n in self.deck_list]
        mapping = dict(self.deck_list)
        mw.col.decks.name.side_effect = lambda did: mapping[int(did)]

    def _study(self, did, cb, *, valid):
        assert valid()
        self.studied.append(int(did))
        mw.col.decks.get_current_id.return_value = int(did)
        cb()

    def allowed(self, name):
        return self.config["enabled"] and self.permissions.get(name, False)

    def begin(self, name, args):
        entry = {
            "kind": "tool",
            "label": actions.LABELS[name],
            "tool": name,
            "status": "running",
            "args": args,
        }
        self.pending = entry
        self.events.append(entry)
        return entry

    def finish(self, entry, detail="", *, failed=False, read=False, display=False):
        if self.pending is entry:
            self.pending = self.awaiting = None
        entry.update(status="failed" if failed else "done", detail=str(detail))

    def fail(self, entry, exc):
        self.finish(entry, str(exc), failed=True)

    def respond(self, text):
        self.events.append({"kind": "assistant", "text": text})

    def record(self, event):
        self.events.append(dict(event))


DECKS = [
    (10, "Languages"),
    (11, "Languages::Italian"),
    (12, "Languages::Portuguese"),
    (20, "Knowledge Base::SWE::Python"),
    (21, "Knowledge Base::SWE::Databases"),
    (22, "Knowledge Base::Linear Algebra"),
    (23, "Biology::Python"),
]


class VoiceActionsSafetyTest(unittest.TestCase):
    def setUp(self):
        mw.state = "deckBrowser"
        mw.reviewer.card = None
        mw.reviewer.state = "question"
        mw.app.activeModalWidget.return_value = None
        mw.col.decks.get_current_id.return_value = 1
        mw.col.sched.answerButtons.return_value = 4
        mw.reviewer._answerCard.reset_mock()
        mw.reviewer.onEnterKey.reset_mock()
        mw.web.selectedText.return_value = ""
        actions.CollectionOp.reset_mock()
        self.h = FakeHarness(DECKS)

    def run_action(self, name, args=None, spoken=""):
        self.h.execute(name, args or {}, spoken)
        return self.h.events[-1]

    # --- Direct parsing ---

    def test_direct_guards_questions_quotes_and_negations(self):
        self.assertIsNone(actions.direct("Good?", False))
        self.assertIsNone(actions.direct('"good"', False))
        self.assertIsNone(actions.direct("'easy'", False))
        self.assertIsNone(actions.direct("Don't mark it easy", False))
        self.assertIsNone(actions.direct("Not good", False))
        self.assertIsNone(actions.direct("Undo?", False))
        self.assertIsNone(actions.direct('"undo"', False))
        self.assertIsNone(actions.direct("Don't undo", False))
        self.assertIsNone(actions.direct("number 2?", True))
        self.assertIsNone(actions.direct("yes?", True))
        self.assertIsNone(actions.direct("not number 2", True))
        self.assertIsNone(actions.direct("no 2", True))
        self.assertIsNone(actions.direct("no one", True))
        self.assertEqual(actions.direct("This was good", False), ("rate", {"rating": "good"}))
        self.assertEqual(actions.direct("Undo my last answer", False), ("undo", {}))
        self.assertEqual(actions.direct("Undo the previous rating", False), ("undo", {}))
        self.assertEqual(actions.direct("no, I meant the second one", True), ("decks", {"query": "2"}))
        self.assertEqual(actions.direct("actually, option 3", True), ("decks", {"query": "3"}))

    def test_flag_conditions_and_permissions(self):
        mw.state = "review"
        card = mw.reviewer.card = MagicMock()
        card.user_flag.return_value = 1
        set_flag = mw.reviewer.set_flag_on_current_card
        set_flag.reset_mock()
        self.assertEqual(self.run_action("get_flag")["detail"], "Red flag")
        for index, color in enumerate(actions.FLAGS[1:], 1):
            text = f"Flag this card {color}"
            name, args = actions.direct(text, False)
            self.assertEqual(self.run_action(name, args, text)["status"], "done")
            if index == 1:
                set_flag.assert_not_called()
            else:
                set_flag.assert_called_once_with(index)
            set_flag.reset_mock()
        text = "If it has a red flag, remove it"
        name, args = actions.direct(text, False)
        self.assertEqual(args, {"color": "none", "if_flag": "red"})
        self.h.permissions["get_flag"] = False
        self.assertEqual(self.run_action(name, args, text)["status"], "failed")
        self.h.permissions["get_flag"] = True
        self.assertEqual(self.run_action(name, {"color": "none"}, text)["status"], "failed")
        card.user_flag.return_value = 4
        self.assertIn("No change", self.run_action(name, args, text)["detail"])
        set_flag.assert_not_called()
        card.user_flag.return_value = 1
        self.run_action(name, args, text)
        set_flag.assert_called_once_with(0)

    def test_start_uses_the_visible_deck_overview(self):
        self.h.app.is_native.return_value = False
        self.h.dashboard_page = "Deck"
        self.h.dashboard_deck = 20
        previous = self.h.snapshot()
        self.h.dashboard_deck = 21
        self.assertNotEqual(previous, self.h.snapshot())
        self.run_action("start")
        self.assertEqual(self.h.studied, [21])

    def test_visible_page_controls_card_access(self):
        self.h.app.is_native.return_value = False
        self.h.dashboard_page = "Browse"
        before = self.h.snapshot()
        self.assertEqual(self.h.context()["page"], "Browse")
        self.h.dashboard_page = "Stats"
        self.assertNotEqual(before, self.h.snapshot())
        mw.state = "review"
        mw.reviewer.card = MagicMock()
        self.h.secondary_page = "Browser"
        self.assertEqual(self.h.context()["side"], "")
        for name in (*actions.CARD_ACTIONS, "show", "rate", "browser_open", "ask", "search"):
            self.assertIn("Study", self.run_action(name)["detail"])
        self.h.app.study_browser.assert_not_called()
        self.h.secondary_page = None
        self.assertEqual(self.h.current_page(), "review")

    def test_card_actions_need_study_and_explicit_commands(self):
        for name in actions.CARD_ACTIONS:
            self.assertIn("Study", self.run_action(name)["detail"])
        mw.state = "review"
        card = mw.reviewer.card = MagicMock()
        card.user_flag.return_value = 0
        card.note().has_tag.return_value = True
        mark = mw.reviewer.toggle_mark_on_current_note
        bury = mw.reviewer.bury_current_card
        mark.reset_mock()
        bury.reset_mock()
        for text in ("Don't bury it", "Bury this card?", '"bury this card"', "Show answer"):
            self.assertEqual(self.run_action("bury_card", {}, text)["status"], "failed")
        bury.assert_not_called()
        text = "Bury this card if it has no flag"
        self.run_action(*actions.direct(text, False), text)
        bury.assert_called_once_with()
        self.run_action("mark_card", {"action": "mark"}, "mark this card")
        mark.assert_not_called()
        self.run_action("mark_card", {"action": "unmark"}, "unmark this card")
        mark.assert_called_once_with()
        self.assertEqual(actions.direct("Mark it good", False), ("rate", {"rating": "good"}))

    def test_playback_commands_are_idempotent(self):
        mw.state = "review"
        mw.reviewer.card = MagicMock()
        pause = mw.reviewer.on_pause_audio
        pause.reset_mock()
        self.h.audio.has_player.return_value = False
        self.assertEqual(self.run_action("pause_audio", {}, "Pause audio")["status"], "failed")
        self.h.audio.has_player.return_value = True
        self.h.audio.paused = False
        self.run_action("pause_audio", {}, "Pause audio")
        self.h.audio.paused = True
        self.run_action("pause_audio", {}, "Pause audio")
        pause.assert_called_once_with()
        self.run_action("pause_audio", {}, "Resume audio")
        self.assertEqual(pause.call_count, 2)
        self.assertEqual(actions.direct("Replay the audio", False), ("replay_audio", {}))

    # --- Deck selection ---

    def test_rejects_stale_or_absent_numbered_choices(self):
        # Empty choice list
        for q, spoken in [
            ("2", "2"),
            ("number 2", "number 2"),
            ("second", "second"),
            ("yes", "yes"),
            ("no", "no"),
        ]:
            with self.subTest(q=q):
                ev = self.run_action("decks", {"query": q}, spoken)
                self.assertEqual(ev["status"], "failed")
                self.assertFalse(self.h.studied)

        # Renamed/deleted deck invalidates displayed numbered list
        ev = self.run_action("decks", {"query": "Languages"})
        self.assertEqual(ev["status"], "done")
        self.assertEqual(len(self.h.decks), 3)
        renamed = [(d, "Languages::Italiano" if d == 11 else n) for d, n in DECKS]
        self.h.set_decks(renamed)
        ev = self.run_action("decks", {"query": "2"}, "number 2")
        self.assertEqual(ev["status"], "failed")
        self.assertEqual(self.h.decks, [])
        self.assertEqual(self.h.panel.shown, [])
        self.assertFalse(self.h.studied)

        # Screen change invalidates displayed list
        self.h.set_decks(DECKS)
        self.run_action("decks", {"query": "Languages"})
        mw.state = "review"
        mw.reviewer.card = types.SimpleNamespace(id=99)
        ev = self.run_action("decks", {"query": "1"}, "number 1")
        self.assertEqual(ev["status"], "failed")
        self.assertEqual(self.h.decks, [])
        self.assertFalse(self.h.studied)

    def test_share_only_requested_lookup(self):
        args = {"provider": "Claude"}
        actions.check_lookup("ask", args, "Ask AI about this card")
        self.assertNotIn("provider", args)
        actions.check_lookup("ask", args, "Ask Chat GPT about the question")
        self.assertEqual(args["provider"], "ChatGPT")
        for name, text in [
            ("ask", "How am I doing?"),
            ("ask", "Don't ask Claude"),
            ("ask", "Ask Claude and ChatGPT"),
            ("search", "Search the whole answer"),
            ("search", "Show the answer"),
        ]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                actions.check_lookup(name, {}, text)
        self.assertEqual(
            actions.direct("Ask Claude about the answer only", False),
            ("ask", {"provider": "Claude", "scope": "answer"}),
        )
        self.assertEqual(actions.direct("Find a deck", False), ("find_deck", {}))

    def test_show_all_decks(self):
        name, args = actions.direct("Show all decks", False)
        self.run_action(name, args, "Show all decks")
        self.assertEqual(self.h.decks, DECKS[:5])
        self.assertFalse(self.h.studied)

    def test_numbered_choice_requires_matching_spoken_number(self):
        self.run_action("decks", {"query": "Languages"})
        ev = self.run_action("decks", {"query": "2"}, "Italian")
        self.assertEqual(ev["status"], "failed")
        self.assertFalse(self.h.studied)
        # Out of range keeps current list visible
        ev = self.run_action("decks", {"query": "9"}, "number 9")
        self.assertEqual(ev["status"], "failed")
        self.assertEqual(len(self.h.decks), 3)
        # Ambiguous confirm keeps current list visible and asks which one (not an error)
        ev = self.run_action("decks", {"query": "yes"}, "yes")
        self.assertEqual(ev["status"], "done")
        self.assertIn("Which deck", ev["detail"])
        self.assertEqual(len(self.h.decks), 3)
        ev = self.run_action("decks", {"query": "yes"}, "Go ahead")
        self.assertEqual(ev["status"], "done")
        self.assertIn("Which deck", ev["detail"])
        self.assertEqual(len(self.h.decks), 3)

    def test_ordinal_options_and_deck_menu_commands(self):
        # Ordinal phrases including STT slip "Day 2nd option." and "I wanted the second option."
        self.assertEqual(actions.direct("Day 2nd option.", True), ("decks", {"query": "2"}))
        self.assertEqual(actions.direct("I wanted the second option.", True), ("decks", {"query": "2"}))
        self.assertEqual(actions.direct("2nd option", True), ("decks", {"query": "2"}))
        self.assertIsNone(actions.direct("option 1 or option 2", True))
        self.assertIsNone(actions.direct("don't pick the 2nd option", True))

        # Selecting option 2 works both directly and via LLM query="2"
        self.run_action("decks", {"query": "Languages"})
        self.assertEqual(self.h.events[-1]["options"], [
            "1. Languages",
            "2. Languages::Italian",
            "3. Languages::Portuguese",
        ])
        ev = self.run_action("decks", {"query": "2", "suggestions": []}, "Day 2nd option.")
        self.assertEqual(ev["status"], "done")
        self.assertEqual(self.h.studied, [11])

        # Multilingual affirmative on single deck opens it
        for phrase in ("Go ahead", "that works", "Okay, that works", "si, va bene", "ja, mach das", "oui, vas-y", "tamam", "好的", "はい"):
            with self.subTest(phrase=phrase):
                self.h.studied.clear()
                self.run_action("decks", {"query": "Italian"})
                name, args = actions.direct(phrase, True)
                self.assertEqual((name, args), ("decks", {"query": "yes"}))
                ev = self.run_action(name, args, phrase)
                self.assertEqual(ev["status"], "done")
                self.assertEqual(self.h.studied, [11])

        # "Okay, forget about the deck." dismisses the deck menu cleanly
        self.run_action("decks", {"query": "Languages"})
        name, args = actions.direct("Okay, forget about the deck.", True)
        self.assertEqual((name, args), ("decks", {"query": "no"}))
        ev = self.run_action(name, args, "Okay, forget about the deck.")
        self.assertEqual(ev["status"], "done")
        self.assertEqual(ev["detail"], "Okay, got it.")
        self.assertFalse(self.h.decks)

        # "Open the deck" returns to previous review deck when multiple options are shown
        mw.state = "review"
        mw.reviewer.card = types.SimpleNamespace(id=5)
        mw.col.decks.get_current_id.return_value = 11
        self.h.studied.clear()
        self.run_action("decks", {"query": "Languages"})
        ev = self.run_action(*actions.direct("Open the deck", True), "Open the deck")
        self.assertEqual(ev["status"], "done")
        self.assertIn("Languages::Italian", ev["detail"])
        self.assertFalse(self.h.decks)

        # "Open the deck" returns to the deck list if that was the previous view
        mw.state = "deckBrowser"
        mw.reviewer.card = None
        self.run_action("decks", {"query": "Languages"})
        ev = self.run_action(*actions.direct("Open the deck", True), "Open the deck")
        self.assertEqual(ev["status"], "done")
        self.assertEqual(ev["detail"], "Back to the deck list.")
        self.assertFalse(self.h.decks)

        # "Open the deck" accepts a single proposed deck
        self.h.studied.clear()
        self.run_action("decks", {"query": "Italian"})
        ev = self.run_action(*actions.direct("Open the deck", True), "Open the deck")
        self.assertEqual(ev["status"], "done")
        self.assertEqual(self.h.studied, [11])

        # "Open the previous deck" cancels a single proposed deck and returns to previous view
        self.h.studied.clear()
        self.run_action("decks", {"query": "Italian"})
        ev = self.run_action(*actions.direct("Open the previous deck", True), "Open the previous deck")
        self.assertEqual(ev["status"], "done")
        self.assertEqual(ev["detail"], "Back to the deck list.")
        self.assertFalse(self.h.studied)

        # "Yeah, okay, but this is not the document; let's try to search this more." shows unseen decks
        many = [(i, f"Topic::Deck {i}") for i in range(1, 9)]
        self.h.set_decks(many)
        self.run_action("decks", {"query": "Topic"})
        first_ids = {d for d, _ in self.h.decks}
        self.assertEqual(len(first_ids), 5)
        phrase = "Yeah, okay, but this is not the document; let's try to search this more."
        name, args = actions.direct(phrase, True)
        self.assertEqual((name, args), ("decks", {"query": "more"}))
        ev = self.run_action(name, args, phrase)
        self.assertEqual(ev["status"], "done")
        second_ids = {d for d, _ in self.h.decks}
        self.assertEqual(len(second_ids), 3)
        self.assertFalse(first_ids & second_ids)
        # Exhausting all matches clears the menu cleanly
        ev = self.run_action("decks", {"query": "more"}, "search more")
        self.assertEqual(ev["status"], "done")
        self.assertIn("No more decks", ev["detail"])
        self.assertFalse(self.h.decks)
        self.h.set_decks(DECKS)

    def test_deck_literally_named_number_still_searchable_without_marker(self):
        self.h.set_decks([(50, "2")])
        ev = self.run_action("decks", {"query": "2"}, "2")
        self.assertEqual(ev["status"], "done")
        self.assertEqual(ev["detail"], "Study this deck?")
        self.assertEqual(self.h.decks, [(50, "2")])
        self.assertFalse(self.h.studied)
        # Explicit "number 2" marker is rejected when no list is shown
        self.h.decks = []
        ev = self.run_action("decks", {"query": "2"}, "number 2")
        self.assertEqual(ev["status"], "failed")

    def test_single_result_requires_confirmation_and_named_selection(self):
        ev = self.run_action("decks", {"query": "Italian"})
        self.assertEqual(ev["status"], "done")
        self.assertEqual(ev["detail"], "Study this deck?")
        self.assertEqual(self.h.decks, [(11, "Languages::Italian")])
        self.assertFalse(self.h.studied)

        # Hallucinated confirm does not open the deck
        ev = self.run_action("decks", {"query": "yes"}, "maybe")
        self.assertEqual(ev["status"], "failed")
        self.assertFalse(self.h.studied)

        # Programmatic confirm (empty spoken) opens it
        ev = self.run_action("decks", {"query": "yes"}, "")
        self.assertEqual(ev["status"], "done")
        self.assertEqual(self.h.studied, [11])

        # Exact named selection from multiple choices opens the deck
        self.h.studied.clear()
        self.run_action("decks", {"query": "Languages"})
        ev = self.run_action("decks", {"query": "Languages::Portuguese"}, "Languages::Portuguese")
        self.assertEqual(ev["status"], "done")
        self.assertEqual(self.h.studied, [12])

        # Negated named selection is rejected
        self.h.studied.clear()
        self.run_action("decks", {"query": "Languages"})
        ev = self.run_action("decks", {"query": "Languages::Portuguese"}, "don't pick Languages::Portuguese")
        self.assertEqual(ev["status"], "failed")
        self.assertFalse(self.h.studied)

        # Questioned named selection asks for confirmation instead of opening
        ev = self.run_action("decks", {"query": "Languages::Portuguese"}, "Languages::Portuguese?")
        self.assertEqual(ev["status"], "done")
        self.assertEqual(ev["detail"], "Study this deck?")
        self.assertEqual(self.h.decks, [(12, "Languages::Portuguese")])
        self.assertFalse(self.h.studied)

    def test_ranked_deck_suggestions_and_rejection(self):
        names = [f"Course::{i}" for i in range(8)]
        self.h.set_decks(list(enumerate(names, 10)))
        self.assertEqual(self.h.context("Find a deck")["available_decks"], names)
        self.run_action("decks", {"query": "course", "suggestions": ["Unknown", names[4], names[4], names[3]]})
        self.assertEqual(self.h.decks, [(14, names[4]), (13, names[3])])
        self.run_action("decks", {"query": "no"}, "no")
        self.assertFalse(self.h.decks)
        self.assertFalse(self.h.studied)
        self.run_action("decks", {"query": "Course"})
        self.assertEqual(len(self.h.decks), 5)
        self.assertEqual(self.run_action("decks", {"query": "6"}, "six")["status"], "failed")
        self.assertFalse(self.h.studied)

    def test_select_unambiguous_leaf_by_voice(self):
        self.run_action("decks", {"query": "Languages"})
        self.run_action("decks", {"query": "Portuguese"}, "Portuguese")
        self.assertEqual(self.h.studied, [12])

    def test_deck_corrections_and_refinements(self):
        self.run_action("decks", {"query": "Languages"})
        # Correction to sibling
        ev = self.run_action("decks", {"query": "no, not Italian, Portuguese"}, "no, not Italian, Portuguese")
        self.assertEqual(ev["status"], "done")
        self.assertEqual(ev["detail"], "Study this deck?")
        self.assertEqual(self.h.decks, [(12, "Languages::Portuguese")])
        self.assertFalse(self.h.studied)

        # Correction to another branch
        ev = self.run_action("decks", {"query": "actually, Linear Algebra"}, "actually, Linear Algebra")
        self.assertEqual(ev["status"], "done")
        self.assertEqual(ev["detail"], "Study this deck?")
        self.assertEqual(self.h.decks, [(22, "Knowledge Base::Linear Algebra")])

        # "instead" and "the ... one"
        ev = self.run_action("decks", {"query": "Databases instead"}, "Databases instead")
        self.assertEqual(ev["status"], "done")
        self.assertEqual(self.h.decks, [(21, "Knowledge Base::SWE::Databases")])

        ev = self.run_action("decks", {"query": "the Italian one"}, "the Italian one")
        self.assertEqual(ev["status"], "done")
        self.assertEqual(self.h.decks, [(11, "Languages::Italian")])

        # Disambiguating duplicate leaf names with "under"
        ev = self.run_action("decks", {"query": "Python"})
        self.assertEqual(len(self.h.decks), 2)
        ev = self.run_action("decks", {"query": "the one under SWE"}, "the one under SWE")
        self.assertEqual(ev["status"], "done")
        self.assertEqual(ev["detail"], "Study this deck?")
        self.assertEqual(self.h.decks, [(20, "Knowledge Base::SWE::Python")])

        # Pure negation with no replacement fails safely
        ev = self.run_action("decks", {"query": "not Python"}, "not Python")
        self.assertEqual(ev["status"], "failed")
        self.assertEqual(self.h.decks, [(20, "Knowledge Base::SWE::Python")])

        # Punctuation-only query never dumps all decks
        ev = self.run_action("decks", {"query": "!!!"})
        self.assertEqual(ev["status"], "failed")
        self.assertEqual(self.h.decks, [])

    def test_matches_avoids_substring_false_positives_and_matches_leaf_typos(self):
        self.assertEqual(actions.matches("on", DECKS), [])
        self.assertEqual(actions.matches("a", DECKS), [])
        self.assertEqual(actions.matches("italan", DECKS), [(11, "Languages::Italian")])
        self.assertEqual(actions.matches("pythn", DECKS)[0], (20, "Knowledge Base::SWE::Python"))

    # --- Ratings & undo guards ---

    def test_rate_guards_reveal_scale_negation_and_invention(self):
        mw.state = "review"
        mw.reviewer.card = types.SimpleNamespace(id=1)
        mw.reviewer.state = "question"

        ev = self.run_action("rate", {"rating": "good"}, "good")
        self.assertEqual(ev["status"], "failed")
        self.assertIn("show the answer first", ev["detail"])
        mw.reviewer._answerCard.assert_not_called()

        mw.reviewer.state = "answer"
        for args, spoken in [
            ({"rating": "easy"}, "Don't mark it easy"),
            ({"rating": "good"}, "good?"),
            ({"rating": "good"}, '"good"'),
            ({"rating": "easy"}, "good"),
            ({"rating": "good"}, ""),
            ({"rating": "pass"}, "pass"),
        ]:
            with self.subTest(args=args, spoken=spoken):
                ev = self.run_action("rate", args, spoken)
                self.assertEqual(ev["status"], "failed")
                mw.reviewer._answerCard.assert_not_called()

        # Pass/Fail mode
        self.h._prefs["passFail"] = True
        ev = self.run_action("rate", {"rating": "good"}, "good")
        self.assertEqual(ev["status"], "failed")
        self.assertIn("pass, fail", ev["detail"])
        ev = self.run_action("rate", {"rating": "pass"}, "pass")
        self.assertEqual(mw.reviewer._answerCard.call_args.args, (3,))

    def test_undo_guards_negation_question_and_invention(self):
        mw.state = "review"
        mw.reviewer.card = types.SimpleNamespace(id=1)
        mw.col.decks.get_current_id.return_value = 11
        self.h.last_grade = (5, 1, {}, 11)

        for spoken in ["don't undo", "do not undo my last answer", "undo?", '"undo"', "show stats", "good"]:
            with self.subTest(spoken=spoken):
                ev = self.run_action("undo", {}, spoken)
                self.assertEqual(ev["status"], "failed")
                actions.CollectionOp.assert_not_called()

        # Valid spoken undo proceeds
        self.run_action("undo", {}, "Undo my last rating")
        actions.CollectionOp.assert_called_once()
        actions.CollectionOp.reset_mock()

        # Empty spoken (UI Undo button) proceeds
        self.run_action("undo", {}, "")
        actions.CollectionOp.assert_called_once()

    # --- Permissions for sharing / execution ---

    def test_permissions_for_execution_and_sharing(self):
        mw.state = "review"
        mw.reviewer.card = types.SimpleNamespace(id=7)
        mw.reviewer.state = "question"

        # Disabled tools fail
        ev = self.run_action("update_settings", {"name": "showFacts", "value": "true"})
        self.assertEqual(ev["status"], "failed")
        self.assertIn("disabled", ev["detail"])

        # Read-only get_settings succeeds while update_settings is disabled (including mcpEnabled)
        self.h.app.mcp.settings.return_value = {"enabled": False}
        ev = self.run_action("get_settings", {"name": "passFail"})
        self.assertEqual(ev["status"], "done")
        self.assertEqual(ev["detail"], "passFail · False")
        ev = self.run_action("get_settings", {"name": "mcpEnabled"})
        self.assertEqual(ev["status"], "done")
        self.assertEqual(ev["detail"], "mcpEnabled · False")

        # Enabled update_settings can toggle mcpEnabled
        self.h.permissions["update_settings"] = True
        ev = self.run_action("update_settings", {"name": "mcpEnabled", "value": "true"})
        self.assertEqual(ev["status"], "done")
        self.h.app.mcp.configure.assert_called_once_with("server", True)

        # Sharing unseen answer blocked when spoken text did not ask for it
        ev = self.run_action("ask", {"provider": "ChatGPT", "scope": "answer"}, "Ask ChatGPT")
        self.assertEqual(ev["status"], "failed")
        self.h.app.lookup.assert_not_called()

        # Async selection callback re-checks provider and screen state permissions
        captured = {}
        mw.web.page.return_value.runJavaScript.side_effect = lambda code, world, cb: captured.setdefault(
            "cb", cb
        )
        self.run_action("ask", {"provider": "ChatGPT", "selection": "stack"}, "Ask ChatGPT about stack")
        self.h._prefs["alsoChatGPT"] = False
        captured["cb"]("stack")
        self.assertEqual(self.h.events[-1]["status"], "failed")
        self.assertIn("unavailable", self.h.events[-1]["detail"])
        self.h.app.lookup.assert_not_called()

        # Async callback also fails if reviewer flips side
        captured.clear()
        self.h._prefs["alsoChatGPT"] = True
        self.run_action("ask", {"provider": "ChatGPT", "selection": "stack"}, "Ask ChatGPT about stack")
        mw.reviewer.state = "answer"
        captured["cb"]("stack")
        self.assertEqual(self.h.events[-1]["status"], "failed")
        self.h.app.lookup.assert_not_called()

    def test_ask_uses_default_ask_ai_when_provider_omitted(self):
        mw.state = "review"
        mw.reviewer.card = types.SimpleNamespace(id=7)
        mw.reviewer.state = "question"
        self.h._prefs["alsoClaude"] = True
        self.h.config["askDefault"] = "Claude"
        ev = self.run_action("ask", {}, "Ask AI")
        self.assertEqual(ev["status"], "done")
        self.h.app.lookup.assert_called_once()
        self.assertEqual(self.h.app.lookup.call_args.args[0], "Claude")
        # Unavailable saved default falls back cleanly to first enabled site
        self.h.app.lookup.reset_mock()
        self.h._prefs["alsoClaude"] = False
        ev = self.run_action("ask", {}, "Ask AI")
        self.assertEqual(ev["status"], "done")
        self.assertEqual(self.h.app.lookup.call_args.args[0], "ChatGPT")
        # Explicit spoken disabled provider still fails
        self.h.app.lookup.reset_mock()
        ev = self.run_action("ask", {"provider": "Claude"}, "Ask Claude")
        self.assertEqual(ev["status"], "failed")
        self.h.app.lookup.assert_not_called()


if __name__ == "__main__":
    unittest.main()
