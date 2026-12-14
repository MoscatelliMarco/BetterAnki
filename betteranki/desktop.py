import base64
from datetime import date, timedelta
from functools import cache
import json
from pathlib import Path
import sys
from urllib.parse import urlparse

import anki.lang
from anki.errors import Interrupted, SyncError, SyncErrorKind
import aqt
from aqt import gui_hooks, mw
from aqt.operations import CollectionOp, QueryOp
from aqt.operations.deck import add_deck, set_current_deck
from aqt.qt import (
    QEvent,
    QMessageBox,
    QIcon,
    QObject,
    QPainter,
    QPixmap,
    QShortcut,
    QTimer,
    Qt,
    QWidget,
    QVBoxLayout,
)
from aqt.addons import AddonsDialog
from aqt.preferences import Preferences
from aqt.progress import ProgressDialog
from aqt.reviewer import ReviewerBottomBar
from aqt.sync import full_sync, sync_login
from aqt.toolbar import TopToolbar
from aqt.utils import GetTextDialog, openLink, showText, tooltip, tr
from aqt.webview import AnkiWebView

from . import collection as db

WEB = Path(__file__).parent / "web"
CSS = ("fonts.css", "base.css", "swiss.css", "nav.css")
COMMON = ("art.js", "locales.js", "shared.js")
DEFAULTS = {
    "language": ("auto", "en", "it", "es", "fr", "pt", "de", "hu", "pl"),
    "theme": ("system", "dark", "light"),
    "icon": ("match", "light", "dark", "default"),
}


@cache
def asset(name):
    return (WEB / name).read_text(encoding="utf-8")


def style(*files):
    return "<style>" + "\n".join(map(asset, files)) + "</style>"


def js(obj):
    return json.dumps(obj, ensure_ascii=True).replace("<", "\\u003c")


