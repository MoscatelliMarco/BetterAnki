// Run with node tests/locales.js. Exercise the same scripts used in Anki's webviews.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const read = file => fs.readFileSync(path.join(__dirname, "../betteranki/web", file), "utf8");
const app = read("app.js");
const prefs = {
  pins: [], keys: {}, icons: {}, mcp: {tools: []}, webSearch: true, askAI: true,
  engines: ["Google"], engine: "Google", providerIcons: {}, alsoChatGPT: true,
  voice: {
    options: {controller: "OpenAI", speech: "Local", timeout: 60},
    providers: {controller: ["OpenAI"], speech: ["Local"]},
    profiles: {}, catalog: {}, thinking: {options: []}, tools: {}
  },
  reviewLanguage: "en", reviewUnits: {minute: "\u206810\u2069m", month: "1.5mo", day: "10d"}
};
const events = {addEventListener() {}};
const context = vm.createContext({prefs, document: events, window: events,
  palettes: JSON.parse(read("palettes.json")), ic: () => ""});
const run = source => vm.runInContext(source, context);
for (const file of ["locales.js", "shared.js", "menus.js", "pets.js", "preferences.js", "voice.js"]) run(read(file));
run(app.slice(app.indexOf("let toolsExpanded"), app.indexOf("function render(")));
const review = read("review.js");
run(review.slice(review.indexOf("function intervalParts"), review.indexOf("window.baSideButtons =")));
const dictionaries = run("({it: italian, ...translations})");
const languages = [...app.matchAll(/\["([a-z]{2})", "[^"]+"\]/g)].map(m => m[1]);
assert.deepEqual(languages.sort(), ["en", ...Object.keys(dictionaries)].sort());
const keys = Object.keys(dictionaries.it).sort();
const desktop = JSON.parse(read("desktop-locales.json"));
const catalog = JSON.parse(read("../voice/catalog.json"));
const permissions = [...read("../mcp_tools.py").matchAll(/tool\(\s*"([^"]+)"/g)].map(m => m[1]);
assert.deepEqual(Object.keys(desktop).sort(), Object.keys(dictionaries).sort());
const placeholders = s => (s.match(/\{\w+\}/g) || []).sort();
for (const lang of languages) {
  prefs.lang = lang;
  const dict = dictionaries[lang];
  if (dict) {
    assert.deepEqual(Object.keys(dict).filter(k => k !== "{n} reviews (few)").sort(), keys, lang);
    for (const key of keys) {
      assert.ok(dict[key].trim(), lang + " " + key);
      assert.deepEqual(placeholders(dict[key]), placeholders(key), lang + " " + key);
    }
    assert.deepEqual(Object.keys(desktop[lang]).sort(), Object.keys(desktop.it).sort());
    for (const [k, translation] of Object.entries(desktop[lang])) {
      assert.deepEqual(placeholders(translation), placeholders(k), lang + " " + k);
      if (dict[k]) assert.equal(translation, dict[k], lang + " " + k);
    }
    for (const description of [...permissions, ...Object.values(catalog.models).map(m => m.description),
      ...run("Object.values(voiceToolLabels)")]) assert.ok(dict[description], lang + " " + description);
    for (const name of run("Object.keys(keyActions)")) {
      assert.ok(dict[run("keyActions." + name + "[0]")], lang + " " + name);
    }
  }
  const label = key => dict ? dict[key] : key;
  const unit = (value, unit) => new Intl.NumberFormat(run("locale()"), {style:"unit", unit}).format(value);
  assert.equal(run("timeStr(3900000)"), unit(1, "hour") + " " + unit(5, "minute"));
  assert.equal(run("timeStr(30000)"), unit(30, "second"));
  assert.equal(run('reviewInterval("<1m")'), lang === "en" ? "<1m" : "<" + unit(1, "minute"));
  assert.equal(run('reviewInterval("1.5mo")'), lang === "en" ? "1.5mo" : unit(1.5, "month"));
  assert.equal(run('reviewInterval("custom")'), "custom");
  assert.equal(run('voiceProgressText("Model · 37%")'), label("Model") + " · 37%");
  assert.equal(run('voiceNotice("Add an API key for OpenAI.")'), label("Add an API key for {name}.").replace("{name}", "OpenAI"));
  const settings = run('category = "Shortcuts"; settings()');
  for (const k of ["Card actions", "Toggle more options", "Red flag", "Allow web searches", "Ask an LLM", "Selected text", "Find a deck or tag"])
    assert.ok(settings.includes(label(k)), lang + " " + k);
  assert.ok(label("Fewer options"));
  assert.ok(settings.includes('data-info="' + label("Shows the Edit button in the bottom-left corner of the study page.") + '"'));
  assert.ok(settings.includes(unit(15, "minute")));
  for (const [tab, key] of Object.entries({Models:"Speech language", Behavior:"Close when idle", Tools:"Tools", History:"No conversations yet"})) {
    const html = run('category = "Voice"; voiceTab = "' + tab + '"; settings()');
    assert.ok(html.includes(label(key)), lang + " " + key);
    assert.ok(html.includes('aria-label="' + label("Voice settings") + '"'));
    if (tab === "Behavior") assert.ok(html.includes(unit(1, "minute")));
  }
}
prefs.lang = "pl";
assert.equal(run("reviewCount(22)"), "22 powtórki");
assert.equal(run("reviewCount(12)"), "12 powtórek");
console.log(languages.length, "languages checked,", keys.length, "shared translations");
