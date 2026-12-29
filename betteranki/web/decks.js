let decks,
  roots,
  query = "",
  opened = new Set(),
  initialized = false;
const pathOf = id => decks.get(id)?.name.replaceAll("::", " › ") ?? "";
const leaf = id =>
  decks
    .get(id)
    ?.name.split("::")
    .at(-1) ?? "";
function indexTree() {
  decks = new Map(data.tree.map(d => [d.id, { ...d, children: [] }]));
  const paths = new Map([...decks.values()].map(d => [d.name, d]));
  roots = [];
  for (const d of decks.values()) {
    d.parent = paths.get(
      d.name
        .split("::")
        .slice(0, -1)
        .join("::")
    );
    (d.parent?.children ?? roots).push(d);
  }
  if (!prefs.browser) {
    opened = new Set(data.tree.filter(d => !d.collapsed).map(d => d.id));
  } else if (!initialized) {
    opened = new Set(roots.map(d => d.id));
    initialized = true;
  }
}
function today() {
  const total = [0, 1, 2].map(n => roots.reduce((a, d) => a + d.counts[n], 0));
  return `<section class="today"><div><h1>${t("Today")}</h1><small>${dateText(0, {
    weekday: "long",
    day: "numeric",
    month: "long"
  })}</small></div>
 <div class="counts">${total
   .map(
     (x, i) => '<div class="qnum">' + fmt(x) + "<span>" + t(["Due", "New", "Learning"][i]) + "</span></div>"
   )
   .join("")}</div>
 <button class="primary" data-start="auto">${t("Study now")} ${ic("arrow")}</button></section>`;
}
function shortcuts() {
  return (prefs.showPinned ? deckGroup(prefs.pins, "Pinned", "pin") : "") +
    (prefs.showRecents ? deckGroup(data.recent, "Recent", "clock") : "");
}
function deckGroup(ids, title, icon) {
  const recent = ids.map(id => decks.get(id)).filter(Boolean);
  if (!recent.length) return "";
  return `<section class="recent"><h3 data-icon="${icon}">${ic(icon)}<span>${t(title)}</span></h3><div class="items">${recent
    .map(
      d =>
        `<button class="go" data-deck="${d.id}" data-deck-tip="${esc(pathOf(d.id))}">${prefs.design === "still" ? "" : geometric(d.art ?? 0)}<span>${esc(
          leaf(d.id)
        )}</span><b>${dueCount(d.counts[0])}</b>${ic("up")}</button>`
    )
    .join("")}</div></section>`;
}
function deckOptions(id) {
  const button = `<button class="gear" aria-label="${t("Deck options")}"`;
  if (!prefs.browser) return `${button} aria-expanded="false" data-opts="${id}">···</button>`;
  if (!prefs.showPinned) return "";
  const pinned = prefs.pins.includes(id);
  const action = pinned ? "unpin" : "pin";
  return `<div class="dropdown">${button} data-drop="pin" aria-expanded="false">···</button>
    <div class="dropmenu" popover="manual" hidden>
      <button data-${action}="${id}">${ic(action)}${t(pinned ? "Unpin" : "Pin")}</button>
    </div></div>`;
}
function treeRows(kind, expanded, filter = "", selected = "") {
  const term = filter.trim().toLowerCase(),
    visible = new Set();
  if (term)
    for (const d of decks.values()) {
      if (d.name.toLowerCase().includes(term)) for (let j = d; j; j = j.parent) visible.add(j.id);
    }
  function highlighted(name) {
    if (!term) return esc(name);
    const lower = name.toLowerCase();
    let html = "", start = 0, index;
    while ((index = lower.indexOf(term, start)) >= 0) {
      html += esc(name.slice(start, index)) + "<mark>" + esc(name.slice(index, index + term.length)) + "</mark>";
      start = index + term.length;
    }
    return html + esc(name.slice(start));
  }
  function row(d, depth) {
    const id = d.id,
      open = term ? true : expanded.has(id),
      main = kind === "home";
    if (term && !visible.has(id)) return "";
    const arrow = d.children.length
      ? `<button class="twisty" data-expand="${id}" aria-label="${t(open ? "Collapse" : "Expand")} ${esc(
          leaf(id)
        )}" aria-expanded="${open}">${ic("right")}</button>`
      : '<span class="twisty"></span>';
    const name = `<div class="pathCell" style="--depth:${Math.min(
      7,
      depth
    )}">${arrow}<button class="name" data-deck-tip="${esc(pathOf(id))}" data-deck="${id}" ${
      d.filtered && kind === "edit" ? "disabled" : ""
    }><span>${highlighted(leaf(id))}</span></button></div>`;
    const counts = main
      ? `<span class="total">${fmt(d.size)}</span>${d.counts
          .map((x, k) => `<span class="${!x ? "zero" : k ? "" : "due"}">${fmt(x)}</span>`)
          .join("")}${deckOptions(id)}`
      : "";
    return (
      `<div class="${main ? "row " + (depth ? "child" : "parent") : "branch"} ${
        selected === id ? "chosen" : ""
      }" data-row="${id}">${name + counts}</div>` +
      (open ? d.children.map(j => row(j, depth + 1)).join("") : "")
    );
  }
  return roots.map(d => row(d, 0)).join("") || '<div class="empty">' + t("No decks found") + "</div>";
}
function home() {
  return `<div class="page home">${today() + xpPanel() + shortcuts() + factSection()}<section class="decktable"><div class="head"><h2>${t(
    "All decks"
  )}</h2><label class="search">${ic("search")}<input type="search" placeholder="${t(
    "Find a deck"
  )}" aria-label="${t("Find a deck")}" value="${esc(query)}"></label></div>
 <div class="columns">${["Deck", "Cards", "Due", "New", "Learning", ""]
   .map((name, i) => `<span class="${i === 1 ? "total" : ""}">${t(name)}</span>`)
   .join("")}</div>
 <div class="rows">${treeRows("home", opened, query)}</div></section>
 <div class="tools"><button data-create-deck>${ic("plus")}${t(
    "Create deck"
  )}</button><button data-native="import">${t("Import")}${ic("import")}</button></div>
 <section class="bottomStats"></section></div>`;
}
// Keep a single year's grid when only deck counts or recent decks change.
let homeActivity;
function renderHomeActivity() {
  const slot = $(".home > .bottomStats");
  const key = JSON.stringify([locale(), prefs.lang, historyEnd.Decks, data.history]);
  if (homeActivity?.key === key) {
    slot.replaceWith(homeActivity.node);
    return;
  }
  slot.innerHTML = activity(activityDays(data.history, homePeriod));
  homeActivity = {key, node:slot};
}
function picker(kind, id) {
  return `<button class="pick" data-picker="${kind}" data-deck-tip="${esc(pathOf(id))}">${ic("stack")}<span>${esc(
    id ? (kind === "scope" ? leaf(id) : pathOf(id)) : t("All decks")
  )}</span>${ic("right")}</button>`;
}
let modalKind, modalOpen, modalSelected;
function pickDeck(kind) {
  modalKind = kind;
  modalSelected = kind === "scope" ? scope : kind === "binding" ? "" : edit.deck;
  modalOpen = new Set();
  for (let p = decks.get(modalSelected)?.parent; p; p = p.parent) modalOpen.add(p.id);
  const dlg = $("#popup");
  dlg.innerHTML = `<div class="line"><h3>${t("Choose deck")}</h3><button data-dismiss aria-label="${t(
    "Close"
  )}">${ic("close")}</button></div>
 <label class="lookup">${ic("search")}<input type="search" id="lookup" placeholder="${t(
    "Search deck or subdeck"
  )}"></label><div class="options"></div>`;
  drawPicker();
  dlg.showModal();
  $("#lookup").focus();
  $(".options .chosen")?.scrollIntoView({ container: "nearest", block: "nearest" });
}
function drawPicker() {
  const q = $("#lookup").value;
  $(".options").innerHTML =
    (modalKind === "scope" && !q.trim()
      ? `<div class="branch${modalSelected ? "" : " chosen"}" data-row="">
          <div class="pathCell" style="--depth:0"><span class="twisty"></span>
            <button class="name" data-deck="">${t("All decks")}</button>
          </div>
        </div>`
      : "") +
    treeRows(modalKind, modalOpen, q, modalSelected);
}
function toggleTree(el) {
  const id = el.dataset.expand,
    dialog = el.closest("dialog"),
    side = el.closest("aside");
  const set = dialog ? modalOpen : side ? browseOpen : opened;
  const input = dialog ? $("#lookup") : side ? null : $(".search input");
  if (input?.value) {
    input.value = "";
    if (!dialog) query = "";
    for (let p = decks.get(id).parent; p; p = p.parent) set.add(p.id);
    set.delete(id);
  } else if (set.has(id)) set.delete(id);
  else set.add(id);
  if (dialog) drawPicker();
  else if (side) drawSidebar();
  else {
    $(".rows").innerHTML = treeRows("home", opened);
    if (!prefs.browser) {
      // Clearing a filter can also expand the ancestors of the clicked deck.
      for (let deck = decks.get(id); deck; deck = deck.parent) {
        const collapsed = !opened.has(deck.id);
        if (deck.collapsed === collapsed) continue;
        deck.collapsed = collapsed;
        const current = deck;
        rpc("collapseDeck", { id: deck.id, collapsed }).catch(error => {
          if (decks.get(current.id) === current && current.collapsed === collapsed) {
            current.collapsed = !collapsed;
            if (collapsed) opened.add(current.id);
            else opened.delete(current.id);
            if ($(".home .rows")) $(".home .rows").innerHTML = treeRows("home", opened, query);
          }
          toast(t(errors[error.message] ?? error.message), true);
        });
      }
    }
  }
}

