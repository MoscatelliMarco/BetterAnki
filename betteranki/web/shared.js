const $ = s => document.querySelector(s);
const esc = v =>
  String(v ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
const italian = {
  "Show recent decks": "Mostra i mazzi recenti",
  "Automatic sync": "Sincronizzazione automatica",
  "Never": "Mai",
  "Hide navigation bar while studying": "Nascondi la barra di navigazione durante lo studio",
  "Manual sync required": "Sincronizzazione manuale necessaria",
  "Show remaining cards": "Mostra le carte rimanenti",
  Reset: "Ripristina",
  Clear: "Pulisci",
  Strikethrough: "Barrato",
  "New deck name": "Nome del nuovo mazzo",
  "Search between {n} cards, notes or tags": "Cerca tra {n} carte, note o etichette",
  Decks: "Mazzi",
  Add: "Aggiungi",
  Browse: "Sfoglia",
  Stats: "Statistiche",
  Sync: "Sincronizza",
  Settings: "Impostazioni",
  Today: "Oggi",
  "Study now": "Studia ora",
  Recent: "Recenti",
  Due: "Scadute",
  New: "Nuove",
  Learning: "In studio",
  due: "scadute",
  Deck: "Mazzo",
  Cards: "Carte",
  "All decks": "Tutti i mazzi",
  "Find a deck": "Cerca mazzo",
  "No decks found": "Nessun mazzo trovato",
  "Create deck": "Crea mazzo",
  Import: "Importa",
  Options: "Opzioni",
  Study: "Studia",
  Expand: "Espandi",
  Collapse: "Comprimi",
  Statistics: "Statistiche",
  "Review activity": "Attività di ripasso",
  Reviews: "Ripassi",
  reviews: "ripassi",
  "Reviews today": "Ripassi oggi",
  "Cards studied": "Carte studiate",
  "Study time today": "Tempo di studio oggi",
  "7-day recall": "Ricordo a 7 giorni",
  Less: "Meno",
  More: "Altro",
  "Weekly": "Settimanale",
  "Monthly": "Mensile",
  "Trimestral": "Trimestrale",
  "Yearly": "Annuale",
  "Anki browser": "Browser Anki",
  "Numbered list": "Elenco numerato",
  All: "Tutto",
  "Study time": "Tempo di studio",
  "Review recall": "Ricordo",
  "Per answer": "Per risposta",
  "Study habits": "Abitudini di studio",
  "Days studied": "Giorni di studio",
  "Reviews per day": "Ripassi al giorno",
  "Current streak": "Serie attuale",
  "Longest streak": "Serie più lunga",
  "Most reviews in one day": "Record giornaliero",
  "Answer ratings": "Valutazioni",
  of: "su",
  days: "giorni",
  day: "giorno",
  Again: "Di nuovo",
  Hard: "Difficile",
  Good: "Bene",
  Easy: "Facile",
  "Show answer": "Mostra risposta",
  Edit: "Modifica",
  "Recall counts Hard, Good and Easy on review cards.":
    "Il ricordo include Difficile, Bene e Facile sulle carte di ripasso.",
  "Includes subdecks, grouped by current deck.": "Include i sottomazzi in base al mazzo attuale.",
  "All decks includes reviews of deleted cards.": "Il totale include i ripassi delle carte eliminate.",
  "Note type": "Tipo di nota",
  "Remove tag": "Rimuovi etichetta",
  Tags: "Etichette",
  "Separate tags with spaces": "Separa le etichette con spazi",
  Close: "Chiudi",
  "Save changes": "Salva modifiche",
  "Add note": "Aggiungi nota",
  "Edit note": "Modifica nota",
  "Clear formatting": "Rimuovi formato",
  List: "Elenco",
  "Choose deck": "Scegli mazzo",
  "Search deck or subdeck": "Cerca mazzo o sottomazzo",
  selected: "selezionate",
  "Select a card to edit its note.": "Seleziona una carta per modificarne la nota.",
  "All cards": "Tutte le carte",
  "Card state": "Stato carta",
  State: "Stato",
  Review: "Ripasso",
  Suspended: "Sospese",
  Buried: "Seppellite",
  "Search cards, notes or tags": "Cerca carte, note o etichette",
  Name: "Nome",
  Preview: "Anteprima",
  "Edit source": "Modifica sorgente",
  "Sync failed": "Sincronizzazione non riuscita",
  "Star on GitHub": "Metti una stella su GitHub",
  Filters: "Filtri",
  "No matching cards": "Nessuna carta trovata",
  "Select a card": "Seleziona una carta",
  Previous: "Precedente",
  Next: "Successiva",
  Ascending: "Crescente",
  Descending: "Decrescente",
  "Loading…": "Caricamento…",
  Language: "Lingua",
  Theme: "Tema",
  "App icon": "Icona app",
  Auto: "Automatica",
  System: "Sistema",
  Dark: "Scuro",
  Light: "Chiaro",
  "Match theme": "Segui il tema",
  "Default Anki": "Anki originale",
  "View code on GitHub": "Codice su GitHub",
  "Link coming soon": "Link in arrivo",
  "Discard unsaved changes?": "Scartare le modifiche non salvate?",
  "Note added": "Nota aggiunta",
  "Changes saved": "Modifiche salvate",
  "Native editor": "Editor Anki",
  "Open Anki browser": "Apri il browser di Anki",
  "Cancel sync": "Annulla sincronizzazione",
  "Wait for sync to finish": "Attendi il completamento della sincronizzazione",
  "Sync complete": "Sincronizzazione completata",
  "The first field is empty.": "Il primo campo è vuoto.",
  "Check the cloze fields.": "Controlla i campi a completamento.",
  "This note changed. Reload it before saving.": "La nota è cambiata. Ricaricala prima di salvare.",
  "Choose a regular deck.": "Seleziona un mazzo normale.",
  "This looks like a duplicate. Add anyway?": "Possibile duplicato. Aggiungere comunque?",
  "No cards due": "Nessuna carta da ripassare",
  Search: "Cerca",
  Back: "Indietro",
  "Deck options": "Opzioni mazzo",
  Reload: "Ricarica",
  "Open in Anki": "Apri in Anki",
  Cancel: "Annulla",
  Continue: "Continua",
  "More actions": "Altre azioni"
};
const t = s => (prefs.it ? italian : translations[prefs.lang])?.[s] ?? s;
const locale = () => (prefs.lang === "en" ? "en-GB" : prefs.lang);
const fmt = n => n.toLocaleString(locale());
const ratings = () => ["Again", "Hard", "Good", "Easy"].map(t);
const dayCount = n => fmt(n) + " " + t(n === 1 ? "day" : "days");
function nav(active) {
  const actions = ["Decks", "Add", "Browse", "Stats", "Sync"];
  return `<div class="nav"><button data-view="${active === "Settings" ? "Decks" : "Settings"}" class="brand ${
    active === "Settings" ? "is-settings" : ""
  }" aria-label="${
    active === "Settings" ? "Anki" : t("Settings")
  }"><span class="brandMark"><img alt="" src="${prefs.icons[prefs.dark ? "dark" : "light"]}">${ic(
    "settings"
  )}</span><span class="brandText"><span>Anki</span><span>${t("Settings")}</span></span></button>
 <div class="tabs">${actions
   .map(
     (name, i) =>
       `<button data-view="${name}" aria-label="${t(name)}" class="${name === active ? "on" : ""}" title="${t(name)}">${ic(["stack", "plus", "search", "stats", "sync"][i])}<span>${t(
         name
       )}</span></button>`
   )
   .join("")}</div>
 <div class="flex streak"><span></span>${flame}</div></div>`;
}
let navKey;
function updateNav(active, streak, busy) {
  const key = [prefs.lang, prefs.dark].join("/");
  if (key !== navKey) {
    $(".nav")?.remove();
    $("#swiss").insertAdjacentHTML("afterbegin", nav(active));
    navKey = key;
  }
  const brand = $(".brand");
  brand.classList.toggle("is-settings", active === "Settings");
  brand.dataset.view = active === "Settings" ? "Decks" : "Settings";
  brand.setAttribute("aria-label", active === "Settings" ? "Anki" : t("Settings"));
  document.querySelectorAll(".tabs button").forEach(button =>
    button.classList.toggle("on", button.dataset.view === active)
  );
  $(".streak span").textContent = fmt(streak);
  $(".streak").title = t("Current streak") + " · " + dayCount(streak);
  showSync(busy);
}
let syncColorUntil = 0, syncColorTimer, syncActive = false;
function showSync(active) {
  const button = $('.tabs [data-view="Sync"]');
  if (!button) return;
  // Only extend the visual state. Never delay collection access or the next sync.
  if (active && !syncActive) syncColorUntil = performance.now() + 250;
  syncActive = active;
  clearTimeout(syncColorTimer);
  const remaining = syncColorUntil - performance.now();
  button.classList.toggle("syncing", active || remaining > 0);
  if (!active && remaining > 0)
    syncColorTimer = setTimeout(() => button.classList.remove("syncing"), Math.ceil(remaining));
  const icon = button.querySelector("svg");
  if (active) button.classList.add("spinning");
  const spin = icon.getAnimations().find(a => a.animationName === "rotate");
  if (!spin) return;
  // Finish the current turn at the same angular velocity, even on a short sync.
  const turns = (spin.currentTime || 0) / spin.effect.getTiming().duration;
  spin.effect.updateTiming({ iterations: active ? Infinity : Math.max(1, Math.ceil(turns)) });
  spin.onfinish = () => {
    if (!syncActive) button.classList.remove("spinning");
  };
}
function theme() {
  document.documentElement.lang = prefs.lang;
  $("#swiss").classList.toggle("dark", prefs.dark);
}
