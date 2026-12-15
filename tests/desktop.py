"""Off-screen integration smoke test, only using a fresh temporary profile."""

import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = "--disable-gpu"
os.environ["ANKI_SOFTWAREOPENGL"] = "1"
from anki.collection import Collection
import anki.lang
import aqt
from aqt.profiles import ProfileManager
from aqt.addons import AddonManager, InstallOk
from aqt.webview import AnkiWebPage

tmp = tempfile.TemporaryDirectory()
root = Path(tmp.name)
src = Path(__file__).resolve().parents[1]
print("Testing in", root)
anki.lang.set_lang("en_US")
pm = ProfileManager(root)
pm.setupMeta()
pm.setLang("en_US")
pm.create("Test")
pm.load("Test")
pm.meta.update(firstRun=False, updates=False, check_for_updates=False)
pm.profile.update(autoSync=False)
pm.save()
pm.db.close()
load_addons = AddonManager.loadAddons


def install(manager):
    assert Path(manager.addonsFolder()).resolve().is_relative_to(root.resolve())
    result = manager.install(str(src / "dist" / "BetterAnki.ankiaddon"))
    assert isinstance(result, InstallOk) and result.compatible, result
    print("Package installed", result)
    load_addons(manager)


AddonManager.loadAddons = install
(root / "Test").mkdir(exist_ok=True)
col = Collection(str(root / "Test" / "collection.anki2"))
for path in [
    "Knowledge Base::SWE::Python",
    "Knowledge Base::SWE::Databases",
    "Knowledge Base::Linear Algebra",
    "Knowledge Base::Economics",
    "Languages::Italian",
    "Languages::Portuguese",
]:
    did = col.decks.id(path)
    for i in range(3):
        note = col.new_note(col.models.current())
        note.fields[:2] = [
            "What does a stack return first? " + str(i),
            "The last item added.",
        ]
        col.add_note(note, did)
endpoint = None
if port := os.environ.get("BA_TEST_PORT"):
    endpoint = f"http://127.0.0.1:{int(port)}/"
    auth = col.sync_login("tester", os.environ["BA_TEST_LOGIN"], endpoint)
    auth.endpoint = endpoint
    col.close_for_full_sync()
    col.full_upload_or_download(auth=auth, server_usn=None, upload=True)
    col.reopen(after_full_sync=True)
    print("Synthetic collection uploaded to disposable server")
col.close()
aqt.AnkiApp.secondInstance = lambda self: False
AnkiWebPage.javaScriptConsoleMessage = lambda self, level, msg, line, source: print(
    "JS", msg[:400], line
)
from aqt import main  # noqa: E402

main.AnkiQt.maybe_check_for_addon_updates = lambda *a: None
main.AnkiQt.setup_sound = lambda self: None
main.AnkiQt.cleanup_sound = lambda self: None
app = aqt._run(["anki", "-b", str(root), "-p", "Test", "-l", "en_US"], exec=False)
mw = aqt.mw


def pump(ms):
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.005)


def js(expr, web=None):
    out = []
    (web or view).page().runJavaScript(expr, out.append)
    for _ in range(150):
        if out:
            return out[0]
        pump(10)
    raise RuntimeError(expr)


def click(sel, web=None, wait=250):
    assert js(
        f"""(()=>{{const b=document.querySelector('{sel}');if(!b)return false;b.click();return true}})()""",
        web,
    ), sel
    pump(wait)


def shot(name):
    if folder := os.environ.get("BETTERANKI_SHOTS"):
        mw.grab().save(str(Path(folder) / (name + ".png")))


