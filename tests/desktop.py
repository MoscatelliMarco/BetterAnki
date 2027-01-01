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
    if os.getenv("BA_TEST_SIZES"):
        defaults["uiSize"] = "xl"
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
        if (os.getenv("BA_TEST_TAGS") or os.getenv("BA_TEST_FINDER") or os.getenv("BA_TEST_NATIVE_FINDER")) and i == 0:
            note.tags = ["Sample::Child"]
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


def click_with_settings_hint(selector):
    # A plain .click() skips both hover and focus, which occur together on a real click.
    js(f"""(() => {{
        const button = document.querySelector('{selector}');
        button.focus({{preventScroll: true}});
        button.dispatchEvent(new PointerEvent('pointerover', {{bubbles: true}}));
    }})()""")
    pump(350)
    assert js("!!document.querySelector('#preferences > #dayTooltip:popover-open')"), selector
    click(selector)
    assert js("!!document.querySelector('#preferences[open] .prefWindow .settings')"), selector


def shot(name):
    if folder := os.environ.get("BETTERANKI_SHOTS"):
        mw.grab().save(str(Path(folder) / (name + ".png")))


def check_answer_reveal(addon):
    from unittest.mock import patch
    from aqt.qt import QPoint, Qt
    from PyQt6.QtTest import QTest

    for design, pet in (("swiss", False), ("still", True)):
        addon.conf.update(design=design, showPet=pet)
        addon.appearance()
        addon.refresh()
        pump(650)
        click("[data-start=auto]", wait=1400)
        card = mw.reviewer.card
        # Hold Anki's update open across paints, even with cached math fonts.
        answer = card.answer() + r"""\(\frac{1}{2}\)
            <script>onUpdateHook.push(() => new Promise(resolve => {
                window.finishReveal = resolve;
            }));</script>"""
        js("""window.promptBox = selector => {
            const range = document.createRange();
            range.selectNodeContents(document.querySelector(selector));
            const rect = range.getClientRects()[0];
            return [rect.left, rect.top, rect.width, rect.height];
        }""", mw.web)
        before = js("promptBox('#qa')", mw.web)
        with patch.object(card, "answer", return_value=answer):
            web = mw.web if pet else mw.bottomWeb
            scope = REVIEW_ROOT if pet else "document"
            x, y = js(f"""(() => {{
                const r = {scope}.querySelector('#ansbut').getBoundingClientRect();
                return [r.left + r.width / 2, r.top + r.height / 2];
            }})()""", web)
            QTest.mouseClick(web.focusProxy(), Qt.MouseButton.LeftButton, pos=QPoint(round(x), round(y)))
            pump(250)
        assert js("scrollY === 0 && document.querySelector('#ba-held-front')?.innerText.includes('stack')", mw.web)
        assert before and js("promptBox('#ba-held-front')", mw.web) == before
        js("finishReveal()", mw.web)
        pump(700)
        assert js("""scrollY === 0 && !document.querySelector('#ba-held-front')
            && document.querySelector('#qa mjx-container') && getComputedStyle(document.querySelector('#qa')).opacity === '1'""", mw.web)
        assert js("promptBox('#qa')", mw.web) == before
        click("#ba-trail button", mw.web, wait=800)
    print("Answer reveal checks passed")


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
    assert set(js("Array.from(document.querySelectorAll('.prefToggle [role=switch][data-toggle-pref]'), el=>el.dataset.togglePref)")) == {
        "showXP", "showFacts", "showDeckOverview", "showPinned", "showRecents", "showEditButton",
        "showMoreButton", "hideStudyNav", "passFail", "showPet", "webSearch", "askAI",
    }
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
    assert js("document.querySelector('#ba-pet:popover-open').dataset.motion") in ("walk", "emerge")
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
    click_with_settings_hint("[data-unpin]")
    for _ in range(3):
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


REVIEW_ROOT = "document.getElementById('ba-review-bar').shadowRoot"


def review_click(selector, wait):
    assert js(f"!!{REVIEW_ROOT}.querySelector('{selector}')", mw.web)
    js(f"{REVIEW_ROOT}.querySelector('{selector}').click()", mw.web)
    pump(wait)


def check_finder_bars(visible):
    for bar in (mw.toolbarWeb, mw.bottomWeb):
        if visible:
            assert js("""(() => {
                const shade = document.querySelector('#ba-finder-shade');
                if (shade?.offsetWidth !== innerWidth || shade.offsetHeight !== innerHeight) return false;
                const color = getComputedStyle(shade).backgroundColor;
                return color === 'rgba(18, 19, 17, 0.38)';
            })()""", bar)
        else:
            assert js("!document.querySelector('#ba-finder-shade')", bar)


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


