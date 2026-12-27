# ORB: paper research protocol, 26 December 2026

**No real trades. No live signals. No verified profitability.** XAUUSD is modeled using aligned 15-minute midquotes and EUR/USD conversion; this is a hypothetical directional price-difference model, not the Vantage CFD contract. No broker leverage, margin, position minimum, fee or liquidity is verified.

Three predeclared variants: 15, 30 and 60 minute opening range; all three sessions included. Session start times are research conventions, not official XAUUSD market opens: Tokyo 09:00 Asia/Tokyo; London 08:00 Europe/London; New York 08:30 America/New_York. Named timezones handle DST independently. Four-hour session window, one close-confirmed breakout attempt at next observed bar opening (if contiguous), stop at opposite range edge, nominal target twice entry-to-stop distance. Stop-first when OHLC touches both. Gaps modeled conservatively, timed exits included. A nominal 1:2 stop/target is not a guaranteed realized ratio.

Development gate: both chronological 60% train and 40% validation must independently have at least 30 closed simulated trades, positive net P&L, PF >= 2.0 and closed-trade drawdown <= 5%. Profit factor = sum of positive **net** trade P&L divided by absolute sum of negative net trade P&L; zero losses yields undefined PF rather than a pass. Fixed selection by validation PF, then shorter range on tie. No fitting to or repeated inspection of held-out data. The command accepts development data only. If any candidate passes the gates, freeze its config/code and test exactly once on fresh later, disjoint holdout (at least 30 closed trades with same gates). Holdout failure means reject, never select another variant on that holdout; new research requires fresh data and an independently defined hypothesis. No automatic live activation.

```sh
python -m ai_desk.orb oct2026_15m_strict.csv --quantity-oz 0.01 --spread-usd 1.00 --slippage-usd 0.10 --commission-eur 0.01
python -m unittest discover -s ai_desk -t . -p 'test_*.py' -v
```

## Initial development run (previously seen October data; not validation of independent profitability)

Third-party HistData XAUUSD and EURUSD aligned using strict prior FX, 15m midquote bars, 1,936 rows, SHA256 `664ddbfcf5e8005966b4726dfd65c5a041e9aa9466a4805f68e70e809f24c424`. Overall UTC Oct 1 05:15 through Oct 30 20:45. Development train ends Oct 20 06:30; validation begins Oct 20 06:45. Only complete session windows inside each split are eligible; missing opening bars cause skip. Context is already used for SMA research, so this is strictly development. No November holdout accessed.

Virtual start €100, fixed illustrative quantity 0.01 **ounce** (not lot), $1/oz full spread, $0.10/oz slippage per fill and €0.01 per-fill flat commission. Not broker-verified. Closed-trade drawdown only; intrabar losses and financing not modeled.

| Range | Train trades | Train PF | Train net EUR | Validation trades | Validation PF | Validation net EUR |
| --: | --: | --: | --: | --: | --: | --: |
| 15m | 32 | 0.4323 | -1.1821 | 24 | 0.2648 | -1.5710 |
| 30m | 31 | 0.4194 | -1.2264 | 24 | 0.2715 | -1.8912 |
| 60m | 29 | 0.3808 | -1.4295 | 21 | 0.2918 | -1.4503 |

No candidate passed; holdout not evaluated. This is a negative result, not a basis for live-order recommendations. Continuing to search the same sample until a desired profit factor appears would be overfitting. Further hypotheses should use genuinely new data and independently defined tests.

## Additional September development sample (unchanged model)

The earlier disjoint HistData sample is additional development evidence, not a later holdout. Strict 15m prior-FX (30 seconds) normalizer, no gaps filled: 6,521,513 gold ticks, 1,389,506 FX ticks, 2,015 nonempty bars, 76 drops, 1,939 paired bars. CSV SHA256 `3f5eb52cafc9084b0dcc5a930c5e2cb08b23b2626610618f5e69799afb5e9a0c`. UTC September 1 05:15–October 1 04:45; training ends September 18 13:15 and validation starts 13:30. Same costs / €100 / range configurations as October, not re-fit.

| Range | Train trades | Train PF | Train net EUR | Validation trades | Validation PF | Validation net EUR |
| --: | --: | --: | --: | --: | --: | --: |
| 15m | 34 | 1.0552 | +0.1106 | 22 | 0.4855 | -0.9611 |
| 30m | 34 | 0.9962 | -0.0083 | 22 | 0.3832 | -1.1372 |
| 60m | 33 | 0.4748 | -1.5665 | 21 | 0.4564 | -0.9396 |

Validation PF per session (Tokyo/London/New York):
- 15m: 0.2582 / 0.5829 / 0.5741
- 30m: 0.2336 / 0.4260 / 0.4703
- 60m: 0.2840 / 0.5636 / 0.5228

No candidate passed in either sample; no reserved holdout used. The model now reports per-session metrics; the gate uses aggregate trade count across all sessions, not a per-session sample minimum. QA correction handles an observed open beyond target conservatively at target before subsequent intrabar ambiguity, not credited as a better opening price. Regression tests (31 existing plus 6 ORB) all passed; October output was unchanged on correction.


## Cost and sample-size diagnostic (27 December 2026)

This is reporting-only, using the identical already-seen October trade paths and fixed configurations above. No variant was fitted, no new holdout opened, and original trade records and metrics were equality-checked against the prior implementation. The September data were not accessible locally in this run; the prior results above remain unchanged.

| Range | Train before costs EUR | Train costs EUR | Train net EUR | Validation before costs EUR | Validation costs EUR | Validation net EUR |
| --: | --: | --: | --: | --: | --: | --: |
| 15m | -0.1997 | 0.9824 | -1.1821 | -0.8335 | 0.7375 | -1.5710 |
| 30m | -0.2747 | 0.9517 | -1.2264 | -1.1537 | 0.7374 | -1.8912 |
| 60m | -0.5391 | 0.8904 | -1.4295 | -0.8051 | 0.6452 | -1.4503 |

Even before hypothetical costs, all three October validation paths lost money. Costs make the losses larger; this is development diagnosis, not live profitability evidence. Per-trade and per-session metrics now also report before-cost price-difference P&L, modeled costs and net P&L using exactly the same mid entry/exit and exit FX. Modeled drag is (spread + 2 × slippage) × quantity × exit FX + 2 × flat commission. Legacy gross_profit_eur and gross_loss_eur are sums of NET winning trades and absolute losing trades respectively; explicit aliases net_winning_pnl_eur and net_losing_pnl_abs_eur clarify this without changing PF or gates. For a synthetic 1 oz, FX=1 path with €12 before-cost P&L, modeled costs are €1.22 and net P&L €10.78.

The coverage-only preflight (Python API: preflight(bars, range_minutes)) evaluates bounded session windows, complete non-flat opening ranges, and contiguous first possible signal/entry bars, not actual breakouts or returns. It returns an upper bound because each eligible session can have at most one simulated trade. A sufficient bound does not guarantee sufficient realized trade count. In October train the bound is 32 (Tokyo/London/New York: 6/13/13), and in validation it is only 24 (6/9/9) for all three ranges; even a perfect PF could not meet the existing aggregate minimum of 30. September's previous actual validation counts were 22/22/21, also insufficient. Before assessing a future independent holdout, preflight appropriate coverage without evaluating trade outcomes and allocate a sufficient window in advance. The aggregate gate is not a separate 30-trade minimum per session, and none was lowered. No financing, margin or broker execution realism added. Forty regression tests passed (including 9 ORB tests); no strategy or live changes.
