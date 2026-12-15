"""Report-parsing tests for the pure helpers in app/agent.py.

No network: the agent is constructed with a stub client, and the chart /
description / link helpers are exercised on synthetic inputs shaped like
real CoinGecko responses."""

from types import SimpleNamespace

from app.agent import DueDiligenceAgent, looks_like_mint_address

BONK_MINT = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
WSOL_MINT = "So11111111111111111111111111111111111111112"


def make_agent():
    return DueDiligenceAgent(client=SimpleNamespace(mode="public"))


def test_mint_address_detection():
    assert looks_like_mint_address(BONK_MINT)
    assert looks_like_mint_address(WSOL_MINT)
    assert not looks_like_mint_address("solana")
    assert not looks_like_mint_address("BONK")
    assert not looks_like_mint_address("short")
    assert not looks_like_mint_address("0OIl" + "1" * 40)  # non-base58 chars


def test_trend_from_chart_computes_change_and_volatility():
    day = 86_400_000
    t0 = 1_700_000_000_000
    prices = [[t0 + i * day, 100.0 + 10 * i] for i in range(5)]  # +10/day, steady
    trend = make_agent()._trend_from_chart({"prices": prices}, 30)
    assert trend["data_points"] == 5
    assert trend["start_price_usd"] == 100.0
    assert trend["end_price_usd"] == 140.0
    assert abs(trend["change_pct"] - 40.0) < 1e-9
    assert trend["window_high_usd"] == 140.0
    assert trend["window_low_usd"] == 100.0
    # Daily returns differ day to day (10%, 9.09%, ...), so volatility > 0.
    assert trend["daily_volatility_pct"] is not None
    assert trend["daily_volatility_pct"] > 0


def test_trend_from_chart_with_too_few_points():
    agent = make_agent()
    assert agent._trend_from_chart({"prices": []}, 30) == {"window_days": 30, "data_points": 0}
    one = agent._trend_from_chart({"prices": [[1_700_000_000_000, 5.0]]}, 7)
    assert one == {"window_days": 7, "data_points": 1}


def test_to_float_parsing():
    f = DueDiligenceAgent._to_float
    assert f("123.45") == 123.45
    assert f(7) == 7.0
    assert f(None) is None
    assert f("not-a-number") is None


def test_description_strips_html_and_truncates():
    detail = {"description": {"en": "<p>Hello <b>world</b></p>"}}
    assert DueDiligenceAgent._short_description(detail) == "Hello world"
    long = {"description": {"en": "x" * 500}}
    out = DueDiligenceAgent._short_description(long)
    assert len(out) == 403 and out.endswith("...")
    assert DueDiligenceAgent._short_description(None) is None
    assert DueDiligenceAgent._short_description({"description": {"en": "  "}}) is None


def test_first_link_skips_blanks():
    detail = {"links": {"homepage": ["", "https://example.org"]}}
    assert DueDiligenceAgent._first_link(detail) == "https://example.org"
    assert DueDiligenceAgent._first_link({"links": {"homepage": []}}) is None
    assert DueDiligenceAgent._first_link(None) is None
