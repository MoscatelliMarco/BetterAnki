import { readFileSync, readdirSync } from "node:fs";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { copy } from "./copy.js";

// Anki loads these scripts in a single lexical scope. Use the same order in the browser.
const scripts = ["art", "locales", "shared", "menus", "pet-flight", "pet-art", "pets", "pet-sounds", "xp", "finder", "decks", "stats", "preview", "editor", "chord", "preferences", "app"];
const styles = ["fonts", "base", "swiss", "nav", "editor", "layout", "finder", "xp", "still", "native", "native-pages"];
const read = path => readFileSync(new URL(path, import.meta.url), "utf8");

function studyAssets() {
  const desktop = file => read("../betteranki/web/" + file);
  const palettes = {
    ...JSON.parse(desktop("palettes.json")),
    still: JSON.parse(desktop("still.json")),
    native: JSON.parse(desktop("native.json"))
  };
  const icons = Object.fromEntries(Object.entries(palettes).map(([name, palette]) => [
    name, Object.fromEntries(["light", "dark"].map((theme, i) => {
      const svg = name === "still"
        ? desktop(i ? "icon-still-dark.svg" : "icon-still.svg")
        : desktop(i ? "icon-dark.svg" : "icon.svg").replace(palettes.orange.icon[i], palette.icon[i]);
      return [theme, "data:image/svg+xml;base64," + Buffer.from(svg).toString("base64")];
    }))
  ]));
  const tools = [...read("../betteranki/mcp_tools.py").matchAll(/"(\w+)": tool\(\s*"([^"]+)"([\s\S]*?)(?=\n    "\w+": tool|\n})/g)]
    .map(([, name, description, args]) => ({ name, description, read: !args.includes("write=True") }));
  const facts = read("../betteranki/facts.txt").split("\n").filter(line => line && !line.startsWith("#")).map(line => line.split("|").slice(1));
  const web = new URL("../betteranki/web/", import.meta.url);
  const providerIcons = {};
  for (const file of readdirSync(web)) {
    const match = /^provider-(.+)\.(png|svg)$/.exec(file);
    if (!match) continue;
    const type = match[2] === "png" ? "png" : "svg+xml";
    providerIcons[match[1]] = `data:image/${type};base64,` + readFileSync(new URL(file, web)).toString("base64");
  }
  // Enable the shared provider rows only in this demo bundle.
  function studyScript(name) {
    const source = desktop(name + ".js");
    if (name === "decks") return source
      .replaceAll("if (!prefs.browser) {", "if (prefs.saveDeckState) {")
      .replace("function home() {", 'function home() {\n  if (prefs.design === "native") return nativeHome();')
      .replace("function renderHomeActivity() {", 'function renderHomeActivity() {\n  if (prefs.design === "native") return;')
      .replace("function deckPage() {", 'function deckPage() {\n  if (prefs.design === "native") return nativeDeckPage();')
      .replace('$(".funFact p")', '$(".funFact p, .ba-native-fact p")');
    if (name === "editor") return source
      .replace("function sidebar() {", 'function sidebar() {\n  if (prefs.design === "native") return nativeBrowserSidebar();')
      .replace("function browserPage() {", 'function browserPage() {\n  if (prefs.design === "native") return nativeBrowserPage();')
      .replace("function addPage() {", 'function addPage() {\n  if (prefs.design === "native") return nativeAddPage();');
    if (name === "stats") return source
      .replace("function details() {", "function betterAnkiDetails() {");
    if (name === "shared") return source
      .replace("  showSync(busy);", "  showSync(busy);\n  nativeNavSync(active, streak);");
    if (name === "app") return source
      .replace(/"(Tool preferences are saved[^"]+|Changes the study tab icon.)"/g, 'demoText($&)')
      .replace(/'<p class="muted">(AnkiWeb sync requires[^<]+)<\/p>'/, '`<p class="muted">${demoText("$1")}</p>`')
      // Enable the Native theme preview across all pages in the browser demo.
      .replace(/if \(!prefs\.browser\) \{\s*(designs\.push\(\["native"[\s\S]*?\]\);)\s*\}/, "$1")
      .replaceAll('if (prefs.design === "native")', 'if (!prefs.browser && prefs.design === "native")')
      .replace('if (prefs.design !== "native") {\n  $("#swiss").insertAdjacentHTML', 'if (prefs.browser || prefs.design !== "native") {\n  $("#swiss").insertAdjacentHTML')
      .replace(
        '  updateNav(screen === "Deck" ? "Decks" : screen, streak, busy);',
        '  $("#swiss").classList.toggle("ba-native-stats-app", prefs.design === "native" && screen === "Stats");\n  updateNav(screen === "Deck" ? "Decks" : screen, streak, busy);'
      )
      .replace(
        '          entry.node = prepareBrowserPage(page);\n          entry.lang = prefs.lang;',
        '          entry.node = prepareBrowserPage(page);\n          entry.lang = prefs.lang;\n          entry.design = prefs.design;'
      )
      .replace(
        'const prepared = initial && browseCache?.lang === prefs.lang ? browseCache.node : null;',
        'const prepared = initial && browseCache?.lang === prefs.lang && browseCache?.design === prefs.design ? browseCache.node : null;'
      );
    if (name !== "preferences") return source;
    return source.replaceAll('if (prefs.browser) return "";', 'if (!prefs.providerIcons) return "";')
      .replace('if (prefs.design === "native") {', 'if (!prefs.browser && prefs.design === "native") {')
      .replace(/"Search selected text or just the question\."/, 'demoText("Preview a simulated search using selected text or just the question.")')
      .replace(/"Choose which assistants appear[^"]+"/, 'demoText("Preview a prompt locally. Live chats are available in Anki Desktop.")')
      .replace(/"(Allow web searches|Ask an LLM|Search the web|Selected text|Whole card|Search)"/g, 'demoText($&)')
      .replace('"Ask " + name', 'demoText("Ask") + " " + name')
      .replace('selected.length + " selected"', 'demoText("Selected") + " · " + selected.length')
      .replace("infoButton(pairHelp)", 'infoButton(demoText("Selected text takes priority when shortcuts match."))')
      .replace("Check shortcuts", '${demoText("Check shortcuts")}')
      .replace(/shortcutNotice.length === 1[^}]+/, 'demoText("Shortcuts cleared due to conflicts") + " · " + shortcutNotice.length')
      .replace(/status.textContent = changes.length === 1[^;]+;/, 'status.textContent = demoText("Shortcuts cleared due to conflicts");')
      .replace(" → kept for ", " → ");
  }
  function studyStyle(name) {
    const source = desktop(name + ".css");
    if (name !== "native-pages") return source;
    return source.replaceAll("#dayTooltip", '#swiss[data-design="native"] #dayTooltip');
  }
  const exitLabels = Object.fromEntries(Object.entries(copy).map(([id, text]) => [id, text.exit]));
  const config = { exitLabels, icons, providerIcons, tools, facts, defaults: JSON.parse(read("../betteranki/config.json")) };
  return {
    "study.html": read("study.html"),
    "study.css": [...styles.map(studyStyle), read("study.css")].join("\n"),
    "study.js": [
      '(() => { "use strict";',
      "const palettes = " + JSON.stringify(palettes) + ";",
      "const catalog = " + JSON.stringify(config) + ";",
      read("languages.js").replaceAll("export ", ""),
      read("accents.js").replaceAll("export ", ""),
      read("designs.js").replaceAll("export ", ""),
      read("collection.js"),
      ...scripts.map(studyScript),
      read("demo-i18n.js"),
      read("lookups.js"),
      read("native-demo.js"),
      read("study.js"),
      "})();"
    ].join("\n")
  };
}

export default defineConfig({
  plugins: [react(), {
    name: "betteranki-study",
    configureServer(server) {
      server.middlewares.use((request, response, next) => {
        const file = request.url.split("?")[0].slice(1);
        const types = { "study.html": "text/html", "study.js": "text/javascript", "study.css": "text/css" };
        if (!Object.hasOwn(types, file)) return next();
        response.setHeader("Content-Type", types[file] + "; charset=utf-8");
        response.end(studyAssets()[file]);
      });
    },
    generateBundle() {
      for (const [fileName, source] of Object.entries(studyAssets())) {
        this.emitFile({ type: "asset", fileName, source });
      }
    }
  }]
});
