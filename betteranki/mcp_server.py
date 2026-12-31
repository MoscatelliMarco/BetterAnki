"""Profile-local, stateless Streamable HTTP endpoint using Anki's bundled Waitress."""
from concurrent.futures import CancelledError, Future, TimeoutError
from errno import EADDRINUSE
import json
from pathlib import Path
import secrets
import socket
import tempfile
from threading import Event, Lock, Thread

from aqt import mw
from aqt.operations import CollectionOp, QueryOp
from waitress import create_server, wasyncore

from .mcp_tools import READ_ONLY, TOOLS, run, tool_result, validate

VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26")
HOST = "127.0.0.1"


class Transport:
    """One listener per activation. Never share Anki's media server socket map."""

    def __init__(self, port, token, dispatch):
        self.authorization = "Bearer " + token
        self.dispatch = dispatch
        self.stopped = Event()
        self.pending = set()
        self.lock = Lock()
        self.channels = {}
        # Bind before creating workers so a port conflict leaves no threads behind.
        sock = socket.socket()
        try:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            else:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind((HOST, port))
            self.port = sock.getsockname()[1]
            self.authority = f"{HOST}:{self.port}"
            self.server = create_server(
                self.handle, sockets=[sock], map=self.channels, threads=3,
                max_request_body_size=1024 * 1024, max_request_header_size=16384,
                connection_limit=32, channel_timeout=60, cleanup_interval=5,
            )
        except Exception:
            sock.close()
            raise
        self.thread = Thread(target=self.serve, name="BetterAnki MCP", daemon=True)
        self.thread.start()

    def serve(self):
        try:
            while not self.stopped.is_set():
                wasyncore.loop(timeout=0.25, count=1, map=self.channels)
        finally:
            wasyncore.close_all(map=self.channels, ignore_all=True)
            self.server.task_dispatcher.shutdown(timeout=0.5)

    def close(self):
        with self.lock:
            self.stopped.set()
            for pending in self.pending:
                pending.cancel()
        self.server.pull_trigger()
        self.thread.join(timeout=1)

    def handle(self, env, start_response):
        def respond(status, body=None, headers=()):
            data = b"" if body is None else json.dumps(body).encode()
            start_response(status, [("Content-Type", "application/json"),
                                    ("Cache-Control", "no-store"), *headers])
            return [data]

        if env.get("HTTP_HOST") != self.authority or env.get("HTTP_ORIGIN") not in (
                None, "http://" + self.authority):
            return respond("403 Forbidden")
        if env["PATH_INFO"] != "/mcp":
            return respond("404 Not Found")
        if not secrets.compare_digest(env.get("HTTP_AUTHORIZATION", "").encode(),
                                      self.authorization.encode()):
            return respond("401 Unauthorized", headers=[("WWW-Authenticate", "Bearer")])
        # Streamable HTTP permits plain JSON responses and no standalone SSE stream.
        if env["REQUEST_METHOD"] != "POST":
            return respond("405 Method Not Allowed", headers=[("Allow", "POST")])
        if env.get("CONTENT_TYPE", "").split(";")[0].strip().lower() != "application/json":
            return respond("415 Unsupported Media Type")
        if env.get("HTTP_MCP_PROTOCOL_VERSION", VERSIONS[0]) not in VERSIONS:
            return respond("400 Bad Request")
        try:
            req = json.load(env["wsgi.input"])
        except (ValueError, RecursionError):
            return respond("400 Bad Request", dict(jsonrpc="2.0", id=None,
                                                  error=dict(code=-32700, message="Parse error")))
        if not isinstance(req, dict) or req.get("jsonrpc") != "2.0":
            return respond("400 Bad Request")
        if "method" not in req and "id" in req and ("result" in req or "error" in req):
            return respond("202 Accepted")
        if not isinstance(req.get("method"), str):
            return respond("400 Bad Request")
        if "id" not in req:
            return respond("202 Accepted")
        if type(req["id"]) not in (int, str):
            return respond("400 Bad Request")

        pending = Future()

        def send(**response):
            with self.lock:
                if not pending.done():
                    pending.set_result(dict(jsonrpc="2.0", id=req["id"], **response))

        def on_main():
            if self.stopped.is_set() or pending.done():
                return
            try:
                self.dispatch(req, send)
            except Exception:
                send(error=dict(code=-32603, message="Internal error"))

        with self.lock:
            if self.stopped.is_set():
                return respond("503 Service Unavailable")
            self.pending.add(pending)
        try:
            mw.taskman.run_on_main(on_main)
            return respond("200 OK", pending.result(timeout=60))
        except CancelledError:
            return respond("503 Service Unavailable")
        except TimeoutError:
            with self.lock:
                pending.cancel()
            return respond("504 Gateway Timeout")
        finally:
            with self.lock:
                self.pending.discard(pending)


