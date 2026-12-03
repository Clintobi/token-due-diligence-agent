# Testing — live runs against the real CoinGecko public API

All tests run on **3 Dec 2026, ~20:21–20:25 UTC**, with **no API key**
(public API mode), from the project venv (`.venv`, Flask 3.1.3,
requests 2.34.2). Full raw outputs are in `test-output/`.

## Test 1 — CLI, coin id input: `solana`

Command: `.venv/bin/python -m app.cli solana` → exit 0.
Output: `test-output/test1-solana.txt`

Highlights from the real output:

- Solana (SOL), price **$67.96**, market cap **$40,327,571,880** (rank 7),
  24h volume **$8,348,537,116**, 24h change **−6.39%**.
- 30-day trend (computed from `market_chart`): $93.19 → $67.83 (**−27.21%**),
  daily volatility **3.27%**.
- Risk flags: LOW (healthy volume at 20.70% of market cap), LOW (moderate
  volatility), INFO (no Solana mint associated with the native coin on
  CoinGecko — expected; onchain fields honestly reported as missing).
- Verdict: screens as an established, liquid token.

## Test 2 — CLI, Solana mint address input: wrapped SOL

Command: `.venv/bin/python -m app.cli So11111111111111111111111111111111111111112` → exit 0.
Output: `test-output/test2-wsol-mint.txt`

Highlights:

- Resolved the mint to Wrapped SOL (WSOL, CoinGecko id `wrapped-solana`)
  via the onchain endpoint's `coingecko_coin_id`.
- Price **$67.87**, market cap **$941,135,247**, 24h volume **$630,253,763**.
- **Onchain (Solana) data populated from the public API:** total pool
  reserves **$16,085,834,018.27**, onchain 24h volume **$2,760,044,292.54**,
  onchain FDV **$946,990,225.51**.
- Note recorded in the report: top-pool detail requires an API key
  (HTTP 401 in public mode).

## Test 3 — CLI, ticker input: `BONK`

Command: `.venv/bin/python -m app.cli BONK` → exit 0.
Output: `test-output/test3-bonk.txt`

Highlights:

- Bonk (BONK), Solana mint `DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263`
  (from the coin's platform list), price **$0.00000203**, market cap
  **$178,979,827** (rank 161), 24h volume **$33,557,623**.
- 30-day trend: **−28.12%**, daily volatility **4.70%**.
- Risk flags: MEDIUM elevated volatility (4.7%), MEDIUM price 96.5% below
  ATH; verdict "speculative but not alarming".
- **Limitation hit:** BONK's onchain token endpoint returned **HTTP 401**
  without a key (unlike wrapped SOL, which returned data). The report lists
  this as an explicit data-gap note instead of inventing liquidity figures.

## Test 4 — Web JSON API

Flask app started with `.venv/bin/python -m app.web`, then:

- `GET /health` → `{"api_mode": "public (no API key, reduced rate)", "status": "ok"}`
- `GET /api/report?token=solana` → HTTP 200, JSON report with price
  **$67.66** at fetch time and the full verdict. Raw JSON:
  `test-output/test4-web-api-solana.json`

## Test 5 — Web form

- `GET /` → HTTP 200, form page renders.
- `POST /` with `token=BONK` → HTTP 200, full rendered report in the page
  ("TOKEN DUE-DILIGENCE REPORT -- Bonk (BONK)"). Saved page:
  `test-output/test5-web-form-bonk.html`

## Bug found and fixed during testing

The first form POST returned HTTP 500: the HTML template was passed through
Python's `str.format()`, which collided with the CSS braces in the page.
Fixed by switching to placeholder replacement; Test 5 verifies the fix.

## API limitations observed (public, no-key mode)

1. `GET /onchain/networks/solana/tokens/{address}/top_pools` → **401**
   ("Requests without API key are not allowed for this endpoint").
2. `GET /onchain/networks/solana/tokens/{address}` → **200 for wrapped SOL,
   401 for BONK** — inconsistent without a key; the agent degrades
   gracefully and notes the gap either way.
3. Occasional **429** rate-limit responses; the client backs off
   (10s, then 20s) and retries, which is why some runs take ~20s.
4. Native SOL (`solana`) has **no Solana mint in its platform list**, so
   onchain fields are reported as not reported — correct behaviour, not a
   failure; the wrapped-SOL mint exercises the full onchain path.
