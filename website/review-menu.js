// Browser demo implementation of Anki's reviewer More options menu, Card info dialog, and shortcuts.
const reviewShortcutOrder = [
  "flag1", "flag2", "flag3", "flag4", "flag5", "flag6", "flag7",
  "buryCard", "resetCard", "setDueDate", "suspendCard",
  "options", "cardInfo", "previousCardInfo",
  "markNote", "buryNote", "suspendNote", "createCopy", "deleteNote",
  "replayAudio", "pauseAudio", "audioBack", "audioForward",
  "recordVoice", "replayVoice", "autoAdvance"
];
const desktopOnlyReviewActions = new Set([
  "options", "replayAudio", "pauseAudio", "audioBack", "audioForward",
  "recordVoice", "replayVoice", "autoAdvance"
]);
const reviewFlagNames = ["No flag", "Red", "Orange", "Green", "Blue", "Pink", "Turquoise", "Purple"];

function isMarked(card) {
  return (card?.tags || "").split(/\s+/).some(tag => tag.toLowerCase() === "marked");
}

function setMoreButtonState(open) {
  const button = $(".webMoreBtn");
  if (!button) return;
  button.setAttribute("aria-expanded", String(open));
  button.textContent = `${t(open ? "Fewer options" : "More options")} ${open ? "▴" : "▾"}`;
}

function closeMoreMenu() {
  const menu = $("#ba-more-menu");
  if (!menu) return;
  if (menu.matches(":popover-open")) menu.hidePopover();
  menu.remove();
  setMoreButtonState(false);
}

function shortcutHint(action) {
  const key = prefs.keys[action]?.[0];
  return key ? keyLabel(key) : "";
}

function reviewActionLabel(action) {
  if (action === "audioBack") return t("Audio") + " -" + durationUnit(5, "second");
  if (action === "audioForward") return t("Audio") + " +" + durationUnit(5, "second");
  if (action === "markNote" && isMarked(session?.queue[0])) return demoText("Unmark note");
  return t(keyActions[action]?.[0] ?? action);
}

function moreMenuItem(action, disabled = false) {
  const hint = shortcutHint(action);
  const desktopOnly = desktopOnlyReviewActions.has(action);
  const title = desktopOnly ? ` title="${esc(demoText("Requires Anki Desktop"))}"` : "";
  return `<button type="button" role="menuitem" data-review-action="${action}"${disabled ? " disabled" : ""}${desktopOnly ? ' class="is-desktop-only"' : ""}${title}>
    <span>${esc(reviewActionLabel(action))}</span>${hint ? `<span class="menuKey">${esc(hint)}</span>` : ""}
  </button>`;
}

function openMoreMenu(anchor) {
  const card = session?.queue[0];
  if (!card) return;
  closeMoreMenu();
  dismissLookupMenu();
  const menu = document.createElement("div");
  menu.id = "ba-more-menu";
  menu.className = "dropmenu baMoreMenu";
  menu.setAttribute("popover", "manual");
  menu.setAttribute("role", "menu");
  menu.setAttribute("aria-label", t("More options"));
  const currentFlag = Number(card.flag || 0);
  const flagButtons = reviewFlagNames.map((name, i) => {
    const key = i ? shortcutHint("flag" + i) : "";
    const tip = t(name) + (key ? " (" + key + ")" : "");
    return `<button type="button" role="menuitemradio" data-review-flag="${i}" aria-checked="${currentFlag === i}" aria-label="${esc(tip)}" title="${esc(tip)}">${flagIcon(String(i))}</button>`;
  }).join("");
  menu.innerHTML = `<div class="baMoreFlags" role="group" aria-label="${esc(t("Flags"))}">${flagButtons}</div>
    <hr>
    ${moreMenuItem("buryCard")}
    ${moreMenuItem("resetCard")}
    ${moreMenuItem("setDueDate")}
    ${moreMenuItem("suspendCard")}
    <hr>
    ${moreMenuItem("cardInfo")}
    ${moreMenuItem("previousCardInfo", !session.previousCard)}
    <hr>
    ${moreMenuItem("markNote")}
    ${moreMenuItem("buryNote")}
    ${moreMenuItem("suspendNote")}
    ${moreMenuItem("createCopy")}
    ${moreMenuItem("deleteNote")}
    <hr>
    ${moreMenuItem("options")}
    ${moreMenuItem("replayAudio")}
    ${moreMenuItem("pauseAudio")}
    ${moreMenuItem("audioBack")}
    ${moreMenuItem("audioForward")}
    ${moreMenuItem("recordVoice")}
    ${moreMenuItem("replayVoice")}
    ${moreMenuItem("autoAdvance")}`;
  $("#swiss").append(menu);
  menu.showPopover();
  const target = anchor || $(".webMoreBtn") || $(".webAnswers");
  const box = target.getBoundingClientRect();
  const zoom = menu.currentCSSZoom || 1;
  const maxHeight = Math.max(160, Math.min(480, innerHeight - 104));
  menu.style.maxHeight = maxHeight / zoom + "px";
  const widthPx = menu.offsetWidth * zoom;
  const left = box.right - widthPx;
  const above = box.top >= menu.offsetHeight * zoom + 16 || box.top > innerHeight - box.bottom;
  placePopup(menu, box, left, above, 8);
  setMoreButtonState(true);
  menu.querySelector("[data-review-action]:enabled, [data-review-flag]")?.focus({ preventScroll: true });
}

