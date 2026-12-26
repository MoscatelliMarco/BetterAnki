# BetterAnki guide

[Back to the README](../README.md)

[Install](#install) · [Review](#review) · [Browse](#browse) · [Statistics](#statistics) · [MCP](#mcp) · [Development](#development)

## Install

For the AnkiWeb release, follow the [installation steps](../README.md#install). To build from source, follow the steps below.

Requires **Anki Desktop 26.05 or later** (Qt 6).

1. Run `python3 build.py` from the repository root.
2. In Anki, choose **Tools → Add-ons → Install from file** and open `dist/BetterAnki.ankiaddon`.
3. Restart Anki and open **Anki → Settings** in the upper-left corner.

In **Settings → General → Theme**, choose **Swiss** (the original design and default) or **Still** (a minimalist design). Under **Color mode**, choose **Light**, **Dark** or **System** to follow your desktop. Switching themes keeps your study settings and the current card. Still uses a fixed monochrome palette. Swiss remembers your accent when you switch themes. With Swiss selected, under **Main color**, choose **Orange** (default), **Blue**, **Green**, **Yellow**, or **Purple**. Your choice applies to both modes and is saved with the add-on settings. You can also change the language and app icon here.

Click a deck in All decks or Recent to see its overview, including subdecks. Press **Space** or **Enter**, or click **Study now**, to begin. The total includes cards scheduled for later. If Anki has no cards ready in that deck, the finished page offers **Custom Study** for extra practice.

Turn off **Show deck overview before studying** in Settings to start immediately. The dashboard’s **Study now** button starts the first available deck directly.

In **Settings → Study**, enable **Show pinned decks** and choose **Pin** from a deck’s ··· menu. Up to four pinned decks appear above Recent. Unpin a deck there or in Settings.

In **Settings → Study → Study pet**, choose a pixel-art cat, dog or bird. Select **Small** (58 px), **Regular** (80 px) or **Big** (106 px) and choose **All pages**, **Study page** or **Non-study pages**. You can change these settings without leaving a card. If the navigation bar is hidden, use the gear beside the deck name.

- A cat or dog randomly enters from the left (40%), from the right (40%), or by digging up (20%).
- A pet set to appear on the dashboard enters 0.5–3 seconds after startup.
- Move the pointer back and forth over your pet to pet it. Right-click or double-click to choose **S**, **M** or **L**. **Remove** plays the exit animation and turns off **Study pet**. Turn it back on below **Pass or fail** to restore your pet and its preferences.
- Drag and release to drop your pet, or flick to throw it. Pets can perch on **Study now**, **Show answer** and the rating buttons. When a control or the browser pushes them aside, stars circle their heads.
- Double-clicking a resting bird also sends it flying. It looks for a clear path around visible text and images at takeoff. Revealing an answer during flight lets the bird finish its route.
- The cat and dog sometimes groom themselves or dig. All three pets occasionally leave the screen and wait 2–5 seconds before returning. When you switch pets, the new pet enters while the old one leaves. Select a departing pet again to keep it.

Pets react to ratings at most once every 32 seconds. Longer runs of **Good** or **Easy**, or of **Hard** or **Again**, unlock stronger reactions. **Let my pet talk** enables short messages in your interface language after at least five ratings, with at least 45 seconds between messages. Each message appears with a matching gesture once the pet finishes its current activity. If the pet stays busy for seven seconds, it skips that response. With reduced motion enabled, messages appear without animation.

**Pet sound effects** is off by default. Turn it on for short sounds when you pet or pick up your companion, when it bumps into a control, digs or lands, and when it reacts to a rating. Sounds and messages have separate switches.

In the desktop reviewer, right-click a selection to copy, search or ask an LLM. Right-click without a selection to use the whole card. Drag the divider to resize the browser. Below 820 px it covers the reviewer. Click **×** to return.

**Settings → Study** lets you disable either feature, switch from Google to Bing, DuckDuckGo, Ecosia, Yandex, Brave Search or Qwant, and enable assistants individually. ChatGPT is enabled by default. When enabled assistants share a shortcut, priority goes to ChatGPT, Claude, Gemini, Grok, DeepSeek, Copilot, Muse, then Qwen. Shortcuts lists any cleared bindings the next time you open it.

Use **⌘⇧G** for web search and **⌘⇧L** for ChatGPT (Ctrl+Shift on Windows and Linux). In **Settings → Shortcuts**, configure selected text and whole card separately for search and each enabled provider. When both shortcuts match, selected text wins.

Web searches send the selection or just the question. Ask an LLM includes the question and focuses on any selection. To include the answer and its images, reveal it and ask again. Revealing alone leaves the original draft alone. You can change assistants with another right-click.

**Card images.** BetterAnki marks each position with `[attach image 1]`, `[attach image 2]` and so on. The numbers follow the upload order. A repeated image keeps its number and is attached once. BetterAnki handles up to eight local PNG, JPEG or WebP files totaling 8 MiB. Missing, unsupported and over-limit images appear as `[image unavailable]`.

**Check the chat before sending.** A numbered button above the chat copies that image so you can paste it if the attachment is missing. Sign in if the provider requires it. These buttons show the images from the card, not a delivery receipt. Providers can receive drafts and upload attachments before you press Send.

<details>
<summary>How BetterAnki attaches images by provider</summary>

The links describe provider capabilities. The upload methods and numbered references are BetterAnki’s own implementation. Chat layouts, account access and model capabilities affect what reaches the assistant.

| Provider | First method BetterAnki tries |
| --- | --- |
| [ChatGPT](https://help.openai.com/en/articles/8400551-chatgpt-image-inputs-faq) | The mobile composer’s photo control when present, otherwise clipboard paste |
| [Claude](https://support.claude.com/en/articles/8241126-upload-files-to-claude) | Clipboard paste into the editor |
| [Gemini](https://support.google.com/gemini/answer/14903178?hl=en) | An image picker that accepts the whole batch |
| [Grok](https://grok.com/help/files-and-data/how-do-i-upload-files-to-grok) | The chat’s file uploader |
| [DeepSeek](https://api-docs.deepseek.com/updates/) | The file uploader. File parsing can extract text, so check that the model can interpret diagrams. |
| [Copilot](https://support.microsoft.com/en-us/microsoft-copilot/using-image-generation-in-microsoft-copilot) | An image-compatible file picker |
| [Muse](https://www.meta.com/help/superintelligence/1331373868832401/) | An image-compatible file picker when present |
| [Qwen](https://qwen.ai/blog?id=qwen-vlo) | The Qwen Chat upload control when it accepts the batch |

If a compatible picker is unavailable, BetterAnki tries pasting the files. If the editor leaves a paste unhandled, BetterAnki can use a compatible picker.

</details>

In the ChatGPT composer, press **Enter** to send or **Shift+Enter** for a new line. Other sites keep their own keyboard shortcuts.

Click the address bar or press **⌘L** on macOS (**Ctrl+L** on Windows and Linux) to edit a URL or search, then press Enter. Right-click it for **Insert draft** after signing in or **Copy prompt** if the editor blocks insertion. Browser storage is kept per Anki profile. If a provider rejects embedded sign-in, **Open in default browser** opens your system browser, which uses its own sessions.

**Settings → Shortcuts** accepts two bindings per action. Select a slot and press a key combination, Backspace to clear, or Esc to cancel. Choose a deck to bind a shortcut that starts it directly. Use **Tab+Enter** to study from All decks, **⌘S** to sync and **⌘[** to go back. Windows and Linux use Ctrl in place of ⌘.

Press **Ctrl+D** to find a deck in Swiss, Still or Native. On macOS, **⌘D** also works. BetterAnki keeps your custom shortcuts. The finder opens over your current page. Its search field uses your system’s editing shortcuts. On macOS, Control+A/C/V/X/Z/Y also select all, copy, paste, cut, undo and redo, respectively. Type a deck name or words from its parent path, then click a result or use ↑ and ↓ and press Enter. Esc closes the finder and keeps your place, including during review. If **Show deck overview before studying** is off, choosing a deck starts study immediately.

During review, Space or Enter reveals the answer. Keys 1–4 rate it from Again to Easy, and Space also rates it Good.

**Settings → Study → Pass or fail** is off by default. Turn it on to hide Hard and Easy. Fail uses Again (1) and Pass uses Good (3 or Space). Both keep their original intervals and any custom shortcuts.

The overview groups relearning cards with Learning. Retention covers all recorded answers with a previous interval of at least one day. Toughest cards uses the same ranking as Browse. Finished today counts distinct cards studied today whose next step falls on a later study day.

Turn on **Show XP and daily challenges** in Settings to see your rank and today’s challenge on Decks and Statistics. Click your rank for lifetime XP by source. Click the daily challenge to browse today’s and past results, including missed days, back to your first recorded study day. Scrolling loads 14 days at a time. A new card earns 3 XP on its first learning answer. Scheduled reviews earn 2 XP, and further learning and relearning steps earn 1 XP each. Every rating counts equally. Scout starts at level 0. Levels 1, 2 and 3 require 100, 400 and 900 XP. Browse all 25 ranks in the XP breakdown. Your portrait and title change every five levels through level 120.

The study date alone determines the challenge, even when your deck has too few cards to finish it. Each 16-day cycle includes four targets each for new cards (10–25), scheduled reviews (20–90), learning or relearning steps (15–30), and study time (20–60 minutes). Completing a target earns 20, 35, 50 or 65 XP for new cards; 20, 45, 75 or 120 XP for reviews; 30, 45, 60 or 75 XP for learning or relearning steps; and 40, 65, 105 or 150 XP for study time. Study time counts up to 60 seconds per answer. BetterAnki recalculates past bonuses from Anki’s review history using the current rules and the collection’s study-day rollover.

**Show fun facts** is off by default. Turn it on in Settings to see a short story below Recent on the Decks page. The refresh button draws from 26 stories across science, mathematics, history, and culture. Matching uses TF-IDF on note fields locally, with reverse cards counted once. Each profile saves up to 50 recent selections so refreshes can avoid repeats across restarts and language changes. Every story is available in all eight interface languages.

## Review

Hover over **Show answer** or the space above it to see the remaining counts. The current category is underlined. In Settings, **Show remaining cards** also offers **Never** and **Always**.

![Web demo showing a revealed card alongside the AI prompt preview](images/review.png)

## Browse

Search by text or tag, filter by deck or card state, and edit a note alongside the results.

Under **Card checks**, select one or more options to see cards matching any selected check. Drag either divider to resize the panes.

**Toughest cards** ranks cards across all decks by the proportion of Again ratings in their last 20 scheduled reviews, using the available history for cards with fewer reviews. The top 5% are shown, rounded up, excluding cards with no lapses. Ties favor more reviews, then lower card IDs.

**Possible duplicates** compares the question and answer of cards from different notes in the same direction. The numbers on each side must match in order. Each side must independently meet a normalized Levenshtein similarity threshold that decreases from 98% to 94% over the first 120 characters. Deck, state and search filters narrow the resulting card list.

**Inconsistencies** checks note fields for missing local files referenced by Anki media markup and mismatched math delimiters, braces or environments. It recognizes MathJax delimiters, double dollars and Anki’s bracketed LaTeX tags. This is a structural check. It does not compile TeX or fetch remote media.

![The browser with a Music Theory note open for editing beside the card list](images/browse.png)

## Statistics

Pick a deck and time period to see daily activity, recall, study time, and how often you chose each rating.

On Decks, a deck overview or Stats, use the right arrow under **Review activity** to see tomorrow and later study days. Hover over a day to see the number due and the estimated time. You can page through gaps until you reach the last scheduled review. The calendar counts each active card on its current due date, including learning and relearning steps. It excludes new, suspended and buried cards. Time estimates use the same recent-history weighting and fallbacks as Forecast, pooling successful and failed reviews because the next rating is unknown.

**Hourly breakdown** and **Retention** follow the selected dates and deck. Retention uses previous intervals of at least one day and treats 21 days or more as mature. **Card counts** includes suspended and buried cards as separate categories. **Card difficulty** shows the full distribution and median for cards with a recorded FSRS difficulty.

**Forecast** shows the rest of today and the next 20 study days. Switch between Reviews and Time. The four segments show remembered, forgotten, new and relearning answers. New combines first encounters with practice after multiplying each predicted count by its own expected answer duration.

The model uses up to 84 completed days plus today in the selected deck and its subdecks. Recent answers have a 28-day half-life. New-card volume weights the matching weekday three times as heavily and accounts for daily limits and remaining stock. Recall uses both elapsed time and the previous scheduled interval. Learning steps and newly scheduled reviews follow the user's recorded outcomes. Time uses the mean recorded answer duration for each category, falling back to the selected scope’s mean, or ten seconds without any timed answers. These are workload estimates and assume due reviews are attempted on schedule.

![A year of activity in dark mode with a daily heatmap, recall, and answer ratings](images/stats.png)

*All screenshots use fictional decks, cards, and study history.*

## MCP

The local MCP server is off by default. It runs inside Anki over Streamable HTTP and needs no separate Python installation. Each Anki profile has its own switch, access token, tool permissions and call counts.

1. Open **Settings → MCP server → Tool permissions** and choose what your AI client can access.
2. Enable **MCP server** and click **Copy setup prompt**. Paste it into a local AI client that supports Streamable HTTP and bearer authentication. If you previously used the stdio integration, replace that entry with the new one.
3. Keep that Anki profile open. The server starts automatically when you reopen the enabled profile. Refresh the client's tool list after changing permissions. BetterAnki blocks disabled tools immediately, even if the client still lists them.

For manual setup, use the URL shown in Settings (by default `http://127.0.0.1:28761/mcp`). Configure `Authorization: Bearer <token>` using the token in the profile's `.betteranki-mcp-token` file. The setup prompt includes the path to this file and keeps the token out of chat. If the port is occupied, BetterAnki saves a new port. Copy the updated prompt to reconnect.

| Access | Tools | Default selection |
| --- | --- | --- |
| Read | `list_decks`, `list_note_types`, `search_cards`, `get_card`, `get_current_card`, `get_review_history`, `get_review_schedule`, `get_daily_limits` | Selected for new configurations |
| Write | `add_note`, `update_note`, `delete_note`, `add_deck`, `rename_deck`, `delete_deck`, `update_daily_limits` | Off |

`get_current_card` returns the active card ID, deck ID, side and question. It includes the answer after you reveal it and returns `null` outside review. The separate `get_card` permission grants access to all fields on any card.

Write tools accept plain text. An update replaces only the specified fields and affects every card generated from that note. It requires the revision returned by `get_card`. You can undo changes in Anki.

`delete_note` takes the `note_id` returned by `get_card` and removes all cards generated by that note. `delete_deck` uses Anki's native deletion behavior for the selected deck and its subdecks.

`get_daily_limits` returns the preset limits, deck overrides, active overrides for today, and both collection-wide switches. With `update_daily_limits`, choose `preset`, `deck`, or `today` to change the new-card or review limit. Use `null` to clear a deck or today override. A preset edit applies to all decks using that preset. You can update either global switch by itself.

While MCP is enabled, **Stats → MCP tool calls** displays all-time totals for this local profile across all decks. Counts include calls that reach a tool and return an error. Rejected requests and tool discovery are excluded. BetterAnki stores only the count per tool for this chart. Turning off MCP hides the chart and preserves the counts.

Programs with access to the profile token can use the enabled tools. Turn off the server or close the profile to stop access. Your AI client can send tool results to its model provider.

## Development

Use a Python environment with Anki and aqt installed. Build the archive before running the tests.

```sh
python3 tests/test_collection.py
python3 tests/desktop.py
python3 tests/local_sync.py
```

On macOS, check the package against the installed Anki release as well. A separate Python environment can still contain modules removed from the desktop app. For Anki builds with bundled Python, run the following from the repository root.

```sh
contents=/Applications/Anki.app/Contents
PYTHONPATH="$contents/Resources/app_packages" \
  "$contents/Frameworks/Python.framework/Versions/Current/bin/python3" tests/local_sync.py
```

This runs the desktop tests with a temporary profile and a disposable local sync server.

To check the reviewer on macOS, run the following command with the same `contents` path. It opens a temporary Anki window, clicks the study controls, checks the cat and footer pixels, and samples the transition back to Decks.

```sh
BA_TEST_NATIVE=1 BA_TEST_STUDY_CLICK=1 PYTHONPATH="$contents/Resources/app_packages" \
  "$contents/Frameworks/Python.framework/Versions/Current/bin/python3" tests/desktop.py
```

Replace `BA_TEST_STUDY_CLICK=1` with `BA_TEST_STUDY_SPEED=1` to time five openings each of a due and a finished deck. The test measures from the mouse click to Qt switching to the prepared native page. It excludes the display compositor. It also checks the prepared documents, completion screen, walking motion and the trajectory of a cat thrown in both directions.

BetterAnki prepares an empty reviewer only when no other add-ons or custom reviewer scripts are active. With a pet on all pages it also prepares the empty answer bar. Anki selects the card, starts the timer and supplies the controls on demand. A change to either generated document forces a regular load of that document. Completion screens with scheduling details, deck descriptions or filtered deck actions use Anki's full page.

For focused offscreen runs, set one of `BA_TEST_THEMES=1`, `BA_TEST_STUDY_KEYS=1`, `BA_TEST_FINISHED_BACK=1`, `BA_TEST_FINDER=1`, `BA_TEST_NATIVE_FINDER=1`, `BA_TEST_MOTION=1` or `BA_TEST_PETS=1` when running `tests/desktop.py`. Set `BETTERANKI_SHOTS` to an existing directory to save screenshots.
