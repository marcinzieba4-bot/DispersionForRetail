"""A convex defensive sleeve: what pays most when SPX falls, per unit of carry it costs.

Candidates are built from the dispersion sleeve's own parts (single-name puts, the index put via real Cboe
legs, the correlation gates) and benchmarked against two real-priced tail hedges (PPUT: long SPX 5% OTM put;
VXTH: 30-delta VIX calls), and against the classic dispersion trade (long single-name OTM strangles, short the
XSP ATM straddle from real PUT and BXM prices), put-spread dispersion (single-name 25/10 spreads against the XSP 25/10
spread), delta-hedged long and short correlation, and single-name puts with only the XSP side delta-hedged. Production settings: vol-path marks, third-Friday cycle, realistic retail costs,
complete cycles through END. Every candidate at 1x fixed notional ($1M on $1M), ex cash, so P&L is additive and
can be rescaled to a common cost budget.

Writes results/convex_legs_VOLVUE.csv (daily $ P&L per candidate), results/convex_VOLVUE.csv and results/convex.txt."""
import sys, argparse, multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np, pandas as pd
from dispersion import config
from dispersion.backtest import metrics
from dispersion.backtest.engine import Backtest, third_fridays
from dispersion.data.universe import load_universe
from dispersion.data import rates as R
from dispersion.data.cboe import cboe_index, sp500_tr
from dispersion.data.volvue import VolVueIV, CACHE_FILE
from dispersion.data.paths import RESULTS
from dispersion.signals import build_signals

ap = argparse.ArgumentParser(); ap.add_argument("--report-only", action="store_true"); args = ap.parse_args()
END = "2026-11-20"   # last complete third-Friday cycle in the data
LEGS = RESULTS / "convex_legs_VOLVUE.csv"
BASE = dict(cycle="third_friday", dividends=True, fixed_notional=True, equity=1e6, cash_yield=False, costs=config.REALISTIC_SPY,
            vol_path_marks=True, end=END)
PUTS = dict(singles_structure="put", short_wing_delta=None, index_notional_scale=0.0, hedge_freq=None)
LONGCOR = dict(index_legs=(("RXM", -1, 1.0), ("BXMD", -1, 1.0)), singles_structure="put", short_wing_delta=None, singles_sign=-1,
               single_put_delta=25, single_put_iv_mult=1.05, hedge_scope="split", hedge_freq="W")
# classic dispersion (short correlation): long single-name OTM strangles, short the XSP/SPX ATM straddle at real Cboe prices
# (PUT index - cash = short ATM put, BXM - S&P 500 TR = short ATM call; both monthly, third Friday, held to expiry)
DISP = dict(singles_structure="wings", long_delta=25, single_put_delta=25, short_wing_delta=None, single_put_iv_mult=1.05,
            iv_mult_long=1.0, index_legs=(("PUT", +1, 1.0), ("BXM", +1, 1.0)), hedge_scope="book")
# put-spread dispersion: long single-name 25/10 put spreads, short the XSP 25/10 put spread. Index 25d put: real Cboe
# (RXM + BXMD, as the production put wing); index 10d put: model, iv_put_30 x 1.29 = SPY IV at the engine's 10d strike
# on the live chain (Dec 2026; 25d 1.15x). Single-name IVs: time-varying skew fits (25d and 10d) from the live chain.
PSD = dict(singles_structure="put", short_wing_delta=None, single_put_delta=25, single_put_short_delta=10,
           single_put_iv_mult=1.05, single_put_skew_fit=(0.006, 0.17), single_put_wing_iv_mult=1.135,
           single_put_wing_skew_fit=(0.045, 0.60), index_legs=(("RXM", +1, 1.0), ("BXMD", +1, 1.0)),
           put_delta=10, put_iv_mult=1.29, put_notional_scale=1.0, hedge_freq=None, hedge_scope="book")
