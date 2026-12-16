"""Does dispersion pay when stocks fall together? A payoff decomposition, cycle by cycle.

For every third-Friday cycle 2007-02 .. 2026-11 it takes the sleeve's names (top 30 by liquidity among the largest
S&P 500 members, equal weight) and SPY, places 25d and 10d put strikes the way the engine does (ATM put IV,
K = S exp(-z s + s^2 / 2)), and reads the expiry payoffs per $1 of notional:

  basket   = mean over names of max(K_i - S_i(T) / S_i(0), 0)       (long single-name puts)
  index    = max(K_idx - SPY(T) / SPY(0), 0)                         (the XSP put)
  same-move basket = mean over names of max(K_i - SPY(T) / SPY(0), 0): every stock moves exactly like the index
                     (correlation 1, beta 1), so basket - same-move basket = what dispersion adds, and
                     same-move basket - index = what the strike placement adds (single-name strikes sit further OTM)

Premiums use the engine's skew (single names: time-varying fits, 25d 1 + 0.006 + 0.17 x skew/ATM, 10d
1 + 0.045 + 0.60 x skew/ATM; index 25d 1.15x, 10d 1.29x ATM), r = q = 0. Cycles are grouped by SPX's return.
Writes results/corr_payoff_VOLVUE.csv (one row per cycle) and results/corr_payoff.txt."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np, pandas as pd
from scipy.stats import norm
from dispersion.backtest.engine import third_fridays
from dispersion.data.universe import load_universe
from dispersion.data.volvue import CACHE_FILE
from dispersion.data.paths import RESULTS

END, N = "2026-11-20", 30
Z = {25: norm.ppf(0.75), 10: norm.ppf(0.90)}
IDX_MULT = {25: 1.15, 10: 1.29}
SN_FIT = {25: (0.006, 0.17), 10: (0.045, 0.60)}


def put(K, s):   # BS put per $1 of spot, r = q = 0, total vol s = IV sqrt(T)
    d1 = (-np.log(K) + 0.5 * s * s) / s
    return K * norm.cdf(-(d1 - s)) - norm.cdf(-d1)


uni = load_universe()
v = pd.read_parquet(CACHE_FILE); v["date"] = pd.to_datetime(v["date"])
ivp = v.pivot_table(index="date", columns="ticker", values="iv_put_30") / 100.0
skr = (v.pivot_table(index="date", columns="ticker", values="iv_skew_30") / v.pivot_table(index="date", columns="ticker", values="iv_mean_30"))
px, spy = uni.close_adj, uni.spy
days = spy.loc[:END].index
ent = [d for d in third_fridays(days) if d >= pd.Timestamp("2007-02-01")]


def asof(panel, n, t, stale=7):
    if n not in panel.columns:
        return np.nan
    s = panel[n].loc[:t].dropna()
    return float(s.iloc[-1]) if len(s) and (t - s.index[-1]).days <= stale else np.nan


rows = []
for t0, t1 in zip(ent[:-1], ent[1:]):
    T = (t1 - t0).days / 365.0
    names = [n for n in uni.tradable(t0)[:N] if n in px.columns]
    ri = float(spy.loc[t1] / spy.loc[t0] - 1)
    si = asof(ivp, "SPY", t0) * np.sqrt(T)
    if not np.isfinite(si):
        continue
    Ki = {d: np.exp(-Z[d] * si + si * si / 2) for d in Z}
    pay_i = {d: max(Ki[d] - (1 + ri), 0.0) for d in Z}
    prem_i = {d: put(Ki[d], si * IDX_MULT[d]) for d in Z}
    rec = dict(t0=t0, spx=ri * 100)
    b = {k: [] for k in ("r", "p25", "p10", "s25", "s10", "q25", "q10", "itm25", "itm10")}
    for n in names:
        a0, a1 = px[n].loc[t0], px[n].loc[t1]
        iv = asof(ivp, n, t0)
        if not (np.isfinite(a0) and np.isfinite(a1) and np.isfinite(iv)):
            continue
        r, s = float(a1 / a0 - 1), iv * np.sqrt(T)
        sk = asof(skr, n, t0); sk = 0.15 if not np.isfinite(sk) else float(np.clip(sk, -0.05, 0.5))
        b["r"].append(r)
        for d in Z:
            K = np.exp(-Z[d] * s + s * s / 2)
            b[f"p{d}"].append(max(K - (1 + r), 0.0)); b[f"s{d}"].append(max(K - (1 + ri), 0.0))
            b[f"q{d}"].append(put(K, s * (1 + SN_FIT[d][0] + SN_FIT[d][1] * sk))); b[f"itm{d}"].append(float(1 + r < K))
    if len(b["r"]) < 15:
        continue
    rets = px[names].loc[t0:t1].pct_change().iloc[1:]
    c = rets.corr().values; iu = np.triu_indices_from(c, 1)
    rec.update(names=len(b["r"]), real_corr=float(np.nanmean(c[iu])), xs_disp=float(np.std(b["r"]) * 100),
               itm25=np.mean(b["itm25"]) * 100, itm10=np.mean(b["itm10"]) * 100, idx_itm25=float(1 + ri < Ki[25]) * 100)
    for d in Z:   # payoffs and premiums in % of notional
        rec[f"basket_put{d}"] = np.mean(b[f"p{d}"]) * 100; rec[f"samemove_put{d}"] = np.mean(b[f"s{d}"]) * 100
        rec[f"index_put{d}"] = pay_i[d] * 100; rec[f"basket_prem{d}"] = np.mean(b[f"q{d}"]) * 100; rec[f"index_prem{d}"] = prem_i[d] * 100
    rows.append(rec)

C = pd.DataFrame(rows).set_index("t0")
C["basket_spread"] = C.basket_put25 - C.basket_put10; C["index_spread"] = C.index_put25 - C.index_put10
C["samemove_spread"] = C.samemove_put25 - C.samemove_put10
C["basket_spread_prem"] = C.basket_prem25 - C.basket_prem10; C["index_spread_prem"] = C.index_prem25 - C.index_prem10
# P&L per $1 of notional on each side, before costs: long the basket's 25d puts (or 25/10 spreads), short the index's
C["put_disp_pnl"] = (C.basket_put25 - C.basket_prem25) - (C.index_put25 - C.index_prem25)
C["spread_disp_pnl"] = (C.basket_spread - C.basket_spread_prem) - (C.index_spread - C.index_spread_prem)
C.to_csv(RESULTS / "corr_payoff_VOLVUE.csv")

bins = [-100, -10, -5, -2, 2, 5, 100]
lab = ["SPX < -10%", "-10% to -5%", "-5% to -2%", "-2% to +2%", "+2% to +5%", "> +5%"]
C["bucket"] = pd.cut(C.spx, bins, labels=lab)
g = C.groupby("bucket", observed=True)
A = pd.DataFrame({
    "cycles": g.size(), "SPX %": g.spx.mean(), "realised corr": g.real_corr.mean(), "x-sect disp %": g.xs_disp.mean(),
    "names ITM 25d %": g.itm25.mean(), "names ITM 10d %": g.itm10.mean(), "index ITM 25d %": g.idx_itm25.mean(),
})
P = pd.DataFrame({
    "basket put": g.basket_put25.mean(), "index put": g.index_put25.mean(), "basket - index": (g.basket_put25.mean() - g.index_put25.mean()),
    "  of which dispersion": (g.basket_put25.mean() - g.samemove_put25.mean()), "  of which strike": (g.samemove_put25.mean() - g.index_put25.mean()),
    "basket prem": g.basket_prem25.mean(), "index prem": g.index_prem25.mean(), "net P&L": g.put_disp_pnl.mean(),
})
S = pd.DataFrame({
    "basket spread": g.basket_spread.mean(), "index spread": g.index_spread.mean(), "basket - index": (g.basket_spread.mean() - g.index_spread.mean()),
    "  of which dispersion": (g.basket_spread.mean() - g.samemove_spread.mean()), "  of which strike": (g.samemove_spread.mean() - g.index_spread.mean()),
    "basket prem": g.basket_spread_prem.mean(), "index prem": g.index_spread_prem.mean(), "net P&L": g.spread_disp_pnl.mean(),
})
for X in (P, S):
    X.loc["all cycles"] = [np.nan] * X.shape[1]
P.loc["all cycles"] = [C.basket_put25.mean(), C.index_put25.mean(), C.basket_put25.mean() - C.index_put25.mean(),
                       C.basket_put25.mean() - C.samemove_put25.mean(), C.samemove_put25.mean() - C.index_put25.mean(),
                       C.basket_prem25.mean(), C.index_prem25.mean(), C.put_disp_pnl.mean()]
S.loc["all cycles"] = [C.basket_spread.mean(), C.index_spread.mean(), C.basket_spread.mean() - C.index_spread.mean(),
                       C.basket_spread.mean() - C.samemove_spread.mean(), C.samemove_spread.mean() - C.index_spread.mean(),
                       C.basket_spread_prem.mean(), C.index_spread_prem.mean(), C.spread_disp_pnl.mean()]
A.loc["all cycles"] = [len(C), C.spx.mean(), C.real_corr.mean(), C.xs_disp.mean(), C.itm25.mean(), C.itm10.mean(), C.idx_itm25.mean()]
# payoff / premium: how much each side's puts paid back per $1 of premium (the implied correlation premium in one number)
ratio = pd.Series({"single 25d puts": C.basket_put25.sum() / C.basket_prem25.sum(), "index 25d put": C.index_put25.sum() / C.index_prem25.sum(),
                   "single 25/10 spreads": C.basket_spread.sum() / C.basket_spread_prem.sum(),
                   "index 25/10 spread": C.index_spread.sum() / C.index_spread_prem.sum()})
cr = C[["spx", "real_corr", "xs_disp", "put_disp_pnl", "spread_disp_pnl"]].corr().loc[["put_disp_pnl", "spread_disp_pnl"], ["spx", "real_corr", "xs_disp"]]

pd.set_option("display.width", 220); pd.set_option("display.max_columns", 20)
with open(RESULTS / "corr_payoff.txt", "w") as f:
    f.write(f"Single-name vs index puts at expiry, {C.index[0].date()} .. {ent[-1].date()}, {len(C)} cycles, top {N} names, % of notional\n\n")
    f.write("Who finishes in the money, by SPX's return over the cycle:\n" + A.round(1).to_string() + "\n\n")
    f.write("25d puts: long the basket, short the index (payoffs and premiums per $1 notional each side):\n" + P.round(2).to_string() + "\n\n")
    f.write("25/10 put spreads: long the basket's, short the index's:\n" + S.round(2).to_string() + "\n\n")
    f.write("Payoff per $1 of premium over all cycles (below 1 = the buyer lost):\n" + ratio.round(2).to_string() + "\n\n")
    f.write("Correlation of the cycle's net P&L with SPX return, realised correlation and cross-sectional dispersion:\n" + cr.round(2).to_string() + "\n")
print(open(RESULTS / "corr_payoff.txt").read())
