"""Profile-private settings and history. Never expose saved API keys to a webview."""

import json
import os
import re
from pathlib import Path
import sqlite3
import sys
import time
import unicodedata

from . import providers as api
from . import thinking
from .runtime import MAC, MODELS

DEFAULT = dict(
    enabled=False,
    wake=False,
    visibleOnly=True,
    instantCommands=True,
    phrase="Hey Anki",
    timeout=0,
    language="",
    controller="Local",
    speech="Local",
    askDefault="",
    panelStyle="solid",
)
PROVIDERS = {"controller": api.CONTROLLERS, "speech": dict.fromkeys(api.SPEECH)}


def language_code(value):
    """Accept punctuation or spaces between speech locale subtags."""
    if value.strip().casefold() in ("", "auto"):
        return ""
    parts = "".join(
        " " if unicodedata.category(ch).startswith("P") else ch for ch in value
    ).split()
    if not re.fullmatch(r"[a-zA-Z]{2,3}(?:-[a-zA-Z0-9]{2,8})*", "-".join(parts)):
        raise ValueError("Use a language code like en or it-IT.")
    code = [parts[0].lower()]
    for part in parts[1:]:
        if len(part) == 4 and part.isalpha():
            code.append(part.title())
        elif len(part) == 2:
            code.append(part.upper())
        else:
            code.append(part.lower())
    return "-".join(code)


