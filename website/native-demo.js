// Native Anki theme renderers for the browser demo.
// Reuses classes from betteranki/web/native-pages.css and native.css so the
// web preview matches BetterAnki's desktop Native mode.
const nativeFlameSvg =
  '<svg viewBox="0 0 32 38" fill="currentColor" aria-hidden="true">' +
  '<path d="M12 1C13 12 1 14 2 24a14 14 0 0 0 28-1c0-5-3-10-6-12 0 4-2 6-4 7 3-7-2-14-8-17Z"/>' +
  '<path fill="#fff5c7" d="M15 19c0 5-6 7-5 12 1 6 11 6 12 0 1-4-3-8-7-12Z"/></svg>';

const nativeGearSvg =
  '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" ' +
  'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
  '<path d="M10 2h4l.6 2.4 2 .9 2.2-1.2 2.8 3-1.3 2.2.7 1.7 2 .6v2.8l-2.4.7-.8 1.8 ' +
  '1 2.1-2.8 2.5-2.1-1.2-1.8.6-.6 2h-3l-.7-2.2-1.8-.8-2.1 1.1-2.6-2.7 1.2-2.1-.8-2 ' +
  'L1.5 14v-3.5l2.4-.7.8-1.9-1.1-2L6.4 3l2.1 1.4 1-.4ZM16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0Z"/></svg>';

function nativeNavSync(active, streakCount) {
  const navEl = $(".nav");
  if (!navEl) return;
  const isNative = prefs.design === "native";
  navEl.classList.toggle("ba-native-nav", isNative);
  let tray = navEl.querySelector(".ba-native-tray");
  if (!isNative) {
    tray?.remove();
    return;
  }
  if (!tray) {
    tray = document.createElement("span");
    tray.className = "ba-native-tray";
    navEl.append(tray);
  }
  const streakHtml = streakCount
    ? `<span class="ba-native-streak" aria-label="${esc(t("Current streak") + " · " + dayCount(streakCount))}">${nativeFlameSvg}<span>${fmt(streakCount)}</span></span>`
    : "";
  tray.innerHTML = `${streakHtml}<button type="button" class="hitem ba-native-settings-link" data-view="Settings" aria-label="${esc(t("Settings"))}" aria-current="${active === "Settings" ? "page" : "false"}">${nativeGearSvg}<span>${esc(t("Settings"))}</span></button>`;
}

