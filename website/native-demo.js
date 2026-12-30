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

let nativeStatsTab = "anki";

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
  const count = Number.isFinite(streakCount) ? streakCount : 0;
  const streakHtml = count > 0
    ? `<span class="ba-native-streak" aria-label="${esc(t("Current streak") + " · " + dayCount(count))}" title="${esc(t("Current streak") + " · " + dayCount(count))}">${nativeFlameSvg}<span>${fmt(count)}</span></span>`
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
  const cards = today[8];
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
  for (const html of [nativeXpCard(), nativeFactCard()]) {
    if (html) topParts.push(`<div class="ba-native-section ba-native-top">${html}</div>`);
  }

  const bottomParts = [];
  if (data.history) {
    bottomParts.push(`<div class="ba-native-card">${nativeActivityBlock(data.history, homePeriod, true)}</div>`);
  }

  return `<div class="ba-native-page ba-native-deckbrowser-page">
    ${topParts.length ? `<div id="ba-native-top-slot">${topParts.join("")}</div>` : ""}
    <div class="ba-native-section">
      <div class="ba-native-card ba-native-deck-card">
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
      </div>
    </div>
    <div id="ba-native-bottom-slot">${bottomParts.filter(Boolean).map(html => `<div class="ba-native-section">${html}</div>`).join("")}</div>
    ${nativeStudiedToday()}
    <div class="ba-native-bottom-bar">
      <button type="button" class="ba-native-btn" data-create-deck>${esc(t("Create deck"))}</button>
    </div>
  </div>`;
}