# long single-name 25d puts left unhedged, the short XSP 25d put (real RXM + BXMD) delta-hedged with SPY
PWX = dict(singles_structure="put", short_wing_delta=None, single_put_delta=25, single_put_iv_mult=1.05, single_put_skew_fit=(0.006, 0.17),
           index_legs=(("RXM", +1, 1.0), ("BXMD", +1, 1.0)), hedge_freq="D", hedge_scope="index")
VARIANTS = {   # name: (overrides, mask)
    "single 25d puts, unhedged": ({**PUTS, "single_put_delta": 25, "single_put_iv_mult": 1.05}, "ALL"),
    "single 10d puts, unhedged": ({**PUTS, "single_put_delta": 10, "single_put_iv_mult": 1.10}, "ALL"),
    "single 10d puts, unhedged, IV x1.20": ({**PUTS, "single_put_delta": 10, "single_put_iv_mult": 1.20}, "ALL"),
    "single 10d puts, unhedged, time-varying skew": ({**PUTS, "single_put_delta": 10, "single_put_iv_mult": 1.135, "single_put_skew_fit": (0.045, 0.60)}, "ALL"),
    "single 5d puts, unhedged": ({**PUTS, "single_put_delta": 5, "single_put_iv_mult": 1.15}, "ALL"),
    "single 25d puts, delta-hedged": ({**PUTS, "single_put_delta": 25, "single_put_iv_mult": 1.05, "hedge_freq": "W", "hedge_scope": "split"}, "ALL"),
    "single 2x10d / 1x25d backspread, unhedged": ({**PUTS, "single_put_delta": 10, "single_put_iv_mult": 1.10, "single_put_short_delta": 25,
                                                   "single_put_wing_iv_mult": 1.05, "single_put_short_ratio": 0.5}, "ALL"),
    "single 10d puts, unhedged, VIX<20 entries only": ({**PUTS, "single_put_delta": 10, "single_put_iv_mult": 1.10}, "CALM"),
    "long correlation in corr-lo (long idx 25d put, short single 25d puts, hedged)": (LONGCOR, "LO"),
    "long correlation always": (LONGCOR, "ALL"),
    "SPX 5% OTM put (PPUT, real), unhedged": (dict(singles_scale=0.0, index_legs=(("PPUT", +1, 1.0),), hedge_freq=None), "ALL"),
    "SPX 5% OTM put, entry-IV sizing (cap 1)": (dict(singles_scale=0.0, index_legs=(("PPUT", +1, 1.0),), hedge_freq=None, iv_budget=True), "ALL"),
    "SPX 5% OTM put, entry-IV sizing (cap 2)": (dict(singles_scale=0.0, index_legs=(("PPUT", +1, 1.0),), hedge_freq=None, iv_budget=True, iv_budget_cap=2.0), "ALL"),
    "short corr: long single 25d strangles, short XSP ATM straddle, unhedged": ({**DISP, "hedge_freq": None}, "ALL"),
    "short corr: long single 25d strangles, short XSP ATM straddle, delta-hedged": ({**DISP, "hedge_freq": "W"}, "ALL"),
    "short corr: same, vega-matched (index x0.80), delta-hedged": ({**DISP, "hedge_freq": "W", "index_notional_scale": 0.80}, "ALL"),
    "short corr: long single 10d strangles, short XSP ATM straddle, vega-matched (x0.44), delta-hedged":
        ({**DISP, "long_delta": 10, "single_put_delta": 10, "single_put_iv_mult": 1.135, "single_put_skew_fit": (0.045, 0.60),
          "hedge_freq": "W", "index_notional_scale": 0.44}, "ALL"),
    "put-spread disp: long single 25/10 spreads, short XSP 25/10 spread, 1:1": (PSD, "ALL"),
    "put-spread disp: same, XSP side 0.5x": ({**PSD, "index_notional_scale": 0.5, "put_notional_scale": 0.5}, "ALL"),
    "put-spread disp: same, XSP side 1.5x": ({**PSD, "index_notional_scale": 1.5, "put_notional_scale": 1.5}, "ALL"),
    "put-spread disp: same, 1:1, high-correlation entries only": (PSD, "HI"),
    "put-spread disp: same, 1:1, delta-hedged": ({**PSD, "hedge_freq": "W"}, "ALL"),
    "put-spread disp: same, 1:1, XSP 10d IV x1.20": ({**PSD, "put_iv_mult": 1.20}, "ALL"),
    "put-spread disp: same, 1:1, XSP 10d IV x1.40": ({**PSD, "put_iv_mult": 1.40}, "ALL"),
    "put-spread disp: same, 1:1, single 10d IV 0.045 lower": ({**PSD, "single_put_wing_skew_fit": (0.0, 0.60)}, "ALL"),
    "put-spread long corr: short single 25/10 spreads, long XSP 25/10 spread, 1:1":
        ({**PSD, "singles_sign": -1, "index_legs": (("RXM", -1, 1.0), ("BXMD", -1, 1.0)), "put_delta": None,
          "short_put_delta": 10, "short_put_iv_mult": 1.29}, "ALL"),
    "put-spread disp: same, 1:1, delta-hedged daily": ({**PSD, "hedge_freq": "D"}, "ALL"),
    "put-spread disp: same, XSP side 0.5x, delta-hedged": ({**PSD, "index_notional_scale": 0.5, "put_notional_scale": 0.5, "hedge_freq": "W"}, "ALL"),
    "textbook dispersion: long single ATM straddles, short XSP ATM straddle, delta-hedged daily":
        (dict(singles_structure="straddle", index_legs=(("PUT", +1, 1.0), ("BXM", +1, 1.0)), hedge_freq="D", hedge_scope="book"), "ALL"),
    "long corr: long XSP ATM straddle, short single ATM straddles, delta-hedged daily":
        (dict(singles_structure="straddle", singles_sign=-1, index_legs=(("PUT", -1, 1.0), ("BXM", -1, 1.0)), hedge_freq="D", hedge_scope="book"), "ALL"),
    "long corr: same, XSP side 1.5x, delta-hedged daily":
        (dict(singles_structure="straddle", singles_sign=-1, index_legs=(("PUT", -1, 1.0), ("BXM", -1, 1.0)), index_notional_scale=1.5,
              hedge_freq="D", hedge_scope="book"), "ALL"),
    # only the XSP side delta-hedged (hedge_scope "index": index legs hedged with SPY, single-name legs left unhedged)
    "XSP-hedged: long single 25d puts, short XSP 25d put hedged daily, 1:1": (PWX, "ALL"),
    "XSP-hedged: same, XSP hedged weekly": ({**PWX, "hedge_freq": "W"}, "ALL"),
    "XSP-hedged: same, XSP side 2x, hedged daily": ({**PWX, "index_notional_scale": 2.0}, "ALL"),
    "XSP-hedged: long single 25d puts, short XSP ATM put hedged daily, 1:1": ({**PWX, "index_legs": (("PUT", +1, 1.0),)}, "ALL"),
    "XSP-hedged: long single 25/10 spreads, short XSP 25/10 spread hedged daily, 1:1": ({**PSD, "hedge_freq": "D", "hedge_scope": "index"}, "ALL"),
    "XSP-hedged: same spreads, XSP hedged weekly": ({**PSD, "hedge_freq": "W", "hedge_scope": "index"}, "ALL"),
    **{f"XSP-hedged: same, XSP hedged weekly, hedge day +{o}": ({**PWX, "hedge_freq": "W", "hedge_offset": o}, "ALL") for o in (1, 2, 3, 4)},
    "XSP-hedged: same, XSP side 2x, hedged weekly": ({**PWX, "index_notional_scale": 2.0, "hedge_freq": "W"}, "ALL"),
    "leg: short XSP 25d put alone, hedged daily": ({**PWX, "singles_scale": 0.0}, "ALL"),
    "leg: short XSP 25d put alone, hedged weekly": ({**PWX, "singles_scale": 0.0, "hedge_freq": "W"}, "ALL"),
    "leg: short XSP ATM put alone, hedged daily": ({**PWX, "singles_scale": 0.0, "index_legs": (("PUT", +1, 1.0),)}, "ALL"),
    "leg: short XSP 25/10 put spread alone, hedged daily": ({**PSD, "singles_scale": 0.0, "hedge_freq": "D", "hedge_scope": "index"}, "ALL"),
    "leg: long single 25d puts alone, skew-fit": ({**PWX, "index_notional_scale": 0.0}, "ALL"),
    "leg: long single 25/10 put spreads alone": ({**PSD, "index_notional_scale": 0.0, "put_notional_scale": 0.0}, "ALL"),
    "leg: short XSP 25/10 put spread alone": ({**PSD, "singles_scale": 0.0}, "ALL"),
    "check: short XSP 25d put, real (RXM + BXMD)": (dict(singles_scale=0.0, index_legs=(("RXM", +1, 1.0), ("BXMD", +1, 1.0)), hedge_freq=None), "ALL"),
    "check: short XSP 25d put, model x1.15": (dict(singles_scale=0.0, index_notional_scale=0.0, short_put_delta=25, short_put_iv_mult=1.15,
                                                    hedge_freq=None), "ALL"),
}
_G = {}


