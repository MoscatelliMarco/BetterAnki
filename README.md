# BetterAnki

BetterAnki gives Anki Desktop three interfaces for the same collection. Pin the decks you study most, look up a confusing answer during review, and see how much study time you’ll need tomorrow. Anki still handles scheduling and sync.

[Install from AnkiWeb](https://ankiweb.net/shared/info/1458682785) · [User guide](docs/guide.md) · [Build from source](docs/guide.md#install) · [Development](docs/guide.md#development)

![The same decks in Swiss dark mode, Still light mode and Native dark mode](Assets/themes.png)

## Install

In **Anki Desktop 26.05 or later** (Qt 6), open **Tools → Add-ons → Get Add-ons**, enter `1458682785`, click **OK** and restart Anki.

Open **Settings → General → Theme** to switch designs, even in the middle of a review.

- **Swiss** is the default. Choose an accent color and use illustrated deck icons to spot your subjects.
- **Still** uses a monochrome palette and a simpler layout.
- **Native** keeps Anki’s familiar deck list and reviewer.

All three support light, dark and system modes. Adjust **Interface size** to scale the text and controls together.

## Find your next deck

Pin up to four decks from the **···** menu or reopen one from **Recent**. Press **Ctrl+D** (**⌘D** also works on macOS) to search by deck name or parent deck. Type `astro` to see Astronomy and its subdecks. Use **↑** and **↓** to select a result and press **Enter** to open it. Press **Esc** to return to the card you were studying.

![Swiss with an orange accent showing Astronomy and its subdecks after typing “astro”](Assets/finder.png)

## Look things up beside a card

Right-click a term to look it up, or right-click with nothing selected to use the whole question. The result opens in a resizable panel beside your card.

![Still in dark mode with a revealed astronomy card, a study cat and the search and AI menu](Assets/review.png)

| Default shortcut | macOS | Windows / Linux |
| --- | --- | --- |
| Search the web | ⌘ Shift G | Ctrl Shift G |
| Ask ChatGPT | ⌘ Shift L | Ctrl Shift L |

Choose a search engine and enable assistants individually in **Settings → Study**. In **Settings → Shortcuts**, assign keys to decks, review actions and assistants.

Web searches use the selection or question. AI drafts include the question. To include the answer, reveal it first and then ask. **Providers can receive drafts and images before you press Send.** [How lookup works](docs/guide.md#web-and-ai-lookup)

## Study by voice

In **Settings → Voice → Models**, choose a transcriber and a controller, then enable voice control. Press **⌘ Shift J** on macOS or **Ctrl Shift J** on Windows and Linux to open the panel.

![The purple Swiss voice panel confirms “Show answer” alongside examples for finding a deck and rating a card](Assets/voice.png)

Say “Show answer”, then rate the card with “Again”, “Hard”, “Good” or “Easy”. If you change your mind, say “Undo my last answer”. [Voice setup and commands](docs/guide.md#voice-control)

## Find and fix cards

In [Browse](docs/guide.md#browse), filter by deck, tag or card state and edit the selected note beside the results. **Card checks** can flag possible duplicates, missing media and unmatched math delimiters. **Toughest cards** helps you find prompts you repeatedly rate Again.

![Swiss in light mode showing card checks, the card list and an astronomy note open for editing](Assets/browse.png)

## Plan your study time

In [Statistics](docs/guide.md#statistics), choose a deck and date range to compare recall, study time and answer ratings. Switch the **21-day forecast** from reviews to minutes to see how much time to set aside tomorrow.

![Swiss in dark mode showing review activity, recall, study time, study habits and answer ratings](Assets/stats.png)

## Optional tools

- **Study pets** bring a pixel-art cat, dog or bird to your sessions. Choose where it appears and whether it makes sounds in **Settings → Study**.
- **[Local MCP server](docs/guide.md#mcp)** lets a compatible AI client work with your collection. It starts disabled. Choose which tools can read or edit data for each profile.

## License

BetterAnki is licensed under the [GNU General Public License version 3](LICENSE) (GPL-3.0-only).
