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
from anki.collection import OpChanges, SearchNode
from anki.decks import DeckCollapseScope
from anki.errors import Interrupted, SyncError, SyncErrorKind
from anki.hooks import wrap
import aqt
from aqt import colors, gui_hooks, mw
from aqt.operations import CollectionOp, QueryOp
from aqt.operations.deck import add_deck, set_deck_collapsed
from aqt.qt import (
    QColor,
    QCursor,
    QDialog,
    QEasingCurve,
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
    QPalette,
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
from PyQt6.QtWebEngineWidgets import QWebEngineView
from aqt.customstudy import CustomStudy
from aqt import sync as native_sync
from aqt.addons import AddonsDialog
from aqt.deckbrowser import DeckBrowserBottomBar
from aqt.overview import OverviewBottomBar
from aqt.preferences import Preferences
from aqt.progress import ProgressDialog
from aqt.reviewer import Reviewer, ReviewerBottomBar
from aqt.sync import full_sync, sync_login
from aqt.toolbar import TopToolbar
from aqt.sound import RecordDialog
from aqt.theme import theme_manager
from aqt.utils import GetTextDialog, no_bundled_libs, shortcut, showText, tr
from aqt.webview import AnkiWebView

from . import collection as db, lookup, native as native_ui, sizing
from .forecast import forecast
from .xp import history as challenge_history
from .mcp_server import MCPServer

WEB = Path(__file__).parent / "web"
# Each role has a light and a dark shade, in that order.
ACCENTS = json.loads((WEB / "palettes.json").read_text(encoding="utf-8"))
PALETTES = {
    **ACCENTS,
    "still": json.loads((WEB / "still.json").read_text(encoding="utf-8")),
    "native": json.loads((WEB / "native.json").read_text(encoding="utf-8")),
}
CSS = ("fonts.css", "base.css", "swiss.css", "nav.css")
PET_SCRIPTS = ("pet-flight.js", "pet-art.js", "pets.js")
COMMON = ("art.js", "locales.js", "shared.js")
KEYS = {
    **lookup.KEYS,
    "sizeUp": ["Ctrl++", "Ctrl+="], "sizeDown": ["Ctrl+-"],
    "voiceSession": ["Ctrl+Shift+J"], "voiceWake": ["Ctrl+Alt+J"],
    "deck": ["Space", "Enter"], "home": ["Tab+Enter"], "back": ["Ctrl+["],
    "find": ["Ctrl+D"], "sync": ["Ctrl+S"], "show": ["Space", "Enter"],
    "again": ["1"], "hard": ["2"], "good": ["3", "Space"], "easy": ["4"],
    "togglePet": ["Ctrl+Shift+K"],
    "toggleStudyNav": ["Ctrl+Shift+H"],
    "toggleMCP": ["Ctrl+Shift+M"],
    "edit": ["E"],
    "more": ["M"],
    "flag1": ["Ctrl+1"],
    "flag2": ["Ctrl+2"],
    "flag3": ["Ctrl+3"],
    "flag4": ["Ctrl+4"],
    "flag5": ["Ctrl+5"],
    "flag6": ["Ctrl+6"],
    "flag7": ["Ctrl+7"],
    "buryCard": ["-"],
    "resetCard": ["Ctrl+Alt+N"],
    "setDueDate": ["Ctrl+Shift+D"],
    "suspendCard": ["@"],
    "options": ["O"],
    "cardInfo": ["I"],
    "previousCardInfo": ["Ctrl+Alt+I"],
    "markNote": ["*"],
    "buryNote": ["="],
    "suspendNote": ["!"],
    "createCopy": ["Ctrl+Alt+E"],
    "deleteNote": ["Ctrl+Backspace" if sys.platform == "darwin" else "Ctrl+Delete"],
    "replayAudio": ["R"],
    "pauseAudio": ["5"],
    "audioBack": ["6"],
    "audioForward": ["7"],
    "recordVoice": ["Shift+V"],
    "replayVoice": ["V"],
    "autoAdvance": ["Shift+A"],
}
RATINGS = ("again", "hard", "good", "easy")
REVIEW_CARD_ACTIONS = (
    "edit", "more", "flag1", "flag2", "flag3", "flag4", "flag5", "flag6", "flag7",
    "buryCard", "resetCard", "setDueDate", "suspendCard", "options", "cardInfo",
    "previousCardInfo", "markNote", "buryNote", "suspendNote", "createCopy",
    "deleteNote", "replayAudio", "pauseAudio", "audioBack", "audioForward",
    "recordVoice", "replayVoice", "autoAdvance",
)
SUPPRESSED_REVIEW_KEYS = {
    "Space", "Enter", "1", "2", "3", "4", "F5",
    *(key for name in REVIEW_CARD_ACTIONS for key in KEYS[name]),
}


def normalize_key(key):
    if key.endswith("+") and key.startswith("Shift+") and len(key) == 7:
        return "+"
    if key.startswith("Shift+") and len(key) == 7 and not key[-1].isalnum():
        return key[-1]
    return key


def event_key(event):
    # Qt maps Command to Control on macOS, matching portable sequences on Windows.
    key = QKeySequence(event.keyCombination()).toString()
    key = key.replace("Num+", "").replace("Return", "Enter").replace("PgDown", "PageDown").replace("PgUp", "PageUp")
    if key in ("Backtab", "Shift+Backtab"):
        key = "Shift+Tab"
    return normalize_key(key)
DEFAULTS = {
    **lookup.OPTIONS,
    "uiSize": ("default", "xs", "s", "l", "xl"),
    "showPinned": (False, True),
    "language": ("auto", "en", "it", "es", "fr", "pt", "de", "hu", "pl"),
    "showXP": (False, True),
    "showFacts": (False, True),
    "showDeckOverview": (True, False),
    "showRecents": (True, False),
    "showRemaining": ("hover", "never", "always"),
    "hideStudyNav": (False, True),
    "showEditButton": (True, False),
    "showMoreButton": (True, False),
    "showPet": (False, True),
    "pet": ("cat", "dog", "bird"),
    "petSize": ("small", "regular", "big"),
    "petPages": ("study", "all", "other"),
    "petSpeech": (True, False),
    "petSounds": (False, True),
    "passFail": (False, True),
    "autoSyncMinutes": ("never", "5", "15", "60"),
    "design": ("swiss", "still", "native"),
    "theme": ("system", "dark", "light"),
    "accent": tuple(ACCENTS),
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
    elif dark and name in ("ChatGPT", "Grok", "Apple", "Liquid AI"):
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
    for name in (*lookup.ENGINES, *lookup.CHATS, "Apple", "Cohere", "Liquid AI", "Moondream", "QVAC"):
        kind, data = provider_art(name, dark)
        icons[name] = f"data:image/{kind};base64," + base64.b64encode(data).decode()
    return icons


@cache
def asset(name):
    return (WEB / name).read_text(encoding="utf-8")


@cache
def desktop_labels(lang):
    return json.loads(asset("desktop-locales.json")).get(lang, {})


@cache
def icon_svg(accent, dark):
    if accent == "still":
        return asset("icon-still-dark.svg" if dark else "icon-still.svg").encode()
    source = asset("icon-dark.svg" if dark else "icon.svg")
    return source.replace(PALETTES["orange"]["icon"][dark], PALETTES[accent]["icon"][dark]).encode()


def voice_window(widget):
    if widget is mw:
        return True
    cls = type(widget)
    return cls.__module__.startswith("aqt.") and cls.__name__ in {
        "AddCards", "NewAddCards", "Browser", "NewDeckStats", "DeckStats", "EditCurrent", "CardInfoDialog",
    }


# Svelte pages bypass webview_will_set_content. Only decorate these local routes.
WEB_DIALOGS = {
    "deck-options": ("ba-options", "native"),
    "card-info": ("ba-card-info", "accent-text"),
}


def web_dialog_route(dialog):
    web = getattr(dialog, "web", None) if isinstance(dialog, QDialog) else None
    if isinstance(web, AnkiWebView):
        return web.property("betterAnkiRoute")


def creation_script(web, name, source=None):
    scripts = web.page().scripts()
    for previous in scripts.find(name):
        scripts.remove(previous)
    if source:
        script = QWebEngineScript()
        script.setName(name)
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        script.setSourceCode(source)
        scripts.insert(script)


def app_root(prefs, tag="main", extra=""):
    classes = "app b" + (" dark" if prefs["dark"] else "")
    if extra:
        classes += " " + extra
    return f'<{tag} id="swiss" class="{classes}" data-design="{prefs["design"]}"></{tag}>'


def schedule_clear_mask(web, delay):
    # Parent the timer to the web view so closing the dialog cancels it cleanly.
    timer = QTimer(web)
    timer.setSingleShot(True)
    timer.timeout.connect(web.clearMask)
    timer.timeout.connect(timer.deleteLater)
    timer.start(delay)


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


class NativeOverviewSelection(NamedTuple):
    changes: OpChanges
    overview: dict | None


class BetterAnki(QObject):
    def __init__(self):
        super().__init__(mw)
        self.voice = None
        self.stats_views = set()
        self.last_snapshot = None
        self.mcp = MCPServer(self.busy, self.mcp_usage, self.mcp_preferences)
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
        self.ui_scale = 1.0
        self.notice = None
        if self.conf.get("design") == "steel":
            self.conf["design"] = "still"
        self.active_design = self.conf.get("design", "swiss")
        if self.active_design not in DEFAULTS["design"]:
            self.active_design = "swiss"
        if "petEverywhere" in self.conf:
            self.conf["petPages"] = "all" if self.conf.pop("petEverywhere") else "study"
        self.pending_pet_scene = None
        self.pet_pose = None
        former = self.conf.pop("mainAI", None)
        if former in lookup.CHATS:
            self.conf["legacyShortcutProvider"] = former
            self.conf["also" + former] = True
            self.conf.setdefault("alsoChatGPT", False)
        if isinstance(self.conf.get("showRemaining"), bool):
            self.conf["showRemaining"] = "always" if self.conf["showRemaining"] else "never"
        self.sync_required = 0
        self.sync_pending = False
        self.native_set_sync_status = mw.toolbar.set_sync_status

        def sync_status_changed(status):
            self.native_set_sync_status(status)
            self.sync_required = int(status.required)
            self.sync_pending = bool(self.sync_required)
            if self.open:
                self.send("syncPending", self.sync_pending)
                self.toolbar()

        mw.toolbar.set_sync_status = sync_status_changed
        self.open = self.closing = False
        self.settings_open = False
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
        self.bar_cover = None
        self.bar_cover_token = 0
        self.bar_cover_pending = set()
        self.pet_exit_scene = None
        self.pet_leaving = False
        self.study_host.installEventFilter(self)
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
        self.pending_native_overview = None
        self.pending_deck_menu_rect = None
        self.pending_more_rect = None
        self.more_menu = None
        self.more_menu_open = False
        self.more_request = 0
        self._native_deck_seen = False
        self._overview_preloaded = False
        self._syncing_theme = False
        self.track_reviewer_document(
            mw.web, "typeof _showQuestion === 'function' && document.getElementById('qa')?.childNodes.length === 0"
        )
        self.track_reviewer_document(
            mw.bottomWeb, "typeof showQuestion === 'function' && document.getElementById('middle')?.childElementCount === 0"
        )
        show_finished = mw.overview._show_finished_screen
        overview_refresh = mw.overview.refresh
        overview_render_page = mw.overview._renderPage
        overview_render_bottom = mw.overview._renderBottom

        def refresh_overview():
            # Selecting a deck emits study_queues before study() enters review.
            # Skipping refresh keeps a stale counts query from overwriting the card.
            if self.open and (mw.state != "overview" or self.selecting_deck):
                if self.selecting_deck:
                    mw.overview._refresh_needed = True
                return
            overview_refresh()

        def render_overview_page():
            if self.open and (mw.state != "overview" or self.selecting_deck):
                if self.selecting_deck:
                    mw.overview._refresh_needed = True
                return
            overview_render_page()

        def render_overview_bottom():
            if self.open and (mw.state != "overview" or self.selecting_deck):
                if self.selecting_deck:
                    mw.overview._refresh_needed = True
                return
            overview_render_bottom()

        def show_styled_finished():
            previous = mw.web.url()
            if self.open and not self.is_native() and mw.state == "overview" and self.pending_page is None:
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
                if (self.pending_pet_scene is None and self.pet_overlay
                        and self.pet_enabled(studying=False)):
                    token = self.transition
                    pending = self.capture_pet_scene()

                    def proceed(_scene):
                        if self.open and token == self.transition and mw.state == "overview" and self.pending_page is None:
                            if self.prepare_finished_page(direct):
                                return
                            show_finished()
                            if self.open and previous.path() == "/congrats" and previous == mw.web.url():
                                mw.web.reload()
                        elif self.pending_pet_scene is pending:
                            self.pending_pet_scene = None

                    self.when_pet_scene_ready(proceed, consume=False)
                    return
                if self.prepare_finished_page(direct):
                    return
            if (self.open and self.is_native() and mw.state == "overview"
                    and previous.path() == "/congrats" and self.pending_pet_scene is None
                    and self.pet_enabled(studying=False)):
                self.transition += 1
                token = self.transition
                if self.cover is None:
                    self.cover_frame()
                else:
                    self.arm_cover_timeout()
                pending = self.capture_pet_scene()
                pending["reloading"] = True

                def proceed_native(_scene):
                    pending["reloading"] = False
                    if self.open and token == self.transition and mw.state == "overview":
                        def on_loaded(_ok):
                            try:
                                mw.web.loadFinished.disconnect(on_loaded)
                            except TypeError:
                                pass
                            if self.open and token == self.transition and mw.state == "overview" and self.is_native():
                                self.native_overview_footer()

                        mw.web.loadFinished.connect(on_loaded)
                        show_finished()
                        if self.open and previous.path() == "/congrats" and previous == mw.web.url():
                            mw.web.reload()
                    elif self.pending_pet_scene is pending:
                        self.pending_pet_scene = None

                self.when_pet_scene_ready(proceed_native, consume=False)
                return
            show_finished()
            if self.open and previous.path() == "/congrats" and previous == mw.web.url():
                # With the same #night fragment Chromium can skip navigation
                # entirely. Anki has already queued its new-document callbacks.
                mw.web.reload()

        mw.overview.refresh = refresh_overview
        mw.overview._renderPage = render_overview_page
        mw.overview._renderBottom = render_overview_bottom
        mw.overview._show_finished_screen = show_styled_finished
        self.transition = 0
        self.pending_study = set()
        self.finished_request = None
        self.paint_ack = None
        self.loading_deck_views = set()
        self.dashboard_finder = False
        self.finding = False
        self.pet_menu = False
        self.pending_page = None
        self.study_edit = None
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
        AnkiWebView._onHeight = wrap(AnkiWebView._onHeight, sizing.scaled_height, "around")
        mw.app.installEventFilter(self)
        self.scale_interface(self.prefs_size())
        gui_hooks.profile_did_open.append(self.start)
        gui_hooks.profile_will_close.append(self.stop)
        gui_hooks.state_will_change.append(self.before_state)
        gui_hooks.state_did_change.append(self.state)
        gui_hooks.webview_will_set_content.append(self.decorate)
        gui_hooks.webview_did_inject_style_into_page.append(self.before_web_dialog_show)
        gui_hooks.webview_did_receive_js_message.append(self.nav_command)
        gui_hooks.reviewer_did_show_question.append(self.question)
        gui_hooks.reviewer_will_answer_card.append(self.check_rating)
        gui_hooks.reviewer_did_answer_card.append(self.pet_rating)
        gui_hooks.webview_will_show_context_menu.append(self.lookup_menu)
        gui_hooks.reviewer_will_show_context_menu.append(self.review_menu)
        gui_hooks.card_will_show.append(self.card_html)
        gui_hooks.deck_browser_did_render.append(self.deck_rendered)
        gui_hooks.deck_browser_will_render_content.append(self.native_deck_browser_content)
        gui_hooks.overview_will_render_content.append(self.native_overview_content)
        gui_hooks.overview_did_refresh.append(self.overview_rendered)
        gui_hooks.deck_browser_will_show_options_menu.append(self.style_deck_menu)
        AnkiWebView.load_sveltekit_page = wrap(
            AnkiWebView.load_sveltekit_page, self.prepare_web_dialog, "before"
        )
        gui_hooks.top_toolbar_will_set_right_tray_content.append(self.native_toolbar_tray)
        gui_hooks.browser_will_build_tree.append(self.native_browser_tree)
        gui_hooks.browser_sidebar_will_show_context_menu.append(self.native_browser_sidebar_menu)
        gui_hooks.browser_will_search.append(self.native_browser_search)
        gui_hooks.stats_dialog_will_show.append(self.native_stats_dialog)
        gui_hooks.operation_did_execute.append(self.changed)
        gui_hooks.day_did_change.append(self.request_refresh)
        gui_hooks.sync_will_start.append(lambda: self.sync_status(True))
        gui_hooks.sync_did_finish.append(lambda: self.sync_status(False))
        gui_hooks.media_sync_did_start_or_stop.append(lambda _: self.indicator())
        gui_hooks.theme_did_change.append(self.anki_theme_changed)
        mw.app.styleHints().colorSchemeChanged.connect(self.system_changed)
        mw.addonManager.setConfigAction(__package__, lambda: self.go("Settings"))

    def is_native(self):
        return self.conf.get("design") == "native"

    def sync_native_theme(self, *, explicit=False):
        if not self.is_native():
            return
        from aqt.theme import Theme

        mode = self.conf.get("theme", "system")
        if mode == "light":
            target = Theme.LIGHT
        elif mode == "dark":
            target = Theme.DARK
        elif explicit:
            target = Theme.FOLLOW_SYSTEM
        else:
            if theme_manager.night_mode != theme_manager._determine_night_mode():
                self._syncing_theme = True
                try:
                    mw.setupStyle()
                finally:
                    self._syncing_theme = False
            return
        if mw.pm.theme() != target:
            self._syncing_theme = True
            try:
                mw.set_theme(target)
                mw.pm.save()
            finally:
                self._syncing_theme = False
        elif theme_manager.night_mode != theme_manager._determine_night_mode():
            self._syncing_theme = True
            try:
                mw.setupStyle()
            finally:
                self._syncing_theme = False

    def anki_theme_changed(self):
        if self._syncing_theme or not self.open or not self.is_native():
            return
        from aqt.theme import Theme

        mapped = {
            Theme.LIGHT: "light",
            Theme.DARK: "dark",
            Theme.FOLLOW_SYSTEM: "system",
        }.get(mw.pm.theme(), "system")
        if self.conf.get("theme", "system") != mapped:
            self.conf["theme"] = mapped
            mw.addonManager.writeConfig(__package__, self.conf)
        self.appearance()

    def open_native_overview(self, did):
        did = str(did)
        token = self.transition
        if self.selecting_deck:
            return
        self.selecting_deck = True
        cache = self.dashboard_cache

        def select_and_load(col):
            changes = col.decks.set_current(int(did))
            try:
                overview = db.deck_overview(col, did, cache)
            except Exception:
                overview = None
            return NativeOverviewSelection(changes, overview)

        def done(result):
            self.selecting_deck = False
            if not self.open or not self.is_native() or token != self.transition:
                if self.open and mw.state == "overview":
                    mw.overview.refresh_if_needed()
                return
            # CollectionOp broadcasts operation_did_execute after success.
            # Let it finish on DeckBrowser so Overview renders only once.
            def open_overview():
                if self.open and self.is_native() and token == self.transition:
                    self.pending_native_overview = result.overview
                    mw.moveToState("overview")
                elif self.open and mw.state == "overview":
                    mw.overview.refresh_if_needed()

            QTimer.singleShot(0, open_overview)

        def fail(_exc):
            self.selecting_deck = False
            if self.open and mw.state == "overview":
                mw.overview.refresh_if_needed()

        CollectionOp(parent=mw, op=select_and_load).success(done).failure(fail).run_in_background(
            initiator=mw.deckBrowser
        )

    def mcp_preferences(self, name=None, value=None):
        """Only address listed preferences. Never pass arbitrary provider paths to Voice."""
        from .voice.store import DEFAULT as voice_defaults, PROVIDERS

        voice = self.voice
        store = voice.store
        voice_keys = {"voice." + key: key for key in voice_defaults}
        voice_keys.update({"voice.tools." + key: "tool/" + key for key in store.permissions})
        for kind in PROVIDERS:
            voice_keys[f"voice.{kind}Model"] = f"{kind}/{voice.config[kind]}/model"
        voice_keys["voice.thinking"] = f"controller/{voice.config['controller']}/thinking"
        if name is not None and name not in DEFAULTS and name not in voice_keys:
            raise ValueError("Unknown or private setting.")
        if value is not None:
            if name in DEFAULTS:
                if type(value) is not type(DEFAULTS[name][0]):
                    raise ValueError("Invalid setting type.")
                if name == "uiSize" and isinstance(value, str):
                    value = value.casefold()
                self.apply_pref(name, value, voice=True)
            else:
                if name.startswith("voice.tools.") and type(value) is not bool:
                    raise ValueError("Tool permissions require a boolean.")
                if name == "voice.askDefault" and value and value not in lookup.CHATS:
                    raise ValueError("Unknown assistant.")
                if name in ("voice.controllerModel", "voice.speechModel", "voice.thinking") and not isinstance(value, str):
                    raise ValueError("Use a model or thinking option from Voice settings.")
                voice.set_preference(voice_keys[name], value)
                self.send("settings", self.dashboard_prefs(self.prefs()))

        # Read stored preferences, not computed theme colors or connection credentials.
        values = {k: self.conf.get(k) if self.conf.get(k) in opts else opts[0] for k, opts in DEFAULTS.items()}
        values.update({"voice." + k: voice.config[k] for k in voice_defaults})
        values.update({"voice.tools." + k: v for k, v in store.permissions.items()})
        for kind in PROVIDERS:
            values[f"voice.{kind}Model"] = store.profile(kind).get("model", "")
        budget = store.thinking_budget()
        values["voice.thinking"] = budget["value"]
        if name is not None:
            return {name: values[name]}
        choices = {**DEFAULTS, **{"voice." + k: list(v) for k, v in PROVIDERS.items()},
                   "voice.timeout": [0, 30, 60, 120, 300, 600], "voice.panelStyle": ["solid", "transparent"],
                   "voice.askDefault": ["", *lookup.CHATS], "voice.thinking": budget["options"]}
        for kind in PROVIDERS:
            if voice.config[kind] == "Local":
                choices[f"voice.{kind}Model"] = [key for key, model in voice.runtime.catalog().items()
                                              if model["kind"] == kind and model["ready"]]
        return dict(values=values, choices=choices, sizePercent=sizing.PERCENT)

    def mcp_usage(self, counts):
        self.send("mcpUsage", counts)
        for web in list(self.stats_views):
            web.eval(f"window.BAStats?.mcpUsage({js(counts)})")

    def native_toolbar_tray(self, content, toolbar):
        if self.open and self.is_native():
            content.append(native_ui.right_tray_html(self))

    def native_deck_browser_content(self, deck_browser, content):
        if self.open and self.is_native():
            native_ui.render_deck_browser(self, content)

    def native_overview_content(self, overview, content):
        if self.open and self.is_native():
            native_ui.render_overview(self, content)

    def native_browser_tree(self, handled, tree, stage, browser):
        if self.open and self.is_native():
            return native_ui.setup_browser_tree(self, handled, tree, stage, browser)
        return handled

    def native_browser_sidebar_menu(self, sidebar, menu, item, index):
        if self.open and self.is_native():
            menu.setProperty("betterAnkiMenu", True)
            self.style_native_popup(menu)
            native_ui.browser_sidebar_menu(self, sidebar, menu, item, index)

    def native_browser_search(self, context):
        if self.open and self.is_native():
            native_ui.expand_browser_search(self, context)

    def native_stats_dialog(self, dialog):
        if self.open and self.is_native():
            native_ui.enhance_stats_dialog(self, dialog)

    def native_deck_prefs(self):
        p = self.prefs()
        keep = ("lang", "showPinned", "showRecents", "showXP", "showFacts",
                "showDeckOverview", "pins", "factHistory", "showPet", "pet",
                "petSize", "petPages", "petSpeech", "petSounds", "hideStudyNav", "uiScale",
                "dark", "design")
        out = {k: p[k] for k in keep}
        out["nativePet"] = True
        if self.shares_dashboard_pet(mw.state):
            out["petPose"] = self.pet_pose
        if p["showFacts"]:
            from .facts import localized_facts
            scores = self.fact_cache.get("scores", mw.pm.profile.get("betterankiFactScores"))
            out["facts"] = localized_facts(p["lang"], scores)
        return out

    def push_native_deck(self, snapshot=None):
        if not self.open or not self.is_native():
            return
        snap = snapshot if snapshot is not None else self.last_snapshot
        if mw.state == "deckBrowser":
            if self.pet_enabled(studying=False):
                mw.bottomWeb.setVisible(False)
            payload = {"prefs": self.native_deck_prefs()}
            if snap is not None:
                payload["data"] = native_ui.native_deck_data(snap)
            mw.web.eval(f"window.baNativeUpdate?.({js(payload)})")
        elif mw.state == "overview" and mw.web.url().path() != "/congrats":
            self.push_native_overview()

    def push_native_overview(self):
        if not self.open or not self.is_native() or not self.conf.get("showDeckOverview", True):
            return
        if mw.state != "overview" or mw.web.url().path() == "/congrats":
            return
        did = str(mw.col.decks.get_current_id())
        cache = self.dashboard_cache
        transition = self.transition

        def done(overview):
            if self.open and self.is_native() and mw.state == "overview" and transition == self.transition:
                payload = {"prefs": self.native_deck_prefs(), "overview": overview}
                mw.web.eval(
                    f"if (document.getElementById('ba-native-overview-slot')) "
                    f"window.baNativeUpdate?.({js(payload)});"
                )

        QueryOp(parent=mw, op=lambda col: db.deck_overview(col, did, cache), success=done).run_in_background()

    def style_deck_menu(self, menu, did):
        menu.setProperty("betterAnkiMenu", True)
        if not self.is_native():
            menu.setWindowFlags(
                menu.windowFlags()
                | Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.NoDropShadowWindowHint
            )
            menu.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            menu.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
            self.style_dialog(menu)
            menu.setProperty("betterAnkiDeckMenu", True)
            rect = self.pending_deck_menu_rect
            self.pending_deck_menu_rect = None
            if rect is not None:
                menu.setProperty("betterAnkiTriggerRect", rect)
                menu.setProperty("betterAnkiAnchor", QPoint(rect.center().x(), rect.bottom()))
            menu.aboutToHide.connect(self.release_deck_menu_trigger)
        else:
            self.style_native_popup(menu)
        if self.conf.get("showPinned"):
            did = str(did)
            pinned = did in self.pins()
            labels = {
                "it": ("Fissa", "Rimuovi dai fissati"), "es": ("Fijar", "Desfijar"),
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

    def style_native_popup(self, menu):
        dark = self.prefs()["dark"]
        bg, fg, line, rule, selected = (
            ("#2f2f2f", "#fcfcfc", "#4a4a4a", "#3f3f3f", "rgba(96, 165, 250, 0.28)")
            if dark
            else ("#fcfcfc", "#141414", "#d0d0d0", "#e6e6e6", "rgba(59, 130, 246, 0.16)")
        )
        menu.setWindowFlags(
            menu.windowFlags()
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint
        )
        menu.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        menu.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        sheet = f"""
            QMenu {{
                background: {bg};
                color: {fg};
                border: 1px solid {line};
                border-radius: 8px;
                padding: 4px;
                margin: 0;
                outline: none;
            }}
            QMenu::item {{
                border-radius: 5px;
                padding: 5px 24px 5px 12px;
            }}
            QMenu::item:selected {{
                background: {selected};
                color: {fg};
            }}
            QMenu::item:disabled {{
                color: #858585;
            }}
            QMenu::separator {{
                height: 1px;
                background: {rule};
                margin: 4px 8px;
            }}
        """
        menu.setProperty("baMenuSheet", sheet)
        menu.setStyleSheet(sizing.stylesheet(sheet, self.ui_scale))

    def style_menu(self, menu):
        if self.is_native():
            self.style_native_popup(menu)
        else:
            menu.setWindowFlags(
                menu.windowFlags()
                | Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.NoDropShadowWindowHint
            )
            menu.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            menu.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
            self.style_dialog(menu)

    def review_menu_action_map(self):
        return {
            tr.studying_bury_card(): "buryCard",
            tr.actions_with_ellipsis(action=tr.actions_forget_card()): "resetCard",
            tr.actions_with_ellipsis(action=tr.actions_set_due_date()): "setDueDate",
            tr.actions_suspend_card(): "suspendCard",
            tr.actions_options(): "options",
            tr.actions_card_info(): "cardInfo",
            tr.actions_previous_card_info(): "previousCardInfo",
            tr.studying_mark_note(): "markNote",
            tr.studying_bury_note(): "buryNote",
            tr.studying_suspend_note(): "suspendNote",
            tr.actions_with_ellipsis(action=tr.actions_create_copy()): "createCopy",
            tr.studying_delete_note(): "deleteNote",
            tr.actions_replay_audio(): "replayAudio",
            tr.studying_pause_audio(): "pauseAudio",
            tr.studying_audio_5s(): "audioBack",
            tr.studying_audio_and5s(): "audioForward",
            tr.studying_record_own_voice(): "recordVoice",
            tr.studying_replay_own_voice(): "replayVoice",
            tr.actions_auto_advance(): "autoAdvance",
        }

    def review_menu(self, reviewer, menu):
        if not self.open:
            return
        bindings = self.bindings()
        mapping = self.review_menu_action_map()
        flag_labels = {flag.label: f"flag{flag.index}" for flag in mw.flags.all()}
        for popup in [menu, *menu.findChildren(QMenu)]:
            self.style_menu(popup)
            for action in popup.actions():
                name = mapping.get(action.text().replace("&", "")) or flag_labels.get(action.text().replace("&", ""))
                if name and name in bindings:
                    keys = bindings[name]
                    action.setShortcut(QKeySequence(keys[0]) if keys else QKeySequence())
        menu.setProperty("betterAnkiMenu", True)
        menu.setProperty("betterAnkiReviewMenu", True)
        rect = self.pending_more_rect
        self.pending_more_rect = None
        if rect is not None:
            menu.setProperty("betterAnkiMoreRect", rect)
        self.more_menu = menu
        menu.aboutToHide.connect(self._more_menu_hidden)

    def active_more_menu(self):
        from PyQt6 import sip
        menu = self.more_menu
        if menu is None or sip.isdeleted(menu):
            self.more_menu = None
            return None
        return menu if menu.isVisible() else None

    def set_more_menu_open(self, opened):
        opened = bool(opened)
        if self.more_menu_open == opened:
            return
        self.more_menu_open = opened
        if self.open:
            mw.bottomWeb.eval(f"window.baMoreOpen?.({js(opened)})")

    def _more_menu_hidden(self):
        menu = self.sender()
        if menu is not None and self.more_menu is not None and menu is not self.more_menu:
            return
        self.more_menu = None
        self.set_more_menu_open(False)

    def close_more_menu(self):
        from PyQt6 import sip
        self.more_request += 1
        menu = self.more_menu
        self.more_menu = None
        if menu is not None and not sip.isdeleted(menu):
            for child in menu.findChildren(QMenu):
                if child.isVisible():
                    child.close()
            menu.close()
        self.set_more_menu_open(False)

    def open_more_menu(self, rect=None):
        if not self.open or mw.state != "review":
            return
        if self.active_more_menu():
            self.close_more_menu()
            return
        self.more_request += 1
        request = self.more_request
        if rect is not None:
            self.pending_more_rect = rect
            mw.reviewer.showContextMenu()
            return
        web = mw.web if self.pet_overlay else mw.bottomWeb
        selector = (
            "document.getElementById('ba-review-bar')?.shadowRoot?.querySelector('.stat:last-child button')"
            if self.pet_overlay
            else "document.querySelector('#innertable .stat:last-child button')"
        )
        token = self.transition

        def ready(box):
            if (not self.open or mw.state != "review" or token != self.transition
                    or request != self.more_request or self.active_more_menu()):
                return
            if isinstance(box, list) and len(box) == 4:
                zoom = web.zoomFactor()
                tl = web.mapToGlobal(QPoint(round(box[0] * zoom), round(box[1] * zoom)))
                br = web.mapToGlobal(QPoint(round(box[2] * zoom), round(box[3] * zoom)))
                self.pending_more_rect = QRect(tl, br)
            mw.reviewer.showContextMenu()

        web.evalWithCallback(f"""(() => {{
            const button = {selector};
            if (!button || button.hidden) return null;
            const r = button.getBoundingClientRect();
            return r.width && r.height ? [r.left, r.top, r.right, r.bottom] : null;
        }})()""", ready)

    def position_more_menu(self, menu):
        rect = menu.property("betterAnkiMoreRect")
        screen = mw.app.screenAt(rect.center() if rect is not None else QCursor.pos()) or mw.screen()
        available = screen.availableGeometry()
        top_left = mw.web.mapToGlobal(QPoint(0, 0))
        bottom = mw.bottomWeb.mapToGlobal(QPoint(0, mw.bottomWeb.height())).y() if mw.bottomWeb.isVisible() else mw.web.mapToGlobal(QPoint(0, mw.web.height())).y()
        bounds = QRect(top_left.x(), top_left.y(), mw.web.width(), max(1, bottom - top_left.y())).intersected(available)
        if bounds.isEmpty():
            bounds = available
        bounds.adjust(8, 8, -8, -8)
        gap = 6
        if rect is not None:
            above = rect.top() - gap - bounds.top()
            menu.setMaximumWidth(bounds.width())
            if above >= 120:
                menu.setMaximumHeight(min(bounds.height(), above))
            else:
                menu.setMaximumHeight(bounds.height())
            menu.adjustSize()
            x = max(bounds.left(), min(rect.right() - menu.width(), bounds.right() - menu.width()))
            y = rect.top() - gap - menu.height()
            if y < bounds.top():
                y = bounds.top()
            menu.move(x, y)
            return rect.topLeft(), bounds
        menu.setMaximumSize(bounds.size())
        menu.adjustSize()
        x = max(bounds.left(), bounds.right() - menu.width())
        y = max(bounds.top(), bounds.bottom() - menu.height())
        menu.move(x, y)
        return QPoint(bounds.right(), bounds.bottom()), bounds

    def lookup_menu(self, web, menu):
        if not self.open or web is not mw.web or mw.state != "review":
            return
        self.style_menu(menu)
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
            key = "Search with {name}" if provider in lookup.ENGINES else "Ask {name}"
            label = desktop_labels(prefs["lang"]).get(key, key).format(name=provider)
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
        self.animate_menu(menu, top, bounds)

    def lookup(self, provider, selected, card, *, scope="auto", voice=False):
        if not self.open or mw.state != "review" or not card or mw.reviewer.card is not card:
            return
        panel = self.study_browser()
        args = lookup.request(provider, selected, card, revealed=mw.reviewer.state == "answer", scope=scope, text_only=voice)
        panel.open_request(*args)

    def study_browser(self):
        prefs = self.prefs()
        if not self.lookup_panel:
            self.lookup_profile = lookup.profile(self, asset("chat-keys.js"))
            self.lookup_panel = lookup.Panel(self.study_host, self.lookup_profile, asset("draft.js"), prefs, self.style_menu,
                                             desktop_labels(prefs["lang"]))
            if self.voice:
                self.lookup_panel.before_change = self.voice.remember_browser
        self.lookup_panel.engine = prefs["engine"] if prefs["webSearch"] else None
        return self.lookup_panel

    def bindings(self):
        saved = (mw.pm.profile or {}).get("betterankiKeys", {})
        bindings = {**KEYS, **saved}
        # An upgrade must not take over a user's existing deck or action shortcut.
        for action in ("sizeUp", "sizeDown"):
            if action not in saved:
                bindings[action] = [key for key in KEYS[action] if not any(key in keys for keys in saved.values())]
        # macOS maps physical Control to Qt Meta. Preserve existing assignments.
        if sys.platform == "darwin" and "find" not in saved and not any("Meta+D" in keys for keys in saved.values()):
            bindings["find"] = ["Ctrl+D", "Meta+D"]
        return bindings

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

    def prefs_size(self):
        size = self.conf.get("uiSize")
        return size if size in DEFAULTS["uiSize"] else "default"

    def change_size(self, request, *, notify=False):
        current = self.prefs_size()
        size = sizing.resolve_size(current, request)
        if size != current:
            self.apply_pref("uiSize", size)
        labels = desktop_labels(self.prefs()["lang"])
        label = labels.get("Default", "Default") if size == "default" else size.upper()
        text = f'{labels.get("Interface size", "Interface size")} · {label} · {sizing.PERCENT[size]}%'
        if notify:
            window = mw.app.activePopupWidget() or mw.app.activeModalWidget() or mw.app.activeWindow() or mw
            if window is mw and self.pages.currentWidget() is self.view:
                self.send("toast", text)
            else:
                self.show_notice(text, window)
        return text

    def scale_interface(self, size):
        scale = sizing.PERCENT[size] / 100
        if scale == self.ui_scale:
            return
        self.ui_scale = scale
        if not mw.menuBar().isNativeMenuBar():
            sizing.scale_window(mw.menuBar(), scale)
        for widget in mw.app.allWidgets():
            if isinstance(widget, QWebEngineView):
                sizing.scale_web(widget, scale)
            elif widget.isWindow() and widget is not mw and widget.isVisible():
                sizing.scale_window(widget, scale)
                if isinstance(widget, QMenu) and (sheet := widget.property("baMenuSheet")):
                    widget.setStyleSheet(sizing.stylesheet(sheet, scale))
                    if hasattr(widget, "resize_lookup_items"):
                        widget.resize_lookup_items(scale)
                    widget.adjustSize()
        if self.open:
            self.clear_notice()
            for bar in (mw.toolbarWeb, mw.bottomWeb):
                bar.adjustHeightToFit()
            # Size changes must leave the current card, unsaved edits and focus intact.
            self.send("resizeInterface", dict(uiSize=size, uiScale=scale))
            mw.web.eval(f"window.baPet?.scale({scale})")

    def apply_pref(self, name, value, *, voice=False):
        if value not in DEFAULTS[name]:
            raise ValueError("Invalid option.")
        if name in lookup.OPTIONS and voice:
            prefs = self.prefs()
            prefs[name] = value
            prefs["keys"] = self.bindings()
            if lookup.resolve_conflicts(prefs, dict(self.bindings())):
                raise ValueError("Resolve the conflicting shortcut in Settings first.")
        self.conf[name] = value
        if name in lookup.OPTIONS:
            self.reconcile_shortcuts()
        mw.addonManager.writeConfig(__package__, self.conf)
        if name == "uiSize":
            self.scale_interface(value)
            p = self.prefs()
            self.style_voice_panel(p)
            self.style_titlebar(None if self.is_native() else p["dark"])
            if self.lookup_panel:
                self.lookup_panel.apply_appearance(p, desktop_labels(p["lang"]))
            for widget in mw.app.topLevelWidgets():
                if widget.isVisible() and widget.property("betterAnkiDialog") and not isinstance(widget, QMenu):
                    self.style_dialog(widget)
            return
        self.appearance(explicit_theme=(name == "theme"))
        if name in ("showXP", "showPinned"):
            self.refresh()
        if name == "autoSyncMinutes":
            self.configure_sync_timer()

    def toggle_pref(self, name):
        self.conf[name] = not self.conf.get(name, DEFAULTS[name][0])
        mw.addonManager.writeConfig(__package__, self.conf)
        self.appearance()

    def toggle_mcp(self):
        enabled = self.mcp.listener is None
        try:
            self.mcp.configure("server", enabled)
        except OSError as exc:
            self.message(str(exc))
            return
        finally:
            self.send("settings", self.dashboard_prefs(self.prefs()))
        self.message("MCP server enabled" if enabled else "MCP server disabled")

    def handle_key(self, event):
        # Study Now and the next page use the same keys. Anki can move
        # focus to its native buttons before the new page is visible.
        leaving = self.pending_page == "Decks"
        loading = self.pending_study or (mw.state == "overview" and self.cover is not None)
        if (leaving or loading) and event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            event.accept()
            return True
        key = event_key(event)
        bindings = self.bindings()
        if (not self.recording and not self.finding and not self.dashboard_finder
                and (self.settings_open or self.pending_page == "Settings")
                and key in bindings["find"] and event.modifiers() &
                (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.MetaModifier)):
            event.accept()
            if event.type() == QEvent.Type.KeyPress and not event.isAutoRepeat():
                self.view.setFocus()
                self.send("navigate", "Find")
            return True
        if (self.pet_menu or self.finding or self.pending_page == "Settings"
                or self.settings_open or (self.pending_page or "").startswith("edit:")):
            if event.type() == QEvent.Type.ShortcutOverride:
                event.accept()
                return True
            return False
        focus = mw.app.focusWidget()
        typing = bool(mw.state == "review" and focus and focus.inputMethodQuery(Qt.InputMethodQuery.ImEnabled))
        toggles = ("togglePet", "toggleStudyNav", "toggleMCP")
        toggle = next((name for name in toggles if key in bindings[name]), None)
        if toggle and mw.state in ("deckBrowser", "review", "overview") and (
            not typing or event.modifiers() & Qt.KeyboardModifier.ControlModifier
        ):
            event.accept()
            if event.type() == QEvent.Type.KeyPress and not event.isAutoRepeat():
                if toggle == "togglePet":
                    self.toggle_pref("showPet")
                elif toggle == "toggleStudyNav":
                    self.toggle_pref("hideStudyNav")
                else:
                    self.toggle_mcp()
            return True
        if mw.state == "deckBrowser":
            # Handle Command/Ctrl before WebEngine translates platform modifiers.
            if (not self.recording and key in bindings["find"]
                    and (self.is_native() or event.modifiers() &
                         (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.MetaModifier))):
                event.accept()
                if event.type() == QEvent.Type.KeyPress and not event.isAutoRepeat():
                    self.go("Find")
                return True
            if self.is_native():
                return False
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
            actions.extend(REVIEW_CARD_ACTIONS)
        action = next((a for a in actions if key in bindings[a]), None)
        # Suppress the built-in reviewer keys after the user reassigns or clears them.
        if not action and not (review and key in SUPPRESSED_REVIEW_KEYS):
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
        elif action in RATINGS:
            mw.reviewer._answerCard(RATINGS.index(action) + 1)
        elif action == "more":
            self.open_more_menu()
        elif action == "previousCardInfo":
            mw.reviewer.on_previous_card_info()
        elif action == "pauseAudio":
            mw.reviewer.on_pause_audio()
        elif action == "audioBack":
            mw.reviewer.on_seek_backward()
        elif action == "audioForward":
            mw.reviewer.on_seek_forward()
        elif action == "recordVoice":
            mw.reviewer.onRecordVoice()
        elif action == "replayVoice":
            mw.reviewer.onReplayRecorded()
        elif action == "autoAdvance":
            mw.reviewer.toggle_auto_advance()
        elif mw.reviewer.card:
            if action == "edit":
                if self.is_native():
                    mw.onEditCurrent()
                else:
                    self.go(f"edit:{mw.reviewer.card.id}")
            elif action.startswith("flag"):
                mw.reviewer.set_flag_on_current_card(int(action[4:]))
            else:
                {
                    "buryCard": mw.reviewer.bury_current_card,
                    "resetCard": mw.reviewer.forget_current_card,
                    "setDueDate": mw.reviewer.on_set_due,
                    "suspendCard": mw.reviewer.suspend_current_card,
                    "options": mw.reviewer.onOptions,
                    "cardInfo": mw.reviewer.on_card_info,
                    "markNote": mw.reviewer.toggle_mark_on_current_note,
                    "buryNote": mw.reviewer.bury_current_note,
                    "suspendNote": mw.reviewer.suspend_current_note,
                    "createCopy": mw.reviewer.on_create_copy,
                    "deleteNote": mw.reviewer.delete_current_note,
                    "replayAudio": mw.reviewer.replayAudio,
                }[action]()
        return True

    def animate_menu(self, menu, anchor, bounds=None):
        # Keep the native menu's layout and hit targets intact. Approach its
        # final position from the selection, trigger or cursor that opened it.
        if self.reduce_motion:
            return
        delta = anchor - menu.geometry().center()
        offset = delta * (5 / max(5, delta.manhattanLength()))
        if bounds is None:
            bounds = menu.screen().availableGeometry()
        if not bounds.contains(menu.geometry().translated(offset)):
            offset = QPoint()
        group = QParallelAnimationGroup(menu)
        for prop, start, end in ((b"pos", menu.pos() + offset, menu.pos()),
                                 (b"windowOpacity", 0.2, 1.0)):
            animation = QPropertyAnimation(menu, prop)
            animation.setDuration(125)
            animation.setEasingCurve(QEasingCurve.Type.OutCubic)
            animation.setStartValue(start)
            animation.setEndValue(end)
            group.addAnimation(animation)
        menu.aboutToHide.connect(group.stop)
        group.start(QParallelAnimationGroup.DeletionPolicy.DeleteWhenStopped)

    def release_deck_menu_trigger(self):
        if self.open and not self.is_native():
            self.view.page().runJavaScript(
                "document.querySelectorAll('.row .gear[aria-expanded=\"true\"]').forEach(b => b.setAttribute('aria-expanded', 'false'))"
            )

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

        rect = menu.property("betterAnkiTriggerRect")
        if rect is not None:
            gap = 6
            left = rect.right() - menu.width()
            x = max(bounds.x(), min(left, bounds.x() + bounds.width() - menu.width()))
            below = bounds.y() + bounds.height() - rect.bottom() - gap
            above = rect.top() - bounds.y() - gap
            up = menu.height() > below and above > below
            top = rect.top() - gap - menu.height() if up else rect.bottom() + gap
            y = max(bounds.y(), min(top, bounds.y() + bounds.height() - menu.height()))
            menu.move(x, y)
            return bounds

        menu.move(
            place(bounds.x(), bounds.width(), anchor.x(), menu.width()),
            place(bounds.y(), bounds.height(), anchor.y(), menu.height()),
        )
        return bounds

    def web_appearance(self, prefs=None):
        prefs = prefs or self.prefs()
        tone = "dark" if prefs["dark"] else "light"
        data = {"ba": tone, "baDesign": prefs["design"]}
        return f"Object.assign(document.documentElement.dataset, {js(data)});"

    def web_css(self, file, role, prefs=None):
        light, dark = PALETTES[(prefs or self.prefs())["accent"]][role]
        return (asset("fonts.css") + asset(file) + asset("still-native.css")
                + f':root[data-ba="light"] {{ --ba-accent: {light}; }}'
                + f':root[data-ba="dark"] {{ --ba-accent: {dark}; }}')

    def prepare_web_dialog(self, web, path, *args, **kwargs):
        route = path.partition("/")[0]
        if self.open and route in WEB_DIALOGS:
            web.setProperty("betterAnkiRoute", route)
            self.style_web_dialog(web, route, live=False)

    def style_web_dialog(self, web, route, *, live):
        sheet_id, role = WEB_DIALOGS[route]
        if self.is_native():
            if live:
                creation_script(web, "betteranki-dialog")
                web.clearMask()
                web.page().setBackgroundColor(theme_manager.qcolor(colors.CANVAS))
                web.eval(f"""
                    document.getElementById("{sheet_id}")?.remove();
                    delete document.documentElement.dataset.ba;
                    delete document.documentElement.dataset.baDesign;
                """)
            return

        # Show the matching Qt background through the unfinished document.
        web.page().setBackgroundColor(Qt.GlobalColor.transparent)
        prefs = self.prefs()
        css = self.web_css(route + ".css", role, prefs)
        setup = self.early_style(sheet_id, css, prefs)
        setup = f'if (location.pathname.startsWith("/{route}/")) {{ {setup} }}'
        creation_script(web, "betteranki-dialog", setup)
        if live:
            web.eval(setup)

    def before_web_dialog_show(self, web):
        if self.is_native() or not web.property("betterAnkiRoute") or not web.mask().isEmpty():
            return
        # Anki calls show() immediately after this hook. Even a styled DOM
        # can present a black texture until Chromium submits its first frame.
        web.setMask(QRegion(-1, -1, 1, 1))
        web.eval(f"""
            requestAnimationFrame(() => requestAnimationFrame(() =>
                pycmd("better-dialog-painted:{id(web)}")));
        """)
        # Hidden windows can suspend animation frames.
        schedule_clear_mask(web, 800)

    def early_style(self, sheet_id, css, prefs):
        # DocumentCreation runs before <head> exists. The observer runs during
        # parsing, before Chromium paints, even if Anki's bridge isn't ready.
        return f"""
            (() => {{
                const install = () => {{
                    if (!document.head) return;
                    observer.disconnect();
                    {self.web_appearance(prefs)}
                    const sheet = document.getElementById("{sheet_id}") || document.createElement("style");
                    sheet.id = "{sheet_id}";
                    sheet.textContent = {js(css)};
                    document.head.append(sheet);
                }};
                const observer = new MutationObserver(install);
                observer.observe(document, {{childList: true, subtree: true}});
                install();
            }})();
        """

    @staticmethod
    def page_backgrounds(prefs, route="study"):
        if prefs["design"] == "still":
            return ("#fafafa", "#181818")
        return ("#f6f5ee" if route in ("deck-options", "study") else "#fafaf7", "#181917")

    def style_dialog(self, dialog):
        if self.is_native():
            if dialog.property("betterAnkiDialog"):
                dialog.setProperty("betterAnkiDialog", False)
                dialog.setStyleSheet("")
            return
        dialog.setProperty("betterAnkiDialog", True)
        prefs = self.prefs()
        palette = PALETTES[prefs["accent"]]
        colors = {
            "bg": self.page_backgrounds(prefs, web_dialog_route(dialog)),
            "fg": ("#191a18", "#d9dad2"),
            "panel": ("#ffffff", "#20211f"),
            "line": ("#d9dad2", "#454641"),
            "muted": ("#72746d", "#91938b"),
            "rule": ("#d3d4ca", "#343632"),
            "accent": palette["native"],
            "hover": ("#edeee9", "#343632"),
            "progress": palette["progress"],
        }
        if prefs["design"] == "still":
            colors.update(fg=("#171717", "#e2e2e2"),
                          panel=("#ffffff", "#202020"), line=("#dcdcdc", "#3e3e3e"),
                          muted=("#6e6e6e", "#9e9e9e"), rule=("#e8e8e8", "#2f2f2f"),
                          hover=("#f2f2f2", "#292929"))
        sheet = asset("dialogs.qss")
        for key, pair in colors.items():
            sheet = sheet.replace("@" + key, pair[prefs["dark"]])
        if isinstance(dialog, QMenu):
            if prefs["design"] == "still":
                sheet += "QMenu { border-radius: 8px; }"
            dialog.setProperty("baMenuSheet", sheet)
        sheet = sizing.stylesheet(sheet, self.ui_scale)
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
        if event.type() == QEvent.Type.Show and isinstance(obj, QWidget):
            if isinstance(obj, QWebEngineView):
                sizing.scale_web(obj, self.ui_scale)
            elif obj.isWindow() and obj is not mw:
                sizing.scale_window(obj, self.ui_scale)
        if (self.open and not self.recording and isinstance(obj, QWidget)
                and event.type() in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress)):
            key = QKeySequence(event.keyCombination()).toString().replace("Num+", "")
            if key in ("Ctrl+Shift++", "Ctrl+Shift+="):
                key = "Ctrl++"
            key = normalize_key(key.replace("Return", "Enter"))
            bindings = self.bindings()
            for action, request in (("sizeUp", "increase"), ("sizeDown", "decrease")):
                if key not in bindings[action]:
                    continue
                if (not event.modifiers() and (self.finding or self.dashboard_finder or self.settings_open
                        or obj.inputMethodQuery(Qt.InputMethodQuery.ImEnabled))):
                    break
                event.accept()
                if event.type() == QEvent.Type.KeyPress:
                    self.change_size(request, notify=True)
                return True
        if (self.open and not self.recording
                and event.type() in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress)
                and isinstance(obj, QWidget) and obj.window() is not mw
                and voice_window(obj.window())
                and not mw.app.activeModalWidget() and not mw.app.activePopupWidget()
                and event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.MetaModifier)
                and normalize_key(QKeySequence(event.keyCombination()).toString()) in self.bindings()["find"]):
            event.accept()
            if event.type() == QEvent.Type.KeyPress and not event.isAutoRepeat():
                mw.raise_()
                mw.activateWindow()
                if self.pending_page == "Settings" or self.settings_open:
                    self.send("navigate", "Find")
                elif mw.state == "deckBrowser":
                    self.go("Find")
                else:
                    self.find_deck()
            return True
        if (self.open and (self.finding or self.dashboard_finder)
                and event.type() in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress)
                and isinstance(obj, QWidget) and not mw.app.activeModalWidget()
                and not mw.app.activePopupWidget()):
            web = self.view if self.dashboard_finder else mw.web
            if obj is web or web.isAncestorOf(obj):
                # Reserve the whole input sequence before Anki and add-on shortcuts.
                if event.type() == QEvent.Type.ShortcutOverride:
                    event.accept()
                    return True
                return lookup.browser_edit(web, event, physical_control=sys.platform == "darwin")
        if (self.open and not self.recording
                and event.type() in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress)
                and isinstance(obj, QWidget) and not mw.app.activeModalWidget()
                and not mw.app.activePopupWidget()
                and (obj is self.view or self.view.isAncestorOf(obj))
                and (self.settings_open or (self.pending_page or "").startswith("edit:") or not self.is_native())):
            if event.type() == QEvent.Type.ShortcutOverride:
                if lookup.is_edit_key(event, physical_control=sys.platform == "darwin"):
                    event.accept()
                    return True
            elif lookup.browser_edit(self.view, event, physical_control=sys.platform == "darwin"):
                return True
        voice = self.voice
        if voice and self.open and voice.config["enabled"]:
            if (voice.active and event.type() in (QEvent.Type.WindowActivate, QEvent.Type.Show)
                    and isinstance(obj, QWidget) and obj.isWindow() and voice_window(obj)):
                voice.attach(obj)
            elif obj is voice.panel.parentWidget():
                if event.type() == QEvent.Type.Hide and obj is not mw:
                    # Detach before Anki deletes a closed secondary window.
                    voice.attach(mw)
                elif event.type() == QEvent.Type.Resize and voice.panel.isVisible():
                    voice.panel.place(animate=False)
            if event.type() in (QEvent.Type.KeyPress, QEvent.Type.MouseButtonPress) and voice.active:
                voice.touch()
            if (event.type() in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress)
                    and isinstance(obj, QWidget) and voice_window(obj.window()) and not self.recording
                    and not mw.app.activeModalWidget() and not mw.app.activePopupWidget()):
                key = normalize_key(QKeySequence(event.keyCombination()).toString().replace("Return", "Enter"))
                for action in ("voiceSession", "voiceWake"):
                    if key in self.bindings()[action]:
                        event.accept()
                        if event.type() == QEvent.Type.KeyPress and not event.isAutoRepeat():
                            voice.attach(obj.window())
                            voice.shortcut(action)
                        return True
        if obj is self.study_host and event.type() == QEvent.Type.Resize and self.bar_cover is not None:
            self.drop_bar_cover()
            return False
        if (self.lookup_panel and isinstance(obj, QWidget)
                and event.type() in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress)
                and (obj is self.lookup_panel or self.lookup_panel.isAncestorOf(obj))):
            # Keep Anki's global shortcuts out of login fields and chat editors.
            if event.type() == QEvent.Type.ShortcutOverride:
                event.accept()
                return True
            # Qt maps Control to Command on macOS.
            if (event.key() == Qt.Key.Key_L and event.modifiers() == Qt.KeyboardModifier.ControlModifier
                    and obj.window() is self.lookup_panel.window()):
                self.lookup_panel.site.setFocus()
                self.lookup_panel.site.selectAll()
                event.accept()
                return True
            browser = self.lookup_panel.browser
            if obj is browser or browser.isAncestorOf(obj):
                return lookup.browser_edit(browser, event)
            return False
        active_menu = self.active_more_menu() if self.open else None
        if active_menu and isinstance(obj, QWidget) and not mw.app.activeModalWidget():
            popup_target = obj is active_menu or active_menu.isAncestorOf(obj)
            if event.type() in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress) and (
                popup_target or obj.window() is mw
            ):
                if event_key(event) in self.bindings()["more"]:
                    event.accept()
                    if event.type() == QEvent.Type.KeyPress and not event.isAutoRepeat():
                        self.close_more_menu()
                    return True
            if popup_target and event.type() == QEvent.Type.MouseButtonPress:
                rect = active_menu.property("betterAnkiMoreRect")
                pos = event.globalPosition().toPoint()
                in_menu = any(
                    m.isVisible() and m.geometry().contains(pos)
                    for m in (active_menu, *active_menu.findChildren(QMenu))
                )
                if rect is not None and not in_menu and rect.contains(pos):
                    event.accept()
                    self.close_more_menu()
                    return True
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
            if isinstance(obj, QMenu) and obj.property("betterAnkiMenu"):
                if obj.property("betterAnkiReviewMenu"):
                    anchor, bounds = self.position_more_menu(obj)
                    self.set_more_menu_open(True)
                else:
                    anchor = obj.property("betterAnkiAnchor") or QCursor.pos()
                    bounds = self.position_deck_menu(obj, anchor) if obj.property("betterAnkiDeckMenu") else None
                self.animate_menu(obj, anchor, bounds)
            # The legacy export module was removed in 26.9.5. Match both
            # dialogs without importing optional Anki modules at startup.
            is_export = type(obj).__name__ == "ExportDialog" and type(obj).__module__ in (
                "aqt.import_export.exporting",
                "aqt.exporting",
            )
            if web_dialog_route(obj):
                self.style_dialog(obj)
            elif type(obj) is QDialog and any(
                label.text() == tr.deck_config_which_deck() for label in obj.findChildren(QLabel)
            ):
                # Anki builds the deck chooser as a plain QDialog.
                self.style_dialog(obj)
            elif is_export or isinstance(obj, (AddonsDialog, Preferences, ProgressDialog, CustomStudy, RecordDialog)):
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
        p["uiScale"] = sizing.PERCENT[p["uiSize"]] / 100
        # Keep the user's Swiss accent in config when Still or Native is selected.
        if p["design"] in ("still", "native"):
            p["accent"] = p["design"]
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
        if p["design"] == "native" and p["theme"] == "system":
            p["dark"] = bool(theme_manager.night_mode)
        else:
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
        prefs["uiSizes"] = sizing.PERCENT
        prefs["mathJaxUrl"] = self.view.webBundlePath("js/vendor/mathjax/tex-chtml-full.js")
        prefs["keyChanges"] = mw.pm.profile.get("betterankiKeyChanges", [])
        prefs["browseSections"] = mw.pm.profile.get("betterankiBrowseSections") or {}
        prefs["engines"] = list(lookup.ENGINES)
        prefs["providerIcons"] = provider_icons(prefs["dark"])
        prefs["mcp"] = self.mcp.settings()
        if self.voice:
            prefs["voice"] = self.voice.public()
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
            font = send(get_class(b"NSFont"), b"boldSystemFontOfSize:", c_void_p, (c_double, 13 * self.ui_scale))
            set_value(label, b"setFont:", c_void_p, font)
            set_value(label, b"setTextColor:", c_void_p, rgb(173, 174, 167) if dark else rgb(91, 92, 86))
            set_value(window, b"setTitleVisibility:", c_long, 1)
        background = rgb(25, 26, 24) if dark else rgb(250, 250, 247)
        if self.conf.get("design") == "still":
            background = rgb(24, 24, 24) if dark else rgb(250, 250, 250)
        set_value(window, b"setBackgroundColor:", c_void_p, background)
        set_value(window, b"setTitlebarAppearsTransparent:", c_bool, True)

    def set_native_backgrounds(self, color=None):
        # Anki's canvas changes when the user switches light/dark mode.
        target = theme_manager.qcolor(colors.CANVAS) if color is None else color
        for web in (mw.toolbarWeb, mw.web, mw.bottomWeb):
            if web.page().backgroundColor() != target:
                web.page().setBackgroundColor(target)

    def raise_voice(self):
        if self.voice and self.voice.active and self.voice.panel.isVisible():
            self.voice.panel.raise_()

    def style_voice_panel(self, p=None):
        if not self.voice:
            return
        p = p or self.prefs()
        self.voice.panel.set_language(p["lang"], desktop_labels(p["lang"]))
        self.voice.panel.theme(
            p["design"],
            p["dark"],
            PALETTES[p["accent"]]["accent-text"][int(p["dark"])],
            transparent=self.voice.config["panelStyle"] == "transparent",
            scale=p["uiScale"],
        )

    def appearance(self, *, explicit_theme=False):
        self.scale_interface(self.prefs_size())
        was_native = self.active_design == "native"
        now_native = self.is_native()
        crossed_native = was_native != now_native
        if crossed_native and now_native:
            # Document-creation scripts survive navigation back to Decks.
            self.clear_finished_script()
        if now_native:
            self.sync_native_theme(explicit=explicit_theme)
        if mw.state == "deckBrowser":
            self.invalidate_reviewer()
            if not now_native:
                QTimer.singleShot(250, self.warm_reviewer)
        p = self.prefs()
        self.active_design = p["design"]
        if now_native:
            host_bg = theme_manager.qcolor(colors.CANVAS)
        else:
            host_bg = QColor(self.page_backgrounds(p)[p["dark"]])
        self.set_native_backgrounds(host_bg)
        for host in (self.native_host, self.study_host):
            palette = host.palette()
            palette.setColor(QPalette.ColorRole.Window, host_bg)
            host.setPalette(palette)
            host.setAutoFillBackground(True)
        if self.lookup_panel:
            self.lookup_panel.apply_appearance(p, desktop_labels(p["lang"]))
            self.lookup_panel.engine = p["engine"] if p["webSearch"] else None
        if self.voice:
            self.style_voice_panel(p)
        self.style_titlebar(None if now_native else p["dark"])
        for widget in mw.app.topLevelWidgets():
            if not widget.isVisible():
                continue
            if route := web_dialog_route(widget):
                self.style_dialog(widget)
                self.style_web_dialog(widget.web, route, live=True)
            elif widget.property("betterAnkiDialog"):
                self.style_dialog(widget)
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
        dash_prefs = self.dashboard_prefs(p)
        self.send("settings", dash_prefs)
        for web in list(self.stats_views):
            web.eval(f"window.BAStats?.setPrefs({js(dash_prefs)})")
        if crossed_native:
            if mw.state == "deckBrowser":
                if now_native:
                    if self.pending_page == "Settings" or self.settings_open:
                        self.send("enterNativeSettings", None)
                        self.visible(True, settings=True)
                    else:
                        self.visible(False)
                    mw.deckBrowser.refresh()
                else:
                    mw.deckBrowser.web.hide()
                    mw.bottomWeb.setVisible(False)
                    self.visible(True)
                    self.send("leaveNativeSettings", None)
                    self.refresh()
            elif mw.state == "overview":
                if now_native:
                    # The fast completion screen uses stdHtml, not /congrats.
                    # Let Anki rebuild both the page and its native bottom bar.
                    mw.overview.refresh()
                elif mw.web.url().path() == "/congrats":
                    self.prepare_finished_page(False)
                    mw.web.reload()
            mw.toolbar.draw()
        else:
            self.toolbar()
        if now_native:
            mw.toolbarWeb.eval(self.web_appearance())
            if mw.state == "deckBrowser":
                mw.web.eval(self.web_appearance())
        if mw.state == "deckBrowser" and now_native:
            self.push_native_deck()
        elif mw.state == "overview" and now_native:
            self.push_native_overview()
            self.native_overview_footer()
            mw.web.eval(f"""
                window.baReviewSettings?.({js(self.pet_prefs())});
                const trail = document.getElementById("ba-trail");
                if (trail) trail.hidden = {js(now_native)};
            """)
        if mw.state in ("overview", "review"):
            role = "review" if mw.state == "review" else "finished"
            accent = PALETTES[p["accent"]][role][p["dark"]]
            for web in (mw.web, mw.bottomWeb):
                web.eval(f"""(() => {{
                    {self.web_appearance()}
                    document.documentElement.style.setProperty("--ba-accent", {js(accent)});
                    for (const id of ["ba-review-style", "ba-bottom-style"]) {{
                      const el = document.getElementById(id);
                      if (el) el.media = {js("not all" if now_native else "all")};
                    }}
                    window.baSyncBottomClass?.();
                }})()""")
            mw.web.eval(f"window.baReviewSettings?.({js(self.pet_prefs())})")
        if (mw.state == "overview" and not now_native and not self.pet_overlay
                and self.pet_enabled(studying=False)):
            # Settings can enable the pet after the finished page was loaded.
            # A normal Custom Study overview has no embedded footer renderer.
            token = self.transition

            def enable_footer(available):
                if (available and self.open and token == self.transition and mw.state == "overview"
                        and not self.pet_overlay and self.pet_enabled(studying=False)):
                    self.pet_overlay = True
                    self.finished_controls()

            mw.web.evalWithCallback("!!window.baFinishedFooter", enable_footer)
        if mw.state == "review":
            mw.toolbarWeb.setVisible(not self.hide_study_nav())
            # Keep the floor at the same height through the last exit frame.
            if not self.pet_overlay:
                self.set_pet_overlay(self.pet_enabled(studying=True))
            mw.bottomWeb.eval(
                f"document.body.dataset.remaining = {js(p['showRemaining'])};"
                f"window.baSideButtons?.({js(p['showEditButton'])}, {js(p['showMoreButton'])});"
                f"window.baPassFail?.({js(p['passFail'])}, {js(p['lang'])});"
                f"window.baPetBar?.({js(self.pet_overlay)})"
            )
            if not self.pet_overlay:
                mw.bottomWeb.adjustHeightToFit()

    def tone(self):
        return "dark" if self.prefs()["dark"] else "light"

    def system_changed(self, *_):
        if self.open and self.conf.get("theme", "system") == "system":
            self.appearance()

    def start(self):
        self.reduce_motion = False
        self.settings_open = False
        self.pending_pet_scene = None
        self.pet_pose = None
        self._native_deck_seen = False
        self.closing = False
        self.audit_cache = {}
        self.dashboard_cache = db.DashboardCache()
        self.fact_cache = {}
        self.recording = False
        self.reconcile_shortcuts()
        self.open = True
        from .voice import Voice
        self.voice = Voice(self, DEFAULTS)
        try:
            self.mcp.load()
        except OSError as exc:
            self.message(str(exc))
        self.target = "Decks"
        self.run = 0
        mw.web.setMinimumWidth(320)
        self.view.set_bridge_command(self.command, self)
        prefs = self.dashboard_prefs(self.prefs())
        content = app_root(prefs) + script(
            prefs,
            (*COMMON, "menus.js", *PET_SCRIPTS, "pet-sounds.js", "xp.js", "finder.js", "decks.js", "stats.js", "preview.js", "editor.js", "chord.js", "preferences.js", "voice.js", "app.js"),
        )
        # Fetch static reviewer resources without opening a session, running
        # card scripts or starting audio, timers or scheduler operations.
        prefetch = "".join(
            f'<link rel="prefetch" href="{self.view.webBundlePath(path)}">'
            for path in ("js/reviewer.js", "js/reviewer-bottom.js", "css/reviewer.css")
        )
        self.view.stdHtml(
            content,
            head=prefetch + style(*CSS, "editor.css", "layout.css", "finder.css", "xp.css", "still.css", "native.css", "voice.css")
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
            if self.is_native():
                mw.toolbar.draw()
                mw.deckBrowser.refresh()
            self.refresh()
        mw.toolbar.update_sync_status()
        self.configure_sync_timer()

    def close_lookup(self):
        if self.lookup_panel:
            self.lookup_panel.dismiss(remember=False)
            if self.voice:
                self.voice.clear_browser_history()
            self.lookup_panel.deleteLater()
            self.lookup_profile.deleteLater()
            self.lookup_panel = self.lookup_profile = None

    def stop(self):
        if self.voice:
            self.voice.shutdown()
            self.voice = None
        self.set_finding(False)
        self.close_more_menu()
        self.close_lookup()
        self.mcp.stop()
        self.stats_views.clear()
        self.set_native_backgrounds(None)
        self.drop_cover()
        self.drop_bar_cover()
        self.closing = True
        self.open = False
        self.invalidate_reviewer()
        self.generation += 1
        self.refresh_timer.stop()
        self.sync_timer.stop()
        # Leave the current frame in place while Anki runs its close sequence.

    def visible(self, on, *, settings=False):
        if self.is_native() and not settings:
            on = False
        page = self.view if on else self.native_host
        page.show()
        self.pages.setCurrentWidget(page)
        page.raise_()
        self.raise_voice()
        # A re-shown WebEngine widget can present its last texture even
        # through a Qt mask on macOS. In Swiss/Still leave it mounted and clear
        # its content in Chromium while the native reviewer owns input. In
        # Native mode hide it completely so its transparent overlay never bleeds
        # over Anki's native views (including DeckBrowser).
        self.view.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, not on)
        if not on and (not self.open or self.is_native()):
            self.view.hide()
        self.native_host.clearMask()
        # The finished page embeds the same buttons as the Qt footer in every
        # theme. Re-showing the Qt copy here shrinks the pet's viewport.
        embedded_footer = (mw.state in ("review", "overview") and self.pet_overlay) or (
            self.is_native() and mw.state == "deckBrowser" and self.pet_enabled(studying=False)
        )
        if settings:
            self.native_host.show()
            mw.toolbarWeb.setVisible(not self.hide_study_nav())
            mw.web.setVisible(True)
            mw.bottomWeb.setVisible(not embedded_footer)
        else:
            if on:
                self.native_host.hide()
            elif mw.state in ("review", "overview"):
                self.send("reviewStarted", None)
            mw.toolbarWeb.setVisible(not on and not self.hide_study_nav())
            mw.web.setVisible(not on)
            mw.bottomWeb.setVisible(not on and not embedded_footer)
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
            self.raise_voice()

    def deck_rendered(self, browser):
        if self.open and mw.state == "deckBrowser":
            if self.is_native():
                self.push_native_deck()
                if self.last_snapshot is None:
                    self.refresh()
                return
            # AnkiWebView.setHtml() explicitly calls show() after every redraw.
            browser.web.hide()
            mw.bottomWeb.setVisible(False)
            # Both views are reused by the reviewer. An old domDone arriving
            # during review would flush the question into the deck document.
            loading = self.loading_deck_views = {browser.web, mw.bottomWeb}
            for web in tuple(loading):
                web.evalWithCallback("true", lambda _, web=web: loading.discard(web))
            # The dashboard's Study shortcut also bypasses the overview.
            QTimer.singleShot(250, self.warm_reviewer)

    def track_reviewer_document(self, web, is_blank):
        set_html = web.setHtml

        def load_document(html, context=None):
            # Consume only pristine, byte-identical HTML once. A changed
            # timer, preference or template falls back to Anki's own load.
            prepared = self.prepared_reviewer.pop(web, None)
            if (self.open and mw.state == "review" and "card" in self.pending_study
                    and prepared == (html, context) and self.can_warm_reviewer()):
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

    def can_warm_reviewer(self):
        # stdHtml calls webview_will_set_content. Only our own decorator can
        # safely run here without a card. Check again if hooks change mid-session.
        return (gui_hooks.webview_will_set_content.count() == 1
                and not mw.col.conf.get("reviewExtra") and not self.is_native())

    def warm_reviewer(self):
        if (not self.open or self.selecting_deck or mw.state != "deckBrowser"
                or self.prepared_reviewer or self.loading_deck_views or self.syncing or not mw.col
                or not self.native_host.isHidden() or not self.can_warm_reviewer()):
            return
        self.warming_reviewer = True
        try:
            mw.web.stdHtml(
                mw.reviewer.revHtml(),
                css=["css/reviewer.css"],
                js=["js/reviewer.js"],
                context=mw.reviewer,
            )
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
        self.raise_voice()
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

    def drop_bar_cover(self):
        self.bar_cover_token += 1
        self.bar_cover_pending.clear()
        if self.bar_cover is not None:
            self.bar_cover.hide()
            self.bar_cover.deleteLater()
            self.bar_cover = None

    def cover_bar(self):
        self.drop_bar_cover()
        token = self.bar_cover_token
        self.bar_cover = QLabel(self.study_host)
        self.bar_cover.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.bar_cover.setPixmap(self.study_host.grab())
        self.bar_cover.setScaledContents(True)
        self.bar_cover.setGeometry(self.study_host.rect())
        self.bar_cover.show()
        self.bar_cover.raise_()
        QTimer.singleShot(800, lambda: self.drop_bar_cover() if token == self.bar_cover_token else None)
        return token

    def exit_scene(self, scene):
        if not isinstance(scene, dict):
            return None
        departures = [*(scene.get("departures") or [])]
        if scene.get("pose"):
            departures.append(scene["pose"])
        if not departures:
            return None
        return {"pose": None, "departures": departures}

    def capture_pet_scene(self):
        pending = self.pending_pet_scene = {"ready": False, "scene": None, "waiters": []}
        self.pet_pose = None

        def finish(snapshot):
            if pending["ready"]:
                return
            pending["ready"] = True
            pending["scene"] = snapshot if isinstance(snapshot, dict) else None
            waiters, pending["waiters"] = pending["waiters"], []
            for consume, callback in waiters:
                if consume:
                    if self.pending_pet_scene is not pending:
                        continue
                    self.pending_pet_scene = None
                callback(pending["scene"])

        mw.web.page().runJavaScript("window.baPet?.previewState(false)", finish)
        QTimer.singleShot(250, lambda: finish(None))
        return pending

    def when_pet_scene_ready(self, callback, *, consume=True):
        pending = self.pending_pet_scene
        if pending is None:
            callback(None)
            return
        if pending["ready"]:
            scene = pending["scene"]
            if consume:
                self.pending_pet_scene = None
            callback(scene)
            return
        pending["waiters"].append((consume, callback))

    def before_state(self, new, old):
        if not self.open:
            return
        if old == "review" and new != "review":
            self.close_more_menu()
        self.drop_bar_cover()
        # Capture before Anki replaces the document. The destination can be
        # built before this callback runs, and /congrats advances the token
        # again. Consume this scene only when the new controls are measured.
        self.pending_pet_scene = None
        to_overview = new == "overview" and (
            (old == "review" and self.pet_overlay) or (old == "deckBrowser" and self.is_native())
        )
        to_review = self.is_native() and new == "review" and old in ("deckBrowser", "overview")
        if ((to_overview or to_review)
                and self.pet_enabled(studying=old == "review")
                and self.pet_enabled(studying=new == "review")):
            self.capture_pet_scene()
        leaving = (
            new == "review"
            and old in ("deckBrowser", "overview")
            and bool(self.conf.get("showPet"))
            and self.conf.get("petPages", "study") == "other"
            and (bool(self.pet_exit_scene) if (self.is_native() or old == "overview") else bool(self.pet_pose))
        )
        if new != "review":
            self.pet_exit_scene = None
        if self.is_native():
            if self.pending_page == "Settings":
                self.send("endOverlay", None)
            elif (self.pending_page or "").startswith("edit:"):
                self.study_edit = None
                self.send("endStudyEdit", None)
            self.transition += 1
            self.set_finding(False)
            self.pet_menu = False
            self.pending_page = None
            self.pending_study.clear()
            self.paint_ack = None
            self.drop_cover()
            # The footer can present its new buttons while the deck list is
            # still on screen. Keep the last complete frame until both paint.
            if self.pending_pet_scene is not None or (old == "deckBrowser" and new == "overview" and self.pending_native_overview):
                self.cover_frame()
            if new != "overview":
                self.pending_native_overview = None
                self._overview_preloaded = False
            if self.pending_pet_scene is None and old in ("deckBrowser", "overview", "review") and self.shares_dashboard_pet(old):
                token = self.transition

                def capture_native_pet(pose):
                    if self.open and token == self.transition and pose:
                        self.pet_pose = pose
                        if new in ("deckBrowser", "overview") and self.pet_enabled(studying=False):
                            mw.web.eval(f"window.baPet?.restore({js(pose)})")

                mw.web.page().runJavaScript("window.baPet?.pose()", capture_native_pet)
            self.pet_leaving = leaving
            self.pet_overlay = new == "review" and (self.pet_enabled(studying=True) or leaving)
            return
        prepared = new == "deckBrowser" and self.pending_page == "Decks"
        if self.pending_page == "Settings":
            self.send("endOverlay", None)
        elif (self.pending_page or "").startswith("edit:"):
            self.study_edit = None
            self.send("endStudyEdit", None)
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
        if self.pending_pet_scene is None and not prepared and old in ("review", "overview") and self.shares_dashboard_pet(old):
            token = self.transition
            def return_pet(pose):
                if self.open and token == self.transition and pose:
                    self.pet_pose = pose
                    if new == "deckBrowser":
                        self.send("restorePet", pose)
            mw.web.page().runJavaScript("window.baPet?.pose()", return_pet)
        self.pet_leaving = leaving
        self.pet_overlay = new == "review" and (self.pet_enabled(studying=True) or leaving)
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
            # Lay out the children while their parent is still hidden. Otherwise
            # WebEngine can briefly present the previous window size on first use.
            mw.toolbarWeb.setVisible(not self.hide_study_nav())
            mw.web.setVisible(True)
            mw.bottomWeb.setVisible(not self.pet_overlay)
            self.native_host.layout().activate()
            self.study_host.layout().activate()
            self.native_host.show()
            self.view.raise_()
            self.raise_voice()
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
        entering_review = mw.state == "review" and "paint" in self.pending_study

        def acknowledge(index=None):
            if self.paint_ack is not acknowledge or token != self.transition or not self.open:
                return
            pending.discard(index)
            if index is None or not pending:
                self.paint_ack = None
                if index is None or entering_review or (self.pending_study and self.pet_overlay):
                    reveal(token)
                    return
                # Chromium's frame callbacks precede Qt receiving the new
                # textures. Allow two display frames for the native repaint.
                for surface in surfaces:
                    surface.update()
                QTimer.singleShot(34, lambda: reveal(token))

        self.paint_ack = acknowledge
        for index, web in enumerate(surfaces):
            # A new canvas or separate answer bar can trail its DOM by one
            # composite. Wait for that frame instead of a fixed delay on entry.
            ack = f'pycmd("better-painted:{token}:{index}")'
            if (pet_handoff and web is mw.web) or (entering_review and not self.pet_overlay):
                ack = f"requestAnimationFrame(() => {ack})"
            if entering_review and web is mw.web:
                width, height = web.width() / web.zoomFactor(), web.height() / web.zoomFactor()
                web.eval(f"""(() => {{
                    let tries = 0;
                    const ready = () => {{
                        if ((Math.abs(innerWidth - {width}) <= 1 && Math.abs(innerHeight - {height}) <= 1) || ++tries >= 12)
                            requestAnimationFrame(() => {ack});
                        else
                            requestAnimationFrame(ready);
                    }};
                    requestAnimationFrame(ready);
                }})()""")
            else:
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
            # Keep rebuilding Recent and its artwork out of the first frames
            # of a moving pet. Returning to Decks always requests fresh data.
            if self.pet_overlay and self.shares_dashboard_pet("review"):
                QTimer.singleShot(300, lambda: self.refresh(review=True) if token == self.transition else None)
            else:
                self.refresh(review=True)

    def state(self, new, old):
        if new != "review" and old == "review" and self.lookup_panel:
            self.lookup_panel.dismiss(remember=False)
            self.lookup_panel.reset_page()
            if self.voice:
                self.voice.clear_browser_history()
        if not self.open:
            return
        if self.is_native():
            self.visible(False)
            self.toolbar()
            mw.toolbarWeb.adjustHeightToFit()
            mw.bottomWeb.adjustHeightToFit()
            if new == "deckBrowser":
                self.request_refresh()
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
        self.dashboard_finder = False
        if self.finding == active:
            return
        self.finding = active
        # The native bars are separate documents outside the dialog's backdrop.
        for bar in (mw.toolbarWeb, mw.bottomWeb):
            bar.eval(self.web_appearance() + """(() => {
                const shade = document.createElement("div");
                shade.id = "ba-finder-shade";
                shade.onclick = () => pycmd("better-dismiss-finder");
                document.body.append(shade);
            })()""" if active else "document.getElementById('ba-finder-shade')?.remove()")

    def select_finder_result(self, value):
        if not value:
            return
        if self.pending_page == "Settings":
            mw.web.eval('document.documentElement.removeAttribute("data-ba-settings"); window.baPet?.resumeScene({})')
            self.resume_study(self.transition)
        if value.startswith("tag:") and value[4:]:
            if self.is_native():
                search = mw.col.build_search_string(SearchNode(tag=value[4:]))
                self.native(dict(name="browser", search=search))
            else:
                self.go(value)
        elif value.isdecimal():
            self.go(("overview:" if self.prefs()["showDeckOverview"] else "deck:") + value)

    def find_deck(self):
        # Keep the reviewer alive until the user actually chooses a deck.
        token = self.transition

        def show(data):
            if not self.open or token != self.transition or not data or self.finding:
                return
            # Anki's native completion screen bypasses webview_will_set_content.
            if self.is_native() and mw.web.url().path() == "/congrats":
                mw.web.eval(self.web_appearance() + f"""if (!document.getElementById("ba-finder-style")) {{
                    const style = document.createElement("style");
                    style.id = "ba-finder-style";
                    style.textContent = {js(asset("finder.css"))};
                    document.head.append(style);
                }}""")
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
        if self.is_native():
            if target == "Decks":
                mw.moveToState("deckBrowser")
            elif target == "Add":
                mw.onAddCard()
            elif target == "Browse":
                mw.onBrowse()
            elif target == "Stats":
                mw.onStats()
            elif target == "Find":
                self.find_deck()
            elif target == "Settings":
                if self.pending_page == "Settings":
                    return
                self.transition += 1
                token = self.transition
                self.pending_page = "Settings"
                self.drop_cover()
                # Wake the hidden WebView so Chromium processes prepare() immediately;
                # #swiss[data-design="native"] > :not(dialog) keeps it completely transparent.
                self.view.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
                self.view.show()
                self.view.raise_()
                self.raise_voice()
                def prepare(snapshot):
                    if self.open and token == self.transition:
                        self.send("prepare", dict(target="Settings", token=token, petPreview=snapshot, studying=(mw.state == "review")))
                mw.web.page().runJavaScript("window.baPet?.previewState()", prepare)
            elif target.startswith("overview:"):
                did = target.split(":", 1)[1]
                if did.isdecimal():
                    self.open_native_overview(did)
            elif target.startswith("deck:"):
                did = target.split(":", 1)[1]
                self.study(did, lambda **kw: None)
            return
        if mw.state == "deckBrowser":
            self.send("navigate", target)
        elif (target in ("Decks", "Settings") or target.startswith("edit:")) and self.pending_page == target:
            return
        else:
            # A later click or state change invalidates the pending frame.
            if self.pending_page == "Settings":
                self.send("endOverlay", None)
            elif (self.pending_page or "").startswith("edit:"):
                self.study_edit = None
                self.send("endStudyEdit", None)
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
                        self.send("prepare", dict(target=target, token=token, petPreview=snapshot, studying=(mw.state == "review")))
                mw.web.page().runJavaScript("window.baPet?.previewState()", prepare)
            elif target.startswith("edit:") and mw.state == "review" and mw.reviewer.card:
                self.study_edit = {
                    "id": target.split(":", 1)[1],
                    "state": mw.reviewer.state,
                    "changed": False,
                }
                # Defer the live pet handoff until #studyEditor is mounted and fonts are ready.
                self.send("prepare", dict(target=target, token=token, studying=True))
            else:
                self.send("prepare", dict(target=target, token=token))

    def prepare_cached_decks(self, token):
        if self.open and token == self.transition and self.pending_page == "Decks":
            self.send("prepare", dict(target="Decks", token=token))

    def show_page(self, token):
        if not self.open or token != self.transition or self.pending_page is None:
            return
        target = self.pending_page
        if target == "Settings" and (self.is_native() or mw.state in ("review", "overview")):
            mw.web.eval('window.baPet?.suspend(); document.documentElement.setAttribute("data-ba-settings", "")')
            self.visible(True, settings=True)
            return
        if target.startswith("edit:") and mw.state == "review" and self.study_edit:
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

    def clear_notice(self):
        from PyQt6 import sip
        if self.notice is not None and not sip.isdeleted(self.notice):
            self.notice.hide()
            self.notice.deleteLater()
        self.notice = None

    def show_notice(self, text, window=mw):
        if not window.isVisible():
            return
        self.clear_notice()
        notice = self.notice = QLabel(window)
        notice.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        notice.setTextFormat(Qt.TextFormat.PlainText)
        notice.setText(text)
        background = "#40413e" if self.tone() == "dark" else "#20211f"
        foreground = "#f3f2ea"
        if self.conf.get("design") == "still":
            background, foreground = ("#dadada", "#181818") if self.tone() == "dark" else ("#171717", "#fafafa")
        elif self.is_native():
            background, foreground = ("#363636", "#fcfcfc") if self.tone() == "dark" else ("#202020", "#ffffff")
        notice.setStyleSheet(sizing.stylesheet(
            f"background: {background}; color: {foreground}; font-size: 14px; padding: 10px 16px;", self.ui_scale))
        notice.setMaximumWidth(int(window.width() * .9))
        notice.setWordWrap(True)
        notice.adjustSize()
        bottom = window.height() - round(21 * self.ui_scale)
        if window is mw and self.pages.currentWidget() is not self.view:
            if mw.bottomWeb.isVisible():
                bottom = mw.bottomWeb.mapTo(mw, QPoint()).y() - round(8 * self.ui_scale)
            elif self.pet_overlay:
                bottom -= round((104 if mw.state == "review" else 60) * self.ui_scale)
        notice.move((window.width() - notice.width()) // 2, max(0, bottom - notice.height()))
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
        if changes.mtime or changes.study_queues or changes.note:
            self.pending_native_overview = None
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
                self.last_snapshot = snapshot
                self.run = streak(snapshot["history"])
                self.send("update", snapshot)
                self.toolbar()
                if self.is_native():
                    self.push_native_deck(snapshot)
                elif returning or (self.cover is not None and mw.state == "deckBrowser"):
                    self.send("prepare", dict(target="Decks", token=transition))

        QueryOp(
            parent=mw, op=lambda col: db.snapshot(col, recent, pins=pins, show_xp=show_xp, cache=cache), success=success
        ).run_in_background()

    def study(self, did, reply, *, valid=lambda: True):
        token = self.transition
        if self.selecting_deck:
            return reply()
        self.selecting_deck = True

        def start(available):
            self.selecting_deck = False
            if not self.open or token != self.transition or not valid():
                if self.open and mw.state == "overview":
                    mw.overview.refresh_if_needed()
                return reply()
            mw.pm.profile["betterankiRecent"] = db.remember(
                mw.pm.profile.get("betterankiRecent", []), did
            )
            mw.pm.save()
            def enter():
                if not self.open or token != self.transition or not valid():
                    if self.open and mw.state == "overview":
                        mw.overview.refresh_if_needed()
                    return reply()
                if available:
                    mw.col.startTimebox()
                mw.moveToState("review" if available else "overview")
                if not available and mw.state == "overview":
                    self.finished_request = self.transition
                reply()
            if (available and self.conf.get("showPet") and self.conf.get("petPages", "study") == "other"
                    and (self.is_native() or mw.state == "overview")):
                def captured(scene):
                    if not self.open or token != self.transition or not valid():
                        if self.open and mw.state == "overview":
                            mw.overview.refresh_if_needed()
                        return reply()
                    self.pet_exit_scene = self.exit_scene(scene)
                    enter()
                mw.web.page().runJavaScript("window.baPet?.previewState()", captured)
                return
            enter()

        def fail(exc):
            self.selecting_deck = False
            if self.open and mw.state == "overview":
                mw.overview.refresh_if_needed()
            reply(error=str(exc))

        def select_and_check(col):
            if not valid():
                raise ValueError("Deck selection cancelled.")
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
            if not self.open or token != self.transition or not valid():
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
            if not self.is_native() and mw.state == "deckBrowser":
                self.visible(True)
                self.send("endOverlay", True)
                self.refresh()
                return
            self.visible(False, settings=True)
            self.send("endOverlay", False)
            mw.web.setFocus()

    def finish_study_edit(self, token):
        if not self.open or token != self.transition or not (self.pending_page or "").startswith("edit:"):
            return
        self.study_edit = None
        self.pending_page = None
        self.visible(False, settings=True)
        self.send("endStudyEdit", None)
        mw.web.setFocus()

    def resume_study_edit(self, token, changed, scene=None):
        if not self.open or token != self.transition or not (self.pending_page or "").startswith("edit:"):
            return
        info = self.study_edit
        did_change = bool(changed) or bool(info and info.get("changed"))
        if did_change and mw.state == "review" and info:
            try:
                card = mw.col.get_card(int(info["id"]))
            except Exception:
                card = None
            if card:
                mw.reviewer.card = card
                mw.reviewer.state = info["state"]
                mw.reviewer._redraw_current_card()
        payload = dict(scene) if isinstance(scene, dict) else {}
        payload.pop("height", None)
        payload.pop("edges", None)
        payload.pop("width", None)
        payload["fromEdit"] = True
        mw.web.eval(f'document.documentElement.removeAttribute("data-ba-settings"); window.baPet?.resumeScene({js(payload)});')
        if did_change or payload.get("pose") or payload.get("departures"):
            self.wait_for_paint((mw.web,), self.finish_study_edit, pet_handoff=bool(payload.get("pose") or payload.get("departures")))
        else:
            self.finish_study_edit(token)

    def command(self, cmd):
        nav_edit = f"better-edit-nav:{self.transition}:"
        if self.open and (self.pending_page or "").startswith("edit:") and cmd.startswith(nav_edit):
            dest = cmd[len(nav_edit):]
            if dest in ("Decks", "Add", "Browse", "Stats"):
                self.study_edit = None
                self.pending_page = None
                self.target = None
                mw.web.eval('document.documentElement.removeAttribute("data-ba-settings")')
                self.transition += 1
                token = self.transition
                self.pending_page = dest
                self.send("prepare", dict(target=dest, token=token))
            return
        resume_edit = f"better-edit-resume:{self.transition}:"
        if self.open and (self.pending_page or "").startswith("edit:") and cmd.startswith(resume_edit):
            rest = cmd[len(resume_edit):]
            changed_flag, _, raw_scene = rest.partition(":")
            try:
                scene = json.loads(raw_scene) if raw_scene else {}
            except ValueError:
                scene = {}
            if not isinstance(scene, dict):
                scene = {}
            self.resume_study_edit(self.transition, changed_flag == "1", scene)
            return
        resume = f"better-resume:{self.transition}:"
        if self.open and self.pending_page == "Settings" and cmd.startswith(resume):
            scene = json.loads(cmd[len(resume):])
            mw.web.eval(
                f"window.baPet?.resumeScene({js(scene)});"
                'document.documentElement.removeAttribute("data-ba-settings")'
            )
            if (not self.is_native() and mw.state in ("review", "overview")
                    and (scene.get("pose") or scene.get("departures"))):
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
                    is_edit = self.pending_page.startswith("edit:")
                    is_overlay = self.pending_page == "Settings" or is_edit
                    if is_edit:
                        # Keep animating the visible reviewer while the editor paints.
                        # show_page suspends it when the two views actually switch.
                        self.send("enterStudyEditPet", scene or {})
                    elif not is_overlay:
                        self.send("present", scene)
                    if self.is_native() and self.pending_page == "Settings":
                        # self.view is hidden in Native mode, so Chromium skips rAF until shown.
                        self.show_page(token)
                    else:
                        self.wait_for_paint((self.view,), self.show_page, pet_handoff=is_edit and bool((scene or {}).get("pose") or (scene or {}).get("departures")))

            if self.pending_page != "Settings" and (
                self.pending_page.startswith("edit:") or self.shares_dashboard_pet(mw.state)
            ):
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
            elif action == "toggleMCP":
                self.toggle_mcp()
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
            elif action == "reduceMotion":
                self.reduce_motion = bool(p["active"])
            elif action == "recording":
                self.recording = bool(p["active"])
            elif action == "finderSelect":
                self.select_finder_result(p["id"])
            elif action == "finderOpen":
                self.dashboard_finder = bool(p["open"])
            elif action == "dashboardPage":
                if p["page"] in ("Decks", "Deck", "Add", "Browse", "Stats") and self.voice:
                    self.voice.dashboard_page = p["page"]
                    self.voice.dashboard_deck = int(p["deck"]) if p["page"] == "Deck" else None
                    self.raise_voice()
            elif action == "settingsOpen":
                self.settings_open = bool(p["open"])
                if not self.settings_open and self.is_native() and not self.pending_page:
                    self.visible(False)
                    mw.web.setFocus()
            elif action == "keys":
                name, keys = p["name"], p["keys"]
                if name in KEYS or (name.startswith("deck:") and name[5:].isdigit()):
                    saved = mw.pm.profile.setdefault("betterankiKeys", {})
                    if keys is None:
                        saved.pop(name, None)
                    elif isinstance(keys, list) and len(keys) <= 2 and all(isinstance(k, str) for k in keys):
                        saved[name] = keys
                    mw.pm.save()
                    if mw.state == "review":
                        mw.bottomWeb.eval(f"window.baReviewKeys?.({js(self.bindings())})")
            elif action == "browseSections":
                raw = p.get("sections")
                if isinstance(raw, dict):
                    allowed = ("state", "decks", "checks", "flags", "today", "notetypes", "tags")
                    mw.pm.profile["betterankiBrowseSections"] = {
                        k: bool(raw[k]) for k in allowed if k in raw
                    }
                    mw.pm.save()
            elif action == "unpin":
                self.set_pin(p["id"], False)
            elif action == "pref":
                self.apply_pref(p["name"], p["value"])
            elif action == "voice":
                return self.voice.rpc(p, reply)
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
            elif action == "changeTag":
                def tag_changed(_):
                    self.dashboard_cache = db.DashboardCache()
                    self.refresh()
                    reply()

                CollectionOp(mw, lambda col: db.change_tag(col, p)).success(
                    tag_changed
                ).failure(fail).run_in_background(initiator=self)
                return
            elif action == "write":
                editing_study = self.study_edit

                def wrote(_):
                    if editing_study is not None and editing_study is self.study_edit:
                        editing_study["changed"] = True
                    reply()

                CollectionOp(mw, lambda col: db.write_note(col, p)).success(
                    wrote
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
        elif name == "editCurrent":
            if mw.state == "review" and mw.reviewer.card:
                mw.onEditCurrent()
        elif name == "options":
            rect = p.get("rect")
            if isinstance(rect, list) and len(rect) == 4 and all(isinstance(v, (int, float)) for v in rect):
                zoom = self.view.zoomFactor()
                tl = self.view.mapToGlobal(QPoint(round(rect[0] * zoom), round(rect[1] * zoom)))
                br = self.view.mapToGlobal(QPoint(round(rect[2] * zoom), round(rect[3] * zoom)))
                self.pending_deck_menu_rect = QRect(tl, br)
            try:
                mw.deckBrowser._showOptions(str(int(p["deck"])))
            finally:
                self.pending_deck_menu_rect = None
        elif name == "import":
            mw.onImport()

    def toolbar(self):
        if self.is_native():
            mw.toolbarWeb.eval(
                f"""(() => {{
                    const tray = document.querySelector(".ba-native-tray");
                    if (tray) tray.outerHTML = {js(native_ui.right_tray_html(self))};
                    if (typeof updateSyncColor === "function") updateSyncColor({self.sync_required});
                    const spinner = document.getElementById("sync-spinner");
                    if (spinner) spinner.classList.toggle("spin", {js(self.busy())});
                }})()"""
            )
            return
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
        cover = mw.state == "review" and not self.pending_study and self.study_host.isVisible()
        token = self.cover_bar() if cover else None
        self.pet_overlay = overlay
        if mw.state == "review":
            mw.bottomWeb.setVisible(not overlay)
            self.study_host.layout().activate()
            if not overlay:
                mw.web.eval("window.baHideReviewControls?.()")
                if token is not None:
                    self.bar_cover_pending = {"web", "bottom"}
                    mw.web.eval(f'requestAnimationFrame(() => requestAnimationFrame(() => pycmd("better-pet-bar-ready:{token}:web")))')
                    mw.bottomWeb.eval(f'requestAnimationFrame(() => requestAnimationFrame(() => pycmd("better-pet-bar-ready:{token}:bottom")))')

    def review_controls(self, payload):
        if mw.state != "review" or not self.pet_overlay or len(payload) > 8192:
            return
        try:
            controls = json.loads(payload)
        except ValueError:
            return
        if not isinstance(controls, dict) or not controls.get("actions"):
            return
        zoom = mw.web.zoomFactor()
        size = [mw.web.width() / zoom, mw.web.height() / zoom]
        ready_token = self.bar_cover_token if self.bar_cover is not None else None
        mw.web.eval(f"window.baReviewControls?.({js(controls)}, {js(size)}, {js(ready_token)})")
        if self.pending_pet_scene is not None:
            token = self.transition
            pending = self.pending_pet_scene

            def apply_review_scene(scene):
                if not self.open or token != self.transition or mw.state != "review":
                    return
                mw.web.eval(f"window.baPet?.resumeScene({js(scene or {})})")
                self.wait_for_paint((mw.web,), self.reveal_covered, pet_handoff=True)

            if not pending["waiters"]:
                self.when_pet_scene_ready(apply_review_scene)
        if "buttons" in self.pending_study:
            self.wait_for_bar(mw.web, "buttons")

    def overview_rendered(self, overview):
        # Anki's bottom bar calls show() during draw. Give the finished page
        # its final viewport before it lays out the message and pet.
        if self.open and mw.state == "overview":
            if self.is_native():
                if self._overview_preloaded:
                    self._overview_preloaded = False
                else:
                    self.push_native_overview()
                if self.pending_pet_scene and self.pending_pet_scene.get("reloading"):
                    return
                self.native_overview_footer()
            elif self.pet_overlay:
                mw.bottomWeb.setVisible(False)

    def native_overview_footer(self):
        # The regular overview and Anki's /congrats app share the same Qt footer.
        # The latter bypasses webview_will_set_content, so install the scene here.
        self.pet_overlay = self.pet_enabled(studying=False)
        if not self.pet_overlay:
            mw.web.eval("document.getElementById('ba-finished-actions')?.remove()")
            mw.bottomWeb.eval("document.getElementById('header').inert = false")
            mw.bottomWeb.show()
            if self.cover is not None:
                self.wait_for_paint((mw.web, mw.bottomWeb), self.reveal_covered)
            return
        sources = "\n".join(map(asset, (*PET_SCRIPTS, "native-overview-pet.js")))
        mw.web.eval(f"""if (window.baFinishedFooter) {{
            window.baReviewSettings?.({js(self.pet_prefs())});
        }} else (() => {{
            {self.web_appearance()}
            let prefs = {js(self.pet_prefs())};
            const suspended = {js(self.pending_pet_scene is not None)};
            const style = document.createElement("style");
            style.textContent = {js(asset("native-footer.css"))};
            document.head.append(style);
            {sources}
        }})();""")
        self.finished_controls()

    def finished_controls(self):
        # Keep the native commands and shortcuts, but draw the buttons in
        # the same document as the pet. Transparent Qt views can leave stale
        # text behind when Anki reuses the reviewer for an empty deck.
        token = self.transition

        def ready(buttons):
            if not self.open or token != self.transition or mw.state != "overview":
                return
            if not self.pet_overlay:
                return
            if buttons:
                # The hidden copy still handles explicit clicks forwarded
                # from the visible footer, but must never take key focus.
                mw.bottomWeb.eval("document.getElementById('header').inert = true")
                mw.bottomWeb.setVisible(False)
                # Measure the actual buttons before restoring the trajectory.
                # A floor pet can then collide on its first visible frame.
                def apply_footer(scene):
                    if not self.open or token != self.transition or mw.state != "overview" or not self.pet_overlay:
                        return
                    mw.web.eval(f"window.baFinishedFooter?.({js(buttons)}, {js(scene)})")
                    if not self.is_native() or self.cover is not None:
                        self.paint_study(self.reveal_covered)

                self.when_pet_scene_ready(apply_footer)
                return
            elif self.pet_overlay:
                self.pending_pet_scene = None
                self.set_pet_overlay(False)
                mw.bottomWeb.setVisible(True)
            if not self.is_native() or self.cover is not None:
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
        result = {key: prefs[key] for key in ("lang", "pet", "petSize", "showPet", "petPages", "petSpeech", "petSounds", "hideStudyNav", "design", "uiScale")}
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

    def clear_finished_script(self):
        creation_script(mw.web, "betteranki-finished")

    def prepare_finished_page(self, direct):
        # Style the native page during creation, before Anki's content can paint.
        self.pet_overlay = self.pet_enabled(studying=False)
        prefs = self.prefs()
        css = self.web_css("finished.css", "finished", prefs) + asset("finder.css")
        sources = "\n".join(map(asset, (*PET_SCRIPTS, "native-overview-pet.js")))
        suspended = js(self.pending_pet_scene is not None or bool(self.pending_study and self.pet_overlay))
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
                const prepare = () => {{
                    if (!document.querySelector(".congrats h1")) return;
                    observer.disconnect();
                    const back = document.getElementById("ba-decks") || document.createElement("button");
                    back.id = "ba-decks";
                    back.textContent = {js(self.decks_label())};
                    back.onclick = () => pycmd("better-decks");
                    if (!back.isConnected) document.body.append(back);
                    (() => {{
                        let prefs = {js(self.pet_prefs())};
                        const suspended = {suspended};
                        {sources}
                    }})();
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
            self.clear_finished_script()
            head = (f'<meta name="ba-finished"><style>{css}</style>'
                    f'<script>{self.web_appearance(prefs)}</script>')
            body += f'<button id="ba-decks">{escape(self.decks_label())}</button>'
            mw.web.stdHtml(body, js=[], context=mw.overview, head=head)
            # eval is queued until the native bridge accepts commands.
            mw.web.eval(setup)
            return True
        theme = self.early_style("ba-finished-style", css, prefs)
        creation_script(mw.web, "betteranki-finished", f'if (location.pathname === "/congrats") {{ {theme} {setup} }}')
        return False

    def decorate(self, content, context):
        if isinstance(context, (TopToolbar, DeckBrowserBottomBar, OverviewBottomBar, ReviewerBottomBar)):
            content.head += style("finder.css")
        if isinstance(context, TopToolbar):
            if self.is_native():
                content.head += '<style id="ba-native-toolbar-style">' + asset("native-pages.css") + "</style>"
                content.body += """<script>
                    const header = document.querySelector(".header");
                    if (header) new ResizeObserver(() => window.pycmd?.("better-nav:height")).observe(header);
                </script>"""
                return
            content.head += (
                style(*CSS, "still.css")
                + """<style>
            html,body{padding:0!important;margin:0!important;min-height:0!important;
              border:none!important;overflow:hidden;background:transparent!important}
            body>.header{display:none!important} #swiss{height:auto}
            #swiss button{border:0;background:transparent;padding:0;color:inherit}
            </style>"""
            )
            prefs = self.prefs()
            content.body += app_root(prefs, "div") + script(
                prefs,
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
        elif context is getattr(mw, "deckBrowser", None) and context is not None:
            if not self.is_native():
                return
            p = self.native_deck_prefs()
            links = [
                [tr.actions_shortcut_key(val=shortcut(key)) if key else "", command, label]
                for key, command, label in mw.deckBrowser.drawLinks
            ]
            init = {"prefs": p, "links": links}
            if self.last_snapshot is not None:
                init["data"] = native_ui.native_deck_data(self.last_snapshot)
            content.head += '<style id="ba-native-pages-style">' + asset("native-pages.css") + "</style>" + style("finder.css", "native-footer.css")
            startup = not bool(p.get("petPose")) and not self._native_deck_seen
            self._native_deck_seen = True
            content.body = (
                f"<script>{self.web_appearance()} document.body.classList.add('ba-native-deckbrowser');</script>"
                + content.body
                + f"<script>window.__baNativeInit = {js(init)};</script>"
                + script(
                    p,
                    ("art.js", "locales.js", "shared.js", "xp.js", *PET_SCRIPTS, "native-deck.js"),
                    f"window.baPet = studyPet(false, {{startup:{js(startup)}}}); window.baReviewSettings = next => {{ prefs = next; window.baPet.refresh(); }};",
                )
            )
        elif context is getattr(mw, "overview", None) and context is not None:
            if '<meta name="ba-finished">' in content.head:
                return
            if self.is_native():
                p = self.native_deck_prefs()
                init = {"prefs": p}
                did = str(mw.col.decks.get_current_id())
                if self.pending_native_overview and self.pending_native_overview.get("id") == did:
                    init["overview"] = self.pending_native_overview
                    self._overview_preloaded = True
                else:
                    self._overview_preloaded = False
                content.head += '<style id="ba-native-pages-style">' + asset("native-pages.css") + "</style>" + style("finder.css")
                content.body = (
                    f"<script>{self.web_appearance()} document.body.classList.add('ba-native-overview-page');</script>"
                    + content.body
                    + f"<script>window.__baNativeInit = {js(init)};</script>"
                    + script(
                        p,
                        ("art.js", "locales.js", "shared.js", "xp.js", "native-deck.js"),
                    )
                )
                return
            # Custom Study can replace /congrats with the normal overview
            # without a state change. That page uses Anki's own bottom bar.
            self.pet_overlay = False
            content.head += style("fonts.css", "finder.css")
            content.body += f'<script>window.addEventListener("load",()=>requestAnimationFrame(()=>pycmd("better-overview:{self.transition}")))</script>'
        elif isinstance(context, OverviewBottomBar):
            if self.is_native():
                return
            content.head += "<style>" + self.web_css("finished.css", "finished") + "</style>"
            content.head += f"<script>{self.web_appearance()}</script>"
        elif context is mw.reviewer or isinstance(context, ReviewerBottomBar):
            native_media = "not all" if self.is_native() else "all"
            content.head += (
                f'<style id="ba-review-style" media="{native_media}">'
                + self.web_css("review.css", "review")
                + "</style>"
                + '<style id="ba-native-pages-style">'
                + asset("native-pages.css")
                + "</style>"
            )
            content.head += f"<script>{self.web_appearance()}</script>"
            if context is mw.reviewer:
                content.head += style("finder.css")
                # A session can start without a pet and enable one on either side of a card.
                content.body += (
                    '<template id="ba-button-style">' + style("review-buttons.css") + "</template>"
                    + '<template id="ba-native-button-style">' + style("native-review-buttons.css") + "</template>"
                )
                pet = self.pet_prefs()
                if self.warming_reviewer or "card" in self.pending_study or self.pending_pet_scene is not None:
                    # The moving scene arrives only after the answer row is measured.
                    pet.pop("petPose", None)
                    pet["deferPet"] = pet["showPet"] and (pet["petPages"] == "all" or self.pet_leaving)
                content.body += script(pet, ("art.js", *PET_SCRIPTS, "review-counts.js", "review-pet.js"))
                label = self.decks_label()
                hidden_attr = " hidden" if self.is_native() else ""
                content.body = f"""<div id="ba-trail"{hidden_attr}><button onclick="pycmd('better-decks')">
                    <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m15 6-6 6 6 6"/></svg>{label}</button>
                    <div class="ba-path" tabindex="0" aria-describedby="ba-deck-tip"></div>
                    <div id="ba-deck-tip" role="tooltip"></div></div>""" + content.body
            else:
                content.head += f'<style id="ba-bottom-style" media="{native_media}">' + asset("review-buttons.css") + "</style>"
                # Sync status and dashboard history can change between deck
                # selection and review. Neither affects the answer controls.
                prefs = self.prefs()
                controls = {key: prefs[key] for key in (
                    "lang", "it", "mac", "keys", "showRemaining", "passFail", "showPet", "petPages",
                    "showEditButton", "showMoreButton"
                )}
                # Learn the source units from Anki's own UI language. A short
                # suffix like "g" means days in Italian and hours in Polish.
                controls["reviewUnits"] = {
                    unit: mw.col.format_timespan(seconds, anki.lang.FormatTimeSpan.ANSWER_BUTTONS)
                    for unit, seconds in (("second", 10), ("minute", 600), ("hour", 36000),
                                          ("day", 864000), ("month", 3888000), ("year", 63072000))
                }
                controls["reviewLanguage"] = anki.lang.current_lang[:2]
                content.body += script(controls, ("locales.js", "shared.js", "review-counts.js", "review.js"))

    def nav_command(self, handled, msg, context):
        if msg.startswith("better-dialog-painted:"):
            for dialog in mw.app.topLevelWidgets():
                if (web_dialog_route(dialog) and msg == f"better-dialog-painted:{id(dialog.web)}"
                        and not dialog.web.mask().isEmpty()):
                    # Chromium's frame callbacks precede Qt receiving the new
                    # texture. Allow two display frames before unmasking.
                    dialog.web.update()
                    schedule_clear_mask(dialog.web, 34)
                    break
            return True, None
        if (self.open and mw.state == "review" and (context is mw.reviewer or isinstance(context, ReviewerBottomBar))):
            if msg == "edit" and not self.is_native():
                if mw.reviewer.card:
                    self.go(f"edit:{mw.reviewer.card.id}")
                return True, None
            if msg == "more":
                self.open_more_menu()
                return True, None
            if msg.startswith("better-more:") and context is mw.reviewer:
                try:
                    box = json.loads(msg.removeprefix("better-more:"))
                except ValueError:
                    box = None
                if isinstance(box, list) and len(box) == 4 and all(isinstance(v, (int, float)) for v in box):
                    zoom = mw.web.zoomFactor()
                    tl = mw.web.mapToGlobal(QPoint(round(box[0] * zoom), round(box[1] * zoom)))
                    br = mw.web.mapToGlobal(QPoint(round(box[2] * zoom), round(box[3] * zoom)))
                    self.open_more_menu(QRect(tl, br))
                else:
                    self.open_more_menu()
                return True, None
        if self.open and isinstance(context, TopToolbar) and msg == "better-native:settings":
            self.go("Settings")
            return True, None
        if self.open and self.is_native() and context is mw.deckBrowser:
            if msg == "ba-native-open-stats":
                mw.onStats()
                return True, None
            if msg.startswith("ba-native-open:"):
                did = msg.removeprefix("ba-native-open:")
                if did.isdecimal():
                    if self.conf.get("showDeckOverview", True):
                        self.open_native_overview(did)
                    else:
                        self.study(did, lambda **kw: None)
                return True, None
            if msg.startswith("open:"):
                did = msg.removeprefix("open:")
                if did.isdecimal():
                    if self.conf.get("showDeckOverview", True):
                        self.open_native_overview(did)
                    else:
                        self.study(did, lambda **kw: None)
                    return True, None
        if self.open and self.is_native() and context in (mw.deckBrowser, mw.overview) and msg.startswith("ba-native:"):
            req = json.loads(msg[10:])
            req_id, action, p = req["id"], req["action"], req["params"]

            def reply(value=None, error=None):
                if self.open and context in (mw.deckBrowser, mw.overview):
                    mw.web.eval(f"window.baNativeResolve?.({js({'id': req_id, 'value': value, 'error': error})})")

            if action == "factShown":
                history = mw.pm.profile.get("betterankiFacts", [])
                key = p.get("id")
                if isinstance(key, str) and len(key) == 24:
                    mw.pm.profile["betterankiFacts"] = [*history[-49:], key]
                    mw.pm.save()
                reply()
            elif action == "fact" and self.prefs()["showFacts"]:
                from .facts import ranked_facts
                language, cache = self.prefs()["lang"], self.fact_cache

                def ranked(rows):
                    if self.open and cache is self.fact_cache:
                        mw.pm.profile["betterankiFactScores"] = cache["scores"]
                    reply(rows)

                QueryOp(parent=mw, op=lambda col: ranked_facts(col, language, cache),
                        success=ranked).failure(lambda exc: reply(error=str(exc))).run_in_background()
            elif action == "challenges":
                QueryOp(parent=mw, op=lambda col: challenge_history(col, p.get("before")),
                        success=reply).failure(lambda exc: reply(error=str(exc))).run_in_background()
            elif action == "overview":
                did = str(mw.col.decks.get_current_id())
                cache = self.dashboard_cache
                QueryOp(parent=mw, op=lambda col: db.deck_overview(col, did, cache),
                        success=reply).failure(lambda exc: reply(error=str(exc))).run_in_background()
            elif action == "deckData":
                recent = mw.pm.profile.get("betterankiRecent", [])
                pins = self.pins() if self.conf.get("showPinned") else []
                show_xp = self.conf.get("showXP") is True
                cache = self.dashboard_cache
                generation = self.generation

                def fetched(snapshot):
                    if self.open and generation == self.generation:
                        self.last_snapshot = snapshot
                        self.run = streak(snapshot["history"])
                        self.toolbar()
                        reply({"prefs": self.native_deck_prefs(), "data": native_ui.native_deck_data(snapshot)})

                QueryOp(
                    parent=mw,
                    op=lambda col: db.snapshot(col, recent, pins=pins, show_xp=show_xp, cache=cache),
                    success=fetched,
                ).failure(lambda exc: reply(error=str(exc))).run_in_background()
            else:
                reply(error=f"Unknown action: {action}")
            return True, None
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
        if self.open and context in (self, mw.reviewer, mw.overview, mw.deckBrowser) and msg.startswith("better-pet-sound:"):
            # Only the foreground view can trigger the shared audio player.
            source = self.view if context is self else self.native_host
            if self.pages.currentWidget() is source and self.conf.get("petSounds") and len(msg) < 70:
                self.send("petSound", msg.split(":")[1:])
            return True, None
        if self.open and (context is mw.reviewer or isinstance(context, ReviewerBottomBar)) and msg.startswith("better-pet-bar-ready:"):
            parts = msg.split(":")
            if len(parts) >= 2 and parts[1] == str(self.bar_cover_token):
                if len(parts) == 3:
                    self.bar_cover_pending.discard(parts[2])
                    if not self.bar_cover_pending:
                        self.drop_bar_cover()
                else:
                    self.drop_bar_cover()
            return True, None
        if self.open and context is mw.reviewer and msg.startswith("better-pet-bar:"):
            if self.pending_page != "Settings":
                return True, None
            payload = msg.removeprefix("better-pet-bar:")
            if len(payload) <= 2048:
                try:
                    bar = json.loads(payload)
                except ValueError:
                    bar = None
                if isinstance(bar, dict):
                    self.send("petButtons", bar)
            return True, None
        if self.open and context in (mw.reviewer, mw.overview, mw.deckBrowser) and msg.startswith("better-pet:"):
            value = msg.removeprefix("better-pet:")
            if value == "gone" and context is mw.deckBrowser and not self.pet_enabled(studying=False):
                mw.web.eval("const f = document.getElementById('ba-native-deck-footer'); if (f) f.hidden = true;")
                mw.bottomWeb.setVisible(True)
                mw.bottomWeb.adjustHeightToFit()
            elif value == "gone" and context is mw.overview and not self.pet_enabled(studying=False):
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
                context, (TopToolbar, DeckBrowserBottomBar, ReviewerBottomBar, OverviewBottomBar)):
            mw.web.eval("document.querySelector('#ba-finder button')?.click()")
            return True, None
        if self.finding and context in (mw.reviewer, mw.overview, mw.deckBrowser) and msg.startswith("better-found:"):
            self.set_finding(False)
            self.select_finder_result(msg.split(":", 1)[1])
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
        if context in (mw.reviewer, mw.overview) and msg == "better-settings":
            self.go("Settings")
            return True, None
        if isinstance(context, ReviewerBottomBar) and msg == "better-review-height":
            mw.bottomWeb.adjustHeightToFit()
            return True, None
        if isinstance(context, ReviewerBottomBar) and msg.startswith("better-controls:"):
            self.review_controls(msg.removeprefix("better-controls:"))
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

        leaving = bool(self.pending_study and mw.state == "review" and self.pet_overlay and self.pet_leaving)
        handoff = bool(self.pending_study and self.pet_overlay and (self.shares_dashboard_pet(mw.state) or leaving))

        def transfer(scene):
            if self.open and token == self.transition:
                if handoff:
                    payload = (self.exit_scene(scene) if leaving else scene) or {}
                    mw.web.eval(f"window.baPet?.resumeScene({js(payload)})")
                    if leaving:
                        self.pet_leaving = False
                        self.pet_exit_scene = None
                self.wait_for_paint(surfaces, reveal, pet_handoff=handoff and mw.state == "review")

        if handoff:
            if leaving and self.pet_exit_scene:
                scene, self.pet_exit_scene = self.pet_exit_scene, None
                self.pet_leaving = False
                mw.web.eval(f"window.baPet?.resumeScene({js(scene)})")
                self.wait_for_paint(surfaces, reveal, pet_handoff=True)
            else:
                self.view.page().runJavaScript("window.BA?.petScene()", transfer)
        else:
            transfer(None)

    def card_html(self, text, card, kind):
        if kind not in ("reviewQuestion", "reviewAnswer"):
            return text
        html = text + f"""<script>onUpdateHook.push(() => {{
            window.baStyleQuestion?.({js(kind == "reviewAnswer")});""" + r"""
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
            # Anki calls scrollIntoView after images load. Extend the divider's
            # scroll area to the document start instead of scrolling twice.
            html += """<script data-ba-answer>onUpdateHook.push(() => {
                const divider = document.querySelector("#qa #answer");
                if (!divider) return;
                divider.style.scrollMarginTop = "calc(infinity * 1px)";
                window.scrollTo({top: 0, behavior: "instant"});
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
        if (self.is_native() or not mw.col.conf["dueCounts"]) and getattr(mw.reviewer, "_v3", None):
            index, counts = mw.reviewer._v3.counts()
            mw.bottomWeb.eval(f"window.baCounts?.({js(counts)}, {index})")
        mw.bottomWeb.adjustHeightToFit()
        if self.pet_leaving and self.pet_exit_scene:
            scene, self.pet_exit_scene = self.pet_exit_scene, None
            self.pet_leaving = False
            mw.web.eval(f"window.baPet?.resumeScene({js(scene)})")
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