def check():
    global view
    pump(1500)
    print(
        "Anki",
        mw.state,
        "addon",
        sys.modules.get("betteranki"),
        [w.windowTitle() for w in app.topLevelWidgets() if w.isVisible()],
    )
    addon = sys.modules["betteranki"].addon
    view = addon.view
    mw.resize(1280, 860)
    pump(600)
    assert js("document.querySelectorAll('.row.parent').length") == 2
    assert js("!!document.querySelector('.brand')", mw.toolbarWeb)
    shot("home")
    assert js("document.querySelector('.streak').textContent.trim()==='0'")
    from datetime import date, timedelta
    from betteranki.collection import snapshot

    def seed_history(days):
        dashboard = snapshot(mw.col, [])
        day = date.fromisoformat(dashboard["history"]["today"]) - timedelta(days=days)
        dashboard["history"]["rows"] = [[day.isoformat(), 12, 900000, 0, 0, 0, 0, 12, 0, 12]]
        addon.send("update", dashboard)
        pump(200)

    def check_history():
        assert js("!!document.querySelector('[data-history=\"-1\"]:enabled')")
        click('[data-history="-1"]', wait=350)
        assert js("!!document.querySelector('[data-history=\"-1\"]:disabled')")
        assert js("""(() => {
            const cell = document.querySelector('.heat .cell:last-child');
            cell.scrollIntoView({block: 'center'});
            return !cell.title && getComputedStyle(cell).outlineStyle === 'none';
        })()""")
        pump(80)
        js("document.querySelector('.heat .cell:last-child').dispatchEvent(new PointerEvent('pointerover', {bubbles:true}))")
        assert js("""(() => {
            const tip = document.querySelector('#dayTooltip');
            const box = tip.getBoundingClientRect();
            return tip.textContent.includes('12 reviews · 15 min') && box.left >= 0 && box.right <= innerWidth;
        })()""")
        shot("history")
        click('[data-history="1"]', wait=350)
        assert js("!document.querySelector('#dayTooltip')")

    assert js("!!document.querySelector('[data-history=\"-1\"]:disabled')")
    seed_history(322)
    check_history()
    addon.refresh()
    pump(350)
    assert mw.web.isHidden() and mw.bottomWeb.isHidden() and mw.toolbarWeb.isHidden()
    assert js("!!document.querySelector('.decktable')")
    click(".brand")
    click("[data-value=dark][data-pref=theme]")
    from aqt.addons import AddonsDialog
    from aqt.preferences import Preferences
    from aqt.progress import ProgressDialog
    from aqt.qt import QMessageBox, QTimer

    for cls, parent in [(AddonsDialog, mw.addonManager), (Preferences, mw), (ProgressDialog, mw)]:
        dialog = cls(parent)
        if cls is ProgressDialog:
            dialog.form.label.setText("Checking…")
        dialog.show()
        pump(100)
        assert "#181917" in dialog.styleSheet() and "#ff603d" in dialog.styleSheet()
        if folder := os.environ.get("BETTERANKI_SHOTS"):
            dialog.grab().save(str(Path(folder) / (cls.__name__ + ".png")))
        dialog.hide()
        dialog.deleteLater()

    from aqt.deckoptions import DeckOptionsDialog
    from aqt.import_export.exporting import ExportDialog
    from aqt.qt import QMenu
    from aqt.utils import GetTextDialog, tr

    menu = QMenu(mw)
    aqt.gui_hooks.deck_browser_will_show_options_menu(menu, 1)
    assert "#ff603d" in menu.styleSheet()
    rename = GetTextDialog(mw, tr.decks_new_deck_name(), default="Sample")
    rename.show()
    assert "#ff603d" in rename.styleSheet()
    rename.reject()
    export = ExportDialog(mw, did=mw.col.decks.current()["id"])
    pump(150)
    assert export.isVisible() and "#ff603d" in export.styleSheet()
    export.reject()
    options = DeckOptionsDialog(mw, mw.col.decks.current())
    for _ in range(100):
        pump(50)
        if options._ready:
            break
    assert options._ready
    pump(300)
    assert js("document.documentElement.dataset.ba", options.web) == "dark"
    for tone, accent in [("dark", "rgb(255, 96, 61)"), ("light", "rgb(220, 73, 31)")]:
        js(f'document.documentElement.dataset.ba="{tone}"', options.web)
        pump(150)
        assert js("getComputedStyle(document.querySelector('.deck-options-page li.active > button')).borderBottomColor", options.web) == accent
        if folder := os.environ.get("BETTERANKI_SHOTS"):
            options.grab().save(str(Path(folder) / f"DeckOptions-{tone}.png"))
    options.require_close()
    pump(150)
    confirmations = []
    def cancel_confirm():
        box = app.activeModalWidget()
        if isinstance(box, QMessageBox):
            confirmations.append(box.styleSheet())
            box.reject()

    QTimer.singleShot(100, cancel_confirm)
    assert js("confirm('Discard unsaved changes?')") is False
    assert confirmations and "#181917" in confirmations[0]
    click("[data-value=it]")
    assert js("document.querySelector('h1').textContent") == "Impostazioni"
    shot("settings")
    assert not mw.app.windowIcon().pixmap(128, 128).isNull()
    if sys.platform == "darwin":
        icon = mw.app.windowIcon().pixmap(128, 128).toImage()
        assert icon.pixelColor(4, 64).alpha() == 0
        assert icon.pixelColor(16, 64).alpha() == 255
    click("[data-value=default]")
    assert mw.app.windowIcon().cacheKey() == addon.original[0].cacheKey()
    click("[data-value=match]")
    for lang, title in [
        ("de", "Einstellungen"),
        ("es", "Ajustes"),
        ("fr", "Réglages"),
        ("pt", "Definições"),
        ("hu", "Beállítások"),
        ("pl", "Ustawienia"),
    ]:
        click(f"[data-value={lang}]")
        assert js("document.querySelector('h1').textContent") == title
        if lang in ("hu", "pl"):
            shot(lang)
            for width in [390, 670, 800, 1280]:
                mw.resize(width, 860)
                pump(120)
                assert js("document.querySelector('.nav').scrollWidth<=innerWidth+1"), (lang, width)
    click("[data-value=en]")
    assert js("document.querySelector('.github').textContent.trim()==='Star on GitHub'")
    click("[data-value=light][data-pref=theme]")
    shot("settings-light")
    click("[data-view=Decks]")
    shot("decks-light")
    click(".brand")
    click("[data-value=dark][data-pref=theme]")
    click("[data-view=Stats]")
    click("[data-drop=period]")
    shot("stats")
    assert not js("!!document.querySelector('[data-choice=\"0\"]')")
    click('[data-choice="30"]')
    for days in [7, 30, 90, 365]:
        click("[data-drop=period]", wait=70)
        click(f'[data-choice="{days}"]', wait=90)
        assert js(
            "document.querySelectorAll('.details .heat .cell:not(.legend .cell)').length"
        ) == days
        assert js("!!document.querySelector('[data-history=\"-1\"]:disabled')")
        seed_history(days)
        title = js("document.querySelector('.details .title p').textContent")
        check_history()
        assert js("document.querySelector('.details .title p').textContent") == title
        addon.refresh()
        pump(300)
    click("[data-picker=scope]")
    click(".options .name")
    assert js(
        "document.querySelector('.details .title p').textContent.includes('Knowledge Base')"
    )
    click("[data-view=Add]")
    js("document.querySelector('[data-field]').focus()")
    click("[data-format=insertOrderedList]")
    assert js("!!document.querySelector('[data-field] ol li')")
    js(
        """let sample=document.querySelector('[data-field]');sample.textContent='**Area** $$x^2$$';sample.dispatchEvent(new Event('input',{bubbles:true}))"""
    )
    click("[data-mode]", wait=500)
    assert js(
        "!!document.querySelector('.fieldPreview strong') && !!document.querySelector('.fieldPreview math msup')"
    )
    click("[data-mode]")
    click("[data-picker=edit]")
    shot("picker")
    js(
        """let input=document.querySelector('#lookup');input.value='Python';input.dispatchEvent(new Event('input',{bubbles:true}))"""
    )
    click(".options .branch:last-child .name")
    js(
        """document.querySelectorAll('[data-field]').forEach((el,i)=>{el.innerText='New field '+i;el.dispatchEvent(new Event('input',{bubbles:true}))})"""
    )
    js(
        """let tags=document.querySelector('#tags');tags.value='Course::Math tmp COURSE::Math final';tags.dispatchEvent(new Event('input',{bubbles:true}))"""
    )
    assert js("document.querySelectorAll('.tagChip').length") == 2
    click("[data-remove-tag=tmp]")
    js("""tags.value='final extra ';tags.dispatchEvent(new Event('input',{bubbles:true}));
        tags.dispatchEvent(new KeyboardEvent('keydown',{key:'Backspace',bubbles:true}))""")
    assert js("document.querySelectorAll('.tagChip').length===2 && !document.querySelector('[data-remove-tag=extra]')")
    click("[data-save]", wait=600)

    assert mw.col.find_cards(
        '"New field 0" "deck:Knowledge Base::SWE::Python" tag:Course::Math tag:final -tag:tmp'
    )
    click("[data-view=Browse]", wait=500)
    assert js("document.querySelector('.filterQuery').placeholder.includes('19')")
    assert js(
        """(()=>{let s=document.querySelector('.splitter'),panel=document.querySelector('.inspector'),w=panel.offsetWidth;s.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowLeft',bubbles:true}));return panel.offsetWidth>w})()"""
    )
    shot("browse")
    assert js("""(()=>{
        const aside=document.querySelector("aside").getBoundingClientRect();
        const item=document.querySelector("aside > button").getBoundingClientRect();
        return Math.abs(item.left-(aside.right-item.right))<=1;
    })()""")
    click("aside .twisty")
    js("window.sidebar=document.querySelector('aside')")
    click("aside .branch .name")
    assert js("sidebar===document.querySelector('aside')")
    assert js("document.querySelectorAll('.cardList button').length") == 13
    assert js("document.querySelectorAll('.cardList .included').length") == 13
    click("[data-order=state]")
    click(".cardList [data-card]")
    click("[data-mode]")
    js(
        """let front=document.querySelector('[data-field]');front.textContent="A revised question";front.dispatchEvent(new Event('input',{bubbles:true}))"""
    )
    click("[data-save]", wait=600)
    assert mw.col.find_cards('"A revised question"')
    shot("edited")
    click("[data-toggle]")
    assert js("getComputedStyle(sidebar).visibility==='hidden'")
    click("[data-toggle]")
    assert js("getComputedStyle(sidebar).visibility==='visible'")
    click("[data-view=Decks]")
    click(".row .name", wait=800)
    print(
        "review",
        mw.state,
        mw.web.size(),
        mw.bottomWeb.size(),
        mw.toolbarWeb.size(),
        js("document.body.innerText", mw.web),
        js("document.body.innerText", mw.bottomWeb),
    )
    assert js(
        """(()=>{const q=document.querySelector('#qa').getBoundingClientRect(), trail=document.querySelector('#ba-trail').getBoundingClientRect();return Math.abs(q.top+q.height/2-(trail.bottom+innerHeight)/2)<45})()""",
        mw.web,
    )
    shot("question")
    assert mw.state == "review"
    click("#ansbut", mw.bottomWeb, 500)
    shot("answer")
    assert js(
        """document.querySelector('#middle button').getBoundingClientRect().top>=35""",
        mw.bottomWeb,
    )
    assert js(
        """document.querySelector('.nobold').getBoundingClientRect().height>10""",
        mw.bottomWeb,
    )
    assert js(
        """(()=>{const box=s=>document.querySelector(s).getBoundingClientRect();return box('#ba-trail').width===box('#qa').width && box('#ba-trail').left===box('#qa').left})()""",
        mw.web,
    )
    print("ratings", js("document.body.innerText", mw.bottomWeb))
    click('[data-ease="3"]', mw.bottomWeb, 500)
    assert mw.col.db.scalar("select count(*) from revlog") == 1
    click("#ba-trail button", mw.web, 600)
    assert js("document.querySelectorAll('.recent .go').length") == 1
    from anki.sync import SyncOutput, SyncAuth, SyncStatus
    from unittest.mock import patch
    from threading import Event

    done = Event()

    def delayed(auth, media):
        done.wait(5)
        return SyncOutput(required=SyncOutput.NO_CHANGES)

    with (
        patch.object(mw.pm, "sync_auth", return_value=SyncAuth()),
        patch.object(mw.col, "sync_collection", side_effect=delayed),
        patch.object(mw.col, "sync_status", return_value=SyncStatus()),
        patch.object(mw.media_syncer, "start_monitoring"),
    ):
        view.setFixedWidth(720)
        pump(200)
        js(
            """window.syncGeometry=()=>Array.from(document.querySelectorAll('.tabs button'),b=>[b.offsetLeft,b.offsetWidth]);window.beforeSync=JSON.stringify(syncGeometry())"""
        )
        click("[data-view=Sync]")
        assert js("JSON.stringify(syncGeometry())===beforeSync")
        view.setMaximumWidth(16777215)
        view.setMinimumWidth(0)
        assert (
            js("getComputedStyle(document.querySelector('.syncing svg')).animationName")
            == "rotate"
        )
        click("[data-view=Add]")
        assert js("!!document.querySelector('.addpage .editor')") and addon.syncing
        js(
            """let draft=document.querySelector('[data-field]');draft.textContent="Unsaved draft";draft.dispatchEvent(new Event('input',{bubbles:true}))"""
        )
        shot("sync")
        done.set()
        pump(650)
        assert not addon.syncing and mw.menuBar().isEnabled()
        assert mw.web.isHidden() and mw.bottomWeb.isHidden()
        assert (
            js("document.querySelector('[data-field]').textContent") == "Unsaved draft"
        )
        js("window.confirm=()=>true")
    with (
        patch.object(mw.pm, "sync_auth", return_value=SyncAuth()),
        patch.object(
            mw.col, "sync_collection", side_effect=RuntimeError("test sync failure")
        ),
        patch.object(mw.col, "sync_status", return_value=SyncStatus()),
    ):
        click("[data-view=Sync]", wait=60)
        assert js("!!document.querySelector('.spinning.syncing svg')")
        pump(100)
        assert js("!!document.querySelector('.syncing')")
        pump(220)
        assert js("""(()=>{
          const spin = document.querySelector('.spinning svg').getAnimations()[0];
          const timing = spin.effect.getTiming();
          return !document.querySelector('.syncing') && timing.duration === 1000 &&
            timing.iterations === 1 && spin.playbackRate === 1;
        })()""")
        pump(900)
        assert js("!document.querySelector('.spinning')")
        assert js(
            "!document.querySelector('.syncing') && document.querySelector('#message[role=alert]').textContent.includes('test sync failure')"
        )
    click("[data-view=Settings]")
    click("[data-value=it]")
    for w in [320, 390, 540, 650, 790, 820, 1001, 1440]:
        mw.setMinimumSize(320, 400)
        mw.resize(w, 820)
        pump(250)
        for tab in ["Decks", "Add", "Browse", "Stats", "Settings"]:
            click("[data-view=" + tab + "]", wait=115)
            print(
                w,
                tab,
                js(
                    "(()=>{let s=document.querySelector('.screen');return [innerWidth,s.clientWidth,s.scrollWidth]})()"
                ),
            )
            assert js(
                "document.querySelector('.screen').scrollWidth<=document.querySelector('.screen').clientWidth"
            )
            assert js("document.querySelector('.nav').scrollWidth<=innerWidth+1")
            if w == 390 and tab == "Browse":
                click(".browseSearch .toggle")
                assert js(
                    "document.querySelector('aside').offsetWidth > 0 && !document.querySelector('.results').offsetWidth"
                )
                click(".browseSearch .toggle")
                click(".cardList [data-card]")
                assert js(
                    "document.querySelector('.inspector').offsetWidth > 0 && !document.querySelector('.results').offsetWidth"
                )
                click("[data-back]")
                assert js("document.querySelector('.results').offsetWidth > 0")
            shot(tab + str(w))
    if endpoint:
        mw.pm.profile.update(syncKey=auth.hkey, customSyncUrl=endpoint, syncMedia=False)
        assert mw.pm.sync_auth().endpoint == endpoint
        click("[data-view=Sync]")
        for _ in range(100):
            pump(50)
            if not addon.busy():
                break
        assert not addon.busy()
        pump(400)
        replica = Collection(str(root / "replica.anki2"))
        replica.close_for_full_sync()
        replica.full_upload_or_download(auth=auth, server_usn=None, upload=False)
        replica.reopen(after_full_sync=True)
        assert replica.db.scalar("select count(*) from revlog") == 1
        assert len(replica.find_cards("")) == 19
        assert replica.find_cards('"A revised question"')
        replica.close()
        print("Verified synced edit, new card and review in second collection")
        mw.pm.clear_sync_auth()
    click(".tabs [data-view=Decks]")
    click("[data-create-deck]")
    js(
        """let form=document.querySelector('.newDeck');form.elements.name.value='Test::Nested';form.requestSubmit()"""
    )
    pump(450)
    assert mw.col.decks.by_name("Test::Nested")
    before = view.geometry()
    done.clear()
    closed = Event()
    with (
        patch.object(mw, "can_auto_sync", return_value=True),
        patch.object(mw.pm, "sync_auth", return_value=SyncAuth()),
        patch.object(mw.col, "sync_collection", side_effect=delayed),
        patch.object(mw.media_syncer, "start_monitoring"),
    ):
        # Offscreen Qt has no focused window after closing the test dialogs.
        # Anki defers the progress window while the app is in the background.
        with patch.object(app, "focusWindow", return_value=mw.windowHandle()):
            mw.unloadProfile(closed.set)
            pump(350)
        assert addon.syncing and not addon.open
        assert view.isVisible() and view.geometry() == before and addon.native_host.isHidden()
        assert mw.progress._win.isVisible() and "#ff922e" in mw.progress._win.styleSheet()
        done.set()
        for _ in range(100):
            pump(50)
            if closed.is_set():
                break
        assert closed.is_set() and view.isHidden()
        assert not any(isinstance(w, ProgressDialog) and w.isVisible() for w in app.topLevelWidgets())
        pump(600)
        assert not mw.progress.busy()
    print("OK")


status = 0
try:
    check()
except Exception:
    traceback.print_exc()
    status = 1
finally:
    print(
        "Active windows",
        [w.windowTitle() for w in app.topLevelWidgets() if w.isVisible()],
    )
    if mw.col:
        mw.col.close()
    tmp.cleanup()
    os._exit(status)
