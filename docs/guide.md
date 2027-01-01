# BetterAnki guide

[Back to the README](../README.md)

[Install](#install) · [Review](#review) · [Browse](#browse) · [Statistics](#statistics) · [MCP](#mcp) · [Development](#development)

## Install

For the AnkiWeb release, follow the [installation steps](../README.md#install). To build from source, follow the steps below.

Requires **Anki Desktop 26.05 or later** (Qt 6).

1. Run `python3 build.py` from the repository root.
2. In Anki, choose **Tools → Add-ons → Install from file** and open `dist/BetterAnki.ankiaddon`.
3. Restart Anki and open **Anki → Settings** in the upper-left corner.

In **Settings → General → Theme**, choose **Swiss** (the default), **Still** (a minimalist design) or **Native** (Anki’s own design). Under **Color mode**, choose **Light**, **Dark** or **System** to follow your desktop. Switching themes keeps your study settings and the current card. Still uses a fixed monochrome palette. Swiss remembers your accent when you switch themes. With Swiss selected, under **Main color**, choose **Orange** (default), **Blue**, **Green**, **Yellow**, or **Purple**. Your choice applies to both modes and is saved with the add-on settings. You can also change the language and app icon here.

**Settings → General → Interface size** adjusts text and controls together. Choose **XS (80%)**, **S (90%)**, **Default (100%)**, **L (110%)** or **XL (120%)**. Default preserves your existing Anki and display scaling. The change takes effect immediately across themes, including review cards, dialogs, notifications and the voice panel. Pets keep the size selected under **Study**.

Press **⌘+** or **⌘=** to increase the size and **⌘−** to decrease it. On Windows and Linux use **Ctrl** in place of **⌘**. A message shows the selected size and percentage. You can reassign these keys under **Settings → Shortcuts**.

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

## Web and AI lookup

In the desktop reviewer, right-click a selection to copy, search or ask an LLM. Right-click without a selection to use the whole card. Drag the divider to resize the browser. Below 820 px at the default size it covers the reviewer. This threshold follows the interface size. Click **×** to return.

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

## Shortcuts

**Settings → Shortcuts** accepts two bindings per action. Select a slot and press a key combination, Backspace to clear, or Esc to cancel. Choose a deck to bind a shortcut that starts it directly. Use **Tab+Enter** to study from All decks, **⌘S** to sync and **⌘[** to go back. Windows and Linux use Ctrl in place of ⌘.

Press **Ctrl+D** to find a deck in Swiss, Still or Native. On macOS, **⌘D** also works. BetterAnki keeps your custom shortcuts. The finder opens over your current page. Its search field uses your system’s editing shortcuts. On macOS, Control+A/C/V/X/Z/Y also select all, copy, paste, cut, undo and redo, respectively. Type a deck name or words from its parent path, then click a result or use ↑ and ↓ and press Enter. Esc closes the finder and keeps your place, including during review. If **Show deck overview before studying** is off, choosing a deck starts study immediately.

![The Swiss deck finder showing Astronomy and its subdecks](../Assets/finder.png)

During review, Space or Enter reveals the answer. Keys 1–4 rate it from Again to Easy, and Space also rates it Good.

**Settings → Study → Pass or fail** is off by default. Turn it on to hide Hard and Easy. Fail uses Again (1) and Pass uses Good (3 or Space). Both keep their original intervals and any custom shortcuts.

The overview groups relearning cards with Learning. Retention covers all recorded answers with a previous interval of at least one day. Toughest cards uses the same ranking as Browse. Finished today counts distinct cards studied today whose next step falls on a later study day.

Turn on **Show XP and daily challenges** in Settings to see your rank and today’s challenge on Decks and Statistics. Click your rank for lifetime XP by source. Click the daily challenge to browse today’s and past results, including missed days, back to your first recorded study day. Scrolling loads 14 days at a time. A new card earns 3 XP on its first learning answer. Scheduled reviews earn 2 XP, and further learning and relearning steps earn 1 XP each. Every rating counts equally. Scout starts at level 0. Levels 1, 2 and 3 require 100, 400 and 900 XP. Browse all 25 ranks in the XP breakdown. Your portrait and title change every five levels through level 120.

The study date alone determines the challenge, even when your deck has too few cards to finish it. Each 16-day cycle includes four targets each for new cards (10–25), scheduled reviews (20–90), learning or relearning steps (15–30), and study time (20–60 minutes). Completing a target earns 20, 35, 50 or 65 XP for new cards; 20, 45, 75 or 120 XP for reviews; 30, 45, 60 or 75 XP for learning or relearning steps; and 40, 65, 105 or 150 XP for study time. Study time counts up to 60 seconds per answer. BetterAnki recalculates past bonuses from Anki’s review history using the current rules and the collection’s study-day rollover.

**Show fun facts** is off by default. Turn it on in Settings to see a short story below Recent on the Decks page. The refresh button draws from 26 stories across science, mathematics, history, and culture. Matching uses TF-IDF on note fields locally, with reverse cards counted once. Each profile saves up to 50 recent selections so refreshes can avoid repeats across restarts and language changes. Every story is available in all eight interface languages.

## Review

Hover over **Show answer** or the space above it to see the remaining counts. The current category is underlined. In Settings, **Show remaining cards** also offers **Never** and **Always**.

![Still showing the desktop lookup menu beside a revealed astronomy card](../Assets/review.png)

## Voice control

![Voice commands for finding a deck, showing the answer and rating a card, with the Swiss voice panel](../Assets/voice.png)

Open **Settings → Voice → Models**. Select one controller and one transcriber. Switch on **Voice control** and grant Anki microphone access when prompted. Whisper and online transcribers are available across platforms. Apple Speech requires macOS 26 or newer. Parakeet Ultra, Cohere Transcribe 2 and Cohere Transcribe 2 Nano run locally on Apple silicon with macOS 15 or newer in packages that include the FluidAudio worker.

**Speech language** controls quick commands independently of the app language. Leave it blank or enter `Auto` to accept all supported commands. Enter a language code or locale to restrict shortcuts to that language. For example, `en`, `en-US`, `en-GB`, `en-AU` and `en-NZ` all accept “Good” and ignore “Bene”. The eight full command sets are English, Italian, Spanish, French, Portuguese, German, Hungarian and Polish. The assistant can still interpret other free-form requests in languages supported by your models.

Choose **Download** for each local model you want. You can download several at once and close Settings while they run. The first controller or Whisper download also sets up a shared runtime. Choose **Stop** on a model to cancel its download and delete its partial files. Other downloads continue and shared runtimes stay installed. Once verification finishes, choose **Use model**.

Expand the two-letter language badges for more languages. The controller badges highlight supported languages, with English recommended for BotPsy. Model sizes exclude runtime files, working memory and optional Apple speech assets. Retrying an interrupted model download resumes it when the server supports ranges. Local controllers run through a private llama.cpp process. Whisper uses a separate Python environment managed by uv. On Apple silicon with macOS 15 or newer, Parakeet Ultra and Cohere Transcribe 2 / 2 Nano run locally through FluidAudio. You need internet access during setup.

For a hosted controller or transcriber, save the provider key. BetterAnki loads the model list automatically. Open the picker and type to filter models, or use the refresh button to reload the list. Pick a controller with tool calling. Saved keys stay masked and locked until you select **Edit**. Press Esc to cancel an edit. Ollama expects an API address ending in `/api`. Custom endpoints use OpenAI-compatible requests. BetterAnki remembers each provider's model and credentials separately. Changing a custom endpoint clears its saved credentials.

The controller interprets commands. Choose OpenAI, Claude, Gemini, Kimi, DeepSeek, OpenRouter, Ollama or a custom endpoint as alternatives to the four downloads. For cloud transcription, choose OpenAI, Deepgram, Google Cloud or a custom endpoint. The **Default Ask AI** website is independent of both choices.

**Thinking budget** appears below the controller models. Choose a token limit, effort level or on/off setting depending on the selected model. BetterAnki remembers the choice for each model and provider. Choose **Model default** to let the provider decide. Local BotPsy and Qwen start with thinking off. The menu stays disabled when BetterAnki cannot identify a supported control.

| Action | Windows and Linux | macOS |
| --- | --- | --- |
| Open or close voice control | Ctrl+Shift+J | ⌘⇧J |
| Toggle wake detection | Ctrl+Alt+J | ⌘⌥J |

Edit either binding under **Voice → Behavior** or **Shortcuts**. Wake detection runs only with a local transcriber selected. When the panel is closed and wake detection is inactive, BetterAnki releases the microphone. Set an idle timeout or say “Close voice assistant” to end a session.

**Voice → Behavior → Listen only when Anki is visible** is on by default. When you hide, minimize or fully cover the voice panel’s window, or switch to another workspace, BetterAnki releases the microphone and cancels unfinished speech requests. Listening resumes when the window is visible again. A partially visible window counts, even on a second monitor. The same setting applies to wake detection while the panel is closed.

On Linux, detection depends on the desktop and display backend. If the desktop does not report that a window is covered or on another workspace, the microphone can stay active. To stop listening manually, close the voice panel and turn off the wake phrase.

The same voice panel follows you across Decks, Add, Browse, Stats, Settings, deck overview and review, including separate Native windows. Apple Speech and local models show partial text as you speak. Cloud transcription shows “Transcribing…” until the service returns the final text. If a command requires an active card, the panel explains why it cannot run outside review.

The panel opens at the bottom left at 364 px wide at the default interface size. Drag it to move it or drag either side to adjust its width. Assistant replies, tool results and errors appear as text only. Click **Stop** or start a new command to cancel a response in progress.

In review, BetterAnki sends a short command (up to half a second) for transcription after 0.5 seconds of silence. Longer requests get 1.1 seconds to allow for pauses. BetterAnki uses the default microphone. It checks for steady background noise over 400 milliseconds and filters low-frequency rumble when it detects that noise. It ignores standalone microphone transcripts such as “Thank you” and “Thanks for watching” unless prompted for a text selection. If capture fails to start or stalls for three seconds, packaged macOS builds try a second microphone backend once. If capture still fails, check your system input device and reopen voice control.

- Say “Make the text bigger”, “Decrease the text size”, “Set the interface size to XL”, “Set text size to 90 percent” or “Reset the font size”. The `set_size` permission under **Voice → Tools** starts enabled and works independently of the general settings tool.
- Say “Find my biology deck” or describe what you want to study. The controller suggests up to five relevant matches above **Show tool calls**. Say or click **None of those** to dismiss them. Say “None of those, try searching for genetics” to replace them or “None of those, try something else” to look for related alternatives. Say “More” for the next matches from the same search. Say a number or a unique deck name, or click a row. For one match, say or click **Yes** to study or **No** to dismiss it and try another search. Voice selections skip the deck overview. Reply immediately with **Yes** for one match or a listed number for multiple matches to start studying without calling the controller. On a deck overview, say “Start studying” to study the displayed deck.
- Say “Show” or “Show answer”. “Show answered” also works. Once the answer appears, say “Again”, “Hard”, “Good” or “Easy”. If a single word is hard to hear, try “Rate this card good” or “Score it easy”. Pass/Fail mode accepts “Pass” and “Fail”. Say “Undo my last answer” or “Go back to the previous flashcard” to restore the previous question if that review is still the latest undoable operation.
- Say “Undo” to reverse the latest rating, side browser opening, close or search. Undoing a search restores the previous page and scroll position, or closes the browser if the search opened it. Reopening the browser brings back the page you closed. BetterAnki keeps up to 32 browser actions in memory until you leave review.
- “Replay audio”, “Pause audio” and “Resume audio” control Anki’s card player. During playback, BetterAnki listens for “Pause audio” and ignores other commands to keep recorded speech from triggering card changes. Use headphones to keep the microphone from picking up the recording.
- “What’s the current flag?” displays the color. Say “Flag this card blue” or “Remove the flag” to change it. You can also say “If it’s blue, change it to red” or “Bury this card if it has no flag”.
- “Bury this card” hides it until the next study day. “Mark this card” and “Unmark this card” change Anki’s **marked** tag on the note, which affects every card made from that note.
- “How am I doing?” reports today's activity. Ask “How many reviews did I do yesterday?”, “What was my recall on December 4, 2025?” or “Compare my answer ratings over the previous three weeks.” Stats use Anki's study-day rollover across all decks. Last week means the previous Monday through Sunday. The last seven days include today.
- Ask about the hourly breakdown, retention, current card counts, FSRS difficulty or all-time MCP tool counts. “What’s my reviews forecast?” estimates remaining answers today and the next 20 days, including repeats. “How many reviews are scheduled tomorrow?” counts cards already scheduled.
- During review, “Scroll up” and “Scroll down” move the card by 30% of the visible height. Say “Open browser”, then “Scroll browser up” or “Scroll browser down” to move the side browser by the same fraction. Say “Close browser”, “Close side panel” or “Close panel” to dismiss it and keep voice mode active. These shortcuts work in all eight command languages.
- In English, “Scroll above” and “Scroll below” also work, as do “Scroll browser above” and “Scroll browser below”. For requests like “more down”, “a little further up” or “all the way to the bottom”, the language model chooses the scroll distance.
- “Search” uses your Study search engine with the selected text or just the question. “Search selected text” prompts for a phrase if nothing is highlighted.
- “Ask AI” drafts a message on the default enabled chat site. “Ask Claude” overrides it once. The draft includes the question before reveal and both sides afterward. You can explicitly request either side or both. Asking about a hidden answer leaves grading locked. A website requiring login needs manual sign-in.

Manage each permission in **Tools**. The broader `update_settings` tool for General, Study and MCP controls starts disabled. Disabling `set_size` also blocks size changes through `update_settings`. Shortcuts stay under manual control. Open **Show tool calls** to inspect results or undo an eligible rating or browser action. Individual entries stay in the list.

### Privacy and storage

Voice settings, downloaded models and history live in `.betteranki-voice` inside the current Anki profile. Saved API keys are stored in the local settings file in plain text. Protect profile access and backups. History contains transcripts, responses, processing durations and tool results. Delete a conversation or clear the history while the assistant is closed.

A cloud transcriber receives microphone recordings only during an open session, including any card audio the microphone picks up while listening for a pause command. Local recognition stays on the device. By default, commands such as “Good”, “Show answer” and “Open browser” run without calling the controller. Turn off **Voice → Behavior → Run direct commands instantly** to send them to the controller first. Session controls and deck picker replies stay local after transcription. Other requests send the utterance and relevant state, including candidate deck names for deck searches, visible choices and settings when permitted, to the selected controller. Lookups send card text to the selected search or chat site. No microphone audio is attached to lookups. Stats questions can send the requested aggregate figures to the selected controller. Disable **Voice → Tools → stats** to prevent those queries. For follow-ups, the controller receives up to four previous exchanges from the open voice session, limited to 240 characters per user message and 420 per reply. It also receives the status of up to 12 recent permitted tool calls. Closing the panel clears this context. Saved conversation history is never loaded into a new session.

## Browse

Search by text or tag, filter by deck or card state, and edit a note alongside the results.

Under **Card checks**, select one or more options to see cards matching any selected check. Drag either divider to resize the panes.

**Toughest cards** ranks cards across all decks by the proportion of Again ratings in their last 20 scheduled reviews, using the available history for cards with fewer reviews. The top 5% are shown, rounded up, excluding cards with no lapses. Ties favor more reviews, then lower card IDs.

**Possible duplicates** compares the question and answer of cards from different notes in the same direction. The numbers on each side must match in order. Each side must independently meet a normalized Levenshtein similarity threshold that decreases from 98% to 94% over the first 120 characters. Deck, state and search filters narrow the resulting card list.

**Inconsistencies** checks note fields for missing local files referenced by Anki media markup and mismatched math delimiters, braces or environments. It recognizes MathJax delimiters, double dollars and Anki’s bracketed LaTeX tags. This is a structural check. It does not compile TeX or fetch remote media.

![Swiss showing card checks and an astronomy note open for editing beside the card list](../Assets/browse.png)

## Statistics

Pick a deck and time period to see daily activity, recall, study time, and how often you chose each rating.

On Decks, a deck overview or Stats, use the right arrow under **Review activity** to see tomorrow and later study days. Hover over a day to see the number due and the estimated time. You can page through gaps until you reach the last scheduled review. The calendar counts each active card on its current due date, including learning and relearning steps. It excludes new, suspended and buried cards. Time estimates use the same recent-history weighting and fallbacks as Forecast, pooling successful and failed reviews because the next rating is unknown.

**Hourly breakdown** and **Retention** follow the selected dates and deck. Retention uses previous intervals of at least one day and treats 21 days or more as mature. **Card counts** includes suspended and buried cards as separate categories. **Card difficulty** shows the full distribution and median for cards with a recorded FSRS difficulty.

**Forecast** shows the rest of today and the next 20 study days. Switch between Reviews and Time. The four segments show remembered, forgotten, new and relearning answers. New combines first encounters with practice after multiplying each predicted count by its own expected answer duration.

The model uses up to 84 completed days plus today in the selected deck and its subdecks. Recent answers have a 28-day half-life. New-card volume weights the matching weekday three times as heavily and accounts for daily limits and remaining stock. Recall uses both elapsed time and the previous scheduled interval. Learning steps and newly scheduled reviews follow the user's recorded outcomes. Time uses the mean recorded answer duration for each category, falling back to the selected scope’s mean, or ten seconds without any timed answers. These are workload estimates and assume due reviews are attempted on schedule.

![Swiss showing a year of activity, recall, study habits and answer ratings](../Assets/stats.png)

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
| Read settings | `get_settings` | Off |
| Write settings | `set_settings` | Off |
| Write | `add_note`, `update_note`, `delete_note`, `add_deck`, `rename_deck`, `delete_deck`, `update_daily_limits` | Off |

Enable each settings permission separately. Call `get_settings` with no arguments to list current values, choices and size percentages, or pass `{"name":"uiSize"}` to read one preference. Call `set_settings` with one name and value, for example `{"name":"uiSize","value":"xl"}`, `{"name":"voice.timeout","value":120}` or `{"name":"voice.tools.set_size","value":false}`.

Settings access includes General, Study and Voice preferences. A client with write access can enable voice and wake listening, select providers and models, and change voice tool permissions. Only grant it to a trusted client. Credentials, endpoint URLs, voice history and the MCP server’s own permissions stay outside these tools.

`get_current_card` returns the active card ID, deck ID, side and question. It includes the answer after you reveal it and returns `null` outside review. The separate `get_card` permission grants access to all fields on any card.

Write tools accept plain text. An update replaces only the specified fields and affects every card generated from that note. It requires the revision returned by `get_card`. You can undo changes in Anki.

`delete_note` takes the `note_id` returned by `get_card` and removes all cards generated by that note. `delete_deck` uses Anki's native deletion behavior for the selected deck and its subdecks.

`get_daily_limits` returns the preset limits, deck overrides, active overrides for today, and both collection-wide switches. With `update_daily_limits`, choose `preset`, `deck`, or `today` to change the new-card or review limit. Use `null` to clear a deck or today override. A preset edit applies to all decks using that preset. You can update either global switch by itself.

While MCP is enabled, **Stats → MCP tool calls** displays all-time totals for this local profile across all decks. Counts include calls that reach a tool and return an error. Rejected requests and tool discovery are excluded. BetterAnki stores only the count per tool for this chart. Turning off MCP hides the chart and preserves the counts.

Programs with access to the profile token can use the enabled tools. Turn off the server or close the profile to stop access. Your AI client can send tool results to its model provider.

## Development

Use a Python environment with Anki and aqt installed. Build the archive before running the tests. On Apple silicon, `python3 build.py` also builds the FluidAudio worker with Swift 6.2 or newer. The first build needs internet access to fetch the pinned dependency.

```sh
python3 tests/test_collection.py
python3 tests/test_voice.py
python3 tests/test_voice_actions.py
BA_TEST_VOICE=1 python3 tests/desktop.py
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

Use `BA_TEST_SIZES=1` for the five sizes in Swiss, Still and Native, including native dialogs, keyboard feedback and pet sizes. Use `BA_TEST_SIZE_TOOLS=1` for the local MCP server and voice command tests with simulated audio and controller responses.

For focused offscreen runs, set one of `BA_TEST_THEMES=1`, `BA_TEST_STUDY_KEYS=1`, `BA_TEST_FINISHED_BACK=1`, `BA_TEST_FINDER=1`, `BA_TEST_NATIVE_FINDER=1`, `BA_TEST_MOTION=1` or `BA_TEST_PETS=1` when running `tests/desktop.py`. Set `BETTERANKI_SHOTS` to an existing directory to save screenshots.

To test microphone startup, short words and recovery with simulated input, set `BA_TEST_VOICE_CAPTURE=1`. On macOS 26 or newer, set `BA_VOICE_QUICK_AUDIO` to a directory of short mono 16-bit, 16 kHz WAV recordings named `show.wav`, `good.wav`, `easy.wav`, `hard.wav` and `again.wav`. This runs Apple Speech through the microphone capture path and verifies each reveal and rating on temporary cards.

For voice panel checks, set `BA_TEST_VOICE=1` and `BA_VOICE_DESIGN=swiss`, `still` or `native`. The default run uses a temporary collection and simulated services. Set `BA_VOICE_LIVE_SITES=1` for a separate signed-out test that opens the synthetic question in seven search engines and attempts unsent drafts on eight chat sites. Sites can receive draft text before submission.

Run `python3 tests/voice_models.py Local q4 --directory /path/to/models` to exercise six synthetic requests with a downloaded controller. The other local IDs are `bot`, `lfm` and `q9`. For an API controller, pass the provider and model ID and set `VOICE_TEST_API_KEY` in the environment. These checks use no collection data.
