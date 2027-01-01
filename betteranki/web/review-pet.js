// Keep the pet, its landing surfaces and the card on one opaque WebEngine
// surface. A transparent sibling view can composite as a solid black strip.
window.baPet = studyPet(true, {suspended:prefs.deferPet});
const bar = document.createElement("ba-review-bar");
bar.id = "ba-review-bar";
const root = bar.attachShadow({mode:"open"});
const barStyleId = () => document.documentElement.dataset.baDesign === "native" ? "ba-native-button-style" : "ba-button-style";
const barStyle = document.createElement("style");
barStyle.id = "ba-shadow-style";
function syncBarStyle() {
  const tpl = document.getElementById(barStyleId()) || document.getElementById("ba-button-style");
  const css = tpl?.content.querySelector("style")?.textContent || "";
  if (barStyle.textContent !== css) barStyle.textContent = css;
}
syncBarStyle();
root.append(barStyle);
const panel = document.createElement("div");
root.append(panel);
panel.className = "ba-bottom";
panel.innerHTML = `<div id="outer"><div id="innertable">
  <div class="stat"><button data-command="edit"></button></div>
  <div id="middle"></div>
  <div class="stat"><button data-command="more" aria-haspopup="menu" aria-expanded="false"></button></div>
</div><div id="ba-counts"></div></div>`;
const middle = root.getElementById("middle");
let barTarget = null, barRevision = 0;
function barFits(target) {
  return !target || (Math.abs(innerWidth - target[0]) <= 1 && Math.abs(innerHeight - target[1]) <= 1);
}
function measureButtons() {
  if (!bar.isConnected || bar.style.visibility === "hidden") return;
  const boxes = [...middle.children].map(button => button.getBoundingClientRect());
  if (!boxes[0]?.width) return;
  const height = innerHeight - boxes[0].top;
  const edges = boxes.flatMap(r => [r.left,r.right]);
  window.baPet.buttons(innerWidth, height, edges);
  if (document.documentElement.hasAttribute("data-ba-settings")) {
    pycmd("better-pet-bar:" + JSON.stringify({width:innerWidth, height, edges}));
  }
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
  if (!button) return;
  if (button.dataset.command === "more") {
    const r = button.getBoundingClientRect();
    pycmd("better-more:" + JSON.stringify([r.left, r.top, r.right, r.bottom]));
    return;
  }
  pycmd(button.dataset.command);
});
window.baReviewControls = ({actions,sides,totals,current,remaining}, target, readyToken) => {
  const mount = !bar.isConnected;
  if (Array.isArray(target) && target.length === 2) barTarget = target;
  if (mount) {
    bar.style.visibility = "hidden";
    document.body.append(bar);
  }
  panel.dataset.remaining = remaining;
  for (const [i,button] of root.querySelectorAll(".stat button").entries()) {
    button.textContent = sides[i]?.label || "";
    button.removeAttribute("title");
    button.hidden = sides[i]?.hidden ?? true;
    if (sides[i]?.expanded != null) button.setAttribute("aria-expanded", sides[i].expanded);
  }
  drawCounts(root.getElementById("ba-counts"), totals, current);
  // Timer ticks must preserve hover, focus and a mouse press in progress.
  const waiting = bar.style.visibility === "hidden";
  const signature = JSON.stringify(actions);
  const ack = () => {
    if (readyToken != null) {
      requestAnimationFrame(() => requestAnimationFrame(() => pycmd("better-pet-bar-ready:" + readyToken)));
    }
  };
  if (!mount && middle.dataset.actions === signature) {
    if (!waiting) ack();
    return;
  }
  middle.dataset.actions = signature;
  middle.replaceChildren(...actions.map(({ease,label,interval}) => {
    const button = document.createElement("button");
    if (ease) button.dataset.ease = ease;
    else button.id = "ansbut";
    button.dataset.command = ease ? "ease" + ease : "ans";
    button.textContent = label;
    if (interval) {
      const time = document.createElement("span");
      time.className = "nobold";
      time.textContent = interval;
      button.append(time);
    }
    return button;
  }));
  if (!waiting) {
    measureButtons();
    ack();
    return;
  }
  if (barFits(barTarget)) {
    bar.style.visibility = "";
    measureButtons();
    ack();
    return;
  }
  const rev = ++barRevision;
  (async () => {
    for (let frame = 0; frame < 12; frame++) {
      if (rev !== barRevision || !bar.isConnected) return;
      if (barFits(barTarget)) break;
      await new Promise(requestAnimationFrame);
    }
    if (rev !== barRevision || !bar.isConnected) return;
    bar.style.visibility = "";
    measureButtons();
    ack();
  })();
};
window.baHideReviewControls = () => {
  ++barRevision;
  barTarget = null;
  bar.style.visibility = "";
  bar.remove();
};

