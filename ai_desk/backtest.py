"""Offline, cash-funded XAUUSD historical research. Never talks to a broker."""
from __future__ import annotations

import argparse
import csv
import json
import math
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from statistics import fmean
from typing import Iterable, TextIO

HEADER = ["timestamp", "open", "high", "low", "close",
          "eur_per_usd_open", "eur_per_usd_close"]


@dataclass(frozen=True)
class Bar:
    timestamp: datetime  # bar open; completed close only used for next bar's decision
    open: float
    high: float
    low: float
    close: float
    eur_per_usd_open: float
    eur_per_usd_close: float


@dataclass(frozen=True)
class Config:
    quantity_oz: float
    spread_usd: float  # full bid-ask spread per ounce
    slippage_usd: float  # adverse slippage per ounce per fill
    commission_eur: float  # flat per fill
    lookback: int
    starting_balance: float = 100.0


def _number(value: object, name: str, positive: bool = True) -> float:
    try:
        if isinstance(value, bool):
            raise ValueError()
        parsed = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{name} must be a finite number") from exc
    if not math.isfinite(parsed) or (parsed <= 0 if positive else parsed < 0):
        qualifier = "positive" if positive else "nonnegative"
        raise ValueError(f"{name} must be finite and {qualifier}")
    return parsed


def _timestamp(value: str) -> datetime:
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if stamp.tzinfo is None or stamp.utcoffset() is None:
            raise ValueError()
        return stamp.astimezone(timezone.utc)
    except (AttributeError, ValueError, OverflowError) as exc:
        raise ValueError("timestamp must be ISO-8601 with UTC/offset") from exc


def _valid_bars(bars: Iterable[Bar]) -> list[Bar]:
    result = []
    previous = None
    for bar in bars:
        if not isinstance(bar, Bar):
            raise ValueError("expected Bar objects")
        stamp = _timestamp(bar.timestamp.isoformat())
        if previous is not None and stamp <= previous:
            raise ValueError("timestamps must be strictly increasing and unique")
        try:
            values = [_number(getattr(bar, field), field) for field in HEADER[1:]]
        except ValueError as exc:
            raise ValueError(f"{stamp.isoformat()}: {exc}") from exc
        op, hi, lo, cl, fx_open, fx_close = values
        if not lo <= min(op, cl) <= max(op, cl) <= hi:
            raise ValueError(f"{stamp.isoformat()}: inconsistent OHLC")
        result.append(Bar(stamp, op, hi, lo, cl, fx_open, fx_close))
        previous = stamp
    if not result:
        raise ValueError("no bars")
    return result


def read_csv(source: TextIO) -> list[Bar]:
    """Strictly validate the local, user-supplied CSV; no sorting or repair."""
    rows = csv.reader(source, strict=True)
    if next(rows, []) != HEADER:
        raise ValueError("CSV header must be " + ",".join(HEADER))
    bars = []
    for lineno, row in enumerate(rows, start=2):
        if len(row) != len(HEADER):
            raise ValueError(f"line {lineno}: expected {len(HEADER)} columns")
        try:
            bars.append(Bar(_timestamp(row[0]), *[
                _number(value, name) for name, value in zip(HEADER[1:], row[1:])
            ]))
        except ValueError as exc:
            raise ValueError(f"line {lineno}: {exc}") from exc
    return _valid_bars(bars)


def load_csv(path: str | Path) -> list[Bar]:
    with open(path, newline="", encoding="utf-8-sig") as source:
        return read_csv(source)


def _configuration(config: Config) -> Config:
    if isinstance(config.lookback, bool) or not isinstance(config.lookback, int) or config.lookback < 2:
        raise ValueError("lookback must be an integer >= 2")
    return Config(
        quantity_oz=_number(config.quantity_oz, "quantity_oz"),
        spread_usd=_number(config.spread_usd, "spread_usd", False),
        slippage_usd=_number(config.slippage_usd, "slippage_usd", False),
        commission_eur=_number(config.commission_eur, "commission_eur", False),
        lookback=config.lookback,
        starting_balance=_number(config.starting_balance, "starting_balance"),
    )