def check_study_click(addon):
    from aqt.customstudy import CustomStudy
    from unittest.mock import patch
    from aqt.qt import QPoint, Qt
    from PyQt6.QtTest import QTest

    def mouse(selector, web=view, wait=800):
        x, y = js(f"""(() => {{
            const scope = document.querySelector('#ba-review-bar')?.shadowRoot;
            const el = scope?.querySelector('{selector}') || document.querySelector('{selector}');
            const r = el.getBoundingClientRect();
            return [r.left + r.width / 2, r.top + r.height / 2];
        }})()""", web)
        point = QPoint(round(x), round(y))
        target = mw.childAt(web.mapTo(mw, point))
        assert target and (target is web or web.isAncestorOf(target)), (selector, target)
        start = time.perf_counter()
        QTest.mouseClick(target, Qt.MouseButton.LeftButton, pos=target.mapFrom(web, point))
        pump(wait)
        return start

    def check_footer():
        # Inspect the composited window. A pet can have a valid bounding box
        # while an opaque sibling WebEngine view hides it completely.
        assert mw.bottomWeb.isHidden() and mw.web.height() == addon.study_host.height()
        width, x, y, size = js("""(() => {
            const r = document.querySelector('#ba-pet').getBoundingClientRect();
            return [innerWidth, r.left, r.top, r.width];
        })()""", mw.web)
        frame = mw.grab().toImage()
        scale = frame.width() / width
        top = round(mw.web.mapTo(mw, QPoint()).y() * frame.devicePixelRatio())
        fur = 0
        for i in range(-5, round(size)+5, 2):
            for j in range(-5, round(size)+5, 2):
                px, py = round((x+i)*scale), top + round((y+j)*scale)
                if frame.valid(px, py):
                    color = frame.pixelColor(px, py)
                    fur += color.red() > 200 and 115 < color.green() < 190 and color.blue() < 110
        assert fur > 10, ("Missing orange cat in window", x, y, size, fur)
        for height in (10, 40, 76):
            for fraction in (.12, .88):
                px = round(frame.width()*fraction)
                if abs(width*fraction-x-size/2) > size:
                    pixel = frame.pixelColor(px, frame.height()-round(height*scale))
                    assert pixel.name() == "#181917", (height, fraction, pixel.name())

    def check_transition(selector, web):
        # A QWidget grab misses old WebEngine textures replayed by Cocoa.
        # Watch Chromium as well, including the first frame with a pet.
        opening = web is not view
        if opening:
            js("window.baPet.restore({kind:'cat',fraction:.18})", mw.web)
            pump(80)
            js("""(() => {
                window.firstFrames = [];
                const measure = () => {
                    const pet = document.querySelector('[data-ba-pet]');
                    const box = pet?.getBoundingClientRect();
                    const deck = getComputedStyle(document.querySelector('.screen')).visibility === 'visible';
                    const settings = !!document.querySelector('#preferences[open]');
                    if (deck || settings || box?.width) {
                        firstFrames.push([deck, settings, box && (box.x + box.width/2)/innerWidth]);
                    }
                    if (firstFrames.length < 3) requestAnimationFrame(measure);
                };
                requestAnimationFrame(measure);
            })()""")
        def sample():
            image = mw.grab().toImage()
            for height in (10, 40, 76):
                y = image.height() - round(height * image.devicePixelRatio())
                row = [image.pixelColor(round(image.width()*f), y).lightness()
                       for f in (.1, .25, .75, .9)]
                assert max(row) > 10, ("Black footer", selector, height, row)
            return image.copy(
                round(mw.width()*.22*mw.devicePixelRatioF()),
                round(mw.height()*.14*mw.devicePixelRatioF()),
                round(mw.width()*.56*mw.devicePixelRatioF()),
                round(mw.height()*.47*mw.devicePixelRatioF())
            ).scaled(220, 100)
        # QTest can deliver hover and press together. Keep the hover brightness
        # constant so the pixel comparison checks only page transitions.
        if opening:
            js("""(() => {
                const style = document.createElement('style');
                style.textContent = '#swiss .primary[data-start] { filter:none !important }';
                document.head.append(style);
            })()""")
        if selector == "#ba-decks":
            js("document.getElementById('ba-decks').style.filter = 'none'", web)
            pump(100)
        frames = [sample()]
        mouse(selector, web, wait=0)
        for _ in range(35):
            pump(14)
            frame = sample()
            if frame != frames[-1]:
                frames.append(frame)
        assert len(frames) == 2, ("Unexpected transition frames", selector, len(frames))
        if opening:
            observed = js("window.firstFrames")
            settings = selector == ".brand"
            assert len(observed) == 3 and all(
                deck != settings and modal == settings and x and abs(x - .18) < .005
                for deck, modal, x in observed
            ), (selector, observed)

    def question(reveal=True):
        assert mw.state == "review" and mw.reviewer.state == "question", mw.state
        assert addon.pages.currentWidget() is addon.native_host and not addon.pending_study, addon.pending_study
        assert dashboard_parked() and addon.cover is None and mw.web.isVisible()
        assert js("document.querySelector('#qa').innerText.includes('stack')", mw.web)
        shot("study-question")
        check_footer()
        if reveal:
            mouse("#ansbut", mw.web, wait=350)
            assert mw.reviewer.state == "answer"
            check_footer()
            assert js(f"{REVIEW_ROOT}.querySelectorAll('[data-ease]').length", mw.web) == 4
            shot("study-answer")
            # Exercise each visible button through Qt without consuming cards.
            js("window.baPet.restore({kind:'cat', fraction:.2, height:0})", mw.web)
            pump(120)
            with patch.object(mw, "onEditCurrent") as edit, patch.object(mw.reviewer, "showContextMenu") as more:
                mouse("[data-command=edit]", mw.web, wait=120)
                mouse("[data-command=more]", mw.web, wait=120)
                edit.assert_called_once()
                more.assert_called_once()
            with patch.object(mw.reviewer, "_answerCard") as grade:
                for ease in (1, 2, 3, 4):
                    mouse(f'[data-ease="{ease}"]', mw.web, wait=120)
                    grade.assert_called_once_with(ease)
                    grade.reset_mock()
                addon.conf["passFail"] = True
                addon.appearance()
                pump(240)
                assert js(f"""Array.from({REVIEW_ROOT}.querySelectorAll('[data-ease]'),
                    b => [b.dataset.ease, b.firstChild.nodeValue])""", mw.web) == [["1", "Fail"], ["3", "Pass"]]
                mouse('[data-ease="3"]', mw.web, wait=120)
                grade.assert_called_once_with(3)
                addon.conf["passFail"] = False
                addon.appearance()
                pump(240)
            check_transition(".brand", mw.toolbarWeb)
            assert js("document.querySelector('#preferences').open")
            assert js("getComputedStyle(document.querySelector('.home')).visibility === 'hidden'")
            check_transition("[data-close-settings]", view)
            assert dashboard_parked() and mw.reviewer.state == "answer"
            check_transition("#ba-trail button", mw.web)
        else:
            check_transition("[data-view=Decks]", mw.toolbarWeb)
        assert mw.state == "deckBrowser"
        assert view.isVisible() and addon.native_host.isHidden() and not mw.bottomWeb.isVisible()
        assert addon.cover is None
        point = QPoint(view.width() // 2, view.height() - 50)
        assert view.isAncestorOf(mw.childAt(view.mapTo(mw, point)))
        shot("decks-after-study")

    addon.conf.update(showDeckOverview=True, showXP=True, showFacts=True, theme="dark",
                      pet="cat", petSize="small", petPages="all", showPet=True)
    addon.appearance()
    parent = mw.col.decks.by_name("Knowledge Base")["id"]
    if os.getenv("BA_TEST_EDIT_PET"):
        def arrow_position(web, selector):
            x, y = js(f"""(() => {{
                const r = document.querySelector('{selector}').getBoundingClientRect();
                return [r.x, r.y];
            }})()""", web)
            origin = web.mapTo(mw, QPoint(0, 0))
            return x + origin.x(), y + origin.y()

        for design in ("swiss", "still"):
            addon.conf.update(design=design)
            addon.appearance()
            addon.refresh()
            pump(650)
            mouse(f'.row .name[data-deck="{parent}"]', wait=400)
            mouse(".deckStudy button[data-start]")
            for side in ("question", "answer"):
                if side == "answer":
                    mouse("#ansbut", mw.web, wait=350)
                assert mw.reviewer.state == side
                # The back arrow stays in place when Decks becomes Study.
                # Exercise the keyboard path on both sides of the editor breakpoint.
                for width in (1080, 1280):
                    mw.resize(width, mw.height())
                    pump(220)
                    before = arrow_position(mw.web, "#ba-trail button svg")
                    QTest.keyClick(mw.web.focusProxy() or mw.web, Qt.Key.Key_E)
                    for _ in range(100):
                        pump(10)
                        if addon.pages.currentWidget() is view:
                            break
                    assert addon.pages.currentWidget() is view
                    after = arrow_position(view, "#studyEditor .studyEditBack svg")
                    print(design, side, width, "E arrow", before, after)
                    assert all(abs(a-b) <= 1 for a, b in zip(before, after)), (before, after)
                    mouse("[data-close-study-edit]", wait=400)
                    assert mw.reviewer.state == side and addon.pages.currentWidget() is addon.native_host
                # A fast walk makes a pause followed by catch-up visible. Record
                # the first suspension even if the host suspends the pet twice.
                js("""(() => {
                    baPet.restore({kind:'cat',fraction:.18});
                    const p = baPet.pose();
                    p.animation.motion = {mode:'walk',speed:300,target:490};
                    p.facing = 1;
                    baPet.restore(p);
                    const {previewState,suspend} = baPet;
                    window.editTrace = {};
                    baPet.previewState = (...args) => {
                        const scene = previewState(...args);
                        editTrace.start = scene.pose.fraction;
                        return scene;
                    };
                    baPet.suspend = () => {
                        editTrace.stop = baPet.pose().fraction;
                        Object.assign(baPet,{previewState,suspend});
                        suspend();
                    };
                })()""", mw.web)
                pump(70)
                mouse("[data-command=edit]", mw.web, wait=0)
                frames = []
                for _ in range(50):
                    pump(10)
                    editing = addon.pages.currentWidget() is view
                    frames.append((editing, mw.grab().toImage()))
                    if editing:
                        break
                assert editing and js("!!document.querySelector('#studyEditor[open]')")
                trace = js("window.editTrace", mw.web)
                assert trace["stop"] > trace["start"], trace
                assert js("BA.petPose().animation.motion.mode") == "walk"
                # Check actual pixels on both sides of the switch, including
                # the first editor frame, where a missing canvas would flash.
                positions = []
                for _, frame in frames:
                    scale = frame.width()/1280
                    xs = []
                    for y in range(5, 50, 3):
                        for x in range(200, 520, 3):
                            c = frame.pixelColor(round(x*scale), frame.height()-round(y*scale))
                            if c.red() > 200 and 115 < c.green() < 190 and c.blue() < 110:
                                xs.append(x)
                    assert xs, (design, side, positions)
                    positions.append(round(sum(xs)/len(xs)))
                print(design, side, "cat positions through Edit", positions)
                assert all(b >= a-3 for a,b in zip(positions, positions[1:])), positions
                mouse("[data-close-study-edit]", wait=400)
                assert mw.reviewer.state == side and addon.pages.currentWidget() is addon.native_host
            mouse("#ba-trail button", mw.web)
        return
    if os.getenv("BA_TEST_STUDY_SPEED"):
        from math import exp
        from statistics import median

        empty = mw.col.decks.id("Empty")
        addon.refresh()
        pump(650)
        samples = {"review": [], "overview": []}
        reveals = []
        def page_changed(index):
            if addon.pages.widget(index) is addon.native_host:
                reveals.append(time.perf_counter())

        addon.pages.currentChanged.connect(page_changed)
        try:
            for trial in range(5):
                for did, state in ((parent, "review"), (empty, "overview")):
                    mouse(f'.row .name[data-deck="{did}"]', wait=400)
                    if state == "review":
                        assert set(addon.prepared_reviewer) == {mw.web, mw.bottomWeb}, addon.loading_deck_views
                        js("window.baWarmMarker = true", mw.web)
                        assert js("!document.querySelector('#middle button') && typeof intervalId === 'undefined'", mw.bottomWeb)
                        js("window.baWarmMarker = true", mw.bottomWeb)
                    # Throw in both directions, including the first reveal
                    # when the hidden reviewer still has its initial size.
                    throwing = state == "review" and trial < 2
                    direction = (-1 if trial else 1) if throwing else 0
                    origin = js("""(direction => {
                        window.BA.restorePet({kind:"cat",fraction:direction<0 ? .9 : .1,height:direction ? 365 : 0});
                        const pet = window.BA.petPose();
                        const start = (performance.timeOrigin+performance.now())/1000;
                        pet.animation.last = start;
                        pet.animation.motion = direction ? {mode:"fall",vx:direction*1450,vy:-280,start}
                            : {mode:"walk",target:440,speed:120};
                        pet.facing = direction || 1;
                        window.BA.restorePet(pet);
                        return start;
                    })(""" + str(direction) + ")")
                    pump(100)
                    reveals.clear()
                    start = mouse(".deckStudy button[data-start]", wait=0)
                    for _ in range(200):
                        if reveals:
                            break
                        assert addon.cover is None and addon.pages.currentWidget() is view
                        pump(10)
                    assert len(reveals) == 1 and mw.state == state, (state, addon.pending_study)
                    samples[state].append(round(1000 * (reveals[0] - start)))
                    pump(120)
                    pose = js("window.baPet.pose()", mw.web)
                    if state == "review":
                        assert js("window.baWarmMarker === true", mw.web), "reviewer was reloaded"
                        assert js("window.baWarmMarker === true && !!document.querySelector('#ansbut')", mw.bottomWeb)
                    else:
                        assert js('!!document.querySelector("meta[name=ba-finished]")', mw.web)
                    if throwing:
                        elapsed = pose["animation"]["last"] - origin
                        distance = 1450 * (1 - exp(-.65 * elapsed)) / .65
                        x = (128 if direction > 0 else 1152) + direction * distance
                        assert pose["animation"]["motion"]["mode"] == "fall", pose
                        assert abs(pose["fraction"] * 1280 - x) < 4, (x, pose)
                        assert abs(pose["height"] - (365 + 280*elapsed - 820*elapsed**2)) < 2, pose
                    else:
                        assert pose["animation"]["motion"]["mode"] == "walk" and .11 < pose["fraction"] < .34, pose
                    assert js("!!document.querySelector('#qa, #ba-finished-actions')", mw.web)
                    mouse("#ba-trail button" if state == "review" else "#ba-decks", mw.web, wait=600)
                    assert mw.state == "deckBrowser"
        finally:
            addon.pages.currentChanged.disconnect(page_changed)
        for state, values in samples.items():
            print(f"{state} click to native page switch (ms) {values}, median {median(values)}")
        return
    # A content hook can require a real card. Register one after startup to
    # ensure the decision is based on the hooks present at preparation time.
    def needs_card(content, context):
        raise AssertionError("Ran a third-party content hook before review")

    addon.invalidate_reviewer()
    aqt.gui_hooks.webview_will_set_content.append(needs_card)
    try:
        with patch.object(mw.web, "stdHtml", wraps=mw.web.stdHtml) as load:
            addon.warm_reviewer()
            load.assert_not_called()
    finally:
        aqt.gui_hooks.webview_will_set_content.remove(needs_card)
    assert addon.can_warm_reviewer()
    did = mw.col.decks.by_name("Knowledge Base::SWE")["id"]
    children = mw.col.decks.deck_and_child_ids(did)
    cards = [mw.col.get_card(cid) for cid in mw.col.find_cards('"deck:Knowledge Base::SWE"')]
    for card in cards:
        card.queue = card.type = 2
        card.ivl = 3
        card.due = mw.col.sched.today + 1
    mw.col.update_cards(cards)
    addon.refresh()
    pump(600)
    with patch.object(mw.reviewer, "nextCard", wraps=mw.reviewer.nextCard) as first_card:
        # Simulate another click before the first question has painted.
        with patch.object(addon, "reveal_review") as reveal:
            mouse(".today [data-start]")
            reveal.assert_called_once_with(addon.transition)
            mouse(".today [data-start]", wait=350)
        first_card.assert_called_once()
    addon.reveal_review(addon.transition)
    pump(350)
    question()
    if not js(f"""!!document.querySelector('.row .name[data-deck="{did}"]')"""):
        mouse(f'[data-expand="{parent}"]')
    for due in (False, True):
        if due:
            cards[0].due = mw.col.sched.today
            mw.col.update_card(cards[0])
            addon.refresh()
            pump(450)
        mouse(f'.row .name[data-deck="{did}"]')
        shot("study-click-deck")
        with patch.object(mw.overview, "refresh", wraps=mw.overview.refresh) as refresh:
            mouse(f'.deckStudy [data-start="{did}"]', wait=1300)
            assert refresh.call_count == (0 if due else 1), refresh.call_count
        assert mw.col.decks.get_current_id() == did
        if due:
            assert mw.reviewer.card.did in children
            question(reveal=False)
        else:
            assert mw.state == "overview" and addon.cover is None and dashboard_parked()
            shot("study-click-finished")
            mouse("#ba-finished-actions button:nth-child(2)", mw.web)
            dialog = mw.app.activeModalWidget()
            assert isinstance(dialog, CustomStudy) and dialog.deck_id == did
            dialog.reject()
            pump(350)
            assert js("!!document.querySelector('.home') && !document.querySelector('.deckOverview')")
            check_transition("#ba-decks", mw.web)
            assert mw.state == "deckBrowser" and js("!!document.querySelector('.home')")
    # With the pet off, the answer bar is a separate, visible WebEngine
    # surface. A sync indicator update must not cause either view to reload.
    addon.conf.update(design="still", showPet=False)
    addon.appearance()
    pump(600)
    mouse(f'.row .name[data-deck="{parent}"]', wait=400)
    assert set(addon.prepared_reviewer) == {mw.web, mw.bottomWeb}
    for web in (mw.web, mw.bottomWeb):
        js("window.baWarmMarker = true", web)
    addon.sync_pending = not addon.sync_pending
    check_transition(".deckStudy button[data-start]", view)
    assert mw.state == "review" and not addon.pending_study and mw.bottomWeb.isVisible()
    assert js("window.baWarmMarker && document.querySelector('#qa').innerText.includes('stack')", mw.web)
    assert js("window.baWarmMarker && !!document.querySelector('#ansbut')", mw.bottomWeb)
    print("Study Now mouse checks passed")


def check_deck_today(addon):
    from unittest.mock import patch
    from betteranki import collection

    did = mw.col.decks.by_name("Knowledge Base")["id"]
    page = collection.deck_overview(mw.col, did)
    for design, counts, due, captions in (
        ("swiss", [969, 2, 2], [48, 2, 1], ["48 due today", "All due today", "1 to start today"]),
        ("still", [969, 2, 2], [0, 1, 0], ["0 due today", "1 due today", "0 to start today"]),
        ("swiss", [0, 0, 0], [0, 0, 0], ["0 due today", "0 due today", "0 to start today"]),
    ):
        addon.conf.update(design=design, theme="dark")
        addon.appearance()
        addon.refresh()
        pump(500)
        with patch.object(collection, "deck_overview", return_value=dict(page, counts=counts, due=due)):
            click(f'.row .name[data-deck="{did}"]', wait=500)
        assert js("document.querySelector('.deckHeading span').textContent") == f"{sum(counts)} cards · {sum(due)} today"
        assert js("[...document.querySelectorAll('.deckDue')].map(e=>e.textContent)") == captions
        assert js("""[...document.querySelectorAll('.deckDue')].every(e =>
            getComputedStyle(e).color === getComputedStyle(e.previousElementSibling).color &&
            e.getBoundingClientRect().top >= e.previousElementSibling.getBoundingClientRect().bottom)""")
        shot(f"due-{design}-{sum(due)}")
        click(".deckSummary .miniLink", wait=350)
    print("Deck today checks passed")


def check_review_dialogs(addon):
    from unittest.mock import patch
    from aqt.deckoptions import _deck_prompt_dialog
    from aqt.qt import QDialog, QPushButton
    from aqt.sound import RecordDialog

    decks = [mw.col.decks.by_name(name) for name in ("Knowledge Base", "Knowledge Base::SWE")]
    for design, theme, bg, accent in (
        ("swiss", "dark", "#181917", "#ff603d"),
        ("still", "light", "#fafafa", "#262626"),
        ("native", "dark", None, None),
    ):
        addon.conf.update(design=design, theme=theme, accent="orange")
        _deck_prompt_dialog(decks)
        chooser = app.activeModalWidget()
        assert type(chooser) is QDialog
        chooser.reject()
        with patch.object(RecordDialog, "_start_recording"):
            recorder = RecordDialog(mw, mw, lambda path: None)
        for dialog in (chooser, recorder):
            if bg:
                assert bg in dialog.styleSheet() and accent in dialog.styleSheet()
                assert all(button.width() >= button.minimumSizeHint().width()
                           for button in dialog.findChildren(QPushButton))
            else:
                assert not dialog.property("betterAnkiDialog")
            dialog.hide()
            dialog.deleteLater()
        unrelated = QDialog(mw)
        unrelated.show()
        assert not unrelated.property("betterAnkiDialog")
        unrelated.reject()
    print("Review dialogs passed")


def check_study_keys(addon):
    from unittest.mock import patch
    from aqt.qt import Qt, QTimer
    from PyQt6.QtTest import QTest

    due = mw.col.decks.by_name("Knowledge Base")["id"]
    empty = mw.col.decks.id("Empty")
    addon.conf.update(showDeckOverview=True, theme="dark", pet="bird", petSize="regular", petPages="all", showPet=True)
    addon.appearance()
    addon.refresh()
    pump(550)
    controls = addon.finished_controls
    repeats = []

    def during_transition():
        # Force the last native footer button to take focus before the
        # outgoing deck disappears. The second press belongs to Study Now.
        mw.bottomWeb.setFocus()
        mw.bottomWeb.evalWithCallback("document.querySelector('#header button:last-child').focus()", repeat)

    def repeat(_):
        repeats.append(key)
        QTest.keyClick(mw.bottomWeb.focusProxy(), key)
        # A queued bridge activation can also arrive after focus has moved.
        mw.bottomWeb.eval("pycmd('description')")
        QTimer.singleShot(100, controls)

    keys = (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter)
    with patch.object(mw.overview, "edit_description") as description, \
            patch.object(addon, "finished_controls", during_transition):
        for key in keys:
            for did in (empty, due):
                click(f'.row .name[data-deck="{did}"]', wait=350)
                assert js("document.querySelector('.deckStudy button')?.dataset.start") == str(did)
                if key == Qt.Key.Key_Space and did == empty:
                    js("""(() => {
                        window.BA.restorePet({kind:'bird',fraction:.14,height:420,flying:true});
                        const bird = document.querySelector('#ba-pet');
                        const box = bird.getBoundingClientRect();
                        bird.dispatchEvent(new MouseEvent('contextmenu', {
                            clientX:box.left+40,clientY:box.top+40,button:2,bubbles:true,cancelable:true
                        }));
                        window.menuGap = () => bird.getBoundingClientRect().bottom -
                            bird.shadowRoot.querySelector('.dropmenu').getBoundingClientRect().bottom;
                    })()""")
                    pump(530)
                    assert abs(js("menuGap()")-48) < 1
                    shot("bird-menu-moving")
                    pump(1000)
                    assert js("document.querySelector('#ba-pet').dataset.motion") == "think"
                    assert abs(js("menuGap()")-48) < 1
                    shot("bird-menu-landed")
                    QTest.keyClick(view.focusProxy(), Qt.Key.Key_Escape)
                    pump(100)
                QTest.keyClick(view.focusProxy(), key)
                pump(1300)
                assert not description.called, (key, did)
                assert not addon.pending_study and addon.cover is None
                assert addon.pages.currentWidget() is addon.native_host
                if did == due:
                    assert mw.state == "review" and mw.reviewer.state == "question"
                    click("#ba-trail button", mw.web, wait=800)
                else:
                    assert mw.state == "overview"
                    assert js("document.getElementById('header').inert", mw.bottomWeb)
                    assert js("!!document.querySelector('#ba-finished-actions')", mw.web)
                    click("#ba-finished-actions button:last-child", mw.web)
                    description.assert_called_once_with()
                    description.reset_mock()
                    click("#ba-decks", mw.web, wait=800)
                assert mw.state == "deckBrowser"
    assert repeats == list(keys)
    addon.conf.update(showPet=False)
    addon.appearance()
    pump(350)
    with patch.object(mw.overview, "edit_description") as description:
        for key in keys[:2]:
            click(f'.row .name[data-deck="{empty}"]', wait=350)
            QTest.keyPress(view.focusProxy(), key)
            pump(1100)
            QTest.keyRelease(mw.web.focusProxy(), key)
            pump(150)
            assert mw.state == "overview" and addon.cover is None and not description.called
            assert mw.bottomWeb.isVisible() and js("!!document.querySelector('#ba-decks')", mw.web)
            click("#ba-decks", mw.web, wait=800)
    print("Study shortcuts passed")


def check_native_footer(selector):
    def style(web, selector):
        return js("""(() => {
            const s = getComputedStyle(document.querySelector('%s button'));
            return [s.backgroundColor, s.color, s.border, s.borderRadius, s.padding, s.fontSize, s.fontWeight, s.boxShadow];
        })()""" % selector, web)
    actual = style(mw.web, selector)
    stock = style(mw.bottomWeb, "#header")
    assert actual == stock, (actual, stock)


def check_native_finished(addon):
    empty = mw.col.decks.id("Empty")
    addon.conf.update(design="swiss", showPet=True, pet="bird", petPages="all", theme="dark")
    addon.appearance()
    pump(350)
    for direct in (True, False):
        if direct:
            addon.study(str(empty), lambda: None)
            pump(1100)
            assert js("!!document.querySelector('meta[name=ba-finished]')", mw.web)
            click(".brand", mw.toolbarWeb, wait=500)
        else:
            mw.col.decks.select(empty)
            mw.moveToState("overview")
            pump(850)
            assert mw.web.page().scripts().find("betteranki-finished")
            mw.moveToState("deckBrowser")
            pump(500)
            click(".brand", wait=500)
        click("[data-pref=design][data-value=native]", wait=800)
        click("[data-close-settings]", wait=500)
        if not direct:
            mw.moveToState("overview")
            pump(900)
        assert mw.web.url().path() == "/congrats", mw.web.url()
        assert js("!!document.querySelector('.congrats') && !document.querySelector('#ba-decks, meta[name=ba-finished]')", mw.web)
        assert not mw.web.page().scripts().find("betteranki-finished")
        check_native_footer("#ba-finished-actions")
        shot(f"native-finished-{direct}")
        if direct:
            mw.moveToState("deckBrowser")
            pump(500)
            click(".ba-native-settings-link", mw.toolbarWeb, wait=500)
            click("[data-pref=design][data-value=swiss]", wait=500)
            click("[data-close-settings]", wait=500)
    print("Native finished checks passed")


def check_deck_pet(addon):
    design = os.getenv("BA_TEST_DECK_PET")
    if design not in ("swiss", "still", "native"):
        design = "swiss"
    native = design == "native"
    addon.conf.update(design=design, showPet=True, pet="bird", petPages="all", petSize="small", showDeckOverview=True)
    addon.appearance()
    addon.refresh()
    pump(1100)
    web = mw.web if native else view
    pose = "window.baPet.pose()" if native else "window.BA.petPose()"
    restore = "window.baPet.restore" if native else "window.BA.restorePet"
    js(f"{restore}({{kind:'bird',fraction:.15,height:320,facing:1,flying:true}})", web)
    flight = js(pose, web)["animation"]["motion"]
    assert flight["mode"] == "fly"
    if not native:
        js("""window.petFrames = [];
            const originalPet = document.querySelector('#ba-pet');
            requestAnimationFrame(function sample() {
                const pet = document.querySelector('#ba-pet');
                window.petFrames.push(pet === originalPet && pet.checkVisibility({visibilityProperty:true, opacityProperty:true})
                    && pet.dataset.motion === 'fly' && pet.getBoundingClientRect().width > 0);
                if (window.petFrames.length < 120) requestAnimationFrame(sample);
            });""", web)
    click("tr.deck a.deck" if native else ".row .name", web, wait=650)
    if not native:
        frames = js("window.petFrames", web)
        assert len(frames) > 2 and all(frames), frames
    assert addon.cover is None
    assert js("!!document.querySelector('#study')" if native else "!!document.querySelector('.deckStudy')", web)
    current = js(pose, web)["animation"]["motion"]
    assert current["mode"] == "fly" and current["start"] == flight["start"], (current, flight)
    js(f"{restore}({{kind:'bird',fraction:.17}})", web)
    resting = js(pose, web)
    click("#study" if native else ".deckStudy [data-start]", web, wait=900)
    assert mw.state == "review" and addon.cover is None
    current = js("window.baPet.pose()", mw.web)
    assert current["animation"]["motion"] == resting["animation"]["motion"], (current, resting)
    assert abs(current["fraction"] - .17) < .001 and current["height"] == 0
    print("Deck pet checks passed", design)


def check_finish_pet(addon):
    design = os.getenv("BA_TEST_FINISH_PET")
    if design not in ("swiss", "still", "native"):
        design = "swiss"
    addon.conf.update(design=design, showPet=True, pet="bird", petPages="all", petSize="small", petSpeech=False)
    addon.appearance()
    pump(350)
    for hit in (False, True):
        did = mw.col.decks.id(f"Finish {hit}")
        note = mw.col.new_note(mw.col.models.current())
        note.fields[:2] = [f"Last card {hit}", "Done"]
        mw.col.add_note(note, did)
        addon.study(str(did), lambda: None)
        pump(1300)
        assert mw.state == "review"
        review_click("#ansbut", wait=400)
        # Model a narrow rating row so the new footer can reach the floor pet.
        fraction = .4 if hit else .17
        js(f"""window.baPet.buttons(innerWidth,80,[innerWidth/2-50,innerWidth/2+50]);
            window.baPet.restore({{kind:'bird',fraction:{fraction}}})""", mw.web)
        pump(80)
        before = js("window.baPet.pose()", mw.web)
        assert before["height"] == 0, before
        review_click('[data-ease="4"]', wait=50)
        for _ in range(100):
            pump(40)
            if mw.state == "overview" and addon.cover is None and js("!!document.querySelector('#ba-finished-actions button')", mw.web):
                break
        assert mw.state == "overview" and addon.cover is None
        after = js("window.baPet.pose()", mw.web)
        if hit:
            assert after["animation"]["motion"]["mode"] == "bump", after
            pump(170)
            assert js("document.querySelector('#ba-pet').hasAttribute('data-stunned')", mw.web)
        else:
            assert abs(after["fraction"] - fraction) < .001 and after["height"] == 0, after
            assert after["animation"]["motion"] == before["animation"]["motion"], after
        mw.moveToState("deckBrowser")
        pump(800)
    # Finishing while perched on the rating row must never stun or walk while spinning.
    did = mw.col.decks.id("Finish perched")
    note = mw.col.new_note(mw.col.models.current())
    note.fields[:2] = ["Last card perched", "Done"]
    mw.col.add_note(note, did)
    addon.study(str(did), lambda: None)
    pump(1300)
    review_click("#ansbut", wait=400)
    js("window.baPet.restore({kind:'bird',fraction:.5,height:innerHeight - document.querySelector('#ba-review-bar').shadowRoot.querySelector('[data-ease]').getBoundingClientRect().top})", mw.web)
    pump(80)
    review_click('[data-ease="4"]', wait=50)
    for _ in range(100):
        pump(40)
        if mw.state == "overview" and addon.cover is None and js("!!document.querySelector('#ba-finished-actions button')", mw.web):
            break
    assert mw.state == "overview" and addon.cover is None
    for _ in range(12):
        assert not js("document.querySelector('#ba-pet').hasAttribute('data-stunned')", mw.web)
        pump(50)
    # In-place /congrats reload while perched on Custom Study preserves pose and motion.
    cs_pos = js("""(() => {
        const b = document.querySelectorAll('#ba-finished-actions button')[1].getBoundingClientRect();
        return {fraction: (b.left + b.right) / 2 / innerWidth, height: innerHeight - b.top};
    })()""", mw.web)
    js(f"window.baPet.restore({{kind:'bird',fraction:{cs_pos['fraction']},height:{cs_pos['height']}}})", mw.web)
    pump(80)
    resting = js("window.baPet.pose()", mw.web)
    assert resting["animation"]["motion"]["mode"] == "rest", resting
    mw.overview._show_finished_screen()
    for _ in range(100):
        pump(40)
        if addon.cover is None and js("!!document.querySelector('#ba-finished-actions button')", mw.web):
            break
    assert addon.cover is None
    reloaded = js("window.baPet.pose()", mw.web)
    assert reloaded["animation"]["motion"] == resting["animation"]["motion"], (reloaded, resting)
    assert abs(reloaded["fraction"] - cs_pos["fraction"]) < .001, (reloaded, cs_pos)
    assert abs(reloaded["height"] - cs_pos["height"]) < 2, (reloaded, cs_pos)
    assert not js("document.querySelector('#ba-pet').hasAttribute('data-stunned')", mw.web)
    print("Finished pet checks passed")


def check_finished_back(addon):
    from unittest.mock import patch
    from aqt.qt import Qt
    from PyQt6.QtTest import QTest

    empty = mw.col.decks.id("Empty")
    mw.col.decks.select(empty)
    addon.conf.update(showPet=True, pet="cat", petPages="other", petSize="small", theme="dark")
    addon.appearance()
    pump(300)
    js("window.BA.restorePet({kind:'cat',fraction:.19,height:0})")
    addon.study(str(empty), lambda: None)
    for _ in range(60):
        pump(100)
        if mw.state == "overview" and not addon.pending_study and addon.cover is None and js("!!document.querySelector('#ba-decks')", mw.web):
            break
    pump(350)
    shot("finished-direct")
    assert js("!!document.querySelector('meta[name=ba-finished]')", mw.web)
    with patch.object(mw.overview, "onStudyMore") as custom:
        click(".congrats a", mw.web)
        custom.assert_called_once()
    info = mw.col.sched.congratulations_info()
    with patch.object(mw.col.sched, "congratulations_info", return_value=info):
        for field in ("have_user_buried", "review_remaining", "new_remaining", "is_filtered_deck"):
            setattr(info, field, True)
            assert addon.simple_finished_html() is None
            setattr(info, field, False)
        info.learn_remaining = 1
        info.secs_until_next_learn = 90
        assert addon.simple_finished_html() is None
    assert js("""(() => {
        const pet = document.getElementById('ba-pet');
        const rect = pet.getBoundingClientRect();
        return pet.dataset.motion === 'rest' && rect.bottom === innerHeight &&
            Math.abs((rect.x+29)/innerWidth-.19) < .005 &&
            document.elementFromPoint(rect.x+29, rect.y+29) === pet;
    })()""", mw.web)
    assert not mw.bottomWeb.isVisible()
    assert js("document.querySelectorAll('#ba-finished-actions button').length", mw.web) == 3
    js("window.clicked = -1; document.querySelectorAll('#header button')[1].onclick = e => { window.clicked = 1; return false; }; void 0", mw.bottomWeb)
    click("#ba-finished-actions button:nth-child(2)", mw.web)
    assert js("window.clicked", mw.bottomWeb) == 1
    click("#ba-decks", mw.web, wait=800)
    assert abs(js("window.BA.petPose().fraction")-.19) < .005
    primary = "metaKey" if sys.platform == "darwin" else "ctrlKey"
    for native in (False, True):
        addon.conf.update(showPet=native, pet="cat", petPages="all", petSize="small")
        addon.appearance()
        mw.moveToState("overview")
        for _ in range(50):
            pump(100)
            if not addon.pending_study and addon.cover is None and js("!!document.querySelector('#ba-decks')", mw.web):
                break
        assert js("!!document.querySelector('#ba-decks')", mw.web)
        assert addon.cover is None
        mw.web.setFocus()
        QTest.keyClick(mw.web.focusProxy(), Qt.Key.Key_D, Qt.KeyboardModifier.ControlModifier)
        pump(350)
        assert js("""(() => {
            const dialog = document.querySelector('#ba-finder');
            return dialog?.open && dialog.offsetWidth <= 560 &&
                dialog.querySelector('header svg').getBoundingClientRect().width === 20 &&
                getComputedStyle(dialog, '::backdrop').backgroundColor === 'rgba(18, 19, 17, 0.38)';
        })()""", mw.web)
        check_finder_bars(True)
        shot("finished-finder")
        click("#ba-finder-shade", mw.toolbarWeb)
        assert not addon.finding and mw.state == "overview"
        check_finder_bars(False)
        click(".brand", mw.toolbarWeb, wait=650)
        assert mw.state == "overview" and mw.web.isVisible()
        assert js("document.querySelector('#preferences').open")
        if native:
            assert js("getComputedStyle(document.querySelector('#ba-pet')).visibility === 'hidden'", mw.web)
        shot("finished-settings")
        click("[data-close-settings]", wait=400)
        assert mw.state == "overview" and addon.pages.currentWidget() is addon.native_host
        if native:
            assert mw.web.height() == addon.study_host.height()
            js("window.baPet.restore({kind:'cat',fraction:.78,height:0})", mw.web)
            pump(100)
            assert js("document.getElementById('ba-pet').getBoundingClientRect().bottom === innerHeight", mw.web)
            assert js("window.baPet.previewState(false).edges === undefined", mw.web)
            assert js("window.baPet.previewState().edges.length === 6", mw.web)
            for width in (1280, 320):
                mw.resize(width, 860)
                pump(350)
                assert not mw.bottomWeb.isVisible()
                # Move the cat clear to test each button, then place it over Options.
                js("window.baPet.restore({kind:'cat',fraction:.7,height:160})", mw.web)
                assert js("""(() => {
                    const actions = document.querySelectorAll('#ba-finished-actions button');
                    return actions.length === 3 && Array.from(actions).every(button => {
                        const r = button.getBoundingClientRect();
                        return r.left >= 0 && r.right <= innerWidth && r.bottom <= innerHeight &&
                            document.elementFromPoint(r.x+r.width/2, r.y+r.height/2) === button;
                    });
                })()""", mw.web)
                assert mw.web.height() == addon.study_host.height()
                assert js("""(() => {
                    const button = document.querySelector('#ba-finished-actions button');
                    const r = button.getBoundingClientRect();
                    const x = r.x+r.width/2, y = r.y+r.height/2;
                    window.baPet.restore({kind:'cat',fraction:x/innerWidth,height:0});
                    const pet = document.querySelector('#ba-pet').getBoundingClientRect();
                    return document.elementFromPoint(x,y) === button && Math.abs(pet.bottom-r.top) < 1;
                })()""", mw.web)
                pump(120)
                assert js("document.querySelectorAll('#ba-finished-actions').length === 1", mw.web)
                shot(f"finished-pet-{width}")
            js("pycmd('better-pet:remove')", mw.web)
            pump(2300)
            assert not addon.conf["showPet"] and not addon.pet_overlay
            assert mw.web.height() + mw.bottomWeb.height() == addon.study_host.height()
            assert js("getComputedStyle(document.body).paddingBottom === '0px'", mw.web)
            addon.conf.update(showPet=True)
            addon.appearance()
            pump(400)
            assert addon.pet_overlay and not mw.bottomWeb.isVisible()
            assert js("document.querySelectorAll('#ba-finished-actions button').length === 3", mw.web)
            assert js("!!document.querySelector('#ba-pet')", mw.web)
            mw.web.setFocus()
            QTest.keyClick(mw.web.focusProxy(), Qt.Key.Key_BracketLeft, Qt.KeyboardModifier.ControlModifier)
        else:
            assert mw.web.height() + mw.bottomWeb.height() == addon.study_host.height()
            js(f"window.dispatchEvent(new KeyboardEvent('keydown', {{key:'[', {primary}:true}}))", mw.web)
        pump(650)
        assert mw.state == "deckBrowser" and view.isVisible() and js("!!document.querySelector('.home')")
        assert not addon.pet_overlay and mw.bottomWeb.mask().isEmpty()
    print("Finished deck Back shortcut OK")


def check_motion(addon):
    from aqt.stats import NewDeckStats
    from unittest.mock import patch
    from aqt.qt import QMenu, QPoint, QCursor

    reduced = js("matchMedia('(prefers-reduced-motion: reduce)').matches")
    for design in ("swiss", "still", "native"):
        addon.conf.update(design=design)
        addon.appearance()
        pump(650)
        menu = QMenu(mw)
        addon.style_deck_menu(menu, 1)
        menu.addAction("Options")
        anchor = mw.mapToGlobal(QPoint(180, 140))
        with patch.object(QCursor, "pos", return_value=anchor):
            menu.popup(anchor)
            pump(220)
            assert menu.windowOpacity() == 1
            menu.hide()
        if addon.is_native():
            addon.go("Stats")
            pump(600)
            stats = next(w for w in app.topLevelWidgets() if isinstance(w, NewDeckStats) and w.isVisible())
            stats._ba_tabs.setCurrentIndex(1)
            pump(900)
            click("[data-drop=period]", stats._ba_web)
            assert js("document.querySelector('.dropmenu:popover-open').offsetWidth > 0", stats._ba_web)
            click('[data-choice="30"]', stats._ba_web)
            assert js("document.querySelectorAll('.details .heat .cell').length === 30", stats._ba_web)
            stats.reject()
            pump(250)
        else:
            click("[data-view=Stats]", wait=550)
            assert js("""(() => {
                const trigger = document.querySelector('[data-drop=period]');
                trigger.click();
                const menu = trigger.nextElementSibling;
                return menu.matches(':popover-open') && (matchMedia('(prefers-reduced-motion: reduce)').matches ||
                    menu.getAnimations().some(a => a.transitionProperty === 'transform'));
            })()""")
            pump(220)
            assert js("""(() => {
                const menu = document.querySelector('.dropmenu:popover-open');
                const trigger = menu.previousElementSibling;
                for (const x of ['left', 'right']) for (const y of ['top', 'bottom']) {
                    trigger.style.cssText = 'position:fixed;width:100px;' + x + ':0;' + y + ':0';
                    window.dispatchEvent(new Event('resize'));
                    const r = menu.getBoundingClientRect(), b = trigger.getBoundingClientRect();
                    const [ox, oy] = getComputedStyle(menu).transformOrigin.split(' ').map(parseFloat);
                    const zoom = menu.currentCSSZoom || 1;
                    if (Math.abs(r.left + ox * zoom - b.left - b.width / 2) > 2 ||
                        Math.abs(oy * zoom - (y === 'top' ? 0 : r.height)) > 2) return false;
                }
                trigger.removeAttribute('style');
                trigger.click();
                return !menu.matches(':popover-open');
            })()""")
            click("[data-view=Decks]")
        addon.go("Settings")
        pump(500)
        click("[data-category=Study]")
        js("""document.querySelector('label[for=passFail] + .infoButton')
            .dispatchEvent(new PointerEvent('pointerover', {bubbles:true}))""")
        pump(290)
        assert js("""(() => {
            const tip = document.querySelector('#dayTooltip');
            const r = tip.getBoundingClientRect();
            const b = document.querySelector('label[for=passFail] + .infoButton').getBoundingClientRect();
            const [x,y] = getComputedStyle(tip).transformOrigin.split(' ').map(parseFloat);
            return Math.abs(x + parseFloat(tip.style.left) - b.left - b.width / 2) < 2 &&
                Math.abs(y - (r.top < b.top ? tip.offsetHeight : 0)) < 2;
        })()""")
        for checked in (True, False):
            click("#passFail", wait=65)
            assert js("document.querySelector('#passFail').checked") == checked
            assert js("getComputedStyle(document.querySelector('#passFail'),'::before').animationName") == (
                "none" if reduced else "toggleSquash")
            pump(170)
        click('[data-category="MCP server"]')
        with patch.object(mw.app, "clipboard") as clipboard:
            click("[data-copy-mcp]", wait=230)
            clipboard.return_value.setText.assert_called_once()
        assert js("""(() => {
            const btn = document.querySelector('[data-copy-mcp]');
            const [copy, check] = btn.querySelectorAll('svg');
            return btn.textContent.trim() === 'Copied' && getComputedStyle(copy).opacity === '0' &&
                getComputedStyle(copy).filter.includes('blur') && getComputedStyle(check).opacity === '1' &&
                copy.getBoundingClientRect().x < check.getBoundingClientRect().right;
        })()""")
        click("[data-close-settings]", wait=450)
        print(design, "motion OK")


def check_finder(addon):
    from unittest.mock import patch
    from aqt.qt import QKeySequence, Qt
    from PyQt6.QtTest import QTest

    def find(web, query, modifier=Qt.KeyboardModifier.ControlModifier, expected="Python"):
        web.setFocus()
        QTest.keyClick(web.focusProxy(), Qt.Key.Key_D, modifier)
        pump(300)
        assert js("document.activeElement.matches('#ba-finder input')", web)
        QTest.keyClicks(web.focusProxy(), query)
        pump(200)
        assert js("document.activeElement.value", web) == query
        assert js("document.querySelector('#ba-matches [aria-selected=true] strong').textContent", web) == expected

    def edit(web, query):
        def check(value, start, end):
            pump(100)
            actual = js("""(() => {
                const input = document.activeElement;
                return [input.value, input.selectionStart, input.selectionEnd];
            })()""", web)
            assert actual == [value, start, end], actual

        def shortcut(name):
            sequence = QKeySequence.keyBindings(getattr(QKeySequence.StandardKey, name))[0]
            QTest.keySequence(web.focusProxy(), sequence)
            pump(100)

        n = len(query)
        QTest.keyClick(web.focusProxy(), Qt.Key.Key_Left, Qt.KeyboardModifier.ShiftModifier)
        check(query, n - 1, n)
        QTest.keyClick(web.focusProxy(), Qt.Key.Key_Right, Qt.KeyboardModifier.ShiftModifier)
        check(query, n, n)
        with patch.dict(mw.pm.profile, betterankiKeys={"togglePet": ["Ctrl+A"]}):
            for sequence in QKeySequence.keyBindings(QKeySequence.StandardKey.SelectAll):
                QTest.keyClick(web.focusProxy(), Qt.Key.Key_Right)
                QTest.keySequence(web.focusProxy(), sequence)
                check(query, 0, n)
        shortcut("Copy")
        assert mw.app.clipboard().text() == query
        if sys.platform == "darwin":
            control = Qt.KeyboardModifier.MetaModifier
            QTest.keyClicks(web.focusProxy(), "abc")
            QTest.keyClick(web.focusProxy(), Qt.Key.Key_A, control)
            check("abc", 0, 3)
            QTest.keyClick(web.focusProxy(), Qt.Key.Key_C, control)
            pump(100)
            assert mw.app.clipboard().text() == "abc"
            mw.app.clipboard().setText(query)
            QTest.keyClick(web.focusProxy(), Qt.Key.Key_V, control)
            check(query, n, n)
            shortcut("SelectAll")
        QTest.keyClicks(web.focusProxy(), "zzz")
        check("zzz", 3, 3)
        shortcut("SelectAll")
        shortcut("Paste")
        check(query, n, n)
        shortcut("SelectAll")
        shortcut("Cut")
        check("", 0, 0)
        shortcut("Undo")
        check(query, 0, n)
        shortcut("Redo")
        check("", 0, 0)
        selected = "document.activeElement.getAttribute('aria-activedescendant')"
        first = js(selected, web)
        QTest.keyClick(web.focusProxy(), Qt.Key.Key_Down, Qt.KeyboardModifier.ShiftModifier)
        pump(100)
        assert js(selected, web) == first
        QTest.keyClick(web.focusProxy(), Qt.Key.Key_Down)
        pump(100)
        assert js(selected, web) != first
        # Include platform alternatives such as Shift+Insert where Qt supports them.
        for sequence in QKeySequence.keyBindings(QKeySequence.StandardKey.Paste):
            shortcut("SelectAll")
            QTest.keySequence(web.focusProxy(), sequence)
            check(query, n, n)
        assert js("document.querySelector('#ba-matches [aria-selected=true] strong').textContent", web) == "Python"

    python_id = str(mw.col.decks.by_name("Knowledge Base::SWE::Python")["id"])
    if os.getenv("BA_TEST_NATIVE_FINDER"):
        addon.conf.update(design="still", theme="dark")
        addon.appearance()
        pump(300)
        find(view, "pyt")
        edit(view, "pyt")
        QTest.keyClick(view.focusProxy(), Qt.Key.Key_Escape)
        pump(200)
        assert not addon.dashboard_finder
        addon.conf.update(design="native", showDeckOverview=True)
        addon.appearance()
        pump(800)
        assert not view.isVisible()
        find(mw.web, "swe pyt")
        edit(mw.web, "swe pyt")
        assert addon.finding
        assert js("""(() => {
            const dialog = document.querySelector('#ba-finder');
            return getComputedStyle(dialog).fontSize === '14px' &&
                getComputedStyle(dialog, '::backdrop').backgroundColor === 'rgba(0, 0, 0, 0.35)';
        })()""", mw.web)
        shot("native-finder-dark")
        for bar in (mw.toolbarWeb, mw.bottomWeb):
            assert js("getComputedStyle(document.getElementById('ba-finder-shade')).backgroundColor === 'rgba(0, 0, 0, 0.35)'", bar)
        click("#ba-finder-shade", mw.bottomWeb)
        assert not addon.finding and mw.state == "deckBrowser"
        find(mw.web, "pyt", Qt.KeyboardModifier.MetaModifier if sys.platform == "darwin" else Qt.KeyboardModifier.ControlModifier)
        QTest.keyClick(mw.web.focusProxy(), Qt.Key.Key_Return)
        pump(1100)
        assert not addon.finding and mw.state == "overview"
        assert str(mw.col.decks.get_current_id()) == python_id
        find(mw.web, "pyt")
        QTest.keyClick(mw.web.focusProxy(), Qt.Key.Key_Escape)
        pump(250)
        assert not addon.finding and mw.state == "overview"
        click("#study", mw.web, 1200)
        card = mw.reviewer.card.id
        find(mw.web, "python")
        QTest.keyClick(mw.web.focusProxy(), Qt.Key.Key_Escape)
        pump(250)
        assert not addon.finding and mw.state == "review" and mw.reviewer.card.id == card
        addon.conf.update(theme="light", showDeckOverview=False)
        addon.appearance(explicit_theme=True)
        pump(500)
        addon.study(str(mw.col.decks.id("Empty")), lambda: None)
        pump(1400)
        assert mw.state == "overview" and mw.web.url().path() == "/congrats"
        find(mw.web, "pyt")
        shot("native-finder-light")
        assert js("""(() => {
            const dialog = document.getElementById('ba-finder');
            const mark = getComputedStyle(dialog.querySelector('mark'));
            return getComputedStyle(dialog).fontSize === '14px' && mark.padding === '0px';
        })()""", mw.web)
        QTest.keyClick(mw.web.focusProxy(), Qt.Key.Key_Return)
        pump(1400)
        assert not addon.finding and mw.state == "review" and str(mw.reviewer.card.did) == python_id
        addon.go("Settings")
        pump(900)
        find(view, "sample chi", expected="Child")
        QTest.keyClick(view.focusProxy(), Qt.Key.Key_Return)
        pump(1250)
        browser = next(w for w in app.topLevelWidgets() if w.isVisible() and type(w).__name__ == "Browser")
        assert not addon.pending_page and not view.isVisible()
        assert browser.table.len() == 6
        QTest.keyClick(browser, Qt.Key.Key_D, Qt.KeyboardModifier.ControlModifier)
        pump(550)
        assert js("document.activeElement.matches('#ba-finder input')", mw.web)
        QTest.keyClick(mw.web.focusProxy(), Qt.Key.Key_Escape)
        browser.close()
        pump(400)
        print("Native finder OK")
        return
    addon.conf.update(theme="light")
    addon.appearance()
    pump(200)
    for page in ("Decks", "Add", "Browse", "Stats"):
        addon.go(page)
        pump(650)
        find(view, "sample chi", expected="Child")
        QTest.keyClick(view.focusProxy(), Qt.Key.Key_Escape)
        pump(180)
    addon.go("Settings")
    pump(450)
    find(view, "sample chi", expected="Child")
    assert js("document.querySelector('#preferences').open")
    QTest.keyClick(view.focusProxy(), Qt.Key.Key_Return)
    pump(900)
    assert js("""!document.querySelector('#preferences[open], #ba-finder') &&
        !!document.querySelector('[data-tag="Sample::Child"][aria-pressed=true]')""")
    addon.go("Decks")
    pump(500)
    find(view, "swe pyt")
    edit(view, "swe pyt")
    assert js("""(() => {
        const dialog = document.querySelector('#ba-finder');
        const row = dialog.querySelector('[aria-selected=true]');
        const title = row.querySelector('strong mark'), path = row.querySelector('small mark');
        const style = getComputedStyle(dialog, '::backdrop');
        const center = el => {
            const box = el.getBoundingClientRect();
            return box.top + box.height / 2;
        };
        return title.textContent === 'Pyt' && path.textContent === 'SWE' &&
            getComputedStyle(title).color !== getComputedStyle(path).color &&
            getComputedStyle(title).fontWeight === '500' &&
            !row.hasAttribute('title') && !row.querySelector('svg:first-child') &&
            Math.abs(center(row) - center(row.querySelector('svg'))) < 1 &&
            Math.abs(center(dialog) - innerHeight / 2) < 1 &&
            getComputedStyle(row).marginTop === '4px' && getComputedStyle(row).paddingLeft === '14px' &&
            style.backdropFilter === 'none' && style.backgroundColor === 'rgba(18, 19, 17, 0.38)' &&
            getComputedStyle(dialog.querySelector('#ba-matches')).scrollbarWidth === 'thin';
    })()""")
    shot("finder-light")
    QTest.keyClick(view.focusProxy(), Qt.Key.Key_Return)
    pump(600)
    assert js("document.querySelector('.deckStudy [data-start]')?.dataset.start") == python_id
    click(".deckStudy [data-start]", wait=1800)
    assert mw.state == "review"
    find(mw.web, "pyt")
    edit(mw.web, "pyt")
    check_finder_bars(True)
    shot("review-finder")
    QTest.keyClick(mw.web.focusProxy(), Qt.Key.Key_Escape)
    pump(250)
    assert not addon.finding and mw.state == "review" and mw.reviewer.state == "question"
    check_finder_bars(False)
    find(mw.web, "python")
    click("#ba-matches [aria-selected=true]", mw.web, 1000)
    assert mw.state == "deckBrowser"
    assert js("document.querySelector('.deckStudy [data-start]')?.dataset.start") == python_id
    addon.conf.update(showDeckOverview=False, theme="dark")
    addon.appearance()
    mw.resize(360, 540)
    pump(300)
    find(view, "python")
    js("""(() => {
        const input = document.activeElement;
        input.value = 'a';
        input.dispatchEvent(new Event('input'));
    })()""")
    pump(200)
    assert js("""(() => {
        const box = document.querySelector('#ba-finder').getBoundingClientRect();
        return box.width <= innerWidth && Math.abs(box.top + box.bottom - innerHeight) < 2;
    })()""")
    shot("finder-dark-narrow")
    js("""(() => {
        const input = document.activeElement;
        input.value = 'python';
        input.dispatchEvent(new Event('input'));
    })()""")
    click("#ba-matches [aria-selected=true]", wait=1800)
    assert mw.state == "review" and str(mw.reviewer.card.did) == python_id
    addon.conf.update(showPet=True, pet="cat", petPages="all")
    addon.appearance()
    mw.resize(1280, 860)
    pump(700)
    mw.reviewer._showAnswer()
    pump(400)
    find(mw.web, "pyt")
    check_finder_bars(True)
    shot("answer-finder-dark")
    # Compare the painted card with the gap between Hard and Good. A second
    # backdrop in the transparent footer would leave a band across this gap.
    frame = mw.grab().toImage()
    scale = frame.devicePixelRatio()
    def center_color(height):
        return frame.pixelColor(frame.width() // 2, frame.height() - round(height * scale))
    assert center_color(40) == center_color(98)
    QTest.keyClick(mw.web.focusProxy(), Qt.Key.Key_Escape)
    pump(300)
    shot("answer-before-settings")
    click(".brand", mw.toolbarWeb, wait=650)
    shot("answer-settings")
    assert addon.native_host.isVisible() and mw.web.isVisible() and not mw.bottomWeb.isVisible()
    assert js("getComputedStyle(document.querySelector('#ba-pet')).visibility === 'hidden'", mw.web)
    assert js("getComputedStyle(document.querySelector('#swiss')).backgroundColor === 'rgba(0, 0, 0, 0)'")
    assert js("getComputedStyle(document.querySelector('#preferences'), '::backdrop').backgroundColor === 'rgba(18, 19, 17, 0.467)'")
    click("[data-close-settings]", wait=400)
    assert mw.reviewer.state == "answer" and addon.pages.currentWidget() is addon.native_host
    assert js("getComputedStyle(document.querySelector('#ba-pet')).visibility === 'visible'", mw.web)
    click("[data-view=Decks]", mw.toolbarWeb, wait=850)
    click(".brand")
    shot("decks-settings")
    assert js("getComputedStyle(document.querySelector('.home')).visibility === 'visible'")
    find(view, "pyt")
    QTest.keyClick(view.focusProxy(), Qt.Key.Key_Escape)
    pump(250)
    assert js("document.querySelector('#preferences').open")
    find(view, "pyt")
    QTest.keyClick(view.focusProxy(), Qt.Key.Key_Return)
    pump(1800)
    assert mw.state == "review" and not addon.settings_open
    addon.go("Settings")
    pump(900)
    find(view, "sample chi", expected="Child")
    QTest.keyClick(view.focusProxy(), Qt.Key.Key_Return)
    pump(1600)
    assert mw.state == "deckBrowser" and not addon.pending_page
    assert js("""!document.querySelector('#preferences[open], #ba-finder') &&
        !!document.querySelector('[data-tag="Sample::Child"][aria-pressed=true]')""")
    print("Finder OK")


def check_voice_capture(addon):
    """Exercise the microphone callback, short commands and stalled-device recovery."""
    from unittest.mock import patch
    from aqt.qt import Qt
    from betteranki.voice import audio as module

    voice = addon.voice
    audio = voice.audio
    with (
        patch.dict(voice.config, enabled=True, wake=True, controller="Ollama", speech="Local"),
        patch.dict(voice.store.profile("controller", "Ollama"), model="test"),
        patch.dict(voice.store.profile("speech", "Local"), model="base"),
        patch.object(voice.runtime, "available", return_value=True),
        patch.object(mw.app, "checkPermission", return_value=Qt.PermissionStatus.Granted),
        patch.object(module, "QMediaDevices") as media,
        patch.object(module, "QAudioSource") as source,
        patch.object(module.VoiceInput, "open") as native,
        patch.object(audio, "card_audio", return_value=False),
        patch.object(voice, "work") as job,
        patch.object(voice, "answer") as answer,
    ):
        media.defaultAudioInput.return_value.isNull.return_value = False
        voice.listen()
        voice.open()
        native.assert_not_called()
        source.assert_called_once()
        device = source.return_value.start.return_value
        ready = device.readyRead.connect.call_args.args[0]

        def feed(raw):
            device.readAll.return_value = raw
            ready()

        # Even a quiet word immediately after a matching reply must reach the command parser.
        quiet = (b"\x00\x02" * 640 + b"\x00\x04" * 960) * 3
        silence = bytes(36000)
        feed(quiet + silence)
        job.call_args.args[1]("What is the capital of Italy?")
        answer.assert_called_once_with("What is the capital of Italy?")
        job.reset_mock()
        answer.reset_mock()
        voice.respond("Show, good, easy.")
        for noise in ("Thank you.", "Thank you, thank you!", "[Music]"):
            feed(quiet + silence)
            job.call_args.args[1](noise)
            job.reset_mock()
            answer.assert_not_called()
            assert voice.panel.status == "Listening"
        with patch.object(voice, "execute") as execute:
            for word, action, args in (
                ("Show.", "show", {}), ("Show answered.", "show", {}),
                ("Good!", "rate", {"rating": "good"}), ("Easy", "rate", {"rating": "easy"})
            ):
                feed(quiet[:2560] + silence)
                job.assert_called_once()
                job.call_args.args[1](word)
                execute.assert_called_once_with(action, args, word)
                job.reset_mock()
                execute.reset_mock()
            answer.assert_not_called()

        # A stalled stream gets one fallback, then a visible error, never a loop.
        assert audio.watchdog.isActive()
        audio.watchdog.timeout.emit()
        source.return_value.stop.assert_called_once()
        native.assert_called_once()
        assert audio.watchdog.isActive()
        audio.watchdog.timeout.emit()
        native.return_value.stop.assert_called_once()
        assert not audio.watchdog.isActive() and voice.panel.status == "Error"
        voice.config["wake"] = False
        voice.close()
        voice.open()
        assert audio.device is device and audio.watchdog.isActive()
        assert not voice.conversation
        with patch.object(voice, "answer", wraps=type(voice).answer.__get__(voice)), patch(
            "betteranki.voice.providers.control"
        ) as controller:
            for streaming in (False, True):
                voice.command("Explain the next topic")
                run, finish_old, _ = job.call_args.args
                run()
                turn = voice.thinking
                callbacks = controller.call_args.kwargs
                callbacks["on_thinking"]("Considering the question")
                if streaming:
                    callbacks["progress"]("First words", "")
                pump(50)
                assert voice.panel.status == ("Replying…" if streaming else "Thinking…")
                with patch.object(voice, "execute") as execute:
                    job.reset_mock()
                    voice.utterance(b"card audio", voice.snapshot(), playback=True)
                    job.assert_not_called()
                    assert voice.thinking is turn
                    # Check early detection and the even-volume endpoint fallback.
                    word = quiet[:2560] if streaming else b"\x00\x02" * 1600
                    feed(word)
                    if streaming:
                        assert turn.get("cancelled")
                    feed(silence)
                    assert turn["cancelled"] and voice.thinking is None
                    job.assert_called_once()
                    transcribe, complete, _ = job.call_args.args
                    with patch.object(voice.runtime, "transcribe", return_value="Show.") as recognize:
                        text = transcribe()
                        assert word in recognize.call_args.args[2]
                    assert callbacks["progress"]("Late words", "") is False
                    finish_old(("rate", {"rating": "easy"}))
                    execute.assert_not_called()
                    complete(text)
                    execute.assert_called_once_with("show", {}, "Show.")
            for index in range(6):
                voice.command(f"Tell me about topic {index}")
                run, done, _ = job.call_args.args
                run()
                done(("reply", {"text": "Result " + str(index) + "x" * 500}))
            history = controller.call_args.kwargs["history"]
            assert len(history) == 4 and len(history[0][1]) == 420
            assert history[0][0] == "Tell me about topic 1"
            voice.command("Find the languages deck")
            job.call_args.args[1](("decks", {"query": "romance", "suggestions": [
                "Languages::Italian", "Languages::Portuguese"
            ]}))
            assert len(voice.decks) == 2
            voice.command("No, it's none of those, you actually try to search something else")
            run, done, _ = job.call_args.args
            run()
            assert controller.call_args.args[-1] == ["decks"]
            assert controller.call_args.kwargs["history"][-1][0] == "Find the languages deck"
            done(("decks", {"query": "Economics"}))
            assert [name for _, name in voice.decks] == ["Knowledge Base::Economics"]
            voice.command("No, it's none of those")
            assert not voice.decks
            with patch.object(voice, "execute") as execute:
                voice.decks = [(1, "Default"), (2, "Languages")]
                voice.deck_reply_pending = True
                voice.command("I didn't want to go into any deck, I just wanted to answer goo to this question.")
                execute.assert_called_once_with("rate", {"rating": "good"}, "answer goo to this question.")
                assert not voice.decks
            voice.command("Wait, I do not want to go to a deck, I actually want you to explain my progress")
            run, done, _ = job.call_args.args
            run()
            state, tools = controller.call_args.args[-2:]
            assert not {"decks", "find_deck", "start"}.intersection(tools)
            assert not {"choices", "available_decks", "deck_search"}.intersection(state)
            assert not controller.call_args.kwargs["history"]
            done(("reply", {"text": "OK"}))
        # A late transcript must not act on the card after hiding and restoring Anki.
        with patch.object(voice, "command") as command:
            voice.utterance(b"test", voice.snapshot())
            complete = job.call_args.args[1]
            mw.hide()
            voice.tick()
            assert voice.active and voice.visibility_paused and not audio.source
            assert not audio.watchdog.isActive()
            mw.show()
            pump(200)
            voice.tick()
            assert voice.active and not voice.visibility_paused and audio.source
            complete("Good")
            command.assert_not_called()
        voice.close()
        assert not voice.conversation
        assert not audio.watchdog.isActive()
    print("Voice microphone, quick commands and recovery checks passed")


def check_browser_undo(addon):
    from unittest.mock import patch
    from betteranki import lookup

    voice = addon.voice
    addon.study(str(mw.col.decks.by_name("Knowledge Base")["id"]), lambda: None)
    pump(1800)
    assert mw.state == "review"
    addon.conf["webSearch"] = True
    voice.config.update(enabled=True, controller="Ollama", speech="Local", language="en-US")
    voice.store.profile("controller")["model"] = "test"
    voice.store.profile("speech")["model"] = "base"
    for tool in ("show", "rate", "undo", "search", "browser_open", "browser_close"):
        voice.store.permissions[tool] = True

    def command(words):
        voice.command(words)
        pump(650)
        event = voice.panel.calls.entries[0]
        assert event["status"] == "done", (words, event)
        return event

    def search(title):
        url = f"data:text/html,<title>{title}</title><div style='height:4000px'>{title}</div>"
        with patch.object(lookup, "request", return_value=(url, "", [])):
            event = command("Search")
        assert addon.lookup_panel.browser.title() == title
        return event

    with patch.object(voice.runtime, "available", return_value=True), patch.object(voice.audio, "start"):
        voice.open()
        card = mw.reviewer.card.id
        command("Show answer")
        rating = command("Good")
        step = mw.col.undo_status().last_step
        assert mw.reviewer.card.id != card
        opened = command("Open the side browser")
        panel = addon.lookup_panel
        assert panel.isVisible() and opened["canUndo"]
        command("Undo")
        assert panel.isHidden() and opened["status"] == "undone"
        first = search("first")
        js("window.scrollTo(0, 620)", panel.browser)
        pump(150)
        second = search("second")
        assert second["canUndo"] and not first["canUndo"]
        command("Undo the last search")
        assert panel.browser.title() == "first" and panel.isVisible()
        assert js("scrollY", panel.browser) == 620
        command("Close browser")
        assert panel.isHidden()
        command("Undo")
        assert panel.isVisible() and panel.browser.title() == "first"
        panel.close_button.click()
        search("from-closed")
        command("Undo")
        assert panel.isHidden()
        command("Open the side browser")
        assert panel.browser.title() == "first" and js("scrollY", panel.browser) == 620
        command("Undo")
        assert panel.isHidden()
        command("Undo")
        assert panel.isVisible()
        voice.undo_button(first)
        pump(400)
        assert panel.isHidden() and first["status"] == "undone"
        assert mw.col.undo_status().last_step == step and rating["status"] == "done"
        command("Undo")
        assert mw.reviewer.card.id == card and mw.reviewer.state == "question"
        command("Show answer")
        command("Good")
        search("third")
        command("Undo my last answer")
        assert mw.reviewer.card.id == card and panel.browser.title() == "third"
        command("Undo")
        assert panel.isHidden()
        voice.close()
    print("Side browser, search, scroll, close and rating undo passed")


def check_quick_voice_review(addon, directory):
    """Run short WAVs through the packaged recognizer and real review actions."""
    import wave
    from unittest.mock import patch

    voice = addon.voice
    addon.study(str(mw.col.decks.by_name("Knowledge Base")["id"]), lambda: None)
    pump(2000)
    assert mw.state == "review"
    voice.config.update(enabled=True, controller="Ollama", speech="Local", language="en-US")
    voice.store.profile("controller")["model"] = "test"
    voice.store.profile("speech")["model"] = "mac"
    with patch.object(voice.audio, "start"), patch.object(voice, "answer") as fallback:
        voice.open()
        for rating in ("good", "easy", "hard", "again"):
            assert mw.reviewer.state == "question"
            card_id = mw.reviewer.card.id
            for word in ("show", rating):
                with wave.open(str(Path(directory) / (word + ".wav"))) as clip:
                    assert clip.getparams()[:3] == (1, 2, 16000)
                    pcm = clip.readframes(clip.getnframes())
                voice.audio.capture(pcm + bytes(16000))
                assert voice.processing, word
                for _ in range(250):
                    pump(40)
                    if not voice.processing and not voice.pending:
                        break
                fallback.assert_not_called()
                entry = voice.panel.calls.entries[0]
                assert entry["status"] == "done", entry
                if word == "show":
                    assert entry["tool"] == "show" and mw.reviewer.state == "answer", entry
                    assert mw.reviewer.card.id == card_id
                else:
                    assert entry["tool"] == "rate" and entry["detail"].lower() == rating, entry
                    assert voice.last_grade[1] == card_id
                    pump(450)
        voice.close()
    with patch.object(voice.audio, "start"), patch("betteranki.voice.providers.request") as request:
        voice.config["controller"] = "DeepSeek"
        voice.store.profile("controller").update(model="test", key="test")
        voice.open()
        card_id = mw.reviewer.card.id
        voice.command("Show answered")
        pump(500)
        assert mw.reviewer.state == "answer"
        request.return_value = {"choices": [{"message": {"tool_calls": [
            {"function": {"name": "rate", "arguments": '{"rating":"Good"}'}}
        ]}}]}
        voice.command("Give this flashcard a good")
        for _ in range(100):
            pump(40)
            if not voice.processing and not voice.pending:
                break
        assert [tool["function"]["name"] for tool in request.call_args.kwargs["json"]["tools"]] == ["rate"]
        assert voice.last_grade[1] == card_id
        assert voice.panel.calls.entries[0]["detail"] == "Good"
        voice.close()
    print("Recorded quick commands and simulated DeepSeek grading passed")


def check_voice_pages(addon):
    import wave
    from unittest.mock import patch, Mock
    from PyQt6.QtMultimedia import QAudioFormat
    from aqt.qt import QLabel, QKeySequence, QEvent, QKeyEvent

    voice = addon.voice
    if size := os.getenv("BA_VOICE_PAGE_SIZE"):
        addon.apply_pref("uiSize", size)
    panel = voice.panel
    audio = voice.audio
    voice.config.update(enabled=True, controller="Ollama", speech="Local", language="en-US",
                        timeout=0, wake=False)
    voice.store.profile("controller")["model"] = "test"
    voice.store.profile("speech")["model"] = "mac"
    with wave.open(os.environ["BA_VOICE_AUDIO"]) as clip:
        assert clip.getparams()[:3] == (1, 2, 16000)
        speech = clip.readframes(clip.getnframes())
    audio.fmt = QAudioFormat()
    audio.fmt.setChannelCount(1)
    audio.fmt.setSampleRate(16000)
    audio.fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
    device = audio.device = Mock()
    def feed(raw):
        device.readAll.return_value = raw
        audio.read()
    def wait_for(predicate):
        for _ in range(250):
            pump(40)
            if predicate():
                return
        raise AssertionError((page, panel.state.text(), panel.transcript.text(), panel.trace.entries[-2:]))
    def shortcut(host):
        binding = QKeySequence(addon.bindings()["voiceSession"][0])[0]
        target = host.focusWidget() or host
        app.sendEvent(target, QKeyEvent(QEvent.Type.KeyPress, binding.key(), binding.keyboardModifiers()))
        pump(200)
        assert voice.active, (page, target)
    def visible(widget, host):
        assert widget.isVisibleTo(host) and widget.isVisible(), (page, widget)
        center = widget.mapTo(host, widget.rect().center())
        hit = host.childAt(center)
        assert hit is panel or panel.isAncestorOf(hit), (page, center, hit, widget.text())
    def capture(host, name):
        folder = os.getenv("BETTERANKI_SHOTS")
        if not folder:
            return
        path = str(Path(folder) / (design + "-" + name + ".png"))
        if app.platformName() != "cocoa":
            host.grab().save(path)
            return
        # QWidget.grab includes children even when WebEngine covers them on macOS.
        # Capture only the test profile's NSWindow, including the compositor layers.
        import ctypes as c
        import subprocess
        lib = c.CDLL("/usr/lib/libobjc.A.dylib")
        sel = c.CFUNCTYPE(c.c_void_p, c.c_char_p)(("sel_registerName", lib))
        send = c.CFUNCTYPE(c.c_void_p, c.c_void_p, c.c_void_p)(("objc_msgSend", lib))
        win = send(int(host.winId()), sel(b"window"))
        number = send(win, sel(b"windowNumber"))
        subprocess.run(["/usr/sbin/screencapture", "-x", "-o", "-l", str(number), path], check=True)
        if name.startswith("live-"):
            # Compare the glyphs inside the actual window with Qt's rendering.
            # Anchor to the bottom to exclude the native title bar.
            from aqt.qt import QImage, QPoint
            window = QImage(path)
            label = panel.transcript
            origin = label.mapTo(host, QPoint())
            scale = window.width() / host.width()
            expected = label.grab().toImage()
            actual = window.copy(round(origin.x() * scale),
                                 window.height() - round((host.height() - origin.y()) * scale),
                                 expected.width(), expected.height())
            def ink(image):
                base = image.pixelColor(0, 0).lightness()
                return {(x, y) for y in range(image.height()) for x in range(image.width())
                        if abs(image.pixelColor(x, y).lightness() - base) > 40}
            letters = ink(expected)
            overlap = len(letters & ink(actual)) / max(1, len(letters))
            assert overlap > .75, (page, overlap, path)

    def check(host=mw):
        print("Checking transcript on", page, type(host))
        if not voice.active:
            shortcut(host)
        visible(panel.state, host)
        assert panel.parentWidget() is host
        expected = {"Review": "review", "Overview": "Deck"}.get(page, page)
        if design == "native":
            expected = {"Decks": "deckBrowser", "Overview": "overview"}.get(page, expected)
        if host is not mw:
            expected = type(host).__name__
        assert voice.context()["page"] == expected, (voice.context()["page"], expected)
        feed(speech)
        assert "Transcribing" in panel.state.text()
        wait_for(lambda: bool(panel.transcript.text()))
        pump(240)
        visible(panel.transcript, host)
        capture(host, "live-" + page)
        if page == "Browse":
            voice.store.change("panelStyle", "transparent")
            addon.style_voice_panel()
            pump(250)
            capture(host, "transparent-" + page)
            voice.store.change("panelStyle", "solid")
            addon.style_voice_panel()
        feed(bytes(16000))
        assert not voice.processing and audio.loud
        feed(bytes(20800))
        assert panel.transcript.text()
        assert "Transcribing" in panel.state.text()
        visible(panel.state, host)
        wait_for(lambda: not voice.processing and not voice.pending)
        pump(300)
        labels = panel.trace.scroll.findChildren(QLabel, "userText")
        assert "show" in labels[-1].text().lower(), labels[-1].text()
        visible(labels[-1], host)
        capture(host, "done-" + page)
        if page != "Review":
            assert panel.calls.entries[0]["status"] == "failed"
        else:
            assert mw.reviewer.state == "answer"
    with patch.object(audio, "start"):
        for design in os.getenv("BA_PAGE_THEMES", "swiss still native").split():
            addon.conf.update(design=design, showPet=True, petPages="all", pet="cat")
            addon.appearance()
            pump(800)
            page = "Decks"
            check()
            for page in ("Add", "Browse", "Stats"):
                addon.go(page)
                pump(950)
                if design == "native":
                    host = next(w for w in app.topLevelWidgets() if w.isVisible()
                                and type(w).__name__ in ("AddCards", "NewAddCards", "Browser", "NewDeckStats", "DeckStats"))
                    host.activateWindow()
                    pump(200)
                    check(host)
                    host.close()
                    pump(450)
                    assert panel.parentWidget() is mw
                else:
                    check()
            addon.go("Decks")
            pump(550)
            page = "Settings"
            addon.go(page)
            pump(500)
            check()
            click("[data-close-settings]")
            page = "Overview"
            if design == "native":
                addon.go("overview:" + str(mw.col.decks.id("Knowledge Base::SWE::Python")))
                pump(850)
            else:
                click(".row .name", wait=500)
            check()
            page = "Review"
            if design == "native":
                click("#study", mw.web, wait=1200)
            else:
                target = int(js("document.querySelector('.deckStudy [data-start]').dataset.start"))
                voice.command("Start studying")
                wait_for(lambda: mw.state == "review" and not voice.pending)
                pump(950)
                assert mw.col.decks.get_current_id() == target
            check()
            voice.close()
            addon.go("Decks")
            pump(950)
    print("Voice page tests passed")


def check_pet_stacking(addon):
    from aqt.qt import QPoint

    # Put the panel and pet at the same point and hit-test the real Qt window.
    # No microphone or model is needed for this layout check.
    voice = addon.voice
    voice.timer.stop()
    voice.active = True
    panel = voice.panel
    panel.pos_saved = QPoint(0, mw.height())
    panel.bottom_pinned = True
    panel.update_text("Listening")

    def check_overlap(page, web):
        assert web.isVisible() and panel.isVisible(), (design, page)
        pos = js("""(() => {
            const restore = window.baPet?.restore || window.BA.restorePet;
            restore({kind:'cat',fraction:.12});
            const pets = document.querySelectorAll('#ba-pet');
            if (pets.length !== 1 || getComputedStyle(pets[0]).visibility !== 'visible') return;
            const r = pets[0].getBoundingClientRect();
            return [r.x+r.width/2, r.y+r.height/2];
        })()""", web)
        assert pos, (design, page)
        point = web.mapTo(mw, QPoint(*(round(x*web.zoomFactor()) for x in pos)))
        hit = mw.childAt(point)
        assert hit is panel or panel.isAncestorOf(hit), (design, page, hit, point, panel.geometry())
        shot(f"pet-voice-{design}-{page}")

    did = mw.col.decks.id("Knowledge Base::SWE::Python")
    for design in ("swiss", "still", "native"):
        addon.conf.update(design=design, showPet=True, petPages="all", pet="cat", petSize="small")
        addon.appearance()
        pump(650)
        if design == "native":
            check_overlap("Decks", mw.web)
        else:
            for page in ("Add", "Browse", "Stats", "Decks"):
                click(f".tabs [data-view={page}]", wait=400)
                check_overlap(page, view)
        addon.go("Settings")
        pump(450)
        click("[data-category=Study]")
        check_overlap("Settings", view)
        click("[data-close-settings]", wait=450)
        if design == "native":
            addon.go("overview:" + str(did))
            pump(800)
            check_overlap("Overview", mw.web)
            click("#study", mw.web, wait=900)
        else:
            click(".row .name", wait=500)
            check_overlap("Overview", view)
            click(".deckStudy [data-start]", wait=900)
        assert mw.state == "review"
        check_overlap("Review", mw.web)
        addon.go("Decks")
        pump(900)
    voice.close()
    print("Pet and voice panel stacking passed")


def check_pets(addon):
    from unittest.mock import patch
    from betteranki import lookup

    def wait_for_exit(web):
        # A small cat walks off at 52 px/s. Wait for the actual last frame
        # and for the native footer to be restored after the departure.
        for _ in range(100):
            if not js("!!document.querySelector('[data-ba-pet]')", web) and (web is not mw.web or not addon.pet_overlay):
                return
            pump(100)
        raise AssertionError("Pet did not finish leaving")

    script = "\n".join((src / "betteranki/web" / name).read_text() for name in ("pet-flight.js", "pet-art.js", "pets.js"))
    result = js("(() => { try { " + script + "\n" + (src / "tests/pets.js").read_text()
                + "\nreturn 'ok'; } catch (e) { return e.message + e.stack; } })()")
    assert result == "ok", result
    print("Pet motion checks passed")
    click(".brand")
    click("[data-category=Study]")
    click("#showPet")
    js("document.querySelector('#petList').scrollIntoView({block:'center'})")
    pump(350)
    pet = "document.querySelector('#ba-pet')"
    assert js(pet + ".dataset.motion") in ("walk", "emerge")
    assert js("!document.querySelector('[data-pref=petEntrance]')")
    shot("pet-preview")
    assert js("!document.getElementById('petSounds').checked")
    # Render the effects offline so the test never uses the speaker.
    js("""window.AudioContext = class {
        constructor() {
            const audio = new OfflineAudioContext(1,44100,44100);
            window.testPetAudio = audio;
            return new Proxy(audio, {get(ctx, prop) {
                if (prop === 'state') return 'running';
                if (prop === 'close') return () => Promise.resolve();
                const value = ctx[prop];
                return typeof value === 'function' ? value.bind(ctx) : value;
            }});
        }
    }; void 0""")
    click("#petSounds", wait=350)
    assert addon.conf["petSounds"]
    js("""window.testPetAudio.startRendering().then(b => {
        window.peak = b.getChannelData(0).reduce((max,n)=>Math.max(max,Math.abs(n)),0);
    }); void 0""")
    pump(180)
    assert js("window.peak > .01 && window.peak < .2")
    click("#petSounds")
    assert not addon.conf["petSounds"]
    for size, width in (("regular", 80), ("big", 106), ("small", 58)):
        old = js(f"(window.previousPet = {pet}).offsetWidth")
        click(f"[data-pref=petSize][data-value={size}]", wait=130)
        assert js(f"window.previousPet === {pet}")
        mid = js(pet + ".getBoundingClientRect().width")
        assert min(old, width) < mid < max(old, width), mid
        pump(300)
        assert js(pet + ".offsetWidth") == width
        for kind, motions in (("dog", ("walk", "emerge")), ("bird", ("fly",)), ("cat", ("walk", "emerge"))):
            js(f"window.oldSprite = document.querySelector('[data-ba-pet={kind}]'); void 0")
            click(f"[data-pref=pet][data-value={kind}]", wait=480)
            assert js(pet + ".offsetWidth") == width
            actual = js(pet + ".dataset.motion")
            if js(f"window.oldSprite === {pet}"):
                assert actual in ("rest", "walk", "emerge", "fly", "fall"), (kind, actual)
            else:
                assert actual in motions, (kind, actual)
            assert js(f"document.querySelectorAll('[data-ba-pet={kind}]').length") == 1
            if kind == "dog":
                assert js(pet + ".getBoundingClientRect().bottom === innerHeight")
            if size == "big":
                pump(490)
                assert js("""(() => {
                    const canvas = document.querySelector('#ba-pet').shadowRoot.querySelector('canvas');
                    const pixels = canvas.getContext('2d').getImageData(0,0,32,32).data;
                    return canvas.width === 32 && canvas.height === 32 &&
                        getComputedStyle(canvas).imageRendering === 'pixelated' &&
                        pixels.some((channel,i) => i%4 === 3 && channel === 255);
                })()""")
                shot("pet-" + kind)
    click("[data-close-settings]")
    assert js(pet + " === null")
    mode = pet + ".dataset.motion"
    box = pet + ".getBoundingClientRect()"
    from PyQt6.QtTest import QTest
    from aqt.qt import QLabel, QPoint, Qt

    def drag_to(left, top, web):
        target = web.focusProxy()
        x, y = js(f"[{box}.x+29, {box}.y+29]", web)
        end = QPoint(left, top)
        QTest.mousePress(target, Qt.MouseButton.LeftButton, pos=QPoint(round(x), round(y)))
        pump(80)
        QTest.mouseMove(target, end)
        pump(180)
        assert js(mode, web) == "drag"
        assert js(f"Math.abs({box}.left+29-{left})<3 && Math.abs({box}.top+29-{top})<3", web)
        QTest.mouseRelease(target, Qt.MouseButton.LeftButton, pos=end)
        pump(1550)

    addon.conf.update(petPages="all")
    addon.appearance()
    click(".row .name", wait=2100)
    drag_to(640, 250, view)
    button = "document.querySelector('.deckStudy [data-start]').getBoundingClientRect()"
    assert js(f"Math.abs({box}.bottom-{button}.top)<2")
    assert js(f"document.querySelector('.deckStudy > span').getBoundingClientRect().bottom <= {button}.top")
    shot("pet-study-now")
    # The live dashboard owns the button area until the whole reviewer is ready.
    paint = addon.paint_study
    samples = []
    def check_swap(reveal):
        point = mw.web.mapTo(mw, QPoint(mw.web.width()//2, mw.web.height()-50))
        widget = mw.childAt(point)
        samples.append((widget is view or view.isAncestorOf(widget)) and
                       not addon.native_host.mask().isEmpty() and
                       not addon.native_host.mask().intersects(addon.native_host.rect()))
        shot("pet-before-swap")
        paint(reveal)
    with patch.object(addon, "paint_study", check_swap):
        click(".deckStudy [data-start]", wait=650)
    assert samples == [True] and addon.pages.currentWidget() is addon.native_host
    assert js(pet + ".hasAttribute('data-stunned')", mw.web)
    click("#ba-trail button", mw.web, wait=750)
    addon.conf.update(petPages="study", language="it")
    addon.appearance()
    addon.study(str(mw.col.decks.by_name("Knowledge Base")["id"]), lambda: None)
    pump(2400)
    for _ in range(30):
        if js(mode, mw.web) == "rest":
            break
        pump(300)
    assert js(f"Math.abs({box}.bottom-innerHeight)<2", mw.web)
    assert js(f"Math.abs({box}.left+29-innerWidth/2) > 250 && {box}.left>40 && {box}.right<innerWidth-40", mw.web), js(
        f"[{mode}, {box}.left, {box}.right, innerWidth]", mw.web)
    shot("pet-entry")
    assert mw.web.height() == addon.study_host.height()
    assert not mw.bottomWeb.isVisible()
    assert js(f"{REVIEW_ROOT}.querySelector('#ansbut').getBoundingClientRect().top === innerHeight-80", mw.web)
    bubble = "document.querySelector('#ba-pet').shadowRoot.querySelector('span')"
    for _ in range(4):
        addon.pet_rating(mw.reviewer, mw.reviewer.card, 3)
    assert js(bubble + ".hidden", mw.web)
    addon.pet_rating(mw.reviewer, mw.reviewer.card, 3)
    pump(150)
    assert js(mode, mw.web) == "react", js(mode, mw.web)
    assert not js(bubble + ".hidden", mw.web)
    shot("pet-speech")
    assert js(bubble + ".textContent", mw.web) == "Ottimo lavoro!"
    for _ in range(6):
        addon.pet_rating(mw.reviewer, mw.reviewer.card, 1)
    assert js(bubble + ".textContent", mw.web) == "Ottimo lavoro!"
    drag_to(1090, 330, mw.web)
    with patch.object(lookup, "request", return_value=("about:blank", "", [])):
        addon.lookup("Claude", "", mw.reviewer.card)
    addon.lookup_panel.preferred = 840
    addon.lookup_panel.arrange()
    pump(230)
    assert js(mode, mw.web) == "bump", js(f"[{mode}, {box}.x, {box}.bottom, innerWidth,innerHeight]", mw.web)
    assert js(pet + ".hasAttribute('data-stunned')", mw.web)
    shot("pet-stunned")
    assert js(f"{box}.bottom < innerHeight - 5 && {box}.right <= innerWidth", mw.web)
    pump(600)
    shot("pet-rebound")
    assert js(f"Math.abs({box}.bottom-innerHeight)<2 && {box}.right < innerWidth-25", mw.web), js(
        f"[{box}.right, {box}.bottom, innerWidth, innerHeight, {mode}]", mw.web)
    # Settings spans both panes. The reviewer keeps its own coordinate system.
    center = js(f"{REVIEW_ROOT}.querySelector('#ansbut').getBoundingClientRect().left + "
                f"{REVIEW_ROOT}.querySelector('#ansbut').offsetWidth/2", mw.web)
    width = js("innerWidth", mw.web)
    js(f"window.baPet.restore({{kind:'cat',fraction:{center/width}}})", mw.web)
    click(".brand", mw.toolbarWeb, wait=400)
    assert js(f"innerWidth > {width} && Math.abs({box}.left + {box}.width/2 - {center}) < 2"
              f" && Math.abs({box}.bottom-innerHeight+80)<2")
    assert js("window.BA.petScene().width") == width
    click("[data-close-settings]", wait=400)
    assert js(f"Math.abs({box}.left + {box}.width/2 - {center}) < 2", mw.web)
    js("window.baPet.restore({kind:'cat',fraction:.85})", mw.web)
    pump(100)
    addon.close_lookup()
    pump(650)
    # The delayed impact and arc take 630 ms after the resize reaches
    # Chromium. Let the landing finish before aiming at the sprite's center.
    for _ in range(20):
        if js(mode, mw.web) != "bump":
            break
        pump(20)
    assert js(f"{box}.left >= 750 && {mode} === 'rest'", mw.web), js(f"[{box}.left, {mode}]", mw.web)
    # Text and separators aren't platforms.
    drag_to(450, 70, mw.web)
    assert js(f"Math.abs({box}.bottom-innerHeight)<2", mw.web)
    review_click("#ansbut", wait=200)
    assert js(mode, mw.web) == "bump", js(f"[{mode}, {box}.x, {box}.bottom, innerWidth,innerHeight]", mw.web)
    pump(600)
    assert js(f"{box}.right < 392", mw.web)
    drag_to(640, 200, mw.web)
    shot("pet-perch")
    assert js(f"Math.abs({box}.bottom-innerHeight+80)<2", mw.web)
    review_click('[data-ease="3"]', wait=500)
    assert mw.reviewer.state == "question"
    assert not js(pet + ".hasAttribute('data-stunned')", mw.web)
    assert js(f"Math.abs({box}.bottom-innerHeight+80)<2", mw.web)
    # Force opposite exit choices in the two documents. The foreground
    # preview's walk must continue on the card, even for a study-only cat.
    js("window.baPet.restore({kind:'cat',fraction:.26})", mw.web)
    click(".brand", mw.toolbarWeb, wait=450)
    for surface, value in ((view, .99), (mw.web, .01)):
        js(f"window.originalRandom = Math.random; Math.random = () => {value}; void 0", surface)
    click("#showPet", wait=120)
    exiting = "document.querySelector('[data-ba-pet=cat]')"
    assert js(exiting + ".dataset.motion") == "run"
    left = js(exiting + ".getBoundingClientRect().left")
    click("[data-close-settings]", wait=130)
    assert js(exiting + ".dataset.motion", mw.web) == "run"
    assert js(exiting + ".getBoundingClientRect().left", mw.web) < left
    assert not js("!!" + exiting)
    for surface in (view, mw.web):
        js("Math.random = window.originalRandom; void 0", surface)
    wait_for_exit(mw.web)
    assert not addon.pet_overlay and not js("!!" + exiting, mw.web)
    click(".brand", mw.toolbarWeb, wait=450)
    assert not js("!!" + exiting)
    click("#showPet")
    click("[data-close-settings]")
    click("#ba-trail button", mw.web, wait=800)
    assert mw.state == "deckBrowser" and mw.bottomWeb.mask().isEmpty()
    # All pages carries the pet through the separate reviewer webview.
    click(".brand")
    click("[data-category=Study]")
    click("[data-pref=pet][data-value=dog]")
    click("[data-pref=petPages][data-value=all]")
    # Closing the dialog must not hide the sprite until the next paint.
    assert js("""(() => {
        const dog = document.querySelector('#ba-pet');
        const before = dog.getBoundingClientRect();
        document.querySelector('[data-close-settings]').click();
        const after = dog.getBoundingClientRect();
        return dog.parentNode === document.body && after.width === before.width &&
            Math.abs(before.x-after.x)<1 && Math.abs(before.y-after.y)<1;
    })()""")
    pump(3100)
    for page in ("Stats", "Browse", "Add", "Decks"):
        click(f".tabs [data-view={page}]", wait=450)
        assert js(f"{box}.right > 0 && {box}.left < innerWidth && {pet}.offsetWidth === 58"), (
            page, js(f"[{box}.x, {box}.y, {box}.width, {mode}, innerWidth, innerHeight]"))
    drag_to(290, 190, view)
    # Start walking after the click, while Anki is loading the reviewer.
    # A click-time position would leave the dog standing still at 290.
    origin = js("""(() => {
        document.querySelector('[data-start="auto"]').click();
        const pose = window.BA.petPose();
        pose.animation.motion = {mode:"walk", target:465, speed:60};
        pose.animation.last = (performance.timeOrigin+performance.now())/1000;
        pose.animation.distance = 37;
        pose.facing = 1;
        window.BA.restorePet(pose);
        return pose.animation.last;
    })()""")
    pump(850)
    assert mw.state == "review"
    walk = js("window.baPet.pose()", mw.web)
    elapsed = walk["animation"]["last"] - origin
    assert walk["animation"]["motion"]["mode"] == "walk", walk
    assert abs(walk["fraction"]*1280 - (290+60*elapsed)) < 3, walk
    assert abs(walk["animation"]["distance"] - (37+60*elapsed*32/58)) < 2, walk
    # The settings preview follows the reviewer's perches, even though
    # the dialog lives in a separate document.
    drag_to(640, 210, mw.web)
    click(".brand", mw.toolbarWeb, wait=600)
    assert js("document.activeElement.id === 'preferences'")
    assert js(f"Math.abs({box}.bottom-innerHeight+80)<2"), js(box+".bottom")
    js(f"window.previewDog = {pet}; void 0")
    click("[data-pref=pet][data-value=bird]", wait=180)
    assert js("window.previewDog.dataset.motion") == "hop"
    assert js(mode) == "fly"
    shot("pet-switch")
    click("[data-pref=pet][data-value=dog]", wait=90)
    assert js(f"window.previewDog === {pet}")
    click("[data-close-settings]", wait=1250)
    drag_to(880, 230, mw.web)
    click("#ba-trail button", mw.web, wait=750)
    assert js(f"Math.abs({box}.left+29-880)<3"), js(box + ".left")
    # Returning during an exit must transfer the departing dog (which has
    # already lost its active ID), then remove it exactly once.
    click('[data-start="auto"]', wait=850)
    js("""window.baPet.restore({kind:'dog',fraction:.30});
        Math.random = () => .9;
        pycmd('better-pet:remove')""", mw.web)
    pump(130)
    dog = "document.querySelector('[data-ba-pet=dog]')"
    assert js(dog + ".dataset.motion", mw.web) == "run"
    before = js(dog + ".getBoundingClientRect().left", mw.web)
    click("#ba-trail button", mw.web, wait=400)
    assert mw.state == "deckBrowser" and js(dog + ".dataset.motion") == "run"
    assert js(dog + ".getBoundingClientRect().left") < before
    wait_for_exit(view)
    assert not js("!!" + dog)
    click(".brand")
    click("[data-category=Study]")
    click("#showPet")
    click("[data-pref=petPages][data-value=other]")
    click("[data-close-settings]")
    assert js("!!" + pet)
    js("window.BA.restorePet({kind:'dog',fraction:.30})")
    click('[data-start="auto"]', wait=100)
    for _ in range(30):
        if js("!!document.querySelector('[data-ba-pet=dog]')", mw.web):
            break
        pump(30)
    assert mw.state == "review" and not js("!!" + pet, mw.web)
    assert js("['dig','run','hop'].includes(document.querySelector('[data-ba-pet=dog]')?.dataset.motion)", mw.web), (
        addon.pet_overlay, addon.pet_leaving, addon.pending_study,
        js("({motion:document.querySelector('[data-ba-pet=dog]')?.dataset.motion,scene:window.baPet?.previewState()})", mw.web),
    )
    wait_for_exit(mw.web)
    assert not addon.pet_overlay and mw.bottomWeb.mask().isEmpty()
    # Enable, resize, and disable the pet in an existing review.
    card = mw.reviewer.card
    click(".brand", mw.toolbarWeb, wait=600)
    assert js("document.querySelector('#showPet').getBoundingClientRect().width > 0")
    assert not js("!!document.querySelector('[data-ba-pet]')")
    assert not addon.pet_overlay
    # Verify switching other -> study in light mode shows no black stripe across the answer bar.
    addon.conf.update(theme="light")
    addon.appearance()
    pump(200)
    click("[data-pref=petPages][data-value=study]", wait=50)
    for step_idx in range(15):
        img = mw.grab().toImage()
        scale = img.devicePixelRatio()
        y = img.height() - round(40 * scale)
        sample = [img.pixelColor(round(img.width() * f), y) for f in (0.1, 0.25, 0.75, 0.9)]
        assert all(c.red() + c.green() + c.blue() > 90 for c in sample), (step_idx, [(c.red(), c.green(), c.blue()) for c in sample])
        if js("!!document.querySelector('#ba-review-bar') && getComputedStyle(document.querySelector('#ba-review-bar')).visibility === 'visible'", mw.web):
            break
        pump(30)
    assert js(f"{REVIEW_ROOT}.querySelector('#ansbut').getBoundingClientRect().top === innerHeight-80", mw.web)
    assert addon.bar_cover is None or not addon.bar_cover.isVisible()
    click("[data-pref=petSize][data-value=regular]")
    click("[data-pref=showRemaining][data-value=always]")
    click("[data-toggle-pref=hideStudyNav]")
    click("[data-close-settings]", wait=1600)
    assert mw.reviewer.card is card and addon.pet_overlay
    assert js(pet + ".offsetWidth === 80", mw.web)
    assert js(f"{REVIEW_ROOT}.querySelector('#ba-counts').getBoundingClientRect().bottom === innerHeight-80", mw.web)
    # Test the three 3-keycap toggle shortcuts while studying.
    mw.web.setFocus()
    mod = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier
    QTest.keyClick(mw.web.focusProxy(), Qt.Key.Key_H, mod)
    pump(250)
    assert not addon.conf["hideStudyNav"] and mw.toolbarWeb.isVisible()
    QTest.keyClick(mw.web.focusProxy(), Qt.Key.Key_H, mod)
    pump(250)
    assert addon.conf["hideStudyNav"] and not mw.toolbarWeb.isVisible()
    with patch.object(addon.mcp, "configure", side_effect=lambda name, val: setattr(addon.mcp, "listener", object() if val else None)):
        QTest.keyClick(mw.web.focusProxy(), Qt.Key.Key_M, mod)
        pump(200)
        assert addon.mcp.listener is not None
        assert any(w.text() == "Server MCP attivato" for w in mw.findChildren(QLabel))
        QTest.keyClick(mw.web.focusProxy(), Qt.Key.Key_M, mod)
        pump(200)
        assert addon.mcp.listener is None
        assert any(w.text() == "Server MCP disattivato" for w in mw.findChildren(QLabel))
    QTest.keyClick(mw.web.focusProxy(), Qt.Key.Key_K, mod)
    pump(200)
    assert not addon.conf["showPet"]
    QTest.keyClick(mw.web.focusProxy(), Qt.Key.Key_K, mod)
    pump(200)
    assert addon.conf["showPet"]
    shot("pet-from-review")
    def pet_menu(value):
        js(f"""{pet}.dispatchEvent(new MouseEvent('contextmenu', {{
            button:2,clientX:{box}.left+40,clientY:{box}.top+35,bubbles:true,cancelable:true
        }}))""", mw.web)
        # A resize beside the answer buttons can launch the dog. Its menu
        # follows the descent and settles into "think" only at touchdown.
        pump(100)
        assert addon.pet_menu
        for _ in range(25):
            if js(mode, mw.web) != "thinkDrop":
                break
            pump(40)
        assert js(mode, mw.web) == "think", js("window.baPet.previewState()", mw.web)
        assert js(f"""(() => {{
            const menu = {pet}.shadowRoot.querySelector('.dropmenu');
            const button = menu.querySelector('[data-value=small]');
            const sizes = [...menu.querySelectorAll('[role=menuitemradio]')];
            return sizes.map(el => el.textContent).join("") === "SML" &&
                sizes.every(el => el.offsetTop === sizes[0].offsetTop) &&
                getComputedStyle(button).color === getComputedStyle(menu).color &&
                getComputedStyle(button).color === 'rgb(25, 26, 24)';
        }})()""", mw.web)
        shot("pet-menu")
        js(f"{pet}.shadowRoot.querySelector('[data-value={value}]').click()", mw.web)
        pump(500)
        assert not addon.pet_menu
    pet_menu("big")
    assert addon.conf["petSize"] == "big" and js(pet + ".offsetWidth", mw.web) == 106
    saved_pet = {key: addon.conf[key] for key in ("pet", "petSize", "petPages", "petSpeech", "petSounds")}
    js("window.baPet.restore({kind:'dog',fraction:.26,height:140})", mw.web)
    pet_menu("remove")
    assert not addon.conf["showPet"] and not js("!!" + pet, mw.web)
    wait_for_exit(mw.web)
    assert not addon.pet_overlay and not js("!!document.querySelector('[data-ba-pet]')", mw.web)
    assert js("innerHeight", mw.bottomWeb) == 119
    click("#ba-settings", mw.web, wait=650)
    assert js("""(() => {
        const row = document.querySelector('#passFail').closest('.prefToggle').nextElementSibling;
        return row.querySelector('#showPet:enabled:not(:checked)') !== null;
    })()""")
    click("#showPet")
    assert addon.conf["showPet"] and all(addon.conf[key] == value for key, value in saved_pet.items())
    js("window.BA.restorePet({kind:'dog',fraction:.30})")
    click("[data-pref=petPages][data-value=other]", wait=120)
    assert addon.pet_overlay
    assert js("['dig','run','hop'].includes(document.querySelector('[data-ba-pet=dog]')?.dataset.motion)")
    click("[data-pref=petSize][data-value=small]")
    click("[data-toggle-pref=hideStudyNav]")
    click("[data-close-settings]")
    wait_for_exit(mw.web)
    assert mw.reviewer.card is card and not addon.pet_overlay
    assert not js("!!document.querySelector('[data-ba-pet]')", mw.web)
    click("#ba-trail button", mw.web, wait=700)
    assert js("!!" + pet)
    # Force a line into the normal flight path, then reveal during the flight.
    addon.conf.update(pet="bird", petPages="all")
    addon.appearance()
    pump(350)
    flight = js("window.BA.petPose().animation.motion")
    addon.study(str(mw.col.decks.by_name("Knowledge Base")["id"]), lambda: None)
    pump(650)
    continued = js("window.baPet.pose().animation.motion", mw.web)
    assert flight["mode"] == "fly" and continued["mode"] == "fly", (flight, continued)
    for key in ("start", "duration", "target", "climb"):
        assert continued[key] == flight[key], (flight, continued)
    js("window.baPet.restore({kind:'bird',fraction:.8,facing:-1})", mw.web)
    js("""(() => {
        const line = document.createElement('span');
        line.style.cssText = 'position:fixed;left:55vw;top:calc(100vh - 185px);font:16px/20px sans-serif';
        line.textContent = 'Text along the flight path';
        document.querySelector('#qa').append(line);
        const pet = document.querySelector('#ba-pet');
        const state = window.baPet.pose();
        state.animation.motion.until = state.animation.last;
        const random = Math.random;
        Math.random = () => .1;
        try { window.baPet.restore(state); } finally { Math.random = random; }
        window.sampleFlight = () => {
            const box = pet.getBoundingClientRect();
            const text = line.getBoundingClientRect();
            return pet.dataset.motion === 'fly' && box.left < text.right && box.right > text.left
                ? Math.max(box.top - text.bottom, text.top - box.bottom) : null;
        };
    })()""", mw.web)
    for _ in range(120):
        clearance = js("sampleFlight()", mw.web)
        if clearance is not None:
            break
        pump(50)
    assert clearance is not None and clearance >= 0, clearance
    shot("bird-clear-of-text")
    js("window.baPet.restore({kind:'bird',fraction:.5,height:80})", mw.web)
    pump(150)
    assert js(f"Math.abs({box}.bottom-innerHeight+80)<2", mw.web)
    assert js(f"{REVIEW_ROOT}.querySelector('#ansbut').getBoundingClientRect().top === {box}.bottom", mw.web)
    shot("bird-show-answer")
    # Settings must leave the perch and the original rest deadline intact.
    resting = js("window.baPet.pose().animation.motion", mw.web)
    assert resting["mode"] == "rest"
    for _ in range(2):
        click(".brand", mw.toolbarWeb, wait=350)
        assert js("window.BA.petPose().animation.motion") == resting
        assert js(f"Math.abs({box}.bottom-innerHeight+80)<2 && !{pet}.hasAttribute('data-stunned')")
        assert js("document.activeElement.id === 'preferences' && getComputedStyle(document.activeElement).outlineStyle === 'none'")
        shot("bird-study-settings")
        click("[data-close-settings]", wait=350)
        assert js("window.baPet.pose().animation.motion", mw.web) == resting
        assert js(f"Math.abs({box}.bottom-innerHeight+80)<2 && !{pet}.hasAttribute('data-stunned')", mw.web)
    # Start a flight across the dialog and check both WebView transfers.
    js("window.baPet.restore({kind:'bird',fraction:.35,height:310,facing:1,flying:true})", mw.web)
    def flight_path(web):
        # The Settings WebView also spans the toolbar. Compare heights above the floor.
        pose = js("window.BA.petPose()" if web is view else "window.baPet.pose()", web)
        animation = pose["animation"]
        path = animation["motion"]
        for key in ("feet", "cruise", "landing"):
            path[key] = animation["floor"] - path[key]
        return path

    flight = flight_path(mw.web)
    assert flight["mode"] == "fly"
    click(".brand", mw.toolbarWeb, wait=300)
    assert flight_path(view) == flight
    click("[data-close-settings]", wait=250)
    assert flight_path(mw.web) == flight
    review_click("#ansbut", wait=150)
    assert js(f"{box}.width > 0 && {box}.bottom > 0 && {box}.top < innerHeight", mw.web)
    print("Pet checks passed")


def check_lookup(addon):
    import json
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
        pump(180)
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
    assert js("Array.from(document.querySelectorAll('.providerList img')).filter(i => i.naturalWidth).length") == 15
    for name in ("Copilot", "Muse", "Qwen"):
        click(f"[data-extra={name}]")
        assert name in dict(lookup.targets(addon.prefs()))
        click(f"[data-extra={name}]")
    assert js("getComputedStyle(document.querySelector('[data-pref=engine][aria-pressed=true]')).transform") == "matrix(1, 0, 0, 1, 0, -2)"
    click("[data-pref=engine][data-value=Bing]")
    legacy = {"lookup:main:card": ["F10"], "lookup:Claude:card": ["F8"]}
    lookup.migrate_keys(legacy, "Claude")
    assert legacy["lookup:Claude:card"] == ["F8", "F10"]
    assert legacy["lookup:ChatGPT:card"] == [] and "lookup:main:card" not in legacy
    priority = ["ChatGPT", "Claude", "Gemini", "Grok", "DeepSeek", "Copilot", "Muse", "Qwen"]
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
    assert app.activePopupWidget() is None
    mw.web.contextMenuEvent(None)
    pump(150)
    popup = app.activePopupWidget()
    assert popup.actions()[0].text().replace("&", "") == "Copy"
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
    assert panel.site.accessibleName() and not panel.site.toolTip()
    assert all(b.toolTip() == b.accessibleName() == b.action_name for b in buttons.values())
    assert buttons["Close browser"].x() == 6
    assert panel.site.x() < buttons["Back"].x() < buttons["Forward"].x() < buttons["Reload"].x()
    panel.location(QUrl("https://example.org/" + "long-path/" * 16))
    assert not panel.site.toolTip()
    assert panel.site.text().endswith("…"), panel.site.text()
    assert panel.grip.y() == panel.browser.y() and panel.grip.height() == panel.browser.height()
    for title, prompt in (("first", "Explain this"), ("next", "")):
        panel.dismiss()
        panel.open_request(f"data:text/html,<title>{title}</title>", prompt, [])
        pump(350)
        assert panel.browser.title() == title
    assert buttons["Back"].isEnabled() and panel.browser.history().canGoBack()
    panel.browser.back()
    pump(350)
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
    from PyQt6.QtTest import QTest
    def press(modifiers=Qt.KeyboardModifier.NoModifier):
        QTest.keyClick(panel.browser.focusProxy(), Qt.Key.Key_Return, modifiers)
        pump(150)

    for markup in ('<textarea id="mobile-composer-prompt">hello</textarea>',
                   '<div contenteditable="true" id="prompt-textarea">hello</div>'):
        panel.browser.setHtml(f"""<form>{markup}
            <button type="button" data-testid="send-button" onclick="sent++">Send</button></form>
            <script>window.sent = 0; window.editor = document.querySelector('textarea,div');
            editor.focus()</script>""", page)
        pump(350)
        panel.browser.setFocus()
        press()
        assert js("sent", panel.browser) == 1, markup
        press(Qt.KeyboardModifier.ShiftModifier)
        assert js("sent", panel.browser) == 1
        assert js("(editor.value ?? editor.innerText).includes('\\n')", panel.browser)
        js("editor.onkeydown = e => { e.preventDefault(); sent++ }", panel.browser)
        press()
        assert js("sent", panel.browser) == 2
        js("editor.onkeydown = null; document.querySelector('button').disabled = true", panel.browser)
        press()
        assert js("sent", panel.browser) == 2

    panel.browser.setHtml('<textarea id="prompt-textarea">test</textarea>'
                          '<button data-testid="send-button" onclick="window.sent=true">Send</button>',
                          QUrl("https://example.org/"))
    pump(350)
    js("document.querySelector('textarea').focus()", panel.browser)
    press()
    assert js("!window.sent && document.querySelector('textarea').value.includes('\\n')", panel.browser)
    QTest.keyClick(panel.browser.focusProxy(), Qt.Key.Key_L, Qt.KeyboardModifier.ControlModifier)
    pump(100)
    assert mw.focusWidget() is panel.site and panel.site.selectedText() == panel.browser.url().toString()
    panel.browser.setFocus()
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
    for provider, url in lookup.CHATS.items():
        markup = {
            "ChatGPT": '<textarea id="mobile-composer-prompt"></textarea>',
            "Muse": '<div data-lexical-editor="true" contenteditable="true"></div>',
            "Qwen": '<textarea class="message-input-textarea"></textarea>',
            "Claude": '<div class="ProseMirror" contenteditable="true"></div>',
            "Gemini": '<rich-textarea><div contenteditable="true"></div></rich-textarea>',
        }.get(provider, '<textarea></textarea>')
        panel.prompt = ""
        panel.browser.setHtml(markup, QUrl(url))
        pump(250)
        panel.previous_drafts.clear()
        field = "document.querySelector('textarea,[contenteditable]')"
        read = f"({field}.value ?? {field}.innerText)"
        old = draft.replace("A question?", "Old question?")
        restore = f"(e => {{ e[e.isContentEditable ? 'innerText' : 'value'] = {json.dumps(old)} }})({field})"
        js(restore, panel.browser)
        if provider == "ChatGPT":
            # Simulate a controlled textarea reverting the first edit synchronously.
            js(f"""const composer = {field};
                composer.addEventListener("input", () => composer.value = "", {{once:true}});
                composer.addEventListener("input", e => window.lastInput = e.inputType);""", panel.browser)
        panel.open_request(url, draft, [])
        pump(250)
        assert js(read, panel.browser).split() == draft.split(), provider
        if provider == "ChatGPT":
            assert js("window.lastInput", panel.browser) == "insertReplacementText"
        new = draft.replace("A question?", "Newest question?")
        panel.open_request(url, old, [])
        panel.open_request(url, new, [])
        pump(250)
        js(restore + "; history.replaceState(null,'','/chat')", panel.browser)
        pump(700)
        assert js(read, panel.browser).split() == new.split(), provider
    # Each provider gets a fresh document. Simulate a provider restoring text
    # without its files, a responsive composer remount and a reveal in place.
    for name, color in (("front image.png", "blue"), ("back.png", "red")):
        pixel = lookup.QImage(16, 16, lookup.QImage.Format.Format_RGB32)
        pixel.fill(lookup.QColor(color))
        assert pixel.save(str(image.parent / name))
    card.question.return_value = ('<p>First\n<img src="front%20image.png"> then '
                                  '<img src="front image.png"/>?</p>')
    card.answer.return_value = card.question.return_value + '<hr>Second <img src="back.png">'
    card.answer.reset_mock()
    fixture = """<form><textarea></textarea><input type=file multiple accept="image/*"></form>
    <script>
    window.uploads = [];
    document.addEventListener('paste', e => {
        e.preventDefault();
        uploads.push(['paste', ...Array.from(e.clipboardData.files, f => f.name)]);
    });
    document.addEventListener('change', e => {
        if (e.target.files) uploads.push(['file', ...Array.from(e.target.files, f => f.name)]);
    });
    </script>"""
    value = "document.querySelector('textarea').value"
    def navigate(url):
        panel.browser.setHtml(fixture, url)

    for provider in [*lookup.CHATS, "ChatGPT"]:
        card.answer.reset_mock()
        front = lookup.request(provider, "First", card)
        card.answer.assert_not_called()
        assert len(front[2]) == 1 and front[1].count("[attach image 1]") == 2
        assert "Second" not in front[1] and "**Answer:**" not in front[1]
        answer = lookup.request(provider, "First", card, revealed=True)
        assert answer[2][:1] == front[2] and len(answer[2]) == 2
        assert answer[1].count("[attach image 1]") == 2
        assert "**Answer:**\nSecond [attach image 2]" in answer[1]
        method = "paste" if provider in ("ChatGPT", "Claude") else "file"
        with patch.object(panel.browser, "setUrl", side_effect=navigate) as load:
            panel.open_request(*front)
            pump(350)
            load.assert_called_once()
            if panel.previous_drafts.get(panel.origin):
                js(value + " = " + json.dumps(panel.previous_drafts[panel.origin]), panel.browser)
            pump(550)
            assert js(value, panel.browser) == front[1], provider
            assert js("uploads", panel.browser) == [[method, "image-1.png"]], provider
            assert panel.image_bar.isVisible() and not panel.image_buttons[1].isVisible()
            panel.preferred = 410
            panel.arrange()
            panel.open_request(*answer)
            pump(220)
            load.assert_called_once()
            assert js(value, panel.browser) == answer[1], provider
            assert panel.image_buttons[1].isVisible()
            panel.open_request(*answer)
            pump(200)
            if provider == "Qwen":
                pump(1700)
                assert panel.prompt_inserted
                js("document.querySelector('textarea').replaceWith(document.createElement('textarea'))", panel.browser)
            panel.preferred = 720
            panel.arrange()
            pump(500)
            assert js(value, panel.browser) == answer[1], provider
            assert js("uploads", panel.browser) == [[method, "image-1.png"], [method, "image-2.png"]], provider
            assert panel.x() == mw.web.width()
    with patch.object(mw.app, "clipboard") as clipboard, patch("aqt.utils.tooltip"):
        panel.image_buttons[1].click()
        copied = clipboard.return_value.setImage.call_args.args[0]
        assert copied.pixelColor(0, 0) == lookup.QColor("red")
    # Change providers before the earlier page finishes loading. Only the last
    # provider should receive the revealed side and both files.
    with patch.object(panel.browser, "setUrl", side_effect=navigate):
        panel.open_request(*lookup.request("Claude", "First", card))
        panel.open_request(*lookup.request("Qwen", "Second", card, revealed=True))
        pump(1100)
        assert panel.browser.url().host() == "chat.qwen.ai"
        assert "**Selected text:**\nSecond" in js(value, panel.browser)
        assert js("uploads", panel.browser) == [["file", "image-1.png", "image-2.png"]]
        panel.open_request(*lookup.request("Qwen", "", card))
        pump(1000)
        assert "Second" not in js(value, panel.browser)
        assert js("uploads", panel.browser) == [["file", "image-1.png"]]
    missing = lookup.Images(image.parent)
    assert missing.render('<img src="../private.png"><img src="missing.png"><img src="back.png">').strip().endswith("[attach image 1]")
    assert len(missing.files) == 1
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


def check_dialog_themes(addon):
    from unittest.mock import patch
    from aqt.browser.card_info import CardInfoDialog
    from aqt.deckoptions import DeckOptionsDialog
    from aqt.qt import QColor, QEvent, QMouseEvent, QPointF, Qt, QWebEngineScript
    from aqt.webview import AnkiWebView
    from betteranki.desktop import ACCENTS, PALETTES

    original_load = AnkiWebView.load_url

    def observe(web, url):
        # Record what was present as soon as the parser created the body.
        # A check after deck_options_did_load would miss the original flash.
        probe = QWebEngineScript()
        probe.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        probe.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        probe.setSourceCode("""
            (() => {
                const observer = new MutationObserver(() => {
                    if (!document.body) return;
                    observer.disconnect();
                    const root = document.documentElement;
                    window.firstTheme = [root.dataset.baDesign || "", root.dataset.ba || "",
                        !!document.querySelector("#ba-options, #ba-card-info")];
                });
                observer.observe(document, {childList:true, subtree:true});
            })();
        """)
        web.page().scripts().insert(probe)
        return original_load(web, url)

    def verify(dialog, design):
        web = dialog.web
        backgrounds = set()
        for _ in range(350):
            pump(12)
            if design != "native":
                backgrounds.add(dialog.grab().toImage().pixelColor(4, 4).name())
            if (web.isVisible() and web.mask().isEmpty() and getattr(dialog, "_ready", True)
                    and js("!!window.firstTheme", web)):
                break
        assert web.isVisible() and web.mask().isEmpty()
        first = js("window.firstTheme", web)
        expected = ["", "", False] if design == "native" else [design, addon.tone(), True]
        assert first == expected, (design, type(dialog), first, expected)
        if design != "native":
            bg = js("getComputedStyle(document.documentElement).getPropertyValue('--ba-bg').trim()", web)
            assert bg in dialog.styleSheet() and backgrounds == {bg}, (design, bg, backgrounds)

    mw.col.set_config("fsrs", True)
    card = mw.col.get_card(mw.col.find_cards("")[0])
    for design in ("swiss", "still", "native"):
        for tone in ("light", "dark", "system"):
            addon.conf.update(design=design, theme=tone, accent="orange")
            addon.appearance(explicit_theme=True)
            pump(150)
            with patch.object(AnkiWebView, "load_url", observe):
                info = CardInfoDialog(mw, mw, card)
                verify(info, design)
                info.reject()
                options = DeckOptionsDialog(mw, mw.col.decks.current())
                verify(options, design)
            web = options.web
            assert options._ready
            if design != "native":
                save = "document.querySelector('.button-bar button.primary')"
                before = js(f"getComputedStyle({save}).backgroundColor", web)
                assert js("""(() => {
                    const actions = [...document.querySelectorAll('.deck-options-page button.btn-primary')];
                    const save = document.querySelector('.button-bar button.primary');
                    const hrs = [...document.querySelectorAll('.deck-options-page hr')];
                    return actions.length >= 4 && actions.every(b =>
                        getComputedStyle(b).backgroundColor === getComputedStyle(save).backgroundColor)
                        && hrs.length > 0 && hrs.every(h => {
                            const s = getComputedStyle(h);
                            return s.opacity === '1' && s.borderTopColor !== 'rgb(32, 32, 32)';
                        });
                })()""", web), (design, tone, before)
                x, y = js(f"(() => {{const r={save}.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]}})()", web)
                point = QPointF(x, y)
                target = web.focusProxy()
                app.sendEvent(target, QMouseEvent(QEvent.Type.MouseMove, point, target.mapToGlobal(point),
                                                  Qt.MouseButton.NoButton, Qt.MouseButton.NoButton,
                                                  Qt.KeyboardModifier.NoModifier))
                pump(250)
                assert js(f"{save}.matches(':hover')", web)
                hovers = set()
                for accent in (ACCENTS if design == "swiss" else ("still",)):
                    if design == "swiss":
                        addon.conf["accent"] = accent
                        addon.appearance()
                        pump(180)
                    color = QColor(PALETTES[accent]["native"][addon.prefs()["dark"]])
                    sliders = js("""[...document.querySelectorAll('.easy-days-settings input[type=range]')]
                        .map(s => getComputedStyle(s).accentColor)""", web)
                    assert len(sliders) >= 7 and set(sliders) == {f"rgb{color.getRgb()[:3]}"}, sliders
                    hovers.add(js(f"getComputedStyle({save}).backgroundColor", web))
                assert before not in hovers and len(hovers) == (len(ACCENTS) if design == "swiss" else 1), hovers
            if tone == "dark":
                for next_design in ("native", "swiss", "still"):
                    addon.conf.update(design=next_design, accent="green")
                    addon.appearance()
                    pump(120)
                    count = int(next_design != "native")
                    assert js("document.querySelectorAll('#ba-options').length", web) == count
                    assert len(web.page().scripts().find("betteranki-dialog")) == count
            options.require_close()
            pump(100)
            print("Dialog themes passed", design, tone)


def check_size_tools(addon):
    from unittest.mock import patch
    from betteranki.sizing import PERCENT
    from betteranki.voice import providers

    voice = addon.voice
    if directory := os.getenv("BA_VOICE_SIZE_AUDIO"):
        import wave
        voice.config.update(enabled=True, controller="Ollama", speech="Local", language="en-US")
        voice.store.profile("controller")["model"] = "test"
        voice.store.profile("speech")["model"] = "mac"
        with patch.object(voice.audio, "start"), patch.object(voice, "answer") as fallback:
            voice.open()
            for clip, expected in (("increase", "l"), ("smaller", "default"), ("xl", "xl"),
                                   ("xs", "xs"), ("default", "default")):
                with wave.open(str(Path(directory) / (clip + ".wav"))) as source:
                    assert source.getparams()[:3] == (1, 2, 16000)
                    voice.audio.capture(source.readframes(source.getnframes()) + bytes(38400))
                assert voice.active and voice.processing, (clip, voice.panel.state.text())
                for _ in range(500):
                    pump(40)
                    if not voice.processing and not voice.pending:
                        break
                fallback.assert_not_called()
                assert addon.prefs_size() == expected, (clip, voice.panel.trace.entries[-2:])
                assert voice.panel.calls.entries[0]["tool"] == "set_size"
                print("Recognized", clip, expected)
            voice.close()
        voice.config["enabled"] = False
    addon.mcp.port = 0
    addon.mcp.configure("server", True)
    addon.mcp.port = addon.mcp.listener.port
    for tool in ("get_settings", "set_settings"):
        assert mcp_request(addon, name=tool)["error"]["code"] == -32602
        addon.mcp.configure(tool, True)
    voice.store.profile("controller", "Custom").update(key="secret-test-key", url="https://private.test")
    settings = mcp_call(addon, "get_settings")
    assert settings["values"]["uiSize"] == "default" and settings["sizePercent"] == PERCENT
    assert settings["values"]["voice.tools.set_size"] is True
    assert "secret-test-key" not in str(settings) and "private.test" not in str(settings)
    for key, value in (("uiSize", "xxl"), ("uiSize", True), ("voice.tool/set_size", False),
                       ("voice.tools.rate", "false"), ("voice.timeout", 14), ("voice.speechModel", "unknown"),
                       ("voice.controller/Custom/key", "secret"), ("voice.url", "bad"), ("mcpEnabled", False)):
        request = mcp_request(addon, name="set_settings", arguments=dict(name=key, value=value))
        assert request["result"]["isError"], request
    assert addon.ui_scale == 1 and voice.store.permissions["rate"] and voice.config["timeout"] == 0

    def change(key, value):
        out = mcp_call(addon, "set_settings", name=key, value=value)
        assert out == mcp_call(addon, "get_settings", name=key)
        return out[key]

    with patch.object(voice.audio, "start"), patch.object(voice, "check"):
        for key, value in (("uiSize", "xl"), ("voice.enabled", True), ("voice.language", "en-US"),
                           ("voice.timeout", 120), ("voice.visibleOnly", False), ("voice.panelStyle", "transparent"),
                           ("voice.controller", "Ollama"), ("voice.controllerModel", "test"),
                           ("voice.phrase", "Hey cards"), ("voice.tools.set_size", False)):
            assert change(key, value) == value
        assert abs(view.zoomFactor() - 1.2) < .001
        assert voice.panel.property("panelStyle") == "transparent"
        voice.open()
        assert voice.active
        voice.command("Make the text smaller")
        assert voice.panel.calls.entries[0]["status"] == "failed" and addon.prefs_size() == "xl"
        change("voice.tools.set_size", True)
        for design in ("swiss", "still", "native"):
            addon.apply_pref("design", design)
            pump(600)
            voice.panel.expand(True, animate=False)
            for sentence, expected in (("Set the font size to extra small", "xs"),
                                       ("I want you to increase the size of the text", "s"),
                                       ("Could you make the text bigger?", "default"),
                                       ("Zoom in", "l"), ("Set interface size to XL", "xl"),
                                       ("Increase text size", "xl"), ("Decrease the text size", "l"),
                                       ("Reset the font size", "default")):
                voice.command(sentence)
                pump(170)
                event = voice.panel.calls.entries[0]
                assert event["tool"] == "set_size" and event["status"] == "done", event
                assert addon.prefs_size() == expected and voice.active and not voice.pending
                assert f"{PERCENT[expected]}%" in event["detail"]
                assert mw.rect().contains(voice.panel.geometry())
                assert voice.panel.width() == round(voice.panel.DEFAULT_WIDTH * PERCENT[expected] / 100)
                assert voice.panel.state.font().pixelSize() == round(13 * PERCENT[expected] / 100)
                assert voice.panel.close_button.isVisible() and voice.panel.toggle.isVisible()
                if expected in ("xs", "xl"):
                    shot(design + "-voice-panel-" + expected)
            voice.execute("get_settings", {"name": "uiSize"})
            assert "default" in voice.panel.calls.entries[0]["detail"]
        change("voice.tools.update_settings", True)
        voice.execute("update_settings", {"name": "uiSize", "value": "S"})
        assert addon.prefs_size() == "s"
        change("voice.instantCommands", False)
        with patch.object(providers, "control", return_value=("set_size", {"size": "increase"})) as model:
            voice.command("Increase the text size")
            for _ in range(100):
                pump(30)
                if not voice.processing:
                    break
            assert model.call_args.args[6] == ["set_size"], model.call_args
            assert addon.prefs_size() == "default"
        change("voice.enabled", False)
        assert not voice.active and voice.panel.isHidden()
    addon.mcp.configure("set_settings", False)
    assert mcp_request(addon, name="set_settings", arguments={"name": "uiSize", "value": "xl"})["error"]["code"] == -32602
    addon.mcp.configure("server", False)
    print("MCP and voice interface size checks passed")


def check_sizes(addon):
    import aqt.utils
    from aqt.qt import QEvent, QKeyEvent, QKeySequence, QMenu, QPoint
    from aqt.webview import AnkiWebView
    from aqt.browser.card_info import CardInfoDialog
    from aqt.deckoptions import DeckOptionsDialog
    from betteranki.sizing import PERCENT

    def press(key, target=view):
        seq = QKeySequence(key)[0]
        for kind in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress):
            app.sendEvent(target.focusProxy() or target, QKeyEvent(kind, seq.key(), seq.keyboardModifiers()))
        pump(150)

    def verify(web, scale):
        assert abs(web.zoomFactor() - scale) < .001, (page, web, web.zoomFactor(), scale)
        if web.isVisible():
            width = js("innerWidth", web)
            assert abs(width * scale - web.width()) < 2, (page, width, scale, web.width())

    def check_page(name, web=None, selector=None, *, pet=False, host=mw):
        nonlocal page
        page = design + "-" + name
        print("Checking", page)
        for size in ("xs", "s", "default", "l", "xl"):
            addon.apply_pref("uiSize", size)
            pump(155)
            scale = PERCENT[size] / 100
            assert host.isVisible()
            if web:
                assert web.isVisible(), page
                verify(web, scale)
                if selector:
                    assert js(f"!!document.querySelector('{selector}')", web), (page, selector)
                if pet:
                    width = js("document.querySelector('#ba-pet')?.getBoundingClientRect().width", web)
                    assert width and abs(width * scale - 58) < 1, (page, width, scale)
            if host is not mw:
                for child in host.findChildren(AnkiWebView):
                    if child.isVisible():
                        verify(child, scale)
            for bar in (mw.toolbarWeb, mw.bottomWeb):
                if bar.isVisible():
                    verify(bar, scale)
                    # Native's transparent toolbar has a full-window backdrop.
                    # Measure the clickable controls, not the backdrop.
                    if native and bar is mw.toolbarWeb:
                        assert js("""[...document.querySelectorAll('a,button')].every(b =>
                            !b.offsetWidth || b.getBoundingClientRect().bottom <= innerHeight + 1)""", bar), page
                    else:
                        height = js("document.documentElement.offsetHeight", bar)
                        assert abs(height * scale - bar.height()) <= 2, (page, size, height, bar.height())
            if size in ("xs", "xl") and (folder := os.environ.get("BETTERANKI_SHOTS")):
                host.grab().save(str(Path(folder) / f"{page}-{size}.png"))

    page = "startup"
    assert addon.prefs()["uiScale"] == 1.2
    verify(view, 1.2)
    addon.apply_pref("uiSize", "default")
    pump(200)
    assert addon.prefs()["uiScale"] == view.zoomFactor() == 1
    click(".brand")
    assert js("Array.from(document.querySelectorAll('[data-pref=uiSize]'), b=>b.dataset.value)") == list(PERCENT)
    click("[data-pref=uiSize][data-value=s]")
    assert mw.addonManager.getConfig("betteranki")["uiSize"] == "s"
    for chord, expected in (("Ctrl+-", "xs"), ("Ctrl+-", "xs"), ("Ctrl+=", "s"),
                            ("Ctrl++", "default"), ("Ctrl+Shift++", "l"), ("Ctrl++", "xl"), ("Ctrl++", "xl")):
        press(chord)
        assert addon.prefs()["uiSize"] == expected, (chord, addon.prefs()["uiSize"])
        assert js("document.querySelector('[data-pref=uiSize][aria-pressed=true]').dataset.value") == expected
        assert str(PERCENT[expected]) + "%" in js("document.querySelector('#preferences #message').textContent")
    click("[data-pref=uiSize][data-value=default]")
    click("[data-close-settings]")
    for design in os.getenv("BA_PAGE_THEMES", "swiss still native").split():
        addon.conf.update(design=design, showPet=True, petPages="all", pet="cat", showXP=True)
        addon.appearance()
        addon.refresh()
        pump(950)
        native = addon.is_native()
        main = mw.web if native else view
        for _ in range(35):
            if js("!!document.querySelector('#ba-pet')", main):
                break
            pump(100)
        check_page("decks", main, pet=True)
        addon.go("Find")
        pump(420)
        check_page("finder", main, "#ba-finder[open]")
        click("#ba-finder button", main)
        for name in ("Add", "Browse", "Stats"):
            addon.go(name)
            pump(800)
            if native:
                host = next(w for w in app.topLevelWidgets() if w.isVisible()
                            and type(w).__name__ in ("AddCards", "NewAddCards", "Browser", "NewDeckStats", "DeckStats"))
                check_page(name, host=host)
                if name == "Stats":
                    tabs = host.findChild(aqt.qt.QTabWidget, "ba-stats-tabs")
                    tabs.setCurrentIndex(1)
                    pump(450)
                    check_page("stats-extra", tabs.currentWidget(), host=host)
                host.close()
                pump(350)
            else:
                check_page(name, view, {"Add": ".editor", "Browse": ".cardList [data-card]", "Stats": ".details .forecast"}[name], pet=True)
                mw.resize(390, 750)
                pump(180)
                assert js("document.querySelector('.screen').scrollWidth <= document.querySelector('.screen').clientWidth + 1"), page
                mw.resize(1280, 860)
                pump(200)
        addon.go("Decks")
        pump(600)
        addon.go("Settings")
        pump(550)
        for tab in ("General", "Study", "Shortcuts", "MCP server", "Voice"):
            click(f'[data-category="{tab}"]', wait=130)
            check_page("settings-" + tab, view, "#preferences[open]")
            assert js("document.querySelector('.settings').scrollWidth <= document.querySelector('.settings').clientWidth + 1"), page
            if tab == "General":
                mw.resize(390, 750)
                pump(260)
                shot(design + "-narrow-settings")
                assert js("""[...document.querySelectorAll('[data-pref=uiSize]')].every(b =>
                    b.offsetWidth && b.scrollWidth <= b.clientWidth + 1 && b.getBoundingClientRect().right <= innerWidth)"""), page
                mw.resize(1280, 860)
                pump(200)
        for subtab in ("Behavior", "Tools", "History"):
            click(f"[data-vtab={subtab}]", wait=120)
            check_page("voice-" + subtab, view, ".vRoot")
        click("[data-close-settings]", wait=500)
        if native:
            addon.go("overview:" + str(mw.col.decks.id("Knowledge Base::SWE::Python")))
            pump(750)
        else:
            did = mw.col.decks.id("Knowledge Base")
            click(f'.row .name[data-deck="{did}"]', wait=500)
        check_page("overview", main, "#study" if native else ".deckStudy", pet=True)
        click("#study" if native else ".deckStudy [data-start]", main, wait=1250)
        card = mw.reviewer.card
        check_page("question", mw.web, "#qa", pet=True)
        press("Ctrl+-", mw.web)
        assert addon.notice.isVisible() and "110%" in addon.notice.text()
        mw.reviewer.onEnterKey()
        pump(550)
        check_page("answer", mw.web, "#answer", pet=True)
        assert mw.reviewer.card is card and mw.reviewer.state == "answer"
        addon.go("Settings")
        pump(550)
        check_page("review-settings", view, "#preferences[open]", pet=True)
        click("[data-close-settings]", wait=600)
        assert mw.reviewer.card is card and mw.reviewer.state == "answer"
        panel = addon.study_browser()
        panel.open_browser()
        panel.browser.setHtml("<button>Look up</button>")
        pump(350)
        check_page("lookup", panel.browser, "button")
        assert panel.site.height() == panel.close_button.width() == round(34 * 1.2)
        panel.dismiss()
        if not native:
            press("E", mw.web)
            pump(450)
            check_page("edit", view, "#studyEditor[open]")
            click("[data-close-study-edit]", wait=450)
            assert mw.reviewer.card is card and mw.reviewer.state == "answer"
        addon.apply_pref("showPet", False)
        for _ in range(110):
            pump(110)
            if mw.bottomWeb.isVisible():
                break
        assert mw.bottomWeb.isVisible(), page
        check_page("buttons", mw.bottomWeb, "button[data-ease]")
        mw.resize(390, 750)
        pump(350)
        shot(design + "-narrow-review")
        if native:
            assert js("""[...document.querySelectorAll('.hitem')].every(b =>
                b.getBoundingClientRect().right <= innerWidth + 1 && b.getBoundingClientRect().bottom <= innerHeight + 1)""",
                mw.toolbarWeb), page
        assert js("""[...document.querySelectorAll('button[data-ease]')].every(b =>
            b.offsetWidth && b.getBoundingClientRect().left >= 0 && b.getBoundingClientRect().right <= innerWidth)""",
            mw.bottomWeb), page
        assert js("""(() => {
            const sides = [...document.querySelectorAll('#innertable .stat button')].filter(b => b.offsetWidth && b.offsetHeight);
            const middle = [...document.querySelectorAll('#middle .nobold, #middle button[data-ease]')].filter(el => el.offsetWidth && el.offsetHeight);
            return sides.every(a => {
                const ar = a.getBoundingClientRect();
                return middle.every(b => {
                    const br = b.getBoundingClientRect();
                    return ar.right <= br.left + 1 || ar.left >= br.right - 1 || ar.bottom <= br.top + 1 || ar.top >= br.bottom - 1;
                });
            });
        })()""", mw.bottomWeb), page
        mw.resize(1280, 860)
        pump(250)
        for create in (lambda: CardInfoDialog(mw, mw, card), lambda: DeckOptionsDialog(mw, mw.col.decks.current())):
            dialog = create()
            pump(700)
            check_page(type(dialog).__name__, dialog.web, host=dialog)
            if hasattr(dialog, "require_close"):
                dialog.require_close()
            else:
                dialog.reject()
            pump(150)
        from aqt.addons import AddonsDialog
        from aqt.preferences import Preferences
        from aqt.progress import ProgressDialog
        for cls, parent in ((AddonsDialog, mw.addonManager), (Preferences, mw), (ProgressDialog, mw)):
            dialog = cls(parent)
            if cls is ProgressDialog:
                dialog.form.label.setText("Checking…")
            dialog.show()
            pump(250)
            check_page(cls.__name__, host=dialog)
            if cls is AddonsDialog:
                dialog.activateWindow()
                pump(100)
                press("Ctrl+-", dialog)
                assert addon.prefs_size() == "l" and addon.notice.parentWidget() is dialog
                assert "110%" in addon.notice.text()
                addon.apply_pref("uiSize", "xl")
                mw.activateWindow()
            dialog.hide()
            for child in dialog.findChildren(AnkiWebView):
                child.cleanup()
            dialog.deleteLater()
            pump(100)
        menu = QMenu(mw)
        menu.addAction("Sample command")
        addon.style_menu(menu)
        menu.popup(QPoint(50, 50))
        pump(90)
        check_page("menu", host=menu)
        menu.close()
        aqt.utils.tooltip("Add-on installed", parent=mw, period=5000)
        pump(100)
        tip = aqt.utils._tooltipLabel
        check_page("tooltip", host=tip)
        assert "cellpadding=12" in tip.text()
        assert tip.height() >= tip.sizeHint().height()
        aqt.utils.closeTooltip()
        addon.message("Sync complete")
        pump(220)
        assert addon.notice.isVisible() and addon.notice.font().pixelSize() == round(14 * 1.2)
        assert addon.notice.geometry().bottom() < mw.bottomWeb.mapTo(mw, QPoint()).y()
        shot(design + "-sync")
        addon.go("Decks")
        pump(650)
        addon.apply_pref("showPet", True)
        empty = mw.col.decks.id("Empty")
        if native:
            mw.col.decks.select(empty)
            mw.moveToState("overview")
        else:
            addon.study(str(empty), lambda: None)
        pump(1200)
        check_page("finished", mw.web, ".congrats" if native else "#ba-decks", pet=True)
        addon.go("Decks")
        pump(600)
        addon.apply_pref("uiSize", "default")
    print("Interface size checks passed")


def check_themes(addon):
    addon.conf.pop("design", None)
    assert addon.prefs()["design"] == "swiss"
    click(".brand")
    assert js("document.querySelector('[data-pref=design][aria-pressed=true]').dataset.value") == "swiss"
    click("[data-pref=theme][data-value=light]")
    click("[data-pref=design][data-value=still]")
    saved = mw.addonManager.getConfig("betteranki")
    assert saved["design"] == "still" and saved["theme"] == "light"
    assert js("getComputedStyle(document.querySelector('#swiss')).backgroundColor") == "rgb(250, 250, 250)"
    shot("still-settings")
    click("[data-category=Study]")
    click("[data-toggle-pref=showFacts]")
    click("[data-toggle-pref=showXP]")
    click("[data-close-settings]")
    assert js("!!document.querySelector('.funFact') && !!document.querySelector('.xpPanel')")
    mw.pm.profile["betterankiRecent"] = [
        str(mw.col.decks.id(name))
        for name in ("Languages::Portuguese", "Languages", "Knowledge Base::Linear Algebra", "Knowledge Base::Economics")
    ]
    mw.pm.save()
    addon.refresh()
    pump(400)
    click(".row .twisty")
    for target, selector in (("Add", ".editor"), ("Browse", ".cardList [data-card]"),
                             ("Stats", ".details .forecast"), ("Decks", ".decktable")):
        click(f".tabs [data-view={target}]", wait=500)
        assert js(f"!!document.querySelector('[data-design=still] {selector}')")
        if target == "Decks":
            # Verify Today/date sits visibly to the left of Due/New/Learning counts.
            today_geom = js("""(() => {
                const date = document.querySelector('.today > div:first-child').getBoundingClientRect();
                const counts = document.querySelector('.today .counts').getBoundingClientRect();
                const items = [...document.querySelectorAll('.recent .go')].map(el => el.getBoundingClientRect());
                return { dateW: date.width, dateRight: date.right, countsLeft: counts.left, itemCount: items.length };
            })()""")
            assert today_geom["dateW"] > 80 and today_geom["dateRight"] <= today_geom["countsLeft"] + 2, today_geom
            assert today_geom["itemCount"] >= 4, today_geom
        shot("still-" + target.lower())
        mw.resize(390, 750)
        pump(250)
        assert js("document.querySelector('.screen').scrollWidth <= document.querySelector('.screen').clientWidth"), target
        mw.resize(1280, 860)
        pump(250)
    click("[data-start=auto]", wait=1200)
    card = mw.reviewer.card
    assert js("document.querySelector('#swiss').dataset.design", mw.toolbarWeb) == "still"
    assert js("getComputedStyle(document.querySelector('#ansbut')).borderRadius", mw.bottomWeb) == "999px"
    assert js("!document.querySelector('#ansbut:is([title], [data-info])')", mw.bottomWeb)
    assert js("""Math.abs(parseFloat(getComputedStyle(document.querySelector('#qa')).paddingTop)
        - Math.min(66, Math.max(24, innerHeight * .06 - 8))) < 0.1""", mw.web)
    top = js("document.querySelector('[data-ba-prompt]').getBoundingClientRect().top", mw.web)
    shot("still-question")
    click("#ansbut", mw.bottomWeb, wait=500)
    assert js("document.querySelector('[data-ba-prompt]').getBoundingClientRect().top", mw.web) == top
    assert js("!!document.querySelector('[data-ba-prompt] + #answer') && scrollY === 0", mw.web)
    assert js("document.querySelectorAll('button[data-ease]').length", mw.bottomWeb) == 4
    assert js("!document.querySelector('[data-ease]:is([title], [data-info])')", mw.bottomWeb)
    shot("still-answer")
    click(".brand", mw.toolbarWeb, wait=650)
    click("#passFail")
    click("#showPet")
    click("[data-category=General]")
    click("[data-pref=theme][data-value=dark]")
    click("[data-close-settings]", wait=800)
    assert mw.reviewer.card is card and mw.reviewer.state == "answer"
    assert js("getComputedStyle(document.body).backgroundColor", mw.web) == "rgb(24, 24, 24)"
    assert js(f"[...{REVIEW_ROOT}.querySelectorAll('[data-ease]')].map(b => b.dataset.ease)", mw.web) == ["1", "3"]
    good = f"{REVIEW_ROOT}.querySelector('[data-ease=\"3\"]')"
    assert js(f"getComputedStyle({good}).backgroundColor", mw.web) == "rgb(218, 218, 218)"
    assert js(f"!{REVIEW_ROOT}.querySelector('[data-ease]:is([title], [data-info])')", mw.web)
    shot("still-pass-fail")
    click(".brand", mw.toolbarWeb, wait=650)
    click("[data-category=General]")
    click("[data-pref=design][data-value=swiss]")
    click("[data-close-settings]", wait=600)
    assert mw.reviewer.card is card and mw.reviewer.state == "answer"
    assert not js("!!document.querySelector('[data-ba-prompt]')", mw.web)
    assert js(f"getComputedStyle({good}).borderRadius", mw.web) == "5px"
    saved = mw.addonManager.getConfig("betteranki")
    assert saved["design"] == "swiss" and saved["theme"] == "dark"
    assert all(saved[k] for k in ("passFail", "showPet", "showFacts", "showXP", "petSpeech"))
    click("#ba-trail button", mw.web, wait=750)
    click(".brand")
    click("[data-pref=design][data-value=still]")
    click("[data-close-settings]")
    empty = mw.col.decks.id("Empty")
    addon.study(str(empty), lambda: None)
    pump(1200)
    assert js("!!document.querySelector('[data-ba-design=still] #ba-decks')", mw.web)
    shot("still-finished")
    click(".brand", mw.toolbarWeb, wait=600)
    click("[data-category=General]")
    click("[data-pref=theme][data-value=light]")
    click("[data-close-settings]", wait=600)
    for web in (mw.web, mw.bottomWeb):
        assert js("getComputedStyle(document.body).backgroundColor", web) == "rgb(250, 250, 250)"
    print("Theme checks passed")


def check_native_theme(addon):
    from aqt.browser import Browser
    from aqt.stats import NewDeckStats
    from aqt.qt import QEvent, QMenu, Qt

    # Switch from Swiss to Native via Settings UI while on Decks.
    click(".brand")
    assert js("document.querySelector('[data-pref=design][data-value=native]')?.textContent.includes('Native')")
    click("[data-pref=design][data-value=native]", wait=500)
    assert addon.is_native()
    assert js("!document.querySelector('[data-pref=accent]')")
    assert mw.addonManager.getConfig("betteranki")["design"] == "native"
    # Settings stays open transparently over Anki's native DeckBrowser.
    assert js("document.querySelector('#preferences').open && document.querySelector('#swiss').classList.contains('nativeStudy')")
    assert mw.web.isVisible() and mw.bottomWeb.isVisible()
    shot("native-settings")
    # Enable all extra features so we can verify every single one on native pages.
    click("[data-category=Study]")
    for key in ("showXP", "showFacts", "showPinned", "passFail", "showPet"):
        click(f"[data-toggle-pref={key}]", wait=120)
    click("[data-pref=petPages][data-value=all]", wait=120)
    click("[data-close-settings]", wait=500)
    assert addon.native_host.isVisible()
    assert not view.isVisible()
    assert not js("document.querySelector('#preferences')?.open")
    assert js("!!document.querySelector('.ba-native-settings-link')", mw.toolbarWeb)
    assert js("!!document.querySelector('a.deck')", mw.web)
    # "Studied ... today" sits under the heatmap on native DeckBrowser.
    assert js("!!document.getElementById('studiedToday')", mw.web)
    assert js("""(() => {
        const slot = document.getElementById('ba-native-bottom-slot');
        const studied = document.getElementById('studiedToday');
        return !!slot && !!studied && (slot.compareDocumentPosition(studied) & Node.DOCUMENT_POSITION_FOLLOWING) !== 0;
    })()""", mw.web)
    # Native Settings link keeps transparent background on hover and shifts text/icon grayer.
    hover_css = js("""(() => {
        const sheets = [...document.styleSheets];
        const rules = sheets.flatMap(s => { try { return [...s.cssRules]; } catch { return []; } });
        const hover = rules.find(r => r.selectorText?.includes('.ba-native-settings-link:hover'));
        return hover ? { bg: hover.style.background || hover.style.backgroundColor, color: hover.style.color } : null;
    })()""", mw.toolbarWeb)
    assert hover_css and hover_css["bg"] == "transparent" and hover_css["color"], hover_css

    # Pin a deck (as deck options menu does) and ensure it shows on native DeckBrowser.
    py_did = str(mw.col.decks.id("Knowledge Base::SWE::Python"))
    menu = QMenu()
    addon.style_deck_menu(menu, int(py_did))
    assert any(a.text() == "Pin" for a in menu.actions())
    assert "border-radius: 8px" in menu.styleSheet()
    addon.set_pin(py_did, True)
    pump(500)
    # Seed a recent deck and ensure DeckBrowser shows Pinned, Recent, XP, Daily challenge, Fun fact.
    mw.pm.profile["betterankiRecent"] = [py_did]
    mw.pm.save()
    addon.refresh()
    pump(600)
    assert js("!!document.querySelector('#ba-native-top-slot .ba-native-chip')", mw.web)
    assert js("document.querySelector('#ba-native-top-slot').textContent.includes('Pinned')", mw.web)
    assert js("document.querySelector('#ba-native-top-slot').textContent.includes('Recent')", mw.web)
    assert js("!!document.querySelector('.ba-native-xp-btn[data-xp]')", mw.web)
    assert js("!!document.querySelector('.ba-native-xp-btn[data-challenges]')", mw.web)
    assert js("!!document.querySelector('#ba-native-top-slot .ba-native-fact p')", mw.web)
    assert js("!!document.querySelector('#ba-native-bottom-slot .ba-native-heat')", mw.web)
    assert js("!!document.querySelector('#ba-native-bottom-slot [data-ba-stats]')", mw.web)
    # Fun fact sits above the native deck table, and every card shares the exact same width.
    geom = js("""(() => {
        const recent = document.querySelector('#ba-native-top-slot .ba-native-card').getBoundingClientRect();
        const fact = document.querySelector('#ba-native-top-slot .ba-native-fact').getBoundingClientRect();
        const table = document.querySelector('table:has(tr.deck)').getBoundingClientRect();
        const xp = document.querySelector('#ba-native-top-slot .ba-native-xp').getBoundingClientRect();
        const level = document.querySelector('.ba-native-xp-btn[data-xp]').getBoundingClientRect();
        const daily = document.querySelector('.ba-native-xp-btn[data-challenges]').getBoundingClientRect();
        const heat = document.querySelector('#ba-native-bottom-slot .ba-native-activity').closest('.ba-native-card').getBoundingClientRect();
        return {
            xpAboveFact: recent.bottom <= xp.top && xp.bottom <= fact.top,
            aligned: Math.abs(level.left - fact.left) < 1 && Math.abs(daily.right - fact.right) < 1,
            factAboveDeck: fact.bottom <= table.top + 1,
            studiedBelowHeat: document.getElementById('studiedToday').getBoundingClientRect().top >= heat.bottom - 1,
            statsLinkStyle: (() => {
                const s = getComputedStyle(document.querySelector('[data-ba-stats]'));
                return { weight: s.fontWeight, border: s.borderTopWidth, shadow: s.boxShadow };
            })(),
            widths: [recent.width, fact.width, table.width, xp.width, heat.width].map(Math.round),
            lefts: [recent.left, fact.left, table.left, xp.left, heat.left].map(Math.round)
        };
    })()""", mw.web)
    assert geom["xpAboveFact"] and geom["aligned"], geom
    assert mw.bottomWeb.isHidden()
    assert js("""(() => {
        const bar = document.querySelector('#ba-native-deck-footer');
        const buttons = [...bar.querySelectorAll('button')];
        return bar.getBoundingClientRect().bottom === innerHeight && buttons.length >= 3 &&
            buttons.every(b => b.offsetWidth && b.getBoundingClientRect().top < innerHeight);
    })()""", mw.web)
    assert geom["factAboveDeck"], geom
    assert geom["studiedBelowHeat"], geom
    assert geom["statsLinkStyle"] == {"weight": "400", "border": "0px", "shadow": "none"}, geom
    assert max(geom["widths"]) - min(geom["widths"]) <= 2, geom
    assert max(geom["lefts"]) - min(geom["lefts"]) <= 2, geom
    assert geom["widths"][0] >= 700, geom
    check_native_footer("#ba-native-deck-footer")
    shot("native-decks")

    original_size = mw.size()
    try:
        for width in (400, 500, 601):
            mw.resize(width, 380)
            pump(350)
            assert js("""(() => {
                const table = document.querySelector('table:has(tr.deck)');
                const top = document.querySelector('#ba-native-top-slot .ba-native-card');
                return document.documentElement.scrollWidth <= innerWidth &&
                    Math.abs(table.offsetWidth - top.offsetWidth) <= 2 &&
                    [...table.querySelectorAll('tr.deck')].every(row => {
                        const gear = row.querySelector('td.opts');
                        return gear && gear.getBoundingClientRect().right <= document.documentElement.clientWidth;
                    });
            })()""", mw.web), width
    finally:
        mw.resize(original_size)
        pump(350)

    # XP breakdown & Daily challenges dialogs + Fun fact refresh on native DeckBrowser.
    click(".ba-native-xp-btn[data-xp]", mw.web, wait=250)
    assert js("!!document.querySelector('dialog#popup[open] .xpBreakdown')", mw.web)
    click("dialog#popup [data-dismiss]", mw.web, wait=150)
    click(".ba-native-xp-btn[data-challenges]", mw.web, wait=350)
    assert js("!!document.querySelector('dialog#popup[open] .challengeList')", mw.web)
    click("dialog#popup [data-dismiss]", mw.web, wait=150)
    fact_before = js("document.querySelector('.ba-native-fact p').textContent", mw.web)
    click(".ba-native-fact-refresh", mw.web, wait=150)
    assert js("document.querySelector('.ba-native-fact p').textContent", mw.web) != fact_before

    # Open native Overview via pinned chip and verify the single unified card.
    click("[data-ba-deck]", mw.web, wait=700)
    assert mw.state == "overview"
    assert js("!!document.querySelector('#ba-native-overview-slot #study')", mw.web)
    assert js("document.getElementById('ba-native-overview-orig')?.hidden === true", mw.web)
    assert js("!!document.querySelector('.ba-native-overview .ba-native-due-row')", mw.web)
    assert js("!!document.querySelector('.ba-native-overview .ba-native-mix-bar')", mw.web)
    assert js("!!document.querySelector('.ba-native-overview .ba-native-heat')", mw.web)
    assert js("document.querySelector('.ba-native-overview').textContent.includes('Due today')", mw.web)
    assert js("document.querySelector('.ba-native-overview').textContent.includes('All cards')", mw.web)
    assert js("document.querySelector('.ba-native-overview').textContent.includes('Retention')", mw.web)
    assert js("document.querySelector('.ba-native-overview').textContent.includes('Toughest cards')", mw.web)
    assert js("document.querySelector('.ba-native-overview').textContent.includes('Finished today')", mw.web)
    # Verify native Overview opens preloaded (via open:<did> on native deck row) with zero empty frame.
    mw.moveToState("deckBrowser")
    pump(500)
    assert js("!!document.querySelector('a.deck')", mw.web)
    if os.getenv("BA_TEST_NATIVE"):
        # Sample the deck content and footer together, excluding the moving pet.
        def deck_frame():
            frame = mw.grab().toImage().scaled(480, 320)
            return frame.copy(130, 24, 220, 100), frame.copy(130, 304, 220, 16)

        frames = [deck_frame()]
        mw.web.eval("document.querySelector('a.deck').click()")
        for _ in range(45):
            pump(10)
            frame = deck_frame()
            if frame != frames[-1]:
                frames.append(frame)
        assert len(frames) == 2 and all(a != b for a, b in zip(*frames)), len(frames)
    else:
        js("document.querySelector('a.deck').click()", mw.web)
        pump(50)
    for _ in range(30):
        if mw.state == "overview" and js("!!document.getElementById('ba-native-overview-slot')", mw.web):
            break
        pump(30)
    assert mw.state == "overview"
    assert js("!!window.__baNativeInit?.overview", mw.web)
    assert js("!!document.querySelector('#ba-native-overview-slot .ba-native-overview #study')", mw.web)
    # Re-opening Overview repeatedly and refreshing directly must always render the card.
    mw.moveToState("deckBrowser")
    pump(500)
    lang_did = str(mw.col.decks.id("Languages::Italian"))
    click(f'[data-ba-deck="{lang_did}"]', mw.web, wait=700) if js(f'!!document.querySelector(\'[data-ba-deck="{lang_did}"]\')', mw.web) else (mw.col.decks.select(int(lang_did)), mw.moveToState("overview"), pump(700))
    assert js("!!document.querySelector('#ba-native-overview-slot #study')", mw.web)
    mw.overview.refresh()
    pump(700)
    assert js("!!document.querySelector('#ba-native-overview-slot #study')", mw.web)
    # Verify Due today vs All cards with a realistic mixed deck and capture screenshot.
    mix_did = mw.col.decks.id("Mixed Deck")
    for i in range(18):
        note = mw.col.new_note(mw.col.models.current())
        note.fields[:2] = [f"Mixed question {i}", f"Mixed answer {i}"]
        mw.col.add_note(note, mix_did)
    mix_cards = mw.col.find_cards('deck:"Mixed Deck"')
    for idx, cid in enumerate(mix_cards):
        c = mw.col.get_card(cid)
        if idx < 10:
            c.type, c.queue, c.ivl = 2, 2, 10
            c.due = mw.col.sched.today + (idx % 3)  # 4 due today, 6 future
        elif idx < 12:
            c.type, c.queue, c.due = 1, 1, int(time.time()) - 60  # 2 learning due
        mw.col.update_card(c)
    mw.col.decks.select(mix_did)
    mw.overview.refresh()
    pump(800)
    due_vals = js("[...document.querySelectorAll('.ba-native-due-item strong')].map(el => el.textContent.trim())", mw.web)
    all_vals = js("[...document.querySelectorAll('.ba-native-mix-item small')].map(el => el.textContent.trim())", mw.web)
    orig_vals = js("['new-count','learn-count','review-count'].map(c => document.querySelector('#ba-native-overview-orig .' + c)?.textContent.trim() || '0')", mw.web)
    assert due_vals == orig_vals == ["6", "2", "4"], (due_vals, orig_vals)
    assert all_vals == ["6", "2", "10"], all_vals
    assert js("[...document.querySelectorAll('.ba-native-mix-due')].map(e=>e.textContent)", mw.web) == [
        "6 to start today", "All due today", "4 due today"
    ]
    assert js("document.querySelector('.ba-native-mix-head small')?.textContent.includes('18')", mw.web)
    assert js("""[...document.querySelectorAll('.ba-native-mix-item')].every(item => {
        const [label, percent, count, due] = [...item.children].map(e => e.getBoundingClientRect());
        return count.left > percent.right && count.top < percent.bottom && due.top >= percent.bottom;
    })""", mw.web)
    shot("native-overview-unified")
    # Return to Python deck for the rest of the checks.
    mw.col.decks.select(int(py_did))
    mw.overview.refresh()
    pump(700)
    shot("native-overview")

    # Study Now -> Native Reviewer with Pass/Fail and Study pet using native-styled bar.
    click("#study", mw.web, wait=900)
    assert mw.state == "review"
    assert js("document.getElementById('ba-review-style')?.media === 'not all'", mw.web)
    assert js("document.getElementById('ba-trail')?.hidden === true", mw.web)
    assert js("!!document.getElementById('ba-review-bar')", mw.web)
    assert js("!!document.querySelector('[data-ba-pet]')", mw.web)
    # Check native remaining counts follow Anki's order, colors, separator and underline.
    assert js(f"""(() => {{
        const c = {REVIEW_ROOT}.getElementById('ba-counts');
        if (!c) return false;
        const spans = [...c.querySelectorAll('span')];
        return spans.length === 3
            && spans[0].classList.contains('new-count')
            && spans[1].classList.contains('learn-count')
            && spans[2].classList.contains('review-count')
            && c.textContent.includes(' + ')
            && spans.some(s => s.classList.contains('current') && getComputedStyle(s).textDecorationLine.includes('underline'));
    }})()""", mw.web)
    # Check Edit and More side spacing & defaults.
    assert addon.prefs()["showEditButton"] is True and addon.prefs()["showMoreButton"] is True
    assert js(f"""(() => {{
        const bar = {REVIEW_ROOT}.getElementById('innertable');
        const buttons = [...{REVIEW_ROOT}.querySelectorAll('.stat button')];
        return parseFloat(getComputedStyle(bar).paddingLeft) >= 20
            && parseFloat(getComputedStyle(bar).paddingRight) >= 20
            && buttons.length === 2 && buttons.every(b => !b.hidden);
    }})()""", mw.web)
    # Check native pet speech bubble contrast in light and dark mode.
    for dark in (False, True):
        addon.conf["theme"] = "dark" if dark else "light"
        addon.appearance()
        pump(150)
        bubble_colors = js("""(() => {
            const p = document.querySelector('#ba-pet');
            const span = p?.shadowRoot?.querySelector('span');
            if (!span) return null;
            span.textContent = 'Nice work!';
            span.hidden = false;
            const s = getComputedStyle(span);
            const out = { bg: s.backgroundColor, fg: s.color, radius: s.borderRadius };
            span.hidden = true;
            return out;
        })()""", mw.web)
        assert bubble_colors and bubble_colors["bg"] != bubble_colors["fg"], (dark, bubble_colors)
    addon.conf["theme"] = "system"
    addon.appearance()
    pump(150)
    # Check native sync colors & spinner reflect SyncState and busy() across toolbar redraws.
    from types import SimpleNamespace
    addon.sync_required = 1
    addon.sync_pending = True
    addon.toolbar()
    pump(80)
    assert js("document.getElementById('sync')?.classList.contains('normal-sync')", mw.toolbarWeb)
    addon.sync_required = 2
    addon.toolbar()
    pump(80)
    assert js("document.getElementById('sync')?.classList.contains('full-sync')", mw.toolbarWeb)
    addon.syncing = True
    addon.toolbar()
    pump(80)
    assert js("document.getElementById('sync-spinner')?.classList.contains('spin')", mw.toolbarWeb)
    addon.syncing = False
    addon.sync_required = 0
    addon.sync_pending = False
    addon.toolbar()
    pump(80)
    assert js("!document.getElementById('sync')?.matches('.normal-sync, .full-sync') && !document.getElementById('sync-spinner')?.classList.contains('spin')", mw.toolbarWeb)
    # Check native More menu opens above-left of the More button with rounded style & updated shortcuts.
    from PyQt6.QtGui import QKeyEvent, QMouseEvent
    from PyQt6.QtCore import QPointF
    more_btn_state = lambda: js(f"""(() => {{
        const b = {REVIEW_ROOT}.querySelector('[data-command=more]');
        return b ? [b.textContent.trim(), b.getAttribute('aria-expanded')] : null;
    }})()""", mw.web)
    addon.open_more_menu()
    pump(250)
    more_popup = next((w for w in app.topLevelWidgets() if isinstance(w, QMenu) and w.isVisible() and w.property("betterAnkiReviewMenu")), None)
    assert more_popup is not None
    assert "border-radius: 8px" in more_popup.styleSheet()
    state_open = more_btn_state()
    assert state_open and state_open[0].startswith("Fewer options") and state_open[1] == "true", state_open
    more_rect = more_popup.property("betterAnkiMoreRect")
    if more_rect is not None:
        assert more_popup.geometry().bottom() <= more_rect.top(), (more_popup.geometry(), more_rect)
        assert more_popup.geometry().right() <= more_rect.right() + 2, (more_popup.geometry(), more_rect)
    # Pressing M again while the menu is open toggles it closed and restores the button label.
    app.sendEvent(more_popup, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_M, Qt.KeyboardModifier.NoModifier, "m"))
    pump(150)
    assert not more_popup.isVisible() and addon.active_more_menu() is None
    state_closed = more_btn_state()
    assert state_closed and state_closed[0].startswith("More options") and state_closed[1] == "false", state_closed
    # Clicking the Fewer options button closes the menu without replaying the click to reopen it.
    addon.open_more_menu()
    pump(250)
    more_popup_click = addon.active_more_menu()
    assert more_popup_click is not None
    click_rect = more_popup_click.property("betterAnkiMoreRect")
    if click_rect is not None:
        global_pt = QPointF(click_rect.center())
        local_pt = QPointF(more_popup_click.mapFromGlobal(click_rect.center()))
        press = QMouseEvent(QEvent.Type.MouseButtonPress, local_pt, global_pt, Qt.MouseButton.LeftButton,
                            Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        assert addon.eventFilter(more_popup_click, press) and press.isAccepted()
    else:
        addon.close_more_menu()
    pump(150)
    assert addon.active_more_menu() is None
    state_after_click = more_btn_state()
    assert state_after_click and state_after_click[0].startswith("More options") and state_after_click[1] == "false", state_after_click
    # Check native lookup menu gets rounded style.
    lmenu = QMenu()
    addon.lookup_menu(mw.web, lmenu)
    assert "border-radius: 8px" in lmenu.styleSheet()
    lmenu.deleteLater()
    # Check review shortcut remapping, suppression, and Edit routing.
    from unittest.mock import patch
    saved_keys = mw.pm.profile.setdefault("betterankiKeys", {})
    saved_keys["edit"] = ["Ctrl+E"]
    saved_keys["more"] = ["Ctrl+Shift+O"]
    saved_keys["buryCard"] = ["Ctrl+Shift+B"]
    mw.pm.save()
    ev_old = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_E, Qt.KeyboardModifier.NoModifier, "e")
    with patch.object(mw, "onEditCurrent") as mock_edit:
        assert addon.handle_key(ev_old) is True
        mock_edit.assert_not_called()
        ev_new = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_E, Qt.KeyboardModifier.ControlModifier, "")
        assert addon.handle_key(ev_new) is True
        mock_edit.assert_called_once()
    addon.open_more_menu()
    pump(200)
    more_popup2 = next((w for w in app.topLevelWidgets() if isinstance(w, QMenu) and w.isVisible() and w.property("betterAnkiReviewMenu")), None)
    assert more_popup2 is not None
    bury_act = next(a for a in more_popup2.actions() if a.text().replace("&", "") == "Bury Card")
    assert bury_act.shortcut().toString() == "Ctrl+Shift+B", bury_act.shortcut().toString()
    # Old M shortcut no longer closes when remapped; new shortcut closes it.
    app.sendEvent(more_popup2, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_M, Qt.KeyboardModifier.NoModifier, "m"))
    pump(80)
    assert more_popup2.isVisible()
    app.sendEvent(more_popup2, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_O, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier, ""))
    pump(120)
    assert not more_popup2.isVisible() and addon.active_more_menu() is None
    saved_keys.pop("edit", None)
    saved_keys.pop("more", None)
    saved_keys.pop("buryCard", None)
    mw.pm.save()
    js(f"{REVIEW_ROOT}.querySelector('#ansbut').click()", mw.web)
    pump(500)
    assert mw.reviewer.state == "answer"
    assert js(f"[...{REVIEW_ROOT}.querySelectorAll('[data-ease]')].map(b => b.dataset.ease)", mw.web) == ["1", "3"]
    assert js(f"[...{REVIEW_ROOT}.querySelectorAll('[data-ease]')].map(b => b.firstChild.nodeValue)", mw.web) == ["Fail", "Pass"]
    card = mw.reviewer.card
    shot("native-review")

    # Live switch Native -> Swiss -> Native mid-answer without losing the card.
    click(".ba-native-settings-link", mw.toolbarWeb, wait=600)
    click("[data-category=General]")
    click("[data-pref=design][data-value=swiss]", wait=400)
    assert not addon.is_native()
    assert js("document.getElementById('ba-review-style')?.media === 'all'", mw.web)
    assert js("document.getElementById('ba-trail')?.hidden === false", mw.web)
    click("[data-pref=design][data-value=native]", wait=400)
    assert addon.is_native()
    assert js("document.getElementById('ba-review-style')?.media === 'not all'", mw.web)
    assert js("document.getElementById('ba-trail')?.hidden === true", mw.web)
    click("[data-close-settings]", wait=500)
    assert not view.isVisible()
    assert mw.reviewer.card is card and mw.reviewer.state == "answer"

    # Toggle hideStudyNav and confirm subtle native gear appears.
    click(".ba-native-settings-link", mw.toolbarWeb, wait=600)
    click("[data-category=Study]")
    click("[data-toggle-pref=hideStudyNav]", wait=200)
    click("[data-close-settings]", wait=400)
    assert not mw.toolbarWeb.isVisible()
    assert js("!!document.getElementById('ba-native-gear')", mw.web)
    click("#ba-native-gear", mw.web, wait=500)
    click("[data-toggle-pref=hideStudyNav]", wait=200)
    click("[data-close-settings]", wait=400)
    assert mw.toolbarWeb.isVisible()

    # Check native Stats dialog opens with Anki + BetterAnki tabs and MCP usage chart.
    addon.mcp.configure("server", True)
    addon.go("Stats")
    pump(600)
    stats_dlg = next(w for w in app.topLevelWidgets() if isinstance(w, NewDeckStats) and w.isVisible())
    tabs = stats_dlg._ba_tabs
    assert tabs.count() == 2 and tabs.tabText(0) == "Anki" and tabs.tabText(1) == "BetterAnki"
    tabs.setCurrentIndex(1)
    pump(900)
    ba_stats = stats_dlg._ba_web
    assert js("!!document.querySelector('.details .forecast')", ba_stats)
    assert js("!!document.querySelector('.details .xpPanel')", ba_stats)
    assert js("!!document.querySelector('.details .mcpUsage')", ba_stats)
    if folder := os.environ.get("BETTERANKI_SHOTS"):
        stats_dlg.grab().save(str(Path(folder) / "native-stats.png"))
    stats_dlg.reject()
    addon.mcp.configure("server", False)
    pump(200)

    # Check native Browser opens with Pinned, Recent and Card checks in sidebar + Pin menu.
    from aqt.browser import SidebarStage
    addon.go("Browse")
    pump(600)
    browser_dlg = next(w for w in app.topLevelWidgets() if isinstance(w, Browser) and w.isVisible())
    sidebar = browser_dlg.sidebar
    model = sidebar.model()
    top_names = [model.item_for_index(model.index(i, 0)).name for i in range(model.rowCount())]
    assert "Pinned" in top_names, top_names
    assert "Recent" in top_names, top_names
    assert "Card checks" in top_names, top_names
    # Verify card check search expansion works.
    from aqt.browser.table import SearchContext
    ctx = SearchContext(search="ba-check:toughest ba-check:duplicates ba-check:inconsistencies", browser=browser_dlg, order=False, reverse=False)
    addon.native_browser_search(ctx)
    assert "ba-check:" not in ctx.search and "cid:" in ctx.search and "nid:" in ctx.search, ctx.search
    # Verify Pin/Unpin action in Browser sidebar context menu for a tag item.
    from aqt.browser import SidebarItem, SidebarItemType
    from aqt.qt import QModelIndex
    tag_item = SidebarItem("sample-tag", "icons:tag-outline.svg", item_type=SidebarItemType.TAG)
    tag_item.full_name = "sample-tag"
    ctx_menu = QMenu()
    addon.native_browser_sidebar_menu(sidebar, ctx_menu, tag_item, QModelIndex())
    pin_action = next(a for a in ctx_menu.actions() if a.text() == "Pin")
    pin_action.trigger()
    assert any(p.get("id") == "sample-tag" for p in mw.pm.profile.get("betterankiBrowserPins", []))
    ctx_menu2 = QMenu()
    addon.native_browser_sidebar_menu(sidebar, ctx_menu2, tag_item, QModelIndex())
    unpin_action = next(a for a in ctx_menu2.actions() if a.text() == "Unpin")
    unpin_action.trigger()
    assert not any(p.get("id") == "sample-tag" for p in mw.pm.profile.get("betterankiBrowserPins", []))
    if folder := os.environ.get("BETTERANKI_SHOTS"):
        browser_dlg.grab().save(str(Path(folder) / "native-browser.png"))
    browser_dlg.close()
    pump(200)

    # Verify native Add Cards dialog opens cleanly.
    from aqt.addcards import AddCards
    addon.go("Add")
    pump(400)
    add_dlg = next(w for w in app.topLevelWidgets() if isinstance(w, AddCards) and w.isVisible())
    add_dlg.close()
    pump(200)

    # Verify native /congrats page stays native (no Swiss #ba-decks).
    empty = mw.col.decks.id("NativeEmpty")
    mw.col.decks.select(empty)
    mw.moveToState("overview")
    pump(700)
    assert js("!!document.querySelector('.congrats')", mw.web)
    assert not js("!!document.getElementById('ba-decks')", mw.web)
    shot("native-finished")

    # Verify Color mode (light / dark / system) syncs with Anki's actual theme in Native mode.
    from aqt.theme import Theme, theme_manager
    mw.moveToState("deckBrowser")
    pump(400)
    click(".ba-native-settings-link", mw.toolbarWeb, wait=500)
    click("[data-category=General]")
    click("[data-pref=theme][data-value=dark]", wait=500)
    assert mw.pm.theme() == Theme.DARK and theme_manager.night_mode is True
    assert js("document.documentElement.classList.contains('night-mode')", mw.web)
    assert js("document.documentElement.classList.contains('night-mode')", mw.toolbarWeb)
    assert js("document.documentElement.dataset.ba === 'dark'", mw.web)
    assert js("document.documentElement.dataset.ba === 'dark'", mw.toolbarWeb)
    click("[data-close-settings]", wait=400)
    shot("native-decks-dark")
    click(".ba-native-settings-link", mw.toolbarWeb, wait=500)
    click("[data-pref=theme][data-value=light]", wait=500)
    assert mw.pm.theme() == Theme.LIGHT and theme_manager.night_mode is False
    assert js("!document.documentElement.classList.contains('night-mode')", mw.web)
    assert js("!document.documentElement.classList.contains('night-mode')", mw.toolbarWeb)
    assert js("document.documentElement.dataset.ba === 'light'", mw.web)
    assert js("document.documentElement.dataset.ba === 'light'", mw.toolbarWeb)
    click("[data-close-settings]", wait=400)
    shot("native-decks-light")
    click(".ba-native-settings-link", mw.toolbarWeb, wait=500)
    click("[data-pref=theme][data-value=system]", wait=400)
    assert mw.pm.theme() == Theme.FOLLOW_SYSTEM
    click("[data-close-settings]", wait=300)

    # Verify showDeckOverview=False skips overview when clicking deck on DeckBrowser.
    mw.moveToState("deckBrowser")
    pump(400)
    addon.conf["showDeckOverview"] = False
    mw.addonManager.writeConfig("betteranki", addon.conf)
    addon.appearance()
    pump(300)
    click(f'[data-ba-deck="{py_did}"]', mw.web, wait=700)
    assert mw.state == "review"
    addon.conf["showDeckOverview"] = True
    mw.addonManager.writeConfig("betteranki", addon.conf)

    # Verify switching Native -> Swiss/Still and back and forth on DeckBrowser
    # never leaves a blank screen, unclickable dialog, or stuck pet.
    mw.moveToState("deckBrowser")
    pump(500)
    # 1) Opened from Native: Native -> Swiss -> Still -> Native -> Swiss -> Close
    click(".ba-native-settings-link", mw.toolbarWeb, wait=500)
    assert js("!!document.querySelector('#preferences')?.open")
    click("[data-pref=design][data-value=swiss]", wait=400)
    assert not addon.is_native()
    assert not addon.native_host.isVisible()
    assert js("!document.querySelector('#swiss').classList.contains('nativeStudy')")
    assert js("!!document.querySelector('.screen .decktable') && !!document.querySelector('.nav')")
    click("[data-pref=design][data-value=still]", wait=300)
    assert js("document.querySelector('#swiss').dataset.design === 'still'")
    assert js("!!document.querySelector('.screen .decktable')")
    click("[data-pref=design][data-value=native]", wait=400)
    assert addon.is_native() and addon.native_host.isVisible()
    assert js("document.querySelector('#swiss').classList.contains('nativeStudy')")
    click("[data-pref=design][data-value=swiss]", wait=400)
    assert not addon.is_native() and not addon.native_host.isVisible()
    assert js("!document.querySelector('#swiss').classList.contains('nativeStudy')")
    assert js("!!document.querySelector('.screen .decktable')")
    click("[data-close-settings]", wait=400)
    assert not js("!!document.querySelector('#preferences')?.open")
    assert view.isVisible() and not addon.native_host.isVisible()
    assert not view.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    assert js("getComputedStyle(document.querySelector('#swiss')).backgroundColor !== 'rgba(0, 0, 0, 0)'")
    assert js("!!document.querySelector('.screen .decktable') && !!document.querySelector('[data-ba-pet]')")

    # 2) Opened from Swiss: Swiss -> Native -> Swiss -> Close
    click(".brand", wait=400)
    assert js("!!document.querySelector('#preferences')?.open")
    click("[data-pref=design][data-value=native]", wait=400)
    assert addon.is_native() and addon.native_host.isVisible()
    assert js("document.querySelector('#swiss').classList.contains('nativeStudy')")
    click("[data-pref=design][data-value=still]", wait=400)
    assert not addon.is_native() and not addon.native_host.isVisible()
    assert js("!document.querySelector('#swiss').classList.contains('nativeStudy')")
    assert js("!!document.querySelector('.screen .decktable')")
    click("[data-close-settings]", wait=400)
    assert not js("!!document.querySelector('#preferences')?.open")
    assert view.isVisible() and not addon.native_host.isVisible()
    assert js("!document.querySelector('#swiss').classList.contains('nativeStudy')")
    assert js("!!document.querySelector('.screen .decktable')")

    # 3) Opened from Swiss -> Native -> Close (returns cleanly to Native DeckBrowser)
    click(".brand", wait=400)
    click("[data-pref=design][data-value=native]", wait=400)
    click("[data-close-settings]", wait=400)
    assert not js("!!document.querySelector('#preferences')?.open")
    assert not view.isVisible() and addon.native_host.isVisible()
    assert js("!!document.querySelector('a.deck')", mw.web)
    # "Studied ... today" sits under the heatmap on native DeckBrowser.
    assert js("!!document.getElementById('studiedToday')", mw.web)
    assert js("""(() => {
        const slot = document.getElementById('ba-native-bottom-slot');
        const studied = document.getElementById('studiedToday');
        return !!slot && !!studied && (slot.compareDocumentPosition(studied) & Node.DOCUMENT_POSITION_FOLLOWING) !== 0;
    })()""", mw.web)
    # Native Settings link keeps transparent background on hover and shifts text/icon grayer.
    hover_css = js("""(() => {
        const sheets = [...document.styleSheets];
        const rules = sheets.flatMap(s => { try { return [...s.cssRules]; } catch { return []; } });
        const hover = rules.find(r => r.selectorText?.includes('.ba-native-settings-link:hover'));
        return hover ? { bg: hover.style.background || hover.style.backgroundColor, color: hover.style.color } : null;
    })()""", mw.toolbarWeb)
    assert hover_css and hover_css["bg"] == "transparent" and hover_css["color"], hover_css

    # 4) Native -> Still -> Close (confirm still works and elements stay interactive)
    click(".ba-native-settings-link", mw.toolbarWeb, wait=500)
    click("[data-pref=design][data-value=still]", wait=400)
    click("[data-close-settings]", wait=400)
    assert not js("!!document.querySelector('#preferences')?.open")
    assert view.isVisible() and not addon.native_host.isVisible()
    click("[data-view=Stats]", wait=500)
    assert js("!!document.querySelector('.details')")
    click("[data-view=Decks]", wait=400)
    assert js("!!document.querySelector('.screen .decktable')")

    # 5) Back on /congrats: Native -> Swiss -> Native must not leak #ba-decks
    mw.col.decks.select(empty)
    mw.moveToState("overview")
    pump(700)
    click(".brand", mw.toolbarWeb, wait=500)
    click("[data-pref=design][data-value=native]", wait=700)
    click("[data-close-settings]", wait=500)
    assert js("!!document.querySelector('.congrats')", mw.web)
    assert not js("!!document.getElementById('ba-decks')", mw.web)
    assert not mw.web.page().scripts().find("betteranki-finished")
    # Also verify Native -> Swiss -> Native while staying on /congrats.
    click(".ba-native-settings-link", mw.toolbarWeb, wait=500)
    click("[data-pref=design][data-value=swiss]", wait=700)
    click("[data-pref=design][data-value=native]", wait=700)
    click("[data-close-settings]", wait=500)
    assert js("!!document.querySelector('.congrats')", mw.web)
    assert not js("!!document.getElementById('ba-decks')", mw.web)
    assert not mw.web.page().scripts().find("betteranki-finished")
    print("Native theme checks passed")


