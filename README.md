# Token Due-Diligence Agent — Solana

## For judges — 60-second quickstart

- **Live demo (no setup):** https://huggingface.co/spaces/ClintObi/token-due-diligence-agent
  — paste a Solana mint address, ticker or CoinGecko id and get the full
  scored report; the screener and decision log are one click away.
- **Run it locally (after the one-time setup in [Running it](#running-it)):**

  ```bash
  .venv/bin/python -m app.web    # http://127.0.0.1:5000
  ```

  or a single CLI report: `.venv/bin/python -m app.cli BONK`
- **Where the substance is documented in this README:**
  - **Scoring rubric** — the transparent 0–100 roll-up (liquidity 30,
    standing 25, trend 20, stability 15, activity 10) is described under
    [What a report contains](#what-a-report-contains) and implemented in
    `app/scoring.py`; every component prints its basis, and missing data
    rescales instead of scoring as zero.
  - **Solana pool checks** — [How Solana is used](#how-solana-is-used) and
    the onchain rows of the [endpoint table](#how-the-coingecko-api-is-used):
    liquidity is judged on Solana DEX pool reserves from CoinGecko's
    `/onchain/networks/solana` endpoints, not just exchange volume.
  - **Decision log** — [the Decision log section](#decision-log): every
    scan, verdict and monitor alert is persisted to a SQLite log
    (`data/agent.db`) with the figures behind it, so every call the agent
    has made is auditable.

An **agent** that watches Solana tokens for you, built for the **CoinGecko
"Long Tail" hackathon** (Superteam Earn, **AI Agents track**). Submission
deadline: **15 Dec 2026, 23:59 UTC**.

- **Live demo:** https://huggingface.co/spaces/ClintObi/token-due-diligence-agent
  (Gradio on Hugging Face Spaces, running in CoinGecko Pro mode)
- **Repository:** https://github.com/Clintobi/token-due-diligence-agent
- **Data attribution:** all market and onchain data is provided by the
  [CoinGecko API](https://www.coingecko.com/en/api); every report in the app
  carries a Sources panel naming the exact CoinGecko endpoints behind it.

It does three things, continuously if you let it:

1. **Deep-dives any Solana token** — mint address, ticker or CoinGecko coin
   id — into a structured due-diligence report with an overall score, risk
   flags and a plain-language verdict.
2. **Screens a whole watchlist in one run** — scores and ranks every token,
   and writes the scan to a persistent **decision log**, so every verdict
   the agent has ever given is auditable, with the figures behind it.
3. **Monitors the watchlist for change** — re-checks on an interval (or as a
   one-shot "what changed since last scan?" command) and raises alerts for
   price moves, new or cleared risk flags, onchain liquidity drops and
   score swings.

## What a report contains

- **What the token is** — name, symbol, CoinGecko id, Solana mint address,
  categories, homepage, and CoinGecko's own description.
- **Market snapshot** — price, market cap and rank, fully diluted valuation,
  24h volume, 24h range, circulating / total / max supply, 24h / 7d / 30d
  price change, all-time high and distance from it.
- **Liquidity & volume health** — 24h volume / market-cap ratio, plus
  onchain Solana data: total pool reserves, onchain 24h volume, onchain FDV,
  and the token's top liquidity pools by reserve.
- **Price trend** — 30-day change, window high/low, and daily volatility
  (standard deviation of daily returns), computed from CoinGecko price
  history and labelled as computed.
- **Risk flags** — rule-based flags with thresholds stated in the message:
  micro/small market cap, FDV-vs-market-cap unlock overhang, thin trading,
  thin onchain liquidity, high volatility, strong downtrend, sharp run-up,
  deep drawdown from ATH.
- **Overall score (0–100) and verdict** — the score is a transparent roll-up
  of the reported figures (liquidity 30, standing 25, trend 20, stability
  15, activity 10; see `app/scoring.py`). Every component prints its basis,
  and if CoinGecko reports no data for a component, the total is rescaled
  over the components that could be scored — the score is never a black box.
- **Token security & holders, verified two ways** — mint authority, freeze
  authority, honeypot flag, GT Score, developer holding, holder count and
  holder concentration from CoinGecko's onchain token-info and top-holders
  endpoints, **cross-checked against the mint account read directly from
  Solana RPC** (`getAccountInfo` at a stated slot: supply, decimals, both
  authorities). Every figure prints its source, fetch time and (for RPC)
  the slot. If the two sources disagree, the report flags a **mismatch** —
  it never silently picks one. A field neither source reports is shown as
  "not reported".
- **Hard safety gate** — regardless of the market score, the headline
  verdict is capped at **"Avoid — manual review required"** when the freeze
  authority is live, when CoinGecko flags a honeypot, or when holder
  concentration is extreme (top 10 holders ≥ 50% of supply, or a single
  holder ≥ 30%). The reason is printed in the verdict and the gated verdict
  is written to the decision log like any other. The gate asks for human
  review, not blind trust in either direction: concentrated-but-labelled
  treasury wallets are visible in the top-holders table for the reviewer.

**Grounding rule:** every number in every output comes from a CoinGecko API
response, or is a statistic computed from API-returned price history (and is
labelled "computed"). If CoinGecko does not report a field, the output says
"not reported by CoinGecko" — values are never invented.

## Screenshots

Captured from the live app in CoinGecko Pro mode (8 Dec 2026).

**Token report — Bonk (BONK), score 57/100:** verdict up top, market and
onchain stat cards, risk flags, the top Solana liquidity pools, the full
score breakdown, and the Sources panel listing the CoinGecko calls used.

![BONK due-diligence report](assets/screenshot-report-bonk.png)

**Watchlist screener:** one scan ranked JUP 62, WIF 59, BONK 57, SOL 56,
JTO 45 — with the monitor's recent alerts and the decision log of past
verdicts below it, so every call the agent has made stays auditable.

![Watchlist screener, monitor alerts and decision log](assets/screenshot-screener.png)

**Lookup:** paste a Solana mint address, a ticker or a CoinGecko coin id.

![Token lookup form](assets/screenshot-home.png)

## How the CoinGecko API is used

| Endpoint | Used for |
|---|---|
| `GET /coins/{id}` | Coin identity, description, market data (price, market cap, supply, ATH/ATL, changes) |
| `GET /coins/solana/contract/{address}` | Resolve a Solana mint address to a CoinGecko coin |
| `GET /search?query=` | Resolve a ticker/name to a coin id when the direct id lookup fails |
| `GET /coins/markets?ids=` | Cross-check market row (price, market cap, volume, rank) |
| `GET /coins/{id}/market_chart?days=30` | 30-day price history for trend and volatility |
| `GET /onchain/networks/solana/tokens/{address}` | Solana onchain token data: pool reserves, onchain volume, FDV, supply |
| `GET /onchain/networks/solana/tokens/{address}/pools` | Top liquidity pools by token contract address (requires an API key) |
| `GET /onchain/networks/solana/tokens/{address}/info` | Token security: mint/freeze authority, honeypot flag, GT Score, holder distribution, developer holding (requires an API key) |
| `GET /onchain/networks/solana/tokens/{address}/top_holders` | Top holder accounts with share of supply (requires an API key) |

> Endpoint note: CoinGecko's docs list the pools endpoint as
> `.../tokens/{token_address}/pools` ("Top pools by token contract
> address"). There is **no** `.../top_pools` path — `top_pools` is only an
> `include` parameter on the token endpoint, and the `/top_pools` path
> returns 404 even with a valid key (verified in live testing, see
> TESTING.md). This project calls the documented `/pools` path.

## How Solana is used

Solana is the chain this agent works on, not a checkbox:

- Input can be a **Solana SPL mint address**; the agent resolves it through
  CoinGecko's Solana contract endpoint and pulls the token's **onchain data
  from CoinGecko's Solana network endpoints** (`/onchain/networks/solana/...`).
- Liquidity health and the monitor's liquidity alerts are judged on
  **Solana DEX pool reserves and onchain volume**, not just
  centralised-exchange volume.
- For ticker/id lookups, the agent reads the coin's Solana mint from its
  CoinGecko platform list and enriches the report with the same onchain data.
- **Direct chain verification:** the agent also reads the mint account
  itself over Solana JSON-RPC (public mainnet endpoint, `getAccountInfo`,
  plus `getTokenLargestAccounts` when the endpoint allows it) and
  cross-checks CoinGecko's supply, decimals and authority claims against
  the chain at a stated slot — CoinGecko is the data source, Solana is the
  referee.

## Running it

Requirements: Python 3.10+.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

### API key

Without a key the app calls the public API (`https://api.coingecko.com/api/v3`)
at a reduced rate; the onchain pools endpoint answers 401 and reports say so.

With a key (e.g. the hackathon Analyst key), the client switches to the Pro
API automatically:

```bash
cp .env.example .env   # then put your key in .env
# or: export COINGECKO_API_KEY=your_key
```

The client reads `COINGECKO_API_KEY` from the environment (or a local `.env`)
and uses `https://pro-api.coingecko.com/api/v3` with the header
`x-cg-pro-api-key`. **Never commit a real key** — `.env` is git-ignored.

### Single-token report (CLI)

```bash
.venv/bin/python -m app.cli solana
.venv/bin/python -m app.cli BONK
.venv/bin/python -m app.cli So11111111111111111111111111111111111111112
.venv/bin/python -m app.cli solana --json        # raw report as JSON
.venv/bin/python -m app.cli solana --days 7      # shorter trend window
```

Reports are written to the decision log by default (`--no-log` skips that).

### Watchlist screener

The watchlist lives in `watchlist.json` (default: SOL, BONK, JUP, WIF, JTO —
CoinGecko ids; mint addresses also work). One run screens them all:

```bash
.venv/bin/python -m app.cli scan                      # ranked table + verdicts
.venv/bin/python -m app.cli scan --watchlist mine.json
.venv/bin/python -m app.cli scan --json
```

Every scan is saved to the decision log (`data/agent.db`, git-ignored).

### Monitor

```bash
# One-shot: scan now, diff against the previous logged scan, print alerts.
# This is the demo-friendly mode — no waiting.
.venv/bin/python -m app.cli check
.venv/bin/python -m app.cli check --price-threshold 2 --liquidity-drop 10 --score-threshold 5

# Loop: repeat the check on an interval (Ctrl-C to stop).
.venv/bin/python -m app.cli monitor --interval 300
.venv/bin/python -m app.cli monitor --interval 600 --iterations 12
```

Alerts fire on: price move ≥ threshold % (default 5), a new or cleared
medium/high risk flag, onchain reserves down ≥ threshold % (default 20),
score move ≥ threshold points (default 10). Alerts are stored in the
decision log alongside the scans. If a figure is missing in either scan,
that check is skipped for that token rather than guessed.

### Decision log

```bash
.venv/bin/python -m app.cli history            # recent entries + alerts
.venv/bin/python -m app.cli history --limit 50
```

The log is a SQLite database at `data/agent.db` with three tables —
`scans`, `entries` (timestamp, key figures, score, verdict, flags per
token) and `alerts` — so the agent's track record can be audited after the
fact.

### Web UI

```bash
.venv/bin/python -m app.web    # http://127.0.0.1:5000
# or: gunicorn app.web:app
```

- `GET /` — lookup form + styled report: score badge and verdict up top,
  stat cards, risk flags, the top Solana pools table, and the score
  breakdown so the number is auditable.
- `GET /screener` — the ranked watchlist from the latest logged scan, plus
  recent decision-log entries and monitor alerts.
- `POST /screener/run` — run a fresh scan from the browser.
- `GET /api/report?token=BONK` — JSON report.
- `GET /api/screener` — latest watchlist scan as JSON.
- `POST /api/screener/run` — run a scan, get it as JSON.
- `GET /api/history` — decision-log entries + alerts as JSON.
- `GET /health` — status + API mode.

### Live deployment (Hugging Face Spaces)

The live demo runs as a Gradio app on Hugging Face Spaces:
https://huggingface.co/spaces/ClintObi/token-due-diligence-agent —
`gradio_app.py` reuses the same `app/` package, and the CoinGecko Analyst
key is stored as a private Space secret (never in the repo), so the demo
runs in Pro mode with full onchain pool data.

### Deploying to Vercel (alternative)

The web UI can also be deployed to Vercel as a single Python serverless
function:

- `api/index.py` re-exports the Flask app from `app/web.py`, and
  `vercel.json` rewrites every path to that function (Flask does the
  routing) with a 60-second max duration. Dependencies come from
  `requirements.txt`. These two files are deployment-only; nothing else
  about the project changes.
- Set `COINGECKO_API_KEY` as a project environment variable (Production
  and Preview) in Vercel — never commit it. Without it the deployment
  falls back to CoinGecko's public API at a reduced rate.
- The SQLite decision log cannot persist on serverless storage: on
  Vercel the store writes to `/tmp/agent.db` (see `app/store.py`), which
  lasts only as long as the function instance, and every store call in
  the web layer is best-effort — if logging fails, reports and the
  screener still render. Run the app locally (or on a host with a disk)
  for a durable decision log.

## Limitations (found in live testing — see TESTING.md)

- **Onchain pool data needs a key.** The pools endpoint returns HTTP 401 on
  the public API; the report states this instead of guessing pool numbers.
  With the Analyst key it returns full pool data (verified).
- **Public rate limits** are low; the client backs off and retries on 429.
- **CoinGecko caches coin data for a few minutes**, so two monitor checks
  run back-to-back may see identical figures and (correctly) raise no
  alerts. Space checks out, or lower the thresholds for a demo.
- Native SOL has no mint in its CoinGecko platform list, so a `solana` id
  lookup reports onchain fields as "not reported" — use the wrapped SOL
  mint address to see the full onchain path.

## Project layout

```
app/client.py       CoinGecko API client (key handling, retries)
app/agent.py        Single-token resolution, data assembly, risk flags, verdict
app/scoring.py      Transparent 0-100 score rubric over the report figures
app/screener.py     Watchlist scans: run all reports, rank, persist
app/monitor.py      Diff between scans -> alerts; one-shot check + loop
app/store.py        SQLite decision log (data/agent.db)
app/watchlist.py    Watchlist loading
app/render.py       Text/Markdown rendering of a report
app/render_html.py  HTML rendering (report page, screener page)
app/cli.py          CLI entry point (report / scan / check / monitor / history)
app/web.py          Flask web UI + JSON API
gradio_app.py       Gradio wrapper for the live Hugging Face Space
assets/             Screenshots of the live app (this README)
SUBMISSION.md       Paste-ready Superteam Earn submission text + video script
api/index.py        Vercel serverless entry point (re-exports app.web:app)
vercel.json         Vercel rewrites + function config (deployment only)
watchlist.json      Default watchlist (SOL, BONK, JUP, WIF, JTO)
test-output/        Captured live test runs (see TESTING.md)
data/               Decision log database (git-ignored, created at runtime)
```

## Hackathon submission fields

Paste-ready copies of everything below (plus the demo-video script) live in
[SUBMISSION.md](SUBMISSION.md).

- **Project name:** Token Due-Diligence Agent for Solana
- **Pitch:** An agent that watches the long tail of Solana tokens so you
  don't have to: it deep-dives any token by mint address or ticker into a
  scored due-diligence report, screens a whole watchlist in one ranked
  pass, logs every verdict with the figures behind it, and keeps
  monitoring — alerting when price, risk flags, onchain liquidity or score
  move materially. Every figure comes from the CoinGecko API; anything
  CoinGecko doesn't report is stated, never invented — so traders can
  screen Solana's long tail without trusting a black box.
- **Role of the CoinGecko API:** CoinGecko is the agent's only data source:
  market data and price history via `/coins`, `/coins/markets` and
  `market_chart`; mint-to-coin resolution via `/coins/solana/contract`; and
  Solana onchain token and pool data via `/onchain/networks/solana`.
- **How the project uses Solana:** The agent is built for Solana SPL tokens:
  it accepts Solana mint addresses, resolves them on CoinGecko, and judges
  liquidity from Solana DEX pool reserves and onchain volume returned by
  CoinGecko's Solana onchain endpoints.
- **Status:** public GitHub repo live, live demo live in Pro mode,
  screenshots above (Mintcheck redesign, captured 15 Dec 2026). Demo
  video re-shot 15 Dec 2026; the Superteam Earn submission is being
  filed on 15 Dec 2026, ahead of the 23:59 UTC deadline.
