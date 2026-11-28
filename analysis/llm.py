"""Run one structured request through Claude Code in headless mode."""
from __future__ import annotations

import json
import subprocess

SYSTEM_PROMPT = (
    "You are a football analyst who turns tactical roles into measurable statistical profiles. "
    "Answer only through the structured output."
)


def ask(prompt: str, schema: dict, model: str = "sonnet", timeout: int = 600, system: str = SYSTEM_PROMPT) -> tuple[dict, float]:
    """Send a prompt and return (structured answer, cost in USD).

    The default headless session loads the whole coding assistant: its system prompt, tools and
    connected servers. None of that helps here and it made a one-line test call cost about a
    dollar, so the call replaces the system prompt and turns off tools and MCP servers.
    """
    command = [
        "claude", "-p",
        "--model", model,
        "--system-prompt", system,
        "--tools", "",
        "--strict-mcp-config",
        "--output-format", "json",
        "--json-schema", json.dumps(schema),
    ]
    done = subprocess.run(command, input=prompt, capture_output=True, text=True, timeout=timeout)
    if done.returncode != 0:
        raise RuntimeError(f"claude exited with {done.returncode}: {done.stderr.strip() or done.stdout[:500]}")
    envelope = json.loads(done.stdout)
    if envelope.get("is_error") or "structured_output" not in envelope:
        raise RuntimeError(f"claude returned no structured output: {str(envelope.get('result'))[:500]}")
    return envelope["structured_output"], float(envelope.get("total_cost_usd") or 0.0)
