let screen = "Decks",
  data,
  busy = false,
  seq = 0,
  timer,
  streak = 0;
let dashboardSignature, overlayChanged = false;
const waiting = new Map();
function rpc(action, params = {}) {
  return new Promise((resolve, reject) => {
    const id = ++seq;
    waiting.set(id, { resolve, reject });
    pycmd("ba:" + JSON.stringify({ id, action, params }));
  });
}
function toast(text, error = false) {
  $("#message")?.remove();
  const msg = document.createElement("div");
  msg.id = "message";
  msg.textContent = text;
  msg.setAttribute("role", error ? "alert" : "status");
  $("#swiss").append(msg);
  clearTimeout(timer);
  const duration = error ? 7500 : 4000;
  if (matchMedia("(prefers-reduced-motion: no-preference)").matches) {
    msg.animate([
      { opacity: 0 },
      { opacity: 1, offset: 120 / duration },
      { opacity: 1, translate: "0 0", offset: 1 - 200 / duration, easing: "ease-in" },
      { opacity: 0, translate: "0 8px" }
    ], { duration, fill: "forwards" });
  }
  timer = setTimeout(() => msg.remove(), duration);
}
const errors = {
  empty: "The first field is empty.",
  conflict: "This note changed. Reload it before saving.",
  invalidDeck: "Choose a regular deck.",
  "Missing deck": "Deck not found.",
  cloze: "Check the cloze fields.",
  busy: "Wait for sync to finish"
};
window.addEventListener("unhandledrejection", e => toast(t(errors[e.reason.message] ?? e.reason.message)));
function dropdown(key, value, choices) {
  const label = s => (key === "model" ? esc(s) : t(s));
  return `<div class="dropdown"><button class="range${key === "size" ? " miniLink" : ""}" data-drop="${key}" aria-expanded="false"><span>${label(
    choices.find(([id]) => id === value)?.[1]
  )}</span>${ic("right")}</button>
 <div class="dropmenu" popover="manual" hidden>${choices
   .map(
     ([id, text]) =>
       `<button data-choice="${id}" class="${id === value ? "selected" : ""}">${label(text)}</button>`
   )
   .join("")}</div></div>`;
}
function positionMenu(menu) {
  const box = menu.previousElementSibling.getBoundingClientRect();
  const gap = 8;
  const zoom = menu.currentCSSZoom || 1;
  const width = (innerWidth - 2 * gap) / zoom;
  menu.style.minWidth = Math.min(width, Math.max(box.width / zoom, menu.closest(".browseFooter") ? 124 : 165)) + "px";
  menu.style.maxWidth = Math.min(width, 400) + "px";
  menu.style.maxHeight = "";
  const above = box.top - 2 * gap;
  const below = innerHeight - box.bottom - 2 * gap;
  const up = menu.getBoundingClientRect().height > below && above > below;
  const room = up ? above : below;
  if (room >= 40) menu.style.maxHeight = Math.min(290, room / zoom) + "px";
  const rect = menu.getBoundingClientRect();
  const left = menu.closest(".editor, .sortbar") ? box.left : box.right - rect.width;
  const top = up ? box.top - gap - rect.height : box.bottom + gap;
  menu.style.left = Math.max(gap, Math.min(left, innerWidth - rect.width - gap)) / zoom + "px";
  menu.style.top = Math.max(gap, Math.min(top, innerHeight - rect.height - gap)) / zoom + "px";
}
function repositionMenu() {
  const menu = $(".dropmenu:not([hidden])");
  if (menu) positionMenu(menu);
}
window.addEventListener("resize", repositionMenu);
document.addEventListener("scroll", event => {
  if (!event.target.closest?.(".dropmenu")) repositionMenu();
}, true);
function closeMenus() {
  document.querySelectorAll(".dropmenu").forEach(el => {
    el.hidePopover();
    el.hidden = true;
    el.previousElementSibling.setAttribute("aria-expanded", "false");
  });
}
function infoButton(text) {
  const hint = esc(t(text));
  return `<button type="button" class="infoButton" aria-label="${hint}" data-info="${hint}">ⓘ</button>`;
}
let toolsExpanded = false, copyTimer;
function promptLabel(copied) {
  return copied ? ic("check") + t("Copied") : ic("copy") + t("Copy setup prompt");
}
function mcpSettings() {
  const {enabled, tools} = prefs.mcp;
  const count = read => tools.filter(tool => tool.enabled && tool.read === read).length;
  return `<div class="mcpSettings">
    <label class="prefToggle"><span>${t("MCP server")}</span>
      <input type="checkbox" role="switch" data-mcp="server" ${prefs.browser ? "disabled" : ""} ${enabled ? "checked" : ""}></label>
    <div class="mcpSetup"><span>${prefs.browser ? "Tool preferences are saved in this browser. Start the server in Anki Desktop." : t("Connect a local AI client to this profile while Anki is open.")}<code>${esc(prefs.mcp.url)}</code></span>
      <button data-copy-mcp aria-live="polite">${promptLabel(false)}</button></div>
    <button class="mcpSummary" data-mcp-expand aria-expanded="${toolsExpanded}" aria-controls="mcpTools">
      ${ic("right")} ${t("Tool permissions")}
      <span>${count(true)} ${t("Read")} · ${count(false)} ${t("Write")}</span>
    </button>
    <div id="mcpTools" ${toolsExpanded ? "" : "hidden"}>
      ${tools.map(tool => `<label class="mcpTool">
        <span><b>${tool.name}</b><small>${t(tool.description)}</small></span>
        <span class="access ${tool.read ? "" : "write"}">${t(tool.read ? "Read" : "Write")}</span>
        <input type="checkbox" role="switch" data-mcp="${tool.name}" ${tool.enabled ? "checked" : ""}>
      </label>`).join("")}
    </div>
  </div>`;
}
let pinsExpanded = false;
function pinnedSetting(label) {
  const hint = infoButton("Pin up to four decks from the ··· menu in All decks.");
  const enabled = prefs.showPinned;
  const hasPins = enabled && prefs.pins.length > 0;
  if (!hasPins) pinsExpanded = false;
  const expanded = hasPins && pinsExpanded;
  const rows = prefs.pins.map(id => {
    const name = esc(pathOf(id) || t("Missing deck"));
    const action = esc(t("Unpin")) + " · " + name;
    return `<div class="pinRow"><span>${name}</span><button data-unpin="${esc(id)}" aria-label="${action}" data-info="${action}">${ic("unpin")}</button></div>`;
  }).join("");
  return `<div class="prefToggle"><span><label for="showPinned">${t(label)}</label> ${hint}</span>
    <div class="pinActions">${hasPins ? `<button data-pin-list aria-controls="pinList" aria-expanded="${expanded}" aria-label="${t("Pinned")}">${prefs.pins.length} / 4 ${ic("down")}</button>` : ""}
    <input id="showPinned" type="checkbox" role="switch" data-toggle-pref="showPinned" ${enabled ? "checked" : ""}></div></div>
    ${hasPins ? `<div id="pinList" ${expanded ? "" : "inert"}><div>${rows}</div></div>` : ""}`;
}
function settings() {
  const options = [
    [
      "language",
      "Language",
      [
        ["auto", "Auto"],
        ["en", "English"],
        ["it", "Italiano"],
        ["es", "Español"],
        ["fr", "Français"],
        ["pt", "Português"],
        ["de", "Deutsch"],
        ["hu", "Magyar"],
        ["pl", "Polski"]
      ]
    ],
    [
      "theme",
      "Theme",
      [
        ["system", "System"],
        ["dark", "Dark"],
        ["light", "Light"]
      ]
    ],
    ["accent", "Main color", Object.keys(palettes).map(key => [key, key[0].toUpperCase() + key.slice(1)])],
    [
      "icon",
      "App icon",
      [
        ["default", "Default Anki icon"],
        ["match", "Match theme"],
        ["light", "Light"],
        ["dark", "Dark"]
      ]
    ],
    [
      "showRemaining",
      "Show remaining cards",
      [["never", "Never"], ["hover", 'On “Show answer” hover'], ["always", "Always"]]
    ],
    [
      "autoSyncMinutes",
      "Automatic sync",
      [["never", "Never"], ["5", "5 min"], ["15", "15 min"], ["60", "60 min"]]
    ]
  ];
  const hidden = tab => category === tab ? "" : "hidden";
  const sections = options.map(
     ([k, label, options]) =>
       `<section><h3>${t(label)} ${k === "icon" ? infoButton(prefs.browser ? "Changes the study tab icon." : "The app icon changes only while Anki is open.") : ""}</h3><div class="choices">${options
         .map(
           ([v, name]) =>
             `<button data-pref="${k}" data-value="${v}" aria-pressed="${v === prefs[k]}"
               ${k === "accent" ? `style="--swatch:${palettes[v].hot[Number(prefs.dark)]}"` : ""}>${
               k === "icon" && prefs.icons[v === "match" ? (prefs.dark ? "dark" : "light") : v]
                 ? `<img src="${prefs.icons[v === "match" ? (prefs.dark ? "dark" : "light") : v]}" alt="">`
                 : ""
             }${t(name)}</button>`
         )
         .join("")}</div>
         ${prefs.browser && k === "autoSyncMinutes" ? '<p class="muted">AnkiWeb sync requires Anki Desktop. This choice is saved locally.</p>' : ""}</section>`
   );
  return `<div ${hidden("General")}>${sections.slice(0, 4).join("")}</div>
 <div ${hidden("Study")}>
 ${sections.slice(4).join("")}
 ${[
   ["showXP", "Show XP and daily challenges"],
   ["showFacts", "Show fun facts"],
   ["showDeckOverview", "Show deck overview before studying"],
   ["showPinned", "Show pinned decks"],
   ["showRecents", "Show recent decks"],
   ["hideStudyNav", "Hide navigation bar while studying"]
 ].map(([key, label]) => key === "showPinned" ?
   pinnedSetting(label) :
   `<label class="prefToggle"><span>${t(label)}</span><input type="checkbox" role="switch" data-toggle-pref="${key}" ${prefs[key] ? "checked" : ""}></label>`
 ).join("")}
 <div class="prefToggle"><span><label for="passFail">${t("Pass or fail")}</label>
   ${infoButton("Each flashcard has only two answers. Fail counts as Again and Pass counts as Good.")}</span>
   <input id="passFail" type="checkbox" role="switch" data-toggle-pref="passFail" ${prefs.passFail ? "checked" : ""}></div>
 ${petSettings()}
 ${lookupSettings()}
 </div><div ${hidden("MCP server")}>${mcpSettings()}</div>
 <div ${hidden("Shortcuts")}>${category === "Shortcuts" ? keySettings() : ""}</div>
 <div ${hidden("General")}>
 <button class="github" data-native="github" ${prefs.github ? "" : "disabled"}>${ic("star")} ${t("Star on GitHub")} ${ic("up")}</button></div>`;
}
function render(preserve = false, prepared = null) {
  hideDay();
  if (!data) return;
  if (prefs.browser && $(".webReview")) return;
  const y = preserve ? $(".screen")?.scrollTop : 0;
  const html = prepared || { Decks: home, Deck: deckPage, Stats: details, Browse: browserPage, Add: addPage }[
    screen
  ]();
  $(".startup")?.remove();
  updateNav(screen === "Deck" ? "Decks" : screen, streak, busy);
  if (!$(".screen"))
    $("#swiss").insertAdjacentHTML("beforeend", '<div class="screen"></div><dialog id="popup"></dialog>');
  if (prepared) $(".screen").replaceChildren(prepared);
  else $(".screen").innerHTML = html;
  if (screen === "Decks") renderHomeActivity();
  theme();
  $(".screen").scrollTop = y || 0;
  companion.layout();
  if (screen === "Browse" && !prepared) {
    drawResults();
    drawEditor();
  }
  if (screen === "Decks") renderFact();
  if (screen === "Add") initFields();
  if (screen in historyEnd)
    $(".heat")?.scrollTo(historyEnd[screen] < 0 ? 0 : 1e6, 0);
}
let navigation = 0;
let browseCache;
function prepareBrowse() {
  const key = JSON.stringify(filters);
  if (!browseCache || browseCache.key !== key) {
    const entry = browseCache = { key };
    entry.pending = rpc("browse", { ...filters, initial: true })
      .then(page => preparePreviews(page, entry))
      .then(page => {
        if (entry === browseCache && screen !== "Browse") {
          entry.node = prepareBrowserPage(page);
          entry.lang = prefs.lang;
        }
        return page;
      });
    entry.pending.catch(() => { if (entry === browseCache) browseCache = null; });
  }
  return browseCache.pending;
}
// Wait for an idle dashboard before starting speculative collection queries.
// Anki serializes them with deck selection, grading and other user actions.
let warmTimer;
function warmDashboard() {
  clearTimeout(warmTimer);
  warmTimer = null;
  if (!data || busy || starting || screen !== "Decks" || $("#swiss").classList.contains("nativeStudy")) return;
  const timer = warmTimer = setTimeout(async () => {
    const ready = () => timer === warmTimer && !busy && !starting && screen === "Decks" && !$("#swiss").classList.contains("nativeStudy");
    if (!ready()) return;
    if (!filters.checks.length) await prepareBrowse().catch(() => null);
    if (ready()) prepareStats();
  }, 400);
}
const backStack = [];
function rememberPage() {
  backStack.push({screen, deck: screen === "Deck" ? overview.id : null});
  if (backStack.length > 50) backStack.shift();
}
function goBack() {
  if ($("#popup")?.open) return $("#popup").close();
  if ($("#preferences")?.open) return closeSettings();
  if (screen === "Browse" && narrowBrowse.matches && mobilePanel !== "list") {
    if (canLeave()) showPanel("list");
    return;
  }
  if (!canLeave()) return;
  const previous = backStack.pop();
  if (previous?.deck && decks.has(previous.deck)) return openDeck(previous.deck, false, true);
  return navigate(previous?.deck ? "Decks" : previous?.screen || "Decks", true);
}
async function navigate(name, returning = false) {
  if (name === "Sync") return rpc("sync");
  if (!data) return;
  if (name === "Settings") return openSettings();
  if (name === "Find") return findDeck();
  $("#preferences")?.close();
  const ticket = ++navigation;
  if (name === "Decks" && screen === name) return;
  if (name === "Browse" && screen === name) {
    if (narrowBrowse.matches && canLeave()) {
      showPanel("list");
      search(false);
    }
    return;
  }
  if (name === "Add" && name === screen) return;
  if (!canLeave()) return;
  editToken++;
  invalidateSearch();
  clearTimeout(searchTimer);
  let initial;
  if (name === "Browse") {
    if (filters.checks.includes("inconsistencies")) browseCache = null;
    initial = await prepareBrowse();
    if (ticket !== navigation || dirty || saving) return;
  }
  if (name === "Stats") {
    if (screen === "Deck") {
      scope = overview.id;
      historyEnd.Stats = 0;
    }
    if (busy && statsCache?.deck !== scope) return toast(t("Syncing…"));
    const out = await prepareStats();
    if (ticket !== navigation || dirty || saving) return;
    prediction = out.forecast;
    charts = out.charts;
    statsHistory = out.history || data.history;
  }
  if (name === "Decks" && screen !== name) currentFact = null;
  if (!returning && screen !== name) rememberPage();
  screen = name;
  edit = null;
  result = null;
  if (name === "Add") edit = blank();

  if (initial) {
    mobilePanel = "list";
    result = initial;
    filters.page = result.page;
    edit = selectAll && result.total > 1 ? null : structuredClone(result.initial);
  }
  const prepared = initial && browseCache?.lang === prefs.lang ? browseCache.node : null;
  if (prepared) browseCache.node = null;
  render(false, prepared);
  if (name === "Decks") warmDashboard();
}
function finderData() {
  const preferred = [...(prefs.showPinned ? prefs.pins : []), ...(prefs.showRecents ? data.recent : [])];
  const items = [...new Set([...preferred, ...decks.keys()])].filter(id => decks.has(id))
    .map(id => ({id, name: decks.get(id).name}));
  const style = getComputedStyle($("#swiss"));
  const colors = Object.fromEntries(["fg", "sub", "cardbg", "rule", "line", "red", "tint"].map(name =>
    [name, style.getPropertyValue("--" + name)]));
  return {items, colors, label: t("Find a deck"), empty: t("No decks found"), search: ic("search")};
}
function chooseDeck(id) {
  if (!decks.has(id)) return toast(t("Deck not found."), true);
  if (!canLeave()) return;
  editToken++;
  invalidateSearch();
  clearTimeout(searchTimer);
  edit = null;
  return prefs.showDeckOverview ? openDeck(id) : study(id);
}
function findDeck(beforeSelect) {
  if ($("#ba-finder") || $("#popup")?.open || $("#preferences")?.open || recording) return;
  closeMenus();
  hideDay();
  showFinder(finderData(), id => {
    if (!id) return;
    beforeSelect?.();
    chooseDeck(id);
  });
}
let starting = false;
async function study(id) {
  if (starting) return;
  if (id === "auto") {
    const available = d => d.counts.some(Boolean);
    const d = roots.find(available);
    if (!d) return toast(t("No cards due"));
    id = d.id;
  }
  clearTimeout(warmTimer);
  warmTimer = null;
  starting = true;
  try {
    await rpc("study", { id, petPose: companion.pose() });
  } finally {
    starting = false;
  }
}
document.addEventListener("change", e => {
  if (e.target.dataset.mcp) {
    rpc("mcp", {name: e.target.dataset.mcp, value: e.target.checked});
    return;
  }
  const key = e.target.dataset.togglePref;
  if (key === "petSounds" && e.target.checked) petAudio.unlock();
  if (key === "showPet" && e.target.checked) expandedProviders.add(key);
  if (key === "showPinned" && !e.target.checked) pinsExpanded = false;
  if (key) rpc("pref", { name: key, value: e.target.checked });
});
async function click(e) {
  const el = e.target.closest("button"),
    d = el?.dataset;
  if (!e.target.closest(".dropdown")) closeMenus();
  if (!el) {
    if (e.target === $("#preferences")) closeSettings();
    else if (e.target === $("#popup")) $("#popup").close();
    else
      e.target
        .closest("[data-row]")
        ?.querySelector(".name")
        .click();
    return;
  }
  if ("closeSettings" in d) return closeSettings();
  if ("checkShortcuts" in d) return checkShortcuts();
  if (d.category) {
    category = d.category;
    return drawSettings(true);
  }
  if (d.record) return listen(el);
  if (d.removeKey) return saveKeys(d.removeKey, null);
  if (d.providers) {
    const open = !expandedProviders.has(d.providers);
    if (open) expandedProviders.add(d.providers);
    else expandedProviders.delete(d.providers);
    el.setAttribute("aria-expanded", String(open));
    document.getElementById(el.getAttribute("aria-controls")).inert = !open;
    return;
  }
  if ("pinList" in d) {
    pinsExpanded = !pinsExpanded;
    el.setAttribute("aria-expanded", String(pinsExpanded));
    $("#pinList").inert = !pinsExpanded;
    return;
  }
  if (d.pin || d.unpin) {
    closeMenus();
    return rpc(d.pin ? "pin" : "unpin", { id: d.pin || d.unpin });
  }
  if ("challenges" in d) return showChallenges();
  if ("xp" in d) return showXP();
  if ("copyMcp" in d) {
    await rpc("copyMCP");
    clearTimeout(copyTimer);
    el.style.minWidth = el.offsetWidth + "px";
    el.innerHTML = promptLabel(true);
    copyTimer = setTimeout(() => {
      el.innerHTML = promptLabel(false);
      el.style.minWidth = "";
    }, 2000);
    return;
  }
  if ("mcpExpand" in d) {
    toolsExpanded = !toolsExpanded;
    el.setAttribute("aria-expanded", toolsExpanded);
    $("#mcpTools").hidden = !toolsExpanded;
    return;
  }
  if ("nextFact" in d) return nextFact();
  if ("forecast" in d) {
    forecastTime = d.forecast === "1";
    hideDay();
    $(".forecast").outerHTML = forecastCard();
    $(`[data-forecast="${d.forecast}"]`).focus({preventScroll: true});
    return;
  }
  if (d.history) return moveHistory(Number(d.history));
  if (d.view) return navigate(d.view);
  if ("createDeck" in d) return newDeckDialog();
  if (d.native)
    return rpc("native", {
      name: d.native,
      card: edit?.id,
      search: result?.search,
      selectAll: selectAll && !!result?.total
    });
  if (d.extra) return rpc("pref", { name: "also"+d.extra, value: !prefs["also"+d.extra] });
  if (d.pref) return rpc("pref", { name: d.pref, value: d.value });
  if (d.start) return study(d.start);
  if (d.opts) return rpc("native", { name: "options", deck: d.opts });
  if (d.expand) return toggleTree(el);
  if (d.picker) return pickDeck(d.picker);
  if ("dismiss" in d) return $("#popup").close();
  if ("deck" in d) {
    if (el.closest("dialog")) {
      $("#popup").close();
      if (modalKind === "binding") return addDeckBinding(d.deck);
      if (modalKind === "scope") {
        historyEnd.Stats = 0;
        scope = d.deck;
        return getStats();
      } else {
        if (edit.id && edit.deck !== d.deck) dirty = true;
        edit.deck = d.deck;
        const btn = $('[data-picker="edit"]');
        btn.dataset.deckTip = pathOf(d.deck);
        btn.querySelector("span").textContent = btn.dataset.deckTip;
      }
    } else if (el.closest("aside")) {
      changeFilter({ deck: d.deck, page: 0 });
    } else if (prefs.showDeckOverview) return openDeck(d.deck);
    else return study(d.deck);
    return;
  }
  if (d.drop) {
    const menu = el.nextElementSibling,
      show = menu.hidden;
    closeMenus();
    if (show) {
      el.setAttribute("aria-expanded", "true");
      menu.hidden = false;
      menu.showPopover();
      positionMenu(menu);
      menu.querySelector(".selected, [data-pin], [data-unpin]")?.focus({ preventScroll: true });
    }
    return;
  }
  if ("choice" in d) {
    const key = el.closest(".dropdown").firstElementChild.dataset.drop;
    closeMenus();
    if (key === "size") return changeFilter({ size: Number(d.choice), page: 0 });
    if (key === "period") {
      historyEnd.Stats = 0;
      period = +d.choice;
      render(true);
    }
    if (key === "model" && edit.model !== d.choice && canLeave()) {
      edit = blank(d.choice, edit.deck);
      render();
    }

    return;
  }
  if ("toggle" in d) {
    if (narrowBrowse.matches) return showPanel(mobilePanel === "filters" ? "list" : "filters");
    collapsed = !collapsed;
    const browser = $(".browser");
    browser.classList.add("sliding");
    browser.dataset.sidebar = collapsed ? "collapsed" : "expanded";
    browser.querySelector("aside").inert = collapsed;
    clearTimeout(browser.slideTimer);
    browser.slideTimer = setTimeout(() => browser.classList.remove("sliding"), 230);
    el.setAttribute("aria-expanded", !collapsed);
  }
  if ("back" in d) {
    if (canLeave()) {
      showPanel("list");
      search(false);
    }
    return;
  }
  if ("mode" in d) return switchField(el);
  if ("check" in d) {
    const checks = new Set(filters.checks);
    if (!checks.delete(d.check)) checks.add(d.check);
    return changeFilter({ checks: [...checks], page: 0 });
  }
  if ("state" in d) changeFilter({ state: d.state, page: 0 });
  if (d.order) changeFilter({ sort: d.order, desc: d.order === filters.sort && !filters.desc, page: 0 });
  if (d.page) changeFilter({ page: filters.page + Number(d.page) });
  if (d.card) return openCard(d.card, true);
  if ("reload" in d) openCard(edit.id);
  if (d.format) {
    el.closest(".field")
      .querySelector("[contenteditable]")
      .focus();
    document.execCommand(d.format);
  }
  if ("save" in d) saveNote();
}
document.addEventListener("click", click);
document.addEventListener("input", e => {
  if (e.target.id === "lookup") drawPicker();
  if (e.target.matches(".search input")) {
    query = e.target.value;
    $(".rows").innerHTML = treeRows("home", opened, query);
  }
});
document.addEventListener("keydown", e => {
  if (recording) return captureKey(e);
  const menu = $(".dropmenu:not([hidden])");
  const key = chord(e);
  const editing = e.target.closest("input,textarea,select,[contenteditable=true]");
  const shortcut = !e.isComposing && !e.defaultPrevented && (e.metaKey || e.ctrlKey || !editing);
  if (shortcut && prefs.keys.back.includes(key)) {
    e.preventDefault();
    if (!e.repeat) menu ? closeMenus() : goBack();
    return;
  }
  if (shortcut && prefs.keys.sync.includes(key) &&
      !(["Space", "Enter"].includes(key) && e.target.closest("button"))) {
    e.preventDefault();
    if (!e.repeat) navigate("Sync");
    return;
  }
  if (menu || $("#popup")?.open) {
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopImmediatePropagation();
      if (menu) {
        menu.previousElementSibling.focus();
        closeMenus();
      } else $("#popup").close();
    }
    if (e.key === "Enter" && e.target.id === "lookup") $(".options .name:not([data-deck='']):not(:disabled)")?.click();
    if (["ArrowDown", "ArrowUp"].includes(e.key) && !e.target.closest(".challengeList")) {
      e.preventDefault();
      const items = [
        ...document.querySelectorAll(
          menu ? ".dropmenu:not([hidden]) button" : ".options button:not(.twisty):not(:disabled)"
        )
      ];
      items[
        (items.indexOf(e.target) + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length
      ]?.focus();
    }
    return;
  }
  if ($("#preferences")?.open || e.isComposing || e.defaultPrevented) return;
  if (shortcut && prefs.keys.find.includes(key)) {
    e.preventDefault();
    if (!e.repeat) navigate("Find");
    return;
  }
  if (!editing) {
    if (screen === "Decks" && prefs.keys.home.includes("Tab+Enter") &&
        key === "Tab" && e.target === document.body && !Object.values(prefs.keys).some(keys => keys.includes("Tab"))) {
      e.preventDefault();
      if (!e.repeat) $('.home [data-start="auto"]')?.focus();
      return;
    }
    const action = Object.keys(prefs.keys).find(name =>
      (name.startsWith("deck:") ||
       (name === "deck" && screen === "Deck") || (name === "home" && screen === "Decks")) &&
      prefs.keys[name].includes(key));
    if (action && !(["Space","Enter"].includes(key) && e.target.closest("button:not([data-start])"))) {
      e.preventDefault();
      if (e.repeat) return;
      if (action === "deck") return study(overview.id);
      if (action === "home") return study("auto");
      if (action.startsWith("deck:")) {
        const id = action.slice(5);
        if (!decks.has(id)) return toast(t("Deck not found."), true);
        if (canLeave()) return study(id);
        return;
      }
    }
  }
  if ((e.ctrlKey || e.metaKey) && e.key === "Enter" && edit) {
    e.preventDefault();
    saveNote();
    return;
  }
  if (
    e.target.matches("input,textarea,select,[contenteditable=true]") ||
    e.metaKey ||
    e.altKey ||
    e.ctrlKey ||
    e.repeat
  )
    return;
  if (e.key === "Escape" && screen === "Browse" && narrowBrowse.matches && mobilePanel !== "list") {
    if (canLeave()) {
      showPanel("list");
      search(false);
    }
    return;
  }
  const target = { d: "Decks", a: "Add", b: "Browse", t: "Stats", Escape: "Decks" }[e.key];
  if (target) navigate(target);
});
const companion = studyPet(false, {startup:true});
window.BA = {
  finderData,
  petSound: petAudio.play,
  petPose: companion.pose,
  petScene: () => companion.previewState(false),
  restorePet: companion.restore,
  studyDeck(id) {
    if (decks.has(id)) study(id);
    else toast(t("Deck not found."), true);
  },
  reviewStarted() {
    if (!prefs.browser) {
      $("#swiss").classList.add("nativeStudy");
      companion.suspend();
    }
    backStack.length = 0;
    if (screen !== "Decks") navigate("Decks", true);
  },
  present(scene) {
    // Reveal the prepared page and the current pet in the same browser paint.
    if (!$("#swiss").classList.contains("nativeStudy")) return;
    $("#swiss").classList.remove("nativeStudy");
    companion.resumeScene(scene || {});
  },
  mcpUsage(counts) {
    prefs.mcp.counts = counts;
    const plot = $(".mcpUsage");
    if (plot) plot.outerHTML = mcpUsage();
  },
  invalidateBrowse() { browseCache = statsCache = null; },
  resolve({ id, value, error }) {
    const p = waiting.get(id);
    waiting.delete(id);
    if (error) p?.reject(Error(error));
    else p?.resolve(value);
  },
  update(snapshot) {
    const { revision, ...dashboard } = snapshot;
    const signature = JSON.stringify(dashboard);
    const sameDashboard = signature === dashboardSignature;
    const sameRevision = revision === data?.revision;
    data = snapshot;
    dashboardSignature = signature;
    if (!sameRevision || !sameDashboard) browseCache = statsCache = null;
    warmDashboard();
    if (!sameRevision || !sameDashboard) loadFact();
    if (sameDashboard && (sameRevision || !["Browse", "Stats", "Deck"].includes(screen))) return;
    indexTree();
    streak = streaks(series(data.history, 0))[0];
    if (!decks.has(filters.deck)) filters.deck = "";
    if (!decks.has(scope)) scope = "";
    if (sameDashboard && screen === "Browse") return search(false, true);

    if (screen === "Deck") {
      if (!decks.has(overview.id)) return navigate("Decks");
      if (!busy) return openDeck(overview.id, true);
    }
    if (screen === "Stats") return getStats();
    if (!dirty && !saving && !$("#popup")?.open) {
      render(true);
      if (screen === "Browse") search(false);
    }
  },
  settings(p) {
    const soundEnabled = p.petSounds && !prefs.petSounds;
    const previous = prefs.keyChanges?.length || 0;
    const changed = category === "Study" && $("#preferences")?.open && p.keyChanges?.length > previous;
    if (changed) shortcutNotice = p.keyChanges;
    const reload = prefs.lang !== p.lang || prefs.showFacts !== p.showFacts;
    prefs = p;
    if (!p.petSounds || !p.showPet) petAudio.stop();
    else if (soundEnabled) petAudio.play([p.pet,"pat"]);
    companion.refresh();
    if (reload) {
      facts = prefs.facts || [];
      currentFact = null;
      loadFact();
    }
    theme();
    if ($("#preferences")?.open) {
      if ($("#preferences").dataset.reviewToken) overlayChanged = true;
      drawSettings();
      if (changed) $(".shortcutNotice")?.scrollIntoView({block:"nearest", container:"nearest"});
    } else if (!dirty && !saving) render(true);
  },
  navigate: name => navigate(name),
  endOverlay() {
    if (!$("#swiss").classList.contains("nativeStudy")) return;
    $("#preferences")?.close();
    companion.endPreview();
    if (overlayChanged && !dirty && !saving) render(true);
    overlayChanged = false;
  },
  async prepare({ target, token, petPreview }) {
    try {
      if (target === "Settings") {
        $("#swiss").classList.add("nativeStudy");
        category = "Study";
        openSettings({token, petPreview});
      } else if (target.startsWith("overview:")) await chooseDeck(target.slice(9));
      else await navigate(target.startsWith("deck:") ? "Decks" : target);
    } finally {
      if (screen === target || target === "Settings" || target.startsWith("overview:") || target.startsWith("deck:")) {
        void $(".screen").offsetHeight;
        await document.fonts.ready;
        // The native host already waits for the final paint after presentation.
        pycmd("better-page:" + token);
      }
    }
  },
  toast,
  message: key => toast(t(key)),
  translate: t,
  syncError(reason) {
    toast(t("Sync failed") + " · " + reason, true);
  },
  syncPending(pending) {
    prefs.syncPending = pending;
    showSync(busy);
  },
  sync(active) {
    busy = active;
    showSync(active);
    if (!active && data) {
      loadFact();
      if (screen === "Stats") getStats();
      else warmDashboard();
    }
  }
};
theme();
$("#swiss").insertAdjacentHTML("afterbegin",
  `<div class="startup"><img alt="" src="${prefs.icons[prefs.dark ? "dark" : "light"]}">Anki</div>`
);