class MCPServer:
    def __init__(self, busy, on_usage, preferences):
        self.busy = busy
        self.on_usage = on_usage
        self.preferences = preferences
        self.listener = None
        self.allowed = set()
        self.counts = {}

    def load(self):
        profile = mw.pm.profile
        self.path = Path(mw.pm.profileFolder()) / ".betteranki-mcp-token"
        self.port = profile.get("betterankiPort", 28761)
        # Existing clients should not gain access to profile preferences on upgrade.
        self.allowed = TOOLS.keys() & set(profile.get("betterankiTools", READ_ONLY - {"get_settings"}))
        self.counts = profile.get("betterankiToolCalls", {})
        if profile.get("betterankiMCP") is True:
            self.start()

    @property
    def url(self):
        return f"http://{HOST}:{self.port}/mcp"

    def settings(self):
        return dict(enabled=self.listener is not None, url=self.url, counts=self.counts, tools=[
            dict(name=name, description=spec["description"], read=name in READ_ONLY,
                 enabled=name in self.allowed) for name, spec in TOOLS.items()
        ])

    def configure(self, key, enabled):
        if type(enabled) is not bool:
            raise ValueError("Invalid MCP preference")
        if key == "server":
            if enabled:
                self.start()
            else:
                self.stop()
            mw.pm.profile["betterankiMCP"] = enabled
        elif key in TOOLS:
            if enabled:
                self.allowed.add(key)
            else:
                self.allowed.discard(key)
            mw.pm.profile["betterankiTools"] = sorted(self.allowed)
        else:
            raise ValueError("Unknown MCP tool")
        mw.pm.save()

    def credential(self):
        if not self.path.exists():
            with tempfile.NamedTemporaryFile(mode="w", dir=self.path.parent, delete=False) as file:
                file.write(secrets.token_hex(32))
            Path(file.name).replace(self.path)
        token = self.path.read_text(encoding="ascii").strip()
        if len(token) != 64 or not token.isalnum():
            raise OSError("Invalid BetterAnki MCP token file.")
        return token

    def prompt(self):
        self.credential()
        return (
            "Add or update the local MCP server `betteranki` in this client. Anki must be open "
            "with MCP enabled in the profile that generated this prompt.\n\n"
            "- Transport: Streamable HTTP\n"
            f"- URL: `{self.url}`\n"
            "- Authentication header: `Authorization: Bearer <token>`\n"
            f"- Token file: `{self.path}`\n\n"
            "Load the token directly from the file using the client's supported credential "
            "configuration. Keep the token out of chat and terminal output. Keep other servers "
            "and permissions unchanged. Anki runs the server, so leave the launch command blank.\n\n"
            "If you cannot configure the server directly, explain what blocks setup and guide me "
            "step by step through adding it in this client. Include where to enter the settings "
            "and how to supply the token from the file without exposing it in chat or terminal output.\n\n"
            "Once configured, verify the connection by listing the BetterAnki tools without invoking them."
        )

    def start(self):
        if self.listener is not None:
            return
        token = self.credential()
        try:
            self.listener = Transport(self.port, token, self.dispatch)
        except OSError as exc:
            if exc.errno != EADDRINUSE:
                raise
            self.listener = Transport(0, token, self.dispatch)
            self.port = self.listener.port
            mw.pm.profile["betterankiPort"] = self.port
            mw.pm.save()

    def stop(self):
        if self.listener is not None:
            listener, self.listener = self.listener, None
            listener.close()

    def dispatch(self, req, send):
        method = req["method"]
        params = req.get("params", {})
        if not isinstance(params, dict):
            return send(error=dict(code=-32602, message="Invalid params"))
        if method == "initialize":
            version = params.get("protocolVersion")
            return send(result=dict(protocolVersion=version if version in VERSIONS else VERSIONS[0],
                                    capabilities={"tools": {}},
                                    serverInfo=dict(name="betteranki", version="1.0")))
        if method == "ping":
            return send(result={})
        if method == "tools/list":
            return send(result=dict(tools=[dict(name=k, **v) for k, v in TOOLS.items()
                                           if k in self.allowed]))
        if method != "tools/call":
            return send(error=dict(code=-32601, message="Method not found"))
        name = params.get("name")
        args = params.get("arguments", {})
        if not isinstance(name, str) or name not in self.allowed:
            return send(error=dict(code=-32602, message="Unknown or disabled tool"))
        try:
            validate(name, args)
        except ValueError as exc:
            return send(error=dict(code=-32602, message=str(exc)))
        if self.busy():
            return send(result=tool_result("Wait for sync to finish.", True))

        self.counts[name] = self.counts.get(name, 0) + 1
        mw.pm.profile["betterankiToolCalls"] = self.counts
        mw.pm.save()
        self.on_usage(self.counts)
        if name in ("get_settings", "set_settings"):
            # UI and profile settings are owned by the main thread, outside collection undo.
            try:
                result = self.preferences(**args)
            except (ValueError, OSError) as exc:
                return send(result=tool_result(str(exc), True))
            return send(result=tool_result(result))
        if name == "get_current_card":
            reviewer = mw.reviewer
            if mw.state != "review" or not reviewer.card or reviewer.state not in ("question", "answer"):
                return send(result=tool_result(None))
            card = reviewer.card
            current = dict(id=str(card.id), deck=str(card.odid or card.did),
                           side=reviewer.state, question=card.question())
            if reviewer.state == "answer":
                current["answer"] = card.answer()
            return send(result=tool_result(current))

        listener = self.listener

        def operation(col):
            if listener is not self.listener or name not in self.allowed:
                raise ValueError("Tool access revoked.")
            return run(col, name, args)

        def success(value):
            if name in READ_ONLY:
                send(result=tool_result(value))
            else:
                send(result=tool_result(dict(saved=True)))

        if name in READ_ONLY:
            op = QueryOp(parent=mw, op=operation, success=success)
        else:
            op = CollectionOp(mw, operation).success(success)
        op.failure(lambda exc: send(result=tool_result(exc, True))).run_in_background()
