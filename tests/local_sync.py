"""Run desktop smoke tests against a private, disposable loopback sync server."""

import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def main():
    with tempfile.TemporaryDirectory() as tmp:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        secret = secrets.token_hex(16)
        env = dict(
            os.environ,
            SYNC_HOST="127.0.0.1",
            SYNC_PORT=str(port),
            SYNC_BASE=tmp,
            SYNC_USER1="tester:" + secret,
            RUST_LOG="warn",
        )
        server = subprocess.Popen(
            [sys.executable, "-m", "anki.syncserver"], cwd=tmp, env=env
        )
        try:
            for _ in range(80):
                if server.poll() is not None:
                    raise RuntimeError("Server exited during startup")
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                        break
                except OSError:
                    time.sleep(0.05)
            else:
                raise RuntimeError("Local sync server unavailable")
            subprocess.run(
                [sys.executable, "-u", str(Path(__file__).with_name("desktop.py"))],
                env=dict(os.environ, BA_TEST_PORT=str(port), BA_TEST_LOGIN=secret),
                check=True,
                timeout=135,
            )
        finally:
            server.terminate()
            server.wait(timeout=10)


if __name__ == "__main__":
    main()
