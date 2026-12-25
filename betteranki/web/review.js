document.body.classList.add(document.documentElement.dataset.baDesign === "native" ? "ba-native-bottom" : "ba-bottom");
const middle = document.getElementById("middle");
const counts = document.createElement("div");
counts.id = "ba-counts";
document.body.dataset.remaining = prefs.showRemaining;
let totals = [], current = -1, overlay = false;
window.baCounts = (numbers, active) => {
  totals = numbers;
  current = active;
  drawCounts(counts, totals, current);
  publishControls();
};
document.getElementById("outer").append(counts);
window.baSyncBottomClass = () => {
  const isNative = document.documentElement.dataset.baDesign === "native";
  document.body.classList.toggle("ba-native-bottom", isNative);
  document.body.classList.toggle("ba-bottom", !isNative);
  drawCounts(counts, totals, current);
};
function sideTooltip(name) {
  const keys = prefs.keys?.[name] || [];
  return keys.map(keyLabel).join(" / ");
}
window.baSideButtons = (edit, more) => {
  prefs.showEditButton = edit;
  prefs.showMoreButton = more;
  document.querySelectorAll("#innertable .stat button").forEach((button, i) => {
    button.hidden = !(i ? more : edit);
    const tip = sideTooltip(i ? "more" : "edit");
    if (tip) button.title = tip;
    else button.removeAttribute("title");
  });
  publishControls();
};
window.baReviewKeys = next => {
  prefs.keys = next;
  window.baSideButtons(prefs.showEditButton, prefs.showMoreButton);
};
window.baSideButtons(prefs.showEditButton, prefs.showMoreButton);
function updateButtons() {
  const isNative = document.documentElement.dataset.baDesign === "native";
  const ans = middle.querySelector("#ansbut");
  if (ans) {
    ans.removeAttribute("title");
    if (!isNative) ans.firstChild.nodeValue = t("Show answer");
    const parts = ["new", "learn", "review"].map(k => ans.querySelector("." + k + "-count"));
    if (parts.every(Boolean))
      return window.baCounts(parts.map(part => part.textContent), parts.findIndex(part => part.querySelector("u")));
  }
  const buttons = middle.querySelectorAll("button[data-ease]");
  const labels = reviewRatings();
  if (buttons.length < 4) labels.splice(1, 1);
  buttons.forEach((button, i) => {
    button.closest("td").style.display = labels[i] ? "" : "none";
    if (labels[i] && (!isNative || prefs.passFail)) button.firstChild.nodeValue = labels[i];
    button.removeAttribute("title");
  });
  publishControls();
}
window.baPassFail = enabled => {
  prefs.passFail = enabled;
  updateButtons();
};
new MutationObserver(updateButtons).observe(middle, { childList: true, subtree: true });

// Anki still generates the actions, intervals, counts and timer. Its hidden
// document need not have a layout or receive animation frames.
function publishControls() {
  if (!overlay) return;
  const actions = [...middle.querySelectorAll("#ansbut, button[data-ease]")]
    .filter(button => button.closest("td").style.display !== "none")
    .map(button => ({
      ease: button.dataset.ease,
      label: button.firstChild.nodeValue,
      interval: button.querySelector(".nobold")?.textContent
    }));
  if (!actions.length) return;
  const sides = [...document.querySelectorAll("#innertable .stat button")].map(button =>
    ({label:button.textContent.trim(), title:button.title, hidden:button.hidden}));
  pycmd("better-controls:" + JSON.stringify({
    actions, sides, totals, current, remaining:document.body.dataset.remaining
  }));
}
window.baPetBar = enabled => {
  if (overlay === enabled) return;
  overlay = enabled;
  publishControls();
};
const timer = document.getElementById("time");
if (timer) new MutationObserver(publishControls).observe(timer, {childList:true, subtree:true, characterData:true});
updateButtons();
window.baPetBar(prefs.showPet && prefs.petPages !== "other");
