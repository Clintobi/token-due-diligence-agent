"""CLI entry point.

Usage:
    python -m app.cli <solana-mint-address | ticker | coin-id> [--days 30] [--json]
"""

from __future__ import annotations

import argparse
import json
import sys

from .agent import DueDiligenceAgent
from .client import ApiError
from .render import render_text


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Solana token due-diligence agent (CoinGecko data)")
    parser.add_argument("token", help="Solana mint address, ticker (e.g. BONK) or CoinGecko coin id (e.g. solana)")
    parser.add_argument("--days", type=int, default=30, help="Price-history window in days (default 30)")
    parser.add_argument("--json", action="store_true", help="Print the raw report as JSON")
    args = parser.parse_args(argv)

    agent = DueDiligenceAgent()
    try:
        report = agent.build_report(args.token, chart_days=args.days)
    except (ApiError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(report, indent=2, default=str))
    else:
        print(render_text(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
