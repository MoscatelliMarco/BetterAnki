const toughestHint = "Top 5% across all decks by the share of Again ratings in each card’s last 20 scheduled reviews, using available reviews for newer cards. Ties favor more reviews. Cards without lapses are excluded.";
let filters = {
  size: 50,
  checks: [],
  deck: "",
  state: "",
  today: "",
  flag: "",
  notetype: "",
  template: null,
  tag: "",
  query: "",
  sort: "field",
  desc: false,
  page: 0
};
const defaultBrowseSections = {
  state: true,
  decks: true,
  checks: true,
  flags: false,
  today: false,
  notetypes: false,
  tags: false
};
let browseOpen = new Set(),
  noteTypeOpen = new Set(),
  tagOpen = new Set(),
  browseSections = null,
  browseMeta = { flags: [], notetypes: [], tags: [] },
  collapsed = false,
  result,
  searchTimer,
  busyCheck,
  searchToken = 0,
  editToken = 0;
let selectAll = false;
let edit,
  dirty = false,
  saving = false,
  lastField,
  studyEditPrev = null,
  studyEditChanged = false;
const editorRoot = () => ($("#studyEditor")?.open ? $("#studyEditor") : document);
function sectionOpen(key) {
  if (!browseSections) {
    let saved = prefs.browseSections;
    if (!saved && prefs.browser) {
      try { saved = JSON.parse(localStorage.getItem("baBrowseSections") || "{}"); } catch { saved = {}; }
    }
    browseSections = { ...defaultBrowseSections, ...(saved || {}) };
  }
  return !!browseSections[key];
}
function toggleSection(key) {
  sectionOpen(key);
  browseSections[key] = !browseSections[key];
  if (prefs.browser) {
    try { localStorage.setItem("baBrowseSections", JSON.stringify(browseSections)); } catch {}
  } else {
    rpc("browseSections", { sections: browseSections });
  }
  drawSidebar();
}
function sideHeading(key, label, hasActive) {
  const open = sectionOpen(key);
  return `<button type="button" class="sideHeading" data-section="${key}" aria-expanded="${open}">${ic("right")}<span>${t(label)}</span>${hasActive && !open ? '<i class="sideDot" aria-hidden="true"></i>' : ""}</button>`;
}
function buildTagTree(tags) {
  const root = { children: new Map(), full: "", name: "" };
  for (const tag of tags || []) {
    if (!tag) continue;
    const parts = tag.split("::");
    let node = root;
    let path = "";
    for (const part of parts) {
      path = path ? path + "::" + part : part;
      if (!node.children.has(part)) node.children.set(part, { children: new Map(), full: path, name: part });
      node = node.children.get(part);
    }
  }
  return root;
}
function tagTreeRows(tags, selected) {
  const tree = buildTagTree(tags);
  function renderNode(node, depth) {
    const entries = [...node.children.values()].sort((a, b) => a.name.localeCompare(b.name, undefined, { sensitivity: "base" }));
    return entries.map(child => {
      const hasKids = child.children.size > 0;
      const open = tagOpen.has(child.full);
      const arrow = hasKids
        ? `<button type="button" class="twisty" data-expand-tag="${esc(child.full)}" aria-label="${t(open ? "Collapse" : "Expand")} ${esc(child.name)}" aria-expanded="${open}">${ic("right")}</button>`
        : '<span class="twisty"></span>';
      const chosen = selected === child.full ? " chosen" : "";
      return `<div class="branch tagRow${chosen}"><div class="pathCell" style="--depth:${Math.min(7, depth)}">${arrow}<button type="button" class="name" data-tag="${esc(child.full)}" data-info="${esc(child.full)}" aria-pressed="${selected === child.full}">${ic("tag")}<span>${esc(child.name)}</span></button></div></div>`
        + (hasKids && open ? renderNode(child, depth + 1) : "");
    }).join("");
  }
  return renderNode(tree, 0);
}
function noteTypeRows(notetypes) {
  return (notetypes || []).map(nt => {
    const hasKids = nt.templates.length > 0;
    const open = noteTypeOpen.has(nt.id);
    const arrow = hasKids
      ? `<button type="button" class="twisty" data-expand-nt="${esc(nt.id)}" aria-label="${t(open ? "Collapse" : "Expand")} ${esc(nt.name)}" aria-expanded="${open}">${ic("right")}</button>`
      : '<span class="twisty"></span>';
    const ntActive = filters.notetype === nt.id && filters.template === null;
    const children = hasKids && open
      ? nt.templates.map(tpl => {
          const tplActive = filters.notetype === nt.id && filters.template === tpl.ord;
          return `<div class="branch ntRow${tplActive ? " chosen" : ""}"><div class="pathCell" style="--depth:1"><span class="twisty"></span><button type="button" class="name" data-notetype="${esc(nt.id)}" data-template="${tpl.ord}" data-info="${esc(tpl.name)}" aria-pressed="${tplActive}"><span>${esc(tpl.name)}</span></button></div></div>`;
        }).join("")
      : "";
    return `<div class="branch ntRow${ntActive ? " chosen" : ""}"><div class="pathCell" style="--depth:0">${arrow}<button type="button" class="name" data-notetype="${esc(nt.id)}" data-info="${esc(nt.name)}" aria-pressed="${ntActive}"><span>${esc(nt.name)}</span></button></div></div>` + children;
  }).join("");
}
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
function sidebar(page = result) {
  const meta = page?.meta || browseMeta;
  if (page?.meta) browseMeta = page.meta;
  const states = ["", "Due", "New", "Learning", "Review", "Suspended", "Buried"];
  const todayItems = ["Due", "Added", "Edited", "Studied", "First Review", "Rescheduled", "Again", "Overdue"];
  const flagList = meta.flags?.length ? meta.flags : [
    { id: "1", name: "Red" }, { id: "2", name: "Orange" }, { id: "3", name: "Green" },
    { id: "4", name: "Blue" }, { id: "5", name: "Pink" }, { id: "6", name: "Turquoise" }, { id: "7", name: "Purple" }
  ];
  const stateOn = sectionOpen("state");
  const decksOn = sectionOpen("decks");
  const checksOn = sectionOpen("checks");
  const flagsOn = sectionOpen("flags");
  const todayOn = sectionOpen("today");
  const ntOn = sectionOpen("notetypes");
  const tagsOn = sectionOpen("tags");
  return `<h3>${t("Browse")}</h3>
 ${sideHeading("state", "Card state", !!filters.state)}
 ${states
   .map(
     s =>
       `<button ${stateOn ? "" : "hidden"} class="${filters.state === s ? "on" : ""}" data-state="${s}">${t(s || "All cards")}</button>`
   )
   .join("")}
 ${sideHeading("decks", "Decks", !!filters.deck)}
 <button ${decksOn ? "" : "hidden"} class="${!filters.deck ? "on" : ""}" data-deck="">${t("All decks")}</button>
 ${decksOn ? `<div class="sideTree">${treeRows("browse", browseOpen, "", filters.deck)}</div>` : ""}
 ${sideHeading("checks", "Card checks", filters.checks.length > 0)}
 ${[
   ["duplicates", "Possible duplicates", "Cards from different notes must match in the same direction. Numbers must match in order on each side. Required text similarity drops from 98% to 94% as the text gets longer."],
   ["inconsistencies", "Inconsistencies", "Checks note fields for missing local media, unmatched math delimiters, braces and LaTeX environments."],
   ["toughest", "Toughest cards", toughestHint]
 ].map(([key, label, tip]) => `<div ${checksOn ? "" : "hidden"} class="qualityFilter"><button data-check="${key}" aria-pressed="${filters.checks.includes(key)}" class="${filters.checks.includes(key) ? "on" : ""}">${t(label)}</button>${infoButton(tip)}</div>`).join("")}
 ${sideHeading("flags", "Flags", filters.flag !== "")}
 ${flagsOn ? `<button type="button" class="sideItem${filters.flag === "0" ? " on" : ""}" data-flag="0" aria-pressed="${filters.flag === "0"}">${flagIcon("0")}<span>${t("No flag")}</span></button>
 ${flagList.map(f => `<button type="button" class="sideItem sideFlag${filters.flag === f.id ? " on" : ""}" data-flag="${f.id}" aria-pressed="${filters.flag === f.id}">${flagIcon(f.id)}<span>${f.custom ? esc(f.name) : t(f.name)}</span></button>`).join("")}` : ""}
 ${sideHeading("today", "Today", !!filters.today)}
 ${todayOn ? todayItems.map(key => `<button type="button" class="sideItem${filters.today === key ? " on" : ""}" data-today="${esc(key)}" aria-pressed="${filters.today === key}"><span>${t(key)}</span></button>`).join("") : ""}
 ${sideHeading("notetypes", "Note Types", !!filters.notetype)}
 ${ntOn ? `<div class="sideTree">${noteTypeRows(meta.notetypes)}</div>` : ""}
 ${sideHeading("tags", "Tags", !!filters.tag)}
 ${tagsOn ? `<div class="sideTree"><div class="branch tagRow${filters.tag === "none" ? " chosen" : ""}"><div class="pathCell" style="--depth:0"><span class="twisty"></span><button type="button" class="name" data-tag="none" aria-pressed="${filters.tag === "none"}">${ic("tagOff")}<span>${t("Untagged")}</span></button></div></div>${tagTreeRows(meta.tags, filters.tag)}</div>` : ""}
`;
}
document.addEventListener("contextmenu", event => {
  const button = event.target.closest(".tagRow")?.querySelector("[data-tag][data-info]");
  if (!button) return;
  event.preventDefault();
  closeMenus();
  hideDay();
  const menu = document.createElement("div");
  menu.className = "dropmenu";
  menu.popover = "manual";
  menu.tagButton = button;
  menu.innerHTML = `<button type="button" data-tag-action="rename">${t("Rename tag")}</button>
    <button type="button" data-tag-action="delete">${t("Delete tag")}</button>`;
  $("#swiss").append(menu);
  menu.showPopover();
  const {clientX: left, clientY: top} = event;
  placePopup(menu, {left, top, bottom: top, width: 0}, left, false, 4);
  menu.querySelector("button").focus({preventScroll: true});
});

