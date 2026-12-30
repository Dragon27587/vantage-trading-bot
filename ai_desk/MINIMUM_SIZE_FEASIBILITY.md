# XAUUSD minimum-size feasibility check (paper only)

30 December 2026. **No order, signal, or leverage recommendation.** This is an independent arithmetic diagnostic, not part of the ORB backtest. The virtual €100 starting balance and illustrative 5% risk fraction imply a €5 estimated loss budget; the ORB model does not enforce this budget.

## Reference quantity versus research quantity

[Vantage's published standard gold specifications](https://www.vantagemarkets.com/media/vantage-precious-metals-trading-symbols-spreads-and-contract-details/) list 100 troy ounces per lot and minimum volume 0.01 lot. This makes the reference minimum 1 ounce, 100 times the paper ORB quantity of 0.01 ounce. This international website is not the challenge account's verified specification; account, entity and symbol terms can differ. The discrepancy means illustrative ORB fills cannot be regarded as executable broker fills. Do not multiply historical results by 100. No inference that €100 is sufficient (or insufficient) for this particular account follows from quantity alone.

## Two separate feasibility gates

Use explicit hypothetical or verified specification inputs only. Let:

- **Q** = minimum lot quantity × contract size (ounces).
- **D** = hypothetical mid-price stop distance in USD/oz. It must meet the applicable minimum stop distance.
- **S**, **J** = total round-trip adverse spread and slippage allowances, in USD/oz; do not double count costs already incorporated in entry or exit prices.
- **F** = conversion factor in EUR per USD (not USD per EUR).
- **C** = round-trip commission per lot in EUR × minimum lot quantity, plus fixed round-trip fees in EUR. Include other applicable fees separately if relevant.

Estimated loss at minimum size = Q × (D + S + J) × F + C.
Compare with €5 or the smaller remaining daily estimated risk allowance, if defined. A result above the budget fails the risk-only test. A result below it is not a loss guarantee. Gap moves, spreads, fills, foreign exchange and financing can produce more adverse outcomes. The offline `evaluate_paper_risk` in `risk.py` already implements this loss calculation and rejects invalid or missing inputs; it is not connected to ORB.

**Margin is a separate constraint.** The margin required for the exact symbol and hypothetical minimum lot must be evaluated using the applicable broker's margin method, initial margin rules, conversion rate and relevant account conditions. Compare that required amount in EUR against available free margin in EUR, not against €5. Balance is not necessarily free margin. Margin is collateral, not maximum loss, and does not cap losses or establish suitability. No broker-specific margin formula is assumed here. If either estimate or its required inputs are missing, overall feasibility remains unverified even if the other gate passes.

## Fictitious arithmetic illustration (not market quotes or an order)

Only for the purpose of illustrating why the gates are distinct:

| Assumption | Illustrative input |
|---|---:|
| Virtual balance / risk fraction | €100 / 5% |
| Reference contract and minimum | 100 oz/lot × 0.01 lot = 1 oz |
| Hypothetical stop distance | $5.00/oz |
| Round-trip spread / slippage | $1.00/oz / $0.20/oz |
| Quote-to-account FX | 0.90 EUR/USD |
| Hypothetical total round-trip fee | €0.02 |

Loss estimate: 1 × (5 + 1 + 0.20) × 0.90 + 0.02 = **€5.60**, above the fictional €5 budget. The stop-loss criterion fails. Even if the fictional required margin were €60 and fictional free margin were €100 (numbers assigned only to illustrate the separate comparison), that margin comparison would pass while the loss criterion still fails. None of these price, fee, margin or FX assumptions were taken from the user's account or current quotes.

## Information still needed for a broker-specific assessment

Exact symbol and account entity, account currency, contract size, minimum/maximum volume and volume step, minimum stop distance/tick size, tick value and applicable currency conversion, spread and estimated slippage, commissions and other fees, financing, initial margin calculation/required amount, and available free margin. A read-only instrument specification could verify some fields; no account identifier, credentials, connection or order submission is required for this diagnostic. Until then, feasibility is **unknown**. ORB's fixed 0.01-ounce baseline and prior results remain unchanged; no real trading or profitability is implied.
