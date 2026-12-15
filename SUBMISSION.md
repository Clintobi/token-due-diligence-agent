# Superteam Earn submission — CoinGecko "Long Tail", AI Agents track

Listing: https://superteam.fun/earn/listing/long-tail-ai-agents-with-coingecko-data/
Deadline: **15 Dec 2026, 23:59 UTC**. Submitting the project IS the entry.

Everything below is paste-ready. Facts mirror the README; figures quoted are
from a live Pro-mode run on 8 Dec 2026 and will differ on the day — that is
expected, the agent reads live data.

---

## Paste-ready fields

**Project name**
Mintcheck

**Subtitle**
Token due-diligence agent for Solana

**One-line pitch**
An agent that watches the long tail of Solana tokens so you don't have to —
scored due-diligence reports, watchlist screening, a persistent decision log,
and monitoring alerts, with every figure grounded in the CoinGecko API.

**Short one-liner (if the form wants a single sentence)**
A due-diligence agent for Solana's long tail: transparent scored reports,
watchlist screening and monitoring alerts — every number from CoinGecko,
nothing invented.

**Description**
Solana's long tail is thousands of tokens nobody has time to diligence, and
most tools answer with a black-box score. This agent works differently. Give
it any Solana token — a mint address, a ticker or a CoinGecko coin id — and
it builds a structured due-diligence report: market snapshot, liquidity and
volume health judged on onchain Solana pool data, a 30-day trend and
volatility read computed from CoinGecko price history, rule-based risk flags
with their thresholds stated, and a transparent 0–100 score whose every
component prints its basis (liquidity 30, standing 25, trend 20, stability
15, activity 10 — rescaled honestly when a component has no data).

On top of the market score, every report runs token-security diligence:
a "Token security & holders" panel covering mint and freeze authority,
honeypot status, GT Score, developer holding, holder count and holder
concentration, with the top-10 holder table — every figure printed with
its source endpoint, fetch time and provenance. The agent then verifies
the token independently of CoinGecko: it reads the mint account directly
from Solana via JSON-RPC at a recorded slot and cross-checks supply,
decimals and authorities against CoinGecko's figures. A disagreement is
flagged in the report, never silently resolved. And a hard safety gate
sits above the score: if the freeze authority is still live, a honeypot
is flagged, the top 10 holders control 50% or more of supply, or a
single holder controls 30% or more, the headline verdict is capped at
"Avoid — manual review required" whatever the market score says, with
the gate reason printed and logged.

It also acts on its own, which is the point of an agent: it screens a whole
watchlist in one ranked pass, writes every verdict to a persistent SQLite
decision log with the figures behind it, and keeps monitoring — diffing each
new scan against the last and raising alerts for price moves, new or cleared
risk flags, onchain liquidity drops and score swings.

The grounding rule is absolute: every number comes from a CoinGecko API
response, or is a statistic computed from API-returned price history and
labelled "computed". If CoinGecko doesn't report a field, the output says
"not reported by CoinGecko". Values are never invented, so a trader can
screen the long tail without trusting a black box.

Available three ways: a web UI (the live demo), a CLI
(`report / scan / check / monitor / history`), and JSON APIs.

**How the CoinGecko API is used**
CoinGecko is the agent's only data source. Market data and identity via
`GET /coins/{id}`; Solana mint-to-coin resolution via
`GET /coins/solana/contract/{address}`; ticker resolution via `/search`;
cross-checks via `/coins/markets`; 30-day price history via
`/coins/{id}/market_chart` for trend and volatility; and Solana onchain data
via `/onchain/networks/solana/tokens/{address}` plus the token's top
liquidity pools via `/onchain/networks/solana/tokens/{address}/pools`
(Analyst key / Pro API). Token security and holder data come from
`/onchain/networks/solana/tokens/{address}/info` (authorities, honeypot
flag, GT Score, holder count and concentration) and
`/onchain/networks/solana/tokens/{address}/top_holders` (the top-10
holder table). Data attribution: CoinGecko — every report carries a
Sources panel naming the exact endpoints used, and the security panel
prints the source and fetch time beside every figure.

**How Solana is used**
The agent is built for Solana SPL tokens: it accepts Solana mint addresses,
resolves them through CoinGecko's Solana contract endpoint, and judges
liquidity health and monitor alerts on Solana DEX pool reserves and onchain
volume from CoinGecko's Solana onchain endpoints — not just
centralised-exchange volume. For ticker/id lookups it reads the coin's Solana
mint from its CoinGecko platform list and enriches the report with the same
onchain data.