def _run(name):
    kw, mask = VARIANTS[name]
    res = Backtest(config.StrategyConfig(**{**BASE, **kw, "trade_mask": _G["masks"][mask]}), _G["uni"], _G["iv"]).run()
    return name, res.equity.ffill() - 1e6


if not args.report_only:
    iv_long = pd.read_parquet(CACHE_FILE); iv_long["date"] = pd.to_datetime(iv_long["date"])
    print("IV cache through", iv_long["date"].max().date(), "(extend with scripts/run_defensive.py or monthly_run.py)", flush=True)
    uni = load_universe(); iv = VolVueIV("iv_call_30", long_df=iv_long)
    sig = build_signals(uni, iv)
    b = sig.bcor.rolling(5).mean(); v = sig.vix.rolling(5).mean()
    LO = ((b < 0.30) & (v < 0.20)).shift(1).fillna(False).astype(bool); CALM = (v < 0.20).shift(1).fillna(False).astype(bool)
    HI = (b.rolling(504, min_periods=250).rank(pct=True) > 0.75).shift(1).fillna(False).astype(bool)   # the put wing's gate
    _G.update(uni=uni, iv=iv, masks={"ALL": None, "LO": LO, "CALM": CALM, "HI": HI})
    old = pd.read_csv(LEGS, index_col=0, parse_dates=True) if LEGS.exists() else pd.DataFrame()
    todo = [k for k in VARIANTS if k not in old.columns]; print("to run:", len(todo), flush=True)
    new = {}
    with ProcessPoolExecutor(max_workers=4, mp_context=mp.get_context("fork")) as ex:
        for name, pnl in ex.map(_run, todo):
            new[name] = pnl; print(f"{name}: total ${pnl.iloc[-1]:,.0f}", flush=True)
    days = old.index if len(old) else next(iter(new.values())).index
    L = pd.DataFrame({**{k: old[k] for k in old.columns if k in VARIANTS}, **{k: s.reindex(days).ffill().fillna(0.0) for k, s in new.items()}})
    L[[k for k in VARIANTS]].to_csv(LEGS); print("legs written through", days[-1].date(), flush=True)

