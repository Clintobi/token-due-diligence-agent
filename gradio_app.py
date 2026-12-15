"""Gradio front-end for the Token Due-Diligence Agent — Hugging Face Space.

The Flask UI in ``app/web.py`` stays the local/Render front-end; this module
is a thin Gradio wrapper over the exact same agent package (``app.agent``,
``app.screener``, ``app.store``, ``app.render_html``) so the agent can run on
a free Hugging Face Gradio Space (ZeroGPU). No logic is duplicated here:
reports, scores, flags and the screener all come from the ``app/`` modules.

Run locally:
    pip install -r requirements-space.txt
    python gradio_app.py            # http://127.0.0.1:7860

The report shows the active API mode and any data gaps.

ZeroGPU note: the agent does no GPU work (it calls a REST API), so the
handler functions are plain functions. The ``spaces`` package is imported
defensively — present on ZeroGPU Spaces, absent locally — purely so this
file behaves identically in both places.
"""

from __future__ import annotations

import html

try:  # Present on Hugging Face ZeroGPU Spaces; not needed (or installed) locally.
    import spaces  # noqa: F401
except Exception:  # pragma: no cover - local runs without the spaces package
    spaces = None

import gradio as gr

from app import store
from app.agent import DueDiligenceAgent
from app.client import ApiError, CoinGeckoClient
from app.render_html import CSS, render_report_html, landing, masthead, scan_fragment
from app.screener import Screener

SPACE_CSS = CSS + """
html,body,gradio-app{width:100%!important;background:#080d14!important}
.gradio-container{width:100%!important}
.gradio-container .html-container{padding:0!important}
.gradio-container .mc h1{line-height:1.08!important;font-weight:550!important}
.gradio-container .mc .welcome h1{font-size:clamp(38px,5vw,60px)!important}
.gradio-container .mc .welcome{min-height:0!important}
.gradio-container .mc .hero h1{font-size:clamp(26px,4vw,48px)!important;margin-bottom:18px!important}
.gradio-container .mc .hero{display:grid!important}
.gradio-container .mc .brand{display:flex!important}
.gradio-container .mc .asset>summary{display:grid!important}
.gradio-container{max-width:1120px!important;margin:auto!important}
body,.gradio-container,.gradio-container .tabs,.gradio-container .tabitem{background:#080d14!important;color:#f1f5fc!important}
.gradio-container .mc{padding:0;max-width:none}
.gradio-container .mc nav{margin:0;height:74px;border:none}
.gradio-container .mc .welcome{min-height:0;margin:30px 0 20px}
.gradio-container .mc .welcome h1{font-size:60px;margin:18px 0}
.gradio-container .mc .welcome .art{width:34%;right:6%}
.gradio-container .tab-nav button{font-weight:500!important;color:#b9c9d9!important;background:transparent!important}
.gradio-container .tab-nav button.selected{border:none!important;box-shadow:inset 0 -2px #72efd2;color:white!important}
.gradio-container .tabitem{padding:16px 0!important;border:none!important}
#mintQuery textarea,#mintQuery input{background:#121c28!important;color:white!important;padding:17px!important;font-size:16px!important;border:1px solid #2f4154!important;border-radius:12px!important}
#mintQuery textarea::placeholder{color:#a5b6c9!important}
#mintRun,#mintScan{min-height:54px!important;border:none!important;background:#78eed1!important;color:#071e18!important}
.gradio-container:has(#mcResults .hero) #mcLanding{display:none}
.gradio-container .mc :is(h1,h2,h3,td,th){color:inherit}
.gradio-container .mc .card{background:none;border:none;padding:0}
.gradio-container .mc .hero{background:transparent}
.gradio-container .mc .blocked{background:#301b25}
.gradio-container .mc .inside{color:#e2edf7}
@media(max-width:700px){.gradio-container .mc .welcome{margin:0}.gradio-container .mc .welcome .art{width:145px;margin-bottom:10px}.gradio-container .mc .welcome h1{font-size:40px;margin:10px 0}.gradio-container .mc .welcome p{font-size:15px}}
html body .gradio-container .mc{color:#f1f5fc!important}
html body .gradio-container .mc :is(div,span,b,i,small,strong,h1,h2,p,li,summary,th,td,footer,em){color:inherit!important}
html body .gradio-container .mc :is(.meta,em,.points,a,.match,.gate-ok,.gain){color:var(--pop)!important}
html body .gradio-container .mc :is(.grade,.small,.k,.sub,small,.listhead,.of,.eyebrow,footer,.muted,.prov,.welcome p){color:#adbdce!important}
html body .gradio-container .mc :is(.mismatch,.high,.fall,.gate,.error,.locked small,.mismatch .small){color:#ffb5bf!important}
html body .gradio-container .mc :is(.alert,.medium,.missing){color:#ffcf88!important}
html body .gradio-container .mc .inside .card,html body .gradio-container .mc :is(table,tr,td,th){background:transparent!important}
html body .gradio-container .mc :is(summary,details){background:transparent!important}
html body .gradio-container .mc .welcome{margin:50px 0!important}
html body .gradio-container .mc .welcome .art{width:32%;right:4%}
html body .gradio-container button[role="tab"]{color:#bbcadb!important;background:transparent!important;padding:13px 18px!important;border:0!important}
html body .gradio-container button[role="tab"][aria-selected="true"]{color:#7aefcf!important;box-shadow:inset 0 -2px #7aefcf!important}
html body .gradio-container .tab-container{border-color:#233041!important}
html body .gradio-container #mintQuery,html body .gradio-container #mintQuery label{background:transparent!important;border:none!important;box-shadow:none!important}
html body .gradio-container .mc footer{justify-content:flex-start;gap:14px}
html body .gradio-container .mc .fold>summary{display:grid!important}
html body .gradio-container .mc .fold>summary:after,html body .gradio-container .mc .asset>summary:after{margin:0;padding:0;transform:none;border:0;background:none}
@media(max-width:700px){html body .gradio-container .mc .welcome{margin:0 0 10px!important}html body .gradio-container .mc .welcome .art{width:154px!important}html body .gradio-container .mc .welcome p{font-size:15px!important}html body .gradio-container .mc .hero{grid-template-columns:1fr 98px}html body .gradio-container .mc .hero .copy{display:contents!important}html body .gradio-container .mc .asset>summary{grid-template-columns:minmax(0,1.15fr) minmax(0,1fr) 44px 18px!important}}

html body .gradio-container .mc :is(.intro,.hero,.brand,.asset,.fold,.card,.score-badge,.verdict,.row,.stats,.tight,.ledger){color:#f1f5fc!important}
html body .gradio-container .mc .welcome h1,html body .gradio-container .mc .hero h1,html body .gradio-container .mc .assetname b,html body .gradio-container .mc .asset>summary,html body .gradio-container .mc .fold>summary{color:#f1f5fc!important}
html body .gradio-container .mc .alert,html body .gradio-container .mc .missing{color:#ffcf88!important}
html body .gradio-container .mc .asset .points{color:var(--pop)!important}
html body .gradio-container .mc .hero .meta{color:var(--pop)!important}
html body .gradio-container .mc .asset .fall{color:#ffb5bf!important}
html body .gradio-container .mc .asset .gain{color:#78eed1!important}
html body .gradio-container .mc .hero .grade{color:#adbdce!important}
html body .gradio-container .mc .welcome h1 em{color:#78eed1!important}
html body .gradio-container .mc .welcome .intro p{color:#adbdce!important}
html body .gradio-container button[role="tab"]:after{background:#78eed1!important}
html body .gradio-container .mc .card .check.mismatch{color:#ffb5bf!important}
html body .gradio-container .mc .card .check.match{color:#78eed1!important}

"""

