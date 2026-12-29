/* Interactive bridge for BetterAnki extras inside Anki's native DeckBrowser
   and Overview pages. Reuses art.js, locales.js, shared.js and xp.js. */
(() => {
  let seq = 0;
  const waiting = new Map();
  let facts = prefs.facts || [];
  let currentFact = null;
  let factRequest = 0;
  let shownThisRound = new Set();
  const recentFacts = [...(prefs.factHistory || [])];
  let overviewHistoryEnd = 0;
  let deckHistoryEnd = 0;
  let overviewData = null;
  let lastOverviewSig = null;
  let nativeOverviewCounts = null;
  let nativeStudyButton = null;
  let data = null;

  function ensurePopup() {
    let dlg = document.getElementById("popup");
    if (!dlg) {
      dlg = document.createElement("dialog");
      dlg.id = "popup";
      dlg.className = "ba-native-dialog";
      dlg.onclick = e => {
        if (e.target === dlg) dlg.close();
      };
      document.body.append(dlg);
    }
    return dlg;
  }

  function rpc(action, params = {}) {
    return new Promise((resolve, reject) => {
      const id = ++seq;
      waiting.set(id, { resolve, reject });
      pycmd("ba-native:" + JSON.stringify({ id, action, params }));
    });
  }

  window.baNativeResolve = ({ id, value, error }) => {
    const p = waiting.get(id);
    waiting.delete(id);
    if (!p) return;
    if (error) p.reject(Error(error));
    else p.resolve(value);
  };

  function gammaWeight(alpha) {
    const d = alpha - 1 / 3;
    while (true) {
      const x = Math.sqrt(-2 * Math.log(1 - Math.random())) * Math.cos(2 * Math.PI * Math.random());
      const v = (1 + x / Math.sqrt(9 * d)) ** 3;
      if (v > 0 && Math.log(Math.random()) < x * x / 2 + d * (1 - v + Math.log(v))) return d * v;
    }
  }

  function selectFact() {
    if (!facts.length) return;
    const activeIds = new Set(facts.map(f => f.id));
    const recentActive = recentFacts.filter(id => activeIds.has(id));
    const historyLimit = Math.min(50, Math.floor(facts.length / 2));
    const cutoff = Math.max(0, recentActive.length - historyLimit);
    const excluded = new Set(recentActive.slice(cutoff));
    const available = facts.filter(f => !excluded.has(f.id));
    let eligible = available.filter(f => !shownThisRound.has(f.id));
    if (!eligible.length) {
      shownThisRound.clear();
      eligible = available;
    }
    const weights = eligible.map(f => gammaWeight(f.alpha));
    let draw = Math.random() * weights.reduce((s, w) => s + w, 0);
    let idx = 0;
    while (idx < weights.length - 1 && draw >= weights[idx]) draw -= weights[idx++];
    currentFact = eligible[idx];
    shownThisRound.add(currentFact.id);
    recentFacts.push(currentFact.id);
    if (recentFacts.length > 50) recentFacts.shift();
    rpc("factShown", { id: currentFact.id }).catch(() => {});
  }

  async function refreshFactRanks() {
    const req = ++factRequest;
    if (!prefs.showFacts) {
      facts = [];
      currentFact = null;
      return;
    }
    try {
      const ranked = await rpc("fact");
      if (req !== factRequest) return;
      facts = ranked || [];
      if (!currentFact && facts.length) {
        selectFact();
        renderTop();
      }
    } catch {}
  }

  function pathOf(id) {
    return data?.deckNames?.[id]?.replaceAll("::", " › ") ?? "";
  }
  function leafOf(id) {
    const name = data?.deckNames?.[id] ?? "";
    return name.split("::").at(-1) ?? "";
  }
  function dueText(n) {
    return t(n === 1 ? "1 due" : "{n} due").replace("{n}", fmt(n));
  }

  function chipGroup(ids, title, iconName) {
    const items = (ids || []).filter(id => data?.deckNames?.[id]);
    if (!items.length) return "";
    return `<div class="ba-native-strip-group">
      <div class="ba-native-label">${ic(iconName)}${esc(t(title))}</div>
      <div class="ba-native-chips">${items.map(id => {
        const due = data.deckCounts?.[id] ?? 0;
        const tip = pathOf(id);
        return `<button type="button" class="ba-native-chip" data-ba-deck="${esc(id)}" data-deck-tip="${esc(tip)}">
          <span>${esc(leafOf(id))}</span>${due ? `<b>${esc(dueText(due))}</b>` : ""}
        </button>`;
      }).join("")}</div></div>`;
  }

  function renderTop() {
    const slot = document.getElementById("ba-native-top-slot");
    if (!slot || !data) return;
    const pinned = prefs.showPinned ? chipGroup(prefs.pins, "Pinned", "pin") : "";
    const recent = prefs.showRecents ? chipGroup(data.recent, "Recent", "clock") : "";
    const parts = [];
    if (pinned || recent) {
      parts.push(`<div class="ba-native-section ba-native-top"><div class="ba-native-card">${pinned}${recent}</div></div>`);
    }
    for (const html of [nativeXpCard(), nativeFactCard()]) {
      if (html) parts.push(`<div class="ba-native-section ba-native-top">${html}</div>`);
    }
    if (!parts.length) {
      slot.innerHTML = "";
      slot.hidden = true;
      return;
    }
    slot.hidden = false;
    slot.innerHTML = parts.join("");
    renderFactPreview();
  }

  function nativeXpCard() {
    if (!prefs.showXP || !data?.xp) return "";
    const { level, total, floor, next, daily } = data.xp;
    const rank = currentRank();
    const title = t(xpRanks[rank]);
      const task = t({
      new: "Study {n} new cards",
      reviews: "Complete {n} reviews",
      practice: "Complete {n} learning or relearning steps",
      minutes: "Study for {n} minutes"
    }[daily.kind]).replace("{n}", fmt(daily.target));
    const done = daily.progress >= daily.target;
    return `<div class="ba-native-xp">
      <button type="button" class="ba-native-xp-btn" data-xp aria-haspopup="dialog">
        ${leaderArt(rank)}
        <span class="ba-native-xp-info">
          <span class="ba-native-xp-line">${esc(t("Level"))} ${fmt(level)}<b>${fmt(total)} XP</b></span>
          <strong>${esc(title)}</strong>
          ${xpMeter(total - floor, next - floor, title)}
          <span>${esc(t("{n} XP to next level").replace("{n}", fmt(next - total)))}</span>
        </span>
      </button>
      <button type="button" class="ba-native-xp-btn ba-native-xp-daily" data-challenges aria-haspopup="dialog">
        <span class="ba-native-xp-info">
          <span class="ba-native-xp-line">${esc(t("Daily challenge"))}<b>+${daily.bonus} XP</b></span>
          <strong>${esc(task)}</strong>
          ${xpMeter(daily.progress, daily.target, task)}
          <span class="ba-native-xp-line">${fmt(daily.progress)} / ${fmt(daily.target)}${done ? `<b class="ba-native-xp-done">${ic("check")}${esc(t("Completed"))}</b>` : ""}</span>
        </span>
      </button>
    </div>`;
  }

  function nativeFactCard() {
    if (!prefs.showFacts || !facts.length) return "";
    if (!currentFact) selectFact();
    if (!currentFact) return "";
    return `<div class="ba-native-card ba-native-fact">
      <div class="ba-native-fact-body">
        <div class="ba-native-label">${esc(t("Fun fact"))}</div>
        <p aria-live="polite">${esc(currentFact.text)}</p>
      </div>
      <button type="button" class="ba-native-fact-refresh" data-next-fact aria-label="${esc(t("Show another fun fact"))}" title="${esc(t("Show another fun fact"))}">${ic("refresh")}</button>
    </div>`;
  }

  function renderFactPreview() {
    const p = document.querySelector(".ba-native-fact p");
    if (p && currentFact) {
      if (typeof showPreview === "function") showPreview(p, currentFact.preview, currentFact.text);
      else p.textContent = currentFact.text;
    }
  }

  function renderActivityBlock(history, size, end, pagerAttr, showStatsLink = false) {
    const future = history.future || [];
    const days = overviewDays(history, size, end);
    const offset = (dateAgo(history.today, end + days.length - 1).getUTCDay() + 6) % 7;
    const cols = Math.ceil((days.length + offset) / 7);
    let cells = "<i></i>".repeat(offset);
    let months = "";
    let prevMonth = "";
    days.forEach((r, i) => {
      const j = i + offset;
      const n = end + days.length - 1 - i;
      const d = dateAgo(history.today, n);
      if (!(j % 7) && d.getUTCMonth() !== prevMonth) {
        const label = dateText(history.today, n, { month: "short" });
        prevMonth = d.getUTCMonth();
        const partial = !months && d.getUTCDate() > 14;
        if (n - end >= 11) {
          months += `<span class="${partial ? "partial" : ""}" style="grid-column:${j / 7 + 1}">${esc(label)}</span>`;
        }
      }
      const date = dateText(history.today, n, { dateStyle: "medium" });
      const details = end < 0
        ? dueText(r[0]) + " · ≈ " + timeStr(r[1])
        : fmt(r[0]) + " " + t(singularCount(r[0]) ? "review" : "reviews") + (r[1] > 0 ? " · " + timeStr(r[1]) : "");
      cells += `<i class="ba-native-cell cell" style="--pct:${shade(r[0])}%" data-date="${esc(date)}" data-details="${esc(details)}" aria-label="${esc(date + " · " + details)}"></i>`;
    });
    const hasPrev = end < 0 || history.rows.some(([day, reviews]) => {
      const first = dateAgo(history.today, end + 2 * size - 1).toISOString().slice(0, 10);
      const last = dateAgo(history.today, end + size).toISOString().slice(0, 10);
      return reviews > 0 && day >= first && day <= last;
    });
    const hasNext = end > 0 || (future.at(-1)?.[0] ?? 0) > -end;
    const totalReviews = days.reduce((s, r) => s + r[0], 0);
    const range = dateText(history.today, end + days.length - 1) + " – " + dateText(history.today, end);
    const week = overviewDays(history, 7, 0);
    const today = week.at(-1);
    const wkRevs = week.reduce((s, r) => s + r[2], 0);
    const wkPass = week.reduce((s, r) => s + r[3], 0);
    const bottomMets = end < 0
      ? [
          [fmt(totalReviews), "Due"],
          [timeStr(days.reduce((s, r) => s + r[1], 0)), "Time forecast"],
          [fmt(Math.round(totalReviews / size * 10) / 10), "Reviews per day"],
          [fmt(Math.max(...days.map(r => r[0]))), "Most reviews in one day"]
        ]
      : [
          [fmt(today[0]), "Reviews today"],
          [fmt(today[8]), "Cards studied"],
          [timeStr(today[1]), "Study time today"],
          [pct(wkPass, wkRevs), "7-day recall"]
        ];
    const scale = [0, 18, 37, 57, 78, 100].map(n => `<i style="--pct:${n}%"></i>`).join("");
    const statsBtn = showStatsLink
      ? `<button type="button" class="ba-native-stats-link" data-ba-stats>${esc(t("Statistics"))} ${ic("up")}</button>`
      : "";
    return `<div class="ba-native-activity">
      <div class="ba-native-activity-head">
        <h4>${esc(t(end < 0 ? "Scheduled reviews" : "Review activity"))}<small>${esc(range)}</small></h4>
        ${statsBtn}
      </div>
      <div class="ba-native-heat-scroll">
        <div class="ba-native-months" style="--cols:${cols}">${months}</div>
        <div class="ba-native-heat" style="--cols:${cols}">${cells}</div>
      </div>
      <div class="ba-native-legend">
        <span>${esc(end < 0 ? dueText(totalReviews) : fmt(totalReviews) + " " + t("reviews"))}</span>
        <span class="ba-native-pager">
          <button type="button" ${pagerAttr}="-1" ${hasPrev ? "" : "disabled"} aria-label="${esc(t("Previous"))}">${ic("left")}</button>
          <button type="button" ${pagerAttr}="1" ${hasNext ? "" : "disabled"} aria-label="${esc(t("Next"))}">${ic("right")}</button>
        </span>
        <span class="ba-native-legend-scale">${esc(t("Less"))} ${scale} ${esc(t("More"))}</span>
      </div>
      <div class="ba-native-today-mets">${bottomMets.map(([val, k]) =>
        `<div><b>${val}</b><span>${esc(t(k))}</span></div>`).join("")}</div>
    </div>`;
  }

  function nativeHeatmapCard() {
    if (!data?.history) return "";
    const future = data.history.future || [];
    if (deckHistoryEnd < 0 && -deckHistoryEnd - 365 >= (future.at(-1)?.[0] ?? 0)) {
      deckHistoryEnd = 0;
    }
    return `<div class="ba-native-card">${renderActivityBlock(data.history, 365, deckHistoryEnd, "data-ba-deck-hist", true)}</div>`;
  }

  function syncStudiedToday() {
    const el = document.getElementById("studiedToday");
    if (!el || !data?.history) return;
    if (el.dataset.baOrig === undefined) el.dataset.baOrig = el.innerHTML;
    else el.innerHTML = el.dataset.baOrig;
    const today = overviewDays(data.history, 1, 0)[0];
    if (!today) return;
    const reviews = today[0], ms = today[1], cards = today[8];
    if (!reviews || !cards || reviews === cards) return;
    const oldAvg = ms / reviews / 1000;
    const newAvg = ms / cards / 1000;
    let replacedCount = false;
    let replacedAvg = false;
    const numRe = /\d[\d.,\u00a0\u202f ]*\d|\d/g;
    const nodes = [];
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    for (let node; (node = walker.nextNode()); ) nodes.push(node);
    for (const node of nodes) {
      node.nodeValue = node.nodeValue.replace(numRe, raw => {
        const trimmed = raw.trim();
        const digits = trimmed.replace(/\D/g, "");
        if (!replacedCount && !/[.,]\d{1,2}$/.test(trimmed) && digits === String(reviews)) {
          replacedCount = true;
          const lead = raw.slice(0, raw.indexOf(trimmed));
          const trail = raw.slice(raw.indexOf(trimmed) + trimmed.length);
          const groupSep = trimmed.match(/[\s\u00a0\u202f.,](?=\d{3}(?:\D|$))/)?.[0];
          const formatted = groupSep
            ? String(cards).replace(/\B(?=(\d{3})+(?!\d))/g, groupSep)
            : fmt(cards);
          return lead + formatted + trail;
        }
        const avgMatch = trimmed.match(/^\d+([.,])(\d{1,2})$/);
        if (avgMatch && !replacedAvg) {
          const val = parseFloat(trimmed.replace(",", "."));
          if (Math.abs(val - oldAvg) <= 0.15) {
            replacedAvg = true;
            const lead = raw.slice(0, raw.indexOf(trimmed));
            const trail = raw.slice(raw.indexOf(trimmed) + trimmed.length);
            return lead + newAvg.toFixed(avgMatch[2].length).replace(".", avgMatch[1]) + trail;
          }
        }
        return raw;
      });
    }
  }

  function renderBottom() {
    const slot = document.getElementById("ba-native-bottom-slot");
    if (!slot || !data) return;
    const heat = nativeHeatmapCard();
    slot.hidden = !heat;
    slot.innerHTML = heat ? `<div class="ba-native-section">${heat}</div>` : "";
    syncStudiedToday();
  }

  // Native Deck Overview renderer (used on Anki's overview page).
  const DAY = 86400000;
  const pct = (n, d) =>
    d ? (n / d).toLocaleString(locale(), { style: "percent", minimumFractionDigits: 1, maximumFractionDigits: 1 }) : "—";
  const timeStr = ms =>
    ms > 0 && ms < 60000
      ? Math.max(1, Math.round(ms / 1000)) + "s"
      : ms >= 3600000
      ? Math.floor(ms / 3600000) + "h " + Math.floor((ms / 60000) % 60) + "m"
      : Math.round(ms / 60000) + " min";
  function shade(c) {
    return !c ? 0 : c < 50 ? 18 : c < 125 ? 37 : c < 250 ? 57 : c < 400 ? 78 : 100;
  }
  function dateAgo(today, n) {
    return new Date(Date.parse(today + "T00:00:00Z") - n * DAY);
  }
  function dateText(today, n, opts = { day: "numeric", month: "short" }) {
    return new Intl.DateTimeFormat(locale(), { ...opts, timeZone: "UTC" }).format(dateAgo(today, n));
  }
  function overviewDays(history, size, end) {
    if (end < 0) {
      const scheduled = new Map((history.future || []).map(([day, count, ms]) => [day, [count, ms]]));
      return Array.from({ length: size }, (_, i) => scheduled.get(-end - size + i + 1) ?? [0, 0]);
    }
    const byDay = new Map((history.rows || []).map(([d, ...rest]) => [d, rest]));
    return Array.from({ length: size }, (_, i) =>
      byDay.get(dateAgo(history.today, end + size - i - 1).toISOString().slice(0, 10)) ?? Array(9).fill(0)
    );
  }
  const toughestHint = "Top 5% across all decks by the share of Again ratings in each card’s last 20 scheduled reviews, using available reviews for newer cards. Ties favor more reviews. Cards without lapses are excluded.";
  function captureNativeOverview() {
    const orig = document.getElementById("ba-native-overview-orig");
    if (!orig) return;
    if (!nativeStudyButton) {
      nativeStudyButton = orig.querySelector("#study");
    }
    if (!nativeOverviewCounts) {
      const readCell = cls => {
        const el = orig.querySelector("." + cls);
        if (!el) return { html: "0", zero: true };
        const text = el.textContent.trim();
        const bury = el.nextElementSibling?.classList.contains("bury-count")
          ? el.nextElementSibling.outerHTML
          : "";
        return { html: esc(text) + bury, zero: text === "0" && !bury };
      };
      nativeOverviewCounts = {
        new: readCell("new-count"),
        learn: readCell("learn-count"),
        review: readCell("review-count"),
      };
    }
  }
  function renderOverview() {
    const slot = document.getElementById("ba-native-overview-slot");
    if (!slot || !overviewData) return;
    captureNativeOverview();
    const { counts, passed, attempts, tough, finished, history } = overviewData;
    const total = counts.reduce((a, b) => a + b, 0);
    // Align columns vertically across Due today and All cards: New, Learning, Review.
    const orderedCounts = [...counts].reverse();
    const captions = deckDueCaptions(counts, overviewData.due).reverse();
    const colors = ["ba-mix-new", "ba-mix-learning", "ba-mix-review"];
    const labels = ["New", "Learning", "Review"];
    const dueLabels = [
      ["new", "is-new", "New"],
      ["learn", "is-learn", "Learning"],
      ["review", "is-review", "Review"],
    ];
    const dueHtml = nativeOverviewCounts
      ? `<div class="ba-native-due-row">
          <div class="ba-native-due-group">
            <div class="ba-native-label">${esc(t("Due today"))}</div>
            <div class="ba-native-due-grid">${dueLabels.map(([key, cls, label]) => {
              const entry = nativeOverviewCounts[key];
              return `<div class="ba-native-due-item ${cls}"><span>${esc(t(label))}</span><strong>${entry.zero ? '<span class="zero-count">0</span>' : entry.html}</strong></div>`;
            }).join("")}</div>
          </div>
          <div class="ba-native-study-slot"></div>
        </div>`
      : "";
    const mixBar = orderedCounts.map((n, i) => `<i class="${colors[i]}" style="flex:${n}"></i>`).join("");
    const mixLegend = labels.map((label, i) =>
      `<div class="ba-native-mix-item"><span><i class="${colors[i]}"></i>${esc(t(label))}</span><strong>${pct(orderedCounts[i], total)}</strong><small>${fmt(orderedCounts[i])}</small><span class="ba-native-mix-due">${esc(captions[i])}</span></div>`
    ).join("");
    const metrics = [
      ["Retention", pct(passed, attempts), "Pass rate for intervals of at least one day. Mature starts at 21 days."],
      ["Toughest cards", fmt(tough), toughestHint],
      ["Finished today", fmt(finished), "Cards studied today with the next step scheduled for a later day."]
    ].map(([label, value, hint]) =>
      `<div class="ba-native-metric"><span>${esc(t(label))} <button type="button" class="ba-native-info-btn" aria-label="${esc(t(hint))}" data-info="${esc(t(hint))}">ⓘ</button></span><strong>${value}</strong></div>`
    ).join("");

    const size = 365;
    const future = history.future || [];
    if (overviewHistoryEnd < 0 && -overviewHistoryEnd - size >= (future.at(-1)?.[0] ?? 0)) {
      overviewHistoryEnd = 0;
    }
    slot.innerHTML = `<div class="ba-native-section ba-native-overview"><div class="ba-native-card">
      ${dueHtml}
      <div class="ba-native-mix-head">
        <div class="ba-native-label">${esc(t("All cards"))}</div>
        <small>${esc(t("Total"))} · ${fmt(total)}</small>
      </div>
      <div class="ba-native-mix-bar" aria-hidden="true">${mixBar}</div>
      <div class="ba-native-mix-legend">${mixLegend}</div>
      <div class="ba-native-metrics">${metrics}</div>
      ${renderActivityBlock(history, size, overviewHistoryEnd, "data-ba-hist", false)}
    </div></div>`;
    if (nativeStudyButton) {
      slot.querySelector(".ba-native-study-slot")?.append(nativeStudyButton);
    }
  }

  // The pet and its landing surfaces need to share the full viewport.
  const footer = document.createElement("footer");
  if (window.__baNativeInit?.links) {
    footer.id = "ba-native-deck-footer";
    for (const [title, command, label] of window.__baNativeInit.links) {
      const button = document.createElement("button");
      button.textContent = label;
      button.title = title;
      button.onclick = () => pycmd(command);
      footer.append(button);
    }
    const measure = () => document.documentElement.style.setProperty(
      "--ba-footer-height", footer.offsetHeight + "px"
    );
    new ResizeObserver(measure).observe(footer);
    document.body.append(footer);
    measure();
  }

  window.baNativeUpdate = payload => {
    let langChanged = false;
    if (payload.prefs) {
      langChanged = prefs.lang !== payload.prefs.lang;
      const reloadFacts = langChanged || prefs.showFacts !== payload.prefs.showFacts;
      prefs = payload.prefs;
      window.prefs = prefs;
      if (footer.isConnected) {
        const show = prefs.showPet && prefs.petPages !== "study";
        if (show) footer.hidden = false;
        else if (!window.baPet) footer.hidden = true;
        window.baPet?.refresh();
      }
      if (reloadFacts) {
        facts = prefs.facts || [];
        currentFact = null;
        if (prefs.showFacts) refreshFactRanks();
      }
    }
    if (payload.data) data = payload.data;
    let shouldRenderOverview = langChanged;
    if (payload.overview) {
      if (overviewData && payload.overview.id !== overviewData.id) {
        overviewHistoryEnd = 0;
      }
      const sig = JSON.stringify([prefs.lang, payload.overview]);
      if (sig !== lastOverviewSig || !document.querySelector("#ba-native-overview-slot .ba-native-overview")) {
        lastOverviewSig = sig;
        overviewData = payload.overview;
        shouldRenderOverview = true;
      }
    }
    window.data = data;
    renderTop();
    renderBottom();
    if (shouldRenderOverview && overviewData) {
      lastOverviewSig = JSON.stringify([prefs.lang, overviewData]);
      renderOverview();
    }
  };

  // Expose minimal globals expected by xp.js when invoked via showXP/showChallenges.
  window.prefs = prefs;
  window.rpc = rpc;

  // Bind delegated interactions once.
  if (!window.__baNativeBound) {
    window.__baNativeBound = true;
    document.addEventListener("click", e => {
      const btn = e.target.closest("button");
      if (!btn) return;
      if (btn.dataset.baDeck) {
        pycmd("ba-native-open:" + btn.dataset.baDeck);
      } else if ("nextFact" in btn.dataset) {
        selectFact();
        renderFactPreview();
      } else if ("xp" in btn.dataset && data?.xp) {
        window.data = data;
        window.prefs = prefs;
        ensurePopup();
        showXP();
      } else if ("challenges" in btn.dataset && data?.xp) {
        window.data = data;
        window.prefs = prefs;
        ensurePopup();
        showChallenges();
      } else if ("dismiss" in btn.dataset) {
        document.getElementById("popup")?.close();
      } else if ("baStats" in btn.dataset) {
        pycmd("ba-native-open-stats");
      } else if (btn.dataset.baDeckHist) {
        const dir = Number(btn.dataset.baDeckHist);
        deckHistoryEnd -= dir * 365;
        renderBottom();
      } else if (btn.dataset.baHist) {
        const dir = Number(btn.dataset.baHist);
        overviewHistoryEnd -= dir * 365;
        renderOverview();
      }
    });
  }

  // Hydrate initial state if supplied by desktop.py, and always pull missing
  // data directly from the active document to avoid state/render race conditions.
  if (window.__baNativeInit) {
    window.baNativeUpdate(window.__baNativeInit);
    if (prefs.showFacts) refreshFactRanks();
  }
  function ensureNativeData() {
    if (document.getElementById("ba-native-overview-slot") && !overviewData) {
      rpc("overview").then(ov => {
        if (ov && document.getElementById("ba-native-overview-slot")) {
          window.baNativeUpdate({ overview: ov });
        }
      }).catch(() => {
        // Fallback: reveal Anki's original table if the overview query fails.
        const orig = document.getElementById("ba-native-overview-orig");
        if (orig) orig.hidden = false;
      });
    }
    if ((document.getElementById("ba-native-top-slot") || document.getElementById("ba-native-bottom-slot")) && !data) {
      rpc("deckData").then(payload => {
        if (payload) window.baNativeUpdate(payload);
      }).catch(() => {});
    }
  }
  // Wait for QWebChannel's pycmd to exist before pulling missing data.
  let pullAttempts = 0;
  function tryEnsure() {
    if (typeof pycmd === "function") ensureNativeData();
    else if (++pullAttempts < 50) setTimeout(tryEnsure, 20);
  }
  tryEnsure();
})();
