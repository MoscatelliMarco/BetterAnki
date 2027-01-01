const keyActions = {
  deck: ["Study this deck", "deck"], home: ["Study from All decks", "home"],
  back: ["Go back"], find: ["Find a deck or tag"], sync: ["Sync"],
  show: ["Show answer", "question"], again: ["Again", "answer"], hard: ["Hard", "answer"],
  good: ["Good", "answer"], easy: ["Easy", "answer"],
  togglePet: ["Toggle study pet"],
  toggleStudyNav: ["Hide navigation bar while studying"],
  toggleMCP: ["Toggle MCP server"]
};
const reviewCardActions = {
  edit: ["Edit card"],
  more: ["Toggle more options"],
  flag1: ["Red flag"],
  flag2: ["Orange flag"],
  flag3: ["Green flag"],
  flag4: ["Blue flag"],
  flag5: ["Pink flag"],
  flag6: ["Turquoise flag"],
  flag7: ["Purple flag"],
  buryCard: ["Bury card"],
  resetCard: ["Reset card"],
  setDueDate: ["Set due date"],
  suspendCard: ["Suspend card"],
  options: ["Options"],
  cardInfo: ["Card info"],
  previousCardInfo: ["Previous card info"],
  markNote: ["Mark note"],
  buryNote: ["Bury note"],
  suspendNote: ["Suspend note"],
  createCopy: ["Create copy"],
  deleteNote: ["Delete note"],
  replayAudio: ["Replay audio"],
  pauseAudio: ["Pause audio"],
  audioBack: ["Audio"],
  audioForward: ["Audio"],
  recordVoice: ["Record own voice"],
  replayVoice: ["Replay own voice"],
  autoAdvance: ["Auto advance"]
};
Object.assign(keyActions, reviewCardActions);
const categories = ["General", "Study", "Shortcuts", "MCP server"];
if (prefs.uiSizes) {
  keyActions.sizeUp = ["Increase interface size"];
  keyActions.sizeDown = ["Decrease interface size"];
}
if (!prefs.browser && prefs.voice) {
  categories.splice(2, 0, "Voice");
  keyActions.voiceSession = ["Toggle voice assistant"];
  keyActions.voiceWake = ["Toggle wake phrase"];
}
let category = "General", recording, shortcutQuery = "";
const assistants = ["ChatGPT", "Claude", "Gemini", "Grok", "DeepSeek", "Copilot", "Muse", "Qwen"];
const pairHelp = "You can use the same shortcut for both actions. Selected text takes priority. With no selection, the whole card is used.";
const expandedProviders = new Set();
let shortcutNotice = [];
const foldShortcutText = s => String(s ?? "").normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
function shortcutWords(query = shortcutQuery) {
  return foldShortcutText(query).trim().split(/\s+/).filter(Boolean);
}
function matchesShortcut(text, words) {
  if (!words.length) return true;
  const folded = foldShortcutText(text);
  return words.every(word => folded.includes(word));
}
function highlightShortcut(text, words) {
  const source = String(text ?? "");
  if (!words.length || !source) return esc(source);
  // Map normalized matches back to the original letters, including combining accents.
  const folded = foldShortcutText(source);
  const hits = new Uint8Array(folded.length);
  for (const word of words) {
    for (let i = folded.indexOf(word); i >= 0; i = folded.indexOf(word, i + 1))
      hits.fill(1, i, i + word.length);
  }
  let offset = 0, html = "", chunk = "", marked = false;
  const flush = () => {
    if (!chunk) return;
    html += marked ? `<mark>${esc(chunk)}</mark>` : esc(chunk);
    chunk = "";
  };
  for (const match of source.matchAll(/.\p{M}*/gsu)) {
    const length = foldShortcutText(match[0]).length;
    const hit = hits.subarray(offset, offset + length).includes(1);
    if (hit !== marked) {
      flush();
      marked = hit;
    }
    chunk += match[0];
    offset += length;
  }
  flush();
  return html;
}
function checkShortcuts() {
  const changed = new Set(shortcutNotice.map(([name]) => name.split(":")[1]));
  category = "Shortcuts";
  shortcutQuery = "";
  drawSettings(true);
  const target = [...document.querySelectorAll("[data-shortcut-group]")]
    .find(el => changed.has(el.dataset.shortcutGroup));
  if (target) {
    target.scrollIntoView({block:"start", container:"nearest"});
    target.focus({preventScroll:true});
  }
}
function lookupSettings() {
  if (prefs.browser) return "";
  function group(key, label, hint, summary, contents) {
    if (!prefs[key]) expandedProviders.delete(key);
    const open = expandedProviders.has(key);
    return `<div class="prefToggle"><span><label for="${key}">${t(label)}</label> ${infoButton(hint)}</span>
      <div class="pinActions">${prefs[key] ? `<button data-providers="${key}" aria-controls="${key}List" aria-expanded="${open}">${summary} ${ic("down")}</button>` : ""}
        <input id="${key}" type="checkbox" role="switch" data-toggle-pref="${key}" ${prefs[key] ? "checked" : ""}>
      </div></div>
      ${prefs[key] ? `<div class="providerList" id="${key}List" ${open ? "" : "inert"}><div>${contents}</div></div>` : ""}`;
  }
  const badge = name => `<img alt="" src="${prefs.providerIcons[name]}">`;
  const choices = (key, values) => `<div class="choices">${values.map(value =>
    `<button data-pref="${key}" data-value="${value}" aria-pressed="${prefs[key] === value}">${badge(value)}${value}</button>`).join("")}</div>`;
  const selected = assistants.filter(name => prefs["also"+name]);
  const summary = selected.length === 1 ? selected[0] : t("Selected") + " · " + fmt(selected.length);
  const notice = category === "Study" && shortcutNotice.length
    ? `<div class="shortcutNotice" role="status">${t("Shortcuts cleared due to conflicts")} · ${fmt(shortcutNotice.length)}
       <button type="button" data-check-shortcuts>${t("Check shortcuts")}</button></div>` : "";
  return group("webSearch", "Allow web searches", "Search selected text or just the question.", prefs.engine,
    choices("engine", prefs.engines)) +
    group("askAI", "Ask an LLM", "Choose which assistants appear in the menu. Drafts include the question, supported images and the answer once revealed. Images can upload before you send.",
      summary, `<div class="choices">${assistants.map(name =>
        `<button data-extra="${name}" aria-pressed="${!!prefs["also"+name]}">${badge(name)}${name}</button>`).join("")}</div>`) + notice;
}
function lookupKeys(words = []) {
  if (prefs.browser) return "";
  const groups = [];
  if (prefs.webSearch) groups.push(["web", t("Search the web")]);
  if (prefs.askAI) {
    for (const name of assistants)
      if (prefs["also"+name]) groups.push([name, t("Ask {name}").replace("{name}", name)]);
  }
  return groups.map(([id, label]) => {
    const names = ["lookup:"+id+":selection", "lookup:"+id+":card"];
    const visible = words.length
      ? names.filter(name => matchesShortcut(label + " " + bindingLabel(name), words))
      : names;
    if (!visible.length) return "";
    const heading = words.length ? highlightShortcut(label, words) : esc(label);
    return `<div class="line" data-shortcut-group="${id}" tabindex="-1"><h3>${heading} ${infoButton(pairHelp)}</h3></div>
    ${visible.map(name => bindingRow(name, words)).join("")}`;
  }).join("");
}
function lookupLabel(name) {
  const [, target, scope] = name.split(":");
  const label = target === "web" ? t("Search") : target;
  return label + " · " + t(scope === "selection" ? "Selected text" : "Whole card");
}
function actionName(name) {
  if (name.startsWith("lookup:")) return lookupLabel(name);
  if (!keyActions[name]) return pathOf(name.slice(5)) || t("Missing deck");
  const [label] = keyActions[name];
  const offset = {audioBack: -5, audioForward: 5}[name];
  if (typeof offset === "number") return t(label) + " " + (offset > 0 ? "+" : "") + durationUnit(offset, "second");
  return t(label);
}
function keyCaps(binding) {
  if (!binding) return "";
  // A literal plus can itself be the final key of a combination.
  const parts = binding.split(/\+(?=.)/);
  return parts.map(part => `<kbd>${esc(part === "+" ? "+" : keyLabel(part))}</kbd>`).join("");
}
function bindingLabel(name) {
  const rating = prefs.passFail && {again:"Fail", good:"Pass"}[name];
  return rating ? t(rating) : actionName(name);
}
function bindingRow(name, words = []) {
  const keys = prefs.keys[name] || [];
  const rawLabel = bindingLabel(name);
  const label = esc(rawLabel);
  const display = words.length ? highlightShortcut(rawLabel, words) : label;
  return `<div class="binding"><span>${display}</span>${[0, 1].map(i =>
    `<button data-record="${name}" data-slot="${i}" aria-label="${label} · ${i+1}">${keyCaps(keys[i])}</button>`
  ).join("")}${name.startsWith("deck:") ? `<button data-remove-key="${name}" aria-label="${t("Remove")}">${ic("close")}</button>` : ""}</div>`;
}
function keySettings() {
  const words = shortcutWords();
  const cardSet = new Set(Object.keys(reviewCardActions));
  const actions = Object.keys(keyActions)
    .filter(name => !cardSet.has(name) && (!prefs.passFail || !["hard", "easy"].includes(name)))
    .filter(name => matchesShortcut(bindingLabel(name), words));
  const cardActions = Object.keys(reviewCardActions)
    .filter(name => matchesShortcut(bindingLabel(name), words));
  const lookupHtml = lookupKeys(words);
  const deckActions = Object.keys(prefs.keys)
    .filter(k => k.startsWith("deck:") && matchesShortcut(bindingLabel(k), words));
  const parts = [];
  if (actions.length) parts.push(actions.map(name => bindingRow(name, words)).join(""));
  if (cardActions.length) {
    parts.push(`<div class="line"><h3>${t("Card actions")}</h3></div>
    ${cardActions.map(name => bindingRow(name, words)).join("")}`);
  }
  if (lookupHtml) parts.push(lookupHtml);
  if (!words.length || deckActions.length) {
    parts.push(`<div class="line"><h3>${t("Study a specific deck")}</h3>
    <button data-picker="binding">${ic("plus")}${t("Choose deck")}</button></div>
    ${deckActions.map(name => bindingRow(name, words)).join("")}`);
  }
  return parts.join("") || `<div class="empty">${t("No shortcuts found")}</div>`;
}
function updateShortcutSearch(value) {
  shortcutQuery = value;
  const container = $("#preferences .settings");
  if (!container || category !== "Shortcuts") return;
  hideDay();
  stopRecording();
  container.innerHTML = keySettings();
  container.scrollTop = 0;
}
function stopRecording() {
  if (!recording) return;
  const {name, slot, button} = recording;
  button.removeEventListener("blur", stopRecording);
  recording = null;
  button.innerHTML = keyCaps(prefs.keys[name]?.[slot]);
  button.classList.remove("listening");
  rpc("recording", {active:false});
}
function listen(button) {
  stopRecording();
  const previous = $(".binding .keyError");
  if (previous) {
    previous.classList.remove("keyError");
    previous.removeAttribute("aria-invalid");
    previous.removeAttribute("aria-describedby");
  }
  recording = {button, name:button.dataset.record, slot:Number(button.dataset.slot)};
  button.focus();
  button.classList.add("listening");
  button.textContent = t("Press keys…");
  $("#keyStatus").textContent = "";
  rpc("recording", {active:true});
  button.addEventListener("blur", stopRecording, {once:true});
}
function saveKeys(name, keys) {
  if (keys === null) delete prefs.keys[name];
  else prefs.keys[name] = keys;
  rpc("keys", {name, keys});
  drawSettings();
}
function addDeckBinding(id) {
  const name = "deck:" + id;
  if (shortcutQuery && !matchesShortcut(bindingLabel(name), shortcutWords())) shortcutQuery = "";
  if (!prefs.keys[name]) saveKeys(name, []);
  listen(document.querySelector(`[data-record="${name}"]`));
}
function captureKey(e) {
  e.preventDefault();
  e.stopImmediatePropagation();
  const key = chord(e);
  if (!key || e.repeat) return;
  const {name, slot, button} = recording;
  stopRecording();
  if (e.key === "Escape") return;
  const keys = [...(prefs.keys[name] || [])];
  if (["Backspace", "Delete"].includes(e.key)) keys.splice(slot, 1);
  else {
    const context = keyActions[name]?.[1];
    for (const [other, values] of Object.entries(prefs.keys)) {
      if (other !== name && name.startsWith("lookup:") && other.startsWith(name.slice(0, name.lastIndexOf(":")+1))) continue;
      const scope = keyActions[other]?.[1];
      if (context && scope && context !== scope) continue;
      if (values.some((v,i) => v === key && (other !== name || i !== slot))) {
        button.classList.add("keyError");
        button.setAttribute("aria-invalid", "true");
        button.setAttribute("aria-describedby", "keyStatus");
        // Keep the active slot under the pointer when the error wraps at larger sizes.
        const top = button.getBoundingClientRect().top;
        $("#keyStatus").textContent = keyLabel(key) + " · " + t("Already assigned to") + " " + actionName(other);
        button.closest(".settings").scrollTop += button.getBoundingClientRect().top - top;
        return;
      }
    }
    keys[slot] = key;
  }
  saveKeys(name, keys.filter(Boolean));
}
function drawSettings(reset = false) {
  // The tooltip can be the panel's next sibling. Dismiss it before outerHTML
  // moves focus, or focusout removes the insertion point mid-replacement.
  hideDay();
  if (category !== "Study") shortcutNotice = [];
  if (category !== "Shortcuts") shortcutQuery = "";
  const dialog = $("#preferences");
  dialog.setAttribute("aria-label", t("Settings"));
  const y = reset ? 0 : dialog.querySelector(".settings")?.scrollTop;
  stopRecording();
  const searchBar = category === "Shortcuts"
    ? `<label class="search shortcutSearch">${ic("search")}<input type="search" id="shortcutSearch" placeholder="${esc(t("Search shortcuts"))}" aria-label="${esc(t("Search shortcuts"))}" value="${esc(shortcutQuery)}" autocomplete="off" spellcheck="false"></label>`
    : "";
  const markup = `<div class="prefWindow"><div class="prefNav"><h1>${t("Settings")}</h1>
    ${categories.map(c => `<button data-category="${c}" aria-pressed="${category===c}">${t(c)}</button>`).join("")}</div>
    <div class="prefContent"><div class="line"><h2>${t(category)}</h2>${searchBar}
      <button data-close-settings aria-label="${t("Close")}">${ic("close")}</button></div>
      ${category === "Shortcuts" || (category === "Voice" && voiceTab === "Behavior") ? `<div class="keyGuide">
        <div role="status" id="keyStatus"></div>
      </div>` : ""}
      <div class="settings">${settings()}</div>
    </div></div>`;
  // Keep the live pet mounted while the settings controls are redrawn.
  const panel = dialog.querySelector(".prefWindow");
  // The settings reply replaces the clicked control before its first paint.
  const toggled = !reset && panel && [...panel.querySelectorAll("[role=switch]")]
    .find(input => input.checked !== input.defaultChecked);
  const restoreFocus = toggled && toggled === document.activeElement;
  if (panel) panel.outerHTML = markup;
  else dialog.insertAdjacentHTML("afterbegin", markup);
  if (toggled) {
    const key = toggled.dataset.voice ? "voice" : toggled.dataset.mcp ? "mcp" : "toggle-pref";
    const next = dialog.querySelector(`[data-${key}="${CSS.escape(toggled.getAttribute("data-" + key))}"]`);
    if (next?.checked === toggled.checked) next.classList.add("switching");
    if (restoreFocus) next?.focus({preventScroll: true});
  }
  if (category === "Shortcuts" && prefs.keyChanges?.length) {
    const changes = prefs.keyChanges;
    const status = dialog.querySelector("#keyStatus");
    status.textContent = t("Shortcuts cleared due to conflicts") + " · " + fmt(changes.length);
    for (const [name, key, owner] of changes) {
      const row = document.createElement("div");
      row.textContent = keyLabel(key) + " · " + actionName(name) + " → " + t("kept for") + " " + actionName(owner);
      status.append(row);
    }
    prefs.keyChanges = [];
    rpc("seenKeyChanges", {changes});
  }
  dialog.querySelector(".settings").scrollTop = y || 0;
  if (dialog.open) {
    revealCategory(dialog);
    const overCard = $("#swiss").classList.contains("nativeStudy");
    companion.settings(overCard || category === "Study" ? dialog : null);
  }
}
function revealCategory(dialog) {
  dialog.querySelector(".prefNav [aria-pressed=true]").scrollIntoView({ container: "nearest", block:"nearest", inline:"nearest"});
}
function closeSettings() {
  const dialog = $("#preferences");
  if (!dialog.dataset.reviewToken) return dialog.close();
  // Keep the preview on screen until the reviewer has drawn its replacement.
  if (dialog.inert) return;
  dialog.inert = true;
  stopRecording();
  pycmd("better-resume:" + dialog.dataset.reviewToken + ":" + JSON.stringify(companion.previewState()));
}
function openSettings(overlay) {
  pinsExpanded = false;
  let dialog = $("#preferences");
  if (dialog && (overlay || dialog.inert || dialog.dataset.reviewToken)) {
    dialog.onclose = null;
    if (dialog.open) dialog.close();
    dialog.remove();
    dialog = null;
  }
  if (!dialog) {
    dialog = document.createElement("dialog");
    dialog.id = "preferences";
    dialog.setAttribute("aria-label", t("Settings"));
    $("#swiss").prepend(dialog);
    if (overlay) {
      dialog.dataset.reviewToken = overlay.token;
      dialog.oncancel = event => {
        event.preventDefault();
        closeSettings();
      };
    }
    // Move the live popover back before the dialog hides its children.
    // The asynchronous close event can arrive a paint later.
    const leavePreview = () => companion.settings($("#studyEditor")?.open ? $("#studyEditor") : null);
    let detached = false;
    if (!overlay) dialog.addEventListener("beforetoggle", event => {
      if (event.newState !== "closed") return;
      leavePreview();
      detached = true;
    });
    dialog.onclose = () => {
      shortcutNotice = [];
      shortcutQuery = "";
      stopRecording();
      dialog.remove();
      if (!overlay) rpc("settingsOpen", {open:false});
      if (overlay) return;
      if (!detached) leavePreview();
      if (prefs.design === "native") {
        $("#swiss").classList.remove("nativeStudy");
        return;
      }
      if (!dirty && !saving && !$("#studyEditor")?.open) render(true);
    };
  }
  if (!overlay) rpc("settingsOpen", {open:true});
  shortcutQuery = "";
  drawSettings(true);
  dialog.showModal();
  if (category === "Voice" && voiceTab === "History") refreshVoiceHistory();
  // Let Tab enter the controls without highlighting General on opening Study.
  dialog.focus({preventScroll:true});
  if (overlay) companion.previewReview(dialog, overlay.petPreview, overlay.studying);
  else companion.settings($("#studyEditor")?.open || category === "Study" ? dialog : null);
  revealCategory(dialog);
}