# ---------------------------------------------------------------- report
L = pd.read_csv(LEGS, index_col=0, parse_dates=True).loc[:END]; days = L.index
# real VIX-call overlay: VXTH minus the S&P 500 total return it holds, on $1M
vx = cboe_index("VXTH").reindex(days).ffill(); tr = sp500_tr().reindex(days).ffill()
L["VIX 30d calls (VXTH - SPTR, real)"] = (1e6 * (vx.pct_change() - tr.pct_change()).fillna(0.0)).cumsum()
# the XSP ATM straddle seller on its own, real: PUT minus its T-bill collateral, BXM minus the S&P 500 TR it holds
from dispersion.data.cboe import short_call_pnl_panel
for nm, ix in (("short XSP ATM put alone (PUT - cash, real)", "PUT"), ("short XSP ATM call alone (BXM - SPTR, real)", "BXM")):
    pp = short_call_pnl_panel(ix, days); L[nm] = (1e6 * (pp["idx"].pct_change() - pp["tr"].pct_change()).fillna(0.0)).cumsum()
# the current dispersion sleeve's wings at 1x, for reference
D = pd.read_csv(RESULTS / "defensive_legs_VOLVUE.csv", index_col=0, parse_dates=True).reindex(days).ffill().fillna(0.0)
L["current sleeve wings (PW + CO + EV), 1x"] = D["PW base (notional = vega-neutral)"] + D["CO base"] + D["EV base (short straddles)"]
spy = load_universe().spy.reindex(days).ffill() if not _G else _G["uni"].spy.reindex(days).ffill()
yrs = (days[-1] - days[0]).days / 365.25
sm = spy.resample("ME").last().pct_change().dropna()
EPIS = [("GFC", "2007-10-09", "2009-03-09"), ("Sep-Nov 2008", "2008-09-19", "2008-11-20"), ("Flash crash 2010", "2010-04-23", "2010-07-02"),
        ("Aug 2011", "2011-07-22", "2011-10-03"), ("Q4 2018", "2018-09-20", "2018-12-24"), ("Covid", "2020-02-19", "2020-03-23"),
        ("Bear 2022", "2022-01-03", "2022-10-12"), ("Aug 2024", "2024-07-16", "2024-08-05"), ("Tariffs 2025", "2025-02-19", "2025-04-08")]


