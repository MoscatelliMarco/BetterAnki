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
  if (!initialized) {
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
  const recent = data.recent.map(id => decks.get(id)).filter(Boolean);
  if (!prefs.showRecents || !recent.length) return "";
  return `<section class="recent"><h3>${ic("clock")}${t("Recent")}</h3><div class="items">${recent
    .map(
      d =>
        `<button class="go" data-start="${d.id}" title="${esc(pathOf(d.id))}">${geometric(d.art)}<span>${esc(
          leaf(d.id)
        )}</span><b>${fmt(d.counts[0])} ${t("due")}</b>${ic("up")}</button>`
    )
    .join("")}</div></section>`;
}
function treeRows(kind, expanded, filter = "", selected = "") {
  const term = filter.trim().toLowerCase(),
    visible = new Set();
  if (term)
    for (const d of decks.values()) {
      if (d.name.toLowerCase().includes(term)) for (let j = d; j; j = j.parent) visible.add(j.id);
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
    )}">${arrow}<button class="name" title="${esc(pathOf(id))}" data-deck="${id}" ${
      d.filtered && kind === "edit" ? "disabled" : ""
    }>${esc(leaf(id))}</button></div>`;
    const counts = main
      ? `<span class="total">${fmt(d.size)}</span>${d.counts
          .map((x, k) => `<span class="${!x ? "zero" : k ? "" : "due"}">${fmt(x)}</span>`)
          .join("")}<button class="gear" title="${t("Deck options")}" data-opts="${id}">···</button>`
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
  return `<div class="page home">${today() + shortcuts()}<section class="decktable"><div class="head"><h2>${t(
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
 <section class="bottomStats">${activity(series(data.history, homePeriod, historyEnd.Decks))}</section></div>`;
}
function picker(kind, id) {
  return `<button class="pick" data-picker="${kind}" title="${esc(pathOf(id))}">${ic("stack")}<span>${esc(
    id ? (kind === "scope" ? leaf(id) : pathOf(id)) : t("All decks")
  )}</span>${ic("right")}</button>`;
}
let modalKind, modalOpen, modalSelected;
function pickDeck(kind) {
  modalKind = kind;
  modalSelected = kind === "scope" ? scope : edit.deck;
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
  $(".options .chosen")?.scrollIntoView({ block: "nearest" });
}
function drawPicker() {
  const q = $("#lookup").value;
  $(".options").innerHTML =
    (modalKind === "scope" && !q ? `<button class="all" data-deck="">${t("All decks")}</button>` : "") +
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
  else $(".rows").innerHTML = treeRows("home", opened);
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
