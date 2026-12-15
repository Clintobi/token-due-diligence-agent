"""Decision log — the agent's auditable track record.

Every scan the agent runs (single-token reports included, when the caller
chooses to log them) is persisted to a local SQLite database at
``data/agent.db`` (the ``data/`` directory is git-ignored: it holds live run
data, not source). Each entry stores the timestamp, the token, the key
figures behind the verdict, the score and the verdict itself, so anyone can
later check what the agent said, when, and on what data.

Alerts raised by the monitor are stored in the same database.
"""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


def _default_db_path() -> Path:
    # AGENT_DB_PATH wins when set. On Vercel (and other serverless hosts)
    # the deployment bundle is read-only, so the log goes to /tmp instead:
    # writable, but ephemeral — it lasts only as long as the function
    # instance, which is acceptable for the hosted demo.
    if os.environ.get("AGENT_DB_PATH"):
        return Path(os.environ["AGENT_DB_PATH"])
    if os.environ.get("VERCEL"):
        return Path("/tmp/agent.db")
    return Path(__file__).resolve().parent.parent / "data" / "agent.db"


DB_PATH = _default_db_path()

SCHEMA = """
CREATE TABLE IF NOT EXISTS scans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_utc TEXT NOT NULL,
    kind TEXT NOT NULL,               -- 'scan' | 'report' | 'check' | 'monitor'
    api_mode TEXT,
    token_count INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scan_id INTEGER NOT NULL REFERENCES scans(id),
    query TEXT,
    coin_id TEXT,
    symbol TEXT,
    name TEXT,
    mint_address TEXT,
    price_usd REAL,
    market_cap_usd REAL,
    total_volume_24h_usd REAL,
    onchain_reserve_usd REAL,
    change_30d_pct REAL,
    daily_volatility_pct REAL,
    score INTEGER,
    grade TEXT,
    verdict TEXT,
    risk_flags TEXT,                  -- JSON list of {level, message}
    figures TEXT                      -- JSON blob of the full key figures
);
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_utc TEXT NOT NULL,
    scan_id INTEGER REFERENCES scans(id),
    coin_id TEXT,
    symbol TEXT,
    kind TEXT NOT NULL,               -- price_move | new_risk_flag | flag_cleared | liquidity_drop | score_drop | score_rise
    message TEXT NOT NULL,
    details TEXT                      -- JSON
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def connect(db_path: Path | None = None) -> sqlite3.Connection:
    path = db_path or DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def entry_from_report(report: dict) -> dict:
    """Flatten a due-diligence report into a decision-log entry."""
    token = report.get("token") or {}
    snap = report.get("market_snapshot") or {}
    liq = report.get("liquidity_volume") or {}
    trend = report.get("trend") or {}
    score = report.get("score") or {}
    security = report.get("security") or {}
    sec_summary = security.get("summary") or {}
    sec_gate = security.get("gate") or {}
    return {
        "query": report.get("query"),
        "coin_id": token.get("coin_id"),
        "symbol": token.get("symbol"),
        "name": token.get("name"),
        "mint_address": token.get("mint_address"),
        "price_usd": snap.get("price_usd"),
        "market_cap_usd": snap.get("market_cap_usd"),
        "total_volume_24h_usd": snap.get("total_volume_24h_usd"),
        "onchain_reserve_usd": liq.get("onchain_total_reserve_usd"),
        "change_30d_pct": trend.get("change_pct"),
        "daily_volatility_pct": trend.get("daily_volatility_pct"),
        "score": score.get("total"),
        "grade": score.get("grade"),
        "verdict": report.get("verdict"),
        "risk_flags": report.get("risk_flags") or [],
        "figures": {
            "price_change_24h_pct": snap.get("price_change_24h_pct"),
            "price_change_7d_pct": snap.get("price_change_7d_pct"),
            "fully_diluted_valuation_usd": snap.get("fully_diluted_valuation_usd"),
            "volume_to_market_cap_ratio": liq.get("volume_to_market_cap_ratio"),
            "onchain_volume_24h_usd": liq.get("onchain_volume_24h_usd"),
            "top_pool": liq.get("top_pool"),
            "score_components": (score.get("components") or {}),
            "api_mode": report.get("api_mode"),
            "security_gate_triggered": bool(sec_gate.get("triggered")),
            "security_gate_reasons": sec_gate.get("reasons") or [],
            "security": {
                "mint_authority_live": sec_summary.get("mint_authority_live"),
                "freeze_authority_live": sec_summary.get("freeze_authority_live"),
                "honeypot": sec_summary.get("honeypot"),
                "gt_score": sec_summary.get("gt_score"),
                "holder_count": sec_summary.get("holder_count"),
                "top10_pct": sec_summary.get("top10_pct"),
                "top1_pct": sec_summary.get("top1_pct"),
                "rpc_slot": sec_summary.get("rpc_slot"),
                "mismatches": sec_summary.get("mismatches") or [],
            } if security else None,
        },
    }


def save_scan(entries: list[dict], kind: str = "scan", api_mode: str | None = None,
              conn: sqlite3.Connection | None = None) -> int:
    """Persist one scan (a list of entries from entry_from_report). Returns scan id."""
    own = conn is None
    conn = conn or connect()
    try:
        cur = conn.execute(
            "INSERT INTO scans (ts_utc, kind, api_mode, token_count) VALUES (?, ?, ?, ?)",
            (_now(), kind, api_mode, len(entries)),
        )
        scan_id = cur.lastrowid
        for e in entries:
            conn.execute(
                """INSERT INTO entries (scan_id, query, coin_id, symbol, name, mint_address,
                       price_usd, market_cap_usd, total_volume_24h_usd, onchain_reserve_usd,
                       change_30d_pct, daily_volatility_pct, score, grade, verdict,
                       risk_flags, figures)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    scan_id, e.get("query"), e.get("coin_id"), e.get("symbol"), e.get("name"),
                    e.get("mint_address"), e.get("price_usd"), e.get("market_cap_usd"),
                    e.get("total_volume_24h_usd"), e.get("onchain_reserve_usd"),
                    e.get("change_30d_pct"), e.get("daily_volatility_pct"), e.get("score"),
                    e.get("grade"), e.get("verdict"),
                    json.dumps(e.get("risk_flags") or []),
                    json.dumps(e.get("figures") or {}, default=str),
                ),
            )
        conn.commit()
        return scan_id
    finally:
        if own:
            conn.close()


