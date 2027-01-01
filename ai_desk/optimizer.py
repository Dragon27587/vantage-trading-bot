"""Deterministic, offline model selection for historical paper research only.

No market data fetch, broker, webhook, order API, scheduling or configuration writes.
The held-out segment must not be used to select or tune a strategy. A new
chronologically later holdout is needed for each subsequent research iteration.
"""
from __future__ import annotations

import argparse
import csv
from dataclasses import asdict, replace
import hashlib
import json
import math
from typing import Iterable, Sequence

from .backtest import Bar, Config, load_csv, run_backtest

DEFAULT_LOOKBACKS = (5, 10, 20, 40)
MAX_VARIANTS = 8
MAX_LOOKBACK = 250


def _metrics(report: dict) -> dict:
    fields = ("starting_balance", "ending_balance", "net_pnl", "return_pct",
              "max_drawdown_pct", "trade_count", "winning_trade_count",
              "win_rate_pct", "total_modeled_cost_eur", "skipped_entries")
    result = {k: report[k] for k in fields}
    for key, value in result.items():
        if key == "win_rate_pct" and value is None:
            continue
        if not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError(f"Invalid backtest metric: {key}")
    result["warnings"] = list(report.get("warnings", []))
    return result


def _gate(metrics: dict, min_trades: int, max_drawdown_pct: float) -> list[str]:
    reasons = []
    if metrics["trade_count"] < min_trades:
        reasons.append("Insufficient completed trades")
    if metrics["max_drawdown_pct"] > max_drawdown_pct:
        reasons.append("Drawdown exceeds predeclared research threshold")
    if metrics["net_pnl"] <= 0:
        reasons.append("Non-positive modeled net P&L after costs")
    return reasons


def _evaluate(bars: list[Bar], config: Config,
              min_trades: int, max_drawdown_pct: float) -> dict:
    if len(bars) <= config.lookback:
        return {"status": "insufficient", "metrics": None,
                "reasons": ["Segment too short for this lookback"]}
    metrics = _metrics(run_backtest(bars, config))
    reasons = _gate(metrics, min_trades, max_drawdown_pct)
    return {"status": "rejected" if reasons else "passed",
            "metrics": metrics, "reasons": reasons}


def _segment(bars: list[Bar]) -> dict:
    return {"rows": len(bars),
            "start": bars[0].timestamp.isoformat() if bars else None,
            "end": bars[-1].timestamp.isoformat() if bars else None}


