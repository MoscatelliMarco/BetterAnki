"""Native Anki theme integration.

Keeps Anki's real TopToolbar, DeckBrowser, Overview, Reviewer, Browser,
AddCards and NewDeckStats windows intact while surfacing BetterAnki's extras
(Pinned, Recent, Deck Overview, XP & Daily challenges, Fun facts, Statistics,
Card checks, MCP tool usage, Pass/Fail, Study pet) in their appropriate pages.
"""

import json
import re

from anki.collection import SearchNode
from aqt import mw
from aqt.browser import SidebarItem, SidebarItemType, SidebarStage
from aqt.operations import QueryOp
from aqt.qt import QTabWidget
from aqt.webview import AnkiWebView

from . import collection as db
from .forecast import forecast
from .xp import history as challenge_history

FLAME_SVG = (
    '<svg viewBox="0 0 32 38" fill="currentColor" aria-hidden="true">'
    '<path d="M12 1C13 12 1 14 2 24a14 14 0 0 0 28-1c0-5-3-10-6-12 0 4-2 6-4 7 3-7-2-14-8-17Z"/>'
    '<path fill="#fff5c7" d="M15 19c0 5-6 7-5 12 1 6 11 6 12 0 1-4-3-8-7-12Z"/></svg>'
)
GEAR_SVG = (
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<path d="M10 2h4l.6 2.4 2 .9 2.2-1.2 2.8 3-1.3 2.2.7 1.7 2 .6v2.8l-2.4.7-.8 1.8 '
    '1 2.1-2.8 2.5-2.1-1.2-1.8.6-.6 2h-3l-.7-2.2-1.8-.8-2.1 1.1-2.6-2.7 1.2-2.1-.8-2 '
    'L1.5 14v-3.5l2.4-.7.8-1.9-1.1-2L6.4 3l2.1 1.4 1-.4ZM16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0Z"/></svg>'
)

SETTINGS_LABELS = {
    "it": "Impostazioni",
    "es": "Ajustes",
    "fr": "Paramètres",
    "pt": "Configurações",
    "de": "Einstellungen",
    "hu": "Beállítások",
    "pl": "Ustawienia",
}
CHECK_LABELS = {
    "it": ("Controlli delle carte", "Carte più difficili", "Possibili duplicati", "Incongruenze"),
    "es": ("Controles de tarjetas", "Tarjetas más difíciles", "Posibles duplicados", "Inconsistencias"),
    "fr": ("Vérifications des cartes", "Cartes les plus difficiles", "Doublons possibles", "Incohérences"),
    "pt": ("Verificações de cartões", "Cartões mais difíceis", "Possíveis duplicados", "Inconsistências"),
    "de": ("Kartenprüfungen", "Schwierigste Karten", "Mögliche Duplikate", "Unstimmigkeiten"),
    "hu": ("Kártyaellenőrzés", "Legnehezebb kártyák", "Lehetséges duplikátumok", "Inkonzisztenciák"),
    "pl": ("Kontrola kart", "Najtrudniejsze karty", "Możliwe duplikaty", "Niespójności"),
}
PIN_LABELS = {
    "it": ("Fissati", "Fissa", "Rimuovi", "Recenti"),
    "es": ("Fijados", "Fijar", "Desfijar", "Recientes"),
    "fr": ("Épinglés", "Épingler", "Désépingler", "Récents"),
    "pt": ("Fixados", "Fixar", "Desafixar", "Recentes"),
    "de": ("Angeheftet", "Anheften", "Lösen", "Zuletzt"),
    "hu": ("Rögzítettek", "Rögzítés", "Feloldás", "Legutóbbiak"),
    "pl": ("Przypięte", "Przypnij", "Odepnij", "Ostatnie"),
}

CARD_CHECKS = (
    ("toughest", "ba-check:toughest"),
    ("duplicates", "ba-check:duplicates"),
    ("inconsistencies", "ba-check:inconsistencies"),
)


