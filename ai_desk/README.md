# AI Trading Desk — isolated paper prototype

This package is deliberately isolated from the existing Vantage webhook and MetaApi execution path.

## Safety properties

- No MetaApi import, credentials, or broker connection.
- No live order methods or network calls.
- Paper engine starts with a virtual EUR 1,000 balance.
- Risk budget is displayed as 5% of the current virtual balance; it is a cap, not a guarantee of loss limitation.
- Signals require `approved: true` and are only written to an in-memory paper ledger.
- Accepted signals have zero P&L until a real historical/live market-data adapter and tested fill model are added. No random returns are fabricated.

## Current limitations

This is a backend foundation, not a production trading system. State is in memory and resets on restart. There is no database, authentication, market data, backtesting, webhook route, or deployment wiring yet. Do not connect this module to the production webhook until a separate reviewed integration is implemented.

## Local smoke test

```bash
python -c "from ai_desk.paper_engine import PaperEngine; e=PaperEngine(); print(e.snapshot())"
```
