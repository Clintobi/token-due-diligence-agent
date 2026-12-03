"""HTML rendering for the web UI — report page and screener page.

Design goal: a judge understands the product in 10 seconds. The report page
leads with the token, the overall score as a big coloured badge and the
plain-language verdict; below that, stat cards, the risk flags, the onchain
Solana pool table, the trend, the score breakdown (so the number is
auditable), notes and sources. The screener page shows the ranked watchlist
table plus the agent's recent decision-log entries and alerts.

All values come from the same report/scan dicts the CLI uses; missing data
renders as "not reported by CoinGecko", never as a made-up number.
"""

from __future__ import annotations

import html

MISSING = "not reported by CoinGecko"

CSS = """
:root { --bg:#0b0f14; --card:#141b24; --line:#26303d; --text:#e8eef4; --muted:#9db0c1;
        --green:#2fbf71; --amber:#e8a33d; --red:#e05252; --blue:#4da3ff; }
* { box-sizing: border-box; }
body { font-family: system-ui, -apple-system, sans-serif; background: var(--bg); color: var(--text);
       margin: 0; padding: 2rem 1rem 3rem; }
.wrap { max-width: 960px; margin: 0 auto; }
a { color: var(--blue); }
nav { display:flex; gap:1rem; margin-bottom:1.25rem; font-size:.95rem; }
nav a { text-decoration:none; padding:.35rem .8rem; border:1px solid var(--line); border-radius:999px; }
h1 { font-size: 1.55rem; margin: 0 0 .25rem; }
.sub { color: var(--muted); margin: 0 0 1.25rem; }
form.lookup { display:flex; gap:.5rem; margin: 1rem 0 1.5rem; }
form.lookup input[type=text] { flex:1; padding:.65rem .8rem; font-size:1rem; border-radius:8px;
  border:1px solid var(--line); background:var(--card); color:var(--text); }
button { padding:.65rem 1.2rem; font-size:1rem; border-radius:8px; border:0; cursor:pointer;
  background: var(--blue); color:#fff; font-weight:600; }
button.secondary { background: var(--card); color: var(--text); border:1px solid var(--line); }
.card { background: var(--card); border:1px solid var(--line); border-radius:12px; padding:1.1rem 1.25rem; margin-bottom:1rem; }
.hero { display:flex; gap:1.25rem; align-items:center; flex-wrap:wrap; }
.score-badge { width:118px; height:118px; border-radius:50%; display:flex; flex-direction:column;
  align-items:center; justify-content:center; flex:0 0 auto; border:6px solid var(--muted); }
.score-badge .num { font-size:2.1rem; font-weight:800; line-height:1; }
.score-badge .of { font-size:.75rem; color:var(--muted); }
.score-strong { border-color: var(--green); } .score-mixed-positive { border-color:#7bc043; }
.score-mixed { border-color: var(--amber); } .score-weak { border-color:#e07b39; }
.score-avoid { border-color: var(--red); } .score-unscored { border-color: var(--muted); }
.verdict { font-size:1.05rem; line-height:1.5; }
.grade { color: var(--muted); font-size:.92rem; }
.stats { display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:.75rem; }
.stat { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:.8rem .9rem; }
.stat .k { color:var(--muted); font-size:.78rem; text-transform:uppercase; letter-spacing:.04em; }
.stat .v { font-size:1.12rem; font-weight:700; margin-top:.2rem; word-break:break-word; }
.flag { border-left:4px solid var(--muted); padding:.5rem .8rem; margin:.45rem 0; background:rgba(255,255,255,.03); border-radius:0 8px 8px 0; }
.flag.high { border-color: var(--red); } .flag.medium { border-color: var(--amber); }
.flag.low { border-color: var(--green); } .flag.info { border-color: var(--blue); }
.flag .lvl { font-weight:700; font-size:.8rem; text-transform:uppercase; }
table { width:100%; border-collapse:collapse; font-size:.95rem; }
th, td { text-align:left; padding:.55rem .6rem; border-bottom:1px solid var(--line); }
th { color:var(--muted); font-weight:600; font-size:.82rem; text-transform:uppercase; letter-spacing:.03em; }
td.num, th.num { text-align:right; }
.bar { height:8px; background:#222b36; border-radius:99px; overflow:hidden; min-width:70px; }
.bar > div { height:100%; background: var(--blue); }
.mono { font-family: ui-monospace, monospace; font-size:.85rem; word-break:break-all; }
.muted { color: var(--muted); } .small { font-size:.88rem; }
.error { background:#3a1d1d; border:1px solid var(--red); padding:1rem; border-radius:10px; }
.alert { border-left:4px solid var(--amber); padding:.5rem .8rem; margin:.45rem 0; background:rgba(255,255,255,.03); border-radius:0 8px 8px 0; }
h2 { font-size:1.15rem; margin:.2rem 0 .7rem; }
ul.tight { margin:.3rem 0; padding-left:1.2rem; } ul.tight li { margin:.25rem 0; }
"""


