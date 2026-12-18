import { readFileSync } from "node:fs";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Anki loads these scripts in a single lexical scope. Use the same order in the browser.
const scripts = ["art", "locales", "shared", "xp", "decks", "stats", "preview", "editor", "preferences", "app"];
const styles = ["fonts", "base", "swiss", "nav", "editor", "layout", "xp"];
const read = path => readFileSync(new URL(path, import.meta.url), "utf8");

function studyAssets() {
  const desktop = file => read("../betteranki/web/" + file);
  const icons = Object.fromEntries(["light", "dark"].map(theme => [
    theme, "data:image/svg+xml;base64," + Buffer.from(desktop(theme === "dark" ? "icon-dark.svg" : "icon.svg")).toString("base64")
  ]));
  const tools = [...read("../betteranki/mcp_tools.py").matchAll(/"(\w+)": tool\(\s*"([^"]+)"([\s\S]*?)(?=\n    "\w+": tool|\n})/g)]
    .map(([, name, description, args]) => ({ name, description, read: !args.includes("write=True") }));
  const facts = read("../betteranki/facts.txt").split("\n").filter(line => line && !line.startsWith("#")).map(line => line.split("|").slice(1));
  const config = { icons, tools, facts, defaults: JSON.parse(read("../betteranki/config.json")) };
  return {
    "study.html": read("study.html"),
    "study.css": [...styles.map(name => desktop(name + ".css")), read("study.css")].join("\n"),
    "study.js": [
      '(() => { "use strict";',
      "const catalog = " + JSON.stringify(config) + ";",
      read("collection.js"),
      ...scripts.map(name => desktop(name + ".js")),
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