def check_voice_sites(addon, voice, lookup):
    """Optional live check in this test's signed-out profile. Never submit chat drafts."""
    from aqt.qt import QEvent

    sites = os.environ["BA_VOICE_LIVE_SITES"]
    if sites != "1":
        assert sites in lookup.CHATS
    for engine in lookup.ENGINES if sites == "1" else ():
        addon.conf["engine"] = engine
        voice.command("Search")
        panel = addon.lookup_panel
        pump(300)
        for _ in range(40):
            if not panel.browser.page().isLoading():
                break
            pump(200)
        pump(500)
        print(
            "Web search",
            engine,
            panel.browser.url().host(),
            panel.browser.title()[:80],
            js("document.querySelectorAll('a[href^=https]').length", panel.browser),
        )
        shot("search-" + engine)
        panel.dismiss()
    for site in lookup.CHATS:
        if sites not in ("1", site):
            continue
        addon.conf["also" + site] = True
        voice.command("Ask " + site)
        panel = addon.lookup_panel
        event = voice.panel.calls.entries[0]
        for _ in range(70):
            pump(200)
            if panel.prompt_inserted or event["status"] == "failed":
                break
        print(
            "Chat site",
            site,
            panel.browser.url().host(),
            "Draft inserted" if panel.prompt_inserted else event.get("detail", "Timed out"),
        )
        shot("chat-" + site)
        panel.dismiss()
        addon.conf["also" + site] = site == "ChatGPT"
    voice.close()
    addon.close_lookup()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    pump(800)