def _esc(value) -> str:
    return html.escape("" if value is None else str(value))


def _money(value) -> str:
    if value is None:
        return MISSING
    if abs(value) >= 1:
        return f"${value:,.2f}"
    if value == 0:
        return "$0"
    return "$" + f"{value:.10f}".rstrip("0")


def _num(value) -> str:
    if value is None:
        return MISSING
    return f"{value:,.0f}" if abs(value) >= 1000 else f"{value:,.6g}"


def _pct(value) -> str:
    if value is None:
        return MISSING
    return f"{value:+.2f}%"


def _score_class(score: dict) -> str:
    total = score.get("total")
    if total is None:
        return "unscored"
    grade = (score.get("grade") or "").split(" — ")[0].replace(" ", "-")
    return grade if grade in ("strong", "mixed-positive", "mixed", "weak", "avoid") else "unscored"


def page(title: str, body: str) -> str:
    return (
        "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        f"<title>{_esc(title)}</title><style>{CSS}</style></head><body><div class=\"wrap\">"
        "<nav><a href=\"/\">Token report</a><a href=\"/screener\">Watchlist screener</a>"
        "<a href=\"/api/screener\">Screener JSON</a></nav>"
        f"{body}</div></body></html>"
    )


def lookup_form(token: str = "") -> str:
    return (
        "<form class=\"lookup\" method=\"post\" action=\"/\">"
        f"<input type=\"text\" name=\"token\" placeholder=\"Solana mint address, ticker (BONK) or coin id (solana)\" value=\"{_esc(token)}\" required>"
        "<button type=\"submit\">Run due diligence</button></form>"
    )


