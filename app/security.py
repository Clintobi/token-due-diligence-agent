"""Token security & holders diligence, verified two independent ways.

The market score answers "how does this token trade?". This module answers
the prior question: "is this token structurally safe to touch at all?"

Two independent sources are used, and every figure carries its provenance
(source endpoint / RPC method, fetch time, and for RPC the Solana slot):

1. CoinGecko onchain token info + top holders
   (``/onchain/networks/solana/tokens/{address}/info`` and ``.../top_holders``)
   — mint authority, freeze authority, honeypot flag, GT Score, holder
   distribution, developer holding, top holder accounts.

2. Direct Solana JSON-RPC against the public mainnet endpoint
   (``getAccountInfo`` on the mint, ``getTokenLargestAccounts``) — supply,
   decimals and the mint/freeze authorities read straight from the mint
   account itself, at a stated slot.

The two sources are cross-checked (decimals, supply, both authorities,
top-10 concentration). A disagreement is flagged as a mismatch, never
silently resolved. A field neither source reports stays ``None`` and the
renderers say "not reported" — nothing is invented (the app's grounding
rule applies here exactly as it does to market data).

Hard safety gate
----------------
Regardless of the 0-100 market score, the headline verdict is capped at
"Avoid — manual review required" when any of these holds:

* the freeze authority is live (either source reports it) — holder
  balances can be frozen at will;
* CoinGecko flags the token as a honeypot;
* holder concentration is extreme: the top 10 holders control
  >= 50% of supply, or a single holder controls >= 30%.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone

import requests

from .client import ApiError, CoinGeckoClient

SOLANA_RPC_URL = "https://api.mainnet-beta.solana.com"

# Gate thresholds (stated in the UI wherever the gate is explained).
GATE_TOP10_PCT = 50.0
GATE_SINGLE_HOLDER_PCT = 30.0
# Cross-check tolerances: supplies drift with burns/mints between the two
# fetches, and CoinGecko's holder distribution is holder-aggregated while
# RPC largest accounts are per token account, so exact equality is wrong.
SUPPLY_TOLERANCE = 0.01          # 1% relative
CONCENTRATION_TOLERANCE_PP = 5.0  # percentage points


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def _to_float(value):
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _yes_no(value) -> bool | None:
    """CoinGecko authority/honeypot fields are 'yes' / 'no' / 'unknown'."""
    if isinstance(value, str):
        v = value.strip().lower()
        if v == "yes":
            return True
        if v == "no":
            return False
    return None


class RpcError(Exception):
    pass


class SolanaRpc:
    """Minimal Solana JSON-RPC reader (public mainnet endpoint)."""

    def __init__(self, url: str = SOLANA_RPC_URL, timeout: int = 30):
        self.url = url
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({"content-type": "application/json"})

    def _call(self, method: str, params: list, retries: int = 1):
        """Returns (result, slot). Raises RpcError on failure."""
        last: Exception | None = None
        for attempt in range(retries + 1):
            try:
                resp = self.session.post(
                    self.url,
                    json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                    timeout=self.timeout,
                )
                body = resp.json()
            except (requests.RequestException, ValueError) as exc:
                last = RpcError(f"{method}: network/parse error: {exc}")
                if attempt < retries:
                    time.sleep(3)
                    continue
                raise last from exc
            if body.get("error"):
                err = body["error"]
                last = RpcError(f"{method}: RPC error {err.get('code')}: {err.get('message')}")
                # The public endpoint rate-limits heavy methods (429):
                # one short backoff retry, then give up honestly.
                if err.get("code") == 429 and attempt < retries:
                    time.sleep(4)
                    continue
                raise last
            result = body.get("result") or {}
            slot = (result.get("context") or {}).get("slot")
            return result.get("value"), slot
        assert last is not None
        raise last

    def mint_info(self, address: str) -> dict:
        """Parsed mint account: supply, decimals, authorities, slot."""
        value, slot = self._call(
            "getAccountInfo", [address, {"encoding": "jsonParsed"}]
        )
        if not value:
            raise RpcError("getAccountInfo: mint account not found")
        info = (((value.get("data") or {}).get("parsed") or {}).get("info")) or {}
        decimals = info.get("decimals")
        supply_raw = _to_float(info.get("supply"))
        supply_ui = None
        if supply_raw is not None and decimals is not None:
            supply_ui = supply_raw / (10 ** decimals)
        return {
            "supply_raw": info.get("supply"),
            "supply_ui": supply_ui,
            "decimals": decimals,
            "mint_authority": info.get("mintAuthority"),
            "freeze_authority": info.get("freezeAuthority"),
            "slot": slot,
            "fetched_at_utc": _now(),
        }

    def largest_accounts(self, address: str) -> list | None:
        """Top token accounts by balance, or None if the public RPC
        refuses the call (it rate-limits this method aggressively)."""
        try:
            value, _slot = self._call(
                "getTokenLargestAccounts", [address, {"commitment": "finalized"}]
            )
        except RpcError:
            return None
        return value or None


def _figure(key, label, value, display, source, fetched_at, slot=None):
    return {
        "key": key,
        "label": label,
        "value": value,
        "display": display,
        "source": source,
        "fetched_at_utc": fetched_at,
        "slot": slot,
    }


def build_security_section(
    client: CoinGeckoClient,
    mint_address: str,
    cg_total_supply: float | None = None,
    rpc: SolanaRpc | None = None,
) -> dict:
    """Assemble the security section for one Solana mint.

    ``cg_total_supply`` is the CoinGecko total supply already fetched for
    the market report (onchain normalized supply preferred), used for the
    supply cross-check against the RPC figure. Every fetch failure
    degrades to "not reported" notes — this function never raises for
    missing data.
    """
    rpc = rpc or SolanaRpc()
    section: dict = {
        "mint_address": mint_address,
        "figures": [],
        "top_holders": [],
        "cross_checks": [],
        "gate": {"triggered": False, "reasons": []},
        "notes": [],
    }
    figs = section["figures"]

    # ------------------------------------------------ CoinGecko token info
    info_attrs: dict = {}
    info_at = None
    try:
        info = client.onchain_token_info(mint_address)
        info_attrs = (info.get("data") or {}).get("attributes") or {}
        info_at = _now()
    except ApiError as exc:
        section["notes"].append(
            f"CoinGecko token info unavailable (HTTP {exc.status}); "
            "CoinGecko-side security fields are not reported in this run."
        )

    cg_mint_live = _yes_no(info_attrs.get("mint_authority"))
    cg_freeze_live = _yes_no(info_attrs.get("freeze_authority"))
    honeypot = _yes_no(info_attrs.get("is_honeypot"))
    gt_score = _to_float(info_attrs.get("gt_score"))
    dev_pct = _to_float(info_attrs.get("developer_holding_percentage"))
    holders = info_attrs.get("holders") or {}
    holder_count = holders.get("count")
    dist = holders.get("distribution_percentage") or {}
    cg_top10_pct = _to_float(dist.get("top_10"))
    cg_decimals = info_attrs.get("decimals")

    if info_at:
        src = "CoinGecko GET /onchain/networks/solana/tokens/{address}/info"
        figs.append(_figure(
            "mint_authority_cg", "Mint authority (CoinGecko)",
            cg_mint_live,
            "LIVE — new supply can be minted" if cg_mint_live else
            ("revoked / none" if cg_mint_live is False else "not reported"),
            src, info_at))
        figs.append(_figure(
            "freeze_authority_cg", "Freeze authority (CoinGecko)",
            cg_freeze_live,
            "LIVE — holder balances can be frozen" if cg_freeze_live else
            ("revoked / none" if cg_freeze_live is False else "not reported"),
            src, info_at))
        figs.append(_figure(
            "honeypot", "Honeypot flag (CoinGecko)",
            honeypot,
            "FLAGGED as honeypot" if honeypot else
            ("not flagged" if honeypot is False else "not reported (CoinGecko: unknown)"),
            src, info_at))
        figs.append(_figure(
            "gt_score", "GT Score (GeckoTerminal)",
            gt_score,
            f"{gt_score:.1f} / 100" if gt_score is not None else "not reported",
            src, info_at))
        figs.append(_figure(
            "dev_holding", "Developer holding",
            dev_pct,
            f"{dev_pct:.2f}% of supply" if dev_pct is not None else "not reported",
            src, info_at))
        figs.append(_figure(
            "holder_count", "Holder count",
            holder_count,
            f"{holder_count:,}" if isinstance(holder_count, (int, float)) else "not reported",
            src, info_at))

    # ------------------------------------------------ CoinGecko top holders
    holders_list: list = []
    holders_at = None
    try:
        th = client.onchain_top_holders(mint_address)
        holders_list = ((th.get("data") or {}).get("attributes") or {}).get("holders") or []
        holders_at = _now()
    except ApiError as exc:
        section["notes"].append(
            f"CoinGecko top holders unavailable (HTTP {exc.status}); "
            "the holder table is not reported in this run."
        )
    top1_pct = None
    holders_top10_pct = None
    if holders_list:
        parsed = []
        for h in holders_list:
            pct = _to_float(h.get("percentage"))
            parsed.append({
                "rank": h.get("rank"),
                "address": h.get("address"),
                "label": h.get("label"),
                "percentage": pct,
                "value_usd": _to_float(h.get("value")),
                "source": "CoinGecko GET /onchain/networks/solana/tokens/{address}/top_holders",
                "fetched_at_utc": holders_at,
            })
        parsed.sort(key=lambda x: x.get("rank") or 999)
        section["top_holders"] = parsed[:10]
        top1_pct = parsed[0]["percentage"] if parsed else None
        top10 = [p["percentage"] for p in parsed[:10] if p["percentage"] is not None]
        holders_top10_pct = sum(top10) if top10 else None

    # Effective concentration: CoinGecko's holder distribution is the
    # primary figure; the top-holders list sum is the fallback.
    top10_pct = cg_top10_pct if cg_top10_pct is not None else holders_top10_pct
    top10_source = (
        "CoinGecko GET /onchain/networks/solana/tokens/{address}/info (holder distribution)"
        if cg_top10_pct is not None else
        "CoinGecko GET /onchain/networks/solana/tokens/{address}/top_holders (sum of top 10)"
    )
    if top10_pct is not None:
        figs.append(_figure(
            "top10_concentration", "Top 10 holders control",
            top10_pct, f"{top10_pct:.2f}% of supply",
            top10_source, info_at if cg_top10_pct is not None else holders_at))
    if top1_pct is not None:
        figs.append(_figure(
            "top1_concentration", "Largest single holder",
            top1_pct, f"{top1_pct:.2f}% of supply",
            "CoinGecko GET /onchain/networks/solana/tokens/{address}/top_holders",
            holders_at))

    # ------------------------------------------------ Solana RPC (direct)
    mint = None
    try:
        mint = rpc.mint_info(mint_address)
    except RpcError as exc:
        section["notes"].append(f"Solana RPC mint read failed: {exc}")
    rpc_top10_pct = None
    if mint:
        src = "Solana RPC getAccountInfo (public mainnet endpoint)"
        figs.append(_figure(
            "supply_rpc", "Total supply (Solana RPC)",
            mint["supply_ui"],
            f"{mint['supply_ui']:,.2f}" if mint["supply_ui"] is not None else "not reported",
            src, mint["fetched_at_utc"], slot=mint["slot"]))
        figs.append(_figure(
            "decimals_rpc", "Decimals (Solana RPC)",
            mint["decimals"],
            str(mint["decimals"]) if mint["decimals"] is not None else "not reported",
            src, mint["fetched_at_utc"], slot=mint["slot"]))
        figs.append(_figure(
            "mint_authority_rpc", "Mint authority (Solana RPC)",
            bool(mint["mint_authority"]) if mint["mint_authority"] is not None else False,
            f"LIVE — {mint['mint_authority']}" if mint["mint_authority"] else "revoked / none",
            src, mint["fetched_at_utc"], slot=mint["slot"]))
        figs.append(_figure(
            "freeze_authority_rpc", "Freeze authority (Solana RPC)",
            bool(mint["freeze_authority"]) if mint["freeze_authority"] is not None else False,
            f"LIVE — {mint['freeze_authority']}" if mint["freeze_authority"] else "revoked / none",
            src, mint["fetched_at_utc"], slot=mint["slot"]))
        # Independent concentration from raw chain data.
        largest = rpc.largest_accounts(mint_address)
        if largest and mint["supply_ui"]:
            amounts = [_to_float(a.get("uiAmountString")) or 0.0 for a in largest]
            rpc_top10_pct = 100.0 * sum(amounts[:10]) / mint["supply_ui"]
            figs.append(_figure(
                "top10_concentration_rpc", "Top 10 token accounts control (Solana RPC)",
                rpc_top10_pct, f"{rpc_top10_pct:.2f}% of supply",
                "Solana RPC getTokenLargestAccounts (public mainnet endpoint)",
                _now(), slot=mint["slot"]))
        else:
            section["notes"].append(
                "Solana RPC getTokenLargestAccounts was refused by the public "
                "endpoint (rate limit on that method); RPC-side concentration "
                "is not reported in this run."
            )

    # ------------------------------------------------------- cross-checks
    checks = section["cross_checks"]

    def check(name, status, detail):
        checks.append({"name": name, "status": status, "detail": detail})

    if cg_decimals is not None and mint and mint["decimals"] is not None:
        ok = cg_decimals == mint["decimals"]
        check("Decimals — CoinGecko vs Solana RPC", "match" if ok else "mismatch",
              f"CoinGecko reports {cg_decimals}, the mint account itself says {mint['decimals']}.")
    else:
        check("Decimals — CoinGecko vs Solana RPC", "not_checked",
              "One of the two sources did not report decimals.")

    if cg_total_supply and mint and mint["supply_ui"]:
        diff = abs(cg_total_supply - mint["supply_ui"]) / mint["supply_ui"]
        ok = diff <= SUPPLY_TOLERANCE
        check("Total supply — CoinGecko vs Solana RPC", "match" if ok else "mismatch",
              f"CoinGecko reports {cg_total_supply:,.2f}; the mint account at slot "
              f"{mint['slot']} holds {mint['supply_ui']:,.2f} (difference {diff:.2%}).")
    else:
        check("Total supply — CoinGecko vs Solana RPC", "not_checked",
              "One of the two sources did not report a total supply.")

    for label, cg_live, rpc_pubkey in (
        ("Mint authority", cg_mint_live, mint["mint_authority"] if mint else None),
        ("Freeze authority", cg_freeze_live, mint["freeze_authority"] if mint else None),
    ):
        rpc_live = (rpc_pubkey is not None) if mint else None
        if cg_live is None or rpc_live is None:
            check(f"{label} — CoinGecko vs Solana RPC", "not_checked",
                  "One of the two sources did not report this authority.")
        else:
            ok = cg_live == rpc_live
            check(f"{label} — CoinGecko vs Solana RPC", "match" if ok else "mismatch",
                  f"CoinGecko says {'LIVE' if cg_live else 'revoked / none'}; the mint "
                  f"account itself says {'LIVE (' + str(rpc_pubkey) + ')' if rpc_live else 'revoked / none'}.")

    if top10_pct is not None and rpc_top10_pct is not None:
        diff = abs(top10_pct - rpc_top10_pct)
        ok = diff <= CONCENTRATION_TOLERANCE_PP
        check("Top-10 concentration — CoinGecko vs Solana RPC", "match" if ok else "mismatch",
              f"CoinGecko holder distribution says {top10_pct:.2f}%; the top 10 token "
              f"accounts on-chain hold {rpc_top10_pct:.2f}% (difference {diff:.2f} pp; "
              "CoinGecko aggregates accounts per holder, RPC is per token account).")
    else:
        check("Top-10 concentration — CoinGecko vs Solana RPC", "not_checked",
              "RPC-side concentration was not available for comparison.")

    # ------------------------------------------------------------- the gate
    reasons: list[str] = []
    rpc_freeze_live = bool(mint and mint["freeze_authority"])
    rpc_mint_live = bool(mint and mint["mint_authority"])
    if cg_freeze_live or rpc_freeze_live:
        who = mint["freeze_authority"] if rpc_freeze_live else "reported by CoinGecko"
        reasons.append(
            f"Freeze authority is LIVE ({who}): the issuer can freeze any "
            "holder's balance at will."
        )
    if honeypot:
        reasons.append("CoinGecko flags this token as a honeypot.")
    if top10_pct is not None and top10_pct >= GATE_TOP10_PCT:
        reasons.append(
            f"Extreme holder concentration: the top 10 holders control "
            f"{top10_pct:.1f}% of supply (gate threshold: {GATE_TOP10_PCT:.0f}%)."
        )
    if top1_pct is not None and top1_pct >= GATE_SINGLE_HOLDER_PCT:
        reasons.append(
            f"Extreme holder concentration: a single holder controls "
            f"{top1_pct:.1f}% of supply (gate threshold: {GATE_SINGLE_HOLDER_PCT:.0f}%)."
        )
    section["gate"] = {"triggered": bool(reasons), "reasons": reasons}
    section["summary"] = {
        "mint_authority_live": cg_mint_live if cg_mint_live is not None else (rpc_mint_live if mint else None),
        "freeze_authority_live": cg_freeze_live if cg_freeze_live is not None else (rpc_freeze_live if mint else None),
        "honeypot": honeypot,
        "gt_score": gt_score,
        "holder_count": holder_count,
        "top10_pct": top10_pct,
        "top1_pct": top1_pct,
        "rpc_slot": mint["slot"] if mint else None,
        "mismatches": [c["name"] for c in checks if c["status"] == "mismatch"],
    }
    return section
