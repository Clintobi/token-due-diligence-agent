"""Monitor diff/alert tests — diff_scans is pure (dicts in, alerts out),
so these run fully offline against app/monitor.py."""

from app.monitor import diff_scans


def entry(**overrides):
    base = {
        "coin_id": "bonk",
        "symbol": "BONK",
        "price_usd": 100.0,
        "onchain_reserve_usd": 1_000_000,
        "score": 57,
        "risk_flags": [],
    }
    base.update(overrides)
    return base


def previous(*entries):
    return {"entries": list(entries)}


def kinds(alerts):
    return [a["kind"] for a in alerts]


def test_no_previous_scan_means_no_alerts():
    assert diff_scans(None, [entry()]) == []
    assert diff_scans({}, [entry()]) == []


def test_unchanged_scan_raises_nothing():
    assert diff_scans(previous(entry()), [entry()]) == []


def test_price_move_at_threshold_alerts_and_below_does_not():
    moved = entry(price_usd=105.0)  # +5% exactly, default threshold 5%
    assert kinds(diff_scans(previous(entry()), [moved])) == ["price_move"]
    small = entry(price_usd=102.5)  # +2.5%
    assert diff_scans(previous(entry()), [small]) == []


def test_new_and_cleared_medium_flags_alert_low_flags_do_not():
    flagged = entry(risk_flags=[{"level": "medium", "message": "Thin trading: 24h volume is 3.00% of market cap."}])
    alerts = diff_scans(previous(entry()), [flagged])
    assert kinds(alerts) == ["new_risk_flag"]
    assert alerts[0]["details"]["flag"] == "thin trading"

    back = diff_scans(previous(flagged), [entry()])
    assert kinds(back) == ["flag_cleared"]

    low = entry(risk_flags=[{"level": "low", "message": "Trading activity looks healthy: fine."}])
    assert diff_scans(previous(entry()), [low]) == []


def test_flag_identity_ignores_embedded_numbers():
    """Same flag with different figures is the same flag — no alert."""
    before = entry(risk_flags=[{"level": "medium", "message": "Thin trading: 24h volume is 3.00% of market cap."}])
    after = entry(risk_flags=[{"level": "medium", "message": "Thin trading: 24h volume is 4.10% of market cap."}])
    assert diff_scans(previous(before), [after]) == []


def test_liquidity_drop_alerts_rise_does_not():
    dropped = entry(onchain_reserve_usd=750_000)  # -25%, default threshold 20%
    assert kinds(diff_scans(previous(entry()), [dropped])) == ["liquidity_drop"]
    grown = entry(onchain_reserve_usd=1_500_000)
    assert diff_scans(previous(entry()), [grown]) == []


def test_score_swing_direction_and_threshold():
    down = entry(score=45)  # -12, default threshold 10
    assert kinds(diff_scans(previous(entry()), [down])) == ["score_drop"]
    up = entry(score=70)  # +13
    assert kinds(diff_scans(previous(entry()), [up])) == ["score_rise"]
    small = entry(score=60)  # +3
    assert diff_scans(previous(entry()), [small]) == []


def test_missing_figures_skip_checks_and_new_tokens_are_ignored():
    sparse = entry(price_usd=None, onchain_reserve_usd=None, score=None)
    assert diff_scans(previous(entry()), [sparse]) == []
    stranger = entry(coin_id="jito-governance-token", symbol="JTO")
    assert diff_scans(previous(entry()), [stranger]) == []


def test_custom_thresholds_are_respected():
    moved = entry(price_usd=105.0)  # +5%
    assert diff_scans(previous(entry()), [moved], {"price_threshold_pct": 10.0}) == []