def script(settings, files, extra=""):
    return (
        "<script>(()=>{let prefs="
        + js(settings)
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
        self.original = mw.app.windowIcon(), mw.windowIcon()
        self.conf = mw.addonManager.getConfig(__package__) or {}
        self.open = self.closing = False
        self.generation = self.run = 0
        self.target = "Decks"
        self.syncing = self.manual = False
        self.native_host = QWidget(mw)
        layout = QVBoxLayout(self.native_host)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        for web in (mw.toolbarWeb, mw.web, mw.bottomWeb):
            layout.addWidget(web)
        mw.mainLayout.addWidget(self.native_host, 1)
        self.view = AnkiWebView(mw)
        self.view.setVisible(False)
        self.view.page().javaScriptConfirm = self.confirm
        mw.mainLayout.addWidget(self.view, 1)
        self.refresh_timer = QTimer(self)
        self.refresh_timer.setSingleShot(True)
        self.refresh_timer.timeout.connect(self.refresh)
        self.shortcuts = [
            s
            for s in mw.findChildren(QShortcut)
            if s.key().toString().lower() in ("d", "s", "a", "b", "t", "y")
        ]
        self.disabled = []
        mw.app.installEventFilter(self)
        gui_hooks.profile_did_open.append(self.start)
        gui_hooks.profile_will_close.append(self.stop)
        gui_hooks.state_did_change.append(self.state)
        gui_hooks.webview_will_set_content.append(self.decorate)
        gui_hooks.webview_did_receive_js_message.append(self.nav_command)
        gui_hooks.reviewer_did_show_question.append(self.question)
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
        self.style_dialog(menu)

    def style_deck_options(self, dialog):
        css = asset("fonts.css") + asset("deck-options.css")
        dialog.web.eval(f"""
            (() => {{
                document.documentElement.dataset.ba = {js(self.tone())};
                const style = document.createElement("style");
                style.textContent = {js(css)};
                document.head.append(style);
            }})();
        """)

    def style_dialog(self, dialog):
        dark = self.tone() == "dark"
        colors = {
            "bg": ("#181917", "#fafaf7"),
            "fg": ("#d9dad2", "#191a18"),
            "panel": ("#20211f", "#ffffff"),
            "line": ("#454641", "#d9dad2"),
            "muted": ("#91938b", "#72746d"),
            "rule": ("#343632", "#d3d4ca"),
            "accent": ("#ff603d", "#dc491f"),
            "progress": ("#ff922e", "#ff741a"),
        }
        sheet = asset("dialogs.qss")
        for key, pair in colors.items():
            sheet = sheet.replace("@" + key, pair[0 if dark else 1])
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
        if event.type() == QEvent.Type.Show:
            # The legacy export module was removed in 26.9.5. Match both
            # dialogs without importing optional Anki modules at startup.
            is_export = type(obj).__name__ == "ExportDialog" and type(obj).__module__ in (
                "aqt.import_export.exporting",
                "aqt.exporting",
            )
            if is_export or isinstance(obj, (AddonsDialog, Preferences, ProgressDialog)):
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
        p["it"] = lang == "it"
        dark = mw.app.styleHints().colorScheme() == Qt.ColorScheme.Dark
        p["dark"] = dark if p["theme"] == "system" else p["theme"] == "dark"
        p["github"] = bool(self.github())
        p["icons"] = {
            key: "data:image/svg+xml;base64,"
            + base64.b64encode(asset(file).encode()).decode()
            for key, file in (("dark", "icon-dark.svg"), ("light", "icon.svg"))
        }
        return p

    def github(self):
        url = self.conf.get("github") or "https://github.com/MoscatelliMarco/BetterAnki"
        if (
            isinstance(url, str)
            and url.startswith("https://github.com/")
            and urlparse(url).path.strip("/")
        ):
            return url

    def appearance(self):
        p = self.prefs()
        if p["icon"] == "default":
            app, window = self.original
        else:
            dark = p["dark"] if p["icon"] == "match" else p["icon"] == "dark"
            source = QIcon(str(WEB / ("icon-dark.svg" if dark else "icon.svg")))
            app = window = QIcon()
            for size in (16, 32, 64, 128, 256, 512, 1024):
                if sys.platform == "darwin":
                    # Match the inset of the neighboring Dock tiles at every resolution.
                    canvas = QPixmap(size, size)
                    canvas.fill(Qt.GlobalColor.transparent)
                    inset = round(size * 0.095)
                    side = size - 2 * inset
                    painter = QPainter(canvas)
                    painter.drawPixmap(
                        inset, inset, side, side, source.pixmap(side, side)
                    )
                    painter.end()
                    app.addPixmap(canvas)
                else:
                    app.addPixmap(source.pixmap(size, size))
        mw.app.setWindowIcon(app)
        mw.setWindowIcon(window)
        self.send("settings", p)
        self.toolbar()
        if mw.state == "review":
            for web in (mw.web, mw.bottomWeb):
                web.eval(f"document.documentElement.dataset.ba='{self.tone()}'")

    def tone(self):
        return "dark" if self.prefs()["dark"] else "light"

    def system_changed(self, *_):
        if self.open and self.conf.get("theme", "system") == "system":
            self.appearance()

    def start(self):
        self.closing = False
        self.open = True
        self.target = "Decks"
        self.run = 0
        mw.web.setMinimumWidth(320)
        self.view.set_bridge_command(self.command, self)
        content = '<main id="swiss" class="app b"></main>' + script(
            self.prefs(),
            (*COMMON, "decks.js", "stats.js", "preview.js", "editor.js", "app.js"),
        )
        self.view.stdHtml(
            content,
            head=style(*CSS, "editor.css", "layout.css")
            + """<script>window.MathJax={startup:{typeset:false},
            tex:{packages:['base','ams','newcommand','noundefined','boldsymbol','mathtools']}}
            </script>""",
            js=["js/vendor/mathjax/tex-chtml-full.js"],
            context=self,
            default_css=False,
        )
        self.appearance()
        self.state(mw.state, "startup")

    def stop(self):
        self.closing = True
        self.open = False
        self.generation += 1
        self.refresh_timer.stop()
        # Leave the current frame in place while Anki runs its close sequence.

    def visible(self, on):
        self.native_host.setVisible(not on)
        self.view.setVisible(on)
        for web in (mw.toolbarWeb, mw.web, mw.bottomWeb):
            web.setVisible(not on)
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

    def deck_rendered(self, browser):
        # AnkiWebView.setHtml() explicitly calls show() after every redraw.
        if self.open and mw.state == "deckBrowser":
            browser.web.hide()
            mw.bottomWeb.hide()

    def state(self, new, old):
        if not self.open:
            return
        dashboard = mw.state == "deckBrowser"
        if new == "review" and self.view.isVisible():
            # Keep the dashboard covering native WebViews until the first question is loaded.
            self.toolbar()
            return
        self.visible(dashboard)
        if dashboard:
            self.send("navigate", self.target)
            self.target = "Decks"
            self.request_refresh()
        else:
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
        else:
            self.target = target
            mw.moveToState("deckBrowser")

    def send(self, method, value):
        if self.open:
            self.view.eval(f"window.BA?.{method}({js(value)})")

    def message(self, key):
        if mw.state == "deckBrowser":
            self.view.eval(f"window.BA?.message({js(key)})")
        else:
            tooltip(key, parent=mw)

    def changed(self, changes, initiator):
        if changes.mtime or changes.study_queues or changes.deck or changes.note:
            self.request_refresh()

    def request_refresh(self):
        if self.open and mw.state == "deckBrowser":
            self.refresh_timer.start(70)

    def refresh(self):
        if not self.open or self.syncing or mw.state != "deckBrowser":
            return
        recent = mw.pm.profile.get("betterankiRecent", [])
        generation = self.generation

        def success(snapshot):
            if self.open and generation == self.generation:
                self.run = streak(snapshot["history"])
                self.send("update", snapshot)
                self.toolbar()

        QueryOp(
            parent=mw, op=lambda col: db.snapshot(col, recent), success=success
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

        set_current_deck(parent=mw, deck_id=int(did)).success(selected).failure(
            lambda exc: reply(error=str(exc))
        ).run_in_background()

    def command(self, cmd):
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
            elif action == "pref":
                if p["value"] in DEFAULTS[p["name"]]:
                    self.conf[p["name"]] = p["value"]
                    mw.addonManager.writeConfig(__package__, self.conf)
                    self.appearance()
            elif self.syncing:
                return reply(error="busy")
            elif action == "native":
                self.native(p)
            elif action == "study":
                return self.study(p["id"], reply)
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
                    "preview": lambda col: db.preview(col, p["value"]),
                    "browse": lambda col: db.browse(col, p),
                    "editor": lambda col: db.editor(col, p["id"]),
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
            openLink(self.github())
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
                new ResizeObserver(()=>pycmd('better-nav:height')).observe($('#swiss'))
                """,
            )
        elif context is mw.reviewer or isinstance(context, ReviewerBottomBar):
            content.head += style("fonts.css", "review.css")
            content.head += (
                f"<script>document.documentElement.dataset.ba='{self.tone()}'</script>"
            )
            if context is mw.reviewer:
                label = {
                    "it": "Mazzi",
                    "es": "Mazos",
                    "fr": "Paquets",
                    "pt": "Baralhos",
                    "de": "Stapel",
                    "hu": "Paklik",
                    "pl": "Talie",
                }.get(self.prefs()["lang"], "Decks")
                content.body = f"""<div id="ba-trail"><button onclick="pycmd('better-decks')">
                    ← &nbsp;{label}</button><span></span></div>""" + content.body
                # Preserve Anki's attributes, including dir="auto" on newer builds.
                content.body += """<script>(() => {
                    const qa = document.getElementById("qa");
                    if (!qa) return;
                    const study = document.createElement("main");
                    study.className = "ba-study";
                    qa.before(study);
                    study.append(qa);
                })()</script>"""
            else:
                content.body += script(
                    self.prefs(), ("locales.js", "shared.js", "review.js")
                )

    def nav_command(self, handled, msg, context):
        if isinstance(context, TopToolbar) and msg.startswith("better-nav:"):
            target = msg.split(":")[1]
            if target == "height":
                mw.toolbarWeb.adjustHeightToFit()
            elif target in ("Decks", "Add", "Browse", "Stats", "Sync", "Settings"):
                self.go(target)
            return True, None
        if context is mw.reviewer and msg == "better-decks":
            self.go("Decks")
            return True, None
        return handled

    def card_html(self, text, card, kind):
        if kind not in ("reviewQuestion", "reviewAnswer"):
            return text
        # Apply the design typography to plain Basic templates only. Keep
        # custom layouts, cloze markup, type-in inputs and scripts untouched.
        template = card.template()
        if (
            template["afmt"].count("{{FrontSide}}") != 1
            or "<hr id=answer>" not in template["afmt"]
            or not template["qfmt"].strip().startswith("{{")
            or template["qfmt"].count("{{") != 1
            or "<script" in text.lower()
        ):
            return text
        front, sep, back = text.partition("<hr id=answer>")
        if kind == "reviewAnswer" and not sep:
            return text
        question = f'<div class="ba-front">{front}</div>'
        return question + (f'{sep}<div class="ba-back">{back}</div>' if sep else "")

    def question(self, card):
        path = mw.col.decks.name(card.odid or card.did).split("::")
        label = path[0] if len(path) == 1 else path[0] + "  ·  " + path[-1]

        def reveal(_):
            if self.open and mw.state == "review" and self.view.isVisible():
                self.visible(False)
                mw.toolbarWeb.adjustHeightToFit()
                mw.web.setFocus()

        mw.web.evalWithCallback(
            f"document.querySelector('#ba-trail span').textContent={js(label)}", reveal
        )
        mw.bottomWeb.adjustHeightToFit()

    def busy(self):
        return self.syncing or mw.media_syncer.is_syncing()

    def indicator(self):
        if self.open:
            self.send("sync", self.busy())
            self.toolbar()

    def sync_status(self, active):
        self.syncing = active
        self.indicator()
        if not active:
            self.request_refresh()

    def sync(self):
        if self.syncing:
            if self.manual:
                from aqt.utils import askUser

                if askUser(
                    {
                        "it": "Annullare la sincronizzazione?",
                        "es": "¿Cancelar la sincronización?",
                        "fr": "Annuler la synchronisation ?",
                        "de": "Abgleich abbrechen?",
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
        if mw.state != "deckBrowser":
            mw.moveToState("deckBrowser")
        self.manual = True
        self.menu_enabled = mw.menuBar().isEnabled()
        mw.menuBar().setEnabled(False)
        gui_hooks.sync_will_start()
        media = mw.pm.media_syncing_enabled()
        mw.taskman.run_in_background(
            lambda: mw.col.sync_collection(auth, media), self.synced
        )

    def synced(self, future):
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
                full_sync(mw, out, self.finish_sync)
                return
            mw.media_syncer.start_monitoring()
            self.message("Sync complete")
        except Exception as exc:
            if isinstance(exc, SyncError) and exc.kind is SyncErrorKind.AUTH:
                mw.pm.clear_sync_auth()
            if not isinstance(exc, Interrupted):
                self.send("syncError", str(exc))
        self.finish_sync()

    def finish_sync(self):
        self.manual = False
        mw.menuBar().setEnabled(self.menu_enabled)
        mw.col.models._clear_cache()
        gui_hooks.sync_did_finish()
        mw.reset()
        mw._refresh_after_sync()