def optimize(bars: Iterable[Bar], config: Config, *,
             lookbacks: Sequence[int] = DEFAULT_LOOKBACKS,
             min_trades: int = 3,
             max_drawdown_pct: float) -> dict:
    """Return a report only; never modify a model, config, broker or account.

    Chronological 60/20/20 split; segments start independently with fresh cash,
    no crossing trades and no shared warm-up rows. Train is an eligibility
    screen, validation ranks the eligible variants, and only the single winner
    is evaluated on the reserved final segment. Reject on a failed holdout;
    never try a runner-up on the same holdout.
    """
    variants = tuple(lookbacks)
    if not 1 <= len(variants) <= MAX_VARIANTS:
        raise ValueError(f"Supply between 1 and {MAX_VARIANTS} lookbacks")
    if any(type(n) is not int or not 2 <= n <= MAX_LOOKBACK for n in variants):
        raise ValueError(f"Lookbacks must be integers in [2, {MAX_LOOKBACK}]")
    if len(set(variants)) != len(variants):
        raise ValueError("Lookbacks must be unique")
    if type(min_trades) is not int or min_trades < 1:
        raise ValueError("min_trades must be a positive integer")
    if (not isinstance(max_drawdown_pct, (int, float))
            or not math.isfinite(max_drawdown_pct)
            or not 0 < max_drawdown_pct <= 100):
        raise ValueError("max_drawdown_pct must be in (0, 100]")
    rows = list(bars)
    if not rows:
        raise ValueError("A nonempty chronological dataset is required")
    if any(row.timestamp.tzinfo is None or row.timestamp.utcoffset() is None
           for row in rows):
        raise ValueError("Timestamps must be timezone aware")
    if any(a.timestamp >= b.timestamp for a, b in zip(rows, rows[1:])):
        raise ValueError("Timestamps must be strictly increasing")
    first = len(rows) * 3 // 5
    second = len(rows) * 4 // 5
    train, validation, holdout = rows[:first], rows[first:second], rows[second:]
    fingerprint = hashlib.sha256()
    for row in rows:
        fields = (row.timestamp.isoformat(), row.open, row.high, row.low,
                  row.close, row.eur_per_usd_open, row.eur_per_usd_close)
        fingerprint.update(json.dumps(fields, allow_nan=False).encode("utf-8") + b"\n")
    report = {
        "mode": "historical_paper_optimization",
        "instrument": "XAUUSD", "currency": "EUR",
        "live_orders_enabled": False,
        "data_sha256": fingerprint.hexdigest(),
        "segments": {"train": _segment(train), "validation": _segment(validation),
                     "holdout": _segment(holdout)},
        "fixed_simulation_inputs": {k: v for k, v in asdict(config).items() if k != "lookback"},
        "research_gates": {"min_completed_trades_per_segment": min_trades,
                           "max_drawdown_pct": max_drawdown_pct,
                           "positive_net_pnl_after_costs": True,
                           "rank": "validation net P&L desc, drawdown asc, lookback asc"},
        "attempts": [], "selected_lookback": None, "holdout": None,
        "status": "no_candidate", "paper_candidate_passed_research_gates": False,
        "warnings": [
            "Historical hypothetical results do not predict future returns.",
            "Multiple testing and regime changes can still produce overfitting.",
            "All segments start with fresh cash and independent warm-up.",
            "Costs are supplied assumptions, not verified account or execution costs.",
            "Risk sizing, stop losses, leverage, swaps and broker fills are not modeled here.",
            "Do not tune or retest after seeing this holdout; reserve new later data.",
            "A passing report is a research result only, not a financial recommendation or activation.",
        ],
    }
    eligible = []
    for lookback in sorted(variants):
        candidate = replace(config, lookback=lookback)
        train_result = _evaluate(train, candidate, min_trades, max_drawdown_pct)
        attempt = {"lookback": lookback, "train": train_result, "validation": None}
        report["attempts"].append(attempt)
        if train_result["status"] != "passed":
            attempt["status"] = "train_screen_failed"
            continue
        validation_result = _evaluate(validation, candidate, min_trades, max_drawdown_pct)
        attempt["validation"] = validation_result
        if validation_result["status"] != "passed":
            attempt["status"] = "validation_screen_failed"
            continue
        attempt["status"] = "validation_eligible"
        eligible.append(attempt)
    if not eligible:
        report["warnings"].append("No variant passed both predeclared screens; holdout not evaluated.")
        return report
    winner = min(eligible, key=lambda a: (
        -a["validation"]["metrics"]["net_pnl"],
        a["validation"]["metrics"]["max_drawdown_pct"],
        a["lookback"],
    ))
    winner["status"] = "selected_on_validation"
    report["selected_lookback"] = winner["lookback"]
    report["holdout"] = _evaluate(holdout, replace(config, lookback=winner["lookback"]),
                                  min_trades, max_drawdown_pct)
    if report["holdout"]["status"] == "passed":
        report["status"] = "passed_paper_research_gates"
        report["paper_candidate_passed_research_gates"] = True
    else:
        report["status"] = "holdout_rejected"
        report["warnings"].append("Selected variant rejected on holdout; no runner-up was tested.")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", help="Local chronological XAUUSD OHLC + EUR/USD FX CSV")
    parser.add_argument("--quantity-oz", type=float, required=True)
    parser.add_argument("--spread-usd", type=float, required=True)
    parser.add_argument("--slippage-usd", type=float, required=True)
    parser.add_argument("--commission-eur", type=float, required=True)
    parser.add_argument("--starting-balance", type=float, default=100.0)
    parser.add_argument("--lookbacks", type=int, nargs="+", default=DEFAULT_LOOKBACKS)
    parser.add_argument("--min-trades", type=int, default=3)
    parser.add_argument("--max-drawdown-pct", type=float, required=True,
                        help="Predeclared historical research gate (not a live loss limit)")
    args = parser.parse_args(argv)
    try:
        config = Config(quantity_oz=args.quantity_oz, spread_usd=args.spread_usd,
                        slippage_usd=args.slippage_usd,
                        commission_eur=args.commission_eur, lookback=args.lookbacks[0],
                        starting_balance=args.starting_balance)
        result = optimize(load_csv(args.csv), config, lookbacks=args.lookbacks,
                          min_trades=args.min_trades, max_drawdown_pct=args.max_drawdown_pct)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (ValueError, OverflowError, csv.Error, OSError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