def settings_label(lang):
    return SETTINGS_LABELS.get(lang, "Settings")


def pin_labels(lang):
    return PIN_LABELS.get(lang, ("Pinned", "Pin", "Unpin", "Recent"))


def check_labels(lang):
    return CHECK_LABELS.get(lang, ("Card checks", "Toughest cards", "Possible duplicates", "Inconsistencies"))


def js(obj):
    return json.dumps(obj, ensure_ascii=True).replace("<", "\\u003c")


def native_deck_data(snapshot):
    """Compact subset of dashboard snapshot for Anki's native DeckBrowser."""
    if not snapshot:
        return None
    names = {}
    counts = {}
    for item in snapshot["tree"]:
        did = item["id"]
        names[did] = item["name"]
        counts[did] = item["counts"][0]
    return {
        "recent": snapshot["recent"],
        "deckNames": names,
        "deckCounts": counts,
        "xp": snapshot.get("xp"),
        "history": snapshot.get("history"),
    }


def right_tray_html(addon):
    """Append subtle streak & Settings button to Anki's native TopToolbar."""
    lang = addon.prefs()["lang"]
    label = settings_label(lang)
    streak = addon.run
    streak_html = (
        f'<span class="ba-native-streak">'
        f"{FLAME_SVG}<span>{streak}</span></span>"
        if streak
        else ""
    )
    return (
        f'<span class="ba-native-tray">{streak_html}'
        f'<a class="hitem ba-native-settings-link" href="#" aria-label="{label}" '
        f'onclick="pycmd(\'better-native:settings\');return false">'
        f"{GEAR_SVG}<span>{label}</span></a></span>"
    )


def render_deck_browser(addon, content):
    """Inject Pinned/Recent slots above and XP/Fun-fact/heatmap slots below
    the deck tree, placing Anki's 'Studied ... today' summary under the heatmap."""
    content.tree = '<div id="ba-native-top-slot" hidden></div>' + content.tree
    match = re.search(
        r'<div\s+id=["\']studiedToday["\'][^>]*>.*?</div>',
        content.stats,
        flags=re.DOTALL | re.IGNORECASE,
    )
    if match:
        studied = match.group(0)
        rest = content.stats[: match.start()] + content.stats[match.end() :]
        content.stats = '<div id="ba-native-bottom-slot" hidden></div>' + studied + rest
    else:
        content.stats += '<div id="ba-native-bottom-slot" hidden></div>'


def render_overview(addon, content):
    """Wrap Anki's native overview table so our unified card can adopt its real
    due counts and Study Now button without duplicating numbers."""
    if addon.conf.get("showDeckOverview", True):
        content.table = (
            f'<div id="ba-native-overview-orig" hidden>{content.table}</div>'
            '<div id="ba-native-overview-slot"></div>'
        )


def browser_pins():
    return (mw.pm.profile or {}).get("betterankiBrowserPins", [])


def _pin_entry(item):
    """Serialize a pinnable Anki Browser sidebar item into a stable record."""
    if item.item_type == SidebarItemType.DECK and item.id:
        return {"kind": "deck", "id": str(item.id), "name": item.full_name}
    if item.item_type == SidebarItemType.DECK_CURRENT:
        did = mw.col.decks.get_current_id()
        return {"kind": "deck", "id": str(did), "name": mw.col.decks.name(did)}
    if item.item_type == SidebarItemType.TAG and item.full_name:
        return {"kind": "tag", "id": item.full_name, "name": item.full_name}
    if item.item_type == SidebarItemType.SAVED_SEARCH and item.name:
        return {"kind": "saved", "id": item.name, "name": item.name}
    if item.item_type == SidebarItemType.FLAG and item.id:
        return {"kind": "flag", "id": str(item.id), "name": item.name}
    if item.item_type == SidebarItemType.CARD_STATE and item.name:
        return {"kind": "state", "id": item.name, "name": item.name}
    if item.item_type == SidebarItemType.NOTETYPE and item.id:
        return {"kind": "notetype", "id": str(item.id), "name": item.name}
    if item.item_type == SidebarItemType.CUSTOM and item.name_prefix == "ba-pin:":
        return {"kind": "raw", "id": str(item.id), "name": item.name}
    return None


