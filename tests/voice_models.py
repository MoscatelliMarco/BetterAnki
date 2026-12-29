"""Opt-in controller smoke tests. Uses synthetic commands and no Anki profile."""

import argparse
import os
from pathlib import Path
import sys
import types

voice = types.ModuleType("voice")
voice.__path__ = [str(Path(__file__).resolve().parents[1] / "betteranki" / "voice")]
sys.modules["voice"] = voice
from voice import providers, runtime  # noqa: E402

CASES = (
    ("Find the Biology deck", "decks", {"query": "Biology"}),
    ("Scroll the browser down", "browser_scroll", {"direction": "down"}),
    ("How am I doing?", "stats", {}),
    ("Show the answer", "show", {}),
    ("Show answered", "show", {}),
    ("Give this flashcard a good", "rate", {"rating": "good"}),
    ("Please score this one as easy", "rate", {"rating": "easy"}),
    ("Undo my last answer", "undo", {}),
    ("Turn on pass fail mode", "update_settings", {"name": "passFail", "value": "true"}),
)
STATE = {
    "page": "review",
    "side": "question",
    "choices": [],
    "ratings": ["again", "hard", "good", "easy"],
    "options": {"passFail": [True, False]},
    "values": {"passFail": False},
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("provider", choices=providers.CONTROLLERS)
    parser.add_argument("model")
    parser.add_argument(
        "--directory", type=Path, help="Directory containing installed local models and runtime"
    )
    parser.add_argument("--url", help="Custom or Ollama API base")
    args = parser.parse_args()
    provider = args.provider
    base = providers.CONTROLLERS[provider]
    if provider in ("Custom", "Ollama") and args.url:
        base = providers.endpoint(args.url)
    key = os.environ.get("VOICE_TEST_API_KEY", "")
    worker = None
    errors = 0
    try:
        if provider == "Local":
            if not args.directory:
                parser.error("Pass --directory for local models.")
            worker = runtime.Runtime(args.directory)
            base, key = worker.start(args.model)
        elif not key and provider not in ("Custom", "Ollama"):
            parser.error("Set VOICE_TEST_API_KEY for this provider.")
        print(provider, args.model)
        for text, tool, expected in CASES:
            try:
                result = providers.control(
                    provider, base, key, args.model, text,
                    dict(STATE, side="answer") if tool == "rate" else STATE, list(providers.TOOLS)
                )
            except ValueError as exc:
                print("Error", text, exc)
                errors += 1
                continue
            ok = result == (tool, expected)
            errors += int(not ok)
            print("OK" if ok else "Mismatch", text, result)
    finally:
        if worker:
            worker.stop()
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
