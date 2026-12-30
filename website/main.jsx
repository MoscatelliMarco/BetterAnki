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
  Globe, ChevronDown, Pin, ChartColumn, Keyboard, Search, Mic, Plug,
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
import { designKey, designs, normalizeDesign, savedDesign, saveDesign } from "./designs";
import palettes from "../betteranki/web/palettes.json";
import stillPalette from "../betteranki/web/still.json";
import nativePalette from "../betteranki/web/native.json";
import brandIcon from "../betteranki/web/icon.svg?raw";
import darkBrandIcon from "../betteranki/web/icon-dark.svg?raw";
import stillIcon from "../betteranki/web/icon-still.svg?raw";
import stillDarkIcon from "../betteranki/web/icon-still-dark.svg?raw";
import { copy } from "./copy";
import "./style.css";


const code = "1458682785";
const anki = "https://ankiweb.net/shared/info/" + code;
const github = "https://github.com/MoscatelliMarco/BetterAnki";

const designIcons = {
  swiss: (
    <svg viewBox="0 0 32 32" aria-hidden="true">
      <path fill="currentColor" d="M2 2h13v13H2zM2 30l13-13v13zM17 17h13v13H17z" />
      <circle cx="23.5" cy="8.5" r="6.5" fill="var(--swiss-dot, var(--accent))" />
    </svg>
  ),
  still: (
    <svg viewBox="0 0 32 32" aria-hidden="true">
      <path d="M2 19h28M6 24h20M12 29h8M6 19a10 10 0 0 1 20 0" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
    </svg>
  ),
  native: (
    <svg viewBox="0 0 32 32" aria-hidden="true">
      <path fill="var(--native-star, #3b82f6)" d="M13.64 5.90Q14.29 2.97 15.90 5.50L18.44 9.47Q19.41 10.99 21.20 10.82L25.89 10.37Q28.87 10.08 26.97 12.40L23.97 16.04Q22.83 17.43 23.54 19.08L25.42 23.40Q26.61 26.15 23.82 25.05L19.44 23.33Q17.76 22.67 16.42 23.86L12.89 26.98Q10.64 28.97 10.82 25.97L11.10 21.27Q11.21 19.47 9.66 18.56L5.61 16.17Q3.02 14.64 5.93 13.89L10.49 12.71Q12.23 12.26 12.62 10.50Z" />
    </svg>
  )
};

function CopyCode({ c }) {
  const [status, setStatus] = useState("");
  async function copyCode() {
    try {
      await navigator.clipboard.writeText(code);
      setStatus(true);
    } catch {
      setStatus(code);
    }
    setTimeout(() => setStatus(""), 3000);
  }
  return (
    <button className="button copy" onClick={copyCode} aria-live="polite">
      {status === true ? <Check /> : <Copy />}
      {status === true ? c.copied : status || c.code}
    </button>
  );
}

