"""Package the Anki Desktop add-on without local files, caches or tests."""

from pathlib import Path
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "betteranki"
OUTPUT = ROOT / "dist" / "BetterAnki.ankiaddon"


def apple_speech(package):
    """Build the on-device recognizer on macOS, with a source fallback for other build hosts."""
    if sys.platform != "darwin" or not shutil.which("swiftc"):
        return
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        inputs = []
        for arch in ("arm64", "x86_64"):
            inputs.append(root / (arch + ".dylib"))
            subprocess.run([
                "swiftc", "-module-cache-path", root / "cache", "-emit-library",
                "-target", arch + "-apple-macos12.0", ROOT / "native/VoiceInput.swift",
                "-o", inputs[-1],
            ], check=True)
        library = root / "VoiceInput.dylib"
        subprocess.run(["lipo", "-create", *inputs, "-output", library], check=True)
        package.write(library, "voice/VoiceInput.dylib")
        helper = root / "apple-speech"
        try:
            binaries = []
            for arch in ("arm64", "x86_64"):
                binaries.append(root / arch)
                subprocess.run([
                    "swiftc", "-module-cache-path", root / "cache",
                    "-target", arch + "-apple-macos26.0",
                    SOURCE / "voice/speech.swift", "-o", binaries[-1],
                ], check=True)
            subprocess.run(["lipo", "-create", *binaries, "-output", helper], check=True)
        except subprocess.CalledProcessError:
            print("Apple Speech will require the Swift toolchain on the target Mac.")
        else:
            package.write(helper, "voice/apple-speech")


def fluid_speech(package):
    """Include the pinned Core ML worker in Apple silicon builds."""
    if sys.platform != "darwin" or platform.machine() != "arm64":
        return
    source = ROOT / "native" / "transcriber"
    scratch = Path(os.environ.get("BA_FLUID_BUILD_DIR", source / ".build"))
    command = ["swift", "build", "--package-path", source, "--scratch-path", scratch, "-c", "release"]
    subprocess.run(command, check=True)
    binary_dir = Path(subprocess.check_output([*command, "--show-bin-path"], text=True).strip())
    package.write(binary_dir / "BetterAnkiTranscriber", "voice/BetterAnkiTranscriber")
    dependency = scratch / "checkouts" / "FluidAudio"
    package.write(dependency / "LICENSE", "voice/FluidAudio-LICENSE")
    package.write(dependency / "ThirdPartyLicenses" / "fastcluster-LICENSE.md", "voice/fastcluster-LICENSE.md")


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
            "sizing.py",
            "native.py",
            "lookup.py",
            "mcp_server.py",
            "mcp_tools.py",
            "config.json",
            "manifest.json",
        )
    ]
    files.extend(p for p in (SOURCE / "voice").iterdir() if p.suffix in {".py", ".swift", ".json"})
    files.extend(
        p
        for p in (SOURCE / "web").iterdir()
        if p.match("provider-*.png") or p.suffix in {".js", ".css", ".qss", ".json", ".svg", ".txt"}
    )
    # Keep the previous archive usable while the speech helper compiles.
    with tempfile.TemporaryDirectory(dir=OUTPUT.parent) as tmp:
        archive = Path(tmp) / OUTPUT.name
        with ZipFile(archive, "w", ZIP_DEFLATED, compresslevel=9) as package:
            apple_speech(package)
            fluid_speech(package)
            for path in sorted(files):
                package.write(path, path.relative_to(SOURCE))
        with ZipFile(archive) as package:
            assert package.testzip() is None
        archive.replace(OUTPUT)
    print(OUTPUT)


if __name__ == "__main__":
    build()
