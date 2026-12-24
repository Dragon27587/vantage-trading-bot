# Paper research log — XAUUSD

## 2026-12-24: first historical research run

- Starting balance: hypothetical EUR 100, cash-funded long/flat research only (not a Vantage MT5 CFD).
- Source: HistData public [XAUUSD October 2026 tick archive](https://www.histdata.com/download-free-forex-historical-data/?/ascii/tick-data-quotes/xauusd/2026/10) and [EURUSD October 2026 tick archive](https://www.histdata.com/download-free-forex-historical-data/?/ascii/tick-data-quotes/eurusd/2026/10). Data is third-party, not broker-specific. No source ticks or derived price data are committed.
- Inputs: 1,936 nonempty 15-minute bars from 2026-10-01 05:15 UTC through 2026-10-30 20:45 UTC; 65 additional nonempty XAUUSD bars dropped due to stale/missing FX. Stable chronological ordering, midquotes, and strictly prior FX mid expressed as EUR per USD (maximum age 30s); no interpolation of missing bars.
- Data hash as reported by optimizer: `dd8899ca86c4fddd96aaa28ca570fd1219b9be6cc0af8010742c98804b94cea9`.
- XAU archive SHA-256 `feb3b05031db23ec7c9eea706cd050e32656b5771ba01fe734c39ce2a95285e1`; EUR archive SHA-256 `27c2a6612ac230086ccbc40fe8127db036f93eed0831f84559463c63aa8268f0`.
- Fixed illustrative research settings: quantity 0.01 oz, full spread USD 1.00/oz, adverse slippage USD 0.10/oz per fill, EUR 0.01 commission per fill. These are scenario assumptions, not actual Vantage conditions or a recommended live position. No broker leverage, margin, financing, stop-loss or realistic CFD lot constraints modeled.
- Prespecified optimizer variants 5/10/20/40; chronological 60/20/20 split. Gate: positive net P&L after modeled costs, at least 3 closed simulated trades, drawdown no greater than 5%. The gate is not a guaranteed live loss limit.

| SMA lookback | Training P&L (EUR) | Training max drawdown | Result |
|---|---:|---:|---|
| 5 | -5.99 | 6.04% | Reject |
| 10 | -4.44 | 4.49% | Reject |
| 20 | -3.88 | 3.95% | Reject |
| 40 | -3.20 | 3.20% | Reject |

**Optimizer result: no candidate.** None reached validation selection. The optimizer did not inspect the final holdout. As a separate diagnostic, the preselected 10-bar baseline was subsequently run on the full sample: EUR 90.47 ending equity, EUR -9.53 hypothetical loss, 9.56% modeled maximum drawdown, 192 simulated completed trades, EUR 5.90 modeled costs. Therefore the entire October sample is now seen and must never again be represented as untouched holdout.

The next research iteration needs later, genuinely unseen data and a predefined hypothesis, verified source provenance and stronger account-specific cost/risk modeling. Do not tune against the October holdout, round an infeasible position upward, present synthetic performance as market results, or activate live trading. All historical P&L is hypothetical; no real orders were created, and no profitability claim is supported.

Combined 31 Python regression tests passed on the paper-only engine, risk calculation, backtest and optimizer. The normalizer was independently tested using synthetic fixtures. Live production code and deployment were not modified.