function Cards({ side, design }) {
  return (
    <div aria-hidden="true" className={"art " + side}>
      <div className="stack">
        <div className="card back" />
        <div className="card middle" />
        <svg className="card" viewBox="0 0 170 128">
          {design === "native" ? (
            side === "left" ? (
              <g transform="translate(85 64) scale(2.35) translate(-16 -16)">
                <path
                  fill="var(--native-star, #3b82f6)"
                  d="M13.64 5.90Q14.29 2.97 15.90 5.50L18.44 9.47Q19.41 10.99 21.20 10.82L25.89 10.37Q28.87 10.08 26.97 12.40L23.97 16.04Q22.83 17.43 23.54 19.08L25.42 23.40Q26.61 26.15 23.82 25.05L19.44 23.33Q17.76 22.67 16.42 23.86L12.89 26.98Q10.64 28.97 10.82 25.97L11.10 21.27Q11.21 19.47 9.66 18.56L5.61 16.17Q3.02 14.64 5.93 13.89L10.49 12.71Q12.23 12.26 12.62 10.50Z"
                />
              </g>
            ) : (
              <g fill="currentColor">
                <rect x="28" y="34" width="76" height="9" rx="4.5" opacity=".78" />
                <rect x="28" y="53" width="114" height="6" rx="3" opacity=".28" />
                <rect x="28" y="67" width="96" height="6" rx="3" opacity=".28" />
                <rect x="28" y="90" width="24" height="10" rx="5" fill="#dc2626" opacity=".75" />
                <rect x="58" y="90" width="24" height="10" rx="5" fill="#f59e0b" opacity=".75" />
                <rect x="88" y="90" width="24" height="10" rx="5" fill="#16a34a" opacity=".8" />
                <rect x="118" y="90" width="24" height="10" rx="5" fill="#2563eb" opacity=".8" />
              </g>
            )
          ) : side === "left" ? (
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
  const icons = [Pin, ChartColumn, Keyboard, Search, Mic, Plug];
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

function Preview({ theme, toggleTheme, design, selectDesign, accent, selectAccent, c, choice }) {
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
  const sendPreferences = () => frame.current.contentWindow.postMessage({ language: choice, design, accent }, location.origin);
  React.useEffect(sendPreferences, [choice, design, accent]);
  const hasAccents = design === "swiss";
  return (
    <section id="demo" className="preview" aria-label="BetterAnki">
      <div className="study-tools">
        <span>{c.demo}</span>
        <a href={src}>{c.full} <ArrowUpRight /></a>
      </div>
      <iframe ref={frame} className="window" title={c.demo} onLoad={sendPreferences} src={src} />
      <div className="preview-controls">
        <div className="theme-picker" role="radiogroup" aria-label={c.theme}>
          {designs.map(id => (
            <label key={id} title={c.designDescriptions[id]}>
              <input type="radio" name="design" value={id} aria-label={c.designs[id]}
                checked={design === id} onChange={() => selectDesign(id)} />
              <span>
                {designIcons[id]}
                <b>{c.designs[id]}</b>
              </span>
            </label>
          ))}
        </div>
        {hasAccents && (
          <div className="accent-picker" role="radiogroup" aria-label={c.mainColor}>
            {Object.entries(palettes).map(([name, palette]) => (
              <label key={name} title={c.colors[name]} style={{ "--swatch": palette.hot[theme === "dark" ? 1 : 0] }}>
                <input type="radio" name="accent" value={name} aria-label={c.colors[name]}
                  checked={accent === name} onChange={() => selectAccent(name)} />
                <span>{accent === name && <Check aria-hidden="true" />}</span>
              </label>
            ))}
          </div>
        )}
        <button className="preview-theme" onClick={toggleTheme}>
          {theme === "dark" ? c.light : c.dark}
        </button>
      </div>
    </section>
  );
}

function App() {
  const root = document.documentElement;
  const [theme, setTheme] = useState(root.dataset.theme);
  const [design, setDesign] = useState(savedDesign);
  const [accent, setAccent] = useState(() => savedAccent(palettes));
  const mode = theme === "dark" ? 1 : 0;
  const palette = design === "still" ? stillPalette : design === "native" ? nativePalette : palettes[accent];
  const rawIcon = design === "still"
    ? (mode ? stillDarkIcon : stillIcon)
    : (mode ? darkBrandIcon : brandIcon).replace(palettes.orange.icon[mode], palette.icon[mode]);
  const icon = "data:image/svg+xml," + encodeURIComponent(rawIcon);
  React.useLayoutEffect(() => {
    root.dataset.design = design;
    root.dataset.accent = design === "swiss" ? accent : design;
    root.style.setProperty("--accent", palette.hot[mode]);
    root.style.setProperty("--accent-text", palette["accent-text"][mode]);
    root.style.setProperty("--primary-bg", palette["primary-bg"][mode]);
    root.style.setProperty("--primary-fg", palette["primary-fg"][mode]);
    root.style.setProperty("--swiss-dot", palettes[accent].hot[mode]);
    window.applyTheme();
    document.querySelector('link[rel="icon"]').href = icon;
  }, [root, design, accent, theme, mode, palette, icon]);
  function selectDesign(name) {
    const next = normalizeDesign(name);
    if (!next) return;
    saveDesign(next);
    setDesign(next);
  }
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
      if (event.key === designKey || event.persisted) setDesign(savedDesign());
      if (event.key === accentKey || event.persisted) setAccent(savedAccent(palettes));
    };
    const receive = event => {
      if (event.origin !== location.origin || event.source !== document.querySelector(".window")?.contentWindow) return;
      if (event.data?.language === "auto" || Object.hasOwn(languages, event.data?.language)) setChoice(event.data.language);
      const nextDesign = normalizeDesign(event.data?.design);
      if (nextDesign) setDesign(nextDesign);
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
          <Cards side="left" design={design} />
          <Cards side="right" design={design} />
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
        <Preview theme={theme} toggleTheme={toggleTheme} design={design} selectDesign={selectDesign}
          accent={accent} selectAccent={selectAccent} c={c} choice={choice} />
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