def check_voice_downloads(addon):
    from unittest.mock import patch

    voice = addon.voice
    rt = voice.runtime
    module = sys.modules[type(rt).__module__]

    def transfer(item, path, progress, cancelled):
        path.write_bytes(b"partial")
        progress(42 if item is module.MODELS["bot"] else 18)
        deadline = time.monotonic() + 25
        while not cancelled() and time.monotonic() < deadline:
            time.sleep(0.01)
        assert cancelled()

    def check_stopped(name):
        click(f"[data-vstop={name}]")
        assert name not in voice.installs and name not in voice.install_errors
        assert not rt.file(name).with_suffix(".part").exists() and not rt.file(name).exists()
        assert js(f"!!document.querySelector('[data-vinstall={name}]:enabled')")

    with patch.object(rt, "program", return_value=True), patch.object(module, "download", transfer):
        click("[data-vinstall=lfm]")
        click("[data-vinstall=bot]")
        pump(550)
        assert set(voice.installs) == {"bot", "lfm"}
        assert js("!!document.querySelector('[data-vinstall=q4]:enabled')")
        assert js("document.querySelector('[data-model=lfm] .vProgressFill').style.width") == "18%"
        assert js("document.querySelector('[data-model=bot] .vProgressFill').style.width") == "42%"
        click("[data-vtab=Behavior]")
        click("[data-vtab=Models]")
        design, theme = addon.conf["design"], addon.conf["theme"]
        for style in ("swiss", "still", "native"):
            for tone in ("light", "dark"):
                addon.conf.update(design=style, theme=tone)
                addon.appearance()
                pump(250)
                js("document.querySelector('[data-model=lfm]').scrollIntoView({block:'center'})")
                pump(150)
                assert js("""(() => {
                    const buttons = [...document.querySelectorAll('.vModel [data-vstop]:enabled')];
                    return buttons.length === 2 && buttons.every(b => {
                        const card = b.closest('.vModel'), css = getComputedStyle(b);
                        return b.textContent === 'Stop' && b.getAttribute('aria-label').includes(card.querySelector('b').textContent)
                            && css.borderRadius === css.getPropertyValue('--radius2').trim()
                            && b.getBoundingClientRect().bottom <= card.querySelector('.vModelProgress').getBoundingClientRect().top
                            && card.scrollWidth <= card.clientWidth;
                    });
                })()"""), (style, tone)
                assert js("""(() => {
                    const card = document.querySelector('[data-model=lfm]');
                    const track = card.querySelector('.vProgressBar');
                    const fill = card.querySelector('.vProgressFill');
                    const width = track.getBoundingClientRect().width;
                    const stable = [1, 8, 10, 88, 99, 100].every(n => {
                        BA.voiceProgress({lfm: {text: 'Model · ' + n + '%'}, bot: {text: 'Model · 42%'}});
                        const pct = card.querySelector('.vProgressPct');
                        return track.getBoundingClientRect().width === width && fill.style.width === n + '%'
                            && pct.textContent === n + '%' && pct.scrollWidth <= pct.clientWidth;
                    });
                    BA.voiceProgress({lfm: {text: 'Model · 18%'}, bot: {text: 'Model · 42%'}});
                    return stable;
                })()"""), (style, tone, "percentage layout")
                shot(f"voice-downloads-{style}-{tone}")
            mw.resize(452, 660)
            pump(200)
            assert js("Array.from(document.querySelectorAll('.vModel:has([data-vstop])')).every(c => c.scrollWidth <= c.clientWidth)")
            mw.resize(1280, 860)
            pump(200)
        addon.conf.update(design=design, theme=theme)
        addon.appearance()
        pump(250)
        check_stopped("lfm")
        assert rt.file("bot").with_suffix(".part").exists()
        assert js("!!document.querySelector('[data-vstop=bot]:enabled')")
        click("[data-vinstall=lfm]")
        check_stopped("bot")
        check_stopped("lfm")
        mw.resize(452, 660)
        pump(200)
        click("[data-vinstall=q9]")
        pump(550)
        click("[data-vchoice=controller][data-value=OpenRouter]")
        assert not js("!!document.querySelector('[data-model=q9]')")
        voice.installs["q9"].progress = "Model · 57%"
        pump(550)
        click("[data-vchoice=controller][data-value=Local]")
        assert js("document.querySelector('[data-model=q9] .vProgressFill').style.width") == "57%"
        assert js("""(() => {
            const bar = document.querySelector('[data-model=q9] .vProgressBar').getBoundingClientRect();
            return bar.top >= document.querySelector('.vHeader').getBoundingClientRect().bottom &&
                bar.bottom <= document.querySelector('.settings').getBoundingClientRect().bottom;
        })()""")
        js("document.querySelector('[data-model=q9] .vModelProgress').remove()")
        voice.installs["q9"].progress = "Model · 63%"
        pump(550)
        assert js("document.querySelector('[data-model=q9] .vProgressFill').style.width") == "63%"
        check_stopped("q9")
        mw.resize(1280, 860)
        assert not js("!!document.querySelector('.vModelProgress, .vModel .vFieldError')")
    print("Concurrent model downloads and Stop passed")


