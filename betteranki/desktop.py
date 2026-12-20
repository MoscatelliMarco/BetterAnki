import base64
from datetime import date, timedelta
from functools import cache
import json
from pathlib import Path
import sys
from urllib.parse import urlparse

import anki.lang
from anki.decks import DeckCollapseScope
from anki.errors import Interrupted, SyncError, SyncErrorKind
import aqt
from aqt import gui_hooks, mw
from aqt.operations import CollectionOp, QueryOp
from aqt.operations.deck import add_deck, set_current_deck, set_deck_collapsed
from aqt.qt import (
    QCursor,
    QEvent,
    QGraphicsOpacityEffect,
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
from aqt.customstudy import CustomStudy
from aqt import sync as native_sync
from aqt.addons import AddonsDialog
from aqt.overview import OverviewBottomBar
from aqt.preferences import Preferences
from aqt.progress import ProgressDialog
from aqt.reviewer import ReviewerBottomBar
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
        self.conf = mw.addonManager.getConfig(__package__) or {}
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
        study = QVBoxLayout(self.study_host)
        study.setContentsMargins(0, 0, 0, 0)
        study.setSpacing(0)
        study.addWidget(mw.web, 1)
        study.addWidget(mw.bottomWeb)
        # Keep both pages at full size while the reviewer paints behind Decks.
        self.pages = QStackedLayout()
        self.pages.setStackingMode(QStackedLayout.StackingMode.StackAll)
        mw.mainLayout.addLayout(self.pages, 1)
        self.pages.addWidget(self.native_host)
        self.view = AnkiWebView(mw)
        self.view.setVisible(False)
        self.view.page().javaScriptConfirm = self.confirm
        self.pages.addWidget(self.view)
        show_finished = mw.overview._show_finished_screen

        def show_styled_finished():
            previous = mw.web.url()
            if self.open and mw.state == "overview" and self.pending_page is None:
                # Collection operations can reload /congrats without changing state.
                self.transition += 1
                if self.cover is None:
                    self.cover_frame()
                else:
                    self.arm_cover_timeout()
                self.prepare_finished_page()
            show_finished()
            if self.open and previous.path() == "/congrats" and previous == mw.web.url():
                # With the same #night fragment Chromium can skip navigation
                # entirely. Anki has already queued its new-document callbacks.
                mw.web.reload()

        mw.overview._show_finished_screen = show_styled_finished
        self.transition = 0
        self.pending_review = set()
        self.loading_deck_views = set()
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
        gui_hooks.webview_will_show_context_menu.append(self.lookup_menu)
        gui_hooks.card_will_show.append(self.card_html)
        gui_hooks.deck_browser_did_render.append(self.deck_rendered)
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
        # Never leave the dashboard compositor visible behind a live divider drag.
        self.view.hide()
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
        # Qt maps Command to Control on macOS, matching portable sequences on Windows.
        key = QKeySequence(event.keyCombination()).toString()
        key = key.replace("Num+", "").replace("Return", "Enter").replace("PgDown", "PageDown").replace("PgUp", "PageUp")
        if key in ("Backtab", "Shift+Backtab"):
            key = "Shift+Tab"
        bindings = self.bindings()
        if mw.state == "deckBrowser":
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
            self.go("Find")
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
        if mw.state == "review":
            review_color = PALETTES[p["accent"]]["review"][p["dark"]]
            for web in (mw.web, mw.bottomWeb):
                web.eval(f"""
                    document.documentElement.dataset.ba = {js(self.tone())};
                    document.documentElement.style.setProperty("--ba-accent", {js(review_color)});
                """)
            mw.bottomWeb.eval(
                f"document.body.dataset.remaining = {js(p['showRemaining'])};"
                f"window.baPassFail?.({js(p['passFail'])})"
            )

    def tone(self):
        return "dark" if self.prefs()["dark"] else "light"

    def system_changed(self, *_):
        if self.open and self.conf.get("theme", "system") == "system":
            self.appearance()

    def start(self):
        self.closing = False
        self.audit_cache = {}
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
            (*COMMON, "xp.js", "decks.js", "stats.js", "preview.js", "editor.js", "preferences.js", "app.js"),
        )
        self.view.stdHtml(
            content,
            head=style(*CSS, "editor.css", "layout.css", "xp.css")
            + """<script>window.MathJax={startup:{typeset:false},
            tex:{packages:['base','ams','newcommand','noundefined','boldsymbol','mathtools']}}
            </script>""",
            js=["js/vendor/mathjax/tex-chtml-full.js"],
            context=self,
            default_css=False,
        )
        self.appearance()
        self.state(mw.state, "startup")
        mw.toolbar.update_sync_status()
        self.configure_sync_timer()

    def close_lookup(self):
        if self.lookup_panel:
            self.lookup_panel.dismiss()
            self.lookup_panel.deleteLater()
            self.lookup_profile.deleteLater()
            self.lookup_panel = self.lookup_profile = None

    def stop(self):
        self.close_lookup()
        self.mcp.stop()
        self.drop_cover()
        self.closing = True
        self.open = False
        self.generation += 1
        self.refresh_timer.stop()
        self.sync_timer.stop()
        # Leave the current frame in place while Anki runs its close sequence.

    def visible(self, on):
        page = self.view if on else self.native_host
        page.show()
        self.pages.setCurrentWidget(page)
        # Keep the dashboard laid out and painting behind the reviewer.
        if on:
            self.native_host.hide()
        elif not self.open:
            self.view.hide()
        mw.toolbarWeb.setVisible(not on and not self.hide_study_nav())
        mw.web.setVisible(not on)
        mw.bottomWeb.setVisible(not on)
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

    def reveal_covered(self, token):
        if token == self.transition:
            self.drop_cover()

    def before_state(self, new, old):
        if not self.open:
            return
        self.transition += 1
        self.pending_page = None
        self.pending_review.clear()
        self.drop_cover()
        if new == "overview" or (new == "deckBrowser" and old in ("review", "overview")
                                  and self.pages.currentWidget() is self.native_host):
            self.cover_frame()
        if new == "deckBrowser":
            self.visible(True)
        elif new == "review" and self.pages.currentWidget() is self.view:
            self.pending_review.update(("card", "buttons"))
            if not self.hide_study_nav():
                self.pending_review.add("toolbar")
            # Never expose the previous native deck browser while Anki reuses
            # its WebView for the first question.
            self.native_host.stackUnder(self.view)
            mw.toolbarWeb.setVisible(not self.hide_study_nav())
            mw.web.setVisible(True)
            mw.bottomWeb.setVisible(True)
            token = self.transition
            # A broken template or a suspended WebEngine must not trap the user.
            QTimer.singleShot(3000, lambda: self.reveal_review(token) if "paint" not in self.pending_review else None)

    def wait_for_paint(self, surfaces, reveal):
        # A browser acknowledgement precedes the Qt frame. Check each covered
        # surface, then wait for the markers to disappear before switching.
        token = self.transition
        for web in surfaces:
            web.eval("""(() => {
                const mark = document.createElement("div");
                mark.id = "ba-paint-check";
                mark.style.cssText = "position:fixed;top:0;left:0;width:5px;height:5px;" +
                    "background:#19d7af;z-index:2147483647;pointer-events:none";
                document.documentElement.append(mark);
                // A modal backdrop dims even the highest document z-index.
                if (document.querySelector("dialog[open]")) {
                    mark.popover = "manual";
                    mark.style.cssText += ";margin:0;padding:0;border:0";
                    mark.showPopover();
                }
                setTimeout(() => mark.remove(), 1000);
            })()""")

        def has_mark(web):
            image = web.grab(QRect(0, 0, 3, 3)).toImage()
            if image.isNull():
                return False
            pixel = image.pixelColor(1, 1)
            return pixel.red() < 65 and pixel.green() > 180 and pixel.blue() > 135

        def check(expect_mark, remaining=40):
            if not self.open or token != self.transition:
                return
            # Bound the wait on platforms that cannot read WebEngine pixels.
            if remaining and not all(has_mark(web) == expect_mark for web in surfaces):
                QTimer.singleShot(12, lambda: check(expect_mark, remaining - 1))
            elif expect_mark:
                for web in surfaces:
                    web.eval('document.getElementById("ba-paint-check")?.remove()')
                QTimer.singleShot(12, lambda: check(False))
            else:
                reveal(token)

        QTimer.singleShot(12, lambda: check(True))

    def reveal_review(self, token):
        if self.open and mw.state == "review" and token == self.transition and self.pending_review:
            self.pending_review.clear()
            self.visible(False)
            mw.web.setFocus()
            # Prepare Recent (including artwork) only once the reviewer covers it.
            self.send("reviewStarted", None)
            self.refresh(review=True)

    def state(self, new, old):
        if new != "review" and self.lookup_panel and not self.lookup_panel.isHidden():
            self.lookup_panel.dismiss()
        if not self.open:
            return
        dashboard = mw.state == "deckBrowser"
        if self.pending_review:
            if "toolbar" in self.pending_review:
                self.toolbar()
                mw.toolbarWeb.adjustHeightToFit()
                self.wait_for_bar(mw.toolbarWeb, "toolbar")
            return
        if dashboard:
            self.visible(True)
            if self.target is not None:
                self.send("navigate", self.target)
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

    def go(self, target):
        if not self.open:
            return
        if target == "Sync":
            return self.sync()
        if mw.state == "deckBrowser":
            self.send("navigate", target)
        elif target == "Decks" and self.pending_page is None:
            mw.moveToState("deckBrowser")
        else:
            # A later click or state change invalidates the pending frame.
            self.transition += 1
            token = self.transition
            self.pending_page = target
            # A hidden WebEngine page cannot acknowledge animation frames.
            if self.view.isHidden():
                self.view.stackUnder(self.native_host)
                self.view.show()
            self.send("prepare", dict(target=target, token=token))

    def show_page(self, token):
        if not self.open or token != self.transition or self.pending_page is None:
            return
        target = self.pending_page
        self.target = None
        self.visible(True)
        mw.moveToState("deckBrowser")
        if target.startswith("deck:"):
            self.send("studyDeck", target[5:])
        elif target == "Find":
            self.send("navigate", "Find")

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
            self.send("invalidateBrowse", None)
            self.request_refresh()

    def request_refresh(self):
        if self.open and mw.state == "deckBrowser":
            self.refresh_timer.start(70)

    def refresh(self, *, review=False):
        if not self.open or self.syncing or mw.state != ("review" if review else "deckBrowser"):
            return
        recent = mw.pm.profile.get("betterankiRecent", [])
        pins = self.pins() if self.conf.get("showPinned") else []
        show_xp = self.conf.get("showXP") is True
        generation = self.generation
        transition = self.transition

        def success(snapshot):
            if self.open and generation == self.generation and transition == self.transition:
                self.run = streak(snapshot["history"])
                self.send("update", snapshot)
                self.toolbar()
                if self.cover is not None and mw.state == "deckBrowser":
                    self.send("prepare", dict(target="Decks", token=transition))

        QueryOp(
            parent=mw, op=lambda col: db.snapshot(col, recent, pins=pins, show_xp=show_xp), success=success
        ).run_in_background()

    def study(self, did, reply):
        def selected(_):
            mw.pm.profile["betterankiRecent"] = db.remember(
                mw.pm.profile.get("betterankiRecent", []), did
            )
            mw.pm.save()
            mw.col.startTimebox()
            mw.moveToState("review")
            reply()

        token = self.transition

        def select(remaining=60):
            if not self.open or token != self.transition:
                return reply()
            if self.loading_deck_views and remaining:
                QTimer.singleShot(10, lambda: select(remaining - 1))
                return
            set_current_deck(parent=mw, deck_id=int(did)).success(selected).failure(
                lambda exc: reply(error=str(exc))
            ).run_in_background()

        select()

    def command(self, cmd):
        if self.cover is not None and mw.state == "deckBrowser" and cmd == f"better-page:{self.transition}":
            self.wait_for_paint((self.view,), self.reveal_covered)
            return
        if self.pending_page and cmd == f"better-page:{self.transition}":
            self.wait_for_paint((self.view,), self.show_page)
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
                op = {
                    "challenges": lambda col: challenge_history(col, p.get("before")),
                    "preview": lambda col: db.preview(col, p["value"]),
                    "browse": lambda col: db.browse(col, p, self.audit_cache),
                    "editor": lambda col: db.editor(col, p["id"]),
                    "deckOverview": lambda col: db.deck_overview(col, p["deck"]),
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

    def prepare_finished_page(self):
        # Style the native page during creation, before Anki's content can paint.
        scripts = mw.web.page().scripts()
        for previous in scripts.find("betteranki-finished"):
            scripts.remove(previous)
        finished = QWebEngineScript()
        finished.setName("betteranki-finished")
        finished.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        finished.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        css = self.web_css("finished.css", "finished")
        finished.setSourceCode(f"""
            (() => {{
                if (location.pathname !== "/congrats") return;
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
                    back.onclick = () => pycmd("decks");
                    document.body.append(back);
                    document.fonts.ready.then(() => requestAnimationFrame(() =>
                        requestAnimationFrame(() => pycmd("better-overview:{self.transition}"))));
                }};
                const observer = new MutationObserver(prepare);
                observer.observe(document, {{childList: true, subtree: true}});
                prepare();
            }})();
        """)
        scripts.insert(finished)

    def decorate(self, content, context):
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
                content.body += """<script>
                (() => {
                let pending;
                const cancel = () => clearTimeout(pending);
                for (const event of ["pointerdown", "keydown", "scroll", "contextmenu", "blur"])
                  window.addEventListener(event, cancel, true);
                document.addEventListener("mouseup", e => {
                  if (!e.isTrusted || e.button !== 0 || e.target.isContentEditable ||
                      e.target.closest("#ba-trail,button,a,input,textarea,select,[role=button],.replay-button")) return;
                  const text = getSelection().toString().trim();
                  if (e.detail !== 2 && !text) return;
                  pending = setTimeout(() => {
                    if (text === getSelection().toString().trim() && e.target.isConnected)
                      pycmd("better-lookup-menu");
                  }, 350);
                });
                })();
                </script>"""
                label = self.decks_label()
                content.body = f"""<div id="ba-trail"><button onclick="pycmd('better-decks')">
                    <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m15 6-6 6 6 6"/></svg>{label}</button>
                    <div class="ba-path" tabindex="0" aria-describedby="ba-deck-tip"></div>
                    <div id="ba-deck-tip" role="tooltip"></div></div>""" + content.body
            else:
                content.body += script(
                    self.prefs(), ("locales.js", "shared.js", "review.js")
                )

    def nav_command(self, handled, msg, context):
        if context is mw.overview and msg == f"better-overview:{self.transition}" and self.cover is not None:
            self.wait_for_paint((mw.web, mw.bottomWeb), self.reveal_covered)
            return True, None
        if isinstance(context, TopToolbar) and msg.startswith("better-nav:"):
            target = msg.split(":")[1]
            if target == "height":
                mw.toolbarWeb.adjustHeightToFit()
            elif target in ("Decks", "Add", "Browse", "Stats", "Sync", "Settings"):
                self.go(target)
            return True, None
        if context is mw.reviewer and msg == f"better-document:{self.transition}":
            if self.pending_review:
                self.native_host.show()
            return True, None
        if msg.startswith("better-ready:") and (
            context is mw.reviewer or isinstance(context, (ReviewerBottomBar, TopToolbar))
        ):
            token, _, part = msg.removeprefix("better-ready:").partition(":")
            if token == str(self.transition) and part in self.pending_review:
                if len(self.pending_review) == 1:
                    self.pending_review = {"paint"}
                    surfaces = [mw.web, mw.bottomWeb]
                    if not self.hide_study_nav():
                        surfaces.append(mw.toolbarWeb)
                    self.wait_for_paint(surfaces, self.reveal_review)
                else:
                    self.pending_review.remove(part)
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
        if context is mw.reviewer and msg == "better-decks":
            self.go("Decks")
            return True, None
        return handled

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
        first = kind == "reviewQuestion" and bool(self.pending_review)
        if first or r"\(" in text or r"\[" in text:
            # Anki runs onShownHook after MathJax creates the glyphs. Force
            # layout before reading fonts.ready so their fonts are requested.
            ready = ""
            if first:
                ready = f"""requestAnimationFrame(() => requestAnimationFrame(() =>
                    pycmd("better-ready:{self.transition}:card")));"""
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
        if self.pending_review:
            # Anki queues eval until the new reviewer document is loaded.
            # Only then allow it to paint underneath the dashboard.
            mw.web.eval(f'pycmd("better-document:{self.transition}")')
            self.wait_for_bar(mw.bottomWeb, "buttons")

    def wait_for_bar(self, web, part):
        web.eval(f"""
            void document.body.offsetHeight;
            document.fonts.ready.then(() => requestAnimationFrame(() =>
                requestAnimationFrame(() => pycmd("better-ready:{self.transition}:{part}"))));
        """)

    def busy(self):
        return self.syncing or mw.media_syncer.is_syncing()

    def indicator(self):
        if self.open:
            self.send("sync", self.busy())
            self.toolbar()

    def sync_status(self, active):
        self.syncing = active
        self.fact_cache = {}
        self.audit_cache = {}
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
        if (not self.open or not mw.col or self.busy() or self.pending_review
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
