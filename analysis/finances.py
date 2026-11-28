"""The club's budgets, read from the game. Nothing is typed in: the game is the source of truth."""
from __future__ import annotations

import json
import re
from pathlib import Path

AMOUNT = re.compile(r"(\d[\d,]*\.?\d*)\s*([KMB])?(?![A-Za-z])", re.IGNORECASE)
SCALE = {"": 1, "K": 1e3, "M": 1e6, "B": 1e9}
def money(text: str | None) -> tuple[float, float] | None:
    """Parse "£1K - £28K", "£400 p/w" or "1.2M" into a (low, high) range; None when there is no figure."""
    amounts = [
        float(number.replace(",", "")) * SCALE[(suffix or "").upper()]
        for number, suffix in AMOUNT.findall(text or "")
    ]
    if not amounts:
        return None
    return min(amounts), max(amounts)


def from_game(exports: Path) -> dict:
    """Pick the club's figures out of the newest screen-text export that has them.

    The game shows the label "Transfer/Wage Budget" followed by what is still available of
    each, as in "£1.5K / £1K p/w", and "Overall Balance" followed by the bank balance.
    """
    for path in sorted(exports.glob("*-Text.json"), reverse=True):
        texts = json.loads(path.read_text(encoding="utf-8-sig")).get("texts", [])
        found: dict = {}
        for label, figure in zip(texts, texts[1:]):
            if label.lower() == "transfer/wage budget" and " / " in figure and "transferBudget" not in found:
                transfer, wage = (money(part) for part in figure.split(" / ", 1))
                if transfer and wage:
                    found["transferBudget"], found["wageRoom"] = transfer[1], wage[1]
            elif label.lower() == "overall balance" and "balance" not in found and money(figure):
                found["balance"] = money(figure)[1]
        if "transferBudget" in found:
            found["file"] = path.name
            return found
    return {}


def load(exports: Path) -> dict:
    """Budgets to judge signings against, as the game shows them."""
    game = from_game(exports)
    return {"transferBudget": game.get("transferBudget"), "maxWage": game.get("wageRoom"), "balance": game.get("balance")}
