"""Flask web UI for the Token Due-Diligence Agent.

Run:
    python -m app.web            # http://127.0.0.1:5000
    gunicorn app.web:app         # optional production server

Routes:
    GET  /                       token lookup form + styled report
    POST /                       form submit
    GET  /screener               ranked watchlist from the latest logged scan,
                                 recent decision-log entries and alerts
    POST /screener/run           run a fresh watchlist scan, then show it
    GET  /api/report?token=...   JSON due-diligence report
    GET  /api/screener           JSON of the latest logged scan
    POST /api/screener/run       run a scan, return it as JSON
    GET  /api/history            recent decision-log entries + alerts as JSON
    GET  /health                 {"status": "ok", "api_mode": ...}
"""

from __future__ import annotations

import html

from flask import Flask, jsonify, redirect, request, url_for

from . import store
from .agent import DueDiligenceAgent
from .client import ApiError, CoinGeckoClient
from .render_html import lookup_form, page, render_report_html, render_screener_html
from .screener import Screener

app = Flask(__name__)


def _stored_scan_for_display() -> dict | None:
    try:
        scan = store.latest_scan(kinds=store.WATCHLIST_KINDS)
    except Exception:
        # Decision-log storage unavailable (e.g. read-only serverless
        # filesystem): the screener page degrades to its empty state
        # instead of failing.
        return None
    if not scan:
        return None
    entries = sorted(
        scan["entries"],
        key=lambda e: (e.get("score") is None, -(e.get("score") or 0)),
    )
    for i, e in enumerate(entries, 1):
        e["rank"] = i
    scan["entries"] = entries
    scan["scan_id"] = scan.get("id")
    scan["scanned_at_utc"] = scan.get("ts_utc")
    scan["errors"] = []
    return scan


@app.get("/health")
def health():
    return jsonify({"status": "ok", "api_mode": CoinGeckoClient().mode})


@app.get("/api/report")
def api_report():
    token = (request.args.get("token") or "").strip()
    if not token:
        return jsonify({"error": "Missing ?token= parameter"}), 400
    try:
        report = DueDiligenceAgent().build_report(token)
    except (ApiError, ValueError) as exc:
        return jsonify({"error": str(exc)}), 502
    return jsonify(report)


@app.route("/", methods=["GET", "POST"])
def index():
    token = ""
    if request.method == "POST":
        token = (request.form.get("token") or "").strip()
    else:
        token = (request.args.get("token") or "").strip()

    body = (
        "<h1>Solana Token Due-Diligence Agent</h1>"
        "<p class=\"sub\">Paste a Solana mint address, a ticker or a CoinGecko coin id. The agent pulls "
        "live CoinGecko market and onchain Solana data, scores the token on a published rubric, flags "
        "the risks and gives a plain-language verdict. Every number is from the CoinGecko API — missing "
        "data is stated, never invented.</p>"
        + lookup_form(token)
    )
    if token:
        try:
            report = DueDiligenceAgent().build_report(token)
            try:
                store.save_scan([store.entry_from_report(report)], kind="report",
                                api_mode=report["api_mode"])
            except Exception:
                # Logging is best-effort: a storage failure (e.g. a
                # read-only serverless filesystem) must not sink the report.
                pass
            body += render_report_html(report)
        except (ApiError, ValueError) as exc:
            body += f"<div class=\"error\">Error: {html.escape(str(exc))}</div>"
    return page("Solana Token Due-Diligence Agent", body)


@app.get("/screener")
def screener_page():
    scan = _stored_scan_for_display()
    try:
        history = store.recent_entries(limit=10)
        alerts = store.recent_alerts(limit=10)
    except Exception:
        history, alerts = [], []
    return render_screener_html(scan, history, alerts)


@app.post("/screener/run")
def screener_run():
    Screener().scan(kind="scan")
    return redirect(url_for("screener_page"))


@app.get("/api/screener")
def api_screener():
    try:
        scan = store.latest_scan(kinds=store.WATCHLIST_KINDS)
    except Exception:
        scan = None
    if not scan:
        return jsonify({"error": "No scans logged yet. POST /api/screener/run or run `python -m app.cli scan`."}), 404
    return jsonify(scan)


@app.post("/api/screener/run")
def api_screener_run():
    scan = Screener().scan(kind="scan")
    out = {k: v for k, v in scan.items() if k != "reports"}
    return jsonify(out)


@app.get("/api/history")
def api_history():
    try:
        entries = store.recent_entries(limit=50)
        alerts = store.recent_alerts(limit=50)
    except Exception:
        entries, alerts = [], []
    return jsonify({
        "entries": entries,
        "alerts": alerts,
    })


if __name__ == "__main__":
    import os

    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")))