async function changeTag(tag, action) {
  if (saving || dirty) return toast(t("Save or discard your edits first."), true);
  let name = "";
  if (action === "rename") {
    name = prompt(t("Rename tag"), tag)?.trim();
    if (!name || name === tag) return;
  } else if (!confirm(t("Remove “{tag}” and its subtags from all notes? Notes will be kept.").replace("{tag}", () => tag))) return;

  const browser = $(".browser");
  browser.inert = saving = true;
  try {
    await rpc("changeTag", {tag, action, name});
    browseCache = null;
    const remap = value => value === tag || value.startsWith(tag + "::")
      ? name && name + value.slice(tag.length) : value;
    filters.tag = remap(filters.tag);
    tagOpen = new Set([...tagOpen].map(remap).filter(Boolean));
  } finally {
    browser.inert = saving = false;
  }
  if (screen === "Browse") await search();
}

function drawSidebar() {
  const aside = $("aside");
  const y = aside.scrollTop;
  aside.innerHTML = sidebar();
  if (busyCheck) setBusyCheck(busyCheck);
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
function browserPage(page = result) {
  const cardCount = roots.reduce((n, d) => n + d.size, 0);
  const searchHint = t(singularCount(cardCount) ? "Search {n} card by text or tag" : "Search {n} cards by text or tag");
  return `<div class="browser" data-panel="${mobilePanel}" data-sidebar="${
    collapsed ? "collapsed" : "expanded"
  }"><aside>${sidebar(page)}</aside><div class="splitter sideSplit" tabindex="0" role="separator" aria-orientation="vertical" aria-label="${t("Filters")}"></div><section class="results">
 <div class="browseSearch"><button class="toggle" data-toggle aria-label="${t("Filters")}" aria-expanded="${
    narrowBrowse.matches ? mobilePanel === "filters" : !collapsed
  }">${ic("filters")}</button>
 <input type="search" class="filterQuery" value="${esc(filters.query)}" placeholder="${esc(
    searchHint.replace("{n}", fmt(cardCount))
  )}" aria-label="${t("Search")}"></div>
 <div class="cardLine headers">${sortHeaders()}</div>
 <div class="cardList"></div>
 <div class="browseFooter">
 <button class="miniLink" data-native="browser">${t("Anki browser")}${ic("up")}</button><div class="pagination"></div>
 ${dropdown("size", filters.size, [25, 50, 100, 250].map(n => [n, t("Show") + " " + n]))}
 </div>
 </section><div class="splitter" tabindex="0" role="separator" aria-orientation="vertical" aria-label="${t(
   "Edit note"
 )}"></div><section class="inspector"></section></div>`;
}
function prepareBrowserPage(page) {
  const root = document.createElement("div");
  root.innerHTML = browserPage(page);
  const selected = selectAll && page.total > 1 ? null : page.initial;
  drawResults(root, page, selected);
  drawEditor(root, page, selected);
  const browser = root.firstElementChild;
  browser.dataset.panel = "list";
  for (const img of browser.querySelectorAll(".rich img")) {
    img.loading = "eager";
    img.decode().catch(() => {});
  }
  return browser;
}
function drawResults(root = document, page = result, selected = edit) {
  if (!page) return;
  const list = root.querySelector(".cardList");
  list.innerHTML =
    page.cards
      .map(
        c =>
          `<button class="cardLine ${
            selectAll ? "included" : selected?.id === c.id ? "on" : ""
          }" aria-pressed="${selectAll || selected?.id === c.id}"  data-card="${
            c.id
          }"><span class="richCell">${
            c.flag ? flagIcon(String(c.flag)) : ""
          }<span class="rich" data-info="${esc(c.field)}">${esc(c.field) || "—"}</span></span><span>${t(
            c.state
          )}</span><span data-deck-tip="${esc(pathOf(c.deck))}">${esc(leaf(c.deck))}</span></button>`
      )
      .join("") || `<p class="empty">${t("No matching cards")}</p>`;
  list.querySelectorAll(".rich").forEach((el, i) => {
    const card = page.cards[i];
    showPreview(el, card.preview, card.field || "—");
  });
  root.querySelector(".browseFooter [data-drop=size] span").textContent = t("Show") + " " + page.size;
  root.querySelector(".pagination").innerHTML =
    page.total > page.size
      ? `<button data-page="-1" ${page.page ? "" : "disabled"} aria-label="${t("Previous")}">${ic(
          "left"
        )}</button>${page.page + 1} / ${Math.ceil(page.total / page.size)}<button data-page="1" ${
          (page.page + 1) * page.size >= page.total ? "disabled" : ""
        } aria-label="${t("Next")}">${ic("right")}</button>`
      : "";
}
function setBusyCheck(check) {
  busyCheck = check;
  $(".qualityFilter [aria-busy]")?.removeAttribute("aria-busy");
  if (check) $(`[data-check="${check}"]`)?.setAttribute("aria-busy", "true");
}
function invalidateSearch() {
  searchToken++;
  if (busyCheck) setBusyCheck(null);
}
async function runCardCheck(check, token) {
  const started = performance.now();
  const timer = setTimeout(() => {
    if (token === searchToken && screen === "Browse") setBusyCheck(check);
  }, 150);
  try {
    return await rpc("browse", filters);
  } finally {
    clearTimeout(timer);
    if (token === searchToken && busyCheck) {
      const remaining = 300 - (performance.now() - started);
      if (remaining > 0) await new Promise(resolve => setTimeout(resolve, remaining));
      if (token === searchToken) setBusyCheck(null);
    }
  }
}
async function search(reset = true, refresh = false, check = null) {
  clearTimeout(searchTimer);
  if (reset) filters.page = 0;
  invalidateSearch();
  const token = searchToken;
  try {
    const out = check ? await runCardCheck(check, token) : await rpc("browse", filters);
    if (token !== searchToken || screen !== "Browse") return;
    const changed = !refresh || JSON.stringify(result) !== JSON.stringify(out);
    const metaChanged = JSON.stringify(browseMeta) !== JSON.stringify(out.meta || browseMeta);
    result = out;
    if (out.meta) browseMeta = out.meta;
    filters.page = out.page;
    if (metaChanged) drawSidebar();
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
function drawEditor(root = document, page = result, selected = edit) {
  root.querySelector(".inspector").inert = false;
  if (selectAll && page?.total > 1) {
    root.querySelector(".inspector").innerHTML = `<h3>${esc(pathOf(filters.deck) || t("All decks"))}</h3>
   <div class="bulk"><b>${fmt(page.total)} ${t("selected")}</b>
   <span class="muted">${t("Select a card to edit its note.")}</span></div>`;
    return;
  }
  root.querySelector(".inspector").innerHTML =
    `<div class="editHeading"><button data-back>${ic("left")}${t("Browse")}</button><h3>${t(
      "Edit note"
    )}</h3></div>` + (selected ? editorHTML(selected) : `<p class="muted">${t("Select a card")}</p>`);
  if (selected) initFields(root, selected);
}
function editorHTML(note = edit) {
  const add = !note.id;
  const m = modelOf(note.model);
  if (!m) return t("This note changed. Reload it before saving.");
  const deck = `<div class="field"><span class="deckLabel">${t("Deck")}</span>${
    note.filtered ? esc(pathOf(note.deck)) : picker("edit", note.deck)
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

 ${note.fields
   .map(
     (v, i) => `<div class="field">${fieldHTML(v, i, m.fields[i], note)}</div>`
   )
   .join("")}
 <div class="field"><label for="tags">${t(
   "Tags"
 )}</label><div class="tagBox"><span class="tagList">${tagChips(note)}</span>
 <input id="tags" value="${esc(note.tagDraft || "")}" placeholder="${t(
    "Separate tags with spaces"
  )}"></div></div>
 <div class="line"><button class="flagBtn" ${add ? 'data-view="Decks"' : "data-reload"}>${t(
    add ? "Close" : "Reset"
  )}</button><button class="primary" data-save>${t(add ? "Add note" : "Save changes")}${ic(
    add ? "plus" : "right"
  )}</button></div></div>`;
}
function tagChips(note = edit) {
  return note.tags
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
async function openStudyEdit(id, token) {
  const card = await rpc("editor", { id });
  let dialog = $("#studyEditor");
  if (dialog) {
    dialog.oncancel = null;
    if (dialog.open) dialog.close();
    dialog.remove();
  }
  if (!studyEditPrev) studyEditPrev = { edit, dirty, editToken, saving };
  edit = card;
  dirty = false;
  saving = false;
  studyEditChanged = false;
  dialog = document.createElement("dialog");
  dialog.id = "studyEditor";
  dialog.dataset.editToken = token;
  dialog.setAttribute("aria-label", t("Edit note"));
  dialog.oncancel = event => {
    event.preventDefault();
    closeStudyEditor();
  };
  $("#swiss").prepend(dialog);
  drawStudyEditor();
  dialog.showModal();
  dialog.focus({ preventScroll: true });
}
function syncStudyEditNav() {
  const dialog = $("#studyEditor");
  if (!dialog) return;
  const existing = dialog.querySelector(":scope > .nav");
  if (prefs.hideStudyNav) {
    existing?.remove();
    return;
  }
  if (!existing) {
    dialog.insertAdjacentHTML("afterbegin", nav("Decks"));
    const navEl = dialog.querySelector(":scope > .nav");
    navEl.querySelector(".streak span").textContent = fmt(streak);
    navEl.querySelector(".streak").ariaLabel = t("Current streak") + " · " + dayCount(streak);
    showSync(busy);
  }
}
function drawStudyEditor() {
  const dialog = $("#studyEditor");
  if (!dialog) return;
  dialog.innerHTML = `${prefs.hideStudyNav ? "" : nav("Decks")}<div class="studyEditScroll">
    <div class="studyEditTop">
      <button type="button" class="studyEditBack" data-close-study-edit>${ic("left")}<span>${t("Study")}</span></button>
      <button type="button" class="studyEditNative" data-native="editCurrent"><span>${t("Native editor")}</span>${ic("up")}</button>
    </div>
    <div class="page addpage studyEditPage">
      <h1>${t("Edit note")}</h1>
      ${edit ? editorHTML(edit) : `<p class="muted">${t("Select a card")}</p>`}
    </div>
  </div>`;
  const navEl = dialog.querySelector(":scope > .nav");
  if (navEl) {
    navEl.querySelector(".streak span").textContent = fmt(streak);
    navEl.querySelector(".streak").ariaLabel = t("Current streak") + " · " + dayCount(streak);
    showSync(busy);
  }
  if (edit) initFields(dialog, edit);
}
async function reloadStudyCard() {
  if (!edit?.id || saving || !canLeave()) return;
  const card = await rpc("editor", { id: edit.id });
  if (!$("#studyEditor")?.open) return;
  edit = card;
  drawStudyEditor();
}
function closeStudyEditor() {
  const dialog = $("#studyEditor");
  if (!dialog || dialog.inert || saving) return;
  if (!canLeave()) return;
  dialog.inert = true;
  const scene = companion.previewState();
  companion.suspend();
  pycmd(`better-edit-resume:${dialog.dataset.editToken}:${studyEditChanged ? "1" : "0"}:${JSON.stringify(scene)}`);
}
function endStudyEdit() {
  if ($("#popup")?.open) $("#popup").close();
  const dialog = $("#studyEditor");
  companion.endPreview();
  if (dialog) {
    dialog.oncancel = null;
    if (dialog.open) dialog.close();
    dialog.remove();
  }
  if (studyEditPrev) {
    ({ edit, dirty, editToken, saving } = studyEditPrev);
    studyEditPrev = null;
  }
  if (studyEditChanged) {
    browseCache = null;
    studyEditChanged = false;
  }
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
  if (parts.length) editorRoot().querySelector(".tagList").innerHTML = tagChips();
}
document.addEventListener("click", e => {
  const button = e.target.closest("[data-remove-tag]");
  if (!button) return;
  edit.tags = edit.tags
    .split(" ")
    .filter(tag => tag !== button.dataset.removeTag)
    .join(" ");
  dirty = true;
  editorRoot().querySelector(".tagList").innerHTML = tagChips();
  editorRoot().querySelector("#tags").focus();
});
document.addEventListener("keydown", e => {
  if (e.target.id === "tags" && !e.isComposing && e.key === "Backspace" && !e.target.value) {
    e.preventDefault();
    if (!e.repeat) e.target.closest(".tagBox")?.querySelector(".tagChip:last-child")?.click();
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
  const root = editorRoot();
  collectTags(root.querySelector("#tags"), true);
  saving = true;
  const form = root.querySelector(".editor");
  if (form) form.inert = true;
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
      if ($("#studyEditor")?.open) {
        studyEditChanged = true;
        browseCache = null;
        drawStudyEditor();
      } else {
        drawEditor();
      }
    }
    toast(t(adding ? "Note added" : "Changes saved"));
  } finally {
    saving = false;
    const currentForm = editorRoot().querySelector(".editor");
    if (currentForm) currentForm.inert = false;
  }
}
function changeFilter(changes) {
  if (!canLeave()) return;
  const addedCheck = changes.checks?.find(key => !filters.checks.includes(key));
  browseCache = null;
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
  search(false, false, addedCheck);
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
    invalidateSearch();
    searchTimer = setTimeout(() => search(), 190);
  }
});
function resizePane(el, x) {
  const box = el.parentElement.getBoundingClientRect();
  const side = el.matches(".sideSplit");
  const width = side ? x - box.left : box.right - x;
  const limit = box.width - 316 - (side ? $(".inspector") : $("aside")).offsetWidth;
  document.documentElement.style.setProperty(side ? "--sidebar" : "--inspector",
    Math.max(side ? 236 : 280, Math.min(limit, width)) + "px");
}
document.addEventListener("pointerdown", e => {
  if (!e.target.matches(".splitter") || e.button !== 0) return;
  e.preventDefault();
  e.target.setPointerCapture(e.pointerId);
});
document.addEventListener("pointermove", e => {
  if (e.target.matches(".splitter") && e.target.hasPointerCapture(e.pointerId))
    resizePane(e.target, e.clientX);
});
document.addEventListener("keydown", e => {
  if (e.target.matches(".splitter") && ["ArrowRight", "ArrowLeft"].includes(e.key)) {
    e.preventDefault();
    resizePane(e.target, e.target.getBoundingClientRect().left + (e.key === "ArrowLeft" ? -16 : 16));
  }
});
