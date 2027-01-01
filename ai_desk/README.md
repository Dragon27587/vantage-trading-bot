# AI Trading Desk — isolated XAUUSD paper research

This package is deliberately isolated from the existing Vantage webhook and MetaApi execution path. The €100 starting balance is virtual. It is not production-ready and cannot place live orders.

## Specialist workflow

| Role | Responsibility | Component |
|---|---|---|
| Data | Verify historical XAUUSD and contemporaneous EUR/USD quotes, provenance and quality | Authorized offline CSV input |
| Quantitative research | Chronological historical simulation, explicit modeled costs, performance reporting | `backtest.py` / [BACKTEST.md](BACKTEST.md) |
| Risk | Reject incomplete inputs, estimate hypothetical loss including costs, round volume down | `risk.py` |
| Security/QA | Validate signals and inputs, halt and preserve paper isolation, regression tests | `paper_engine.py`, `test_*.py` |
| Dashboard | Inspect local paper and backtest JSON reports, never fabricate metrics | `dashboard.html` |
| Optimization | Evaluate bounded research candidates on chronological splits and monitor new paper evidence | `optimizer.py` / [OPTIMIZER.md](OPTIMIZER.md), plus scheduled project checks |

The ledger accepts only XAUUSD signals with explicit approval; it does not simulate fills. It displays the existing 5% risk-budget setting (€5 at €100) but does not enforce that budget. The separate risk calculator uses explicit hypothetical instrument and cost inputs; it is not integrated into the cash-funded research backtest, and actual broker limits have not been verified.

## Run locally (Python 3.10+)

```bash
python -m unittest discover -s ai_desk -t . -p 'test_*.py' -v
python -c "from ai_desk.paper_engine import PaperEngine; import json; print(json.dumps(PaperEngine().snapshot()))"
python -m ai_desk.backtest --help
python -m ai_desk.optimizer --help
```

Open `dashboard.html` locally and import the ledger snapshot or the backtest JSON. See [BACKTEST.md](BACKTEST.md) for the exact CSV and cost assumptions. Only use historical data you have permission to access. Never put proprietary datasets or account credentials into this public repository.

## Research and release guardrails

- No MetaApi imports, credentials, network calls, real order methods or production webhook integration.
- Keep the draft branch separate from production; no merge or deployment as part of these experiments.
- Evaluate bounded research variants on chronological data; preserve a final untouched holdout and compare to no-trade and baseline results. Record costs, drawdown and insufficient trade counts. A synthetic unit test is not a market backtest or profitability proof.
- Ledger state is in memory and resets on restart. The offline baseline does not model broker CFD minimum size, margin, financing, or stop-loss and cannot establish Vantage execution feasibility.
- Results are hypothetical, not investment recommendations or guaranteed returns.
