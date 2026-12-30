// The website owns a browser-local collection. Desktop views consume its snapshots.
const storageKey = "betteranki-study-v1";
const dayMs = 86400000;
function localDay(time = Date.now()) {
  const date = new Date(time);
  return new Date(time - date.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}
function sampleCollection() {
  const subjects = [
    ["Astronomy", 2],
    ["Astronomy::Solar System", 6,
      ["Which planet has the shortest day?", "Jupiter. It rotates in just under ten hours."],
      ["Which planet orbits the Sun in 88 Earth days?", "Mercury."],
      ["Why does Mars look red?", "Iron oxides in dust on its surface."],
      ["Which moon has a thick nitrogen atmosphere?", "Titan, Saturn’s largest moon."],
      ["What separates the inner and outer planets?", "The main asteroid belt, between Mars and Jupiter."]],
    ["Astronomy::Stars", 8,
      ["What powers a main-sequence star?", "Nuclear fusion of hydrogen into helium."],
      ["Which star is closest to Earth?", "The Sun."],
      ["What is a light-year?", "The distance light travels in a vacuum in one year."],
      ["What color are the hottest stars?", "Blue. Their emission peaks at shorter wavelengths."],
      ["What is left after a Sun-like star sheds its outer layers?", "A white dwarf."]],
    ["Design History", 15,
      ["Who founded the Bauhaus?", "Walter Gropius, in Weimar in 1919."],
      ["What is negative space?", "The area around and between the subjects of a design."],
      ["What does kerning adjust?", "The spacing between a particular pair of letters."],
      ["Which typeface was originally called Neue Haas Grotesk?", "Helvetica."]],
    ["Music Theory", 22,
      ["How many semitones are in a perfect fifth?", "Seven."],
      ["Which notes form a C major triad?", "C, E and G."],
      ["What is the relative minor of C major?", "A minor."],
      ["What frequency ratio defines an octave?", "2 to 1."]],
    ["World Geography", 4,
      ["Which river runs through Budapest?", "The Danube."],
      ["What is the capital of New Zealand?", "Wellington."],
      ["Which ocean lies east of Madagascar?", "The Indian Ocean."],
      ["What is the largest country by area in South America?", "Brazil."]]
  ];
  const cards = [], tree = [], reviews = [];
  for (const [name, art, ...notes] of subjects) {
    const deck = String(tree.length + 1);
    tree.push({ id: deck, name, art });
    for (const fields of notes) {
      const id = String(cards.length + 1);
      const learned = cards.length % 2 === 0;
      cards.push({ id, deck, model: "1", fields, tags: "", revision: 1,
        state: learned ? "Review" : "New", interval: learned ? 4 : 0, due: 0 });
    }
  }
  // Sample activity gives the charts and rank history a starting point.
  const learned = cards.filter(card => card.state === "Review");
  for (let day = 365; day > 0; day--) {
    // Scatter rest days and longer sessions across the year deterministically.
    const seed = day * 151 % 365;
    if (seed < 45) continue;
    const count = seed < 100 ? 50 + seed * 7 % 95 : 4 + seed % 12;
    const date = new Date();
    date.setDate(date.getDate() - day);
    date.setHours(8 + day % 12);
    for (let i = 0; i < count; i++) {
      const card = learned[(day + i) % learned.length];
      reviews.push({ id: card.id, day: localDay(+date), hour: date.getHours(), ms: 5000 + 500 * (i % 12),
        kind: "reviews", rating: (day + i) % 7 === 0 ? 0 : 2, interval: 4 });
    }
  }
  return { sampleVersion: 2, cards, tree, reviews, recent: ["2", "4", "5", "6"], current: "2", revision: 0,
    settings: { showXP: true, showPinned: true, pins: ["1", "4", "5", "6"], permissions: {}, factHistory: [],
      keys: { deck: ["Space","Enter"], home: ["Tab+Enter"], back: ["Ctrl+["],
        find: navigator.platform.includes("Mac") ? ["Ctrl+D","Meta+D"] : ["Ctrl+D"],
        sync: ["Ctrl+S"], show: ["Space","Enter"], again: ["1"], hard: ["2"], good: ["3","Space"], easy: ["4"],
        togglePet: ["Ctrl+Shift+K"], toggleStudyNav: ["Ctrl+Shift+H"], toggleMCP: ["Ctrl+Shift+M"],
        voiceSession: ["Ctrl+Shift+J"],
        edit: ["E"], more: ["M"],
        flag1: ["Ctrl+1"], flag2: ["Ctrl+2"], flag3: ["Ctrl+3"], flag4: ["Ctrl+4"],
        flag5: ["Ctrl+5"], flag6: ["Ctrl+6"], flag7: ["Ctrl+7"],
        buryCard: ["-"], resetCard: ["Ctrl+Alt+N"], setDueDate: ["Ctrl+Shift+D"], suspendCard: ["@"],
        options: ["O"], cardInfo: ["I"], previousCardInfo: ["Ctrl+Alt+I"],
        markNote: ["*"], buryNote: ["="], suspendNote: ["!"],
        createCopy: ["Ctrl+Alt+E"],
        deleteNote: [navigator.platform.includes("Mac") ? "Ctrl+Backspace" : "Ctrl+Delete"],
        replayAudio: ["R"], pauseAudio: ["5"], audioBack: ["6"], audioForward: ["7"],
        recordVoice: ["Shift+V"], replayVoice: ["V"], autoAdvance: ["Shift+A"] } } };
}
function readLocal(key) {
  try { return localStorage.getItem(key); } catch { return null; }
}
let collection = JSON.parse(readLocal(storageKey)) || sampleCollection();
if (!collection.sampleVersion) {
  // The original demo preloaded 600 reviews before any browser activity.
  const sample = sampleCollection();
  const original = collection.reviews.slice(0, 600);
  const hasSeed = original.length === 600 && original.every(row =>
    row.kind === "reviews" && row.interval === 4 && row.ms >= 5000 && row.ms <= 10000 && row.ms % 500 === 0);
  const activity = hasSeed ? collection.reviews.slice(600) : collection.reviews;
  collection.reviews = sample.reviews.concat(activity).sort((a, b) => a.day.localeCompare(b.day));
  if (collection.settings.pins.join() === "1,5") collection.settings.pins = sample.settings.pins;
  collection.sampleVersion = sample.sampleVersion;
}
let languageChoice = savedLanguage();
const { still: stillPalette, native: nativePalette, ...swissAccents } = palettes;
let designChoice = savedDesign();
let accentChoice = savedAccent(swissAccents);
const systemTheme = matchMedia("(prefers-color-scheme: dark)");
const demoEngines = ["Google", "Bing", "DuckDuckGo", "Ecosia", "Yandex", "Brave Search", "Qwant"];
const demoAssistants = ["ChatGPT", "Claude", "Gemini", "Grok", "DeepSeek", "Copilot", "Muse", "Qwen"];
function demoBindings(settings) {
  const keys = settings.keys;
  const mac = navigator.platform.includes("Mac");
  for (const [name, fallback] of [
    ["togglePet", "Ctrl+Shift+K"], ["toggleStudyNav", "Ctrl+Shift+H"], ["toggleMCP", "Ctrl+Shift+M"],
    ["voiceSession", "Ctrl+Shift+J"],
    ["edit", "E"], ["more", "M"],
    ["flag1", "Ctrl+1"], ["flag2", "Ctrl+2"], ["flag3", "Ctrl+3"], ["flag4", "Ctrl+4"],
    ["flag5", "Ctrl+5"], ["flag6", "Ctrl+6"], ["flag7", "Ctrl+7"],
    ["buryCard", "-"], ["resetCard", "Ctrl+Alt+N"], ["setDueDate", "Ctrl+Shift+D"], ["suspendCard", "@"],
    ["options", "O"], ["cardInfo", "I"], ["previousCardInfo", "Ctrl+Alt+I"],
    ["markNote", "*"], ["buryNote", "="], ["suspendNote", "!"],
    ["createCopy", "Ctrl+Alt+E"], ["deleteNote", mac ? "Ctrl+Backspace" : "Ctrl+Delete"],
    ["replayAudio", "R"], ["pauseAudio", "5"], ["audioBack", "6"], ["audioForward", "7"],
    ["recordVoice", "Shift+V"], ["replayVoice", "V"], ["autoAdvance", "Shift+A"]
  ]) {
    if (!keys[name]) keys[name] = [fallback];
  }
  const owners = new Map();
  for (const [action, values] of Object.entries(keys)) {
    if (!action.startsWith("lookup:")) for (const key of values) owners.set(key, action);
  }
  const active = { ...keys };
  for (const name of ["web", ...demoAssistants]) {
    const enabled = name === "web" ? settings.webSearch : settings.askAI && settings["also" + name];
    for (const scope of ["selection", "card"]) {
      const action = `lookup:${name}:${scope}`;
      const initial = name === "web" ? ["Ctrl+Shift+G"] : name === "ChatGPT" ? ["Ctrl+Shift+L"] : [];
      if (!enabled) {
        delete active[action];
        continue;
      }
      active[action] = keys[action] = (keys[action] ?? initial).filter(key => {
        const owner = owners.get(key);
        if (owner && !owner.startsWith("lookup:" + name + ":")) {
          (collection.settings.keyChanges ??= []).push([action, key, owner]);
          return false;
        }
        owners.set(key, action);
        return true;
      });
    }
  }
  return active;
}
function browserPrefs() {
  const settings = { ...catalog.defaults, webSearch: true, engine: "Google", askAI: true,
    alsoChatGPT: true, ...collection.settings };
  if (!collection.settings.petPages) settings.petPages = collection.settings.petEverywhere === false ? "study" : "all";
  settings.design = designChoice;
  settings.accent = designChoice === "still" ? "still" : designChoice === "native" ? "native" : accentChoice;
  settings.keys = demoBindings(settings);
  settings.keyChanges = [...(collection.settings.keyChanges || [])];
  settings.language = languageChoice;
  const lang = preferredLanguage(languageChoice);
  const theme = readLocal("betteranki-theme") || "system";
  const dark = theme === "system" ? systemTheme.matches : theme === "dark";
  const facts = catalog.facts.map((translations, id) => {
    const text = translations[Object.keys(languages).indexOf(lang)] || translations[0];
    return { id, alpha: 1, text, preview: text };
  });
  const tools = catalog.tools.map(tool => ({ ...tool, enabled: settings.permissions[tool.name] ?? tool.read }));
  return { ...settings, saveDeckState: true, engines: demoEngines, providerIcons: catalog.providerIcons, browser: true, lang, theme, dark, facts, it: lang === "it", mac: navigator.platform.includes("Mac"),
    github: true, icons: { ...catalog.icons[settings.accent], default: catalog.icons[settings.accent].light },
    voice: { panelStyle: settings.voicePanelStyle === "transparent" ? "transparent" : "solid" },
    mcp: { tools, counts: {}, enabled: false, url: "Requires Anki Desktop" } };
}
let prefs = browserPrefs();

function cardsIn(deck) {
  if (!deck) return collection.cards;
  const name = collection.tree.find(item => item.id === deck)?.name;
  const ids = new Set(collection.tree.filter(item => item.name === name || item.name.startsWith(name + "::")).map(item => item.id));
  return collection.cards.filter(card => ids.has(card.deck));
}
function isDue(card) {
  if (card.state === "Suspended") return false;
  if (card.state === "Buried" && card.buriedDay === localDay()) return false;
  return card.due <= Date.now();
}
function countStates(cards, states) {
  return states.map(state => cards.filter(card => card.state === state).length);
}
function activityFor(cards) {
  const ids = new Set(cards.map(card => card.id));
  const reviews = collection.reviews.filter(row => ids.has(row.id));
  const today = localDay();
  const daily = new Map(), future = new Map(), hourly = [];
  for (const event of reviews) {
    const { day, hour, ms, rating, interval } = event;
    if (!daily.has(day)) daily.set(day, { row: [day,0,0,0,0,0,0,0,0], seen: new Set() });
    const { row, seen } = daily.get(day);
    const passed = Number(rating > 0);
    row[1]++;
    row[2] += ms;
    if (event.kind === "reviews") {
      row[3]++;
      row[4] += passed;
    }
    row[5 + rating]++;
    seen.add(event.id);
    const retention = [0,0,0,0];
    if (interval >= 1) retention.splice(interval >= 21 ? 2 : 0, 2, 1, passed);
    hourly.push([day, hour, 1, passed, ...retention]);
  }
  for (const card of cards) {
    if (isDue(card)) continue;
    const day = (Date.parse(localDay(card.due)) - Date.parse(today)) / dayMs;
    if (day > 0) future.set(day, (future.get(day) || 0) + 1);
  }
  const history = { today, rows: [...daily.values()].map(({row, seen}) => [...row, seen.size]),
    future: [...future].sort(([a],[b]) => a-b).map(([day, n]) => [day, n, n * 8000]) };
  const forecast = Array.from({length: 21}, () => ({ count: [0, 0, 0, 0, 0] }));
  for (const card of cards) {
    const day = Math.max(0, (Date.parse(localDay(card.due)) - Date.parse(today)) / dayMs);
    if (!forecast[day]) continue;
    const index = card.state === "New" ? 2 : card.state === "Learning" ? (card.lapsed ? 4 : 3) : 0;
    forecast[day].count[index]++;
  }
  const average = reviews.length ? reviews.reduce((total, event) => total + event.ms, 0) / reviews.length : 10000;
  for (const day of forecast) day.time = day.count.map(n => n * average);
  const counts = Array(7).fill(0), difficulty = Array(20).fill(0);
  const values = [];
  for (const card of cards) {
    if (card.state === "Suspended") counts[5]++;
    else if (card.state === "Buried" && card.buriedDay === localDay()) counts[6]++;
    else if (card.state === "New") counts[0]++;
    else if (card.state === "Learning") counts[card.lapsed ? 2 : 1]++;
    else counts[card.interval >= 21 ? 4 : 3]++;
    if (card.difficulty != null) {
      values.push(card.difficulty);
      difficulty[Math.min(19, Math.floor(card.difficulty * 20))]++;
    }
  }
  values.sort((a,b) => a-b);
  return { history, forecast, charts: { hourly, counts, difficulty, median: values[Math.floor(values.length / 2)] } };
}
function browserXP() {
  const rates = { new: 3, reviews: 2, learning: 1, relearning: 1 };
  const points = { new: 0, reviews: 0, learning: 0, relearning: 0, challenges: 0 };
  const tasks = new Map();
  function task(date) {
    if (!tasks.has(date)) {
      const index = Math.floor(Date.parse(date) / dayMs) % 4;
      const kind = ["new", "reviews", "practice", "minutes"][index];
      tasks.set(date, { date, kind, target: [10, 20, 15, 20][index], progress: 0, bonus: [20, 20, 30, 40][index] });
    }
    return tasks.get(date);
  }
  let completed = 0;
  for (const event of collection.reviews) {
    points[event.kind] += rates[event.kind];
    const daily = task(event.day);
    const previous = daily.progress;
    if (daily.kind === "minutes") daily.progress += event.ms / 60000;
    else if (daily.kind === event.kind || (daily.kind === "practice" && ["learning", "relearning"].includes(event.kind))) daily.progress++;
    if (previous < daily.target && daily.progress >= daily.target) {
      points.challenges += daily.bonus;
      completed++;
    }
  }
  const total = Object.values(points).reduce((a,b) => a+b, 0);
  const level = Math.floor(Math.sqrt(total / 100));
  const daily = task(localDay());
  for (const entry of tasks.values()) entry.progress = Math.floor(entry.progress);
  return { total, points, rates, level, floor: 100 * level ** 2, next: 100 * (level+1) ** 2,
    daily, completed, days: [...tasks.values()].sort((a, b) => b.date.localeCompare(a.date)) };
}
function nextCardId() {
  return String(Math.max(0, ...collection.cards.map(item => Number(item.id) || 0)) + 1);
}
function allTags() {
  const tags = new Set();
  for (const card of collection.cards) {
    for (const tag of (card.tags || "").split(/\s+/)) {
      if (tag) tags.add(tag);
    }
  }
  return [...tags].sort((a, b) => a.localeCompare(b, undefined, { sensitivity: "base" }));
}
function snapshot() {
  const tree = collection.tree.map(deck => {
    const cards = cardsIn(deck.id);
    return { ...deck, size: cards.length, counts: countStates(cards.filter(isDue), ["Review", "New", "Learning"]) };
  });
  return { tree, current: collection.current, revision: collection.revision, recent: [...collection.recent],
    tags: allTags(), history: activityFor(collection.cards).history, xp: prefs.showXP ? browserXP() : null,
    model: "1", models: [{ id: "1", name: "Basic", fields: ["Front", "Back"] }] };
}