def check_voice_budgets(addon):
    from unittest.mock import patch

    voice = addon.voice
    addon.conf.update(design="swiss", theme="dark")
    addon.appearance()
    pump(350)
    with patch.object(voice.runtime, "available", return_value=True):
        click(".brand")
        click("[data-category=Voice]")
        click("[data-vchoice=controller][data-value=Local]")
        assert js("document.querySelector('.vThinking .vDropBtn').disabled")
        assert js("getComputedStyle(document.querySelector('.vGroup + .vGroup')).borderTopWidth") == "1px"
        click('[data-vpick][data-id=q4]')
        js("document.querySelector('.vThinking').scrollIntoView({block:'center'})")
        pump(200)
        click(".vThinking .vDropBtn")
        assert js("!!document.querySelector('.vThinking .dropmenu:popover-open')")
        click('.vThinking [data-value="512"]')
        assert voice.store.thinking_budget()["value"] == "512"
        click('[data-vpick][data-id=lfm]')
        assert js("document.querySelector('.vThinking .vDropBtn').disabled")
        click('[data-vpick][data-id=q4]')
        assert js("document.querySelector('.vThinking .vDropBtn span').textContent") == "512 tokens"
        shot("voice-local-budget")
    model = "deepseek/deepseek-v4.1-flash-1017"
    data = {"data": [{"id": model, "reasoning": {"supported_efforts": ["max", "high", "low", "none"], "mandatory": False}}]}
    with patch("betteranki.voice.providers.request", return_value=data):
        click("[data-vchoice=controller][data-value=OpenRouter]")
        js("document.getElementById('v-controller/OpenRouter/key').value='test-key'")
        click('[data-vsave="controller/OpenRouter/key"]', wait=500)
        click(".vDropList button")
        js("document.querySelector('#preferences .settings').scrollTop = 0")
        pump(200)
        click(".vThinking .vDropBtn")
        assert js("Array.from(document.querySelectorAll('.vThinking .dropmenu:popover-open button'), b => b.dataset.value)") == [
            "", "none", "low", "high", "max"
        ]
        shot("voice-online-budget-menu")
        click(".vThinking [data-value=low]")
        assert voice.store.thinking_budget()["value"] == "low"
        shot("voice-online-budget")
        data["data"] = [{"id": model, "supported_parameters": ["tools"]}]
        click("[data-vrefresh=controller]", wait=500)
        assert js("document.querySelector('.vThinking .vDropBtn').disabled")
        assert voice.store.thinking_budget()["value"] == ""
    print("Voice thinking budgets passed")


