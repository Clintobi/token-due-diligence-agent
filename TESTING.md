# Testing — live runs against the real CoinGecko API

The first round (Tests 1–5) ran on **3 Dec 2026, ~20:21–20:25 UTC** with
**no API key** (public API mode). The upgrade round (Tests 1K–17) ran the
same evening, **~21:03–21:10 UTC**, with the **CoinGecko Analyst key**
(Pro API mode), from the project venv (`.venv`, Flask 3.1.3,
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

---

# Upgrade round — Analyst key + agent features (3 Dec 2026, ~21:03–21:10 UTC)

The Analyst key from the hackathon email was loaded from a local `.env`
(git-ignored, verified with `git check-ignore`); the client switched to
`pro (API key)` mode and `GET /ping` answered normally.

## Endpoint correction found with the key

The old client called `.../tokens/{address}/top_pools`. With a valid key
that path returns **404** (it returned 401 keyless, which masked the real
problem). CoinGecko's current docs list the endpoint as
`.../tokens/{token_address}/pools` — "Top pools by token contract address";
`top_pools` exists only as an `include` parameter on the token endpoint.
The client now calls the documented `/pools` path, which returns 200 with
the key. All pool figures below come from it.

## Tests 1K–3K — single-token reports re-run with the key

Commands: `.venv/bin/python -m app.cli solana | So1111...1112 | BONK`,
all exit 0. Outputs: `test-output/test1-solana-key.txt`,
`test2-wsol-mint-key.txt`, `test3-bonk-key.txt`.

- **SOL** — $68.28, market cap $40,482,803,154 (rank 7), 24h volume
  $8,828,343,066, **score 76/100 (strong)**. Onchain fields still "not
  reported" for the native coin (no mint in its platform list — expected).
- **Wrapped SOL mint** — $68.26, onchain reserves **$16,084,394,827.90**,
  onchain 24h volume **$2,799,182,346.78**, onchain FDV $946,002,991.66,
  top pools now returned (deepest listed: XMR/SOL pool, reserves
  $2,210,293,883.15 — pools where SOL is the quote token, as returned by
  the endpoint). **Score 73/100.**
- **BONK** — $0.00000205, market cap $180,004,279 (rank 161). **The
  onchain path that 401'd keyless now works in full:** reserves
  **$1,366,011.94**, onchain 24h volume **$1,085,319.72**, onchain FDV
  $180,670,269.93, top pools Bonk/SOL ($204,283.45 reserves, $329,955.27
  24h volume), Bonk/USDC ($191,674.10 / $509,166.93), Bonk/SOL
  ($89,278.33 / $1,182.91). No data-gap notes. **Score 57/100.**

## Test 6 — watchlist screener

Command: `.venv/bin/python -m app.cli scan` → exit 0, scan **#1** saved to
the decision log. Output: `test-output/test6-screener-scan.txt`.

Ranked result (live figures): **SOL 76** ($68.24, mcap $40,491,589,274,
30d −27.0%), **JUP 65** ($0.22817, mcap $757,799,991, 30d −8.3%),
**WIF 59** ($0.13455, mcap $134,534,062, 30d −22.2%), **BONK 57**
($0.00000205, mcap $180,165,074, 30d −27.6%), **JTO 48** ($0.210963,
mcap $116,284,517, 30d −39.6%, high flag: strong downtrend).

## Tests 7–8 — monitor one-shot check

- Test 7 (`app.cli check`, default thresholds, scan #2 vs #1, run in the
  same minute): "No material changes detected" — correct: CoinGecko served
  byte-identical cached figures for both scans (verified in the DB).
  Output: `test-output/test7-monitor-check.txt`.
- Test 8 (`app.cli check --price-threshold 0.05 --score-threshold 2`,
  scan #5 vs #3, after the cache rolled): **5 real price_move alerts
  fired and were stored in the log** — SOL −0.26% ($68.24 → $68.06),
  JUP −0.37% ($0.22817 → $0.227319), WIF −0.59% ($0.13455 → $0.13376),
  BONK −0.98% ($2.05e-06 → $2.03e-06), JTO −0.79% ($0.210963 → $0.209297).
  The diff correctly skipped scan #4 (a single-token `report` scan from
  the web UI test) and compared against the previous watchlist scan.
  Output: `test-output/test8-monitor-check-alerts.txt`.

## Test 9 — monitor diff unit test (synthetic fixtures)

`test-output/test9-monitor-diff-unit.txt`: fixture entries (clearly not
market data) exercise the diff logic directly — price −7%, reserves −30%,
score −15 and a new high flag produce exactly the four expected alert
kinds (`price_move`, `liquidity_drop`, `score_drop`, `new_risk_flag`);
identical scans produce zero alerts. PASS.

## Test 17 — monitor loop mode

Command: `.venv/bin/python -m app.cli monitor --interval 60 --iterations 1`
→ exit 0; ran one check (scan #6 vs #5, no changes in the same cache
window) and exited. Output: `test-output/test17-monitor-loop.txt`.

## Test 16 — decision log history

Command: `.venv/bin/python -m app.cli history` lists entries across scans
with timestamps, prices, scores and verdicts, and — after Test 8 — the 5
stored price_move alerts. Output: `test-output/test16-history.txt`.

## Tests 10–15 — web UI (with key)

Flask dev server, all routes HTTP 200:

- `GET /health` → `{"api_mode": "pro (API key)", "status": "ok"}`
- `GET /` → 200 (lookup form). Output: `test-output/test10-web-home.html`
- `POST /` with `token=BONK` → 200; the styled report leads with the
  **score badge (57)**, shows 3 risk flags and the Bonk/SOL + Bonk/USDC
  pool table. Output: `test-output/test11-web-report-bonk.html`
- `GET /screener` → 200; ranked table from the latest watchlist scan, a
  "Recent monitor alerts" section (after Test 8) and the decision-log
  entries. Output: `test-output/test12-web-screener.html`
- `GET /api/report?token=solana` → 200, SOL $68.06, score 76.
  Output: `test-output/test13-web-api-solana-key.json`
- `GET /api/screener` → 200, latest watchlist scan with 5 entries.
  Output: `test-output/test14-web-api-screener.json`
- `GET /api/history` → 200, decision-log entries + alerts as JSON.
  Output: `test-output/test15-web-api-history.json`

## Test 18 — Gradio front-end for the Hugging Face Space (public API, no key)

`gradio_app.py` wraps the same `app/` modules for a free HF Gradio Space
(Hugging Face now charges for Docker Spaces). Tested with **gradio 5.50.0**
(installed into the project `.venv` from `requirements-space.txt`,
Python 3.12). The local `.env` key was deliberately NOT used: the test
client was built as `CoinGeckoClient(api_key="")`, which forces public
mode, and the headless server was launched with `COINGECKO_API_KEY=""`.

- Function layer, `run_report("bonk", public client)` → 8,624 chars of
  rendered HTML (reusing `app.render_html.render_report_html`): **BONK
  $0.00000208, score 52/100, grade "mixed"**, market cap $182,811,048
  (rank 161), 24h volume $35,116,831, computed daily volatility 4.66%.
  Onchain pool detail degraded exactly as designed — the report itself
  notes it requires an API key (HTTP 401 in public mode).
  Outputs: `test-output/test18-gradio-report-bonk.txt` (summary) and
  `test-output/test18-gradio-report-bonk.html` (full render).
- Error path, `run_report("zzz-no-such-token-qqq", ...)` → no exception;
  the UI message is "Could not complete that lookup. No coin found on
  CoinGecko for 'zzz-no-such-token-qqq'."
  Output: `test-output/test18-gradio-error.txt`.
- Headless launch: `python gradio_app.py` on port 7861 →
  `GET /` **HTTP 200**, 14,982 bytes, page carries the app title.
  Output: `test-output/test18-gradio-page.txt`.
- Local quirk (not a Space issue): this sandbox's `no_proxy` env contains
  bracketed IPv6 entries that crash httpx at gradio import; tests ran with
  `no_proxy="localhost,127.0.0.1"`. HF Spaces have no such env.

## Design note — "latest scan" semantics

Single-token reports from the web UI/CLI are logged with kind `report`;
the screener page and the monitor diff only consider watchlist scans
(kinds `scan` / `check` / `monitor`). Caught in testing when a 1-token
report scan briefly became the screener's "latest scan"; fixed in
`store.latest_scan(kinds=...)` and verified by Tests 8 and 12 above.
