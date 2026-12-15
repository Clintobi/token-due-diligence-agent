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

CSS = """body.mint{margin:0;background:#080d14}
.mc{--paper:#f1f5fc;--soft:#9daebe;--line:#ffffff1c;--pop:#78eed1;--panel:#101822;--warn:#ff9a9f;max-width:1160px;padding:0 40px 52px;margin:auto;font:16px/1.6 'Segoe UI',Arial,sans-serif;letter-spacing:-.012em;font-variant-numeric:tabular-nums;color:var(--paper);overflow-wrap:anywhere;color-scheme:dark}
.mc,.mc *{box-sizing:border-box}
.mc :is(h1,h2,p,ul){font:inherit;margin:0;color:inherit}
.mc a{color:var(--pop);text-decoration:none}.mc a:hover{color:white}
.mc nav,.mc .brand,.mc .tabs,.mc .row,.mc .chips,.mc .lookup,.mc .assetname,.mc footer{display:flex;align-items:center}
.mc nav,.mc .row,.mc footer{justify-content:space-between}
.mc nav{height:94px;border-bottom:1px solid var(--line);margin-bottom:40px}
.mc .brand{gap:10px;font-weight:620;font-size:23px;letter-spacing:-1px}
.mc .tabs{gap:38px}.mc .tabs a{font-size:15px;color:var(--soft);padding:14px 0}
.mc .tabs a:hover,.mc .tabs [aria-current]{color:var(--paper);box-shadow:0 2px var(--pop)}
.mc .eyebrow,.mc .meta,.mc .listhead,.mc .of,.mc .lvl,.mc .st{font:600 12px/1.5 Consolas,monospace;text-transform:uppercase;letter-spacing:1.7px}
.mc .eyebrow{display:flex;align-items:center;gap:11px;color:#b5c3cf}
.mc .eyebrow:before{content:"";width:17px;height:12px;transform:skew(-24deg);background:linear-gradient(#72efce 26%,transparent 26% 37%,#60becf 37% 63%,transparent 63% 74%,#9576f8 74%)}
.mc .meta{color:var(--pop)}
.mc .welcome{position:relative;display:flex;align-items:center;min-height:clamp(510px,67vh,760px);margin:0 0 42px}
.mc .art{width:52%;position:absolute;right:-2%;top:50%;transform:translateY(-50%)}
.mc .intro{position:relative;width:49%}
.mc .welcome h1{letter-spacing:-.065em;line-height:1.04;font-weight:520;font-size:clamp(56px,6.5vw,88px);margin:24px 0}
.mc em{font-style:normal;color:var(--pop)}
.mc .welcome p,.mc .inside p,.mc .sub,.mc .muted,.mc .grade,.mc .prov,.mc .small,.mc .chips,.mc footer,.mc small{color:var(--soft)}
.mc .welcome p{font-size:19px;line-height:1.55}
.mc .lookup{border-radius:18px;border:1px solid #374453;background:#101923;padding:7px;gap:4px;margin:0 0 40px}
.mc .welcome .lookup{margin:38px 0 18px;box-shadow:0 12px 34px #0002}
.mc .lookup input{flex:1;width:0;background:transparent;border:none;font:16px 'Segoe UI',sans-serif;color:white;padding:12px}
.mc input::placeholder{color:#95a5b7}
.mc button,#mintRun,#mintScan{border:none;border-radius:12px;background:var(--pop,#78eed1);color:#051d1a;padding:16px 22px;font:650 15px 'Segoe UI',sans-serif;cursor:pointer}
.mc button:hover,#mintRun:hover,#mintScan:hover{filter:brightness(1.1)}
.mc .chips{gap:20px;font-size:14px;padding-left:6px}
.mc .chips a{color:#c6d4e0;font:14px Consolas,monospace}.mc .chips a:hover{color:var(--pop)}
.mc footer{border-top:1px solid var(--line);margin-top:52px;padding-top:24px;font-size:13px}
.mc h1{font-size:46px;line-height:1.16;letter-spacing:-2px;font-weight:560}
.mc h2{font-size:21px;font-weight:600;letter-spacing:-.6px;margin-bottom:14px}
.mc .row{gap:22px;margin:62px 0 22px}
.mc .hero{display:grid;grid-template-columns:1fr 210px;gap:40px 68px;align-items:center;padding:46px 0 40px}
.mc .hero h1{margin:14px 0 20px;font-size:50px}.mc .verdict{font-size:20px;max-width:690px;color:#d8e0e9;line-height:1.6}
.mc .grade{margin-top:23px;font-size:14px}
.mc .blocked,.mc .locked{--pop:var(--warn)}.mc .caution{--pop:#ffca84}
.mc .blocked{background:linear-gradient(110deg,#391e29,#170f18);padding:36px;border-radius:20px;border:1px solid #783749}
.mc .score-badge{position:relative;display:grid;place-content:center;text-align:center;border-radius:50%;width:190px;aspect-ratio:1;background:conic-gradient(var(--pop) var(--value),#26313e 0);box-shadow:0 0 70px #72efd20b}
.mc .score-badge:before{content:"";position:absolute;inset:5px;border-radius:50%;background:#0a1018}
.mc .score-badge:after{content:"";position:absolute;inset:12px;border-radius:50%;background:repeating-conic-gradient(#7e9eaa 0 .5deg,transparent .5deg 6deg);mask:radial-gradient(transparent 65%,black 66%)}
.mc .score-badge>*{position:relative}
.mc .score-badge .num{font-size:65px;letter-spacing:-4px;line-height:1.1;font-weight:500}
.mc .of{color:var(--soft);margin-top:4px}
.mc .gate,.mc .gate-ok,.mc .error,.mc .alert,.mc .check,.mc .flag{margin:13px 0;padding:20px 24px;background:var(--panel);border-radius:14px}
.mc .gate-ok,.mc .match{color:var(--pop);background:#102923}
.mc .gate,.mc .error,.mc .mismatch,.mc .high{background:#311b25;color:#ffb6be;border-left:3px solid #ff737f}
.mc .alert,.mc .medium,.mc .missing{color:#fed192}
.mc .gate li{font-weight:600}
.mc .stats{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:26px 36px;margin:32px 0 42px}
.mc .k{font-size:14px;color:var(--soft);margin-bottom:7px}
.mc .v{font-size:clamp(18px,1.7vw,24px);font-weight:550;line-height:1.28;letter-spacing:-.5px}
.mc .v.missing{font-size:16px}
.mc .small,.mc .prov,.mc .mono{font-size:14px}
.mc .mono,.mc .prov{font-family:Consolas,monospace}
.mc .card{min-width:0;overflow:auto;margin:12px 0}
.mc .tight{list-style:none;padding:0}.mc .tight li{padding:16px 0;border-bottom:1px solid var(--line)}
.mc .inside{padding:0 0 26px}.mc .inside p{margin:10px 0 16px}
.mc .inside .card>h2:first-child{font-size:16px;color:var(--soft);font-weight:450}
.mc summary{cursor:pointer;color:var(--pop)}.mc summary:hover{color:white}
.mc .fold,.mc .asset{border-top:1px solid var(--line)}
.mc .fold>summary,.mc .asset>summary,.mc .listhead{display:grid;align-items:center;gap:18px;list-style:none;color:var(--paper);padding:25px 4px}
.mc summary::-webkit-details-marker{display:none}
.mc .fold>summary{grid-template-columns:1fr auto 26px;font-size:19px;font-weight:500}
.mc .fold>summary small{font-size:14px;font-weight:400}
.mc .fold>summary:after,.mc .asset>summary:after{content:"+";color:#92a7b8;font:25px/1 Consolas;text-align:center}
.mc .fold[open]>summary:after,.mc .asset[open]>summary:after{content:"−";color:var(--pop)}
.mc .fold>summary:hover,.mc .asset>summary:hover{color:var(--pop)}
.mc .asset>summary,.mc .listhead{grid-template-columns:1.5fr 1fr .75fr 65px 26px}
.mc .listhead{margin-top:35px;color:var(--soft);font-size:11px}
.mc .assetname{gap:22px}.mc .assetname i{font:13px Consolas;color:var(--soft);min-width:22px}
.mc .assetname small{display:block;font-size:13px}
.mc .assetname b{font-size:18px;font-weight:580}.mc .points{font-size:21px;color:var(--pop)}
.mc .locked small,.mc .fall{color:var(--warn)}.mc .gain{color:var(--pop)}
.mc .asset .inside{max-width:760px;margin-left:48px}
.mc .ledger>div{display:grid;grid-template-columns:30% 1fr;gap:18px;padding:12px 0;border-top:1px solid var(--line);font:14px/1.55 Consolas,monospace}
.mc .ledger b{color:var(--soft)}
.mc table{width:100%;border-collapse:collapse;font:inherit;font-size:15px;color:inherit}
.mc th,.mc td{padding:18px 10px;border:0;border-bottom:1px solid var(--line);text-align:left;vertical-align:top;overflow-wrap:normal}
.mc th{color:var(--soft);font-size:13px;font-weight:450}.mc td.num,.mc th.num{text-align:right;white-space:nowrap}
.mc td.prov,.mc td.mono{overflow-wrap:anywhere}.mc .prov{max-width:420px}
.mc .bar{width:88px;height:5px;border-radius:4px;background:#253449;margin:8px 0}
.mc .bar div{height:100%;background:var(--pop);border-radius:inherit}
.mc .check .small{display:block;margin-top:8px;color:inherit}.mc .rules{margin-top:18px}
.mc :focus-visible{outline:2px solid #7bedda;outline-offset:3px}
@media(max-width:900px){
.mc{padding:0 26px 32px}.mc .art{width:44%}.mc .intro{width:56%}.mc .wide{display:none}
.mc .hero{gap:30px;grid-template-columns:1fr 162px}.mc .score-badge{width:158px}.mc .hero h1{font-size:39px}
.mc .lookup button{padding:15px}.mc .stats{gap:18px}.mc nav{height:78px}
.mc .card table,.mc .card tbody,.mc .card tr{display:block;width:100%}
.mc .card tr{padding:14px 0;border-bottom:1px solid var(--line)}
.mc .card tr:first-child{position:absolute;clip-path:inset(50%);width:1px;height:1px;overflow:hidden}
.mc .card td,.mc .card td.num{display:block;white-space:normal;text-align:left;border:0;padding:4px 0;overflow-wrap:anywhere}
.mc .card td:first-child{font-weight:650}
.mc .pools td:nth-child(2):before{content:"Reserves · "}
.mc .pools td:nth-child(3):before{content:"24h volume · "}
.mc .holders td:nth-child(1):before{content:"Rank · "}
.mc .holders td:nth-child(4):before{content:"Share · "}
.mc .holders td:nth-child(5):before{content:"Value · "}}
@media(max-width:700px){
.mc{padding:0 20px 28px}.mc nav{margin-bottom:28px;height:72px}.mc .brand{font-size:19px;gap:6px}.mc .brand svg{width:25px}
.mc .tabs{gap:18px}.mc .tabs a{font-size:14px}.mc .eyebrow,.mc .desktop{display:none}
.mc .welcome{display:flex;flex-direction:column;margin:16px 0;min-height:0}
.mc .art{position:static;transform:none;width:min(58vw,225px);margin:0 auto 22px}
.mc .intro{width:100%;text-align:center}.mc .welcome h1{font-size:clamp(42px,12vw,58px);margin:15px 0 16px}
.mc .welcome p{font-size:16px;max-width:310px;margin:auto}
.mc .lookup,.mc .welcome .lookup{margin:26px 0 18px;flex-direction:column;align-items:stretch;padding:0;border:none;background:transparent;gap:10px}
.mc .lookup input{background:#121c28;border:1px solid #2f4154;border-radius:12px;width:100%;padding:15px;flex:auto}
.mc .chips{justify-content:center;gap:16px;font-size:13px}
.mc .row{margin:40px 0 20px;flex-wrap:wrap}.mc h1{font-size:35px}
.mc .row button{padding:12px 15px;font-size:14px}
.mc .hero{padding:26px 0;grid-template-columns:1fr 102px;gap:20px 10px}.mc .blocked{padding:20px 16px}
.mc .hero h1{font-size:30px;letter-spacing:-1px;margin:8px 0}
.mc .score-badge{width:100px}.mc .score-badge .num{font-size:36px;letter-spacing:-2px}.mc .of{font-size:9px;letter-spacing:.6px}
.mc .score-badge:after{display:none}.mc .score-badge:before{inset:4px}
.mc .hero .copy{display:contents}.mc .verdict,.mc .grade{grid-column:1/-1;margin:0}
.mc .score-badge{grid-column:2;grid-row:1}.mc .meta{font-size:11px;letter-spacing:1px}
.mc .verdict{font-size:17px}.mc .grade,.mc .prov{font-size:13px}
.mc .stats{grid-template-columns:1fr;gap:18px;margin:28px 0}
.mc .stat{display:flex;align-items:baseline;justify-content:space-between;gap:18px}
.mc .k{margin:0}.mc .v{font-size:16px;text-align:right;max-width:60%}
.mc .asset>summary,.mc .listhead{grid-template-columns:minmax(0,1.2fr) minmax(0,1fr) 42px 18px;gap:7px;padding:20px 0;font-size:14px}
.mc .listhead{font-size:10px;letter-spacing:1px}.mc .assetname{gap:9px}.mc .assetname i{min-width:11px}
.mc .asset .inside{margin:0}.mc .assetname b,.mc .points{font-size:16px}
.mc .fold>summary{font-size:17px;gap:8px;padding:22px 0}.mc .fold>summary small{font-size:12px;max-width:124px;text-align:right}
.mc .gate,.mc .gate-ok,.mc .alert,.mc .flag,.mc .check{padding:16px;font-size:15px}
.mc footer{margin-top:34px;font-size:12px;gap:12px;flex-wrap:wrap}}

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


def artwork():
    """Layered orbital lines, drawn locally. Decorative, not market data."""
    import math
    paths = []
    for n in range(76):
        a = n/75
        x = 300+26*math.sin(a*6.283)
        y = 300+40*math.cos(a*6.283)
        paths.append(f'<ellipse cx="{x:.2f}" cy="{y:.2f}" rx="{202+22*math.cos(6.28*a):.1f}" ry="{88+52*math.sin(6.28*a):.1f}" transform="rotate({a*176:.1f} 300 300)" stroke="url(#mc-line)" opacity="{.35+.4*a:.2f}"/>')
    return f"""<svg class="art" aria-hidden="true" viewBox="0 0 600 600" fill="none">
    <defs><linearGradient id="mc-line" x1="0" x2="1" y1="0" y2=".65"><stop stop-color="#afd2ff"/><stop offset=".36" stop-color="#746cfb"/><stop offset=".7" stop-color="#35d1ec"/><stop offset="1" stop-color="#8effc9"/></linearGradient>
    <radialGradient id="mc-aura"><stop stop-color="#188d9b" stop-opacity=".26"/><stop offset="1" stop-color="#137589" stop-opacity="0"/></radialGradient></defs>
    <circle cx="300" cy="300" r="300" fill="url(#mc-aura)"/>
    <g stroke-width="1.35">{''.join(paths)}</g>
    <circle cx="300" cy="300" r="268" stroke="#bfe4fa" opacity=".22" stroke-dasharray="1 7" stroke-width="5"/>
    <circle cx="300" cy="300" r="242" stroke="#bfe4fa" opacity=".15"/>
    <circle cx="110" cy="150" r="4" fill="#98a1ff"/><circle cx="490" cy="450" r="4" fill="#6af9d8"/>
    <path d="M265 300L290 325L341 274" stroke="#8ef7d8" stroke-width="13" stroke-linejoin="round" stroke-linecap="round"/></svg>"""


def masthead(scan=False, hosted=False):
    tabs = '' if hosted else ('<div class="tabs"><a href="/" '+('' if scan else 'aria-current="page"')+'>Report</a><a href="/screener" '+('aria-current="page"' if scan else '')+'>Watchlist</a></div>')
    return ('<nav><div class="brand"><svg aria-hidden="true" width="31" height="31" viewBox="0 0 32 32" fill="none">'
            '<path d="M3 25V8L16 20L29 7V25" stroke="#72efd2" stroke-linejoin="round" stroke-width="4"/>'
            '<path d="M10 5L16 11L22 5" stroke="#a0a3ff" stroke-width="3"/></svg>Mintcheck</div>'
            +tabs+'<span class="eyebrow">Solana</span></nav>')


def landing(form=''):
    return ('<section class="welcome">'+artwork()+'<div class="intro"><div class="meta">Solana · Due diligence</div>'
            '<h1>Understand<br>your <em>token.</em></h1><p>One report for market strength, ownership<br class="wide"> and onchain risk.</p>'
            +form+'</div></section>')


def fold(title, content, hint='', expanded=False):
    if not content:
        return ''
    return ('<details class="fold"'+(' open' if expanded else '')+'><summary><span>'+_esc(title)+'</span><small>'+_esc(hint)+'</small></summary>'
            '<div class="inside">'+content+'</div></details>')


def ranked(scan):
    output = []
    for e in scan["entries"]:
        score = e.get('score')
        change = e.get('change_30d_pct')
        vol = e.get('daily_volatility_pct')
        sym = e.get('symbol') or e.get('query') or '?'
        name = e.get('name') or ''
        verdict = e.get('verdict') or ''
        gated = 'AVOID' in verdict
        move = _pct(change) if change is not None else MISSING
        tone = 'fall' if change is not None and change<0 else 'gain' if change is not None and change>0 else ''
        sub = 'AVOID · manual review' if gated else name
        output.append(f"""<details class="asset {'locked' if gated else ''}">
          <summary><span class="assetname"><i>{_esc(e.get('rank') or '—')}</i>
          <span><b>{_esc(sym)}</b><small>{_esc(sub)}</small></span></span>
          <span>{_esc(_money(e.get('price_usd')))}</span>
          <span class="desktop {tone}">{_esc(move)}</span>
          <b class="points">{_esc(score if score is not None else 'n/r')}</b></summary>
          <div class="inside"><strong>{_esc(name)} · {_esc(e.get('grade') or 'unscored')}</strong>
          <p>{_esc(verdict)}</p><div class="ledger">
          <div><b>Market cap</b><span>{_esc(_money(e.get('market_cap_usd')))}</span></div>
          <div><b>30d change</b><span>{_esc(move)}</span></div>
          <div><b>Daily volatility</b><span>{('%.1f%%' % vol) if vol is not None else MISSING}</span></div>
          </div></div></details>""")
    output.extend(f'<div class="error">Failed · {_esc(err["query"])} · {_esc(err["error"])}</div>' for err in scan.get('errors') or [])
    return ('<div class="listhead"><span>Asset</span><span>Price</span><span class="desktop">30 days</span><span>Score</span></div>'+''.join(output))



def page(title: str, body: str) -> str:
    scan = title.startswith('Watchlist')
    link = '<a href="/api/screener">Screener JSON ↗</a>' if scan else '<a href="/screener">Open watchlist ↗</a>'
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{_esc(title)}</title><style>{CSS}</style></head><body class="mint"><main class="mc">'
            +masthead(scan)+body+'<footer><span>CoinGecko · Solana RPC</span>'+link+'</footer></main></body></html>')


def lookup_form(token: str = "") -> str:
    form = ('<form class="lookup" method="post" action="/">'
            f'<input name="token" aria-label="Solana mint, ticker or coin ID" placeholder="Mint address, ticker or coin ID" value="{_esc(token)}" required>'
            '<button type="submit">Analyze &nbsp; ↗</button></form>')
    if token:
        return form
    return landing(form+'<div class="chips">Try '+''.join(f'<a href="/?token={x}">{x}</a>' for x in ('SOL','BONK','JUP','WIF'))+'</div>')



def _security_html(report: dict) -> tuple[str,str,str]:
    sec = report.get("security")
    if not sec:
        return '<div class="alert">Safety gate and RPC verification unavailable for this report.</div>', '', ''
    gate = sec.get("gate") or {}
    parts: list[str] = []

    if gate.get("triggered"):
        reasons = "".join(f"<li>{_esc(r)}</li>" for r in gate.get("reasons") or [])
        parts.append(
            "<div class=\"gate\"><h2>Safety gate triggered</h2>"
            "<details><summary>Why the score is overridden</summary>Live freeze authority, honeypot flag, top 10 ≥ 50% or one holder ≥ 30%.</details>"
            f"<ul class=\"tight\">{reasons}</ul></div>"
        )
    elif gate.get("triggered") is False:
        parts.append('<div class="gate-ok">✓ Safety gate not triggered · Reported checks only</div>')
    else:
        parts.append('<div class="alert">Safety gate status unavailable</div>')
    banner = "".join(parts)
    parts.clear()
    rows = ""
    for f in sec.get("figures") or []:
        prov = _esc(f.get("source"))
        if f.get("slot") is not None:
            prov += f" · slot {_esc(f['slot'])}"
        prov += f" · fetched {_esc(f.get('fetched_at_utc'))}"
        rows += (
            f"<tr><td>{_esc(f.get('label'))}</td><td><strong>{_esc(f.get('display'))}</strong></td>"
            f"<td class=\"prov\">{prov}</td></tr>"
        )
    if rows:
        parts.append(
            "<div class=\"card\"><h2>Token security &amp; holders</h2>"
            "<table><tr><th>Check</th><th>Result</th><th>Source · provenance</th></tr>"
            f"{rows}</table></div>"
        )

    checks = ""
    for c in sorted(sec.get("cross_checks") or [], key=lambda v:v.get("status")!="mismatch"):
        status = c.get("status")
        mark = {"match": "✓ MATCH", "mismatch": "✗ MISMATCH", "not_checked": "– not checked"}.get(status, status)
        checks += (
            f"<div class=\"check {_esc(status)}\"><span class=\"st {_esc(status)}\">{_esc(mark)}</span> — "
            f"<strong>{_esc(c.get('name'))}</strong><br><span class=\"small\">{_esc(c.get('detail'))}</span></div>"
        )
    slot = (sec.get("summary") or {}).get("rpc_slot")
    if checks:
        parts.insert(0, '<div class="card">'
                     f'<p class="muted small">CoinGecko vs Solana RPC · Slot {_esc(slot) if slot is not None else "not reported"}</p>{checks}</div>')
    else:
        parts.insert(0, '<div class="card"><h2>Independent verification</h2>RPC comparison unavailable</div>')

    holders = sec.get("top_holders") or []
    if holders:
        hrows = ""
        for h in holders:
            addr = h.get("address") or ""
            short = (addr[:6] + "…" + addr[-4:]) if len(addr) > 12 else addr
            pct = h.get("percentage")
            hrows += (
                f"<tr><td class=\"num\">{_esc(h.get('rank'))}</td>"
                f"<td class=\"mono\"><details><summary>{_esc(short or MISSING)}</summary>{_esc(addr)}</details><div class=\"prov\">{_esc(h.get('source') or 'Source not reported')} · {_esc(h.get('fetched_at_utc') or 'Time not reported')}</div></td><td>{_esc(h.get('label') or '—')}</td>"
                f"<td class=\"num\">{('%.2f%%' % pct) if pct is not None else MISSING}</td>"
                f"<td class=\"num\">{_esc(_money(h.get('value_usd')))}</td></tr>"
            )
        parts.append(
            "<div class=\"card\"><h2>Top holders (CoinGecko onchain)</h2>"
            "<table class=\"holders\"><tr><th class=\"num\">#</th><th>Account</th><th>Label</th>"
            f"<th class=\"num\">Share</th><th class=\"num\">Value</th></tr>{hrows}</table></div>"
        )
    else:
        parts.append('<div class="card"><h2>Top holders</h2>Holder accounts not reported.</div>')
    if not rows:
        parts.append('<div class="card"><h2>Token security</h2>No security figures reported.</div>')
    remaining = "".join(parts[1:])
    return banner, parts[0], remaining


def render_report_html(report: dict) -> str:
    t = report["token"]
    s = report["market_snapshot"]
    l = report["liquidity_volume"]
    tr = report["trend"]
    score = report.get("score") or {}
    total = score.get("total")

    sec = report.get('security') or {}
    gate = (sec.get('gate') or {}).get('triggered')
    warning = any(c.get('status')=='mismatch' for c in sec.get('cross_checks') or [])
    status = 'AVOID' if gate else 'Market assessment'
    if warning:
        status += ' · RPC mismatch'
    hero = (f'<section class="hero {"blocked" if gate else "caution" if warning or _score_class(score) in ("weak","avoid") else ""}">'
            f'<div class="copy"><div><div class="meta">{status}</div><h1>{_esc(t.get("name") or report["query"])} ({_esc(t.get("symbol") or "?")})</h1></div>'
            f'<div class="verdict">{_esc(report.get("verdict"))}</div>'
            f'<div class="grade">Market grade · {_esc(score.get("grade") or "unscored")}<br> {_esc(report["fetched_at_utc"])}</div></div>'
            f'<div class="score-badge" style="--value:{int(total or 0)}%"><div class="num">{_esc(total) if total is not None else "—"}</div><div class="of">Score / 100</div></div></section>')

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
    def missing_style(v):
        return "missing" if MISSING in str(v) else ""

    def metrics(items):
        return '<div class="stats">' + ''.join(
            f'<div class="stat"><div class="k">{_esc(k)}</div><div class="v {missing_style(v)}">{_esc(v)}</div></div>'
            for k, v in items) + '</div>'
    stats_html = metrics(stats[:3])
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
            "<div class=\"card\"><h2>Solana liquidity pools · CoinGecko</h2>"
            f"<table class=\"pools\"><tr><th>Pool</th><th class=\"num\">Reserves</th><th class=\"num\">24h volume</th></tr>{rows}</table></div>"
        )

    comp_rows = ""
    for name, comp in (score.get("components") or {}).items():
        pts = comp.get("points")
        meter = '' if pts is None or not comp['max'] else f'<div class="bar"><div style="width:{100*pts/comp["max"]}%"></div></div>'
        comp_rows += (
            f"<tr><td>{_esc(name)}{meter}</td><td class=\"num\">{'not scored' if pts is None else str(pts) + ' / ' + str(comp['max'])}</td>"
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
    if str(t.get('homepage')).lower().startswith(('https://','http://')):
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
        "<div class=\"card\"><h2>Sources</h2><p class=\"small muted\">Market inputs come from these "
        f"CoinGecko API calls ({_esc(report['sources']['api_mode'])} mode), or is a statistic computed from the "
        "returned price history (labelled computed). Missing fields are stated, never invented.</p>"
        f"<ul class=\"tight\">{endpoints}</ul></div>"
    )

    banner, verification, panels = _security_html(report)
    if not pools_html:
        pools_html = '<div class="card"><h2>Solana liquidity pools</h2>Pool data not reported.</div>'
    if not flags_html:
        flags_html = '<div class="card"><h2>Risk flags</h2>No flags returned for this report.</div>'
    flags_html = flags_html[:-6] + (
        '<details class="rules"><summary>Risk thresholds</summary>'
        '<p class="small">High / medium cutoffs · Market cap &lt; $1M / $50M · Volume to cap &lt; 1% / 5% · '
        'Reserves &lt; $50K / $500K · Daily volatility &gt; 8% / 4%.</p>'
        '<p class="small">High · Change ≤ −30%, RPC mismatch or safety gate. '
        'Medium · Change ≥ 30%, decline from peak ≥ 80%, FDV above 3× market cap or live mint authority.</p></details></div>')
    statuses = [c.get('status') for c in sec.get('cross_checks') or []]
    rpc = ('MISMATCH' if warning else 'Not checked' if not statuses else
           'MATCH' if all(x == 'match' for x in statuses) else 'Incomplete')
    gaps = sum(MISSING in str(v) for k,v in stats[3:])
    absent = sum('not reported' in str(x.get('display','')).lower() for x in sec.get('figures') or [])
    security_hint = 'Unavailable' if not sec.get('figures') else (f'{absent} not reported' if absent else '')
    if not sec.get('top_holders') and sec.get('figures'):
        security_hint = (security_hint+' · ' if security_hint else '')+'No holder list'
    rules = '<p class="small">Gate thresholds · Live freeze authority, honeypot, top 10 holders ≥ 50% or any single holder ≥ 30%.</p>'
    return (hero + banner + (fold('RPC verification',verification,rpc,warning) if verification else '')
            + stats_html + fold('Risk flags',flags_html, str(len(report['risk_flags'])))
            + fold('Score breakdown',score_html)
            + fold('Security & holders',rules+panels,security_hint)
            + fold('Market details',metrics(stats[3:]),f'{gaps} not reported' if gaps else '')
            + fold('Liquidity pools',pools_html,str(len(pools)) if pools else 'Not reported')
            + fold('Token profile',about_html)
            + fold('Data gaps',notes_html,str(len(report['notes'])))
            + fold('Sources',sources_html,report['api_mode']))


def scan_fragment(scan: dict | None, history: list[dict], alerts: list[dict], hosted=False) -> str:
    action = '' if hosted else '<form method="post" action="/screener/run"><button>Scan now ↗</button></form>'
    body = [] if hosted else [f'<div class="row"><h1>Watchlist</h1>{action}</div>']
    if scan:
        timestamp = scan.get('scanned_at_utc') or scan.get('ts_utc') or 'Time unavailable'
        number = scan.get('scan_id') or scan.get('id')
        body.append(f'<div class="small">Scan {_esc(number)} · {_esc(timestamp)} · {_esc(scan.get("api_mode"))}</div>'+ranked(scan))
    else:
        body.append('<p class="sub">No scans logged yet. Run the first scan.</p>')
    notices = ''.join(f'<div class="alert"><strong>{_esc(a["kind"])}</strong> · {_esc(a["ts_utc"])}<br>{_esc(a["message"])}</div>' for a in alerts)
    body.append(fold('Monitor alerts',notices or 'No recent alerts returned.',str(len(alerts)),bool(alerts)))

    def evidence(e):
        import json
        rows = ''.join('<div><b>'+_esc(k.replace('_',' '))+'</b><span>'+_esc(
            json.dumps(v, ensure_ascii=False, default=str) if isinstance(v,(dict,list))
            else 'not reported' if v is None else v)+'</span></div>' for k,v in e.items())
        return '<details><summary>Recorded figures</summary><div class="ledger">'+rows+'</div></details>'
    if history:
        items = "".join(
            f"<li><span class=\"muted\">{_esc(e.get('scan_ts_utc'))}</span> · scan #{_esc(e.get('scan_id'))} "
            f"({_esc(e.get('scan_kind'))}) · <strong>{_esc(e.get('symbol') or e.get('query'))}</strong> — "
            f"score {_esc(e.get('score') if e.get('score') is not None else 'n/r')}, "
            f"price {_esc(_money(e['price_usd']) if e.get('price_usd') is not None else MISSING)}<br>"
            f"<span class=\"small\">{_esc(e.get('verdict'))}</span>{evidence(e)}</li>"
            for e in history)
        body.append(fold('Decision log',f'<ul class="tight">{items}</ul>',str(len(history))))
    else:
        body.append(fold('Decision log','No recorded entries available.','0'))
    return "".join(body)


def render_screener_html(scan, history, alerts):
    return page("Watchlist screener — Mintcheck", scan_fragment(scan,history,alerts))
