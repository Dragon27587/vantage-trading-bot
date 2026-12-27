import unittest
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

if __name__ == "__main__":
    unittest.main()
