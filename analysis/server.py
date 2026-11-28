"""Serve the report as a live page.

The page asks for its data from here, so it always reflects the newest exports: press F10 in
the game and the open page picks the change up within a few seconds.
"""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable
from urllib.parse import parse_qs, urlparse

from . import finances, report


def stamp(exports: Path, data_dir: Path) -> str:
    """Changes whenever an export, the tactic or the profiles change."""
    newest = 0.0
    for folder, pattern in ((exports, "*.json"), (exports.parent / "fm-moneyball", "runs.json"), (data_dir, "profiles.json"), (data_dir, "team-expectations.json"), (data_dir, "tactic-review.json"), (data_dir, "style-advice.json")):
        for path in folder.glob(pattern):
            newest = max(newest, path.stat().st_mtime)
    return str(newest)


def run(exports: Path, data_dir: Path, port: int, default_minutes: int, build: Callable[[Path, int], dict],
        extra: Callable[[], str] = lambda: "") -> None:
    """`extra` adds to the stamp, so the page also refetches when something other than a file changes."""
    def stamp_now() -> str:
        return stamp(exports, data_dir) + extra()

    cache: dict[tuple[str, int], bytes] = {}

    class Handler(BaseHTTPRequestHandler):
        def send(self, body: bytes, content_type: str, status: int = 200) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802 - the name is set by http.server
            url = urlparse(self.path)
            if url.path == "/":
                self.send(report.render(None).encode("utf-8"), "text/html; charset=utf-8")
            elif url.path == "/stamp":
                self.send(stamp_now().encode(), "text/plain")
            elif url.path == "/data.json":
                query = parse_qs(url.query)
                minutes = int(query.get("min", [default_minutes])[0])
                key = (stamp_now(), minutes)
                if key not in cache:
                    cache.clear()
                    data = build(exports, minutes)
                    # Building can start a redraft, which moves the stamp; the page then asks again.
                    data["stamp"] = key[0]
                    cache[key] = json.dumps(data, ensure_ascii=False).encode("utf-8")
                self.send(cache[key], "application/json; charset=utf-8")
            else:
                self.send(b"Not found", "text/plain", 404)

        def log_message(self, *args) -> None:
            pass  # one line per poll would bury anything useful

    print(f"Report running at http://localhost:{port}  (Ctrl+C to stop)")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
