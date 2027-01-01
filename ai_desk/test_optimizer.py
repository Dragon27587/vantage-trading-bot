"""Synthetic fixtures only. No market data or live trading."""
from datetime import datetime, timedelta, timezone
from unittest import TestCase
from unittest.mock import patch

from .backtest import Bar, Config
from .optimizer import optimize


def rows(n=100):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    result = []
    for i in range(n):
        price = 100.0 + (i % 8) * (1 if i % 16 < 8 else -1)
        result.append(Bar(start + timedelta(hours=i), price, price + 1,
                          price - 1, price, 0.9, 0.9))
    return result


CONFIG = Config(quantity_oz=0.01, spread_usd=0.2, slippage_usd=0.05,
                commission_eur=0.01, lookback=2, starting_balance=100)


def metrics(pnl, dd=1, trades=4):
    return {"starting_balance": 100, "ending_balance": 100 + pnl,
            "net_pnl": pnl, "return_pct": pnl, "max_drawdown_pct": dd,
            "trade_count": trades, "winning_trade_count": trades,
            "win_rate_pct": 100 if trades else None,
            "total_modeled_cost_eur": 0.2, "skipped_entries": 0}


class OptimizerTests(TestCase):
    def test_holdout_only_one_winner_and_rejection_has_no_fallback(self):
        data = rows()
        calls = []

        def backtest(segment, config):
            phase = {data[0].timestamp: "train", data[60].timestamp: "validation",
                     data[80].timestamp: "holdout"}[segment[0].timestamp]
            calls.append((phase, config.lookback, len(segment)))
            if phase == "train":
                return metrics(3)
            if phase == "validation":
                return metrics(config.lookback)
            return metrics(-1)

        with patch("ai_desk.optimizer.run_backtest", side_effect=backtest):
            result = optimize(data, CONFIG, lookbacks=[2, 4], max_drawdown_pct=8)
        self.assertEqual(result["status"], "holdout_rejected")
        self.assertEqual(result["selected_lookback"], 4)
        self.assertFalse(result["paper_candidate_passed_research_gates"])
        self.assertFalse(result["live_orders_enabled"])
        self.assertEqual([x for x in calls if x[0] == "holdout"], [("holdout", 4, 20)])
        self.assertEqual(len(result["attempts"]), 2)
        self.assertEqual(result["holdout"]["metrics"]["total_modeled_cost_eur"], 0.2)

    def test_deterministic_tie_uses_smaller_lookback(self):
        with patch("ai_desk.optimizer.run_backtest", return_value=metrics(1)):
            a = optimize(rows(), CONFIG, lookbacks=[4, 2], max_drawdown_pct=8)
            b = optimize(rows(), CONFIG, lookbacks=[2, 4], max_drawdown_pct=8)
        self.assertEqual(a, b)
        self.assertEqual(a["selected_lookback"], 2)
        self.assertEqual(a["status"], "passed_paper_research_gates")
        self.assertEqual([a["segments"][k]["rows"] for k in ("train", "validation", "holdout")],
                         [60, 20, 20])

    def test_no_holdout_when_train_gate_fails(self):
        with patch("ai_desk.optimizer.run_backtest", return_value=metrics(1, trades=0)) as run:
            result = optimize(rows(), CONFIG, lookbacks=[2, 4], max_drawdown_pct=8)
        self.assertEqual(run.call_count, 2)
        self.assertIsNone(result["holdout"])
        self.assertEqual(result["status"], "no_candidate")
        self.assertTrue(all(x["validation"] is None for x in result["attempts"]))

    def test_short_segments_report_insufficient_without_evaluation(self):
        with patch("ai_desk.optimizer.run_backtest") as run:
            result = optimize(rows(4), CONFIG, lookbacks=[5, 10], max_drawdown_pct=8)
        self.assertEqual(run.call_count, 0)
        self.assertTrue(all(x["train"]["status"] == "insufficient" for x in result["attempts"]))

    def test_bad_parameters_and_out_of_order_data_are_rejected(self):
        for variants in [[], [2, 2], [1], [251], list(range(2, 11)), [True]]:
            with self.subTest(variants=variants), self.assertRaises(ValueError):
                optimize(rows(), CONFIG, lookbacks=variants, max_drawdown_pct=8)
        with self.assertRaises(ValueError):
            optimize(reversed(rows()), CONFIG, max_drawdown_pct=8)
        with self.assertRaises(ValueError):
            optimize(rows(), CONFIG, max_drawdown_pct=float("nan"))

    def test_actual_backtest_on_synthetic_data(self):
        result = optimize(rows(200), CONFIG, lookbacks=[2, 4], min_trades=1,
                          max_drawdown_pct=10)
        self.assertEqual(result["mode"], "historical_paper_optimization")
        self.assertEqual(len(result["attempts"]), 2)
        self.assertEqual(result["segments"]["train"]["rows"], 120)
        self.assertTrue(all(x["train"]["metrics"] is not None for x in result["attempts"]))
        self.assertTrue(all(x["train"]["metrics"]["total_modeled_cost_eur"] >= 0
                            for x in result["attempts"]))
