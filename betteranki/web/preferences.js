const keyActions = {
  deck: ["Study this deck", "deck"], home: ["Study from All decks", "home"],
  back: ["Go back"], find: ["Find a deck"], sync: ["Sync"],
  show: ["Show answer", "question"], again: ["Again", "answer"], hard: ["Hard", "answer"],
  good: ["Good", "answer"], easy: ["Easy", "answer"]
};
const categories = ["General", "Study", "Shortcuts", "MCP server"];
let category = "General", recording;
const actionName = name => keyActions[name] ? t(keyActions[name][0]) : pathOf(name.slice(5)) || t("Missing deck");
function keyCaps(binding) {
  if (!binding) return "";
  // A literal plus can itself be the final key of a combination.
  const parts = binding.split(/\+(?=.)/);
  return parts.map(part => `<kbd>${esc(part === "+" ? "+" : keyLabel(part))}</kbd>`).join("");
}
function bindingRow(name) {
  const keys = prefs.keys[name];
  const label = esc(actionName(name));
  return `<div class="binding"><span>${label}</span>${[0, 1].map(i =>
    `<button data-record="${name}" data-slot="${i}" aria-label="${label} · ${i+1}">${keyCaps(keys[i])}</button>`
  ).join("")}${name.startsWith("deck:") ? `<button data-remove-key="${name}" aria-label="${t("Remove")}">${ic("close")}</button>` : ""}</div>`;
}
function keySettings() {
  return `${Object.keys(keyActions).map(bindingRow).join("")}
    <div class="line"><h3>${t("Study a specific deck")}</h3>
    <button data-picker="binding">${ic("plus")}${t("Choose deck")}</button></div>
    ${Object.keys(prefs.keys).filter(k => k.startsWith("deck:")).map(bindingRow).join("")}`;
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
  if (!prefs.keys[name]) saveKeys(name, []);
  listen(document.querySelector(`[data-record="${name}"]`));
}
function chord(e) {
  if (["Control","Meta","Shift","Alt","AltGraph","Dead","Process"].includes(e.key)) return "";
  const key = e.key === " " ? "Space" : e.key.length === 1 ? e.key.toUpperCase() : e.key.replace(/^Arrow/, "");
  return [(prefs.mac ? e.ctrlKey : e.metaKey) && "Meta", (prefs.mac ? e.metaKey : e.ctrlKey) && "Ctrl",
    e.altKey && "Alt", e.shiftKey && "Shift", key].filter(Boolean).join("+");
}
function captureKey(e) {
  e.preventDefault();
  e.stopImmediatePropagation();
  const key = chord(e);
  if (!key || e.repeat) return;
  const {name, slot, button} = recording;
  stopRecording();
  if (e.key === "Escape") return;
  const keys = [...prefs.keys[name]];
  if (["Backspace", "Delete"].includes(e.key)) keys.splice(slot, 1);
  else {
    const context = keyActions[name]?.[1];
    for (const [other, values] of Object.entries(prefs.keys)) {
      const scope = keyActions[other]?.[1];
      if (context && scope && context !== scope) continue;
      if (values.some((v,i) => v === key && (other !== name || i !== slot))) {
        button.classList.add("keyError");
        button.setAttribute("aria-invalid", "true");
        button.setAttribute("aria-describedby", "keyStatus");
        $("#keyStatus").textContent = keyLabel(key) + " · " + t("Already assigned to") + " " + actionName(other);
        return;
      }
    }
    keys[slot] = key;
  }
  saveKeys(name, keys.filter(Boolean));
}
function drawSettings(reset = false) {
  const dialog = $("#preferences");
  const y = reset ? 0 : dialog.querySelector(".settings")?.scrollTop;
  stopRecording();
  dialog.innerHTML = `<div class="prefWindow"><div class="prefNav"><h1>${t("Settings")}</h1>
    ${categories.map(c => `<button data-category="${c}" aria-pressed="${category===c}">${t(c)}</button>`).join("")}</div>
    <div class="prefContent"><div class="line"><h2>${t(category)}</h2>
      <button data-close-settings aria-label="${t("Close")}">${ic("close")}</button></div>
      ${category === "Shortcuts" ? `<div class="keyGuide">
        <p class="keyHelp">${t("Click a slot and press a shortcut. Backspace clears it. Esc cancels.")}</p>
        <div role="status" id="keyStatus"></div>
      </div>` : ""}
      <div class="settings">${settings()}</div>
    </div></div>`;
  dialog.querySelector(".settings").scrollTop = y || 0;
  if (dialog.open) revealCategory(dialog);
}
function revealCategory(dialog) {
  dialog.querySelector(".prefNav [aria-pressed=true]").scrollIntoView({block:"nearest", inline:"nearest"});
}
function openSettings() {
  pinsExpanded = false;
  let dialog = $("#preferences");
  if (!dialog) {
    dialog = document.createElement("dialog");
    dialog.id = "preferences";
    dialog.setAttribute("aria-label", t("Settings"));
    $("#swiss").prepend(dialog);
    dialog.onclose = () => {
      stopRecording();
      dialog.remove();
      if (!dirty && !saving) render(true);
    };
  }
  drawSettings(true);
  dialog.showModal();
  revealCategory(dialog);
}
