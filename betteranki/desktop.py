import base64
from datetime import date, timedelta
from functools import cache
from html import escape
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from typing import NamedTuple
from urllib.parse import urlparse

import anki.lang
from anki.collection import OpChanges
from anki.decks import DeckCollapseScope
from anki.errors import Interrupted, SyncError, SyncErrorKind
import aqt
from aqt import gui_hooks, mw
from aqt.operations import CollectionOp, QueryOp
from aqt.operations.deck import add_deck, set_deck_collapsed
from aqt.qt import (
    QCursor,
    QEvent,
    QGraphicsOpacityEffect,
    QGridLayout,
    QMenu,
    QPoint,
    QDesktopServices,
    QUrl,
    QLabel,
    QBuffer,
    QIODevice,
    QMessageBox,
    QIcon,
    QObject,
    QPainter,
    QParallelAnimationGroup,
    QPixmap,
    QPropertyAnimation,
    QRect,
    QShortcut,
    QKeySequence,
    QStackedLayout,
    QTimer,
    Qt,
    QWebEngineScript,
    QWidget,
    QVBoxLayout,
)
from PyQt6.QtGui import QRegion
from aqt.customstudy import CustomStudy
from aqt import sync as native_sync
from aqt.addons import AddonsDialog
from aqt.overview import OverviewBottomBar
from aqt.preferences import Preferences
from aqt.progress import ProgressDialog
from aqt.reviewer import Reviewer, ReviewerBottomBar
from aqt.sync import full_sync, sync_login
from aqt.toolbar import TopToolbar
from aqt.utils import GetTextDialog, no_bundled_libs, showText, tr
from aqt.webview import AnkiWebView

from . import collection as db, lookup
from .forecast import forecast
from .xp import history as challenge_history
from .mcp_server import MCPServer

WEB = Path(__file__).parent / "web"
# Each role has a light and a dark shade, in that order.
PALETTES = json.loads((WEB / "palettes.json").read_text(encoding="utf-8"))
CSS = ("fonts.css", "base.css", "swiss.css", "nav.css")
PET_SCRIPTS = ("pet-flight.js", "pet-art.js", "pets.js")
COMMON = ("art.js", "locales.js", "shared.js")
KEYS = {
    **lookup.KEYS,
    "deck": ["Space", "Enter"], "home": ["Tab+Enter"], "back": ["Ctrl+["],
    "find": ["Ctrl+D"], "sync": ["Ctrl+S"], "show": ["Space", "Enter"],
    "again": ["1"], "hard": ["2"], "good": ["3", "Space"], "easy": ["4"],
}
RATINGS = ("again", "hard", "good", "easy")
DEFAULTS = {
    **lookup.OPTIONS,
    "showPinned": (False, True),
    "language": ("auto", "en", "it", "es", "fr", "pt", "de", "hu", "pl"),
    "showXP": (False, True),
    "showFacts": (False, True),
    "showDeckOverview": (True, False),
    "showRecents": (True, False),
    "showRemaining": ("hover", "never", "always"),
    "hideStudyNav": (False, True),
    "showPet": (False, True),
    "pet": ("cat", "dog", "bird"),
    "petSize": ("small", "regular", "big"),
    "petPages": ("study", "all", "other"),
    "petSpeech": (True, False),
    "petSounds": (False, True),
    "passFail": (False, True),
    "autoSyncMinutes": ("never", "5", "15", "60"),
    "theme": ("system", "dark", "light"),
    "accent": tuple(PALETTES),
    "icon": ("default", "match", "light", "dark"),
}


@cache
def provider_art(name, dark):
    from PyQt6.QtGui import QColor, QImage

    png = WEB / f"provider-{name}.png"
    if not png.exists():
        return "svg+xml", (WEB / f"provider-{name}.svg").read_bytes()
    if name == "DeepSeek":
        # The supplied whale is blue on white. Use its red channel as coverage.
        image = QImage(str(png)).convertToFormat(QImage.Format.Format_ARGB32)
        ink = QColor("#8196ff" if dark else "#4d6bfe")
        for y in range(image.height()):
            for x in range(image.width()):
                ink.setAlpha(min(255, round((255 - image.pixelColor(x, y).red()) * 255 / 178)))
                image.setPixelColor(x, y, ink)
    elif dark and name in ("ChatGPT", "Grok"):
        image = QImage(str(png))
        image.invertPixels()
    else:
        return "png", png.read_bytes()
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return "png", bytes(buffer.data())


@cache
def provider_icons(dark):
    icons = {}
    for name in (*lookup.ENGINES, *lookup.CHATS):
        kind, data = provider_art(name, dark)
        icons[name] = f"data:image/{kind};base64," + base64.b64encode(data).decode()
    return icons


@cache
def asset(name):
    return (WEB / name).read_text(encoding="utf-8")


@cache
def icon_svg(accent, dark):
    source = asset("icon-dark.svg" if dark else "icon.svg")
    return source.replace(PALETTES["orange"]["icon"][dark], PALETTES[accent]["icon"][dark]).encode()


def style(*files):
    return "<style>" + "\n".join(map(asset, files)) + "</style>"


def js(obj):
    return json.dumps(obj, ensure_ascii=True).replace("<", "\\u003c")


def script(settings, files, extra=""):
    return (
        "<script>(()=>{let prefs="
        + js(settings)
        + ";const palettes=" + js(PALETTES)
        + ";\n"
        + "\n".join(map(asset, files))
        + "\n"
        + extra
        + "})();</script>"
    )


def streak(history):
    day = date.fromisoformat(history["today"])
    days = {row[0] for row in history["rows"]}
    if day.isoformat() not in days:
        day -= timedelta(days=1)
    n = 0
    while day.isoformat() in days:
        n += 1
        day -= timedelta(days=1)
    return n


class Selection(NamedTuple):
    changes: OpChanges
    available: bool | Exception