def render_report_html(report: dict) -> str:
    t = report["token"]
    s = report["market_snapshot"]
    l = report["liquidity_volume"]
    tr = report["trend"]
    score = report.get("score") or {}
    total = score.get("total")

    hero = (
        "<div class=\"card hero\">"
        f"<div class=\"score-badge score-{_score_class(score)}\">"
        f"<div class=\"num\">{total if total is not None else '—'}</div><div class=\"of\">score / 100</div></div>"
        "<div style=\"flex:1;min-width:260px\">"
        f"<h1>{_esc(t.get('name') or report['query'])} ({_esc(t.get('symbol') or '?')})</h1>"
        f"<div class=\"verdict\">{_esc(report.get('verdict'))}</div>"
        f"<div class=\"grade\">Grade: {_esc(score.get('grade') or 'unscored')}<br>"
        f"Fetched { _esc(report['fetched_at_utc'])} · API mode: {_esc(report['api_mode'])}</div>"
        "</div></div>"
    )

    ratio = l.get("volume_to_market_cap_ratio")
    stats = [
        ("Price", _money(s.get("price_usd"))),
        ("Market cap", _money(s.get("market_cap_usd")) + (f" (rank {s['market_cap_rank']})" if s.get("market_cap_rank") else "")),
        ("24h volume", _money(s.get("total_volume_24h_usd"))),
        ("Vol / mkt cap", f"{ratio:.2%}" if ratio is not None else MISSING),
        ("FDV", _money(s.get("fully_diluted_valuation_usd"))),
        ("24h change", _pct(s.get("price_change_24h_pct"))),
        (f"{tr.get('window_days', 30)}d change (computed)", _pct(tr.get("change_pct"))),
        ("Daily volatility (computed)", f"{tr['daily_volatility_pct']:.2f}%" if tr.get("daily_volatility_pct") is not None else MISSING),
        ("Onchain reserves (Solana)", _money(l.get("onchain_total_reserve_usd"))),
        ("Onchain 24h volume", _money(l.get("onchain_volume_24h_usd"))),
        ("Distance from ATH", _pct(s.get("ath_change_pct"))),
        ("Circulating supply", _num(s.get("circulating_supply"))),
    ]
    stats_html = "<div class=\"stats\">" + "".join(
        f"<div class=\"stat\"><div class=\"k\">{_esc(k)}</div><div class=\"v\">{_esc(v)}</div></div>"
        for k, v in stats
    ) + "</div>"

    flags_html = ""
    if report["risk_flags"]:
        flags_html = "<div class=\"card\"><h2>Risk flags</h2>" + "".join(
            f"<div class=\"flag {_esc(f['level'])}\"><span class=\"lvl\">{_esc(f['level'])}</span> — {_esc(f['message'])}</div>"
            for f in report["risk_flags"]
        ) + "</div>"

    pools = l.get("top_pools") or []
    pools_html = ""
    if pools:
        rows = "".join(
            f"<tr><td>{_esc(p.get('name'))}</td><td class=\"num\">{_esc(_money(p.get('reserve_in_usd')))}</td>"
            f"<td class=\"num\">{_esc(_money(p.get('volume_24h_usd')))}</td></tr>"
            for p in pools
        )
        pools_html = (
            "<div class=\"card\"><h2>Top Solana liquidity pools (CoinGecko onchain)</h2>"
            f"<table><tr><th>Pool</th><th class=\"num\">Reserves</th><th class=\"num\">24h volume</th></tr>{rows}</table></div>"
        )

    comp_rows = ""
    for name, comp in (score.get("components") or {}).items():
        pts = comp.get("points")
        comp_rows += (
            f"<tr><td>{_esc(name)}</td><td class=\"num\">{'not scored' if pts is None else str(pts) + ' / ' + str(comp['max'])}</td>"
            f"<td>{_esc(comp.get('basis'))}</td></tr>"
        )
    score_html = (
        "<div class=\"card\"><h2>How the score is built</h2>"
        f"<table><tr><th>Component</th><th class=\"num\">Points</th><th>Basis (from CoinGecko data)</th></tr>{comp_rows}</table>"
        + ("<p class=\"small muted\">Total rescaled over the components CoinGecko reported data for.</p>"
           if score.get("rescaled_over_available_components") else "")
        + "</div>"
    )

    about_bits = []
    if t.get("mint_address"):
        about_bits.append(f"<div>Solana mint: <span class=\"mono\">{_esc(t['mint_address'])}</span></div>")
    if t.get("coin_id"):
        about_bits.append(f"<div>CoinGecko id: <span class=\"mono\">{_esc(t['coin_id'])}</span></div>")
    if t.get("categories"):
        about_bits.append(f"<div>Categories: {_esc(', '.join(c for c in t['categories'] if c))}</div>")
    if t.get("homepage"):
        about_bits.append(f"<div>Homepage: <a href=\"{_esc(t['homepage'])}\">{_esc(t['homepage'])}</a></div>")
    if t.get("description"):
        about_bits.append(f"<p class=\"small\">{_esc(t['description'])}</p>")
    about_html = "<div class=\"card\"><h2>What this token is</h2>" + "".join(about_bits) + "</div>" if about_bits else ""

    notes_html = ""
    if report["notes"]:
        notes_html = "<div class=\"card\"><h2>Notes &amp; data gaps</h2><ul class=\"tight\">" + "".join(
            f"<li>{_esc(n)}</li>" for n in report["notes"]) + "</ul></div>"

    endpoints = "".join(f"<li class=\"mono\">{_esc(e)}</li>" for e in report["sources"]["endpoints_used"])
    sources_html = (
        "<div class=\"card\"><h2>Sources</h2><p class=\"small muted\">Every figure above comes from these "
        f"CoinGecko API calls ({_esc(report['sources']['api_mode'])} mode), or is a statistic computed from the "
        "returned price history (labelled computed). Missing fields are stated, never invented.</p>"
        f"<ul class=\"tight\">{endpoints}</ul></div>"
    )

    return hero + stats_html + flags_html + pools_html + score_html + about_html + notes_html + sources_html


