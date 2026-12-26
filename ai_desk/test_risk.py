"""Deterministic tests with invented inputs, not broker specifications."""
from decimal import Decimal
import unittest

from ai_desk.risk import evaluate_paper_risk


def sample(**changes):
    values = {
        "balance": "100", "risk_fraction": "0.05",
        "stop_distance": "2", "min_stop_distance": "0.5",
        "contract_size": "100", "quote_to_account_fx": "1",
        "spread": "0.10", "slippage": "0.10",
        "commission_per_lot": "10", "fixed_cost": "0.30",
        "min_volume": "0.01", "volume_step": "0.01",
    }
    values.update(changes)
    return values


class PaperRiskTests(unittest.TestCase):
    def test_rounds_down_exactly_and_includes_costs(self):
        r = evaluate_paper_risk(sample())
        self.assertTrue(r["accepted"])
        self.assertEqual(r["mode"], "paper")
        self.assertEqual(Decimal(r["risk_budget"]), Decimal("5"))
        self.assertEqual(Decimal(r["volume"]), Decimal("0.02"))
        self.assertEqual(Decimal(r["estimated_loss"]), Decimal("4.90"))
        self.assertLessEqual(Decimal(r["estimated_loss"]), Decimal(r["risk_budget"]))
        self.assertEqual(Decimal(r["minimum_estimated_loss"]), Decimal("2.60"))

    def test_unaffordable_minimum_skips(self):
        r = evaluate_paper_risk(sample(risk_fraction="0.01"))
        self.assertFalse(r["accepted"])
        self.assertIn("minimum", r["reason"])
        self.assertIsNone(r["volume"])
        self.assertEqual(Decimal(r["risk_budget"]), Decimal("1"))
        self.assertEqual(Decimal(r["minimum_estimated_loss"]), Decimal("2.60"))

    def test_rejects_missing_explicit_costs(self):
        for key in ("spread", "slippage", "commission_per_lot", "fixed_cost",
                    "quote_to_account_fx"):
            with self.subTest(key=key):
                inputs = sample()
                del inputs[key]
                r = evaluate_paper_risk(inputs)
                self.assertFalse(r["accepted"])
                self.assertIn(key, r["reason"])
                self.assertIsNone(r["volume"])

    def test_invalid_inputs_fail_closed(self):
        for bad in (
            {"balance": True}, {"balance": "NaN"}, {"balance": "Infinity"},
            {"risk_fraction": "1.01"}, {"risk_fraction": "0"},
            {"stop_distance": "-1"}, {"stop_distance": "0.4"},
            {"contract_size": "0"}, {"quote_to_account_fx": "0"},
            {"commission_per_lot": "-1"}, {"spread": None},
            {"volume_step": "0"}, {"min_volume": "0.015"},
            {"stop_distance": "1e-100000"},
            {"max_volume": "0.005"}, {"remaining_daily_budget": "-1"},
        ):
            with self.subTest(bad=bad):
                r = evaluate_paper_risk(sample(**bad))
                self.assertFalse(r["accepted"])
                self.assertIsNone(r["volume"])
        self.assertFalse(evaluate_paper_risk(None)["accepted"])
        self.assertFalse(evaluate_paper_risk(sample(typo="0"))["accepted"])

    def test_optional_daily_allowance_caps_budget(self):
        self.assertFalse(evaluate_paper_risk(
            sample(remaining_daily_budget="0"))["accepted"])
        r = evaluate_paper_risk(sample(remaining_daily_budget="2.60"))
        self.assertTrue(r["accepted"])
        self.assertEqual(Decimal(r["risk_budget"]), Decimal("2.60"))
        self.assertEqual(Decimal(r["volume"]), Decimal("0.01"))
        self.assertEqual(Decimal(r["estimated_loss"]), Decimal("2.60"))

    def test_ceiling_rounds_down(self):
        r = evaluate_paper_risk(sample(max_volume="0.015"))
        self.assertTrue(r["accepted"])
        self.assertEqual(Decimal(r["volume"]), Decimal("0.01"))

    def test_boundary_does_not_round_up(self):
        r = evaluate_paper_risk(sample(risk_fraction="0.025999999999999999"))
        self.assertFalse(r["accepted"])
        r = evaluate_paper_risk(sample(risk_fraction="0.026"))
        self.assertTrue(r["accepted"])
        self.assertEqual(Decimal(r["estimated_loss"]), Decimal("2.60"))

    def test_conversion_is_applied_to_price_losses_not_fees(self):
        r = evaluate_paper_risk(sample(quote_to_account_fx="0.50"))
        self.assertTrue(r["accepted"])
        self.assertEqual(Decimal(r["volume"]), Decimal("0.03"))
        self.assertEqual(Decimal(r["estimated_loss"]), Decimal("3.90"))


if __name__ == "__main__":
    unittest.main()
