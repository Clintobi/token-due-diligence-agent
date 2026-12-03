"""Minimal Flask web UI for the Token Due-Diligence Agent.

Run:
    python -m app.web            # http://127.0.0.1:5000

Routes:
    GET  /              -- form + report (query param ?token=...)
    POST /              -- form submit (field: token)
    GET  /api/report?token=...   -- JSON report
    GET  /health        -- {"status": "ok", "api_mode": ...}
"""

from __future__ import annotations

import html

from flask import Flask, jsonify, request

from .agent import DueDiligenceAgent
from .client import ApiError, CoinGeckoClient
from .render import render_text

app = Flask(__name__)

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Solana Token Due-Diligence Agent</title>
<style>
  body { font-family: system-ui, sans-serif; margin: 2rem auto; max-width: 820px; padding: 0 1rem; }
  form { display: flex; gap: .5rem; margin: 1rem 0; }
  input[type=text] { flex: 1; padding: .6rem; font-size: 1rem; }
  button { padding: .6rem 1.2rem; font-size: 1rem; cursor: pointer; }
  pre { background: #111; color: #eee; padding: 1rem; overflow-x: auto; white-space: pre-wrap; }
  .error { background: #fee; border: 1px solid #c66; padding: 1rem; }
  .hint { color: #555; font-size: .9rem; }
</style>
</head>
<body>
<h1>Solana Token Due-Diligence Agent</h1>
<p>Paste a <strong>Solana token mint address</strong> or a <strong>ticker / CoinGecko coin id</strong>
(e.g. <code>solana</code>, <code>BONK</code>, or the wrapped SOL mint
<code>So11111111111111111111111111111111111111112</code>) and get a structured
due-diligence report built entirely from live CoinGecko data.</p>
<form method="post" action="/">
  <input type="text" name="token" placeholder="Mint address or ticker" value="__TOKEN__" required>
  <button type="submit">Run report</button>
</form>
<p class="hint">API mode: __API_MODE__. Every number in the report comes from the CoinGecko API;
missing fields are stated, never invented.</p>
__RESULT__
</body>
</html>"""


def _render_page(token: str = "", result_html: str = "") -> str:
    client = CoinGeckoClient()
    return (
        PAGE.replace("__TOKEN__", html.escape(token, quote=True))
        .replace("__API_MODE__", html.escape(client.mode))
        .replace("__RESULT__", result_html)
    )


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
    result_html = ""
    if request.method == "POST":
        token = (request.form.get("token") or "").strip()
    else:
        token = (request.args.get("token") or "").strip()
    if token:
        try:
            report = DueDiligenceAgent().build_report(token)
            result_html = "<pre>" + html.escape(render_text(report)) + "</pre>"
        except (ApiError, ValueError) as exc:
            result_html = f'<div class="error">Error: {html.escape(str(exc))}</div>'
    return _render_page(token, result_html)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