function nativeDeckPage() {
  const { id, counts, due, passed, attempts, tough, finished, history } = overview;
  const dueCounts = { new: due[2], learn: due[1], review: due[0] };
  const total = counts.reduce((a, b) => a + b, 0);
  // Align columns vertically across Due today and All cards: New, Learning, Review.
  const orderedCounts = [...counts].reverse();
  const captions = deckDueCaptions(counts, due).reverse();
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
    `<div class="ba-native-mix-item"><span><i class="${colors[i]}"></i>${esc(t(label))}</span><strong>${pct(orderedCounts[i], total)}</strong><small>${fmt(orderedCounts[i])}</small><span class="ba-native-mix-due">${esc(captions[i])}</span></div>`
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

// Native Browser sidebar (matches betteranki/native.py:setup_browser_tree).
function nativeBrowserSidebar(page = result) {
  const meta = page?.meta || browseMeta;
  if (page?.meta) browseMeta = page.meta;
  const states = ["", "Due", "New", "Learning", "Review", "Suspended", "Buried"];
  const todayItems = ["Due", "Added", "Edited", "Studied", "First Review", "Rescheduled", "Again", "Overdue"];
  const flagList = meta.flags?.length ? meta.flags : demoFlags;
  const pinnedItems = prefs.showPinned
    ? prefs.pins.map(id => decks.get(id)).filter(Boolean)
    : [];
  const recentItems = prefs.showRecents
    ? data.recent.map(id => decks.get(id)).filter(Boolean)
    : [];
  const checks = [
    ["toughest", "Toughest cards", toughestHint],
    ["duplicates", "Possible duplicates", "Cards from different notes must match in the same direction. Numbers must match in order on each side. Required text similarity drops from 98% to 94% as the text gets longer."],
    ["inconsistencies", "Inconsistencies", "Checks note fields for missing local media, unmatched math delimiters, braces and LaTeX environments."]
  ];
  const noOtherFilter = !filters.deck && !filters.checks.length && !filters.flag && !filters.today && !filters.notetype && !filters.tag;
  return `
    <div class="ba-nb-group">
      <div class="ba-nb-heading">${ic("stack")}<span>${esc(t("Card state"))}</span></div>
      ${states.map(s => `<button type="button" class="ba-nb-item${filters.state === s && noOtherFilter ? " on" : ""}" data-state="${s}">${esc(t(s || "All cards"))}</button>`).join("")}
    </div>
    <div class="ba-nb-group">
      <div class="ba-nb-heading">${ic("clock")}<span>${esc(t("Today"))}</span></div>
      ${todayItems.map(key => `<button type="button" class="ba-nb-item sideItem${filters.today === key ? " on" : ""}" data-today="${esc(key)}" aria-pressed="${filters.today === key}"><span>${esc(t(key))}</span></button>`).join("")}
    </div>
    <div class="ba-nb-group">
      <div class="ba-nb-heading">${ic("flag")}<span>${esc(t("Flags"))}</span></div>
      <button type="button" class="ba-nb-item sideItem${filters.flag === "0" ? " on" : ""}" data-flag="0" aria-pressed="${filters.flag === "0"}">${flagIcon("0")}<span>${esc(t("No flag"))}</span></button>
      ${flagList.map(f => `<button type="button" class="ba-nb-item sideItem sideFlag${filters.flag === f.id ? " on" : ""}" data-flag="${f.id}" aria-pressed="${filters.flag === f.id}">${flagIcon(f.id)}<span>${f.custom ? esc(f.name) : esc(t(f.name))}</span></button>`).join("")}
    </div>
    ${pinnedItems.length ? `<div class="ba-nb-group">
      <div class="ba-nb-heading">${ic("pin")}<span>${esc(t("Pinned"))}</span></div>
      ${pinnedItems.map(d => `<button type="button" class="ba-nb-item${filters.deck === d.id ? " on" : ""}" data-deck="${esc(d.id)}" data-deck-tip="${esc(pathOf(d.id))}">${esc(leaf(d.id))}</button>`).join("")}
    </div>` : ""}
    ${recentItems.length ? `<div class="ba-nb-group">
      <div class="ba-nb-heading">${ic("clock")}<span>${esc(t("Recent"))}</span></div>
      ${recentItems.map(d => `<button type="button" class="ba-nb-item${filters.deck === d.id ? " on" : ""}" data-deck="${esc(d.id)}" data-deck-tip="${esc(pathOf(d.id))}">${esc(leaf(d.id))}</button>`).join("")}
    </div>` : ""}
    <div class="ba-nb-group">
      <div class="ba-nb-heading">${ic("search")}<span>${esc(t("Card checks"))}</span></div>
      ${checks.map(([key, label, tip]) => `<div class="qualityFilter"><button type="button" data-check="${key}" aria-pressed="${filters.checks.includes(key)}" class="${filters.checks.includes(key) ? "on" : ""}">${esc(t(label))}</button>${infoButton(tip)}</div>`).join("")}
    </div>
    <div class="ba-nb-group">
      <div class="ba-nb-heading">${ic("stack")}<span>${esc(t("Decks"))}</span></div>
      <button type="button" class="ba-nb-item${!filters.deck ? " on" : ""}" data-deck="">${esc(t("All decks"))}</button>
      <div class="sideTree">${treeRows("browse", browseOpen, "", filters.deck)}</div>
    </div>
    <div class="ba-nb-group">
      <div class="ba-nb-heading">${ic("noteType")}<span>${esc(t("Note Types"))}</span></div>
      <div class="sideTree">${noteTypeRows(meta.notetypes)}</div>
    </div>
    <div class="ba-nb-group">
      <div class="ba-nb-heading">${ic("tag")}<span>${esc(t("Tags"))}</span></div>
      <div class="sideTree"><div class="branch tagRow${filters.tag === "none" ? " chosen" : ""}"><div class="pathCell" style="--depth:0"><span class="twisty"></span><button type="button" class="name" data-tag="none" aria-pressed="${filters.tag === "none"}">${ic("tagOff")}<span>${esc(t("Untagged"))}</span></button></div></div>${tagTreeRows(meta.tags, filters.tag)}</div>
    </div>`;
}

// Native Browser layout: left sidebar tree, top-right cards table, bottom-right note editor.
function nativeBrowserPage(page = result) {
  const cardCount = roots.reduce((n, d) => n + d.size, 0);
  const searchHint = t(singularCount(cardCount) ? "Search {n} card by text or tag" : "Search {n} cards by text or tag");
  return `<div class="browser ba-native-browser" data-panel="${mobilePanel}" data-sidebar="${collapsed ? "collapsed" : "expanded"}">
    <aside>${nativeBrowserSidebar(page)}</aside>
    <div class="ba-nb-main">
      <div class="ba-nb-toolbar">
        <button type="button" class="toggle" data-toggle aria-label="${esc(t("Filters"))}" aria-expanded="${narrowBrowse.matches ? mobilePanel === "filters" : !collapsed}">${ic("filters")}</button>
        <div class="browseSearch">
          ${ic("search")}
          <input type="search" class="filterQuery" value="${esc(filters.query)}" placeholder="${esc(searchHint.replace("{n}", fmt(cardCount)))}" aria-label="${esc(t("Search"))}">
        </div>
      </div>
      <section class="results">
        <div class="cardLine headers">${sortHeaders()}</div>
        <div class="cardList"></div>
        <div class="browseFooter">
          <div class="pagination"></div>
          ${dropdown("size", filters.size, [25, 50, 100, 250].map(n => [n, t("Show") + " " + n]))}
        </div>
      </section>
      <section class="inspector"></section>
    </div>
  </div>`;
}

// Native Add dialog layout matching Anki Desktop's AddCards window.
function nativeAddPage() {
  return `<div class="ba-native-page ba-native-add-page">
    <div class="ba-native-add-window">
      <div class="ba-native-add-title">${esc(t("Add"))}</div>
      <div class="ba-native-add-body">${editorHTML()}</div>
    </div>
  </div>`;
}

// Native Stats dialog with Anki | BetterAnki tab bar above the content.
function nativeStatsTabs() {
  return `<div class="ba-stats-tabbar-wrap">
    <div class="ba-stats-tabs" role="tablist" aria-label="${esc(t("Statistics"))}">
      <button type="button" role="tab" data-native-stats-tab="anki" aria-selected="${nativeStatsTab === "anki"}">Anki</button>
      <button type="button" role="tab" data-native-stats-tab="betteranki" aria-selected="${nativeStatsTab === "betteranki"}">BetterAnki</button>
    </div>
  </div>`;
}

function nativeAnkiStatsContent() {
  if (!statsHistory || !prediction || !charts) {
    return `<div class="ba-anki-stats"><p class="muted">${esc(t("Loading…"))}</p></div>`;
  }
  const today = series(statsHistory, 1, 0)[0];
  const allDays = series(statsHistory, 365, 0);
  const recent30 = series(statsHistory, 30, 0);
  const totalRatings = [0, 1, 2, 3].map(i => sum(allDays, 4 + i));
  const ratingSum = totalRatings.reduce((a, b) => a + b, 0);
  const ratingLabels = ratings();
  const ratingColors = ["#dc2626", "#f59e0b", "#16a34a", "#3b82f6"];

  // Future due (21 days)
  const futureDays = prediction.map(d => {
    const [known, forgotten, fresh, practice, relearn] = d.count;
    return [known, relearn, forgotten, fresh + practice];
  });
  const futureMax = Math.max(1, ...futureDays.map(v => v.reduce((a, b) => a + b, 0)));

  // Reviews last 30 days stacked by rating
  const rev30Max = Math.max(1, ...recent30.map(r => r[4] + r[5] + r[6] + r[7]));

  // Card counts pie
  const countLabels = ["New", "Learning", "Relearning", "Young", "Mature", "Suspended", "Buried"];
  const countColors = [
    "var(--count-new)", "var(--count-learning)", "var(--count-relearning)",
    "var(--count-young)", "var(--count-mature)", "var(--count-suspended)", "var(--count-buried)"
  ];
  const countTotal = charts.counts.reduce((a, b) => a + b, 0) || 1;
  let angle = 0;
  const pt = a => [80 + 70 * Math.sin(a), 80 - 70 * Math.cos(a)].join(" ");
  const sectors = charts.counts.map((c, i) => {
    if (!c) return "";
    const start = angle;
    angle += Math.PI * 2 * c / countTotal;
    const shape = c === countTotal
      ? '<circle cx="80" cy="80" r="70"'
      : `<path d="M80 80 L${pt(start)} A70 70 0 ${c > countTotal / 2 ? 1 : 0} 1 ${pt(angle)} Z"`;
    return `${shape} fill="${countColors[i]}"/>`;
  }).join("");

  // Hourly breakdown
  const hours = Array.from({ length: 24 }, () => 0);
  for (const [, hour, count] of charts.hourly) hours[hour] += count;
  const hourMax = Math.max(1, ...hours);

  // Answer buttons max
  const btnMax = Math.max(1, ...totalRatings);

  // Calendar (last 182 days / 26 weeks)
  const calDays = series(statsHistory, 182, 0);
  const calOffset = (dateAgo(calDays.length - 1).getUTCDay() + 6) % 7;
  const calCells = "<i></i>".repeat(calOffset) + calDays.map((r, i) => {
    const n = calDays.length - 1 - i;
    const date = dateText(n, { dateStyle: "medium" });
    const details = reviewCount(r[0]) + (r[1] > 0 ? " · " + timeStr(r[1]) : "");
    return `<i class="ba-anki-cal-cell cell" style="--pct:${shade(r[0])}%" data-date="${esc(date)}" data-details="${esc(details)}"></i>`;
  }).join("");

  return `<div class="ba-anki-stats">
    <div class="ba-anki-stats-scope" role="group" aria-label="${esc(t("Deck"))}">
      <button type="button" class="ba-anki-scope-btn${scope ? " on" : ""}" data-anki-scope="deck">${esc(t("Deck"))}</button>
      <button type="button" class="ba-anki-scope-btn${!scope ? " on" : ""}" data-anki-scope="collection">${esc(demoText("Collection"))}</button>
      ${scope ? `<span class="ba-anki-scope-name">${esc(pathOf(scope))}</span>` : ""}
    </div>

    <div class="ba-anki-card">
      <h3>${esc(t("Today"))}</h3>
      <p class="ba-anki-today-line">${esc(demoText("Studied {n} cards in {time} today ({avg}s/card)").replace("{n}", fmt(today[0])).replace("{time}", timeStr(today[1])).replace("{avg}", today[0] ? (today[1] / today[0] / 1000).toFixed(1) : "0"))}</p>
      <div class="ba-anki-today-ratings">
        ${ratingLabels.map((lbl, i) => `<span><i style="background:${ratingColors[i]}"></i>${esc(lbl)}: <b>${fmt(today[4 + i])}</b></span>`).join("")}
      </div>
    </div>

    <div class="ba-anki-card">
      <h3>${esc(demoText("Future Due"))}</h3>
      <div class="ba-anki-bars">
        ${futureDays.map((vals, i) => {
          const sumVal = vals.reduce((a, b) => a + b, 0);
          return `<div class="ba-anki-bar-col" data-info="${esc((i ? dateText(-i) : t("Today")) + " · " + fmt(sumVal))}">
            <div class="ba-anki-bar-stack" style="height:${(sumVal / futureMax) * 100}%">
              <i style="flex:${vals[0]};background:#16a34a"></i>
              <i style="flex:${vals[1]};background:#f59e0b"></i>
              <i style="flex:${vals[2]};background:#dc2626"></i>
              <i style="flex:${vals[3]};background:#3b82f6"></i>
            </div>
            ${i % 5 === 0 ? `<span>${i}</span>` : ""}
          </div>`;
        }).join("")}
      </div>
      <div class="ba-anki-legend">
        <span><i style="background:#16a34a"></i>${esc(t("Review"))}</span>
        <span><i style="background:#3b82f6"></i>${esc(t("New"))}</span>
        <span><i style="background:#f59e0b"></i>${esc(t("Relearning"))}</span>
      </div>
    </div>

    <div class="ba-anki-card">
      <h3>${esc(demoText("Calendar"))}</h3>
      <div class="ba-anki-cal">${calCells}</div>
    </div>

    <div class="ba-anki-card">
      <h3>${esc(t("Reviews"))} <small>(${esc(t("Monthly"))})</small></h3>
      <div class="ba-anki-bars">
        ${recent30.map((r, i) => {
          const n = 29 - i;
          const total = r[4] + r[5] + r[6] + r[7];
          return `<div class="ba-anki-bar-col" data-info="${esc(dateText(n, { dateStyle: "medium" }) + " · " + reviewCount(total))}">
            <div class="ba-anki-bar-stack" style="height:${(total / rev30Max) * 100}%">
              ${[0, 1, 2, 3].map(k => `<i style="flex:${r[4 + k]};background:${ratingColors[k]}"></i>`).join("")}
            </div>
          </div>`;
        }).join("")}
      </div>
      <div class="ba-anki-legend">
        ${ratingLabels.map((lbl, i) => `<span><i style="background:${ratingColors[i]}"></i>${esc(lbl)}</span>`).join("")}
      </div>
    </div>

    <div class="ba-anki-grid2">
      <div class="ba-anki-card">
        <h3>${esc(t("Card counts"))}</h3>
        <div class="ba-anki-pie-wrap">
          <svg viewBox="0 0 160 160" aria-hidden="true">${sectors}</svg>
          <div class="ba-anki-pie-key">
            ${countLabels.map((lbl, i) => `<div><i style="background:${countColors[i]}"></i><span>${esc(t(lbl))}</span><b>${fmt(charts.counts[i])}</b></div>`).join("")}
          </div>
        </div>
      </div>

      <div class="ba-anki-card">
        <h3>${esc(demoText("Answer Buttons"))}</h3>
        <div class="ba-anki-bars ba-anki-answer-bars">
          ${ratingLabels.map((lbl, i) => {
            const c = totalRatings[i];
            return `<div class="ba-anki-bar-col">
              <div class="ba-anki-bar-stack" style="height:${(c / btnMax) * 100}%">
                <i style="flex:1;background:${ratingColors[i]}"></i>
              </div>
              <span>${esc(lbl)}<br>${pct(c, ratingSum)}</span>
            </div>`;
          }).join("")}
        </div>
      </div>
    </div>

    <div class="ba-anki-card">
      <h3>${esc(t("Hourly breakdown"))}</h3>
      <div class="ba-anki-bars ba-anki-hourly-bars">
        ${hours.map((c, h) => `<div class="ba-anki-bar-col" data-info="${esc(String(h).padStart(2, "0") + ":00 · " + reviewCount(c))}">
          <div class="ba-anki-bar-stack" style="height:${(c / hourMax) * 100}%">
            <i style="flex:1;background:var(--border-focus)"></i>
          </div>
          ${h % 4 === 0 ? `<span>${h}</span>` : ""}
        </div>`).join("")}
      </div>
    </div>
  </div>`;
}

function nativeStatsPage() {
  return `<div class="ba-native-stats-shell">
    ${nativeStatsTabs()}
    ${nativeStatsTab === "anki" ? nativeAnkiStatsContent() : betterAnkiDetails()}
  </div>`;
}

function details() {
  return prefs.design === "native" ? nativeStatsPage() : betterAnkiDetails();
}

document.addEventListener("click", event => {
  if (prefs.design !== "native") return;
  const expand = event.target.closest(".ba-native-deck-table [data-expand]");
  if (expand) {
    event.stopImmediatePropagation();
    const id = expand.dataset.expand;
    if (opened.has(id)) opened.delete(id);
    else opened.add(id);
    const tbody = $(".ba-native-deck-table tbody");
    if (tbody) tbody.innerHTML = nativeDeckRows(opened);
    return;
  }
  const tab = event.target.closest("[data-native-stats-tab]");
  if (tab) {
    event.stopImmediatePropagation();
    const next = tab.dataset.nativeStatsTab;
    if (next !== nativeStatsTab) {
      nativeStatsTab = next;
      render(true);
    }
    return;
  }
  const scopeBtn = event.target.closest("[data-anki-scope]");
  if (scopeBtn) {
    event.stopImmediatePropagation();
    const nextScope = scopeBtn.dataset.ankiScope === "collection" ? "" : (scope || data.current || "");
    if (nextScope !== scope) {
      scope = nextScope;
      historyEnd.Stats = 0;
      statsCache = null;
      getStats();
    }
  }
}, true);
