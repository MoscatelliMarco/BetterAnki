let screen = "Decks",
  data,
  busy = false,
  seq = 0,
  timer,
  streak = 0;
let dashboardSignature, overlayChanged = false, lastDashboardPage;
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
  ([...document.querySelectorAll("dialog:modal")].at(-1) || $("#swiss")).append(msg);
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
let toolsExpanded = false, copyTimer;
function mcpSettings() {
  const {enabled, tools} = prefs.mcp;
  const count = read => tools.filter(tool => tool.enabled && tool.read === read).length;
  return `<div class="mcpSettings">
    <label class="prefToggle"><span>${t("MCP server")}</span>
      <input type="checkbox" role="switch" data-mcp="server" ${prefs.browser ? "disabled" : ""} ${enabled ? "checked" : ""}></label>
    <div class="mcpSetup"><span>${prefs.browser ? t("Tool preferences are saved in this browser.") + " " + t("Start the server in Anki Desktop.") : t("Connect a local AI client to this profile while Anki is open.")}<code>${esc(prefs.mcp.url)}</code></span>
      <button data-copy-mcp aria-live="polite"><span class="copyIcons" aria-hidden="true">${ic("copy")}${ic("check")}</span><span>${t("Copy setup prompt")}</span></button></div>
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
function themeSetting() {
  const designs = [
    ["swiss", "Swiss", "Bold type and color accents",
      '<path fill="currentColor" d="M2 2h13v13H2zM2 30l13-13v13zM17 17h13v13H17z"/><circle cx="23.5" cy="8.5" r="6.5" fill="var(--hot)"/>'],
    ["still", "Still", "Minimal and monochrome",
      '<path d="M2 19h28M6 24h20M12 29h8M6 19a10 10 0 0 1 20 0" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>']
  ];
  if (!prefs.browser) {
    designs.push(["native", "Native", "Classic Anki look with BetterAnki features",
      '<path fill="var(--native-star, #3b82f6)" d="M13.64 5.90Q14.29 2.97 15.90 5.50L18.44 9.47Q19.41 10.99 21.20 10.82L25.89 10.37Q28.87 10.08 26.97 12.40L23.97 16.04Q22.83 17.43 23.54 19.08L25.42 23.40Q26.61 26.15 23.82 25.05L19.44 23.33Q17.76 22.67 16.42 23.86L12.89 26.98Q10.64 28.97 10.82 25.97L11.10 21.27Q11.21 19.47 9.66 18.56L5.61 16.17Q3.02 14.64 5.93 13.89L10.49 12.71Q12.23 12.26 12.62 10.50Z"/>']);
  }
  return `<section><h3>${t("Theme")}</h3><div class="themeChoices">${designs.map(([id, name, description, art]) =>
    `<button data-pref="design" data-value="${id}" aria-pressed="${prefs.design === id}">
      <svg viewBox="0 0 32 32" aria-hidden="true">${art}</svg>
      <span><strong>${name}</strong><small>${t(description)}</small></span>
      ${ic("check")}
    </button>`).join("")}</div></section>`;
}
function settings() {
  if (category === "Voice" && prefs.voice) return voiceSettings();
  const general = [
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
    ["design"],
    [
      "theme",
      "Color mode",
      [
        ["system", "System"],
        ["dark", "Dark"],
        ["light", "Light"]
      ]
    ],
    ["accent", "Main color", Object.keys(palettes).filter(key => key !== "still" && key !== "native").map(key => [key, key[0].toUpperCase() + key.slice(1)])],
    ["uiSize"],
    [
      "icon",
      "App icon",
      [
        ["default", "Default Anki icon"],
        ["match", "Match theme"],
        ["light", "Light"],
        ["dark", "Dark"]
      ]
    ]
  ];
  const study = [
    [
      "showRemaining",
      "Show remaining cards",
      [["never", "Never"], ["hover", 'On “Show answer” hover'], ["always", "Always"]]
    ],
    [
      "autoSyncMinutes",
      "Automatic sync",
      [["never", "Never"], ...[5, 15, 60].map(n => [String(n), durationUnit(n, "minute")])]
    ]
  ];
  const hidden = tab => category === tab ? "" : "hidden";
  const sections = groups => groups.map(([k, label, options]) => {
    if (k === "design") return themeSetting();
    if (k === "uiSize") {
      if (!prefs.uiSizes) return "";
      return `<section><h3 id="uiSizeLabel">${t("Interface size")}</h3>
        <div class="choices uiSizes" role="group" aria-labelledby="uiSizeLabel">
          ${Object.entries(prefs.uiSizes).map(([size, percent]) =>
            `<button data-pref="uiSize" data-value="${size}" aria-pressed="${size === prefs.uiSize}">
              ${size === "default" ? t("Default") : size.toUpperCase()}<small>${percent}%</small>
            </button>`).join("")}
        </div></section>`;
    }
    if (k === "accent" && (prefs.design === "still" || prefs.design === "native")) return "";
    return `<section><h3>${t(label)} ${k === "icon" ? infoButton(prefs.browser ? "Changes the study tab icon." : "The app icon changes only while Anki is open.") : ""}</h3><div class="choices">${options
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
         ${prefs.browser && k === "autoSyncMinutes" ? `<p class="muted">${t("AnkiWeb sync requires Anki Desktop. This choice is saved locally.")}</p>` : ""}</section>`;
  }).join("");
  return `<div ${hidden("General")}>${sections(general)}</div>
 <div ${hidden("Study")}>
 ${sections(study)}
 ${[
   ["showXP", "Show XP and daily challenges"],
   ["showFacts", "Show fun facts"],
   ["showDeckOverview", "Show deck overview before studying"],
   ["showPinned", "Show pinned decks"],
   ["showRecents", "Show recent decks"],
   ["showEditButton", "Show edit button on study page", "Shows the Edit button in the bottom-left corner of the study page."],
   ["showMoreButton", "Show more button on study page", "Shows the More button in the bottom-right corner of the study page."],
   ["hideStudyNav", "Hide navigation bar while studying"]
 ].map(([key, label, tip]) => key === "showPinned" ?
   pinnedSetting(label) :
   tip ?
   `<div class="prefToggle"><span><label for="${key}">${t(label)}</label> ${infoButton(tip)}</span><input id="${key}" type="checkbox" role="switch" data-toggle-pref="${key}" ${prefs[key] ? "checked" : ""}></div>` :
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
  if (prefs.design === "native") {
    $(".startup")?.remove();
    theme();
    return;
  }
  const deck = screen === "Deck" ? overview.id : null;
  const pageKey = screen + "/" + (deck || "");
  if (pageKey !== lastDashboardPage) {
    lastDashboardPage = pageKey;
    rpc("dashboardPage", {page: screen, deck});
  }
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
  if (screen === "Add") initFields($(".screen"));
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
  if ($("#studyEditor")?.open) return closeStudyEditor();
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
async function openBrowseFilter({id, tag = ""}) {
  if (!canLeave()) return;
  filters = {
    ...filters,
    checks: [],
    deck: "",
    state: "",
    today: "",
    flag: "",
    notetype: "",
    template: null,
    tag,
    query: id ? "cid:" + id : "",
    page: 0
  };
  if (tag) {
    sectionOpen("tags");
    browseSections.tags = true;
    const parts = tag.split("::");
    while (parts.length > 1) {
      parts.pop();
      tagOpen.add(parts.join("::"));
    }
    mobilePanel = "list";
  }
  selectAll = false;
  browseCache = null;
  if (screen === "Browse") {
    if (tag) {
      showPanel("list");
      drawSidebar();
    }
    $(".filterQuery").value = filters.query;
    await search(false);
  } else await navigate("Browse");
  if (screen === "Browse" && String(edit?.id) === String(id) && narrowBrowse.matches) showPanel("edit");
}
async function navigate(name, returning = false) {
  if (name === "Sync") return rpc("sync");
  if (!data) return;
  if (name === "Settings") return openSettings();
  if (name === "Find") return findDeck();
  if (name.startsWith("overview:")) return chooseDeck(name.slice(9));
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
  const tags = new Set();
  for (const tag of data.tags || []) {
    let path = "";
    for (const part of tag.split("::")) {
      path = path ? path + "::" + part : part;
      tags.add(path);
    }
  }
  for (const name of tags) items.push({id: "tag:" + name, name, kind: t("Tag")});
  const style = getComputedStyle($("#swiss"));
  const colors = Object.fromEntries(["fg", "sub", "cardbg", "rule", "line", "red", "tint"].map(name =>
    [name, style.getPropertyValue("--" + name)]));
  return {items, colors, label: t("Find a deck or tag"), empty: t("No decks or tags found"), search: ic("search")};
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
  if ($("#ba-finder") || $("#popup")?.open || $("#studyEditor")?.open || recording) return;
  closeMenus();
  hideDay();
  showFinder(finderData(), id => {
    rpc("finderOpen", {open: false});
    if (!id) return;
    const settings = $("#preferences");
    beforeSelect?.();
    if (!prefs.browser && (settings?.dataset.reviewToken || prefs.design === "native"))
      return rpc("finderSelect", {id});
    if (settings?.open) closeSettings();
    if (id.startsWith("tag:")) return openBrowseFilter({tag: id.slice(4)});
    chooseDeck(id);
  });
  rpc("finderOpen", {open: true});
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
  if (d?.tagAction) {
    const tag = el.closest(".dropmenu").tagButton.dataset.tag;
    closeMenus();
    return changeTag(tag, d.tagAction);
  }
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
  if ("closeStudyEdit" in d) return closeStudyEditor();
  if ("checkShortcuts" in d) return checkShortcuts();
  if (d.category) {
    category = d.category;
    if (category === "Voice" && voiceTab === "History") refreshVoiceHistory();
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
    if (!el.isConnected) return;
    clearTimeout(copyTimer);
    el.style.minWidth = el.offsetWidth + "px";
    el.classList.add("copied");
    el.lastElementChild.textContent = t("Copied");
    copyTimer = setTimeout(() => {
      el.classList.remove("copied");
      el.lastElementChild.textContent = t("Copy setup prompt");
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
  if (d.view) {
    if ($("#studyEditor")?.open && el.closest("#studyEditor")) {
      if (d.view === "Sync") return rpc("sync");
      if (d.view === "Settings") return openSettings();
      if (!canLeave()) return;
      const dialog = $("#studyEditor");
      dialog.inert = true;
      dirty = false;
      studyEditPrev = null;
      if (studyEditChanged) {
        browseCache = null;
        studyEditChanged = false;
      }
      return pycmd(`better-edit-nav:${dialog.dataset.editToken}:${d.view}`);
    }
    return navigate(d.view);
  }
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
  if (d.opts) {
    hideDay();
    document.querySelectorAll('.row .gear[aria-expanded="true"]').forEach(b => b.setAttribute("aria-expanded", "false"));
    el.setAttribute("aria-expanded", "true");
    const box = el.getBoundingClientRect();
    return rpc("native", { name: "options", deck: d.opts, rect: [box.left, box.top, box.right, box.bottom] });
  }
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
        const btn = editorRoot().querySelector('[data-picker="edit"]');
        btn.dataset.deckTip = pathOf(d.deck);
        btn.querySelector("span").textContent = btn.dataset.deckTip;
      }
    } else if (el.closest("aside")) {
      changeFilter({ deck: d.deck, page: 0 });
    } else if (prefs.showDeckOverview) return openDeck(d.deck);
    else return study(d.deck);
    return;
  }
  if (d.drop) return toggleMenu(el);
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
  if (d.section) return toggleSection(d.section);
  if (d.expandNt) {
    if (noteTypeOpen.has(d.expandNt)) noteTypeOpen.delete(d.expandNt);
    else noteTypeOpen.add(d.expandNt);
    return drawSidebar();
  }
  if (d.expandTag) {
    if (tagOpen.has(d.expandTag)) tagOpen.delete(d.expandTag);
    else tagOpen.add(d.expandTag);
    return drawSidebar();
  }
  if ("today" in d) return changeFilter({ today: filters.today === d.today ? "" : d.today, page: 0 });
  if ("flag" in d) return changeFilter({ flag: filters.flag === d.flag ? "" : d.flag, page: 0 });
  if ("notetype" in d) {
    const tpl = "template" in d ? Number(d.template) : null;
    const same = filters.notetype === d.notetype && filters.template === tpl;
    return changeFilter(same ? { notetype: "", template: null, page: 0 } : { notetype: d.notetype, template: tpl, page: 0 });
  }
  if ("tag" in d) return changeFilter({ tag: filters.tag === d.tag ? "" : d.tag, page: 0 });
  if ("state" in d) changeFilter({ state: d.state, page: 0 });
  if (d.order) changeFilter({ sort: d.order, desc: d.order === filters.sort && !filters.desc, page: 0 });
  if (d.page) changeFilter({ page: filters.page + Number(d.page) });
  if (d.card) return openCard(d.card, true);
  if ("reload" in d) return $("#studyEditor")?.open ? reloadStudyCard() : openCard(edit.id);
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
  if (e.target.id === "shortcutSearch") updateShortcutSearch(e.target.value);
  if (e.target.matches(".decktable .search input")) {
    query = e.target.value;
    $(".rows").innerHTML = treeRows("home", opened, query);
  }
});
document.addEventListener("keydown", e => {
  if (recording) return captureKey(e);
  if (e.target.id === "shortcutSearch" && e.key === "Escape" && !e.isComposing && e.target.value) {
    e.preventDefault();
    e.stopImmediatePropagation();
    e.target.value = "";
    updateShortcutSearch("");
    return;
  }
  const menu = $(".dropmenu:not([hidden])");
  const key = chord(e);
  const editing = e.target.closest("input,textarea,select,[contenteditable=true]");
  const shortcut = !e.isComposing && !e.defaultPrevented && (e.metaKey || e.ctrlKey || !editing);
  if (shortcut && prefs.keys.find.includes(key)) {
    e.preventDefault();
    if (!e.repeat) navigate("Find");
    return;
  }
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
        (menu.tagButton || menu.previousElementSibling).focus({preventScroll: true});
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
  if ($("#studyEditor")?.open) {
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter" && edit) {
      e.preventDefault();
      saveNote();
    }
    return;
  }
  if (shortcut && prefs.keys.togglePet?.includes(key)) {
    e.preventDefault();
    if (!e.repeat) rpc("pref", { name: "showPet", value: !prefs.showPet });
    return;
  }
  if (shortcut && prefs.keys.toggleStudyNav?.includes(key)) {
    e.preventDefault();
    if (!e.repeat) rpc("pref", { name: "hideStudyNav", value: !prefs.hideStudyNav });
    return;
  }
  if (shortcut && prefs.keys.toggleMCP?.includes(key)) {
    e.preventDefault();
    if (!e.repeat) {
      if (prefs.browser) toast(t("Start the server in Anki Desktop."));
      else rpc("toggleMCP");
    }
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
  voiceRefresh: () => refreshVoiceHistory(),
  voiceProgress: downloads => updateVoiceProgress(downloads),
  voiceInstalled: result => updateVoiceInstall(result),
  finderData,
  petSound: petAudio.play,
  petPose: companion.pose,
  petScene: () => companion.previewState(false),
  petButtons({width, height, edges} = {}) {
    if (width > 0 && height > 0 && Array.isArray(edges) && edges.every(Number.isFinite))
      companion.buttons(width, height, edges);
  },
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
    if (sameDashboard && $(".screen") && (sameRevision || !["Browse", "Stats", "Deck"].includes(screen))) return;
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
    if (!dirty && !saving && !$("#popup")?.open && !$("#studyEditor")?.open) {
      render(true);
      if (screen === "Browse") search(false);
    }
  },
  resizeInterface({uiSize, uiScale}) {
    $("#message")?.remove();
    prefs.uiSize = uiSize;
    companion.scale(uiScale);
    for (const button of document.querySelectorAll("[data-pref=uiSize]"))
      button.setAttribute("aria-pressed", String(button.dataset.value === uiSize));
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
    theme();
    companion.refresh();
    if ($("#studyEditor")?.open) syncStudyEditNav();
    if (reload) {
      facts = prefs.facts || [];
      currentFact = null;
      loadFact();
    }
    if ($("#preferences")?.open) {
      if ($("#preferences").dataset.reviewToken) overlayChanged = true;
      drawSettings();
      if (changed) $(".shortcutNotice")?.scrollIntoView({block:"nearest", container:"nearest"});
    } else if (!dirty && !saving && !$("#studyEditor")?.open) {
      if (prefs.design === "native") $(".startup")?.remove();
      else render(true);
    }
  },
  navigate: name => navigate(name),
  enterNativeSettings() {
    if ($("#preferences")?.open) {
      $("#swiss").classList.add("nativeStudy");
      companion.settings(null);
    }
  },
  leaveNativeSettings() {
    $("#swiss").classList.remove("nativeStudy");
    if (prefs.design !== "native" && !dirty && !saving) {
      render(true);
      companion.settings($("#preferences")?.open && category === "Study" ? $("#preferences") : null);
    }
  },
  endOverlay(resumePet = false) {
    const dialog = $("#preferences");
    if (!$("#swiss").classList.contains("nativeStudy") && !dialog?.dataset.reviewToken) return;
    if (dialog) {
      const hadOverlay = !!dialog.dataset.reviewToken;
      dialog.onclose = null;
      if (dialog.open) dialog.close();
      shortcutNotice = [];
      stopRecording();
      dialog.remove();
      if (!hadOverlay) rpc("settingsOpen", {open: false});
    }
    companion.endPreview();
    // Keep the dashboard transparent until present() can draw it and the
    // returning pet together. Closing settings can also return straight home.
    $("#swiss").classList.toggle("nativeStudy", !resumePet && prefs.design !== "native");
    if (overlayChanged && !dirty && !saving && prefs.design !== "native") render(true);
    if (resumePet && prefs.design !== "native") {
      companion.resumeScene({});
      companion.settings(null);
    }
    overlayChanged = false;
  },
  endStudyEdit,
  enterStudyEditPet(scene) {
    const dialog = $("#studyEditor");
    if (!dialog?.open) return;
    const editScene = scene
      ? { pose: scene.pose, departures: scene.departures, returnIn: scene.returnIn }
      : {};
    companion.previewReview(dialog, editScene, true);
  },
  async prepare({ target, token, petPreview, studying }) {
    let failed = false;
    try {
      if (target === "Settings") {
        $("#swiss").classList.add("nativeStudy");
        if (prefs.design !== "native") category = "Study";
        openSettings({token, petPreview, studying});
      } else if (target.startsWith("tag:")) {
        await openBrowseFilter({tag: target.slice(4)});
        target = "Browse";
      } else if (target.startsWith("overview:")) await chooseDeck(target.slice(9));
      else if (target.startsWith("edit:")) {
        if (studying) {
          $("#swiss").classList.add("nativeStudy");
          try {
            await openStudyEdit(target.slice(5), token);
          } catch (error) {
            failed = true;
            toast(t(errors[error.message] ?? error.message), true);
            pycmd("better-edit-resume:" + token + ":0:{}");
            return;
          }
        } else {
          await openBrowseFilter({id: target.slice(5)});
          target = "Browse";
        }
      } else {
        const leavingStudyEdit = !target.startsWith("edit:") && target !== "Settings" && $("#studyEditor")?.open;
        const editPetScene = leavingStudyEdit ? companion.previewState(false) : null;
        await navigate(target.startsWith("deck:") ? "Decks" : target);
        if (leavingStudyEdit) {
          if (target === "Add" && (!edit || edit.id)) {
            edit = blank();
            render();
          }
          $("#swiss").classList.remove("nativeStudy");
          endStudyEdit();
          companion.resumeScene(editPetScene || {});
        }
      }
    } finally {
      if (!failed && (screen === target || target === "Settings" || (target.startsWith("edit:") && studying) || target.startsWith("overview:") || target.startsWith("deck:"))) {
        if ($(".screen")) void $(".screen").offsetHeight;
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
if (!prefs.browser) {
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  const syncMotion = () => rpc("reduceMotion", {active: reduced.matches});
  reduced.addEventListener("change", syncMotion);
  if (reduced.matches) syncMotion();
}
if (prefs.design !== "native") {
  $("#swiss").insertAdjacentHTML("afterbegin",
    `<div class="startup"><img alt="" src="${prefs.icons[prefs.dark ? "dark" : "light"]}">Anki</div>`
  );
}
