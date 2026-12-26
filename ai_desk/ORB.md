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
