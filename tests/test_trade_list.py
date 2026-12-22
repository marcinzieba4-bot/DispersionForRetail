"""scripts/trade_list_hc.py: Cboe index legs become the right XSP orders, and the hedge run reproduces the engine's
hedge of those legs."""
import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd

from dispersion import bs
from dispersion.backtest.engine import Backtest, CBOE_LEGS, Leg, MonthRecord
from tests.test_engine import make_universe

spec = importlib.util.spec_from_file_location("trade_list_hc", Path(__file__).resolve().parents[1] / "scripts" / "trade_list_hc.py")
tl = importlib.util.module_from_spec(spec); spec.loader.exec_module(tl)


class PanelIV:
    def __init__(self, idx):
        self.p = pd.DataFrame({"SPY": 18.0, "N0": 30.0}, index=idx)

    def field_panel(self, name):
        return self.p


def _record(u, t0, t1, units=1000.0):
    S0 = float(u.spy.loc[t0]); iv = 0.18
    legs = [Leg(n, -units, S0, iv, S0, 30, True, 0.0, kind="cboe") for n in ("RXM", "BXMD", "PPUT")]   # sign +1: hold as is
    legs.append(Leg("N0", 300.0, 0.9 * float(u.close_adj.loc[t0, "N0"]), 0.35, float(u.close_adj.loc[t0, "N0"]), 25, False, 1.0, kind="put"))
    rec = MonthRecord(t0, t1, ["N0"], 1e6, 0.0, 0.0, legs=legs)
    return rec, S0


def test_cboe_legs_become_xsp_orders():
    u, _ = make_universe()
    t0, t1 = u.spy.index[300], u.spy.index[300] + pd.Timedelta(days=28)
    rec, S0 = _record(u, t0, t1)
    rows = pd.DataFrame(tl.leg_rows(rec, "F", u, t0, t1, xsp=S0))
    get = lambda cb, right: rows[(rows.cboe == cb) & (rows.right == right)].iloc[0]
    rp, rc, bc, pp = get("RXM", "P"), get("RXM", "C"), get("BXMD", "C"), get("PPUT", "P")
    assert (rp.side, rc.side, bc.side, pp.side) == ("SELL", "BUY", "SELL", "BUY")   # RXM + BXMD = short 25d put + call spread
    assert rp.strike < S0 < bc.strike < rc.strike                                   # 25d put, 30d call below the 25d call
    assert abs(rp.delta + 0.25) < 0.02 and abs(bc.delta - 0.30) < 0.03
    assert abs(pp.strike - round(0.95 * S0)) <= 0.5                                  # PPUT: 5% out of the money
    assert set(rows[rows.underlying == "XSP"].contracts) == {10}                     # 1000 SPY units at XSP = SPY
    n0 = rows[rows.underlying == "N0"].iloc[0]
    assert n0.side == "BUY" and n0.contracts == 3 and n0.right == "P"


def test_hedge_reproduces_engine_cboe_delta():
    u, _ = make_universe()
    t0, t1 = u.spy.index[300], u.spy.index[300] + pd.Timedelta(days=28)
    rec, S0 = _record(u, t0, t1)
    tk = pd.DataFrame(tl.leg_rows(rec, "F", u, t0, t1, xsp=S0))
    asof = u.spy.index[305]
    _, spy = tl.hedge_targets(tk, u, PanelIV(u.spy.index), asof)
    S, Trem, T0 = float(u.spy.loc[asof]), (t1 - asof).days / 365.0, (t1 - t0).days / 365.0
    want = 0.0
    for l in rec.legs:
        if l.kind != "cboe":
            continue
        dd = 0.0
        for kind, kk, sg_ in CBOE_LEGS[l.ticker]:
            K = Backtest._cboe_strike(kk, l.S0, l.iv, T0, 0.0)
            K = round(K / S0 * S0)   # the ticket trades the listed (whole-dollar) strike
            dd += sg_ * float(bs.put_delta(S, K, Trem, l.iv, 0.0, 0.0) if kind == "put" else bs.call_delta(S, K, Trem, l.iv * 0.9, 0.0, 0.0))
        want -= (-l.units) * dd   # engine: dollar delta (-units) x dd x S, hedge = -dollar delta / S
    assert spy.keys() == {"F"}                    # F hedges only its index legs; the stock put is left alone
    assert np.isclose(spy["F"], want, rtol=1e-9)
