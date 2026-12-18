document.body.classList.add("ba-bottom");
const middle = document.getElementById("middle");
const counts = document.createElement("div");
counts.id = "ba-counts";
document.body.dataset.remaining = prefs.showRemaining;
window.baCounts = (numbers, active) => {
  counts.replaceChildren();
  for (const index of [2, 0, 1]) {
    const number = document.createElement(index === 2 ? "b" : "span");
    number.textContent = numbers[index];
    number.classList.toggle("current", index === active);
    if (counts.childNodes.length) counts.append(" · ");
    counts.append(number);
  }
};
document.getElementById("outer").append(counts);
function updateButtons() {
  const ans = middle.querySelector("#ansbut");
  if (ans) {
    ans.firstChild.nodeValue = t("Show answer");
    const parts = ["new", "learn", "review"].map(k => ans.querySelector("." + k + "-count"));
    if (parts.every(Boolean))
      window.baCounts(parts.map(part => part.textContent), parts.findIndex(part => part.querySelector("u")));
  }
  const buttons = middle.querySelectorAll("button[data-ease]");
  const labels = ratings();
  if (buttons.length < 4) labels.splice(1, 1);
  buttons.forEach((button, i) => {
    if (labels[i]) button.firstChild.nodeValue = labels[i];
    const action = ["again", "hard", "good", "easy"][Number(button.dataset.ease)-1];
    const keys = prefs.keys[action] || [];
    button.dataset.hint = keyLabel(keys[0]);
    button.title = keys.map(keyLabel).join(" / ");
  });
}
new MutationObserver(updateButtons).observe(middle, { childList: true, subtree: true });
updateButtons();
