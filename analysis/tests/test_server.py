"""The server, over HTTP, as the page meets it: started the way the user starts it, against folders of its own."""
from __future__ import annotations

import json
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "fixtures" / "base"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Served:
    """python3 -m analysis serve on a free port, stopped by its own process id."""

    def __init__(self, exports: Path, data: Path):
        self.port = free_port()
        self.process = subprocess.Popen(
            [sys.executable, "-m", "analysis", "--exports", str(exports), "--data", str(data), "serve", "--port", str(self.port), "--min-minutes", "45", "--no-redraft"],
            cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        for _ in range(100):
            try:
                self.get("/stamp")
                return
            except OSError:
                if self.process.poll() is not None:
                    raise AssertionError(f"the server exited: {self.process.stderr.read().decode()}")
                time.sleep(0.05)
        raise AssertionError("the server did not start")

    def get(self, path: str) -> tuple[int, bytes]:
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=30) as response:
            return response.status, response.read()

    def stop(self) -> None:
        self.process.terminate()
        self.process.wait(timeout=10)
        self.process.stderr.close()


class EmptyState(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        (self.dir / "exports").mkdir()
        (self.dir / "data").mkdir()

    def tearDown(self):
        shutil.rmtree(self.dir)

    def serve(self) -> Served:
        server = Served(self.dir / "exports", self.dir / "data")
        self.addCleanup(server.stop)
        return server

    def test_no_exports_serves_the_nothing_collected_state(self):
        server = self.serve()
        status, body = server.get("/data.json?min=45")
        data = json.loads(body)
        self.assertEqual(status, 200)
        self.assertTrue(data["empty"])
        self.assertEqual(data["missing"], ["tactic", "players", "profiles"])
        status, page = server.get("/")
        self.assertEqual(status, 200)
        self.assertIn(b"<title>Moneyball</title>", page)
        self.assertIn(b"Nothing collected yet", page)  # the page's own words for this state

    def test_exports_without_profiles_is_still_the_empty_state_not_an_error(self):
        for path in (FIXTURE / "exports").glob("*.json"):
            shutil.copy(path, self.dir / "exports")
        data = json.loads(self.serve().get("/data.json?min=45")[1])
        self.assertTrue(data["empty"])
        self.assertEqual(data["missing"], ["profiles"])
        self.assertEqual(data["lastExport"], "18 Nov, 09:40")

    def test_a_folder_that_does_not_exist_is_the_empty_state(self):
        server = Served(self.dir / "not-there", self.dir / "data")
        self.addCleanup(server.stop)
        self.assertTrue(json.loads(server.get("/data.json")[1])["empty"])


class LiveData(unittest.TestCase):
    def test_a_newer_export_changes_the_stamp_and_the_numbers(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder)
        shutil.copytree(FIXTURE / "exports", folder / "exports")
        (folder / "data").mkdir()
        shutil.copy(FIXTURE / "data" / "profiles.json", folder / "data")
        server = Served(folder / "exports", folder / "data")
        self.addCleanup(server.stop)
        before = json.loads(server.get("/data.json?min=45")[1])
        self.assertEqual(before["club"]["transferBudget"], 1500.0)
        text = json.loads((folder / "exports/20261118-094033-GameVersion-Text.json").read_text(encoding="utf-8-sig"))
        text["exportedAt"] = "2026-11-18T10:15:04"
        text["texts"] = [("£40K / £1.5K p/w" if t == "£1.5K / £1K p/w" else t) for t in text["texts"]]
        time.sleep(0.05)
        (folder / "exports/20261118-101504-GameVersion-Text.json").write_text(json.dumps(text), encoding="utf-8")
        self.assertNotEqual(server.get("/stamp")[1].decode(), before["stamp"])
        after = json.loads(server.get("/data.json?min=45")[1])
        self.assertEqual((after["club"]["transferBudget"], after["club"]["maxWage"], after["lastExport"]), (40000.0, 1500.0, "18 Nov, 10:15"))
        # Serving the data must not itself change the stamp, or the open page would redraw for ever.
        self.assertEqual(server.get("/stamp")[1].decode(), after["stamp"])


if __name__ == "__main__":
    unittest.main()
