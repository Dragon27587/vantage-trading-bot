import unittest
import io
import json
from contextlib import redirect_stdout
from unittest.mock import patch
from datetime import datetime, timedelta, timezone
from ai_desk.backtest import Bar
from ai_desk import orb as m

def bars(base, missing=None, dual=True):
    rows=[]
    for j in range(16):
        if j==missing: continue
        prices = (100,103,98,100) if j==0 else (100,105,99,104) if j==1 else (104,117,97 if dual else 103,110) if j==2 else (110,111,109,110)
        rows.append(Bar(base+timedelta(minutes=15*j),*prices,1,1))
    return rows
class Tests(unittest.TestCase):
    def test_both(self):
        r=m.simulate(bars(datetime(2026,1,5,0,tzinfo=timezone.utc)),15,m.Config(1,0,0,0))
        self.assertEqual(r["trade_count"],1)
        self.assertEqual(r["trades"][0]["exit_reason"],"both_stop_first")
        self.assertEqual(r["net_pnl"],-6)
        self.assertEqual(r["profit_factor"],0)
    def test_target(self):
        r=m.simulate(bars(datetime(2026,1,5,0,tzinfo=timezone.utc),dual=False),15,m.Config(1,0,0,0))
        self.assertEqual(r["net_pnl"],12)
        self.assertIsNone(r["profit_factor"])
        self.assertFalse(m.passes(r))
    def test_dst(self):
        for month,hour in [(1,8),(7,7)]:
            r=m.simulate(bars(datetime(2026,month,5,hour,tzinfo=timezone.utc)),15)
            self.assertEqual(r["trades"][0]["session"],"London")
        for month,hour in [(1,13),(7,12)]:
            r=m.simulate(bars(datetime(2026,month,5,hour,30,tzinfo=timezone.utc)),15)
            self.assertEqual(r["trades"][0]["session"],"New York")
    def test_gap(self):
        r=m.simulate(bars(datetime(2026,1,5,0,tzinfo=timezone.utc),missing=1),30)
        self.assertEqual(r["trade_count"],0)
        self.assertEqual(r["incomplete_sessions"],1)
    def test_target_gap_before_later_stop(self):
        rows=bars(datetime(2026,1,5,0,tzinfo=timezone.utc))
        stamp=rows[2].timestamp
        rows[2]=Bar(stamp,104,108,103,107,1,1)
        rows[3]=Bar(stamp+timedelta(minutes=15),118,119,97,100,1,1)
        r=m.simulate(rows,15,m.Config(1,0,0,0))
        self.assertEqual(r["trades"][0]["exit_reason"],"target_gap_conservative")
        self.assertEqual(r["net_pnl"],12)
        self.assertEqual(r["per_session"]["Tokyo"]["trade_count"],1)

    def test_costs(self):
        r=m.simulate(bars(datetime(2026,1,5,0,tzinfo=timezone.utc),dual=False),15,m.Config(1,1,.1,.01))
        self.assertAlmostEqual(r["net_pnl"],10.78)
        self.assertAlmostEqual(r["mean_net_r"],10.78/6)
        self.assertAlmostEqual(r["before_cost_pnl_eur"],12)
        self.assertAlmostEqual(r["modeled_cost_eur"],1.22)
        self.assertAlmostEqual(r["gross_profit_eur"],10.78)
        self.assertEqual(r["gross_profit_eur"],r["net_winning_pnl_eur"])
        self.assertAlmostEqual(r["per_session"]["Tokyo"]["before_cost_pnl_eur"],12)
        self.assertAlmostEqual(r["per_session"]["Tokyo"]["modeled_cost_eur"],1.22)
        self.assertAlmostEqual(r["trades"][0]["before_cost_pnl_eur"]-r["trades"][0]["modeled_cost_eur"],r["trades"][0]["pnl_eur"])

    def test_preflight(self):
        rows=bars(datetime(2026,1,5,0,tzinfo=timezone.utc))
        p=m.preflight(rows,15)
        self.assertEqual(p["maximum_possible_trades"],1)
        self.assertFalse(p["minimum_possible"])
        self.assertEqual(p["per_session"]["Tokyo"]["eligible_windows"],1)
        self.assertEqual(m.simulate(rows,15)["preflight"],p)
        gap=bars(datetime(2026,1,5,0,tzinfo=timezone.utc),missing=2)
        self.assertEqual(m.preflight(gap,15)["maximum_possible_trades"],0)

    def test_preflight_upper_bound_no_signals(self):
        rows=[Bar(datetime(2026,1,5,0,tzinfo=timezone.utc)+timedelta(minutes=15*j),100,103,98,100,1,1) for j in range(16)]
        self.assertEqual(m.preflight(rows,15)["maximum_possible_trades"],1)
        self.assertEqual(m.simulate(rows,15)["trade_count"],0)

    def test_loss_accounting(self):
        r=m.simulate(bars(datetime(2026,1,5,0,tzinfo=timezone.utc)),15,m.Config(1,1,.1,.01))
        self.assertAlmostEqual(r["before_cost_pnl_eur"],-6)
        self.assertAlmostEqual(r["modeled_cost_eur"],1.22)
        self.assertAlmostEqual(r["net_pnl"],-7.22)
        self.assertEqual(r["gross_loss_eur"],r["net_losing_pnl_abs_eur"])

    def test_coverage_first_cap29_skips_both_folds(self):
        rows=bars(datetime(2026,1,5,0,tzinfo=timezone.utc))
        eligible={"maximum_possible_trades":30,"minimum_possible":True}
        impossible={"maximum_possible_trades":29,"minimum_possible":False}
        with patch.object(m,"preflight",side_effect=[eligible,impossible]*3) as pre, \
             patch.object(m,"simulate") as sim:
            report=m.develop(rows,coverage_first=True)
        self.assertEqual(pre.call_count,6)
        self.assertEqual(pre.call_args_list[0].args[0],rows[:9])
        self.assertEqual(pre.call_args_list[1].args[0],rows[9:])
        sim.assert_not_called()
        self.assertFalse(report["holdout_evaluated"])
        self.assertIsNone(report["selected_minutes"])
        for c in report["candidates"]:
            self.assertEqual(c["status"],"not_scored")
            self.assertEqual(c["reason"],"insufficient_possible_trades")
            self.assertEqual(c["insufficient_folds"],["validation"])
            self.assertEqual(c["train"],{"preflight":eligible})
            self.assertEqual(c["validation"],{"preflight":impossible})
            self.assertFalse(c["passed"])

    def test_coverage_first_cap30_scores_but_still_applies_gates(self):
        rows=bars(datetime(2026,1,5,0,tzinfo=timezone.utc))
        eligible={"maximum_possible_trades":30,"minimum_possible":True}
        fail={"trade_count":29,"net_pnl":1,"profit_factor":3,
              "closed_trade_drawdown_pct":1}
        with patch.object(m,"preflight",return_value=eligible) as pre, \
             patch.object(m,"simulate",return_value=fail) as sim:
            report=m.develop(rows,coverage_first=True)
        self.assertEqual(pre.call_count,6)
        self.assertEqual(sim.call_count,6)
        self.assertEqual(sim.call_args_list[0].args[:2],(rows[:9],15))
        self.assertEqual(sim.call_args_list[1].args[:2],(rows[9:],15))
        self.assertIsNone(report["selected_minutes"])
        self.assertTrue(all(not c["passed"] for c in report["candidates"]))
        self.assertTrue(all(c["train"]==fail for c in report["candidates"]))

    def test_coverage_first_real_data_and_legacy_default(self):
        rows=bars(datetime(2026,1,5,0,tzinfo=timezone.utc))
        with patch.object(m,"preflight",side_effect=AssertionError("unexpected preflight")):
            old=m.develop(rows)
            self.assertEqual(old,m.develop(rows,coverage_first=False))
        self.assertTrue(all("trade_count" in c["train"] for c in old["candidates"]))
        with patch.object(m,"simulate",side_effect=AssertionError("unexpected simulation")):
            fast=m.develop(rows,coverage_first=True)
        self.assertTrue(all(c["status"]=="not_scored" for c in fast["candidates"]))
        self.assertEqual(fast["validation_start"],old["validation_start"])
        self.assertEqual(fast["train_end"],old["train_end"])
        with self.assertRaises(ValueError):
            m.develop(rows,m.Config(quantity_oz=-1),coverage_first=True)

    def test_cli_coverage_first_opt_in(self):
        rows=bars(datetime(2026,1,5,0,tzinfo=timezone.utc))
        args=["synthetic.csv","--quantity-oz","0.01","--spread-usd","1",
              "--slippage-usd","0.1","--commission-eur","0.01"]
        for flag in [[],["--coverage-first"]]:
            stream=io.StringIO()
            with patch.object(m,"load_csv",return_value=rows), \
                 patch.object(m.Path,"read_bytes",return_value=b"synthetic"), \
                 redirect_stdout(stream):
                self.assertEqual(m.main(args+flag),0)
            report=json.loads(stream.getvalue())
            self.assertIn("input_sha256",report)
            self.assertEqual("status" in report["candidates"][0],bool(flag))

if __name__ == "__main__":
    unittest.main()
