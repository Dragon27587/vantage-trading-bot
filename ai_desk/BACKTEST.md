# Offline XAUUSD research baseline

This module evaluates a simple long/flat close-vs-moving-average hypothesis
on supplied historical data. It is not a recommendation, proof of profitability,
broker emulator, autonomous live trading system, or capital growth guarantee.
It makes no network requests, does not use MetaApi, and cannot send orders.

## Input

Export or obtain authorized XAUUSD midquote historical bars, expressed in
USD per troy ounce, and align historical FX rates at each bar's open and close.
Use this exact UTF-8 CSV header:

```csv
timestamp,open,high,low,close,eur_per_usd_open,eur_per_usd_close
```

- Timestamp is the bar-open time in timezone-aware ISO-8601 (UTC preferred).
- Bars must be strictly increasing and unique, with no silent sorting, filling
  or repair; OHLC must be finite and positive with low <= open/close <= high.
- FX must be positive finite **EUR per USD** (reciprocal of a conventionally
  quoted EURUSD price, if applicable). Opening FX must be observable at the
  open and closing FX at the close. Never use a day's close as its opening FX.
- Bid-only broker bars are not midquotes. Do not treat them as exact midquotes
  without documenting how they were constructed. Spread and missing intervals
  require attention. Validation cannot prove provenance, bar frequency,
  freshness, quality or completeness.
- Use only closed historical bars and a predefined test range. Keep data local;
  do not put account information or proprietary history into a public repo.

## Command

From the repository root with Python 3.10+ and a locally stored CSV:

```sh
python -m ai_desk.backtest bars.csv --quantity-oz 0.01 --spread-usd 0.20 --slippage-usd 0.05 --commission-eur 0.01 --lookback 10 --starting-balance 100
```

**Illustrative arguments only**, not Vantage terms or recommended parameters.
They explicitly select hypothetical ounces, full spread in USD/oz,
adverse slippage in USD/oz per fill, flat commission in EUR per fill,
SMA window, and virtual start balance. The cost assumptions and quantity are
required, not guessed. Zero costs are allowed only if explicitly supplied.
The output is a JSON report. Save with shell redirection if desired.
For local tests: `python -m unittest ai_desk.test_backtest -v`.

## Mechanics and boundaries

The completed trailing window determines whether a fixed quantity of gold
would be held at the next open: long when the last close is above its SMA,
otherwise flat. Entries are skipped if not cash-funded including exit fee;
no leverage or broker lot assumptions. All fills are modeled at the open
plus/minus half spread and adverse slippage. Closing the final position at
the last close is a preselected sample-end liquidation; no prior signal
sees that close. The quantity is fixed and is not position sizing or
compounding guidance. Equity is marked at opens and closes, assuming
liquidation costs. A report's timestamp labels the bar, and phase indicates
open or close. Return, trade count, positive-P&L trade count, win rate,
estimated costs and peak-to-trough drawdown are calculated from hypothetical
fills; a zero-trade result reports no win rate. Synthetic unit fixtures
validate calculations but are not results on market data.

The model does not approximate a Vantage MT5 CFD's margin, financing/swaps,
minimum lot, execution gap, liquidity, stop-loss, take-profit or intrabar
drawdown. The separate paper risk-budget module is not applied here; neither
5% per trade nor any daily loss limit is enforced by this baseline.
Costs are scenarios, not verified account values. It cannot infer whether a
particular €100 account can safely hold even the smallest broker size.
Use chronological out-of-sample and walk-forward research, stress costs,
and compare with no-trade baselines before interpreting any measured result.
Past or hypothetical performance does not ensure future returns.
