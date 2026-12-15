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
  browser.querySelector("aside").inert = narrowBrowse.matches ? panel !== "filters" : collapsed;
  browser
    .querySelector(".toggle")
    .setAttribute("aria-expanded", narrowBrowse.matches ? panel === "filters" : !collapsed);

  if (panel === "edit") $(".inspector").scrollTop = 0;
}
narrowBrowse.addEventListener("change", () =>
  showPanel(narrowBrowse.matches && dirty && edit?.id ? "edit" : "list")
);
function sidebar() {
  const states = ["", "Due", "New", "Learning", "Review", "Suspended", "Buried"];
  return `<h3>${t("Browse")}</h3><b>${t("Card state")}</b>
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
function sortHeaders() {
  return sortOptions
   .map(
     ([v, k]) =>
       `<button data-order="${v}" class="${
         filters.sort === v ? "sorted" : ""
       }" aria-pressed="${filters.sort === v}">${t(k)} ${
         filters.sort === v ? ic(filters.desc ? "down" : "asc") : ""
       }</button>`
   )
   .join("");
}
function browserPage() {
  return `<div class="browser" data-panel="${mobilePanel}" data-sidebar="${
    collapsed ? "collapsed" : "expanded"
  }"><aside>${sidebar()}</aside><section class="results">
 <div class="browseSearch"><button class="toggle" data-toggle aria-label="${t("Filters")}" aria-expanded="${
    narrowBrowse.matches ? mobilePanel === "filters" : !collapsed
  }">${ic("filters")}</button>
 <input type="search" class="filterQuery" value="${esc(filters.query)}" placeholder="${t(
    "Search between {n} cards, notes or tags"
  ).replace("{n}", fmt(roots.reduce((n, d) => n + d.size, 0)))}" aria-label="${t("Search")}"></div>
 <div class="cardLine headers">${sortHeaders()}</div>
 <div class="cardList"></div>
 <div class="browseFooter"><div class="pagination"></div>
 <button class="miniLink" data-native="browser">${t("Anki browser")}${ic("up")}</button>
 </div>
 </section><div class="splitter" tabindex="0" role="separator" aria-orientation="vertical" aria-label="${t(
   "Edit note"
 )}"></div><section class="inspector"></section></div>`;
}
function drawResults() {
  if (!result) return;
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
async function search(reset = true, refresh = false) {
  clearTimeout(searchTimer);
  if (reset) filters.page = 0;
  const token = ++searchToken;
  try {
    const out = await rpc("browse", filters);
    if (token !== searchToken || screen !== "Browse") return;
    const changed = !refresh || JSON.stringify(result) !== JSON.stringify(out);
    result = out;
    filters.page = out.page;
    if (changed) drawResults();
    if (!refresh) $(".cardList").scrollTop = 0;
    $(".cardList").inert = false;
    if (!dirty && !saving) {
      const id = out.cards.find(c => c.id === edit?.id)?.id ?? out.cards[0]?.id;
      if (refresh && id && edit?.id === id) {
        const card = await rpc("editor", { id });
        if (
          token === searchToken &&
          screen === "Browse" &&
          edit?.id === id &&
          !dirty &&
          !saving &&
          card.revision !== edit.revision
        ) {
          edit = card;
          drawEditor();
        }
      } else if (id && (!selectAll || out.total === 1)) return openCard(id);
      else {
        editToken++;
        edit = null;
        drawEditor();
      }
    }
  } catch (e) {
    if (token === searchToken && screen === "Browse") {
      $(".cardList").textContent = t(errors[e.message] ?? e.message);
      $(".pagination").innerHTML = "";
      $(".cardList").inert = false;
      result = null;
      edit = null;
      drawEditor();
    }
  }
}
async function openCard(id, inspect = false) {
  if (!canLeave()) return;
  const token = ++editToken;
  selectAll = false;
  $(".inspector").inert = true;
  let card;
  try {
    card = await rpc("editor", { id });
  } catch (error) {
    if (token === editToken && screen === "Browse") drawEditor();
    throw error;
  }
  if (token !== editToken || screen !== "Browse") return;
  edit = card;
  document.querySelectorAll("[data-card]").forEach(row => {
    row.classList.remove("included");
    row.classList.toggle("on", row.dataset.card === id);
    row.setAttribute("aria-pressed", row.dataset.card === id);
  });
  drawEditor();
  if (inspect && narrowBrowse.matches) showPanel("edit");
}
function drawEditor() {
  $(".inspector").inert = false;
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
  return `<div class="editor">${
    add
      ? `<div class="double"><div class="field">${t("Note type")}${dropdown(
          "model",
          m.id,
          data.models.map(x => [x.id, x.name])
        )}</div>${deck}</div>`
      : deck
  }

 ${edit.fields
   .map(
     (v, i) => `<div class="field">${fieldHTML(v, i, m.fields[i])}</div>`
   )
   .join("")}
 <div class="field"><label for="tags">${t(
   "Tags"
 )}</label><div class="tagBox"><span class="tagList">${tagChips()}</span>
 <input id="tags" value="${esc(edit.tagDraft || "")}" placeholder="${t(
    "Separate tags with spaces"
  )}"></div></div>
 <div class="line"><button class="flagBtn" ${add ? 'data-view="Decks"' : "data-reload"}>${t(
    add ? "Close" : "Reset"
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
        `<button class="tagChip" type="button" data-remove-tag="${esc(tag)}" aria-label="${t(
          "Remove tag"
        )} ${esc(tag)}">${esc(tag)}<span aria-hidden="true">×</span></button>`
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
  if (e.target.id === "tags" && !e.isComposing && e.key === "Backspace" && !e.target.value) {
    e.preventDefault();
    if (!e.repeat) $(".tagChip:last-child")?.click();
    return;
  }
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
  editToken++;
  edit = null;
  showPanel("list");
  drawSidebar();
  $(".headers").innerHTML = sortHeaders();
  // Keep the previous results painted until their replacements arrive.
  $(".inspector").inert = true;
  $(".cardList").inert = true;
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
function resizeInspector(el, pixels) {
  const box = el.parentElement.getBoundingClientRect();
  const inspectorWidth = Math.max(280, Math.min(box.width * 0.55, pixels));
  document.documentElement.style.setProperty("--inspector", inspectorWidth + "px");
}
document.addEventListener("pointerdown", e => {
  if (!e.target.matches(".splitter") || e.button !== 0) return;
  e.preventDefault();
  e.target.setPointerCapture(e.pointerId);
});
document.addEventListener("pointermove", e => {
  if (e.target.matches(".splitter") && e.target.hasPointerCapture(e.pointerId))
    resizeInspector(e.target, e.target.parentElement.getBoundingClientRect().right - e.clientX);
});
document.addEventListener("keydown", e => {
  if (e.target.matches(".splitter") && ["ArrowRight", "ArrowLeft"].includes(e.key)) {
    e.preventDefault();
    resizeInspector(e.target, $(".inspector").offsetWidth + (e.key === "ArrowLeft" ? 16 : -16));
  }
});
