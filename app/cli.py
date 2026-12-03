"""CLI entry point.

Modes:
    python -m app.cli <token> [--days 30] [--json]      single-token report
    python -m app.cli report <token> [--days 30] [--json]
    python -m app.cli scan [--watchlist FILE] [--json]  screen the watchlist,
                                                        rank it, log the scan
    python -m app.cli check [--price-threshold 5]       one-shot monitor check:
                      [--liquidity-drop 20]               scan + diff vs previous
                      [--score-threshold 10]              scan, print alerts
    python -m app.cli monitor [--interval 300]          monitor loop
                              [--iterations N]
    python -m app.cli history [--limit 20]              recent decision-log
                                                        entries and alerts

<token> is a Solana mint address, a ticker (BONK) or a CoinGecko coin id
(solana). Every scan/check is written to the decision log (data/agent.db).
"""

from __future__ import annotations

import argparse
import json
import sys

from . import store
from .agent import DueDiligenceAgent
from .client import ApiError
from .monitor import check_once, render_alerts_text, run_loop
from .render import render_text
from .screener import Screener, render_screener_text
from .watchlist import load_watchlist

COMMANDS = {"report", "scan", "check", "monitor", "history"}


def _cmd_report(args) -> int:
    agent = DueDiligenceAgent()
    try:
        report = agent.build_report(args.token, chart_days=args.days)
    except (ApiError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    if args.log:
        scan_id = store.save_scan([store.entry_from_report(report)], kind="report",
                                  api_mode=report["api_mode"])
        print(f"(logged as scan #{scan_id} in the decision log)", file=sys.stderr)
    if args.json:
        print(json.dumps(report, indent=2, default=str))
    else:
        print(render_text(report))
    return 0


def _cmd_scan(args) -> int:
    try:
        tokens = load_watchlist(args.watchlist)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    scan = Screener().scan(tokens, kind="scan")
    if args.json:
        out = {k: v for k, v in scan.items() if k != "reports"}
        print(json.dumps(out, indent=2, default=str))
    else:
        print(render_screener_text(scan))
    return 0 if not scan["errors"] else 2


def _thresholds(args) -> dict:
    return {
        "price_threshold_pct": args.price_threshold,
        "liquidity_drop_pct": args.liquidity_drop,
        "score_threshold": args.score_threshold,
    }


def _cmd_check(args) -> int:
    try:
        tokens = load_watchlist(args.watchlist)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    result = check_once(tokens, _thresholds(args))
    print(render_screener_text(result["scan"]))
    print()
    print(render_alerts_text(result))
    return 0


def _cmd_monitor(args) -> int:
    try:
        tokens = load_watchlist(args.watchlist)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    def _print(result):
        print(render_alerts_text(result), flush=True)

    print(f"Monitoring {len(tokens)} tokens every {args.interval}s "
          f"({'forever' if args.iterations is None else str(args.iterations) + ' iterations'}). Ctrl-C to stop.")
    try:
        run_loop(tokens, _thresholds(args), interval_seconds=args.interval,
                 iterations=args.iterations, on_result=_print)
    except KeyboardInterrupt:
        print("\nMonitor stopped.")
    return 0


def _cmd_history(args) -> int:
    entries = store.recent_entries(limit=args.limit)
    if not entries:
        print("Decision log is empty. Run a scan first: python -m app.cli scan")
        return 0
    print(f"Most recent {len(entries)} decision-log entries (newest first):")
    for e in entries:
        score = "n/r" if e.get("score") is None else str(e["score"])
        price = e.get("price_usd")
        price_txt = "n/r" if price is None else f"${price:,.6g}"
        print(f"  [{e['scan_ts_utc']}] scan #{e['scan_id']} ({e['scan_kind']}) "
              f"{e.get('symbol') or e.get('query')}: {price_txt}, score {score} -- {e.get('verdict')}")
    alerts = store.recent_alerts(limit=args.limit)
    if alerts:
        print(f"\nMost recent {len(alerts)} alerts:")
        for a in alerts:
            print(f"  [{a['ts_utc']}] [{a['kind']}] {a['message']}")
    return 0


def _add_threshold_args(parser):
    parser.add_argument("--price-threshold", type=float, default=5.0,
                        help="Alert when price moves at least this %% between scans (default 5)")
    parser.add_argument("--liquidity-drop", type=float, default=20.0,
                        help="Alert when onchain reserves fall at least this %% (default 20)")
    parser.add_argument("--score-threshold", type=int, default=10,
                        help="Alert when the score moves at least this many points (default 10)")


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    # Backwards compatibility: a bare token (no subcommand) is a report.
    if argv and argv[0] not in COMMANDS and not argv[0].startswith("-"):
        argv = ["report"] + argv

    parser = argparse.ArgumentParser(
        prog="app.cli",
        description="Solana token due-diligence agent (CoinGecko data)")
    sub = parser.add_subparsers(dest="command")

    p_report = sub.add_parser("report", help="Single-token due-diligence report")
    p_report.add_argument("token", help="Solana mint address, ticker (BONK) or coin id (solana)")
    p_report.add_argument("--days", type=int, default=30, help="Price-history window in days (default 30)")
    p_report.add_argument("--json", action="store_true", help="Print the raw report as JSON")
    p_report.add_argument("--no-log", dest="log", action="store_false",
                          help="Do not write this report to the decision log")
    p_report.set_defaults(func=_cmd_report, log=True)

    p_scan = sub.add_parser("scan", help="Screen the whole watchlist and rank it")
    p_scan.add_argument("--watchlist", default=None, help="Watchlist JSON file (default: watchlist.json)")
    p_scan.add_argument("--json", action="store_true", help="Print the scan as JSON")
    p_scan.set_defaults(func=_cmd_scan)

    p_check = sub.add_parser("check", help="One-shot monitor check: scan + diff vs previous scan")
    p_check.add_argument("--watchlist", default=None, help="Watchlist JSON file (default: watchlist.json)")
    _add_threshold_args(p_check)
    p_check.set_defaults(func=_cmd_check)

    p_monitor = sub.add_parser("monitor", help="Monitor loop: repeat checks on an interval")
    p_monitor.add_argument("--watchlist", default=None, help="Watchlist JSON file (default: watchlist.json)")
    p_monitor.add_argument("--interval", type=int, default=300, help="Seconds between checks (default 300)")
    p_monitor.add_argument("--iterations", type=int, default=None, help="Stop after N checks (default: run forever)")
    _add_threshold_args(p_monitor)
    p_monitor.set_defaults(func=_cmd_monitor)

    p_history = sub.add_parser("history", help="Show recent decision-log entries and alerts")
    p_history.add_argument("--limit", type=int, default=20)
    p_history.set_defaults(func=_cmd_history)

    args = parser.parse_args(argv)
    if not hasattr(args, "func"):
        parser.print_help()
        return 1
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
