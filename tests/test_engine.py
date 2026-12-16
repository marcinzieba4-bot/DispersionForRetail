"""Engine test on synthetic data: a 3-name universe with lognormal paths. The
check is accounting consistency (no leaks), not performance."""
import numpy as np
import pandas as pd

from dispersion import config
from dispersion.backtest import metrics
from dispersion.backtest.engine import Backtest
from dispersion.data.iv import IVProvider
from dispersion.data.universe import Universe


class FlatIV(IVProvider):
    name = "flat"

    def __init__(self, cols, idx):
        self._p = pd.DataFrame(0.30, index=idx, columns=cols)
        self._p["SPY"] = 0.18

    def panel(self):
        return self._p


def make_universe(seed=0, days=800):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2019-01-01", periods=days)
    cols = [f"N{i}" for i in range(16)]
    r = rng.normal(0, 0.30 / np.sqrt(252), (days, len(cols)))
    px = pd.DataFrame(100 * np.exp(np.cumsum(r, 0)), index=idx, columns=cols)
    spy = pd.Series(300 * np.exp(np.cumsum(rng.normal(0, 0.18 / np.sqrt(252), days))), index=idx)
    vol = pd.DataFrame(1e6, index=idx, columns=cols)
    sh = pd.DataFrame(1e9, index=idx, columns=cols)
    u = Universe(px, px, vol, sh, spy, members_fn=lambda d: cols, liq_window=60)
    return u, FlatIV(cols, idx)


def test_engine_runs_and_accounts(monkeypatch):
    u, iv = make_universe()
    monkeypatch.setattr("dispersion.backtest.engine.R.fedfunds_daily", lambda idx: pd.Series(0.0, index=idx))
    cfg = config.StrategyConfig(leverage=1, start="2020-03-31", end="2021-12-31", cash_yield=False, n_names=16)
    res = Backtest(cfg, u, iv).run()
    assert len(res.months) >= 18
    m = res.months[0]
    assert len(m.legs) == 2 * 16 + 1                 # 16 verticals + naked index
    long_notional = sum(l.units * l.S0 for l in m.legs if l.units > 0 and not l.is_index)
    idx_notional = -sum(l.units * l.S0 for l in m.legs if l.is_index)
    assert abs(long_notional - 0.9 * m.equity_in) < 1e-6
    assert abs(idx_notional - long_notional) < 1e-6   # notional matched
    assert res.equity.notna().all() and (res.equity > 0).all()
    st = metrics.summary(res.equity, u.spy)
    assert np.isfinite(st["sharpe"]) and st["maxdd"] <= 0


def test_leverage_scales_pnl(monkeypatch):
    u, iv = make_universe()
    monkeypatch.setattr("dispersion.backtest.engine.R.fedfunds_daily", lambda idx: pd.Series(0.0, index=idx))
    # commissions are capped per leg (not linear in L), so test with spread-only costs
    nocomm = config.CostModel("nocomm", commission_open=0.0)
    kw = dict(start="2020-03-31", end="2020-12-31", cash_yield=False, n_names=16, hedge_freq=None, costs=nocomm)
    r1 = Backtest(config.StrategyConfig(leverage=1, **kw), u, iv).run()
    r3 = Backtest(config.StrategyConfig(leverage=3, **kw), u, iv).run()
    m1 = metrics.monthly_returns(r1.equity)
    m3 = metrics.monthly_returns(r3.equity)
    assert np.allclose(m3.values, 3 * m1.values, rtol=1e-6, atol=1e-9)


def test_regt_wing_and_rotating_half(monkeypatch):
    u, iv = make_universe()
    monkeypatch.setattr("dispersion.backtest.engine.R.fedfunds_daily", lambda idx: pd.Series(0.0, index=idx))
    cfg = config.StrategyConfig(leverage=5, start="2020-03-31", end="2020-09-30", index_wing_delta=1,
                                rotating_half=True, n_names=16, cash_yield=False)
    res = Backtest(cfg, u, iv).run()
    m0, m1 = res.months[0], res.months[1]
    # odd liquidity ranks one month, even ranks the next (rotation is by rank)
    assert m0.names == u.tradable(m0.entry)[0::2][:8]
    assert m1.names == u.tradable(m1.entry)[1::2][:8]
    assert sum(1 for l in m0.legs if l.is_index) == 2
    wing = [l for l in m0.legs if l.is_index and l.units > 0][0]
    assert wing.bucket == 1 and wing.K > [l for l in m0.legs if l.is_index and l.units < 0][0].K


