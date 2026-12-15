"""Thin CoinGecko API client.

Key handling
------------
- If the environment variable COINGECKO_API_KEY is set, requests go to the
  Pro API base URL (https://pro-api.coingecko.com/api/v3) with the header
  ``x-cg-pro-api-key``.
- Without a key, requests go to the public API
  (https://api.coingecko.com/api/v3) with no auth header. The public API
  works at a reduced rate and a few endpoints (e.g. onchain top pools)
  answer 401; callers must handle that.

No API key is ever hard-coded here. A local ``.env`` file (git-ignored) is
loaded if present, without overriding variables already in the environment.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

import requests

PUBLIC_BASE = "https://api.coingecko.com/api/v3"
PRO_BASE = "https://pro-api.coingecko.com/api/v3"


class ApiError(Exception):
    """Raised when CoinGecko returns a non-200 response."""

    def __init__(self, status: int, message: str, path: str):
        super().__init__(f"CoinGecko {path} -> HTTP {status}: {message}")
        self.status = status
        self.message = message
        self.path = path


def _load_dotenv() -> None:
    env_file = Path(__file__).resolve().parent.parent / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()


class CoinGeckoClient:
    def __init__(self, api_key: str | None = None, timeout: int = 30):
        self.api_key = api_key if api_key is not None else os.environ.get("COINGECKO_API_KEY")
        self.base_url = PRO_BASE if self.api_key else PUBLIC_BASE
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({"accept": "application/json"})
        if self.api_key:
            self.session.headers.update({"x-cg-pro-api-key": self.api_key})

    @property
    def mode(self) -> str:
        return "pro (API key)" if self.api_key else "public (no API key, reduced rate)"

    def get(self, path: str, params: dict | None = None, retries: int = 2):
        """GET a path, retrying briefly on 429 (rate limit). Returns parsed JSON."""
        url = self.base_url + path
        last_error: ApiError | None = None
        for attempt in range(retries + 1):
            try:
                resp = self.session.get(url, params=params or {}, timeout=self.timeout)
            except requests.RequestException as exc:
                # Network-level failure (DNS, proxy, dropped connection):
                # surface it as an ApiError so callers that catch ApiError
                # (screener, monitor, web layer) degrade instead of crashing.
                if attempt < retries:
                    time.sleep(5 * (attempt + 1))
                    continue
                raise ApiError(0, f"Network error reaching CoinGecko: {exc}", path) from exc
            if resp.status_code == 200:
                return resp.json()
            message = ""
            try:
                body = resp.json()
                message = (
                    body.get("status", {}).get("error_message")
                    or body.get("error")
                    or resp.text[:200]
                )
            except ValueError:
                message = resp.text[:200]
            last_error = ApiError(resp.status_code, str(message), path)
            if resp.status_code == 429 and attempt < retries:
                time.sleep(10 * (attempt + 1))
                continue
            break
        assert last_error is not None
        raise last_error

    # -- Market data endpoints -------------------------------------------------
    def ping(self) -> dict:
        return self.get("/ping")

    def search(self, query: str) -> dict:
        return self.get("/search", {"query": query})

    def coin(self, coin_id: str) -> dict:
        return self.get(
            f"/coins/{coin_id}",
            {
                "localization": "false",
                "tickers": "false",
                "market_data": "true",
                "community_data": "false",
                "developer_data": "false",
                "sparkline": "false",
            },
        )

    def coin_by_solana_contract(self, address: str) -> dict:
        """Look up a CoinGecko coin by its Solana mint (contract) address."""
        return self.get(f"/coins/solana/contract/{address}")

    def markets(self, coin_ids: list[str]) -> list:
        return self.get(
            "/coins/markets",
            {
                "vs_currency": "usd",
                "ids": ",".join(coin_ids),
                "price_change_percentage": "7d,30d",
            },
        )

    def market_chart(self, coin_id: str, days: int = 30) -> dict:
        return self.get(
            f"/coins/{coin_id}/market_chart",
            {"vs_currency": "usd", "days": days},
        )

    # -- Onchain (Solana) endpoints --------------------------------------------
    def onchain_token(self, address: str) -> dict:
        """CoinGecko onchain data for one Solana SPL token, by mint address."""
        return self.get(f"/onchain/networks/solana/tokens/{address}")

    def onchain_top_pools(self, address: str) -> dict:
        """Top liquidity pools for a Solana token, via the documented
        ``/onchain/networks/{network}/tokens/{token_address}/pools`` endpoint
        ("Top pools by token contract address" in the CoinGecko docs).
        Requires an API key (401 without one). Note: there is no
        ``.../top_pools`` path endpoint -- ``top_pools`` is only an
        ``include`` parameter on the token endpoint; the old path returns
        404 even with a valid key (verified 3 Dec 2026)."""
        return self.get(f"/onchain/networks/solana/tokens/{address}/pools")

    def onchain_token_info(self, address: str) -> dict:
        """Token info for a Solana token (GeckoTerminal-backed): security
        fields (mint/freeze authority, honeypot flag), GT Score, holder
        distribution and developer holding. Requires an API key."""
        return self.get(f"/onchain/networks/solana/tokens/{address}/info")

    def onchain_top_holders(self, address: str) -> dict:
        """Top holder accounts for a Solana token: address, label, amount,
        percentage of supply and USD value per holder. Requires an API key."""
        return self.get(f"/onchain/networks/solana/tokens/{address}/top_holders")
