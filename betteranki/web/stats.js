// Normalize sparse review rows to local study dates supplied by Anki.
// UTC arithmetic on those date strings avoids DST changing the number of cells.
const DAY = 86400000;
const sum = (a, k) => a.reduce((n, r) => n + r[k], 0);
const pct = (n, d) =>
  d
    ? (n / d).toLocaleString(locale(), { style: "percent", minimumFractionDigits: 1, maximumFractionDigits: 1 })
    : "—";
const recall = a => pct(sum(a, 3), sum(a, 2));
const timeStr = t =>
  t > 0 && t < 60000
    ? Math.max(1, Math.round(t / 1000)) + "s"
    : t >= 3600000
    ? Math.floor(t / 3600000) + "h " + Math.floor((t / 60000) % 60) + "m"
    : Math.round(t / 60000) + " min";
const dateAgo = n => new Date(Date.parse(data.history.today + "T00:00:00Z") - n * DAY);
const dateText = (n, opts = { day: "numeric", month: "short" }) =>
  dateAgo(n).toLocaleDateString(locale(), { ...opts, timeZone: "UTC" });
function series(history, count, end = 0) {
  const byDay = new Map(history.rows.map(([date, ...row]) => [date, row]));
  if (!count)
    count = Math.max(
      1,
      1 + (Date.parse(history.today) - Date.parse(history.rows[0]?.[0] ?? history.today)) / DAY
    );
  return Array.from(
    { length: count },
    (_, i) =>
      byDay.get(
        dateAgo(end + count - i - 1)
          .toISOString()
          .slice(0, 10)
      ) ?? Array(9).fill(0)
  );
}
function streaks(rows) {
  let current = 0,
    longest = 0;
  rows.forEach((r, i) => {
    if (r[0]) current++;
    else if (i !== rows.length - 1) current = 0;
    longest = Math.max(current, longest);
  });
  return [current, longest];
}
function shade(c) {
  return !c ? 0 : c < 50 ? 18 : c < 125 ? 37 : c < 250 ? 57 : c < 400 ? 78 : 100;
}
function reviewCount(count) {
  const key = singularCount(count) ? "{n} review"
    : prefs.lang === "pl" && new Intl.PluralRules("pl").select(count) === "few" ? "{n} reviews (few)"
    : "{n} reviews";
  return t(key).replace("{n}", fmt(count));
}
function dayAttributes(n, row) {
  const date = dateText(n, { dateStyle: "medium" });
  const details = n < 0
    ? dueCount(row[0]) + " · ≈ " + timeStr(row[1])
    : reviewCount(row[0]) + (row[1] > 0 ? " · " + timeStr(row[1]) : "");
  return `data-date="${esc(date)}" data-details="${esc(details)}" aria-label="${esc(date + " · " + details)}"`;
}
let tooltipTimer;
function hideDay() {
  clearTimeout(tooltipTimer);
  $("#dayTooltip")?.remove();
}
const tooltipTarget = ".cell[data-date], [data-info], [data-deck-tip]";
function showDay(event) {
  const cell = event.target.closest(tooltipTarget);
  if (!cell || cell.dataset.deckTip === "" || cell.contains(event.relatedTarget)) return;
  const hoverDelay = cell.dataset.deckTip ? 50 : cell.matches("[data-next-fact]") ? 600 : 0;
  if (hoverDelay && event.type === "focusin" && !cell.matches(":focus-visible")) return;
  hideDay();
  if (hoverDelay && event.type === "pointerover") {
    tooltipTimer = setTimeout(() => {
      if (cell.isConnected) showDayTooltip(cell);
    }, hoverDelay);
    return;
  }
  showDayTooltip(cell);
}
function showDayTooltip(cell) {
  const tip = document.createElement("div");
  tip.id = "dayTooltip";
  tip.role = "tooltip";
  const heading = document.createElement("strong");
  if (cell.dataset.deckTip) {
    tip.classList.add("deckTip");
    tip.textContent = cell.dataset.deckTip;
  } else if (cell.dataset.info) {
    tip.classList.add("infoTip");
    tip.textContent = cell.dataset.info;
  } else {
    heading.textContent = cell.dataset.date;
    tip.append(heading, cell.dataset.details);
  }
  (cell.closest("dialog") || $("#swiss")).append(tip);
  const box = cell.getBoundingClientRect();
  const left = box.left + (box.width - tip.offsetWidth) / 2;
  tip.style.left = Math.max(8, Math.min(left, innerWidth - tip.offsetWidth - 8)) + "px";
  const above = box.top - tip.offsetHeight - 8;
  const top = above >= 8 ? above : box.bottom + 8;
  tip.style.top = Math.max(8, Math.min(top, innerHeight - tip.offsetHeight - 8)) + "px";
}
document.addEventListener("pointerover", showDay);
document.addEventListener("focusin", showDay);
document.addEventListener("focusout", hideDay);
document.addEventListener("pointerout", event => {
  const cell = event.target.closest(tooltipTarget);
  if (cell && !cell.contains(event.relatedTarget)) hideDay();
});
document.addEventListener("scroll", hideDay, true);
window.addEventListener("resize", hideDay);
const historyEnd = { Decks: 0, Deck: 0, Stats: 0 };
function activeHistory() {
  if (screen === "Deck") return overview.history;
  return screen === "Stats" ? statsHistory : data.history;
}
const homePeriod = 365;
function dueCount(count) {
  return t(count === 1 ? "1 due" : "{n} due").replace("{n}", fmt(count));
}
function activityDays(history, size) {
  const future = history.future;
  let end = historyEnd[screen];
  if (end < 0 && -end - size >= (future.at(-1)?.[0] ?? 0)) end = historyEnd[screen] = 0;
  if (end >= 0) return series(history, size, end);
  const scheduled = new Map(future.map(([day, count, ms]) => [day, [count, ms]]));
  return Array.from({length: size}, (_, i) => scheduled.get(-end - size + i + 1) ?? [0, 0]);
}
function hasNextHistory() {
  const history = activeHistory();
  return historyEnd[screen] > 0 || (history.future.at(-1)?.[0] ?? 0) > -historyEnd[screen];
}
function hasPreviousHistory() {
  if (historyEnd[screen] < 0) return true;
  const size = screen === "Stats" ? period : homePeriod;
  const history = activeHistory();
  const end = historyEnd[screen] + size;
  const first = dateAgo(end + size - 1).toISOString().slice(0, 10);
  const last = dateAgo(end).toISOString().slice(0, 10);
  return history?.rows.some(([day, reviews]) => reviews > 0 && day >= first && day <= last);
}
function historyControls() {
  return `<span class="historyControls">
    <button data-history="-1" ${hasPreviousHistory() ? "" : "disabled"} aria-label="${t("Previous")}">${ic("left")}</button>
    <button data-history="1" aria-label="${t("Next")}" ${hasNextHistory() ? "" : "disabled"}>${ic("right")}</button>
  </span>`;
}
function moveHistory(direction) {
  if (direction < 0 ? !hasPreviousHistory() : !hasNextHistory()) return;
  const size = screen === "Stats" ? period : homePeriod;
  const end = historyEnd[screen] - direction * size;
  if (!Number.isSafeInteger(end) || !Number.isFinite(+dateAgo(end + size))) return;
  historyEnd[screen] = end;
  const old = $(".heat");
  const scroll = old?.scrollLeft;
  render(true);
  const next = $(".heat");
  if (!old || !next || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const frame = next.parentElement;
  old.classList.add("outgoing");
  old.inert = true;
  frame.append(old);
  old.scrollLeft = scroll;
  const options = { duration: 240, easing: "cubic-bezier(.22,.7,.25,1)" };
  next.animate([{ transform: `translateX(${direction * 100}%)` }, { transform: "none" }], options);
  old.animate([{ transform: "none" }, { transform: `translateX(${-direction * 100}%)` }], options)
    .finished.then(() => old.remove(), () => old.remove());
  $('[data-history="' + direction + '"]:enabled')?.focus({ preventScroll: true });
}
function calendar(days, end) {
  const cols = 7;
  return `<div class="historyFrame"><div class="heat short"><div class="calendar" style="--cols:${cols}">${
    days.length < 7 ? '<div class="placeholder"></div>'.repeat(7 - days.length) : ""
  }${days
    .map((r, j) => {
      const n = end + days.length - j - 1;
      return `<div class="cell" style="--pct:${shade(r[0])}%" ${dayAttributes(n, r)}><span>${dateText(n, { day: "numeric" })}</span><b>${fmt(r[0])}</b></div>`;
    })
    .join("")}</div></div></div>
 <div class="legend"><span>${end < 0 ? dueCount(sum(days, 0)) : reviewCount(sum(days, 0))}</span>${historyControls()}
 <span>${dateText(end + days.length - 1)} – ${dateText(end)}</span></div>`;
}
function heat(days, end) {
  if (days.length <= 35) return calendar(days, end);
  const offset = (dateAgo(end + days.length - 1).getUTCDay() + 6) % 7,
    cols = Math.ceil((days.length + offset) / 7);
  const grid = "grid-template-columns:repeat(" + cols + ",minmax(0,1fr))";
  let cells = "<i></i>".repeat(offset),
    months = "",
    prev = "";
  days.forEach((r, i) => {
    const j = i + offset,
      n = end + days.length - 1 - i,
      d = dateAgo(n);
    const m = dateText(n, { month: "short" });
    if (!(j % 7) && d.getUTCMonth() !== prev) {
      prev = d.getUTCMonth();
      if (n - end >= 11) months += '<span style="grid-column:' + (j / 7 + 1) + '">' + m + "</span>";
    }
    const c = r[0];
    cells += `<i class="cell" style="--pct:${shade(c)}%" ${dayAttributes(n, r)}></i>`;
  });
  const dow = [0, 1, 2, 3, 4, 5, 6]
    .map(j =>
      j % 2
        ? "<i></i>"
        : "<span>" +
          new Date(Date.UTC(2024, 0, 1 + j)).toLocaleDateString(locale(), {
            weekday: "short",
            timeZone: "UTC"
          }) +
          "</span>"
    )
    .join("");
  return `<div class="historyFrame"><div class="heat" style="--weeks:${cols}"><div class="months" style="${grid}">${months}</div><div class="mapbody"><div class="dow">${dow}</div><div class="cells" style="${grid}">${cells}</div></div></div></div><div class="legend"><span>${end < 0 ? dueCount(sum(days, 0)) : reviewCount(sum(days, 0))}</span>${historyControls()}<span class="flex">${t("Less")} ${[0, 18, 37, 57, 78, 100]
    .map(n => '<i class="cell" style="--pct:' + n + '%"></i>')
    .join("")} ${t("More")}</span></div>`;
}
function activity(a, detail = false) {
  const end = historyEnd[screen];
  const future = end < 0;
  const week = detail || future ? null : series(activeHistory(), 7);
  const current = week?.at(-1);
  const range = `<small class="scheduleRange">${dateText(end + a.length - 1, {dateStyle:"medium"})} – ${dateText(end, {dateStyle:"medium"})}</small>`;
  const daily = sum(a, 0) / a.length;
  const metrics = future
    ? [
        [fmt(sum(a, 0)), "Due"],
        [timeStr(sum(a, 1)), "Time forecast"],
        [daily > 0 && daily < .1 ? "&lt; " + fmt(.1) : fmt(Math.round(daily * 10) / 10), "Reviews per day"],
        [fmt(Math.max(...a.map(r => r[0]))), "Most reviews in one day"]
      ]
    : detail
    ? [
        [fmt(sum(a, 0)), "Reviews"],
        [timeStr(sum(a, 1)), "Study time"],
        [recall(a), "Review recall"],
        [sum(a, 0) ? (sum(a, 1) / sum(a, 0) / 1000).toLocaleString(locale(), {
          style: "unit", unit: "second", unitDisplay: "narrow",
          minimumFractionDigits: 1, maximumFractionDigits: 1
        }) : "—", "Per answer"]
      ]
    : [
        [fmt(current[0]), "Reviews today"],
        [fmt(current[8]), "Cards studied"],
        [timeStr(current[1]), "Study time today"],
        [recall(week), "7-day recall"]
      ];
  return `<section class="panel activity"><div class="line"><h2>${t(future ? "Scheduled reviews" : "Review activity")}${range}</h2>${
    detail ? "" : `<button class="miniLink" data-view="Stats">${t("Statistics")} ${ic("up")}</button>`
  }</div><div class="charts">${heat(a, historyEnd[screen])}</div><div class="mets">${metrics
    .map(([val, k]) => `<div class="metric"><b>${val}</b><span>${t(k)}</span></div>`)
    .join("")}</div></section>`;
}
function distribution(a) {
  const counts = ratings().map((_, i) => sum(a, 4 + i)),
    n = sum(a, 0);
  const rows = counts
    .map(
      (c, i) =>
        `<div class="score s${i}${c ? "" : " blank"}"><span>${
          ratings()[i]
        }</span><span class="quantity">${fmt(c)}</span><b>${pct(c, n)}</b></div>`
    )
    .join("");
  return `<section class="panel ratings"><h3>${t("Answer ratings")}</h3><div class="dist">${counts
    .map((c, i) => '<i class="s' + i + '" style="flex:' + c + '"></i>')
    .join("")}</div><div class="scores">${rows}</div></section>`;
}
const periods = [
  [7, "Weekly"],
  [30, "Monthly"],
  [90, "Quarterly"],
  [365, "Yearly"]
];
let period = homePeriod,
  scope = "",
  statsHistory;
let charts, prediction, statsCache, statsToken = 0, forecastTime = false;
function prepareStats() {
  if (statsCache?.deck !== scope) {
    const pending = rpc("statistics", { deck: scope });
    const entry = statsCache = { deck: scope, pending };
    pending.catch(() => { if (entry === statsCache) statsCache = null; });
  }
  return statsCache.pending;
}
async function getStats() {
  const token = ++statsToken;
  if (busy) return;
  const out = await prepareStats();
  if (token !== statsToken || screen !== "Stats") return;
  prediction = out.forecast;
  charts = out.charts;
  statsHistory = out.history || data.history;
  render(true);
}
function forecastCard() {
  const format = forecastTime ? timeStr : n => n.toLocaleString(locale(), { maximumFractionDigits: 1 });
  const labels = ["Remembered", "Forgotten", "New", "Relearning"].map(k => t(k));
  const days = prediction.map(day => {
    const [known, forgotten, fresh, practice, relearn] = day[forecastTime ? "time" : "count"];
    const values = [known, forgotten, fresh + practice, relearn];
    return { values, total: values.reduce((a,b) => a+b, 0) };
  });
  const unit = forecastTime ? 60000 : 1;
  const max = Math.max(1, Math.ceil(Math.max(...days.map(d => d.total)) / (4 * unit))) * 4 * unit;
  const tip = forecastTime
    ? "For each type, predicted answers × average answer time. First encounters and practice are timed separately, then added under New. Recent answers weigh more, with a 28-day half-life. Missing times use the deck average, then 10 seconds."
    : "Today’s remaining work and the next 20 days. Due dates, daily limits and up to 84 prior days of recall and study patterns predict answer attempts, including repeats. New includes first encounters and practice.";
  return `<section class="panel forecast"><div class="forecastHead"><h3>${t(forecastTime ? "Time forecast" : "Reviews forecast")} ${infoButton(tip)}</h3>
    <div class="forecastMode">${["Reviews","Time"].map((key,i) =>
      `<button data-forecast="${i}" aria-pressed="${forecastTime === !!i}">${t(key)}</button>`).join("")}</div></div>
    <div class="forecastLegend">${labels.map((label,i) => `<span><i class="s${[2,0,3,1][i]}"></i>${label}</span>`).join("")}</div>
    <div class="forecastPlot"><div class="forecastScale">${[4,3,2,1,0].map(n => `<span>${format(max*n/4)}</span>`).join("")}</div>
    <div class="forecastBars">${days.map(({values,total},i) => {
      const date = i ? dateText(-i) : t("Today");
      const summary = [date + " · " + format(total), ...values.map((v,j) => labels[j] + " · " + format(v))].join("\n");
      return `<div class="forecastDay" tabindex="0" role="img" aria-label="${esc(summary)}" data-info="${esc(summary)}">
        ${values.map((v,j) => `<i class="s${[2,0,3,1][j]}" style="height:${100*v/max}%"></i>`).join("")}
        ${i % 5 ? "" : `<span>${date}</span>`}</div>`;
    }).join("")}</div></div></section>`;
}
function details() {
  const title = scope ? pathOf(scope) : t("All decks");
  const a = statsHistory ? activityDays(statsHistory, period) : null;
  const end = historyEnd.Stats;
  const header = `<div class="title"><div><h1>${t("Statistics")}</h1><p class="muted">${esc(title)} ${
    a ? " · " + dateText(end + a.length - 1, period === 365 ? { dateStyle: "medium" } : undefined) + " – " + dateText(end, { dateStyle: "medium" }) : ""
  }</p></div><div class="flex">${picker("scope", scope)}${dropdown("period", period, periods)}</div></div>`;
  if (!a) return '<div class="page details">' + header + t("Loading…") + "</div>";
  const overview = header + xpPanel();
  if (end < 0) return `<div class="page details">${overview}<div class="analysis">
    ${activity(a, true)}${forecastCard()}${extraCharts(a.length, end)}</div></div>`;
  const [run] = streaks(series(statsHistory, 0)),
    [, longRun] = streaks(a);
  const rows = [
    ["Days studied", fmt(a.filter(r => r[0]).length) + " " + t("of") + " " + fmt(a.length)],
    ["Reviews per day", fmt(Math.round(sum(a, 0) / a.length))],
    ["Current streak", dayCount(run)],
    ["Longest streak", dayCount(longRun)],
    ["Most reviews in one day", fmt(Math.max(...a.map(r => r[0])))]
  ];
  const habits = `<section class="panel habits"><h3>${t("Study habits")}</h3>${rows
    .map(([key, val]) => `<div class="detailrow"><span>${t(key)}</span><b>${val}</b></div>`)
    .join("")}</section>`;
  return `<div class="page details">${overview}<div class="analysis">${activity(
    a,
    true
  )}<div class="double">${habits + distribution(a)}</div>${forecastCard()}${extraCharts(a.length, end)}</div><p class="hint">${t(
    "For recall, scheduled reviews rated Hard, Good or Easy count as successful."
  )} ${t(
    scope ? "Includes subdecks, grouped by current deck." : "All decks includes reviews of deleted cards."
  )}</p></div>`;
}

function chartLabel(text) {
  return `tabindex="0" role="img" aria-label="${esc(text)}" data-info="${esc(text)}"`;
}

function histogram(values, describe, rates = null) {
  const max = Math.max(4, Math.ceil(Math.max(...values) / 4) * 4);
  const columns = values.map((value, i) => {
    const color = rates ? "var(--hot)" :
      `color-mix(in srgb, var(--hot) ${Math.round(100 * i / (values.length - 1))}%, var(--sub))`;
    const tick = rates ? i : i * 5 + "%";
    return `<div class="bin" ${chartLabel(describe(i))}>
      <i style="height:${100 * value / max}%;background:${color}"></i>
      <span>${tick}</span></div>`;
  });
  const points = rates?.map((rate, i) => rate === null ? "" :
    `<circle cx="${(i + .5) * 10}" cy="${100 - rate * 100}" r="1.7"/>`).join("");
  const curve = rates?.map((rate, i) => rate === null ? "" :
    `${rates[i - 1] == null ? "M" : "L"}${(i + .5) * 10},${100 - rate * 100}`).join(" ");
  return `<div class="histogram">
    <div class="forecastScale">${[max, max * .75, max / 2, max * .25, 0].map(n => `<span>${fmt(n)}</span>`).join("")}</div>
    <div class="bins ${rates ? "hours" : "difficulty"}">${columns.join("")}
      ${rates ? `<svg viewBox="0 0 240 100" preserveAspectRatio="none" aria-hidden="true">
        <path d="${curve}" fill="none" stroke="currentColor" vector-effect="non-scaling-stroke" stroke-width="1.5"/>${points}</svg>` : "<span class='lastTick'>100%</span>"}
    </div>
    ${rates ? '<div class="forecastScale"><span>100%</span><span>50%</span><span>0%</span></div>' : ""}
  </div>`;
}

function retentionPlot(groups, length, end, span) {
  const labels = ["Young", "Mature", "Total"].map(t);
  const periods = groups.map(([young, yPass, mature, mPass], i) => {
    const start = i * span, stop = Math.min(length, start + span) - 1;
    const date = dateText(end + stop);
    const range = start === stop ? date : date + " – " + dateText(end + start);
    const counts = [young, mature, young + mature];
    const passes = [yPass, mPass, yPass + mPass];
    const rates = counts.map((n, k) => n ? passes[k] / n : null);
    const details = labels.map((label, k) => label + " · " + pct(passes[k], counts[k]));
    const summary = [range, ...details, t("Count") + " · " + fmt(counts[2])].join("\n");
    return { date, rates, summary };
  }).reverse();
  const minimum = Math.min(.8, ...periods.flatMap(p => p.rates).filter(r => r !== null));
  const step = Math.ceil((100 - minimum * 100) / 20) * 5;
  const ticks = Array.from({length: 5}, (_, i) => 100 - i * step);
  const series = labels.map((_, k) => {
    let path = "", points = "";
    periods.forEach(({rates}, i) => {
      if (rates[k] === null) return;
      const x = (i + .5) * 100 / periods.length;
      const y = (1 - rates[k]) * 2500 / step;
      const command = periods[i - 1]?.rates[k] == null ? "M" : "L";
      path += `${command}${x},${y} `;
      points += `<i style="left:${x}%;top:${y}%"></i>`;
    });
    return `<div class="trend trend${k}"><svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
      <path d="${path}" fill="none" stroke="currentColor" vector-effect="non-scaling-stroke"/></svg>${points}</div>`;
  });
  const targets = periods.map(({date, summary}) =>
    `<div class="bin" ${chartLabel(summary)}><span>${date}</span></div>`).join("");
  const counts = [sum(groups, 0), sum(groups, 2)];
  const passes = [sum(groups, 1), sum(groups, 3)];
  counts.push(counts[0] + counts[1]);
  passes.push(passes[0] + passes[1]);
  const key = labels.map((label, k) =>
    `<span><b class="trend${k}"></b>${label} · ${pct(passes[k], counts[k])}</span>`);
  return `<div class="chartKey">${key.join("")}</div>
    <div class="histogram"><div class="forecastScale">${ticks.map(n => `<span>${n}%</span>`).join("")}</div>
    <div class="bins retention">${targets}${series.join("")}</div></div>
    <div class="chartMedian">${reviewCount(counts[2])}</div>`;
}

function reviewCharts(length, end) {
  const first = dateAgo(end + length - 1).toISOString().slice(0, 10);
  const last = dateAgo(end).toISOString().slice(0, 10);
  const hours = Array.from({length: 24}, () => [0, 0]);
  const groups = Array.from({length: length === 7 ? 7 : 6}, () => [0, 0, 0, 0]);
  const span = Math.ceil(length / groups.length);
  for (const [date, hour, count, passed, ...retention] of charts.hourly) {
    if (date < first || date > last) continue;
    hours[hour][0] += count;
    hours[hour][1] += passed;
    const group = groups[Math.floor((Date.parse(last) - Date.parse(date)) / DAY / span)];
    retention.forEach((value, i) => group[i] += value);
  }
  const rates = hours.map(([n, passed]) => n ? passed / n : null);
  const bars = histogram(hours.map(row => row[0]), i =>
    `${String(i).padStart(2, "0")}:00 · ${reviewCount(hours[i][0])}\n${t("Pass rate")} · ${pct(hours[i][1], hours[i][0])}`, rates);
  return `<div class="double">
    <section class="panel statChart"><h3>${t("Hourly breakdown")}</h3>
      <div class="chartKey"><span><i></i>${t("Reviews")}</span><span><b></b>${t("Pass rate")}</span></div>${bars}</section>
    <section class="panel statChart"><h3>${t("Retention")} ${infoButton("Pass rate for intervals of at least one day. Mature starts at 21 days.")}</h3>
      ${retentionPlot(groups, length, end, span)}</section></div>`;
}

function cardCounts() {
  const labels = ["New", "Learning", "Relearning", "Young", "Mature", "Suspended", "Buried"];
  const total = charts.counts.reduce((a,b) => a+b, 0);
  const point = angle => [100 + 93 * Math.sin(angle), 100 - 93 * Math.cos(angle)].join(" ");
  let angle = 0;
  const sectors = [], rows = [];
  charts.counts.forEach((count, i) => {
    const name = t(labels[i]);
    const color = `var(--count-${labels[i].toLowerCase()})`;
    const share = (count / (total || 1)).toLocaleString(locale(), {style:"percent", maximumFractionDigits:2});
    const label = chartLabel(`${name} · ${fmt(count)} · ${share}`);
    if (count) {
      const start = angle;
      angle += Math.PI * 2 * count / total;
      const shape = count === total ? 'circle cx="100" cy="100" r="93"' :
        `path d="M100 100 L${point(start)} A93 93 0 ${count > total / 2 ? 1 : 0} 1 ${point(angle)} Z"`;
      sectors.push(`<${shape} fill="${color}" ${label}/>`);
    }
    rows.push(`<div><i style="background:${color}"></i>${name}<b>${fmt(count)}</b><span>${share}</span></div>`);
  });
  return `<section class="panel statChart"><h3>${t("Card counts")}</h3>
    <div class="cardMix"><svg viewBox="0 0 200 200">${sectors.join("")}</svg>
    <div class="cardKey">${rows.join("")}<div><i></i>${t("Total")}<b>${fmt(total)}</b></div></div></div></section>`;
}

function mcpUsage() {
  const {tools, counts} = prefs.mcp;
  const rows = tools.map(({name}) => [name, counts[name] || 0]);
  const peak = Math.max(1, ...rows.map(([, count]) => count));
  const bars = rows.map(([name, count], i) => {
    const color = `color-mix(in srgb, var(--hot) ${Math.round(100 * i / (rows.length - 1))}%, var(--sub))`;
    return `<div class="usageRow" ${chartLabel(name + " · " + fmt(count))}>
      <span>${name}</span><div><i style="width:${100 * count / peak}%;background:${color}"></i></div>
      <b>${fmt(count)}</b></div>`;
  }).join("");
  return `<section class="panel statChart mcpUsage"><h3>${t("MCP tool calls")}</h3>
    <div class="usageBars">${bars}</div>
    <div class="chartMedian">${t("All time · This profile")} · ${fmt(sum(rows, 1))}</div></section>`;
}
function extraCharts(length, end) {
  const bars = histogram(charts.difficulty, i =>
    `${5*i}–${5*i+5}% · ${t("Cards")} · ${fmt(charts.difficulty[i])}`);
  const median = charts.median == null ? "—" : charts.median.toLocaleString(locale(), {style:"percent"});
  return (end < 0 ? "" : reviewCharts(length, end)) + `<div class="double">${cardCounts()}
    <section class="panel statChart"><h3>${t("Card difficulty")}</h3>${bars}
    <div class="chartMedian">${t("Median difficulty")} · ${median}</div></section></div>
    ${prefs.mcp.enabled ? `<div class="double">${mcpUsage()}</div>` : ""}`;
}
