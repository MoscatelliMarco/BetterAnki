function saveCollection() {
  collection.revision++;
  try {
    localStorage.setItem(storageKey, JSON.stringify(collection));
  } catch {
    toast(demoText("Browser storage unavailable. Changes are temporary."), true);
  }
}
function markDemoChange() {
  collection.settings.syncPending = true;
  window.BA.syncPending(true);
  saveCollection();
}
function refreshCollection() {
  markDemoChange();
  window.BA.update(snapshot());
}
function refreshPreferences() {
  const next = browserPrefs();
  saveCollection();
  if (session && !$("#preferences")?.open && !$("#studyEditor")?.open) {
    applyReviewPrefs(next);
  } else {
    window.BA.settings(next);
    syncVoiceDemo();
  }
  updateIcon();
}
function updateIcon() {
  const name = prefs.icon === "match" ? (prefs.dark ? "dark" : "light") : prefs.icon;
  document.querySelector('link[rel="icon"]').href = prefs.icons[name];
  document.title = "BetterAnki · " + t("Study");
  const exit = $(".returnDemo");
  if (exit) exit.ariaLabel = exit.dataset.info = catalog.exitLabels[prefs.lang];
}
function plain(html) {
  return previewTree(html).textContent.trim();
}
const demoFlags = [
  { id: "1", name: "Red" }, { id: "2", name: "Orange" }, { id: "3", name: "Green" },
  { id: "4", name: "Blue" }, { id: "5", name: "Pink" }, { id: "6", name: "Turquoise" },
  { id: "7", name: "Purple" }
];
function browseMetaData() {
  return {
    flags: demoFlags,
    notetypes: [{ id: "1", name: "Basic", templates: [{ ord: 0, name: "Card 1" }] }],
    tags: allTags()
  };
}
function hasTag(card, target) {
  const tags = (card.tags || "").split(/\s+/).filter(Boolean);
  if (target === "none") return !tags.length;
  const lower = target.toLowerCase();
  return tags.some(tag => {
    const key = tag.toLowerCase();
    return key === lower || key.startsWith(lower + "::");
  });
}
function browseCards(request) {
  const { deck, query, state, today, flag, notetype, template, tag, sort, desc, checks, size } = request;
  const terms = query.toLowerCase().trim().split(/\s+/).filter(Boolean);
  const seen = new Map();
  const names = new Map(collection.tree.map(deck => [deck.id, deck.name]));
  const todayStr = localDay();
  const studiedToday = new Set(), againToday = new Set(), firstDay = new Map();
  for (const row of collection.reviews) {
    if (row.day === todayStr) {
      studiedToday.add(row.id);
      if (row.rating === 0) againToday.add(row.id);
    }
    const prev = firstDay.get(row.id);
    if (!prev || row.day < prev) firstDay.set(row.id, row.day);
  }
  const rows = cardsIn(deck).map(card => {
    const field = plain(card.fields[0]);
    const key = card.fields.map(plain).join("\n").toLowerCase();
    seen.set(key, (seen.get(key) || 0) + 1);
    return { ...card, field, key, preview: card.fields[0] };
  });
  const matches = rows.filter(card => {
    if (state && (state === "Due" ? !isDue(card) || card.state === "New" : state !== card.state)) return false;
    if (flag !== "" && flag != null && String(card.flag || 0) !== String(flag)) return false;
    if (today) {
      if (today === "Due" && (!isDue(card) || card.state === "New")) return false;
      else if (today === "Added" && card.added !== todayStr) return false;
      else if (today === "Edited" && card.edited !== todayStr) return false;
      else if (today === "Studied" && !studiedToday.has(card.id)) return false;
      else if (today === "First Review" && firstDay.get(card.id) !== todayStr) return false;
      else if (today === "Rescheduled" && card.rescheduled !== todayStr) return false;
      else if (today === "Again" && !againToday.has(card.id)) return false;
      else if (today === "Overdue" && !(card.state === "Review" && card.due > 0 && localDay(card.due) < todayStr)) return false;
    }
    if (notetype && (card.model !== notetype || (template != null && Number(template) !== 0))) return false;
    if (tag && !hasTag(card, tag)) return false;
    if (checks.includes("duplicates") && seen.get(card.key) < 2) return false;
    if (checks.includes("inconsistencies") && card.fields.every(field => plain(field) && (field.match(/{/g) || []).length === (field.match(/}/g) || []).length)) return false;
    if (checks.includes("toughest") && !card.lapses) return false;
    const text = [card.key, card.tags, names.get(card.deck)].join(" ").toLowerCase();
    return terms.every(term => {
      if (term.startsWith("cid:")) return String(card.id) === term.slice(4);
      if (term.startsWith("tag:")) return hasTag(card, term.slice(4));
      return text.includes(term);
    });
  });
  const value = card => sort === "deck" ? names.get(card.deck) : card[sort];
  matches.sort((a,b) => value(a).localeCompare(value(b)) * (desc ? -1 : 1));
  const page = Math.max(0, Math.min(request.page, Math.ceil(matches.length / size) - 1));
  const cards = matches.slice(page * size, (page + 1) * size);
  return { cards, page, total: matches.length, size, initial: cards[0] ? editorCard(cards[0]) : null, meta: browseMetaData() };
}
function changeTag({ tag, action, name }) {
  if (!tag || /\s/.test(tag)) throw Error("Invalid tag");
  if (action === "rename") {
    if (!name || /\s/.test(name) || !name.split("::").every(Boolean)) {
      throw Error("Enter a tag without spaces or empty levels.");
    }
  } else if (action !== "delete") {
    throw Error("Invalid tag action");
  }
  const lower = tag.toLowerCase();
  for (const card of collection.cards) {
    const current = (card.tags || "").split(/\s+/).filter(Boolean);
    const next = [];
    const seen = new Set();
    let changed = false;
    for (const item of current) {
      const key = item.toLowerCase();
      if (key === lower || key.startsWith(lower + "::")) {
        changed = true;
        if (action === "rename") {
          const mapped = name + item.slice(tag.length);
          if (!seen.has(mapped.toLowerCase())) {
            seen.add(mapped.toLowerCase());
            next.push(mapped);
          }
        }
      } else if (!seen.has(key)) {
        seen.add(key);
        next.push(item);
      }
    }
    if (changed) {
      card.tags = next.join(" ");
      card.revision++;
      card.edited = localDay();
    }
  }
  refreshCollection();
}
function editorCard(card) {
  return structuredClone({ ...card, previews: card.fields });
}
function writeCard(note) {
  const front = plain(note.fields[0]);
  if (!front) throw Error("empty");
  if (!note.duplicate && !note.id && collection.cards.some(card => plain(card.fields[0]) === front)) throw Error("duplicate");
  let card = collection.cards.find(item => item.id === note.id);
  if (note.id && card?.revision !== note.revision) throw Error("conflict");
  if (!card) {
    card = { id: nextCardId(), model: "1", state: "New", interval: 0, due: 0, flag: 0, revision: 0, added: localDay() };
    collection.cards.push(card);
  }
  Object.assign(card, { fields: note.fields, deck: note.deck, tags: note.tags, edited: localDay(), revision: card.revision + 1 });
  collection.current = card.deck;
  refreshCollection();
}
function createDeck(name) {
  const parts = name.split("::").map(part => part.trim());
  if (parts.some(part => !part)) throw Error("invalidDeck");
  let path = "";
  for (const part of parts) {
    path = path ? path + "::" + part : part;
    let deck = collection.tree.find(item => item.name === path);
    if (!deck) {
      deck = { id: String(collection.tree.length + 1), name: path, art: collection.tree.length % 20 };
      collection.tree.push(deck);
    }
    collection.current = deck.id;
  }
  collection.tree.sort((a,b) => a.name.localeCompare(b.name));
  refreshCollection();
  $("#popup").close();
  render(true);
}
function setPin(id, pinned) {
  const settings = collection.settings;
  settings.pins = settings.pins.filter(value => value !== id);
  if (pinned) {
    if (settings.pins.length >= 4) return toast(t("Four decks are pinned. Unpin one in its menu or Settings first."));
    settings.pins.push(id);
    settings.showPinned = true;
  }
  refreshPreferences();
}
function webAction(action, p) {
  const settings = collection.settings;
  switch (action) {
    case "study": return beginReview(p.id);
    case "collapseDeck": {
      const deck = collection.tree.find(item => item.id === p.id);
      if (deck) {
        deck.collapsed = p.collapsed;
        markDemoChange();
      }
      return;
    }
    case "browse": return browseCards(p);
    case "editor": return editorCard(collection.cards.find(card => card.id === p.id));
    case "write": return writeCard(p);
    case "preview": return p.value;
    case "createDeck": return createDeck(p.name);
    case "changeTag": return changeTag(p);
    case "statistics": return activityFor(cardsIn(p.deck));
    case "deckOverview": {
      const cards = cardsIn(p.deck);
      const { history } = activityFor(cards);
      return { id: p.deck, history, counts: countStates(cards, ["Review", "Learning", "New"]),
        due: countStates(cards.filter(isDue), ["Review", "Learning", "New"]),
        attempts: sum(history.rows, 3), passed: sum(history.rows, 4),
        tough: cards.filter(card => card.lapses).length,
        finished: cards.filter(card => card.last === localDay() && localDay(card.due) > localDay()).length };
    }
    case "challenges": return { days: browserXP().days, before: null };
    case "fact": return prefs.facts;
    case "factShown":
      settings.factHistory = [...settings.factHistory, p.id].slice(-50);
      return saveCollection();
    case "pin": return setPin(p.id, true);
    case "unpin": return setPin(p.id, false);
    case "keys":
      if (p.keys === null) delete settings.keys[p.name];
      else settings.keys[p.name] = [...p.keys];
      return saveCollection();
    case "seenKeyChanges":
      settings.keyChanges = [];
      return saveCollection();
    case "settingsOpen":
    case "recording":
    case "dashboardPage":
    case "finderOpen": return;
    case "mcp":
      settings.permissions[p.name] = p.value;
      return refreshPreferences();
    case "pref":
      if (p.name === "design") {
        const next = normalizeDesign(p.value);
        if (!next) return;
        designChoice = next;
        settings.design = next;
        browseCache = null;
        saveDesign(designChoice);
        if (parent !== window) parent.postMessage({ design: designChoice }, location.origin);
        refreshPreferences();
        if (!session && !dirty && !saving) render(true);
        return;
      }
      if (p.name === "accent") {
        if (!Object.hasOwn(swissAccents, p.value)) return;
        accentChoice = p.value;
        saveAccent(accentChoice);
        if (parent !== window) parent.postMessage({ accent: accentChoice }, location.origin);
        return applyBrowserPreferences();
      }
      if (p.name === "language") {
        languageChoice = p.value;
        saveLanguage(languageChoice);
        if (parent !== window) parent.postMessage({ language: languageChoice }, location.origin);
      }
      if (p.name === "theme") {
        localStorage.setItem("betteranki-theme", p.value);
        window.parent.postMessage({ preference: p.value }, location.origin);
      } else settings[p.name] = p.value;
      refreshPreferences();
      if (p.name === "showXP") window.BA.update(snapshot());
      return;
    case "native":
      if (p.name === "github") window.open("https://github.com/MoscatelliMarco/BetterAnki", "_blank", "noopener");
      return;
    case "sync":
      if (syncActive) return;
      settings.syncPending = false;
      window.BA.syncPending(false);
      saveCollection();
      window.BA.sync(true);
      setTimeout(() => window.BA.sync(false), 850);
      return toast(demoText("Demo only · Changes stay in this browser. AnkiWeb sync requires Anki Desktop."));
    default: throw Error("Requires Anki Desktop");
  }
}
function pycmd(message) {
  if (message.startsWith("better-edit-resume:")) {
    const [, changed, ...sceneParts] = message.slice("better-edit-resume:".length).split(":");
    let scene = {};
    try { scene = JSON.parse(sceneParts.join(":") || "{}"); } catch { scene = {}; }
    endStudyEdit();
    if (changed === "1" && session?.queue[0]) {
      const updated = collection.cards.find(card => card.id === session.queue[0].id);
      if (updated) session.queue[0] = updated;
    }
    if (session) {
      const start = session.start;
      drawReview(session.revealed);
      session.start = start;
    }
    companion.resumeScene(scene);
    return;
  }
  if (message.startsWith("better-edit-nav:")) {
    const view = message.split(":").slice(2).join(":");
    endStudyEdit();
    exitReview();
    navigate(view);
    return;
  }
  if (!message.startsWith("ba:")) return;
  const { id, action, params } = JSON.parse(message.slice(3));
  try {
    const value = webAction(action, params);
    window.BA.resolve({ id, value });
  } catch (error) {
    window.BA.resolve({ id, error: error.message });
  }
}

