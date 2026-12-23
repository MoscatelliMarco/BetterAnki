/* Minimal host bootstrap for BetterAnki Statistics inside Anki's native
   NewDeckStats dialog ("BetterAnki" tab). Reuses stats.js and xp.js verbatim. */
let screen = "Stats",
  data,
  busy = false,
  seq = 0,
  streak = 0,
  overview = { id: "" };
const waiting = new Map();
let decks = new Map(), roots = [];
const pathOf = id => decks.get(id)?.name.replaceAll("::", " › ") ?? "";
const leaf = id => decks.get(id)?.name.split("::").at(-1) ?? "";
function rpc(action, params = {}) {
  return new Promise((resolve, reject) => {
    const id = ++seq;
    waiting.set(id, { resolve, reject });
    pycmd("ba-stats:" + JSON.stringify({ id, action, params }));
  });
}
function indexTree() {
  decks = new Map((data.tree || []).map(d => [d.id, { ...d, children: [] }]));
  const paths = new Map([...decks.values()].map(d => [d.name, d]));
  roots = [];
  for (const d of decks.values()) {
    d.parent = paths.get(d.name.split("::").slice(0, -1).join("::"));
    (d.parent?.children ?? roots).push(d);
  }
}
function picker(kind, id) {
  return `<button class="pick" data-picker="${kind}" data-deck-tip="${esc(pathOf(id))}">${ic("stack")}<span>${esc(
    id ? leaf(id) : t("All decks")
  )}</span>${ic("right")}</button>`;
}
function pickDeck() {
  const dlg = $("#popup");
  let q = "";
  const draw = () => {
    const term = q.trim().toLowerCase();
    const items = [...decks.values()].filter(d => !term || d.name.toLowerCase().includes(term));
    dlg.querySelector(".options").innerHTML =
      (!term ? `<div class="branch${scope ? "" : " chosen"}"><div class="pathCell" style="--depth:0"><span class="twisty"></span><button class="name" data-deck="">${esc(t("All decks"))}</button></div></div>` : "") +
      items.map(d => `<div class="branch${scope === d.id ? " chosen" : ""}"><div class="pathCell" style="--depth:0"><span class="twisty"></span><button class="name" data-deck="${esc(d.id)}">${esc(d.name.replaceAll("::", " › "))}</button></div></div>`).join("");
  };
  dlg.innerHTML = `<div class="line"><h3>${esc(t("Choose deck"))}</h3><button data-dismiss aria-label="${esc(t("Close"))}">${ic("close")}</button></div>
    <label class="lookup">${ic("search")}<input type="search" id="lookup" placeholder="${esc(t("Search deck or subdeck"))}"></label>
    <div class="options"></div>`;
  draw();
  dlg.querySelector("#lookup").oninput = e => { q = e.target.value; draw(); };
  dlg.showModal();
  dlg.querySelector("#lookup").focus();
}
function render(preserve = false) {
  hideDay();
  if (!data) return;
  const app = $("#swiss");
  app.classList.toggle("dark", !!prefs.dark);
  app.dataset.design = "native";
  app.dataset.accent = "native";
  const y = preserve ? $(".screen")?.scrollTop : 0;
  if (!$(".screen")) app.insertAdjacentHTML("beforeend", '<div class="screen"></div><dialog id="popup"></dialog>');
  $(".screen").innerHTML = details();
  $(".screen").scrollTop = y || 0;
}
document.addEventListener("click", e => {
  const el = e.target.closest("button");
  const d = el?.dataset;
  if (!e.target.closest(".dropdown")) closeMenus();
  if (!el) {
    if (e.target === $("#popup")) $("#popup").close();
    return;
  }
  if ("dismiss" in d) return $("#popup")?.close();
  if ("challenges" in d) return showChallenges();
  if ("xp" in d) return showXP();
  if ("forecast" in d) {
    forecastTime = d.forecast === "1";
    hideDay();
    $(".forecast").outerHTML = forecastCard();
    return;
  }
  if (d.history) return moveHistory(Number(d.history));
  if (d.picker) return pickDeck();
  if ("deck" in d && el.closest("dialog")) {
    $("#popup").close();
    historyEnd.Stats = 0;
    scope = d.deck;
    statsCache = null;
    getStats();
    return;
  }
  if (d.drop) return toggleMenu(el);
  if ("choice" in d) {
    const key = el.closest(".dropdown").firstElementChild.dataset.drop;
    closeMenus();
    if (key === "period") {
      historyEnd.Stats = 0;
      period = +d.choice;
      render(true);
    }
  }
});
window.BAStats = {
  resolve({ id, value, error }) {
    const p = waiting.get(id);
    waiting.delete(id);
    if (error) p?.reject(Error(error));
    else p?.resolve(value);
  },
  mcpUsage(counts) {
    prefs.mcp.counts = counts;
    const plot = $(".mcpUsage");
    if (plot) plot.outerHTML = mcpUsage();
  },
  setScope(deckId) {
    // Anki can have an empty Default deck selected but omit it from the due tree.
    const next = decks.has(deckId) ? deckId : "";
    if (scope === next) return;
    historyEnd.Stats = 0;
    scope = next;
    statsCache = null;
    getStats();
  },
  setPrefs(next) {
    prefs = next;
    render(true);
  },
  hydrate(snapshot, initialScope) {
    data = snapshot;
    indexTree();
    scope = decks.has(initialScope) ? initialScope : "";
    statsCache = null;
    getStats();
  },
};
