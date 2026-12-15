"""Token Due-Diligence Agent.

Given a Solana token mint address, or a CoinGecko coin id / ticker, this
module pulls live data from the CoinGecko API and builds a structured
due-diligence report.

Grounding rule: every number in the report comes from an API response or is
a statistic computed from API-returned price history (labelled as computed).
If CoinGecko does not report a field, the value is None and the renderers
say so explicitly -- nothing is invented.
"""

from __future__ import annotations

import math
import re
import statistics
from datetime import datetime, timezone

from .client import ApiError, CoinGeckoClient
from .scoring import score_report
from .security import build_security_section

BASE58_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")


def looks_like_mint_address(value: str) -> bool:
    return bool(BASE58_RE.match(value.strip()))


def _usd(market_data: dict, key: str):
    entry = market_data.get(key)
    if isinstance(entry, dict):
        return entry.get("usd")
    return None


class DueDiligenceAgent:
    def __init__(self, client: CoinGeckoClient | None = None):
        self.client = client or CoinGeckoClient()
        self.endpoints_used: list[str] = []

    # ------------------------------------------------------------------ API
    def _track(self, label: str):
        self.endpoints_used.append(label)

    def build_report(self, query: str, chart_days: int = 30) -> dict:
        query = query.strip()
        if not query:
            raise ValueError("Empty query: give a Solana mint address or a ticker / coin id.")

        self.endpoints_used = []
        report: dict = {
            "query": query,
            "fetched_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "api_mode": self.client.mode,
            "token": {},
            "market_snapshot": {},
            "liquidity_volume": {},
            "trend": {},
            "risk_flags": [],
            "notes": [],
        }

        coin_id = None
        mint_address = None
        coin_detail = None
        onchain_attrs = None

        if looks_like_mint_address(query):
            mint_address = query
            # 1) Onchain (Solana) token data -- this is the Solana-native view.
            try:
                self._track("GET /onchain/networks/solana/tokens/{address}")
                onchain = self.client.onchain_token(mint_address)
                onchain_attrs = (onchain.get("data") or {}).get("attributes") or {}
                coin_id = onchain_attrs.get("coingecko_coin_id")
            except ApiError as exc:
                report["notes"].append(f"Onchain token lookup failed: {exc}")
            # 2) Map the mint to a CoinGecko coin via the contract endpoint.
            if not coin_id:
                try:
                    self._track("GET /coins/solana/contract/{address}")
                    by_contract = self.client.coin_by_solana_contract(mint_address)
                    coin_id = by_contract.get("id")
                    coin_detail = by_contract
                except ApiError as exc:
                    report["notes"].append(
                        f"No CoinGecko coin listing found for this mint address ({exc.status})."
                    )
        else:
            # Ticker / id: try the id directly, then fall back to search.
            candidate = query.lower()
            direct_error: ApiError | None = None
            try:
                self._track("GET /coins/{id}")
                coin_detail = self.client.coin(candidate)
                coin_id = coin_detail.get("id")
            except ApiError as exc:
                coin_detail = None
                direct_error = exc
            if not coin_id:
                self._track("GET /search?query=")
                results = self.client.search(query).get("coins", [])
                if not results:
                    if direct_error is not None and direct_error.status != 404:
                        raise ValueError(
                            f"CoinGecko could not resolve '{query}' right now "
                            f"(API error {direct_error.status} on the direct "
                            "lookup — likely the public rate limit). "
                            "Please try again in a minute."
                        )
                    raise ValueError(f"No coin found on CoinGecko for '{query}'.")
                exact = [c for c in results if c.get("symbol", "").lower() == candidate]
                chosen = exact[0] if exact else results[0]
                coin_id = chosen.get("id")
                if len(results) > 1:
                    others = ", ".join(
                        f"{c.get('name')} ({c.get('symbol')})" for c in results[1:4]
                    )
                    report["notes"].append(
                        f"Search matched several coins; using {chosen.get('name')} "
                        f"({chosen.get('symbol')}). Other matches: {others}."
                    )

        # ------------------------------------------------------------ coin data
        market_row = None
        if coin_id:
            if coin_detail is None or "market_data" not in coin_detail:
                self._track("GET /coins/{id}")
                coin_detail = self.client.coin(coin_id)
            try:
                self._track("GET /coins/markets?ids=")
                rows = self.client.markets([coin_id])
                market_row = rows[0] if rows else None
            except ApiError as exc:
                report["notes"].append(f"Markets lookup failed: {exc}")
            # Solana mint from the coin's platform list, if it is a Solana token.
            platforms = coin_detail.get("platforms") or {}
            if not mint_address and platforms.get("solana"):
                mint_address = platforms["solana"]
            # Price history for trend / volatility.
            try:
                self._track(f"GET /coins/{{id}}/market_chart?days={chart_days}")
                chart = self.client.market_chart(coin_id, days=chart_days)
                report["trend"] = self._trend_from_chart(chart, chart_days)
            except ApiError as exc:
                report["notes"].append(f"Price history unavailable: {exc}")

        # ------------------------------------------- onchain data for the mint
        if mint_address and onchain_attrs is None:
            try:
                self._track("GET /onchain/networks/solana/tokens/{address}")
                onchain = self.client.onchain_token(mint_address)
                onchain_attrs = (onchain.get("data") or {}).get("attributes") or {}
            except ApiError as exc:
                report["notes"].append(f"Onchain token lookup failed: {exc}")

        pools = None
        if mint_address:
            try:
                self._track("GET /onchain/networks/solana/tokens/{address}/pools")
                pools = self.client.onchain_top_pools(mint_address).get("data") or []
            except ApiError as exc:
                if exc.status in (401, 403):
                    report["notes"].append(
                        "Onchain pool detail requires a CoinGecko API key "
                        f"(HTTP {exc.status} in {self.client.mode} mode); pool-level "
                        "liquidity is not reported in this run."
                    )
                else:
                    report["notes"].append(f"Onchain pools lookup failed: {exc}")

        # ------------------------------------------------------------ assemble
        md = (coin_detail or {}).get("market_data") or {}
        token = {
            "name": (coin_detail or {}).get("name") or (onchain_attrs or {}).get("name"),
            "symbol": ((coin_detail or {}).get("symbol") or (onchain_attrs or {}).get("symbol") or "").upper() or None,
            "coin_id": coin_id,
            "mint_address": mint_address,
            "is_solana_token": bool(mint_address),
            "categories": (coin_detail or {}).get("categories") or [],
            "description": self._short_description(coin_detail),
            "homepage": self._first_link(coin_detail),
        }
        report["token"] = token

        report["market_snapshot"] = {
            "price_usd": _usd(md, "current_price") or (market_row or {}).get("current_price"),
            "market_cap_usd": _usd(md, "market_cap") or (market_row or {}).get("market_cap"),
            "market_cap_rank": (coin_detail or {}).get("market_cap_rank") or (market_row or {}).get("market_cap_rank"),
            "fully_diluted_valuation_usd": _usd(md, "fully_diluted_valuation") or (market_row or {}).get("fully_diluted_valuation"),
            "total_volume_24h_usd": _usd(md, "total_volume") or (market_row or {}).get("total_volume"),
            "circulating_supply": md.get("circulating_supply") or (market_row or {}).get("circulating_supply"),
            "total_supply": md.get("total_supply") or (market_row or {}).get("total_supply") or self._onchain_supply(onchain_attrs),
            "max_supply": md.get("max_supply"),
            "high_24h_usd": _usd(md, "high_24h"),
            "low_24h_usd": _usd(md, "low_24h"),
            "price_change_24h_pct": md.get("price_change_percentage_24h"),
            "price_change_7d_pct": md.get("price_change_percentage_7d"),
            "price_change_30d_pct": md.get("price_change_percentage_30d"),
            "ath_usd": _usd(md, "ath"),
            "ath_change_pct": _usd(md, "ath_change_percentage"),
            "atl_usd": _usd(md, "atl"),
        }

        liq = {
            "volume_to_market_cap_ratio": None,
            "onchain_total_reserve_usd": self._to_float((onchain_attrs or {}).get("total_reserve_in_usd")),
            "onchain_volume_24h_usd": self._onchain_volume_24h(onchain_attrs),
            "onchain_fdv_usd": self._to_float((onchain_attrs or {}).get("fdv_usd")),
            "onchain_market_cap_usd": self._to_float((onchain_attrs or {}).get("market_cap_usd")),
            "top_pool": None,
            "top_pools": [],
        }
        snap = report["market_snapshot"]
        if snap["total_volume_24h_usd"] and snap["market_cap_usd"]:
            liq["volume_to_market_cap_ratio"] = snap["total_volume_24h_usd"] / snap["market_cap_usd"]
        if pools:
            parsed_pools = []
            for pool in pools:
                attrs = pool.get("attributes") or {}
                parsed_pools.append(
                    {
                        "name": attrs.get("name"),
                        "address": attrs.get("address"),
                        "reserve_in_usd": self._to_float(attrs.get("reserve_in_usd")),
                        "volume_24h_usd": self._to_float((attrs.get("volume_usd") or {}).get("h24")),
                    }
                )
            # Rank by reserve (liquidity depth), the endpoint's own notion of
            # "top" pool; keep the three deepest for the report.
            parsed_pools.sort(key=lambda p: p["reserve_in_usd"] or 0, reverse=True)
            liq["top_pools"] = parsed_pools[:3]
            liq["top_pool"] = parsed_pools[0] if parsed_pools else None
        report["liquidity_volume"] = liq

        # ------------------------- token security & Solana RPC verification
        # CoinGecko token info / top holders, cross-checked against the
        # mint account read directly from Solana RPC. Degrades to notes —
        # never sinks the market report.
        report["security"] = None
        if mint_address:
            cg_supply = self._onchain_supply(onchain_attrs) or report["market_snapshot"].get("total_supply")
            try:
                self._track("GET /onchain/networks/solana/tokens/{address}/info")
                self._track("GET /onchain/networks/solana/tokens/{address}/top_holders")
                self._track("Solana RPC getAccountInfo + getTokenLargestAccounts (public mainnet)")
                report["security"] = build_security_section(
                    self.client, mint_address, cg_total_supply=cg_supply
                )
                for note in report["security"].get("notes") or []:
                    report["notes"].append(f"Security: {note}")
            except Exception as exc:  # diligence must not sink the report
                report["notes"].append(f"Security section failed: {exc}")

        report["risk_flags"] = self._risk_flags(report)
        report["risk_flags"].extend(self._security_flags(report))
        report["score"] = score_report(report)
        report["verdict"] = self._verdict(report)
        report["sources"] = {
            "endpoints_used": self.endpoints_used,
            "api_mode": self.client.mode,
        }
        return report

    # -------------------------------------------------------------- helpers
    @staticmethod
    def _short_description(coin_detail: dict | None) -> str | None:
        if not coin_detail:
            return None
        text = ((coin_detail.get("description") or {}).get("en") or "").strip()
        if not text:
            return None
        text = re.sub(r"<[^>]+>", "", text)
        return text[:400] + ("..." if len(text) > 400 else "")

    @staticmethod
    def _first_link(coin_detail: dict | None) -> str | None:
        if not coin_detail:
            return None
        homepages = ((coin_detail.get("links") or {}).get("homepage") or [])
        return next((h for h in homepages if h), None)

    @staticmethod
    def _to_float(value):
        try:
            return float(value) if value is not None else None
        except (TypeError, ValueError):
            return None

    def _onchain_supply(self, attrs):
        if not attrs:
            return None
        normalized = self._to_float(attrs.get("normalized_total_supply"))
        if normalized:
            return normalized
        return self._to_float(attrs.get("total_supply"))

    def _onchain_volume_24h(self, attrs):
        if not attrs:
            return None
        volume = attrs.get("volume_usd") or {}
        return self._to_float(volume.get("h24"))

    def _trend_from_chart(self, chart: dict, days: int) -> dict:
        prices = chart.get("prices") or []
        if len(prices) < 2:
            return {"window_days": days, "data_points": len(prices)}
        values = [p[1] for p in prices]
        first, last = values[0], values[-1]
        # Daily closes: last point of each UTC day, for a daily-return series.
        by_day: dict[str, float] = {}
        for ts, price in prices:
            day = datetime.fromtimestamp(ts / 1000, tz=timezone.utc).strftime("%Y-%m-%d")
            by_day[day] = price
        closes = list(by_day.values())
        returns = [
            (closes[i] / closes[i - 1] - 1) * 100
            for i in range(1, len(closes))
            if closes[i - 1]
        ]
        volatility = statistics.pstdev(returns) if len(returns) > 1 else None
        return {
            "window_days": days,
            "data_points": len(prices),
            "start_price_usd": first,
            "end_price_usd": last,
            "change_pct": (last / first - 1) * 100 if first else None,
            "window_high_usd": max(values),
            "window_low_usd": min(values),
            "daily_volatility_pct": volatility,
        }

    # ---------------------------------------------------------------- risks
    def _risk_flags(self, report: dict) -> list[dict]:
        flags: list[dict] = []

        def add(level: str, message: str):
            flags.append({"level": level, "message": message})

        snap = report["market_snapshot"]
        liq = report["liquidity_volume"]
        trend = report["trend"]

        mcap = snap.get("market_cap_usd")
        if mcap is None:
            add("info", "CoinGecko does not report a market cap for this token.")
        elif mcap < 1_000_000:
            add("high", f"Micro-cap token: market cap is only ${mcap:,.0f}; prices can move violently on small orders.")
        elif mcap < 50_000_000:
            add("medium", f"Small market cap (${mcap:,.0f}); expect higher volatility than large-cap tokens.")

        fdv = snap.get("fully_diluted_valuation_usd")
        if mcap and fdv and fdv / mcap > 3:
            add(
                "medium",
                f"Large unlock overhang: fully diluted valuation (${fdv:,.0f}) is "
                f"{fdv / mcap:.1f}x the market cap, so most supply is not yet circulating.",
            )

        ratio = liq.get("volume_to_market_cap_ratio")
        if ratio is None:
            add("info", "24h volume / market cap ratio could not be computed from reported data.")
        elif ratio < 0.01:
            add("high", f"Very low trading activity: 24h volume is only {ratio:.2%} of market cap.")
        elif ratio < 0.05:
            add("medium", f"Thin trading: 24h volume is {ratio:.2%} of market cap.")
        else:
            add("low", f"Trading activity looks healthy: 24h volume is {ratio:.2%} of market cap.")

        reserve = liq.get("onchain_total_reserve_usd")
        if reserve is not None:
            if reserve < 50_000:
                add("high", f"Thin onchain liquidity: total pool reserves on Solana are ${reserve:,.0f}.")
            elif reserve < 500_000:
                add("medium", f"Modest onchain liquidity: total pool reserves on Solana are ${reserve:,.0f}.")
            else:
                add("low", f"Onchain liquidity is substantial: ${reserve:,.0f} in Solana pool reserves.")

        vol = trend.get("daily_volatility_pct")
        if vol is not None:
            if vol > 8:
                add("high", f"High volatility: daily returns over {trend['window_days']}d have a standard deviation of {vol:.1f}%.")
            elif vol > 4:
                add("medium", f"Elevated volatility: daily return standard deviation is {vol:.1f}% over {trend['window_days']}d.")
            else:
                add("low", f"Volatility is moderate: daily return standard deviation is {vol:.1f}% over {trend['window_days']}d.")

        change = trend.get("change_pct")
        if change is not None:
            if change <= -30:
                add("high", f"Strong downtrend: price is down {abs(change):.1f}% over the last {trend['window_days']} days.")
            elif change >= 30:
                add("medium", f"Sharp run-up: price is up {change:.1f}% over the last {trend['window_days']} days; late entries chase momentum.")
        ath_drop = snap.get("ath_change_pct")
        if ath_drop is not None and ath_drop <= -80:
            add("medium", f"Price is {abs(ath_drop):.1f}% below its all-time high.")

        if not report["token"].get("is_solana_token"):
            add("info", "No Solana mint address is associated with this coin on CoinGecko.")
        return flags

    def _security_flags(self, report: dict) -> list[dict]:
        """Risk flags derived from the security section: gate reasons,
        a live mint authority, and CoinGecko-vs-RPC mismatches."""
        security = report.get("security") or {}
        if not security:
            return []
        flags: list[dict] = []
        gate = security.get("gate") or {}
        for reason in gate.get("reasons") or []:
            flags.append({"level": "high", "message": f"SAFETY GATE — {reason}"})
        summary = security.get("summary") or {}
        if summary.get("mint_authority_live"):
            flags.append({
                "level": "medium",
                "message": "Mint authority is live: the issuer can mint new supply at will, diluting holders.",
            })
        for check in security.get("cross_checks") or []:
            if check.get("status") == "mismatch":
                flags.append({
                    "level": "high",
                    "message": f"Verification mismatch ({check['name']}): {check['detail']}",
                })
        return flags

    def _verdict(self, report: dict) -> str:
        token = report["token"]
        snap = report["market_snapshot"]
        flags = report["risk_flags"]
        name = token.get("name") or "This token"
        symbol = token.get("symbol") or ""
        highs = [f for f in flags if f["level"] == "high"]
        mediums = [f for f in flags if f["level"] == "medium"]

        price = snap.get("price_usd")
        if price is None:
            price_txt = ""
        elif abs(price) >= 1:
            price_txt = f" at ${price:,.2f}"
        else:
            price_txt = " at $" + f"{price:.10f}".rstrip("0")
        opening = f"{name} ({symbol}){price_txt}."
        if highs:
            risk_txt = (
                f" Treat with caution: {len(highs)} high-severity flag(s) -- "
                + "; ".join(f["message"].split(':')[0].lower() for f in highs)
                + ". Any position should be small and sized for a total loss."
            )
        elif mediums:
            risk_txt = (
                f" Speculative but not alarming on the data reported: {len(mediums)} "
                "medium flag(s) to weigh before buying. Verify liquidity on a Solana "
                "DEX before trading any size."
            )
        else:
            risk_txt = (
                " On the metrics CoinGecko reports, nothing stands out as a red flag; "
                "it screens as an established, liquid token. Still confirm pool depth "
                "on a Solana DEX before trading."
            )
        gate = (report.get("security") or {}).get("gate") or {}
        if gate.get("triggered"):
            score = report.get("score") or {}
            reasons = " ".join(gate.get("reasons") or [])
            return (
                f"AVOID — manual review required (hard safety gate). {reasons} "
                f"The market score alone was {score.get('total')}/100, but the "
                "safety gate overrides it: do not act on the market data until "
                "a human has reviewed the gate reason(s). "
                f"Market view before the gate: {opening + risk_txt}"
            )
        return opening + risk_txt
