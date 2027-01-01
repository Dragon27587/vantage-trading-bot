"""Offline ORB research only. No broker connection, signals or live orders."""
from __future__ import annotations
import argparse
import hashlib
import json
import math
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from .backtest import load_csv, _valid_bars, _number

# Model conventions, not exchange opening hours: rolling OTC XAUUSD.
SESSIONS = (
    ("Tokyo", "Asia/Tokyo", 9, 0),
    ("London", "Europe/London", 8, 0),
    ("New York", "America/New_York", 8, 30),
)
BAR = timedelta(minutes=15)
VARIANTS = (15, 30, 60)
MIN_TRADES = 30
MIN_PF = 2.0
MAX_DRAWDOWN = 5.0

@dataclass(frozen=True)
class Config:
    quantity_oz: float = .01
    spread_usd: float = 1.0
    slippage_usd: float = .10
    commission_eur: float = .01
    starting_balance: float = 100.0

def _session_windows(bars):
    lookup = {b.timestamp: b for b in bars}
    sessions = []
    for name, zone, hour, minute in SESSIONS:
        tz = ZoneInfo(zone)
        for day in sorted({b.timestamp.astimezone(tz).date() for b in bars}):
            start = datetime(day.year, day.month, day.day, hour, minute, tzinfo=tz).astimezone(timezone.utc)
            if start >= bars[0].timestamp and start + 16 * BAR <= bars[-1].timestamp + BAR:
                sessions.append((start, name))
    return lookup, sessions

