"""The target portfolio: 80% SPY + 20% T-bills + sleeve H 1x + sleeve C 1x on (portfolio) margin.

H 1x + C 1x = F 1x (single-name 25d puts unhedged + short XSP 25d put delta-hedged weekly) + PPUT 1x (long SPX 5% OTM
put) + the defensive wings 2x (PW entry-IV sizing, CO, EV off in corr-lo), all on the account's notional.

(A) Was 1x + 1x picked by hindsight? The H/C weights are chosen by Calmar on 2007-2016 only and tested on 2017-2026,
    and the other way round; then 5-year blocks.
(B) What account size does it need? Every leg re-run with whole contracts (100 shares per option contract, a name is
    skipped when one contract is more than twice its target notional) at $150k .. $2M, against the continuous model.
    F's whole-contract effect is measured on one hedge phase and added to the five-phase mean used in the sleeve.

Writes results/target_hc.txt, results/target_hc_VOLVUE.csv and results/target_hc_legs_VOLVUE.csv (cached engine runs)."""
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
from dispersion.data.paths import RESULTS

ap = argparse.ArgumentParser(); ap.add_argument("--rerun", action="store_true", help="re-run the engine legs"); args = ap.parse_args()
END = "2026-11-20"
H_, C_ = "H: F 1x + defensive wings 1x", "C: puts 1x + defensive wings 1x"
EQ = pd.read_csv(RESULTS / "convex_sleeve_equity_VOLVUE.csv", index_col=0, parse_dates=True)
days = EQ.index
uni = load_universe(); spy = uni.spy.reindex(days).ffill()
cash = (1 + R.fedfunds_daily(days) / 252.0).cumprod()
ent = [d for d in third_fridays(days) if d >= days[0]] + ([days[-1]] if days[-1] > third_fridays(days)[-1] else [])
if ent[0] != days[0]:
    ent = [days[0]] + ent


def curve(parts, w=0.8):
    """80/20 (w SPY) + sum of k x (sleeve - cash); parts: list of (sleeve equity, k). Rebalanced each cycle."""
    out = pd.Series(np.nan, index=days); E = 1.0
    for t0, t1 in zip(ent[:-1], ent[1:]):
        s, c = spy.loc[t0:t1], cash.loc[t0:t1]
        v = w * s / s.iloc[0] + (1 - w) * c / c.iloc[0]
        for h_, k_ in parts:
            h = h_.loc[t0:t1]; v = v + k_ * (h / h.iloc[0] - c / c.iloc[0])
        v = E * v; out.loc[t0:t1] = v.values; E = float(v.iloc[-1])
    return out.ffill()


def sleeve_from_pnl(q):
    """Sleeve equity per $1 from a daily $-P&L-per-$1 series, compounded per cycle with cash (as run_convex.equity)."""
    out = pd.Series(np.nan, index=days); E = 1.0
    for a, b in zip(ent[:-1], ent[1:]):
        c = cash.loc[a:b]; qq = q.loc[a:b]; seg = E * (c / c.iloc[0] + (qq - qq.iloc[0]))
        out.loc[a:b] = seg.values; E = float(seg.iloc[-1])
    return out.ffill()


def st(e, a=None, b=None):
    e = e.loc[a:b]; e = e / e.iloc[0]; s = metrics.summary(e)
    ex = (metrics.monthly_returns(e) - metrics.monthly_returns(cash.loc[a:b])).dropna()
    return dict(cagr=s["cagr"] * 100, vol=s["vol"] * 100, sharpe=ex.mean() / ex.std() * np.sqrt(12), maxdd=s["maxdd"] * 100, calmar=s["calmar"])


H, C = EQ[H_], EQ[C_]
GRID = [(a, b) for a in np.arange(0, 2.0001, 0.25) for b in np.arange(0, 2.0001, 0.25)]
CUR = {g: curve([(H, g[0]), (C, g[1])]) for g in GRID}
IS, OOS = ("2007-02-01", "2016-12-31"), ("2017-01-01", "2026-11-30")
out = []
out.append("(A) Hindsight check: H/C weights picked by Calmar in one half, tested in the other (80% SPY + 20% T-bills base)\n")
rows = {}
for lab, pick, test in (("picked on 2007-16, tested on 2017-26", IS, OOS), ("picked on 2017-26, tested on 2007-16", OOS, IS)):
    cal = pd.Series({g: st(CUR[g], *pick)["calmar"] for g in GRID}); g = cal.idxmax()
    out.append(f"{lab}: best in the picking half H {g[0]:g}x + C {g[1]:g}x (Calmar {cal[g]:.2f} there)")
    for nm, gg in ((f"picked H {g[0]:g}x + C {g[1]:g}x", g), ("target H 1x + C 1x", (1.0, 1.0)), ("H 1x", (1.0, 0.0)), ("C 1x", (0.0, 1.0)),
                   ("80/20 alone", (0.0, 0.0))):
        r = st(CUR[gg], *test); rows[(lab, nm)] = r
        out.append(f"   tested: {nm:26s} CAGR {r['cagr']:5.2f}%  vol {r['vol']:5.2f}%  Sharpe {r['sharpe']:.2f}  maxDD {r['maxdd']:6.2f}%  Calmar {r['calmar']:.2f}")
    top = cal.sort_values(ascending=False).head(5)
    out.append("   top 5 in the picking half: " + ", ".join(f"H {a:g} + C {b:g} ({v:.2f})" for (a, b), v in top.items()) + "\n")