def hedge_stats(p, scale=1.0):
    """p: cumulative $ P&L on $1M; returns % of equity, additive."""
    p = p * scale
    m = (p.resample("ME").last().diff().fillna(p.resample("ME").last().iloc[:1]) / 1e4).reindex(sm.index).fillna(0.0)
    up, dn = sm > 0, sm < 0
    worst10 = sm.nsmallest(10).index
    eq = 1 + p / 1e6
    out = dict(carry_yr=float(p.iloc[-1] / 1e4 / yrs), vol=float(m.std() * np.sqrt(12)), corr_spx=float(np.corrcoef(m, sm)[0, 1]),
               up_months=float(m[up].mean()), down_months=float(m[dn].mean()), spx_down5=float(m[sm < -0.05].mean()),
               spx_worst10=float(m[worst10].mean()), down_beta=float(np.polyfit(sm[dn], m[dn], 1)[0]), up_beta=float(np.polyfit(sm[up], m[up], 1)[0]),
               maxdd=float((eq / eq.cummax() - 1).min() * 100))
    for n, a, b in EPIS:
        out[n] = float((p.loc[:b].iloc[-1] - p.loc[:a].iloc[-1]) / 1e4)
    return out


BUDGET = 3.0   # % of equity per year spent on the hedge, ex cash (cash yield ~1.4%/yr on average 2007-2026 offsets part)
rows, rows_n = {}, {}
for k in L.columns:
    h = hedge_stats(L[k]); rows[k] = h
    sc = BUDGET / -h["carry_yr"] if h["carry_yr"] < -0.05 and not k.startswith("short XSP ATM") else np.nan   # components, not hedges
    rows_n[k] = dict(scale=sc, **(hedge_stats(L[k], sc) if np.isfinite(sc) else {}))
