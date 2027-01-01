document.body.classList.add(document.documentElement.dataset.baDesign === "native" ? "ba-native-bottom" : "ba-bottom");
const middle = document.getElementById("middle");
const counts = document.createElement("div");
counts.id = "ba-counts";
document.body.dataset.remaining = prefs.showRemaining;
let totals = [], current = -1, overlay = false, moreOpen = false;
window.baCounts = (numbers, active) => {
  totals = numbers;
  current = active;
  drawCounts(counts, totals, current);
  publishControls();
};
document.getElementById("outer").append(counts);
new ResizeObserver(() => {
  if (document.body.classList.contains("ba-native-bottom")) window.pycmd?.("better-review-height");
}).observe(document.getElementById("outer"));
window.baSyncBottomClass = () => {
  const isNative = document.documentElement.dataset.baDesign === "native";
  document.body.classList.toggle("ba-native-bottom", isNative);
  document.body.classList.toggle("ba-bottom", !isNative);
  drawCounts(counts, totals, current);
};
// Anki supplies rounded intervals in the application language. Preserve
// unknown formats and the original text so a language switch is reversible.
function intervalParts(text) {
  return text.replace(/[\u2066-\u2069]/g, "").trim().match(/^([<≤]?)\s*(\d+(?:[.,]\d+)?)\s*(.+?)$/u);
}
const reviewUnits = new Map();
for (const [unit, sample] of Object.entries(prefs.reviewUnits || {})) {
  const suffix = intervalParts(sample)?.[3];
  if (suffix) reviewUnits.set(suffix, reviewUnits.has(suffix) ? null : unit);
}
function reviewInterval(text) {
  if (prefs.lang === prefs.reviewLanguage) return text;
  const parts = intervalParts(text);
  const unit = parts && reviewUnits.get(parts[3]);
  return unit ? parts[1] + durationUnit(Number(parts[2].replace(",", ".")), unit) : text;
}
window.baSideButtons = (edit, more) => {
  prefs.showEditButton = edit;
  prefs.showMoreButton = more;
  document.querySelectorAll("#innertable .stat button").forEach((button, i) => {
    if (button.firstChild?.nodeType === Node.TEXT_NODE) {
      const arrow = button.firstChild.nodeValue.match(/[▼▾▲▴]/)?.[0];
      const glyph = i && arrow
        ? (moreOpen ? ({ "▼": "▲", "▾": "▴" }[arrow] || arrow) : ({ "▲": "▼", "▴": "▾" }[arrow] || arrow))
        : arrow;
      button.firstChild.nodeValue = t(i ? (moreOpen ? "Fewer options" : "More options") : "Edit") + (glyph ? " " + glyph : "");
    }
    if (i) {
      button.setAttribute("aria-haspopup", "menu");
      button.setAttribute("aria-expanded", String(moreOpen));
    }
    button.hidden = !(i ? more : edit);
    button.removeAttribute("title");
  });
  publishControls();
};
window.baMoreOpen = open => {
  moreOpen = !!open;
  window.baSideButtons(prefs.showEditButton, prefs.showMoreButton);
};
window.baReviewKeys = next => {
  prefs.keys = next;
  window.baSideButtons(prefs.showEditButton, prefs.showMoreButton);
};
window.baSideButtons(prefs.showEditButton, prefs.showMoreButton);
function updateButtons() {
  const ans = middle.querySelector("#ansbut");
  if (ans) {
    ans.removeAttribute("title");
    ans.firstChild.nodeValue = t("Show answer");
    const parts = ["new", "learn", "review"].map(k => ans.querySelector("." + k + "-count"));
    if (parts.every(Boolean))
      return window.baCounts(parts.map(part => part.textContent), parts.findIndex(part => part.querySelector("u")));
  }
  const buttons = middle.querySelectorAll("button[data-ease]");
  const labels = reviewRatings();
  if (buttons.length < 4) labels.splice(1, 1);
  buttons.forEach((button, i) => {
    button.closest("td").style.display = labels[i] ? "" : "none";
    if (labels[i]) button.firstChild.nodeValue = labels[i];
    const interval = button.querySelector(".nobold");
    if (interval?.firstChild?.nodeType === Node.TEXT_NODE) {
      interval.dataset.original ??= interval.textContent;
      interval.firstChild.nodeValue = reviewInterval(interval.dataset.original);
    }
    button.removeAttribute("title");
  });
  publishControls();
}
window.baPassFail = (enabled, lang = prefs.lang) => {
  if (prefs.lang !== lang) {
    prefs.lang = lang;
    window.baSideButtons(prefs.showEditButton, prefs.showMoreButton);
  }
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
  const sides = [...document.querySelectorAll("#innertable .stat button")].map((button, i) => ({
    label: button.textContent.trim(),
    hidden: button.hidden,
    ...(i ? {expanded: String(moreOpen)} : {})
  }));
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