class Store:
    def __init__(self, path):
        self.path = Path(path) / ".betteranki-voice"
        self.path.mkdir(mode=0o700, exist_ok=True)
        self.file = self.path / "settings.json"
        saved = json.loads(self.file.read_text("utf8")) if self.file.exists() else {}
        saved_opts = {k: v for k, v in saved.get("options", {}).items() if k in DEFAULT}
        # Older profiles saved the macOS-only full-screen preference.
        if "visibleOnly" not in saved_opts and sys.platform == "darwin":
            saved_opts["visibleOnly"] = saved.get("options", {}).get("activeSpaceOnly") is not False
        self.config = {**DEFAULT, **saved_opts}
        try:
            self.config["language"] = language_code(self.config["language"])
        except (AttributeError, ValueError):
            self.config["language"] = DEFAULT["language"]
        self.profiles = saved.get("providers", {})
        self.controller_choices = {}
        # Migrate legacy top-level "Apple Speech" provider into Local.
        if self.config["speech"] == "Apple Speech":
            self.config["speech"] = "Local"
            if MAC:
                self.profiles.setdefault("speech/Local", {})["model"] = "mac"
        elif MAC and self.config["speech"] == "Local" and not self.profiles.get("speech/Local", {}).get("model"):
            self.profiles.setdefault("speech/Local", {})["model"] = "mac"
        saved_tools = saved.get("tools", {})
        legacy_settings = saved_tools.get("settings")
        default_off = {"update_settings"}
        self.permissions = {}
        for k in api.TOOLS:
            if k in saved_tools:
                self.permissions[k] = bool(saved_tools[k])
            elif k in ("get_settings", "update_settings") and legacy_settings is not None:
                self.permissions[k] = bool(legacy_settings)
            else:
                self.permissions[k] = k not in default_off
        self.db = sqlite3.connect(self.path / "history.sqlite")
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, session TEXT, data TEXT)"
        )

    def save(self):
        tmp = self.path / "settings.tmp"
        with open(tmp, "w", encoding="utf8", opener=lambda p, f: os.open(p, f, 0o600)) as file:
            json.dump(dict(options=self.config, providers=self.profiles, tools=self.permissions), file)
        tmp.replace(self.file)

    def profile(self, kind, provider=None):
        provider = provider or self.config[kind]
        return self.profiles.setdefault(kind + "/" + provider, {})

    def connection(self, kind):
        provider = self.config[kind]
        p = self.profile(kind)
        url = p.get("url") if provider in ("Custom", "Ollama") else api.CONTROLLERS.get(provider)
        return provider, url or api.CONTROLLERS.get(provider, ""), p.get("key", ""), p.get("model", "")

    def update_budgets(self, provider, choices):
        self.controller_choices[provider] = choices
        # Retire an invalid setting even if the next session skips Settings.
        saved = self.profile("controller", provider).get("budgets", {})
        changed = False
        for model in saved.keys() & choices.keys():
            options = choices[model]
            if saved[model]["value"] not in options:
                del saved[model]
                changed = True
            elif tuple(saved[model]["options"]) != options:
                saved[model]["options"] = options
                changed = True
        if changed:
            self.save()

    def thinking_budget(self):
        provider, _, _, model = self.connection("controller")
        saved = self.profile("controller").get("budgets", {}).get(model, {})
        # A session can start before Settings fetches the provider catalog again.
        options = self.controller_choices.get(provider, {}).get(model)
        if options is None:
            options = saved.get("options") or thinking.known_choices(provider, model)
        value = saved.get("value", "")
        if value not in options:
            value = "none" if provider == "Local" and options else ""
        return dict(options=options, value=value)

    def change(self, name, value):
        if name.startswith("tool/") and name[5:] in self.permissions:
            self.permissions[name[5:]] = bool(value)
        elif name in DEFAULT:
            if type(value) is not type(DEFAULT[name]) or len(str(value)) > 150:
                raise ValueError("Invalid voice preference.")
            if name in PROVIDERS and value not in PROVIDERS[name]:
                raise ValueError("Unknown provider.")
            if name == "phrase" and not re.search(r"\w", value):
                raise ValueError("Enter a wake phrase.")
            if name == "language":
                value = language_code(value)
            if name == "timeout" and value not in (0, 30, 60, 120, 300, 600):
                raise ValueError("Invalid timeout.")
            if name == "panelStyle" and value not in ("solid", "transparent"):
                raise ValueError("Invalid panel background.")
            self.config[name] = value
        elif name == f"controller/{self.config['controller']}/thinking":
            profile = self.profile("controller")
            options = self.thinking_budget()["options"]
            if not options or (value != "" and value not in options):
                raise ValueError("Invalid thinking budget for this model.")
            budgets = profile.setdefault("budgets", {})
            model = profile["model"]
            if value:
                budgets[model] = dict(value=value, options=options)
            else:
                budgets.pop(model, None)
        else:
            kind, provider, field = name.split("/", 2)
            if provider not in PROVIDERS[kind] or field not in ("key", "model", "url"):
                raise ValueError("Invalid provider option.")
            if not isinstance(value, str) or len(value) > 4096:
                raise ValueError("Invalid field.")
            p = self.profile(kind, provider)
            value = value.strip()
            if kind == "controller" and field in ("key", "url"):
                self.controller_choices.pop(provider, None)
            if field == "url":
                value = api.endpoint(value)
                if p.get("url") != value:
                    p.clear()
            if field == "model" and provider == "Local":
                if value == "mac":
                    if not (MAC and kind == "speech"):
                        raise ValueError("Invalid model.")
                elif value not in MODELS or MODELS[value]["kind"] != kind:
                    raise ValueError("Invalid model.")
            p[field] = value
        self.save()

    def public(self):
        return dict(
            options=self.config,
            thinking=self.thinking_budget(),
            tools=self.permissions,
            access=api.TOOL_ACCESS,
            toolGroups=api.TOOL_GROUPS,
            descriptions=api.TOOLS,
            providers={k: list(v) for k, v in PROVIDERS.items()},
            profiles={
                k: dict(model=v.get("model", ""), url=v.get("url", ""), saved=bool(v.get("key")))
                for k, v in self.profiles.items()
            },
        )

    def log(self, session, event):
        if "id" not in event:
            event["time"] = time.time()
            event["id"] = self.db.execute(
                "INSERT INTO events(session,data) VALUES(?, '')", (session,)
            ).lastrowid
        self.db.execute("UPDATE events SET data=? WHERE id=?", (json.dumps(event), event["id"]))
        self.db.commit()

    def history(self, before=0):
        rows = self.db.execute(
            "SELECT session,data FROM events WHERE id<? ORDER BY id DESC LIMIT 100", (before or 2**63 - 1,)
        )
        return [dict(json.loads(data), session=s) for s, data in rows]