T, Tn = pd.DataFrame(rows).T, pd.DataFrame(rows_n).T
spx_ep = {n: float((spy.loc[:b].iloc[-1] / spy.loc[:a].iloc[-1] - 1) * 100) for n, a, b in EPIS}
ep_cols = [n for n, _, _ in EPIS]
Tn["episodes total"] = Tn[ep_cols].sum(axis=1)

# hedge value: 100% SPY + the hedge at the budget, rebalanced monthly (cash on the hedge's equity is the SPY holding itself)
def spy_plus(p, scale):
    r = spy.pct_change().fillna(0.0) + (p * scale).diff().fillna(0.0) / 1e6
    e = (1 + r).cumprod(); s = metrics.summary(e, spy)
    return dict(cagr=s["cagr"] * 100, vol=s["vol"] * 100, maxdd=s["maxdd"] * 100, worst_month=s["worst_month"] * 100, calmar=s["calmar"], sharpe=s["sharpe"])
SP = {"SPY alone": spy_plus(L.iloc[:, 0] * 0, 0)}
for k in L.columns:
    if np.isfinite(Tn.loc[k, "scale"]):
        SP[f"SPY + {k}"] = spy_plus(L[k], Tn.loc[k, "scale"])
SP = pd.DataFrame(SP).T

T.to_csv(RESULTS / "convex_VOLVUE.csv"); Tn.to_csv(RESULTS / "convex_budget_VOLVUE.csv"); SP.to_csv(RESULTS / "convex_spy_plus_VOLVUE.csv")
pd.set_option("display.width", 260); pd.set_option("display.max_columns", 40); pd.set_option("display.max_colwidth", 60)
with open(RESULTS / "convex.txt", "w") as f:
    f.write(f"Convex defensive sleeve candidates, {days[0].date()} .. {days[-1].date()}, % of equity, ex cash\n\n")
    f.write("SPX over the windows: " + ", ".join(f"{n} {v:+.0f}%" for n, v in spx_ep.items()) + "\n\n")
    f.write("At 1x notional ($1M on $1M):\n" + T.round(2).to_string() + "\n\n")
    f.write(f"Scaled to the same cost: {BUDGET:.0f}% of equity per year ex cash:\n" + Tn.round(2).to_string() + "\n\n")
    f.write(f"100% SPY + each hedge at {BUDGET:.0f}%/yr:\n" + SP.round(2).to_string() + "\n")
print(open(RESULTS / "convex.txt").read())

# ---------------------------------------------------------------- the convex sleeve: proposals, compounded per cycle with cash on equity
rf = R.fedfunds_daily(days); cash_acc = (1 + rf / 252.0).cumprod()
ent = [d for d in third_fridays(days) if d >= days[0]] + ([days[-1]] if days[-1] > third_fridays(days)[-1] else [])


def equity(parts):
    E = 1e6; out = pd.Series(np.nan, index=days); out.iloc[0] = E
    for a, b in zip(ent[:-1], ent[1:]):
        c = cash_acc.loc[a:b]; seg = E * (c / c.iloc[0])
        for w, p in parts:
            q = p.loc[a:b]; seg = seg + w * E / 1e6 * (q - q.iloc[0])
        out.loc[a:b] = seg.values; E = float(seg.iloc[-1])
    return out.ffill()