function toggleMoreMenu(anchor) {
  if ($("#ba-more-menu")?.matches(":popover-open")) closeMoreMenu();
  else openMoreMenu(anchor);
}

function setActiveCardFlag(index) {
  const card = session?.queue[0];
  if (!card) return;
  const next = index > 0 && Number(card.flag || 0) === index ? 0 : index;
  card.flag = next;
  card.revision++;
  card.edited = localDay();
  refreshCollection();
  const start = session.start;
  drawReview(session.revealed);
  session.start = start;
  toast(next ? t(reviewFlagNames[next] + " flag") : demoText("Flag removed"));
}

function toggleMarkActiveCard() {
  const card = session?.queue[0];
  if (!card) return;
  const tags = (card.tags || "").split(/\s+/).filter(Boolean);
  const marked = tags.some(tag => tag.toLowerCase() === "marked");
  card.tags = (marked ? tags.filter(tag => tag.toLowerCase() !== "marked") : [...tags, "marked"]).join(" ");
  card.revision++;
  card.edited = localDay();
  refreshCollection();
  const start = session.start;
  drawReview(session.revealed);
  session.start = start;
  toast(demoText(marked ? "Note unmarked" : "Note marked"));
}

function hideActiveCard(state) {
  const card = session?.queue.shift();
  if (!card) return;
  session.previousCard = card;
  card.state = state;
  if (state === "Buried") card.buriedDay = localDay();
  card.revision++;
  card.edited = localDay();
  refreshCollection();
  drawReview();
  toast(demoText(state === "Buried" ? "Card buried" : "Card suspended"));
}

function resetActiveCard() {
  const card = session?.queue[0];
  if (!card) return;
  card.state = "New";
  card.interval = 0;
  card.due = 0;
  card.lapsed = false;
  card.lapses = 0;
  card.difficulty = null;
  card.buriedDay = null;
  card.revision++;
  card.edited = localDay();
  refreshCollection();
  const start = session.start;
  drawReview(session.revealed);
  session.start = start;
  toast(demoText("Card reset"));
}

function setActiveCardDueDate() {
  const card = session?.queue[0];
  if (!card) return;
  const raw = prompt(demoText("Days until due"), "1");
  if (raw === null) return;
  const days = Number.parseInt(raw.trim(), 10);
  if (!Number.isFinite(days) || days < 0) return toast(demoText("Enter a non-negative number of days."), true);
  card.due = Date.now() + days * dayMs;
  if (days > 0 && card.state === "New") card.state = "Review";
  if (days > 0) card.interval = Math.max(1, days);
  card.rescheduled = localDay();
  card.revision++;
  card.edited = localDay();
  if (days > 0) {
    session.previousCard = session.queue.shift();
    refreshCollection();
    drawReview();
  } else {
    refreshCollection();
    const start = session.start;
    drawReview(session.revealed);
    session.start = start;
  }
  toast(demoText("Due date updated"));
}

function copyActiveCard() {
  const card = session?.queue[0];
  if (!card) return;
  const copy = {
    ...structuredClone(card),
    id: nextCardId(),
    state: "New",
    interval: 0,
    due: 0,
    lapsed: false,
    lapses: 0,
    difficulty: null,
    buriedDay: null,
    added: localDay(),
    edited: localDay(),
    revision: 1
  };
  collection.cards.push(copy);
  refreshCollection();
  toast(demoText("Card copied"));
}

function deleteActiveCard() {
  const card = session?.queue[0];
  if (!card) return;
  if (!confirm(demoText("Delete this note?"))) return;
  const index = collection.cards.findIndex(item => item.id === card.id);
  if (index >= 0) collection.cards.splice(index, 1);
  session.queue.shift();
  refreshCollection();
  drawReview();
  toast(demoText("Note deleted"));
}