function newDeckDialog() {
  const dlg = $("#popup");
  dlg.innerHTML = `<form class="newDeck"><h3>${t("Create deck")}</h3>
    <label class="field">${t("New deck name")}<input name="name" required value="${esc(
    decks.get(data.current)?.name || ""
  )}"></label>
    <div class="actions"><button type="button" data-dismiss>${t(
      "Cancel"
    )}</button><button class="primary">${t("Create deck")}</button></div></form>`;
  const form = dlg.firstElementChild;
  form.onsubmit = async e => {
    e.preventDefault();
    const name = form.elements.name.value.trim();
    if (!name || form.inert) return;
    form.inert = true;
    try {
      await rpc("createDeck", { name });
      dlg.close();
    } finally {
      form.inert = false;
    }
  };
  dlg.showModal();
  form.elements.name.select();
}

let facts = prefs.facts || [], currentFact, factRequest = 0;
const shownThisRound = new Set();
const recentFacts = [...prefs.factHistory];
// Marsaglia–Tsang gamma draws for Dirichlet concentrations >= 1.
function gammaWeight(alpha) {
  const d = alpha - 1 / 3;
  while (true) {
    const x = Math.sqrt(-2 * Math.log(1 - Math.random())) * Math.cos(2 * Math.PI * Math.random());
    const v = (1 + x / Math.sqrt(9 * d)) ** 3;
    if (v > 0 && Math.log(Math.random()) < x * x / 2 + d * (1 - v + Math.log(v))) return d * v;
  }
}
function selectFact() {
  const activeIds = new Set(facts.map(f => f.id));
  const recentActive = recentFacts.filter(id => activeIds.has(id));
  // Leave room for a weighted draw when the catalog is smaller than the saved history.
  const historyLimit = Math.min(50, Math.floor(facts.length / 2));
  const cutoff = Math.max(0, recentActive.length - historyLimit);
  const excluded = new Set(recentActive.slice(cutoff));
  const available = facts.filter(f => !excluded.has(f.id));
  let eligible = available.filter(f => !shownThisRound.has(f.id));
  if (!eligible.length) {
    shownThisRound.clear();
    eligible = available;
  }
  // Sampling against the sum normalizes the gamma draws into a Dirichlet vector.
  const weights = eligible.map(f => gammaWeight(f.alpha));
  let draw = Math.random() * weights.reduce((sum, weight) => sum + weight, 0);
  let index = 0;
  while (index < weights.length - 1 && draw >= weights[index]) draw -= weights[index++];
  currentFact = eligible[index];
  shownThisRound.add(currentFact.id);
  recentFacts.push(currentFact.id);
  if (recentFacts.length > 50) recentFacts.shift();
  rpc("factShown", { id: currentFact.id });
}
function factSection() {
  if (!prefs.showFacts || !facts.length) return "";
  if (!currentFact) selectFact();
  const label = esc(t("Show another fun fact"));
  return `<section class="funFact"><h3>${t("Fun fact")}</h3>
    <p aria-live="polite">${esc(currentFact.text)}</p>
    <button type="button" data-next-fact aria-label="${label}">${ic("refresh")}</button>
  </section>`;
}
function nextFact() {
  selectFact();
  renderFact();
}
function renderFact() {
  const paragraph = $(".funFact p");
  if (paragraph && currentFact) showPreview(paragraph, currentFact.preview, currentFact.text);
}
async function loadFact() {
  const request = ++factRequest;
  if (!prefs.showFacts) { facts = []; currentFact = null; return; }
  if (busy) return;
  const ranked = await rpc("fact");
  if (request !== factRequest) return;
  // Update the weights for the next draw without replacing the visible story.
  facts = ranked;
}

