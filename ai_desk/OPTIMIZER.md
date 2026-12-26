# Optimalisatiespecialist (uitsluitend paper-research)

Voert lokaal een reproduceerbare, begrensde vergelijking uit; geen brokerconnectie,
geen signalen naar een webhook, geen live orders, geen automatische activatie.

## Uitvoeren

Gebruik dezelfde historische OHLC + actuele-bij-de-bar FX kolommen als
`python -m ai_desk.backtest`. Voorbeeld met **uitsluitend illustratieve**
rekenaannames, geen broker-specificaties of handelsadvies:

```bash
python -m ai_desk.optimizer bars.csv \
  --quantity-oz 0.01 --spread-usd 0.2 --slippage-usd 0.05 \
  --commission-eur 0.01 --lookbacks 5 10 20 40 \
  --min-trades 3 --max-drawdown-pct 10 > optimization-report.json
```

Standaard virtueel startsaldo EUR 100. Kies de kosten, grenzen en varianten vóór
de analyse. De max drawdown is alleen een onderzoeksfilter, geen live
stop-losslimiet. Maximaal acht unieke lookbacks (2–250).

- Eerste 60% chronologisch: vooraf vastgelegde trainingsfilters (minimaal
  afgeronde transacties, positieve netto P&L na kosten, drawdownlimiet).
- Volgende 20%: dezelfde filters; kies alléén op hoogste netto P&L, dan laagste
  drawdown, dan kleinste lookback.
- Laatste 20%: eenmaal uitsluitend gekozen kandidaat testen; bij onvoldoende
  prestaties afgewezen, geen tweede kandidaat op deze data.
- Elk segment begint opnieuw met virtueel geld en onafhankelijk warm-up.
- JSON rapporteert splits, alle pogingen, redenen, expliciete kosten,
  datafingerprint en uitkomst. Een geslaagde gate is geen winstgarantie.

Bij een volgende optimalisatieronde is nieuw, later chronologisch gereserveerd
testmateriaal nodig; hergebruik van dezelfde holdout na het bekijken van de
uitkomst maakt hem ongeschikt als onafhankelijke test. De module start geen
achtergrondproces, wijzigt geen configuratie en draait niet vanzelf. Een
extern paper-only onderzoeksproces kan het rapport bewaren en vergelijken;
past de live bot nooit aan. De simulatie is cash-funded, zonder CFD-margin,
stop-loss, brokerfills of intrabar drawdown. Werkelijke brokerkosten en
dataspecificaties moeten onafhankelijk worden vastgesteld.

## Testen

`python -m unittest ai_desk.test_optimizer -v`

Tests gebruiken expliciet synthetische fixtures, geen marktresultaten.
