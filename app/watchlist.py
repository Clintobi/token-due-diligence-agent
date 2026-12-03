"""Watchlist loading.

The watchlist is a small JSON file: ``{"tokens": ["solana", "bonk", ...]}``
where each entry is anything the due-diligence agent accepts -- a CoinGecko
coin id, a ticker, or a Solana mint address. The default file lives at the
project root (``watchlist.json``) and is committed, so the agent's default
universe is visible in the repo.
"""

from __future__ import annotations

import json
from pathlib import Path

DEFAULT_WATCHLIST = Path(__file__).resolve().parent.parent / "watchlist.json"

FALLBACK_TOKENS = ["solana", "bonk", "jupiter-exchange-solana", "dogwifcoin", "jito-governance-token"]


def load_watchlist(path: str | Path | None = None) -> list[str]:
    file = Path(path) if path else DEFAULT_WATCHLIST
    if not file.exists():
        if path:
            raise FileNotFoundError(f"Watchlist file not found: {file}")
        return list(FALLBACK_TOKENS)
    data = json.loads(file.read_text(encoding="utf-8"))
    tokens = data.get("tokens") if isinstance(data, dict) else data
    if not isinstance(tokens, list) or not tokens:
        raise ValueError(f"Watchlist {file} has no 'tokens' list.")
    return [str(t).strip() for t in tokens if str(t).strip()]
