"""Integration smoke test in a fresh temporary profile. Offscreen by default."""

import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

if not os.environ.get("BA_TEST_NATIVE"):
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
    defaults = manager.getConfig("betteranki")
    assert defaults["accent"] == "orange"
    manager.writeConfig("betteranki", {**defaults, "accent": "blue"})
    updated = manager.install(str(src / "dist" / "BetterAnki.ankiaddon"))
    assert isinstance(updated, InstallOk) and updated.compatible, updated
    assert manager.getConfig("betteranki")["accent"] == "blue"
    manager.writeConfig("betteranki", defaults)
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
            "The last item added." + "<p>Example stack operation.</p>" * 45,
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
    if os.environ.get("BA_TEST_NATIVE"):
        # Cocoa presents WebEngine layers when control returns to the run loop.
        from aqt.qt import QEventLoop, QTimer
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()
        return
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


def check_leading_paragraph():
    from unittest.mock import patch

    template_css = """<style>
        .card { font: 20px/40px Arial; }
        .question { text-align: center; }
        .question .spaced { margin-top: 32px; }
    </style>"""

    def render(content):
        question = template_css + f'<div class="question">{content}</div>'
        with patch.object(mw.reviewer.card, "question", return_value=question):
            mw.reviewer._showQuestion()
            pump(250)
        return js("""(() => {
            const qa = document.querySelector('#qa');
            const heading = qa.querySelector('strong');
            const paragraph = qa.querySelector('p');
            return {
                top: heading.getBoundingClientRect().top - qa.getBoundingClientRect().top,
                weight: getComputedStyle(heading).fontWeight,
                paragraphTop: paragraph && getComputedStyle(paragraph).marginBlockStart,
                paragraphBottom: paragraph && getComputedStyle(paragraph).marginBlockEnd
            };
        })()""", mw.web)

    heading = "<strong>Vocabulary</strong>"
    plain = render(heading)
    paragraph = render(f"<div><p>{heading}<br><em>Examples</em></p><ul><li>Example</li></ul></div>")
    authored = render(f'<p class="spaced">{heading}</p>')
    internal = render(f"An introductory line<p>{heading}</p>")
    assert paragraph["top"] == plain["top"], (paragraph, plain)
    assert paragraph["weight"] == plain["weight"] == "700"
    assert paragraph["paragraphBottom"] == "20px"
    assert authored["paragraphTop"] == "32px"
    assert internal["paragraphTop"] == "20px"
    render(heading + "<img><svg></svg><blockquote><pre><code>Example</code></pre></blockquote>")
    assert js("""['img', 'svg', 'blockquote', 'pre', 'code'].every(
        tag => getComputedStyle(document.querySelector('#qa .question ' + tag)).borderRadius === '5px')""", mw.web)
    mw.reviewer._showQuestion()
    pump(250)


def mcp_http(addon, payload, verb="POST", **headers):
    from concurrent.futures import ThreadPoolExecutor
    from http.client import HTTPConnection
    import json

    def fetch():
        conn = HTTPConnection("127.0.0.1", addon.mcp.port, timeout=5)
        try:
            auth = "Bearer " + addon.mcp.path.read_text()
            conn.request(verb, "/mcp", json.dumps(payload), {
                "Accept": "application/json, text/event-stream", "Content-Type": "application/json",
                "Authorization": auth, **headers})
            response = conn.getresponse()
            body = response.read()
            return response.status, json.loads(body) if body else None
        finally:
            conn.close()

    with ThreadPoolExecutor(1) as pool:
        future = pool.submit(fetch)
        while not future.done():
            pump(10)
        return future.result()


def mcp_request(addon, method="tools/call", **params):
    payload = dict(jsonrpc="2.0", id=1, method=method, params=params)
    status, data = mcp_http(addon, payload)
    assert status == 200 and data["id"] == 1, (status, data)
    return data


def mcp_call(addon, tool_name, **args):
    import json
    result = mcp_request(addon, name=tool_name, arguments=args)["result"]
    assert not result["isError"], result
    return json.loads(result["content"][0]["text"])


def check_mcp(addon):
    import socket
    from unittest.mock import patch
    from functools import partial

    request = partial(mcp_request, addon)
    call = partial(mcp_call, addon)
    assert addon.mcp.listener is None
    click("[data-mcp-expand]")
    assert js("""Array.from(document.querySelectorAll('.mcpSettings input')).every(el =>
        el.matches('[role=switch]') && getComputedStyle(el).appearance === 'none' &&
        el.offsetWidth > el.offsetHeight && getComputedStyle(el, '::before').width === '14px')""")
    assert js("document.querySelectorAll('.mcpTool input:checked').length") == 8
    assert js("document.querySelectorAll('.mcpTool .write + input:checked').length") == 0
    assert js("parseFloat(getComputedStyle(document.querySelector('.mcpSetup')).borderBottomWidth) > 0")
    # Force an occupied port and verify the replacement survives a restart.
    with socket.socket() as other:
        other.bind(("127.0.0.1", 0))
        other.listen()
        addon.mcp.port = other.getsockname()[1]
        click("[data-mcp=server]")
        assert addon.mcp.port != other.getsockname()[1]
    js("document.querySelector('.mcpSettings').scrollIntoView()")
    pump(150)
    shot("mcp")
    with patch.object(mw.app, "clipboard") as clipboard:
        click("[data-copy-mcp]")
        prompt = clipboard.return_value.setText.call_args.args[0]
    assert js("document.querySelector('[data-copy-mcp]').textContent.trim() === 'Copied'")
    shot("copied")
    assert "Streamable HTTP" in prompt and addon.mcp.url in prompt
    token = addon.mcp.path.read_text()
    assert token not in prompt and str(addon.mcp.path) in prompt
    assert addon.mcp.path.stat().st_mode & 0o077 == 0
    assert mcp_http(addon, {}, Authorization="Bearer invalid")[0] == 401
    assert mcp_http(addon, {}, Origin="https://invalid.example")[0] == 403
    assert mcp_http(addon, {}, Host="invalid.example")[0] == 403
    assert mcp_http(addon, {}, verb="GET")[0] == 405
    assert mcp_http(addon, {}, **{"MCP-Protocol-Version": "unknown"})[0] == 400
    assert mcp_http(addon, dict(jsonrpc="2.0", method="notifications/initialized")) == (202, None)
    pump(1850)
    assert js("document.querySelector('[data-copy-mcp]').textContent.trim() === 'Copy setup prompt'")
    assert call("get_current_card") is None
    assert request("initialize", protocolVersion="2025-06-18")["result"]["protocolVersion"] == "2025-06-18"
    tools = request("tools/list")["result"]["tools"]
    assert len(tools) == 8 and all(t["annotations"]["readOnlyHint"] for t in tools)
    assert request(name="add_note")["error"]["code"] == -32602
    assert call("get_review_schedule") == [] and call("get_review_history") == []
    deck = next(d["id"] for d in call("list_decks") if d["name"].endswith("Python"))
    model = next(m for m in call("list_note_types") if m["name"] == "Basic")
    click("[data-mcp=add_note]")
    assert call("add_note", deck_id=deck, note_type_id=model["id"],
                fields={"Front": "MCPtest", "Back": "second"})["saved"]
    card = call("search_cards", query="MCPtest")["cards"][0]["id"]
    revision = call("get_card", card_id=card)["revision"]
    click("[data-mcp=update_note]")
    args = dict(card_id=card, revision=revision, fields={"Back": "third"})
    assert call("update_note", **args)["saved"]
    assert call("get_card", card_id=card)["fields"]["Back"] == "third"
    assert request(name="update_note", arguments=args)["result"]["isError"]
    click("[data-mcp=update_note]")
    click("[data-mcp=add_note]")
    click("[data-mcp=get_card]")
    assert request(name="get_card", arguments=dict(card_id=card))["error"]["code"] == -32602
    click("[data-mcp=get_card]")
    assert addon.mcp.counts["get_card"] == 2
    url = addon.mcp.url
    listener = addon.mcp.listener
    addon.mcp.stop()
    assert not listener.thread.is_alive()
    addon.mcp.load()
    assert addon.mcp.listener and addon.mcp.url == url and addon.mcp.credential() == token
    click("[data-view=Stats]", wait=500)
    from betteranki.mcp_tools import TOOLS
    assert js("document.querySelectorAll('.mcpUsage .usageRow').length") == len(TOOLS)
    assert js("""(() => {
        const plot = document.querySelector('.mcpUsage');
        const card = document.querySelector('.difficulty').closest('section');
        return plot.offsetWidth === card.offsetWidth && plot.offsetHeight >= card.offsetHeight - 2;
    })()""")
    call("list_decks")
    pump(120)
    assert js("document.querySelector('.usageRow b').textContent === '2'")
    js("document.querySelector('.mcpUsage').scrollIntoView()")
    pump(120)
    shot("mcp-usage")
    click(".brand")
    click("[data-mcp=server]")
    assert addon.mcp.listener is None
    try:
        request("tools/list")
    except ConnectionRefusedError:
        pass
    else:
        raise AssertionError("MCP still reachable after disabling")
    click("[data-view=Stats]")
    assert js("!document.querySelector('.mcpUsage')")
    click(".brand")
    click("[data-mcp-expand]")
    mw.col.undo()
    mw.col.undo()
    assert not mw.col.find_cards("MCPtest")
    click("[data-mcp=server]")
    click("[data-mcp-expand]")
    writes = ("add_deck", "rename_deck", "delete_deck", "add_note", "delete_note", "update_daily_limits")
    for name in writes:
        assert request(name=name)["error"]["code"] == -32602
        click(f"[data-mcp={name}]", wait=70)
    call("add_deck", name="MCP temporary::Child")
    decks = {d["name"]: d["id"] for d in call("list_decks")}
    parent, child = decks["MCP temporary"], decks["MCP temporary::Child"]
    call("rename_deck", deck_id=parent, name="MCP renamed")
    assert any(d["id"] == child and d["name"] == "MCP renamed::Child" for d in call("list_decks"))
    call("add_note", deck_id=child, note_type_id=model["id"],
         fields={"Front": "MCPdelete", "Back": "test"})
    card = call("search_cards", query="MCPdelete")["cards"][0]["id"]
    call("delete_note", note_id=call("get_card", card_id=card)["note_id"])
    assert call("search_cards", query="MCPdelete")["total"] == 0

    before = call("get_daily_limits", deck_id=child)
    call("update_daily_limits", deck_id=child, scope="deck", new_cards_per_day=0)
    call("update_daily_limits", deck_id=child, scope="today", maximum_reviews_per_day=11)
    call("update_daily_limits", deck_id=child, scope="preset", new_cards_per_day=31,
         new_cards_ignore_review_limit=True, limits_start_from_top=True)
    limits = call("get_daily_limits", deck_id=child)
    assert limits["deck"] == dict(new_cards_per_day=0, maximum_reviews_per_day=None)
    assert limits["today"] == dict(new_cards_per_day=None, maximum_reviews_per_day=11)
    assert limits["preset"]["new_cards_per_day"] == 31
    assert limits["new_cards_ignore_review_limit"] and limits["limits_start_from_top"]
    assert call("get_daily_limits", deck_id=parent)["preset"]["new_cards_per_day"] == 31
    call("update_daily_limits", deck_id=child, scope="today", maximum_reviews_per_day=None)
    assert call("get_daily_limits", deck_id=child)["today"]["maximum_reviews_per_day"] is None
    call("update_daily_limits", deck_id=child, scope="preset",
         new_cards_per_day=before["preset"]["new_cards_per_day"],
         new_cards_ignore_review_limit=before["new_cards_ignore_review_limit"],
         limits_start_from_top=before["limits_start_from_top"])
    call("delete_deck", deck_id=parent)
    assert not {parent, child} & {d["id"] for d in call("list_decks")}
    for name in writes:
        click(f"[data-mcp={name}]", wait=70)
    click("[data-mcp=server]")
    click("[data-mcp-expand]")
    addon.refresh()
    pump(200)
    print("MCP OK")


