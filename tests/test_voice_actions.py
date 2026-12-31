"""Targeted unit tests for voice action safety and deck selection logic."""

from pathlib import Path
import math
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
    qt.QDesktopServices = qt.QUrl = MagicMock()
    qt.QTimer = MagicMock()
    qt.Qt = MagicMock()
    qt.QPoint = MagicMock()

    pyqt_core = types.ModuleType("PyQt6.QtCore")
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

    panel = types.ModuleType("betteranki.voice.panel")
    panel.Panel = MagicMock()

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
        "betteranki.voice.panel": panel,
    }
    with patch.dict(sys.modules, stubs):
        from betteranki import voice
        from betteranki.voice import actions, audio

    return actions, audio, mw, voice


actions, audio, mw, voice = load_actions()


class VisibilityTests(unittest.TestCase):
    def setUp(self):
        self.v = v = voice.Voice.__new__(voice.Voice)
        v.config = dict(enabled=True, visibleOnly=True, wake=True, timeout=0)
        v.panel = MagicMock()
        v.panel.parentWidget.return_value = mw
        v.audio = MagicMock()
        v.store = MagicMock()
        v.store.connection.return_value = ("Local", "", "", "test")
        v.check = v.wake_model = MagicMock()
        v.active = v.processing = True
        v.visibility_paused = v.dead = v.history_dirty = False
        v.epoch = 1
        v.pending = v.thinking = None
        v.installs = {}
        v.recent = []
        v.last = 0
        v.next_visibility_check = 0
        self.platform = self.enterContext(patch.object(mw.app, "platformName", return_value="cocoa"))
        self.current = self.enterContext(patch.object(voice, "window_visible", return_value=False))
        self.enterContext(patch.dict(sys.modules, {"betteranki.desktop": MagicMock()}))

    def test_controller_cannot_grade_noise_or_send_card_on_browser_open(self):
        v = self.v
        v.config.update(language="en")
        v.decks = v.conversation = []
        v.allowed = lambda name: True
        v.snapshot = lambda: "same card"
        v.context = lambda *a, **kw: dict(page="review", side="answer", ratings=["hard", "good", "easy"])
        v.check_visibility = lambda: True
        v.record = MagicMock()
        v.execute = MagicMock()
        v.work = lambda run, done, fail: done(run())
        v.store.connection.return_value = ("OpenAI", "https://example.com/v1", "", "test")
        v.store.thinking_budget.return_value = {"value": ""}
        with patch.object(voice.providers, "request") as request:
            request.return_value = {"choices": [{"message": {"tool_calls": [
                {"function": {"name": "rate", "arguments": '{"rating":"good"}'}}
            ]}}]}
            for text in ("uh blargh", "Open the LLM browser", "Write Hard here"):
                v.answer(text)
                offered = [entry["function"]["name"] for entry in request.call_args.kwargs["json"]["tools"]]
                if text.startswith("Open"):
                    self.assertEqual(offered, ["browser_open"])
                elif text.startswith("Write"):
                    self.assertEqual(offered, ["rate"])
                else:
                    self.assertNotIn("rate", offered)
                self.assertEqual(v.execute.call_args.args[0], "reply")
                self.assertIn("repeat", v.execute.call_args.args[1]["text"])
                v.execute.reset_mock()

    def test_suspend_capture_and_resume_once(self):
        v = self.v
        v.tick()
        v.tick()
        self.assertFalse(v.listening())
        self.assertFalse(v.processing)
        self.assertEqual(v.epoch, 2)
        v.audio.stop.assert_called_once()
        self.current.return_value = True
        v.tick()
        v.tick()
        self.assertTrue(v.listening())
        v.audio.start.assert_called_once()
        self.assertTrue(v.active)

    def test_wake_guard_and_opt_out(self):
        v = self.v
        v.active = False
        v.listen()
        v.audio.start.assert_not_called()
        v.config["visibleOnly"] = False
        v.listen()
        v.audio.start.assert_called_once()

    def test_voice_tracks_panel_host_and_wake_checks_other_windows(self):
        host = MagicMock()
        self.v.panel.parentWidget.return_value = host
        self.current.side_effect = lambda widget, platform: widget is host
        for platform in ("cocoa", "windows", "xcb", "wayland"):
            self.platform.return_value = platform
            self.assertTrue(self.v.can_listen_here())
            self.current.assert_called_with(host, platform)
        self.v.active = False
        with patch.object(mw.app, "topLevelWidgets", return_value=[mw, host]):
            self.assertIs(self.v.visible_window(), host)

    def test_command_rechecks_visibility_before_next_capture_poll(self):
        self.current.return_value = True
        self.assertTrue(self.v.check_visibility(capture=True))
        self.current.return_value = False
        self.assertFalse(self.v.listening())
        self.v.audio.stop.assert_called_once()
        self.assertFalse(self.v.check_visibility(capture=True))


class TranscriptTests(unittest.TestCase):
    def test_preview_and_final_ignore_standalone_thanks(self):
        v = voice.Voice.__new__(voice.Voice)
        v.active = True
        v.dead = v.processing = v.previewing = False
        v.pending = v.finalizing = v.selection_request = v.thinking = None
        v.epoch = 1
        v.config = {"language": "en"}
        v.audio = MagicMock(pcm=bytearray())
        v.panel = MagicMock()
        v.store = MagicMock()
        v.store.connection.return_value = ("Local", "", "", "test")
        v.command = MagicMock()
        v.listening = lambda: True
        v.speech_terms = lambda: []
        v.work = lambda run, done, fail: done("Thank you!")
        v.preview(v.audio.pcm)
        v.panel.update_text.assert_called_once_with("Listening", v.panel.transcript.text())
        v.utterance(b"")
        v.command.assert_not_called()
        v.work = lambda run, done, fail: done("Good, thank you.")
        v.utterance(b"")
        v.command.assert_called_once_with("Good, thank you.")
        v.selection_request = "select"
        self.assertFalse(v.noise_transcript("Thank you!"))


class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.owner = MagicMock(active=True, processing=False, pending=None)
        self.mic = audio.Audio(self.owner)
        self.mic.card_audio = lambda: False
        state = patch.object(mw, "state", "review")
        state.start()
        self.addCleanup(state.stop)

    def test_wave_receives_live_speech_only(self):
        frame = audio.array("h", [800, -800] * 160).tobytes()
        self.mic.frame(bytes(len(frame)))
        self.owner.active = False
        self.mic.frame(frame)
        self.owner.active = True
        self.mic.card_audio = lambda: True
        self.mic.frame(frame)
        self.owner.panel.wave.feed.assert_not_called()
        self.mic.reset()
        self.mic.card_audio = lambda: False
        self.mic.frame(frame)
        self.owner.panel.wave.feed.assert_called_once_with(800)

    def test_quick_words_keep_onset_and_snapshot_across_device_reads(self):
        import io
        import wave

        for ms in (60, 100, 160, 300):
            with self.subTest(ms=ms):
                self.owner.reset_mock()
                # Quiet consonant followed by a short vowel, split across callbacks.
                word = audio.array("h", [150] * 640 + [512, -512] * (ms * 8)).tobytes()
                data = bytes(34880) + word + bytes(480 * 32)
                for offset in range(0, len(data), 498):
                    self.mic.capture(data[offset:offset + 498])
                self.owner.utterance.assert_not_called()
                self.mic.capture(bytes(20 * 32))
                self.owner.utterance.assert_called_once()
                wav, snapshot = self.owner.utterance.call_args.args
                self.assertIs(snapshot, self.owner.snapshot.return_value)
                self.assertFalse(self.owner.utterance.call_args.kwargs["playback"])
                with wave.open(io.BytesIO(wav)) as clip:
                    self.assertEqual(clip.getparams()[:3], (1, 2, 16000))
                    self.assertIn(word, clip.readframes(clip.getnframes()))
                    self.assertGreaterEqual(clip.getnframes(), 16000)
                self.owner.preview.assert_not_called()

    def test_noise_and_silence_do_not_trigger_or_interrupt(self):
        self.owner.processing = True
        self.mic.capture(audio.array("h", [1800] * 640).tobytes() + bytes(64000))
        self.owner.utterance.assert_not_called()
        self.owner.interrupt.assert_not_called()

    def test_repeated_clinks_do_not_interrupt_or_transcribe(self):
        self.owner.processing = True
        clink = audio.array("h", (
            int(9000 * math.exp(-i / 550) * math.sin(2 * math.pi * 3200 * i / 16000))
            for i in range(3200)
        )).tobytes()
        self.mic.capture((clink + bytes(3200)) * 3 + bytes(36000))
        self.owner.interrupt.assert_not_called()
        self.owner.preview.assert_not_called()
        self.owner.utterance.assert_not_called()

        # Preserve a high-frequency onset followed by a short vowel.
        vowel = audio.array("h", (int(1400 * math.sin(2 * math.pi * 220 * i / 16000))
                                  for i in range(960))).tobytes()
        self.mic.capture(clink[:1280] + vowel + bytes(16000))
        self.owner.utterance.assert_called_once()
        self.assertIn(vowel, self.owner.utterance.call_args.args[0])

    def test_long_request_retains_pause_and_partial_transcript(self):
        self.mic.capture(audio.array("h", ([900] * 640 + [1800] * 640) * 10).tobytes() + bytes(20000))
        self.owner.preview.assert_called_once()
        self.owner.utterance.assert_not_called()
        self.mic.capture(bytes(16000))
        self.owner.utterance.assert_called_once()

    def test_interrupt_while_thinking_or_querying_stats(self):
        for mode in ("processing", "stats"):
            self.mic.reset()
            self.owner.reset_mock()
            self.owner.processing = mode == "processing"
            self.owner.pending = {"tool": "stats"} if mode == "stats" else None
            word = audio.array("h", [600] * 640 + [1200] * 960).tobytes()
            self.mic.capture(word)
            self.owner.interrupt.assert_called_once_with(keep_audio=True)
            self.assertTrue(self.mic.pcm.endswith(word))

    def test_sustained_motor_noise_then_short_speech(self):
        import io
        import wave

        self.owner.processing = True
        motor = audio.array("h", (int(2800 * math.sin(2 * math.pi * 50 * i / 16000)
                                    + 350 * math.sin(2 * math.pi * 400 * i / 16000))
                                  for i in range(16000)))
        self.mic.capture(motor.tobytes() * 2)
        self.owner.interrupt.assert_not_called()
        self.owner.utterance.assert_not_called()
        self.owner.preview.assert_not_called()
        speech = audio.array("h", (x + int((1300 if i < 960 else 2500) * math.sin(2 * math.pi * 310 * i / 16000))
                                   for i, x in enumerate(motor[:2560])))
        self.mic.capture(speech.tobytes() + motor.tobytes())
        self.owner.interrupt.assert_called_once_with(keep_audio=True)
        self.owner.utterance.assert_called_once()
        with wave.open(io.BytesIO(self.owner.utterance.call_args.args[0])) as clip:
            samples = memoryview(clip.readframes(clip.getnframes())).cast("h")
            self.assertLess(max(map(abs, samples[4000:6000])), 1000)
            self.assertGreater(max(map(abs, samples[6400:9000])), 1600)

    def test_card_playback_only_marks_overlapping_words(self):
        word = audio.array("h", [900] * 1600).tobytes()
        self.mic.card_audio = lambda: True
        self.mic.capture(word)
        self.mic.card_audio = lambda: False
        self.mic.capture(bytes(16000))
        self.assertTrue(self.owner.utterance.call_args.kwargs["playback"])
        self.mic.card_audio = lambda: True
        self.mic.capture(bytes(16000))
        self.mic.card_audio = lambda: False
        self.mic.capture(word + bytes(16000))
        self.assertEqual(self.owner.utterance.call_count, 2)
        self.assertFalse(self.owner.utterance.call_args.kwargs["playback"])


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
        self.processing = False
        self.pending = None
        self.awaiting = None
        self.last_grade = None
        self.browser_history = []
        self.grade_time = 0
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

    def finish(self, entry, detail="", *, failed=False, display=False, answered=False):
        if self.pending is entry:
            self.pending = self.awaiting = None
        entry.update(status="failed" if failed else "done", detail=str(detail))

    def fail(self, entry, exc):
        self.finish(entry, str(exc), failed=True)

    def respond(self, text):
        self.events.append({"kind": "assistant", "text": text})

    def error(self, text):
        self.events.append({"kind": "error", "text": text})

    def record(self, event):
        self.events.append(dict(event))