out.append("Calmar of every blend in each half (rows H, columns C):")
for nm, per in (("2007-16", IS), ("2017-26", OOS)):
    t = pd.Series({g: st(CUR[g], *per)["calmar"] for g in GRID}); t.index = pd.MultiIndex.from_tuples(t.index, names=["H", "C"])
    out.append(f"-- {nm}\n" + t.unstack().round(2).to_string())
BLK = [("2007-02-01", "2011-12-31"), ("2012-01-01", "2016-12-31"), ("2017-01-01", "2021-12-31"), ("2022-01-01", "2026-11-30")]
out.append("\n5-year blocks: CAGR / maxDD / Calmar")
blk = {}
for nm, gg in (("80/20 alone", (0.0, 0.0)), ("H 1x", (1.0, 0.0)), ("C 1x", (0.0, 1.0)), ("target H 1x + C 1x", (1.0, 1.0))):
    cells = []
    for a, b in BLK:
        r = st(CUR[gg], a, b); blk[(nm, a[:4] + "-" + b[2:4])] = r
        cells.append(f"{a[:4]}-{b[2:4]}: {r['cagr']:5.1f}% / {r['maxdd']:6.1f}% / {r['calmar']:.2f}")
    out.append(f"{nm:20s} " + " | ".join(cells))

# ------------------------------------------------------------------ (B) whole contracts by account size
LEGF = RESULTS / "target_hc_legs_VOLVUE.csv"
SIZES = [150e3, 250e3, 500e3, 1e6, 2e6]
B0 = dict(cycle="third_friday", dividends=True, fixed_notional=True, cash_yield=False, costs=config.REALISTIC_SPY, vol_path_marks=True, end=END)
LEGS = {   # name: (overrides, mask, universe, leverage) as in run_convex.py (F0, PPUT) and run_defensive.py (wings)
    "F0": (dict(singles_structure="put", short_wing_delta=None, single_put_delta=25, single_put_iv_mult=1.05, single_put_skew_fit=(0.006, 0.17),
                index_legs=(("RXM", +1, 1.0), ("BXMD", +1, 1.0)), hedge_freq="W", hedge_scope="index"), "ALL", "uni", 1.0),
    "PPUT": (dict(singles_scale=0.0, index_legs=(("PPUT", +1, 1.0),), hedge_freq=None), "ALL", "uni", 1.0),
    "PW": (dict(hedge_scope="split", index_legs=(("RXM", +1, 1.0), ("BXMD", +1, 1.0)), singles_structure="put", short_wing_delta=None,
                single_put_iv_mult=1.05, iv_budget=True), "HI", "uni", 2.0),
    "CO": (dict(hedge_scope="split", index_leg="BXMD", singles_structure="vertical", short_wing_delta=None), "LO", "uni", 2.0),
    "EV": (dict(index_notional_scale=0.0, singles_structure="straddle", singles_sign=-1, term_filter="event_only", n_names=100,
                hedge_scope="book"), "NOT_LO", "uni100", 2.0),
}
_G = {}


def _run(job):
    leg, size = job
    kw, mask, u, lev = LEGS[leg]
    E = size or 1e6
    cfg = config.StrategyConfig(**{**B0, **kw, "equity": E, "leverage": lev, "contract_granularity": size is not None,
                                   "trade_mask": _G["masks"][mask]})
    res = Backtest(cfg, _G[u], _G["iv"]).run()
    on = [m for m in res.months if m.legs]
    names = np.mean([len({l.ticker for l in m.legs if not l.is_index}) for m in on]) if on else 0.0
    ctr = np.mean([sum(abs(l.units) for l in m.legs) / 100.0 for m in on]) if on else 0.0
    return leg, size, (res.equity.ffill() - E) / E, dict(names=names, contracts=ctr, cycles=len(on))