def _scan_table(scan: dict) -> str:
    rows = ""
    for e in scan["entries"]:
        score = e.get("score")
        bar = ""
        if score is not None:
            bar = f"<div class=\"bar\"><div style=\"width:{score}%\"></div></div>"
        price = e.get("price_usd")
        price_txt = MISSING if price is None else _money(price)
        mcap = e.get("market_cap_usd")
        chg = e.get("change_30d_pct")
        vol = e.get("daily_volatility_pct")
        rows += (
            f"<tr><td class=\"num\">{e.get('rank', '')}</td>"
            f"<td><strong>{_esc(e.get('name') or e.get('query'))}</strong> ({_esc(e.get('symbol') or '?')})</td>"
            f"<td class=\"num\">{_esc(price_txt)}</td>"
            f"<td class=\"num\">{_esc(_money(mcap) if mcap is not None else MISSING)}</td>"
            f"<td class=\"num\">{_esc(_pct(chg) if chg is not None else MISSING)}</td>"
            f"<td class=\"num\">{('%.1f%%' % vol) if vol is not None else MISSING}</td>"
            f"<td class=\"num\"><strong>{score if score is not None else 'n/r'}</strong></td><td>{bar}</td>"
            f"<td>{_esc((e.get('grade') or '').split(' — ')[0])}</td></tr>"
        )
    for err in scan.get("errors") or []:
        rows += f"<tr><td></td><td colspan=\"8\" class=\"muted\">FAILED: {_esc(err['query'])} — {_esc(err['error'])}</td></tr>"
    return (
        "<table><tr><th class=\"num\">#</th><th>Token</th><th class=\"num\">Price</th>"
        "<th class=\"num\">Market cap</th><th class=\"num\">30d</th><th class=\"num\">Volatility</th>"
        f"<th class=\"num\">Score</th><th></th><th>Grade</th></tr>{rows}</table>"
    )


def render_screener_html(scan: dict | None, history: list[dict], alerts: list[dict]) -> str:
    body = ["<h1>Watchlist screener</h1>",
            "<p class=\"sub\">The agent screens every token on the watchlist in one run, scores and ranks "
            "them, and logs the scan. Scores are computed from CoinGecko figures by the published rubric.</p>",
            "<form method=\"post\" action=\"/screener/run\" style=\"margin-bottom:1rem\">"
            "<button type=\"submit\">Run a fresh scan now</button></form>"]
    if scan:
        body.append(
            f"<div class=\"card\"><h2>Latest scan — {_esc(scan.get('scanned_at_utc') or scan.get('ts_utc') or '')} "
            f"(scan #{_esc(scan.get('scan_id') or scan.get('id'))}, API mode: {_esc(scan.get('api_mode') or '')})</h2>"
            + _scan_table(scan) + "</div>"
        )
    else:
        body.append("<div class=\"card\">No scans logged yet. Run the first scan.</div>")

    if alerts:
        body.append("<div class=\"card\"><h2>Recent monitor alerts</h2>" + "".join(
            f"<div class=\"alert\"><strong>{_esc(a['kind'])}</strong> · {_esc(a['ts_utc'])}<br>{_esc(a['message'])}</div>"
            for a in alerts) + "</div>")

    if history:
        items = "".join(
            f"<li><span class=\"muted\">{_esc(e.get('scan_ts_utc'))}</span> · scan #{_esc(e.get('scan_id'))} "
            f"({_esc(e.get('scan_kind'))}) · <strong>{_esc(e.get('symbol') or e.get('query'))}</strong> — "
            f"score {_esc(e.get('score') if e.get('score') is not None else 'n/r')}, "
            f"price {_esc(_money(e['price_usd']) if e.get('price_usd') is not None else MISSING)}<br>"
            f"<span class=\"small\">{_esc(e.get('verdict'))}</span></li>"
            for e in history)
        body.append(f"<div class=\"card\"><h2>Decision log — recent entries</h2><ul class=\"tight\">{items}</ul></div>")
    return page("Watchlist screener — Solana Token Due-Diligence Agent", "".join(body))