# ---------------------------------------------------------------- defensive variants
def _cfg(**kw):
    base = dict(leverage=1, start="2020-03-31", end="2020-09-30", cash_yield=False, n_names=16)
    return config.StrategyConfig(**{**base, **kw})


def test_gamma_mode_sizes_index_by_iv_ratio(monkeypatch):
    u, iv = make_universe()
    monkeypatch.setattr("dispersion.backtest.engine.R.fedfunds_daily", lambda idx: pd.Series(0.0, index=idx))
    m = Backtest(_cfg(singles_structure="put", short_wing_delta=None, single_put_iv_mult=1.05,
                      index_notional_mode="gamma"), u, iv).run().months[0]
    longs = sum(l.units * l.S0 for l in m.legs if not l.is_index and l.kind == "put")
    idx = -sum(l.units * l.S0 for l in m.legs if l.is_index)
    # flat IVs, no put panel: index leg at 0.18 x 1.16, singles' long puts at 0.30 x 1.05
    assert abs(idx / longs - 0.18 * 1.16 / (0.30 * 1.05)) < 1e-9


def test_single_put_spread_adds_short_wing_and_keeps_index_on_long_leg(monkeypatch):
    u, iv = make_universe()
    monkeypatch.setattr("dispersion.backtest.engine.R.fedfunds_daily", lambda idx: pd.Series(0.0, index=idx))
    plain = Backtest(_cfg(singles_structure="put", short_wing_delta=None), u, iv).run().months[0]
    spread = Backtest(_cfg(singles_structure="put", short_wing_delta=None, single_put_short_delta=10), u, iv).run().months[0]
    puts = [l for l in spread.legs if not l.is_index and l.kind == "put"]
    assert sum(l.bucket == 10 and l.units < 0 for l in puts) == 16 and sum(l.bucket == 25 and l.units > 0 for l in puts) == 16
    for a, b in zip([l for l in puts if l.bucket == 25], [l for l in puts if l.bucket == 10]):
        assert b.K < a.K and b.premium < a.premium
    idx_p = -sum(l.units * l.S0 for l in plain.legs if l.is_index); idx_s = -sum(l.units * l.S0 for l in spread.legs if l.is_index)
    assert abs(idx_p - idx_s) < 1e-6
    assert spread.net_premium < plain.net_premium


def test_iron_fly_wings_on_short_straddles(monkeypatch):
    u, iv = make_universe()
    monkeypatch.setattr("dispersion.backtest.engine.R.fedfunds_daily", lambda idx: pd.Series(0.0, index=idx))
    kw = dict(singles_structure="straddle", singles_sign=-1, index_notional_scale=0.0, hedge_scope="book")
    st = Backtest(_cfg(**kw), u, iv).run()
    fly = Backtest(_cfg(straddle_wing_delta=10, **kw), u, iv).run()
    legs = [l for l in fly.months[0].legs if not l.is_index]
    wings = [l for l in legs if l.bucket == 10]
    assert len(wings) == 32 and all(l.units > 0 for l in wings) and all(l.units < 0 for l in legs if l.bucket == 50)
    assert fly.months[0].net_premium > st.months[0].net_premium   # less credit than the bare straddle
    assert fly.equity.notna().all()


def test_iv_budget_shrinks_book_when_iv_is_high(monkeypatch):
    u, iv = make_universe()
    monkeypatch.setattr("dispersion.backtest.engine.R.fedfunds_daily", lambda idx: pd.Series(0.0, index=idx))
    iv._p.loc[iv._p.index >= "2020-06-01", "SPY"] = 0.36          # SPY IV doubles
    res = Backtest(_cfg(iv_budget=True, end="2020-12-31"), u, iv).run()
    sc = {m.entry: m.size_scale for m in res.months}
    assert all(abs(s - 1.0) < 1e-12 for d, s in sc.items() if d < pd.Timestamp("2020-06-01"))
    assert all(abs(s - 0.5) < 1e-12 for d, s in sc.items() if d >= pd.Timestamp("2020-06-01"))
    m = [m for m in res.months if m.entry >= pd.Timestamp("2020-06-01")][0]
    assert abs(sum(l.units * l.S0 for l in m.legs if l.units > 0 and not l.is_index) - 0.5 * 0.9 * m.equity_in) < 1e-6


