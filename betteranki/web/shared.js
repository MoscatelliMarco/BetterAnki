const $ = s => document.querySelector(s);
const esc = v =>
  String(v ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
const italian = {
  "Interface size": "Dimensione interfaccia",
  "Default": "Predefinita",
  "Increase interface size": "Aumenta la dimensione dell’interfaccia",
  "Decrease interface size": "Riduci la dimensione dell’interfaccia",
  "Increase, decrease or set the interface size.": "Aumenta, riduci o imposta la dimensione dell’interfaccia.",
  "Read General, Study and Voice preferences.": "Leggi le preferenze di Generali, Studio e Voce.",
  "Change a General, Study or Voice preference.": "Modifica una preferenza di Generali, Studio o Voce.",
  "Choose a transcriber.": "Scegli un trascrittore.",
  "Choose a controller model.": "Scegli un modello di controllo.",
  "Download the selected model first.": "Scarica prima il modello selezionato.",
  "Use an HTTPS address or a local server.": "Usa un indirizzo HTTPS o un server locale.",
  "Add an API key for {name}.": "Aggiungi una chiave API per {name}.",
  "Preparing download…": "Preparazione del download…",
  "Stopping…": "Interruzione…",
  "Preparing Core ML model…": "Preparazione del modello Core ML…",
  "Connecting…": "Connessione…",
  "Waiting for shared setup…": "In attesa della configurazione comune…",
  "Shared runtime": "Ambiente condiviso",
  "Setting up shared runtime…": "Configurazione dell’ambiente condiviso…",
  "Installing shared runtime…": "Installazione dell’ambiente condiviso…",
  "Setting up Whisper…": "Configurazione di Whisper…",
  "Use a language code like en or it-IT.": "Usa un codice lingua come en o it-IT.",
  "Enter a wake phrase.": "Inserisci una frase di attivazione.",
  "Could not load models.": "Impossibile caricare i modelli.",
  "Enter an API key.": "Inserisci una chiave API.",
  "Could not revert this action.": "Impossibile annullare questa azione.",
  "Uses macOS dictation for short phrases. Your Mac manages the language files.": "Usa la dettatura di macOS per frasi brevi. Il Mac gestisce i file delle lingue.",
  "The smallest and fastest model for short commands.": "Il modello più piccolo e veloce per comandi brevi.",
  "A compact choice for everyday commands and corrections.": "Modello compatto per comandi e correzioni quotidiane.",
  "A solid choice for longer commands and mid-sentence corrections.": "Adatto a comandi lunghi e correzioni a metà frase.",
  "A strong model for technical explanations and understanding words in context.": "Adatto a spiegazioni tecniche e alla comprensione delle parole nel contesto.",
  "OpenAI’s lightweight speech recognition model for quick dictation on older hardware.": "Modello leggero di OpenAI per dettare velocemente anche su dispositivi meno recenti.",
  "Trades some of Base’s speed for more accurate multilingual dictation.": "Un po’ più lento di Base, ma più preciso nella dettatura multilingue.",
  "A compact version of Transcribe 2 for faster dictation with less memory.": "Versione compatta di Transcribe 2 per dettare più velocemente usando meno memoria.",
  "Transcribes speech faster than Whisper Large v3 with a small loss in accuracy.": "Trascrive più velocemente di Whisper Large v3 con una lieve perdita di precisione.",
  "Handles background noise.": "Gestisce il rumore di fondo.",
  "The full multilingual Whisper model. Requires more memory and transcribes more slowly than Turbo.": "Modello Whisper multilingue completo. Richiede più memoria e trascrive più lentamente di Turbo.",
  "Cohere’s most accurate option for speech with varied accents or background noise.": "Il modello più preciso di Cohere per accenti diversi o ambienti rumorosi.",
  "Rate the current card": "Valuta la carta corrente",
  "Read the card flag": "Leggi la bandiera della carta",
  "Set or clear the card flag": "Imposta o rimuovi la bandiera",
  "Mark or unmark the note": "Aggiungi o rimuovi il contrassegno della nota",
  "Scroll the study page": "Scorri la pagina di studio",
  "Open side browser": "Apri browser laterale",
  "Scroll side browser": "Scorri il browser laterale",
  "Close side browser": "Chiudi browser laterale",
  "Read settings and MCP status": "Leggi impostazioni e stato del server MCP",
  "Change settings and MCP status": "Modifica impostazioni e stato del server MCP",
  "Close voice assistant": "Chiudi assistente vocale",
  "Read preset, deck and today limits, plus global limit switches.": "Legge i limiti del profilo di opzioni, del mazzo e di oggi, oltre alle impostazioni globali dei limiti.",
  "Delete a note and all its cards. Get note_id from get_card.": "Elimina una nota e tutte le sue carte. Ottieni note_id da get_card.",
  "Create a regular deck.": "Crea un mazzo normale.",
  "Rename or move a deck and its subdecks.": "Rinomina o sposta un mazzo e i suoi sottomazzi.",
  "Delete a deck, its subdecks and their cards using Anki's deck removal.": "Elimina un mazzo, i sottomazzi e le relative carte con la funzione di eliminazione di Anki.",
  "Update selected limits or global switches. Preset changes affect every deck using that preset.": "Modifica i limiti selezionati o le opzioni globali. Le modifiche al profilo di opzioni si applicano a tutti i mazzi che lo usano.",
  "More options": "Altro",
  "Fewer options": "Meno",
  "Toggle more options": "Mostra o nascondi altre opzioni",
  "Voice control": "Controllo vocale",
  "Voice settings": "Impostazioni vocali",
  "Use your voice to study and control Anki.": "Usa la voce per studiare e controllare Anki.",
  "Models": "Modelli",
  "Behavior": "Comportamento",
  "Tools": "Strumenti",
  "History": "Cronologia",
  "Controller": "Modello di controllo",
  "Transcription": "Trascrizione",
  "Only this transcriber receives voice audio while the assistant is open.": "Quando l’assistente è aperto, solo questo trascrittore riceve l’audio vocale.",
  "Local": "Locale",
  "Custom": "Personalizzato",
  "None": "Nessuno",
  "Save": "Salva",
  "Delete": "Elimina",
  "Built-in": "Integrato",
  "Stop": "Interrompi",
  "Selected": "Selezionato",
  "Use model": "Usa modello",
  "Download": "Scarica",
  "Show fewer languages": "Mostra meno lingue",
  "Show more languages": "Mostra altre lingue",
  "Reveal in Finder": "Mostra nel Finder",
  "Model": "Modello",
  "Refresh models": "Aggiorna modelli",
  "Search models": "Cerca modelli",
  "No matching models.": "Nessun modello corrispondente.",
  "Loading models…": "Caricamento modelli…",
  "Cannot select a model": "Impossibile selezionare un modello",
  "Choose a model": "Scegli un modello",
  "Enter a Base URL first": "Inserisci prima l’URL di base",
  "Add an API key first": "Inserisci prima una chiave API",
  "No models available": "Nessun modello disponibile",
  "API key is invalid or lacks model access.": "Chiave API non valida o senza accesso ai modelli.",
  "Base URL": "URL di base",
  "API key": "Chiave API",
  "Optional": "Facoltativa",
  "Enter key": "Inserisci chiave",
  "Keys are stored in plain text in this Anki profile.": "Le chiavi sono salvate in chiaro in questo profilo Anki.",
  "Use an Ollama API base ending in /api.": "Usa un URL di base dell’API Ollama che termini con /api.",
  "Use an OpenAI-compatible base URL. Changing it clears the saved key.": "Usa un URL di base compatibile con OpenAI. Se lo cambi, la chiave salvata verrà eliminata.",
  "Thinking budget": "Budget di ragionamento",
  "Model default": "Predefinito del modello",
  "Off": "Disattivato",
  "On": "Attivato",
  "Low": "Basso",
  "Medium": "Medio",
  "High": "Alto",
  "Extra high": "Molto alto",
  "Unavailable": "Non disponibile",
  "Speech language": "Lingua parlata",
  "Auto · e.g. en-US": "Auto · es. it-IT",
  "Leave blank or enter Auto for quick commands in all languages. A locale like en-GB enables only English quick commands.": "Lascia vuoto o inserisci Auto per i comandi rapidi in tutte le lingue. Con en-GB sono attivi solo quelli in inglese.",
  "Default Ask AI": "Assistente IA predefinito",
  "Used when you say Ask AI without naming a specific assistant. Name another site to override it once.": "Usato quando chiedi all’IA senza indicare un assistente. Nomina un altro sito per usarlo una sola volta.",
  "Enable Ask an LLM in Study settings to choose a default.": "Attiva «Chiedi a un LLM» nelle impostazioni di studio per scegliere l’assistente predefinito.",
  "Run direct commands instantly": "Esegui subito i comandi diretti",
  "Run recognized commands like “Good”, “Again”, “Hard” and “Show answer” without asking the controller LLM. Turn this off to send them to the controller first. Speech transcription stays the same.": "Esegui i comandi riconosciuti come «Bene», «Di nuovo», «Difficile» e «Mostra risposta» senza consultare il modello di controllo. Disattiva per inviarli prima al modello. La trascrizione non cambia.",
  "Wake phrase": "Frase di attivazione",
  "Listen for this phrase locally while Anki is running.": "Rileva questa frase sul dispositivo mentre Anki è in esecuzione.",
  "Wake phrase only works with a Local transcription model — it isn’t active right now.": "La frase di attivazione richiede un modello di trascrizione locale. Ora è inattiva.",
  "Phrase": "Frase",
  "Listen only when Anki is visible": "Ascolta solo quando Anki è visibile",
  "Pause the microphone and wake detection when Anki is hidden, minimized, fully covered or on another workspace. Listening resumes when Anki is visible again.": "Sospende il microfono e il rilevamento della frase quando Anki è nascosto, ridotto a icona, completamente coperto o su un’altra scrivania. L’ascolto riprende quando Anki torna visibile.",
  "On Linux, visibility detection depends on your desktop configuration. The microphone may stay active when Anki is covered or on another workspace.": "Su Linux il rilevamento dipende dalla configurazione del desktop. Il microfono può restare attivo se Anki è coperto o su un’altra scrivania.",
  "Close when idle": "Chiudi dopo inattività",
  "Panel background": "Sfondo del pannello",
  "Solid": "Opaco",
  "Transparent": "Trasparente",
  "No conversations yet": "Ancora nessuna conversazione",
  "Your voice requests and tool activity will appear here.": "Qui vedrai le richieste vocali e l’attività degli strumenti.",
  "Saved on this device": "Salvato su questo dispositivo",
  "Clear history": "Cancella cronologia",
  "Delete session": "Elimina sessione",
  "Delete all voice history?": "Eliminare tutta la cronologia vocale?",
  "Delete this conversation?": "Eliminare questa conversazione?",
  "Show less": "Mostra meno",
  "Show more": "Mostra altro",
  "Load older activity": "Carica attività precedenti",
  "Study & review": "Studio e ripasso",
  "Web & AI": "Web e IA",
  "Scrolling & browser": "Scorrimento e browser",
  "Stats, settings & session": "Statistiche, impostazioni e sessione",
  "Show in File Explorer": "Mostra in Esplora file",
  "Show in Files": "Mostra in File",
  "Voice control won’t work until a controller model and transcriber are configured.": "Per il controllo vocale, configura un modello di controllo e un trascrittore.",
  "Undo": "Annulla azione",
  "Parameters": "Parametri",
  "No parameters": "Nessun parametro",
  "Trace": "Traccia",
  "Result": "Risultato",
  "Thinking": "Ragionamento",
  "Thinking…": "Sto ragionando…",
  "Thinking cancelled": "Ragionamento annullato",
  "Thought": "Ragionamento concluso",
  "No reasoning text returned by this model.": "Il modello non ha fornito il testo del ragionamento.",
  "Waiting for reasoning…": "In attesa del ragionamento…",
  "No details": "Nessun dettaglio",
  "Error": "Errore",
  "Finished": "Fine",
  "cancelled": "annullato",
  "done": "completato",
  "running": "in corso",
  "failed": "non riuscito",
  "undone": "annullato",
  "Pin": "Fissa",
  "Card actions": "Azioni sulla carta",
  "Edit card": "Modifica carta",
  "Red flag": "Bandiera rossa",
  "Orange flag": "Bandiera arancione",
  "Green flag": "Bandiera verde",
  "Blue flag": "Bandiera blu",
  "Pink flag": "Bandiera rosa",
  "Turquoise flag": "Bandiera turchese",
  "Purple flag": "Bandiera viola",
  "Bury card": "Seppellisci carta",
  "Reset card": "Reimposta carta",
  "Set due date": "Imposta scadenza",
  "Suspend card": "Sospendi carta",
  "Card info": "Informazioni sulla carta",
  "Previous card info": "Informazioni sulla carta precedente",
  "Mark note": "Contrassegna nota",
  "Bury note": "Seppellisci nota",
  "Suspend note": "Sospendi nota",
  "Create copy": "Crea copia",
  "Delete note": "Elimina nota",
  "Replay audio": "Riproduci di nuovo l’audio",
  "Pause audio": "Metti in pausa l’audio",
  "Audio": "Audio",
  "Record own voice": "Registra la tua voce",
  "Replay own voice": "Riascolta la tua voce",
  "Auto advance": "Avanzamento automatico",
  "Allow web searches": "Consenti ricerche sul web",
  "Search selected text or just the question.": "Cerca il testo selezionato o solo la domanda.",
  "Ask an LLM": "Chiedi a un LLM",
  "Search the web": "Cerca sul web",
  "Ask {name}": "Chiedi a {name}",
  "Selected text": "Testo selezionato",
  "Whole card": "Carta intera",
  "Choose which assistants appear in the menu. Drafts include the question, supported images and the answer once revealed. Images can upload before you send.": "Scegli gli assistenti da mostrare nel menu. Le bozze includono la domanda, le immagini supportate e la risposta dopo che l’hai mostrata. Le immagini possono essere caricate prima dell’invio.",
  "You can use the same shortcut for both actions. Selected text takes priority. With no selection, the whole card is used.": "Puoi usare la stessa scorciatoia per entrambe le azioni. Se selezioni del testo, ha la precedenza. Altrimenti si usa la carta intera.",
  "Check shortcuts": "Controlla scorciatoie",
  "Shortcuts cleared due to conflicts": "Scorciatoie rimosse per conflitti",
  "kept for": "mantenuta per",
  "Changes the study tab icon.": "Cambia l’icona della scheda di studio.",
  "Start the server in Anki Desktop.": "Avvia il server in Anki Desktop.",
  "Tool preferences are saved in this browser.": "Le preferenze degli strumenti sono salvate in questo browser.",
  "AnkiWeb sync requires Anki Desktop. This choice is saved locally.": "La sincronizzazione con AnkiWeb richiede Anki Desktop. La scelta viene salvata in locale.",
  "Voice": "Voce",
  "Toggle voice assistant": "Attiva o disattiva l’assistente vocale",
  "Toggle wake phrase": "Attiva o disattiva la frase di attivazione",
  "{n} card \u00b7 {today} today": "{n} carta · {today} oggi",
  "{n} cards \u00b7 {today} today": "{n} carte · {today} oggi",
  "{n} due today": "{n} da fare oggi",
  "All due today": "Tutte da fare oggi",
  "{n} to start today": "{n} da iniziare oggi",
  "Pass or fail": "Promossa o bocciata",
  "Fail": "Bocciata",
  "Pass": "Promossa",
  "Each flashcard has only two answers. Fail counts as Again and Pass counts as Good.": "Ogni carta ha solo due risposte. Bocciata equivale a «Di nuovo» e Promossa a «Bene».",
  "General": "Generali",
  "Shortcuts": "Scorciatoie",
  "Search shortcuts": "Cerca scorciatoie",
  "No shortcuts found": "Nessuna scorciatoia trovata",
  "Show pinned decks": "Mostra mazzi fissati",
  "Pinned": "Fissati",
  "Unpin": "Rimuovi dai fissati",
  "Study this deck": "Studia questo mazzo",
  "Study from All decks": "Studia da Tutti i mazzi",
  "Go back": "Indietro",
  "Study a specific deck": "Studia un mazzo specifico",
  "Already assigned to": "Già assegnata a",
  "Press keys…": "Premi i tasti…",
  "Remove": "Rimuovi",
  "Missing deck": "Mazzo mancante",
  "Click a slot and press a shortcut. Backspace clears it. Esc cancels.": "Seleziona un campo e premi i tasti. Backspace cancella la scorciatoia, Esc annulla.",
  "Pin up to four decks from the ··· menu in All decks.": "Fissa fino a quattro mazzi dal menu ··· in Tutti i mazzi.",
  "Four decks are pinned. Unpin one in its menu or Settings first.": "Hai già fissato quattro mazzi. Rimuovine uno dal suo menu o dalle impostazioni.",
  "Space": "Spazio",
  "Enter": "Invio",
  "Show deck overview before studying": "Mostra il riepilogo del mazzo prima di studiare",
  "Finished today": "Completate oggi",
  "Cards studied today with the next step scheduled for a later day.": "Carte studiate oggi con il prossimo ripasso previsto in un giorno successivo.",
  "MCP server": "Server MCP",
  "Connect a local AI client to this profile while Anki is open.": "Collega un client IA locale a questo profilo mentre Anki è aperto.",
  "Copy setup prompt": "Copia prompt di configurazione",
  "Copied": "Copiato",
  "Read the current study card and its visible side.": "Legge la carta in studio e il lato visibile.",
  "MCP tool calls": "Chiamate agli strumenti MCP",
  "All time · This profile": "Da sempre · Questo profilo",
  "Tool permissions": "Permessi degli strumenti",
  "Read": "Lettura",
  "Write": "Scrittura",
  "List decks, IDs and remaining counts.": "Elenca mazzi, ID e carte rimanenti.",
  "List note types, IDs and field names.": "Elenca tipi di nota, ID e nomi dei campi.",
  "Search cards with Anki syntax. Returns 25 results per page.": "Cerca carte con la sintassi di Anki. Mostra 25 risultati per pagina.",
  "Read a card’s note fields, tags and revision.": "Legge campi, etichette e versione della nota di una carta.",
  "Read daily review totals and study times.": "Legge ripassi e tempi di studio giornalieri.",
  "Read scheduled reviews and estimated times.": "Legge i ripassi programmati e i tempi stimati.",
  "Create a note and its cards.": "Crea una nota e le relative carte.",
  "Replace selected fields on a note and all its cards.": "Sostituisce i campi selezionati di una nota e di tutte le relative carte.",
  "Always": "Sempre",
  "On “Show answer” hover": "Al passaggio del mouse su «Mostra risposta»",
  "Hourly breakdown": "Ripassi per ora del giorno",
  "Pass rate": "Percentuale di risposte corrette",
  "Retention": "Tasso di ricordo",
  "Young": "Giovani",
  "Mature": "Mature",
  "Count": "Numero",
  "Total": "Totale",
  "Card counts": "Numero di carte",
  "Card difficulty": "Difficoltà delle carte",
  "Median difficulty": "Difficoltà mediana",
  "Pass rate for intervals of at least one day. Mature starts at 21 days.": "Percentuale di risposte corrette per intervalli di almeno un giorno. Le carte sono mature a partire da 21 giorni.",
  "Cards from different notes must match in the same direction. Numbers must match in order on each side. Required text similarity drops from 98% to 94% as the text gets longer.": "Le carte di note diverse devono corrispondere nello stesso verso. Su ciascun lato i numeri devono coincidere nello stesso ordine. La somiglianza richiesta scende dal 98% al 94% con l’aumentare della lunghezza del testo.",
  "Scheduled reviews": "Ripassi programmati",
  "1 due": "1 da ripassare",
  "{n} due": "{n} da ripassare",
  "{n} review": "{n} ripasso",
  "{n} reviews": "{n} ripassi",
  "For each type, predicted answers × average answer time. First encounters and practice are timed separately, then added under New. Recent answers weigh more, with a 28-day half-life. Missing times use the deck average, then 10 seconds.": "Per ogni categoria, si moltiplica il numero di risposte previste per il tempo medio di risposta. I tempi del primo incontro e della pratica sono stimati separatamente e poi sommati in «Nuove». Le risposte più recenti pesano di più: il loro peso si dimezza ogni 28 giorni. Se mancano dati sui tempi, si usa la media del mazzo oppure, in assenza di questa, 10 secondi.",
  "Today’s remaining work and the next 20 days. Due dates, daily limits and up to 84 prior days of recall and study patterns predict answer attempts, including repeats. New includes first encounters and practice.": "Studio rimanente per oggi e per i prossimi 20 giorni. La stima del numero di risposte, comprese quelle ripetute, si basa sulle scadenze, sui limiti giornalieri e su un massimo di 84 giorni di dati su memoria e abitudini di studio. «Nuove» include il primo incontro con le carte e la pratica successiva.",
  "Top 5% across all decks by the share of Again ratings in each card’s last 20 scheduled reviews, using available reviews for newer cards. Ties favor more reviews. Cards without lapses are excluded.": "Il 5% delle carte con la percentuale più alta di risposte «Di nuovo» negli ultimi 20 ripassi programmati, considerando tutti i mazzi. Per le carte più recenti si usano i ripassi disponibili. A parità di percentuale prevalgono le carte con più ripassi. Le carte senza errori durante il ripasso sono escluse.",
  "Quarterly": "Trimestrale",
  "Subscript": "Pedice",
  "Superscript": "Apice",
  "Underline": "Sottolineato",
  "Italic": "Corsivo",
  "Bold": "Grassetto",
  "Syncing…": "Sincronizzazione in corso…",
  "Fun fact": "Curiosità",
  "Show another fun fact": "Mostra un’altra curiosità",
  "Show XP and daily challenges": "Mostra XP e sfide giornaliere",
  "XP breakdown": "Dettaglio XP",
  "Level": "Livello",
  "{n} XP to next level": "{n} XP al prossimo livello",
  "Daily challenge": "Sfida giornaliera",
  "No past challenges": "Nessuna sfida passata",
  "Retry": "Riprova",
  "{n} completed": "Completate · {n}",
  "Daily challenges": "Sfide giornaliere",
  "Completed": "Completata",
  "New cards": "Nuove carte",
  "Study {n} new cards": "Studia {n} nuove carte",
  "Complete {n} reviews": "Completa {n} ripassi",
  "Complete {n} learning or relearning steps": "Completa {n} passi di apprendimento o riapprendimento",
  "Study for {n} minutes": "Studia per {n} minuti",
  "Scout": "Esploratore",
  "Guide": "Guida",
  "Mentor": "Mentore",
  "Captain": "Capitano",
  "Chief": "Capo",
  "Commander": "Comandante",
  "Governor": "Governatore",
  "Consul": "Console",
  "Senator": "Senatore",
  "Tribune": "Tribuno",
  "Praetor": "Pretore",
  "Prefect": "Prefetto",
  "Marshal": "Maresciallo",
  "Grand Marshal": "Gran maresciallo",
  "Baron": "Barone",
  "Viscount": "Visconte",
  "Earl": "Conte",
  "Marquess": "Marchese",
  "Duke": "Duca",
  "Grand Duke": "Granduca",
  "Prince": "Principe",
  "Previous rank": "Grado precedente",
  "Next rank": "Grado successivo",
  "Chancellor": "Cancelliere",
  "Regent": "Reggente",
  "Monarch": "Monarca",
  "Emperor": "Imperatore",
  "Show fun facts": "Mostra curiosità",
  "Reviews forecast": "Previsione dei ripassi",
  "Time forecast": "Tempo di studio previsto",
  "Card checks": "Controlli delle carte",
  "Toughest cards": "Carte più difficili",
  "Forecast": "Previsione",
  "Reviews": "Ripassi",
  "Time": "Tempo",
  "Show": "Mostra",
  "Possible duplicates": "Possibili duplicati",
  "Inconsistencies": "Incongruenze",
  "Expected reviews": "Ripassi previsti",
  "Expected review time": "Tempo di ripasso previsto",
  "Day": "Giorno",
  "Remembered": "Ricordate",
  "Forgotten": "Dimenticate",
  "New-card practice": "Pratica con le nuove carte",
  "Relearning": "Riapprendimento",
  "The app icon changes only while Anki is open.": "L’icona cambia solo mentre Anki è aperto.",
  "Checks note fields for missing local media, unmatched math delimiters, braces and LaTeX environments.": "Controlla se nei campi delle note ci sono riferimenti a file multimediali locali mancanti o delimitatori matematici, parentesi graffe e ambienti LaTeX non bilanciati.",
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
  "Search {n} cards by text or tag": "Cerca in {n} carte per testo o etichetta",
  "Search {n} card by text or tag": "Cerca in {n} carta per testo o etichetta",
  Decks: "Mazzi",
  Add: "Aggiungi",
  Browse: "Sfoglia",
  Stats: "Statistiche",
  Sync: "Sincronizza",
  Settings: "Impostazioni",
  Today: "Oggi",
  "Study now": "Studia ora",
  Recent: "Recenti",
  "Due": "Da ripassare",
  New: "Nuove",
  "Learning": "In apprendimento",
  due: "scadute",
  Deck: "Mazzo",
  Cards: "Carte",
  "All decks": "Tutti i mazzi",
  "Find a deck or tag": "Cerca un mazzo o un’etichetta",
  "No decks or tags found": "Nessun mazzo o etichetta trovati",
  "Find a deck": "Cerca mazzo",
  "No decks found": "Nessun mazzo trovato",
  "Create deck": "Crea mazzo",
  Import: "Importa",
  Options: "Opzioni",
  Study: "Studia",
  Expand: "Espandi",
  "Collapse": "Comprimi",
  Statistics: "Statistiche",
  "Review activity": "Attività di ripasso",
  reviews: "ripassi",
  "Reviews today": "Ripassi oggi",
  "Cards studied": "Carte studiate",
  "Study time today": "Tempo di studio oggi",
  "7-day recall": "Tasso di ricordo a 7 giorni",
  Less: "Meno",
  "More": "Più",
  "Weekly": "Settimanale",
  "Monthly": "Mensile",

  "Yearly": "Annuale",
  "Anki browser": "Browser di Anki",
  "Numbered list": "Elenco numerato",
  All: "Tutto",
  "Study time": "Tempo di studio",
  "Review recall": "Tasso di ricordo",
  "Per answer": "Per risposta",
  "Study habits": "Abitudini di studio",
  "Days studied": "Giorni di studio",
  "Reviews per day": "Ripassi al giorno",
  "Current streak": "Serie attuale",
  "Longest streak": "Serie più lunga",
  "Most reviews in one day": "Più ripassi in un giorno",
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
  "Deck not found.": "Mazzo non trovato.",
  "For recall, scheduled reviews rated Hard, Good or Easy count as successful.": "Il tasso di ricordo considera riusciti i ripassi programmati valutati «Difficile», «Bene» o «Facile».",
  "Includes subdecks, grouped by current deck.": "Include i sottomazzi. I ripassi sono raggruppati in base al mazzo attuale di ciascuna carta.",
  "All decks includes reviews of deleted cards.": "La vista «Tutti i mazzi» include i ripassi delle carte eliminate.",
  "Note type": "Tipo di nota",
  "Remove tag": "Rimuovi etichetta",
  Tag: "Etichetta",
  Tags: "Etichette",
  "Separate tags with spaces": "Separa le etichette con spazi",
  Close: "Chiudi",
  "Save changes": "Salva modifiche",
  "Add note": "Aggiungi nota",
  "Edit note": "Modifica nota",
  "Clear formatting": "Rimuovi formattazione",
  "Bulleted list": "Elenco puntato",
  "Choose deck": "Scegli mazzo",
  "Search deck or subdeck": "Cerca mazzo o sottomazzo",
  selected: "selezionate",
  "Select a card to edit its note.": "Seleziona una carta per modificarne la nota.",
  "All cards": "Tutte le carte",
  "Card state": "Stato della carta",
  State: "Stato",
  Review: "Ripasso",
  Suspended: "Sospese",
  Buried: "Seppellite",
  Name: "Nome",
  Preview: "Anteprima",
  "Edit source": "Modifica sorgente",
  "Sync failed": "Sincronizzazione non riuscita",
  "Star on GitHub": "Metti una stella su GitHub",
  Filters: "Filtri",
  "No matching cards": "Nessuna carta trovata",
  "Select a card": "Seleziona una carta",
  "Previous": "Precedente",
  "Next": "Successivo",
  "Loading…": "Caricamento…",
  Language: "Lingua",
  Theme: "Tema",
  "Bold type and color accents": "Tipografia decisa e accenti di colore",
  "Minimal and monochrome": "Minimalista e monocromatico",
  "Classic Anki look with BetterAnki features": "Aspetto classico di Anki con le funzioni di BetterAnki",
  "Card checks": "Controlli delle carte",
  "Due today": "Da fare oggi",
  "Color mode": "Modalità colore",
  "Main color": "Colore principale",
  "Orange": "Arancione",
  "Blue": "Blu",
  "Green": "Verde",
  "Yellow": "Giallo",
  "Purple": "Viola",
  "App icon": "Icona dell’app",
  "Auto": "Automatica",
  System: "Sistema",
  Dark: "Scuro",
  Light: "Chiaro",
  "Match theme": "Segui il tema",
  "Default Anki icon": "Icona predefinita di Anki",
  "View code on GitHub": "Codice su GitHub",
  "Link coming soon": "Link in arrivo",
  "Discard unsaved changes?": "Scartare le modifiche non salvate?",
  "Note added": "Nota aggiunta",
  "Changes saved": "Modifiche salvate",
  "Native editor": "Editor di Anki",
  "Open Anki browser": "Apri il browser di Anki",
  "Cancel sync": "Annulla sincronizzazione",
  "Wait for sync to finish": "Attendi il completamento della sincronizzazione",
  "Sync complete": "Sincronizzazione completata",
  "Toggle study pet": "Mostra o nascondi animaletto",
  "Toggle MCP server": "Attiva o disattiva server MCP",
  "MCP server enabled": "Server MCP attivato",
  "MCP server disabled": "Server MCP disattivato",
  "The first field is empty.": "Il primo campo è vuoto.",
  "Check the cloze fields.": "Controlla i campi a completamento.",
  "This note changed. Reload it before saving.": "La nota è cambiata. Ricaricala prima di salvare.",
  "Choose a regular deck.": "Seleziona un mazzo normale.",
  "This looks like a duplicate. Add anyway?": "Possibile duplicato. Aggiungere comunque?",
  "No cards due": "Nessuna carta da ripassare",
  Search: "Cerca",
  Back: "Indietro",
  "Deck options": "Opzioni del mazzo",
  "Reload": "Ricarica",
  "Open in Anki": "Apri in Anki",
  Cancel: "Annulla",
  Continue: "Continua",
  "More actions": "Altre azioni",
  Flags: "Bandiere",
  "Any flag": "Qualsiasi bandiera",
  "No flag": "Nessuna bandiera",
  Red: "Rosso",
  Orange: "Arancione",
  Green: "Verde",
  Blue: "Blu",
  Pink: "Rosa",
  Turquoise: "Turchese",
  Purple: "Viola",
  Added: "Aggiunte",
  Edited: "Modificate",
  Studied: "Studiate",
  "First Review": "Primo ripasso",
  Rescheduled: "Ripianificate",
  Overdue: "Scadute",
  "Note Types": "Tipi di nota",
  "Rename tag": "Rinomina etichetta",
  "Delete tag": "Elimina etichetta",
  "Remove “{tag}” and its subtags from all notes? Notes will be kept.": "Rimuovere “{tag}” e le sue sottoetichette da tutte le note? Le note saranno conservate.",
  "Save or discard your edits first.": "Prima salva o annulla le modifiche.",
  "Enter a tag without spaces or empty levels.": "Inserisci un’etichetta senza spazi o livelli vuoti.",
  Untagged: "Senza etichetta",
  "Show edit button on study page": "Mostra il pulsante Modifica nella pagina di studio",
  "Show more button on study page": "Mostra il pulsante Altro nella pagina di studio",
  "Shows the Edit button in the bottom-left corner of the study page.": "Mostra il pulsante Modifica in basso a sinistra nella pagina di studio.",
  "Shows the More button in the bottom-right corner of the study page.": "Mostra il pulsante Altro in basso a destra nella pagina di studio."
};
const t = s => (prefs.lang === "it" ? italian : translations[prefs.lang])?.[s] ?? s;
const locale = () => ({ en: "en-GB", pt: "pt-BR" }[prefs.lang] ?? prefs.lang);
const fmt = n => n.toLocaleString(locale());
const ratings = () => ["Again", "Hard", "Good", "Easy"].map(t);
// Preserve the scheduler's rating indices and the four categories in statistics.
const reviewRatings = () => prefs.passFail ? [t("Fail"), null, t("Pass"), null] : ratings();
const singularCount = n => n === 1 || (n === 0 && prefs.lang === "fr");
function reviewCount(count) {
  const key = singularCount(count) ? "{n} review"
    : prefs.lang === "pl" && new Intl.PluralRules("pl").select(count) === "few" ? "{n} reviews (few)"
    : "{n} reviews";
  return t(key).replace("{n}", fmt(count));
}
const durationFormats = new Map();
function durationUnit(value, unit) {
  const language = locale();
  const key = language + "/" + unit;
  if (!durationFormats.has(key)) {
    durationFormats.set(key, new Intl.NumberFormat(language, { style: "unit", unit, unitDisplay: "short" }));
  }
  return durationFormats.get(key).format(value);
}
function timeStr(ms) {
  if (ms > 0 && ms < 60000) return durationUnit(Math.max(1, Math.round(ms / 1000)), "second");
  if (ms < 3600000) return durationUnit(Math.round(ms / 60000), "minute");
  return durationUnit(Math.floor(ms / 3600000), "hour") + " " +
    durationUnit(Math.floor(ms / 60000) % 60, "minute");
}
function deckDueCaptions(counts, due) {
  const captions = [
    "{n} due today",
    due[1] > 0 && due[1] === counts[1] ? "All due today" : "{n} due today",
    "{n} to start today"
  ];
  return captions.map((label, i) => t(label).replace("{n}", fmt(due[i])));
}
const dayCount = n => fmt(n) + " " + t(singularCount(n) ? "day" : "days");
function nav(active) {
  const actions = ["Decks", "Add", "Browse", "Stats", "Sync"];
  return `<div class="nav"><button data-view="${active === "Settings" ? "Decks" : "Settings"}" class="brand ${
    active === "Settings" ? "is-settings" : ""
  }" aria-label="${
    t(active === "Settings" ? "Decks" : "Settings")
  }"><span class="brandMark"><img alt="" src="${prefs.icons[prefs.dark ? "dark" : "light"]}">${ic(
    "settings"
  )}</span><span class="brandText"><span>Anki</span><span>${t("Settings")}</span></span></button>
 <div class="tabs">${actions
   .map(
     (name, i) =>
       `<button data-view="${name}" aria-label="${t(name)}" class="${name === active ? "on" : ""}">${ic(["stack", "plus", "search", "stats", "sync"][i])}<span>${t(
         name
       )}</span></button>`
   )
   .join("")}</div>
 <div class="flex streak"><span></span>${flame}</div></div>`;
}
let navKey;
function updateNav(active, streak, busy) {
  const key = prefs.lang;
  if (key !== navKey) {
    $("#swiss > .nav")?.remove();
    $("#swiss").insertAdjacentHTML("afterbegin", nav(active));
    navKey = key;
  }
  const navEl = $("#swiss > .nav");
  const brand = navEl.querySelector(".brand");
  brand.classList.toggle("is-settings", active === "Settings");
  brand.dataset.view = active === "Settings" ? "Decks" : "Settings";
  brand.setAttribute("aria-label", t(active === "Settings" ? "Decks" : "Settings"));
  navEl.querySelectorAll(".tabs button").forEach(button =>
    button.classList.toggle("on", button.dataset.view === active)
  );
  navEl.querySelector(".streak span").textContent = fmt(streak);
  navEl.querySelector(".streak").ariaLabel = t("Current streak") + " · " + dayCount(streak);
  showSync(busy);
}
let syncActive = false;
function showSync(active) {
  syncActive = active;
  const buttons = document.querySelectorAll('.tabs [data-view="Sync"]');
  if (!buttons.length) return;
  buttons.forEach(button => {
    button.classList.toggle("pending", !!prefs.syncPending);
    button.classList.toggle("syncing", active);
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
  });
}
function theme() {
  document.documentElement.lang = prefs.lang;
  const app = $("#swiss");
  if (app.dataset.design !== prefs.design) app.dataset.design = prefs.design;
  if (app.dataset.accent === prefs.accent && app.classList.contains("dark") === prefs.dark) return;
  app.dataset.accent = prefs.accent;
  app.classList.toggle("dark", prefs.dark);
  document.querySelectorAll(".brandMark img").forEach(logo => {
    logo.src = prefs.icons[prefs.dark ? "dark" : "light"];
  });
  const palette = palettes[prefs.accent];
  for (const [role, pair] of Object.entries(palette))
    app.style.setProperty("--" + role, pair[Number(prefs.dark)]);
  // Swiss keeps the same underline and sync indicator in both modes.
  app.style.setProperty("--nav-line", palette.hot[1]);
  app.style.setProperty("--sync-active", palette.progress[Number(prefs.design === "still" && prefs.dark)]);
}

function keyLabel(key) {
  if (!key) return "";
  return key.split("+").map(part => prefs.mac
    ? ({Ctrl:"⌘", Meta:"⌃", Alt:"⌥", Shift:"⇧"}[part] || t(part))
    : t(part)).join(prefs.mac ? "" : "+");
}

// Use the untransformed size so repositioning mid-animation doesn't shift the anchor.
function placePopup(panel, box, left, above, gap = 8) {
  const zoom = panel.currentCSSZoom || 1;
  const width = panel.offsetWidth * zoom, height = panel.offsetHeight * zoom;
  const x = Math.max(gap, Math.min(left, innerWidth - width - gap));
  const top = above ? box.top - height - gap : box.bottom + gap;
  const y = Math.max(gap, Math.min(top, innerHeight - height - gap));
  panel.style.left = x / zoom + "px";
  panel.style.top = y / zoom + "px";
  const origin = Math.max(0, Math.min(width, box.left + box.width / 2 - x));
  panel.style.transformOrigin = origin / zoom + "px " + (above ? "bottom" : "top");
}

let tooltipTimer;
function hideDay() {
  clearTimeout(tooltipTimer);
  $("#dayTooltip")?.remove();
}
const tooltipTarget = ".cell[data-date], [data-info], [data-deck-tip]";
function showDay(event) {
  const cell = event.target.closest(tooltipTarget);
  if (!cell || cell.dataset.deckTip === "" || cell.dataset.info === "" || cell.contains(event.relatedTarget)) return;
  if (event.type === "focusin" && !cell.matches(":focus-visible")) return;
  hideDay();
  const delay = tooltipDelay(cell, event.type);
  tooltipTimer = setTimeout(() => {
    if (cell.isConnected && cell.getClientRects().length) showDayTooltip(cell);
  }, delay);
}
function tooltipDelay(cell, eventType) {
  // Match the review breadcrumb in review.css, including on the Statistics page.
  const sidebarName = cell.matches(".ntRow .name, .tagRow .name");
  const fullName = cell.dataset.deckTip || sidebarName;
  if (fullName && eventType === "pointerover") return 550;
  const baseDelay = fullName ? 450 : cell.matches(".infoButton, .vCodes span") ? 200 : 100;
  return cell.matches(".cell[data-date]") || cell.closest(".details") ? baseDelay : baseDelay + 50;
}
function showDayTooltip(cell) {
  const tip = document.createElement("div");
  tip.id = "dayTooltip";
  tip.role = "tooltip";
  // A Settings pet is itself in the top layer. Keep hints above its preview.
  tip.popover = "manual";
  tip.style.cssText = "inset:auto;margin:0";
  const heading = document.createElement("strong");
  if (cell.dataset.deckTip) {
    tip.classList.add("deckTip");
    tip.textContent = cell.dataset.deckTip;
  } else if (cell.dataset.info) {
    tip.classList.add("infoTip");
    tip.textContent = cell.dataset.info;
  } else {
    heading.textContent = cell.dataset.date;
    tip.append(heading, cell.dataset.details);
  }
  (cell.closest("dialog") || $("#swiss") || document.body).append(tip);
  tip.showPopover();
  const box = cell.getBoundingClientRect();
  const rect = tip.getBoundingClientRect();
  const above = box.top >= rect.height + 16 || box.top > innerHeight - box.bottom;
  placePopup(tip, box, box.left + (box.width - rect.width) / 2, above);
  if (matchMedia("(prefers-reduced-motion: no-preference)").matches) {
    tip.animate([
      {opacity: 0, transform: `translateY(${above ? 3 : -3}px) scale(.96)`},
      {opacity: 1, transform: "none"}
    ], {duration: 95, easing: "ease-out"});
  }
}
document.addEventListener("pointerover", showDay);
document.addEventListener("focusin", showDay);
document.addEventListener("focusout", hideDay);
document.addEventListener("pointerout", event => {
  const cell = event.target.closest(tooltipTarget);
  if (cell && !cell.contains(event.relatedTarget)) hideDay();
});
document.addEventListener("scroll", hideDay, true);
window.addEventListener("resize", hideDay);
