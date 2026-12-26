# BetterAnki

A new interface for Anki Desktop that keeps your collection, scheduling and sync in Anki.

[Install from AnkiWeb](https://ankiweb.net/shared/info/1458682785) · [User guide](docs/guide.md) · [Development](docs/guide.md#development)

![BetterAnki on Anki Desktop. Three diagonal slices show Swiss, Still and Native from left to right, all in dark mode.](docs/images/themes.png)

## Install

In **Anki Desktop 26.05 or later** (Qt 6), open **Tools → Add-ons → Get Add-ons**, paste `1458682785`, click **OK** and restart Anki.

## Study your way

- **Study pets** bring a pixel-art cat, dog or bird to your reviews. Choose where your pet appears in **Settings → Study**.
- **[Local MCP server](docs/guide.md#mcp)** connects your AI client to Anki. It starts disabled, and you choose which tools can read or edit your collection.
- **[AI and web lookup](#look-things-up-beside-a-card)** lets you search or ask about a card without leaving your review.
- **[Voice control](docs/guide.md#voice-control)** lets you find decks, reveal answers and say your own ratings. Choose local or hosted models in **Settings → Voice**.
- **[Detailed statistics](docs/guide.md#statistics)** show retention, hourly performance and a 21-day forecast of reviews and study time.
- **Pinned and recent decks** keep your next session close. Pin up to four decks from the **···** menu, or pick up where you left off in **Recent**.
- **Custom shortcuts** let you assign keys to individual decks, review actions, web search and each AI assistant in **Settings → Shortcuts**.

In **[Browse](docs/guide.md#browse)**, you can edit notes beside the card list, find duplicates and revisit difficult cards.

## Look things up beside a card

Right-click selected text or right-click anywhere on the card without a selection to look up the whole question in a resizable side panel.

| Action | macOS | Windows / Linux |
| --- | --- | --- |
| Search the web | ⌘ Shift G | Ctrl Shift G |
| Ask ChatGPT | ⌘ Shift L | Ctrl Shift L |

Choose from seven search engines and enable ChatGPT, Claude, Gemini, Grok, DeepSeek, Copilot, Muse or Qwen individually in **Settings → Study**. When both shortcuts match, selected text takes priority.

Search uses the selection or question. AI drafts include the question and add the answer only after you reveal it. Providers can receive drafts and images before you press **Send**.

[See the side panel in the web demo screenshot](docs/images/review.png) · [Read the full guide](docs/guide.md)

## License

BetterAnki is licensed under the [GNU General Public License version 3](LICENSE) (GPL-3.0-only).
