// The demo never sends a card or search to a provider.
const lookupLogo = name => `<img alt="" data-logo="${name}" src="${prefs.providerIcons[name]}">`;
const lookupTargets = () => [
  ...(prefs.webSearch ? ["web"] : []),
  ...assistants.filter(name => prefs.askAI && prefs["also" + name])
];
function selectedCardText() {
  const selection = getSelection();
  const article = $(".webReview article");
  return article?.contains(selection.anchorNode) && article.contains(selection.focusNode)
    ? selection.toString().trim() : "";
}

let menuDelay;
function dismissLookupMenu() {
  clearTimeout(menuDelay);
  $(".lookupMenu")?.remove();
  $(".lookupTrigger")?.setAttribute("aria-expanded", "false");
}
function showLookupMenu(rect, selected, keyboard = false) {
  dismissLookupMenu();
  const menu = document.createElement("div");
  menu.className = "lookupMenu";
  const scope = selected ? "selection" : "card";
  const actions = selected ? ["copy", ...lookupTargets()] : lookupTargets();
  if (!actions.length) return;
  for (const id of actions) {
    const button = document.createElement("button");
    const name = id === "web" ? prefs.engine : id;
    const label = id === "copy" ? demoText("Copy") : demoText(id === "web" ? "Search with" : "Ask") + " " + name;
    const key = id === "copy" ? "Ctrl+C" : prefs.keys[`lookup:${id}:${scope}`]?.[0];
    button.innerHTML = (id === "copy" ? ic("copy") : lookupLogo(name)) +
      `<span>${esc(label)}</span><span class="lookupCaps">${keyCaps(key)}</span>`;
    button.onmousedown = e => e.preventDefault();
    button.onclick = e => {
      e.stopPropagation();
      dismissLookupMenu();
      if (id === "copy") copyLookup(selected);
      else openLookup(id, selected);
    };
    menu.append(button);
  }
  $("#swiss").append(menu);
  $(".lookupTrigger")?.setAttribute("aria-expanded", "true");
  const x = rect.left + rect.width / 2 - menu.offsetWidth / 2;
  const y = rect.bottom + 7 + menu.offsetHeight <= innerHeight - 8
    ? rect.bottom + 7 : rect.top - menu.offsetHeight - 7;
  menu.style.left = Math.max(8, Math.min(x, innerWidth - menu.offsetWidth - 8)) + "px";
  menu.style.top = Math.max(8, y) + "px";
  if (keyboard) menu.firstChild.focus({preventScroll:true});
  menu.onkeydown = e => {
    e.stopPropagation();
    if (!["ArrowDown", "ArrowUp"].includes(e.key)) return;
    e.preventDefault();
    const next = e.key === "ArrowDown" ? e.target.nextElementSibling || menu.firstChild
      : e.target.previousElementSibling || menu.lastChild;
    next.focus();
  };
}
async function copyLookup(text, button) {
  try {
    await navigator.clipboard.writeText(text);
    if (!button) return;
    button.textContent = demoText("Copied");
    setTimeout(() => button.textContent = demoText("Copy prompt"), 1400);
  } catch {
    toast(demoText("Clipboard unavailable. Select the text and copy it manually."));
  }
}
document.addEventListener("pointerdown", e => {
  if (!e.target.closest(".lookupMenu, .lookupTrigger")) dismissLookupMenu();
});
window.addEventListener("resize", dismissLookupMenu);
function prepareLookups(surface) {
  const review = $(".webReview");
  const article = review.querySelector("article");
  article.tabIndex = -1;
  const wrapper = document.createElement("div");
  wrapper.className = "reviewWorkspace";
  surface.replaceChildren(wrapper);
  wrapper.append(review);
  if (session.lookup) drawLookup(false);
  if (!lookupTargets().length) return;
  const trigger = document.createElement("button");
  trigger.className = "lookupTrigger";
  trigger.setAttribute("aria-expanded", "false");
  trigger.innerHTML = ic("search") + demoText("Look up") + ic("down");
  trigger.onmousedown = e => e.preventDefault();
  trigger.onclick = e => {
    e.stopPropagation();
    if ($(".lookupMenu")) dismissLookupMenu();
    else showLookupMenu(trigger.getBoundingClientRect(), selectedCardText(), !e.detail);
  };
  $(".webTrail").append(trigger);
  article.onscroll = dismissLookupMenu;
  article.oncontextmenu = e => {
    e.preventDefault();
    showLookupMenu(new DOMRect(e.clientX, e.clientY), selectedCardText());
  };
  article.ondblclick = e => {
    if (e.target.closest("button,a") || selectedCardText()) return;
    showLookupMenu(new DOMRect(e.clientX, e.clientY), "");
  };
  article.onpointerup = () => {
    clearTimeout(menuDelay);
    menuDelay = setTimeout(() => {
      const text = selectedCardText();
      if (text && article.isConnected) showLookupMenu(getSelection().getRangeAt(0).getBoundingClientRect(), text);
    }, 350);
  };
}
function lookupKey(event, key) {
  if (event.key === "Escape" && ($(".lookupMenu") || session.lookup)) {
    if ($(".lookupMenu")) dismissLookupMenu();
    else closeLookup();
    return true;
  }
  if (event.target.closest(".lookupPane, .lookupMenu")) return true;
  if (event.target.closest(".lookupTrigger") && ["Enter", " "].includes(event.key)) return true;
  const text = selectedCardText();
  for (const id of lookupTargets()) {
    const selection = text && prefs.keys["lookup:" + id + ":selection"].includes(key);
    if (!selection && !prefs.keys["lookup:" + id + ":card"].includes(key)) continue;
    event.preventDefault();
    if (!event.repeat) openLookup(id, selection ? text : "");
    return true;
  }
  return false;
}
function openLookup(id, selected) {
  dismissLookupMenu();
  const card = session.queue[0];
  const question = plain(card.fields[0]);
  const answer = session.revealed ? plain(card.fields[1]) : "";
  const entry = id === "web" ? {query: selected || question || pathOf(card.deck)} : {
    prompt: {question, answer, selected}
  };
  visitLookup(entry);
}
function visitLookup(entry) {
  const state = session.lookup ??= {pages: [], index: -1};
  state.pages.splice(++state.index, Infinity, entry);
  drawLookup();
}
function closeLookup() {
  session.lookup = null;
  $(".lookupPane")?.remove();
  companion.layout();
  $(".webReview").inert = false;
  $(".webReview article").focus({preventScroll:true});
}
function formatPrompt({question, answer, selected}) {
  const block = (key, text) => "\n\n**" + demoText(key) + ":**\n" + text;
  return demoText(answer ? "Explain what the question is asking and why the answer is correct."
    : "Explain what the question is asking without giving away the answer.") +
    (selected ? "\n\n" + demoText("Focus on the selected text and explain how it fits.") + block("Selected text", selected) : "") +
    block("Question", question) + (answer ? block("Answer", answer) : "");
}
function assistantPreview(prompt) {
  return `<div class="aiPreview">
    <div class="assistantFan" aria-hidden="true">${assistants.map(name => `<span>${lookupLogo(name)}</span>`).join("")}</div>
    <h2>${demoText("Ask AI in Anki Desktop")}</h2>
    <p>${demoText("AI chats aren’t available in the browser demo. On desktop, you can ask any of these assistants about your card.")}</p>
    <div class="assistantNames">${assistants.map(name => `<span>${name}</span>`).join("")}</div>
    <section class="demoDraft"><header>${demoText("Prompt preview")}<button data-copy-prompt>${demoText("Copy prompt")}</button></header>
      <div>${esc(formatPrompt(prompt)).replace(/^\*\*([^\n]+?):\*\*$/gm, "<strong>$1:</strong>")}</div></section>
    <small>${demoText("Nothing has been sent.")}</small></div>`;
}
// Rank only the bundled examples. User-created cards never become search results.
let exampleIndex;
function searchPreview(query) {
  exampleIndex ??= sampleCollection().cards;
  const words = new Set(query.toLowerCase().match(/[\p{L}\p{N}]+/gu) || []);
  const matches = exampleIndex.map(card => {
    const terms = new Set(card.fields.join(" ").toLowerCase().match(/[\p{L}\p{N}]+/gu));
    const score = [...words].reduce((n, word) => n + (terms.has(word) && word.length > 2 ? word.length : 0), 0);
    return {card, score};
  }).filter(item => item.score).sort((a,b) => b.score - a.score);
  const items = [
    ["book", "Study guide", "Overview", "An introduction to the topic with key terms and examples."],
    ["school", "Open lessons", "Related concepts", "A step-by-step explanation of the ideas behind your search."],
    ["stack", "Practice library", "Review questions", "Practice questions and worked examples for your next study session."]
  ];
  return `<div class="searchPreview">
    <header>${lookupLogo(prefs.engine)}${prefs.engine}<span>${demoText("Simulated search")}</span></header>
    <h2>${esc(query)}</h2><p>${demoText("Sample results only. No live search was made.")}</p>
    ${items.map(([icon, source, title, description], i) => {
      const fields = matches[i]?.card.fields;
      return `<section><div>${ic(icon)}${demoText(source)}</div>
        <h3>${esc(fields?.[0] || demoText(title) + " · " + query)}</h3>
        <p>${esc(fields?.[1] || demoText(description))}</p></section>`;
    }).join("")}
    </div>`;
}
function drawLookup(focusPane = true) {
  const {pages, index} = session.lookup;
  const entry = pages[index];
  const workspace = $(".reviewWorkspace");
  const pane = $(".lookupPane") || document.createElement("aside");
  pane.className = "lookupPane";
  pane.tabIndex = -1;
  pane.setAttribute("aria-label", demoText("Look up"));
  const control = (name, icon, disabled = false) =>
    `<button aria-label="${demoText(name)}" data-control="${name}" ${disabled ? "disabled" : ""}>${ic(icon)}</button>`;
  pane.innerHTML = `<div class="lookupBar">
    ${control("Close", "close")}
    <form><input aria-label="${t("Search")}" placeholder="${demoText("Search the demo")}" ${prefs.webSearch ? "" : "readonly"}
      value="${esc(entry.prompt ? demoText("AI assistants") : entry.query)}"></form>
    ${control("Back","left",!index)}${control("Forward","right",index === pages.length-1)}${control("Reload","refresh")}
    </div><div class="lookupBody">${entry.prompt ? assistantPreview(entry.prompt) : searchPreview(entry.query)}</div>
    <div class="lookupGrip" role="separator" aria-label="${demoText("Resize lookup")}" aria-orientation="vertical" tabindex="0"></div>`;
  workspace.append(pane);
  const input = pane.querySelector("input");
  input.onfocus = () => input.select();
  input.form.onsubmit = e => {
    e.preventDefault();
    if (prefs.webSearch && input.value.trim()) visitLookup({query: input.value.trim()});
  };
  pane.onkeydown = e => e.stopPropagation();
  pane.onclick = e => {
    e.stopPropagation();
    const button = e.target.closest("button");
    if (!button || button.disabled) return;
    if (button.hasAttribute("data-copy-prompt")) return copyLookup(formatPrompt(entry.prompt), button);
    const action = button.dataset.control;
    if (action === "Close") return closeLookup();
    if (action === "Back" || action === "Forward") {
      const next = index + (action === "Back" ? -1 : 1);
      if (!pages[next]) return;
      session.lookup.index = next;
    }
    drawLookup();
  };
  const grip = pane.querySelector(".lookupGrip");
  const resize = width => {
    session.lookupWidth = Math.max(380, Math.min(width, workspace.clientWidth - 440));
    pane.style.width = session.lookupWidth + "px";
    companion.layout();
    grip.setAttribute("aria-valuenow", Math.round(session.lookupWidth));
  };
  resize(session.lookupWidth || 490);
  grip.onpointerdown = e => grip.setPointerCapture(e.pointerId);
  grip.onpointermove = e => {
    if (grip.hasPointerCapture(e.pointerId)) resize(workspace.getBoundingClientRect().right - e.clientX);
  };
  grip.onkeydown = e => {
    if (["ArrowLeft","ArrowRight"].includes(e.key)) resize(pane.offsetWidth + (e.key === "ArrowLeft" ? 16 : -16));
  };
  syncLookupLayout();
  if (focusPane || $(".webReview").inert) pane.focus({preventScroll: true});
}
function syncLookupLayout() {
  if (!session?.lookup || !$(".lookupPane")) return;
  $(".webReview").inert = innerWidth < 820;
}
window.addEventListener("resize", syncLookupLayout);