def test_iv_budget_threshold_keeps_full_size_below_it(monkeypatch):
    u, iv = make_universe()
    monkeypatch.setattr("dispersion.backtest.engine.R.fedfunds_daily", lambda idx: pd.Series(0.0, index=idx))
    iv._p.loc[iv._p.index >= "2020-06-01", "SPY"] = 0.36          # median / IV = 0.5 after June
    after = lambda res: [m.size_scale for m in res.months if m.entry >= pd.Timestamp("2020-06-01")]
    assert all(abs(s - 1.0) < 1e-12 for s in after(Backtest(_cfg(iv_budget=True, iv_budget_threshold=0.4, end="2020-12-31"), u, iv).run()))
    assert all(abs(s - 0.5) < 1e-12 for s in after(Backtest(_cfg(iv_budget=True, iv_budget_threshold=0.6, end="2020-12-31"), u, iv).run()))


def test_single_put_backspread_ratio(monkeypatch):
    u, iv = make_universe()
    monkeypatch.setattr("dispersion.backtest.engine.R.fedfunds_daily", lambda idx: pd.Series(0.0, index=idx))
    m = Backtest(_cfg(singles_structure="put", short_wing_delta=None, single_put_delta=10, single_put_short_delta=25,
                      single_put_short_ratio=0.5, index_notional_scale=0.0, hedge_freq=None), u, iv).run().months[0]
    puts = [l for l in m.legs if not l.is_index and l.kind == "put"]
    lo, sh = [l for l in puts if l.bucket == 10], [l for l in puts if l.bucket == 25]
    assert len(lo) == len(sh) == 16
    for a, b in zip(lo, sh):
        assert a.units > 0 and abs(b.units + 0.5 * a.units) < 1e-9 and a.K < b.K


def test_single_put_skew_fit_prices_off_name_skew(monkeypatch):
    u, iv = make_universe()
    monkeypatch.setattr("dispersion.backtest.engine.R.fedfunds_daily", lambda idx: pd.Series(0.0, index=idx))

    class SkewIV(FlatIV):
        def field_panel(self, field):
            p = self._p * 100.0
            if field == "iv_skew_30":
                return p * 0.10            # skew / ATM = 0.10 for every name
            return p
    siv = SkewIV(list(iv._p.columns.drop("SPY")), iv._p.index)
    kw = dict(singles_structure="put", short_wing_delta=None, single_put_delta=10, index_notional_scale=0.0, hedge_freq=None)
    m = Backtest(_cfg(single_put_skew_fit=(0.045, 0.60), **kw), u, siv).run().months[0]
    ivs = {round(l.iv, 10) for l in m.legs if l.kind == "put"}
    assert ivs == {round(0.30 * (1 + 0.045 + 0.06), 10)}
    m0 = Backtest(_cfg(single_put_skew_fit=(0.045, 0.60), **kw), u, iv).run().months[0]   # no skew field: fixed multiplier
    assert {round(l.iv, 10) for l in m0.legs if l.kind == "put"} == {round(0.30 * 1.10, 10)}


def test_single_put_wing_skew_fit_prices_the_short_put(monkeypatch):
    u, iv = make_universe()
    monkeypatch.setattr("dispersion.backtest.engine.R.fedfunds_daily", lambda idx: pd.Series(0.0, index=idx))

    class SkewIV(FlatIV):
        def field_panel(self, field):
            p = self._p * 100.0
            return p * 0.10 if field == "iv_skew_30" else p
    siv = SkewIV(list(iv._p.columns.drop("SPY")), iv._p.index)
    kw = dict(singles_structure="put", short_wing_delta=None, single_put_delta=25, single_put_short_delta=10,
              index_notional_scale=0.0, hedge_freq=None)
    m = Backtest(_cfg(single_put_skew_fit=(0.006, 0.17), single_put_wing_skew_fit=(0.045, 0.60), **kw), u, siv).run().months[0]
    lo = {round(l.iv, 10) for l in m.legs if l.kind == "put" and l.units > 0}
    sh = {round(l.iv, 10) for l in m.legs if l.kind == "put" and l.units < 0}
    assert lo == {round(0.30 * (1 + 0.006 + 0.017), 10)} and sh == {round(0.30 * (1 + 0.045 + 0.06), 10)}