def run_backtest(bars: Iterable[Bar], config: Config) -> dict:
    """Long/flat SMA baseline, next-open hypothetical fills, no leverage.

    Prices must be midquotes in USD/oz. FX is EUR per USD, contemporaneous
    with each open/close. The cash-funded research model is not a CFD model.
    No stop-loss, take-profit or intrabar fill is assumed.
    """
    bars = _valid_bars(bars)
    c = _configuration(config)
    if len(bars) <= c.lookback:
        raise ValueError("need more bars than lookback for a next-open decision")
    adverse = c.spread_usd / 2 + c.slippage_usd
    if not math.isfinite(adverse) or any(b.low <= adverse for b in bars):
        raise ValueError("spread/slippage would imply nonpositive execution prices")

    cash, quantity = c.starting_balance, c.quantity_oz
    entry = None
    trades = []
    equity_curve = []
    skipped_entries = 0
    peak = c.starting_balance
    drawdown = 0.0
    total_cost = 0.0

    def fill_cost(rate: float) -> float:
        return adverse * quantity * rate + c.commission_eur

    def mark(bar: Bar, phase: str, mid: float, rate: float) -> None:
        nonlocal peak, drawdown
        # Mark immediately realizable hypothetical equity, net of exit costs.
        value = cash if entry is None else cash + ((mid - adverse) * quantity * rate - c.commission_eur)
        if not math.isfinite(value):
            raise ValueError("nonfinite equity from data or config")
        peak = max(peak, value)
        drawdown = max(drawdown, (peak - value) / peak)
        equity_curve.append({
            "timestamp": bar.timestamp.isoformat(),
            "phase": phase,
            "equity": value,
        })

    def exit_position(bar: Bar, phase: str, mid: float, rate: float) -> None:
        nonlocal entry, cash, total_cost
        price = mid - adverse
        proceeds = price * quantity * rate - c.commission_eur
        cost = fill_cost(rate)
        cash += proceeds
        total_cost += cost
        trades.append({
            "entry_timestamp": entry["timestamp"], "exit_timestamp": bar.timestamp.isoformat(),
            "exit_phase": phase, "quantity_oz": quantity,
            "entry_price_usd": entry["price"], "exit_price_usd": price,
            "pnl_eur": proceeds - entry["outlay"],
            "modeled_cost_eur": entry["cost"] + cost,
        })
        entry = None

    for i, bar in enumerate(bars):
        # The signal sees only completed bars strictly before this open.
        if i >= c.lookback:
            trailing = bars[i - c.lookback:i]
            desired_position = trailing[-1].close > fmean([p.close for p in trailing])
            if not desired_position and entry is not None:
                exit_position(bar, "open", bar.open, bar.eur_per_usd_open)
            elif desired_position and entry is None:
                price = bar.open + adverse
                cost = fill_cost(bar.eur_per_usd_open)
                outlay = price * quantity * bar.eur_per_usd_open + c.commission_eur
                # Reserve the exit commission to avoid assuming borrowed cash.
                if not math.isfinite(outlay) or not math.isfinite(cost):
                    raise ValueError("nonfinite fill cost from data or config")
                if outlay + c.commission_eur > cash:
                    skipped_entries += 1
                else:
                    cash -= outlay
                    total_cost += cost
                    entry = {"timestamp": bar.timestamp.isoformat(),
                             "price": price, "outlay": outlay, "cost": cost}
        mark(bar, "open", bar.open, bar.eur_per_usd_open)
        # Liquidate at the preselected end of sample, not based on its close.
        if i == len(bars) - 1 and entry is not None:
            exit_position(bar, "close", bar.close, bar.eur_per_usd_close)
        mark(bar, "close", bar.close, bar.eur_per_usd_close)

    pnl = cash - c.starting_balance
    winners = sum(t["pnl_eur"] > 0 for t in trades)
    return {
        "mode": "historical_paper", "instrument": "XAUUSD", "currency": "EUR",
        "starting_balance": c.starting_balance, "ending_balance": cash,
        "net_pnl": pnl, "return_pct": pnl / c.starting_balance * 100,
        "max_drawdown_pct": drawdown * 100, "trade_count": len(trades),
        "winning_trade_count": winners,
        "win_rate_pct": winners / len(trades) * 100 if trades else None,
        "total_modeled_cost_eur": total_cost, "skipped_entries": skipped_entries,
        "equity_curve": equity_curve, "trades": trades, "config": asdict(c),
        "warnings": [
            "Hypothetical historical research only; not a forecast or investment recommendation.",
            "Cash-funded long/flat model, not Vantage/MT5 CFD execution or margin.",
            "Prices assumed midquotes; spread/slippage/commission are user-supplied scenarios.",
            "Open/close drawdown may miss worse intrabar moves. No stop, swaps or financing modeled.",
            "Data completeness, timestamp alignment and costs are not independently verified.",
            "No live orders or broker connection.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--quantity-oz", type=float, required=True)
    parser.add_argument("--spread-usd", type=float, required=True)
    parser.add_argument("--slippage-usd", type=float, required=True)
    parser.add_argument("--commission-eur", type=float, required=True)
    parser.add_argument("--lookback", type=int, required=True)
    parser.add_argument("--starting-balance", type=float, default=100.0)
    args = parser.parse_args(argv)
    try:
        report = run_backtest(load_csv(args.csv), Config(
            args.quantity_oz, args.spread_usd, args.slippage_usd,
            args.commission_eur, args.lookback, args.starting_balance,
        ))
        print(json.dumps(report, indent=2, allow_nan=False))
    except (ValueError, OverflowError, csv.Error, OSError) as exc:
        parser.exit(2, f"Backtest input error: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
