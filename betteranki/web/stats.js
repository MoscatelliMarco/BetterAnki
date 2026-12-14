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
function series(history, count) {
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
        dateAgo(count - i - 1)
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
function tooltipDay(n, r) {
  return (
    dateText(n, { dateStyle: "medium" }) + " · " + fmt(r[0]) + " " + t("reviews") + " · " + timeStr(r[1])
  );
}
function calendar(days) {
  const cols = 7;
  return `<div class="heat short"><div class="calendar" style="--cols:${cols}">${
    days.length < 7 ? '<div class="placeholder"></div>'.repeat(7 - days.length) : ""
  }${days
    .map((r, j) => {
      const n = days.length - j - 1;
      return `<div class="cell" style="--pct:${shade(r[0])}%" title="${tooltipDay(
        n,
        r
      )}"><span>${dateText(n, { day: "numeric" })}</span><b>${fmt(r[0])}</b></div>`;
    })
    .join("")}</div>
 <div class="legend"><span>${dateText(days.length - 1)}</span><span>${fmt(sum(days, 0))} ${t(
    "reviews"
  )}</span><span>${dateText(0)}</span></div></div>`;
}
function heat(days) {
  if (days.length <= 35) return calendar(days);
  const offset = (dateAgo(days.length - 1).getUTCDay() + 6) % 7,
    cols = Math.ceil((days.length + offset) / 7);
  const grid = "grid-template-columns:repeat(" + cols + ",minmax(0,1fr))";
  let cells = "<i></i>".repeat(offset),
    months = "",
    prev = "";
  days.forEach((r, i) => {
    const j = i + offset,
      n = days.length - 1 - i,
      d = dateAgo(n);
    let m = dateText(n, {
      month: "short",
      ...(days.length > 366 && d.getUTCMonth() === 0 ? { year: "2-digit" } : {})
    });
    if (!(j % 7) && m !== prev) {
      prev = m;
      if (n >= 11) months += '<span style="grid-column:' + (j / 7 + 1) + '">' + m + "</span>";
    }
    const c = r[0];
    cells += `<i class="cell" style="--pct:${shade(c)}%" title="${tooltipDay(n, r)}"></i>`;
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
  return `<div class="heat" style="--weeks:${cols}"><div class="months" style="${grid}">${months}</div><div class="mapbody"><div class="dow">${dow}</div><div class="cells" style="${grid}">${cells}</div></div><div class="legend"><span>${fmt(
    sum(days, 0)
  )} ${t("reviews")}</span><span class="flex">${t("Less")} ${[0, 18, 37, 57, 78, 100]
    .map(n => '<i class="cell" style="--pct:' + n + '%"></i>')
    .join("")} ${t("More")}</span></div></div>`;
}
function weekly(a) {
  const m = Math.max(1, ...a.map(r => r[0]));
  return `<div class="week"><span class="muted">${t("Last 7 days")}</span><b>${fmt(
    sum(a, 0)
  )}</b><div class="bars">${a
    .map(
      (r, j) =>
        '<i style="height:' +
        (r[0] / m) * 100 +
        '%" title="' +
        dateText(6 - j) +
        " · " +
        fmt(r[0]) +
        '"></i>'
    )
    .join("")}</div><div class="xlab">${a
    .map((_, j) => "<span>" + dateText(6 - j, { weekday: "narrow" }) + "</span>")
    .join("")}</div></div>`;
}
function activity(a, detail = false) {
  const current = a.at(-1),
    week = series(detail ? statsHistory : data.history, 7);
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
  }</div><div class="charts">${heat(a) + weekly(week)}</div><div class="mets">${metrics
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
  [7, "Last 7 days"],
  [28, "Last 28 days"],
  [90, "Last 90 days"],
  [365, "Last year"],
  [0, "All"]
];
let period = 28,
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
  const a = statsHistory ? series(statsHistory, period) : null;
  const header = `<div class="title"><div><h1>${t("Statistics")}</h1><p class="muted">${esc(title)} ${
    a ? " · " + dateText(a.length - 1) + " – " + dateText(0, { dateStyle: "medium" }) : ""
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