let overview;
async function openDeck(id, refresh = false, returning = false) {
  const ticket = refresh ? navigation : ++navigation;
  const warm = !refresh && decks.get(id)?.counts.some(Boolean);
  const result = await rpc("deckOverview", { deck: id, warm });
  if (ticket !== navigation || !decks.has(id) || (refresh && screen !== "Deck")) return;
  if (!refresh) historyEnd.Deck = 0;
  if (!refresh && !returning) rememberPage();
  if (returning) edit = null;
  overview = result;
  screen = "Deck";
  render(refresh);
}
function deckPage() {
  const { id, counts, due, passed, attempts, tough, finished, history } = overview;
  const total = counts.reduce((a, b) => a + b, 0);
  const today = due.reduce((a, b) => a + b, 0);
  const summary = t(singularCount(total) ? "{n} card · {today} today" : "{n} cards · {today} today")
    .replace("{n}", fmt(total)).replace("{today}", fmt(today));
  const captions = deckDueCaptions(counts, due);
  const colors = ["s2", "s1", "s3"]; // Share the Statistics answer-rating palette.
  const mix = ["Review", "Learning", "New"].map((label, i) =>
    `<div><span><i class="${colors[i]}"></i>${t(label)}</span><strong>${pct(counts[i], total)}</strong><small>${fmt(counts[i])}</small>
      <span class="deckDue">${captions[i]}</span></div>`
  ).join("");
  const metrics = [
    ["Retention", pct(passed, attempts), "Pass rate for intervals of at least one day. Mature starts at 21 days."],
    ["Toughest cards", fmt(tough), toughestHint],
    ["Finished today", fmt(finished), "Cards studied today with the next step scheduled for a later day."]
  ];
  return `<div class="page deckOverview">
    <section class="deckSummary">
      <button class="miniLink" data-view="Decks">${ic("left")}${t("All decks")}</button>
      <div class="deckHeading"><h1>${esc(pathOf(id))}</h1><span>${summary}</span></div>
      <div class="mixBar" aria-hidden="true">${counts.map((n, i) => `<i class="${colors[i]}" style="flex:${n}"></i>`).join("")}</div>
      <div class="deckMix">${mix}</div>
      <div class="deckMetrics">${metrics.map(([label, value, hint]) =>
        `<div><span>${t(label)} ${infoButton(hint)}</span><strong>${value}</strong></div>`
      ).join("")}</div>
    </section>
    <section class="bottomStats">${activity(activityDays(history, homePeriod))}</section>
  </div>
  <footer class="deckStudy">
    <span>${prefs.keys.deck.map(key => `<kbd>${esc(keyLabel(key))}</kbd>`).join(" / ")}</span>
    <button class="primary" data-start="${id}" aria-keyshortcuts="${esc(prefs.keys.deck.join(" ").replaceAll("Ctrl+", prefs.mac ? "Meta+" : "Control+"))}">${t("Study now")} ${ic("arrow")}</button>
  </footer>`;
}
