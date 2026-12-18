![BetterAnki — the same deck dashboard in Light and Dark](docs/images/themes.png)

**BetterAnki** gives Anki Desktop a responsive interface for daily study. See what’s due, jump back into a recent deck, and review cards with Anki’s own scheduler. Your collection and sync stay in Anki.

[Install](#install) · [Review](#review) · [Browse](#browse) · [Statistics](#statistics) · [Development](#development)

## Install

Requires **Anki Desktop 26.05 or later** (Qt 6).

1. Run `python3 build.py` from the repository root.
2. In Anki, choose **Tools → Add-ons → Install from file** and open `dist/BetterAnki.ankiaddon`.
3. Restart Anki and open **Anki → Settings** in the upper-left corner.

Choose **Light** or **Dark**, or select **System** to follow your desktop. You can also change the language and app icon here.

Click a deck in All decks or Recent to see its overview, including subdecks. Press **Space** or **Enter**, or click **Study now**, to begin. Turn off **Show deck overview before studying** in Settings to start immediately. The dashboard’s **Study now** button always starts directly.

The overview groups relearning cards with Learning. Retention covers all recorded answers with a previous interval of at least one day. Toughest cards uses the same ranking as Browse. Finished today counts distinct cards studied today whose next step falls on a later study day.

Turn on **Show XP and daily challenges** in Settings to see your rank and today’s challenge on Decks and Statistics. Click your rank for lifetime XP by source. Click the daily challenge to browse past results, including missed days, back to your first recorded study day. Scrolling loads 14 days at a time. A new card earns 5 XP on its first learning answer. Further learning steps earn 1 XP each, scheduled reviews earn 3 XP and relearning steps earn 2 XP. Every rating counts equally. Level 1 starts at zero, level 2 at 100 XP, level 3 at 400 XP and level 4 at 900 XP. Browse all 25 ranks in the XP breakdown. Your portrait and title change every five levels through level 121.

The study date alone determines the challenge, even when your deck has too few cards to finish it. Each 16-day cycle includes four targets each for new cards, scheduled reviews, learning or relearning steps, and study time. Completing a target earns 15, 30, 45 or 60 XP according to its difficulty. Study time counts up to 60 seconds per answer. BetterAnki recalculates past bonuses from Anki’s review history using the current rules and the collection’s study-day rollover.

**Show fun facts** is off by default. Turn it on in Settings to see a short story below Recent on the Decks page. The refresh button draws from 26 stories across science, mathematics, history, and culture. Matching uses TF-IDF on note fields locally, with reverse cards counted once. Each profile saves up to 50 recent selections so refreshes can avoid repeats across restarts and language changes. Every story is available in all eight interface languages.

## Review

Hover over **Show answer** or the space above it to see the remaining counts. The current category is underlined. In Settings, **Show remaining cards** also offers **Never** and **Always**.

![A Solar System card about Jupiter with the four answer ratings and their intervals](docs/images/review.png)

## Browse

Search by text or tag, filter by deck or card state, and edit a note alongside the results.

Under **Card checks**, select one or more options to see cards matching any selected check. Drag either divider to resize the panes.

**Toughest cards** ranks cards across all decks by the proportion of Again ratings in their last 20 scheduled reviews, using the available history for cards with fewer reviews. The top 5% are shown, rounded up, excluding cards with no lapses. Ties favor more reviews, then lower card IDs.

**Possible duplicates** compares the question and answer of cards from different notes in the same direction. The numbers on each side must match in order. Each side must independently meet a normalized Levenshtein similarity threshold that decreases from 98% to 94% over the first 120 characters. Deck, state and search filters narrow the resulting card list.

**Inconsistencies** checks note fields for missing local files referenced by Anki media markup and mismatched math delimiters, braces or environments. It recognizes MathJax delimiters, double dollars and Anki’s bracketed LaTeX tags. This is a structural check. It does not compile TeX or fetch remote media.

![The browser with a Music Theory note open for editing beside the card list](docs/images/browse.png)

## Statistics

Pick a deck and time period to see daily activity, recall, study time, and how often you chose each rating.

On Decks, a deck overview or Stats, use the right arrow under **Review activity** to see tomorrow and later study days. Hover over a day to see the number due and the estimated time. You can page through gaps until you reach the last scheduled review. The calendar counts each active card on its current due date, including learning and relearning steps. It excludes new, suspended and buried cards. Time estimates use the same recent-history weighting and fallbacks as Forecast, pooling successful and failed reviews because the next rating is unknown.

**Hourly breakdown** and **Retention** follow the selected dates and deck. Retention uses previous intervals of at least one day and treats 21 days or more as mature. **Card counts** includes suspended and buried cards as separate categories. **Card difficulty** shows the full distribution and median for cards with a recorded FSRS difficulty.

**Forecast** shows the rest of today and the next 20 study days. Switch between Reviews and Time. The four segments show remembered, forgotten, new and relearning answers. New combines first encounters with practice after multiplying each predicted count by its own expected answer duration.

The model uses up to 84 completed days plus today in the selected deck and its subdecks. Recent answers have a 28-day half-life. New-card volume weights the matching weekday three times as heavily and accounts for daily limits and remaining stock. Recall uses both elapsed time and the previous scheduled interval. Learning steps and newly scheduled reviews follow the user's recorded outcomes. Time uses the mean recorded answer duration for each category, falling back to the selected scope’s mean, or ten seconds without any timed answers. These are workload estimates and assume due reviews are attempted on schedule.

![A month of reviews in Dark mode with a daily heatmap, study streak, and answer ratings](docs/images/stats.png)

*All screenshots use fictional decks, cards, and study history.*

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