def check_preferences(addon):
    from aqt.qt import QMenu

    click(".brand")
    assert js("document.querySelector('#preferences').open && !!document.querySelector('.home')")
    assert js("getComputedStyle(document.querySelector('#preferences')).boxShadow === 'none'")
    click("[data-category=Shortcuts]")
    assert js("""(() => {
        const slot = document.querySelector('[data-record=hard][data-slot="1"]');
        const style = getComputedStyle(slot);
        return !slot.textContent && style.borderWidth === '0px' &&
            getComputedStyle(document.querySelector('.settings')).scrollbarWidth === 'thin';
    })()""")
    assert js("""(() => {
        const keys = document.querySelectorAll('[data-record=home] kbd');
        return keys.length === 2 && keys[1].getBoundingClientRect().left > keys[0].getBoundingClientRect().right;
    })()""")
    shot("keycaps")
    click("[data-record=hard]")
    shot("recording")
    slot_top = js("document.querySelector('.listening').getBoundingClientRect().top")
    assert js("!!document.querySelector('.listening')")
    def press(key):
        js(f"document.activeElement.dispatchEvent(new KeyboardEvent('keydown', {{key:'{key}',bubbles:true}}))")
        pump(100)
    press("1")
    assert js("document.querySelector('#keyStatus').textContent.includes('Again')")
    assert js("document.querySelector('.keyError[aria-invalid=true]').dataset.record === 'hard'")
    assert js("document.querySelector('.keyError').getBoundingClientRect().top") == slot_top
    assert js("""(() => {
        const slot = document.querySelector('.keyError');
        const style = getComputedStyle(slot);
        return style.outlineStyle === 'none' && style.borderWidth === '0px' &&
            (matchMedia('(prefers-reduced-motion: reduce)').matches || style.animationName === 'keyShake') &&
            slot.querySelector('kbd').textContent === '2';
    })()""")
    shot("duplicate")
    click('[data-record=hard][data-slot="1"]')
    press("H")
    assert addon.bindings()["hard"] == ["2", "H"]
    click('[data-record=hard][data-slot="1"]')
    press("Backspace")
    assert addon.bindings()["hard"] == ["2"]
    click("[data-picker=binding]")
    click("#popup .name")
    press("F8")
    assert any(k.startswith("deck:") and v == ["F8"] for k, v in addon.bindings().items())
    shot("shortcuts")
    click("[data-close-settings]")
    from unittest.mock import patch
    with patch.object(addon, "study", side_effect=lambda did, reply: reply()) as start:
        press("F8")
        start.assert_called_once()
        assert addon.bindings()["deck:" + start.call_args.args[0]] == ["F8"]
    click(".brand")
    click("[data-remove-key]")
    click("[data-category=Study]")
    assert js("document.querySelectorAll('.prefToggle [role=switch][data-toggle-pref]').length === 10")
    heights = js("""Array.from(document.querySelectorAll('.prefToggle [data-toggle-pref]'),
        input => input.closest('.prefToggle').getBoundingClientRect().height)""")
    assert len(set(heights)) == 1, heights
    assert not js("document.querySelector('#passFail').checked")
    pass_fail_hint = "document.querySelector('label[for=passFail] + .infoButton').dataset.info"
    assert "two answers" in js(pass_fail_hint)
    click("#passFail")
    assert addon.conf["passFail"] is True
    assert "two answers" in js(pass_fail_hint)
    click("#passFail")
    shot("study-settings")
    click("#showPet")
    assert js("document.querySelectorAll('#petList input:checked').length === 1")
    assert js("document.querySelector('#ba-pet:popover-open').dataset.motion") == "peek"
    for size, width in (("regular", 80), ("big", 106), ("small", 58)):
        click(f"[data-pref=petSize][data-value={size}]", wait=420)
        assert addon.conf["petSize"] == size
        assert js("document.querySelector('#ba-pet').offsetWidth") == width
    click("[data-pref=petPages][data-value=all]")
    for kind in ("dog", "bird", "cat"):
        click(f"[data-pref=pet][data-value={kind}]")
        assert js("document.querySelector('#ba-pet').ariaLabel") == kind.title()
    click("[data-pref=petPages][data-value=study]")
    click("#petSpeech")
    assert not addon.conf["petSpeech"]
    click("#petSpeech")
    click("#showPet")
    click("[data-toggle-pref=showPinned]")
    click("[data-close-settings]")
    ids = [str(d.id) for d in mw.col.decks.all_names_and_ids() if d.id != 1][:5]
    for did in ids:
        menu = QMenu(mw)
        addon.style_deck_menu(menu, int(did))
        assert menu.actions()[-1].text() == "Pin"
        menu.actions()[-1].trigger()
        pump(120)
    assert addon.pins() == ids[:4]
    assert js("document.querySelectorAll('.recent .go').length") == 4
    click(".brand")
    assert js("document.querySelector('#pinList').inert")
    click("[data-pin-list]")
    assert js("!document.querySelector('#pinList').inert")
    for _ in range(4):
        click("[data-unpin]", wait=100)
    assert not addon.pins()
    assert js("!document.querySelector('[data-pin-list], #pinList')")
    click("[data-toggle-pref=showPinned]")
    click("[data-category=General]")
    click("[data-close-settings]")
    with patch.object(addon, "study", side_effect=lambda did, reply: reply()) as start:
        assert addon.bindings()["home"] == ["Tab+Enter"]
        js("document.body.dispatchEvent(new KeyboardEvent('keydown', {key:'Tab', bubbles:true}))")
        assert js("document.activeElement.dataset.start === 'auto'")
        start.assert_not_called()
        from aqt.qt import Qt
        from PyQt6.QtTest import QTest
        QTest.keyClick(view.focusProxy(), Qt.Key.Key_Return)
        pump(150)
        start.assert_called_once()
    primary = "metaKey" if sys.platform == "darwin" else "ctrlKey"
    click(".row .name")
    for key, selector in (("d", "#ba-finder input:focus"), ("[", ".home")):
        js(f"document.body.dispatchEvent(new KeyboardEvent('keydown', {{key:'{key}', {primary}:true, bubbles:true}}))")
        pump(250)
        assert js(f"!!document.querySelector('{selector}')"), selector
        if key == "d":
            assert js("!!document.querySelector('.deckStudy')")
            js("document.activeElement.dispatchEvent(new KeyboardEvent('keydown', {key:'Escape', bubbles:true}))")
            assert js("!document.querySelector('#ba-finder') && !!document.querySelector('.deckStudy')")
    print("Preferences OK")


def dashboard_parked():
    from aqt.qt import Qt
    return (view.isVisible() and view.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            and js("""(() => {
                const app = document.querySelector('#swiss');
                const pet = document.querySelector('[data-ba-pet]');
                return document.visibilityState === 'visible' &&
                    getComputedStyle(app).backgroundColor === 'rgba(0, 0, 0, 0)' &&
                    getComputedStyle(app.querySelector('.screen')).visibility === 'hidden' &&
                    (!pet || !pet.getClientRects().length);
            })()"""))


