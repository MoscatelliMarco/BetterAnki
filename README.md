# BetterAnki

BetterAnki is an Anki Desktop add-on with a responsive interface for studying, editing and browsing cards, and viewing review statistics. It uses Anki’s scheduler, collection, and sync. Tested with Anki 25.9.4 (Qt 6) on macOS.

## Install

1. Run `python3 build.py` from the repository root.
2. In Anki, choose **Tools → Add-ons → Install from file** and open `dist/BetterAnki.ankiaddon`.
3. Restart Anki. Open **Settings** from the **Anki** menu in the upper-left corner to change the theme, language, or icon.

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
