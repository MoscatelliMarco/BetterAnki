document.body.classList.add("ba-bottom");
const middle = document.getElementById("middle");
const counts = document.createElement("div");
counts.id = "ba-counts";
counts.hidden = !prefs.showRemaining;
document.getElementById("outer").append(counts);
function updateButtons() {
  const ans = middle.querySelector("#ansbut");
  if (ans) {
    ans.firstChild.nodeValue = t("Show answer");
    const nums = ["review", "new", "learn"].map(k => ans.querySelector("." + k + "-count")?.textContent);
    counts.textContent = "";
    if (nums[0]) {
      const b = document.createElement("b");
      b.textContent = nums[0];
      counts.append(b, "   ·   " + nums[1] + "   ·   " + nums[2]);
    }
  }
  const buttons = middle.querySelectorAll("button[data-ease]");
  if (buttons.length === 4) buttons.forEach((b, i) => (b.firstChild.nodeValue = ratings()[i]));
}
new MutationObserver(updateButtons).observe(middle, { childList: true, subtree: true });
updateButtons();