def _search_node_for_pin(entry):
    kind = entry.get("kind")
    val = entry.get("id", "")
    if kind == "deck":
        name = mw.col.decks.name_if_exists(int(val)) if str(val).isdigit() else None
        return SearchNode(deck=name) if name else None
    if kind == "tag":
        return SearchNode(tag=val)
    if kind == "saved":
        saved = mw.col.get_config("savedFilters") or {}
        query = saved.get(val)
        return SearchNode(parsable_text=query) if query else None
    if kind == "flag" and str(val).isdigit():
        return SearchNode(flag=int(val))
    if kind == "state":
        return SearchNode(card_state=val)
    if kind == "notetype" and str(val).isdigit():
        return SearchNode(note=entry.get("name", ""))
    return None


def _icon_for_pin(kind):
    return {
        "deck": "icons:book-outline.svg",
        "tag": "icons:tag-outline.svg",
        "saved": "icons:heart-outline.svg",
        "flag": "icons:flag-variant-outline.svg",
        "state": "icons:circle-outline.svg",
        "notetype": "icons:notetype.svg",
    }.get(kind, "icons:book-outline.svg")


def setup_browser_tree(addon, handled, tree, stage, browser):
    """Add Pinned, Recent and Card checks sections to Anki's native Browser sidebar."""
    if stage != SidebarStage.SAVED_SEARCHES:
        return handled
    lang = addon.prefs()["lang"]
    pinned_lbl, _, _, recent_lbl = pin_labels(lang)
    checks_lbl, toughest_lbl, dupes_lbl, incon_lbl = check_labels(lang)

    # 1. Pinned (deck pins shared with DeckBrowser + browser-only pins).
    pinned_entries = []
    seen_decks = set()
    if addon.conf.get("showPinned"):
        for did in addon.pins():
            name = mw.col.decks.name_if_exists(int(did)) if str(did).isdigit() else None
            if name:
                pinned_entries.append({"kind": "deck", "id": str(did), "name": name})
                seen_decks.add(str(did))
    for entry in browser_pins():
        if entry.get("kind") == "deck" and entry.get("id") in seen_decks:
            continue
        pinned_entries.append(entry)

    if pinned_entries:
        root = SidebarItem(
            pinned_lbl,
            "icons:heart-outline.svg",
            expanded=True,
            item_type=SidebarItemType.CUSTOM,
            name_prefix="ba-pinned-root:",
        )
        for index, entry in enumerate(pinned_entries):
            node = _search_node_for_pin(entry)
            if not node:
                continue
            label = entry.get("name", "").split("::")[-1] or entry.get("name", "")
            child = SidebarItem(
                label,
                _icon_for_pin(entry.get("kind")),
                search_node=node,
                item_type=SidebarItemType.CUSTOM,
                id=index,
                name_prefix="ba-pin:",
            )
            child.tooltip = entry.get("name", label)
            child.ba_pin = entry
            root.add_child(child)
        if root.children:
            tree.add_child(root)

    # 2. Recent decks.
    if addon.conf.get("showRecents"):
        recent_ids = mw.pm.profile.get("betterankiRecent", [])
        recent_items = []
        for did in recent_ids:
            name = mw.col.decks.name_if_exists(int(did)) if str(did).isdigit() else None
            if name:
                recent_items.append((did, name))
        if recent_items:
            root = SidebarItem(
                recent_lbl,
                "icons:clock.svg",
                expanded=True,
                item_type=SidebarItemType.CUSTOM,
                name_prefix="ba-recent-root:",
            )
            for did, name in recent_items:
                child = SidebarItem(
                    name.split("::")[-1],
                    "icons:book-outline.svg",
                    search_node=SearchNode(deck=name),
                    item_type=SidebarItemType.CUSTOM,
                    id=int(did),
                    name_prefix="ba-recent:",
                )
                child.tooltip = name.replace("::", " › ")
                root.add_child(child)
            tree.add_child(root)

    # 3. BetterAnki Card checks.
    from aqt.theme import theme_manager
    search_icon = "icons:magnify-light.svg" if theme_manager.night_mode else "icons:magnify-dark.svg"
    checks_root = SidebarItem(
        checks_lbl,
        search_icon,
        expanded=True,
        item_type=SidebarItemType.CUSTOM,
        name_prefix="ba-checks-root:",
    )
    for (key, query), label in zip(CARD_CHECKS, (toughest_lbl, dupes_lbl, incon_lbl)):
        child = SidebarItem(
            label,
            search_icon,
            search_node=SearchNode(parsable_text=query),
            item_type=SidebarItemType.CUSTOM,
            name_prefix=f"ba-check:{key}:",
        )
        checks_root.add_child(child)
    tree.add_child(checks_root)
    return handled