function nativeChipGroup(ids, title, iconName) {
  const items = (ids || []).map(id => decks.get(id)).filter(Boolean);
  if (!items.length) return "";
  return `<div class="ba-native-strip-group">
    <div class="ba-native-label">${ic(iconName)}${esc(t(title))}</div>
    <div class="ba-native-chips">${items.map(d => {
      const due = d.counts[0];
      return `<button type="button" class="ba-native-chip" data-deck="${esc(d.id)}" data-deck-tip="${esc(pathOf(d.id))}">
        <span>${esc(leaf(d.id))}</span>${due ? `<b>${esc(dueCount(due))}</b>` : ""}
      </button>`;
    }).join("")}</div></div>`;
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

function nativeActivityBlock(history, size, showStatsLink = false) {
  const days = activityDays(history, size);
  const effectiveEnd = historyEnd[screen] || 0;
  const offset = (dateAgo(effectiveEnd + days.length - 1).getUTCDay() + 6) % 7;
  const cols = Math.ceil((days.length + offset) / 7);
  let cells = "<i></i>".repeat(offset);
  let months = "";
  let prevMonth = "";
  days.forEach((r, i) => {
    const j = i + offset;
    const n = effectiveEnd + days.length - 1 - i;
    const d = dateAgo(n);
    if (!(j % 7) && d.getUTCMonth() !== prevMonth) {
      const label = dateText(n, { month: "short" });
      prevMonth = d.getUTCMonth();
      const partial = !months && d.getUTCDate() > 14;
      if (n - effectiveEnd >= 11) {
        months += `<span class="${partial ? "partial" : ""}" style="grid-column:${j / 7 + 1}">${esc(label)}</span>`;
      }
    }
    const date = dateText(n, { dateStyle: "medium" });
    const details = effectiveEnd < 0
      ? dueCount(r[0]) + " · ≈ " + timeStr(r[1])
      : reviewCount(r[0]) + (r[1] > 0 ? " · " + timeStr(r[1]) : "");
    cells += `<i class="ba-native-cell cell" style="--pct:${shade(r[0])}%" data-date="${esc(date)}" data-details="${esc(details)}" aria-label="${esc(date + " · " + details)}"></i>`;
  });
  const totalReviews = days.reduce((s, r) => s + r[0], 0);
  const range = dateText(effectiveEnd + days.length - 1) + " – " + dateText(effectiveEnd);
  const week = series(history, 7, 0);
  const today = week.at(-1);
  const wkRevs = week.reduce((s, r) => s + r[2], 0);
  const wkPass = week.reduce((s, r) => s + r[3], 0);
  const bottomMets = effectiveEnd < 0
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
    ? `<button type="button" class="ba-native-stats-link" data-view="Stats">${esc(t("Statistics"))} ${ic("up")}</button>`
    : "";
  return `<div class="ba-native-activity">
    <div class="ba-native-activity-head">
      <h4>${esc(t(effectiveEnd < 0 ? "Scheduled reviews" : "Review activity"))}<small>${esc(range)}</small></h4>
      ${statsBtn}
    </div>
    <div class="ba-native-heat-scroll">
      <div class="ba-native-months" style="--cols:${cols}">${months}</div>
      <div class="ba-native-heat" style="--cols:${cols}">${cells}</div>
    </div>
    <div class="ba-native-legend">
      <span>${esc(effectiveEnd < 0 ? dueCount(totalReviews) : reviewCount(totalReviews))}</span>
      <span class="ba-native-pager">
        <button type="button" data-history="-1" ${hasPreviousHistory() ? "" : "disabled"} aria-label="${esc(t("Previous"))}">${ic("left")}</button>
        <button type="button" data-history="1" ${hasNextHistory() ? "" : "disabled"} aria-label="${esc(t("Next"))}">${ic("right")}</button>
      </span>
      <span class="ba-native-legend-scale">${esc(t("Less"))} ${scale} ${esc(t("More"))}</span>
    </div>
    <div class="ba-native-today-mets">${bottomMets.map(([val, k]) =>
      `<div><b>${val}</b><span>${esc(t(k))}</span></div>`).join("")}</div>
  </div>`;
}

function nativeDeckOptions(id) {
  if (!prefs.showPinned) return "";
  const pinned = prefs.pins.includes(id);
  const action = pinned ? "unpin" : "pin";
  return `<div class="dropdown"><button type="button" class="gear native-opts-btn" aria-label="${esc(t("Deck options"))}" data-drop="pin" aria-expanded="false">${nativeGearSvg}</button>
    <div class="dropmenu" popover="manual" hidden>
      <button type="button" data-${action}="${esc(id)}">${ic(action)}${esc(t(pinned ? "Unpin" : "Pin"))}</button>
    </div></div>`;
}

function nativeDeckRows(expanded) {
  const countCell = (n, cls) =>
    `<td class="count ${n ? cls : "zero-count"}">${fmt(n)}</td>`;
  function row(d, depth) {
    const id = d.id;
    const open = expanded.has(id);
    const collapse = d.children.length
      ? `<button type="button" class="collapse" data-expand="${esc(id)}" aria-label="${esc(t(open ? "Collapse" : "Expand") + " " + leaf(id))}" aria-expanded="${open}">${open ? "−" : "+"}</button>`
      : '<span class="collapse-spacer"></span>';
    const levelClass = depth === 0 ? "top-level-drag-row" : "";
    return (
      `<tr class="deck ${levelClass}${id === data.current ? " current" : ""}" data-row="${esc(id)}">` +
        `<td class="decktd" style="--depth:${Math.min(7, depth)}">${collapse}<button type="button" class="deck name" data-deck="${esc(id)}" data-deck-tip="${esc(pathOf(id))}">${esc(leaf(id))}</button></td>` +
        countCell(d.counts[1], "new-count") +
        countCell(d.counts[2], "learn-count") +
        countCell(d.counts[0], "review-count") +
        `<td class="optscol">${nativeDeckOptions(id)}</td>` +
      `</tr>` +
      (open ? d.children.map(child => row(child, depth + 1)).join("") : "")
    );
  }
  return roots.map(d => row(d, 0)).join("");
}

function nativeStudiedToday() {
  const today = series(data.history, 1, 0)[0];
  const cards = today[0];
  const ms = today[1];
  const avg = cards ? (ms / cards / 1000).toFixed(1) : "0";
  const text = demoText("Studied {n} cards in {time} today ({avg}s/card)")
    .replace("{n}", fmt(cards))
    .replace("{time}", timeStr(ms))
    .replace("{avg}", avg);
  return `<div id="studiedToday">${esc(text)}</div>`;
}

function nativeHome() {
  const pinned = prefs.showPinned ? nativeChipGroup(prefs.pins, "Pinned", "pin") : "";
  const recent = prefs.showRecents ? nativeChipGroup(data.recent, "Recent", "clock") : "";
  const topParts = [];
  if (pinned || recent) {
    topParts.push(`<div class="ba-native-section ba-native-top"><div class="ba-native-card">${pinned}${recent}</div></div>`);
  }
  const factHtml = nativeFactCard();
  if (factHtml) topParts.push(`<div class="ba-native-section ba-native-top">${factHtml}</div>`);

  const bottomParts = [nativeXpCard()];
  if (data.history) {
    bottomParts.push(`<div class="ba-native-card">${nativeActivityBlock(data.history, homePeriod, true)}</div>`);
  }

  return `<div class="ba-native-page ba-native-deckbrowser-page">
    ${topParts.length ? `<div id="ba-native-top-slot">${topParts.join("")}</div>` : ""}
    <table class="ba-native-deck-table" cellspacing="0" cellpadding="0">
      <thead>
        <tr>
          <th class="decktd">${esc(t("Deck"))}</th>
          <th class="count">${esc(t("New"))}</th>
          <th class="count">${esc(demoText("Learn"))}</th>
          <th class="count">${esc(t("Due"))}</th>
          <th class="optscol"></th>
        </tr>
      </thead>
      <tbody>${nativeDeckRows(opened)}</tbody>
    </table>
    <div id="ba-native-bottom-slot">${bottomParts.filter(Boolean).map(html => `<div class="ba-native-section">${html}</div>`).join("")}</div>
    ${nativeStudiedToday()}
    <div class="ba-native-bottom-bar">
      <button type="button" class="ba-native-btn" data-create-deck>${esc(t("Create deck"))}</button>
    </div>
  </div>`;
}

function nativeDeckPage() {
  const { id, counts, passed, attempts, tough, finished, history } = overview;
  const due = decks.get(id)?.counts ?? [0, 0, 0];
  const dueCounts = { new: due[1], learn: due[2], review: due[0] };
  const total = counts.reduce((a, b) => a + b, 0);
  // Align columns vertically across Due today and All cards: New, Learning, Review.
  const orderedCounts = [counts[2], counts[1], counts[0]];
  const colors = ["ba-mix-new", "ba-mix-learning", "ba-mix-review"];
  const labels = ["New", "Learning", "Review"];
  const dueLabels = [
    ["new", "is-new", "New"],
    ["learn", "is-learn", "Learning"],
    ["review", "is-review", "Review"]
  ];
  const dueHtml = `<div class="ba-native-due-row">
    <div class="ba-native-due-group">
      <div class="ba-native-label">${esc(t("Due today"))}</div>
      <div class="ba-native-due-grid">${dueLabels.map(([key, cls, label]) => {
        const val = dueCounts[key];
        return `<div class="ba-native-due-item ${cls}"><span>${esc(t(label))}</span><strong>${val ? fmt(val) : '<span class="zero-count">0</span>'}</strong></div>`;
      }).join("")}</div>
    </div>
    <div class="ba-native-study-slot">
      <button type="button" id="study" class="primary" data-start="${esc(id)}" aria-keyshortcuts="${esc(prefs.keys.deck.join(" ").replaceAll("Ctrl+", prefs.mac ? "Meta+" : "Control+"))}">${esc(t("Study now"))}</button>
    </div>
  </div>`;
  const mixBar = orderedCounts.map((n, i) => `<i class="${colors[i]}" style="flex:${n}"></i>`).join("");
  const mixLegend = labels.map((label, i) =>
    `<div class="ba-native-mix-item"><span><i class="${colors[i]}"></i>${esc(t(label))}</span><strong>${pct(orderedCounts[i], total)}</strong><small>${fmt(orderedCounts[i])}</small></div>`
  ).join("");
  const metrics = [
    ["Retention", pct(passed, attempts), "Pass rate for intervals of at least one day. Mature starts at 21 days."],
    ["Toughest cards", fmt(tough), toughestHint],
    ["Finished today", fmt(finished), "Cards studied today with the next step scheduled for a later day."]
  ].map(([label, value, hint]) =>
    `<div class="ba-native-metric"><span>${esc(t(label))} <button type="button" class="ba-native-info-btn" aria-label="${esc(t(hint))}" data-info="${esc(t(hint))}">ⓘ</button></span><strong>${value}</strong></div>`
  ).join("");

  return `<div class="ba-native-page ba-native-overview-page">
    <div class="ba-native-overview-top">
      <button type="button" class="ba-native-back" data-view="Decks">${ic("left")}${esc(t("All decks"))}</button>
      <h1 class="ba-native-overview-title">${esc(pathOf(id))}</h1>
    </div>
    <div class="ba-native-section ba-native-overview"><div class="ba-native-card">
      ${dueHtml}
      <div class="ba-native-mix-head">
        <div class="ba-native-label">${esc(t("All cards"))}</div>
        <small>${esc(t("Total"))} · ${fmt(total)}</small>
      </div>
      <div class="ba-native-mix-bar" aria-hidden="true">${mixBar}</div>
      <div class="ba-native-mix-legend">${mixLegend}</div>
      <div class="ba-native-metrics">${metrics}</div>
      ${nativeActivityBlock(history, homePeriod, false)}
    </div></div>
  </div>`;
}

document.addEventListener("click", event => {
  if (prefs.design !== "native") return;
  const expand = event.target.closest(".ba-native-deck-table [data-expand]");
  if (!expand) return;
  event.stopImmediatePropagation();
  const id = expand.dataset.expand;
  if (opened.has(id)) opened.delete(id);
  else opened.add(id);
  const tbody = $(".ba-native-deck-table tbody");
  if (tbody) tbody.innerHTML = nativeDeckRows(opened);
}, true);
