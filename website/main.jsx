import React, { useState } from "react";
import { createRoot } from "react-dom/client";
import {
  BrowserRouter,
  Routes,
  Route,
  Link,
  useSearchParams
} from "react-router";
import {
  ArrowDown,
  ArrowRight,
  ArrowUpRight,
  Check,
  ChevronDown,
  ChevronRight,
  Copy,
  Download,
  Layers,
  ChartColumn,
  Search,
  Clock3,
  Flame,
  BookOpen,
  Moon,
  Sun
} from "lucide-react";
import "./style.css";
import Statistics, { initialStats } from "./Statistics";

const code = "1458682785";
const anki = "https://ankiweb.net/shared/info/" + code;
const github = "https://github.com/MoscatelliMarco/BetterAnki";

function CopyCode() {
  const [status, setStatus] = useState("");
  async function copy() {
    try {
      await navigator.clipboard.writeText(code);
      setStatus("Copied!");
    } catch {
      setStatus(code);
    }
    setTimeout(() => setStatus(""), 3000);
  }
  return (
    <button className="button copy" onClick={copy} aria-live="polite">
      {status === "Copied!" ? <Check /> : <Copy />}
      {status || "Copy add-on code"}
    </button>
  );
}

function Cards({ side }) {
  return (
    <div aria-hidden="true" className={"art " + side}>
      <div className="stack">
        <div className="card back" />
        <div className="card middle" />
        <svg className="card" viewBox="0 0 170 128">
          {side === "left" ? (
            <>
              <circle fill="var(--red)" cx="84" cy="51" r="32" />
              <path
                fill="#191917"
                d="M0 104 54 56 93 93 124 66 170 103V128H0Z"
              />
              <path fill="#191917" d="M0 113 76 79 170 120V128H0Z" />
            </>
          ) : (
            <g transform="translate(85 64)">
              {Array.from({ length: 12 }, (_, i) => (
                <ellipse
                  key={i}
                  transform={"rotate(" + i * 30 + ")"}
                  cy="-26"
                  rx="8.6"
                  ry="22"
                  fill="#fffdf3"
                />
              ))}
              <circle r="15" fill="var(--red)" />
            </g>
          )}
        </svg>
      </div>
      <svg
        className="rays"
        viewBox="0 0 60 60"
        fill="none"
        stroke="currentColor"
        strokeWidth="4"
        strokeLinecap="round"
      >
        <path d="M43 23 38 5M26 32 7 19M21 49 6 48" />
      </svg>
    </div>
  );
}

const screens = [
  ["Decks", Layers],
  ["Review", BookOpen],
  ["Browse", Search],
  ["Stats", ChartColumn]
];
const decks = [
  ["Astronomy", 486, 38, 12, 4],
  ["Solar System", 218, 14, 5, 3],
  ["Stars", 268, 24, 7, 1],
  ["Design History", 342, 19, 7, 0],
  ["Music Theory", 176, 8, 2, 1],
  ["World Geography", 512, 31, 6, 2]
];

