let filters = { deck: "", state: "", query: "", sort: "field", desc: false, page: 0 };
let browseOpen = new Set(),
  collapsed = false,
  result,
  searchTimer,
  searchToken = 0,
  editToken = 0;
let selectAll = false;
let edit,
  dirty = false,
  saving = false,
  lastField;
const modelOf = id => data.models.find(m => m.id === id);
const sortOptions = [
  ["field", "Name"],
  ["state", "State"],
  ["deck", "Deck"]
];
function blank(model = data.model, deck = data.current) {
  const m = modelOf(model) ?? data.models[0];
  if (!decks.has(deck) || decks.get(deck).filtered) deck = data.tree.find(d => !d.filtered)?.id;
  return { model: m.id, fields: m.fields.map(() => ""), deck, tags: "" };
}
function canLeave() {
  if (saving) return false;
  if (dirty && !confirm(t("Discard unsaved changes?"))) return false;
  dirty = false;
  return true;
}
const narrowBrowse = matchMedia("(max-width: 900px)");
let mobilePanel = "list";
function showPanel(panel) {
  mobilePanel = panel;
  const browser = $(".browser");
  if (!browser) return;
  browser.dataset.panel = panel;

  if (panel === "edit") $(".inspector").scrollTop = 0;
}
narrowBrowse.addEventListener("change", () =>
  showPanel(narrowBrowse.matches && dirty && edit?.id ? "edit" : "list")
);
function sidebar() {
  const states = ["", "Due", "New", "Learning", "Review", "Suspended", "Buried"];
  return `<div class="line"><h3>${t("Browse")}</h3><button data-toggle aria-label="${t("Collapse")}">${ic(
    "left"
  )}</button></div><b>${t("Card state")}</b>
 ${states
   .map(
     s =>
       `<button class="${filters.state === s ? "on" : ""}" data-state="${s}">${t(s || "All cards")}</button>`
   )
   .join("")}
 <b>${t("Decks")}</b><button class="${!filters.deck ? "on" : ""}" data-deck="">${t("All decks")}</button>
 <div class="sideTree">${treeRows("browse", browseOpen, "", filters.deck)}</div>`;
}
function drawSidebar() {
  const aside = $("aside");
  const y = aside.scrollTop;
  aside.innerHTML = sidebar();
  aside.scrollTop = y;
}
function browserPage() {
  return `<div class="browser" data-panel="${mobilePanel}" data-sidebar="${
    collapsed ? "collapsed" : "expanded"
  }"><aside>${sidebar()}</aside><section class="results">
 <div class="line"><button class="toggle" data-toggle title="${t("Filters")}" aria-label="${t(
    "Filters"
  )}">${ic("filters")}<span>${t("Filters")}</span></button>
 <input type="search" class="filterQuery" value="${esc(filters.query)}" placeholder="${t(
    "Search cards, notes or tags"
  )}" aria-label="${t("Search")}">
 <span class="numResults"></span></div>
 <div class="mobileSummary"><button data-toggle>${esc(leaf(filters.deck) || t("All decks"))} · ${t(
    filters.state || "All cards"
  )}${ic("right")}</button><span class="numResults"></span></div>
 <div class="cardLine headers">${sortOptions
   .map(
     ([v, k]) =>
       `<button data-order="${v}" class="${
         filters.sort === v ? "sorted" : ""
       }" aria-pressed="${filters.sort === v}">${t(k)} ${
         filters.sort === v ? (filters.desc ? "↓" : "↑") : ""
       }</button>`
   )
   .join("")}</div>
 <div class="cardList"></div><div class="pagination"></div>
 <button class="miniLink" data-native="browser">${t("Open Anki browser")}${ic("up")}</button>
 </section><section class="inspector"></section></div>`;
}
function drawResults() {
  if (!result) return;
  document
    .querySelectorAll(".numResults")
    .forEach(
      el => (el.textContent = fmt(result.total) + " " + t(selectAll ? "selected" : "Cards").toLowerCase())
    );
  const list = $(".cardList");
  list.innerHTML =
    result.cards
      .map(
        c =>
          `<button class="cardLine ${
            selectAll ? "included" : edit?.id === c.id ? "on" : ""
          }" aria-pressed="${selectAll || edit?.id === c.id}"  data-card="${
            c.id
          }"><span class="rich" title="${esc(c.field)}">${esc(c.field) || "—"}</span><span>${t(
            c.state
          )}</span><span title="${esc(pathOf(c.deck))}">${esc(leaf(c.deck))}</span></button>`
      )
      .join("") || `<p class="empty">${t("No matching cards")}</p>`;
  list.querySelectorAll(".rich").forEach((el, i) => {
    const card = result.cards[i];
    showPreview(el, card.preview, card.field || "—");
  });
  $(".pagination").innerHTML =
    result.total > result.size
      ? `<button data-page="-1" ${result.page ? "" : "disabled"} aria-label="${t("Previous")}">${ic(
          "left"
        )}</button>${result.page + 1} / ${Math.ceil(result.total / result.size)}<button data-page="1" ${
          (result.page + 1) * result.size >= result.total ? "disabled" : ""
        } aria-label="${t("Next")}">${ic("right")}</button>`
      : "";
}
async function search(reset = true) {
  clearTimeout(searchTimer);
  if (reset) filters.page = 0;
  const token = ++searchToken;
  try {
    const out = await rpc("browse", filters);
    if (token !== searchToken || screen !== "Browse") return;
    result = out;
    filters.page = out.page;
    drawResults();
    if (!dirty && !saving) {
      const id = out.cards.find(c => c.id === edit?.id)?.id ?? out.cards[0]?.id;
      if (id && (!selectAll || out.total === 1)) openCard(id);
      else {
        editToken++;
        edit = null;
        drawEditor();
      }
    }
  } catch (e) {
    if (token === searchToken && screen === "Browse") {
      $(".cardList").textContent = t(errors[e.message] ?? e.message);
      document.querySelectorAll(".numResults").forEach(el => (el.textContent = ""));
      $(".pagination").innerHTML = "";
      result = null;
    }
  }
}
async function openCard(id, inspect = false) {
  if (!canLeave()) return;
  const token = ++editToken;
  selectAll = false;
  edit = null;
  drawEditor();
  const card = await rpc("editor", { id });
  if (token !== editToken || screen !== "Browse") return;
  edit = card;
  document.querySelectorAll("[data-card]").forEach(row => {
    row.classList.remove("included");
    row.classList.toggle("on", row.dataset.card === id);
    row.setAttribute("aria-pressed", row.dataset.card === id);
  });
  $(".mobileSummary .numResults").textContent = $(".results .numResults").textContent =
    fmt(result.total) + " " + t("Cards").toLowerCase();
  drawEditor();
  if (inspect && narrowBrowse.matches) showPanel("edit");
}
function drawEditor() {
  if (selectAll && result?.total > 1) {
    $(".inspector").innerHTML = `<h3>${esc(pathOf(filters.deck) || t("All decks"))}</h3>
   <div class="bulk"><b>${fmt(result.total)} ${t("selected")}</b>
   <span class="muted">${t("Select a card to edit its note.")}</span>
   <button class="primary" data-native="browser">${t("Open Anki browser")}${ic("up")}</button></div>`;
    return;
  }
  $(".inspector").innerHTML =
    `<div class="editHeading"><button data-back>${ic("left")}${t("Browse")}</button><h3>${t(
      "Edit note"
    )}</h3></div>` + (edit ? editorHTML() : `<p class="muted">${t("Select a card")}</p>`);
  if (edit) initFields();
}
function editorHTML() {
  const add = !edit.id;
  const m = modelOf(edit.model);
  if (!m) return t("This note changed. Reload it before saving.");
  const deck = `<div class="field">${t("Deck")}${
    edit.filtered ? esc(pathOf(edit.deck)) : picker("edit", edit.deck)
  }</div>`;
  const tools = [
    ["bold", "<b>B</b>"],
    ["italic", "<i>I</i>"],
    ["underline", "<u>U</u>"],
    ["superscript", "x²"],
    ["subscript", "x₂"],
    ["insertUnorderedList", "• " + t("List")],
    ["removeFormat", t("Clear formatting")]
  ];
  return `<div class="editor">${
    add
      ? `<div class="double"><div class="field">${t("Note type")}${dropdown(
          "model",
          m.id,
          data.models.map(x => [x.id, x.name])
        )}</div>${deck}</div>`
      : deck
  }
 <div class="format">${tools.map(([a, l]) => `<button data-format="${a}">${l}</button>`).join("")}</div>
 ${edit.fields
   .map(
     (v, i) => `<div class="field"><label id="label${i}">${esc(m.fields[i])}</label>${fieldHTML(v, i)}</div>`
   )
   .join("")}
 <div class="field"><label for="tags">${t(
   "Tags"
 )}</label><div class="tagBox"><span class="tagList">${tagChips()}</span>
 <input id="tags" value="${esc(edit.tagDraft || "")}" placeholder="${t(
    "Separate tags with spaces"
  )}"></div></div>
 <div class="line"><button class="flagBtn" ${add ? 'data-view="Decks"' : "data-reload"}>${t(
    add ? "Close" : "Reload"
  )}</button><button class="primary" data-save>${t(add ? "Add note" : "Save changes")}${ic(
    add ? "plus" : "right"
  )}</button></div></div>`;
}
function tagChips() {
  return edit.tags
    .split(/\s+/)
    .filter(Boolean)
    .map(
      tag =>
        `<span class="tagChip">${esc(tag)}<button type="button" data-remove-tag="${esc(tag)}" aria-label="${t(
          "Remove tag"
        )} ${esc(tag)}">×</button></span>`
    )
    .join("");
}
function collectTags(input, finish = false) {
  const parts = input.value.split(/\s+/);
  const draft = finish ? "" : parts.pop();
  const tags = edit.tags.split(/\s+/).filter(Boolean);
  const seen = new Set(tags.map(tag => tag.toLowerCase()));
  for (const tag of parts) {
    if (tag && !seen.has(tag.toLowerCase())) {
      tags.push(tag);
      seen.add(tag.toLowerCase());
    }
  }
  edit.tags = tags.join(" ");
  edit.tagDraft = draft;
  if (input.value !== draft) input.value = draft;
  if (parts.length) $(".tagList").innerHTML = tagChips();
}
document.addEventListener("click", e => {
  const button = e.target.closest("[data-remove-tag]");
  if (!button) return;
  edit.tags = edit.tags
    .split(" ")
    .filter(tag => tag !== button.dataset.removeTag)
    .join(" ");
  dirty = true;
  $(".tagList").innerHTML = tagChips();
  $("#tags").focus();
});
document.addEventListener("keydown", e => {
  if (e.target.id === "tags" && !e.isComposing && e.key === "Enter" && !e.ctrlKey && !e.metaKey) {
    e.preventDefault();
    collectTags(e.target, true);
  }
});
document.addEventListener("compositionend", e => {
  if (e.target.id === "tags") collectTags(e.target);
});
function addPage() {
  return `<div class="page addpage"><div class="line"><h1>${t(
    "Add"
  )}</h1><button class="miniLink" data-native="add">${t("Native editor")}${ic(
    "up"
  )}</button></div>${editorHTML()}</div>`;
}
async function saveNote() {
  if (!edit || saving) return;
  collectTags($("#tags"), true);
  saving = true;
  $(".editor").inert = true;
  const adding = !edit.id;
  try {
    try {
      await rpc("write", edit);
    } catch (e) {
      if (e.message !== "duplicate") throw e;
      if (!confirm(t("This looks like a duplicate. Add anyway?"))) return;
      await rpc("write", { ...edit, duplicate: true });
    }
    dirty = false;
    if (adding) {
      edit = blank(edit.model, edit.deck);
      render();
      $("[data-field]")?.focus();
    } else {
      edit = await rpc("editor", { id: edit.id });
      drawEditor();
    }
    toast(t(adding ? "Note added" : "Changes saved"));
  } finally {
    saving = false;
    if ($(".editor")) $(".editor").inert = false;
  }
}
function changeFilter(changes) {
  if (!canLeave()) return;
  if ("deck" in changes) selectAll = true;
  mobilePanel = "list";
  Object.assign(filters, changes);
  result = null;
  edit = null;
  editToken++;
  render(true);
  search(false);
}
document.addEventListener("focusin", e => {
  if (e.target.isContentEditable) lastField = e.target;
});
document.addEventListener("mousedown", e => {
  if (e.target.closest("[data-format]")) e.preventDefault();
});
document.addEventListener("paste", e => {
  if (e.target.isContentEditable) {
    e.preventDefault();
    document.execCommand("insertText", false, e.clipboardData.getData("text/plain"));
  }
});
document.addEventListener("drop", e => e.preventDefault());
document.addEventListener("input", e => {
  const el = e.target;
  if (el.matches("[data-field]")) {
    if (edit.previews) delete edit.previews[+el.dataset.field];
    edit.fields[+el.dataset.field] = el.isContentEditable ? el.innerHTML : el.value;
    dirty = true;
  } else if (el.id === "tags") {
    if (e.isComposing) edit.tagDraft = el.value;
    else collectTags(el);
    dirty = true;
  } else if (el.matches(".filterQuery")) {
    filters.query = el.value;
    clearTimeout(searchTimer);
    searchToken++;
    searchTimer = setTimeout(() => search(), 190);
  }
});
