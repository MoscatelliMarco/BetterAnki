// Keep the pet, its landing surfaces and the card on one opaque WebEngine
// surface. A transparent sibling view can composite as a solid black strip.
window.baPet = studyPet(true, {suspended:prefs.deferPet});
const bar = document.createElement("ba-review-bar");
bar.id = "ba-review-bar";
const root = bar.attachShadow({mode:"open"});
root.append(document.getElementById("ba-button-style").content.cloneNode(true));
const panel = document.createElement("div");
root.append(panel);
panel.className = "ba-bottom";
panel.innerHTML = `<div id="outer"><div id="innertable">
  <div class="stat"><button data-command="edit"></button></div>
  <div id="middle"></div>
  <div class="stat"><button data-command="more"></button></div>
</div><div id="ba-counts"></div></div>`;
const middle = root.getElementById("middle");
function measureButtons() {
  if (!bar.isConnected) return;
  const boxes = [...middle.children].map(button => button.getBoundingClientRect());
  if (!boxes[0]?.width) return;
  window.baPet.buttons(innerWidth, innerHeight - boxes[0].top, boxes.flatMap(r => [r.left,r.right]));
}
new ResizeObserver(measureButtons).observe(bar);
// A prepared WebView can still report its hidden size when the first
// controls arrive. Transfer the throw only after measuring the visible row.
window.baMeasureReviewBar = async (width, height) => {
  for (let frame = 0; frame < 4; frame++) {
    if (Math.abs(innerWidth - width) <= 1 && Math.abs(innerHeight - height) <= 1) break;
    await new Promise(requestAnimationFrame);
  }
  measureButtons();
};
root.addEventListener("click", event => {
  const button = event.target.closest("button");
  if (button) pycmd(button.dataset.command);
});
window.baReviewControls = ({actions,sides,totals,current,remaining}) => {
  const mount = !bar.isConnected;
  if (mount) document.body.append(bar);
  panel.dataset.remaining = remaining;
  for (const [i,button] of root.querySelectorAll(".stat button").entries()) {
    button.textContent = sides[i]?.label || "";
    button.title = sides[i]?.title || "";
  }
  drawCounts(root.getElementById("ba-counts"), totals, current);
  // Timer ticks must preserve hover, focus and a mouse press in progress.
  const signature = JSON.stringify(actions);
  if (!mount && middle.dataset.actions === signature) return;
  middle.dataset.actions = signature;
  middle.replaceChildren(...actions.map(({ease,label,interval,title}) => {
    const button = document.createElement("button");
    if (ease) button.dataset.ease = ease;
    else button.id = "ansbut";
    button.dataset.command = ease ? "ease" + ease : "ans";
    button.title = title;
    button.textContent = label;
    if (interval) {
      const time = document.createElement("span");
      time.className = "nobold";
      time.textContent = interval;
      button.append(time);
    }
    return button;
  }));
  measureButtons();
};
window.baHideReviewControls = () => bar.remove();
window.baReviewSettings = next => {
  prefs = next;
  window.baPet.refresh();
  const gear = document.getElementById("ba-settings");
  if (!prefs.hideStudyNav) return gear?.remove();
  if (!gear) {
    const button = document.createElement("button");
    button.id = "ba-settings";
    button.ariaLabel = ({it:"Impostazioni",es:"Ajustes",fr:"Paramètres",pt:"Configurações",de:"Einstellungen",hu:"Beállítások",pl:"Ustawienia"})[prefs.lang] || "Settings";
    button.innerHTML = ic("settings");
    button.onclick = () => pycmd("better-settings");
    document.getElementById("ba-trail").append(button);
  }
};
window.baReviewSettings(prefs);