function Dashboard({ review, children }) {
  const [expanded, toggle] = useState(true);
  const [search, setSearch] = useState("");
  return (
    <div className="dashboard">
      <div className="today">
        <div>
          <h2>Today</h2>Wednesday, 16 September
        </div>
        {[
          [96, "Due"],
          [24, "New"],
          [7, "Learning"]
        ].map(([n, label]) => (
          <div key={label}>
            <strong>{n}</strong>
            {label}
          </div>
        ))}
        <button onClick={review}>
          Study now <ArrowRight />
        </button>
      </div>
      <div className="recent">
        <span>
          <Clock3 /> Recent
        </span>
        {[2, 3, 4, 5].map(i => (
          <span key={i}>
            <i />
            {decks[i][0]}
            <small>{decks[i][2]} due</small>
          </span>
        ))}
      </div>
      <div className="all">
        <h3>All decks</h3>
        <label>
          <Search />
          <input
            aria-label="Find a deck"
            placeholder="Find a deck"
            value={search}
            onChange={e => setSearch(e.target.value)}
          />
        </label>
      </div>
      <table>
        <thead>
          <tr>
            {["Deck", "Cards", "Due", "New", "Learning"].map(h => (
              <th key={h}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {decks.map(([title, ...numbers], i) => {
            if (
              search
                ? !title.toLowerCase().includes(search.toLowerCase())
                : !expanded && (i === 1 || i === 2)
            )
              return null;
            return (
              <tr key={title} className={i === 1 || i === 2 ? "childRow" : ""}>
                <td className={i === 1 || i === 2 ? "child" : ""}>
                  {i === 0 ? (
                    <button
                      aria-expanded={expanded}
                      onClick={() => toggle(!expanded)}
                    >
                      {expanded ? <ChevronDown /> : <ChevronRight />}
                      {title}
                    </button>
                  ) : (
                    title
                  )}
                </td>
                {numbers.map((n, j) => (
                  <td key={j}>{n}</td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
      {!decks.some(([name]) =>
        name.toLowerCase().includes(search.toLowerCase())
      ) && <p>No matching decks</p>}
      {children}
    </div>
  );
}

function Preview({ theme, toggleTheme }) {
  const [params, setParams] = useSearchParams();
  const page =
    screens.find(([name]) => name.toLowerCase() === params.get("view"))?.[0] ||
    "Decks";
  const show = name =>
    setParams(name === "Decks" ? {} : { view: name.toLowerCase() }, {
      replace: true
    });
  const dark = theme === "dark";
  const [stats, setStats] = useState(initialStats);
  const [overview, setOverview] = useState(initialStats);
  return (
    <section className="preview" aria-label="BetterAnki preview">
      <div className={"window " + (dark ? "dark" : "")}>
        <div className="toolbar">
          <b>
            <img src="/icon.svg" alt="" />
            Anki
          </b>
          <div>
            {screens.map(([name, Icon]) => (
              <button
                key={name}
                onClick={() => show(name)}
                aria-pressed={name === page}
              >
                <Icon />
                {name}
              </button>
            ))}
          </div>
          <span>
            24 <Flame className="fire" />
          </span>
        </div>
        <div className={"shot " + page.toLowerCase()} key={page}>
          {page === "Decks" ? (
            <Dashboard review={() => show("Review")}>
              <Statistics
                decks={decks}
                filters={overview}
                setFilters={setOverview}
                openStats={() => show("Stats")}
              />
            </Dashboard>
          ) : page === "Stats" ? (
            <Statistics decks={decks} filters={stats} setFilters={setStats} />
          ) : (
            <img
              src={"/" + page.toLowerCase() + ".png"}
              alt={page + " screen in BetterAnki"}
            />
          )}
        </div>
      </div>
      <button className="preview-theme" onClick={toggleTheme}>
        Check BetterAnki in {dark ? "light" : "dark"} mode
      </button>
    </section>
  );
}

function App() {
  const root = document.documentElement;
  const [theme, setTheme] = useState(root.dataset.theme);
  React.useEffect(() => {
    const system = window.matchMedia?.("(prefers-color-scheme: dark)");
    const sync = () => setTheme(root.dataset.theme);
    system?.addEventListener?.("change", sync);
    sync();
    return () => system?.removeEventListener?.("change", sync);
  }, [root]);
  const nextTheme = theme === "dark" ? "light" : "dark";
  const label = `Switch to ${nextTheme} mode`;
  function toggleTheme() {
    root.dataset.preference = nextTheme;
    window.applyTheme();
    setTheme(root.dataset.theme);
    try {
      localStorage.setItem("betteranki-theme", nextTheme);
    } catch {
      // Keep the theme active for this page when storage is blocked.
    }
  }

  return (
    <>
      <header>
        <Link to="/" className="brand">
          <img src="/icon.svg" alt="" />
          BetterAnki
        </Link>
        <nav>
          <a href={github} target="_blank" rel="noopener noreferrer">
            <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
              <path d="M12 .7A11.5 11.5 0 008.36 23.1c.58.1.79-.25.79-.56v-2.15c-3.2.7-3.87-1.36-3.87-1.36-.52-1.33-1.28-1.68-1.28-1.68-1.04-.71.08-.7.08-.7 1.15.08 1.76 1.19 1.76 1.19 1.02 1.76 2.69 1.25 3.35.96.1-.74.4-1.25.73-1.54-2.55-.29-5.24-1.28-5.24-5.69 0-1.26.45-2.29 1.19-3.1-.12-.29-.52-1.46.11-3.05 0 0 .97-.31 3.16 1.18a11 11 0 015.76 0c2.19-1.49 3.16-1.18 3.16-1.18.63 1.59.23 2.76.11 3.05a4.47 4.47 0 011.19 3.1c0 4.42-2.69 5.39-5.26 5.68.42.36.78 1.06.78 2.14v3.15c0 .31.21.67.8.56A11.5 11.5 0 0012 .7Z" />
            </svg>
            GitHub
          </a>
          <button
            className="theme-toggle"
            title={label}
            aria-label={label}
            onClick={toggleTheme}
          >
            {theme === "dark" ? <Sun /> : <Moon />}
          </button>
          <a href="#install">
            How to install <ArrowDown />
          </a>
        </nav>
      </header>
      <main>
        <section className="hero">
          <Cards side="left" />
          <Cards side="right" />
          <h1>
            Anki, <em>redesigned.</em>
          </h1>
          <p>
            A fresh look for Anki Desktop. Same cards, same schedule,
            <br className="wide" /> a cleaner way to study.
          </p>
          <div className="actions">
            <a
              className="button primary"
              href={anki}
              target="_blank"
              rel="noopener noreferrer"
            >
              <Download />
              Get on AnkiWeb
            </a>
            <CopyCode />
          </div>
        </section>
        <Preview theme={theme} toggleTheme={toggleTheme} />
        <section id="install">
          <h2>
            How to install<span>.</span>
          </h2>
          <p>For Anki Desktop 26.05 or later (Qt 6).</p>
          <ol>
            <li>
              In Anki, open <b>Tools → Add-ons → Get Add-ons</b>.
            </li>
            <li>
              Paste <b>{code}</b> and click <b>OK</b>. <CopyCode />
            </li>
            <li>Restart Anki to use BetterAnki.</li>
          </ol>
          <a href={anki} target="_blank" rel="noopener noreferrer">
            View on AnkiWeb <ArrowUpRight />
          </a>
        </section>
      </main>
      <footer>
        Made with ❤️ by{" "}
        <a
          href="https://marcomoscatelli.com/"
          target="_blank"
          rel="noopener noreferrer"
        >
          Marco Moscatelli
        </a>
      </footer>
    </>
  );
}

createRoot(document.getElementById("root")).render(
  <BrowserRouter>
    <Routes>
      <Route path="/" element={<App />} />
    </Routes>
  </BrowserRouter>
);
