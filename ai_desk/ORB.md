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


## July–August development extension (29 December 2026)

Additional **earlier, disjoint development evidence only**, not a fresh later holdout. The public HistData Generic ASCII tick pages yielded ZIPs without a login or payment; repeat retrieval matched the four archive hashes. Sources: [July XAUUSD](https://www.histdata.com/download-free-forex-historical-data/?/ascii/tick-data-quotes/xauusd/2026/7), [July EURUSD](https://www.histdata.com/download-free-forex-historical-data/?/ascii/tick-data-quotes/eurusd/2026/7), [August XAUUSD](https://www.histdata.com/download-free-forex-historical-data/?/ascii/tick-data-quotes/xauusd/2026/8), [August EURUSD](https://www.histdata.com/download-free-forex-historical-data/?/ascii/tick-data-quotes/eurusd/2026/8). Used the unchanged normalizer: fixed EST → UTC, stable timestamp ties, validated positive finite uncrossed bid/ask, midpoint 15m OHLC, strictly prior EURUSD FX age <=30s at both bar endpoints; no gap filling.

| Month | XAU ticks / reverse transitions | EURUSD ticks / reverse transitions | Nonempty / FX-dropped / paired bars | UTC coverage |
| --- | ---: | ---: | ---: | --- |
| July | 7,351,807 / 10,546 | 1,380,788 / 203 | 2,076 / 63 / 2,013 | Jul 1 05:15–Jul 31 21:45 |
| August | 5,213,048 / 2,707 | 1,052,845 / 58 | 1,956 / 88 / 1,868 | Aug 2 23:00–Sep 1 04:45 |

SHA256 (ZIPs and normalized CSVs):
- July gold `8d5d3190186612450411499dae3478a4a96c9dc1f8fe44a40f077aa12c72b4d3`; FX `ba434e57730d953d2d434ed606cdd6f98d313aa58c50f80af8f52da00de3592d`; CSV `e43da14a0ec212be75ac07837f3da03326c8283aca80419de327074aee5dccc0`.
- August gold `2dea6c1f5ad0ece8d7f34b5838b952f4e65ea556265833ab36a24f0223aa03cc`; FX `09f1c164d36433e4a73958d0dcf153f9654488122ac397e2350f6c48b9df7b7a`; CSV `6e03291706d0644fe1307cddb20962e8ea72053e645a3e93631ee479a83c46ce`.
- Combined chronological CSV (one header, standard csv.writer CRLF, 3,881 unique bars) `8eca4d5312c65be9390346400103692b4c43dbe2a34b5929e4651014ebde9d3c`.

Frozen code head `b9d66a9cd643c8fa4817e29c3e390ecb476a4096`, fixed 60/40 development split (train ends Aug 6 11:00 UTC, validation starts 11:15); €100 virtual balance, fixed 0.01 ounce, $1/oz full spread, $0.10/oz slippage per fill, €0.01 commission per fill, nominal 1:2 stop/target. No parameter tuning. Coverage-only preflight completed before outcomes: train eligible windows 69/68/68 and validation 42/42/42 for 15/30/60m respectively. Tokyo/London/New York eligible counts: train 16/27/26 (15m), 15/27/26 (30/60m); validation 8/16/18 (all). Thus the aggregate 30-trade minimum is possible, but not separately for each session.

| Range | Split | Trades | Net PF | Before-cost EUR | Cost drag EUR | Net EUR | Closed DD % | Mean net R |
| --- | --- | --: | --: | --: | --: | --: | --: | --: |
| 15m | Train | 68 | 0.4253 | -0.8492 | 2.0735 | -2.9227 | 3.0076 | -0.3926 |
| 15m | Validation | 42 | 1.0335 | +1.3606 | 1.2743 | +0.0863 | 0.8426 | -0.0776 |
| 30m | Train | 67 | 0.5765 | -0.2082 | 2.0431 | -2.2513 | 2.7269 | -0.1926 |
| 30m | Validation | 40 | 0.7905 | +0.5511 | 1.2136 | -0.6625 | 0.9370 | -0.2105 |
| 60m | Train | 66 | 0.5869 | -0.2256 | 2.0126 | -2.2381 | 2.7946 | -0.1505 |
| 60m | Validation | 38 | 0.4508 | -0.9424 | 1.1529 | -2.0953 | 2.0953 | -0.3536 |

Session results below use tuples **(trade count, net PF, before-cost EUR, cost drag EUR, net EUR)**, rounded.

| Range / split | Tokyo | London | New York |
| --- | --- | --- | --- |
| 15m train | 15, 0.7725, +0.2810, 0.4574, -0.1763 | 27, 0.3918, -0.3711, 0.8232, -1.1943 | 26, 0.3385, -0.7591, 0.7929, -1.5521 |
| 15m val | 8, 1.7697, +0.5191, 0.2427, +0.2763 | 16, 0.9573, +0.4478, 0.4855, -0.0376 | 18, 0.8860, +0.3937, 0.5461, -0.1524 |
| 30m train | 15, 1.0283, +0.4810, 0.4574, +0.0237 | 26, 0.4263, -0.3325, 0.7927, -1.1253 | 26, 0.5436, -0.3567, 0.7930, -1.1497 |
| 30m val | 7, 0.6514, -0.0261, 0.2123, -0.2384 | 15, 1.2294, +0.6514, 0.4552, +0.1962 | 18, 0.6181, -0.0742, 0.5461, -0.6203 |
| 60m train | 15, 1.0637, +0.5247, 0.4574, +0.0673 | 25, 0.5110, -0.0234, 0.7623, -0.7857 | 26, 0.4483, -0.7268, 0.7929, -1.5198 |
| 60m val | 7, 0.5529, -0.0867, 0.2123, -0.2990 | 13, 0.5770, +0.0591, 0.3945, -0.3355 | 18, 0.3793, -0.9148, 0.5461, -1.4608 |

All three rejected: despite sufficient aggregate sample count, all fail train net/PF gates, and no validation reaches PF 2.0. The small positive 15m validation net does not establish a robust edge; Tokyo's eight validation trades are especially limited. `selected_minutes=null`, `holdout_evaluated=false`. All 40 regression tests independently passed on the frozen head, loading exact GitHub source into memory (read-only filesystem). No raw/processed data stored or committed. No broker-specific cost/contract/margin verification, no claimed live profitability, no changes to production, and no trade recommendation. Further testing needs a genuinely fresh later disjoint holdout after separately selecting/fixing a candidate; July/August are now seen development data.

## Coverage-first development fast path (1 January 2027)

Optional `--coverage-first` on the existing CLI (or `develop(bars, config, coverage_first=True)`) runs coverage preflight for both chronological development folds before scoring each candidate. When either fold cannot reach the aggregate 30-trade minimum, neither fold is simulated: the candidate has `status: not_scored`, `reason: insufficient_possible_trades`, `insufficient_folds`, both `train.preflight` and `validation.preflight` coverage reports, and `passed: false`; no P&L, PF or other scored metrics are fabricated. At 30 or more possible trades in both folds, actual simulations and the unchanged trade-count, net P&L, PF and drawdown gates still apply. The eligible-window count is an upper bound, not a prediction. No holdout is used. Without the flag, the original diagnostic behavior and report schema are unchanged.

```sh
python -m ai_desk.orb development.csv --quantity-oz 0.01 --spread-usd 1.00 --slippage-usd 0.10 --commission-eur 0.01 --coverage-first
```

Synthetic regression checks cover caps 29/30, call counts, the unchanged diagnostic mode and CLI routing. No historical sample was re-scored for this change.
