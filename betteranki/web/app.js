let screen = "Decks",
  data,
  busy = false,
  seq = 0,
  timer,
  streak = 0;
let dashboardSignature;
const waiting = new Map();
function rpc(action, params = {}) {
  return new Promise((resolve, reject) => {
    const id = ++seq;
    waiting.set(id, { resolve, reject });
    pycmd("ba:" + JSON.stringify({ id, action, params }));
  });
}
function toast(text, error = false) {
  $("#message")?.remove();
  const msg = document.createElement("div");
  msg.id = "message";
  msg.textContent = text;
  msg.setAttribute("role", error ? "alert" : "status");
  $("#swiss").append(msg);
  clearTimeout(timer);
  timer = setTimeout(() => msg.remove(), error ? 7500 : 4000);
}
const errors = {
  empty: "The first field is empty.",
  conflict: "This note changed. Reload it before saving.",
  invalidDeck: "Choose a regular deck.",
  cloze: "Check the cloze fields.",
  busy: "Wait for sync to finish"
};
window.addEventListener("unhandledrejection", e => toast(t(errors[e.reason.message] ?? e.reason.message)));
function dropdown(key, value, choices) {
  const label = s => (key === "model" ? esc(s) : t(s));
  return `<div class="dropdown"><button class="range" data-drop="${key}" aria-expanded="false"><span>${label(
    choices.find(([id]) => id === value)?.[1]
  )}</span>${ic("right")}</button>
 <div class="dropmenu" hidden>${choices
   .map(
     ([id, text]) =>
       `<button data-choice="${id}" class="${id === value ? "selected" : ""}">${label(text)}</button>`
   )
   .join("")}</div></div>`;
}
function closeMenus() {
  document.querySelectorAll(".dropmenu").forEach(el => {
    el.hidden = true;
    el.previousElementSibling.setAttribute("aria-expanded", "false");
  });
}
function settings() {
  const options = [
    [
      "language",
      "Language",
      [
        ["auto", "Auto"],
        ["en", "English"],
        ["it", "Italiano"],
        ["es", "Español"],
        ["fr", "Français"],
        ["pt", "Português"],
        ["de", "Deutsch"],
        ["hu", "Magyar"],
        ["pl", "Polski"]
      ]
    ],
    [
      "theme",
      "Theme",
      [
        ["system", "System"],
        ["dark", "Dark"],
        ["light", "Light"]
      ]
    ],
    [
      "icon",
      "App icon",
      [
        ["match", "Match theme"],
        ["light", "Light"],
        ["dark", "Dark"],
        ["default", "Default Anki"]
      ]
    ],
    [
      "autoSyncMinutes",
      "Automatic sync",
      [["never", "Never"], ["5", "5 min"], ["15", "15 min"], ["60", "60 min"]]
    ]
  ];
  return `<div class="page settings">
 <h1>${t("Settings")}</h1>
 ${options
   .map(
     ([k, label, options]) =>
       `<section><h3>${t(label)}</h3><div class="choices">${options
         .map(
           ([v, name]) =>
             `<button data-pref="${k}" data-value="${v}" aria-pressed="${v === prefs[k]}">${
               k === "icon" && v !== "default"
                 ? `<img src="${prefs.icons[v === "match" ? (prefs.dark ? "dark" : "light") : v]}" alt="">`
                 : ""
             }${t(name)}</button>`
         )
         .join("")}</div></section>`
   )
   .join("")}
 ${[
   ["showRecents", "Show recent decks"],
   ["showRemaining", "Show remaining cards"],
   ["hideStudyNav", "Hide navigation bar while studying"]
 ].map(([key, label]) =>
   `<label class="prefToggle"><span>${t(label)}</span><input type="checkbox" data-toggle-pref="${key}" ${prefs[key] ? "checked" : ""}></label>`
 ).join("")}
 <button class="github" data-native="github" ${prefs.github ? "" : "disabled"} title="${t(
    prefs.github ? "View code on GitHub" : "Link coming soon"
  )}">${ic("star")} ${t("Star on GitHub")} ${ic("up")}</button></div>`;
}
function render(preserve = false) {
  hideDay();
  if (!data) return;
  const y = preserve ? $(".screen")?.scrollTop : 0;
  const html = { Decks: home, Stats: details, Browse: browserPage, Add: addPage, Settings: settings }[
    screen
  ]();
  $(".startup")?.remove();
  updateNav(screen, streak, busy);
  if (!$(".screen"))
    $("#swiss").insertAdjacentHTML("beforeend", '<div class="screen"></div><dialog id="popup"></dialog>');
  $(".screen").innerHTML = html;
  theme();
  $(".screen").scrollTop = y || 0;
  if (screen === "Browse") {
    drawResults();
    drawEditor();
  }
  if (screen === "Add") initFields();
  if (screen === "Stats") $(".heat")?.scrollTo(1e6, 0);
}
function navigate(name) {
  if (name === "Sync") return rpc("sync");
  if (!data) return;
  if (name === "Decks" && screen === name) return;
  if (name === "Browse" && screen === name) {
    if (narrowBrowse.matches && canLeave()) {
      showPanel("list");
      search(false);
    }
    return;
  }
  if (name === "Add" && name === screen) return;
  if (!canLeave()) return;
  editToken++;
  searchToken++;
  clearTimeout(searchTimer);
  screen = name;
  edit = null;
  result = null;
  if (name === "Add") edit = blank();
  if (name === "Stats" && scope) {
    const loading = getStats();
    render();
    return loading;
  }
  if (name === "Stats") {
    statsHistory = data.history;
  }
  if (name === "Browse") mobilePanel = "list";
  render();
  if (name === "Browse") return search(false);
}
let starting = false;
async function study(id) {
  if (starting) return;
  if (id === "auto") {
    const available = d => d.counts.some(Boolean);
    const d = roots.find(available);
    if (!d) return toast(t("No cards due"));
    id = d.id;
  }
  starting = true;
  try {
    await rpc("study", { id });
  } finally {
    starting = false;
  }
}
document.addEventListener("change", e => {
  const key = e.target.dataset.togglePref;
  if (key) rpc("pref", { name: key, value: e.target.checked });
});
async function click(e) {
  const el = e.target.closest("button"),
    d = el?.dataset;
  if (!e.target.closest(".dropdown")) closeMenus();
  if (!el) {
    if (e.target === $("#popup")) $("#popup").close();
    else
      e.target
        .closest("[data-row]")
        ?.querySelector(".name")
        .click();
    return;
  }
  if (d.history) return moveHistory(Number(d.history));
  if (d.view) return navigate(d.view);
  if ("createDeck" in d) return newDeckDialog();
  if (d.native)
    return rpc("native", {
      name: d.native,
      card: edit?.id,
      search: result?.search,
      selectAll: selectAll && !!result?.total
    });
  if (d.pref) return rpc("pref", { name: d.pref, value: d.value });
  if (d.start) return study(d.start);
  if (d.opts) return rpc("native", { name: "options", deck: d.opts });
  if (d.expand) return toggleTree(el);
  if (d.picker) return pickDeck(d.picker);
  if ("dismiss" in d) return $("#popup").close();
  if ("deck" in d) {
    if (el.closest("dialog")) {
      $("#popup").close();
      if (modalKind === "scope") {
        historyEnd.Stats = 0;
        scope = d.deck;
        getStats();
        render(true);
      } else {
        if (edit.id && edit.deck !== d.deck) dirty = true;
        edit.deck = d.deck;
        const btn = $('[data-picker="edit"]');
        btn.title = pathOf(d.deck);
        btn.querySelector("span").textContent = btn.title;
      }
    } else if (el.closest("aside")) {
      changeFilter({ deck: d.deck, page: 0 });
    } else study(d.deck);
    return;
  }
  if (d.drop) {
    const menu = el.nextElementSibling,
      show = menu.hidden;
    closeMenus();
    if (show) {
      el.setAttribute("aria-expanded", "true");
      menu.hidden = false;
      menu.classList.toggle(
        "upward",
        el.getBoundingClientRect().bottom + menu.offsetHeight > innerHeight &&
          el.getBoundingClientRect().top > innerHeight / 2
      );
      menu.querySelector(".selected")?.focus({ preventScroll: true });
    }
    return;
  }
  if ("choice" in d) {
    const key = el.closest(".dropdown").firstElementChild.dataset.drop;
    closeMenus();
    if (key === "period") {
      historyEnd.Stats = 0;
      period = +d.choice;
      render(true);
    }
    if (key === "model" && edit.model !== d.choice && canLeave()) {
      edit = blank(d.choice, edit.deck);
      render();
    }

    return;
  }
  if ("toggle" in d) {
    if (narrowBrowse.matches) return showPanel(mobilePanel === "filters" ? "list" : "filters");
    collapsed = !collapsed;
    const browser = $(".browser");
    browser.classList.add("sliding");
    browser.dataset.sidebar = collapsed ? "collapsed" : "expanded";
    browser.querySelector("aside").inert = collapsed;
    clearTimeout(browser.slideTimer);
    browser.slideTimer = setTimeout(() => browser.classList.remove("sliding"), 230);
    el.setAttribute("aria-expanded", !collapsed);
  }
  if ("back" in d) {
    if (canLeave()) {
      showPanel("list");
      search(false);
    }
    return;
  }
  if ("mode" in d) return switchField(el);
  if ("state" in d) changeFilter({ state: d.state, page: 0 });
  if (d.order) changeFilter({ sort: d.order, desc: d.order === filters.sort && !filters.desc, page: 0 });
  if (d.page) changeFilter({ page: filters.page + Number(d.page) });
  if (d.card) return openCard(d.card, true);
  if ("reload" in d) openCard(edit.id);
  if (d.format) {
    el.closest(".field")
      .querySelector("[contenteditable]")
      .focus();
    document.execCommand(d.format);
  }
  if ("save" in d) saveNote();
}
document.addEventListener("click", click);
document.addEventListener("input", e => {
  if (e.target.id === "lookup") drawPicker();
  if (e.target.matches(".search input")) {
    query = e.target.value;
    $(".rows").innerHTML = treeRows("home", opened, query);
  }
});
document.addEventListener("keydown", e => {
  const menu = $(".dropmenu:not([hidden])");
  if (menu || $("#popup")?.open) {
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopImmediatePropagation();
      if (menu) {
        menu.previousElementSibling.focus();
        closeMenus();
      } else $("#popup").close();
    }
    if (e.key === "Enter" && e.target.id === "lookup") $(".options .name:not(:disabled)")?.click();
    if (["ArrowDown", "ArrowUp"].includes(e.key)) {
      e.preventDefault();
      const items = [
        ...document.querySelectorAll(
          menu ? ".dropmenu:not([hidden]) button" : ".options button:not(.twisty):not(:disabled)"
        )
      ];
      items[
        (items.indexOf(e.target) + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length
      ]?.focus();
    }
    return;
  }
  if ((e.ctrlKey || e.metaKey) && e.key === "Enter" && edit) {
    e.preventDefault();
    saveNote();
    return;
  }
  if (
    e.target.matches("input,textarea,select,[contenteditable=true]") ||
    e.metaKey ||
    e.altKey ||
    e.ctrlKey ||
    e.repeat
  )
    return;
  if (e.key === "Escape" && screen === "Browse" && narrowBrowse.matches && mobilePanel !== "list") {
    if (canLeave()) {
      showPanel("list");
      search(false);
    }
    return;
  }
  const target = { d: "Decks", a: "Add", b: "Browse", t: "Stats", y: "Sync", Escape: "Decks" }[e.key];
  if (target) navigate(target);
  else if (e.key === "s" && screen === "Decks") study("auto");
});
window.BA = {
  resolve({ id, value, error }) {
    const p = waiting.get(id);
    waiting.delete(id);
    if (error) p?.reject(Error(error));
    else p?.resolve(value);
  },
  update(snapshot) {
    const { revision, ...dashboard } = snapshot;
    const signature = JSON.stringify(dashboard);
    const sameDashboard = signature === dashboardSignature;
    const sameRevision = revision === data?.revision;
    data = snapshot;
    dashboardSignature = signature;
    if (sameDashboard && (sameRevision || !["Browse", "Stats"].includes(screen))) return;
    indexTree();
    streak = streaks(series(data.history, 0))[0];
    if (!decks.has(filters.deck)) filters.deck = "";
    if (!decks.has(scope)) scope = "";
    if (sameDashboard && screen === "Browse") return search(false, true);
    if (sameDashboard && screen === "Stats" && !scope) return;
    if (screen === "Stats") return getStats();
    if (!dirty && !saving && !$("#popup")?.open) {
      render(true);
      if (screen === "Browse") search(false);
    }
  },
  settings(p) {
    prefs = p;
    render(true);
  },
  navigate,
  async prepare({ target, token }) {
    try {
      await navigate(target);
    } finally {
      if (screen === target) {
        void $(".screen").offsetHeight;
        await document.fonts.ready;
        requestAnimationFrame(() => requestAnimationFrame(() => pycmd("better-page:" + token)));
      }
    }
  },
  toast,
  message: key => toast(t(key)),
  syncError(reason) {
    toast(t("Sync failed") + " · " + reason, true);
  },
  sync(active) {
    busy = active;
    showSync(active);
  }
};
theme();
$("#swiss").insertAdjacentHTML("afterbegin",
  `<div class="startup"><img alt="" src="${prefs.icons[prefs.dark ? "dark" : "light"]}">Anki</div>`
);
