"""A small chat page for asking the data questions, at http://localhost:8090

It listens on this computer only. A key pasted on the page is sent to this server with the
question, used for that one request, and never saved or logged.
"""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .providers import PROVIDERS, ask, load_env

PAGE = (Path(__file__).resolve().parent / "page.html").read_bytes()
PORT = int(os.environ.get("ASSISTANT_PORT", "8090"))


class Handler(BaseHTTPRequestHandler):
    def _send(self, status: int, body: bytes, kind: str = "application/json") -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlsplit(self.path).path  # ignore ?q=... on shared question links
        if path == "/":
            self._send(200, PAGE, "text/html; charset=utf-8")
        elif path == "/api/providers":
            # Which providers already have a key and model in .env (never the key itself).
            info = {name: {"has_key": bool(os.environ.get(s["key"])),
                           "model": os.environ.get(s["model"]) or s["default_model"] or ""}
                    for name, s in PROVIDERS.items()}
            self._send(200, json.dumps(info).encode())
        else:
            self._send(404, b'{"error": "not found"}')

    def do_POST(self):
        if self.path != "/api/ask":
            return self._send(404, b'{"error": "not found"}')
        try:
            length = min(int(self.headers.get("Content-Length", 0)), 20_000)
            body = json.loads(self.rfile.read(length) or b"{}")
            question = str(body.get("question", "")).strip()[:1000]
            if not question:
                raise ValueError("Type a question first.")
            answer = ask(question, body.get("provider", "claude"),
                         api_key=(body.get("api_key") or None), model=(body.get("model") or None))
            self._send(200, json.dumps(answer.to_dict(), default=str).encode())
        except ValueError as exc:
            self._send(400, json.dumps({"error": str(exc)}).encode())
        except Exception as exc:  # show provider errors (bad key, unknown model) on the page
            self._send(502, json.dumps({"error": f"{type(exc).__name__}: {exc}"}).encode())

    def log_message(self, fmt, *args):  # log the request line only; bodies hold keys
        print(f"{self.command} {self.path}")


def main() -> None:
    load_env()
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Ask the data at http://localhost:{PORT}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
