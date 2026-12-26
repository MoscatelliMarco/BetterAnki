"""Protocol and persistence checks, independent of Qt and real accounts."""

import hashlib
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch, MagicMock

voice = types.ModuleType("voice")
voice.__path__ = [str(Path(__file__).resolve().parents[1] / "betteranki" / "voice")]
sys.modules["voice"] = voice
from voice import providers as api, runtime, store  # noqa: E402


class Providers(unittest.TestCase):
    def test_controller_routes(self):
        for provider, base in api.CONTROLLERS.items():
            base = base or "http://localhost:9000/v1"
            for name, args in [
                ("show", {}),
                ("decks", {"query": "Italian"}),
                ("decks", {"query": "languages", "suggestions": ["Italian", "Portuguese"]}),
                ("find_deck", {}),
                ("browser_scroll", {"direction": "down", "amount": "small"}),
                ("scroll", {"direction": "up", "amount": "top"}),
                ("ask", {"provider": "Claude", "scope": "answer"}),
                ("search", {"selection": "stack", "scope": "selection"}),
                ("rate", {"rating": "good"}),
                ("replay_audio", {}),
                ("pause_audio", {}),
                ("get_flag", {}),
                ("set_flag", {"color": "none", "if_flag": "blue"}),
                ("mark_card", {"action": "mark"}),
                ("bury_card", {"if_flag": "flagged"}),
                ("get_settings", {"name": "passFail"}),
                ("update_settings", {"name": "passFail", "value": "true"}),
                ("stats", {}),
                ("undo", {}),
            ]:
                with (
                    self.subTest(provider=provider, name=name),
                    patch.object(api.requests, "request") as http,
                ):

                    def respond(method, url, **kw):
                        self.assertFalse(kw["allow_redirects"])
                        response = MagicMock(status_code=200)
                        if url.endswith("/show"):
                            data = {"capabilities": ["tools"]}
                        elif provider == "Claude":
                            self.assertEqual(kw["headers"]["x-api-key"], "token")
                            self.assertEqual(url, base + "/messages")
                            data = {
                                "content": [
                                    {"type": "text", "text": "extra prose"},
                                    {"type": "tool_use", "name": name, "input": args},
                                ]
                            }
                        else:
                            self.assertEqual(kw["headers"]["Authorization"], "Bearer token")
                            ollama = provider == "Ollama"
                            self.assertEqual(url, base + ("/chat" if ollama else "/chat/completions"))
                            msg = {
                                "content": "extra prose",
                                "tool_calls": [
                                    {
                                        "function": {
                                            "name": name,
                                            "arguments": args if ollama else json.dumps(args),
                                        }
                                    }
                                ],
                            }
                            data = {"message": msg} if ollama else {"choices": [{"message": msg}]}
                        response.json.return_value = data
                        return response

                    http.side_effect = respond
                    state = {"side": "question"}
                    if "suggestions" in args:
                        state["available_decks"] = ["Italian", "Portuguese", "Algebra"]
                    self.assertEqual(
                        api.control(
                            provider, base, "token", "model", "command", state, [name]
                        ),
                        (name, args),
                    )
                    payload = http.call_args.kwargs["json"]
                    self.assertEqual(len(payload["tools"]), 1)
                    self.assertEqual(
                        [x["content"] for x in payload["messages"] if x["role"] == "user"], ["command"]
                    )

    def test_models(self):
        for provider, base in api.CONTROLLERS.items():
            if provider == "Local":
                continue
            with self.subTest(provider=provider), patch.object(api, "request") as request:
                ollama = provider == "Ollama"
                request.return_value = (
                    {"models": [{"name": "m"}]} if ollama else {"data": [{"id": "models/m"}]}
                )
                self.assertEqual(api.list_models(provider, base or "https://example.org", "key"), ["m"])
                self.assertTrue(request.call_args.args[0].endswith("/tags" if ollama else "/models"))

    def test_speech_model_catalogs(self):
        with patch.object(api, "list_models", return_value=["whisper-1", "other"]):
            self.assertEqual(api.speech_models("OpenAI", "url", "key"), ["whisper-1"])
            self.assertEqual(api.speech_models("Custom", "url", "key"), ["whisper-1", "other"])
        with patch.object(api.requests, "request") as http:
            http.return_value.status_code = 200
            self.assertEqual(api.speech_models("Deepgram", "", "key"), api.SPEECH["Deepgram"])
            self.assertEqual(http.call_args.args, ("GET", "https://api.deepgram.com/v1/auth/token"))
            self.assertEqual(http.call_args.kwargs["headers"]["Authorization"], "Token key")
            http.return_value.status_code = 400
            http.return_value.text = '{"error":{"status":"INVALID_ARGUMENT","message":"Missing audio"}}'
            http.return_value.json.return_value = json.loads(http.return_value.text)
            self.assertEqual(api.speech_models("Google Cloud", "", "key"), api.SPEECH["Google Cloud"])
            self.assertNotIn("audio", http.call_args.kwargs["json"])
            http.return_value.text = '{"error":{"details":[{"reason":"API_KEY_INVALID"}]}}'
            with self.assertRaisesRegex(ValueError, "denied access"):
                api.speech_models("Google Cloud", "", "bad")
            http.return_value.status_code = 401
            with self.assertRaisesRegex(ValueError, "denied access"):
                api.speech_models("Deepgram", "", "bad")

    def test_speech(self):
        for provider, model in (
            ("OpenAI", "gpt-4o-mini-transcribe"),
            ("Deepgram", "nova-3"),
            ("Deepgram", "nova-2"),
            ("Google Cloud", "latest_short"),
            ("Custom", "whisper-1"),
        ):
            with self.subTest(provider=provider, model=model), patch.object(api.requests, "request") as http:
                result = {"alternatives": [{"transcript": "hello"}]}
                data = {"text": "hello"}
                if provider == "Deepgram":
                    data = {"results": {"channels": [result]}}
                if provider == "Google Cloud":
                    data = {"results": [result]}
                http.return_value.status_code = 200
                http.return_value.json.return_value = data
                self.assertEqual(
                    api.transcribe(provider, "https://example.org", "token", model, "en-US", b"clip",
                                   terms=api.expand_deck_terms(["Languages::German", "Knowledge Base::SWE::Python"])),
                    "hello",
                )
                self.assertEqual(http.call_count, 1)
                self.assertNotIn("token", http.call_args.args[1])
                keys = {"Google Cloud": "X-Goog-Api-Key"}
                self.assertIn("token", http.call_args.kwargs["headers"][keys.get(provider, "Authorization")])
                if provider == "Deepgram":
                    expected_key = "keyterm" if model == "nova-3" else "keywords"
                    terms = [v for k, v in http.call_args.kwargs["params"] if k == expected_key]
                    self.assertIn("deck", terms)
                    self.assertIn("study page", terms)
                    self.assertIn("flashcards", terms)
                    self.assertIn("LLM", terms)
                    self.assertIn("German", terms)
                    self.assertIn("Python", terms)
                elif provider == "Google Cloud":
                    phrases = http.call_args.kwargs["json"]["config"]["speechContexts"][0]["phrases"]
                    self.assertIn("decks", phrases)
                    self.assertIn("deck page", phrases)
                    self.assertIn("LLM", phrases)
                    self.assertIn("German", phrases)
                else:
                    prompt = http.call_args.kwargs["data"]["prompt"]
                    self.assertIn("flashcard", prompt)
                    self.assertIn("study page", prompt)
                    self.assertIn("LLM", prompt)
                    self.assertIn("German", prompt)

    def test_named_deck_request_routes_away_from_find_deck(self):
        for utterance, expect_find_deck in [
            ("I said to open the knowledge base deck.", False),
            ("Open the German deck.", False),
            ("Study my Italian deck", False),
            ("Find a deck", True),
            ("Open deck finder", True),
        ]:
            with self.subTest(utterance=utterance), patch.object(api.requests, "request") as http:
                http.return_value.status_code = 200
                http.return_value.json.return_value = {
                    "choices": [{"message": {"tool_calls": [
                        {"function": {"name": "decks", "arguments": '{"query":"German"}'}}
                    ]}}]
                }
                api.control("OpenAI", api.CONTROLLERS["OpenAI"], "k", "m", utterance, {}, ["decks", "find_deck"])
                sent = [t["function"]["name"] for t in http.call_args.kwargs["json"]["tools"]]
                self.assertEqual("find_deck" in sent, expect_find_deck)

    def test_stream_extracts_reasoning_separately(self):
        chunks = [
            {"choices": [{"delta": {"reasoning_content": "Check deck"}}]},
            {"choices": [{"delta": {"content": "<think>Verify</think>Sure."},"finish_reason": "stop"}]},
        ]
        response = MagicMock(status_code=200, headers={"Content-Type": "text/event-stream"})
        response.iter_lines.return_value = [b"data: " + json.dumps(chunk).encode() for chunk in chunks]
        seen_visible, seen_thought = [], []
        result = api.stream_result(
            response, "OpenAI",
            lambda text, _tool: seen_visible.append(text),
            on_thinking=seen_thought.append,
        )
        self.assertEqual(seen_visible[-1], "Sure.")
        self.assertIn("Check deck", seen_thought[-1])
        self.assertIn("Verify", seen_thought[-1])
        self.assertEqual(result["choices"][0]["message"]["content"], "<think>Verify</think>Sure.")

    def test_conversation_stream_and_interruption(self):
        chunks = [
            {"choices": [{"delta": {"content": "Yes,"}}]},
            {"choices": [{"delta": {"content": " I can."}, "finish_reason": "stop"}]},
        ]
        response = MagicMock(status_code=200, headers={"Content-Type": "text/event-stream"})
        response.iter_lines.return_value = [b"data: " + json.dumps(chunk).encode() for chunk in chunks]
        seen = []
        with patch.object(api.requests, "request", return_value=response) as http:
            result = api.control(
                "OpenAI", api.CONTROLLERS["OpenAI"], "token", "m", "Can you answer me?",
                {}, ["show"], lambda text, tool: seen.append(text)
            )
            self.assertNotIn("tools", http.call_args.kwargs["json"])
        self.assertEqual(seen, ["Yes,", "Yes, I can."])
        self.assertEqual(result, ("reply", {"text": "Yes, I can."}))
        with self.assertRaisesRegex(ValueError, "Cancelled"):
            api.stream_result(response, "OpenAI", lambda *_: False)
        response.iter_lines.return_value = response.iter_lines.return_value[:1]
        with self.assertRaisesRegex(ValueError, "ended early"):
            api.stream_result(response, "OpenAI", lambda *_: True)

    def test_streamed_tool_fragments(self):
        response = MagicMock()
        response.iter_lines.return_value = [
            json.dumps(chunk).encode() for chunk in [
                {"type": "content_block_start", "index": 0, "content_block": {"type": "tool_use", "name": "decks"}},
                {"type": "content_block_delta", "index": 0, "delta": {"type": "input_json_delta", "partial_json": '{"query":'}},
                {"type": "content_block_delta", "index": 0, "delta": {"type": "input_json_delta", "partial_json": '"Italian"}'}},
                {"type": "message_stop"},
            ]
        ]
        result = api.stream_result(response, "Claude", lambda *_: True)
        self.assertEqual(json.loads(result["content"][-1]["input"]), {"query": "Italian"})
        response.iter_lines.return_value = [
            b'{"message":{"content":"Hello"},"done":false}',
            b'{"message":{"content":"!"},"done":true}',
        ]
        self.assertEqual(api.stream_result(response, "Ollama", lambda *_: True)["message"]["content"], "Hello!")

    def test_ollama_template_fallback(self):
        def command(content):
            with patch.object(
                api, "request", side_effect=[{"capabilities": ["tools"]}, {"message": {"content": content}}]
            ):
                return api.control("Ollama", api.CONTROLLERS["Ollama"], "", "m", "cmd", {}, ["stats"])

        tagged = '<tool_call>{"name":"stats","arguments":{}}</tool_call>'
        self.assertEqual(command(tagged), ("stats", {}))
        self.assertEqual(command("<think>private</think>Reply"), ("reply", {"text": "Reply"}))
        for invalid in [tagged * 2, tagged.replace("stats", "undo"), "<think>not finished"]:
            with self.assertRaises(ValueError):
                command(invalid)

    def test_invalid_calls(self):
        for calls in [
            [("tags", {})],
            [("mcp", {})],
            [("select", {"selection": "x"})],
            [("rate", {})],
            [("show", {"code": "x"})],
            [("show", {}), ("show", {})],
            [("rate", {"rating": "okay"})],
            [("scroll", {"direction": "down", "amount": "huge"})],
        ]:
            with patch.object(api, "request") as request, self.assertRaises(ValueError):
                request.return_value = {
                    "choices": [
                        {
                            "message": {
                                "tool_calls": [
                                    {"function": {"name": name, "arguments": args}} for name, args in calls
                                ]
                            }
                        }
                    ]
                }
                api.control("OpenAI", api.CONTROLLERS["OpenAI"], "", "m", "cmd", {}, ["rate", "show"])
        with (
            patch.object(api, "request", return_value={"capabilities": ["chat"]}),
            self.assertRaises(ValueError),
        ):
            api.control("Ollama", api.CONTROLLERS["Ollama"], "", "m", "cmd", {}, ["show"])
        for url in ("http://example.org", "https://user:pass@example.org", "https://example.org?token=key"):
            with self.assertRaises(ValueError):
                api.endpoint(url)
        with patch.object(api.requests, "request") as http:
            http.return_value.status_code = 200
            http.return_value.json.return_value = {"choices": [{"finish_reason": "stop", "message": {"content": "Hi"}}]}
            self.assertEqual(
                api.control("Local", "http://127.0.0.1:9000/v1", "k", "bot", "hi", {}, []),
                ("reply", {"text": "Hi"}),
            )
            self.assertEqual(
                http.call_args.kwargs["json"]["chat_template_kwargs"], {"enable_thinking": False}
            )
        with patch.object(api.requests, "request") as http:
            http.return_value.status_code = 400
            http.return_value.text = '{"error":"exceed_context_size_error"}'
            with self.assertRaisesRegex(ValueError, "ran out of context"):
                api.request("http://127.0.0.1:9000/v1/chat/completions", "", "Local", json={})
        with patch.object(api.requests, "request") as http:
            http.return_value.status_code = 401
            with self.assertRaisesRegex(ValueError, "denied access"):
                api.request("https://example.org", "key", "Custom")
            self.assertEqual(http.call_count, 1)


