"""Gradio front-end for the Token Due-Diligence Agent — Hugging Face Space.

The Flask UI in ``app/web.py`` stays the local/Render front-end; this module
is a thin Gradio wrapper over the exact same agent package (``app.agent``,
``app.screener``, ``app.store``, ``app.render_html``) so the agent can run on
a free Hugging Face Gradio Space (ZeroGPU). No logic is duplicated here:
reports, scores, flags and the screener all come from the ``app/`` modules.

Run locally:
    pip install -r requirements-space.txt
    python gradio_app.py            # http://127.0.0.1:7860

On the Space there is no CoinGecko API key, so the agent runs in the public
API mode: market data is complete, but onchain pool detail may be limited
(CoinGecko answers 401 for pool-level data without a key) — the report says
so itself wherever a field could not be fetched. Nothing is invented.

ZeroGPU note: the agent does no GPU work (it calls a REST API), so the
handler functions are plain functions. The ``spaces`` package is imported
defensively — present on ZeroGPU Spaces, absent locally — purely so this
file behaves identically in both places.
"""

from __future__ import annotations

import html
import re

try:  # Present on Hugging Face ZeroGPU Spaces; not needed (or installed) locally.
    import spaces  # noqa: F401
except Exception:  # pragma: no cover - local runs without the spaces package
    spaces = None

import gradio as gr

from app import store
from app.agent import DueDiligenceAgent
from app.client import ApiError, CoinGeckoClient
from app.render_html import CSS, render_report_html
from app.screener import Screener

HEADER = """\
# 🛡️ Solana Token Due-Diligence Agent

Give the agent a Solana token and it does the homework: it pulls **live market
and onchain data from the CoinGecko API**, scores the token on a published
0–100 rubric, flags the risks and gives a plain-language verdict. The
**Watchlist screener** tab screens the whole watchlist in one run, ranks every
token, and keeps an auditable decision log of every verdict.

**Grounding rule:** every number comes from a CoinGecko API response, or is a
statistic computed from API-returned price history (labelled *computed*). If
CoinGecko does not report a field, the output says so — values are never
invented.

> ⚠️ This hosted demo runs on CoinGecko's **public API (no key)**, so some
> onchain fields — pool-level liquidity in particular — may be limited.
> Built for the CoinGecko "Long Tail" hackathon (Superteam Earn, AI Agents
> track). Source: https://github.com/Clintobi/token-due-diligence-agent
"""

# The Flask stylesheet styles the whole page (a `body { ... }` rule); inside
# Gradio only the component classes are wanted, so that one rule is dropped
# and the fragment is wrapped in the same `.wrap` container the Flask UI uses.
_FRAGMENT_CSS = re.sub(r"(?m)^body \{[^}]*\}\n?", "", CSS, count=1)


def _html_page(fragment: str) -> str:
    return f"<style>{_FRAGMENT_CSS}</style><div class=\"wrap\">{fragment}</div>"


def _error_html(message: str) -> str:
    return _html_page(
        f"<div class=\"error\"><strong>Could not complete that lookup.</strong><br>"
        f"{html.escape(message)}</div>"
    )


# --------------------------------------------------------------------- tabs
def run_report(query: str, client: CoinGeckoClient | None = None) -> str:
    """Tab 1 handler: build one due-diligence report and render it as HTML.

    Never raises — an unknown token, a rate limit or any API failure becomes
    a plain message in the UI. ``client`` is injectable for tests.
    """
    query = (query or "").strip()
    if not query:
        return _error_html(
            "Enter a token first: a ticker (e.g. BONK), a CoinGecko coin id "
            "(e.g. solana) or a Solana mint address."
        )
    try:
        report = DueDiligenceAgent(client).build_report(query)
    except (ApiError, ValueError) as exc:
        return _error_html(str(exc))
    except Exception as exc:  # network failure, timeout, unexpected payload...
        return _error_html(f"Something went wrong fetching that token: {exc}")

    # Decision-log logging is best-effort, exactly as in the Flask layer:
    # on the Space the storage may be read-only or ephemeral, and a logging
    # failure must never sink the report the user asked for.
    try:
        store.save_scan(
            [store.entry_from_report(report)],
            kind="report",
            api_mode=report.get("api_mode"),
        )
    except Exception:
        pass

    return _html_page(render_report_html(report))


