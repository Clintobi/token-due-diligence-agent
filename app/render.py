"""Render a due-diligence report dict as plain text / Markdown."""

from __future__ import annotations

MISSING = "not reported by CoinGecko"


def _money(value) -> str:
    if value is None:
        return MISSING
    if abs(value) >= 1:
        return f"${value:,.2f}"
    if value == 0:
        return "$0"
    text = f"{value:.10f}".rstrip("0")
    return f"${text}"


def _num(value) -> str:
    if value is None:
        return MISSING
    if abs(value) >= 1000:
        return f"{value:,.0f}"
    return f"{value:,.6g}"


def _pct(value) -> str:
    if value is None:
        return MISSING
    return f"{value:+.2f}%"


def render_text(report: dict) -> str:
    t = report["token"]
    s = report["market_snapshot"]
    l = report["liquidity_volume"]
    tr = report["trend"]
    lines: list[str] = []

    lines.append("=" * 72)
    lines.append(f"TOKEN DUE-DILIGENCE REPORT -- {t.get('name') or report['query']} ({t.get('symbol') or '?'})")
    lines.append(f"Fetched: {report['fetched_at_utc']} | API mode: {report['api_mode']}")
    lines.append("=" * 72)

    lines.append("\n## What this token is")
    lines.append(f"Name: {t.get('name') or MISSING}")
    lines.append(f"Symbol: {t.get('symbol') or MISSING}")
    lines.append(f"CoinGecko id: {t.get('coin_id') or MISSING}")
    lines.append(f"Solana mint: {t.get('mint_address') or MISSING}")
    if t.get("categories"):
        lines.append(f"Categories: {', '.join(c for c in t['categories'] if c)}")
    if t.get("homepage"):
        lines.append(f"Homepage: {t['homepage']}")
    if t.get("description"):
        lines.append(f"About: {t['description']}")

    lines.append("\n## Market snapshot (CoinGecko)")
    lines.append(f"Price: {_money(s.get('price_usd'))}")
    lines.append(f"Market cap: {_money(s.get('market_cap_usd'))} (rank: {s.get('market_cap_rank') or MISSING})")
    lines.append(f"Fully diluted valuation: {_money(s.get('fully_diluted_valuation_usd'))}")
    lines.append(f"24h volume: {_money(s.get('total_volume_24h_usd'))}")
    lines.append(f"24h range: {_money(s.get('low_24h_usd'))} - {_money(s.get('high_24h_usd'))}")
    lines.append(f"Circulating supply: {_num(s.get('circulating_supply'))}")
    lines.append(f"Total supply: {_num(s.get('total_supply'))}")
    lines.append(f"Max supply: {_num(s.get('max_supply'))}")
    lines.append(
        "Change: 24h "
        + _pct(s.get("price_change_24h_pct"))
        + " | 7d "
        + _pct(s.get("price_change_7d_pct"))
        + " | 30d "
        + _pct(s.get("price_change_30d_pct"))
    )
    lines.append(f"All-time high: {_money(s.get('ath_usd'))} ({_pct(s.get('ath_change_pct'))} from ATH)")

    lines.append("\n## Liquidity & volume health")
    ratio = l.get("volume_to_market_cap_ratio")
    lines.append(f"24h volume / market cap: {ratio:.2%}" if ratio is not None else f"24h volume / market cap: {MISSING}")
    lines.append(f"Onchain (Solana) total pool reserves: {_money(l.get('onchain_total_reserve_usd'))}")
    lines.append(f"Onchain (Solana) 24h volume: {_money(l.get('onchain_volume_24h_usd'))}")
    lines.append(f"Onchain FDV: {_money(l.get('onchain_fdv_usd'))}")
    top_pools = l.get("top_pools") or ([l["top_pool"]] if l.get("top_pool") else [])
    if top_pools:
        lines.append("Top Solana pools (by reserves, CoinGecko onchain):")
        for i, pool in enumerate(top_pools, 1):
            lines.append(
                f"  {i}. {pool.get('name')} -- reserves {_money(pool.get('reserve_in_usd'))}, "
                f"24h volume {_money(pool.get('volume_24h_usd'))}"
            )
    else:
        lines.append("Top pools: not included in this run (see notes)")

    lines.append(f"\n## Price trend ({tr.get('window_days', 30)} days, computed from CoinGecko price history)")
    if tr.get("data_points"):
        lines.append(f"Start: {_money(tr.get('start_price_usd'))} -> End: {_money(tr.get('end_price_usd'))} ({_pct(tr.get('change_pct'))})")
        lines.append(f"Window high / low: {_money(tr.get('window_high_usd'))} / {_money(tr.get('window_low_usd'))}")
        vol = tr.get("daily_volatility_pct")
        lines.append(f"Daily volatility (std dev of daily returns): {vol:.2f}%" if vol is not None else "Daily volatility: " + MISSING)
    else:
        lines.append("Price history was not available for this token.")

    lines.append("\n## Risk flags")
    if report["risk_flags"]:
        for flag in report["risk_flags"]:
            lines.append(f"[{flag['level'].upper()}] {flag['message']}")
    else:
        lines.append("No risk flags generated.")

    sec = report.get("security")
    if sec:
        gate = sec.get("gate") or {}
        lines.append("\n## Token security & holders (CoinGecko onchain + Solana RPC)")
        if gate.get("triggered"):
            lines.append("*** SAFETY GATE TRIPPED: AVOID — manual review required ***")
            for reason in gate.get("reasons") or []:
                lines.append(f"  GATE: {reason}")
        else:
            lines.append("Safety gate: not tripped (no live freeze authority, no honeypot "
                         "flag, concentration below gate thresholds: top 10 >= 50% / single >= 30%).")
        for f in sec.get("figures") or []:
            prov = f"[{f.get('source')}; fetched {f.get('fetched_at_utc')}"
            if f.get("slot") is not None:
                prov += f"; slot {f['slot']}"
            prov += "]"
            lines.append(f"{f.get('label')}: {f.get('display')} {prov}")
        for c in sec.get("cross_checks") or []:
            lines.append(f"Cross-check [{c.get('status')}]: {c.get('name')} — {c.get('detail')}")
        holders = sec.get("top_holders") or []
        if holders:
            lines.append("Top holders (CoinGecko onchain):")
            for h in holders:
                pct = h.get("percentage")
                lines.append(
                    f"  {h.get('rank')}. {h.get('address')} -- "
                    f"{f'{pct:.2f}%' if pct is not None else MISSING} of supply"
                )

    score = report.get("score") or {}
    lines.append("\n## Overall score (computed from the figures above)")
    if score.get("total") is not None:
        lines.append(f"Score: {score['total']}/100 -- {score.get('grade')}")
        for name, comp in (score.get("components") or {}).items():
            pts = comp.get("points")
            lines.append(
                f"  - {name}: {'not scored' if pts is None else f'{pts}/{comp['max']}'} ({comp.get('basis')})"
            )
        if score.get("rescaled_over_available_components"):
            lines.append("  (total rescaled over the components CoinGecko reported data for)")
    else:
        lines.append("Score: not computed -- insufficient data reported.")

    lines.append("\n## Verdict")
    lines.append(report["verdict"])

    if report["notes"]:
        lines.append("\n## Notes & data gaps")
        for note in report["notes"]:
            lines.append(f"- {note}")

    lines.append("\n## Sources")
    lines.append(f"CoinGecko API ({report['sources']['api_mode']} mode), endpoints used:")
    for ep in report["sources"]["endpoints_used"]:
        lines.append(f"- {ep}")
    lines.append("Every figure above comes from these API responses, or is a statistic")
    lines.append("computed from the returned price history (labelled as computed).")
    return "\n".join(lines)