let session;
const answerActions = ["again", "hard", "good", "easy"];
function beginReview(id) {
  const queue = cardsIn(id).filter(isDue);
  if (!queue.length) return toast(t("No cards due"));
  collection.current = id;
  collection.recent = [id, ...collection.recent.filter(item => item !== id)].slice(0, 4);
  saveCollection();
  window.BA.reviewStarted();
  session = { id, queue };
  drawReview();
}
function intervals(card) {
  const days = Math.max(1, card.interval);
  return [60000, card.interval ? Math.ceil(days * 1.2) * dayMs : 6 * 60000,
    card.interval ? Math.ceil(days * 2.5) * dayMs : dayMs, Math.max(4, Math.ceil(days * 3.5)) * dayMs];
}
function drawReview(reveal = false) {
  if (!session.queue.length) session.queue = cardsIn(session.id).filter(isDue);
  const card = session.queue[0];
  const surface = $(".screen");
  $(".nav").hidden = prefs.hideStudyNav;
  dismissLookupMenu();
  closeMoreMenu();
  session.revealed = reveal;
  const isNative = prefs.design === "native";
  $("#swiss").classList.toggle("nativeWebReview", isNative);
  $("#swiss").classList.remove("ba-native-stats-app");
  surface.innerHTML = '<section class="webReview"><div class="webTrail"><button data-exit></button><span></span></div><article></article><div class="webAnswers"></div></section>';
  $("[data-exit]").innerHTML = ic("left") + t("Decks");
  const trail = $(".webTrail span");
  const deckName = pathOf(card?.deck || session.id);
  const leafName = deckName.split(" › ").at(-1);
  trail.textContent = leafName.length > 20 ? leafName.slice(0, 20) + "…" : leafName;
  trail.dataset.deckTip = deckName;
  trail.tabIndex = 0;
  if (card?.flag) {
    trail.insertAdjacentHTML("afterbegin", flagIcon(String(card.flag)) + " ");
  }
  if (prefs.hideStudyNav) {
    trail.insertAdjacentHTML("afterend", isNative
      ? `<button id="ba-native-gear" type="button" data-view="Settings" aria-label="${esc(t("Settings"))}">${nativeGearSvg}</button>`
      : `<button data-view="Settings" aria-label="${t("Settings")}">${ic("settings")}</button>`);
  }
  const article = $(".webReview article");
  const controls = $(".webAnswers");
  if (!card) {
    companion.review(false);
    article.textContent = t("No cards due");
    const earned = browserXP().total - data.xp?.total;
    if (earned > 0) article.append(document.createElement("br"), "+" + fmt(earned) + " XP");
    controls.classList.toggle("ba-native-bottom", isNative);
    controls.innerHTML = '<button data-exit>' + t("All decks") + '</button>';
    return;
  }
  prepareLookups(surface);
  if (!reveal) session.start = performance.now();
  const front = document.createElement("div");
  front.className = "webPrompt";
  front.append(previewTree(card.fields[0]));
  article.append(front);
  if (reveal) {
    const hr = document.createElement("hr");
    if (isNative) hr.id = "answer";
    article.append(hr, previewTree(card.fields[1]));
  }
  controls.dataset.remaining = prefs.showRemaining;
  if (isNative) controls.classList.add("ba-native-bottom");
  const states = ["New", "Learning", "Review"];
  const counts = countStates(session.queue, states);
  const stateClasses = ["new-count", "learn-count", "review-count"];
  const order = isNative ? [0, 1, 2] : [2, 0, 1];
  const sep = isNative ? " + " : " · ";
  const countHtml = order.map(i => {
    const tag = !isNative && i === 2 ? "b" : "span";
    const cls = [isNative ? stateClasses[i] : "", card.state === states[i] ? "current" : ""].filter(Boolean).join(" ");
    return `<${tag}${cls ? ` class="${cls}"` : ""}>${fmt(counts[i])}</${tag}>`;
  }).join(sep);
  controls.innerHTML = `<span${isNative ? ' id="ba-counts"' : ""} class="webRemaining">${countHtml}</span>`;
  if (!reveal) controls.innerHTML += '<button data-reveal id="ansbut">' + t("Show answer") + '</button>';
  else intervals(card).forEach((ms, index) => {
    const label = reviewRatings()[index];
    if (!label) return;
    const interval = ms >= dayMs ? durationUnit(ms / dayMs, "day") : durationUnit(ms / 60000, "minute");
    const button = document.createElement("button");
    button.dataset.rating = index;
    button.innerHTML = isNative
      ? `<span class="nobold">${interval}</span>${label}`
      : label + "<small>" + interval + "</small>";
    controls.append(button);
  });
  if (prefs.showEditButton) {
    controls.insertAdjacentHTML("beforeend",
      `<button type="button" class="webEditBtn" data-edit-card>${esc(t("Edit"))}</button>`);
  }
  if (prefs.showMoreButton) {
    const moreOpen = !!$("#ba-more-menu")?.matches(":popover-open");
    controls.insertAdjacentHTML("beforeend",
      `<button type="button" class="webMoreBtn" data-more-menu aria-haspopup="menu" aria-expanded="${moreOpen}">${esc(t(moreOpen ? "Fewer options" : "More options"))} ${moreOpen ? "▴" : "▾"}</button>`);
  }
  companion.review(true);
}
async function editActiveCard() {
  const card = session?.queue[0];
  if (!card || $("#studyEditor")?.open) return;
  closeMoreMenu();
  const scene = companion.previewState(false);
  companion.suspend();
  await openStudyEdit(card.id, "demo");
  window.BA.enterStudyEditPet(scene);
}
function rateCard(rating) {
  if (!session.revealed || !reviewRatings()[rating]) return;
  companion.rate(rating + 1);
  const card = session.queue.shift();
  session.previousCard = card;
  const delay = intervals(card)[rating];
  const kind = card.state === "New" ? "new" : card.state === "Review" ? "reviews" : card.lapsed ? "relearning" : "learning";
  collection.reviews.push({ id: card.id, day: localDay(), hour: new Date().getHours(), kind,
    interval: card.interval, rating, ms: Math.min(60000, Math.round(performance.now() - session.start)) });
  if (rating === 0 && card.state === "Review") {
    card.lapsed = true;
    card.lapses = (card.lapses || 0) + 1;
  }
  card.difficulty = Math.max(.05, Math.min(.95, (card.difficulty ?? .5) + [.15,.05,-.05,-.1][rating]));
  card.due = Date.now() + delay;
  card.interval = Math.floor(delay / dayMs);
  card.state = card.interval ? "Review" : "Learning";
  card.last = localDay();
  card.revision++;
  markDemoChange();
  drawReview();
}
function exitReview() {
  companion.review(false);
  dismissLookupMenu();
  closeMoreMenu();
  $("#ba-card-info")?.close();
  session = null;
  $("#swiss").classList.remove("nativeWebReview");
  $(".webReview")?.remove();
  $(".nav").hidden = false;
  window.BA.update(snapshot());
  render();
}
document.addEventListener("click", event => {
  if (!session || $("#ba-finder") || $("#preferences")?.open || $("#studyEditor")?.open || $("#ba-card-info")?.open) return;
  const button = event.target.closest("button");
  if (!button) return;
  if (button.closest(".lookupMenu, .lookupPane, #ba-voice-demo")) return;
  if (button.closest("#ba-more-menu")) {
    event.stopImmediatePropagation();
    if (button.hasAttribute("data-review-flag")) return setActiveCardFlag(Number(button.dataset.reviewFlag));
    if (button.hasAttribute("data-review-action")) return runReviewAction(button.dataset.reviewAction);
    return;
  }
  if (button.dataset.view === "Settings") {
    event.stopImmediatePropagation();
    closeMoreMenu();
    category = "Study";
    openSettings();
    $("#preferences").addEventListener("close", () => {
      if (!session) return;
      const start = session.start;
      updateNav("Decks", streak, busy);
      drawReview(session.revealed);
      session.start = start;
    }, {once:true});
    return;
  }
  if (button.closest(".nav")) return exitReview();
  event.stopImmediatePropagation();
  if (button.hasAttribute("data-exit")) exitReview();
  else if (button.hasAttribute("data-edit-card")) editActiveCard();
  else if (button.hasAttribute("data-more-menu")) toggleMoreMenu(button);
  else if (button.hasAttribute("data-reveal")) drawReview(true);
  else if (button.hasAttribute("data-rating")) rateCard(+button.dataset.rating);
}, true);
document.addEventListener("keydown", event => {
  if (!session || $("#ba-finder") || $("#preferences")?.open || $("#studyEditor")?.open || $("#ba-card-info")?.open) return;
  if (event.key !== "Escape" && event.target.closest(".lookupPane, .lookupMenu")) return;
  event.stopImmediatePropagation();
  const key = chord(event);
  if (!event.isComposing && prefs.keys.find.includes(key)) {
    event.preventDefault();
    if (!event.repeat) findDeck(exitReview);
    return;
  }
  if (!event.isComposing && prefs.keys.togglePet?.includes(key)) {
    event.preventDefault();
    if (!event.repeat) webAction("pref", { name: "showPet", value: !prefs.showPet });
    return;
  }
  if (!event.isComposing && prefs.keys.toggleStudyNav?.includes(key)) {
    event.preventDefault();
    if (!event.repeat) webAction("pref", { name: "hideStudyNav", value: !prefs.hideStudyNav });
    return;
  }
  if (!event.isComposing && prefs.keys.toggleMCP?.includes(key)) {
    event.preventDefault();
    if (!event.repeat) toast(t("Start the server in Anki Desktop."));
    return;
  }
  if (!event.isComposing && session.queue.length && prefs.keys.edit?.includes(key)) {
    event.preventDefault();
    if (!event.repeat) editActiveCard();
    return;
  }
  if (voiceDemoKey(event, key)) return;
  if (reviewShortcutKey(event, key)) return;
  if (lookupKey(event, key)) return;
  const back = event.key === "Escape" || prefs.keys.back.includes(key);
  const action = (session.revealed ? answerActions : ["show"]).find(name => prefs.keys[name].includes(key));
  if (!action && !back) return;
  event.preventDefault();
  if (event.repeat) return;
  if (back || !session.queue.length) exitReview();
  else if (action === "show") drawReview(true);
  else rateCard(answerActions.indexOf(action));
}, true);