function showCardInfo(card) {
  if (!card) return toast(demoText("No previous card yet"));
  $("#ba-card-info")?.remove();
  const dialog = document.createElement("dialog");
  dialog.id = "ba-card-info";
  dialog.setAttribute("aria-label", t("Card info"));
  const deckName = pathOf(card.deck) || t("All decks");
  const modelName = data.models?.find(m => m.id === card.model)?.name || "Basic";
  const flag = Number(card.flag || 0);
  const reviews = collection.reviews.filter(row => row.id === card.id).slice(-12).reverse();
  const ratingNames = ratings();
  const rows = [
    [t("Deck"), deckName],
    [t("Note type"), modelName],
    [t("State"), t(card.state)],
    [demoText("Interval"), card.interval ? durationUnit(card.interval, "day") : "—"],
    [t("Due"), card.due ? localDay(card.due) : t("Today")],
    [demoText("Lapses"), fmt(card.lapses || 0)],
    [demoText("Flag"), t(reviewFlagNames[flag] || "No flag")],
    [t("Tags"), card.tags || "—"],
    ...(card.added ? [[t("Added"), card.added]] : []),
    ...(card.edited ? [[t("Edited"), card.edited]] : [])
  ];
  const revlog = reviews.length
    ? `<div class="baInfoBlock"><table><thead><tr><th>${esc(demoText("Date"))}</th><th>${esc(demoText("Rating"))}</th><th>${esc(demoText("Time"))}</th></tr></thead><tbody>${
        reviews.map(row => {
          const kindClass = row.kind === "reviews" ? "revlog-review"
            : row.kind === "learning" || row.kind === "relearning" ? "revlog-learn" : "";
          return `<tr><td>${esc(row.day)}</td><td${kindClass ? ` class="${kindClass}"` : ""}>${esc(ratingNames[row.rating] || "—")}</td><td>${esc(timeStr(row.ms))}</td></tr>`;
        }).join("")
      }</tbody></table></div>`
    : `<p class="muted">${esc(demoText("No review history yet."))}</p>`;
  dialog.innerHTML = `<div class="line"><h3>${esc(t("Card info"))}</h3>
    <button type="button" data-close-info aria-label="${esc(t("Close"))}">${ic("close")}</button></div>
    <div class="baInfoBlock"><table><tbody>${
      rows.map(([k, v]) => `<tr><th>${esc(k)}</th><td>${esc(v)}</td></tr>`).join("")
    }</tbody></table></div>
    <h4>${esc(t("Reviews"))}</h4>${revlog}`;
  dialog.onclick = event => {
    if (event.target === dialog || event.target.closest("[data-close-info]")) dialog.close();
  };
  dialog.onclose = () => dialog.remove();
  $("#swiss").append(dialog);
  dialog.showModal();
  dialog.querySelector("[data-close-info]")?.focus({ preventScroll: true });
}

function runReviewAction(action) {
  closeMoreMenu();
  if (!session?.queue.length && action !== "previousCardInfo") return;
  if (action.startsWith("flag")) return setActiveCardFlag(Number(action.slice(4)));
  switch (action) {
    case "buryCard":
    case "buryNote":
      return hideActiveCard("Buried");
    case "suspendCard":
    case "suspendNote":
      return hideActiveCard("Suspended");
    case "resetCard":
      return resetActiveCard();
    case "setDueDate":
      return setActiveCardDueDate();
    case "cardInfo":
      return showCardInfo(session.queue[0]);
    case "previousCardInfo":
      return showCardInfo(session.previousCard);
    case "markNote":
      return toggleMarkActiveCard();
    case "createCopy":
      return copyActiveCard();
    case "deleteNote":
      return deleteActiveCard();
    default:
      if (desktopOnlyReviewActions.has(action)) return toast(demoText("Requires Anki Desktop"));
  }
}

function reviewShortcutKey(event, key) {
  if (event.isComposing) return false;
  if ($("#ba-more-menu")?.matches(":popover-open")) {
    const items = [...$("#ba-more-menu").querySelectorAll("button:enabled")];
    const index = items.indexOf(document.activeElement);
    if (event.key === "Escape" || prefs.keys.more?.includes(key)) {
      event.preventDefault();
      if (!event.repeat) {
        closeMoreMenu();
        $(".webMoreBtn")?.focus({ preventScroll: true });
      }
      return true;
    }
    if (event.key === "Tab") {
      event.preventDefault();
      if (!event.repeat) {
        closeMoreMenu();
        $(".webMoreBtn")?.focus({ preventScroll: true });
      }
      return true;
    }
    if (["ArrowDown", "ArrowUp"].includes(event.key) && items.length) {
      event.preventDefault();
      const next = event.key === "ArrowDown"
        ? (index + 1) % items.length
        : index <= 0 ? items.length - 1 : index - 1;
      items[next]?.focus({ preventScroll: true });
      return true;
    }
    if (event.key === "Home" && items.length) {
      event.preventDefault();
      items[0]?.focus({ preventScroll: true });
      return true;
    }
    if (event.key === "End" && items.length) {
      event.preventDefault();
      items.at(-1)?.focus({ preventScroll: true });
      return true;
    }
    if (event.key === "Enter" || event.key === " ") return true;
    if (["show", ...answerActions].some(name => prefs.keys[name]?.includes(key))) {
      event.preventDefault();
      return true;
    }
  }
  if (prefs.keys.more?.includes(key)) {
    event.preventDefault();
    if (!event.repeat) toggleMoreMenu();
    return true;
  }
  const matched = reviewShortcutOrder.find(action => prefs.keys[action]?.includes(key));
  if (!matched) return false;
  event.preventDefault();
  if (!event.repeat) runReviewAction(matched);
  return true;
}

document.addEventListener("pointerdown", event => {
  if ($("#ba-more-menu")?.matches(":popover-open") &&
      !event.target.closest("#ba-more-menu, [data-more-menu]")) {
    closeMoreMenu();
  }
});
window.addEventListener("resize", closeMoreMenu);
