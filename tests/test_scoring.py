"""Scoring rubric tests — app/scoring.py is a pure function of the report
dict, so these run fully offline."""

import json
import os

from app.scoring import score_report

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "solana_report.json")

CAPS = {"liquidity": 30, "standing": 25, "trend": 20, "stability": 15, "activity": 10}


def full_report():
    """A report with every component scorable."""
    return {
        "market_snapshot": {"market_cap_usd": 2_000_000_000},
        "liquidity_volume": {
            "onchain_total_reserve_usd": 2_000_000,
            "volume_to_market_cap_ratio": 0.12,
        },
        "trend": {"change_pct": 8.0, "daily_volatility_pct": 3.0, "window_days": 30},
    }


def test_component_caps_sum_to_100():
    result = score_report(full_report())
    assert {k: c["max"] for k, c in result["components"].items()} == CAPS
    assert sum(CAPS.values()) == 100


def test_full_report_scores_without_rescaling():
    result = score_report(full_report())
    # liquidity 24 (reserves $2M tier) + standing 21 ($2B tier)
    # + trend 20 (+8% tier) + stability 12 (3% vol tier) + activity 8 (0.12 ratio)
    assert result["total"] == 85
    assert result["rescaled_over_available_components"] is False
    assert result["grade"].startswith("strong")


def test_points_never_exceed_caps():
    result = score_report(full_report())
    for comp in result["components"].values():
        assert comp["points"] is not None
        assert 0 <= comp["points"] <= comp["max"]


def test_missing_components_rescale_instead_of_zero():
    """Only standing is known: total is rescaled over 25 possible points,
    not diluted over 100."""
    result = score_report({"market_snapshot": {"market_cap_usd": 2_000_000_000}})
    assert result["components"]["standing"]["points"] == 21
    assert result["components"]["liquidity"]["points"] is None
    assert result["total"] == round(100 * 21 / 25)  # 84
    assert result["rescaled_over_available_components"] is True


def test_empty_report_is_unscored_not_zero():
    result = score_report({})
    assert result["total"] is None
    assert result["grade"].startswith("unscored")


def test_saved_live_report_fixture_reproduces_its_score():
    """The fixture is a real report captured from the live app
    (test-output/test13-web-api-solana-key.json). Re-scoring its figures
    must reproduce the score the app recorded at capture time."""
    with open(FIXTURE) as fh:
        saved = json.load(fh)
    recorded = saved["score"]
    rescored = score_report(saved)
    assert rescored["total"] == recorded["total"] == 76
    assert rescored["grade"] == recorded["grade"]
    for name, comp in recorded["components"].items():
        assert rescored["components"][name]["points"] == comp["points"]