Solana is also the agent's independent source of truth. Each report reads
the token's mint account directly from the Solana mainnet JSON-RPC
(`getAccountInfo` on the mint, `getTokenLargestAccounts` where the public
endpoint allows) and records the slot the read was taken at. Supply,
decimals and mint/freeze authority from the chain are cross-checked
against CoinGecko's reported figures; a match is marked as matched, and
any mismatch is flagged in the report rather than papered over. The hard
safety gate reads its authority and concentration inputs from both
sources, so a live freeze authority is caught even if only one source
reports it.

**Live demo link**
https://huggingface.co/spaces/ClintObi/token-due-diligence-agent

**GitHub repo**
https://github.com/Clintobi/token-due-diligence-agent

**Demo video**
[Paste the public video link here after recording — script below.]

**Track**
AI Agents

**Team / contact**
Solo builder. X: @0xbuchi. Earn profile: https://superteam.fun/earn/t/0xbuchi

---

## Demo video — shot list + script (target 2:55, hard cap 3:00)

Record in one take if possible. Use the live demo
(https://huggingface.co/spaces/ClintObi/token-due-diligence-agent) or the
local Flask UI (`python -m app.web`, same screens) at 1080p, browser zoom
100%. Read the voiceover lines as written or in your own words — the beats
and clicks are what matter. Figures on screen will be live; never read out a
number as if it were fixed.

**Before you press record (2 minutes of prep)**
1. Run one watchlist scan (`python -m app.cli scan`, or "Run a fresh scan"
   on the screener page) so the monitor has a baseline scan to diff against.
2. Have the BONK mint address on your clipboard:
   `DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263`
3. Open the demo on the lookup page, input empty.

**Shot 1 — The problem (0:00–0:18)** · Screen: lookup page.
> "Solana has thousands of long-tail tokens and no one has time to diligence
> them. Most tools give you a score and ask you to trust it. This agent shows
> its working — every figure comes from CoinGecko, and anything CoinGecko
> doesn't report, it says so."

**Shot 2 — Live report by mint address (0:18–1:10)** · Clicks: paste the
BONK mint → "Run due diligence" → let the report load (trim the wait in
edit) → slow scroll.
> "Give it any Solana mint address. It resolves the token on CoinGecko,
> pulls the market data and the onchain Solana data, and builds the report:
> a score out of a hundred — with the breakdown, so you can see exactly
> where every point came from — risk flags with their thresholds stated,
> and the token's real liquidity: over a million dollars of reserves in
> Solana pools, from CoinGecko's onchain endpoints. And down here, the
> Sources panel — every CoinGecko call behind this page. Nothing is
> invented."

**Shot 3 — Screener scan (1:10–1:45)** · Clicks: "Watchlist screener" →
"Run a fresh scan now" (trim the ~20-second wait in edit) → ranked table.
> "It doesn't just do one token. One scan screens the whole watchlist —
> today that's Jupiter, WIF, Bonk, Solana and Jito — scores and ranks them,
> and writes the scan to a decision log."

**Shot 4 — Monitor alert (1:45–2:20)** · Clicks: stay on the screener page;
show the "Recent monitor alerts" panel. (If recording the CLI instead:
`python -m app.cli check --price-threshold 0.5 --score-threshold 3` —
alerts fire on the diff against the prep scan.)
> "Then it keeps watching. Each new scan is diffed against the last one,
> and anything material becomes an alert — a price move, a new risk flag,
> liquidity draining out of the pools, a score swing. This is the agent
> part: it acts on a schedule, on its own."

**Shot 5 — Decision log (2:20–2:45)** · Clicks: scroll to "Decision log —
recent entries" on the screener page.
> "And every verdict it has ever given is in the decision log, with the
> figures behind it. If the agent called a token safe or dangerous last
> week, you can audit exactly why."

**Shot 6 — Close (2:45–2:55)** · Screen: back to the BONK report header.
> "Token Due-Diligence Agent for Solana. CoinGecko data, Solana onchain
> liquidity, a score that shows its working. Links are in the submission."

**Production notes**
- Total spoken script ≈ 330 words ≈ 2:40 at a natural pace — leaves
  headroom under the 3-minute cap.
- Trim load/scan waits in edit rather than re-recording; never speed up the
  scroll through the score breakdown — that's the credibility shot.
- Upload unlisted/public (YouTube or Loom), then paste the link into the
  "Demo video" field above and into the Superteam form.
