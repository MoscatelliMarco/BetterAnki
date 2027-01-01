"""Offscreen checks for the voice panel using Anki's PyQt6 environment."""

import importlib.util
import json
import os
import sys
import types
from pathlib import Path
import unittest
from unittest.mock import patch


@unittest.skipUnless(importlib.util.find_spec("PyQt6"), "requires PyQt6")
class VoicePanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        path = Path(__file__).resolve().parents[1] / "betteranki/voice/panel.py"
        package = types.ModuleType("test_betteranki")
        package.__path__ = [str(path.parents[1])]
        sys.modules[package.__name__] = package
        spec = importlib.util.spec_from_file_location("test_betteranki.voice.panel", path)
        cls.ui = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.ui)
        cls.app = cls.ui.QApplication.instance() or cls.ui.QApplication([])

    def setUp(self):
        self.host = self.ui.QWidget()
        self.host.resize(900, 850)
        self.host.show()
        self.addCleanup(self.host.close)
        self.answers = []
        self.reduced = False
        self.panel = self.ui.Panel(self.host, self.host.close, self.answers.append, None, lambda: self.reduced)
        self.panel.theme("swiss", False, "#2266ab")
        self.panel.update_text("Listening")
        self.app.processEvents()

    def test_wave_animates_at_constant_power_without_resizing(self):
        wave = self.panel.wave
        before = self.panel.geometry()
        idle = wave.grab().toImage()
        with patch.object(self.ui, "monotonic", return_value=1.0) as clock:
            wave.feed(3276.8)  # -20 dBFS
            self.assertTrue(wave.timer.isActive())
            wave.advance()
            self.assertAlmostEqual(wave.power, 0.4 * 2 / 3)
            active = wave.grab().toImage()
            self.assertNotEqual(active, idle)
            clock.return_value += 0.2
            self.assertNotEqual(wave.grab().toImage(), active)
            for _ in range(15):
                wave.advance()
        self.assertFalse(wave.timer.isActive())
        self.assertEqual(wave.grab().toImage(), idle)
        self.assertEqual(self.panel.geometry(), before)
        self.reduced = True
        wave.feed(4200)
        self.assertFalse(wave.timer.isActive())
        self.panel.update_text("Thinking…")
        self.assertFalse(wave.isVisible())

    def test_instant_actions_show_expandable_tool_calls(self):
        self.panel.expand(True, animate=False)
        for tool, name, detail in (
            ("show", "Show answer", ""),
            ("rate", "Rate card", "Good"),
            ("browser_open", "Open browser", ""),
            ("search", "Search", "Google · Question"),
        ):
            event = dict(kind="tool", tool=tool, label=name, status="done", detail=detail)
            self.panel.add_trace(event)
            self.panel.calls.add(event)
            expected = f"Tool call · {name}" + (f" · {detail}" if detail else "")
            for view in (self.panel.trace, self.panel.calls):
                heads = view.scroll.findChildren(self.ui.QPushButton, "toolHead")
                head = next(h for h in heads if expected in h.accessibleName())
                self.assertEqual(head.findChild(self.ui.QLabel, "stepText").text(), expected)
                head.click()
                self.assertIn(self.ui.event_key(event), view.expanded_ids)

    def test_transparency_preserves_foreground_colors(self):
        for design in ("swiss", "still", "native"):
            for dark in (True, False):
                self.panel.theme(design, dark, "#2266ab")
                fill, border, *_ = self.panel.frame_colors
                self.assertEqual((fill.alpha(), border.alpha()), (255, 255))
                colors = self.panel.palette_tokens.copy()
                self.panel.theme(design, dark, "#2266ab", transparent=True)
                fill, border, *_ = self.panel.frame_colors
                self.assertEqual((fill.alpha(), border.alpha()), (198, 190))
                self.assertEqual(self.panel.palette_tokens, colors)
                self.assertEqual(self.panel.windowOpacity(), 1.0)

    def test_language_switch_keeps_original_voice_commands(self):
        path = Path(__file__).resolve().parents[1] / "betteranki/web/desktop-locales.json"
        panel = self.panel
        panel.choices([(1, "My deck")])
        for lang, words in json.loads(path.read_text(encoding="utf-8")).items():
            panel.set_language(lang, words)
            self.assertEqual(panel.status, "Listening")
            self.assertEqual(panel.state.text(), words["Listening"])
            self.assertEqual(panel.stop_reply.toolTip(), words["Stop"])
            self.assertEqual(panel.choice_buttons[1].text(), words["Yes"])
            panel.choice_buttons[1].click()
            self.assertEqual(self.answers.pop(), "Yes")
        panel.set_language("en", {})
        self.assertEqual(panel.choice_buttons[1].text(), "Yes")

    def test_slide_and_deck_rows(self):
        panel = self.panel
        name = "Very long parent " * 8 + "::" + "Long deck title " * 8
        start = panel.geometry()
        panel.choices([(1, name), (2, "Other")])
        panel.slide.setCurrentTime(60)
        middle = panel.geometry()
        panel.update_text("Listening")
        self.assertEqual(panel.slide.currentTime(), 60)
        panel.slide.setCurrentTime(panel.slide.duration())
        self.app.processEvents()
        self.assertLess(start.height(), middle.height())
        self.assertLess(middle.height(), panel.height())
        for rect in (middle, panel.geometry()):
            self.assertEqual((rect.width(), rect.bottom()), (start.width(), start.bottom()))
        row = panel.choice_buttons[1]
        self.assertFalse(row.toolTip())
        self.assertIn(name, row.accessibleName())
        self.assertEqual(row.layout().contentsMargins().left(), 10)
        labels = row.findChildren(self.ui.ElidedLabel)
        self.assertEqual(len(labels), 2)
        for width in (panel.MIN_WIDTH, panel.MAX_WIDTH):
            panel.custom_width = width
            panel.refresh(animate=False)
            self.app.processEvents()
            for label in labels:
                self.assertFalse(label.wordWrap())
                self.assertLess(label.width(), label.fontMetrics().horizontalAdvance(label.text()))
                self.assertLess(label.width(), panel.width())
            self.assertEqual(panel.scroll.horizontalScrollBar().maximum(), 0)
        row.click()
        self.assertEqual(self.answers, ["1"])
        self.reduced = True
        panel.choices([(1, name)])
        self.assertEqual(panel.slide.state(), panel.slide.State.Stopped)
        for control in panel.choice_buttons.values():
            self.assertFalse(control.toolTip())
        panel.choices([])
        self.assertTrue(panel.scroll.isHidden())

    def test_swiss_number_badges_leave_whole_row_clickable(self):
        panel = self.panel
        panel.theme("swiss", True, "#ff6122")
        self.reduced = True
        panel.choices([(i, f"Parent::Deck {i}") for i in range(1, 6)])
        self.app.processEvents()
        answer = panel.choice_buttons["no"]
        for i in range(1, 6):
            row = panel.choice_buttons[i]
            number = row.findChild(self.ui.QLabel, "deckNumber")
            self.assertEqual(number.text(), str(i))
            self.assertEqual(number.width(), number.height())
            self.assertEqual(number.font().pixelSize(), answer.font().pixelSize())
            self.assertEqual(number.palette().windowText().color(), answer.palette().buttonText().color())
            for child in (number, *row.findChildren(self.ui.ElidedLabel)):
                point = child.mapTo(panel, child.rect().center())
                self.assertIs(panel.childAt(point), row)
            row.click()
        self.assertEqual(self.answers, list("12345"))

    def test_live_transcript_geometry(self):
        panel = self.panel
        self.reduced = True
        for width in (panel.MIN_WIDTH, panel.DEFAULT_WIDTH, panel.MAX_WIDTH):
            panel.reset()
            panel.custom_width = width
            panel.update_text("Transcribing…", "One")
            initial = panel.geometry()
            panel.update_text("Transcribing…", "An extended partial transcript " * 8)
            self.assertEqual(panel.geometry(), initial)
            for i in range(8):
                panel.add_trace({"kind": "user", "text": str(i)}, place=False)
            panel.update_text("Listening")
            full = panel.geometry()
            for text in ("One", "A longer partial transcript " * 8, "Short", ""):
                panel.update_text("Transcribing…" if text else "Listening", text)
                self.app.processEvents()
                self.assertEqual(panel.geometry(), full)
                bar = panel.trace.scroll.verticalScrollBar()
                self.assertEqual(bar.value(), bar.maximum())

    def test_bubble_stays_put_during_streaming(self):
        panel = self.panel
        self.reduced = True
        panel.add_trace({"kind": "user", "text": "Open the science deck"})
        turn = {"kind": "thinking", "text": "Thinking"}
        panel.add_trace(turn)
        panel.update_text("Replying…")
        scroll = panel.trace.scroll
        positions, scrollbar_states = set(), set()
        for length in (1, 50, 1, 50):
            turn["preview"] = "A simple sentence. " * length
            panel.trace.render()
            for _ in range(3):
                label = scroll.findChild(self.ui.QLabel, "userText")
                positions.add(label.mapTo(panel, self.ui.QPoint()).x())
                self.app.processEvents()
            scrollbar_states.add(scroll.verticalScrollBar().isVisible())
        self.assertEqual(scrollbar_states, {False, True})
        self.assertEqual(len(positions), 1, positions)

    def test_stop_matches_close_hover(self):
        from PyQt6.QtTest import QTest

        panel = self.panel
        panel.update_text("Thinking…")
        stop = panel.stop_reply
        close = next(b for b in panel.header.findChildren(self.ui.QPushButton) if b.text() == "×")
        self.assertEqual(stop.size(), close.size())
        self.assertFalse(stop.text())
        self.assertFalse(stop.icon().isNull())

        def background(target, button):
            QTest.mouseMove(self.host.windowHandle(), target.mapTo(self.host, target.rect().center()))
            self.app.processEvents()
            image = panel.grab().toImage()
            point = button.mapTo(panel, self.ui.QPoint(4, 10))
            return image.pixelColor(point * image.devicePixelRatio())

        for design in ("swiss", "still", "native"):
            for dark in (True, False):
                panel.theme(design, dark, "#2266ab")
                self.app.processEvents()
                normal = background(panel.state, stop)
                hovered = background(stop, stop)
                self.assertNotEqual(normal, hovered)
                self.assertEqual(hovered, background(close, close))
