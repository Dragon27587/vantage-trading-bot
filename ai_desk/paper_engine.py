"""Deterministic, local paper-trading engine for the AI desk prototype.

No broker SDK, network access, or live-order capability is present in this module.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from threading import RLock
from typing import Any
import uuid

STARTING_BALANCE = 1000.0
MAX_RISK_FRACTION = 0.05

@dataclass
class Decision:
    id: str
    timestamp: str
    symbol: str
    action: str
    accepted: bool
    reason: str
    risk_budget: float
    simulated_pnl: float = 0.0

class PaperEngine:
    """In-memory simulator. Signals are evaluated but never sent to a broker."""
    def __init__(self, starting_balance: float = STARTING_BALANCE):
        if starting_balance <= 0:
            raise ValueError("starting_balance must be positive")
        self._lock = RLock()
        self.starting_balance = float(starting_balance)
        self.balance = float(starting_balance)
        self.decisions: list[Decision] = []
        self.halted = False

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "mode": "paper",
                "live_orders_enabled": False,
                "halted": self.halted,
                "starting_balance": round(self.starting_balance, 2),
                "balance": round(self.balance, 2),
                "pnl": round(self.balance - self.starting_balance, 2),
                "risk_fraction": MAX_RISK_FRACTION,
                "risk_budget": round(self.balance * MAX_RISK_FRACTION, 2),
                "trade_count": sum(d.accepted for d in self.decisions),
                "decisions": [asdict(d) for d in self.decisions[-100:]],
            }

    def set_halt(self, halted: bool) -> dict[str, Any]:
        with self._lock:
            self.halted = bool(halted)
            return self.snapshot()

    def evaluate(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            symbol = str(payload.get("symbol", "")).strip().upper()
            action = str(payload.get("action", "")).strip().upper()
            # Never accept a TradingView payload as an instruction to place an order.
            if self.halted:
                accepted, reason, pnl = False, "Paper engine is halted", 0.0
            elif not symbol or len(symbol) > 32:
                accepted, reason, pnl = False, "Invalid or missing symbol", 0.0
            elif action not in {"BUY", "SELL"}:
                accepted, reason, pnl = False, "Action must be BUY or SELL", 0.0
            elif payload.get("approved") is not True:
                accepted, reason, pnl = False, "Signal requires explicit strategy approval", 0.0
            else:
                # No fabricated return: accepted signals are recorded with zero P&L
                # until a market-data/backtest adapter supplies a measured outcome.
                accepted, reason, pnl = True, "Accepted for paper ledger only; no order sent", 0.0
            item = Decision(
                id=str(uuid.uuid4()),
                timestamp=datetime.now(timezone.utc).isoformat(),
                symbol=symbol or "UNKNOWN", action=action or "NONE",
                accepted=accepted, reason=reason,
                risk_budget=round(self.balance * MAX_RISK_FRACTION, 2),
                simulated_pnl=pnl,
            )
            self.decisions.append(item)
            return asdict(item)

engine = PaperEngine()