// Anki replaces #qa and hides it while MathJax typesets the answer.
// Keep the displaced question in its old position until the same paint
// that exposes the answer. Ordinary synchronous flips need no extra frame.
const reviewCard = document.getElementById("qa");
let heldFront;
new MutationObserver(records => {
  if (reviewCard.style.opacity !== "0") {
    heldFront?.remove();
    heldFront = null;
    return;
  }
  if (heldFront) return;
  const swap = records.find(r => r.removedNodes.length &&
    Array.from(r.addedNodes).some(node => node.matches?.("script[data-ba-answer]")));
  if (!swap) return;
  const front = heldFront = document.createElement("div");
  requestAnimationFrame(() => {
    if (heldFront !== front) return;
    front.id = "ba-held-front";
    front.inert = true;
    const box = reviewCard.getBoundingClientRect();
    Object.assign(front.style, {
      position:"fixed", left:box.left + "px", top:box.top + "px",
      width:box.width + "px", margin:"0", pointerEvents:"none"
    });
    front.append(...swap.removedNodes);
    front.querySelectorAll("script,style,link,iframe,object,embed,audio,video").forEach(el => el.remove());
    front.querySelectorAll("[id]").forEach(el => el.removeAttribute("id"));
    reviewCard.before(front);
  });
}).observe(reviewCard, {childList:true, attributeFilter:["style"]});

// Emphasize a simple front on both sides, without rebuilding a template
// or moving its answer divider, media, scripts or interactive elements.
let answerSide = false;
window.baStyleQuestion = (answer = answerSide) => {
  answerSide = answer;
  const qa = document.getElementById("qa");
  if (!qa) return;
  const prompt = qa.querySelector(":scope > [data-ba-prompt]");
  if (document.documentElement.dataset.baDesign !== "still") {
    if (prompt?.dataset.baPrompt === "wrapped") prompt.replaceWith(...prompt.childNodes);
    else prompt?.removeAttribute("data-ba-prompt");
    return;
  }
  if (prompt || (answer && !qa.querySelector(":scope > #answer"))) return;
  const nodes = [];
  for (const node of qa.childNodes) {
    if (node.id === "answer") break;
    if (node.nodeType === Node.TEXT_NODE && node.textContent.trim()) nodes.push(node);
    if (node.nodeType === Node.ELEMENT_NODE && !node.matches("style,script,link,template")) nodes.push(node);
  }
  if (nodes.length !== 1) return;
  const [front] = nodes;
  if (front.nodeType === Node.TEXT_NODE) {
    const span = document.createElement("span");
    span.dataset.baPrompt = "wrapped";
    front.before(span);
    span.append(front);
  } else if (front.matches(":is(p,div):not([style],[class],[id])") && !front.childElementCount) {
    front.dataset.baPrompt = "block";
  }
};

window.baReviewSettings = next => {
  window.baStyleQuestion();
  syncBarStyle();
  requestAnimationFrame(measureButtons);
  prefs = next;
  window.baPet.refresh();
  const isNative = document.documentElement.dataset.baDesign === "native";
  const trail = document.getElementById("ba-trail");
  if (trail) trail.hidden = isNative;
  const gear = document.getElementById("ba-settings");
  const nativeGear = document.getElementById("ba-native-gear");
  if (!prefs.hideStudyNav) {
    gear?.remove();
    nativeGear?.remove();
    return;
  }
  const label = ({it:"Impostazioni",es:"Ajustes",fr:"Réglages",pt:"Configurações",de:"Einstellungen",hu:"Beállítások",pl:"Ustawienia"})[prefs.lang] || "Settings";
  if (isNative) {
    gear?.remove();
    if (!nativeGear) {
      const button = document.createElement("button");
      button.id = "ba-native-gear";
      button.ariaLabel = label;
      button.title = label;
      button.innerHTML = ic("settings");
      button.onclick = () => pycmd("better-settings");
      document.body.append(button);
    }
    return;
  }
  nativeGear?.remove();
  if (!gear) {
    const button = document.createElement("button");
    button.id = "ba-settings";
    button.ariaLabel = label;
    button.innerHTML = ic("settings");
    button.onclick = () => pycmd("better-settings");
    trail?.append(button);
  }
};
window.baReviewSettings(prefs);
