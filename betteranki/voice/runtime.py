"""Verified local model installs and private, profile-scoped inference workers."""

import hashlib
import json
import os
from pathlib import Path
import platform
import secrets
import shutil
import socket
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import zipfile

import requests

from .providers import SPEECH_PROMPT, VOCABULARY

HERE = Path(__file__).parent
CATALOG = json.loads((HERE / "catalog.json").read_text())
MODELS = CATALOG["models"]
MAC = sys.platform == "darwin" and int(platform.mac_ver()[0].split(".")[0]) >= 26
WINDOWS = sys.platform == "win32"
ARCH = {"arm64": "arm64", "aarch64": "arm64", "amd64": "x64", "x86_64": "x64"}.get(platform.machine().lower())
FLUID_WORKER = HERE / "BetterAnkiTranscriber"
FLUID_SUPPORTED = sys.platform == "darwin" and ARCH == "arm64" and int(platform.mac_ver()[0].split(".")[0]) >= 15
LANGUAGES = {
    "bot": "EN ZH FR HI IT PT RU ES",
    "lfm": "EN AR ZH FR DE IT JA KO PT ES VI TH ID HI RU PL",
    "qwen": "EN IT ES FR DE PT ZH JA KO AR HI RU NL PL TR VI TH ID",
    "whisper": (
        "EN IT ES FR DE PT ZH JA KO AR HI RU NL PL TR VI TH ID CA UK SV HE FI CS EL RO DA HU "
        "TA NO UR HR BG LT LA MI ML CY SK TE FA LV BN SR AZ SL KN ET MK BR EU IS HY NE MN BS KK "
        "SQ SW GL MR PA SI KM SN YO SO AF OC KA BE TG SD GU AM YI LO UZ FO HT PS TK NN MT SA LB "
        "MY BO TL MG AS TT HA LN BA JV SU MS"
    ),
}
DESCRIPTIONS = {
    "mac": "On-device · macOS built-in",
    "bot": "Fastest & lightest · English commands",
    "lfm": "Balanced · Multilingual everyday tasks",
    "q4": "Strong reasoning · Harder follow-ups",
    "q9": "Most capable · Heavy memory load",
    "base": "Fastest · Light multilingual speech",
    "small": "Balanced · Clearer multilingual speech",
    "turbo": "Best accuracy · Heavier download",
}


def reveal_label():
    if sys.platform == "darwin":
        return "Reveal in Finder"
    if WINDOWS:
        return "Show in File Explorer"
    return "Show in Files"


def download(item, path, progress, cancelled=lambda: False):
    digest = hashlib.sha256()
    count = path.stat().st_size if path.exists() else 0
    if count >= item["size"]:
        count = 0
    headers = {"Range": f"bytes={count}-"} if count else {}
    with requests.get(item["url"], headers=headers, stream=True, timeout=(15, 90)) as response:
        response.raise_for_status()
        if response.status_code == 206:
            if not response.headers.get("Content-Range", "").startswith(f"bytes {count}-"):
                raise ValueError("Invalid download range.")
            if count:
                with path.open("rb") as previous:
                    for part in iter(lambda: previous.read(1024 * 1024), b""):
                        digest.update(part)
        else:
            count = 0
        with path.open("ab" if count else "wb") as file:
            for chunk in response.iter_content(1024 * 512):
                if cancelled():
                    raise ValueError("Download stopped.")
                count += len(chunk)
                if count > item["size"]:
                    raise ValueError("Unexpected download size.")
                file.write(chunk)
                digest.update(chunk)
                progress(int(count * 100 / item["size"]))
    if digest.hexdigest() != item["sha"] or count != item["size"]:
        raise ValueError("Download verification failed. Please retry.")


def process_env():
    return {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("PYTHON", "DYLD_", "LD_LIBRARY", "UV_", "VIRTUAL_ENV"))
    }


def execute(args, timeout=180, **kwargs):
    result = subprocess.run(
        args,
        timeout=timeout,
        capture_output=True,
        env=process_env(),
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        **kwargs,
    )
    if result.returncode:
        raise ValueError(
            f"{Path(args[0]).name} could not run. " + result.stderr.decode(errors="replace")[-350:]
        )
    return result.stdout.decode().strip()


