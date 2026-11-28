#!/usr/bin/env python3
"""Walk Football Manager's screens from outside the game, through the mod's debug link.

The link is off until F7 is pressed in the game, and the game must be the window in front.

  python3 tools/fm.py click "Data Hub"            click a label anywhere on screen (the open menu wins)
  python3 tools/fm.py tab Tactics                 click a section in the top bar
  python3 tools/fm.py sub "Data Hub"              click a tab in the bar under it
  python3 tools/fm.py el NAME [TYPE] [WITHIN]     click a control by its name in a dump
  python3 tools/fm.py keys 1500                   type digits into the box that has the cursor, then Enter
  python3 tools/fm.py dump                        record the screen
  python3 tools/fm.py texts [PANEL]               record the screen and print its text, optionally one panel's

Several steps can be chained with "+":  tab Tactics + sub "Data Hub" + dump
Every run ends with a dump unless the last step already is one, and prints the dump's path.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import uuid
from pathlib import Path

GAME = Path(os.environ.get(
    "FM_GAME_DIR", "/mnt/c/Program Files (x86)/Steam/steamapps/common/Football Manager 27"))
BEPINEX = GAME / "BepInEx"
REMOTE = BEPINEX / "fm-moneyball" / "remote"
EXPORTS = BEPINEX / "fm-export"
BARS = {"tab": "PrimaryNavigationBar", "sub": "SecondaryNavigationBar", "click": ""}


def step(words: list[str]) -> dict:
    kind, rest = words[0], words[1:]
    if kind in BARS:
        return {"Kind": "nav", "Bar": BARS[kind], "Texts": rest}
    if kind == "el":
        return {"Kind": "element", "Name": rest[0], "Type": rest[1] if len(rest) > 1 else None, "Within": rest[2] if len(rest) > 2 else None}
    if kind == "keys":
        return {"Kind": "keys", "Value": rest[0]}
    if kind == "box":   # the tick box to the left of a label
        return {"Kind": "nav", "Bar": "", "Texts": [rest[0]], "Dx": -12}
    if kind == "route":
        return {"Kind": "route", "Value": rest[0]}
    if kind == "cap":
        return {"Kind": "capture", "Name": rest[0], "Value": rest[1]}
    if kind in ("view", "export"):   # put the Moneyball view on the table on screen; export the screen
        return {"Kind": kind}
    if kind in ("dump", "texts"):
        return {"Kind": "dump"}
    raise SystemExit(f"Unknown step: {kind}")


def texts(dump: Path, panel: str | None) -> str:
    lines = dump.read_text(encoding="utf-8", errors="replace").splitlines()
    if panel:
        start = next((i for i, line in enumerate(lines) if f"Panel#{panel}" in line), None)
        if start is None:
            return f"(no panel called {panel})"
        depth = len(lines[start]) - len(lines[start].lstrip())
        end = next((i for i in range(start + 1, len(lines)) if lines[i].strip() and len(lines[i]) - len(lines[i].lstrip()) <= depth), len(lines))
        lines = lines[start:end]
    out = []
    for line in lines:
        line = re.sub(r' @-?\d+,-?\d+,\d+,\d+$', '', line)
        found = re.search(r'^\s*(\S+?)[.\s].*?"(.*)"\s*$', line) or re.search(r'^\s*(\S+)\s+"(.*)"\s*$', line)
        if found:
            name = found.group(1)
            out.append(f"{name.split('#')[1] if '#' in name else '':<22} {re.sub(r'<[^>]+>', '', found.group(2))}")
    return "\n".join(out)


def main() -> None:
    if not (REMOTE / "on").exists():
        raise SystemExit("The debug link is off. Press F7 in the game.")
    groups, current = [], []
    for word in sys.argv[1:]:
        if word == "+":
            groups.append(current)
            current = []
        else:
            current.append(word)
    groups.append(current)
    groups = [g for g in groups if g]
    if not groups:
        raise SystemExit(__doc__)
    steps = [step(g) for g in groups]
    if steps[-1]["Kind"] not in ("dump", "route", "capture"):
        steps.append({"Kind": "dump"})
    want_texts = groups[-1][0] == "texts"
    panel = groups[-1][1] if want_texts and len(groups[-1]) > 1 else None

    before = set(EXPORTS.glob("screen-*.txt"))
    request_id = uuid.uuid4().hex[:8]
    (REMOTE / "response.json").unlink(missing_ok=True)
    (REMOTE / "request.json").write_text(json.dumps({"Id": request_id, "Steps": steps}), encoding="utf-8")
    deadline = time.time() + (560 if steps[0]["Kind"] == "route" else 20 + 8 * len(steps))
    answer = None
    while time.time() < deadline:
        file = REMOTE / "response.json"
        if file.exists():
            try:
                answer = json.loads(file.read_text(encoding="utf-8"))
            except ValueError:
                answer = None
            if answer and answer.get("Id") == request_id:
                break
        time.sleep(0.3)
    else:
        (REMOTE / "request.json").unlink(missing_ok=True)
        raise SystemExit("No answer. Is the game the window in front?")
    dumps = sorted(set(EXPORTS.glob("screen-*.txt")) - before)
    print(("OK   " if answer["Completed"] else f"STOPPED at step {answer['Step']} of {answer['Steps']}: ") + answer["Message"])
    for dump in dumps:
        print(dump)
    if want_texts and dumps:
        print(texts(dumps[-1], panel))


if __name__ == "__main__":
    main()
