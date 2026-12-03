---
title: Token Due-Diligence Agent
emoji: 🛡️
colorFrom: green
colorTo: blue
sdk: gradio
sdk_version: 5.50.0
app_file: gradio_app.py
pinned: false
---

# Token Due-Diligence Agent — Solana

An AI agent that researches Solana tokens live on the CoinGecko API: paste a
ticker, a CoinGecko coin id or a Solana mint address and it returns a
due-diligence report with a transparent 0–100 score, risk flags and a
plain-language verdict. A second tab screens a whole watchlist in one run,
ranks the tokens, and keeps an auditable decision log of every verdict.

Every number comes from a CoinGecko API response, or is a statistic computed
from API-returned price history (labelled *computed*); missing fields are
stated, never invented.

This Space runs on CoinGecko's **public API (no key)**, so some onchain
fields — pool-level liquidity in particular — may be limited.

Built for the CoinGecko "Long Tail" hackathon (Superteam Earn, AI Agents
track).

Full source, README and test evidence:
https://github.com/Clintobi/token-due-diligence-agent

Data: CoinGecko API.