def check_lookup(addon):
    from betteranki import lookup
    from aqt.qt import QMenu, QUrl
    from unittest.mock import patch, Mock

    click(".brand")
    click("[data-category=Study]")
    assert dict(lookup.targets(addon.prefs())) == {"web": "Google", "ChatGPT": "ChatGPT"}
    for feature in ["webSearch", "askAI"]:
        click(f"[data-toggle-pref={feature}]")
    assert not list(lookup.targets(addon.prefs()))
    for feature in ["webSearch", "askAI"]:
        click(f"[data-toggle-pref={feature}]")
    for key in ("webSearch", "askAI"):
        js(f"document.querySelector('label[for={key}] + [data-info]').dispatchEvent(new PointerEvent('pointerover', {{bubbles:true}}))")
        pump(130)
        assert js("!document.querySelector('#dayTooltip')")
        pump(130)
        assert js("!!document.querySelector('#dayTooltip.infoTip')")
        js(f"document.querySelector('label[for={key}] + [data-info]').dispatchEvent(new PointerEvent('pointerout', {{bubbles:true}}))")
        assert js(f"document.getElementById('{key}List').inert")
        js(f"""(() => {{
            const row = document.querySelector('[data-providers={key}]').closest('.prefToggle');
            window.positions = [];
            const sample = () => {{
                const r = row.getBoundingClientRect();
                positions.push([r.top, r.width, r.height].join(','));
                if (positions.length < 14) requestAnimationFrame(sample);
            }};
            sample();
        }})()""")
        click(f"[data-providers={key}]")
        assert js("new Set(positions).size") == 1, js("positions")
        assert js(f"document.getElementById('{key}List').offsetHeight > 0")
    assert js("document.querySelectorAll('[data-pref=engine]').length") == 7
    assert js("Array.from(document.querySelectorAll('.providerList img')).filter(i => i.naturalWidth).length") == 12
    assert js("getComputedStyle(document.querySelector('[data-pref=engine][aria-pressed=true]')).transform") == "matrix(1, 0, 0, 1, 0, -2)"
    click("[data-pref=engine][data-value=Bing]")
    legacy = {"lookup:main:card": ["F10"], "lookup:Claude:card": ["F8"]}
    lookup.migrate_keys(legacy, "Claude")
    assert legacy["lookup:Claude:card"] == ["F8", "F10"]
    assert legacy["lookup:ChatGPT:card"] == [] and "lookup:main:card" not in legacy
    priority = ["ChatGPT", "Claude", "Gemini", "Grok", "DeepSeek"]
    for index, winner in enumerate(priority[:-1]):
        enabled = priority[index:]
        prefs = addon.prefs()
        prefs.update({"also" + name: name in enabled for name in priority})
        for name in enabled:
            for scope in ("card", "selection"):
                prefs["keys"][f"lookup:{name}:{scope}"] = ["F8", name + "-key"]
        saved = {}
        changes = lookup.resolve_conflicts(prefs, saved)
        assert len(changes) == 2 * (len(enabled) - 1)
        for action, key, owner in changes:
            assert owner == f"lookup:{winner}:selection" and key == "F8"
            assert saved[action] == [action.split(":")[1] + "-key"]
    click("[data-extra=ChatGPT]")
    click("[data-extra=Claude]")
    click("[data-category=Shortcuts]")
    assert js("!document.querySelector('[data-record*=ChatGPT], [data-record*=main]')")
    for scope in ("card", "selection"):
        click(f'[data-record="lookup:Claude:{scope}"]')
        modifier = "metaKey" if sys.platform == "darwin" else "ctrlKey"
        js("document.activeElement.dispatchEvent(new KeyboardEvent('keydown',"
           "{key:'L'," + modifier + ":true,shiftKey:true,bubbles:true}))")
        pump(100)
        assert addon.bindings()["lookup:Claude:" + scope] == ["Ctrl+Shift+L"]
    click("[data-category=Study]")
    click("[data-extra=ChatGPT]")
    assert len(mw.pm.profile["betterankiKeyChanges"]) == 2
    assert js("!!document.querySelector('.shortcutNotice')")
    pump(5200)
    assert js("""(() => {
        const link = getComputedStyle(document.querySelector('[data-check-shortcuts]'));
        return link.fontWeight === '400' && link.textDecorationLine === 'none';
    })()""")
    click("[data-category=General]")
    click("[data-category=Study]")
    assert js("!document.querySelector('.shortcutNotice')")
    assert len(mw.pm.profile["betterankiKeyChanges"]) == 2
    # Another conflict should restart the notice and link to the first affected group.
    mw.pm.profile["betterankiKeys"]["lookup:Gemini:selection"] = ["Ctrl+Shift+L"]
    click("[data-extra=Gemini]")
    click("[data-check-shortcuts]")
    assert js("document.activeElement.dataset.shortcutGroup") == "Claude"
    assert js("document.querySelector('#preferences .settings').scrollTop > 0")
    assert js("document.querySelectorAll('#keyStatus div').length") == 3
    assert "Claude" in js("document.querySelector('#keyStatus').textContent")
    assert "betterankiKeyChanges" not in mw.pm.profile
    assert not addon.bindings()["lookup:Claude:card"]
    assert not addon.bindings()["lookup:Claude:selection"]
    click("[data-category=Study]")
    click("[data-extra=Gemini]")
    click("[data-category=Shortcuts]")
    assert js("document.querySelector('#keyStatus').textContent") == ""
    assert js("!!document.querySelector('[data-record=\"lookup:Claude:card\"]')")
    for scope in ("card", "selection"):
        click(f'[data-record="lookup:Claude:{scope}"]')
        js("document.activeElement.dispatchEvent(new KeyboardEvent('keydown',{key:'F7',bubbles:true}))")
        pump(100)
    assert lookup.shortcut(addon.prefs(), "F7", "word") == ("Claude", "word")
    assert lookup.shortcut(addon.prefs(), "F7", "") == ("Claude", "")
    click("[data-close-settings]")
    card = Mock()
    card.question.return_value = "<p>A question?</p>"
    card.answer.return_value = "An answer"
    assert lookup.request("Bing", "", card)[0].endswith("A+question%3F")
    card.answer.assert_not_called()
    for selected in ("", "keyword"):
        draft = lookup.request("ChatGPT", selected, card)[1]
        assert "**Question:**\nA question?" in draft and "An answer" not in draft
        assert selected in draft
    card.answer.assert_not_called()
    draft = lookup.request("ChatGPT", "keyword", card, revealed=True)[1]
    assert all(text in draft for text in ("**Selected text:**\nkeyword", "**Question:**\nA question?", "**Answer:**\nAn answer"))
    addon.study(str(mw.col.decks.by_name("Knowledge Base")["id"]), lambda: None)
    pump(1300)
    from aqt.qt import QPoint
    js("getSelection().selectAllChildren(document.querySelector('#qa'))", mw.web)
    pump(100)
    addon.nav_command((False, None), "better-lookup-menu", mw.reviewer)
    pump(150)
    popup = app.activePopupWidget()
    assert popup.actions()[0].text() == "Copy"
    caps = popup.findChildren(lookup.QLabel)
    logos = [cap for cap in caps if cap.parentWidget() is popup and cap.pixmap() and not cap.pixmap().isNull()]
    assert len(logos) == 3
    for logo, action in zip(logos, popup.actions()[1:]):
        rect = popup.actionGeometry(action)
        assert abs(2 * (logo.y() - rect.y()) + logo.height() - rect.height()) <= 1
    assert len(caps) >= 9
    assert all(cap.isVisible() and popup.rect().contains(cap.mapTo(popup, cap.rect().center())) for cap in caps)
    prefs = addon.prefs()
    assert lookup.menu_binding(prefs, "ChatGPT", True) == "Ctrl+Shift+L"
    prefs["keys"] = {**prefs["keys"], "lookup:ChatGPT:selection": ["F9"]}
    assert lookup.menu_binding(prefs, "ChatGPT", True) == "F9"
    center = mw.web.mapToGlobal(QPoint(mw.web.width() // 2, 0))
    assert abs(popup.geometry().center().x() - center.x()) < 4
    addon.position_lookup(popup, center, [200, mw.web.height()-30, 80, 20, mw.web.width()])
    assert popup.geometry().bottom() < center.y() + mw.web.height()-30
    popup.close()
    js("getSelection().removeAllRanges()", mw.web)
    pump(100)
    menu = QMenu(mw)
    addon.lookup_menu(mw.web, menu)
    assert [a.text() for a in menu.actions()] == ["Search with Bing", "Ask ChatGPT", "Ask Claude"], (mw.state, [a.text() for a in menu.actions()])
    with patch.object(lookup, "request", return_value=("about:blank", "", [])):
        menu.actions()[0].trigger()
    panel = addon.lookup_panel
    assert panel.x() == addon.native_host.width() - panel.width()
    pump(100)
    assert panel.x() == mw.web.width()
    assert dashboard_parked()
    assert panel.browser.x() == 0 and not panel.browser.mask().isEmpty()
    assert panel.site.x() > 34
    for width in (400, 710, 385, 600, 490):
        panel.preferred = width
        panel.arrange()
        pump(15)
        assert panel.x() == mw.web.width() and dashboard_parked()
        assert mw.toolbarWeb.width() == addon.native_host.width()
        assert panel.mapTo(addon.native_host, QPoint(0, 0)).y() == mw.toolbarWeb.height()
    mw.toolbarWeb.setVisible(False)
    pump(50)
    assert panel.height() == addon.native_host.height()
    mw.toolbarWeb.setVisible(True)
    pump(50)
    assert panel.autoFillBackground() and addon.study_host.autoFillBackground()
    mask = panel.browser.mask()
    assert mask.contains(QPoint(panel.browser.width()-1, 0))
    assert not mask.contains(QPoint(0, panel.browser.height()-1))
    assert not mask.contains(QPoint(0, 0))
    assert not mask.contains(QPoint(panel.browser.width()-1, panel.browser.height()-1))
    buttons = {b.accessibleName(): b for b in panel.findChildren(lookup.BrowserButton)}
    assert all(b.height() == panel.site.height() == 34 and b.y() == panel.site.y() for b in buttons.values())
    assert all(not widget.toolTip() and widget.accessibleName() for widget in [panel.site, *buttons.values()])
    assert buttons["Close browser"].x() == 6
    assert panel.site.x() < buttons["Back"].x() < buttons["Forward"].x() < buttons["Reload"].x()
    panel.location(QUrl("https://example.org/" + "long-path/" * 16))
    assert not panel.site.toolTip()
    assert panel.site.text().endswith("…"), panel.site.text()
    assert panel.grip.y() == panel.browser.y() and panel.grip.height() == panel.browser.height()
    for prompt in ("Explain this", ""):
        panel.dismiss()
        panel.open_request("data:text/html,<title>first</title>", prompt, [])
        pump(350)
        assert not buttons["Back"].isEnabled() and not panel.browser.history().canGoBack()
        panel.browser.back()
        pump(100)
        assert panel.browser.title() == "first"
    for title in ("one", "two"):
        panel.browser.setUrl(QUrl("data:text/html,<title>" + title + "</title>"))
        pump(350)
        assert panel.browser.title() == title
    for action, title in (("Back", "one"), ("Forward", "two"), ("Reload", "two")):
        assert buttons[action].isEnabled()
        js("window.beforeNavigation = true", panel.browser)
        buttons[action].click()
        pump(350)
        assert panel.browser.title() == title and not js("!!window.beforeNavigation", panel.browser)
    panel.location(QUrl("https://example.org/first"))
    from aqt.qt import QEvent, QMouseEvent, QPointF, Qt
    point = QPointF(panel.site.rect().center())
    for kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease):
        app.sendEvent(panel.site, QMouseEvent(kind, point, point, Qt.MouseButton.LeftButton,
                      Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
    pump(80)
    assert panel.site.selectedText() == "https://example.org/first"
    assert panel.site.text() == "https://example.org/first", panel.site.text()
    with patch.object(panel, "open_request") as navigate:
        panel.site.setText("example.org/next")
        panel.site.returnPressed.emit()
        navigate.assert_called_once_with("https://example.org/next", "", [])
        assert panel.engine == "Bing"
        for panel.engine, prefix in lookup.ENGINES.items():
            panel.site.setText("vector spaces")
            panel.site.returnPressed.emit()
            assert navigate.call_args.args[0] == prefix + "vector+spaces"
        panel.site.setText("file:///private/example")
        panel.site.returnPressed.emit()
        assert navigate.call_count == 1 + len(lookup.ENGINES)
    panel.site_menu()
    pump(100)
    assert "Copy URL" in [a.text() for a in app.activePopupWidget().actions()]
    app.activePopupWidget().close()
    assert not panel.browser.page().profile().isOffTheRecord()
    assert mw.web.width() >= 440 and panel.width() >= 380
    from aqt.qt import QEvent, QKeyEvent, Qt
    event = QKeyEvent(QEvent.Type.ShortcutOverride, Qt.Key.Key_Space, Qt.KeyboardModifier.NoModifier)
    assert addon.eventFilter(panel.browser, event) and event.isAccepted()
    for widget in (panel.site, panel.browser):
        widget.setFocus()
        assert panel.isAncestorOf(mw.focusWidget()), mw.focusWidget()
        with patch.object(addon, "handle_key") as handle:
            for key in (Qt.Key.Key_Space, Qt.Key.Key_1, Qt.Key.Key_4):
                event = QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier)
                assert addon.eventFilter(mw, event) and event.isAccepted()
            handle.assert_not_called()
    with patch.object(panel.browser, "triggerPageAction") as edit:
        for key, action in [("A", "SelectAll"), ("C", "Copy"), ("V", "Paste"), ("X", "Cut"), ("Z", "Undo")]:
            event = QKeyEvent(QEvent.Type.KeyPress, getattr(Qt.Key, "Key_" + key), Qt.KeyboardModifier.ControlModifier)
            assert addon.eventFilter(panel.browser, event)
            edit.assert_called_with(getattr(lookup.QWebEnginePage.WebAction, action))
        event = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Left, Qt.KeyboardModifier.ShiftModifier)
        assert not addon.eventFilter(panel.browser, event)
    page = QUrl("https://chatgpt.com/")
    panel.browser.setHtml('<textarea></textarea>', page)
    pump(500)
    panel.origin = "chatgpt.com"
    js("localStorage.setItem('test','persisted'); document.cookie='session=test; Secure'; "
       "document.addEventListener('paste', e => window.files=e.clipboardData.files.length)", panel.browser)
    image = Path(mw.col.media.dir()) / "test image.png"
    image.write_bytes(b"fixture")
    panel.images = lookup.attachments('<img src="test%20image.png"><img src="../private.png">', image.parent)
    assert len(panel.images) == 1
    panel.prompt = "Test draft"
    panel.start_fill()
    pump(900)
    assert js("document.querySelector('textarea').value", panel.browser) == "Test draft"
    assert js("window.files", panel.browser) == 1
    panel.images = []
    panel.browser.setHtml('<div id="prompt-textarea" contenteditable="true"><p>Explain this selection:</p><p>different word</p></div>', page)
    pump(250)
    panel.prompt = "Explain this.\n\nFocus on: obtained\n\nQuestion: Are these vectors independent?"
    panel.start_fill()
    pump(800)
    editor = "document.querySelector('#prompt-textarea')"
    assert js(editor + ".innerText", panel.browser).split() == panel.prompt.split()
    js(editor + ".innerText = 'Explain this selection: restored later'", panel.browser)
    pump(600)
    assert js(editor + ".innerText", panel.browser).split() == panel.prompt.split()
    with patch.object(panel.browser, "setUrl") as reload_page:
        panel.open_request(page.toString(), draft, [])
        reload_page.assert_not_called()
    pump(800)
    assert js(editor + ".innerText", panel.browser).split() == panel.prompt.split()
    js(editor + ".innerText = 'My own draft'", panel.browser)
    panel.start_fill()
    pump(800)
    assert js(editor + ".innerText", panel.browser) == "My own draft"
    panel.preferred = 9999
    panel.arrange()
    pump(100)
    assert mw.web.width() >= 440
    mw.resize(700, 700)
    pump(200)
    assert panel.width() == addon.native_host.width() and panel.grip.isHidden()
    assert panel.testAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
    assert panel.grab().toImage().pixelColor(2, 45) == panel.background
    panel.dismiss()
    pump(200)
    assert mw.web.width() == addon.native_host.width()
    addon.close_lookup()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    pump(700)
    with patch.object(lookup, "request", return_value=("about:blank", "", [])):
        addon.lookup("Claude", "", mw.reviewer.card)
    browser = addon.lookup_panel.browser
    browser.setHtml("<p>Reopened</p>", page)
    pump(600)
    assert js("localStorage.getItem('test')", browser) == "persisted"
    assert js("document.cookie", browser) == "session=test"
    addon.close_lookup()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    pump(300)
    print("Lookup checks passed")


def check_field_styles():
    assert js("""(() => {
        const fields = [...document.querySelectorAll('.editor [data-field]')];
        const tags = getComputedStyle(document.querySelector('.tagBox'));
        return fields.length >= 2 && fields.every(field => {
            const bar = field.parentElement.querySelector('.format:not([hidden])');
            const input = getComputedStyle(field);
            return tags.padding === input.padding && (bar
              ? getComputedStyle(bar).borderRadius === '5px 5px 0px 0px' &&
                input.borderRadius === '0px 0px 5px 5px' &&
                Math.abs(bar.getBoundingClientRect().bottom - field.getBoundingClientRect().top) < 1
              : input.borderRadius === '5px');
        });
    })()""")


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
    assert js("document.querySelectorAll('.row.parent').length") == 2, js("document.body.innerText")
    assert js("!!document.querySelector('.brand')", mw.toolbarWeb)
    if os.getenv("BA_TEST_DECK_SYNC"):
        assert endpoint
        mw.pm.profile.update(syncKey=auth.hkey, customSyncUrl=endpoint, syncMedia=False)
        mw.col.sync_collection(auth, False)
        mw.toolbar.update_sync_status()
        pump(500)
        assert not addon.sync_pending
        for _ in range(2):
            js("""window.syncFade = false;
                document.querySelector('.tabs [data-view=Sync]').addEventListener('transitionrun', e => {
                    if (e.propertyName === 'color') window.syncFade = true;
                }, {once:true})""")
            before = mw.col.decks.by_name("Knowledge Base")["collapsed"]
            click(".row.parent [data-expand]", wait=700)
            assert mw.col.decks.by_name("Knowledge Base")["collapsed"] != before
            assert mw.col.sync_status(auth).required
            assert addon.sync_pending
            assert js("window.syncFade")
            def check_color(active=False):
                for surface in (view, mw.toolbarWeb):
                    # The hidden reviewer toolbar pauses its transitions offscreen.
                    js("document.querySelector('.tabs .pending').getAnimations().forEach(a => a.finish())", surface)
                    expected = "rgb(255, 116, 26)" if active else js("""(() => {
                        const probe = document.createElement('span');
                        probe.style.color = 'color-mix(in srgb, var(--navfg) 75%, var(--hot))';
                        document.querySelector('.nav').append(probe);
                        const color = getComputedStyle(probe).color;
                        probe.remove();
                        return color;
                    })()""", surface)
                    for tag in ("svg", "span"):
                        color = js(f"getComputedStyle(document.querySelector('.tabs .pending {tag}')).color", surface)
                        assert color == expected, (tag, color, expected)
            check_color()
            addon.sync_status(True)
            pump(80)
            check_color(active=True)
            mw.col.sync_collection(auth, False)
            addon.sync_status(False)
            pump(500)
            assert not addon.sync_pending
        print("Deck sync checks passed")
        return
    if os.getenv("BA_TEST_LOOKUP"):
        return check_lookup(addon)
    from aqt.toolbar import SyncStatus
    for state in [SyncStatus.NORMAL_SYNC, SyncStatus.NO_CHANGES]:
        mw.toolbar.set_sync_status(SyncStatus(required=state))
        pump(50)
        for surface in [view, mw.toolbarWeb]:
            assert js("!!document.querySelector('.tabs .pending')", surface) == bool(state)
    shot("home")
    assert js("""(() => {
        const cells = [...document.querySelectorAll('.home .cells .cell')];
        return cells.every(cell => {
            const box = cell.getBoundingClientRect();
            return Math.abs(box.width - box.height) <= 1;
        });
    })()""")
    js("document.querySelector('.home .bottomStats').scrollIntoView()")
    pump(150)
    shot("home-heat")
    js("document.querySelector('.screen').scrollTop = 0")
    check_preferences(addon)
    assert js("!document.querySelector('.funFact')")
    # The first click must not need a bridge round trip or construct the list.
    js("""window.beforeBrowse = document.createElement;
          window.newBrowseNodes = 0;
          document.createElement = function(...args) {
            window.newBrowseNodes++;
            return beforeBrowse.apply(this, args);
          }""")
    click("[data-view=Browse]", wait=30)
    assert js("!!document.querySelector('.cardList [data-card]') && !!document.querySelector('.inspector [data-field]')")
    assert js("newBrowseNodes === 0"), js("newBrowseNodes")
    js("document.createElement = beforeBrowse")
    click("[data-view=Decks]")
    assert js("document.querySelector('.streak').textContent.trim()==='0'")
    from datetime import date, timedelta
    from betteranki.collection import deck_overview, snapshot

    def set_history(dashboard, days):
        day = date.fromisoformat(dashboard["history"]["today"]) - timedelta(days=days)
        dashboard["history"]["rows"] = [[day.isoformat(), 12, 900000, 0, 0, 0, 0, 12, 0, 12]]
        dashboard["history"]["future"] = [[1, 3, 30000], [days * 2 + 1, 1, 9000]]

    def seed_history(days):
        dashboard = snapshot(mw.col, [])
        set_history(dashboard, days)
        addon.send("update", dashboard)
        pump(200)

    def check_history():
        current_range = js("document.querySelector('.activity h2 .scheduleRange').textContent")
        assert " – " in current_range
        assert js("!!document.querySelector('[data-history=\"-1\"]:enabled')")
        click('[data-history="-1"]', wait=350)
        assert js("document.querySelector('.activity h2 .scheduleRange').textContent") != current_range
        assert js("!!document.querySelector('[data-history=\"-1\"]:disabled')")
        assert js("""(() => {
            const cell = document.querySelector('.heat .cell:last-child');
            cell.scrollIntoView({block: 'center'});
            return !cell.title && getComputedStyle(cell).outlineStyle === 'none';
        })()""")
        pump(80)
        js("document.querySelector('.heat .cell:last-child').dispatchEvent(new PointerEvent('pointerover', {bubbles:true}))")
        pump(150)
        assert js("""(() => {
            const tip = document.querySelector('#dayTooltip');
            const box = tip.getBoundingClientRect();
            return tip.textContent.includes('12 reviews · 15 min') && box.left >= 0 && box.right <= innerWidth;
        })()""")
        shot("history")
        click('[data-history="1"]', wait=350)
        assert js("!document.querySelector('#dayTooltip')")
        for expected in ["3 due · ≈ 30s", "0 due · ≈ 0 min", "1 due · ≈ 9s"]:
            click('[data-history="1"]', wait=85)
            assert js("document.querySelector('.heat .cell').dataset.details") == expected
        pump(250)
        js("document.querySelector('.heat .cell').dispatchEvent(new PointerEvent('pointerover', {bubbles:true}))")
        pump(150)
        assert js("document.querySelector('#dayTooltip').textContent.includes('1 due · ≈ 9s')")
        shot("schedule-" + str(js("document.querySelectorAll('.heat .cell').length")))
        assert js("document.querySelector('[data-history=\"1\"]').disabled")
        for _ in range(3):
            click('[data-history="-1"]', wait=75)
        pump(250)

    assert js("!!document.querySelector('[data-history=\"-1\"]:disabled')")
    assert js("document.querySelectorAll('.bottomStats .heat .cell').length") == 365
    seed_history(365)
    check_history()
    addon.refresh()
    pump(350)
    assert mw.web.isHidden() and mw.bottomWeb.isHidden() and mw.toolbarWeb.isHidden()
    assert js("!!document.querySelector('.decktable')")
    click(".brand")
    from unittest.mock import patch
    with patch("betteranki.desktop.QDesktopServices") as services:
        click(".github")
        services.openUrl.assert_called_once()
        assert js("document.querySelector('#message')?.textContent.length > 0")
    click('[data-category="MCP server"]')
    check_mcp(addon)
    click("[data-category=General]")
    assert js("!document.querySelector('[data-toggle-pref=showXP]').checked")
    click("[data-toggle-pref=showXP]")
    click("[data-view=Decks]")
    assert js("document.querySelectorAll('.xpPanel progress').length") == 2
    dashboard = snapshot(mw.col, [], show_xp=True)
    dashboard["xp"].update(level=38, total=143199, floor=136900, next=144400)
    dashboard["xp"]["points"]["reviews"] = 143199
    daily = dashboard["xp"]["daily"]
    daily["progress"] = daily["target"]
    addon.send("update", dashboard)
    pump(150)
    assert js("!!document.querySelector('.xpDaily svg')")
    shot("xp-decks")
    mw.resize(420, 800)
    pump(200)
    assert js("document.querySelector('.xpPanel').scrollWidth <= document.querySelector('.xpPanel').clientWidth")
    shot("xp-narrow")
    mw.resize(1280, 860)
    pump(200)
    click("[data-challenges]")
    assert js("document.querySelector('.challengeList').textContent.trim()") == "No past challenges"
    click("#popup [data-dismiss]")
    old = (mw.col.sched.day_cutoff - 30 * 86400 - 3600) * 1000
    mw.col.db.execute("insert into revlog values (?,?,?,?,?,?,?,?,?)",
                      old, 501, 0, 4, 1, 1, 0, 1000, 1)
    click("[data-challenges]")
    assert js("document.querySelectorAll('.challengeList progress').length") == 14
    shot("challenges")
    mw.setMinimumSize(320, 400)
    mw.resize(320, 620)
    pump(200)
    assert js("['#popup', '.challengeList'].every(s => {const e=document.querySelector(s); return e.scrollWidth <= e.clientWidth})")
    assert js("window.innerWidth") == 320
    shot("challenges-small-screen")
    js("document.querySelector('.challengeList').scrollTop = 100000")
    pump(400)
    assert js("document.querySelectorAll('.challengeList progress').length") == 28
    click("#popup [data-dismiss]")
    mw.resize(1280, 860)
    pump(200)
    mw.col.db.execute("delete from revlog where id=?", old)
    click("[data-xp]")
    assert js("document.querySelectorAll('#popup[open] .xpBreakdown .xpLine').length") == 6
    assert js("document.querySelectorAll('.rankTile').length") == 25
    assert js("document.querySelectorAll('.rankTile.locked').length") == 17
    assert js("!document.querySelector('[data-xp]').hasAttribute('title')")
    assert js("document.querySelector('.rankTrack').scrollLeft > 0")
    shot("xp-breakdown")
    position = js("document.querySelector('.rankTrack').scrollLeft")
    click(".rankSlider button:last-child", wait=500)
    assert js("document.querySelector('.rankTrack').scrollLeft") > position
    click(".rankSlider button:first-child", wait=500)
    assert abs(js("document.querySelector('.rankTrack').scrollLeft") - position) < 2
    mw.resize(320, 620)
    pump(200)
    assert js("document.querySelector('#popup').scrollWidth <= document.querySelector('#popup').clientWidth")
    shot("xp-breakdown-narrow")
    mw.resize(1280, 860)
    pump(200)
    click("#popup [data-dismiss]")
    click("[data-view=Stats]")
    assert js("!!document.querySelector('.details .xpPanel')")
    shot("xp-stats")
    assert js("""(() => {
        const rect = s => document.querySelector(s).getBoundingClientRect();
        const activity = rect('.details .activity');
        const gap = rect('.habits').top - activity.bottom;
        return Math.abs(activity.top - rect('.details .xpPanel').bottom - gap) < 1 &&
            Math.abs(rect('.ratings').left - rect('.habits').right - gap) < 1;
    })()""")
    click(".brand")
    click("[data-toggle-pref=showXP]")
    click("[data-view=Decks]")
    assert js("!document.querySelector('.xpPanel')")
    click(".brand")
    assert not js("document.querySelector('[data-toggle-pref=hideStudyNav]').checked")
    assert js("document.querySelector('[data-pref=autoSyncMinutes][aria-pressed=true]').dataset.value") == "never"
    assert not addon.sync_timer.isActive()
    for minutes in (5, 15, 60):
        click(f'[data-pref=autoSyncMinutes][data-value="{minutes}"]')
        assert addon.sync_timer.isActive() and addon.sync_timer.interval() == minutes * 60_000
        assert mw.addonManager.getConfig("betteranki")["autoSyncMinutes"] == str(minutes)
    click("[data-pref=autoSyncMinutes][data-value=never]")
    assert not addon.sync_timer.isActive()
    assert js("!document.querySelector('[data-toggle-pref=showFacts]').checked")
    click("[data-toggle-pref=showFacts]")
    assert mw.addonManager.getConfig("betteranki")["showFacts"]
    click("[data-view=Decks]")
    from betteranki.facts import LANGS, catalog

    stories = catalog()
    story_count = len(stories)
    history_limit = min(50, story_count // 2)
    first = js("document.querySelector('.funFact p').textContent")
    assert first in {phrases[LANGS.index("en")] for _, phrases in stories}
    assert js("getComputedStyle(document.querySelector('.funFact h3')).fontWeight === '500'")
    # Start with the initial display so the first selections span one round.
    assert js("""((count, historyLimit) => {
        const button = document.querySelector('[data-next-fact]');
        const text = document.querySelector('.funFact p');
        const sequence = [text.textContent];
        for (let i = 0; i < count * 2; i++) {
            button.click();
            if (sequence.slice(-historyLimit).includes(text.textContent)) return false;
            sequence.push(text.textContent);
        }
        return new Set(sequence.slice(0, count)).size === count;
    })""" + f"({story_count}, {history_limit})")
    pump(500)
    recent = mw.pm.profile["betterankiFacts"]
    assert len(recent) == min(50, 1 + story_count * 2)
    assert len(set(recent[-history_limit:])) == history_limit
    # Read through a separate connection without forcing a save in the test.
    reopened = ProfileManager(root)
    reopened.setupMeta()
    try:
        reopened.load("Test")
        restored = reopened.profile["betterankiFacts"]
        assert restored == recent
    finally:
        reopened.db.close()
    mw.pm.profile["betterankiFacts"] = restored
    addon.stop()
    # Observe the first dashboard insertion before asynchronous ranking can finish.
    from aqt.qt import QWebEngineScript
    probe = QWebEngineScript()
    probe.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
    probe.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
    probe.setSourceCode("""new MutationObserver((changes, observer) => {
        if (!document.querySelector('.home')) return;
        window.firstFact = !!document.querySelector('.funFact p')?.textContent;
        observer.disconnect();
    }).observe(document, {subtree: true, childList: true})""")
    view.page().scripts().insert(probe)
    addon.start()
    pump(1200)
    view.page().scripts().remove(probe)
    assert js("window.firstFact && !!document.querySelector('.funFact p')")
    after_reload = mw.pm.profile["betterankiFacts"]
    assert after_reload[:-1] == recent[1:]
    assert after_reload[-1] not in recent[-history_limit:]
    recent = mw.pm.profile["betterankiFacts"]
    click(".brand")
    click("[data-value=it]")
    click("[data-view=Decks]")
    assert mw.pm.profile["betterankiFacts"][-1] not in recent[-history_limit:]
    italian = js("document.querySelector('.funFact p').textContent")
    assert italian in {phrases[LANGS.index("it")] for _, phrases in stories}
    click(".brand")
    click("[data-value=en]")
    click("[data-view=Decks]")
    mw.resize(320, 620)
    pump(200)
    assert js("document.querySelector('.funFact').scrollWidth <= document.querySelector('.funFact').clientWidth")
    mw.resize(1280, 860)
    pump(200)
    click(".brand")
    click("[data-toggle-pref=showFacts]")
    assert js("document.querySelector('[data-pref=showRemaining][aria-pressed=true]').dataset.value") == "hover"
    for mode in ("always", "never", "hover"):
        click(f"[data-pref=showRemaining][data-value={mode}]")
        assert addon.conf["showRemaining"] == mode
    for pref in ("showRecents",):
        selector = f'[data-toggle-pref="{pref}"]'
        assert js(f"document.querySelector('{selector}').checked")
        click(selector)
        assert addon.conf[pref] is False
        click(selector)
        assert addon.conf[pref] is True
    click("[data-value=dark][data-pref=theme]")
    from aqt.addons import AddonsDialog
    from aqt.preferences import Preferences
    from aqt.progress import ProgressDialog
    from aqt.qt import QMessageBox, QTimer, QWebEngineScript

    from betteranki.desktop import PALETTES

    assert js("document.querySelector('[data-pref=accent][aria-pressed=true]').dataset.value") == "orange"
    progress = ProgressDialog(mw)
    progress.show()
    for mode in ("light", "dark"):
        click(f"[data-value={mode}][data-pref=theme]", wait=100)
        dark = mode == "dark"
        for color in ("blue", "green", "yellow", "purple", "orange"):
            click(f"[data-pref=accent][data-value={color}]", wait=100)
            assert mw.addonManager.getConfig("betteranki")["accent"] == color
            palette = PALETTES[color]
            assert js("document.querySelector('[data-pref=accent][aria-pressed=true]').dataset.value") == color
            assert js("""document.querySelector('.brandMark img').src ===
                document.querySelector('[data-pref=icon][data-value=match] img').src""")
            for role in ("hot", "accent-text", "paint", "count-mature"):
                style = "getComputedStyle(document.querySelector('#swiss'))"
                assert js(f"{style}.getPropertyValue('--{role}').trim()") == palette[role][dark]
            assert palette["native"][dark] in progress.styleSheet()
            assert palette["progress"][dark] in progress.styleSheet()
            if color == "blue":
                shot("accent-" + mode)
    progress.hide()
    progress.deleteLater()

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
    from aqt.qt import QMenu, QPoint, QRect
    from aqt.utils import GetTextDialog, tr

    menu = QMenu(mw)
    aqt.gui_hooks.deck_browser_will_show_options_menu(menu, 1)
    assert "#ff603d" in menu.styleSheet()
    for label in ("Rename", "Options", "Export", "Delete"):
        menu.addAction(label)
    bounds = QRect(mw.mapToGlobal(QPoint()), mw.size()).intersected(mw.screen().availableGeometry())
    bounds.adjust(8, 8, -8, -8)
    for anchor in (bounds.topLeft(), bounds.topRight(), bounds.bottomLeft(), bounds.bottomRight()):
        with patch("betteranki.desktop.QCursor") as cursor:
            cursor.pos.return_value = anchor
            menu.popup(anchor)
            pump(30)
            assert bounds.contains(menu.geometry()), (bounds, menu.geometry())
            menu.hide()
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
    click("[data-pref=accent][data-value=green]")
    assert js("getComputedStyle(document.documentElement).getPropertyValue('--ba-accent').trim()", options.web) == PALETTES["green"]["native"][1]
    click("[data-pref=accent][data-value=orange]")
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
    click("[data-category=Study]")
    shot("study-dark")
    click("[data-category=Shortcuts]")
    shot("keys-dark")
    mw.resize(320, 620)
    pump(200)
    shot("keys-narrow")
    assert js("document.querySelector('.settings').scrollWidth <= document.querySelector('.settings').clientWidth")
    mw.resize(1280, 860)
    pump(150)
    click("[data-category=General]")
    assert js("document.querySelector('[data-value=default]').getAttribute('aria-pressed') === 'true'")
    assert js("document.querySelector('[data-value=default] img').naturalWidth > 0")
    from aqt import sync as native_sync
    native_sync.tooltip(parent=mw, msg=tr.sync_collection_complete())
    pump(80)
    assert js("document.querySelector('#message')?.textContent.length > 0")
    js("document.querySelector('#preferences .infoButton').dispatchEvent(new PointerEvent('pointerover',{bubbles:true}))")
    pump(260)
    assert js("!!document.querySelector('#dayTooltip.infoTip')")
    click("[data-value=match]")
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
        ("pt", "Configurações"),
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
    assert js("document.querySelector('[data-drop=period]').textContent.trim()") == "Yearly"
    click("[data-drop=period]")
    assert js("""(() => {
        const menu = document.querySelector('.dropmenu:popover-open');
        const trigger = menu.previousElementSibling;
        for (const x of ['left', 'right']) for (const y of ['top', 'bottom']) {
            trigger.style.cssText = 'position:fixed;width:100px;' + x + ':0;' + y + ':0';
            window.dispatchEvent(new Event('resize'));
            const r = menu.getBoundingClientRect();
            if (r.left < 7 || r.top < 7 || r.right > innerWidth - 7 || r.bottom > innerHeight - 7) return false;
        }
        trigger.removeAttribute('style');
        window.dispatchEvent(new Event('resize'));
        return true;
    })()""")
    shot("stats")
    assert not js("!!document.querySelector('[data-choice=\"0\"]')")
    click('[data-choice="30"]')
    click("[data-view=Decks]")
    click("[data-view=Stats]")
    assert js("document.querySelectorAll('.details .heat .cell').length") == 30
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
    assert js("getComputedStyle(document.querySelector('.details .hint')).fontWeight === '500'")
    assert js("getComputedStyle(document.querySelector('.details')).paddingBottom === '88px'")
    assert js("document.querySelector('.forecastHead').textContent.includes('Reviews forecast')")
    assert js("document.querySelectorAll('.hours .bin').length === 24")
    assert js("document.querySelectorAll('.difficulty .bin').length === 20")
    assert js("document.querySelectorAll('.cardKey div').length === 8")
    assert js("document.querySelector('.cardMix svg').getBoundingClientRect().height > 100")
    assert js("document.querySelectorAll('.retention .trend').length === 3")
    assert js("document.querySelectorAll('.forecastDay').length === 21")
    assert js("document.querySelectorAll('.forecastDay i').length === 84")
    assert js("document.querySelector('.forecastBars').offsetHeight > 100")
    click('[data-forecast="1"]')
    assert js("document.querySelector('.forecastHead').textContent.includes('Time forecast')")
    assert js("document.querySelector('.forecastDay').dataset.info.includes('min') || document.querySelector('.forecastDay').dataset.info.includes('s')")
    click("[data-picker=scope]")
    assert js("document.querySelector('.options .chosen .name').dataset.deck === ''")
    shot("scope-all")
    click('.options .name:not([data-deck=""])')
    click("[data-picker=scope]")
    assert js("""(() => {
        const all = document.querySelector('.options [data-deck=""]');
        const deck = document.querySelector('.options .chosen .name');
        return deck.dataset.deck !== '' && !all.closest('.chosen') &&
            getComputedStyle(all).fontWeight === getComputedStyle(deck).fontWeight;
    })()""")
    click("#popup [data-dismiss]")
    click("[data-view=Decks]")
    click("[data-view=Stats]")
    assert js(
        "document.querySelector('.details .title p').textContent.includes('Knowledge Base')"
    )
    click("[data-view=Browse]")
    assert js("document.querySelector('[data-drop=size]').textContent.trim() === 'Show 50'")
    click("[data-drop=size]")
    click('[data-choice="25"]')
    click("[data-check=duplicates]")
    assert js("document.querySelectorAll('[data-card]').length === 18")
    click("[data-check=inconsistencies]")
    assert js("document.querySelectorAll('.qualityFilter .on').length === 2")
    assert js("""document.querySelectorAll('.qualityFilter [data-check]:not([data-info]):not([title]) + .infoButton[data-info]').length === 3""")
    shot("browse-checks")
    assert js("""(() => {
        const row = document.querySelector('.qualityFilter:has(.on)');
        const style = getComputedStyle(row);
        return parseFloat(style.borderTopRightRadius) > 0 && style.boxShadow !== 'none' &&
            style.backgroundColor === getComputedStyle(document.querySelector('aside > .on')).backgroundColor;
    })()""")
    assert js("document.querySelectorAll('[data-card]').length === 18")
    click("[data-check=duplicates]")
    assert js("!!document.querySelector('.cardList .empty')")
    click("[data-check=inconsistencies]")
    click("[data-view=Decks]")
    click("[data-view=Browse]")
    assert js("document.querySelector('[data-drop=size]').textContent.trim() === 'Show 25'")
    assert js("!!document.querySelector('.inspector [data-field]')")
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
    mw.col.media.write_data("diagram.svg", b'<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32"><circle r="8"/></svg>')
    js("""sample.innerHTML='<img src="diagram.svg">';
        sample.dispatchEvent(new Event('input',{bubbles:true}))""")
    click("[data-mode]", wait=500)
    assert js("document.querySelector('.fieldPreview img')?.naturalWidth === 32")
    assert js("getComputedStyle(document.querySelector('.fieldPreview img')).borderRadius === '5px'")
    click("[data-mode]")
    click("[data-picker=edit]")
    shot("picker")
    js(
        """let input=document.querySelector('#lookup');input.value='Python';input.dispatchEvent(new Event('input',{bubbles:true}))"""
    )
    assert js("document.querySelector('.options mark').textContent === 'Python'")
    click(".options .branch:last-child .name")
    js(
        """document.querySelectorAll('[data-field]').forEach((el,i)=>{el.innerText='New field '+i;el.dispatchEvent(new Event('input',{bubbles:true}))})"""
    )
    js(
        """let tags=document.querySelector('#tags');tags.value='Course::Math tmp COURSE::Math final';tags.dispatchEvent(new Event('input',{bubbles:true}))"""
    )
    assert js("document.querySelectorAll('.tagChip').length") == 2
    check_field_styles()
    assert js("""(() => {
        const chip = getComputedStyle(document.querySelector('.tagChip'));
        return getComputedStyle(document.querySelector('.tagBox')).alignItems === 'baseline' &&
            chip.fontSize === getComputedStyle(document.querySelector('#tags')).fontSize &&
            chip.borderWidth === '0px' && chip.padding === '3px 6px 3px 9px' &&
            chip.backgroundColor !== getComputedStyle(document.querySelector('.tagBox')).backgroundColor;
    })()""")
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
        """(()=>{let s=document.querySelector('.splitter:not(.sideSplit)'),panel=document.querySelector('.inspector'),w=panel.offsetWidth;s.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowLeft',bubbles:true}));return panel.offsetWidth>w})()"""
    )
    assert js("""(()=>{
        const s=document.querySelector('.sideSplit'), panel=document.querySelector('aside'), w=panel.offsetWidth;
        s.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight',bubbles:true}));
        return panel.offsetWidth>w;
    })()""")
    shot("browse")
    check_field_styles()
    assert js("""['.browseSearch', '.fieldPreview', '.tagBox'].every(
        selector => getComputedStyle(document.querySelector(selector)).borderRadius === '5px')""")
    assert js("getComputedStyle(document.querySelector('.headers button')).fontWeight === '500'")
    assert js("""(()=>{
        const aside=document.querySelector("aside").getBoundingClientRect();
        const item=document.querySelector("aside > button").getBoundingClientRect();
        return Math.abs(item.left-(aside.right-item.right))<=1;
    })()""")
    click("aside .twisty")
    js("window.sidebar=document.querySelector('aside')")
    click("aside .branch .name")
    assert js("sidebar===document.querySelector('aside')")
    shot("browse-selected")
    assert js("""(() => {
        const all = document.querySelector('aside > [data-deck]');
        const chosen = document.querySelector('aside .branch.chosen');
        return [...document.querySelectorAll('aside .branch')].every(row => row.offsetHeight === all.offsetHeight) &&
            getComputedStyle(chosen).backgroundColor === getComputedStyle(document.querySelector('aside > .on')).backgroundColor;
    })()""")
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
    dashboard_box = view.geometry()
    study_colors = """(() => {
        const button = document.querySelector('[data-start]');
        return [getComputedStyle(button).backgroundColor, getComputedStyle(button).color,
                getComputedStyle(button.querySelector('svg')).color];
    })()"""
    assert js("!document.querySelector('.nav [data-info], [data-start][data-info]')")
    home_colors = js(study_colors)
    addon.message("Sync complete")
    pump(180)
    assert js("getComputedStyle(document.querySelector('#message')).bottom") == "21px"
    selected = js("document.querySelector('.row .name').dataset.deck")

    find_key = "metaKey" if sys.platform == "darwin" else "ctrlKey"
    js(f"document.body.dispatchEvent(new KeyboardEvent('keydown', {{key:'d', {find_key}:true, bubbles:true}}))")
    assert js("document.activeElement.matches('#ba-finder input')")
    assert js("""(() => {
        const input = document.activeElement;
        input.value = '___missing___';
        input.dispatchEvent(new Event('input'));
        if (document.querySelector('#ba-matches [role=option]')) return false;
        input.value = BA.finderData().items.find(item => item.id === document.querySelector('.row .name').dataset.deck).name;
        input.dispatchEvent(new Event('input'));
        return document.querySelector('#ba-matches [aria-selected=true]').dataset.id;
    })()""") == selected
    pump(250)
    shot("finder")
    js("document.activeElement.dispatchEvent(new KeyboardEvent('keydown', {key:'Escape', bubbles:true}))")
    assert js("!document.querySelector('#ba-finder') && !!document.querySelector('.home')")

    def with_history(col, deck):
        result = deck_overview(col, deck)
        set_history(result, 365)
        return result

    with patch("betteranki.collection.deck_overview", side_effect=with_history):
        js("BA.navigate('Find')")
        js("""(() => {
            const input = document.activeElement;
            input.value = 'knowledge base';
            input.dispatchEvent(new Event('input'));
            input.dispatchEvent(new KeyboardEvent('keydown', {key:'ArrowDown', bubbles:true}));
            input.dispatchEvent(new KeyboardEvent('keydown', {key:'ArrowUp', bubbles:true}));
        })()""")
        click("#ba-matches [aria-selected=true]")
    assert mw.state == "deckBrowser"
    assert js("document.querySelector('.deckStudy [data-start]').dataset.start") == selected
    assert js("document.querySelectorAll('.deckMix strong').length") == 3
    assert js("""(() => {
        const msg = document.querySelector('#message');
        if (getComputedStyle(msg).bottom !== '21px') return false;
        if (matchMedia('(prefers-reduced-motion: reduce)').matches) return true;
        const animation = msg.getAnimations()[0];
        animation.pause();
        animation.currentTime = 120;
        const top = msg.getBoundingClientRect().top;
        animation.currentTime = 60;
        if (msg.getBoundingClientRect().top !== top || getComputedStyle(msg).opacity >= 1) return false;
        animation.currentTime = 3900;
        const shift = msg.getBoundingClientRect().top - top;
        const opacity = Number(getComputedStyle(msg).opacity);
        animation.play();
        return shift > 0 && shift < 8 && opacity > 0 && opacity < 1;
    })()""")
    assert js("document.querySelectorAll('.deckMetrics strong').length") == 3
    assert js("document.querySelectorAll('.deckOverview .heat .cell').length") == 365
    assert js(study_colors) == home_colors
    assert js("""(() => {
        const box = s => document.querySelector(s).getBoundingClientRect();
        const heat = box('.heat'), bar = box('.mixBar');
        return Math.abs(heat.left - bar.left) < 1 && Math.abs(heat.width - bar.width) < 1 &&
            box('.mets').top > heat.bottom && box('.metric:first-child').top === box('.metric:last-child').top;
    })()""")
    assert js("""(() => {
        const box = s => document.querySelector(s).getBoundingClientRect();
        const keys = box('.deckStudy span'), button = box('.deckStudy button');
        return Math.abs(button.top - keys.bottom - 8) < 1 &&
            Math.abs(keys.left + keys.right - button.left - button.right) < 2;
    })()""")
    shot("deck-overview")
    mw.resize(1280, 1150)
    pump(200)
    assert js("""(() => {
        const box = s => document.querySelector(s).getBoundingClientRect();
        const above = box('.deckSummary').top - box('.screen').top;
        const below = box('.deckStudy').top - box('.bottomStats').bottom;
        return above >= 24 && above <= 34 && below > above;
    })()""")
    shot("deck-tall")
    mw.resize(1280, 860)
    pump(200)
    check_history()
    mw.resize(320, 620)
    pump(200)
    assert js("document.querySelector('.screen').scrollWidth <= innerWidth")
    assert js("""(() => {
        const bar = document.querySelector('.deckStudy');
        const screen = document.querySelector('.screen');
        screen.scrollTop = 0;
        const before = bar.getBoundingClientRect();
        screen.scrollTop = screen.scrollHeight;
        const after = bar.getBoundingClientRect();
        return screen.scrollTop > 0 && Math.abs(before.top - after.top) < 1 &&
            Math.abs(after.bottom - innerHeight) < 1 &&
            after.width === screen.clientWidth && getComputedStyle(bar).backgroundColor ===
            getComputedStyle(document.querySelector('#swiss')).backgroundColor &&
            document.querySelector('.mets').getBoundingClientRect().bottom <= after.top &&
            Array.from(bar.querySelectorAll('kbd'), k => k.textContent).join('/') === 'Space/Enter';
    })()""")
    shot("deck-narrow")
    mw.resize(1280, 860)
    pump(200)
    js("document.body.dispatchEvent(new KeyboardEvent('keydown', {key:' ', bubbles:true}))")
    pump(800)
    assert addon.pages.currentWidget() is addon.native_host and not addon.pending_study
    current_card = mw.reviewer.card.id
    addon.find_deck()
    pump(250)
    assert js("document.activeElement.matches('#ba-finder input')", mw.web)
    js("document.activeElement.dispatchEvent(new KeyboardEvent('keydown', {key:'Escape', bubbles:true}))", mw.web)
    pump(150)
    assert not addon.finding and mw.state == "review" and mw.reviewer.card.id == current_card
    assert js("document.querySelectorAll('.recent .go').length") == 1
    assert dashboard_parked()
    assert addon.native_host.geometry() == dashboard_box
    assert js("""(() => {
        const trail = document.querySelector('#ba-trail');
        const back = trail.querySelector('button');
        const leaf = trail.querySelector('.ba-path');
        const tip = document.querySelector('#ba-deck-tip');
        const name = [...tip.textContent.split(" › ").at(-1)];
        if (leaf.title || !name.length || tip.role !== 'tooltip') return false;
        const expected = name.slice(0, 20).join("") + (name.length > 20 ? "..." : "");
        const box = trail.getBoundingClientRect();
        return leaf.textContent === expected && Math.abs(back.getBoundingClientRect().left - box.left) < 1 &&
            Math.abs(leaf.getBoundingClientRect().right - box.right) < 1 &&
            [back, leaf].every(el => getComputedStyle(el).fontWeight === '400');
    })()""", mw.web)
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
        """(()=>{const q=document.querySelector('#qa').getBoundingClientRect(), trail=document.querySelector('#ba-trail').getBoundingClientRect();return Math.abs(q.top-trail.bottom)<2 && window.scrollY===0})()""",
        mw.web,
    )
    # A note type can constrain the body while the window is much wider.
    js("""document.head.insertAdjacentHTML('beforeend',
        '<style>.card {max-width:1024px;margin:32px auto;padding:0 20px}</style>')""", mw.web)
    def check_center():
        assert js("""['#qa','#ba-trail'].every(selector => {
            const box = document.querySelector(selector).getBoundingClientRect();
            return box.width <= (selector === "#qa" ? 840 : 936) && Math.abs(box.left + box.right - innerWidth) <= 1;
        })""", mw.web)
    check_center()
    assert js("""(() => {
        const root = document.documentElement;
        const qa = document.querySelector('#qa');
        const before = qa.getBoundingClientRect();
        const spacer = document.createElement('div');
        spacer.style.height = '110vh';
        document.body.append(spacer);
        const after = qa.getBoundingClientRect();
        spacer.remove();
        return getComputedStyle(root).scrollbarWidth === 'thin' &&
            before.left === after.left && before.width === after.width;
    })()""", mw.web)
    assert js("document.querySelectorAll('#ba-counts .current').length === 1", mw.bottomWeb)
    assert js("getComputedStyle(document.querySelector('#ba-counts')).opacity === '0'", mw.bottomWeb)
    shot("question")
    assert mw.state == "review"
    addon.mcp.start()
    current = mcp_call(addon, "get_current_card")
    assert current["id"] == str(mw.reviewer.card.id) and current["question"]
    assert current["side"] == "question" and "answer" not in current
    assert addon.mcp.counts["get_current_card"] == 2
    def button_box(selector):
        return js(f"""(() => {{
            const box = document.querySelector('{selector}').getBoundingClientRect();
            return [box.height, innerHeight - box.bottom].join(',');
        }})()""", mw.bottomWeb)

    def check_card_typography():
        assert js("""(() => {
            const qa = document.querySelector('#qa');
            const rendered = getComputedStyle(qa);
            const template = getComputedStyle(document.body);
            return ['fontFamily', 'fontSize', 'fontWeight', 'lineHeight', 'textAlign']
                .every(property => rendered[property] === template[property])
                && rendered.paddingTop === '18px'
                && !qa.querySelector('.ba-front, .ba-back');
        })()""", mw.web)

    check_card_typography()
    check_leading_paragraph()
    reveal_box = button_box("#ansbut")
    from aqt.qt import QEvent, QKeyEvent, Qt
    def review_space():
        event = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Space, Qt.KeyboardModifier.NoModifier)
        assert addon.eventFilter(mw.web, event)
        pump(500)
    review_space()
    check_card_typography()
    assert js("document.documentElement.scrollHeight > innerHeight && window.scrollY===0", mw.web), js(
        "[document.documentElement.scrollHeight, innerHeight, scrollY, document.querySelector('#qa').innerText.slice(-100), document.querySelector('#answer')?.style.scrollMarginTop]", mw.web
    )
    assert reveal_box == "52,28", reveal_box
    assert reveal_box == button_box("[data-ease]"), (reveal_box, button_box("[data-ease]"))
    check_center()
    shot("answer")
    if endpoint:
        card_id = mw.reviewer.card.id
        with (
            patch.object(mw.pm, "sync_auth", return_value=auth),
            patch.object(mw.pm, "media_syncing_enabled", return_value=False),
            patch.object(mw.col, "sync_collection", wraps=mw.col.sync_collection) as review_sync,
        ):
            click(".tabs [data-view=Sync]", mw.toolbarWeb)
            for _ in range(100):
                if not addon.busy():
                    break
                pump(50)
            review_sync.assert_called_once()
            assert not addon.busy() and not mw.col.sync_status(auth).required
            assert mw.state == "review" and mw.reviewer.state == "answer"
            assert mw.reviewer.card.id == card_id
            print("Verified local sync from the reviewer toolbar")
    current = mcp_call(addon, "get_current_card")
    assert current["side"] == "answer" and current["answer"]
    addon.mcp.stop()
    assert js(
        """document.querySelector('#middle button').getBoundingClientRect().top>=35""",
        mw.bottomWeb,
    )
    assert js(
        """document.querySelector('.nobold').getBoundingClientRect().height>10""",
        mw.bottomWeb,
    )
    assert js(
        """(()=>{const box=s=>document.querySelector(s).getBoundingClientRect();return box('#ba-trail').left < box('#qa').left && box('#ba-trail').right > box('#qa').right})()""",
        mw.web,
    )
    print("ratings", js("document.body.innerText", mw.bottomWeb))
    assert js("""Array.from(document.querySelectorAll('[data-ease]'), (button, index) => {
        const labelRange = document.createRange();
        labelRange.selectNode(button.firstChild);
        const label = labelRange.getBoundingClientRect();
        const interval = button.querySelector('.nobold').getBoundingClientRect();
        const box = button.getBoundingClientRect();
        const centered = rect => Math.abs(rect.left + rect.right - box.left - box.right) <= 2;
        return button.dataset.info.split(' / ')[0] === String(index + 1)
            && getComputedStyle(button, '::after').content === 'none'
            && centered(label) && centered(interval)
            && Math.abs(label.top + interval.bottom - box.top - box.bottom) <= 2;
    })""", mw.bottomWeb) == [True] * 4
    addon.conf["passFail"] = True
    addon.appearance()
    visible_ratings = """Array.from(document.querySelectorAll('[data-ease]'))
        .filter(b => b.offsetWidth).map(b => [b.dataset.ease, b.firstChild.nodeValue])"""
    assert js(visible_ratings, mw.bottomWeb) == [["1", "Fail"], ["3", "Pass"]]
    for ease in (2, 4):
        mw.reviewer._answerCard(ease)
        assert mw.reviewer.state == "answer"
    review_space()
    assert mw.col.db.scalar("select count(*) from revlog") == 1
    assert mw.col.db.scalar("select ease from revlog") == 3
    addon.conf["passFail"] = False
    addon.appearance()
    from threading import Event
    from unittest.mock import patch

    # Returning should reveal the prepared dashboard even with a slow query.
    assert js("!!(window.preparedRecent = document.querySelector('.recent'))")
    release = Event()
    def delayed_snapshot(col, recent, **kwargs):
        release.wait(2)
        return snapshot(col, recent, **kwargs)

    with patch("betteranki.collection.snapshot", side_effect=delayed_snapshot):
        click("#ba-trail button", mw.web, 120)
        assert addon.pages.currentWidget() is addon.native_host and mw.web.isVisible()
        assert addon.pending_page == "Decks" and addon.cover is None
        release.set()
        pump(500)
    assert addon.cover is None
    due_tree = mw.col.sched.deck_due_tree()
    expected = [sum(getattr(node, field) for node in due_tree.children)
                for field in ("review_count", "new_count", "learn_count")]
    assert js("Array.from(document.querySelectorAll('.qnum'), el => parseInt(el.textContent))") == expected
    assert addon.native_host.isHidden() and view.geometry() == dashboard_box
    assert js("document.querySelectorAll('.recent .go').length") == 1
    assert js("getComputedStyle(document.querySelector('.recent h3')).fontWeight") == "500"
    assert js("""(() => {
        const deck = document.querySelector('.recent .go');
        deck.querySelector('span').dispatchEvent(new PointerEvent('pointerover', {bubbles:true}));
        return !document.querySelector('#dayTooltip.deckTip');
    })()""")
    pump(330)
    assert js("!document.querySelector('#dayTooltip.deckTip')")
    pump(220)
    assert js("""(() => {
        const deck = document.querySelector('.recent .go');
        const tip = document.querySelector('#dayTooltip.deckTip');
        deck.dispatchEvent(new PointerEvent('pointerout', {bubbles:true}));
        return !deck.title && !!tip && tip.textContent === deck.dataset.deckTip && !tip.isConnected;
    })()""")
    click(".recent .go")
    assert js("document.querySelector('.deckStudy [data-start]').dataset.start") == selected
    for trigger in (".deckOverview [data-view=Stats]", ".tabs [data-view=Stats]"):
        if trigger.startswith(".tabs"):
            if not js("!!document.querySelector('.row.child')"):
                click(".row.parent [data-expand]")
            click(".row.child .name")
        path = js("document.querySelector('.deckHeading h1').textContent")
        click(trigger, wait=450)
        picked = js("document.querySelector('[data-picker=scope]').dataset.deckTip")
        assert picked == path, (trigger, picked, path)
        click(".tabs [data-view=Decks]")
    click(".brand")
    click("[data-pref=accent][data-value=purple]")
    assert js("document.querySelector('[data-toggle-pref=showDeckOverview]').checked")
    click("[data-toggle-pref=showDeckOverview]")
    assert mw.addonManager.getConfig("betteranki")["showDeckOverview"] is False
    click(".tabs [data-view=Decks]")
    # Hold the first reveal until we can inspect the exact frame being handed off.
    from aqt import gui_hooks

    def math_question(text, card, kind):
        return text + r" \(\frac{x^2}{2}\)" if kind == "reviewQuestion" else text

    gui_hooks.card_will_show.append(math_question)
    try:
        for target, selector in (("Settings", ".settings"), ("Add", ".addpage"),
                                 ("Browse", ".cardList [data-card]"), ("Stats", ".details .analysis")):
            frames = {}

            def capture_review(token):
                if token == addon.transition:
                    frames[token] = addon.native_host.grab().toImage()

            with patch.object(addon, "reveal_review", side_effect=capture_review) as reveal:
                click(".row .name", wait=650)
                reveal.assert_any_call(addon.transition)
                for web in (mw.web, mw.bottomWeb):
                    accent = js("getComputedStyle(document.documentElement).getPropertyValue('--ba-accent').trim()", web)
                    assert accent == PALETTES["purple"]["review"][1]
                assert addon.pages.currentWidget() is view and view.isVisible()
                assert js("""document.fonts.status === 'loaded' &&
                    !!document.querySelector('#qa mjx-mfrac') &&
                    getComputedStyle(document.querySelector('#qa')).opacity === '1'""", mw.web)
            addon.reveal_review(addon.transition)
            pump(200)
            assert frames[addon.transition] == addon.native_host.grab().toImage(), target
            with patch.object(addon, "show_page", side_effect=lambda token: frames.update(
                {token: view.grab().toImage()}
            )) as show:
                click(f"[data-view={target}]", mw.toolbarWeb, 500)
                show.assert_any_call(addon.transition)
                assert addon.pages.currentWidget() is addon.native_host
                assert js(f"!!document.querySelector('{selector}')")
                assert js("!!document.querySelector('.home')") == (target == "Settings")
                assert frames[addon.transition] == view.grab().toImage(), target
            addon.show_page(addon.transition)
            pump(200)
            assert addon.pages.currentWidget() is view
            assert js(f"!!document.querySelector('{selector}')")
            if target == "Settings":
                assert mw.state == "review"
                card = mw.reviewer.card
                for side in ("question", "answer"):
                    if side == "answer":
                        mw.reviewer._showAnswer()
                        pump(250)
                        click(".brand", mw.toolbarWeb, 650)
                    click("[data-category=Study]")
                    click("[data-toggle-pref=showFacts]")
                    assert js("document.querySelector('#preferences').open")
                    click("[data-close-settings]")
                    assert addon.pages.currentWidget() is addon.native_host
                    assert mw.state == "review" and mw.reviewer.card is card
                    assert mw.reviewer.state == side
                click("[data-view=Decks]", mw.toolbarWeb, 650)
                continue
            click(".tabs [data-view=Decks]")
    finally:
        gui_hooks.card_will_show.remove(math_question)

    from anki.sync import SyncOutput, SyncAuth, SyncStatus

    click(".brand")
    click("[data-pref=accent][data-value=orange]")
    click("[data-toggle-pref=hideStudyNav]")
    click("[data-toggle-pref=showDeckOverview]")
    click('[data-pref=autoSyncMinutes][data-value="5"]')
    assert mw.addonManager.getConfig("betteranki")["hideStudyNav"] is True
    click(".tabs [data-view=Decks]")
    click(".row .name")
    js("document.body.dispatchEvent(new KeyboardEvent('keydown', {key:'Enter', bubbles:true}))")
    pump(800)
    assert mw.toolbarWeb.isHidden() and mw.web.isVisible() and mw.bottomWeb.isVisible()
    assert not addon.pending_study and mw.web.y() == 0
    click("#ansbut", mw.bottomWeb, wait=350)
    with (
        patch.object(mw.pm, "sync_auth", return_value=SyncAuth()),
        patch.object(mw.col, "sync_collection", return_value=SyncOutput(required=SyncOutput.NO_CHANGES)) as sync,
        patch.object(mw.media_syncer, "start_monitoring"),
    ):
        addon.sync_timer.timeout.emit()
        addon.sync_timer.timeout.emit()
        pump(500)
        sync.assert_called_once()
        assert not addon.busy() and mw.state == "review" and mw.reviewer.state == "answer"
        card_id = mw.reviewer.card.id
        addon.go("Sync")
        assert mw.state == "review" and addon.syncing
        pump(500)
        assert sync.call_count == 2 and not addon.busy()
        assert mw.state == "review" and mw.reviewer.state == "answer"
        assert mw.reviewer.card.id == card_id
    click("#ba-trail button", mw.web, 450)
    assert js("!!document.querySelector('.nav') && !!document.querySelector('.home')")
    click(".brand")
    click("[data-toggle-pref=hideStudyNav]")
    click("[data-pref=autoSyncMinutes][data-value=never]")
    click(".tabs [data-view=Decks]")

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
        assert js("!!document.querySelector('.spinning svg')")
        pump(100)
        assert js("!!document.querySelector('.syncing')") == addon.busy()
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
        click('[data-pref=autoSyncMinutes][data-value="5"]')
        addon.sync_timer.timeout.emit()
        assert addon.syncing
        for _ in range(100):
            pump(50)
            if not addon.busy():
                break
        assert not addon.busy()
        pump(400)
        click("[data-pref=autoSyncMinutes][data-value=never]")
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
    mw.col.decks.select(mw.col.decks.by_name("Test::Nested")["id"])
    first_frame = QWebEngineScript()
    first_frame.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
    first_frame.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
    first_frame.setSourceCode("""(() => {
        if (location.pathname !== "/congrats") return;
        const check = () => {
            const heading = document.querySelector(".congrats h1");
            if (!heading || getComputedStyle(heading).visibility !== "visible") {
                requestAnimationFrame(check);
                return;
            }
            window.firstFinishedFrame = Boolean(document.documentElement.dataset.ba) &&
                getComputedStyle(heading, "::before").content !== "none" &&
                Boolean(document.getElementById("ba-decks"));
        };
        requestAnimationFrame(check);
    })()""")
    scripts = mw.web.page().scripts()
    scripts.insert(first_frame)
    mw.moveToState("overview")
    for _ in range(50):
        pump(100)
        if js("!!document.querySelector('#ba-decks') && !!document.querySelector('.congrats h1')", mw.web):
            break
    assert js("!!document.querySelector('.congrats h1')", mw.web)
    assert js("window.firstFinishedFrame === true", mw.web)
    for _ in range(25):
        if not addon.pending_study and addon.cover is None:
            break
        pump(50)
    assert not addon.pending_study and addon.cover is None, "Finished screen missed the paint acknowledgement"
    # Native queue changes can reload the same URL while already on this screen.
    mw.overview._show_finished_screen()
    assert addon.cover is not None
    for _ in range(40):
        pump(50)
        if addon.cover is None:
            break
    assert addon.cover is None
    from aqt.customstudy import CustomStudy
    CustomStudy.fetch_data_and_show(mw)
    pump(250)
    dialog = next(w for w in app.topLevelWidgets() if isinstance(w, CustomStudy) and w.isVisible())
    assert "QRadioButton::indicator:checked" in dialog.styleSheet()
    dialog.reject()
    scripts.remove(first_frame)
    assert js("document.querySelector('#ba-decks')?.textContent === 'Mazzi'", mw.web)
    assert js("""(() => {
        const range = document.createRange();
        range.selectNodeContents(document.querySelector('.congrats h1'));
        return range.getClientRects().length === 2;
    })()""", mw.web)
    def check_finished_footer():
        assert js("""Array.from(document.querySelectorAll('#header button')).every(
            button => getComputedStyle(button).fontWeight === '400' &&
                innerHeight - button.getBoundingClientRect().bottom >= 14)""", mw.bottomWeb)

    check_finished_footer()
    shot("finished")
    mw.resize(320, 620)
    pump(350)
    check_finished_footer()
    for web in (mw.web, mw.bottomWeb):
        assert js("document.documentElement.scrollWidth <= innerWidth", web)
    shot("finished-small")
    click("#ba-decks", mw.web, 600)
    assert mw.state == "deckBrowser" and view.isVisible()
    mw.resize(1280, 860)
    pump(300)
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
        native_sync.tooltip(parent=mw, msg=tr.sync_collection_complete())
        pump(80)
        assert js("!!document.querySelector('#message')")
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