class Runtime:
    def __init__(self, path):
        self.path = Path(path)
        self.server = None
        self.recognizer = None
        self.recognition_lock = threading.Lock()
        self.lock = threading.Lock()
        self.closed = False
        self.python = self.path / "whisper-env" / ("Scripts/python.exe" if WINDOWS else "bin/python")

    def file(self, name):
        return self.path / MODELS[name]["url"].split("/")[-1]

    def fluid_directory(self, name):
        return self.path / "fluidaudio" / name

    def fluid_command(self, name, mode, language=""):
        if not FLUID_SUPPORTED or not FLUID_WORKER.is_file():
            raise ValueError("This model requires the FluidAudio worker on Apple silicon with macOS 15 or newer.")
        FLUID_WORKER.chmod(0o700)
        return [FLUID_WORKER, mode, name, self.fluid_directory(name), language]

    def program(self, name):
        base = self.path / name
        binary = ("llama-server" if name == "llama" else name) + (".exe" if WINDOWS else "")
        return next(base.rglob(binary), None) if base.exists() else None

    def available(self, name):
        if name == "mac":
            return MAC
        if MODELS[name].get("backend") == "fluid":
            return FLUID_SUPPORTED and FLUID_WORKER.is_file() and (self.fluid_directory(name) / ".installed").is_file()
        file = self.file(name)
        return bool(
            file.is_file()
            and file.stat().st_size == MODELS[name]["size"]
            and (self.program("llama") if MODELS[name]["kind"] == "controller" else self.python.exists())
        )

    def catalog(self):
        items = {}
        if MAC:
            items["mac"] = dict(
                name="Apple Speech",
                size=0,
                kind="speech",
                ready=True,
                builtin=True,
                codes="",
                description=DESCRIPTIONS["mac"],
            )
        for k, m in MODELS.items():
            fluid = m.get("backend") == "fluid"
            if fluid and not (FLUID_SUPPORTED and FLUID_WORKER.is_file()):
                continue
            items[k] = dict(
                name=m["name"],
                size=m["size"],
                kind=m["kind"],
                ready=self.available(k),
                codes=m.get("codes", LANGUAGES.get(k, LANGUAGES["qwen" if k.startswith("q") else "whisper"])),
                description=m.get("description", DESCRIPTIONS.get(k, "")),
                approximate=fluid,
            )
        return items

    def remove(self, name):
        if name == "mac" or name not in MODELS:
            raise ValueError("This model cannot be deleted.")
        kind = MODELS[name]["kind"]
        if kind == "controller" and getattr(self, "running", None) == name:
            self.stop_controller()
        if kind == "speech" and getattr(self, "recognition_config", (None,))[0] == name:
            self.stop_speech()
        if MODELS[name].get("backend") == "fluid":
            directory = self.fluid_directory(name)
            if directory.exists():
                shutil.rmtree(directory)
            return
        for target in (self.file(name), self.file(name).with_suffix(".part")):
            if target.exists():
                target.unlink()

    def install(self, name, progress):
        item = MODELS[name]
        if item.get("backend") == "fluid":
            command = self.fluid_command(name, "install")
            directory = self.fluid_directory(name)
            directory.mkdir(parents=True, exist_ok=True)
            marker = directory / ".installed"
            marker.unlink(missing_ok=True)
            progress("Downloading and preparing Core ML models…")
            with subprocess.Popen(command, env=process_env(), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE) as worker:
                try:
                    while not self.closed:
                        try:
                            _, stderr = worker.communicate(timeout=1)
                        except subprocess.TimeoutExpired:
                            continue
                        if worker.returncode:
                            detail = stderr.decode(errors="replace").strip().splitlines()
                            raise ValueError(detail[-1] if detail else "FluidAudio could not install this model.")
                        marker.touch()
                        return
                    raise ValueError("Download stopped.")
                finally:
                    if worker.poll() is None:
                        worker.kill()
        binary = "uv" if item["kind"] == "speech" else "llama"
        self.path.mkdir(exist_ok=True, parents=True)
        with tempfile.TemporaryDirectory(dir=self.path) as tmp:
            work = Path(tmp)
            if not self.program(binary):
                runtime = CATALOG["runtimes"].get(f"{binary}-{sys.platform}-{ARCH}")
                if not runtime:
                    raise ValueError("No compatible runtime. Use Ollama or a remote provider.")
                archive = work / "runtime"
                download(runtime, archive, lambda n: progress(f"Runtime · {n}%"))
                if WINDOWS:
                    with zipfile.ZipFile(archive) as z:
                        z.extractall(work / "bin")
                else:
                    with tarfile.open(archive, "r:gz") as t:
                        t.extractall(work / "bin", filter="data")
                (work / "bin").rename(self.path / binary)
            if binary == "uv":
                progress("Installing speech runtime…")
                uv = self.program(binary)
                if not self.python.exists():
                    execute(
                        [
                            uv,
                            "--no-config",
                            "venv",
                            "--python",
                            "3.12",
                            "--managed-python",
                            self.python.parents[1],
                        ]
                    )
                execute(
                    [
                        uv,
                        "--no-config",
                        "pip",
                        "install",
                        "--python",
                        self.python,
                        "--only-binary",
                        ":all:",
                        "pywhispercpp==1.5.3",
                    ],
                    timeout=360,
                )
            target = self.file(name).with_suffix(".part")
            try:
                download(item, target, lambda n: progress(f"Model · {n}%"), lambda: self.closed)
            except requests.RequestException:
                raise ValueError("Download interrupted. Choose Download to resume.") from None
            target.replace(self.file(name))

    def stop(self):
        self.stop_speech()
        self.stop_controller()

    def stop_controller(self):
        server, self.server = self.server, None
        if server and server.poll() is None:
            server.terminate()
            try:
                server.wait(timeout=2)
            except subprocess.TimeoutExpired:
                server.kill()

    def start(self, name):
        with self.lock:
            if self.closed or not self.available(name):
                raise ValueError("Download the local model first.")
            if self.server and self.server.poll() is None and self.running == name:
                return self.address, self.token
            self.stop_controller()
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            self.address = f"http://127.0.0.1:{port}/v1"
            self.running, self.token = name, secrets.token_hex(24)
            env = process_env()
            env["LLAMA_API_KEY"] = self.token
            exe = self.program("llama")
            env["LD_LIBRARY_PATH"] = str(exe.parent)
            proc = subprocess.Popen(
                [
                    exe,
                    "-m",
                    self.file(name),
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(port),
                    "-c",
                    "8192",
                    "--parallel",
                    "1",
                    "--jinja",
                    "--no-webui",
                    "--alias",
                    name,
                ],
                env=env,
                cwd=exe.parent,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.server = proc
            for _ in range(360):
                if self.closed or proc.poll() is not None:
                    break
                try:
                    if requests.get(
                        self.address + "/models", headers={"Authorization": "Bearer " + self.token}, timeout=1
                    ).ok:
                        return self.address, self.token
                except requests.RequestException:
                    pass
                time.sleep(0.25)
            self.stop_controller()
            raise ValueError("The local controller could not start. Check available memory.")

    def stop_speech(self):
        recognizer = self.recognizer
        if recognizer and recognizer.poll() is None:
            recognizer.terminate()
        self.recognizer = None

    def recognize(self, name, language, wave, terms=()):
        language = language.split("-")[0].lower()
        fluid = MODELS.get(name, {}).get("backend") == "fluid"
        prompt = "" if fluid else speech_prompt(terms, max_chars=700)
        config = (name, language) if fluid else (name, language, prompt)
        with self.recognition_lock:
            if self.closed or not self.available(name):
                raise ValueError("Install a local speech model first.")
            worker = self.recognizer
            starting = not worker or worker.poll() is not None or self.recognition_config != config
            if starting:
                self.stop_speech()
                self.recognition_config = config
                command = (
                    self.fluid_command(name, "recognize", language)
                    if fluid
                    else [
                        self.python,
                        "-I",
                        HERE / "whisper_worker.py",
                        self.file(name),
                        "jw" if language == "jv" else language,
                        prompt,
                    ]
                )
                worker = subprocess.Popen(
                    command,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    env=process_env(),
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                self.recognizer = worker
            timeout = threading.Timer(180 if fluid and starting else 90, worker.kill)
            timeout.start()
            try:
                if fluid:
                    with tempfile.TemporaryDirectory(dir=self.path) as tmp:
                        recording = Path(tmp) / "utterance.wav"
                        recording.write_bytes(wave)
                        payload = {"path": str(recording), "terms": list(vocabulary(terms, max_terms=150))}
                        worker.stdin.write(json.dumps(payload).encode() + b"\n")
                        worker.stdin.flush()
                        line = worker.stdout.readline()
                else:
                    worker.stdin.write(len(wave).to_bytes(4, "little") + wave)
                    worker.stdin.flush()
                    line = worker.stdout.readline()
                if not line:
                    raise ValueError(f"{MODELS[name]['name']} failed. Check the language and available memory.")
                return json.loads(line)
            finally:
                timeout.cancel()

    def transcribe(self, name, language, wave, terms=()):
        if name != "mac":
            return self.recognize(name, language, wave, terms=terms)
        with tempfile.TemporaryDirectory(dir=self.path.parent) as tmp:
            recording = Path(tmp) / "utterance.wav"
            recording.write_bytes(wave)
            if not MAC:
                raise ValueError("Apple Speech requires macOS 26 or newer.")
            helper = HERE / "apple-speech"
            if helper.exists():
                helper.chmod(0o700)
                command = [helper]
            else:
                command = ["/usr/bin/swift", HERE / "speech.swift"]
            # AnalysisContext.contextualStrings applies only to this recognition call, never system settings.
            vocab = vocabulary(terms, max_terms=250, max_bytes=4000)
            return execute([*command, recording, language, *vocab], timeout=120)
