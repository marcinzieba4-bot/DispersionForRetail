"""Profile of the final book (line S, k=1, vol-path marks, retail costs): risk stats, SPY-drawdown behaviour."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np, pandas as pd
from dispersion.backtest import metrics
from dispersion.data import rates as R
from dispersion.data.paths import RESULTS, CACHE
class _U: pass
uni = _U()
try:
    uni.spy = pd.read_csv(CACHE / "spy_only.csv", index_col=0, parse_dates=True).iloc[:, 0]
except Exception:
    import yfinance as yf
    _d = yf.download("SPY", start="2004-01-01", progress=False, auto_adjust=True)["Close"]
    uni.spy = (_d.iloc[:, 0] if hasattr(_d, "columns") else _d).rename("SPY"); uni.spy.index.name = "Date"
    (CACHE).mkdir(exist_ok=True, parents=True); uni.spy.to_frame().to_csv(CACHE / "spy_only.csv")
V = pd.read_csv(RESULTS / "volpath_legs_VOLVUE.csv", index_col=0, parse_dates=True); days = V.index; book = V["book_volpath"]
SEC = pd.read_csv(RESULTS / "sector_etf_legs_VOLVUE.csv", index_col=0, parse_dates=True).reindex(days).ffill().fillna(0.0)["sector mom top3, SPY>200d, trail 15%"]
TLT = pd.read_csv(RESULTS / "hedge_etf_legs_VOLVUE.csv", index_col=0, parse_dates=True).reindex(days).ffill().fillna(0.0)["TLT trend 200d"]
STR = pd.read_csv(RESULTS / "tlt_straddle_legs_VOLVUE.csv", index_col=0, parse_dates=True).reindex(days).ffill().fillna(0.0)["short straddle W, only IV pct > 50%"]
rf = R.fedfunds_daily(days); cash_acc = (1 + rf / 252.0).cumprod()
ent = list(pd.read_csv(RESULTS / "regime_sleeves_VOLVUE.csv", index_col=0, parse_dates=True).index) + [days[-1]]
def equity(parts, k=1.0):
    E = 1e6; out = pd.Series(np.nan, index=days); out.iloc[0] = E
    for a, b in zip(ent[:-1], ent[1:]):
        c = cash_acc.loc[a:b]; seg = E * (c / c.iloc[0])
        for w, p in parts:
            q = p.loc[a:b]; seg = seg + k * w * E / 1e6 * (q - q.iloc[0])
        out.loc[a:b] = seg.values; E = float(seg.iloc[-1])
    return out.ffill()
L = [(1.0, SEC), (3.75, book), (0.375, TLT), (0.75, STR)]
for k in (0.75, 1.0, 1.25):
    e = equity(L, k); st = metrics.summary(e, uni.spy); y = metrics.yearly(e); cr = metrics.crisis_table(e, uni.spy)
    print(f"\n=== line S k={k} ===")
    print(metrics.fmt(st)); print(f"  sortino={st['sortino']:.2f} mdd_me={st['maxdd_monthly']:+.1%} worst_3m={st['worst_3m']:+.1%} worst_12m={st['worst_12m']:+.1%} VaR95={st['var95_m']:+.1%} CVaR95={st['cvar95_m']:+.1%} skew={st['skew_m']:+.2f} kurt={st['kurt_m']:.1f} pos_m={st['pct_pos_months']:.0%} dd_days={st['dd_duration_days']} corr_spy={st.get('corr',np.nan):.2f} down_beta={st.get('down_beta',np.nan):.2f} avg_in_spy_down_m={st.get('avg_in_spy_down_m',np.nan):+.1%} avg_in_spy_worst10={st.get('avg_in_spy_worst10',np.nan):+.1%}")
    if k == 1.0:
        print("  yearly: " + " ".join(f"{kk}={v:+.0%}" for kk, v in y.items()))
        print("  crises: " + " ".join(f"{i}={r.strategy:+.0%}(spy {r.spy:+.0%})" for i, r in cr.iterrows()))
        e1 = e
spy = uni.spy.reindex(days).ffill(); dd_spy = spy / spy.cummax() - 1
mr = metrics.monthly_returns(e1); sm = metrics.monthly_returns(spy); ddm = dd_spy.resample("ME").last()
j = mr.index.intersection(sm.index)
print("\n=== behaviour by SPY state (monthly) ===")
for name, m in (("SPY up months", sm[j] > 0), ("SPY down months", sm[j] < 0), ("SPY down > 5%", sm[j] < -0.05), ("SPY in drawdown > 10% (month-end)", ddm.reindex(j) < -0.10), ("SPY in drawdown > 20%", ddm.reindex(j) < -0.20), ("SPY above 200d at month-end", (spy > spy.rolling(200).mean()).resample("ME").last().reindex(j).astype(bool))):
    x = mr[j][m.values]; print(f"{name:36s} n={len(x):3d} combo mean={x.mean():+.2%} median={x.median():+.2%} hit={(x>0).mean():.0%} | spy mean={sm[j][m.values].mean():+.2%}")
up = sm[j] > 0; dn = sm[j] < 0
print(f"up-capture={mr[j][up.values].mean()/sm[j][up.values].mean():.2f}  down-capture={mr[j][dn.values].mean()/sm[j][dn.values].mean():.2f}")
print("\n=== SPY drawdown episodes (peak to trough, SPY and the book over the same window) ===")
for name, a, b in (("GFC", "2007-10-09", "2009-03-09"), ("2010 flash", "2010-04-23", "2010-07-02"), ("2011", "2011-04-29", "2011-10-03"), ("2015-16", "2015-05-21", "2016-02-11"), ("Q4 2018", "2018-09-20", "2018-12-24"), ("Covid", "2020-02-19", "2020-03-23"), ("2022", "2022-01-03", "2022-10-12"), ("2025 tariffs", "2025-02-19", "2025-04-08")):
    s0, s1 = spy.loc[:a].iloc[-1], spy.loc[:b].iloc[-1]; q0, q1 = e1.loc[:a].iloc[-1], e1.loc[:b].iloc[-1]
    seg = e1.loc[a:b]; print(f"{name:12s} {a}..{b}: SPY {s1/s0-1:+.0%} | book {q1/q0-1:+.0%}, worst point in window {seg.min()/q0-1:+.0%}")
print("DONE")
