"""Synthetic fixtures only: test arithmetic and chronology, not performance."""
import io
import json
import unittest
from contextlib import redirect_stdout, redirect_stderr
from datetime import datetime, timezone, timedelta
from unittest.mock import patch

from ai_desk.backtest import Bar, Config, HEADER, main, read_csv, run_backtest


def bars_from_prices(prices):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    return [
        Bar(start + timedelta(hours=i), op, max(op, cl), min(op, cl), cl, 1.0, 1.0)
        for i, (op, cl) in enumerate(prices)
    ]


def csv_text(lines):
    return ",".join(HEADER) + "\n" + "\n".join(lines) + "\n"


class BacktestTest(unittest.TestCase):
    def config(self, quantity=0.1):
        return Config(quantity, 2.0, 1.0, 1.0, 2)

    def test_explicit_costs_equity_and_return(self):
        bars = bars_from_prices([(100, 100), (110, 110), (120, 130)])
        report = run_backtest(bars, self.config())
        self.assertEqual(report["mode"], "historical_paper")
        self.assertEqual(report["currency"], "EUR")
        self.assertEqual(report["trade_count"], 1)
        self.assertEqual(report["trades"][0]["entry_timestamp"], bars[2].timestamp.isoformat())
        self.assertEqual(report["trades"][0]["entry_price_usd"], 122.0)
        self.assertEqual(report["trades"][0]["exit_price_usd"], 128.0)
        self.assertAlmostEqual(report["total_modeled_cost_eur"], 2.4)
        self.assertAlmostEqual(report["ending_balance"], 98.6)
        self.assertAlmostEqual(report["net_pnl"], -1.4)
        self.assertAlmostEqual(report["return_pct"], -1.4)
        self.assertAlmostEqual(report["max_drawdown_pct"], 2.4)

    def test_no_lookahead_and_exit_at_following_open(self):
        bars = bars_from_prices([(100, 100), (110, 110), (120, 80), (90, 90)])
        report = run_backtest(bars, self.config())
        t = report["trades"][0]
        self.assertEqual(t["entry_timestamp"], bars[2].timestamp.isoformat())
        self.assertEqual(t["entry_price_usd"], 122.0)
        self.assertEqual(t["exit_timestamp"], bars[3].timestamp.isoformat())
        self.assertEqual(t["exit_phase"], "open")
        self.assertEqual(t["exit_price_usd"], 88.0)

    def test_currency_conversion_each_fill(self):
        bars = bars_from_prices([(100, 100), (110, 110), (120, 130)])
        b = bars[-1]
        bars[-1] = Bar(b.timestamp, b.open, b.high, b.low, b.close, 0.9, 0.8)
        report = run_backtest(bars, self.config())
        expected_pnl = (128 * 0.1 * 0.8 - 1) - (122 * 0.1 * 0.9 + 1)
        self.assertAlmostEqual(report["net_pnl"], expected_pnl)
        self.assertAlmostEqual(report["total_modeled_cost_eur"], 2 * 0.1 * (0.9 + 0.8) + 2)

    def test_no_cash_no_fill(self):
        bars = bars_from_prices([(100, 100), (110, 110), (120, 130)])
        report = run_backtest(bars, self.config(quantity=1.0))
        self.assertEqual(report["skipped_entries"], 1)
        self.assertEqual(report["trade_count"], 0)
        self.assertEqual(report["ending_balance"], 100)
        self.assertIsNone(report["win_rate_pct"])

    def test_no_signal_reports_no_hypothetical_returns(self):
        report = run_backtest(bars_from_prices([(110, 110), (100, 100), (90, 90)]), self.config())
        self.assertEqual(report["trade_count"], 0)
        self.assertEqual(report["net_pnl"], 0)
        self.assertEqual(report["max_drawdown_pct"], 0)
        self.assertEqual(report["total_modeled_cost_eur"], 0)

    def test_reject_invalid_ohlc_and_order_and_fx(self):
        good = "2026-01-01T00:00:00Z,100,105,90,103,0.9,0.9"
        duplicate = "2026-01-01T01:00:00+01:00,100,105,90,103,0.9,0.9"
        bads = [
            [good, duplicate],
            ["2026-01-01T00:00:00,100,105,90,103,0.9,0.9"],
            ["2026-01-01T00:00:00Z,100,90,95,103,0.9,0.9"],
            ["2026-01-01T00:00:00Z,100,105,90,103,NaN,0.9"],
            ["2026-01-01T00:00:00Z,100,105,90,103,0,0.9"],
            [good + ",1"],
            [],
        ]
        for rows in bads:
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                read_csv(io.StringIO(csv_text(rows)))

    def test_invalid_configuration(self):
        bars = bars_from_prices([(100, 100), (110, 110), (120, 130)])
        for c in [Config(0, 2, 1, 1, 2), Config(1, -2, 1, 1, 2),
                  Config(1, 2, float("inf"), 1, 2), Config(1, 2, 1, 1, 3),
                  Config(1, 200, 1, 1, 2)]:
            with self.subTest(c=c), self.assertRaises(ValueError):
                run_backtest(bars, c)

    def test_cli_json_schema_and_mandatory_costs(self):
        bars = bars_from_prices([(100, 100), (110, 110), (120, 130)])
        with patch("ai_desk.backtest.load_csv", return_value=bars), redirect_stdout(io.StringIO()) as output:
            result = main(["test_only.csv", "--quantity-oz", "0.1", "--spread-usd", "2",
                           "--slippage-usd", "1", "--commission-eur", "1", "--lookback", "2"])
        self.assertEqual(result, 0)
        report = json.loads(output.getvalue())
        self.assertEqual(report["starting_balance"], 100.0)
        self.assertEqual(report["trade_count"], 1)
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
            main(["test_only.csv", "--quantity-oz", "0.1", "--lookback", "2"])
        self.assertEqual(exc.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
