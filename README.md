![BetterAnki — the same deck dashboard in Light and Dark](docs/images/themes.png)

**BetterAnki** gives Anki Desktop a responsive interface for daily study. See what’s due, jump back into a recent deck, and review cards with Anki’s own scheduler. Your collection and sync stay in Anki.

[Install](#install) · [Review](#review) · [Browse](#browse) · [Statistics](#statistics) · [Development](#development)

## Install

Requires **Anki Desktop 26.05 or later** (Qt 6).

1. Run `python3 build.py` from the repository root.
2. In Anki, choose **Tools → Add-ons → Install from file** and open `dist/BetterAnki.ankiaddon`.
3. Restart Anki and open **Anki → Settings** in the upper-left corner.

Choose **Light** or **Dark**, or select **System** to follow your desktop. You can also change the language and app icon here.

## Review

Reveal the answer and compare the next review intervals before you rate the card.

![A Solar System card about Jupiter with the four answer ratings and their intervals](docs/images/review.png)

## Browse

Search by text or tag, filter by deck or card state, and edit a note alongside the results.

![The browser with a Music Theory note open for editing beside the card list](docs/images/browse.png)

## Statistics

Pick a deck and time period to see daily activity, recall, study time, and how often you chose each rating.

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
