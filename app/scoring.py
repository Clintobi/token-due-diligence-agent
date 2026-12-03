"""Overall score for a due-diligence report.

The score is a deterministic, fully transparent roll-up of the numbers that
are already in the report (all of which come from CoinGecko responses, or
are labelled computations from them). Five components, 100 points total:

    liquidity   0-30   onchain pool reserves + 24h volume / market cap
    standing    0-25   market-cap size (CoinGecko-reported)
    trend       0-20   price change over the report's chart window (computed)
    stability   0-15   daily volatility of returns (computed)
    activity    0-10   24h volume / market cap ratio (computed)

If a component's inputs were not reported by CoinGecko, that component is
scored as ``None`` and the total is rescaled over the components that could
be scored -- the basis for every component is returned alongside the score
so the number is always auditable, never a black box.
"""

from __future__ import annotations


def _tier(value, tiers, default):
    """tiers: list of (min_value_inclusive, points) checked high to low."""
    if value is None:
        return None
    for minimum, points in tiers:
        if value >= minimum:
            return points
    return default


def score_report(report: dict) -> dict:
    snap = report.get("market_snapshot") or {}
    liq = report.get("liquidity_volume") or {}
    trend = report.get("trend") or {}

    components: dict[str, dict] = {}

    # ---- liquidity (30): deepest evidence wins -- onchain reserves if the
    # API reported them, else the centralised volume/mcap ratio.
    reserve = liq.get("onchain_total_reserve_usd")
    ratio = liq.get("volume_to_market_cap_ratio")
    if reserve is not None:
        pts = _tier(
            reserve,
            [(10_000_000, 30), (1_000_000, 24), (500_000, 18), (100_000, 12), (50_000, 6)],
            3,
        )
        components["liquidity"] = {
            "points": pts,
            "max": 30,
            "basis": f"Solana onchain pool reserves ${reserve:,.0f} (CoinGecko onchain)",
        }
    elif ratio is not None:
        pts = _tier(ratio, [(0.20, 24), (0.10, 19), (0.05, 14), (0.01, 8)], 4)
        components["liquidity"] = {
            "points": pts,
            "max": 30,
            "basis": f"no onchain reserves reported; 24h volume is {ratio:.2%} of market cap",
        }
    else:
        components["liquidity"] = {"points": None, "max": 30, "basis": "no liquidity data reported"}

    # ---- standing (25): market-cap size.
    mcap = snap.get("market_cap_usd")
    pts = _tier(
        mcap,
        [(10_000_000_000, 25), (1_000_000_000, 21), (250_000_000, 16), (50_000_000, 11), (10_000_000, 7), (1_000_000, 4)],
        2 if mcap is not None else None,
    )
    components["standing"] = {
        "points": pts,
        "max": 25,
        "basis": f"market cap ${mcap:,.0f}" if mcap is not None else "market cap not reported",
    }

    # ---- trend (20): window change from market_chart (computed).
    change = trend.get("change_pct")
    if change is None:
        pts = None
    elif change >= 20:
        pts = 17  # strong, but chasing momentum is not risk-free
    elif change >= 5:
        pts = 20
    elif change >= -5:
        pts = 15
    elif change >= -15:
        pts = 10
    elif change >= -30:
        pts = 5
    else:
        pts = 2
    components["trend"] = {
        "points": pts,
        "max": 20,
        "basis": (
            f"{trend.get('window_days', 30)}d price change {change:+.1f}% (computed from CoinGecko price history)"
            if change is not None
            else "no price history reported"
        ),
    }

    # ---- stability (15): daily volatility (computed).
    vol = trend.get("daily_volatility_pct")
    if vol is None:
        pts = None
    elif vol <= 2:
        pts = 15
    elif vol <= 4:
        pts = 12
    elif vol <= 6:
        pts = 9
    elif vol <= 8:
        pts = 6
    elif vol <= 12:
        pts = 3
    else:
        pts = 1
    components["stability"] = {
        "points": pts,
        "max": 15,
        "basis": (
            f"daily volatility {vol:.2f}% (computed from CoinGecko price history)"
            if vol is not None
            else "volatility could not be computed"
        ),
    }

    # ---- activity (10): volume / market cap.
    pts = _tier(ratio, [(0.20, 10), (0.10, 8), (0.05, 6), (0.01, 3)], 1 if ratio is not None else None)
    components["activity"] = {
        "points": pts,
        "max": 10,
        "basis": f"24h volume is {ratio:.2%} of market cap" if ratio is not None else "volume ratio not computable",
    }

    scored = [c for c in components.values() if c["points"] is not None]
    if scored:
        earned = sum(c["points"] for c in scored)
        possible = sum(c["max"] for c in scored)
        total = round(100 * earned / possible)
        rescaled = possible != 100
    else:
        total = None
        rescaled = False

    if total is None:
        grade = "unscored — insufficient data reported"
    elif total >= 75:
        grade = "strong — established and liquid on reported data"
    elif total >= 55:
        grade = "mixed-positive — broadly sound, some flags to weigh"
    elif total >= 40:
        grade = "mixed — speculative, material flags present"
    elif total >= 25:
        grade = "weak — high-risk on reported data"
    else:
        grade = "avoid — severe flags on reported data"

    return {
        "total": total,
        "grade": grade,
        "rescaled_over_available_components": rescaled,
        "components": components,
    }