def preflight(bars, range_minutes):
    """Coverage-only upper bound; no signals, PF, or trade outcomes evaluated."""
    bars = _valid_bars(bars)
    if range_minutes not in VARIANTS:
        raise ValueError("unregistered range variant")
    if any(b.timestamp.minute % 15 or b.timestamp.second or b.timestamp.microsecond for b in bars):
        raise ValueError("expected UTC-aligned 15-minute bars")
    lookup, sessions = _session_windows(bars)
    return _coverage(lookup, sessions, range_minutes // 15)

def _coverage(lookup, sessions, n):
    coverage = {name: {"bounded_windows": 0, "eligible_windows": 0} for name, *_ in SESSIONS}
    for start, name in sessions:
        coverage[name]["bounded_windows"] += 1
        slots = [lookup.get(start + j * BAR) for j in range(n+2)]
        if any(b is None for b in slots):
            continue
        if max(b.high for b in slots[:n]) > min(b.low for b in slots[:n]):
            coverage[name]["eligible_windows"] += 1
    maximum = sum(v["eligible_windows"] for v in coverage.values())
    return {"per_session": coverage, "maximum_possible_trades": maximum,
            "aggregate_minimum_trades": MIN_TRADES,
            "minimum_possible": maximum >= MIN_TRADES}

def _validated_config(bars, config):
    c = Config(_number(config.quantity_oz, "quantity"),
               _number(config.spread_usd, "spread", False),
               _number(config.slippage_usd, "slippage", False),
               _number(config.commission_eur, "commission", False),
               _number(config.starting_balance, "starting_balance"))
    adverse = c.spread_usd / 2 + c.slippage_usd
    if not math.isfinite(adverse) or any(b.low <= adverse for b in bars):
        raise ValueError("invalid cost-adjusted price")
    return c

def simulate(bars, range_minutes, config=Config()):
    """Close-confirmed breakout, first subsequent open; fixed nominal 2R target.
    One attempt per session, 4h window. Both directions are hypothetical price
    differences, not margin-validated CFDs. Mid OHLC and FX rates assumed.
    """
    bars = _valid_bars(bars)
    if range_minutes not in VARIANTS:
        raise ValueError("unregistered range variant")
    if any(b.timestamp.minute % 15 or b.timestamp.second or b.timestamp.microsecond for b in bars):
        raise ValueError("expected UTC-aligned 15-minute bars")
    c = _validated_config(bars, config)
    adverse = c.spread_usd / 2 + c.slippage_usd
    lookup, sessions = _session_windows(bars)
    n = range_minutes // 15
    trades, incomplete, attempted = [], 0, 0
    for start, name in sorted(sessions):
        slots = [lookup.get(start + j * BAR) for j in range(16)]
        if any(b is None for b in slots[:n]):
            incomplete += 1
            continue
        hi = max(b.high for b in slots[:n])
        lo = min(b.low for b in slots[:n])
        if hi <= lo:
            continue
        for j in range(n, 15):
            b, nxt = slots[j], slots[j+1]
            if b is None or nxt is None:
                incomplete += 1
                break # no entry after unseen price move
            side = 1 if b.close > hi else -1 if b.close < lo else 0
            if not side:
                continue
            attempted += 1
            mid = nxt.open
            stop = lo if side == 1 else hi
            risk = side * (mid - stop)
            if risk <= 0 or risk > mid or side == -1 and mid - 2*risk <= adverse:
                break
            target = mid + side * 2 * risk
            if not math.isfinite(target) or stop <= adverse:
                raise ValueError("invalid derived levels")
            entry = mid + side * adverse
            exit_bar, exit_mid, reason, rate = nxt, mid, "gap", nxt.eur_per_usd_open
            gap = False
            for k in range(j+1, 16):
                q = slots[k]
                if q is None:
                    gap = True
                    continue
                exit_bar, rate = q, q.eur_per_usd_open
                if gap:
                    # Missing data: first observed opening price or worse stop;
                    # never credit the target during an unobserved interval.
                    exit_mid = min(q.open, stop) if side == 1 else max(q.open, stop)
                    reason = "gap_conservative"
                    break
                if side * (q.open - stop) <= 0:
                    exit_mid, reason = q.open, "stop_gap"
                    break
                if side * (q.open - target) >= 0:
                    exit_mid, reason = target, "target_gap_conservative"
                    break
                stop_hit = q.low <= stop if side == 1 else q.high >= stop
                target_hit = q.high >= target if side == 1 else q.low <= target
                if stop_hit:
                    exit_mid, reason = stop, "both_stop_first" if target_hit else "stop"
                    break
                if target_hit:
                    exit_mid, reason = target, "target"
                    break
                exit_mid, rate, reason = q.close, q.eur_per_usd_close, "session_end"
            if gap and reason == "session_end":
                # No later observed bar inside the window: price at stop or
                # worse final observed close; mark uncertainty explicitly.
                exit_mid = min(exit_mid, stop) if side == 1 else max(exit_mid, stop)
                reason = "missing_tail_conservative"
            exit_price = exit_mid - side * adverse
            pnl = side * (exit_price - entry) * c.quantity_oz * rate - 2*c.commission_eur
            nominal_risk_eur = risk * c.quantity_oz * nxt.eur_per_usd_open
            gross = side * (exit_mid - mid) * c.quantity_oz * rate
            modeled_cost = 2 * adverse * c.quantity_oz * rate + 2*c.commission_eur
            vals = (pnl, gross, modeled_cost, nominal_risk_eur, pnl/nominal_risk_eur)
            if not all(map(math.isfinite, vals)):
                raise ValueError("nonfinite result")
            trades.append({
                "session": name, "signal": b.timestamp.isoformat(),
                "entry": nxt.timestamp.isoformat(), "exit": exit_bar.timestamp.isoformat(),
                "direction": "long" if side == 1 else "short",
                "exit_reason": reason, "pnl_eur": pnl,
                "before_cost_pnl_eur": gross, "modeled_cost_eur": modeled_cost,
                "nominal_rrr": 2.0, "net_r": pnl/nominal_risk_eur,
            })
            break # first attempt only
    # Session conventions cannot overlap; close-to-close drawdown only.
    trades.sort(key=lambda t: t["exit"])
    profit = math.fsum(t["pnl_eur"] for t in trades if t["pnl_eur"] > 0)
    loss = -math.fsum(t["pnl_eur"] for t in trades if t["pnl_eur"] < 0)
    cash = peak = c.starting_balance
    dd = 0.0
    for t in trades:
        cash += t["pnl_eur"]
        peak = max(peak, cash)
        dd = max(dd, (peak-cash)/peak*100)
    pf = profit/loss if loss > 0 else None
    per_session = {}
    for name, *_ in SESSIONS:
        subset = [t for t in trades if t["session"] == name]
        gains = math.fsum(t["pnl_eur"] for t in subset if t["pnl_eur"] > 0)
        losses = -math.fsum(t["pnl_eur"] for t in subset if t["pnl_eur"] < 0)
        per_session[name] = {"trade_count": len(subset), "net_pnl": gains-losses,
                             "before_cost_pnl_eur": math.fsum(t["before_cost_pnl_eur"] for t in subset),
                             "modeled_cost_eur": math.fsum(t["modeled_cost_eur"] for t in subset),
                             "profit_factor": gains/losses if losses > 0 else None}
    return {"preflight": _coverage(lookup, sessions, n), "per_session": per_session, "range_minutes": range_minutes, "config": asdict(c), "trade_count": len(trades),
            # Legacy fields sum NET winning/losing trades, not before-cost P&L.
            "gross_profit_eur": profit, "gross_loss_eur": loss, "profit_factor": pf,
            "net_winning_pnl_eur": profit, "net_losing_pnl_abs_eur": loss,
            "before_cost_pnl_eur": math.fsum(t["before_cost_pnl_eur"] for t in trades),
            "modeled_cost_eur": math.fsum(t["modeled_cost_eur"] for t in trades),
            "net_pnl": profit-loss, "ending_balance": cash, "closed_trade_drawdown_pct": dd,
            "mean_net_r": math.fsum(t["net_r"] for t in trades)/len(trades) if trades else None,
            "incomplete_sessions": incomplete, "attempted_sessions": attempted, "trades": trades}

def passes(report):
    return (report["trade_count"] >= MIN_TRADES and report["net_pnl"] > 0
            and report["profit_factor"] is not None and report["profit_factor"] >= MIN_PF
            and report["closed_trade_drawdown_pct"] <= MAX_DRAWDOWN)

def develop(bars, config=Config(), *, coverage_first=False):
    """Chronological 60/40 development split; never evaluates an external holdout.
    Caller must provide development dates only. Model choice by validation PF.
    Opt-in coverage_first skips all scoring for variants that cannot reach the
    aggregate minimum in either fold; it does not change the actual gates.
    """
    bars = _valid_bars(bars)
    boundary = int(len(bars) * .60)
    if not 0 < boundary < len(bars):
        raise ValueError("insufficient development bars")
    if coverage_first:
        _validated_config(bars, config)
    def short(report):
        return {k:v for k,v in report.items() if k != "trades"}
    candidates = []
    for minutes in VARIANTS:
        if coverage_first:
            coverage = {"train": preflight(bars[:boundary], minutes),
                        "validation": preflight(bars[boundary:], minutes)}
            insufficient = [fold for fold, counts in coverage.items()
                            if not counts["minimum_possible"]]
            if insufficient:
                candidates.append({"range_minutes": minutes,
                                   "status": "not_scored",
                                   "reason": "insufficient_possible_trades",
                                   "insufficient_folds": insufficient,
                                   "train": {"preflight": coverage["train"]},
                                   "validation": {"preflight": coverage["validation"]},
                                   "passed": False})
                continue
        train = simulate(bars[:boundary], minutes, config)
        validation = simulate(bars[boundary:], minutes, config)
        candidates.append({"range_minutes": minutes, "train": short(train),
                           "validation": short(validation), "passed": passes(train) and passes(validation)})
    eligible = [r for r in candidates if r["passed"]]
    selected = max(eligible, key=lambda a: (a["validation"]["profit_factor"], -a["range_minutes"])) if eligible else None
    return {"mode": "historical_paper_orb_development", "nominal_rrr": 2.0,
            "development_bars": len(bars), "train_end": bars[boundary-1].timestamp.isoformat(),
            "validation_start": bars[boundary].timestamp.isoformat(), "candidates": candidates,
            "selected_minutes": selected["range_minutes"] if selected else None,
            "holdout_evaluated": False,
            "warnings": ["No live orders or signals; hypothetical historical research only.",
                         "Costs and contract model not broker verified; no actual margin, leverage or position sizing.",
                         "Drawdown on closed trades may miss worse intrabar moves.",
                         "Nominal reward/risk is 2, realized net R varies through costs, gaps and timed exit.",
                         "FX open proxy for intrabar exit; P&L converts price difference at exit FX.",
                         "Missing bars are not filled; conservative proxy for gaps is not a bound on real loss.",
                         "Development sample must exclude any reserved holdout.",
                         "Preflight counts possible sessions, not actual trades; 30-trade gate is aggregate.",
                         "Before-cost P&L uses the same simulated trade path and exit FX; not a separate zero-cost simulation."]}

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("csv", type=Path, help="development-only aligned 15m midquote data")
    p.add_argument("--quantity-oz", type=float, required=True)
    p.add_argument("--spread-usd", type=float, required=True)
    p.add_argument("--slippage-usd", type=float, required=True)
    p.add_argument("--commission-eur", type=float, required=True)
    p.add_argument("--coverage-first", action="store_true",
                   help="skip scoring variants that cannot meet the minimum trade count in both development folds")
    a = p.parse_args(argv)
    report = develop(load_csv(a.csv), Config(a.quantity_oz, a.spread_usd,a.slippage_usd,a.commission_eur),
                     coverage_first=a.coverage_first)
    report["input_sha256"] = hashlib.sha256(a.csv.read_bytes()).hexdigest()
    print(json.dumps(report, allow_nan=False,indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