def _html_page(fragment: str) -> str:
    return f'<div class="mc">{fragment}</div>'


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


def run_screener(client: CoinGeckoClient | None = None) -> str:
    """Tab 2 handler: run one watchlist scan and render it as HTML.

    The scan itself already treats decision-log persistence as best-effort;
    reading recent alerts is wrapped the same way, so storage problems on the
    Space degrade the extras, never the scan.
    """
    try:
        scan = Screener(client).scan(kind="scan")
    except Exception as exc:
        return _error_html(str(exc))
    try:
        alerts = store.recent_alerts(limit=10)
    except Exception:
        alerts = []
    try:
        history = store.recent_entries(limit=10)
    except Exception:
        history = []
    return _html_page(scan_fragment(scan, history, alerts, hosted=True))


def build_ui() -> gr.Blocks:
    with gr.Blocks(title="Mintcheck · Solana Token Due Diligence", head="<style>"+SPACE_CSS+"</style>", fill_width=True) as demo:
        gr.HTML(_html_page(masthead(hosted=True)))
        with gr.Tabs():
            with gr.TabItem("Token report"):
                gr.HTML(_html_page(landing()), elem_id="mcLanding")
                with gr.Row():
                    token_in = gr.Textbox(label="Token", show_label=False, container=False,
                        placeholder="Mint address, ticker or coin ID", elem_id="mintQuery", scale=4)
                    run_btn = gr.Button("Analyze ↗", variant="primary", elem_id="mintRun", scale=1)
                gr.HTML(_html_page('<p class="small muted">Try BONK, SOL or JUP · Reports can take 1–2 minutes.</p>'))
                report_out = gr.HTML(label="Due-diligence report", elem_id="mcResults")
                run_btn.click(run_report, inputs=token_in, outputs=report_out)
                token_in.submit(run_report, inputs=token_in, outputs=report_out)
            with gr.TabItem("Watchlist"):
                gr.HTML(_html_page('<h1>Watchlist</h1><p class="sub">Rank the configured tokens and check changes since the last scan.</p>'))
                scan_btn = gr.Button("Scan watchlist →", variant="primary", elem_id="mintScan")
                scan_out = gr.HTML(label="Screener results")
                scan_btn.click(run_screener, inputs=None, outputs=scan_out)
        gr.HTML(_html_page('<footer>CoinGecko Long Tail · Solana · <a href="https://github.com/Clintobi/token-due-diligence-agent">Source code ↗</a></footer>'))
    return demo


demo = build_ui()

if __name__ == "__main__":
    demo.launch()
