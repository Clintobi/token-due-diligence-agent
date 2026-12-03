"""Watchlist screener — the agent behaviour on top of the single-token
due-diligence report.

One scan runs the full due-diligence report for every token on the
watchlist, scores each one (see scoring.py), ranks them, and persists the
whole scan to the decision log (see store.py). A token that fails to fetch
becomes an error row in the table -- it is never silently dropped.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone

from . import store
from .agent import DueDiligenceAgent
from .client import ApiError, CoinGeckoClient
from .watchlist import load_watchlist


class Screener:
    def __init__(self, client: CoinGeckoClient | None = None):
        self.client = client or CoinGeckoClient()
        self.agent = DueDiligenceAgent(self.client)

    def scan(self, tokens: list[str] | None = None, kind: str = "scan",
             persist: bool = True) -> dict:
        tokens = tokens if tokens is not None else load_watchlist()
        reports: list[dict] = []
        errors: list[dict] = []
        for i, token in enumerate(tokens):
            if i and not self.client.api_key:
                # Public API is tightly rate-limited; pace the scan so one
                # token's burst does not starve the next (observed live:
                # WIF failing mid-scan on the public Space).
                time.sleep(7)
            try:
                reports.append(self.agent.build_report(token))
            except (ApiError, ValueError) as exc:
                errors.append({"query": token, "error": str(exc)})

        entries = [store.entry_from_report(r) for r in reports]
        # Rank: scored entries first (score descending), unscored last.
        ranked = sorted(
            entries,
            key=lambda e: (e["score"] is None, -(e["score"] or 0)),
        )
        for i, entry in enumerate(ranked, 1):
            entry["rank"] = i

        scan_id = None
        if persist and entries:
            try:
                scan_id = store.save_scan(entries, kind=kind, api_mode=self.client.mode)
            except Exception:
                # Logging is best-effort (e.g. read-only serverless
                # filesystem): the scan result still stands without it.
                scan_id = None

        return {
            "scan_id": scan_id,
            "kind": kind,
            "scanned_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "api_mode": self.client.mode,
            "entries": ranked,
            "errors": errors,
            "reports": {r["token"].get("coin_id") or r["query"]: r for r in reports},
        }


def render_screener_text(scan: dict) -> str:
    lines: list[str] = []
    lines.append("=" * 100)
    lines.append(f"WATCHLIST SCREENER -- scanned {scan['scanned_at_utc']} | API mode: {scan['api_mode']}")
    if scan.get("scan_id"):
        lines.append(f"Decision log: scan #{scan['scan_id']} saved to data/agent.db")
    lines.append("=" * 100)
    header = f"{'#':>2}  {'Token':<28} {'Price':>14} {'Mkt cap':>15} {'30d':>8} {'Volat.':>7} {'Score':>6}  Grade"
    lines.append(header)
    lines.append("-" * 100)
    for e in scan["entries"]:
        name = f"{e.get('name') or e.get('query')} ({e.get('symbol') or '?'})"[:28]
        price = e.get("price_usd")
        price_txt = "n/r" if price is None else (f"${price:,.2f}" if abs(price) >= 0.01 else f"${price:.8f}".rstrip("0"))
        mcap = e.get("market_cap_usd")
        mcap_txt = "n/r" if mcap is None else f"${mcap:,.0f}"
        chg = e.get("change_30d_pct")
        chg_txt = "n/r" if chg is None else f"{chg:+.1f}%"
        vol = e.get("daily_volatility_pct")
        vol_txt = "n/r" if vol is None else f"{vol:.1f}%"
        score_txt = "n/r" if e.get("score") is None else str(e["score"])
        grade = (e.get("grade") or "").split(" — ")[0]
        lines.append(f"{e['rank']:>2}  {name:<28} {price_txt:>14} {mcap_txt:>15} {chg_txt:>8} {vol_txt:>7} {score_txt:>6}  {grade}")
    for err in scan["errors"]:
        lines.append(f"!!  {err['query']}: FAILED -- {err['error']}")
    lines.append("")
    lines.append("Verdicts:")
    for e in scan["entries"]:
        lines.append(f"- {e.get('symbol') or e.get('query')}: {e.get('verdict')}")
    lines.append("")
    lines.append("All figures from the CoinGecko API (see per-token reports); scores are")
    lines.append("computed from those figures by the published rubric in app/scoring.py.")
    return "\n".join(lines)
