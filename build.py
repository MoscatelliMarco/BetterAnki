"""Package the Anki Desktop add-on without local files, caches or tests."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "betteranki"
OUTPUT = ROOT / "dist" / "BetterAnki.ankiaddon"


def build():
    OUTPUT.parent.mkdir(exist_ok=True)
    files = [
        SOURCE / filename
        for filename in (
            "__init__.py",
            "collection.py",
            "quality.py",
            "xp.py",
            "_rapidfuzz.py",
            "forecast.py",
            "facts.py",
            "facts.txt",
            "desktop.py",
            "native.py",
            "lookup.py",
            "mcp_server.py",
            "mcp_tools.py",
            "config.json",
            "manifest.json",
        )
    ]
    files.extend(
        p
        for p in (SOURCE / "web").iterdir()
        if p.match("provider-*.png") or p.suffix in {".js", ".css", ".qss", ".json", ".svg", ".txt"}
    )
    with ZipFile(OUTPUT, "w", ZIP_DEFLATED, compresslevel=9) as package:
        for path in sorted(files):
            package.write(path, path.relative_to(SOURCE))
    with ZipFile(OUTPUT) as package:
        assert package.testzip() is None
    print(OUTPUT)


if __name__ == "__main__":
    build()
