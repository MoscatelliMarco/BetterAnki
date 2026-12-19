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
  Globe, ChevronDown, Pin, ChartColumn, Keyboard, Search, MessagesSquare, Plug,
  ArrowDown,
  ArrowUpRight,
  Check,
  Copy,
  Download,
  Moon,
  Sun
} from "lucide-react";
import { languages, preferredLanguage, savedLanguage, saveLanguage, languageKey } from "./languages";
import { accentKey, savedAccent, saveAccent } from "./accents";
import palettes from "../betteranki/web/palettes.json";
import brandIcon from "../betteranki/web/icon.svg?raw";
import { copy } from "./copy";
import "./style.css";


const code = "1458682785";
const anki = "https://ankiweb.net/shared/info/" + code;
const github = "https://github.com/MoscatelliMarco/BetterAnki";

function CopyCode({ c }) {
  const [status, setStatus] = useState("");
  async function copy() {
    try {
      await navigator.clipboard.writeText(code);
      setStatus(true);
    } catch {
      setStatus(code);
    }
    setTimeout(() => setStatus(""), 3000);
  }
  return (
    <button className="button copy" onClick={copy} aria-live="polite">
      {status === true ? <Check /> : <Copy />}
      {status === true ? c.copied : status || c.code}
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
              <circle fill="var(--accent)" cx="84" cy="51" r="32" />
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
              <circle r="15" fill="var(--accent)" />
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

function Features({ c }) {
  const icons = [Pin, ChartColumn, Keyboard, Search, MessagesSquare, Plug];
  return <section className="features" aria-labelledby="features-title">
    <h2 id="features-title">{c.features}<span>.</span></h2>
    <div>{c.items.map(([title, detail], index) => {
      const Icon = icons[index];
      return <article key={index}><Icon aria-hidden="true" />
        <h3>{title}</h3><p>{detail}</p>
      </article>;
    })}</div>
  </section>;
}

function Preview({ theme, toggleTheme, accent, selectAccent, c, choice }) {
  const [params] = useSearchParams();
  const view = params.get("view") || "decks";
  const src = "/study.html?view=" + encodeURIComponent(view);
  const frame = React.useRef(null);
  React.useLayoutEffect(() => {
    if (location.hash === "#demo") document.getElementById("demo").scrollIntoView();
  }, []);
  React.useEffect(() => {
    frame.current.contentWindow.postMessage({ theme }, location.origin);
  }, [theme]);
  const sendPreferences = () => frame.current.contentWindow.postMessage({ language: choice, accent }, location.origin);
  React.useEffect(sendPreferences, [choice, accent]);
  return (
    <section id="demo" className="preview" aria-label="BetterAnki">
      <div className="study-tools">
        <span>{c.demo}</span>
        <a href={src}>{c.full} <ArrowUpRight /></a>
      </div>
      <iframe ref={frame} className="window" title={c.demo} onLoad={sendPreferences} src={src} />
      <div className="accent-picker" role="radiogroup" aria-label={c.mainColor}>
        {Object.entries(palettes).map(([name, palette]) => (
          <label key={name} title={c.colors[name]} style={{ "--swatch": palette.hot[theme === "dark" ? 1 : 0] }}>
            <input type="radio" name="accent" value={name} aria-label={c.colors[name]}
              checked={accent === name} onChange={() => selectAccent(name)} />
            <span>{accent === name && <Check aria-hidden="true" />}</span>
          </label>
        ))}
      </div>
      <button className="preview-theme" onClick={toggleTheme}>
        {theme === "dark" ? c.light : c.dark}
      </button>
    </section>
  );
}

function App() {
  const root = document.documentElement;
  const [theme, setTheme] = useState(root.dataset.theme);
  const [accent, setAccent] = useState(() => savedAccent(palettes));
  const palette = palettes[accent];
  const icon = "data:image/svg+xml," + encodeURIComponent(brandIcon.replace(palettes.orange.icon[0], palette.icon[0]));
  React.useLayoutEffect(() => {
    const mode = theme === "dark" ? 1 : 0;
    root.dataset.accent = accent;
    root.style.setProperty("--accent", palette.hot[mode]);
    root.style.setProperty("--accent-text", palette["accent-text"][mode]);
    document.querySelector('link[rel="icon"]').href = icon;
  }, [root, accent, theme, palette, icon]);
  function selectAccent(name) {
    saveAccent(name);
    setAccent(name);
  }
  React.useEffect(() => {
    const system = window.matchMedia?.("(prefers-color-scheme: dark)");
    const sync = () => setTheme(root.dataset.theme);
    system?.addEventListener?.("change", sync);
    function receive(event) {
      if (event.origin !== location.origin || !["light", "dark", "system"].includes(event.data?.preference)) return;
      root.dataset.preference = event.data.preference;
      window.applyTheme();
      sync();
    }
    window.addEventListener("message", receive);
    sync();
    return () => {
      system?.removeEventListener?.("change", sync);
      window.removeEventListener("message", receive);
    };
  }, [root]);
  const nextTheme = theme === "dark" ? "light" : "dark";
  const [choice, setChoice] = useState(savedLanguage);
  const lang = preferredLanguage(choice);
  const c = copy[lang];
  const label = c[nextTheme];
  React.useLayoutEffect(() => {
    root.lang = lang;
    document.title = "BetterAnki — Anki, " + c.hero;
    document.querySelector('meta[name="description"]').content = c.intro;
  }, [lang, c]);
  React.useEffect(() => {
    const refresh = event => {
      if (event.key === languageKey || event.type === "pageshow") setChoice(savedLanguage());
      if (event.key === accentKey || event.persisted) setAccent(savedAccent(palettes));
    };
    const receive = event => {
      if (event.origin !== location.origin || event.source !== document.querySelector(".window")?.contentWindow) return;
      if (event.data?.language === "auto" || Object.hasOwn(languages, event.data?.language)) setChoice(event.data.language);
      if (Object.hasOwn(palettes, event.data?.accent)) setAccent(event.data.accent);
    };
    window.addEventListener("message", receive);
    window.addEventListener("pageshow", refresh);
    window.addEventListener("storage", refresh);
    return () => {
      window.removeEventListener("message", receive);
      window.removeEventListener("pageshow", refresh);
      window.removeEventListener("storage", refresh);
    };
  }, []);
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
          <img src={icon} alt="" />
          BetterAnki
        </Link>
        <nav>
          <a href={github} target="_blank" rel="noopener noreferrer">
            <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
              <path d="M12 .7A11.5 11.5 0 008.36 23.1c.58.1.79-.25.79-.56v-2.15c-3.2.7-3.87-1.36-3.87-1.36-.52-1.33-1.28-1.68-1.28-1.68-1.04-.71.08-.7.08-.7 1.15.08 1.76 1.19 1.76 1.19 1.02 1.76 2.69 1.25 3.35.96.1-.74.4-1.25.73-1.54-2.55-.29-5.24-1.28-5.24-5.69 0-1.26.45-2.29 1.19-3.1-.12-.29-.52-1.46.11-3.05 0 0 .97-.31 3.16 1.18a11 11 0 015.76 0c2.19-1.49 3.16-1.18 3.16-1.18.63 1.59.23 2.76.11 3.05a4.47 4.47 0 011.19 3.1c0 4.42-2.69 5.39-5.26 5.68.42.36.78 1.06.78 2.14v3.15c0 .31.21.67.8.56A11.5 11.5 0 0012 .7Z" />
            </svg>
            GitHub
          </a>
          <label className="language">
            <Globe /><span>{languages[lang]}</span><b>{lang.toUpperCase()}</b><ChevronDown />
            <select aria-label={c.language} value={lang} onChange={event => {
              saveLanguage(event.target.value);
              setChoice(event.target.value);
            }}>
              {Object.entries(languages).map(([id, name]) =>
                <option key={id} lang={id} value={id}>{name}</option>)}
            </select>
          </label>
          <button
            className="theme-toggle"
            title={label}
            aria-label={label}
            onClick={toggleTheme}
          >
            {theme === "dark" ? <Sun /> : <Moon />}
          </button>
          <a href="#install">
            {c.install} <ArrowDown />
          </a>
        </nav>
      </header>
      <main>
        <section className="hero">
          <Cards side="left" />
          <Cards side="right" />
          <h1>
            Anki, <em>{c.hero}</em>
          </h1>
          <p>
            {c.intro}
          </p>
          <div className="actions">
            <a
              className="button primary"
              href={anki}
              target="_blank"
              rel="noopener noreferrer"
            >
              <Download />
              {c.get}
            </a>
            <CopyCode c={c} />
          </div>
        </section>
        <Preview theme={theme} toggleTheme={toggleTheme} accent={accent} selectAccent={selectAccent}
          c={c} choice={choice} />
        <Features c={c} />
        <section id="install">
          <h2>
            {c.install}<span>.</span>
          </h2>
          <p>{c.requires}</p>
          <ol>
            <li>
              {c.open} <b>{c.menu}</b>.
            </li>
            <li>
              {c.paste} <b>{code}</b> {c.ok} <b>OK</b>. <CopyCode c={c} />
            </li>
            <li>{c.restart}</li>
          </ol>
          <a href={anki} target="_blank" rel="noopener noreferrer">
            {c.view} <ArrowUpRight />
          </a>
        </section>
      </main>
      <footer>
        {c.made}{" "}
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