def save_alerts(alerts: list[dict], scan_id: int | None = None,
                conn: sqlite3.Connection | None = None) -> None:
    own = conn is None
    conn = conn or connect()
    try:
        for a in alerts:
            conn.execute(
                "INSERT INTO alerts (ts_utc, scan_id, coin_id, symbol, kind, message, details) VALUES (?,?,?,?,?,?,?)",
                (_now(), scan_id, a.get("coin_id"), a.get("symbol"), a.get("kind"),
                 a.get("message"), json.dumps(a.get("details") or {}, default=str)),
            )
        conn.commit()
    finally:
        if own:
            conn.close()


def _row_to_entry(row: sqlite3.Row) -> dict:
    entry = dict(row)
    for field in ("risk_flags", "figures"):
        try:
            entry[field] = json.loads(entry.get(field) or ("[]" if field == "risk_flags" else "{}"))
        except (ValueError, TypeError):
            entry[field] = [] if field == "risk_flags" else {}
    return entry


def get_scan(scan_id: int, conn: sqlite3.Connection | None = None) -> dict | None:
    own = conn is None
    conn = conn or connect()
    try:
        scan = conn.execute("SELECT * FROM scans WHERE id = ?", (scan_id,)).fetchone()
        if scan is None:
            return None
        rows = conn.execute("SELECT * FROM entries WHERE scan_id = ? ORDER BY id", (scan_id,)).fetchall()
        result = dict(scan)
        result["entries"] = [_row_to_entry(r) for r in rows]
        return result
    finally:
        if own:
            conn.close()


WATCHLIST_KINDS = ("scan", "check", "monitor")


def latest_scan(before_id: int | None = None, kinds: tuple[str, ...] | None = None,
                conn: sqlite3.Connection | None = None) -> dict | None:
    """Most recent scan; with before_id, the most recent scan strictly before it.

    ``kinds`` restricts to scan kinds (e.g. WATCHLIST_KINDS) so single-token
    'report' scans never pose as watchlist scans for the screener/monitor."""
    own = conn is None
    conn = conn or connect()
    try:
        clauses, params = [], []
        if before_id is not None:
            clauses.append("id < ?")
            params.append(before_id)
        if kinds:
            clauses.append("kind IN (%s)" % ",".join("?" * len(kinds)))
            params.extend(kinds)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        row = conn.execute(f"SELECT id FROM scans{where} ORDER BY id DESC LIMIT 1", params).fetchone()
        if row is None:
            return None
        return get_scan(row["id"], conn=conn)
    finally:
        if own:
            conn.close()


def recent_entries(limit: int = 20, conn: sqlite3.Connection | None = None) -> list[dict]:
    own = conn is None
    conn = conn or connect()
    try:
        rows = conn.execute(
            """SELECT e.*, s.ts_utc AS scan_ts_utc, s.kind AS scan_kind
               FROM entries e JOIN scans s ON s.id = e.scan_id
               ORDER BY e.id DESC LIMIT ?""",
            (limit,),
        ).fetchall()
        return [_row_to_entry(r) for r in rows]
    finally:
        if own:
            conn.close()


def recent_alerts(limit: int = 20, conn: sqlite3.Connection | None = None) -> list[dict]:
    own = conn is None
    conn = conn or connect()
    try:
        rows = conn.execute("SELECT * FROM alerts ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        out = []
        for r in rows:
            a = dict(r)
            try:
                a["details"] = json.loads(a.get("details") or "{}")
            except (ValueError, TypeError):
                a["details"] = {}
            out.append(a)
        return out
    finally:
        if own:
            conn.close()
