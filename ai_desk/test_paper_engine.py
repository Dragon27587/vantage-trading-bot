"""Offline regression tests for the isolated paper prototype.

Run from repository root: python -m unittest -v ai_desk.test_paper_engine
These tests do not contact a broker, exchange, webhook, or market-data service.
"""
from __future__ import annotations

import ast
from collections import UserDict
import inspect
import unittest

from ai_desk import paper_engine


class PaperEngineTests(unittest.TestCase):
    def setUp(self):
        self.engine = paper_engine.PaperEngine()
        self.valid = {"symbol": "XAUUSD", "action": "BUY", "approved": True}

    def test_initial_snapshot_is_paper_only(self):
        s = self.engine.snapshot()
        self.assertEqual(s["mode"], "paper")
        self.assertIs(s["live_orders_enabled"], False)
        self.assertEqual(s["starting_balance"], 100.0)
        self.assertEqual(s["balance"], 100.0)
        self.assertEqual(s["risk_fraction"], 0.05)
        self.assertEqual(s["risk_budget"], 5.0)
        self.assertIs(s["risk_budget_enforced"], False)
        self.assertEqual(s["allowed_symbol"], "XAUUSD")
        self.assertEqual(s["accepted_signal_count"], 0)
        self.assertEqual(s["simulated_fill_count"], 0)
        self.assertEqual(s["pnl"], 0.0)
        self.assertEqual(s["trade_count"], 0)
        self.assertIs(s["halted"], False)

    def test_custom_balance_and_invalid_balances(self):
        self.assertEqual(paper_engine.PaperEngine(200).snapshot()["risk_budget"], 10.0)
        for balance in (0, -100, True, False, float("nan"), float("inf"),
                        float("-inf"), None, "100", 10 ** 400):
            with self.subTest(balance=balance):
                with self.assertRaises(ValueError):
                    paper_engine.PaperEngine(balance)

    def test_explicit_approval_is_required(self):
        for approved in (False, None, "true", 1, []):
            with self.subTest(approved=approved):
                d = self.engine.evaluate({**self.valid, "approved": approved})
                self.assertIs(d["accepted"], False)
                self.assertEqual(d["simulated_pnl"], 0.0)
        d = self.engine.evaluate({"symbol": "XAUUSD", "action": "BUY"})
        self.assertIs(d["accepted"], False)
        self.assertEqual(self.engine.snapshot()["trade_count"], 0)

    def test_symbol_and_action_validation(self):
        for payload in (
            {**self.valid, "symbol": ""},
            {**self.valid, "symbol": " "},
            {**self.valid, "symbol": "A" * 33},
            {**self.valid, "symbol": "EURUSD"},
            {**self.valid, "symbol": "XAU/USD"},
            {**self.valid, "symbol": None},
            {**self.valid, "symbol": 123},
            {**self.valid, "symbol": []},
            {**self.valid, "symbol": True},
            {"action": "BUY", "approved": True},
            {**self.valid, "action": ""},
            {**self.valid, "action": "HOLD"},
            {**self.valid, "action": "INVALID"},
            {**self.valid, "action": None},
            {**self.valid, "action": 123},
            {"symbol": "XAUUSD", "approved": True},
        ):
            with self.subTest(payload=payload):
                self.assertIs(self.engine.evaluate(payload)["accepted"], False)
        d = self.engine.evaluate({"symbol": " xauusd ", "action": " sell ", "approved": True})
        self.assertIs(d["accepted"], True)
        self.assertEqual((d["symbol"], d["action"]), ("XAUUSD", "SELL"))

    def test_nonmapping_payloads_are_logged_as_rejected(self):
        for payload in (None, [], "XAUUSD", 100, True):
            with self.subTest(payload=payload):
                d = self.engine.evaluate(payload)
                self.assertIs(d["accepted"], False)
                self.assertEqual(d["reason"], "Payload must be a mapping")
        self.assertEqual(self.engine.snapshot()["accepted_signal_count"], 0)
        self.assertIs(self.engine.evaluate(UserDict(self.valid))["accepted"], True)

    def test_invalid_halt_input_does_not_change_state(self):
        self.engine.set_halt(True)
        for value in (None, 0, "false", []):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    self.engine.set_halt(value)
                self.assertIs(self.engine.snapshot()["halted"], True)

    def test_halt_blocks_approved_paper_signal(self):
        self.assertIs(self.engine.set_halt(True)["halted"], True)
        d = self.engine.evaluate(self.valid)
        self.assertIs(d["accepted"], False)
        self.assertEqual(d["reason"], "Paper engine is halted")
        self.assertEqual(self.engine.snapshot()["trade_count"], 0)
        self.assertIs(self.engine.set_halt(False)["halted"], False)
        self.assertIs(self.engine.evaluate(self.valid)["accepted"], True)

    def test_ledger_is_not_a_broker_fill_or_profit(self):
        first = self.engine.evaluate(self.valid)
        second = self.engine.evaluate({**self.valid, "action": "SELL"})
        self.assertIs(first["accepted"], True)
        self.assertIs(second["accepted"], True)
        self.assertNotEqual(first["id"], second["id"])
        self.assertEqual(first["simulated_pnl"], 0.0)
        self.assertEqual(second["simulated_pnl"], 0.0)
        s = self.engine.snapshot()
        # Legacy trade_count is an alias for accepted signals, not fills.
        self.assertEqual(s["trade_count"], 2)
        self.assertEqual(s["accepted_signal_count"], 2)
        self.assertEqual(s["simulated_fill_count"], 0)
        self.assertIs(s["risk_budget_enforced"], False)
        self.assertEqual(s["balance"], 100.0)
        self.assertEqual(s["pnl"], 0.0)
        self.assertIs(s["live_orders_enabled"], False)
        self.assertEqual([x["id"] for x in s["decisions"]], [first["id"], second["id"]])

    def test_no_live_integration_imports_or_calls_in_engine(self):
        # Regression guard, not a proof of isolation for future dependencies.
        forbidden_imports = {
            "main", "MetaTrader5", "metaapi_cloud_sdk", "requests", "urllib",
            "httpx", "aiohttp", "websocket", "websockets", "socket", "http",
            "subprocess", "importlib",
        }
        forbidden_calls = {
            "create_market_buy_order", "create_market_sell_order",
            "order_send", "get_rpc_connection", "__import__",
        }
        tree = ast.parse(inspect.getsource(paper_engine))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertNotIn(alias.name.split(".")[0], forbidden_imports)
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    self.assertNotIn(node.module.split(".")[0], forbidden_imports)
            elif isinstance(node, ast.Call):
                if isinstance(node.func, ast.Attribute):
                    self.assertNotIn(node.func.attr, forbidden_calls)
                elif isinstance(node.func, ast.Name):
                    self.assertNotIn(node.func.id, forbidden_calls)


if __name__ == "__main__":
    unittest.main()
