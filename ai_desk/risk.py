"""Pure, deterministic risk budgeting for PAPER simulations only.

All amounts are hypothetical inputs supplied by a caller. No market data,
broker specs, network requests, credentials, or live execution are used.
Estimated losses are not guaranteed: actual gaps, price moves and costs
may exceed assumed values. The outputs are not orders or trading advice.
"""
from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal, InvalidOperation, localcontext
from fractions import Fraction
from typing import Any


_REQUIRED = (
    "balance", "risk_fraction", "stop_distance", "min_stop_distance",
    "contract_size", "quote_to_account_fx", "spread", "slippage",
    "commission_per_lot", "fixed_cost", "min_volume", "volume_step",
)
_OPTIONAL = ("max_volume", "remaining_daily_budget")
_POSITIVE = {
    "balance", "risk_fraction", "stop_distance", "contract_size",
    "quote_to_account_fx", "min_volume", "volume_step", "max_volume",
}


def _number(name: str, value: Any) -> Fraction:
    # Parse decimal numbers without approximate binary floating-point
    # arithmetic. Bound digit count and exponent for safe exact operations.
    if isinstance(value, bool) or not isinstance(value, (str, int, float, Decimal)):
        raise ValueError(f"{name} must be a decimal number")
    try:
        token = str(value).strip()
        if len(token) > 80:
            raise ValueError(f"{name} is too long")
        decimal = Decimal(token)
    except (InvalidOperation, ValueError):
        raise ValueError(f"{name} must be a finite decimal number") from None
    if not decimal.is_finite():
        raise ValueError(f"{name} must be finite")
    if len(decimal.as_tuple().digits) > 24 or abs(decimal.as_tuple().exponent) > 18:
        raise ValueError(f"{name} is outside supported precision")
    if decimal < 0 or (name in _POSITIVE and decimal == 0):
        raise ValueError(f"{name} must be {'positive' if name in _POSITIVE else 'nonnegative'}")
    if decimal > Decimal("1000000000000"):
        raise ValueError(f"{name} is outside supported magnitude")
    return Fraction(decimal)


def _display(value: Fraction | None) -> str | None:
    if value is None:
        return None
    # All displayed fractions derive from finite decimals (no nonterminating
    # quotient is displayed). This precision exceeds the input product bounds.
    with localcontext() as ctx:
        ctx.prec = 200
        return format(Decimal(value.numerator) / Decimal(value.denominator), "f")


def _result(
    accepted: bool,
    reason: str,
    *,
    budget: Fraction | None = None,
    volume: Fraction | None = None,
    loss: Fraction | None = None,
    min_loss: Fraction | None = None,
) -> dict[str, Any]:
    return {
        "mode": "paper",
        "accepted": accepted,
        "reason": reason,
        "volume": _display(volume),
        "risk_budget": _display(budget),
        "estimated_loss": _display(loss),
        "minimum_estimated_loss": _display(min_loss),
    }


def evaluate_paper_risk(inputs: Mapping[str, Any]) -> dict[str, Any]:
    """Estimate a maximum affordable hypothetical volume, rounded DOWN.

    Required arguments (all must be explicit, including zero-cost assumptions):
      balance: current virtual equity in account currency.
      risk_fraction: user-defined fraction of equity, >0 and <=1.
      stop_distance, min_stop_distance: price differences in quote currency
          per underlying unit; the first must meet the specified minimum.
      contract_size: underlying units per lot.
      quote_to_account_fx: account currency per unit of quote currency.
      spread, slippage: total adverse quote-price allowances per underlying
          unit across the hypothetical round trip (not pips or percentages).
      commission_per_lot: total estimated round-trip commission in account
          currency per lot; fixed_cost: additional account-currency cost.
      min_volume, volume_step: positive lot quantities on a zero-based grid.

    Optional arguments:
      max_volume: hypothetical volume ceiling; never rounded upwards.
      remaining_daily_budget: explicitly computed remaining risk allowance in
          account currency (after realized losses/reservations), if applicable.
          Zero prevents any new simulated candidate. This module has no
          account ledger; omission means no daily budget check was requested.

    Missing, inconsistent or invalid inputs reject rather than infer defaults.
    Returned numeric values are decimal strings (or None if not evaluated).
    An accepted candidate is only an arithmetic simulation result and is
    never a signal, order, fill or statement of expected profitability.
    """
    if not isinstance(inputs, Mapping):
        return _result(False, "risk inputs must be a mapping")
    missing = [key for key in _REQUIRED if key not in inputs]
    if missing:
        return _result(False, "missing explicit risk inputs: " + ", ".join(missing))
    unknown = set(inputs) - set(_REQUIRED) - set(_OPTIONAL)
    if unknown:
        return _result(False, "unknown risk input fields")
    try:
        p = {key: _number(key, inputs[key]) for key in inputs}
    except ValueError as exc:
        return _result(False, str(exc))

    if p["risk_fraction"] > 1:
        return _result(False, "risk_fraction must not exceed 1")
    if p["stop_distance"] < p["min_stop_distance"]:
        return _result(False, "hypothetical stop distance is below specified minimum")
    step = p["volume_step"]
    minimum = p["min_volume"]
    if minimum % step != 0:
        return _result(False, "minimum volume is not aligned to volume step")
    maximum = p.get("max_volume")
    if maximum is not None and maximum < minimum:
        return _result(False, "maximum volume is below minimum volume")

    budget = p["balance"] * p["risk_fraction"]
    if "remaining_daily_budget" in p:
        budget = min(budget, p["remaining_daily_budget"])

    unit_price_loss = p["stop_distance"] + p["spread"] + p["slippage"]
    per_lot_loss = (
        unit_price_loss * p["contract_size"] * p["quote_to_account_fx"]
        + p["commission_per_lot"]
    )
    fixed = p["fixed_cost"]
    min_loss = fixed + minimum * per_lot_loss

    # Check before computing size; never increase an unaffordable quantity.
    if min_loss > budget:
        return _result(False, "minimum hypothetical volume exceeds estimated risk budget",
                       budget=budget, min_loss=min_loss)

    affordable_steps = (budget - fixed) // (per_lot_loss * step)
    if maximum is not None:
        affordable_steps = min(affordable_steps, maximum // step)
    volume = affordable_steps * step
    if volume < minimum:
        return _result(False, "no valid hypothetical volume fits the risk budget",
                       budget=budget, min_loss=min_loss)
    loss = fixed + volume * per_lot_loss
    if loss > budget:  # defensive invariant, computed using exact fractions
        return _result(False, "estimated loss exceeds budget", budget=budget, min_loss=min_loss)
    return _result(True, "hypothetical size fits estimated risk budget; no order created",
                   budget=budget, volume=volume, loss=loss, min_loss=min_loss)