def _screener_markdown(scan: dict, alerts: list[dict]) -> str:
    lines: list[str] = [
        f"### Latest scan — {scan.get('scanned_at_utc') or ''} "
        f"(API mode: {scan.get('api_mode') or ''})",
        "",
        "| # | Token | Price | Market cap | 30d | Volatility | Score | Grade |",
        "|--:|---|--:|--:|--:|--:|--:|---|",
    ]
    for e in scan["entries"]:
        price = e.get("price_usd")
        price_txt = "not reported" if price is None else (
            f"${price:,.2f}" if abs(price) >= 0.01 else f"${price:.8f}".rstrip("0")
        )
        mcap = e.get("market_cap_usd")
        mcap_txt = "not reported" if mcap is None else f"${mcap:,.0f}"
        chg = e.get("change_30d_pct")
        chg_txt = "not reported" if chg is None else f"{chg:+.1f}%"
        vol = e.get("daily_volatility_pct")
        vol_txt = "not reported" if vol is None else f"{vol:.1f}%"
        score_txt = "n/r" if e.get("score") is None else str(e["score"])
        grade = (e.get("grade") or "").split(" — ")[0]
        name = f"{e.get('name') or e.get('query')} ({e.get('symbol') or '?'})"
        lines.append(
            f"| {e.get('rank', '')} | {name} | {price_txt} | {mcap_txt} | "
            f"{chg_txt} | {vol_txt} | {score_txt} | {grade} |"
        )
    for err in scan.get("errors") or []:
        lines.append(f"\n> ⚠️ **{err['query']}** failed: {err['error']}")

    lines += ["", "**Verdicts**", ""]
    for e in scan["entries"]:
        lines.append(f"- **{e.get('symbol') or e.get('query')}** — {e.get('verdict')}")

    if alerts:
        lines += ["", "### Recent monitor alerts", ""]
        for a in alerts:
            lines.append(f"- **{a.get('kind')}** · {a.get('ts_utc')} — {a.get('message')}")

    lines += [
        "",
        "_All figures from the CoinGecko API; scores are computed from those "
        "figures by the published rubric in `app/scoring.py`._",
    ]
    return "\n".join(lines)


def run_screener(client: CoinGeckoClient | None = None) -> str:
    """Tab 2 handler: run one watchlist scan and render it as Markdown.

    The scan itself already treats decision-log persistence as best-effort;
    reading recent alerts is wrapped the same way, so storage problems on the
    Space degrade the extras, never the scan.
    """
    try:
        scan = Screener(client).scan(kind="scan")
    except Exception as exc:
        return (
            "### The scan could not run\n\n"
            f"{exc}\n\nThe public CoinGecko API is rate-limited — wait a "
            "minute and try again."
        )
    try:
        alerts = store.recent_alerts(limit=10)
    except Exception:
        alerts = []
    return _screener_markdown(scan, alerts)


# ----------------------------------------------------------------------- UI
def build_ui() -> gr.Blocks:
    with gr.Blocks(title="Solana Token Due-Diligence Agent") as demo:
        gr.Markdown(HEADER)
        with gr.Tabs():
            with gr.TabItem("Token report"):
                gr.Markdown(
                    "Paste a **ticker** (BONK), a **CoinGecko coin id** (solana) "
                    "or a **Solana mint address**. A full report takes "
                    "~1–3 minutes on the public API (rate-limited)."
                )
                token_in = gr.Textbox(
                    label="Token",
                    placeholder="BONK, solana, or DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",
                )
                run_btn = gr.Button("Run due diligence", variant="primary")
                report_out = gr.HTML(label="Due-diligence report")
                run_btn.click(run_report, inputs=token_in, outputs=report_out)
                token_in.submit(run_report, inputs=token_in, outputs=report_out)
            with gr.TabItem("Watchlist screener"):
                gr.Markdown(
                    "One run screens every token on the watchlist "
                    "(`watchlist.json`: SOL, BONK, JUP, WIF, JTO), scores and "
                    "ranks them, and logs the scan. Expect ~3–6 minutes on "
                    "the public API — tokens are paced to respect its rate "
                    "limit."
                )
                scan_btn = gr.Button("Run watchlist scan", variant="primary")
                scan_out = gr.Markdown(label="Screener results")
                scan_btn.click(run_screener, inputs=None, outputs=scan_out)
    return demo


demo = build_ui()

if __name__ == "__main__":
    demo.launch()