class FakeCollectionOp:
    """Minimal synchronous CollectionOp double for exercising flag and undo callbacks."""

    def __init__(self, col, parent, op):
        self.col = col
        self.parent = parent
        self.op = op
        self._success = lambda _res: None
        self._failure = lambda _exc: None

    def success(self, fn):
        self._success = fn
        return self

    def failure(self, fn):
        self._failure = fn
        return self

    def run_in_background(self):
        try:
            result = self.op(self.col)
        except Exception as exc:
            self._failure(exc)
        else:
            self._success(result)


class FakeUndoCollection:
    """In-memory card flag + undo stack matching Anki's undo_status/undo contract."""

    def __init__(self, card):
        self.card = card
        self._flag = 0
        self._stack = []
        self._next_step = 1
        card.user_flag.side_effect = lambda: self._flag

    def set_user_flag_for_cards(self, flag, card_ids):
        self._stack.append(("flag", self._next_step, self._flag))
        self._flag = int(flag)
        step = self._next_step
        self._next_step += 1
        return {"step": step, "flag": self._flag, "card_ids": list(card_ids)}

    def push_other_action(self):
        self._stack.append(("other", self._next_step, None))
        self._next_step += 1

    def undo_status(self):
        if not self._stack:
            return types.SimpleNamespace(undo="", last_step=0)
        kind, step, _ = self._stack[-1]
        return types.SimpleNamespace(undo="Set Flag" if kind == "flag" else "Edit", last_step=step)

    def undo(self):
        kind, _, previous = self._stack.pop()
        if kind == "flag":
            self._flag = previous
        return {"undone": kind}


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

    def test_size_requests_are_explicit_and_follow_language(self):
        for command, expected in (
            ("I want you to increase the size of the text", "increase"),
            ("Could you make the text bigger?", "increase"),
            ("Please zoom out", "decrease"),
            ("Reduce the font size", "decrease"),
            ("Set the text size to extra small", "xs"),
            ("Set font size to X S", "xs"),
            ("Change the interface size to ninety percent", "s"),
            ("Reset the text size", "default"),
            ("Set zoom to 100%", "default"),
            ("Make the text large", "l"),
            ("Set interface size to XL", "xl"),
            ("Set the font size to one hundred and twenty percent", "xl"),
        ):
            self.assertEqual(actions.direct(command, False, "en-US"), ("set_size", {"size": expected}), command)
            self.assertIsNone(actions.direct(command, False, "it-IT"))
        for code, command in (("it", "Aumenta la dimensione del testo"), ("es", "Aumenta el tamaño del texto"),
                              ("fr", "Augmente la taille du texte"), ("pt", "Aumente o tamanho do texto"),
                              ("de", "Vergrößere die Schrift"), ("hu", "Növeld a betűméretet"),
                              ("pl", "Zwiększ rozmiar tekstu")):
            for language in (code, "auto"):
                self.assertEqual(actions.direct(command, False, language), ("set_size", {"size": "increase"}))
        for text in ("large", "Extra small", "110", "Enlarge the pet", "Don't increase the font",
                     "How do I zoom in?", '"zoom in"', "Set text size to 125%", "Scroll down a little",
                     "Search for font size", "Make the answer bigger", "Increase text size and rate good"):
            result = actions.direct(text, False)
            self.assertTrue(result is None or result[0] != "set_size", (text, result))

    def test_size_tool_permission_cannot_be_bypassed(self):
        self.h.permissions.update(set_size=False, update_settings=True)
        self.h.app_options["uiSize"] = ("default", "xs", "s", "l", "xl")
        self.assertEqual(self.run_action("set_size", {"size": "increase"})["status"], "failed")
        self.assertEqual(self.run_action("update_settings", {"name": "uiSize", "value": "xl"})["status"], "failed")
        self.h.app.change_size.assert_not_called()
        self.h.permissions.update(set_size=True, update_settings=False)
        self.assertEqual(self.run_action("set_size", {"size": "s"})["status"], "done")
        self.h.app.change_size.assert_called_once_with("s")

    def test_rating_languages_and_regional_variants(self):
        locales = ("en-US", "it-CH", "es-MX", "fr-CA", "pt-BR", "de-AT", "hu-HU", "pl-PL")
        for locale in (*locales, "EN", "en-AU", "en-GB", "en-NZ", "en_IN", "en-Latn-ZA", "pt-PT"):
            base = locale[:2].lower()
            for index, rating in enumerate((*actions.RATINGS, *actions.BINARY)):
                phrase = actions.RATING_LABELS[base][index]
                with self.subTest(locale=locale, phrase=phrase):
                    expected = ("rate", {"rating": rating})
                    for language in (locale, "", "Auto"):
                        self.assertEqual(actions.direct(phrase, False, language), expected)
                    foreign = "it-IT" if base == "en" else "en-AU"
                    self.assertIsNone(actions.direct(phrase, False, foreign))
                    self.assertIsNone(actions.direct(phrase, False, "et-EE"))

    def test_close_side_browser_shortcuts(self):
        for locale, *phrases in (
            ("en-US", "close browser", "close side panel", "close panel", "Please close the panel."),
            ("it-IT", "chiudi il browser", "chiudi il pannello laterale", "chiudi pannello"),
            ("es-ES", "cierra el navegador", "cierra el panel lateral", "cierra el panel"),
            ("fr-FR", "ferme le navigateur", "ferme le panneau latéral", "ferme le panneau"),
            ("pt-BR", "feche o navegador", "feche o painel lateral", "feche o painel"),
            ("de-DE", "Browser schließen", "schließe die Seitenleiste", "Panel schließen"),
            ("hu-HU", "zárd be a böngészőt", "zárd be az oldalpanelt", "zárd be a panelt"),
            ("pl-PL", "zamknij przeglądarkę", "zamknij panel boczny", "zamknij panel"),
        ):
            for phrase in phrases:
                with self.subTest(phrase=phrase):
                    for language in (locale, "Auto"):
                        self.assertEqual(actions.direct(phrase, False, language), ("browser_close", {}))
                    self.assertIsNone(actions.direct(phrase, False, "it" if locale == "en-US" else "en"))
        for phrase in ("close browser?", '"close panel"', "don't close side panel"):
            self.assertIsNone(actions.direct(phrase, False))
        self.assertEqual(actions.direct("close assistant", False), ("close", {}))

    def test_close_panel_dismisses_lookup_browser(self):
        mw.state = "review"
        mw.reviewer.card = MagicMock()
        browser = self.h.app.lookup_panel = MagicMock()
        self.run_action(*actions.direct("close panel", False), "close panel")
        browser.dismiss.assert_called_once_with()

    def test_small_scroll_shortcuts_and_free_form_followups(self):
        for locale, study, browser, up, down, followup in (
            ("en-US", "scroll {}", "scroll browser {}", "up", "down", "more down"),
            ("en-US", "scroll {}", "scroll browser {}", "above", "below", "more above"),
            ("it-IT", "scorri {}", "scorri {} nel browser", "su", "giù", "ancora più su"),
            ("es-ES", "desplázate hacia {}", "desplázate hacia {} en el navegador", "arriba", "abajo", "más abajo"),
            ("fr-FR", "fais défiler vers {}", "fais défiler le navigateur vers {}", "le haut", "le bas", "plus haut"),
            ("pt-BR", "role para {}", "role o navegador para {}", "cima", "baixo", "mais para baixo"),
            ("de-DE", "scroll nach {}", "scroll im Browser nach {}", "oben", "unten", "weiter nach oben"),
            ("hu-HU", "görgess {}", "görgess {} a böngészőben", "fel", "le", "még lejjebb"),
            ("pl-PL", "przewiń {}", "przewiń {} w przeglądarce", "w górę", "w dół", "jeszcze wyżej"),
        ):
            for language in (locale, "Auto"):
                with self.subTest(language=language, locale=locale):
                    for tool, template in (("scroll", study), ("browser_scroll", browser)):
                        for direction, word in (("up", up), ("down", down)):
                            self.assertEqual(actions.direct(template.format(word), False, language),
                                             (tool, {"direction": direction, "amount": "small"}))
                    self.assertIsNone(actions.direct(followup, False, language))
        for phrase in ("more up", "scroll down more", "scroll browser up a lot", "scroll to the bottom"):
            self.assertIsNone(actions.direct(phrase, False))

    def test_language_scopes_entire_commands(self):
        for language, phrases in {
            "en-GB": ("show answer", "undo", "search online", "ask AI", "red flag", "bury the card",
                      "mark this card", "pause audio", "open browser", "scroll down", "turn on pass fail",
                      "find a deck", "close assistant", "daily stats", "start studying", "replay audio"),
            "it-CH": ("mostra la risposta", "annulla", "cerca on line", "chiedi a Claude", "bandiera rossa",
                      "seppellisci la carta", "segna la carta", "metti in pausa l’audio", "per favore bene"),
            "es-AR": ("mostrar respuesta", "deshacer", "busca en internet", "pregunta a la IA", "bandera roja"),
            "fr-CA": ("afficher la réponse", "annuler", "cherche en ligne", "demande à Claude", "raté"),
            "pt-PT": ("mostrar resposta", "desfazer", "pesquise online", "pergunte à IA", "bandeira verde"),
            "de-CH": ("Antwort zeigen", "rückgängig", "online suchen", "KI fragen", "rote Flagge setzen"),
            "hu-HU": ("válasz megjelenítése", "visszavonás", "keress online", "keress AI-val", "nehéz"),
            "pl-PL": ("pokaż odpowiedź", "cofnij", "szukaj online", "zapytaj SI", "zakop tę fiszkę"),
        }.items():
            for phrase in phrases:
                with self.subTest(language=language, phrase=phrase):
                    action = actions.direct(phrase, False)
                    self.assertIsNotNone(action)
                    self.assertEqual(actions.direct(phrase, False, language), action)
                    other = "it" if language.startswith("en") else "en"
                    self.assertIsNone(actions.direct(phrase, False, other))
        for phrase in ("mark it bene", "questa era good", "good per favore", "please bene",
                       "add bandiera rossa", "flag rosso", "ask Claude about la risposta",
                       "cerca online answer", "search con AI", "bury questa carta"):
            with self.subTest(phrase=phrase):
                self.assertIsNotNone(actions.direct(phrase, False))
                for lang in ("en", "it"):
                    self.assertIsNone(actions.direct(phrase, False, lang))
        for lang in ("it", "fr"):
            self.assertEqual(actions.direct("facile", False, lang), ("rate", {"rating": "easy"}))
        self.assertIsNone(actions.direct("rate", False, "fr"))

    def test_deck_shortcuts_use_speech_language(self):
        for lang, yes, second in (
            ("en-NZ", "yes", "second option"), ("it-IT", "sì", "seconda opzione"),
            ("es-ES", "vale", "segunda opción"), ("fr-FR", "oui", "deuxième option"),
            ("pt-BR", "sim", "segunda opção"), ("de-DE", "ja", "zweite Option"),
            ("hu-HU", "igen", "második lehetőség"), ("pl-PL", "tak", "druga opcja"),
        ):
            with self.subTest(lang=lang):
                for phrase, query in ((yes, "yes"), (second, "2"), ("2", "2")):
                    self.assertEqual(actions.direct(phrase, True, lang), ("decks", {"query": query}))
                    if phrase != "2":
                        other = "it" if lang.startswith("en") else "en"
                        self.assertIsNone(actions.direct(phrase, True, other))
        self.assertIsNone(actions.direct("cancel", True, "it"))
        self.assertIsNone(actions.direct("annulla", True, "en"))

    def test_execution_rechecks_language_for_controller_calls(self):
        self.h.config["language"] = "en-NZ"
        self.run_action("decks", {"query": "Italian"})
        self.assertEqual(self.run_action("decks", {"query": "yes"}, "sì")["status"], "failed")
        self.assertFalse(self.h.studied)
        mw.state = "review"
        mw.reviewer.card = types.SimpleNamespace(id=1)
        mw.reviewer.state = "answer"
        for text in ("Bene", "Annulla", "Segna la carta", "Bandiera rossa", "Seppellisci la carta"):
            event = self.run_action(*actions.direct(text, False), text)
            self.assertEqual(event["status"], "failed")
        mw.reviewer._answerCard.assert_not_called()
        self.h.config["language"] = "it-CH"
        self.h._prefs["passFail"] = True
        self.assertIn("promossa, bocciata", self.run_action("rate", {"rating": "good"}, "Bene")["detail"])
        self.run_action("rate", {"rating": "pass"}, "Promossa")
        mw.reviewer._answerCard.assert_called_once_with(3)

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
        card.id = 42
        fake_col = FakeUndoCollection(card)
        fake_col._flag = 1
        mw.col.undo_status.side_effect = fake_col.undo_status
        with patch.object(
            actions, "CollectionOp", side_effect=lambda parent, op: FakeCollectionOp(fake_col, parent, op)
        ):
            self.assertEqual(self.run_action("get_flag")["detail"], "Red flag")
            for index, color in enumerate(actions.FLAGS[1:], 1):
                fake_col._flag = 1
                text = f"Flag this card {color}"
                name, args = actions.direct(text, False)
                self.assertEqual(self.run_action(name, args, text)["status"], "done")
                if index == 1:
                    self.assertEqual(fake_col._flag, 1)
                    self.assertFalse(fake_col._stack)
                else:
                    self.assertEqual(fake_col._flag, index)
                    fake_col._stack.clear()
            text = "If it has a red flag, remove it"
            name, args = actions.direct(text, False)
            self.assertEqual(args, {"color": "none", "if_flag": "red"})
            self.h.permissions["get_flag"] = False
            self.assertEqual(self.run_action(name, args, text)["status"], "failed")
            self.h.permissions["get_flag"] = True
            self.assertEqual(self.run_action(name, {"color": "none"}, text)["status"], "failed")
            fake_col._flag = 4
            self.assertIn("No change", self.run_action(name, args, text)["detail"])
            self.assertEqual(fake_col._flag, 4)
            fake_col._flag = 1
            self.run_action(name, args, text)
            self.assertEqual(fake_col._flag, 0)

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

    def test_none_of_those_dismisses_or_replaces_suggestions(self):
        for phrase in ("No, it's none of those.", "None of these", "No, none of them"):
            self.run_action("decks", {"query": "Languages"})
            self.assertEqual(actions.direct(phrase, True), ("decks", {"query": "no"}))
            self.run_action(*actions.direct(phrase, True), phrase)
            self.assertFalse(self.h.panel.shown)
        self.run_action("decks", {"query": "Languages"})
        phrase = "No, it's none of those, you actually try to search something else"
        self.assertIsNone(actions.direct(phrase, True))
        state = self.h.context(phrase)
        self.assertTrue(state["retry_deck_search"])
        self.assertEqual(state["deck_query"], "languages")
        self.assertTrue(set(state["choices"]).isdisjoint(state["available_decks"]))
        self.run_action("decks", {"query": "math", "suggestions": [
            "Languages::Italian", "Knowledge Base::Linear Algebra"
        ]}, phrase)
        self.assertEqual(self.h.panel.shown, [(22, "Knowledge Base::Linear Algebra")])
        self.run_action("decks", {"query": "yes"}, "None of those, search for Python")
        self.assertFalse(self.h.studied)
        self.assertFalse(self.h.panel.shown)

    def test_named_deck_ignores_filler_and_preserves_duplicate_names(self):
        names = ["Work::Research", "Math", "Biology", "Music", "Economics"]
        self.h.set_decks(list(enumerate(names, 1)))
        args = {"query": "research", "suggestions": names[::-1]}
        ev = self.run_action("decks", args, "Open Research")
        self.assertEqual(ev["detail"], "Study this deck?")
        self.assertEqual(self.h.panel.shown, [(1, names[0])])
        self.assertFalse(self.h.studied)
        ev = self.run_action("decks", {"query": "more"}, "search more")
        self.assertIn("No more decks", ev["detail"])
        self.assertFalse(self.h.panel.shown)

        self.h.set_decks(list(enumerate(names + ["School::Research"], 1)))
        self.run_action("decks", args, "Open Research")
        self.assertEqual(self.h.panel.shown, [(1, names[0]), (6, "School::Research")])
        self.assertFalse(self.h.studied)

    def test_software_engineering_spoken_alias(self):
        for phrase in ("It's V.", "Open it’s V", "Study the S.W.E. deck", "SWE"):
            with self.subTest(phrase=phrase):
                self.assertEqual(actions.direct(phrase, False), ("decks", {"query": "software engineering"}))
        self.assertIsNone(actions.direct("Don't open it's V", True))
        self.assertIsNone(actions.direct("It's V?", True))
        self.assertIsNone(actions.direct("V", False))
        self.assertEqual(actions.matches("it's V", DECKS), DECKS[3:5])
        self.assertEqual(self.h.context("It's V")["available_decks"][:2], [n for _, n in DECKS[3:5]])
        for name in ("Courses::Software Engineering", "Courses::SWE"):
            self.h.set_decks([(1, "V"), (2, name), (3, name + "::Databases")])
            self.run_action(*actions.direct("It's V", False), "It's V")
            self.assertEqual(self.h.panel.shown, [(2, name)])
            self.assertFalse(self.h.studied)
            self.run_action("decks", {"query": "no"}, "no")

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

    def test_leave_deck_prompt_in_each_command_language(self):
        for code, rejection, show in (
            ("en", "Wait, I do not want to go to a deck, I actually want you to", "show the answer"),
            ("it", "No, non voglio aprire un mazzo", "mostra la risposta"),
            ("es", "No quiero ir a un mazo", "muestra la respuesta"),
            ("fr", "Je ne veux pas ouvrir un paquet", "affiche"),
            ("pt", "Não quero abrir um baralho", "mostre"),
            ("de", "Ich will keinen Stapel öffnen", "zeige"),
            ("hu", "Nem akarok paklit nyitni", "mutasd"),
            ("pl", "Nie chcę otwierać talii", "pokaż odpowiedź"),
        ):
            for language in ("", code):
                with self.subTest(language=language, code=code):
                    tail = actions.deck_correction(f"{rejection} {show}", True, language)
                    self.assertEqual(actions.direct(tail, False, language), ("show", {}))
                    self.assertTrue(actions.grammar(language).mentions_show("… " + show))
        for language in ("", "es"):
            self.assertEqual(actions.direct("Mostra la respuesta.", False, language), ("show", {}))
        for text in ("No, Portuguese", "No, not Italian, Portuguese", "None of those, try again", "no good"):
            self.assertIsNone(actions.deck_correction(text, True))
        self.assertEqual(actions.deck_correction("None of those, show the answer", True), "show the answer")
        self.assertIsNone(actions.deck_correction("Non voglio aprire un mazzo", True, "en"))

    def test_correct_deck_request_to_spoken_grade(self):
        mw.state = "review"
        mw.reviewer.state = "answer"
        mw.reviewer.card = types.SimpleNamespace(id=1)
        self.h.config["language"] = "en"
        self.h.panel = MagicMock()
        self.h.log = MagicMock()
        self.h.answer = MagicMock()
        self.h.decks = [(12, "Languages::Portuguese")]
        self.h.deck_reply_pending = True
        voice.Voice.command(self.h, "No wait, this is not a deck-ending question, I didn't want you "
                            "to open a deck; instead I want you to say 'good' to the answer.")
        self.assertFalse(self.h.decks)
        self.assertFalse(self.h.studied)
        self.h.answer.assert_not_called()
        mw.reviewer._answerCard.assert_called_once_with(actions.RATINGS["good"])
        self.assertEqual(actions.direct("Write Good here", False), ("rate", {"rating": "good"}))
        for phrase in ("say good", "don't say Good to the answer", "write good or easy here",
                       "did you say good to the answer?", "I said write good here"):
            self.assertIsNone(actions.explicit_rating(phrase))

    def test_llm_browser_opens_without_a_lookup(self):
        for phrase in ("Open the LLM browser", "Please open the L.L.M. browser",
                       "Could you open the AI side browser?"):
            self.assertEqual(actions.direct(phrase, True, "en"), ("browser_open", {}))

    def test_clipped_grade_requires_an_explicit_request(self):
        text = "I didn't want to go into any deck, I just wanted to answer goo to this question."
        request = actions.deck_correction(text, True)
        self.assertEqual(actions.explicit_rating(request), "good")
        mw.state = "review"
        mw.reviewer.card = types.SimpleNamespace(id=1)
        self.run_action("rate", {"rating": "good"}, request)
        mw.reviewer._answerCard.assert_not_called()
        mw.reviewer.state = "answer"
        self.run_action("rate", {"rating": "good"}, request)
        mw.reviewer._answerCard.assert_called_once_with(actions.RATINGS["good"])
        self.assertFalse(self.h.studied)
        for text in ("goo", "go", "go to this question", "don't answer goo to this question",
                     "answer goo to this question?", "answer goo or easy to this question"):
            self.assertIsNone(actions.explicit_rating(text))

    def test_spoken_grading_and_controller_fallback(self):
        self.assertEqual(actions.direct("Show answered.", False), ("show", {}))
        for phrase in ("E.Z.", "Grade this flashcard as easy", "Score it easy"):
            self.assertEqual(actions.direct(phrase, False), ("rate", {"rating": "easy"}))
        mw.state = "review"
        mw.reviewer.card = types.SimpleNamespace(id=1)
        mw.reviewer.state = "answer"
        for phrase, rating in (("Give this flashcard a good", "good"), ("Please score this one as easy", "easy"),
                               ("Could you press the good button for me", "good")):
            self.assertIsNone(actions.direct(phrase, False))
            self.run_action("rate", {"rating": rating}, phrase)
            mw.reviewer._answerCard.assert_called_with(actions.RATINGS[rating])
            mw.reviewer._answerCard.reset_mock()

    def test_instant_commands_route_to_tools_or_controller(self):
        self.h.config["language"] = "en-US"
        self.h.panel = MagicMock()
        self.h.log = MagicMock()
        self.h.answer = MagicMock()
        self.h.execute = MagicMock()
        for phrase in ("Good", "Again", "Hard", "Easy", "Show answer", "Open browser", "Search"):
            action = actions.direct(phrase, False, "en")
            self.assertIsNotNone(action)
            self.h.config["instantCommands"] = True
            voice.Voice.command(self.h, phrase)
            self.h.execute.assert_called_once_with(*action, phrase)
            self.h.answer.assert_not_called()
            self.h.execute.reset_mock()
            self.h.config["instantCommands"] = False
            voice.Voice.command(self.h, phrase)
            self.h.answer.assert_called_once_with(phrase)
            self.h.execute.assert_not_called()
            self.h.answer.reset_mock()
        voice.Voice.command(self.h, "Stop listening")
        self.h.execute.assert_called_once_with("close", {}, "Stop listening")
        self.h.answer.assert_not_called()

    def test_declarative_grade_applies_to_the_current_card(self):
        mw.state = "review"
        card = types.SimpleNamespace(id=1)
        mw.reviewer.card = card
        self.h.config["language"] = "en-US"
        self.h.secondary_page = None
        self.h.deck_reply_pending = False
        self.h.panel = MagicMock()
        self.h.log = MagicMock()
        self.h.answer = MagicMock()
        request = "The score of the card has to be good."

        voice.Voice.command(self.h, request)
        mw.reviewer._answerCard.assert_not_called()
        self.assertIn("show the answer first", self.h.events[-1]["detail"])

        mw.reviewer.state = "answer"
        voice.Voice.command(self.h, request)
        mw.reviewer._answerCard.assert_called_once_with(actions.RATINGS["good"])
        mw.col.sched.answerButtons.assert_called_with(card)
        self.h.answer.assert_not_called()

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
            ({"rating": "easy"}, "Give this flashcard a good"),
            ({"rating": "good"}, "Maybe give this a good"),
            ({"rating": "good"}, "Explain good and easy"),
            ({"rating": "good"}, "Give this a good or easy"),
            ({"rating": "good"}, "If I got that right press good"),
            ({"rating": "good"}, "Same as before"),
            ({"rating": "good"}, "The card that I'm currently studying."),
            ({"rating": "good"}, "Should the score of the card be good?"),
            ({"rating": "good"}, "The score of the card should not be good."),
            ({"rating": "good"}, "The score of the card has to be good or easy."),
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

    def test_search_phrase_with_chat_provider(self):
        text = "Search major bottleneck with such chat GPT."
        name, args = actions.direct(text, False, "en")
        self.assertEqual((name, args), ("ask", {
            "provider": "ChatGPT", "scope": "selection", "selection": "major bottleneck",
        }))
        mw.state = "review"
        mw.reviewer.card = types.SimpleNamespace(id=7)
        mw.reviewer.state = "question"
        mw.web.page.return_value.runJavaScript.side_effect = lambda code, world, cb: cb("major bottleneck")
        self.run_action(name, args, text)
        self.h.app.lookup.assert_called_once_with(
            "ChatGPT", "major bottleneck", mw.reviewer.card, scope="selection", voice=True
        )
        self.assertEqual(actions.direct("Search for C++ with Claude.", False),
                         ("ask", {"provider": "Claude", "scope": "selection", "selection": "C++"}))
        self.assertEqual(actions.direct("Search major bottleneck using LLM", False),
                         ("ask", {"scope": "selection", "selection": "major bottleneck"}))
        for phrase in ("Search major bottleneck with Google", "Search ChatGPT on Google",
                       "Search major bottleneck with Claude and ChatGPT", "Don't search this with Claude"):
            self.assertIsNone(actions.direct(phrase, False), phrase)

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

    def test_direct_english_variants_punctuation_and_casing(self):
        cases = [
            # Ratings
            ("Good.", ("rate", {"rating": "good"})),
            ("GOOD!", ("rate", {"rating": "good"})),
            ("good,", ("rate", {"rating": "good"})),
            ("Easy!", ("rate", {"rating": "easy"})),
            ("EASY...", ("rate", {"rating": "easy"})),
            ("Again.", ("rate", {"rating": "again"})),
            ("AGAIN!", ("rate", {"rating": "again"})),
            ("Hard;", ("rate", {"rating": "hard"})),
            ("HARD —", ("rate", {"rating": "hard"})),
            ("Pass.", ("rate", {"rating": "pass"})),
            ("PASS!", ("rate", {"rating": "pass"})),
            ("Fail,", ("rate", {"rating": "fail"})),
            ("FAIL!", ("rate", {"rating": "fail"})),
            ("Good, please!", ("rate", {"rating": "good"})),
            # Show / Show answer / Show result(s)
            ("show", ("show", {})),
            ("Show.", ("show", {})),
            ("SHOW!", ("show", {})),
            ("show answer", ("show", {})),
            ("Show the answer", ("show", {})),
            ("Show, answer!", ("show", {})),
            ("show result", ("show", {})),
            ("Show the result.", ("show", {})),
            ("show results", ("show", {})),
            ("SHOW RESULTS!", ("show", {})),
            ("Please, show results.", ("show", {})),
            # Undo
            ("undo", ("undo", {})),
            ("Undo.", ("undo", {})),
            ("UNDO!", ("undo", {})),
            ("Please undo!", ("undo", {})),
            ("Go back to the previous flashcard", ("undo", {})),
            ("Previous card", ("undo", {})),
            ("No, please, I'm I'm saying to you that I want you to undo what I previously said.", ("undo", {})),
            # Search online
            ("search online", ("search", {})),
            ("Search online.", ("search", {})),
            ("SEARCH ONLINE!", ("search", {})),
            ("search online (question)", ("search", {"scope": "question"})),
            ("Search Online, question.", ("search", {"scope": "question"})),
            ("search online (answer)", ("search", {"scope": "answer"})),
            ("SEARCH ONLINE — ANSWER!", ("search", {"scope": "answer"})),
            ("search the question online.", ("search", {"scope": "question"})),
            ("search the answer online!", ("search", {"scope": "answer"})),
            ("Search selected text!", ("search", {"scope": "selection"})),
            # Ask AI / Ask LLM / Search using|with AI|LLM|LM
            ("ask AI", ("ask", {})),
            ("Ask A.I.!", ("ask", {})),
            ("Ask the A.I.", ("ask", {})),
            ("ASK LLM.", ("ask", {})),
            ("ask L.L.M.!", ("ask", {})),
            ("ask LM", ("ask", {})),
            ("search using LLM", ("ask", {})),
            ("Search using L.L.M.!", ("ask", {})),
            ("search with LM", ("ask", {})),
            ("SEARCH WITH L.M.!", ("ask", {})),
            ("Search using the L.M.", ("ask", {})),
            ("search with AI", ("ask", {})),
            ("Search with A.I.", ("ask", {})),
            ("search using AI", ("ask", {})),
            ("Search online using AI!", ("ask", {})),
            ("Search online with LLM.", ("ask", {})),
            ("Search this using LM", ("ask", {})),
            ("Search with Google.", ("search", {})),
            ("Ask Chat GPT about the answer only!", ("ask", {"provider": "ChatGPT", "scope": "answer"})),
        ]
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(actions.direct(text, False), expected)

    def test_direct_all_supported_languages(self):
        cases = [
            # Italian (it)
            ("Di nuovo!", ("rate", {"rating": "again"})),
            ("Difficile.", ("rate", {"rating": "hard"})),
            ("Bene!", ("rate", {"rating": "good"})),
            ("Buona.", ("rate", {"rating": "good"})),
            ("Facile,", ("rate", {"rating": "easy"})),
            ("Promossa!", ("rate", {"rating": "pass"})),
            ("Bocciata.", ("rate", {"rating": "fail"})),
            ("Non superato", ("rate", {"rating": "fail"})),
            ("Mostra", ("show", {})),
            ("Mostra la risposta!", ("show", {})),
            ("Mostra il risultato.", ("show", {})),
            ("Mostra i risultati!", ("show", {})),
            ("Per favore, mostra la risposta.", ("show", {})),
            ("Annulla", ("undo", {})),
            ("Annulla l'ultima risposta!", ("undo", {})),
            ("Cerca online!", ("search", {})),
            ("Cerca on line", ("search", {})),
            ("Cerca online (domanda)", ("search", {"scope": "question"})),
            ("Cerca online risposta.", ("search", {"scope": "answer"})),
            ("Cerca il testo selezionato", ("search", {"scope": "selection"})),
            ("Chiedi all'AI", ("ask", {})),
            ("Chiedi all'IA!", ("ask", {})),
            ("Chiedi all'LLM.", ("ask", {})),
            ("Cerca usando LLM", ("ask", {})),
            ("Cerca con LM", ("ask", {})),
            ("Cerca con AI", ("ask", {})),
            ("Cerca usando l'IA!", ("ask", {})),
            ("Chiedi a ChatGPT", ("ask", {"provider": "ChatGPT"})),
            # Spanish (es)
            ("¡Otra vez!", ("rate", {"rating": "again"})),
            ("Difícil.", ("rate", {"rating": "hard"})),
            ("facil", ("rate", {"rating": "easy"})),
            ("Bien!", ("rate", {"rating": "good"})),
            ("Acierto.", ("rate", {"rating": "pass"})),
            ("Fallo!", ("rate", {"rating": "fail"})),
            ("No aprobado", ("rate", {"rating": "fail"})),
            ("Mostrar", ("show", {})),
            ("Muestra la respuesta!", ("show", {})),
            ("Mostrar resultado.", ("show", {})),
            ("Muestra los resultados!", ("show", {})),
            ("Deshacer", ("undo", {})),
            ("Deshaz la última respuesta.", ("undo", {})),
            ("Busca online!", ("search", {})),
            ("Buscar en línea (pregunta)", ("search", {"scope": "question"})),
            ("Busca en internet la respuesta.", ("search", {"scope": "answer"})),
            ("Pregunta a la IA!", ("ask", {})),
            ("Pregunta al LLM.", ("ask", {})),
            ("Busca usando LLM", ("ask", {})),
            ("Busca con LM", ("ask", {})),
            ("Busca con IA!", ("ask", {})),
            ("Buscar usando AI", ("ask", {})),
            ("Pregunta a Claude", ("ask", {"provider": "Claude"})),
            # French (fr)
            ("À revoir!", ("rate", {"rating": "again"})),
            ("a revoir", ("rate", {"rating": "again"})),
            ("Difficile.", ("rate", {"rating": "hard"})),
            ("Correct!", ("rate", {"rating": "good"})),
            ("C'est facile.", ("rate", {"rating": "easy"})),
            ("Réussite!", ("rate", {"rating": "pass"})),
            ("Échec.", ("rate", {"rating": "fail"})),
            ("Raté!", ("rate", {"rating": "fail"})),
            ("C'est raté.", ("rate", {"rating": "fail"})),
            ("Pas réussi", ("rate", {"rating": "fail"})),
            ("Afficher", ("show", {})),
            ("Affiche la réponse!", ("show", {})),
            ("Montre le résultat.", ("show", {})),
            ("Affiche les résultats!", ("show", {})),
            ("S'il vous plaît, montre la réponse.", ("show", {})),
            ("Annuler", ("undo", {})),
            ("Annule la dernière réponse!", ("undo", {})),
            ("Chercher en ligne!", ("search", {})),
            ("Recherche en ligne (question)", ("search", {"scope": "question"})),
            ("Cherche sur internet la réponse.", ("search", {"scope": "answer"})),
            ("Demande à l'IA!", ("ask", {})),
            ("Demande au LLM.", ("ask", {})),
            ("Cherche en utilisant LLM", ("ask", {})),
            ("Cherche avec LM", ("ask", {})),
            ("Recherche avec l'IA!", ("ask", {})),
            ("Demande à Claude", ("ask", {"provider": "Claude"})),
            # Portuguese (pt)
            ("Outra vez!", ("rate", {"rating": "again"})),
            ("Difícil.", ("rate", {"rating": "hard"})),
            ("Bom!", ("rate", {"rating": "good"})),
            ("Fácil,", ("rate", {"rating": "easy"})),
            ("Acerto!", ("rate", {"rating": "pass"})),
            ("Erro.", ("rate", {"rating": "fail"})),
            ("Não passou", ("rate", {"rating": "fail"})),
            ("Mostrar", ("show", {})),
            ("Mostra a resposta!", ("show", {})),
            ("Mostre o resultado.", ("show", {})),
            ("Mostrar resultados!", ("show", {})),
            ("Desfazer", ("undo", {})),
            ("Desfaz a última avaliação.", ("undo", {})),
            ("Pesquisar online!", ("search", {})),
            ("Pesquisa online (pergunta)", ("search", {"scope": "question"})),
            ("Procure na internet a resposta.", ("search", {"scope": "answer"})),
            ("Pergunte à IA!", ("ask", {})),
            ("Perguntar ao LLM.", ("ask", {})),
            ("Pesquise usando LLM", ("ask", {})),
            ("Pesquisa com LM", ("ask", {})),
            ("Busque com IA!", ("ask", {})),
            ("Pesquisar usando AI", ("ask", {})),
            ("Pergunte ao ChatGPT", ("ask", {"provider": "ChatGPT"})),
            # German (de)
            ("Nochmal!", ("rate", {"rating": "again"})),
            ("Schwer.", ("rate", {"rating": "hard"})),
            ("Gut!", ("rate", {"rating": "good"})),
            ("Einfach,", ("rate", {"rating": "easy"})),
            ("Bestanden!", ("rate", {"rating": "pass"})),
            ("Nicht bestanden.", ("rate", {"rating": "fail"})),
            ("Zeigen", ("show", {})),
            ("Antwort zeigen!", ("show", {})),
            ("Zeig mir das Ergebnis.", ("show", {})),
            ("Ergebnisse anzeigen!", ("show", {})),
            ("Lösung zeigen", ("show", {})),
            ("Loesung zeigen", ("show", {})),
            ("Bitte, zeig die Antwort.", ("show", {})),
            ("Rückgängig!", ("undo", {})),
            ("Rueckgaengig machen", ("undo", {})),
            ("Letzte Antwort rückgängig machen.", ("undo", {})),
            ("Online suchen!", ("search", {})),
            ("Suche online (Frage)", ("search", {"scope": "question"})),
            ("Suche im Internet nach der Antwort.", ("search", {"scope": "answer"})),
            ("Online die Antwort suchen", ("search", {"scope": "answer"})),
            ("Frag die KI!", ("ask", {})),
            ("KI fragen", ("ask", {})),
            ("Frag das LLM.", ("ask", {})),
            ("Suche mit LLM", ("ask", {})),
            ("Mit dem LM suchen!", ("ask", {})),
            ("Suche mit KI", ("ask", {})),
            ("Mit AI suchen", ("ask", {})),
            ("Suche mit ChatGPT", ("ask", {"provider": "ChatGPT"})),
            ("Mit KI nach der Antwort suchen", ("ask", {"scope": "answer"})),
            # Hungarian (hu)
            ("Újra!", ("rate", {"rating": "again"})),
            ("ujra", ("rate", {"rating": "again"})),
            ("Nehéz.", ("rate", {"rating": "hard"})),
            ("Jó!", ("rate", {"rating": "good"})),
            ("Ez jó.", ("rate", {"rating": "good"})),
            ("Könnyű,", ("rate", {"rating": "easy"})),
            ("konnyu", ("rate", {"rating": "easy"})),
            ("Sikerült!", ("rate", {"rating": "pass"})),
            ("Nem sikerült.", ("rate", {"rating": "fail"})),
            ("Mutasd", ("show", {})),
            ("Válasz megjelenítése", ("show", {})),
            ("Mutasd a választ!", ("show", {})),
            ("Mutasd az eredményt.", ("show", {})),
            ("Mutasd az eredményeket!", ("show", {})),
            ("Kérlek, mutasd a választ.", ("show", {})),
            ("Visszavonás!", ("undo", {})),
            ("Vond vissza az utolsó választ.", ("undo", {})),
            ("Keress online!", ("search", {})),
            ("Keress online (kérdés)", ("search", {"scope": "question"})),
            ("Keresd az interneten a választ.", ("search", {"scope": "answer"})),
            ("Kérdezd az AI-t!", ("ask", {})),
            ("Kérdezd az A.I.-t!", ("ask", {})),
            ("Kérdezd meg az LLM-et.", ("ask", {})),
            ("Kérdezd a MI-t", ("ask", {})),
            ("Keress LLM-mel", ("ask", {})),
            ("Keress az L.L.M.-mel", ("ask", {})),
            ("Keress LM-mel!", ("ask", {})),
            ("Keress AI-val!", ("ask", {})),
            ("Keress az AI segítségével.", ("ask", {})),
            ("Keress a mesterséges intelligenciával", ("ask", {})),
            ("AI-val keresés", ("ask", {})),
            ("Kérdezd meg ChatGPT-t", ("ask", {"provider": "ChatGPT"})),
            # Polish (pl)
            ("Jeszcze raz!", ("rate", {"rating": "again"})),
            ("Trudna.", ("rate", {"rating": "hard"})),
            ("Trudne", ("rate", {"rating": "hard"})),
            ("Dobra!", ("rate", {"rating": "good"})),
            ("Dobrze", ("rate", {"rating": "good"})),
            ("Łatwa,", ("rate", {"rating": "easy"})),
            ("latwe", ("rate", {"rating": "easy"})),
            ("Zaliczone!", ("rate", {"rating": "pass"})),
            ("Niezaliczone.", ("rate", {"rating": "fail"})),
            ("Nie zdane", ("rate", {"rating": "fail"})),
            ("Pokaż", ("show", {})),
            ("Pokaż odpowiedź!", ("show", {})),
            ("pokaz odpowiedz", ("show", {})),
            ("Pokaż wynik.", ("show", {})),
            ("Pokaż wyniki!", ("show", {})),
            ("Wyświetl wyniki", ("show", {})),
            ("Proszę, pokaż odpowiedź.", ("show", {})),
            ("Cofnij!", ("undo", {})),
            ("Cofnij ostatnią odpowiedź.", ("undo", {})),
            ("Szukaj online!", ("search", {})),
            ("Wyszukaj online (pytanie)", ("search", {"scope": "question"})),
            ("Szukaj w internecie odpowiedź.", ("search", {"scope": "answer"})),
            ("Zapytaj AI!", ("ask", {})),
            ("Zapytaj LLM.", ("ask", {})),
            ("Zapytaj SI", ("ask", {})),
            ("Szukaj za pomocą LLM", ("ask", {})),
            ("Szukaj z LM!", ("ask", {})),
            ("Wyszukaj przy użyciu AI", ("ask", {})),
            ("Szukaj z AI!", ("ask", {})),
            ("Szukaj z SI", ("ask", {})),
            ("Zapytaj ChatGPT", ("ask", {"provider": "ChatGPT"})),
        ]
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(actions.direct(text, False), expected)

    def test_direct_multilingual_safety_and_deck_menu_precedence(self):
        # Questions, quotes, negations, and unrelated phrases stay routed to the LLM.
        for text in (
            "Good?",
            '"good"',
            "Good morning",
            "rate",
            "rate it",
            "Don't show answer",
            "Show me why this is wrong",
            "Search online for python decorators",
            "Ask AI what a pointer is",
            "Ask SI",
            "find this",
            "Search decks",
            "Ask Claude and ChatGPT",
            "Non bene",
            "Nicht gut",
            "Pas facile",
            "Nem jó",
            "Nie łatwa",
            "Não bom",
            "No bien",
            "Cerca online la storia di Roma",
            "Chiedi all'IA cos'è un puntatore",
            "Mostrami perché la risposta è questa",
            "Szukaj online informacji o Polsce",
            "Pokaż?",
            '"cofnij"',
            "Vissza",
        ):
            with self.subTest(text=text):
                self.assertIsNone(actions.direct(text, False))

        # Deck menu confirmations and cancellations keep precedence when choosing=True.
        for phrase in ("good", "bene", "gut", "dobrze"):
            self.assertEqual(actions.direct(phrase, True), ("decks", {"query": "yes"}))
        for phrase in ("annulla", "annuler", "cancelar", "abbrechen"):
            self.assertEqual(actions.direct(phrase, True), ("decks", {"query": "no"}))
        # Unambiguous study commands still bypass the LLM while a deck menu is open.
        self.assertEqual(actions.direct("Search online", True), ("search", {}))
        self.assertEqual(actions.direct("Ask AI", True), ("ask", {}))
        self.assertEqual(actions.direct("Show answer", True), ("show", {}))
        self.assertEqual(actions.direct("Undo", True), ("undo", {}))

    def test_multilingual_direct_execution_for_rate_and_ask_answer(self):
        mw.state = "review"
        mw.reviewer.card = types.SimpleNamespace(id=7)
        mw.reviewer.state = "answer"
        ev = self.run_action(*actions.direct("Łatwa!", False), "Łatwa!")
        self.assertEqual(ev["tool"], "rate")
        self.assertEqual(mw.reviewer._answerCard.call_args.args, (4,))

        self.h._prefs["passFail"] = True
        ev = self.run_action(*actions.direct("Bestanden!", False), "Bestanden!")
        self.assertEqual(ev["tool"], "rate")
        self.assertEqual(mw.reviewer._answerCard.call_args.args, (3,))
        ev = self.run_action(*actions.direct("Nem sikerült.", False), "Nem sikerült.")
        self.assertEqual(ev["tool"], "rate")
        self.assertEqual(mw.reviewer._answerCard.call_args.args, (1,))

        # Explicit multilingual answer request before reveal succeeds without LLM.
        mw.reviewer.state = "question"
        for phrase in (
            "Chiedi all'IA sulla risposta",
            "Zapytaj AI o odpowiedź",
            "Frag die KI nach der Antwort",
        ):
            with self.subTest(phrase=phrase):
                self.h.app.lookup.reset_mock()
                name, args = actions.direct(phrase, False)
                ev = self.run_action(name, args, phrase)
                self.assertEqual(ev["status"], "done")
                self.assertEqual(self.h.app.lookup.call_args.kwargs["scope"], "answer")

        # Explicit search online (answer) fails locally without contacting LLM.
        self.h.app.lookup.reset_mock()
        name, args = actions.direct("search online (answer)", False)
        ev = self.run_action(name, args, "search online (answer)")
        self.assertEqual(ev["status"], "failed")
        self.assertIn("Search the question or select visible text.", ev["detail"])
        self.h.app.lookup.assert_not_called()

    def test_flag_add_remove_toggle_all_colors_and_feedback(self):
        mw.state = "review"
        card = mw.reviewer.card = MagicMock()
        card.id = 99
        fake_col = FakeUndoCollection(card)
        mw.col.undo_status.side_effect = fake_col.undo_status

        with patch.object(
            actions, "CollectionOp", side_effect=lambda parent, op: FakeCollectionOp(fake_col, parent, op)
        ):
            for index, color in enumerate(actions.FLAGS[1:], 1):
                with self.subTest(color=color):
                    self.assertEqual(actions.direct(f"Flag {color}!", False), ("set_flag", {"color": color}))
                    self.assertEqual(actions.direct(f"ADD {color.upper()} FLAG.", False), ("set_flag", {"color": color}))
                    self.assertEqual(
                        actions.direct(f"Remove {color} flag.", False),
                        ("set_flag", {"color": "none", "if_flag": color}),
                    )
                    self.assertEqual(
                        actions.direct(f"Toggle {color} flag!", False),
                        ("set_flag", {"color": color, "mode": "toggle"}),
                    )

                    # Already has the requested flag color -> no change, message displayed.
                    fake_col._stack.clear()
                    fake_col._flag = index
                    ev = self.run_action(*actions.direct(f"add {color} flag", False), f"add {color} flag")
                    self.assertEqual(ev["status"], "done")
                    self.assertIn(f"Already has a {color} flag", ev["detail"])
                    self.assertFalse(ev.get("canUndo"))
                    self.assertFalse(fake_col._stack)

                    # Remove when matching -> removed and revertible.
                    ev = self.run_action(*actions.direct(f"remove {color} flag", False), f"remove {color} flag")
                    self.assertEqual(ev["status"], "done")
                    self.assertIn("removed", ev["detail"])
                    self.assertTrue(ev["canUndo"])
                    self.assertEqual(fake_col._flag, 0)

                    # Remove when no flag is set -> displays already removed.
                    fake_col._stack.clear()
                    fake_col._flag = 0
                    ev = self.run_action(*actions.direct(f"remove {color} flag", False), f"remove {color} flag")
                    self.assertEqual(ev["status"], "done")
                    self.assertIn("already removed", ev["detail"])
                    self.assertFalse(ev.get("canUndo"))
                    self.assertFalse(fake_col._stack)

                    # Remove when a different flag color is set -> preserves it and explains.
                    other = 1 if index != 1 else 4
                    other_name = actions.FLAGS[other]
                    fake_col._flag = other
                    ev = self.run_action(*actions.direct(f"remove {color} flag", False), f"remove {color} flag")
                    self.assertEqual(ev["status"], "done")
                    self.assertIn(f"No {color} flag", ev["detail"])
                    self.assertIn("No change", ev["detail"])
                    self.assertEqual(fake_col._flag, other)
                    self.assertFalse(fake_col._stack)

                    # Toggle off when matching, toggle on when absent, switch when different.
                    fake_col._flag = index
                    ev = self.run_action(*actions.direct(f"toggle {color} flag", False), f"toggle {color} flag")
                    self.assertIn("removed", ev["detail"])
                    self.assertEqual(fake_col._flag, 0)
                    self.assertTrue(ev["canUndo"])

                    fake_col._flag = 0
                    ev = self.run_action(*actions.direct(f"toggle {color} flag", False), f"toggle {color} flag")
                    self.assertEqual(ev["detail"], f"{color.title()} flag.")
                    self.assertEqual(fake_col._flag, index)
                    self.assertTrue(ev["canUndo"])

                    fake_col._flag = other
                    ev = self.run_action(*actions.direct(f"toggle {color} flag", False), f"toggle {color} flag")
                    self.assertIn(f"replaced {other_name} flag", ev["detail"])
                    self.assertEqual(fake_col._flag, index)
                    self.assertTrue(ev["canUndo"])

            # Bare "remove the flag", "remove flags", and "unflag" when already removed display that cleanly.
            for phrase in ("Remove the flag", "Remove flags", "Unflag"):
                fake_col._stack.clear()
                fake_col._flag = 0
                ev = self.run_action(*actions.direct(phrase, False), phrase)
                self.assertIn("already removed", ev["detail"])
                self.assertFalse(fake_col._stack)

    def test_unflag_remove_flags_and_revert_from_popup_and_history(self):
        import json
        import sqlite3

        for phrase in (
            "unflag",
            "UNFLAG!",
            "unflag this flashcard",
            "unflag these flashcards",
            "remove flag",
            "remove flags",
            "Remove the flags!",
            "remove all flags",
            "clear flags",
            "delete flags",
            "togli bandiera",
            "rimuovi le bandiere",
            "quita las banderas",
            "supprime les drapeaux",
            "remove as bandeiras",
            "flagge entfernen",
            "flaggen entfernen",
            "töröld a zászlókat",
            "usuń flagi",
        ):
            with self.subTest(phrase=phrase):
                self.assertEqual(actions.direct(phrase, False), ("set_flag", {"color": "none"}))

        mw.state = "review"
        card = mw.reviewer.card = MagicMock()
        card.id = 77
        fake_col = FakeUndoCollection(card)
        mw.col.undo_status.side_effect = fake_col.undo_status

        db = sqlite3.connect(":memory:")
        db.execute("CREATE TABLE events(id INTEGER PRIMARY KEY AUTOINCREMENT, session TEXT, data TEXT)")

        class FakeStore:
            def __init__(self, conn):
                self.db = conn

            def log(self, session, event):
                if "id" not in event:
                    event["id"] = self.db.execute(
                        "INSERT INTO events(session,data) VALUES(?, '')", (session,)
                    ).lastrowid
                self.db.execute("UPDATE events SET data=? WHERE id=?", (json.dumps(event), event["id"]))
                self.db.commit()

        store = FakeStore(db)
        self.h.store = store
        self.h.session = "s1"
        self.h.panel.calls = types.SimpleNamespace(entries=[])
        self.h.panel.trace = types.SimpleNamespace(entries=[])
        self.h.panel.refresh = MagicMock()

        orig_record = self.h.record

        def persist(event):
            store.log("s1", event)
            orig_record(event)

        self.h.record = persist
        orig_finish = self.h.finish

        def finish_and_persist(entry, detail="", *, failed=False, display=False, answered=False):
            orig_finish(entry, detail, failed=failed, display=display, answered=answered)
            store.log("s1", entry)

        self.h.finish = finish_and_persist

        with patch.object(
            actions, "CollectionOp", side_effect=lambda parent, op: FakeCollectionOp(fake_col, parent, op)
        ):
            # 1. Flag red (step 1), then flag blue (step 2).
            first_ev = self.run_action(*actions.direct("flag red", False), "flag red")
            store.log("s1", first_ev)
            self.h.panel.calls.entries.append(first_ev)
            self.h.panel.trace.entries.append(first_ev)
            self.assertEqual(fake_col._flag, 1)
            self.assertTrue(first_ev["canUndo"])

            second_ev = self.run_action(*actions.direct("flag blue", False), "flag blue")
            store.log("s1", second_ev)
            self.h.panel.calls.entries.append(second_ev)
            self.h.panel.trace.entries.append(second_ev)
            self.assertEqual(fake_col._flag, 4)
            self.assertTrue(second_ev["canUndo"])

            # 2. Reverting older "red" flag fails with a clear error because "blue" is newer.
            errors = []
            self.h.revert_flag_event(first_ev["id"], on_error=errors.append)
            self.assertEqual(len(errors), 1)
            self.assertIn("more recent action", errors[0])
            self.assertEqual(fake_col._flag, 4)
            self.assertTrue(first_ev["canUndo"])

            # 3. Reverting "blue" flag from History (even with settings open / popup closed) succeeds.
            self.h.active = False
            self.h.app.settings_open = True
            done_events = []
            self.h.revert_flag_event(second_ev["id"], on_done=done_events.append, on_error=errors.append)
            self.assertEqual(len(done_events), 1)
            self.assertEqual(fake_col._flag, 1)
            self.assertEqual(second_ev["status"], "undone")
            self.assertFalse(second_ev["canUndo"])
            self.assertIn("Reverted to red flag", second_ev["detail"])
            # Persisted in SQLite too.
            saved_second = json.loads(db.execute("SELECT data FROM events WHERE id=?", (second_ev["id"],)).fetchone()[0])
            self.assertEqual(saved_second["status"], "undone")
            self.assertFalse(saved_second["canUndo"])

            # 4. Now reverting "red" flag from the popup succeeds too.
            self.h.active = True
            self.h.app.settings_open = False
            self.h.revert_flag_event(first_ev["id"], live_entry=first_ev)
            self.assertEqual(fake_col._flag, 0)
            self.assertEqual(first_ev["status"], "undone")
            self.assertFalse(first_ev["canUndo"])
            self.assertIn("Reverted to no flag", first_ev["detail"])

            # 5. Re-reverting an already-reverted flag reports an error cleanly.
            re_errors = []
            self.h.revert_flag_event(first_ev["id"], on_error=re_errors.append)
            self.assertIn("already been reverted", re_errors[0])

            # 6. Disabled undo permission reports an error cleanly.
            third_ev = self.run_action(*actions.direct("add green flag", False), "add green flag")
            store.log("s1", third_ev)
            fake_col.push_other_action()
            self.h.permissions["undo"] = False
            perm_errors = []
            self.h.revert_flag_event(third_ev["id"], on_error=perm_errors.append)
            self.assertIn("Enable Voice control and undo", perm_errors[0])
            self.h.permissions["undo"] = True

            # 7. Newer non-flag action blocks reverting green flag and reports error.
            newer_errors = []
            self.h.revert_flag_event(third_ev["id"], on_error=newer_errors.append)
            self.assertIn("more recent action", newer_errors[0])

            # 8. Malformed event IDs fail gracefully.
            bad_errors = []
            self.h.revert_flag_event(True, on_error=bad_errors.append)
            self.h.revert_flag_event("not-an-id", on_error=bad_errors.append)
            self.assertEqual(len(bad_errors), 2)
        db.close()

    def test_bury_mark_and_multilingual_flag_commands(self):
        english_cases = [
            ("bury flashcard", ("bury_card", {})),
            ("Bury flashcards!", ("bury_card", {})),
            ("bury this flashcard", ("bury_card", {})),
            ("bury this flashcards", ("bury_card", {})),
            ("bury these flashcards", ("bury_card", {})),
            ("mark flashcard", ("mark_card", {"action": "mark"})),
            ("Mark flashcards.", ("mark_card", {"action": "mark"})),
            ("mark this flashcard", ("mark_card", {"action": "mark"})),
            ("mark this flashcards", ("mark_card", {"action": "mark"})),
            ("MARK THESE FLASHCARDS!", ("mark_card", {"action": "mark"})),
            ("unmark flashcards", ("mark_card", {"action": "unmark"})),
            ("unmark this flashcards", ("mark_card", {"action": "unmark"})),
            ("unmark these flashcards", ("mark_card", {"action": "unmark"})),
            ("Mark it good", ("rate", {"rating": "good"})),
            ("Show the flag", ("get_flag", {})),
        ]
        multilingual_cases = [
            # Italian (it)
            ("Metti bandiera rossa!", ("set_flag", {"color": "red"})),
            ("Aggiungi una bandiera turchese", ("set_flag", {"color": "turquoise"})),
            ("Bandiera arancione", ("set_flag", {"color": "orange"})),
            ("Rimuovi la bandiera verde.", ("set_flag", {"color": "none", "if_flag": "green"})),
            ("Cambia bandiera blu!", ("set_flag", {"color": "blue", "mode": "toggle"})),
            ("Seppellisci questa carta", ("bury_card", {})),
            ("Seppellisci queste carte!", ("bury_card", {})),
            ("Seppellisci questa carte", ("bury_card", {})),
            ("Segna questa carta", ("mark_card", {"action": "mark"})),
            ("Contrassegna queste flashcard!", ("mark_card", {"action": "mark"})),
            ("Smarca la carta", ("mark_card", {"action": "unmark"})),
            # Spanish (es)
            ("Pon bandera roja!", ("set_flag", {"color": "red"})),
            ("Agrega una bandera morada", ("set_flag", {"color": "purple"})),
            ("Quita la bandera naranja.", ("set_flag", {"color": "none", "if_flag": "orange"})),
            ("Alterna la bandera rosa!", ("set_flag", {"color": "pink", "mode": "toggle"})),
            ("Entierra esta tarjeta", ("bury_card", {})),
            ("Enterrar las tarjetas!", ("bury_card", {})),
            ("Marca esta tarjetas", ("mark_card", {"action": "mark"})),
            ("Marca estas tarjetas!", ("mark_card", {"action": "mark"})),
            ("Desmarca la tarjeta", ("mark_card", {"action": "unmark"})),
            # French (fr)
            ("Ajoute un drapeau bleu!", ("set_flag", {"color": "blue"})),
            ("Mets un drapeau vert", ("set_flag", {"color": "green"})),
            ("Supprime le drapeau rouge.", ("set_flag", {"color": "none", "if_flag": "red"})),
            ("Bascule le drapeau violet!", ("set_flag", {"color": "purple", "mode": "toggle"})),
            ("Enfouis cette carte", ("bury_card", {})),
            ("Enfouis ces cartes!", ("bury_card", {})),
            ("Marque cette cartes", ("mark_card", {"action": "mark"})),
            ("Marque ces cartes!", ("mark_card", {"action": "mark"})),
            ("Démarque la carte", ("mark_card", {"action": "unmark"})),
            # Portuguese (pt)
            ("Adiciona uma bandeira turquesa!", ("set_flag", {"color": "turquoise"})),
            ("Coloca bandeira rosa", ("set_flag", {"color": "pink"})),
            ("Remove a bandeira roxa.", ("set_flag", {"color": "none", "if_flag": "purple"})),
            ("Alterna a bandeira verde!", ("set_flag", {"color": "green", "mode": "toggle"})),
            ("Enterra este cartão", ("bury_card", {})),
            ("Enterrar os cartões!", ("bury_card", {})),
            ("Marca este cartões", ("mark_card", {"action": "mark"})),
            ("Marque estas cartas!", ("mark_card", {"action": "mark"})),
            ("Desmarca o cartão", ("mark_card", {"action": "unmark"})),
            # German (de)
            ("Füge eine rote Flagge hinzu!", ("set_flag", {"color": "red"})),
            ("Grüne Flagge setzen", ("set_flag", {"color": "green"})),
            ("Entferne die blaue Flagge.", ("set_flag", {"color": "none", "if_flag": "blue"})),
            ("Schalte die türkise Flagge um!", ("set_flag", {"color": "turquoise", "mode": "toggle"})),
            ("Stelle diese Karte zurück", ("bury_card", {})),
            ("Karten zurückstellen!", ("bury_card", {})),
            ("Markiere diese Lernkarte", ("mark_card", {"action": "mark"})),
            ("Markiere diese Flashcards!", ("mark_card", {"action": "mark"})),
            ("Entmarkiere die Karte", ("mark_card", {"action": "unmark"})),
            # Hungarian (hu)
            ("Adj egy piros zászlót!", ("set_flag", {"color": "red"})),
            ("Add hozzá a lila zászlót", ("set_flag", {"color": "purple"})),
            ("Töröld a narancssárga zászlót.", ("set_flag", {"color": "none", "if_flag": "orange"})),
            ("Kapcsold át a kék zászlót!", ("set_flag", {"color": "blue", "mode": "toggle"})),
            ("Temesd el ezt a kártyát", ("bury_card", {})),
            ("Temesd el ezeket a kártyákat!", ("bury_card", {})),
            ("Jelöld meg ezt a kártyát", ("mark_card", {"action": "mark"})),
            ("Ezeket a kártyákat jelöld meg!", ("mark_card", {"action": "mark"})),
            ("Vedd le a jelölést a kártyáról", ("mark_card", {"action": "unmark"})),
            # Polish (pl)
            ("Dodaj czerwoną flagę!", ("set_flag", {"color": "red"})),
            ("Ustaw niebieską flagę", ("set_flag", {"color": "blue"})),
            ("Usuń różową flagę.", ("set_flag", {"color": "none", "if_flag": "pink"})),
            ("Przełącz fioletową flagę!", ("set_flag", {"color": "purple", "mode": "toggle"})),
            ("Zakop tę fiszkę", ("bury_card", {})),
            ("Zakop te fiszki!", ("bury_card", {})),
            ("Oznacz tę kartę", ("mark_card", {"action": "mark"})),
            ("Oznacz ta karty", ("mark_card", {"action": "mark"})),
            ("Zaznacz te fiszki!", ("mark_card", {"action": "mark"})),
            ("Odznacz tę fiszkę", ("mark_card", {"action": "unmark"})),
        ]
        for text, expected in (*english_cases, *multilingual_cases):
            with self.subTest(text=text):
                self.assertEqual(actions.direct(text, False), expected)

        # Safety guards: questions, quotes, negations, and incomplete German verb stay unexecuted.
        for text in (
            "Flag red?",
            '"flag red"',
            "Don't flag red",
            "Remove red flag?",
            '"toggle red flag"',
            "Don't bury flashcards",
            "Mark flashcards?",
            "Stelle diese Karte",
            "Cerca bandiera rossa",
        ):
            with self.subTest(text=text):
                self.assertIsNone(actions.direct(text, False))


if __name__ == "__main__":
    unittest.main()
