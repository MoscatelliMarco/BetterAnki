# Voice control verification

Tested on 26 December 2026 with Anki 26.09.5 on Apple silicon. The packaged add-on ran in temporary profiles with synthetic cards and recorded speech.

## Short commands and text replies

On 27 December 2026, the capture tests used synthetic recordings from two macOS voices (Daniel and Samantha) at 240 and 310 words per minute. Each clip passed through the microphone buffer and command parser. The six commands were “show”, “again”, “hard”, “good”, “easy” and “undo”.

| Transcriber | Six commands | Pass and Fail |
| --- | --- | --- |
| Apple Speech (en-US) | 24/24 | 6/8 |
| Apple Speech (Auto) | 24/24 | 6/8 |
| Parakeet Ultra (en-US) | 24/24 | 4/8 |

Apple Speech heard two “pass” clips as “pause”. Parakeet heard two “pass” clips as “chaos” and two “fail” clips as “hail”. None of these transcripts matched a rating.

In temporary Anki profiles, the packaged add-on used Apple Speech to reveal and grade four cards for each voice at 310 words per minute. All 16 actions succeeded without a controller call. Simulated microphone tests also checked that short commands immediately after a matching text reply reach the parser, including when a device splits the word across callbacks.

## Local models

Each controller matched all six expected calls and arguments for deck search, browser scrolling, daily stats, showing an answer, undo and enabling Pass/Fail.

| Runtime | Model | Result |
| --- | --- | --- |
| llama.cpp | BotPsy 0.8B Q8_0 (`bot`) | 6/6 |
| llama.cpp | LFM2.5 2.6B Q5_K_M (`lfm`) | 6/6 |
| llama.cpp | Qwen3.5 4B Q6_K (`q4`) | 6/6 |
| llama.cpp | Qwen3.5 9B Q5_K_M (`q9`) | 6/6 |
| Ollama | `lfm2.5-thinking:latest` | 6/6 |

BotPsy (`bot`) runs with `chat_template_kwargs: {"enable_thinking": false}` so conversational questions reply cleanly instead of exhausting the token budget in reasoning (verified live: `"What text do I have available for pizza?"` replied in 1.44s and `"Show the answer"` returned `show` in 0.19s).

Whisper Base, Small Q8_0 and Large v3 Turbo Q5_0 each transcribed “Show the answer.” Apple Speech revealed the card from that recording. Whisper Base and Qwen 4B handled a recorded deck request together and displayed three choices before study began.

On Apple silicon, the packaged FluidAudio worker (`BetterAnkiTranscriber`) downloaded, loaded, and transcribed “Show the answer.” through Python `Runtime` with both explicit (`en-US`) and automatic (`""`) language selection, keeping the worker warm across repeated requests:

| Model | Size | Cold (`en-US`) | Cold (auto) | Warm (auto) |
| --- | --- | --- | --- | --- |
| Parakeet Ultra (`parakeet-ultra`) | ~632 MB | 4.53 s | 4.53 s | 0.39 s |
| Cohere Transcribe 2 Nano (`cohere-2-nano`) | ~456 MB | 7.29 s | 4.89 s | 0.81 s |
| Cohere Transcribe 2 (`cohere-2`) | ~4.26 GB | 45.75 s | 28.63 s | 4.36 s |

## Desktop and websites

Swiss, Still and Native passed the voice review flow. The tests covered the single draggable and width-resizable panel (`EdgeGrip` handles, clamped to 260–560 px while preserving bottom anchoring) with position-aware slide animation, the theme-adapted activity trace (user bubbles, thinking timing, tool rows with SVG icons, assistant replies, errors, and bottom margin before the divider), expandable tool parameters and error details in both the trace and the **Show tool calls** drawer (compact when empty with no extra min-height spacing), thin custom scrollbars, the **Panel background** Solid/Transparent option (default Solid, ~87% opaque translucent backdrop), numbered deck selection, Deck Finder (`find_deck`), grouped MCP-style tools (`get_settings`/`update_settings`, inferred scroll amounts, `selection` on `search`/`ask`), both rating scales, rejection before reveal, undo after finishing a deck, protection against undoing a later edit, permissions, shortcuts, timeouts, profile history (with expandable parameters and error highlighting) and cancellation. The existing lookup, theme and study shortcut suites also passed.

The macOS page test uses recorded speech on Decks, Add, Browse, Stats, Settings, deck overview and review in Swiss, Still and Native. Qt alone reported the panel as visible when the dashboard actually covered it. The test captures each macOS test window and checks that more than 75% of the expected transcript lettering appears in the capture. It also checks that the partial text stays visible while recognition finishes, the completed message enters the trace, and “Show the answer” fails outside review and succeeds in review.

All 55 unit tests passed. Focused Ruff checks, JavaScript syntax checks, `git diff --check` and archive integrity checks passed (`dist/BetterAnki.ankiaddon`, 98 files).

All 28 local search cases matched the expected URL and description. Each engine received the question or selection before and after reveal. Live checks used a signed-out browser and a synthetic question. No chat draft was submitted.

| Destinations | Live observation |
| --- | --- |
| Google, Bing, DuckDuckGo, Yandex, Qwant | Loaded pages with the test query in the title |
| Brave Search, Ecosia | Required browser verification |
| ChatGPT, Grok, Qwen | Accepted an unsent draft |
| Claude, DeepSeek, Muse | Required sign-in or a phone number |
| Gemini, Copilot | Cookie choices blocked the signed-out workflow |

## Limits

Mock responses covered controller APIs for OpenAI, Claude, Gemini, Kimi, DeepSeek, OpenRouter and custom endpoints, and speech APIs for OpenAI, Deepgram, Google Cloud and custom endpoints. Authenticated API calls and signed-in website sessions remain unverified. Capture, card playback and cancellation checks used recordings or simulated input. Physical microphones, headphones, Windows and Linux remain unverified.
