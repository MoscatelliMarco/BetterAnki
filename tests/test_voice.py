"""Protocol and persistence checks, independent of Qt and real accounts."""

import hashlib
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import tempfile
import threading
import types
import unittest
from unittest.mock import patch, MagicMock

voice = types.ModuleType("voice")
voice.__path__ = [str(Path(__file__).resolve().parents[1] / "betteranki" / "voice")]
sys.modules["voice"] = voice
from voice import providers as api, runtime, store, study_stats  # noqa: E402


class Providers(unittest.TestCase):
    def test_instant_commands_default_and_persistence(self):
        with tempfile.TemporaryDirectory() as folder:
            s = store.Store(folder)
            self.assertTrue(s.public()["options"]["instantCommands"])
            s.change("instantCommands", False)
            s.db.close()
            reopened = store.Store(folder)
            self.assertFalse(reopened.public()["options"]["instantCommands"])
            reopened.db.close()

    def test_visible_only_default_and_persistence(self):
        with tempfile.TemporaryDirectory() as folder:
            s = store.Store(folder)
            self.assertTrue(s.public()["options"]["visibleOnly"])
            s.change("visibleOnly", False)
            s.db.close()
            reopened = store.Store(folder)
            self.assertFalse(reopened.config["visibleOnly"])
            reopened.db.close()

    def test_legacy_full_screen_opt_out_only_migrates_on_mac(self):
        for platform in ("darwin", "win32", "linux"):
            with tempfile.TemporaryDirectory() as folder, patch.object(store.sys, "platform", platform):
                path = Path(folder) / ".betteranki-voice"
                path.mkdir()
                (path / "settings.json").write_text(json.dumps({"options": {"activeSpaceOnly": False}}))
                s = store.Store(folder)
                self.assertEqual(s.config["visibleOnly"], platform != "darwin")
                self.assertNotIn("activeSpaceOnly", s.config)
                s.db.close()

    def test_budget_discovery_and_persistence(self):
        rows = [
            {"id": "vendor/chat", "supported_parameters": ["tools"]},
            {"id": "vendor/reasoner", "reasoning": {"supported_efforts": ["high", "low"], "mandatory": True}},
            {"id": "vendor/tokens", "reasoning": {"supports_max_tokens": True}},
        ]
        with tempfile.TemporaryDirectory() as folder, patch.object(api, "request", return_value={"data": rows}):
            s = store.Store(folder)
            s.change("controller", "OpenRouter")
            choices = {}
            api.list_models("OpenRouter", api.CONTROLLERS["OpenRouter"], "key", budgets=choices)
            s.update_budgets("OpenRouter", choices)
            self.assertEqual(choices["vendor/chat"], ())
            self.assertIn("2048", choices["vendor/tokens"])
            self.assertEqual(choices["vendor/reasoner"], ("low", "high"))
            s.change("controller/OpenRouter/model", "vendor/reasoner")
            with self.assertRaises(ValueError):
                s.change("controller/OpenRouter/thinking", "none")
            s.change("controller/OpenRouter/thinking", "low")
            s.change("controller/OpenRouter/model", "vendor/chat")
            self.assertFalse(s.public()["thinking"]["options"])
            self.assertFalse(s.thinking_budget()["value"])
            s.change("controller/OpenRouter/model", "vendor/reasoner")
            s.db.close()
            s = store.Store(folder)
            self.assertEqual(s.thinking_budget()["value"], "low")
            s.change("controller/OpenRouter/thinking", "")
            self.assertFalse(s.thinking_budget()["value"])
            s.update_budgets("OpenRouter", choices)
            s.change("controller/OpenRouter/thinking", "high")
            s.update_budgets("OpenRouter", {"vendor/reasoner": ("low",)})
            s.db.close()
            s = store.Store(folder)
            self.assertFalse(s.thinking_budget()["value"])
            s.change("controller", "Local")
            s.change("controller/Local/model", "q4")
            self.assertEqual(s.thinking_budget()["value"], "none")
            s.change("controller/Local/thinking", "512")
            s.change("controller/Local/model", "lfm")
            self.assertFalse(s.thinking_budget()["options"])
            with self.assertRaises(ValueError):
                s.change("controller/Local/thinking", "512")
            s.db.close()

    def test_budget_capabilities(self):
        choices = api.thinking.choices
        self.assertEqual(choices("OpenAI", "gpt-4.1-mini", {}), ())
        self.assertEqual(choices("OpenAI", "o4-mini-2025-04-16", {}), ("low", "medium", "high"))
        self.assertEqual(choices("Custom", "unknown", {}), ())
        self.assertEqual(choices("OpenRouter", "unknown", {"reasoning": {"supported": False}}), ())
        self.assertEqual(choices("OpenRouter", "unknown", {"reasoning": {"mandatory": True}}), ())
        self.assertEqual(choices("Claude", "claude-sonnet-4-6", {
            "capabilities": {"thinking": {"supported": False}}
        }), ())
        self.assertEqual(choices("Claude", "m", {"capabilities": {
            "thinking": {"supported": True, "types": {"adaptive": {"supported": True}}},
            "effort": {"high": {"supported": True}, "max": {"supported": False}},
        }}), ("high",))

    def test_ollama_model_levels(self):
        with patch.object(api, "request", side_effect=[
            {"models": [{"name": "first"}, {"name": "second"}]},
            {"thinking": {"values": [False, "medium", "high"]}},
        ]) as request:
            choices = {}
            api.list_models("Ollama", api.CONTROLLERS["Ollama"], "", budgets=choices, selected="second")
            self.assertEqual(request.call_args.kwargs["json"], {"model": "second"})
            self.assertEqual(choices, {"second": ("none", "medium", "high")})

    def test_budget_requests(self):
        for provider, model, value, expected in (
            ("Local", "bot", "", dict(chat_template_kwargs={"enable_thinking": False}, max_tokens=768)),
            ("Local", "q4", "512", dict(chat_template_kwargs={"enable_thinking": True},
                                        reasoning_budget_tokens=512, max_tokens=1280)),
            ("OpenAI", "o4-mini", "low", dict(reasoning_effort="low")),
            ("OpenRouter", "vendor/m", "high", dict(reasoning={"effort": "high"})),
            ("OpenRouter", "vendor/m", "2048", dict(reasoning={"max_tokens": 2048})),
            ("Claude", "m", "1024", dict(thinking={"type": "enabled", "budget_tokens": 1024}, max_tokens=2048)),
            ("Claude", "m", "low", dict(thinking={"type": "adaptive"}, output_config={"effort": "low"})),
            ("Gemini", "gemini-2.5-flash", "none", dict(reasoning_effort="none")),
            ("DeepSeek", "deepseek-v4-pro", "max", dict(thinking={"type": "enabled"}, reasoning_effort="max")),
            ("Kimi", "kimi-k2.5", "none", dict(thinking={"type": "disabled"})),
            ("Ollama", "m", "none", dict(think=False)),
            ("Ollama", "m", "high", dict(think="high")),
            ("Custom", "m", "medium", dict(reasoning_effort="medium")),
        ):
            msg = {"content": "OK"}
            data = dict(content=[dict(type="text", text="OK")], choices=[dict(message=msg)], message=msg)
            with self.subTest(provider=provider, value=value), patch.object(api, "request", return_value=data) as req:
                api.control(provider, api.CONTROLLERS[provider] or "http://localhost:9000/v1",
                            "", model, "question", {}, [], budget=value)
                payload = req.call_args.kwargs["json"]
                for key, setting in expected.items():
                    self.assertEqual(payload[key], setting)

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
                ("set_flag", {"color": "red", "mode": "toggle"}),
                ("mark_card", {"action": "mark"}),
                ("bury_card", {"if_flag": "flagged"}),
                ("set_size", {"size": "increase"}),
                ("set_size", {"size": "decrease"}),
                ("set_size", {"size": "xl"}),
                ("get_settings", {"name": "passFail"}),
                ("update_settings", {"name": "passFail", "value": "true"}),
                ("stats", {}),
                ("stats", {"metric": "ratings", "start": "2026-03-01", "end": "2026-03-14", "group_by": "week"}),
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
                    state = {"side": "answer" if name == "rate" else "question"}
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

    def test_deepseek_streamed_grade_and_history(self):
        state = {"side": "answer", "ratings": ["again", "hard", "good", "easy"]}
        history = (("What is a stack?", "Last in, first out."), ("Example?", "A pile of plates."))
        response = MagicMock(status_code=200, headers={"Content-Type": "text/event-stream"})
        response.iter_lines.return_value = [
            b'data: {"choices":[{"delta":{"reasoning_content":"identifying grade"}}]}',
            b'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"function":{"name":"rate","arguments":"{"}}]}}]}',
            b'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"function":{"arguments":"\\"rating\\":\\"Good\\"}"}}]},"finish_reason":"tool_calls"}]}',
        ]
        with patch.object(api.requests, "request", return_value=response) as http:
            result = api.control("DeepSeek", api.CONTROLLERS["DeepSeek"], "token", "model",
                                 "Give this flashcard a good", state, ["show", "rate"],
                                 progress=lambda *_: True, history=history)
            self.assertEqual(result, ("rate", {"rating": "good"}))
            payload = http.call_args.kwargs["json"]
            self.assertEqual([item["role"] for item in payload["messages"]],
                             ["system", "user", "assistant", "user", "assistant", "user"])
            self.assertTrue(payload["messages"][0]["content"].startswith(api.PROMPT))
            self.assertEqual(payload["messages"][-1]["content"], "Give this flashcard a good")
            self.assertEqual([t["function"]["name"] for t in payload["tools"]], ["rate"])
            spec = payload["tools"][0]["function"]["parameters"]
            self.assertEqual(spec["properties"]["rating"]["enum"], state["ratings"])
        self.assertEqual(api.schema("rate", {"ratings": ["pass", "fail"]})["properties"]["rating"]["enum"],
                         ["pass", "fail"])

    def test_history_keeps_system_prompt_without_tools(self):
        for provider in ("Claude", "DeepSeek"):
            msg = {"choices": [{"message": {"content": "Hello"}}], "content": [{"type": "text", "text": "Hello"}]}
            with patch.object(api, "request", return_value=msg) as request:
                api.control(provider, api.CONTROLLERS[provider], "token", "model", "hello", {},
                            ["rate"], history=(("some question", "some reply"),))
                payload = request.call_args.kwargs["json"]
                system = payload.get("system") or payload["messages"][0]["content"]
                self.assertTrue(system.startswith(api.PROMPT))
                self.assertNotIn("some question", system)
                self.assertEqual([m["content"] for m in payload["messages"][-3:]],
                                 ["some question", "some reply", "hello"])
                self.assertFalse(payload.get("tools"))

    def test_stats_dates_and_style(self):
        from datetime import date
        day = date(2026, 1, 1)
        for text, first, last in (
            ("What were my ratings last week?", "2025-12-22", "2025-12-28"),
            ("My answer ratings for the previous three weeks", "2025-12-08", "2025-12-28"),
            ("What was my recall over the last 7 days?", "2025-12-26", "2026-01-01"),
            ("How many reviews on December 4th, 2025?", "2025-12-04", "2025-12-04"),
            ("How many reviews on 4 December 2025?", "2025-12-04", "2025-12-04"),
            ("Show my hourly breakdown yesterday", "2025-12-31", "2025-12-31"),
            ("How many reviews today?", "2026-01-01", "2026-01-01"),
        ):
            args = study_stats.spoken_query(text, day)
            self.assertEqual(tuple(map(str, study_stats.dates(day, args))), (first, last), text)
        self.assertEqual(study_stats.spoken_query("What are my next reviews?", day)["metric"], "forecast")
        self.assertIsNone(study_stats.spoken_query("What is the weather forecast?", day))
        self.assertIsNone(study_stats.spoken_query("Open my review deck", day))
        for args in ({"start": "2025-02-29"}, {"start": "2026-01-02", "end": "2025-12-01"}):
            with self.assertRaises(ValueError):
                study_stats.dates(day, args)
        state = dict(local_date=str(day), study_day="2025-12-31", stats_result="13 reviews")
        with patch.object(api, "request", return_value={"choices": [{"message": {"content": "13 reviews."}}]}) as request:
            api.control("OpenAI", api.CONTROLLERS["OpenAI"], "key", "model", "My reviews?", state, [])
            payload = request.call_args.kwargs["json"]
            self.assertNotIn("tools", payload)
            prompt = payload["messages"][0]["content"]
            for phrase in ("2026-01-01", "2025-12-31", "13 reviews", "without Markdown", "metric and units"):
                self.assertIn(phrase, prompt)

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

    def test_speech_vocabulary_languages(self):
        removed = {"forget about the deck", "add page", "browse page", "stats page",
                   "settings page", "overview", "voice assistant"}
        self.assertTrue(removed.isdisjoint(api.vocabulary()))
        auto = api.vocabulary()
        self.assertEqual(auto, api.vocabulary(language="Auto"))
        self.assertTrue({"show", "good", "easy", "bene", "bien", "correct", "bom", "gut", "jó", "dobra"}.issubset(auto))
        self.assertNotIn("good", api.vocabulary(language="et-EE"))
        self.assertIn("Bocconi", api.speech_prompt(("Bocconi",)))
        for phrase in ("show answer", "show the answer", "text size"):
            self.assertIn(phrase, api.speech_prompt().rstrip(".").split(", "))
        for language, phrase in [
            ("en-US", "open the deck"), ("it-IT", "apri il mazzo"), ("fr-CA", "ouvre le paquet"),
            ("de-DE", "öffne den Stapel"), ("es-ES", "abre el mazo"), ("pt-BR", "abra o baralho"),
            ("hu-HU", "nyisd meg a paklit"), ("pl-PL", "otwórz talię"),
        ]:
            with self.subTest(language=language):
                hints = api.vocabulary(("Bocconi", "BOCCONI"), language=language)
                self.assertEqual(len(hints), 67 if language == "en-US" else 53)
                if language == "en-US":
                    self.assertTrue(set(api.REVIEW_TERMS).issubset(hints))
                    self.assertTrue(set(api.REVIEW_TERMS).issubset(auto))
                self.assertIn(api.SHOW_PHRASES[language[:2]][0], hints)
                self.assertIn(phrase, hints)
                if language != "en-US":
                    self.assertNotIn("open the deck", hints)
                prompt = api.speech_prompt(("Bocconi", "x" * 700), language=language)
                self.assertEqual(prompt, ", ".join(hints) + ".")
                self.assertLessEqual(len(prompt), 700)

    def test_cloud_speech_language(self):
        for provider, model in [("Deepgram", "nova-3"), ("Google Cloud", "latest_short"),
                                ("OpenAI", "whisper-1"), ("Custom", "whisper-1")]:
            with self.subTest(provider=provider), patch.object(api, "request") as request:
                result = {"alternatives": [{"transcript": "ciao"}]}
                request.return_value = {"results": {"channels": [result]}} if provider == "Deepgram" else {
                    "results": [result], "text": "ciao"
                }
                api.transcribe(provider, "https://example.org", "token", model, "it-IT", b"wav")
                args = request.call_args.kwargs
                if provider == "Deepgram":
                    terms = [v for k, v in args["params"] if k == "keyterm"]
                elif provider == "Google Cloud":
                    terms = args["json"]["config"]["speechContexts"][0]["phrases"]
                else:
                    terms = args["data"]["prompt"]
                self.assertIn("apri il mazzo", terms)
                self.assertNotIn("open the deck", terms)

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
                        "options": {
                            "speech": "Apple Speech", "questions": True, "answers": True,
                            "speaker": "Old voice", "replies": True, "feedback": True,
                        },
                        "tools": {"settings": True},
                    }
                ),
                "utf8",
            )
            s = store.Store(folder)
            try:
                self.assertEqual(s.config["speech"], "Local")
                for key in ("questions", "answers", "speaker", "replies", "feedback"):
                    self.assertNotIn(key, s.public()["options"])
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

    def test_speech_language(self):
        with tempfile.TemporaryDirectory() as folder:
            settings = store.Store(folder)
            try:
                for raw, expected in [
                    ("EN.us.", "en-US"), (" it_IT ", "it-IT"), ("ZH—hANT.tw", "zh-Hant-TW"),
                    ("FR!", "fr"), ("en / GB", "en-GB"), ("", ""), (" Auto ", ""), ("AUTO", ""),
                ]:
                    settings.change("language", raw)
                    self.assertEqual(settings.config["language"], expected)
                for invalid in ("...", "english", "e-US", "123"):
                    with self.assertRaises(ValueError):
                        settings.change("language", invalid)
            finally:
                settings.db.close()

    def test_catalog(self):
        with tempfile.TemporaryDirectory() as folder:
            rt = runtime.Runtime(folder)
            models = rt.catalog()
            keys = list(models)
            if runtime.MAC:
                self.assertEqual(keys[0], "mac")
            controllers = []
            downloadable_speech = set()
            for name, model in models.items():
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
                    downloadable_speech.add(name)
                    if name == "large-v3":
                        self.assertEqual(model["size"], 3_095_033_483)
                        self.assertEqual(rt.file(name).name, "ggml-large-v3.bin")
                    else:
                        self.assertLess(model["size"], 1.1e9)
            self.assertEqual(len(controllers), 4)
            self.assertEqual(downloadable_speech, {"base", "small", "turbo", "large-v3"})
            profile = store.Store(folder)
            try:
                profile.change("speech/Local/model", "large-v3")
                self.assertEqual(profile.connection("speech")[3], "large-v3")
            finally:
                profile.db.close()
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

    def test_local_transcription_vocabulary(self):
        terms = ("Bocconi",)
        with tempfile.TemporaryDirectory() as folder:
            rt = runtime.Runtime(folder)
            with patch.object(rt, "available", return_value=True), patch.object(runtime.subprocess, "Popen") as start:
                worker = start.return_value
                worker.poll.return_value = None
                worker.stdout.readline.side_effect = [b"ready\n", b'"hello"\n', b'"again"\n', b"ready\n", b'"hello"\n']
                phases = []
                def recognize(model):
                    return rt.transcribe(model, "pl-PL", b"wav", terms, on_loading=phases.append)
                self.assertEqual(recognize("base"), "hello")
                self.assertEqual(recognize("base"), "again")
                self.assertEqual(phases, [True, False, False])
                self.assertEqual(start.call_args.args[0][-1], api.speech_prompt(terms, language="pl-PL"))
                with patch.object(rt, "fluid_command", return_value=["worker"]):
                    self.assertEqual(recognize("parakeet-ultra"), "hello")
                    self.assertEqual(phases, [True, False, False, True, False])
                    payload = json.loads(worker.stdin.write.call_args.args[0])
                    self.assertIn("otwórz talię", payload["terms"])
                    self.assertIn("Bocconi", payload["terms"])
            with patch.object(runtime, "MAC", True), patch.object(runtime, "execute") as run:
                rt.transcribe("mac", "pl-PL", b"wav", terms)
                self.assertIn("otwórz talię", run.call_args.args[0])
                self.assertIn("Bocconi", run.call_args.args[0])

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

    def test_parallel_whisper_setup_and_stop(self):
        with tempfile.TemporaryDirectory() as folder:
            rt = runtime.Runtime(folder)
            job = runtime.Install()
            both_downloading = threading.Barrier(2, timeout=5)

            def transfer(item, path, progress, cancelled):
                path.write_bytes(b"partial")
                both_downloading.wait()
                if item is runtime.MODELS["base"]:
                    job.stop()
                    # The last chunk arrived before cancellation was noticed.
                    return
                path.write_bytes(b"complete")

            with (
                patch.object(rt, "program", return_value=Path(folder) / "uv"),
                patch.object(rt, "prepare_whisper") as setup,
                patch.object(runtime, "download", transfer),
                ThreadPoolExecutor(2) as pool,
            ):
                first = pool.submit(rt.install, "base", lambda _: None, job)
                second = pool.submit(rt.install, "small", lambda _: None)
                first.result(timeout=6)
                second.result(timeout=6)
            setup.assert_called_once()
            self.assertFalse(rt.file("base").exists())
            self.assertFalse(rt.file("base").with_suffix(".part").exists())
            self.assertEqual(rt.file("small").read_bytes(), b"complete")

    def test_stop_during_shared_setup_and_while_waiting(self):
        with tempfile.TemporaryDirectory() as folder:
            rt = runtime.Runtime(folder)
            part = rt.file("lfm").with_suffix(".part")
            for waiting in (False, True):
                job = runtime.Install()
                part.write_bytes(b"previous")
                if waiting:
                    rt.setup_locks["llama"].acquire()

                def stop_setup(item, path, progress, cancelled):
                    path.write_bytes(b"archive")
                    job.stop()
                    runtime.check_download(cancelled)

                with patch.object(runtime, "download", stop_setup), patch.object(runtime, "ARCH", "arm64"):
                    rt.install("lfm", lambda _: job.stop() if waiting else None, job)
                self.assertEqual(list(rt.path.iterdir()), [])
                if waiting:
                    rt.setup_locks["llama"].release()

    def test_stop_core_ml_reaps_worker_and_removes_only_its_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            rt = runtime.Runtime(folder)
            job = runtime.Install()
            other = rt.fluid_directory("cohere-2")
            other.mkdir(parents=True)
            (other / ".installed").touch()
            target = rt.fluid_directory("cohere-2-nano")

            def pending(timeout):
                (target / "weights").mkdir()
                (target / "weights" / "data").write_bytes(b"partial")
                job.stop()
                raise runtime.subprocess.TimeoutExpired("worker", timeout)

            with patch.object(rt, "fluid_command", return_value=["worker"]), patch.object(runtime.subprocess, "Popen") as start:
                process = start.return_value.__enter__.return_value
                process.poll.return_value = None
                process.communicate.side_effect = pending
                rt.install("cohere-2-nano", lambda _: None, job)
                process.kill.assert_called_once()
                start.return_value.__exit__.assert_called_once()
            self.assertFalse(target.exists())
            self.assertTrue((other / ".installed").is_file())

    def test_interruption_preserves_partial_until_explicit_stop(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(runtime.requests, "get") as get:
            rt = runtime.Runtime(folder)
            part = rt.file("lfm").with_suffix(".part")
            part.write_bytes(b"previous")
            get.side_effect = runtime.requests.ConnectionError()
            with patch.object(rt, "program", return_value=True):
                with self.assertRaisesRegex(ValueError, "resume"):
                    rt.install("lfm", lambda _: None)
                self.assertEqual(part.read_bytes(), b"previous")
                job = runtime.Install()
                job.stop()
                rt.install("lfm", lambda _: None, job)
            self.assertFalse(part.exists())
            get.assert_called_once()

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
