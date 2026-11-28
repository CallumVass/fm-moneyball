"""Render the page: one complete HTML document, with its styles, script and (for a saved report) data inlined.

The look lives in page.css and the drawing in page.js, beside the template; they are put into the one
document here, so the page opens straight from disk as well as from the server.
"""
from __future__ import annotations

import json
from pathlib import Path


HERE = Path(__file__).parent
TEMPLATE = HERE / "report_template.html"


def render(data: dict | None) -> str:
    """Return the whole page. With data it is self-contained; without, the page fetches it from the server."""
    # "</" would end the script element early if a name or description contained it.
    payload = "null" if data is None else json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    page = TEMPLATE.read_text(encoding="utf-8")
    page = page.replace("/*CSS*/", (HERE / "page.css").read_text(encoding="utf-8"))
    page = page.replace("/*PAGE*/", (HERE / "page.js").read_text(encoding="utf-8"))
    return page.replace("/*DATA*/null", payload)