def browser_sidebar_menu(addon, sidebar, menu, item, index):
    """Add Pin / Unpin actions to Anki's native Browser sidebar context menu."""
    lang = addon.prefs()["lang"]
    _, pin_lbl, unpin_lbl, _ = pin_labels(lang)

    # Clicking an item already inside the Pinned group offers Unpin.
    if item.item_type == SidebarItemType.CUSTOM and item.name_prefix == "ba-pin:":
        entry = getattr(item, "ba_pin", None)
        if not entry:
            return
        def unpin():
            if entry["kind"] == "deck" and entry["id"] in addon.pins():
                addon.set_pin(entry["id"], False)
            else:
                remaining = [
                    p for p in browser_pins()
                    if not (p.get("kind") == entry["kind"] and p.get("id") == entry["id"])
                ]
                mw.pm.profile["betterankiBrowserPins"] = remaining
                mw.pm.save()
            sidebar.refresh()

        menu.addSeparator()
        menu.addAction(unpin_lbl).triggered.connect(unpin)
        return

    entry = _pin_entry(item)
    if not entry:
        return
    if entry["kind"] == "deck":
        pinned = entry["id"] in addon.pins()
        def toggle_deck():
            addon.set_pin(entry["id"], not pinned)
            sidebar.refresh()

        menu.addSeparator()
        menu.addAction(unpin_lbl if pinned else pin_lbl).triggered.connect(toggle_deck)
        return

    pins = browser_pins()
    pinned = any(p.get("kind") == entry["kind"] and p.get("id") == entry["id"] for p in pins)

    def toggle_item():
        current = [
            p for p in browser_pins()
            if not (p.get("kind") == entry["kind"] and p.get("id") == entry["id"])
        ]
        if not pinned:
            current.append(entry)
        mw.pm.profile["betterankiBrowserPins"] = current
        mw.pm.save()
        sidebar.refresh()

    menu.addSeparator()
    menu.addAction(unpin_lbl if pinned else pin_lbl).triggered.connect(toggle_item)


def expand_browser_search(addon, context):
    """Expand BetterAnki's card-check tokens inside Anki's native Browser search."""
    search = context.search
    if "ba-check:" not in search:
        return
    from .quality import flagged_notes

    col = mw.col
    for key, token in CARD_CHECKS:
        if token not in search:
            continue
        if key == "toughest":
            ids = db.toughest_cards(col, addon.dashboard_cache)
            replacement = "cid:" + (",".join(map(str, ids)) or "0")
        else:
            ids = flagged_notes(col, key, addon.audit_cache)
            prefix = "cid:" if key == "duplicates" else "nid:"
            replacement = prefix + (",".join(map(str, ids)) or "0")
        search = search.replace(token, replacement)
    context.search = search


