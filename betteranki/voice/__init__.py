"""Profile lifecycle, voice sessions and the dashboard bridge."""

from collections import deque
import sys
import time
import uuid

from aqt import mw, gui_hooks
from aqt.qt import QDesktopServices, QTimer, QUrl

from . import providers, study_stats
from .actions import Actions, LABELS, check_lookup, deck_correction, direct, explicit_rating, retry_decks
from .audio import Audio, encode, normalized
from .commands import fold, grammar
from .panel import Panel
from .runtime import Install, Runtime, reveal_label
from .store import Store
from .visibility import window_visible


class Voice(Actions):
    def __init__(self, app, options):
        self.app, self.app_options = app, options
        self.history_dirty = False
        self.store = Store(mw.pm.profileFolder())
        self.config = self.store.config
        self.runtime = Runtime(self.store.path / "models")
        self.active = self.dead = self.processing = False
        self.decks = []
        self.deck_reply_pending = False
        self.recent = deque(maxlen=12)
        self.conversation = deque(maxlen=4)
        self.current_request = ""
        self.previewing = False
        self.finalizing = None
        self.thinking = None
        self.selection_request = None
        self.pending = self.awaiting = self.last_grade = None
        self.browser_history = []
        self.grade_time = 0
        self.installs = {}
        self.install_errors = {}
        self.session = ""
        self.epoch = 0
        self.panel = Panel(mw, self.close, self.panel_command, self.undo_button, lambda: app.reduce_motion)
        self.visibility_paused = False
        self.next_visibility_check = 0.0
        self.audio = Audio(self)
        self.timer = QTimer(self.panel)
        self.timer.timeout.connect(self.tick)
        self.timer.start(500)
        self.last = time.monotonic()
        self.hooks = [
            (gui_hooks.state_will_change, self.leaving_page),
            (gui_hooks.audio_did_pause_or_unpause, self.audio.toggle_pause),
            (gui_hooks.av_player_did_begin_playing, self.audio.playback_changed),
            (gui_hooks.av_player_did_end_playing, self.audio.playback_changed),
            (gui_hooks.reviewer_did_answer_card, self.graded),
            (gui_hooks.reviewer_did_show_question, lambda c: self.side("question", c)),
            (gui_hooks.reviewer_did_show_answer, lambda c: self.side("answer", c)),
        ]
        for hook, cb in self.hooks:
            hook.append(cb)
        QTimer.singleShot(800, self.listen)

    def attach(self, host):
        self.secondary_page = None if host is mw else type(host).__name__
        self.panel.attach(host)

    def visible_window(self):
        platform = mw.app.platformName()
        if self.active:
            host = self.panel.parentWidget()
            return host if window_visible(host, platform) else None
        if window_visible(mw, platform):
            return mw
        # Wake detection can also start a session in a separate Browse or Add window.
        from ..desktop import voice_window
        return next((
            host for host in mw.app.topLevelWidgets()
            if host is not mw and voice_window(host) and window_visible(host, platform)
        ), None)

    def can_listen_here(self):
        return not self.config["visibleOnly"] or self.visible_window() is not None

    def check_visibility(self, *, capture=False):
        """Check every command and response, but throttle native queries during audio capture."""
        if self.visibility_paused:
            return False
        now = time.monotonic()
        if capture and now < self.next_visibility_check:
            return True
        self.next_visibility_check = now + 0.15
        if self.can_listen_here():
            return True
        self.visibility_paused = True
        self.audio.stop()
        self.cancel_processing(keep_audio=True)
        return False

    def listening(self):
        return (
            not self.dead
            and self.config["enabled"]
            and (self.active or (self.config["wake"] and self.store.connection("speech")[0] == "Local"))
            and self.check_visibility()
        )

    def allowed(self, name):
        return not self.dead and self.config["enabled"] and self.store.permissions.get(name, False)

    def work(self, fn, done, fail):
        def finished(future):
            if self.dead:
                return
            try:
                done(future.result())
            except Exception as exc:
                fail(str(exc) or "The voice request failed.")

        mw.taskman.run_in_background(fn, finished, uses_collection=False)

    def public(self):
        setup = ""
        try:
            self.check("controller")
            self.check("speech")
        except ValueError as exc:
            setup = str(exc)
        return dict(
            **self.store.public(),
            linux=sys.platform.startswith("linux"),
            setup=setup,
            catalog=self.runtime.catalog(),
            revealLabel=reveal_label(),
            downloads=self.downloads(),
            downloadErrors=self.install_errors,
        )

    def downloads(self):
        return {name: job.public() for name, job in self.installs.items()}

    def set_preference(self, name, value):
        if name in ("speech/Local/model", "controller/Local/model"):
            if value not in self.runtime.catalog() or not self.runtime.available(value):
                raise ValueError("Download the selected model first.")
        self.store.change(name, value)
        if name in ("controller", "controller/Local/model"):
            self.runtime.stop_controller()
        if name == "speech" or name.startswith("speech/Local/"):
            self.runtime.stop_speech()
        if (name in ("wake", "phrase") and not self.active) or name.startswith("tool/"):
            self.cancel_processing()
            self.selection_request = None
            if self.active and not self.pending:
                self.panel.update_text("Listening")
        if not name.endswith("/thinking") and not name.startswith("tool/") and name not in (
            "wake",
            "phrase",
            "timeout",
            "visibleOnly",
            "instantCommands",
            "panelStyle",
            "askDefault",
        ):
            self.close()
        if name == "panelStyle":
            self.app.style_voice_panel()
        if name == "tool/decks" and not self.allowed("decks"):
            self.decks = []
            self.panel.choices([])
        if not self.allowed("undo"):
            self.clear_browser_history()
        if name == "tool/undo" and self.last_grade:
            self.last_grade[2]["canUndo"] = self.allowed("undo")
            self.panel.refresh()
        if not self.config["enabled"]:
            self.panel.reset()
            self.last_grade = None
            self.runtime.stop()
        self.listen()

    def rpc(self, p, reply):
        action = p["op"]
        if action == "set":
            self.set_preference(p["name"], p["value"])
            return reply(self.public())
        if action == "models":
            kind = p["kind"]
            provider, url, key, selected = self.store.connection(kind)
            if kind == "speech":
                return self.work(lambda: providers.speech_models(provider, url, key), reply, lambda msg: reply(error=msg))
            budgets = {}

            def loaded(models):
                current = self.store.connection(kind)
                if current[:3] == (provider, url, key) and (provider != "Ollama" or current[3] == selected):
                    self.store.update_budgets(provider, budgets)
                reply(dict(models=models, thinking=self.store.thinking_budget()))

            return self.work(
                lambda: providers.list_models(provider, url, key, budgets=budgets, selected=selected),
                loaded, lambda msg: reply(error=msg),
            )
        if action == "install":
            name = p["id"]
            model = self.runtime.catalog().get(name)
            if not model or model.get("builtin"):
                raise ValueError("This model cannot be downloaded.")
            if name in self.installs or model["ready"]:
                return reply(self.public())
            self.install_errors.pop(name, None)
            job = self.installs[name] = Install()

            def progress(text):
                job.progress = text

            def completed(error=None):
                self.installs.pop(name, None)
                if error:
                    self.install_errors[name] = error
                self.app.send("voiceInstalled", dict(id=name, voice=self.public()))
                self.listen()

            self.work(lambda: self.runtime.install(name, progress, job), completed, completed)
            return reply(self.public())
        if action == "stopInstall":
            if job := self.installs.get(p["id"]):
                job.stop()
            return reply(self.public())
        if action == "deleteModel":
            name = p["id"]
            if name in self.installs:
                raise ValueError("Wait for the current download to finish.")
            if self.active and any(
                self.store.connection(kind)[0] == "Local" and self.store.connection(kind)[3] == name
                for kind in ("controller", "speech")
            ):
                self.close()
            self.runtime.remove(name)
            for kind in ("controller", "speech"):
                profile = self.store.profile(kind, "Local")
                if profile.get("model") == name:
                    profile["model"] = ""
            self.store.save()
            self.listen()
            return reply(self.public())
        if action == "revealModels":
            self.runtime.path.mkdir(parents=True, exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.runtime.path)))
            return reply({"ok": True})
        if action == "history":
            return reply(self.store.history(p.get("before", 0)))
        if action == "undoEvent":
            return self.revert_flag_event(
                p.get("id"),
                on_done=lambda ev: reply({"event": ev}),
                on_error=lambda msg: reply(error=msg),
            )
        if action == "delete":
            if self.active:
                raise ValueError("Close voice control before deleting history.")
            if p.get("session"):
                self.store.db.execute("DELETE FROM events WHERE session=?", (p["session"],))
            else:
                self.store.db.execute("DELETE FROM events")
            self.store.db.commit()
            self.last_grade = None
            self.clear_browser_history()
            self.panel.reset()
            return reply(self.store.history())
        raise ValueError("Unknown voice option.")

    def check(self, kind):
        provider, url, key, model = self.store.connection(kind)
        if not model:
            raise ValueError("Choose a transcriber." if kind == "speech" else "Choose a controller model.")
        if provider == "Local":
            if not self.runtime.available(model):
                raise ValueError("Download the selected model first.")
        elif provider == "Custom":
            providers.endpoint(url)
        elif provider != "Ollama" and not key:
            raise ValueError(f"Add an API key for {provider}.")

    def wake_model(self):
        provider, _, _, model = self.store.connection("speech")
        if provider != "Local":
            raise ValueError("Wake phrase only works with a Local transcription model.")
        if not model or not self.runtime.available(model):
            raise ValueError("Select or download a Local transcription model for wake detection.")
        return model

    def speech_terms(self):
        if not self.active:
            return (self.config["phrase"],)
        if not mw.col:
            return ()
        return providers.expand_deck_terms(d.name for d in mw.col.decks.all_names_and_ids())

    def listen(self):
        resuming = self.visibility_paused
        self.visibility_paused = False
        if not self.listening():
            if not self.visibility_paused:
                self.audio.stop()
            return
        if resuming and self.active:
            self.touch()
            self.panel.update_text("Listening")
        try:
            self.check("speech")
            self.check("controller")
            if not self.active:
                self.wake_model()
            self.audio.start()
        except ValueError:
            self.audio.stop()

    def shortcut(self, key):
        if key == "voiceWake":
            if not self.active:
                self.cancel_processing()
            enabled = not self.config["wake"]
            self.store.change("wake", enabled)
            self.app.send("settings", self.app.dashboard_prefs(self.app.prefs()))
            if enabled and self.store.connection("speech")[0] != "Local":
                self.app.message("Wake phrase only works with a Local transcription model.")
            else:
                self.app.message("Wake phrase on" if enabled else "Wake phrase off")
            self.listen()
        elif self.active:
            self.close()
        else:
            self.open()

    def open(self):
        if self.dead or self.active or not self.config["enabled"]:
            return
        try:
            self.check("speech")
            self.check("controller")
        except ValueError as exc:
            return self.error(str(exc))
        from ..desktop import voice_window
        host = mw.app.activeWindow()
        if not voice_window(host) and self.config["visibleOnly"]:
            host = self.visible_window()
        self.cancel_processing()
        self.last = time.monotonic()
        self.session = uuid.uuid4().hex
        self.active = True
        self.panel.pos_saved = None
        self.panel.bottom_pinned = False
        if voice_window(host):
            self.attach(host)
        self.panel.reset()
        self.panel.update_text("Listening")
        self.listen()

    def interrupt(self, *, keep_audio=False):
        self.deck_reply_pending = False
        self.cancel_processing(keep_audio=keep_audio)
        self.touch()
        self.panel.update_text("Listening")

    def cancel_processing(self, *, keep_audio=False):
        self.epoch += 1
        if self.pending and self.pending["tool"] == "stats":
            entry, self.pending = self.pending, None
            entry.update(status="cancelled", end=time.time(), cancelled=True)
            self.record(entry)
            self.panel.refresh()
        self.finalizing = None
        self.recent.clear()
        self.current_request = ""
        self.processing = False
        if not keep_audio:
            self.conversation.clear()
            self.audio.reset()
        if self.thinking:
            self.thinking.pop("phase", None)
            self.thinking.pop("preview", None)
            self.thinking.update(end=time.time(), cancelled=True)
            self.record(self.thinking)
            self.panel.trace.render()
            self.thinking = None

    def close(self):
        self.cancel_processing()
        self.active = False
        self.selection_request = None
        self.decks = []
        self.panel.choices([])
        self.panel.hide()
        self.attach(mw)
        if self.pending and not self.awaiting:
            self.fail(self.pending, "Session closed.")
        self.listen()

    def shutdown(self):
        if self.pending:
            self.fail(self.pending, "Profile closed.")
        self.dead = True
        self.timer.stop()
        self.close()
        self.runtime.closed = True
        self.runtime.stop()
        for hook, cb in self.hooks:
            hook.remove(cb)
        self.store.db.close()
        self.panel.deleteLater()

    def touch(self):
        self.last = time.monotonic()

    def leaving_page(self, new, old):
        if self.active and new != old:
            self.touch()
            self.audio.reset()
            if not self.processing and self.panel.status in ("Transcribing…", "Loading the model…"):
                self.panel.update_text("Listening")
            self.selection_request = None

    def tick(self):
        if self.dead:
            return
        if self.history_dirty:
            self.history_dirty = False
            self.app.view.eval("window.BA?.voiceRefresh()")
        if self.installs:
            self.app.send("voiceProgress", self.downloads())
        if self.visibility_paused:
            if self.can_listen_here():
                self.listen()
            return
        if not self.listening():
            return
        if self.active:
            self.panel.raise_()
            if (
                self.processing
                or self.pending
                or self.audio.loud
                or self.audio.card_audio()
            ):
                self.last = time.monotonic()
            elif self.config["timeout"] and time.monotonic() - self.last > self.config["timeout"]:
                self.close()

    def model_progress(self, *, pcm=None, turn=None):
        epoch = self.epoch

        def progress(loading):
            def paint():
                if self.dead or not self.active or epoch != self.epoch:
                    return
                if turn is not None:
                    if self.thinking is turn:
                        self.panel.update_text("Loading the model…" if loading else "Thinking…")
                elif self.finalizing is pcm or (self.audio.pcm is pcm and not self.processing):
                    self.panel.update_text(
                        "Loading the model…" if loading else "Transcribing…", self.panel.transcript.text()
                    )

            mw.taskman.run_on_main(paint)

        return progress

    def noise_transcript(self, text):
        # Match the entire transcript so "Good, thank you" and requested
        # selections still reach the command parser.
        return not self.selection_request and (normalized(text) in {
            "thank you", "thanks", "thank you thank you", "thanks for watching", "thank you for watching",
        } or text.casefold() in {"[music]", "[silence]", "[background noise]"})

    def preview(self, pcm):
        if self.previewing or self.processing or self.pending:
            return
        provider, _, _, model = self.store.connection("speech")
        if provider != "Local" or not model:
            return
        self.previewing = True
        progress = self.model_progress(pcm=pcm)
        if model == "mac":
            self.panel.update_text("Transcribing…", self.panel.transcript.text())
        epoch = self.epoch
        wave = encode(pcm)
        language = self.config["language"]
        terms = self.speech_terms()

        def done(text):
            self.previewing = False
            if self.dead or epoch != self.epoch:
                return
            finalizing = self.finalizing is pcm
            if self.active and (finalizing or (self.audio.pcm is pcm and not self.processing)):
                text = text.strip()
                if text and not self.noise_transcript(text):
                    self.panel.update_text("Transcribing…", text)
                elif not finalizing:
                    self.panel.update_text("Listening", self.panel.transcript.text())

        self.work(
            lambda: self.runtime.transcribe(model, language, wave, terms=terms, on_loading=progress),
            done,
            lambda _msg: done(""),
        )

    def utterance(self, wav, snapshot=None, *, playback=False):
        if not self.listening():
            return
        # A short, even-volume word can reach the end of speech without
        # triggering the early interruption in Audio.frame.
        if self.active and not playback and (
            self.thinking is not None or (self.pending and self.pending["tool"] == "stats")
        ):
            self.interrupt(keep_audio=True)
        if self.processing or self.pending:
            return
        epoch = self.epoch
        active = self.active
        provider, url, key, model = self.store.connection("speech")
        language = self.config["language"]
        terms = self.speech_terms()
        try:
            wake = self.wake_model() if not active else None
        except ValueError as exc:
            self.audio.stop()
            return self.error(str(exc))
        progress = None
        if active:
            self.finalizing = self.audio.pcm
            progress = self.model_progress(pcm=self.finalizing)
            if provider != "Local" or model == "mac":
                self.panel.update_text("Transcribing…", self.panel.transcript.text())
        self.processing = True

        def transcribe():
            if self.dead or epoch != self.epoch:
                return ""
            if not active:
                return self.runtime.transcribe(wake, language, wav, terms=terms)
            if provider == "Local":
                return self.runtime.transcribe(model, language, wav, terms=terms, on_loading=progress)
            return providers.transcribe(provider, url, key, model, language, wav, terms=terms)

        def done(text="", error=""):
            if epoch != self.epoch or not self.listening():
                return
            self.processing = False
            self.finalizing = None
            if error:
                if not active:
                    self.audio.stop()
                return self.error(error)
            text = text.strip()
            if active:
                if self.noise_transcript(text):
                    self.panel.update_text("Listening")
                    return
                if playback and direct(text, False, language) != ("pause_audio", {}):
                    self.panel.update_text("Listening")
                    return
                if text and snapshot is not None and snapshot != self.snapshot():
                    return self.error("The screen changed. Please repeat the command.")
                if text:
                    self.command(text)
                else:
                    self.panel.update_text("Listening")
            elif (" " + normalized(self.config["phrase"]) + " ") in (" " + normalized(text) + " "):
                self.open()

        self.work(transcribe, done, lambda msg: done(error=msg))

    def record(self, event):
        self.store.log(self.session, event)
        self.history_dirty = True

    def log(self, kind, text):
        if kind == "user":
            self.current_request = text[:240]
        elif kind == "assistant" and self.current_request:
            self.conversation.append((self.current_request, text[:420]))
            self.current_request = ""
        event = dict(kind=kind, text=text)
        self.record(event)
        return event

    def panel_command(self, value):
        """Panel buttons carry fixed labels, independent of the speech locale."""
        if not self.active or (self.pending and self.pending["tool"] != "stats"):
            return
        if value == "Stop":
            return self.interrupt()
        if self.decks and not self.pending and not self.processing:
            self.touch()
            self.panel.add_trace(self.log("user", value), place=False)
            self.selection_request = None
            self.execute("decks", {"query": value.lower()})

    def command(self, text):
        language = providers.language_base(self.config["language"])
        commands = grammar(language)
        words = fold(text)
        interruptible = not self.pending or self.pending["tool"] == "stats"
        if self.active and interruptible and words in commands.interrupt:
            if not self.decks or words != "cancel" or self.processing:
                return self.interrupt()
        if not self.active or self.pending or self.processing:
            return
        self.last = time.monotonic()
        self.panel.add_trace(self.log("user", text), place=False)
        self.panel.update_text("Listening")
        # Keep choices available while resolving a clarification, but only
        # a new proposal can authorize another immediate spoken selection.
        if self.decks and not self.deck_reply_pending:
            self._clear_decks()
        self.deck_reply_pending = False
        replacement = deck_correction(text, bool(self.decks), language)
        if replacement is not None:
            self._clear_decks()
            self.selection_request = None
            if not replacement:
                return
            text = replacement
            words = fold(text)
        choosing = bool(self.decks)
        action = direct(text, choosing, language)
        # "Good" can also be a deck affirmation. On a revealed card it is a grade.
        if (replacement is not None and not action) or (
            choosing and self.current_page() == "review" and mw.reviewer.state == "answer"
        ):
            rating = explicit_rating(text, language)
            if rating:
                action = ("rate", {"rating": rating})
        # A known shortcut in another language must not be reinterpreted as a
        # tool call, deck name or selected card text. Free-form requests still use the controller.
        if language and not action and (words in grammar("").interrupt or direct(text, choosing)):
            return
        selection, self.selection_request = self.selection_request, None
        if selection and not action:
            state, tool, args = selection
            if state != self.snapshot():
                return self.error("The card changed. Ask again.")
            return self.execute(tool, dict(args, selection=text.strip(" .?!")), text)
        if action:
            if choosing and action[0] != "decks":
                self._clear_decks()
            # Keep session controls and replies to an open deck picker local.
            if not self.config.get("instantCommands", True) and action[0] != "close" and not (
                choosing and action[0] == "decks"
            ):
                return self.answer(text, deck_rejected=True) if replacement is not None else self.answer(text)
            return self.execute(*action, text)
        if replacement is not None:
            return self.answer(text, deck_rejected=True)
        if choosing and retry_decks(text, language):
            return self.answer(text)
        if len(self.decks) > 1:
            leaves = [name for _, name in self.decks if normalized(name.split("::")[-1]) == normalized(text)]
            if leaves:
                return self.execute("decks", {"query": text}, text)
        if any(normalized(text) == normalized(name) for _, name in self.decks):
            return self.execute("decks", {"query": text}, text)
        if commands.english and choosing and words.startswith(("under ", "no ", "i meant ", "the one under ")):
            return self.execute("decks", {"query": text}, text)
        if commands.english:
            query = study_stats.spoken_query(text, study_stats.study_day(mw.col))
            if query:
                return self.execute("stats", query, text)
        self.answer(text)

    def answer(self, text, *, stats=None, deck_rejected=False):
        provider, url, key, model = self.store.connection("controller")
        budget = self.store.thinking_budget()["value"]
        epoch, snapshot = self.epoch, self.snapshot()
        try:
            state = self.context(text, stats=stats, deck_rejected=deck_rejected)
        except Exception:
            return self.error("Couldn’t read the current screen. Try the command again.")
        if self.recent and not stats and not deck_rejected:
            state["recent"] = [
                (e["tool"], e["status"]) for e in self.recent if self.allowed(e["tool"])
            ]
        history = () if deck_rejected else tuple(self.conversation)
        tools = [k for k in LABELS if self.allowed(k)]
        if deck_rejected:
            tools = [tool for tool in tools if tool not in ("decks", "find_deck", "start")]
        rating = explicit_rating(text, self.config["language"])
        if state.get("retry_deck_search"):
            tools = ["decks"]
        elif rating and state.get("side") == "answer" and rating in state["ratings"]:
            tools = ["rate"] if self.allowed("rate") else []
            state["ratings"] = [rating]
        elif rating:
            tools = []
        else:
            # Never offer a grade the execution guard would reject.
            tools = [tool for tool in tools if tool != "rate"]
        shortcut = direct(text, False, self.config["language"])
        if shortcut and shortcut[0] == "set_size":
            tools = ["set_size"] if self.allowed("set_size") else []
        if shortcut == ("browser_open", {}):
            tools = ["browser_open"] if self.allowed("browser_open") else []
        if stats:
            if not self.allowed("stats"):
                return
            tools = []

        self.processing = True
        model_label = (
            self.runtime.catalog().get(model, {}).get("name", model)
            if provider == "Local"
            else model
        )
        initial_step = f"Context · {state['page']}" + (
            f" · {len(self.decks)} deck options" if self.decks else ""
        )
        self.thinking = dict(
            kind="thinking",
            text="Thinking",
            model=f"{provider} · {model_label}",
            steps=[initial_step],
        )
        self.record(self.thinking)
        self.panel.add_trace(self.thinking, place=False)
        self.panel.update_text("Thinking…")

        last_emit = 0.0
        last_thought = 0.0

        def add_step(step):
            if step not in turn["steps"]:
                turn["steps"].append(step)

        def on_thinking(reasoning):
            nonlocal last_thought
            if self.dead or epoch != self.epoch or not reasoning:
                return
            now = time.monotonic()
            if now - last_thought < 0.08:
                return
            last_thought = now

            def paint_thought():
                if self.dead or epoch != self.epoch or self.thinking is not turn:
                    return
                turn["thinking_text"] = reasoning
                add_step("Reasoning received")
                self.panel.trace.render(place=False)
                self.panel.place(animate=False)

            mw.taskman.run_on_main(paint_thought)

        def progress(reply, tool):
            nonlocal last_emit
            if self.dead or epoch != self.epoch:
                return False
            now = time.monotonic()
            if now - last_emit < 0.07 or not (reply or tool):
                return True
            last_emit = now

            def paint():
                if self.dead or epoch != self.epoch or self.thinking is not turn:
                    return
                if tool in LABELS:
                    turn.pop("preview", None)
                    turn["phase"] = LABELS[tool] + "…"
                    add_step(f"Tool call · {LABELS[tool]}")
                elif reply:
                    turn["preview"] = reply
                    add_step("Streaming reply")
                    if self.panel.status != "Replying…":
                        self.panel.update_text("Replying…")
                self.panel.trace.render(place=False)
                self.panel.place(animate=False)

            mw.taskman.run_on_main(paint)
            return True

        turn = self.thinking
        model_progress = self.model_progress(turn=turn)

        def run():
            if self.dead or epoch != self.epoch:
                return
            base, secret = self.runtime.start(model, on_loading=model_progress) if provider == "Local" else (url, key)
            if self.dead or epoch != self.epoch:
                return
            try:
                return providers.control(
                    provider, base, secret, model, text, state, tools,
                    progress=progress, on_thinking=on_thinking, budget=budget, history=history,
                )
            except providers.InvalidCommand:
                if stats:
                    return "reply", {"text": stats}
                return "reply", {"text": "I didn’t catch that. Could you repeat the command?"}

        def done(result=None, error=None):
            if not self.active or epoch != self.epoch or not self.check_visibility():
                return
            if self.thinking:
                self.thinking.pop("phase", None)
                self.thinking.pop("preview", None)
                if error:
                    self.thinking["result"] = f"Error · {error}"
                    self.thinking["steps"].append(f"Error · {error}")
                elif result:
                    outcome = "Reply" if result[0] == "reply" else LABELS.get(result[0], result[0])
                    self.thinking["result"] = outcome
                    self.thinking["steps"].append(f"Result · {outcome}")
                self.thinking["end"] = time.time()
                self.record(self.thinking)
                self.panel.trace.render()
                self.thinking = None
            self.processing = False
            if error and stats:
                return self.respond(stats)
            if error:
                self.recent.clear()
                return self.error(error)
            if snapshot != self.snapshot():
                return self.error("The screen changed. Please repeat the command.")
            if result[0] in ("ask", "search"):
                try:
                    check_lookup(*result, text)
                except ValueError as exc:
                    return self.fail(self.begin(*result), exc)
            if result[0] == "show" and not grammar(providers.language_base(self.config["language"])).mentions_show(text):
                return self.respond("Do you want me to reveal the card, or answer a question?")
            if result[0] == "reply" and state.get("retry_deck_search"):
                self._clear_decks(selected="no")
            self.execute(*result, text)

        self.work(run, done, lambda msg: done(error=msg))

    def respond(self, text):
        self.panel.add_trace(self.log("assistant", text), place=False)
        self.panel.update_text("Listening")

    def error(self, text):
        if self.dead:
            return
        if self.active:
            self.panel.add_trace(self.log("error", text), place=False)
            self.panel.update_text("Error")
        else:
            self.app.message(text)

    def begin(self, name, args):
        entry = dict(kind="tool", label=LABELS[name], tool=name, status="running", parameters=args)
        self.recent.append(entry)
        self.pending = entry
        self.record(entry)
        self.panel.calls.add(entry, place=False)
        self.panel.add_trace(entry, place=False)
        if self.active:
            self.panel.update_text(entry["label"] + "…")
        else:
            self.panel.refresh()
        return entry

    def finish(self, entry, detail="", *, failed=False, display=False, answered=False):
        if self.dead or (entry.get("status") != "running" and not (failed and entry.get("status") == "done")):
            return
        if self.pending is entry:
            self.pending = self.awaiting = None
        entry.update(status="failed" if failed else "done", end=time.time(), detail=str(detail))
        if entry["tool"] == "decks":
            self.deck_reply_pending = bool(not failed and entry.get("options"))
        if answered:
            entry["answered"] = True
        self.record(entry)
        if self.active and (failed or (self.panel.calls.entries and self.panel.calls.entries[0] is entry)):
            self.last = time.monotonic()
            if not failed and display and detail:
                entry["answered"] = True
                self.panel.add_trace(self.log("assistant", str(detail)), place=False)
            else:
                self.panel.trace.render(place=False)
            self.panel.calls.render(place=False)
            self.panel.update_text("Error" if failed else "Listening")
        else:
            self.panel.refresh()

    def fail(self, entry, exc):
        self.finish(entry, str(exc), failed=True)

    def undo_button(self, event=None):
        if event is not None and event.get("tool") == "set_flag":
            return self.revert_flag_event(event.get("id"), live_entry=event)
        if not self.pending and not self.processing:
            self.execute("undo", {}, undo_target=event.get("tool") if event else None)