class Local(unittest.TestCase):
    def test_profile(self):
        with tempfile.TemporaryDirectory() as folder:
            a = store.Store(folder)
            a.change("controller", "OpenAI")
            a.change("controller/OpenAI/key", "private-value")
            a.change("controller/OpenAI/model", "one")
            a.change("controller", "Claude")
            a.change("controller/Claude/key", "second-key")
            a.change("speech", "OpenAI")
            self.assertFalse(a.connection("speech")[2])
            a.change("tool/stats", False)
            event = {"kind": "tool", "status": "running"}
            a.log("session", event)
            event["status"] = "done"
            a.log("session", event)
            a.db.close()
            b = store.Store(folder)
            self.assertEqual(b.connection("controller")[2], "second-key")
            b.change("controller", "OpenAI")
            self.assertEqual(b.connection("controller")[2:], ("private-value", "one"))
            self.assertNotIn("private-value", json.dumps(b.public()))
            self.assertFalse(b.permissions["stats"])
            self.assertEqual(b.config["panelStyle"], "solid")
            b.change("panelStyle", "transparent")
            self.assertEqual(b.config["panelStyle"], "transparent")
            with self.assertRaises(ValueError):
                b.change("panelStyle", "glass")
            self.assertNotIn("Apple Speech", b.public()["providers"]["speech"])
            self.assertTrue(b.public()["access"]["get_settings"])
            self.assertFalse(b.public()["access"]["update_settings"])
            self.assertEqual(b.history(), [dict(event, session="session")])
            b.db.close()

    def test_legacy_migration(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / ".betteranki-voice"
            path.mkdir(mode=0o700)
            (path / "settings.json").write_text(
                json.dumps(
                    {
                        "options": {"speech": "Apple Speech", "questions": True, "answers": True},
                        "tools": {"settings": True},
                    }
                ),
                "utf8",
            )
            s = store.Store(folder)
            try:
                self.assertEqual(s.config["speech"], "Local")
                self.assertNotIn("questions", s.config)
                self.assertNotIn("answers", s.config)
                self.assertTrue(s.permissions["get_settings"])
                self.assertTrue(s.permissions["update_settings"])
                if runtime.MAC:
                    self.assertEqual(s.profile("speech", "Local")["model"], "mac")
            finally:
                s.db.close()

    def test_endpoint_and_profile_isolation(self):
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            a, b = store.Store(first), store.Store(second)
            try:
                a.change("controller", "Custom")
                a.change("controller/Custom/url", "https://example.org/v1")
                a.change("controller/Custom/key", "secret")
                a.change("controller/Custom/model", "model")
                a.log("first", {"kind": "user", "text": "Hello"})
                a.change("controller/Custom/url", "https://another.example.org/v1")
                self.assertEqual(a.connection("controller")[2:], ("", ""))
                self.assertEqual(b.history(), [])
                self.assertNotEqual(b.config["controller"], "Custom")
                with self.assertRaises(ValueError):
                    a.change("speech/Local/model", "q4")
                with self.assertRaises(ValueError):
                    a.change("phrase", "!!")
            finally:
                a.db.close()
                b.db.close()

    def test_catalog(self):
        with tempfile.TemporaryDirectory() as folder:
            rt = runtime.Runtime(folder)
            models = rt.catalog()
            keys = list(models)
            if runtime.MAC:
                self.assertEqual(keys[0], "mac")
            controllers = []
            downloadable_speech = []
            for model in models.values():
                self.assertTrue(model["description"])
                if model.get("builtin"):
                    self.assertTrue(model["ready"])
                    continue
                self.assertFalse(model["ready"])
                for code in model["codes"].split():
                    self.assertRegex(code, r"^[A-Z]{2}$")
                if model["kind"] == "controller":
                    controllers.append(model["size"] / 1e9)
                elif not model.get("approximate"):
                    downloadable_speech.append(model["size"] / 1e9)
                    self.assertLess(model["size"], 1.1e9)
            self.assertEqual(len(controllers), 4)
            self.assertEqual(len(downloadable_speech), 3)
            for size, (low, high) in zip(controllers, [(0.5, 1), (1, 2), (3, 4), (4, 8)]):
                self.assertTrue(low <= size <= high)
            # Removing a model deletes both finished file and .part file.
            target = rt.file("base")
            target.write_bytes(b"data")
            target.with_suffix(".part").write_bytes(b"part")
            rt.remove("base")
            self.assertFalse(target.exists())
            self.assertFalse(target.with_suffix(".part").exists())
            with self.assertRaises(ValueError):
                rt.remove("mac")

    def test_fluid_model_lifecycle(self):
        with tempfile.TemporaryDirectory() as folder:
            rt = runtime.Runtime(folder)
            worker = Path(folder) / "BetterAnkiTranscriber"
            worker.touch()
            expected = {"parakeet-ultra": 25, "cohere-2": 14, "cohere-2-nano": 14}
            with patch.object(runtime, "FLUID_WORKER", worker), patch.object(runtime, "FLUID_SUPPORTED", True):
                catalog = rt.catalog()
                for name, count in expected.items():
                    self.assertEqual(len(catalog[name]["codes"].split()), count)
                    self.assertTrue(catalog[name]["approximate"])
                    self.assertFalse(rt.available(name))
                    with patch.object(runtime.subprocess, "Popen") as start:
                        process = start.return_value.__enter__.return_value
                        process.communicate.return_value = (None, b"")
                        process.returncode = 0
                        process.poll.return_value = 0
                        rt.install(name, lambda _progress: None)
                        start.assert_called_once()
                        self.assertEqual(
                            start.call_args.args[0], [worker, "install", name, rt.fluid_directory(name), ""]
                        )
                    self.assertTrue(rt.available(name))
                    rt.remove(name)
                    self.assertFalse(rt.available(name))
                with patch.object(runtime.subprocess, "Popen") as start:
                    process = start.return_value.__enter__.return_value
                    process.communicate.return_value = (None, b"detail\nFluidAudio: Boom.\n")
                    process.returncode = 1
                    process.poll.return_value = 1
                    with self.assertRaisesRegex(ValueError, "FluidAudio: Boom."):
                        rt.install("cohere-2", lambda _progress: None)
                self.assertFalse(rt.available("cohere-2"))
                profile = store.Store(folder)
                try:
                    for name in expected:
                        profile.change("speech/Local/model", name)
                        self.assertEqual(profile.connection("speech")[3], name)
                finally:
                    profile.db.close()
            with patch.object(runtime, "FLUID_SUPPORTED", False):
                catalog = rt.catalog()
                for name in expected:
                    self.assertNotIn(name, catalog)

    def test_resume_and_verify(self):
        item = dict(url="https://example.org", sha=hashlib.sha256(b"abcdef").hexdigest(), size=6)
        with tempfile.TemporaryDirectory() as folder, patch.object(runtime.requests, "get") as get:
            file = Path(folder) / "model.part"
            file.write_bytes(b"abc")
            r = get.return_value.__enter__.return_value
            r.status_code = 206
            r.headers = {"Content-Range": "bytes 3-5/6"}
            r.iter_content.return_value = [b"def"]
            runtime.download(item, file, lambda n: None)
            self.assertEqual(get.call_args.kwargs["headers"], {"Range": "bytes=3-"})
            self.assertEqual(file.read_bytes(), b"abcdef")
            r.status_code = 200
            r.iter_content.return_value = [b"abcdef"]
            with self.assertRaises(ValueError):
                runtime.download(dict(item, sha="wrong"), file, lambda n: None)


if __name__ == "__main__":
    unittest.main()