PUT = "SPX 5% OTM put (PPUT, real), unhedged"
WINGS_NOW = D["PW base (notional = vega-neutral)"] + D["CO base"] + D["EV base (short straddles)"]
WINGS_DEF = D["PW entry-IV sizing"] + D["CO base"] + D["EV off in corr-lo"]   # the defensive wings from run_defensive.py
# long single-name 25d puts unhedged + short XSP 25d put delta-hedged weekly; the mean of the five hedge-day phases,
# i.e. a fifth of the hedge rebalanced every day, so no single weekday's luck drives the result
XWK = sum(L[k] for k in ["XSP-hedged: same, XSP hedged weekly"] + [f"XSP-hedged: same, XSP hedged weekly, hedge day +{o}" for o in (1, 2, 3, 4)]) / 5.0
PROPOSALS = {
    "current sleeve (wings at 3.75x)": [(3.75, WINGS_NOW)],
    "A: SPX 5% OTM puts, 1x notional": [(1.0, L[PUT])],
    "B: puts 1x + current wings 1x": [(1.0, L[PUT]), (1.0, WINGS_NOW)],
    "C: puts 1x + defensive wings 1x": [(1.0, L[PUT]), (1.0, WINGS_DEF)],
    "D: puts 1.5x + defensive wings 1x": [(1.5, L[PUT]), (1.0, WINGS_DEF)],
    "E: puts 2x + defensive wings 2x": [(2.0, L[PUT]), (2.0, WINGS_DEF)],
    "F: single puts + XSP put hedged weekly (staggered), 1x": [(1.0, XWK)],
    "G: F at 2x": [(2.0, XWK)],
    "H: F 1x + defensive wings 1x": [(1.0, XWK), (1.0, WINGS_DEF)],
    "I: F 2x + defensive wings 1x": [(2.0, XWK), (1.0, WINGS_DEF)],
}
spy_m = metrics.monthly_returns(spy); P, Y, EQ = {}, {}, {}
for n, parts in PROPOSALS.items():
    e = equity(parts); s = metrics.summary(e, spy); EQ[n] = e; mr = metrics.monthly_returns(e); j = mr.index.intersection(spy_m.index)
    x, sx = mr[j], spy_m[j]
    row = dict(cagr=s["cagr"] * 100, vol=s["vol"] * 100, maxdd=s["maxdd"] * 100, worst_month=s["worst_month"] * 100, best_month=s["best_month"] * 100,
               corr_spx=float(np.corrcoef(x, sx)[0, 1]), spx_up=float(x[sx > 0].mean() * 100), spx_down=float(x[sx < 0].mean() * 100),
               spx_down5=float(x[sx < -0.05].mean() * 100), spx_worst10=float(x[sx.nsmallest(10).index].mean() * 100),
               hit_spx_down5=float((x[sx < -0.05] > 0).mean() * 100))
    for en, a, b in EPIS:
        row[en] = float((e.loc[:b].iloc[-1] / e.loc[:a].iloc[-1] - 1) * 100)
    over = sum(w * p for w, p in parts)
    r = spy.pct_change().fillna(0.0) + over.diff().fillna(0.0) / 1e6; es = (1 + r).cumprod(); ss = metrics.summary(es, spy)
    row.update({"SPY+ cagr": ss["cagr"] * 100, "SPY+ maxdd": ss["maxdd"] * 100, "SPY+ worst_month": ss["worst_month"] * 100})
    P[n] = row; Y[n] = {int(k): float(v) * 100 for k, v in metrics.yearly(e).items()}
P, Y = pd.DataFrame(P).T, pd.DataFrame(Y).T
Y.loc["SPY"] = {int(k): float(v) * 100 for k, v in metrics.yearly(spy).items()}
P.to_csv(RESULTS / "convex_sleeve_VOLVUE.csv"); Y.to_csv(RESULTS / "convex_sleeve_years_VOLVUE.csv")
pd.DataFrame(EQ).to_csv(RESULTS / "convex_sleeve_equity_VOLVUE.csv")   # daily equity of each sleeve, $1M start (for run_sleeve_mix.py)
with open(RESULTS / "convex.txt", "a") as f:
    f.write("\nConvex sleeve proposals (cash on equity, compounded per cycle; 'SPY+' = 100% SPY with the sleeve overlaid):\n"
            + P.round(2).to_string() + "\n\nYearly, %:\n" + Y.round(1).to_string() + "\n")
print(P.round(2).to_string()); print(Y.round(1).to_string())
