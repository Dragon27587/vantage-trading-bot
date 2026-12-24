"""Deterministic, local paper-trading signal ledger for the AI desk prototype.

No broker SDK, network access, or live-order capability is present in this module.
A displayed risk budget does not enforce risk; accepted signals are not fills.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from math import isfinite
from numbers import Real
from threading import RLock
from typing import Any
import uuid

STARTING_BALANCE = 100.0
MAX_RISK_FRACTION = 0.05
ALLOWED_SYMBOL = "XAUUSD"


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
    """In-memory signal ledger. Signals never create broker or simulated fills."""

    def __init__(self, starting_balance: float = STARTING_BALANCE):
        if isinstance(starting_balance, bool) or not isinstance(starting_balance, Real):
            raise ValueError("starting_balance must be a positive finite number")
        try:
            balance = float(starting_balance)
        except (OverflowError, TypeError, ValueError):
            raise ValueError("starting_balance must be a positive finite number") from None
        if not isfinite(balance) or balance <= 0:
            raise ValueError("starting_balance must be a positive finite number")
        self._lock = RLock()
        self.starting_balance = balance
        self.balance = balance
        self.decisions: list[Decision] = []
        self.halted = False

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            accepted = sum(d.accepted for d in self.decisions)
            return {
                "mode": "paper",
                "live_orders_enabled": False,
                "allowed_symbol": ALLOWED_SYMBOL,
                "halted": self.halted,
                "starting_balance": round(self.starting_balance, 2),
                "balance": round(self.balance, 2),
                "pnl": round(self.balance - self.starting_balance, 2),
                "risk_fraction": MAX_RISK_FRACTION,
                "risk_budget": round(self.balance * MAX_RISK_FRACTION, 2),
                "risk_budget_enforced": False,
                "accepted_signal_count": accepted,
                "simulated_fill_count": 0,
                # Compatibility only; this legacy name counts signals, not fills.
                "trade_count": accepted,
                "decisions": [asdict(d) for d in self.decisions[-100:]],
            }

    def set_halt(self, halted: bool) -> dict[str, Any]:
        with self._lock:
            if not isinstance(halted, bool):
                raise ValueError("halted must be a Boolean")
            self.halted = halted
            return self.snapshot()

    def evaluate(self, payload: object) -> dict[str, Any]:
        with self._lock:
            mapping = isinstance(payload, Mapping)
            raw_symbol = payload.get("symbol") if mapping else None
            raw_action = payload.get("action") if mapping else None
            symbol = raw_symbol.strip().upper() if isinstance(raw_symbol, str) else ""
            action = raw_action.strip().upper() if isinstance(raw_action, str) else ""
            # Fail closed. A valid paper signal is never an instruction to place an order.
            if self.halted:
                accepted, reason = False, "Paper engine is halted"
            elif not mapping:
                accepted, reason = False, "Payload must be a mapping"
            elif symbol != ALLOWED_SYMBOL:
                accepted, reason = False, "Only XAUUSD is allowed"
            elif action not in {"BUY", "SELL"}:
                accepted, reason = False, "Action must be BUY or SELL"
            elif payload.get("approved") is not True:
                accepted, reason = False, "Signal requires explicit strategy approval"
            else:
                accepted, reason = True, "Accepted for paper ledger only; no order sent"
            item = Decision(
                id=str(uuid.uuid4()),
                timestamp=datetime.now(timezone.utc).isoformat(),
                symbol=symbol[:32] or "UNKNOWN", action=action[:16] or "NONE",
                accepted=accepted, reason=reason,
                risk_budget=round(self.balance * MAX_RISK_FRACTION, 2),
                simulated_pnl=0.0,
            )
            self.decisions.append(item)
            return asdict(item)


engine = PaperEngine()