function petSettings() {
  const words = petWords();
  const sounds = {
    en:["Pet sound effects","Short sounds for petting, bumps, digging, jumps and study reactions."],
    it:["Effetti sonori dell’animaletto","Brevi suoni per coccole, urti, scavi, salti e reazioni allo studio."],
    es:["Sonidos de la mascota","Sonidos breves al acariciar, chocar, cavar, saltar o reaccionar a tus respuestas."],
    fr:["Sons du compagnon","Sons brefs pour les caresses, les chocs, les trous creusés, les sauts et les réactions aux réponses."],
    pt:["Sons da mascote","Sons breves ao receber carinho, bater, cavar, saltar ou reagir às respostas."],
    de:["Geräusche des Lernbegleiters","Kurze Töne beim Streicheln, Anstoßen, Graben, Springen und als Reaktion auf Antworten."],
    hu:["A tanulótárs hangjai","Rövid hangok simogatás, ütközés, ásás és ugrás közben, valamint a válaszaidra."],
    pl:["Dźwięki zwierzaka","Krótkie dźwięki przy głaskaniu, zderzeniach, kopaniu, skokach i reakcjach na odpowiedzi."]
  };
  const [soundLabel,soundTip] = sounds[prefs.lang] || sounds.en;
  const open = expandedProviders.has("showPet");
  const choice = (key, label, values) => `<div class="petChoice"><span>${label}</span>
    <div class="choices" role="group" aria-label="${label}">${values.map(value =>
      `<button data-pref="${key}" data-value="${value}" aria-pressed="${value === prefs[key]}">${words[value]}</button>`
    ).join("")}</div></div>`;
  return `<div class="prefToggle"><span><label for="showPet">${words.title}</label> ${infoButton(words.help)}</span>
    <div class="pinActions">${prefs.showPet ? `<button data-providers="showPet" aria-controls="petList" aria-expanded="${open}">${words[prefs.pet]} ${ic("down")}</button>` : ""}
    <input type="checkbox" id="showPet" role="switch" data-toggle-pref="showPet" ${prefs.showPet ? "checked" : ""}></div></div>
    ${prefs.showPet ? `<div id="petList" class="providerList" ${open ? "" : "inert"}><div>
      <div class="choices">${["cat","dog","bird"].map(kind => `<button data-pref="pet" data-value="${kind}" aria-pressed="${kind === prefs.pet}">${petArt(kind)}${words[kind]}</button>`).join("")}</div>
      ${choice("petSize", words.size, Object.keys(petSizes))}
      ${choice("petPages", words.pages, ["all","study","other"])}
      <div class="prefToggle"><span><label for="petSpeech">${words.talk}</label> ${infoButton(words.talkTip)}</span>
        <input type="checkbox" id="petSpeech" data-toggle-pref="petSpeech" ${prefs.petSpeech ? "checked" : ""}></div>
      <div class="prefToggle"><span><label for="petSounds">${soundLabel}</label> ${infoButton(soundTip)}</span>
        <input type="checkbox" id="petSounds" data-toggle-pref="petSounds" ${prefs.petSounds ? "checked" : ""}></div>
    </div></div>` : ""}`;
}