old = pd.read_csv(LEGF, index_col=0, parse_dates=True) if LEGF.exists() and not args.rerun else pd.DataFrame()
INFO_F = RESULTS / "target_hc_leginfo_VOLVUE.csv"
oinfo = pd.read_csv(INFO_F, index_col=0) if INFO_F.exists() and not args.rerun else pd.DataFrame()
key = lambda leg, size: f"{leg}|{'cont' if size is None else int(size)}"
todo = [(lg, s) for lg in LEGS for s in [None] + SIZES if key(lg, s) not in old.columns]
if todo:
    from dispersion.data.volvue import VolVueIV, CACHE_FILE
    from dispersion.signals import build_signals
    iv_long = pd.read_parquet(CACHE_FILE); iv_long["date"] = pd.to_datetime(iv_long["date"])
    iv = VolVueIV("iv_call_30", long_df=iv_long); uni100 = load_universe(); uni100.top_liq = 100; uni100._cache = {}
    sig = build_signals(uni, iv); b = sig.bcor.rolling(5).mean(); v = sig.vix.rolling(5).mean()
    HI = (b.rolling(504, min_periods=250).rank(pct=True) > 0.75).shift(1).fillna(False).astype(bool)
    LO = ((b < 0.30) & (v < 0.20)).shift(1).fillna(False).astype(bool)
    _G.update(uni=uni, uni100=uni100, iv=iv, masks={"ALL": None, "HI": HI, "LO": LO, "NOT_LO": ~LO})
    print("engine runs:", len(todo), flush=True)
    new, info = {}, {}
    with ProcessPoolExecutor(max_workers=4, mp_context=mp.get_context("fork")) as ex:
        for leg, size, q, inf in ex.map(_run, todo):
            new[key(leg, size)] = q.reindex(days).ffill().fillna(0.0); info[key(leg, size)] = inf
            print(f"{key(leg, size)}: total {q.iloc[-1]:+.3f} per $1, names {inf['names']:.1f}, contracts {inf['contracts']:.1f}", flush=True)
    old = pd.concat([old, pd.DataFrame(new, index=days)], axis=1); old.to_csv(LEGF)
    oinfo = pd.concat([oinfo, pd.DataFrame(info).T]); oinfo.to_csv(INFO_F)
Q = old.reindex(days).ffill().fillna(0.0)

# the sleeve legs as stored by run_convex / run_defensive (P&L per $1M at 1x)
L = pd.read_csv(RESULTS / "convex_legs_VOLVUE.csv", index_col=0, parse_dates=True).reindex(days).ffill().fillna(0.0)
D = pd.read_csv(RESULTS / "defensive_legs_VOLVUE.csv", index_col=0, parse_dates=True).reindex(days).ffill().fillna(0.0)
XWK = sum(L[k] for k in ["XSP-hedged: same, XSP hedged weekly"] + [f"XSP-hedged: same, XSP hedged weekly, hedge day +{o}" for o in (1, 2, 3, 4)]) / 5e6
WINGS = (D["PW entry-IV sizing"] + D["CO base"] + D["EV off in corr-lo"]) / 1e6
PPUT = L["SPX 5% OTM put (PPUT, real), unhedged"] / 1e6
cont = XWK + PPUT + 2 * WINGS
target = curve([(sleeve_from_pnl(cont), 1.0)])
chk = curve([(H, 1.0), (C, 1.0)])
out.append(f"\nCheck: the target rebuilt from the legs vs from the H and C sleeves, max gap {float((target / chk - 1).abs().max()) * 100:.4f}%")
out.append("Check: engine re-runs (continuous) vs the stored legs, end P&L per $1 of account: "
           f"F0 {Q['F0|cont'].iloc[-1]:+.4f} vs {L['XSP-hedged: same, XSP hedged weekly'].iloc[-1] / 1e6:+.4f}, "
           f"PPUT {Q['PPUT|cont'].iloc[-1]:+.4f} vs {PPUT.iloc[-1]:+.4f}, "
           f"wings 2x {(Q['PW|cont'] + Q['CO|cont'] + Q['EV|cont']).iloc[-1]:+.4f} vs {2 * WINGS.iloc[-1]:+.4f}")

out.append("\n(B) Whole contracts by account size, 80/20 + H 1x + C 1x (P&L of each leg at that size, rounded to contracts)")
res_rows = {"continuous (model)": st(target)}
for E in SIZES:
    q = (XWK + (Q[key("F0", E)] - Q["F0|cont"]) + Q[key("PPUT", E)] + Q[key("PW", E)] + Q[key("CO", E)] + Q[key("EV", E)])
    e = curve([(sleeve_from_pnl(q), 1.0)]); r = st(e)
    y = metrics.yearly(e)
    r.update({"2008": y.get(2008, np.nan) * 100, "2020": y.get(2020, np.nan) * 100, "2022": y.get(2022, np.nan) * 100})
    res_rows[f"${E / 1e3:,.0f}k"] = r
yc = metrics.yearly(target); res_rows["continuous (model)"].update({"2008": yc.get(2008) * 100, "2020": yc.get(2020) * 100, "2022": yc.get(2022) * 100})
RB = pd.DataFrame(res_rows).T
out.append(RB.round(2).to_string())
info = oinfo.copy(); info.index.name = "leg|size"
out.append("\nPer cycle the leg is on: single names held and option contracts (incl. the index legs' SPY-equivalent units / 100)")
out.append(info.round(1).to_string())

txt = "\n".join(out)
(RESULTS / "target_hc.txt").write_text(txt + "\n")
pd.concat({"hindsight": pd.DataFrame(rows).T, "blocks": pd.DataFrame(blk).T}).round(3).to_csv(RESULTS / "target_hc_VOLVUE.csv")
RB.round(3).to_csv(RESULTS / "target_hc_size_VOLVUE.csv")
print(txt)
