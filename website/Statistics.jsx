import React, { useState } from "react";
import {
  ChevronLeft,
  ChevronRight,
  ChevronDown,
  Layers,
  ArrowUpRight
} from "lucide-react";
import "./statistics.css";

const periods = [
  [7, "Weekly"],
  [30, "Monthly"],
  [90, "Trimestral"],
  [365, "Yearly"]
];
export const initialStats = { deck: "All decks", period: 365, offset: 0 };
const day = 86400000;
const today = Date.UTC(2026, 8, 16);
const dateFormat = new Intl.DateTimeFormat("en-GB", {
  dateStyle: "medium",
  timeZone: "UTC"
});
const monthFormat = new Intl.DateTimeFormat("en-GB", {
  month: "short",
  timeZone: "UTC"
});
const number = n => n.toLocaleString("en-GB");
const duration = seconds =>
  seconds >= 3600
    ? Math.floor(seconds / 3600) +
      "h " +
      Math.floor((seconds % 3600) / 60) +
      "m"
    : seconds && seconds < 60
    ? seconds + "s"
    : Math.floor(seconds / 60) + " min";
const percent = (n, total) =>
  total ? ((100 * n) / total).toFixed(1) + "%" : "—";

// Generate a fixed sample collection so overlapping date ranges and parent decks agree.
function sampleHistory() {
  let seed = 9182;
  const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  return Array.from({ length: 365 * 3 }, (_, i) => {
    const active = i < 24 || (i !== 24 && random() > 0.1);
    const volume = active ? 10 + random() ** 1.5 * 450 : 0;
    const decks = Array.from({ length: 5 }, () => {
      const count = Math.round(volume * random() * 0.4);
      const again = Math.floor(count * (0.07 + 0.12 * random()));
      const hard = Math.floor(count * (0.1 + 0.14 * random()));
      const easy = Math.floor(count * (0.04 + 0.15 * random()));
      return [
        again,
        hard,
        count - again - hard - easy,
        easy,
        Math.round(count * (5 + 4 * random()))
      ];
    });
    return { date: new Date(today - i * day), decks };
  }).reverse();
}
const sampleRows = sampleHistory();
function rowsFor(index) {
  return sampleRows.map(({ date, decks }) => {
    const selected =
      index < 0 ? decks : index === 0 ? decks.slice(0, 2) : [decks[index - 1]];
    const totals = selected[0].map((_, i) =>
      selected.reduce((sum, row) => sum + row[i], 0)
    );
    const seconds = totals.pop();
    return {
      date,
      seconds,
      ratings: totals,
      count: totals.reduce((a, b) => a + b, 0)
    };
  });
}
function streak(days) {
  let longest = 0,
    current = 0;
  for (const row of days) {
    current = row.count ? current + 1 : 0;
    longest = Math.max(longest, current);
  }
  return { current, longest };
}

function ActivityGrid({ days }) {
  const [tip, setTip] = useState(null);
  const compact = days.length > 35;
  const skip = compact ? (days[0].date.getUTCDay() + 6) % 7 : 0;
  const weeks = Math.ceil((days.length + skip) / 7);
  const months = [];
  if (compact)
    for (let i = (7 - skip) % 7; i < days.length - 10; i += 7) {
      const label = monthFormat.format(days[i].date);
      if (months.at(-1)?.label !== label)
        months.push({ label, col: 1 + Math.floor((i + skip) / 7) });
    }
  function show(event, label) {
    const cell = event.currentTarget.getBoundingClientRect();
    const grid = event.currentTarget
      .closest(".activity-grid")
      .getBoundingClientRect();
    const viewport = event.currentTarget
      .closest(".shot")
      .getBoundingClientRect();
    const below = cell.top - viewport.top < 46;
    setTip({
      label,
      x: cell.left + cell.width / 2 - grid.left,
      y: (below ? cell.bottom : cell.top) - grid.top,
      below
    });
  }
  const scrollToLatest = React.useCallback(el => {
    if (el) el.scrollLeft = el.scrollWidth;
  }, []);
  return (
    <div className="activity-grid" onPointerLeave={() => setTip(null)}>
      <div
        className="map-scroll"
        onScroll={() => setTip(null)}
        ref={scrollToLatest}
      >
        <div
          className={compact ? "long-map" : "short-map"}
          style={{ "--weeks": weeks }}
        >
          {compact && (
            <>
              <div className="map-months">
                {months.map(({ label, col }) => (
                  <span key={col} style={{ gridColumn: col }}>
                    {label}
                  </span>
                ))}
              </div>
              <div className="map-weekdays">
                <span>Mon</span>
                <span>Wed</span>
                <span>Fri</span>
              </div>
            </>
          )}
          <div className="map-days">
            {Array.from({ length: skip }, (_, i) => (
              <i key={i} />
            ))}
            {days.map(({ count, date, seconds }) => {
              const label =
                dateFormat.format(date) +
                " · " +
                number(count) +
                " reviews" +
                (seconds ? " · " + duration(seconds) : "");
              const intensity = !count
                ? 0
                : count < 50
                ? 18
                : count < 125
                ? 37
                : count < 250
                ? 57
                : count < 400
                ? 78
                : 100;
              return (
                <span
                  className="activity-cell"
                  key={date.getTime()}
                  style={{ "--level": intensity + "%" }}
                  aria-label={label}
                  onPointerEnter={e => show(e, label)}
                  onPointerDown={e => show(e, label)}
                  onPointerLeave={() => setTip(null)}
                >
                  {!compact && (
                    <>
                      <span>{date.getUTCDate()}</span>
                      <b>{count}</b>
                    </>
                  )}
                </span>
              );
            })}
          </div>
        </div>
      </div>
      {tip && (
        <div
          role="tooltip"
          style={{
            "--cell-x": tip.x + "px",
            top: tip.y,
            translate: tip.below ? "-50% 6px" : undefined
          }}
        >
          {tip.label}
        </div>
      )}
    </div>
  );
}

