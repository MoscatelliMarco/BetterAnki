// Normalize sparse review rows to local study dates supplied by Anki.
// UTC arithmetic on those date strings avoids DST changing the number of cells.
const DAY = 86400000;
const sum = (a, k) => a.reduce((n, r) => n + r[k], 0);
const pct = (n, d) =>
  d
    ? ((n * 100) / d).toLocaleString(locale(), { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + "%"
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
  if (prefs.lang === "pl") {
    const form = new Intl.PluralRules("pl").select(count);
    return fmt(count) + " " + ({ one: "powtórka", few: "powtórki" }[form] ?? "powtórek");
  }
  return fmt(count) + " " + t("reviews");
}
function dayAttributes(n, row) {
  const date = dateText(n, { dateStyle: "medium" });
  const details = reviewCount(row[0]) + (row[1] > 0 ? " · " + timeStr(row[1]) : "");
  return `data-date="${esc(date)}" data-details="${esc(details)}" aria-label="${esc(date + " · " + details)}"`;
}
function hideDay() {
  $("#dayTooltip")?.remove();
}
document.addEventListener("pointerover", event => {
  const cell = event.target.closest(".cell[data-date]");
  if (!cell || cell.contains(event.relatedTarget)) return;
  hideDay();
  const tip = document.createElement("div");
  tip.id = "dayTooltip";
  tip.role = "tooltip";
  const heading = document.createElement("strong");
  heading.textContent = cell.dataset.date;
  tip.append(heading, cell.dataset.details);
  $("#swiss").append(tip);
  const box = cell.getBoundingClientRect();
  const left = box.left + (box.width - tip.offsetWidth) / 2;
  tip.style.left = Math.max(8, Math.min(left, innerWidth - tip.offsetWidth - 8)) + "px";
  const above = box.top - tip.offsetHeight - 8;
  tip.style.top = (above >= 8 ? above : box.bottom + 8) + "px";
});
document.addEventListener("pointerout", event => {
  const cell = event.target.closest(".cell[data-date]");
  if (cell && !cell.contains(event.relatedTarget)) hideDay();
});
document.addEventListener("scroll", hideDay, true);
window.addEventListener("resize", hideDay);
const historyEnd = { Decks: 0, Stats: 0 };
const homePeriod = 365;
function hasPreviousHistory() {
  const size = screen === "Stats" ? period : homePeriod;
  const history = screen === "Stats" ? statsHistory : data.history;
  const end = historyEnd[screen] + size;
  const first = dateAgo(end + size - 1).toISOString().slice(0, 10);
  const last = dateAgo(end).toISOString().slice(0, 10);
  return history?.rows.some(([day, reviews]) => reviews > 0 && day >= first && day <= last);
}
function historyControls() {
  const end = historyEnd[screen];
  return `<span class="historyControls">
    <button data-history="-1" ${hasPreviousHistory() ? "" : "disabled"} aria-label="${t("Previous")}">${ic("left")}</button>
    <button data-history="1" aria-label="${t("Next")}" ${end ? "" : "disabled"}>${ic("right")}</button>
  </span>`;
}
function moveHistory(direction) {
  if (direction < 0 && !hasPreviousHistory()) return;
  const size = screen === "Stats" ? period : homePeriod;
  const end = historyEnd[screen] - direction * size;
  if (end < 0 || !Number.isSafeInteger(end) || !Number.isFinite(+dateAgo(end + size))) return;
  historyEnd[screen] = end;
  const old = $(".heat");
  const scroll = old.scrollLeft;
  render(true);
  const next = $(".heat");
  if (!next || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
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
 <div class="legend"><span>${reviewCount(sum(days, 0))}</span>${historyControls()}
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
  return `<div class="historyFrame"><div class="heat" style="--weeks:${cols}"><div class="months" style="${grid}">${months}</div><div class="mapbody"><div class="dow">${dow}</div><div class="cells" style="${grid}">${cells}</div></div></div></div><div class="legend"><span>${reviewCount(sum(days, 0))}</span>${historyControls()}<span class="flex">${t("Less")} ${[0, 18, 37, 57, 78, 100]
    .map(n => '<i class="cell" style="--pct:' + n + '%"></i>')
    .join("")} ${t("More")}</span></div>`;
}
function activity(a, detail = false) {
  const week = detail ? null : series(data.history, 7);
  const current = week?.at(-1);
  const metrics = detail
    ? [
        [fmt(sum(a, 0)), "Reviews"],
        [timeStr(sum(a, 1)), "Study time"],
        [recall(a), "Review recall"],
        [sum(a, 0) ? (sum(a, 1) / sum(a, 0) / 1000).toFixed(1) + "s" : "—", "Per answer"]
      ]
    : [
        [fmt(current[0]), "Reviews today"],
        [fmt(current[8]), "Cards studied"],
        [timeStr(current[1]), "Study time today"],
        [recall(week), "7-day recall"]
      ];
  return `<section class="panel activity"><div class="line"><h2>${t("Review activity")}</h2>${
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
  [90, "Trimestral"],
  [365, "Yearly"]
];
let period = homePeriod,
  scope = "",
  statsHistory;
async function getStats() {
  const id = scope;
  statsHistory = id ? null : data.history;
  if (id) {
    let result;
    try {
      result = await rpc("history", { deck: id });
    } catch (e) {
      if (scope === id && screen === "Stats") {
        scope = "";
        statsHistory = data.history;
        render(true);
      }
      throw e;
    }
    if (scope !== id || screen !== "Stats") return;
    statsHistory = result;
  }
  render(true);
}
function details() {
  const title = scope ? pathOf(scope) : t("All decks");
  const end = historyEnd.Stats;
  const a = statsHistory ? series(statsHistory, period, end) : null;
  const header = `<div class="title"><div><h1>${t("Statistics")}</h1><p class="muted">${esc(title)} ${
    a ? " · " + dateText(end + a.length - 1, period === 365 ? { dateStyle: "medium" } : undefined) + " – " + dateText(end, { dateStyle: "medium" }) : ""
  }</p></div><div class="flex">${picker("scope", scope)}${dropdown("period", period, periods)}</div></div>`;
  if (!a) return '<div class="page details">' + header + t("Loading…") + "</div>";
  const [run] = streaks(series(statsHistory, 0)),
    [, longRun] = streaks(a);
  const rows = [
    ["Days studied", a.filter(r => r[0]).length + " " + t("of") + " " + fmt(a.length)],
    ["Reviews per day", fmt(Math.round(sum(a, 0) / a.length))],
    ["Current streak", dayCount(run)],
    ["Longest streak", dayCount(longRun)],
    ["Most reviews in one day", fmt(Math.max(...a.map(r => r[0])))]
  ];
  const habits = `<section class="panel habits"><h3>${t("Study habits")}</h3>${rows
    .map(([key, val]) => `<div class="detailrow"><span>${t(key)}</span><b>${val}</b></div>`)
    .join("")}</section>`;
  return `<div class="page details">${header}<div class="analysis">${activity(
    a,
    true
  )}<div class="double">${habits + distribution(a)}</div></div><p class="hint">${t(
    "Recall counts Hard, Good and Easy on review cards."
  )} ${t(
    scope ? "Includes subdecks, grouped by current deck." : "All decks includes reviews of deleted cards."
  )}</p></div>`;
}
