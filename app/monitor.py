"""Monitor — change detection between scans.

The monitor compares a fresh scan against the previous scan in the decision
log and raises alerts for material changes:

- **price_move**      price moved at least ``price_threshold_pct`` (default 5%)
                      since the previous scan, either direction;
- **new_risk_flag**   a medium/high risk flag appeared that was not in the
                      previous scan's flag set for that token;
- **flag_cleared**    a medium/high flag from the previous scan is gone;
- **liquidity_drop**  onchain pool reserves fell at least
                      ``liquidity_drop_pct`` (default 20%);
- **score_drop / score_rise**  the overall score moved at least
                      ``score_threshold`` points (default 10).

Two ways to run it:

- ``check`` — one-shot: scan now, diff against the previous logged scan,
  store the new scan and the alerts. Ideal for cron and for demos.
- ``loop`` — repeat ``check`` every ``interval`` seconds.

Every comparison uses only figures the agent itself logged from CoinGecko
responses; if a figure is missing in either scan, that check is skipped for
that token rather than guessed.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone

from . import store
from .client import CoinGeckoClient
from .screener import Screener

DEFAULTS = {
    "price_threshold_pct": 5.0,
    "liquidity_drop_pct": 20.0,
    "score_threshold": 10,
}


def _flag_keys(entry: dict) -> set[str]:
    """Stable identity for a flag: its first sentence fragment, lowercased.

    Flag messages embed live numbers, so identity is taken from the part
    before the first ':' or ';' — e.g. 'thin onchain liquidity'."""
    keys = set()
    for flag in entry.get("risk_flags") or []:
        if flag.get("level") in ("high", "medium"):
            msg = (flag.get("message") or "").split(":")[0].split(";")[0].strip().lower()
            if msg:
                keys.add(msg)
    return keys


def diff_scans(previous: dict | None, current_entries: list[dict],
               thresholds: dict | None = None) -> list[dict]:
    """Compare current entries against a previous scan dict (store shape)."""
    th = {**DEFAULTS, **(thresholds or {})}
    if not previous:
        return []
    prev_by_id = {}
    for e in previous.get("entries") or []:
        key = e.get("coin_id") or e.get("symbol")
        if key:
            prev_by_id[key] = e

    alerts: list[dict] = []
    for cur in current_entries:
        key = cur.get("coin_id") or cur.get("symbol")
        prev = prev_by_id.get(key) if key else None
        if prev is None:
            continue
        sym = cur.get("symbol") or key

        # --- price move
        p_old, p_new = prev.get("price_usd"), cur.get("price_usd")
        if p_old and p_new:
            move = (p_new / p_old - 1) * 100
            if abs(move) >= th["price_threshold_pct"]:
                alerts.append({
                    "coin_id": cur.get("coin_id"), "symbol": sym, "kind": "price_move",
                    "message": f"{sym} price moved {move:+.2f}% since the previous scan "
                               f"(${p_old:,.6g} -> ${p_new:,.6g}).",
                    "details": {"previous_price_usd": p_old, "current_price_usd": p_new, "move_pct": move},
                })

        # --- risk flags appearing / clearing
        prev_flags, cur_flags = _flag_keys(prev), _flag_keys(cur)
        for flag in sorted(cur_flags - prev_flags):
            alerts.append({
                "coin_id": cur.get("coin_id"), "symbol": sym, "kind": "new_risk_flag",
                "message": f"{sym} has a NEW risk flag: {flag}.",
                "details": {"flag": flag},
            })
        for flag in sorted(prev_flags - cur_flags):
            alerts.append({
                "coin_id": cur.get("coin_id"), "symbol": sym, "kind": "flag_cleared",
                "message": f"{sym} risk flag cleared: {flag}.",
                "details": {"flag": flag},
            })

        # --- onchain liquidity drop
        r_old, r_new = prev.get("onchain_reserve_usd"), cur.get("onchain_reserve_usd")
        if r_old and r_new:
            drop = (1 - r_new / r_old) * 100
            if drop >= th["liquidity_drop_pct"]:
                alerts.append({
                    "coin_id": cur.get("coin_id"), "symbol": sym, "kind": "liquidity_drop",
                    "message": f"{sym} onchain pool reserves fell {drop:.1f}% since the previous scan "
                               f"(${r_old:,.0f} -> ${r_new:,.0f}).",
                    "details": {"previous_reserve_usd": r_old, "current_reserve_usd": r_new, "drop_pct": drop},
                })

        # --- score movement
        s_old, s_new = prev.get("score"), cur.get("score")
        if s_old is not None and s_new is not None and abs(s_new - s_old) >= th["score_threshold"]:
            kind = "score_drop" if s_new < s_old else "score_rise"
            alerts.append({
                "coin_id": cur.get("coin_id"), "symbol": sym, "kind": kind,
                "message": f"{sym} score moved {s_new - s_old:+d} points ({s_old} -> {s_new}).",
                "details": {"previous_score": s_old, "current_score": s_new},
            })
    return alerts


def check_once(tokens: list[str] | None = None, thresholds: dict | None = None,
               kind: str = "check", client: CoinGeckoClient | None = None) -> dict:
    """Scan now, diff against the previous logged scan, persist both."""
    screener = Screener(client)
    scan = screener.scan(tokens, kind=kind, persist=True)
    previous = store.latest_scan(before_id=scan.get("scan_id"), kinds=store.WATCHLIST_KINDS)
    alerts = diff_scans(previous, scan["entries"], thresholds)
    if alerts and scan.get("scan_id"):
        store.save_alerts(alerts, scan_id=scan["scan_id"])
    return {
        "scan": scan,
        "previous_scan_id": previous.get("id") if previous else None,
        "alerts": alerts,
        "checked_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    }


def run_loop(tokens: list[str] | None = None, thresholds: dict | None = None,
             interval_seconds: int = 300, iterations: int | None = None,
             on_result=None) -> None:
    """Repeat check_once on an interval. iterations=None runs forever."""
    count = 0
    while iterations is None or count < iterations:
        result = check_once(tokens, thresholds, kind="monitor")
        count += 1
        if on_result:
            on_result(result)
        if iterations is not None and count >= iterations:
            break
        time.sleep(interval_seconds)


def render_alerts_text(result: dict) -> str:
    lines = [f"Monitor check at {result['checked_at_utc']} "
             f"(scan #{result['scan'].get('scan_id')}, compared with scan "
             f"#{result['previous_scan_id'] if result['previous_scan_id'] else 'none'}):"]
    if result["previous_scan_id"] is None:
        lines.append("No previous scan in the decision log -- this scan is the baseline. No alerts.")
    elif not result["alerts"]:
        lines.append("No material changes detected under the current thresholds.")
    for a in result["alerts"]:
        lines.append(f"[ALERT:{a['kind']}] {a['message']}")
    return "\n".join(lines)