export default function Statistics({ decks, filters, setFilters, openStats }) {
  const { deck, period, offset } = filters;
  const index = decks.findIndex(([name]) => name === deck);
  const rows = React.useMemo(() => rowsFor(index), [index]);
  const end = rows.length - offset;
  const days = rows.slice(Math.max(0, end - period), end);
  const sum = fn => days.reduce((total, row) => total + fn(row), 0);
  const count = sum(row => row.count);
  const seconds = sum(row => row.seconds);
  const ratings = ["Again", "Hard", "Good", "Easy"].map((label, i) => [
    label,
    sum(row => row.ratings[i])
  ]);
  const range =
    dateFormat.format(days[0].date) +
    " – " +
    dateFormat.format(days.at(-1).date);
  const metrics = [
    [number(count), "Reviews"],
    [duration(seconds), "Study time"],
    [percent(count - ratings[0][1], count), "Review recall"],
    [count ? (seconds / count).toFixed(1) + "s" : "—", "Per answer"]
  ];
  const habits = [
    [
      "Days studied",
      days.filter(row => row.count).length + " of " + days.length
    ],
    ["Reviews per day", number(Math.round(count / days.length))],
    ["Current streak", streak(rows).current + " days"],
    ["Longest streak", streak(days).longest + " days"],
    ["Most reviews in one day", number(Math.max(...days.map(row => row.count)))]
  ];
  return (
    <div className={"statistics" + (openStats ? " overview" : "")}>
      {!openStats && (
        <div className="stats-heading">
          <div>
            <h2>Statistics</h2>
            <p>
              {deck} · {range}
            </p>
          </div>
          <div className="stats-filters">
            <label>
              <Layers />
              <select
                aria-label="Statistics deck"
                value={deck}
                onChange={e =>
                  setFilters({ ...filters, deck: e.target.value, offset: 0 })
                }
              >
                <option>All decks</option>
                {decks.map(([name]) => (
                  <option key={name}>{name}</option>
                ))}
              </select>
              <ChevronDown />
            </label>
            <label>
              <select
                aria-label="Statistics period"
                value={period}
                onChange={e =>
                  setFilters({
                    ...filters,
                    period: Number(e.target.value),
                    offset: 0
                  })
                }
              >
                {periods.map(([n, label]) => (
                  <option value={n} key={n}>
                    {label}
                  </option>
                ))}
              </select>
              <ChevronDown />
            </label>
          </div>
        </div>
      )}
      <section className="stats-panel">
        <div className="stats-heading">
          <h3>Review activity</h3>
          {openStats && (
            <button onClick={openStats}>
              Statistics <ArrowUpRight />
            </button>
          )}
        </div>
        <ActivityGrid key={deck + range} days={days} />
        <div className="stats-nav">
          <span>{number(count)} reviews</span>
          <div>
            {[-1, 1].map(dir => (
              <button
                key={dir}
                aria-label={dir < 0 ? "Previous period" : "Next period"}
                disabled={dir < 0 ? end <= period : offset === 0}
                onClick={() =>
                  setFilters({ ...filters, offset: offset - dir * period })
                }
              >
                {dir < 0 ? <ChevronLeft /> : <ChevronRight />}
              </button>
            ))}
          </div>
          <span>{range}</span>
        </div>
        <div className="stats-metrics">
          {metrics.map(([value, label]) => (
            <div key={label}>
              <strong>{value}</strong>
              {label}
            </div>
          ))}
        </div>
      </section>
      {!openStats && (
        <>
          <div className="stats-pair">
            <section className="stats-panel">
              <h3>Study habits</h3>
              {habits.map(([label, value]) => (
                <div className="stats-row" key={label}>
                  {label}
                  <b>{value}</b>
                </div>
              ))}
            </section>
            <section className="stats-panel">
              <h3>Answer ratings</h3>
              <div className="rating-bar">
                {ratings.map(([name, n]) => (
                  <i key={name} style={{ flex: n }} />
                ))}
              </div>
              {ratings.map(([name, n], i) => (
                <div className="stats-row" key={name}>
                  <span className={"dot dot-" + i} />
                  {name}
                  <span>{number(n)}</span>
                  <b>{percent(n, count)}</b>
                </div>
              ))}
            </section>
          </div>
          <p>
            Recall counts Hard, Good and Easy on review cards.{" "}
            {deck === "All decks"
              ? "All decks includes reviews of deleted cards."
              : "Includes subdecks, grouped by current deck."}
          </p>
        </>
      )}
    </div>
  );
}