class BetterAnki(QObject):
    def __init__(self):
        super().__init__(mw)
        self.mcp = MCPServer(self.busy, lambda counts: self.send("mcpUsage", counts))
        self.titlebar = None
        self.original = mw.app.windowIcon(), mw.windowIcon()
        image = QPixmap()
        if sys.platform == "darwin":
            for parent in Path(aqt.__file__).resolve().parents:
                if parent.name == "Resources":
                    image = QIcon(str(parent / "anki.icns")).pixmap(96, 96)
                    break
        if image.isNull():
            image = QIcon("icons:anki.png").pixmap(64, 64)
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        self.anki_icon = ""
        if image.save(buffer, "PNG"):
            self.anki_icon = "data:image/png;base64," + bytes(buffer.data().toBase64()).decode()
        self.cover = None
        self.fact_cache = {}
        self.audit_cache = {}
        self.dashboard_cache = db.DashboardCache()
        self.conf = mw.addonManager.getConfig(__package__) or {}
        if "petEverywhere" in self.conf:
            self.conf["petPages"] = "all" if self.conf.pop("petEverywhere") else "study"
        self.pet_pose = None
        former = self.conf.pop("mainAI", None)
        if former in lookup.CHATS:
            self.conf["legacyShortcutProvider"] = former
            self.conf["also" + former] = True
            self.conf.setdefault("alsoChatGPT", False)
        if isinstance(self.conf.get("showRemaining"), bool):
            self.conf["showRemaining"] = "always" if self.conf["showRemaining"] else "never"
        self.sync_pending = False
        native_status = mw.toolbar.set_sync_status

        def sync_status_changed(status):
            native_status(status)
            self.sync_pending = bool(status.required)
            if self.open:
                self.send("syncPending", self.sync_pending)
                self.toolbar()

        mw.toolbar.set_sync_status = sync_status_changed
        self.open = self.closing = False
        self.generation = self.run = 0
        self.target = "Decks"
        self.syncing = self.manual = False
        self.lookup_panel = None
        self.native_host = QWidget(mw)
        layout = QVBoxLayout(self.native_host)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(mw.toolbarWeb)
        self.study_host = QWidget(self.native_host)
        layout.addWidget(self.study_host, 1)
        study = QGridLayout(self.study_host)
        study.setContentsMargins(0, 0, 0, 0)
        study.setSpacing(0)
        study.setRowStretch(0, 1)
        study.addWidget(mw.web, 0, 0)
        study.addWidget(mw.bottomWeb, 1, 0)
        self.pet_overlay = False
        # Settings overlays the reviewer. Ordinary pages are mutually exclusive.
        self.pages = QStackedLayout()
        self.pages.setStackingMode(QStackedLayout.StackingMode.StackAll)
        mw.mainLayout.addLayout(self.pages, 1)
        self.pages.addWidget(self.native_host)
        self.view = AnkiWebView(mw)
        self.view.setVisible(False)
        # Settings shares the dashboard WebView, with the live study views underneath.
        self.view.page().setBackgroundColor(Qt.GlobalColor.transparent)
        self.view.page().javaScriptConfirm = self.confirm
        self.pages.addWidget(self.view)
        # The reviewer and answer bar are independent documents. Loading the
        # latter during a throw can stall more than two animation frames.
        self.prepared_reviewer = {}
        self.warming_reviewer = False
        self.selecting_deck = False
        self.track_reviewer_document(
            mw.web, "typeof _showQuestion === 'function' && document.getElementById('qa')?.childNodes.length === 0"
        )
        self.track_reviewer_document(
            mw.bottomWeb, "typeof showQuestion === 'function' && document.getElementById('middle')?.childElementCount === 0"
        )
        show_finished = mw.overview._show_finished_screen

        def show_styled_finished():
            previous = mw.web.url()
            if self.open and mw.state == "overview" and self.pending_page is None:
                # Collection operations can reload /congrats without changing state.
                direct = self.finished_request == self.transition
                self.transition += 1
                if self.pending_study:
                    self.arm_overview_timeout()
                elif self.cover is None:
                    self.cover_frame()
                else:
                    self.arm_cover_timeout()
                self.set_finding(False)
                if self.prepare_finished_page(direct):
                    return
            show_finished()
            if self.open and previous.path() == "/congrats" and previous == mw.web.url():
                # With the same #night fragment Chromium can skip navigation
                # entirely. Anki has already queued its new-document callbacks.
                mw.web.reload()

        mw.overview._show_finished_screen = show_styled_finished
        self.transition = 0
        self.pending_study = set()
        self.finished_request = None
        self.paint_ack = None
        self.loading_deck_views = set()
        self.finding = False
        self.pet_menu = False
        self.pending_page = None
        self.sync_timer = QTimer(self)
        self.sync_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.sync_timer.timeout.connect(self.auto_sync)
        self.refresh_timer = QTimer(self)
        self.refresh_timer.setSingleShot(True)
        self.refresh_timer.timeout.connect(self.refresh)
        self.shortcuts = [
            s
            for s in mw.findChildren(QShortcut)
            if s.key().toString().lower() in ("d", "s", "a", "b", "t", "y")
        ]
        self.disabled = []
        original_tooltip = native_sync.tooltip
        def sync_tooltip(msg, *args, **kwargs):
            if (self.open or self.closing) and msg == tr.sync_collection_complete():
                self.message("Sync complete")
            else:
                original_tooltip(msg, *args, **kwargs)
        native_sync.tooltip = sync_tooltip
        mw.app.installEventFilter(self)
        gui_hooks.profile_did_open.append(self.start)
        gui_hooks.profile_will_close.append(self.stop)
        gui_hooks.state_will_change.append(self.before_state)
        gui_hooks.state_did_change.append(self.state)
        gui_hooks.webview_will_set_content.append(self.decorate)
        gui_hooks.webview_did_receive_js_message.append(self.nav_command)
        gui_hooks.reviewer_did_show_question.append(self.question)
        gui_hooks.reviewer_will_answer_card.append(self.check_rating)
        gui_hooks.reviewer_did_answer_card.append(self.pet_rating)
        gui_hooks.webview_will_show_context_menu.append(self.lookup_menu)
        gui_hooks.card_will_show.append(self.card_html)
        gui_hooks.deck_browser_did_render.append(self.deck_rendered)
        gui_hooks.overview_did_refresh.append(self.overview_rendered)
        gui_hooks.deck_browser_will_show_options_menu.append(self.style_deck_menu)
        gui_hooks.deck_options_did_load.append(self.style_deck_options)
        gui_hooks.operation_did_execute.append(self.changed)
        gui_hooks.day_did_change.append(self.request_refresh)
        gui_hooks.sync_will_start.append(lambda: self.sync_status(True))
        gui_hooks.sync_did_finish.append(lambda: self.sync_status(False))
        gui_hooks.media_sync_did_start_or_stop.append(lambda _: self.indicator())
        mw.app.styleHints().colorSchemeChanged.connect(self.system_changed)
        mw.addonManager.setConfigAction(__package__, lambda: self.go("Settings"))

    def style_deck_menu(self, menu, did):
        menu.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.style_dialog(menu)
        menu.setProperty("betterAnkiDeckMenu", True)
        if self.conf.get("showPinned"):
            did = str(did)
            pinned = did in self.pins()
            labels = {
                "it": ("Fissa", "Rimuovi"), "es": ("Fijar", "Desfijar"),
                "fr": ("Épingler", "Désépingler"), "de": ("Anheften", "Lösen"),
                "pt": ("Fixar", "Desafixar"), "hu": ("Rögzítés", "Feloldás"),
                "pl": ("Przypnij", "Odepnij"),
            }
            label = labels.get(self.prefs()["lang"], ("Pin", "Unpin"))[pinned]
            menu.addAction(label).triggered.connect(lambda: self.set_pin(did, not pinned))

    def pins(self):
        return (mw.pm.profile or {}).get("betterankiPins", [])

    def set_pin(self, did, add):
        pins = [item for item in self.pins() if item != did]
        if add:
            if len(pins) >= 4:
                self.message("Four decks are pinned. Unpin one in its menu or Settings first.")
                return
            pins.append(did)
        mw.pm.profile["betterankiPins"] = pins
        mw.pm.save()
        self.send("settings", self.dashboard_prefs(self.prefs()))
        self.request_refresh()

    def lookup_menu(self, web, menu):
        if not self.open or web is not mw.web or mw.state != "review":
            return
        menu.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.style_dialog(menu)
        anchor = QCursor.pos()
        web.page().runJavaScript("""(() => {
            const selection = getSelection();
            if (!selection.rangeCount || !selection.toString().trim()) return null;
            const r = selection.getRangeAt(0).getBoundingClientRect();
            return [r.left, r.top, r.width, r.height, innerWidth];
        })()""", lambda rect: self.position_lookup(menu, anchor, rect))
        selected = web.selectedText().strip()
        card = mw.reviewer.card
        prefs = self.prefs()
        logos = {}
        bindings = [(action, "Ctrl+C") for action in menu.actions()
                    if action.text().replace("&", "") in ("Copy", tr.actions_copy())]
        for provider in dict.fromkeys(name for _, name in lookup.targets(prefs)):
            label = ("Search with " if provider in lookup.ENGINES else "Ask ") + provider
            if label in [a.text() for a in menu.actions()]:
                continue
            action = menu.addAction(label)
            logo = QPixmap()
            logo.loadFromData(provider_art(provider, prefs["dark"])[1])
            logos[action] = logo
            bindings.append((action, lookup.menu_binding(prefs, provider, selected)))
            action.triggered.connect(
                lambda checked=False, name=provider: self.lookup(name, selected, card))
        lookup.keycaps(menu, bindings, prefs, logos)

    def position_lookup(self, menu, anchor, rect):
        from PyQt6 import sip
        if sip.isdeleted(menu) or not menu.isVisible():
            return
        if rect:
            x, y, width, height, viewport = rect
            scale = mw.web.width() / max(viewport, 1)
            top = mw.web.mapToGlobal(QPoint(round((x + width / 2) * scale), round(y * scale)))
            bottom = top.y() + round(height * scale)
        else:
            top = anchor
            bottom = anchor.y()
        screen = mw.app.screenAt(top) or mw.screen()
        bounds = QRect(mw.web.mapToGlobal(QPoint()), mw.web.size())
        bounds = bounds.intersected(screen.availableGeometry()).adjusted(8, 8, -8, -8)
        if bounds.isEmpty():
            return
        menu.setMaximumSize(bounds.size())
        x = top.x() - menu.width() // 2
        y = bottom + 7
        if y + menu.height() > bounds.bottom():
            y = top.y() - menu.height() - 7
        menu.move(max(bounds.left(), min(x, bounds.right() - menu.width())),
                  max(bounds.top(), min(y, bounds.bottom() - menu.height())))

    def lookup(self, provider, selected, card):
        if not self.open or mw.state != "review" or not card or mw.reviewer.card is not card:
            return
        if not self.lookup_panel:
            self.lookup_profile = lookup.profile(self)
            self.lookup_panel = lookup.Panel(self.study_host, self.lookup_profile, asset("draft.js"), self.tone(), self.style_dialog)
        args = lookup.request(provider, selected, card, revealed=mw.reviewer.state == "answer")
        prefs = self.prefs()
        self.lookup_panel.engine = prefs["engine"] if prefs["webSearch"] else None
        self.lookup_panel.open_request(*args)

    def bindings(self):
        return {**KEYS, **(mw.pm.profile or {}).get("betterankiKeys", {})}

    def reconcile_shortcuts(self):
        profile = mw.pm.profile
        saved = profile.setdefault("betterankiKeys", {})
        migrate = not profile.get("betterankiIndividualAI")
        if migrate:
            former = self.conf.get("legacyShortcutProvider", "ChatGPT")
            if former != "ChatGPT" or any(k.startswith(("lookup:main:", "lookup:ChatGPT:")) for k in saved):
                lookup.migrate_keys(saved, former)
            profile["betterankiIndividualAI"] = True
        changes = lookup.resolve_conflicts(self.prefs(), saved)
        if changes:
            profile.setdefault("betterankiKeyChanges", []).extend(changes)
        if migrate or changes:
            mw.pm.save()

    def handle_key(self, event):
        # Study Now and the next page use the same keys. Anki can move
        # focus to its native buttons before the new page is visible.
        leaving = self.pending_page == "Decks"
        loading = self.pending_study or (mw.state == "overview" and self.cover is not None)
        if (leaving or loading) and event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            event.accept()
            return True
        # Qt maps Command to Control on macOS, matching portable sequences on Windows.
        key = QKeySequence(event.keyCombination()).toString()
        key = key.replace("Num+", "").replace("Return", "Enter").replace("PgDown", "PageDown").replace("PgUp", "PageUp")
        if key in ("Backtab", "Shift+Backtab"):
            key = "Shift+Tab"
        bindings = self.bindings()
        if self.pet_menu or self.finding or self.pending_page == "Settings":
            if event.type() == QEvent.Type.ShortcutOverride:
                event.accept()
                return True
            return False
        if mw.state == "deckBrowser":
            # Handle Command/Ctrl before WebEngine translates platform modifiers.
            if (not self.recording and key in bindings["find"]
                    and event.modifiers() & Qt.KeyboardModifier.ControlModifier):
                event.accept()
                if event.type() == QEvent.Type.KeyPress and not event.isAutoRepeat():
                    self.go("Find")
                return True
            # Let Chromium receive configured combinations before Anki's QShortcuts.
            if event.type() == QEvent.Type.ShortcutOverride and (
                self.recording or any(key in keys for name, keys in bindings.items() if name not in lookup.KEYS)
            ):
                event.accept()
                return True
            return False
        if mw.state not in ("review", "overview"):
            return False
        review = mw.state == "review"
        # Leave printable keys to type-in-the-answer cards and editable templates.
        focus = mw.app.focusWidget()
        if (review and focus and focus.inputMethodQuery(Qt.InputMethodQuery.ImEnabled)
                and key != "Enter" and not event.modifiers() & Qt.KeyboardModifier.ControlModifier):
            return False
        answer = review and mw.reviewer.state == "answer"
        actions = ["back", "sync", "find"] + [a for a in bindings if a.startswith("deck:")]
        if review:
            if any(key in bindings[name] for name in lookup.KEYS):
                match = lookup.shortcut(self.prefs(), key, mw.web.selectedText().strip())
                if match:
                    event.accept()
                    if event.type() == QEvent.Type.KeyPress and not event.isAutoRepeat():
                        self.lookup(*match, mw.reviewer.card)
                    return True
            actions.extend(RATINGS if answer else ("show",))
        action = next((a for a in actions if key in bindings[a]), None)
        # Suppress the built-in grading keys after the user reassigns them.
        if not action and not (review and key in ("Space", "Enter", "1", "2", "3", "4")):
            return False
        event.accept()
        if event.type() == QEvent.Type.ShortcutOverride or event.isAutoRepeat() or not action:
            return True
        if action == "back":
            self.go("Decks")
        elif action == "sync":
            self.sync()
        elif action == "find":
            self.find_deck()
        elif action.startswith("deck:"):
            if not self.busy():
                self.go(action)
        elif action == "show":
            mw.reviewer.onEnterKey()
        else:
            mw.reviewer._answerCard(RATINGS.index(action) + 1)
        return True

    def position_deck_menu(self, menu, anchor):
        screen = mw.app.screenAt(anchor) or mw.screen()
        available = screen.availableGeometry()
        bounds = QRect(mw.mapToGlobal(QPoint()), mw.size()).intersected(available)
        if bounds.isEmpty():
            bounds = available
        bounds.adjust(8, 8, -8, -8)
        menu.setMaximumSize(bounds.size())

        def place(start, length, point, size):
            last = start + length - size
            preferred = point if point <= last else point - size
            return max(start, min(preferred, last))

        menu.move(
            place(bounds.x(), bounds.width(), anchor.x(), menu.width()),
            place(bounds.y(), bounds.height(), anchor.y(), menu.height()),
        )

    def web_css(self, file, role):
        light, dark = PALETTES[self.prefs()["accent"]][role]
        return (asset("fonts.css") + asset(file)
                + f':root[data-ba="light"] {{ --ba-accent: {light}; }}'
                + f':root[data-ba="dark"] {{ --ba-accent: {dark}; }}')

    def style_deck_options(self, dialog):
        dialog.setProperty("betterAnkiOptions", True)
        css = self.web_css("deck-options.css", "native")
        dialog.web.eval(f"""
            (() => {{
                document.documentElement.dataset.ba = {js(self.tone())};
                const style = document.getElementById("ba-options") || document.createElement("style");
                style.id = "ba-options";
                style.textContent = {js(css)};
                document.head.append(style);
            }})();
        """)

    def style_dialog(self, dialog):
        dialog.setProperty("betterAnkiDialog", True)
        prefs = self.prefs()
        palette = PALETTES[prefs["accent"]]
        colors = {
            "bg": ("#fafaf7", "#181917"),
            "fg": ("#191a18", "#d9dad2"),
            "panel": ("#ffffff", "#20211f"),
            "line": ("#d9dad2", "#454641"),
            "muted": ("#72746d", "#91938b"),
            "rule": ("#d3d4ca", "#343632"),
            "accent": palette["native"],
            "hover": ("#edeee9", "#343632"),
            "progress": palette["progress"],
        }
        sheet = asset("dialogs.qss")
        for key, pair in colors.items():
            sheet = sheet.replace("@" + key, pair[prefs["dark"]])
        if dialog.styleSheet() != sheet:
            dialog.setStyleSheet(sheet)

    def confirm(self, frame, text):
        box = QMessageBox(self.view)
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(text or "")
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        box.setDefaultButton(QMessageBox.StandardButton.No)
        self.style_dialog(box)
        accepted = box.exec() == QMessageBox.StandardButton.Yes
        box.deleteLater()
        return accepted

    def eventFilter(self, obj, event):
        if (self.lookup_panel and isinstance(obj, QWidget)
                and event.type() in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress)
                and (obj is self.lookup_panel or self.lookup_panel.isAncestorOf(obj))):
            # Keep Anki's global shortcuts out of login fields and chat editors.
            if event.type() == QEvent.Type.ShortcutOverride:
                event.accept()
                return True
            browser = self.lookup_panel.browser
            if obj is browser or browser.isAncestorOf(obj):
                return lookup.browser_edit(browser, event)
            return False
        if (event.type() in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress)
                and self.open and isinstance(obj, QWidget) and obj.window() is mw
                and not mw.app.activeModalWidget() and not mw.app.activePopupWidget()):
            # Chromium can forward unhandled keys to the main window.
            focus = mw.focusWidget()
            if self.lookup_panel and focus and self.lookup_panel.isAncestorOf(focus):
                event.accept()
                return True
            if self.handle_key(event):
                return True
        if event.type() == QEvent.Type.Show:
            # Qt has measured all actions by Show, including other add-ons' entries.
            if isinstance(obj, QMenu) and hasattr(obj, "place_lookup_items"):
                obj.place_lookup_items()
            if isinstance(obj, QMenu) and obj.property("betterAnkiDeckMenu"):
                self.position_deck_menu(obj, QCursor.pos())
            # The legacy export module was removed in 26.9.5. Match both
            # dialogs without importing optional Anki modules at startup.
            is_export = type(obj).__name__ == "ExportDialog" and type(obj).__module__ in (
                "aqt.import_export.exporting",
                "aqt.exporting",
            )
            if is_export or isinstance(obj, (AddonsDialog, Preferences, ProgressDialog, CustomStudy)):
                self.style_dialog(obj)
            elif isinstance(obj, GetTextDialog) and obj.question == tr.decks_new_deck_name():
                self.style_dialog(obj)
        if obj is not mw:
            return False
        if event.type() == QEvent.Type.Hide and self.closing:
            # Anki hides the window only after profile sync and backup complete.
            # Its progress manager can still be waiting out the 500 ms minimum
            # display time. Let it own cleanup, but hide the dialog with its parent.
            self.closing = False
            self.style_titlebar(None)
            progress = getattr(mw.progress, "_win", None)
            if isinstance(progress, ProgressDialog):
                progress.hide()
            self.view.setHtml("<html></html>")
            self.visible(False)
            mw.app.setWindowIcon(self.original[0])
            mw.setWindowIcon(self.original[1])
        if event.type() == QEvent.Type.Close and self.manual:
            event.ignore()
            self.message("Wait for sync to finish")
            return True
        return False

    def prefs(self):
        p = {
            key: self.conf.get(key) if self.conf.get(key) in opts else opts[0]
            for key, opts in DEFAULTS.items()
        }
        lang = p["language"]
        if lang == "auto":
            lang = anki.lang.current_lang[:2]
        p["lang"] = lang if lang in DEFAULTS["language"] else "en"
        active = {target for target, _ in lookup.targets(p)}
        p["keys"] = {name: keys for name, keys in self.bindings().items()
                     if not name.startswith("lookup:") or name.split(":")[1] in active}
        p["pins"] = self.pins()
        p["mac"] = sys.platform == "darwin"
        p["syncPending"] = self.sync_pending
        p["it"] = lang == "it"
        dark = mw.app.styleHints().colorScheme() == Qt.ColorScheme.Dark
        p["dark"] = dark if p["theme"] == "system" else p["theme"] == "dark"
        p["github"] = bool(self.github())
        p["factHistory"] = (mw.pm.profile or {}).get("betterankiFacts", [])
        p["icons"] = {
            key: "data:image/svg+xml;base64,"
            + base64.b64encode(icon_svg(p["accent"], key == "dark")).decode()
            for key in ("dark", "light")
        }
        p["icons"]["default"] = self.anki_icon
        return p

    def dashboard_prefs(self, prefs):
        prefs["mathJaxUrl"] = self.view.webBundlePath("js/vendor/mathjax/tex-chtml-full.js")
        prefs["keyChanges"] = mw.pm.profile.get("betterankiKeyChanges", [])
        prefs["engines"] = list(lookup.ENGINES)
        prefs["providerIcons"] = provider_icons(prefs["dark"])
        prefs["mcp"] = self.mcp.settings()
        if prefs["showFacts"]:
            from .facts import localized_facts
            scores = self.fact_cache.get("scores", mw.pm.profile.get("betterankiFactScores"))
            prefs["facts"] = localized_facts(prefs["lang"], scores)
        return prefs

    def github(self):
        url = self.conf.get("github") or "https://github.com/MoscatelliMarco/BetterAnki"
        if (
            isinstance(url, str)
            and url.startswith("https://github.com/")
            and urlparse(url).path.strip("/")
        ):
            return url

    def style_titlebar(self, dark):
        # Qt exposes the NSView on Cocoa. Keep the native drag region and
        # traffic lights, including macOS fullscreen and window management.
        if sys.platform != "darwin" or mw.app.platformName() != "cocoa":
            return
        from ctypes import CDLL, CFUNCTYPE, c_bool, c_char_p, c_double, c_float, c_long, c_void_p

        objc = CDLL("/usr/lib/libobjc.A.dylib")
        selector = CFUNCTYPE(c_void_p, c_char_p)(("sel_registerName", objc))
        get_class = CFUNCTYPE(c_void_p, c_char_p)(("objc_getClass", objc))
        def send(obj, name, result=c_void_p, *args):
            call = CFUNCTYPE(result, c_void_p, c_void_p, *(kind for kind, _ in args))
            return call(("objc_msgSend", objc))(obj, selector(name), *(value for _, value in args))

        window = send(int(mw.winId()), b"window")
        if not window:
            return

        def set_value(obj, name, kind, value):
            send(obj, name, None, (kind, value))

        if dark is None:
            if self.titlebar:
                color, visibility, transparent, label = self.titlebar
                if label:
                    mw.windowTitleChanged.disconnect(self.update_title)
                    self.update_title = None
                    send(label, b"removeFromSuperview", None)
                    send(label, b"release", None)
                set_value(window, b"setBackgroundColor:", c_void_p, color)
                set_value(window, b"setTitleVisibility:", c_long, visibility)
                set_value(window, b"setTitlebarAppearsTransparent:", c_bool, transparent)
                send(color, b"release", None)
                self.titlebar = None
            return

        if not self.titlebar:
            color = send(window, b"backgroundColor")
            button = send(window, b"standardWindowButton:", c_void_p, (c_long, 2))  # Zoom
            bar = send(button, b"superview")
            label = None
            if bar:
                # A noneditable AppKit label follows the native titlebar during resize.
                label = send(get_class(b"NSTextField"), b"labelWithString:", c_void_p,
                             (c_void_p, send(window, b"title")))
                send(label, b"retain")
                set_value(label, b"setTranslatesAutoresizingMaskIntoConstraints:", c_bool, False)
                set_value(label, b"setLineBreakMode:", c_long, 4)  # Truncate long profile names.
                send(label, b"setContentCompressionResistancePriority:forOrientation:", None,
                     (c_float, 1), (c_long, 0))
                font = send(get_class(b"NSFont"), b"boldSystemFontOfSize:", c_void_p, (c_double, 13))
                set_value(label, b"setFont:", c_void_p, font)
                set_value(bar, b"addSubview:", c_void_p, label)
                for anchor, target in ((b"centerXAnchor", bar), (b"centerYAnchor", button)):
                    constraint = send(send(label, anchor), b"constraintEqualToAnchor:", c_void_p,
                                      (c_void_p, send(target, anchor)))
                    set_value(constraint, b"setActive:", c_bool, True)
                # Reserve symmetric space for the traffic lights on either side.
                limit = send(send(label, b"widthAnchor"), b"constraintLessThanOrEqualToAnchor:constant:",
                             c_void_p, (c_void_p, send(bar, b"widthAnchor")), (c_double, -176))
                set_value(limit, b"setActive:", c_bool, True)

                def update_title(text):
                    title = send(get_class(b"NSString"), b"stringWithUTF8String:", c_void_p,
                                 (c_char_p, text.encode()))
                    set_value(label, b"setStringValue:", c_void_p, title)

                self.update_title = update_title
                mw.windowTitleChanged.connect(update_title)
            self.titlebar = (send(color, b"retain"), send(window, b"titleVisibility", c_long),
                             send(window, b"titlebarAppearsTransparent", c_bool), label)

        def rgb(r, g, b):
            return send(get_class(b"NSColor"), b"colorWithSRGBRed:green:blue:alpha:", c_void_p,
                        (c_double, r / 255), (c_double, g / 255), (c_double, b / 255), (c_double, 1))

        label = self.titlebar[3]
        if label:
            set_value(label, b"setTextColor:", c_void_p, rgb(173, 174, 167) if dark else rgb(91, 92, 86))
            set_value(window, b"setTitleVisibility:", c_long, 1)
        set_value(window, b"setBackgroundColor:", c_void_p, rgb(25, 26, 24) if dark else rgb(250, 250, 247))
        set_value(window, b"setTitlebarAppearsTransparent:", c_bool, True)

    def appearance(self):
        p = self.prefs()
        if self.lookup_panel:
            self.lookup_panel.engine = p["engine"] if p["webSearch"] else None
        self.style_titlebar(p["dark"])
        for widget in mw.app.topLevelWidgets():
            if not widget.isVisible():
                continue
            if widget.property("betterAnkiDialog"):
                self.style_dialog(widget)
            elif widget.property("betterAnkiOptions"):
                self.style_deck_options(widget)
        if p["icon"] == "default":
            app, window = self.original
        else:
            dark = p["dark"] if p["icon"] == "match" else p["icon"] == "dark"
            from PyQt6.QtSvg import QSvgRenderer

            source = QSvgRenderer(icon_svg(p["accent"], dark))
            app = window = QIcon()
            for size in (16, 32, 64, 128, 256, 512, 1024):
                canvas = QPixmap(size, size)
                canvas.fill(Qt.GlobalColor.transparent)
                painter = QPainter(canvas)
                if sys.platform == "darwin":
                    # Match the inset of the neighboring Dock tiles at every resolution.
                    inset = round(size * 0.095)
                    painter.setViewport(inset, inset, size - 2 * inset, size - 2 * inset)
                source.render(painter)
                painter.end()
                app.addPixmap(canvas)
        mw.app.setWindowIcon(app)
        mw.setWindowIcon(window)
        self.send("settings", self.dashboard_prefs(p))
        self.toolbar()
        if mw.state == "overview":
            mw.web.eval(f"window.baReviewSettings?.({js(self.pet_prefs())})")
        if mw.state == "review":
            # Keep the floor at the same height through the last exit frame.
            if p["showPet"] or not self.pet_overlay:
                self.set_pet_overlay(self.pet_enabled(studying=True))
            mw.web.eval(f"window.baReviewSettings?.({js(self.pet_prefs())})")
            review_color = PALETTES[p["accent"]]["review"][p["dark"]]
            for web in (mw.web, mw.bottomWeb):
                web.eval(f"""
                    document.documentElement.dataset.ba = {js(self.tone())};
                    document.documentElement.style.setProperty("--ba-accent", {js(review_color)});
                """)
            mw.bottomWeb.eval(
                f"document.body.dataset.remaining = {js(p['showRemaining'])};"
                f"window.baPassFail?.({js(p['passFail'])});"
                f"window.baPetBar?.({js(self.pet_overlay)})"
            )
            mw.bottomWeb.adjustHeightToFit()

    def tone(self):
        return "dark" if self.prefs()["dark"] else "light"

    def system_changed(self, *_):
        if self.open and self.conf.get("theme", "system") == "system":
            self.appearance()

    def start(self):
        # Third-party reviewer hooks can expect a selected card, or add
        # scripts that should run only at the start of an actual review.
        self.can_warm_reviewer = not any(
            name != __package__ and mw.addonManager.isEnabled(name)
            for name in mw.addonManager.allAddons()
        )
        self.pet_pose = None
        self.closing = False
        self.audit_cache = {}
        self.dashboard_cache = db.DashboardCache()
        self.fact_cache = {}
        self.recording = False
        self.reconcile_shortcuts()
        self.open = True
        try:
            self.mcp.load()
        except OSError as exc:
            self.message(str(exc))
        self.target = "Decks"
        self.run = 0
        mw.web.setMinimumWidth(320)
        self.view.set_bridge_command(self.command, self)
        content = '<main id="swiss" class="app b"></main>' + script(
            self.dashboard_prefs(self.prefs()),
            (*COMMON, *PET_SCRIPTS, "pet-sounds.js", "xp.js", "finder.js", "decks.js", "stats.js", "preview.js", "editor.js", "chord.js", "preferences.js", "app.js"),
        )
        # Fetch static reviewer resources without opening a session, running
        # card scripts or starting audio, timers or scheduler operations.
        prefetch = "".join(
            f'<link rel="prefetch" href="{self.view.webBundlePath(path)}">'
            for path in ("js/reviewer.js", "js/reviewer-bottom.js", "css/reviewer.css")
        )
        self.view.stdHtml(
            content,
            head=prefetch + style(*CSS, "editor.css", "layout.css", "finder.css", "xp.css")
            + """<script>window.MathJax={startup:{typeset:false},
            tex:{packages:['base','ams','newcommand','noundefined','boldsymbol','mathtools']}}
            </script>""",
            js=[],
            context=self,
            default_css=False,
        )
        self.appearance()
        self.state(mw.state, "startup")
        if mw.state == "deckBrowser":
            self.refresh_timer.stop()
            self.refresh()
        mw.toolbar.update_sync_status()
        self.configure_sync_timer()

    def close_lookup(self):
        if self.lookup_panel:
            self.lookup_panel.dismiss()
            self.lookup_panel.deleteLater()
            self.lookup_profile.deleteLater()
            self.lookup_panel = self.lookup_profile = None

    def stop(self):
        self.set_finding(False)
        self.close_lookup()
        self.mcp.stop()
        self.drop_cover()
        self.closing = True
        self.open = False
        self.invalidate_reviewer()
        self.generation += 1
        self.refresh_timer.stop()
        self.sync_timer.stop()
        # Leave the current frame in place while Anki runs its close sequence.

    def visible(self, on, *, settings=False):
        page = self.view if on else self.native_host
        page.show()
        self.pages.setCurrentWidget(page)
        page.raise_()
        # A re-shown WebEngine widget can present its last texture even
        # through a Qt mask on macOS. Leave it mounted and clear its content
        # in Chromium while the native reviewer owns input.
        self.view.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, not on)
        if not on and not self.open:
            self.view.hide()
        self.native_host.clearMask()
        if settings:
            mw.toolbarWeb.setVisible(not self.hide_study_nav())
        else:
            if on:
                self.native_host.hide()
            elif mw.state in ("review", "overview"):
                self.send("reviewStarted", None)
            mw.toolbarWeb.setVisible(not on and not self.hide_study_nav())
            mw.web.setVisible(not on)
            mw.bottomWeb.setVisible(not on and not self.pet_overlay)
        if on:
            for s in self.shortcuts:
                if s.isEnabled():
                    self.disabled.append(s)
                    s.setEnabled(False)
            self.view.setFocus()
        else:
            for s in self.disabled:
                s.setEnabled(True)
            self.disabled.clear()
        if self.cover is not None:
            self.cover.raise_()

    def deck_rendered(self, browser):
        # AnkiWebView.setHtml() explicitly calls show() after every redraw.
        if self.open and mw.state == "deckBrowser":
            browser.web.hide()
            mw.bottomWeb.setVisible(False)
            # Both views are reused by the reviewer. An old domDone arriving
            # during review would flush the question into the deck document.
            loading = self.loading_deck_views = {browser.web, mw.bottomWeb}
            for web in tuple(loading):
                web.evalWithCallback("true", lambda _, web=web: loading.discard(web))
            if not self.conf.get("showDeckOverview", True):
                QTimer.singleShot(250, self.warm_reviewer)

    def track_reviewer_document(self, web, is_blank):
        set_html = web.setHtml

        def load_document(html, context=None):
            # Consume only pristine, byte-identical HTML once. A changed
            # timer, preference or template falls back to Anki's own load.
            prepared = self.prepared_reviewer.pop(web, None)
            if (self.open and mw.state == "review" and "card" in self.pending_study
                    and prepared == (html, context)):
                return
            set_html(html, context)
            if self.warming_reviewer:
                loading = self.loading_deck_views
                loading.add(web)
                documents = self.prepared_reviewer

                def ready(blank):
                    loading.discard(web)
                    if blank and self.open and mw.state == "deckBrowser" and loading is self.loading_deck_views:
                        documents[web] = (html, context)

                web.evalWithCallback(is_blank, ready)

        web.setHtml = load_document
        web.loadStarted.connect(lambda: self.prepared_reviewer.pop(web, None))

    def invalidate_reviewer(self):
        self.prepared_reviewer = {}

    def warm_reviewer(self):
        if (not self.open or self.selecting_deck or not self.can_warm_reviewer or mw.state != "deckBrowser"
                or self.prepared_reviewer or self.loading_deck_views or self.syncing or not mw.col
                or mw.col.conf.get("reviewExtra") or not self.native_host.isHidden()):
            return
        self.warming_reviewer = True
        try:
            mw.web.stdHtml(
                mw.reviewer.revHtml(),
                css=["css/reviewer.css"],
                js=["js/reviewer.js"],
                context=mw.reviewer,
            )
            if self.pet_enabled(studying=True) and self.shares_dashboard_pet("review"):
                # Render only the empty native shell. Never assign a card or
                # invoke showQuestion(), which starts Anki's real timer.
                idle = SimpleNamespace(card=SimpleNamespace(time_taken=lambda: 0))
                try:
                    body = Reviewer._bottomHTML(idle)
                except (AttributeError, TypeError):
                    return  # A newer template requires a live reviewer.
                mw.bottomWeb.stdHtml(
                    body,
                    css=["css/toolbar-bottom.css", "css/reviewer-bottom.css"],
                    js=["js/vendor/jquery.min.js", "js/reviewer-bottom.js"],
                    context=ReviewerBottomBar(mw.reviewer),
                )
        finally:
            self.warming_reviewer = False
            mw.web.hide()
            mw.bottomWeb.hide()

    def hide_study_nav(self):
        return self.open and mw.state == "review" and self.conf.get("hideStudyNav") is True

    def drop_cover(self):
        if self.cover is not None:
            self.cover.hide()
            self.cover.deleteLater()
            self.cover = None

    def cover_frame(self):
        page = self.pages.currentWidget()
        self.cover = QLabel(page.parentWidget())
        self.cover.setPixmap(page.grab())
        self.cover.setScaledContents(True)
        self.cover.setGeometry(page.geometry())
        self.cover.show()
        self.cover.raise_()
        self.arm_cover_timeout()

    def arm_cover_timeout(self):
        token = self.transition
        QTimer.singleShot(8000, lambda: self.drop_cover() if token == self.transition else None)

    def arm_overview_timeout(self):
        token = self.transition

        def fallback():
            if self.open and token == self.transition and self.pending_study:
                # A changed /congrats template can omit the embedded footer.
                self.pet_overlay = False
                self.reveal_covered(token)

        QTimer.singleShot(8000, fallback)

    def reveal_covered(self, token):
        if self.open and token == self.transition:
            if mw.state == "overview":
                if self.pending_study:
                    self.pending_study.clear()
                    self.visible(False)
                mw.web.setFocus()
            self.drop_cover()

    def before_state(self, new, old):
        if not self.open:
            return
        prepared = new == "deckBrowser" and self.pending_page == "Decks"
        if self.pending_page == "Settings":
            self.send("endOverlay", None)
        self.transition += 1
        self.set_finding(False)
        self.pet_menu = False
        self.pending_page = None
        self.pending_study.clear()
        self.paint_ack = None
        self.drop_cover()
        from_dashboard = self.pages.currentWidget() is self.view
        if not from_dashboard and (
            new == "overview" or (new == "deckBrowser" and old in ("review", "overview"))
        ):
            self.cover_frame()
        # Read the outgoing document before Anki replaces it.
        if not prepared and old in ("review", "overview") and self.shares_dashboard_pet(old):
            token = self.transition
            def return_pet(pose):
                if self.open and token == self.transition and pose:
                    self.pet_pose = pose
                    if new == "deckBrowser":
                        self.send("restorePet", pose)
            mw.web.page().runJavaScript("window.baPet?.pose()", return_pet)
        self.pet_overlay = new == "review" and self.pet_enabled(studying=True)
        if new == "deckBrowser":
            self.visible(True)
        elif from_dashboard and new in ("review", "overview"):
            if new == "review":
                self.pending_study.update(("card", "buttons"))
                if not self.hide_study_nav():
                    self.pending_study.add("toolbar")
            else:
                self.pending_study.add("overview")
                self.arm_overview_timeout()
            # Keep the outgoing deck live until the native page is ready. An empty
            # QRegion would remove the clip, so place it outside the host.
            self.native_host.setMask(QRegion(-1, -1, 1, 1))
            self.native_host.stackUnder(self.view)
            self.native_host.show()
            mw.toolbarWeb.setVisible(not self.hide_study_nav())
            mw.web.setVisible(True)
            mw.bottomWeb.setVisible(not self.pet_overlay)
            self.view.raise_()
            # Focus the card before Reviewer.show(): changing focus during
            # _showQuestion re-enters refresh_if_needed and loads it twice.
            mw.web.setFocus()
            token = self.transition
            # A broken template or a suspended WebEngine must not trap the user.
            if new == "review":
                QTimer.singleShot(3000, lambda: self.reveal_review(token) if "paint" not in self.pending_study else None)

    def wait_for_paint(self, surfaces, reveal, *, pet_handoff=False):
        # Let each document present a full frame without inserting visible
        # test pixels into the reviewer, footer or dashboard.
        token = self.transition
        pending = set(range(len(surfaces)))

        def acknowledge(index=None):
            if self.paint_ack is not acknowledge or token != self.transition or not self.open:
                return
            pending.discard(index)
            if index is None or not pending:
                self.paint_ack = None
                # With an inline footer the pet, buttons and content already
                # share a single texture. Separate bars still need a Qt repaint.
                if index is None or (self.pending_study and self.pet_overlay):
                    reveal(token)
                    return
                # Chromium's frame callbacks precede Qt receiving the new
                # textures. Allow two display frames for the native repaint.
                for surface in surfaces:
                    surface.update()
                QTimer.singleShot(34, lambda: reveal(token))

        self.paint_ack = acknowledge
        for index, web in enumerate(surfaces):
            # The first uploaded canvas can trail its DOM by one compositor
            # frame. Keep the outgoing pet moving until Qt has that texture.
            ack = f'pycmd("better-painted:{token}:{index}")'
            if pet_handoff and web is mw.web:
                ack = f"requestAnimationFrame(() => {ack})"
            web.eval(f"""
                requestAnimationFrame(() => requestAnimationFrame(() => {ack}));
            """)
        # A hidden or suspended WebEngine document can skip animation frames.
        QTimer.singleShot(800, acknowledge)

    def reveal_review(self, token):
        if self.open and mw.state == "review" and token == self.transition and self.pending_study:
            # If a changed Anki template never supplied actions, retain its
            # native controls instead of revealing an unusable reviewer.
            if self.pet_overlay and "buttons" in self.pending_study:
                self.set_pet_overlay(False)
                mw.bottomWeb.adjustHeightToFit()
            self.pending_study.clear()
            self.visible(False)
            mw.web.setFocus()
            if self.pet_overlay:
                mw.bottomWeb.eval("window.baPetBar?.(true)")
            # Keep rebuilding Recent and its artwork out of the first frames
            # of a moving pet. Returning to Decks always requests fresh data.
            if self.pet_overlay and self.shares_dashboard_pet("review"):
                QTimer.singleShot(300, lambda: self.refresh(review=True) if token == self.transition else None)
            else:
                self.refresh(review=True)

    def state(self, new, old):
        if new != "review" and self.lookup_panel and not self.lookup_panel.isHidden():
            self.lookup_panel.dismiss()
        if not self.open:
            return
        dashboard = mw.state == "deckBrowser"
        if self.pending_study:
            if not self.hide_study_nav():
                self.toolbar()
                mw.toolbarWeb.adjustHeightToFit()
                if "toolbar" in self.pending_study:
                    self.wait_for_bar(mw.toolbarWeb, "toolbar")
            return
        if dashboard:
            self.visible(True)
            if self.target is not None:
                self.send("navigate", self.target)
                # Anki can leave study directly (e.g. a reset) without go().
                self.send("present", None)
            self.target = "Decks"
            if self.cover is not None:
                self.refresh()
            else:
                self.request_refresh()
        else:
            self.visible(False)
            self.toolbar()
            mw.toolbarWeb.adjustHeightToFit()
            mw.bottomWeb.adjustHeightToFit()

    def set_finding(self, active):
        if self.finding == active:
            return
        self.finding = active
        # The native bars are separate documents outside the dialog's backdrop.
        for bar in (mw.toolbarWeb, mw.bottomWeb):
            bar.eval("""(() => {
                const shade = document.createElement("div");
                shade.id = "ba-finder-shade";
                shade.onclick = () => pycmd("better-dismiss-finder");
                document.body.append(shade);
            })()""" if active else "document.getElementById('ba-finder-shade')?.remove()")

    def find_deck(self):
        # Keep the reviewer alive until the user actually chooses a deck.
        token = self.transition

        def show(data):
            if not self.open or token != self.transition or not data or self.finding:
                return
            self.set_finding(True)
            mw.web.setFocus()
            mw.web.eval(
                "(()=>{" + asset("finder.js") +
                f"showFinder({js(data)}, id => pycmd('better-found:' + (id || '')));}})()"
            )

        self.view.evalWithCallback("window.BA?.finderData()", show)

    def go(self, target):
        if not self.open:
            return
        if target == "Sync":
            return self.sync()
        if mw.state == "deckBrowser":
            self.send("navigate", target)
        elif target in ("Decks", "Settings") and self.pending_page == target:
            return
        else:
            # A later click or state change invalidates the pending frame.
            if self.pending_page == "Settings":
                self.send("endOverlay", None)
            self.transition += 1
            token = self.transition
            self.pending_page = target
            if target == "Decks":
                # Keep the current card live until Decks has received the new
                # counts and painted. Anki clears the reviewer on state change.
                self.refresh(returning=True)
                QTimer.singleShot(3000, lambda: self.prepare_cached_decks(token))
            elif target == "Settings":
                def prepare(snapshot):
                    if self.open and token == self.transition:
                        self.send("prepare", dict(target=target, token=token, petPreview=snapshot))
                mw.web.page().runJavaScript("window.baPet?.previewState()", prepare)
            else:
                self.send("prepare", dict(target=target, token=token))

    def prepare_cached_decks(self, token):
        if self.open and token == self.transition and self.pending_page == "Decks":
            self.send("prepare", dict(target="Decks", token=token))

    def show_page(self, token):
        if not self.open or token != self.transition or self.pending_page is None:
            return
        target = self.pending_page
        if target == "Settings" and mw.state in ("review", "overview"):
            mw.web.eval('window.baPet?.suspend(); document.documentElement.setAttribute("data-ba-settings", "")')
            self.visible(True, settings=True)
            return
        self.target = None
        self.visible(True)
        mw.moveToState("deckBrowser")
        if target.startswith("deck:"):
            self.send("studyDeck", target[5:])

    def send(self, method, value):
        if self.open:
            self.view.eval(f"window.BA?.{method}({js(value)})")

    def message(self, key):
        if self.pages.currentWidget() is self.view:
            self.view.eval(f"window.BA?.message({js(key)})")
        elif mw.isVisible():
            # During review the dashboard is behind Anki's native web views.
            self.view.evalWithCallback(
                f"window.BA?.translate({js(key)})",
                lambda translated: self.show_notice(translated or key),
            )

    def show_notice(self, text):
        if not mw.isVisible():
            return
        notice = QLabel(mw)
        notice.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        notice.setTextFormat(Qt.TextFormat.PlainText)
        notice.setText(text)
        background = "#40413e" if self.tone() == "dark" else "#20211f"
        notice.setStyleSheet(f"background: {background}; color: #f3f2ea; font-size: 14px; padding: 10px 16px;")
        notice.setMaximumWidth(int(mw.width() * .9))
        notice.setWordWrap(True)
        notice.adjustSize()
        notice.move((mw.width() - notice.width()) // 2, mw.height() - notice.height() - 21)
        effect = QGraphicsOpacityEffect(notice)
        notice.setGraphicsEffect(effect)
        animation = QParallelAnimationGroup(notice)
        fade = QPropertyAnimation(effect, b"opacity")
        fade.setDuration(4000)
        fade.setKeyValues([(0, 0.0), (0.03, 1.0), (0.95, 1.0), (1, 0.0)])
        slide = QPropertyAnimation(notice, b"pos")
        slide.setDuration(4000)
        origin = notice.pos()
        slide.setKeyValues([(0, origin), (0.95, origin), (1, origin + QPoint(0, 8))])
        animation.addAnimation(fade)
        animation.addAnimation(slide)
        animation.finished.connect(notice.deleteLater)
        notice.show()
        animation.start()

    def changed(self, changes, initiator):
        if changes.note:
            self.fact_cache = {}
            self.audit_cache = {}
        if changes.mtime or changes.study_queues or changes.deck or changes.note:
            self.dashboard_cache = db.DashboardCache()
            self.send("invalidateBrowse", None)
            self.request_refresh()

    def request_refresh(self):
        if self.open and mw.state == "deckBrowser":
            self.refresh_timer.start(70)

    def refresh(self, *, review=False, returning=False):
        if not self.open:
            return
        if returning and self.syncing:
            self.send("prepare", dict(target="Decks", token=self.transition))
            return
        if not returning and (self.syncing or mw.state != ("review" if review else "deckBrowser")):
            return
        recent = mw.pm.profile.get("betterankiRecent", [])
        pins = self.pins() if self.conf.get("showPinned") else []
        show_xp = self.conf.get("showXP") is True
        generation = self.generation
        cache = self.dashboard_cache
        transition = self.transition

        def success(snapshot):
            if self.open and generation == self.generation and transition == self.transition:
                self.run = streak(snapshot["history"])
                self.send("update", snapshot)
                self.toolbar()
                if returning or (self.cover is not None and mw.state == "deckBrowser"):
                    self.send("prepare", dict(target="Decks", token=transition))

        QueryOp(
            parent=mw, op=lambda col: db.snapshot(col, recent, pins=pins, show_xp=show_xp, cache=cache), success=success
        ).run_in_background()

    def study(self, did, reply):
        token = self.transition
        if self.selecting_deck:
            return reply()
        self.selecting_deck = True

        def start(available):
            self.selecting_deck = False
            if not self.open or token != self.transition:
                return reply()
            mw.pm.profile["betterankiRecent"] = db.remember(
                mw.pm.profile.get("betterankiRecent", []), did
            )
            mw.pm.save()
            if available:
                mw.col.startTimebox()
            mw.moveToState("review" if available else "overview")
            if not available and mw.state == "overview":
                self.finished_request = self.transition
            reply()

        def fail(exc):
            self.selecting_deck = False
            reply(error=str(exc))

        def select_and_check(col):
            # One collection job avoids queueing a second request behind
            # background statistics. Anki still selects and grades every card.
            changes = col.decks.set_current(int(did))
            try:
                result = bool(col.sched.get_queued_cards().cards)
            except Exception as exc:
                # The deck did change, even if the scheduler couldn't load.
                result = exc
            return Selection(changes, result)

        def selected(selection):
            # CollectionOp sends its study_queues notification after success.
            # Finish it on Decks before Anki opens the reviewer.
            result = selection.available
            if isinstance(result, Exception):
                fail(result)
            else:
                QTimer.singleShot(0, lambda: start(result))

        def select(remaining=60):
            if not self.open or token != self.transition:
                self.selecting_deck = False
                return reply()
            if self.loading_deck_views and remaining:
                QTimer.singleShot(10, lambda: select(remaining - 1))
                return
            CollectionOp(parent=mw, op=select_and_check).success(selected).failure(fail).run_in_background(
                initiator=mw.deckBrowser
            )

        select()

    def resume_study(self, token):
        if self.open and token == self.transition and self.pending_page == "Settings":
            self.pending_page = None
            self.visible(False, settings=True)
            self.send("endOverlay", None)
            mw.web.setFocus()

    def command(self, cmd):
        resume = f"better-resume:{self.transition}:"
        if (self.open and self.pending_page == "Settings" and mw.state in ("review", "overview")
                and cmd.startswith(resume)):
            scene = json.loads(cmd[len(resume):])
            mw.web.eval(
                f"window.baPet?.resumeScene({js(scene)});"
                'document.documentElement.removeAttribute("data-ba-settings")'
            )
            if scene.get("pose") or scene.get("departures"):
                self.wait_for_paint((mw.web,), self.resume_study)
            else:
                self.resume_study(self.transition)
            return
        if self.cover is not None and mw.state == "deckBrowser" and cmd == f"better-page:{self.transition}":
            self.wait_for_paint((self.view,), self.reveal_covered)
            return
        if self.pending_page and cmd == f"better-page:{self.transition}":
            token = self.transition

            def present(scene):
                if self.open and self.transition == token:
                    if self.pending_page != "Settings":
                        self.send("present", scene)
                    self.wait_for_paint((self.view,), self.show_page)

            if self.pending_page != "Settings" and self.shares_dashboard_pet(mw.state):
                mw.web.page().runJavaScript("window.baPet?.previewState()", present)
            else:
                present(None)
            return
        if not self.open or not cmd.startswith("ba:"):
            return
        req = json.loads(cmd[3:])
        action, p = req["action"], req["params"]
        generation = self.generation

        def reply(value=None, error=None):
            if generation == self.generation:
                self.send("resolve", dict(id=req["id"], value=value, error=error))

        def fail(exc):
            reply(error=str(exc))

        try:
            if action == "sync":
                self.sync()
            elif action == "factShown":
                history = mw.pm.profile.get("betterankiFacts", [])
                key = p["id"]
                if isinstance(key, str) and len(key) == 24:
                    mw.pm.profile["betterankiFacts"] = [*history[-49:], key]
                    mw.pm.save()
            elif action == "mcp":
                try:
                    self.mcp.configure(p["name"], p["value"])
                finally:
                    self.send("settings", self.dashboard_prefs(self.prefs()))
            elif action == "copyMCP":
                mw.app.clipboard().setText(self.mcp.prompt())
            elif action == "seenKeyChanges":
                pending = mw.pm.profile.get("betterankiKeyChanges", [])
                if pending and pending == p["changes"]:
                    mw.pm.profile.pop("betterankiKeyChanges")
                    mw.pm.save()
            elif action == "recording":
                self.recording = bool(p["active"])
            elif action == "keys":
                name, keys = p["name"], p["keys"]
                if name in KEYS or (name.startswith("deck:") and name[5:].isdigit()):
                    saved = mw.pm.profile.setdefault("betterankiKeys", {})
                    if keys is None:
                        saved.pop(name, None)
                    elif isinstance(keys, list) and len(keys) <= 2 and all(isinstance(k, str) for k in keys):
                        saved[name] = keys
                    mw.pm.save()
            elif action == "unpin":
                self.set_pin(p["id"], False)
            elif action == "pref":
                if p["value"] in DEFAULTS[p["name"]]:
                    self.conf[p["name"]] = p["value"]
                    if p["name"] in lookup.OPTIONS:
                        self.reconcile_shortcuts()
                    mw.addonManager.writeConfig(__package__, self.conf)
                    self.appearance()
                    if p["name"] in ("showXP", "showPinned"):
                        self.refresh()
                    if p["name"] == "autoSyncMinutes":
                        self.configure_sync_timer()
            elif self.syncing:
                return reply(error="busy")
            elif action == "fact" and self.prefs()["showFacts"]:
                from .facts import ranked_facts
                language, cache = self.prefs()["lang"], self.fact_cache
                def ranked(rows):
                    if self.open and cache is self.fact_cache:
                        mw.pm.profile["betterankiFactScores"] = cache["scores"]
                    reply(rows)

                QueryOp(parent=mw, op=lambda col: ranked_facts(col, language, cache),
                        success=ranked).failure(fail).run_in_background()
                return
            elif action == "native":
                self.native(p)
            elif action == "study":
                # The outgoing Study Now button remains live until the card
                # is painted. A second click must not restart the reviewer.
                if mw.state != "deckBrowser":
                    return reply()
                self.pet_pose = p.get("petPose")
                return self.study(p["id"], reply)
            elif action == "collapseDeck":
                def saved_collapse(_):
                    mw.toolbar.update_sync_status()
                    reply()

                set_deck_collapsed(
                    parent=mw, deck_id=int(p["id"]), collapsed=p["collapsed"],
                    scope=DeckCollapseScope.REVIEWER,
                ).success(saved_collapse).failure(fail).run_in_background()
                return
            elif action == "createDeck":
                name = p["name"].strip()
                if not name:
                    return reply(error="New deck name")
                add_deck(parent=mw, name=name).success(lambda _: reply()).failure(
                    fail
                ).run_in_background()
                return
            elif action == "write":
                CollectionOp(mw, lambda col: db.write_note(col, p)).success(
                    lambda _: reply()
                ).failure(fail).run_in_background(initiator=self)
                return
            else:
                if action == "deckOverview" and p.get("warm"):
                    self.warm_reviewer()
                cache = self.dashboard_cache
                op = {
                    "challenges": lambda col: challenge_history(col, p.get("before")),
                    "preview": lambda col: db.preview(col, p["value"]),
                    "browse": lambda col: db.browse(col, p, self.audit_cache, cache),
                    "editor": lambda col: db.editor(col, p["id"]),
                    "deckOverview": lambda col: db.deck_overview(col, p["deck"], cache),
                    "statistics": lambda col: dict(history=db.history(col, p["deck"]) if p["deck"] else None,
                                                   forecast=forecast(col, p["deck"]),
                                                   charts=db.statistics(col, p["deck"])),
                    "history": lambda col: db.history(col, p["deck"]),
                }[action]
                QueryOp(parent=mw, op=op, success=reply).failure(
                    fail
                ).run_in_background()
                return
            reply()
        except Exception as exc:
            fail(exc)

    def native(self, p):
        name = p["name"]
        if name == "github" and self.github():
            self.message("Loading…")
            with no_bundled_libs():
                QDesktopServices.openUrl(QUrl(self.github()))
        elif name == "browser":
            card = mw.col.get_card(int(p["card"])) if p.get("card") else None
            search = p.get("search")
            browser = aqt.dialogs.open(
                "Browser", mw, card=card, search=(search or "deck:*",)
            )
            if p.get("selectAll"):
                browser.table.select_all()
        elif name == "add":
            mw.onAddCard()
        elif name == "options":
            mw.deckBrowser._showOptions(str(int(p["deck"])))
        elif name == "import":
            mw.onImport()

    def toolbar(self):
        mw.toolbarWeb.eval(
            f"window.baNav?.({js(self.prefs())},{self.run},{js(self.busy())})"
        )

    def decks_label(self):
        return {
            "it": "Mazzi",
            "es": "Mazos",
            "fr": "Paquets",
            "pt": "Baralhos",
            "de": "Stapel",
            "hu": "Paklik",
            "pl": "Talie",
        }.get(self.prefs()["lang"], "Decks")

    def set_pet_overlay(self, overlay):
        if self.pet_overlay == overlay:
            return
        self.pet_overlay = overlay
        if mw.state == "review":
            mw.bottomWeb.setVisible(not overlay)
            if not overlay:
                mw.web.eval("window.baHideReviewControls?.()")

    def review_controls(self, payload):
        if mw.state != "review" or not self.pet_overlay or len(payload) > 8192:
            return
        try:
            controls = json.loads(payload)
        except ValueError:
            return
        if not isinstance(controls, dict) or not controls.get("actions"):
            return
        mw.web.eval(f"window.baReviewControls?.({js(controls)})")
        if "buttons" in self.pending_study:
            self.wait_for_bar(mw.web, "buttons")

    def overview_rendered(self, overview):
        # Anki's bottom bar calls show() during draw. Give the finished page
        # its final viewport before it lays out the message and pet.
        if self.open and mw.state == "overview" and self.pet_overlay:
            mw.bottomWeb.setVisible(False)

    def finished_controls(self):
        # Keep the native commands and shortcuts, but draw the buttons in
        # the same document as the pet. Transparent Qt views can leave stale
        # text behind when Anki reuses the reviewer for an empty deck.
        token = self.transition

        def ready(buttons):
            if not self.open or token != self.transition or mw.state != "overview":
                return
            if buttons:
                # The hidden copy still handles explicit clicks forwarded
                # from the visible footer, but must never take key focus.
                mw.bottomWeb.eval("document.getElementById('header').inert = true")
                mw.bottomWeb.setVisible(False)
                mw.web.eval(f"window.baFinishedFooter?.({js(buttons)})")
            elif self.pet_overlay:
                self.set_pet_overlay(False)
                mw.bottomWeb.setVisible(True)
            self.paint_study(self.reveal_covered)

        mw.bottomWeb.evalWithCallback("""
            [...document.querySelectorAll('#header button')].map(button =>
                [button.textContent.trim(), button.title, button.disabled])
        """, ready)

    def pet_enabled(self, studying):
        pages = self.conf.get("petPages", "study")
        return self.conf.get("showPet") and pages in ("all", "study" if studying else "other")

    def shares_dashboard_pet(self, state):
        # Congratulations and the dashboard are both non-study pages.
        pages = self.conf.get("petPages", "study")
        return pages == "all" or (state == "overview" and pages == "other")

    def pet_prefs(self):
        prefs = self.prefs()
        result = {key: prefs[key] for key in ("lang", "pet", "petSize", "showPet", "petPages", "petSpeech", "petSounds", "hideStudyNav")}
        result["nativePet"] = True
        if self.shares_dashboard_pet(mw.state):
            result["petPose"] = self.pet_pose
        return result

    def simple_finished_html(self):
        # Use the scheduler's own message only when it has no extra information
        # to display. Leave limits, learning timers, buried cards, filtered decks,
        # descriptions and newer response fields to Anki's full /congrats app.
        info = mw.col.sched.congratulations_info()
        if (info.secs_until_next_learn != 86400 or not info.bridge_commands_supported
                or any(field.name not in ("secs_until_next_learn", "bridge_commands_supported")
                       for field, _ in info.ListFields())):
            return None
        title = escape(tr.scheduling_congratulations_finished())
        label = escape(tr.scheduling_custom_study())
        hint = escape(tr.scheduling_how_to_custom_study(custom_study="__BA_LINK__"))
        link = f"""<a href="#" onclick="pycmd('customStudy');return false">{label}</a>"""
        return f'<div class="container"><div class="congrats"><h1>{title}</h1><p>{hint.replace("__BA_LINK__", link)}</p></div></div>'

    def prepare_finished_page(self, direct):
        # Style the native page during creation, before Anki's content can paint.
        self.pet_overlay = self.pet_enabled(studying=False)
        scripts = mw.web.page().scripts()
        for previous in scripts.find("betteranki-finished"):
            scripts.remove(previous)
        finished = QWebEngineScript()
        finished.setName("betteranki-finished")
        finished.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        finished.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        css = self.web_css("finished.css", "finished") + asset("finder.css")
        pet = ""
        if self.pet_enabled(studying=False):
            sources = "\n".join(map(asset, PET_SCRIPTS))
            suspended = js(bool(self.pending_study))
            pet = f"(() => {{let prefs = {js(self.pet_prefs())};\n{sources}\nwindow.baPet = studyPet(false, {{suspended:{suspended}}});window.baReviewSettings = next => {{prefs = next; window.baPet.refresh()}};}})()"
        body = self.simple_finished_html() if direct else None
        setup = f"""
            (() => {{
                const prefs = {{mac: {js(sys.platform == "darwin")}}};
                const backKeys = {js(self.bindings()["back"])};
                {asset("chord.js")}
                // /congrats runs outside the dashboard. Catch keys delivered directly to Chromium.
                window.addEventListener("keydown", event => {{
                    if (event.isComposing || event.defaultPrevented || document.querySelector("dialog[open]")) return;
                    const key = chord(event);
                    if (!backKeys.includes(key) && key !== "Escape" && key !== "BrowserBack") return;
                    event.preventDefault();
                    event.stopImmediatePropagation();
                    if (!event.repeat) document.getElementById("ba-decks")?.click();
                }}, true);
                const style = document.createElement("style");
                style.textContent = {js(css)};
                const prepare = () => {{
                    if (document.head && !style.isConnected) {{
                        document.documentElement.dataset.ba = {js(self.tone())};
                        document.head.append(style);
                    }}
                    if (!document.querySelector(".congrats h1")) return;
                    observer.disconnect();
                    const back = document.createElement("button");
                    back.id = "ba-decks";
                    back.textContent = {js(self.decks_label())};
                    back.onclick = () => pycmd("better-decks");
                    document.body.append(back);
                    {pet}
                    window.baFinishedFooter = buttons => {{
                        const footer = document.createElement("footer");
                        footer.id = "ba-finished-actions";
                        buttons.forEach(([label, title, disabled], index) => {{
                            const action = document.createElement("button");
                            action.textContent = label;
                            action.title = title;
                            action.disabled = disabled;
                            action.onclick = () => pycmd("better-finished-action:" + index);
                            footer.append(action);
                        }});
                        document.body.append(footer);
                        const measure = () => document.documentElement.style.setProperty(
                            "--ba-footer-height", footer.offsetHeight + "px");
                        new ResizeObserver(measure).observe(footer);
                        measure();
                        window.baPet?.layout();
                    }};
                    void document.body.offsetHeight;
                    document.fonts.ready.then(() => pycmd("better-overview:{self.transition}"));
                }};
                const observer = new MutationObserver(prepare);
                observer.observe(document, {{childList: true, subtree: true}});
                prepare();
            }})();
        """
        if body:
            # Keep Anki's overview state, bridge, shortcuts and native actions.
            mw.web.stdHtml(body, js=[], context=mw.overview, head='<meta name="ba-finished">')
            # eval is queued until the native bridge accepts commands.
            mw.web.eval(setup)
            return True
        finished.setSourceCode('if (location.pathname === "/congrats") {' + setup + '}')
        scripts.insert(finished)
        return False

    def decorate(self, content, context):
        if isinstance(context, (TopToolbar, OverviewBottomBar, ReviewerBottomBar)):
            content.head += style("finder.css")
        if isinstance(context, TopToolbar):
            content.head += (
                style(*CSS)
                + """<style>
            html,body{padding:0!important;margin:0!important;min-height:0!important;
              border:none!important;overflow:hidden;background:#191a18!important}
            body>.header{display:none!important} #swiss{height:auto}
            #swiss button{border:0;background:transparent;padding:0;color:inherit}
            </style>"""
            )
            content.body += '<div id="swiss" class="app b"></div>' + script(
                self.prefs(),
                COMMON,
                """
                window.baNav=(p,n,busy)=>{
                 prefs=p;updateNav('Decks',n,busy);theme()
                }
                baNav(prefs,0,false)
                $('#swiss').onclick=e=>{
                 const target=e.target.closest('button')?.dataset.view
                 if(target)pycmd('better-nav:'+target)
                }
                new ResizeObserver(()=>window.pycmd?.('better-nav:height')).observe($('#swiss'))
                """,
            )
        elif context is getattr(mw, "overview", None) and context is not None:
            if '<meta name="ba-finished">' in content.head:
                return
            # Custom Study can replace /congrats with the normal overview
            # without a state change. That page uses Anki's own bottom bar.
            self.pet_overlay = False
            content.head += style("fonts.css", "finder.css")
            content.body += f'<script>window.addEventListener("load",()=>requestAnimationFrame(()=>pycmd("better-overview:{self.transition}")))</script>'
        elif isinstance(context, OverviewBottomBar):
            content.head += "<style>" + self.web_css("finished.css", "finished") + "</style>"
            content.head += f'<script>document.documentElement.dataset.ba="{self.tone()}"</script>'
        elif context is mw.reviewer or isinstance(context, ReviewerBottomBar):
            content.head += "<style>" + self.web_css("review.css", "review") + "</style>"
            content.head += (
                f"<script>document.documentElement.dataset.ba='{self.tone()}'</script>"
            )
            if context is mw.reviewer:
                content.head += style("finder.css")
                content.body += """<script>
                (() => {
                let pending;
                const cancel = () => clearTimeout(pending);
                for (const event of ["pointerdown", "keydown", "scroll", "contextmenu", "blur"])
                  window.addEventListener(event, cancel, true);
                document.addEventListener("mouseup", e => {
                  if (!e.isTrusted || e.button !== 0 || e.target.isContentEditable ||
                      e.target.closest("#ba-pet,#ba-trail,#ba-review-bar,button,a,input,textarea,select,[role=button],.replay-button")) return;
                  const text = getSelection().toString().trim();
                  if (e.detail !== 2 && !text) return;
                  pending = setTimeout(() => {
                    if (text === getSelection().toString().trim() && e.target.isConnected)
                      pycmd("better-lookup-menu");
                  }, 350);
                });
                })();
                </script>"""
                # A session can start without a pet and enable one on either side of a card.
                content.body += '<template id="ba-button-style">' + style("review-buttons.css") + "</template>"
                pet = self.pet_prefs()
                if self.warming_reviewer or "card" in self.pending_study:
                    # The moving scene arrives only after the answer row is measured.
                    pet.pop("petPose", None)
                    pet["deferPet"] = pet["showPet"] and pet["petPages"] == "all"
                content.body += script(pet, ("art.js", *PET_SCRIPTS, "review-counts.js", "review-pet.js"))
                label = self.decks_label()
                content.body = f"""<div id="ba-trail"><button onclick="pycmd('better-decks')">
                    <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m15 6-6 6 6 6"/></svg>{label}</button>
                    <div class="ba-path" tabindex="0" aria-describedby="ba-deck-tip"></div>
                    <div id="ba-deck-tip" role="tooltip"></div></div>""" + content.body
            else:
                content.head += style("review-buttons.css")
                content.body += script(
                    self.prefs(), ("locales.js", "shared.js", "review-counts.js", "review.js")
                )

    def nav_command(self, handled, msg, context):
        # WebEngine can also deliver an activation queued before Qt moved
        # focus. Never dispatch a covered footer command to Anki.
        if (self.open and (self.pending_study or self.cover is not None)
                and (context is mw.overview or isinstance(context, OverviewBottomBar))
                and (msg == "description" or msg.startswith("better-finished-action:"))):
            return True, None
        if msg.startswith(f"better-painted:{self.transition}:"):
            index = msg.rsplit(":", 1)[1]
            if self.paint_ack and len(index) == 1 and index.isdecimal():
                self.paint_ack(int(index))
            return True, None
        if self.open and context in (self, mw.reviewer, mw.overview) and msg.startswith("better-pet-sound:"):
            # Only the foreground view can trigger the shared audio player.
            source = self.view if context is self else self.native_host
            if self.pages.currentWidget() is source and self.conf.get("petSounds") and len(msg) < 70:
                self.send("petSound", msg.split(":")[1:])
            return True, None
        if self.open and context in (mw.reviewer, mw.overview) and msg.startswith("better-pet:"):
            value = msg.removeprefix("better-pet:")
            if value == "gone" and context is mw.overview and not self.pet_enabled(studying=False):
                self.pet_overlay = False
                mw.web.eval("""document.getElementById("ba-finished-actions")?.remove();
                    document.documentElement.style.removeProperty("--ba-footer-height")""")
                mw.bottomWeb.eval("document.getElementById('header').inert = false")
                mw.bottomWeb.setVisible(True)
                mw.bottomWeb.adjustHeightToFit()
            elif value == "gone" and self.pet_overlay and not self.pet_enabled(studying=True):
                self.set_pet_overlay(False)
                mw.bottomWeb.eval("window.baPetBar?.(false)")
                mw.bottomWeb.adjustHeightToFit()
            elif value in ("open", "close"):
                self.pet_menu = value == "open"
            elif value == "remove" or value in DEFAULTS["petSize"]:
                if value == "remove":
                    self.conf["showPet"] = False
                else:
                    self.conf["petSize"] = value
                mw.addonManager.writeConfig(__package__, self.conf)
                self.appearance()
            return True, None
        if self.finding and msg == "better-dismiss-finder" and isinstance(
                context, (TopToolbar, ReviewerBottomBar, OverviewBottomBar)):
            mw.web.eval("document.querySelector('#ba-finder button')?.click()")
            return True, None
        if self.finding and context in (mw.reviewer, mw.overview) and msg.startswith("better-found:"):
            self.set_finding(False)
            did = msg.split(":", 1)[1]
            if did.isdecimal():
                self.go(("overview:" if self.prefs()["showDeckOverview"] else "deck:") + did)
            return True, None
        if (context is mw.overview and msg == f"better-overview:{self.transition}"
                and (self.pending_study or self.cover is not None)):
            if self.pet_overlay:
                self.finished_controls()
            else:
                self.paint_study(self.reveal_covered)
            return True, None
        if context is mw.overview and msg.startswith("better-finished-action:"):
            index = msg.split(":")[-1]
            if self.open and mw.state == "overview" and index.isdecimal() and len(index) <= 3:
                mw.bottomWeb.eval(f"document.querySelectorAll('#header button')[{int(index)}]?.click()")
            return True, None
        if isinstance(context, TopToolbar) and msg.startswith("better-nav:"):
            target = msg.split(":")[1]
            if target == "height":
                mw.toolbarWeb.adjustHeightToFit()
            elif target in ("Decks", "Add", "Browse", "Stats", "Sync", "Settings"):
                self.go(target)
            return True, None
        if msg.startswith("better-ready:") and (
            context is mw.reviewer or isinstance(context, (ReviewerBottomBar, TopToolbar))
        ):
            token, _, part = msg.removeprefix("better-ready:").partition(":")
            if token == str(self.transition) and part in self.pending_study:
                if len(self.pending_study) == 1:
                    self.paint_study(self.reveal_review)
                else:
                    self.pending_study.remove(part)
            return True, None
        if context is mw.reviewer and msg == "better-settings":
            self.go("Settings")
            return True, None
        if isinstance(context, ReviewerBottomBar) and msg.startswith("better-controls:"):
            self.review_controls(msg.removeprefix("better-controls:"))
            return True, None
        if context is mw.reviewer and msg == "better-lookup-menu":
            menu = QMenu(mw.web)
            menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            if mw.web.selectedText().strip():
                selected = mw.web.selectedText()
                menu.addAction("Copy").triggered.connect(lambda: mw.app.clipboard().setText(selected))
            self.lookup_menu(mw.web, menu)
            if menu.actions():
                menu.popup(QCursor.pos())
            else:
                menu.deleteLater()
            return True, None
        if context in (mw.reviewer, mw.overview) and msg == "better-decks":
            self.go("Decks")
            return True, None
        return handled

    def paint_study(self, reveal):
        # Wait for fonts and controls first, then transfer the latest pose
        # and share a single paint barrier across all visible documents.
        token = self.transition
        if self.pending_study:
            self.pending_study = {"paint"}
        surfaces = [mw.web] if self.pet_overlay else [mw.web, mw.bottomWeb]
        if not self.hide_study_nav():
            surfaces.append(mw.toolbarWeb)

        handoff = bool(self.pending_study and self.pet_overlay and self.shares_dashboard_pet(mw.state))

        def transfer(scene):
            if self.open and token == self.transition:
                if handoff:
                    mw.web.eval(f"window.baPet?.resumeScene({js(scene or {})})")
                self.wait_for_paint(surfaces, reveal, pet_handoff=handoff and mw.state == "review")

        if handoff:
            self.view.page().runJavaScript("window.BA?.petScene()", transfer)
        else:
            transfer(None)

    def card_html(self, text, card, kind):
        if kind not in ("reviewQuestion", "reviewAnswer"):
            return text
        html = text + r"""<script>onUpdateHook.push(() => {
            // Anki inserts the template stylesheet before the visible card.
            const firstContent = container => Array.from(container.childNodes).find(node => {
                if (node.nodeType === Node.TEXT_NODE) {
                    return /[^\t\n\f\r ]/.test(node.textContent);
                }
                return node.nodeType === Node.ELEMENT_NODE &&
                    !node.matches("style, script, link, template, [hidden]");
            });
            let first = firstContent(document.getElementById("qa"));
            while (first instanceof HTMLDivElement && getComputedStyle(first).display === "block") {
                first = firstContent(first);
            }
            if (first instanceof HTMLParagraphElement) {
                first.setAttribute("data-ba-leading-paragraph", "");
            }
        });</script>"""
        first = kind == "reviewQuestion" and "card" in self.pending_study
        if first or r"\(" in text or r"\[" in text:
            # Anki runs onShownHook after MathJax creates the glyphs. Force
            # layout before reading fonts.ready so their fonts are requested.
            ready = ""
            if first:
                ready = f'pycmd("better-ready:{self.transition}:card");'
            html += f"""<script>onShownHook.push(async () => {{
                const qa = document.getElementById("qa");
                qa.style.opacity = "0";
                try {{
                    void qa.offsetHeight;
                    await Promise.race([document.fonts.ready, new Promise(r => setTimeout(r, 2000))]);
                }} finally {{
                    qa.style.opacity = "1";
                }}
                {ready}
            }});</script>"""
        if kind == "reviewAnswer":
            # Anki scrolls to the divider once card images load. Register after
            # its update callback, and ignore completions from a previous card.
            html += """<script>onShownHook.push(() => {
                const divider = document.querySelector("#qa #answer");
                if (!divider) return;
                const pending = Array.from(document.images).filter(image => !image.complete);
                Promise.all(pending.map(image => new Promise(resolve => {
                    image.addEventListener("load", resolve, {once: true});
                    image.addEventListener("error", resolve, {once: true});
                }))).then(() => {
                    if (divider.isConnected) window.scrollTo(0, 0);
                });
            });</script>"""
        return html

    def pet_rating(self, reviewer, card, ease):
        if self.open and self.pet_enabled(studying=True):
            mw.web.eval(f"window.baPet?.rate({int(ease)})")

    def check_rating(self, result, reviewer, card):
        _, ease = result
        if self.open and self.conf.get("passFail") and ease not in (1, 3):
            return False, ease
        return result

    def question(self, card):
        path = mw.col.decks.name(card.odid or card.did).split("::")
        leaf = path[-1]
        if len(leaf) > 20:
            leaf = leaf[:20] + "..."

        mw.web.eval(
            f"""(() => {{
                const trail = document.querySelector(".ba-path");
                if (!trail) return;
                trail.textContent = {js(leaf)};
                trail.nextElementSibling.textContent = {js(" › ".join(path))};
            }})()"""
        )
        if not mw.col.conf["dueCounts"] and getattr(mw.reviewer, "_v3", None):
            index, counts = mw.reviewer._v3.counts()
            mw.bottomWeb.eval(f"window.baCounts?.({js(counts)}, {index})")
        mw.bottomWeb.adjustHeightToFit()
        if self.pet_overlay:
            mw.bottomWeb.setVisible(False)
            mw.bottomWeb.eval("window.baPetBar?.(true)")
        elif self.pending_study:
            self.wait_for_bar(mw.bottomWeb, "buttons")

    def wait_for_bar(self, web, part):
        layout = ""
        if web is mw.web and part == "buttons":
            zoom = web.zoomFactor()
            layout = f"await window.baMeasureReviewBar?.({web.width()/zoom}, {web.height()/zoom});"
        web.eval(f"""
            void document.body.offsetHeight;
            document.fonts.ready.then(async () => {{
                {layout}
                pycmd("better-ready:{self.transition}:{part}");
            }});
        """)

    def busy(self):
        return self.syncing or mw.media_syncer.is_syncing()

    def indicator(self):
        if self.open:
            self.send("sync", self.busy())
            self.toolbar()

    def sync_status(self, active):
        self.syncing = active
        self.invalidate_reviewer()
        self.fact_cache = {}
        self.audit_cache = {}
        self.dashboard_cache = db.DashboardCache()
        self.send("invalidateBrowse", None)
        self.indicator()
        if not active:
            mw.toolbar.update_sync_status()
            self.request_refresh()

    def configure_sync_timer(self):
        self.sync_timer.stop()
        minutes = self.prefs()["autoSyncMinutes"]
        if self.open and minutes != "never":
            self.sync_timer.start(int(minutes) * 60_000)

    def auto_sync(self):
        if (not self.open or not mw.col or self.busy() or self.pending_study
                or self.pending_page or mw.state not in ("deckBrowser", "review", "overview")
                or mw.safeMode or mw.restoring_backup or not mw.pm.sync_auth()):
            return
        self.sync(automatic=True)

    def sync(self, *, automatic=False):
        if self.syncing:
            if self.manual:
                from aqt.utils import askUser

                if askUser(
                    {
                        "it": "Annullare la sincronizzazione?",
                        "es": "¿Cancelar la sincronización?",
                        "fr": "Annuler la synchronisation ?",
                        "de": "Synchronisierung abbrechen?",
                        "pt": "Cancelar a sincronização?",
                        "hu": "Megszakítod a szinkronizálást?",
                        "pl": "Anulować synchronizację?",
                    }.get(self.prefs()["lang"], "Cancel sync?"),
                    parent=mw,
                ):
                    mw.col.abort_sync()
            return
        if mw.media_syncer.is_syncing():
            mw.media_syncer.show_sync_log()
            return
        auth = mw.pm.sync_auth()
        if not auth:
            sync_login(mw, self.sync)
            return
        # The collection worker serializes normal sync with Anki's other operations.
        # Leave navigation, cached charts, settings and drafts usable throughout.
        self.manual = True
        self.menu_enabled = mw.menuBar().isEnabled()
        mw.menuBar().setEnabled(False)
        gui_hooks.sync_will_start()
        media = mw.pm.media_syncing_enabled()
        mw.taskman.run_in_background(
            lambda: mw.col.sync_collection(auth, media),
            lambda future: self.synced(future, automatic),
        )

    def synced(self, future, automatic):
        try:
            mw.col._load_scheduler()
            out = future.result()
            mw.pm.set_host_number(out.host_number)
            if out.new_endpoint:
                mw.pm.set_current_sync_url(out.new_endpoint)
            if out.server_message:
                showText(out.server_message, parent=mw)
            if out.required != out.NO_CHANGES:
                # A collection replacement needs Anki's own confirmation, backup
                # and exclusive close/reopen sequence.
                if automatic:
                    self.message("Manual sync required")
                    self.finish_sync()
                    return
                full_sync(mw, out, lambda: self.finish_sync(full=True))
                return
            mw.media_syncer.start_monitoring()
            if not automatic:
                self.message("Sync complete")
        except Exception as exc:
            if isinstance(exc, SyncError) and exc.kind is SyncErrorKind.AUTH:
                mw.pm.clear_sync_auth()
            if not isinstance(exc, Interrupted):
                if mw.state in ("review", "overview"):
                    self.show_notice(str(exc))
                else:
                    self.send("syncError", str(exc))
        self.finish_sync()

    def finish_sync(self, *, full=False):
        self.manual = False
        mw.menuBar().setEnabled(self.menu_enabled)
        mw.col.models._clear_cache()
        gui_hooks.sync_did_finish()
        # Resetting mid-review would replace the question or hide its answer.
        if not full and mw.state == "review":
            mw.flags.require_refresh()
        else:
            mw.reset()
            mw._refresh_after_sync()
