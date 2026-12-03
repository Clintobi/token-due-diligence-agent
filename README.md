# Token Due-Diligence Agent — Solana

A due-diligence agent for Solana tokens, built for the **CoinGecko "Long Tail"
hackathon** (Superteam Earn, **AI Agents track**). Submission deadline:
**15 Dec 2026, 23:59 UTC**.

Paste a Solana token mint address — or a ticker / CoinGecko coin id — and the
agent researches the token live on the CoinGecko API and produces a structured
due-diligence report with a plain-language verdict.

## What it does

For any Solana token, the agent reports:

- **What the token is** — name, symbol, CoinGecko id, Solana mint address,
  categories, homepage, and CoinGecko's own description.
- **Market snapshot** — price, market cap and rank, fully diluted valuation,
  24h volume, 24h range, circulating / total / max supply, 24h / 7d / 30d
  price change, all-time high and distance from it.
- **Liquidity & volume health** — 24h volume / market-cap ratio, plus
  onchain Solana data: total pool reserves, onchain 24h volume, onchain FDV,
  and the top liquidity pool (pool detail needs an API key — see Limitations).
- **Price trend** — 30-day change, window high/low, and daily volatility
  (standard deviation of daily returns), computed from CoinGecko price
  history and labelled as computed.
- **Risk flags** — rule-based flags with thresholds stated in the message:
  micro/small market cap, FDV-vs-market-cap unlock overhang, thin trading,
  thin onchain liquidity, high volatility, strong downtrend, sharp run-up,
  deep drawdown from ATH.
- **Verdict** — a short plain-language summary driven by the flags.

**Grounding rule:** every number in the report comes from a CoinGecko API
response, or is a statistic computed from API-returned price history (and is
labelled "computed"). If CoinGecko does not report a field, the report says
"not reported by CoinGecko" — values are never invented.

## How the CoinGecko API is used

| Endpoint | Used for |
|---|---|
| `GET /coins/{id}` | Coin identity, description, market data (price, market cap, supply, ATH/ATL, changes) |
| `GET /coins/solana/contract/{address}` | Resolve a Solana mint address to a CoinGecko coin |
| `GET /search?query=` | Resolve a ticker/name to a coin id when the direct id lookup fails |
| `GET /coins/markets?ids=` | Cross-check market row (price, market cap, volume, rank) |
| `GET /coins/{id}/market_chart?days=30` | 30-day price history for trend and volatility |
| `GET /onchain/networks/solana/tokens/{address}` | Solana onchain token data: pool reserves, onchain volume, FDV, supply |
| `GET /onchain/networks/solana/tokens/{address}/top_pools` | Top liquidity pool for the token (requires an API key) |

## How Solana is used

Solana is the chain this agent works on, not a checkbox:

- Input can be a **Solana SPL mint address**; the agent resolves it through
  CoinGecko's Solana contract endpoint and pulls the token's **onchain data
  from CoinGecko's Solana network endpoints** (`/onchain/networks/solana/...`).
- Liquidity health is judged on **Solana DEX pool reserves and onchain
  volume**, not just centralised-exchange volume.
- For ticker/id lookups, the agent reads the coin's Solana mint from its
  CoinGecko platform list and enriches the report with the same onchain data.

## Running it

Requirements: Python 3.10+.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

### Without an API key (public API, reduced rate)

Nothing to configure. The app calls `https://api.coingecko.com/api/v3` with
no key. Most endpoints work; onchain pool detail returns 401 and the report
says so (see Limitations).

### With an API key (Pro API)

```bash
cp .env.example .env   # then put your key in .env
# or: export COINGECKO_API_KEY=your_key
```

The client reads `COINGECKO_API_KEY` from the environment (or a local `.env`)
and switches to `https://pro-api.coingecko.com/api/v3`, sending the header
`x-cg-pro-api-key`. **Never commit a real key** — `.env` is git-ignored.

### CLI

```bash
.venv/bin/python -m app.cli solana
.venv/bin/python -m app.cli BONK
.venv/bin/python -m app.cli So11111111111111111111111111111111111111112
.venv/bin/python -m app.cli solana --json        # raw report as JSON
.venv/bin/python -m app.cli solana --days 7      # shorter trend window
```

### Web UI

```bash
.venv/bin/python -m app.web    # http://127.0.0.1:5000
```

- `GET /` — form + rendered report (`?token=` also works)
- `POST /` — form submit
- `GET /api/report?token=BONK` — JSON report
- `GET /health` — status + API mode

## Limitations (found in live testing — see TESTING.md)

- **Onchain pool detail needs a key.** `.../top_pools` returns HTTP 401 on
  the public API; the report states this instead of guessing pool numbers.
- **Onchain token data is inconsistent without a key.** The wrapped-SOL mint
  returned full onchain data publicly; BONK's mint returned 401. With an
  Analyst/Pro key both work. Either way, failures surface as explicit notes.
- **Public rate limits** are low; the client backs off and retries on 429.
- Native SOL has no mint in its CoinGecko platform list, so a `solana` id
  lookup reports onchain fields as "not reported" — use the wrapped SOL mint
  address to see the full onchain path.

## Project layout

```
app/client.py   CoinGecko API client (key handling, retries)
app/agent.py    Resolution, data assembly, risk flags, verdict
app/render.py   Text/Markdown rendering of the report
app/cli.py      CLI entry point
app/web.py      Flask web UI + JSON API
test-output/    Captured live test runs (see TESTING.md)
```

## Hackathon submission fields (draft)

- **Project name:** Token Due-Diligence Agent for Solana
- **Pitch:** An AI-style research agent that takes any Solana token — by mint
  address or ticker — and returns a grounded due-diligence report in seconds:
  market snapshot, liquidity and volume health from CoinGecko's onchain
  Solana data, 30-day trend and volatility, explicit risk flags, and a
  plain-language verdict. Every figure comes from the CoinGecko API; anything
  CoinGecko doesn't report is stated, never invented — so traders can screen
  the long tail of Solana tokens without trusting a black box.
- **Role of the CoinGecko API:** CoinGecko is the agent's only data source:
  market data and price history via `/coins`, `/coins/markets` and
  `market_chart`; mint-to-coin resolution via `/coins/solana/contract`; and
  Solana onchain token and pool data via `/onchain/networks/solana`.
- **How the project uses Solana:** The agent is built for Solana SPL tokens:
  it accepts Solana mint addresses, resolves them on CoinGecko, and judges
  liquidity from Solana DEX pool reserves and onchain volume returned by
  CoinGecko's Solana onchain endpoints.
- **Still needed before submitting:** public GitHub push, a demo video
  (max 3 minutes), and the Superteam Earn submission form.