def check_voice(addon):
    from unittest.mock import patch
    from urllib.parse import quote_plus
    from betteranki import lookup

    voice = addon.voice
    click(".brand")
    # Verify Voice sits directly under Study and above Shortcuts.
    assert js(
        "Array.from(document.querySelectorAll('.prefNav button')).map(b=>b.dataset.category)"
    ) == ["General", "Study", "Voice", "Shortcuts", "MCP server"]
    click("[data-category=Voice]")
    assert js("document.querySelectorAll('.vModel').length") >= 4
    assert js("document.querySelectorAll('.vRoot select').length") == 0
    assert not js("document.body.innerText.includes('Choose a controller model.')")
    click("[data-voice=enabled]")
    assert voice.config["enabled"] and js("!!document.querySelector('.vNotice')")
    click("[data-voice=enabled]")
    assert not voice.config["enabled"]
    # Verify invalid field errors appear directly under the offending field.
    js("document.getElementById('v-language').value='!!!';document.querySelector('[data-vsave=language]').click()")
    pump(200)
    assert js("!!document.querySelector('.vFieldError')")
    assert js("document.querySelector('.vFieldError').previousElementSibling.contains(document.getElementById('v-language'))")
    js("document.querySelector('.vFieldError').scrollIntoView()")
    pump(100)
    shot("voice-error-inline")
    for language in ("", "en-US", ""):
        if js("document.getElementById('v-language').disabled"):
            click_with_settings_hint("[data-vedit=language]")
        js(f"document.getElementById('v-language').value='{language}'")
        click_with_settings_hint("[data-vsave=language]")
        assert voice.config["language"] == language
        assert js("document.getElementById('v-language').disabled") == bool(language)
        assert not js("document.querySelector('.vFieldError')")
    for theme in ("swiss", "still", "native"):
        for tone in ("dark", "light"):
            addon.conf.update(design=theme, theme=tone)
            addon.appearance()
            pump(350)
            shot(("voice-dark-" if tone == "dark" else "voice-") + theme)
            # The floating Qt panel and web settings use the same theme.
            tokens = js("""(() => {
                const css = getComputedStyle(document.querySelector('.vRoot'));
                return ['--cardbg', '--fg', '--line', '--dialog-radius', '--radius2']
                    .map(key => css.getPropertyValue(key).trim());
            })()""")
            fill, border, radius, _ = voice.panel.frame_colors
            assert [fill.name(), voice.panel.palette_tokens["fg"], border.name(), f"{radius}px"] == tokens[:4], (
                theme, tone, tokens, voice.panel.frame_colors
            )
            assert js("getComputedStyle(document.querySelector('.vModel .vBtn')).borderRadius") == tokens[4]
        assert js(
            "document.querySelector('.vRoot').scrollWidth<=document.querySelector('.settings').clientWidth"
        )
        addon.conf["theme"] = "system"
        addon.appearance()
        mw.resize(452, 660)
        pump(200)
        assert js("""(() => {
            const root = document.querySelector('.vRoot');
            const card = root.querySelector('.vModel');
            return root.scrollWidth <= root.clientWidth &&
                card.querySelector('.vModelActions').getBoundingClientRect().top >=
                card.querySelector('.vModelMain').getBoundingClientRect().bottom;
        })()"""), theme
        mw.resize(1280, 860)
        pump(200)
    addon.conf["design"] = os.getenv("BA_VOICE_DESIGN", "swiss")
    addon.appearance()
    pump(350)
    assert js("getComputedStyle(document.querySelector('.vRoot nav button[aria-pressed=true]')).borderRadius") == "0px"
    # Open near the bottom, scroll the trigger toward the header and then behind it.
    js("""document.querySelector('[data-drop="voice:speech"]').scrollIntoView({block:'end'})""")
    pump(150)
    click('[data-drop="voice:speech"]')
    for above in (True, False):
        bounds = js("""(() => {
            const trigger = document.querySelector('[data-drop="voice:speech"]');
            const menu = trigger.nextElementSibling;
            const box = menu.getBoundingClientRect();
            const pane = document.querySelector('#preferences .settings').getBoundingClientRect();
            const tabs = document.querySelector('.vHeader').getBoundingClientRect();
            return {inside: menu.matches(':popover-open') && box.top >= tabs.bottom &&
                box.bottom <= pane.bottom && box.left >= pane.left && box.right <= pane.right,
                above: box.bottom <= trigger.getBoundingClientRect().top,
                padding: getComputedStyle(menu).paddingTop, width: trigger.offsetWidth};
        })()""")
        assert bounds["inside"] and bounds["above"] == above, bounds
        assert bounds["padding"] == "7px" and bounds["width"] <= 260, bounds
        if above:
            shot("voice-transcription-up")
            js("""(() => {
                const trigger = document.querySelector('[data-drop="voice:speech"]');
                const header = document.querySelector('.vHeader');
                document.querySelector('#preferences .settings').scrollTop +=
                    trigger.getBoundingClientRect().top - header.getBoundingClientRect().bottom - 20;
            })()""")
            pump(250)
    shot("voice-transcription-down")
    js("document.querySelector('#preferences .settings').scrollTop += 100")
    pump(150)
    assert js("""document.querySelector('[data-drop="voice:speech"]').getAttribute('aria-expanded') === 'false'
        && !document.querySelector('.dropmenu:popover-open')""")
    js("""document.querySelector('[data-drop="voice:speech"]').scrollIntoView({block:'center'})""")
    pump(150)
    # Verify Apple Speech is FIRST inside Local on macOS and has no separate provider option.
    click('[data-drop="voice:speech"]')
    pump(150)
    assert not js(
        "Array.from(document.querySelectorAll('.dropmenu:not([hidden]) button')).some(b => b.textContent === 'Apple Speech')"
    )
    js("document.querySelector('.dropmenu:not([hidden]) [data-value=Local]').click()")
    pump(250)
    assert js("document.querySelectorAll('.vModel').length") >= 7
    assert js("""Array.from(document.querySelectorAll('.vModel')).every(card => {
        const logo = card.querySelector('.vModelLogo');
        return logo?.naturalWidth >= 2 * logo.width && logo.alt.length > 0
            && logo.width === 24 && logo.height === 24 && getComputedStyle(logo).marginTop === "2px"
            && logo.getBoundingClientRect().right <= card.querySelector('.vModelMain').getBoundingClientRect().left;
    })""")
    catalog = voice.runtime.catalog()
    for kind in ("controller", "speech"):
        cards = js(f"""Array.from(document.querySelector('[data-drop="voice:{kind}"]').closest('.vGroup')
            .querySelectorAll('.vModel'), card => [card.dataset.model,
                card.querySelector('.vModelSize').textContent, card.querySelector('.vModelDesc').textContent])""")
        models = [key for key, model in catalog.items() if model["kind"] == kind]
        assert [card[0] for card in cards] == sorted(models, key=lambda key: catalog[key]["size"]), cards
        for key, size, description in cards:
            model = catalog[key]
            assert description and description == model["description"], key
            prefix = "~" if model.get("approximate") else ""
            expected = "Built-in" if model.get("builtin") else f"{prefix}{model['size'] / 1e9:.2f} GB"
            assert size == expected, (key, size, expected)
    if sys.platform == "darwin":
        assert js(
            "document.querySelectorAll('.vGroup')[1].querySelector('.vModel').dataset.model === 'mac'"
        )
    addon_runtime = sys.modules[type(voice.runtime).__module__]
    if addon_runtime.FLUID_SUPPORTED:
        assert addon_runtime.FLUID_WORKER.is_file()
        for key, label in (
            ("parakeet-ultra", "~0.63 GB"),
            ("cohere-2", "~4.26 GB"),
            ("cohere-2-nano", "~0.46 GB"),
        ):
            assert js(f"!!document.querySelector('[data-model={key}] [data-vinstall={key}]')")
            assert js(f"document.querySelector('[data-model={key}] .vModelSize').textContent") == label
    assert js("document.querySelectorAll('[data-vreveal]').length") == 2
    assert not js("document.querySelector('.vRoot').textContent.includes('Language highlights')")
    js("document.querySelector('[data-model=base] .vCodesMore').click()")
    pump(150)
    codes_info = js(
        "(()=>{const codes=document.querySelector('[data-model=base] .vCodes');const chips=codes.querySelectorAll('span');const last=chips[chips.length-1].getBoundingClientRect();const btn=codes.querySelector('.vCodesMore').getBoundingClientRect();return {text:codes.querySelector('.vCodesMore').textContent,last:{l:last.left,r:last.right,t:last.top,b:last.bottom},btn:{l:btn.left,r:btn.right,t:btn.top,b:btn.bottom}};})()"
    )
    assert (
        codes_info["text"] == "−"
        and codes_info["btn"]["l"] >= codes_info["last"]["r"] - 1
        and abs(codes_info["btn"]["t"] - codes_info["last"]["t"]) < 6
    ), codes_info
    check_voice_downloads(addon)
    js("document.querySelector('[data-model=base]').scrollIntoView()")
    pump(150)
    assert js(
        "(()=>{const h=document.querySelector('.vHeader');const s=document.querySelector('#preferences .settings');s.scrollTop=160;const hr=h.getBoundingClientRect(),sr=s.getBoundingClientRect(),wt=getComputedStyle(h.querySelector('.prefToggle'));return Math.abs(hr.top-sr.top)<=2 && wt.fontWeight==='500';})()"
    )
    assert js(
        "(()=>{const b=document.querySelector('.vRevealBtn');const cs=getComputedStyle(b);return cs.fontWeight==='400' && cs.paddingRight==='2px' && !!b.querySelector('svg');})()"
    )
    shot("voice-transcribers")
    assert js(
        "Array.from(document.querySelectorAll('.vCodes span[data-info]')).every(el=>/^[A-Z]{2}$/.test(el.textContent) && !el.hasAttribute('title'))"
    )
    # Check custom dropdown on Controller
    js("document.querySelector('#preferences .settings').scrollTop = 0")
    pump(150)
    click('[data-drop="voice:controller"]')
    pump(150)
    assert js("""(() => {
        const trigger = document.querySelector('[data-drop="voice:controller"]');
        const menu = trigger.nextElementSibling;
        const box = menu.getBoundingClientRect();
        return trigger.offsetWidth <= 260 && trigger.offsetHeight === 40 &&
            getComputedStyle(menu).paddingTop === "7px" &&
            getComputedStyle(menu.querySelector('button')).fontSize === "14px" &&
            box.top >= trigger.getBoundingClientRect().bottom &&
            box.bottom <= document.querySelector('#preferences .settings').getBoundingClientRect().bottom;
    })()""")
    js("document.querySelector('.dropmenu:popover-open').scrollTop = 50")
    pump(150)
    assert js("document.querySelector('.dropmenu:popover-open')?.scrollTop > 0")
    js("document.querySelector('.dropmenu:popover-open').scrollTop = 0")
    pump(100)
    shot("voice-dropdown")
    # Verify OpenAI provider shows locked key Edit flow, auto-loaded searchable model picker,
    # refresh spinner, and linked invalid-API-key errors (no Model ID or Remove saved key).
    with patch("betteranki.voice.providers.list_models", side_effect=ValueError("OpenAI denied access. Check the saved key and model access.")):
        js("document.querySelector('[data-vchoice=controller][data-value=OpenAI]').click()")
        pump(150)
        assert not js("document.querySelector('.vRoot').textContent.includes('Remove saved key')")
        assert not js("document.querySelector('.vRoot').textContent.includes('Model ID')")
        assert not js("document.querySelector('.vRoot').textContent.includes('Load available models')")
        js("document.getElementById('v-controller/OpenAI/key').value = 'sk-bad'")
        js("document.querySelector('[data-vsave=\"controller/OpenAI/key\"]').click()")
        pump(350)
        assert js("document.getElementById('v-controller/OpenAI/key').disabled")
        assert js("getComputedStyle(document.getElementById('v-controller/OpenAI/key')).cursor") == "not-allowed"
        assert js("document.querySelector('[data-vedit=\"controller/OpenAI/key\"]').getAttribute('aria-label')") == "Edit API key"
        assert js("document.querySelector('[data-drop=\"voice:controller/OpenAI/model\"]').textContent.includes('Cannot select a model')")
        assert js("document.querySelector('[data-drop=\"voice:controller/OpenAI/model\"]').disabled")
        assert js("Array.from(document.querySelectorAll('.vFieldError')).map(e=>e.textContent).some(t=>t.includes('denied access'))")
        assert js("Array.from(document.querySelectorAll('.vFieldError')).map(e=>e.textContent).some(t=>t.includes('API key is invalid'))")
        js("document.querySelector('#preferences .settings').scrollTop = 0")
        pump(100)
        shot("voice-api-error")
        # Clicking Edit unlocks the key input and Escape cancels back to locked state.
        js("document.querySelector('[data-vedit=\"controller/OpenAI/key\"]').click()")
        pump(100)
        assert not js("document.getElementById('v-controller/OpenAI/key').disabled")
        js("document.getElementById('v-controller/OpenAI/key').dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}))")
        pump(100)
        assert js("document.getElementById('v-controller/OpenAI/key').disabled")
    with patch("betteranki.voice.providers.list_models", return_value=["gpt-4o", "gpt-4.1-mini", "o4-mini"]):
        assert js("""(() => {
            const button = document.querySelector('[data-vrefresh=controller]');
            button.click();
            const model = document.querySelector('[data-drop="voice:controller/OpenAI/model"]');
            return button.disabled && button.classList.contains('spinning') &&
                   model.disabled && model.textContent.includes('Loading models');
        })()""")
        pump(350)
        assert not js("document.querySelector('[data-drop=\"voice:controller/OpenAI/model\"]').disabled")
        click('[data-drop="voice:controller/OpenAI/model"]')
        pump(150)
        js("(()=>{const s=document.querySelector('.vDropSearch');s.value='4.1';s.dispatchEvent(new Event('input',{bubbles:true}));})()")
        pump(100)
        assert js("document.querySelectorAll('.vDropList button').length") == 1
        assert js("document.querySelector('.vDropList button').textContent") == "gpt-4.1-mini"
        shot("voice-model-search")
        js("document.querySelector('.vDropList button').click()")
        pump(150)
        assert voice.store.profile("controller", "OpenAI")["model"] == "gpt-4.1-mini"
    # Return to Local controller for the remaining checks.
    click('[data-drop="voice:controller"]')
    pump(120)
    js("document.querySelector('[data-vchoice=controller][data-value=Local]').click()")
    pump(150)
    assert js("Array.from(document.querySelectorAll('[data-vtab]'), el => el.dataset.vtab)") == [
        "Models", "Behavior", "Tools", "History"
    ]
    assert not {"speaker", "replies", "feedback"}.intersection(voice.public()["options"])
    assert js("document.querySelector('#v-visibleOnly') === null")
    # Check Behavior tab: Default Ask AI buttons, expandable wake phrase, compact choices
    click("[data-vtab=Behavior]")
    pump(200)
    assert js("document.querySelector('#v-visibleOnly').checked")
    tip = js("document.querySelector('#v-visibleOnly').closest('.prefToggle').querySelector('[data-info]').dataset.info")
    assert "wake detection" in tip and ("On Linux" in tip) == sys.platform.startswith("linux")
    for value in (False, True):
        click("#v-visibleOnly")
        pump(150)
        assert voice.config["visibleOnly"] is value
    assert js("document.querySelectorAll('.vSiteChoices button').length") >= 1
    assert not js("document.querySelector('.vRoot').textContent.includes('Solid is the default')")
    assert js("document.querySelector('[data-vopt=panelStyle][data-value=solid]').getAttribute('aria-pressed')") == "true"
    click("[data-vopt=panelStyle][data-value=transparent]")
    pump(150)
    assert voice.config["panelStyle"] == "transparent"
    assert voice.panel.property("panelStyle") == "transparent"
    click("[data-vopt=panelStyle][data-value=solid]")
    pump(150)
    assert voice.config["panelStyle"] == "solid"
    assert voice.panel.property("panelStyle") == "solid"
    # Verify shortcut hint text is removed on Behavior and Shortcuts.
    assert not js("document.querySelector('.keyHelp')")
    assert js("getComputedStyle(document.querySelector('.keyGuide')).display") == "none"
    # Verify horizontal edge consistency across Behavior rows.
    align = js(
        "(()=>{const b=document.querySelector('.vBody > .binding').getBoundingClientRect();const w=document.querySelector('#v-wake').closest('.prefToggle').getBoundingClientRect();const c=document.querySelector('.vChoiceRow').getBoundingClientRect();return {bl:b.left,wl:w.left,cl:c.left,br:b.right,wr:w.right,cr:c.right};})()"
    )
    assert max(align["bl"], align["wl"], align["cl"]) - min(align["bl"], align["wl"], align["cl"]) <= 1, align
    assert max(align["br"], align["wr"], align["cr"]) - min(align["br"], align["wr"], align["cr"]) <= 1, align
    # Verify Wake phrase opens inline menu when toggled on and collapses cleanly to 0px.
    click("#v-wake")
    pump(250)
    assert voice.config["wake"] and js("!!document.querySelector('#wakeList:not([inert])')")
    assert js("document.querySelector('#v-phrase').disabled && !!document.querySelector('[data-vedit=phrase] svg')")
    click("[data-vedit=phrase]")
    assert js("document.activeElement.id === 'v-phrase' && !!document.querySelector('[data-vsave=phrase] svg')")
    js("document.querySelector('#v-phrase').value='Hello Anki'")
    click_with_settings_hint("[data-vsave=phrase]")
    assert voice.config["phrase"] == "Hello Anki" and js("document.querySelector('#v-phrase').disabled")
    click("[data-vedit=phrase]")
    js("""const phraseInput = document.querySelector('#v-phrase');
          phraseInput.value = 'Hey Anki';
          phraseInput.dispatchEvent(new KeyboardEvent('keydown', {key:'Enter', bubbles:true}))""")
    pump(200)
    assert voice.config["phrase"] == "Hey Anki" and js("document.querySelector('#v-phrase').disabled")
    shot("voice-behavior")
    js("document.querySelector('[data-vexpand=wake]').click()")
    pump(280)
    assert js("document.querySelector('#wakeList[inert]').getBoundingClientRect().height") < 1
    shot("voice-behavior-closed")
    assert js("document.querySelectorAll('.vRoot [data-record]').length") == 4
    click("[data-record=voiceSession]")
    js("document.activeElement.dispatchEvent(new KeyboardEvent('keydown',{key:'F8',bubbles:true}))")
    pump(150)
    assert addon.bindings()["voiceSession"] == ["F8"]
    click("[data-category=Shortcuts]")
    assert not js("document.querySelector('.keyHelp')")
    assert js("document.querySelector('[data-record=voiceSession]').textContent") == "F8"
    click("[data-record=voiceWake]")
    js("document.activeElement.dispatchEvent(new KeyboardEvent('keydown',{key:'F9',bubbles:true}))")
    pump(150)
    click("[data-category=Voice]")
    assert js("document.querySelector('[data-record=voiceWake]').textContent") == "F9"
    click("#v-wake")
    pump(150)
    click("[data-vtab=Tools]")
    pump(200)
    assert js("document.querySelectorAll('.vRoot input').length") == 1 + len(voice.store.permissions)
    assert js("document.querySelectorAll('.vTools .mcpTool .access').length") == len(voice.store.permissions)
    assert js("document.querySelectorAll('.vToolGroup').length") == 6
    assert js("Array.from(document.querySelectorAll('.vTools .mcpTool b')).map(b=>b.textContent)") == [
        "show", "rate", "undo", "replay_audio", "pause_audio",
        "get_flag", "set_flag", "mark_card", "bury_card", "find_deck", "decks", "start", "search", "ask",
        "scroll", "browser_open", "browser_scroll", "browser_close", "stats", "set_size", "get_settings", "update_settings", "close",
    ]
    group_css = js(
        "(()=>{const g=document.querySelectorAll('.vToolGroup')[1];const h=g.querySelector('h3');const gs=getComputedStyle(g),hs=getComputedStyle(h),gr=g.getBoundingClientRect(),hr=h.getBoundingClientRect();return {gbt:gs.borderTopWidth,hbt:hs.borderTopWidth,hbb:hs.borderBottomWidth,htt:hs.textTransform,hfs:hs.fontSize,leftGap:hr.left-gr.left};})()"
    )
    assert (
        group_css["gbt"] == "0px"
        and group_css["hbt"] == "0px"
        and group_css["hbb"] == "0px"
        and group_css["htt"] == "none"
        and group_css["hfs"] == "13px"
        and group_css["leftGap"] < 12
    ), group_css
    shot("voice-tools")
    click("[data-vtab=History]")
    click("[data-close-settings]")
    voice.config.update(enabled=True, controller="Ollama", speech="Local")
    voice.store.profile("controller")["model"] = "test"
    voice.store.profile("speech")["model"] = "base"

    def action(tool, **args):
        voice.execute(tool, args, args.get("rating", ""))
        for _ in range(60):
            pump(60)
            if not voice.pending:
                break
        assert voice.panel.calls.entries[0]["status"] == "done", voice.panel.calls.entries[0]

    with (
        patch.object(voice.runtime, "available", return_value=True),
        patch.object(voice.audio, "start"),
    ):
        from aqt.qt import QEvent, QKeyEvent, Qt

        def shortcut(key):
            event = QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier)
            assert addon.eventFilter(mw, event)

        shortcut(Qt.Key.Key_F9)
        assert voice.config["wake"]
        shortcut(Qt.Key.Key_F9)
        assert not voice.config["wake"]
        shortcut(Qt.Key.Key_F8)
        assert voice.active
        # Only a live recording can update the panel while its worker loads.
        progress = voice.model_progress(pcm=voice.audio.pcm)
        progress(True)
        pump(50)
        assert voice.panel.state.text() == "Loading the model…" and voice.panel.stop_reply.isVisible()
        progress(False)
        pump(50)
        assert voice.panel.state.text() == "Transcribing…"
        panel = voice.panel
        spinner_size = panel.indicator.size()
        text_left = panel.toggle.x() + panel.toggle_label.x()
        assert panel.indicator.spinning and panel.header.x() + panel.state.x() == text_left
        voice.interrupt()
        progress(True)
        pump(50)
        assert voice.panel.state.text() == "Listening"
        assert not panel.indicator.spinning and panel.indicator.size() == spinner_size
        assert panel.header.x() + panel.state.x() == text_left
        # Verify voice panel stays raised above non-study pages (Decks) and shows study-only errors.
        assert mw.state == "deckBrowser"
        assert voice.panel.isVisible()
        hit = mw.childAt(voice.panel.geometry().center())
        assert hit is voice.panel or voice.panel.isAncestorOf(hit), (hit, voice.panel.geometry(), addon.view.parentWidget())
        voice.execute("show", {}, "Show answer")
        pump(200)
        assert voice.panel.calls.entries[0]["status"] == "failed"
        assert voice.panel.calls.entries[0]["detail"] == "Open a card in Study first."
        # Speech locale controls shortcuts, independently of the app language.
        with patch.object(voice, "execute") as execute, patch.object(voice, "answer") as answer, \
                patch.dict(voice.config, language="en-NZ"), patch.dict(addon.conf, language="it"):
            for phrase in ("Bene", "Mostra la risposta", "Annulla", "Chiedi a Claude", "Segna questa carta"):
                voice.command(phrase)
            execute.assert_not_called()
            answer.assert_not_called()
            voice.command("Good")
            execute.assert_called_once_with("rate", {"rating": "good"}, "Good")
            execute.reset_mock()
            voice.config["language"] = "it-CH"
            voice.command("Good")
            voice.command("Open browser")
            execute.assert_not_called()
            answer.assert_not_called()
            voice.command("Explain the difference between good and easy")
            answer.assert_called_once_with("Explain the difference between good and easy")
            voice.command("Bene")
            execute.assert_called_once_with("rate", {"rating": "good"}, "Bene")
            execute.reset_mock()
            voice.config["language"] = ""
            voice.command("Good")
            voice.command("Bene")
            assert execute.call_count == 2
        voice.command("Open the browser")
        assert voice.panel.calls.entries[0]["detail"] == "Open a card in Study first."
        assert not addon.lookup_panel
        shot("voice-decks-panel")
        # Also confirm Settings keeps voice panel above self.view.
        addon.go("Settings")
        pump(350)
        assert voice.panel.isVisible()
        hit = mw.childAt(voice.panel.geometry().center())
        assert hit is voice.panel or voice.panel.isAncestorOf(hit), (hit, voice.panel.geometry())
        click("[data-close-settings]")
        pump(200)
        # Verify empty drawer hugs "No tool calls yet." without extra min-height spacing.
        voice.panel.reset()
        voice.panel.update_text("Listening")
        voice.panel.toggle.click()
        pump(260)
        assert voice.panel.calls.scroll.height() <= 26, voice.panel.calls.scroll.height()
        # Verify panel width is clamped between MIN_WIDTH and MAX_WIDTH.
        voice.panel.custom_width = 100
        assert voice.panel.target_width() == voice.panel.MIN_WIDTH
        voice.panel.custom_width = 999
        assert voice.panel.target_width() == voice.panel.MAX_WIDTH
        voice.panel.custom_width = voice.panel.DEFAULT_WIDTH
        voice.panel.toggle.click()
        pump(260)
        action("stats")
        from betteranki.voice.panel import ReplyView
        from betteranki.voice import study_stats
        # The temporary profile has 18 new cards and no reviews. Check that the
        # tool reports the same current totals and forecast horizon as Stats.
        assert "18 new" in study_stats.report(mw.col, {"metric": "cards"})
        assert "No cards" in study_stats.report(mw.col, {"metric": "difficulty"})
        assert "no eligible" in study_stats.report(mw.col, {"metric": "retention"})
        assert "No reviews" in study_stats.report(mw.col, {"metric": "hourly"})
        assert "0 scheduled" in study_stats.report(mw.col, {"metric": "scheduled"})
        assert "5 MCP tool calls" in study_stats.report(mw.col, {"metric": "mcp"}, {"get_card": 3, "list_decks": 2})
        assert study_stats.report(mw.col, {"metric": "forecast"}).count("predicted answers") == 21
        with patch.object(voice, "work") as job:
            voice.command("Show my reviews forecast")
            assert voice.pending["tool"] == "stats"
            voice.interrupt()
            pump(250)
            job.assert_not_called()
            assert not voice.pending and voice.panel.calls.entries[0]["cancelled"]
        with patch.object(voice, "work") as job:
            voice.store.permissions["stats"] = False
            voice.command("What was my recall yesterday?")
            assert voice.panel.calls.entries[0]["status"] == "failed"
            job.assert_not_called()
            voice.store.permissions["stats"] = True
        from PyQt6.QtGui import QTextTable
        sample = ("## Summary\n\n**Today** and *yesterday*\n\n"
                  "| Day | Reviews |\n| --- | ---: |\n| Today | 12 |\n\n"
                  "```python\nif n < 20: print(n)\n```")
        with patch("betteranki.voice.providers.control", return_value=("reply", {"text": sample})) as controller:
            voice.command("How many reviews did I do yesterday?")
            for _ in range(100):
                pump(40)
                if not voice.processing and not voice.pending:
                    break
            assert controller.call_count == 1, voice.store.history()[:3]
            state, tools = controller.call_args.args[5:7]
            assert not tools and "0 reviews" in state["stats_result"] and "study_day" in state
            assert "values" not in state and "available_decks" not in state
            pump(300)
            view = voice.panel.trace.scroll.findChildren(ReplyView)[-1]
            assert any(isinstance(frame, QTextTable) for frame in view.document().rootFrame().childFrames())
            assert "if n < 20" in view.toPlainText() and "**" not in view.toPlainText()
            assert "Reviews" in view.toPlainText() and "12" in view.toPlainText()
            assert view.verticalScrollBar().maximum() == 0, (view.size(), view.document().size())
            voice.panel.resize_trace.click()
            pump(300)
            shot("voice-markdown")
            voice.panel.resize_trace.click()
            pump(250)
        voice.respond("This is an example of a longer reply. " * 20)
        pump(200)
        assert voice.panel.trace.scroll.verticalScrollBar().maximum() > 0
        assert voice.panel.resize_trace.isVisible()
        voice.panel.resize_trace.click()
        pump(260)
        assert voice.panel.trace.scroll.height() > 152
        voice.panel.resize_trace.click()
        pump(260)
        voice.command("Stop")
        voice.error("Context window exceeded in test.")
        pump(100)
        assert any(e["kind"] == "error" for e in voice.panel.trace.entries)
        voice.respond("Short reply")
        pump(100)
        voice.config["timeout"] = 30
        voice.last -= 31
        with patch.object(voice.audio, "card_audio", return_value=True):
            voice.tick()
        assert voice.active and time.monotonic() - voice.last < 1
        voice.config["timeout"] = 0
        with patch.object(voice, "work") as job, patch("betteranki.voice.providers.control") as controller:
            voice.command("Can you tell me a fact?")
            run, done, _ = job.call_args.args
            voice.close()
            voice.open()
            run()
            controller.assert_not_called()
            done(("show", {}))
            assert voice.store.history()[0]["cancelled"]
        with patch.object(voice, "work") as job, patch("betteranki.voice.providers.control") as controller:
            voice.command("Can you answer me?")
            voice.tick()
            pump(50)
            assert panel.state.text() == "Thinking…" and panel.stop_reply.isVisible()
            assert panel.stop_reply.x() == panel.state.x() + panel.state.sizeHint().width() + 8
            run, done, _ = job.call_args.args
            run()
            stream = controller.call_args.kwargs["progress"]
            stream("Yes, I can", "")
            pump(120)
            assert voice.thinking["preview"] == "Yes, I can"
            assert panel.state.text() == "Replying…"
            assert voice.panel.stop_reply.isVisible()
            voice.panel.stop_reply.click()
            assert not voice.processing and voice.active
            assert stream("Stale reply", "") is False
            done(("show", {}))
            assert voice.store.history()[0]["cancelled"]
        # A new spoken instruction must displace a streamed answer. No delayed
        # completion from the old turn can display a reply or run its tool.
        with patch.object(voice, "work") as job, patch.object(voice.audio, "card_audio", return_value=False):
            voice.command("Can you tell me a fact?")
            stale = job.call_args.args[1]
            voice.audio.capture(b"\x00\x04" * 640 + b"\x00\x08" * 4160)
            assert not voice.processing and voice.audio.loud
            stale(("reply", {"text": "Obsolete answer"}))
            assert all(e.get("text") != "Obsolete answer" for e in voice.panel.trace.entries)
            voice.audio.capture(bytes(36000))
            assert voice.processing
            job.call_args.args[1]("How am I doing?")
            pump(350)
            assert not voice.pending and voice.panel.calls.entries[0]["tool"] == "stats"
            assert all(e.get("text") != "Obsolete answer" for e in voice.panel.trace.entries)
        voice.store.permissions["update_settings"] = True
        addon.mcp.port = 0
        action("update_settings", name="mcpEnabled", value="true")
        assert addon.mcp.listener
        action("update_settings", name="mcpEnabled", value="false")
        assert not addon.mcp.listener
        voice.store.permissions["update_settings"] = False
        voice.execute("decks", {"query": "no match 456"})
        assert not voice.decks and voice.panel.calls.entries[0]["status"] == "failed"
        if folder := os.getenv("BA_VOICE_MODELS"):
            from betteranki.voice.runtime import Runtime

            runtime = Runtime(folder)
            voice.config.update(controller="Local", language="en")
            voice.store.profile("controller")["model"] = "q4"
            try:
                with patch.object(voice, "runtime", runtime):
                    voice.utterance(
                        Path(os.environ["BA_VOICE_DECK_AUDIO"]).read_bytes(), voice.snapshot()
                    )
                    for _ in range(1200):
                        pump(100)
                        if not voice.processing and not voice.pending:
                            break
                    print("Spoken deck result", voice.store.history()[:3])
                    assert any(e["kind"] == "thinking" for e in voice.store.history()[:3])
            finally:
                runtime.stop()
                voice.config["controller"] = "Ollama"
        else:
            action("decks", query="Languages")
        assert len(voice.decks) == 3
        pump(300)
        assert voice.panel.rows.count() == 4 and voice.panel.scroll.isVisible()
        assert voice.panel.scroll.geometry().bottom() < voice.panel.toggle.y()
        shot("voice-decks")
        action("decks", query="Italian")
        pump(300)
        assert voice.panel.rows.count() == 2
        assert voice.panel.scroll.verticalScrollBar().maximum() == 0
        shot("voice-confirm-deck")
        voice.command("No")
        assert not voice.decks and voice.panel.choice_buttons["no"].isChecked()
        pump(550)
        assert voice.panel.scroll.isHidden() and mw.state == "deckBrowser"
        voice.command("Show all decks")
        pump(350)
        assert len(voice.decks) == 5 and voice.panel.rows.count() == 6
        shot("voice-five-decks")
        voice.command("Six")
        assert voice.panel.calls.entries[0]["status"] == "failed" and len(voice.decks) == 5
        voice.panel.choice_buttons["no"].click()
        pump(500)
        action("decks", query="Italian")
        assert len(voice.decks) == 1 and mw.state == "deckBrowser"
        action("decks", query="yes")
        pump(1000)
        assert mw.state == "review"
        card = mw.reviewer.card
        if os.getenv("BA_VOICE_LIVE_SITES"):
            return check_voice_sites(addon, voice, lookup)
        action("find_deck")
        assert addon.finding
        addon.set_finding(False)
        mw.web.eval("document.querySelector('#ba-finder')?.remove()")
        pump(150)
        with patch.object(addon, "lookup") as look:
            for site in lookup.CHATS:
                addon.conf["also" + site] = True
                voice.command("Ask " + site)
                assert look.call_args.args[0] == site
                for scope in ("auto", "question", "answer", "both"):
                    action("ask", scope=scope, provider=site)
                    url, draft, images = lookup.request(
                        site, "", card, revealed=False, scope=scope, text_only=True
                    )
                    assert url == lookup.CHATS[site] and not images
                    assert ("last item" in draft) == (scope in ("both", "answer"))
                    assert ("What does" in draft) == (scope != "answer")
                addon.conf["also" + site] = False
            voice.command("Ask AI")
            assert voice.panel.calls.entries[0]["status"] == "failed"
            addon.conf["alsoChatGPT"] = True
            voice.command("Ask AI")
            assert look.call_args.args[0] == "ChatGPT"
            voice.command("Search selected text")
            assert voice.selection_request
            voice.command("stack")
            pump(400)
            assert look.call_args.args[1].lower() == "stack", look.call_args
            look.reset_mock()
            action("search", selection="stack")
            assert look.call_args.args[1].lower() == "stack", look.call_args
            voice.command("Ask AI about the answer only")
            assert look.call_args.kwargs["scope"] == "answer"
            assert mw.reviewer.state == "question"
        with patch.object(lookup, "request") as request:
            voice.command("Open the side browser")
            pump(250)
            assert addon.lookup_panel.isVisible() and not addon.lookup_panel.prompt
            request.assert_not_called()
            action("browser_close")
        with patch.object(lookup, "request", return_value=("about:blank", "", [])):
            action("search", scope="question")
        panel = addon.lookup_panel
        panel.browser.setHtml("<div style='height:5000px'></div><input type=password>")
        pump(300)
        action("browser_scroll", direction="down")
        assert js("window.scrollY", panel.browser) > 0
        action("browser_scroll", direction="up")
        action("browser_close")
        assert panel.isHidden() and mw.reviewer.card.id == card.id
        with patch.object(lookup, "request", return_value=("about:blank", "Test draft", [])):
            action("ask")
        panel.browser.setHtml("<input type=password>")
        pump(1200)
        assert "Sign in manually" in voice.panel.calls.entries[0]["detail"], voice.panel.calls.entries[0]
        action("browser_close")
        with patch.object(lookup, "request", return_value=("about:blank", "Test draft", [])):
            action("ask")
        panel.browser.setHtml("<button>Manage cookies</button>")
        pump(1100)
        assert "cookie preferences" in voice.panel.calls.entries[0]["detail"]
        action("browser_close")
        voice.store.permissions["show"] = False
        voice.command("Show answer")
        assert voice.panel.calls.entries[0]["status"] == "failed"
        voice.store.permissions["show"] = True

        def verify_searches(revealed):
            assert (mw.reviewer.state == "answer") == revealed
            for engine, prefix in lookup.ENGINES.items():
                addon.conf["engine"] = engine
                for selected in ("", "stack"):
                    with (
                        patch.object(mw.web, "selectedText", return_value=selected),
                        patch.object(panel, "open_request") as opened,
                    ):
                        voice.command("Search")
                        query = selected or lookup.plain(card.question())
                        opened.assert_called_once_with(prefix + quote_plus(query), "", [])
                        scope = "Selected text" if selected else "Question"
                        assert voice.panel.calls.entries[0]["detail"] == engine + " · " + scope

        verify_searches(False)
        voice.command("Easy")
        assert voice.panel.calls.entries[0]["detail"] == "Unavailable — show the answer first."
        assert voice.panel.calls.entries[0]["status"] == "failed" and mw.reviewer.state == "question"
        if clip := os.getenv("BA_VOICE_AUDIO"):
            voice.config.update(speech="Local", language="en-US")
            voice.store.profile("speech", "Local")["model"] = "mac"
            voice.utterance(Path(clip).read_bytes(), voice.snapshot())
            for _ in range(160):
                pump(100)
                if mw.reviewer.state == "answer" and not voice.pending:
                    break
            assert mw.reviewer.state == "answer", voice.store.history()[:3]
            voice.store.profile("speech", "Local")["model"] = "base"
        else:
            action("show")
        pump(350)
        verify_searches(True)
        panel = voice.panel
        assert not panel.calls.scroll.isVisible()
        pump(260)
        shot("voice-panel")
        original = panel.geometry()
        panel.toggle.click()
        pump(260)
        assert panel.calls.rows.itemAt(0).widget().isVisible()
        assert panel.y() < original.y() and panel.geometry().bottom() == original.bottom(), (
            panel.geometry(),
            original,
        )
        assert panel.calls.scroll.verticalScrollBar().maximum() > 0
        # Expand a tool in the drawer and verify parameters + error detail appear.
        from PyQt6.QtWidgets import QPushButton, QLabel
        assert not any(b.text() == "×" for b in panel.calls.scroll.findChildren(QPushButton))
        failed_heads = [w for w in panel.calls.scroll.findChildren(QPushButton, "toolHeadFailed") if w.isVisible()]
        assert failed_heads
        failed_tool = failed_heads[0].parentWidget()
        collapsed_h = failed_tool.height()
        failed_heads[0].click()
        pump(260)
        expanded_heads = [w for w in panel.calls.scroll.findChildren(QPushButton, "toolHeadFailed") if w.isVisible()]
        expanded_tool = expanded_heads[0].parentWidget()
        assert panel.calls.expanded_ids, "Drawer click did not toggle expansion"
        assert expanded_tool.height() > collapsed_h, (expanded_tool.height(), collapsed_h, panel.calls.expanded_ids)
        assert any(w.text() == "Parameters" for w in expanded_tool.findChildren(QLabel))
        assert any("rating: easy" in w.text() for w in expanded_tool.findChildren(QLabel))
        # Also verify clicking a succeeded tool with no parameters expands cleanly.
        done_heads = [w for w in panel.calls.scroll.findChildren(QPushButton, "toolHead") if w.isVisible()]
        done_heads[0].click()
        pump(200)
        assert any("No parameters" in w.text() for w in panel.calls.scroll.findChildren(QLabel) if w.isVisible())
        [w for w in panel.calls.scroll.findChildren(QPushButton, "toolHead") if w.isVisible()][0].click()
        pump(200)
        # Expand a tool in the trace and verify parameters appear there too.
        trace_failed = [w for w in panel.trace.scroll.findChildren(QPushButton, "toolHeadFailed") if w.isVisible()]
        assert trace_failed
        trace_failed[-1].click()
        pump(260)
        assert any(
            "rating: easy" in w.text() for w in panel.trace.scroll.findChildren(QLabel) if w.isVisible()
        )
        shot("voice-expanded")
        from aqt.qt import QPoint
        # Place panel over card text to confirm real translucency over the webview.
        panel.bottom_pinned = False
        panel.pos_saved = QPoint((mw.width() - panel.width()) // 2, 220)
        panel.place(animate=False)
        voice.store.change("panelStyle", "transparent")
        addon.style_voice_panel()
        pump(150)
        assert panel.property("panelStyle") == "transparent"
        shot("voice-transparent")
        addon.conf["theme"] = "dark"
        addon.appearance()
        pump(200)
        shot("voice-dark-panel")
        addon.conf["theme"] = "system"
        voice.store.change("panelStyle", "solid")
        panel.pos_saved = None
        panel.bottom_pinned = False
        addon.appearance()
        pump(150)
        trace_failed = [w for w in panel.trace.scroll.findChildren(QPushButton, "toolHeadFailed") if w.isVisible()]
        trace_failed[-1].click()
        pump(260)
        panel.toggle.click()
        pump(260)
        assert panel.geometry() == original, (panel.geometry(), original)
        # Near top edge: expands downward
        panel.bottom_pinned = False
        panel.pos_saved = QPoint(30, 70)
        panel.place(animate=False)
        top_orig = panel.geometry()
        panel.toggle.click()
        pump(260)
        assert panel.y() == 70 and panel.height() > top_orig.height()
        assert mw.rect().contains(panel.geometry())
        panel.toggle.click()
        pump(260)
        # Near right/bottom edge: stays clamped inside viewport and grows upward
        panel.bottom_pinned = True
        panel.pos_saved = QPoint(mw.width() - 10, mw.height() - 10)
        panel.place(animate=False)
        rb_orig = panel.geometry()
        panel.toggle.click()
        pump(260)
        assert panel.geometry().bottom() == rb_orig.bottom()
        assert mw.rect().contains(panel.geometry())
        panel.toggle.click()
        pump(260)
        # Middle-bottom without pin: clamps cleanly inside bottom edge instead of clipping offscreen
        panel.bottom_pinned = False
        panel.pos_saved = QPoint(mw.width() // 2, mw.height() - top_orig.height() - 40)
        panel.place(animate=False)
        panel.toggle.click()
        pump(260)
        assert mw.rect().contains(panel.geometry())
        panel.toggle.click()
        pump(260)
        panel.pos_saved = None
        panel.bottom_pinned = False
        panel.place(animate=False)
        action("scroll", direction="down")
        voice.execute("rate", {"rating": "easy"}, "Don't mark it easy")
        assert voice.panel.calls.entries[0]["status"] == "failed"
        for rating in ("hard", "again", "easy"):
            action("rate", rating=rating)
            pump(500)
            action("undo")
            assert mw.reviewer.card.id == card.id
            action("show")
        voice.command("This was good")
        pump(800)
        assert voice.last_grade and mw.reviewer.card.id != card.id
        voice.command("No, please, I'm I'm saying to you that I want you to undo what I previously said.")
        pump(800)
        assert voice.panel.calls.entries[0]["status"] == "done", voice.panel.calls.entries[0]
        assert mw.reviewer.card.id == card.id and mw.reviewer.state == "question"
        action("show")
        voice.store.permissions["update_settings"] = True
        voice.store.permissions["get_settings"] = True
        voice.command("Turn on pass fail mode")
        assert addon.prefs()["passFail"]
        voice.command("Good")
        assert voice.panel.calls.entries[0]["status"] == "failed"
        action("rate", rating="fail")
        pump(400)
        action("undo")
        action("show")
        action("rate", rating="pass")
        pump(400)
        action("undo")
        voice.execute("undo", {}, "Undo my last answer")
        assert voice.panel.calls.entries[0]["status"] == "failed"
        voice.execute("update_settings", {"name": "voiceSession", "value": "Q"})
        assert voice.panel.calls.entries[0]["status"] == "failed"
        action("get_settings", name="passFail")
        action("update_settings", name="showFacts", value="true")
        assert addon.prefs()["showFacts"]
        action("update_settings", name="passFail", value="false")
        for _ in range(3):
            action("show")
            action("rate", rating="easy")
            pump(800)
        assert mw.state == "overview"
        action("undo")
        assert mw.state == "review" and mw.reviewer.state == "question"
        pump(1100)
        assert not addon.pending_page
        voice.command("Close voice assistant")
        assert not voice.active and len(voice.store.history()) >= 16
        voice.open()
        voice.config["timeout"] = 30
        voice.last -= 31
        voice.tick()
        assert not voice.active
        voice.open()
        with patch.object(voice, "work") as job:
            voice.utterance(b"demo")
            callback = job.call_args.args[1]
            voice.close()
            voice.open()
            callback("show answer")
            assert mw.reviewer.state == "question"
        action("decks", query="Languages")
        pos = next(i for i, (_, name) in enumerate(voice.decks, 1) if name.endswith("Portuguese"))
        voice.command("number " + str(pos))
        pump(1250)
        assert mw.state == "review" and mw.col.decks.name(mw.reviewer.card.did).endswith("Portuguese")
        # Run card commands through the live reviewer and temporary collection.
        from aqt.sound import av_player

        with patch.object(mw.reviewer, "replayAudio") as replay:
            voice.command("Replay audio")
            replay.assert_called_once_with()
        with patch.object(av_player, "current_player") as player:
            with patch.object(voice, "work") as job:
                voice.utterance(b"card audio", voice.snapshot(), playback=True)
                job.call_args.args[1]("Bury this card")
                assert not voice.pending and voice.panel.calls.entries[0]["tool"] == "replay_audio"
                voice.utterance(b"interrupt", voice.snapshot(), playback=True)
                job.call_args.args[1]("Pause audio")
            player.toggle_pause.assert_called_once_with()
            assert voice.audio.paused
            voice.command("Resume audio")
            assert player.toggle_pause.call_count == 2 and not voice.audio.paused
        cid = mw.reviewer.card.id
        voice.command("Flag this card blue")
        pump(450)
        assert mw.col.get_card(cid).user_flag() == 4
        voice.command("What is the current flag?")
        assert voice.panel.calls.entries[0]["detail"] == "Blue flag"
        voice.command("If it is blue, mark this card")
        pump(450)
        assert mw.col.get_card(cid).note().has_tag("marked")
        voice.command("Unmark this card")
        pump(450)
        assert not mw.col.get_card(cid).note().has_tag("marked")
        voice.command("Remove the flag")
        pump(450)
        assert mw.col.get_card(cid).user_flag() == 0
        voice.command("Bury this card")
        pump(800)
        assert mw.col.get_card(cid).queue < 0 and mw.reviewer.card.id != cid
        action("show")
        action("rate", rating="good")
        pump(500)
        # Current, previous and Browse share Anki's CardInfoDialog.
        mw.reviewer.on_previous_card_info()
        pump(850)
        info = next(w for w in app.topLevelWidgets()
                    if w.isVisible() and type(w).__name__ == "CardInfoDialog")
        assert js("!!document.querySelector('.revlog-table')", info.web)
        design = addon.prefs()["design"]
        assert js("!!document.getElementById('ba-card-info')", info.web) == (design != "native")
        if design != "native":
            assert js("document.documentElement.dataset.baDesign", info.web) == design
            assert js("getComputedStyle(document.querySelector('.column-head')).fontWeight", info.web) == "500"
        js("window.scrollTo(0,document.body.scrollHeight)", info.web)
        pump(150)
        if folder := os.getenv("BETTERANKI_SHOTS"):
            info.grab().save(str(Path(folder) / "card-info.png"))
        if design != "native":
            previous_theme = addon.conf["theme"]
            addon.conf["theme"] = "dark"
            addon.appearance()
            pump(350)
            assert js("document.documentElement.dataset.ba", info.web) == "dark"
            if folder := os.getenv("BETTERANKI_SHOTS"):
                info.grab().save(str(Path(folder) / "card-info-dark.png"))
            addon.conf["theme"] = previous_theme
            addon.appearance()
        info.reject()
        pump(150)
        mw.col.add_custom_undo_entry("Intervening edit")
        step = mw.col.undo_status().last_step
        voice.command("Undo my last answer")
        pump(400)
        assert voice.panel.calls.entries[0]["status"] == "failed" and step == mw.col.undo_status().last_step
        assert all(row["kind"] == "tool" for row in voice.panel.calls.entries)
        voice.close()
        voice.config.update(wake=True, speech="OpenAI")
        voice.store.profile("speech").update(model="whisper-1", key="dummy")
        # Wake phrase does not listen passively when an online transcription model is selected.
        assert not voice.listening()
        with (
            patch.object(voice.runtime, "transcribe", return_value="Hey Anki") as wake,
            patch("betteranki.voice.providers.transcribe", return_value="close voice assistant") as cloud,
        ):
            voice.open()
            with patch.object(voice, "work") as job:
                voice.utterance(b"cancelled")
                voice.close()
                job.call_args.args[0]()
                cloud.assert_not_called()
            voice.utterance(b"wake")
            pump(400)
            assert not voice.active and not wake.called and not cloud.called
            voice.config.update(speech="Local")
            voice.store.profile("speech", "Local")["model"] = "base"
            assert voice.listening()
            voice.utterance(b"wake")
            pump(400)
            assert voice.active and wake.call_args.args[0] == "base" and not cloud.called
            voice.config.update(speech="OpenAI")
            voice.utterance(b"command")
            pump(400)
            assert not voice.active and cloud.call_count == 1 and wake.call_count == 1
        voice.config.update(wake=False, speech="Local")
        voice.audio.stop()
        addon.go("Settings")
        pump(800)
        click("[data-category=Voice]")
        click("[data-vtab=History]")
        pump(400)
        assert js("document.querySelectorAll('.vSession').length") >= 1
        assert js("document.querySelectorAll('.vEvent').length") <= js("document.querySelectorAll('.vSession').length") * 3
        assert js("!!document.querySelector('.vTrashBtn svg')")
        assert js("""(() => {
            const older = document.querySelector('[data-vmore]');
            return !older || (getComputedStyle(older).display === 'block' &&
                getComputedStyle(older).fontWeight === '500' &&
                parseFloat(getComputedStyle(older).paddingTop) >= 18 &&
                older.getBoundingClientRect().top >= older.previousElementSibling.getBoundingClientRect().bottom);
        })()""")
        assert js("!!document.querySelector('[data-vsession-more]')")
        # Verify themed confirm dialog opens on trash click and Cancel keeps history.
        js("document.querySelector('.vTrashBtn').click()")
        pump(150)
        assert js("!!document.querySelector('dialog.vConfirm[open]')")
        shot("voice-confirm-" + os.getenv("BA_VOICE_DESIGN", "swiss"))
        js("document.querySelector('dialog.vConfirm [data-confirm=\"0\"]').click()")
        pump(120)
        assert not js("document.querySelector('dialog.vConfirm')")
        js("while(document.querySelector('[data-vsession-more][aria-expanded=\"false\"]'))document.querySelector('[data-vsession-more][aria-expanded=\"false\"]').click()")
        pump(200)
        assert js("document.querySelectorAll('.vEvent').length") > 30
        assert js("document.querySelectorAll('.vEvent details.vFailed').length") >= 1
        assert js("document.querySelectorAll('.vEvent details .vArgs').length") >= 1
        js("document.querySelector('.vEvent details.vFailed').open = true; document.querySelector('.vEvent details.vFailed').scrollIntoView()")
        pump(150)
        shot("voice-history-" + os.getenv("BA_VOICE_DESIGN", "swiss"))
        click("[data-close-settings]")
    print("Voice tests passed")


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
    if os.getenv("BA_TEST_VOICE_CAPTURE"):
        return check_voice_capture(addon)
    assert js("document.querySelectorAll('.row.parent').length") == 2, js("document.body.innerText")
    assert js("!!document.querySelector('.brand')", mw.toolbarWeb)
    if os.getenv("BA_TEST_TAGS"):
        click("[data-view=Browse]", wait=500)
        click("[data-section=flags]")
        assert js("Array.from(document.querySelectorAll('[data-flag]'), b => b.dataset.flag)") == list("01234567")
        click('[data-flag="1"]')
        click('[data-flag="1"]')
        assert not js("""!!document.querySelector('[data-flag][aria-pressed="true"]')""")
        click("[data-section=flags]")
        for section in ("today", "notetypes", "tags"):
            click(f"[data-section={section}]")
        assert js("document.querySelectorAll('[data-today], [data-notetype]').length > 2")
        assert not js("!!document.querySelector('[data-today] svg, [data-notetype] svg')")
        for selector in ("aside [data-deck-tip]", "[data-notetype]", "[data-tag=Sample]"):
            target = f"document.querySelector('{selector}')"
            js(f"{target}.dispatchEvent(new PointerEvent('pointerover', {{bubbles:true}}))")
            pump(350)
            assert not js("!!document.querySelector('#dayTooltip')"), selector
            pump(300)
            assert js("!!document.querySelector('#dayTooltip')"), selector
            js(f"{target}.dispatchEvent(new PointerEvent('pointerout', {{bubbles:true}}))")
        click("[data-expand-tag=Sample]")
        click('[data-tag="Sample::Child"]')
        js("window.prompt = () => 'Renamed'; window.confirm = () => true")
        for tag, action in [("Sample", "rename"), ("Renamed", "delete")]:
            js(f"""document.querySelector('[data-tag={tag}]').dispatchEvent(
                new MouseEvent('contextmenu', {{bubbles:true, clientX:90, clientY:500}}))""")
            pump(150)
            click(f"[data-tag-action={action}]", wait=650)
            assert not js(f"!!document.querySelector('[data-tag={tag}]')"), js("document.body.innerText")[-500:]
            if action == "rename":
                assert js("""document.querySelector('[data-tag="Renamed::Child"]').getAttribute('aria-pressed')""") == "true"
        assert not mw.col.tags.all()
        assert mw.col.note_count() == 18
        print("Browse tags passed")
        return
    if os.getenv("BA_TEST_BROWSER_UNDO"):
        return check_browser_undo(addon)
    if directory := os.getenv("BA_VOICE_QUICK_AUDIO"):
        return check_quick_voice_review(addon, directory)
    if os.getenv("BA_TEST_VOICE_DOWNLOADS"):
        click(".brand")
        click("[data-category=Voice]")
        return check_voice_downloads(addon)
    if os.getenv("BA_TEST_VOICE_BUDGETS"):
        return check_voice_budgets(addon)
    if os.getenv("BA_TEST_VOICE_DECK"):
        from unittest.mock import patch
        voice = addon.voice
        voice.config.update(enabled=True, controller="Ollama", speech="Local")
        voice.store.profile("controller")["model"] = "test"
        voice.store.profile("speech")["model"] = "base"
        did = mw.col.decks.id("Knowledge Base::SWE")
        empty = mw.col.decks.id("Zzz Empty Voice Deck")
        with patch.object(voice.runtime, "available", return_value=True), patch.object(voice.audio, "start"):
            for design in ("swiss", "still", "native"):
                addon.conf.update(design=design, showDeckOverview=True)
                addon.appearance()
                pump(750)
                voice.open()
                with patch.object(voice, "answer") as controller:
                    voice.execute("decks", {"query": "software engineering"}, "Open the software engineering deck")
                    assert voice.decks == [(did, "Knowledge Base::SWE")], voice.decks
                    voice.command("Tell me about databases")
                    controller.assert_called_once()
                    voice.command("Yes.")
                    assert not voice.decks and not voice.pending and mw.state == "deckBrowser"
                    controller.reset_mock()
                    voice.execute("decks", {"query": "software engineering"}, "Open the software engineering deck")
                    voice.command("Yes.")
                    pump(1200)
                    controller.assert_not_called()
                    assert voice.panel.calls.entries[0]["status"] == "done", voice.panel.calls.entries[0]
                    assert mw.state == "review" and mw.col.decks.get_current_id() == did
                    with patch.object(addon, "lookup") as lookup:
                        voice.command("Search a stack with such chat GPT.")
                        pump(450)
                        lookup.assert_called_once_with(
                            "ChatGPT", "a stack", mw.reviewer.card, scope="selection", voice=True
                        )
                    voice.command("Show all decks")
                    assert len(voice.decks) == 5
                    target = voice.decks[1][0]
                    voice.command("Two.")
                    pump(1200)
                    controller.assert_not_called()
                    assert mw.state == "review" and mw.col.decks.get_current_id() == target
                    # Switching from a finished/overview page must not let a stale
                    # overview refresh overwrite the study page with Study Now.
                    voice.execute("decks", {"query": "Zzz Empty Voice Deck"}, "Open Zzz Empty Voice Deck")
                    voice.command("Yes.")
                    pump(900)
                    assert mw.state == "overview" and mw.col.decks.get_current_id() == empty
                    mw.overview._refresh_needed = False
                    addon.selecting_deck = True
                    try:
                        mw.overview.refresh()
                        assert mw.overview._refresh_needed is True
                    finally:
                        addon.selecting_deck = False
                    mw.overview.refresh()
                    voice.execute("decks", {"query": "software engineering"}, "Open the software engineering deck")
                    voice.command("Yes.")
                    pump(1200)
                    assert mw.state == "review" and mw.col.decks.get_current_id() == did
                    assert js("!!document.querySelector('#qa') && !document.querySelector('#study')", mw.web), design
                    mw.overview._renderPage()
                    mw.overview._renderBottom()
                    mw.overview.refresh()
                    pump(500)
                    assert mw.state == "review"
                    assert js("!!document.querySelector('#qa') && !document.querySelector('#study')", mw.web), design
                    if design == "native":
                        addon.open_native_overview(target)
                        pump(900)
                        assert mw.state == "overview" and js("!!document.querySelector('#study')", mw.web)
                        with patch.object(mw.overview, "refresh_if_needed", wraps=mw.overview.refresh_if_needed) as refresh:
                            allowed = True
                            done = []
                            addon.study(str(did), lambda **kw: done.append(kw), valid=lambda: allowed)
                            allowed = False
                            pump(500)
                            assert done and mw.state == "overview" and refresh.called, (done, mw.state, refresh.called)
                        voice.execute("start", {}, "Start studying")
                        pump(1200)
                        assert mw.state == "review" and mw.col.decks.get_current_id() == target
                        assert js("!!document.querySelector('#qa') && !document.querySelector('#study')", mw.web), design
                voice.close()
                addon.go("Decks")
                pump(1000)
                print("Voice deck passed", design)
        return
    if os.getenv("BA_TEST_VOICE"):
        return check_voice(addon)
    if os.getenv("BA_TEST_REVEAL"):
        return check_answer_reveal(addon)
    if os.getenv("BA_TEST_DIALOG_THEMES"):
        return check_dialog_themes(addon)
    if os.getenv("BA_TEST_SIZE_TOOLS"):
        return check_size_tools(addon)
    if os.getenv("BA_TEST_SIZES"):
        return check_sizes(addon)
    if os.getenv("BA_TEST_THEMES"):
        return check_themes(addon)
    if os.getenv("BA_TEST_NATIVE_THEME"):
        return check_native_theme(addon)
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
    if os.getenv("BA_TEST_STUDY_CLICK") or os.getenv("BA_TEST_STUDY_SPEED") or os.getenv("BA_TEST_EDIT_PET"):
        return check_study_click(addon)
    if os.getenv("BA_TEST_DECK_TODAY"):
        return check_deck_today(addon)
    if os.getenv("BA_TEST_REVIEW_DIALOGS"):
        return check_review_dialogs(addon)
    if os.getenv("BA_TEST_STUDY_KEYS"):
        return check_study_keys(addon)
    if os.getenv("BA_TEST_NATIVE_FINISHED"):
        return check_native_finished(addon)
    if os.getenv("BA_TEST_DECK_PET"):
        return check_deck_pet(addon)
    if os.getenv("BA_TEST_FINISH_PET"):
        return check_finish_pet(addon)
    if os.getenv("BA_TEST_FINISHED_BACK"):
        return check_finished_back(addon)
    if os.getenv("BA_TEST_MOTION"):
        return check_motion(addon)
    if os.getenv("BA_TEST_FINDER") or os.getenv("BA_TEST_NATIVE_FINDER"):
        return check_finder(addon)
    if os.getenv("BA_TEST_VOICE_PAGES"):
        return check_voice_pages(addon)
    if os.getenv("BA_TEST_PET_STACK"):
        return check_pet_stacking(addon)
    if os.getenv("BA_TEST_PETS"):
        return check_pets(addon)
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
        # QtWebEngine's bundled ICU determines the English unit abbreviation.
        durations = js("""[30, 0, 9].map(n => new Intl.NumberFormat('en-GB',
            {style:'unit',unit:n ? 'second' : 'minute'}).format(n))""")
        for count, duration in zip((3, 0, 1), durations):
            expected = f"{count} due · ≈ {duration}"
            click('[data-history="1"]', wait=85)
            actual = js("document.querySelector('.heat .cell').dataset.details")
            assert actual == expected, (actual, expected)
        pump(250)
        js("document.querySelector('.heat .cell').dispatchEvent(new PointerEvent('pointerover', {bubbles:true}))")
        pump(150)
        assert "1 due · ≈ " + durations[-1] in js("document.querySelector('#dayTooltip').textContent")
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
    assert js("document.querySelectorAll('.challengeList progress').length") == 1
    assert js("document.querySelector('.challengeList .xpDaily b').textContent").startswith("+")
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
    from PyQt6.QtTest import QTest
    from aqt.qt import QPoint, Qt
    target = view.focusProxy()
    track_box = js("(() => { const r = document.querySelector('.rankTrack').getBoundingClientRect(); const t = document.querySelector('.rankTile').getBoundingClientRect().width; return {x: r.left + r.width / 2, y: r.top + r.height / 2, w: t}; })()")
    start_pt = QPoint(round(track_box["x"]), round(track_box["y"]))
    drag_delta = round(track_box["w"] * 0.8)
    end_pt = QPoint(round(track_box["x"]) - drag_delta, round(track_box["y"]))
    assert js("getComputedStyle(document.querySelector('.rankTrack')).cursor") == "grab"
    QTest.mousePress(target, Qt.MouseButton.LeftButton, pos=start_pt)
    pump(50)
    assert js("document.querySelector('.rankTrack').classList.contains('dragging')")
    assert js("getComputedStyle(document.querySelector('.rankTrack')).cursor") == "grabbing"
    QTest.mouseMove(target, end_pt)
    pump(50)
    dragged = js("document.querySelector('.rankTrack').scrollLeft")
    assert abs(dragged - (position + drag_delta)) < 3, (dragged, position, drag_delta)
    QTest.mouseRelease(target, Qt.MouseButton.LeftButton, pos=end_pt)
    pump(500)
    assert js("document.querySelector('#popup').open")
    assert not js("document.querySelector('.rankTrack').classList.contains('dragging')")
    assert js("window.getSelection().toString()") == ""
    snapped = js("document.querySelector('.rankTrack').scrollLeft")
    assert abs(snapped - (position + track_box["w"])) < 2, (snapped, position, track_box["w"])
    # Drag back outside the dialog bounds and verify pointer capture keeps scrolling and keeps the dialog open.
    far_right = QPoint(round(track_box["x"] + 500), round(track_box["y"]))
    QTest.mousePress(target, Qt.MouseButton.LeftButton, pos=start_pt)
    pump(50)
    QTest.mouseMove(target, far_right)
    pump(50)
    assert js("document.querySelector('.rankTrack').scrollLeft") < snapped
    QTest.mouseRelease(target, Qt.MouseButton.LeftButton, pos=far_right)
    pump(500)
    assert js("document.querySelector('#popup').open")
    assert not js("document.querySelector('.rankTrack').classList.contains('dragging')")
    assert js("document.querySelector('.rankTrack').scrollLeft") < position
    # Restore position by dragging back to the original tile.
    drag_restore = round(js("document.querySelector('.rankTrack').scrollLeft") - position)
    restore_pt = QPoint(round(track_box["x"]) + drag_restore, round(track_box["y"]))
    QTest.mousePress(target, Qt.MouseButton.LeftButton, pos=start_pt)
    pump(50)
    QTest.mouseMove(target, restore_pt)
    pump(50)
    QTest.mouseRelease(target, Qt.MouseButton.LeftButton, pos=restore_pt)
    pump(500)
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
    assert js("""(() => {
        const rect = selector => document.querySelector('.button-bar ' + selector).getBoundingClientRect();
        const select = rect('.select-container'), divider = rect('.select-container .chevron');
        return divider.height >= select.height - 2 && rect('button.chevron').left - rect('button.primary').right >= 4;
    })()""", options.web)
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
    assert js("document.querySelector('[data-pref=icon][data-value=default]').getAttribute('aria-pressed') === 'true'")
    assert js("document.querySelector('[data-pref=icon][data-value=default] img').naturalWidth > 0")
    from aqt import sync as native_sync
    native_sync.tooltip(parent=mw, msg=tr.sync_collection_complete())
    pump(80)
    assert js("document.querySelector('#message')?.textContent.length > 0")
    js("document.querySelector('#preferences .infoButton').dispatchEvent(new PointerEvent('pointerover',{bubbles:true}))")
    pump(310)
    assert js("!!document.querySelector('#dayTooltip.infoTip')")
    click("[data-value=match]")
    assert not mw.app.windowIcon().pixmap(128, 128).isNull()
    if sys.platform == "darwin":
        icon = mw.app.windowIcon().pixmap(128, 128).toImage()
        assert icon.pixelColor(4, 64).alpha() == 0
        assert icon.pixelColor(16, 64).alpha() == 255
    click("[data-pref=icon][data-value=default]")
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

    def with_history(col, deck, cache=None):
        result = deck_overview(col, deck, cache)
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
        return above >= 38 && above <= 41 && below > above;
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
    assert js("""Array.from(document.querySelectorAll('[data-ease]'), button => {
        const labelRange = document.createRange();
        labelRange.selectNode(button.firstChild);
        const label = labelRange.getBoundingClientRect();
        const interval = button.querySelector('.nobold').getBoundingClientRect();
        const box = button.getBoundingClientRect();
        const centered = rect => Math.abs(rect.left + rect.right - box.left - box.right) <= 2;
        return !button.matches('[title], [data-info]')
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
    pump(380)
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