function applyReviewPrefs(next) {
  const changed = prefs.lang !== next.lang || prefs.design !== next.design ||
    prefs.hideStudyNav !== next.hideStudyNav || prefs.passFail !== next.passFail ||
    prefs.showRemaining !== next.showRemaining || prefs.showEditButton !== next.showEditButton ||
    prefs.showMoreButton !== next.showMoreButton;
  if (prefs.design !== next.design) browseCache = null;
  prefs = next;
  theme();
  companion.refresh();
  syncVoiceDemo();
  updateNav("Decks", streak, busy);
  if (changed) {
    const start = session.start;
    drawReview(session.revealed);
    session.start = start;
  }
}
function applyBrowserPreferences() {
  const next = browserPrefs();
  if (session && !$("#preferences")?.open && !$("#studyEditor")?.open) {
    applyReviewPrefs(next);
  } else {
    window.BA.settings(next);
    syncVoiceDemo();
  }
  updateIcon();
}
window.addEventListener("message", event => {
  if (event.origin !== location.origin || event.source !== parent) return;
  const design = normalizeDesign(event.data?.design);
  if (design && design !== designChoice) {
    designChoice = design;
    collection.settings.design = design;
    applyBrowserPreferences();
  }
  const accent = event.data?.accent;
  if (accent !== accentChoice && Object.hasOwn(swissAccents, accent)) {
    accentChoice = accent;
    applyBrowserPreferences();
  }
  const choice = event.data?.language;
  if (choice !== languageChoice && (choice === "auto" || Object.hasOwn(languages, choice))) {
    languageChoice = choice;
    applyBrowserPreferences();
  }
  if (event.data?.theme) applyBrowserPreferences();
});
systemTheme.addEventListener("change", applyBrowserPreferences);
window.addEventListener("storage", event => {
  if (event.key === designKey) {
    const next = savedDesign();
    if (next !== designChoice) {
      designChoice = next;
      collection.settings.design = next;
      applyBrowserPreferences();
    }
  }
  if (event.key === accentKey) {
    const next = savedAccent(swissAccents);
    if (next !== accentChoice) {
      accentChoice = next;
      applyBrowserPreferences();
    }
  }
  if (event.key === languageKey) {
    languageChoice = savedLanguage();
    applyBrowserPreferences();
  }
  if (event.key === "betteranki-theme") {
    applyBrowserPreferences();
    if (parent !== window) parent.postMessage({ preference: prefs.theme }, location.origin);
  }
  if (event.key === storageKey && event.newValue) {
    collection = JSON.parse(event.newValue);
    if (session) exitReview();
    window.BA.settings(browserPrefs());
    window.BA.update(snapshot());
  }
});
function updateDueCards() {
  if (!session && !dirty && !saving && !document.querySelector("dialog[open]")) window.BA.update(snapshot());
}
window.addEventListener("focus", updateDueCards);
setInterval(updateDueCards, 30000);
updateIcon();
window.BA.update(snapshot());
if (window === window.top) {
  $("#swiss").insertAdjacentHTML("beforeend", `<a class="returnDemo" href="/#demo" data-info="${catalog.exitLabels[prefs.lang]}" aria-label="${catalog.exitLabels[prefs.lang]}">
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
      <path d="M4 10h6V4m10 10h-6v6M3 3l7 7m11 11-7-7"/>
    </svg></a>`);
}
const initialView = new URLSearchParams(location.search).get("view");
if (initialView === "review") study("auto");
else if (["stats", "browse", "add", "settings"].includes(initialView)) navigate(initialView[0].toUpperCase() + initialView.slice(1));