def enhance_stats_dialog(addon, dialog):
    """Add a BetterAnki tab next to Anki's native Stats graphs inside NewDeckStats."""
    if getattr(dialog, "_ba_enhanced", False):
        return
    dialog._ba_enhanced = True
    layout = dialog.form.verticalLayout
    native_web = dialog.form.web
    index = layout.indexOf(native_web)
    if index < 0:
        return

    tabs = QTabWidget(dialog)
    tabs.setObjectName("ba-stats-tabs")
    layout.removeWidget(native_web)
    tabs.addTab(native_web, "Anki")

    ba_web = AnkiWebView(dialog)
    tabs.addTab(ba_web, "BetterAnki")
    layout.insertWidget(index, tabs, 1)

    addon.stats_views.add(ba_web)
    dialog.destroyed.connect(lambda: addon.stats_views.discard(ba_web))

    from .desktop import asset, script, style

    def load_ba_stats():
        prefs = addon.dashboard_prefs(addon.prefs())
        init_scope = "" if dialog.wholeCollection else str(mw.col.decks.get_current_id())
        snapshot = addon.last_snapshot or db.snapshot(
            mw.col,
            mw.pm.profile.get("betterankiRecent", []),
            pins=addon.pins() if addon.conf.get("showPinned") else [],
            show_xp=addon.conf.get("showXP") is True,
            cache=addon.dashboard_cache,
        )
        head = style("fonts.css", "base.css", "swiss.css", "layout.css", "xp.css", "native.css")
        content = (
            '<main id="swiss" class="app b ba-native-stats-app"></main>'
            + script(prefs, ("art.js", "locales.js", "shared.js", "menus.js", "xp.js", "stats.js", "native-stats.js"))
        )
        ba_web.stdHtml(content, head=head, js=[], context=dialog, default_css=False)
        ba_web.eval(
            "document.body.classList.add('ba-native-stats');"
            f"window.BAStats?.hydrate({js(snapshot)}, {js(init_scope)});"
        )

    def on_bridge(cmd):
        if not cmd.startswith("ba-stats:"):
            return (False, None)
        req = json.loads(cmd[9:])
        req_id, action, p = req["id"], req["action"], req["params"]

        def reply(value=None, error=None):
            if ba_web in addon.stats_views:
                ba_web.eval(f"window.BAStats?.resolve({js({'id': req_id, 'value': value, 'error': error})})")

        def fail(exc):
            reply(error=str(exc))

        cache = addon.dashboard_cache
        if action == "statistics":
            QueryOp(
                parent=dialog,
                op=lambda col: dict(
                    history=db.history(col, p["deck"]) if p["deck"] else None,
                    forecast=forecast(col, p["deck"]),
                    charts=db.statistics(col, p["deck"]),
                ),
                success=reply,
            ).failure(fail).run_in_background()
        elif action == "challenges":
            QueryOp(
                parent=dialog,
                op=lambda col: challenge_history(col, p.get("before")),
                success=reply,
            ).failure(fail).run_in_background()
        else:
            reply(error=f"Unknown action: {action}")
        return (True, None)

    ba_web.set_bridge_command(on_bridge, dialog)
    loaded = [False]

    def on_tab_changed(idx):
        if idx == 1 and not loaded[0]:
            loaded[0] = True
            load_ba_stats()
        elif idx == 1 and loaded[0]:
            new_scope = "" if dialog.wholeCollection else str(mw.col.decks.get_current_id())
            ba_web.eval(f"window.BAStats?.setScope({js(new_scope)})")

    tabs.currentChanged.connect(on_tab_changed)

    # Keep the BetterAnki tab synced when the user switches deck or scope in NewDeckStats.
    orig_refresh = dialog.refresh

    def synced_refresh():
        orig_refresh()
        if loaded[0]:
            new_scope = "" if dialog.wholeCollection else str(mw.col.decks.get_current_id())
            ba_web.eval(f"window.BAStats?.setScope({js(new_scope)})")

    dialog.refresh = synced_refresh
    dialog._ba_tabs = tabs
    dialog._ba_web = ba_web
