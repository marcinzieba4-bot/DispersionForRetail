"""Luck or edge? Placebo regimes, trimming the best months, deflated Sharpe for the search, and the
documented-premium check, on the sector-ETF combo (line S, k=1)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np, pandas as pd
from scipy import stats
from dispersion.backtest import metrics
from dispersion.data import rates as R
from dispersion.data.paths import RESULTS, CACHE
spy = pd.read_csv(CACHE / "spy_only.csv", index_col=0, parse_dates=True).iloc[:, 0]
V = pd.read_csv(RESULTS / "volpath_legs_VOLVUE.csv", index_col=0, parse_dates=True); days = V.index; book = V["book_volpath"]
A_ = pd.read_csv(RESULTS / "alloc_atoms_daily_VOLVUE.csv", index_col=0, parse_dates=True).reindex(days).ffill().fillna(0.0)   # PW, CO, EV unconditional (entry-IV marks)
SEC = pd.read_csv(RESULTS / "sector_etf_legs_VOLVUE.csv", index_col=0, parse_dates=True).reindex(days).ffill().fillna(0.0)
S3, S3n = SEC["sector mom top3, SPY>200d, trail 15%"], SEC["sector mom top3, no filter"]
H = pd.read_csv(RESULTS / "hedge_etf_legs_VOLVUE.csv", index_col=0, parse_dates=True).reindex(days).ffill().fillna(0.0); TLT, TLTbh = H["TLT trend 200d"], H["TLT buy & hold"]
T_ = pd.read_csv(RESULTS / "tlt_straddle_legs_VOLVUE.csv", index_col=0, parse_dates=True).reindex(days).ffill().fillna(0.0); STR, STRu = T_["short straddle W, only IV pct > 50%"], T_["short straddle, hedge W"]
rf = R.fedfunds_daily(days); cash_acc = (1 + rf / 252.0).cumprod()
ent = list(pd.read_csv(RESULTS / "regime_sleeves_VOLVUE.csv", index_col=0, parse_dates=True).index) + [days[-1]]
cyc = lambda p: pd.Series([float(p.loc[b] - p.loc[a]) / 1e6 for a, b in zip(ent[:-1], ent[1:])], index=ent[:-1])
sig = pd.read_parquet(RESULTS / "regime_signals.parquet")
b = sig.bcor.rolling(5).mean(); v = sig.vix.rolling(5).mean(); bp = b.rolling(504, min_periods=250).rank(pct=True)
HI = (bp > 0.75).shift(1).fillna(False).reindex(ent[:-1], method="ffill"); LO = ((b < 0.30) & (v < 0.20)).shift(1).fillna(False).reindex(ent[:-1], method="ffill")
def equity(parts, k=1.0):
    E = 1e6; out = pd.Series(np.nan, index=days); out.iloc[0] = E
    for a, b_ in zip(ent[:-1], ent[1:]):
        c = cash_acc.loc[a:b_]; seg = E * (c / c.iloc[0])
        for w, p in parts:
            q = p.loc[a:b_]; seg = seg + k * w * E / 1e6 * (q - q.iloc[0])
        out.loc[a:b_] = seg.values; E = float(seg.iloc[-1])
    return out.ffill()
L = [(1.0, S3), (3.75, book), (0.375, TLT), (0.75, STR)]
e = equity(L); st = metrics.summary(e, spy); mr = metrics.monthly_returns(e)
print(f"line S: cagr={st['cagr']:+.1%} sharpe={st['sharpe']:.2f} maxdd={st['maxdd']:+.1%}  monthly t-stat of excess return = {(mr - metrics.monthly_returns(1e6*cash_acc).reindex(mr.index)).mean() / mr.std() * np.sqrt(len(mr)):.1f}")
rng = np.random.default_rng(1)
def sharpe(x): x = x.dropna(); return x.mean() / x.std() * np.sqrt(12)
print("\n=== 1. placebo regimes: same on-fraction, random months (2000 draws), cycle P&L Sharpe ===")
PW, CO, EV = cyc(A_["PW"]), cyc(A_["CO"]), cyc(A_["EV"])
actual = sharpe(PW * HI.values + CO * LO.values + EV)
plac = []
for _ in range(2000):
    h = rng.permutation(HI.values); l = rng.permutation(LO.values); plac.append(sharpe(PW * h + CO * l + EV))
plac = np.array(plac); print(f"book: actual Sharpe {actual:.2f} | placebo median {np.median(plac):.2f}, 95th pct {np.percentile(plac, 95):.2f}, p = {(plac >= actual).mean():.3f}")
# block-permuted (keeps the regimes' persistence): shuffle 6-cycle blocks
plac_b = []
nb = len(HI) // 6
for _ in range(2000):
    order = rng.permutation(nb); h = np.concatenate([HI.values[i*6:(i+1)*6] for i in order])[:len(HI)]; order = rng.permutation(nb); l = np.concatenate([LO.values[i*6:(i+1)*6] for i in order])[:len(LO)]
    if len(h) < len(HI): h = np.concatenate([h, HI.values[len(h):]]); l = np.concatenate([l, LO.values[len(l):]])
    plac_b.append(sharpe(PW * h + CO * l + EV))
plac_b = np.array(plac_b); print(f"book, block-permuted regimes: placebo median {np.median(plac_b):.2f}, 95th {np.percentile(plac_b, 95):.2f}, p = {(plac_b >= actual).mean():.3f}")
sec_n = cyc(S3n); on_s = (cyc(S3) != 0).values; act_s = sharpe(sec_n * on_s)
pl = np.array([sharpe(sec_n * rng.permutation(on_s)) for _ in range(2000)]); print(f"sector basket trend filter: actual {act_s:.2f} (no filter {sharpe(sec_n):.2f}) | placebo median {np.median(pl):.2f}, 95th {np.percentile(pl, 95):.2f}, p = {(pl >= act_s).mean():.3f}")
tlt_bh = cyc(TLTbh); on_t = (cyc(TLT) != 0).values; act_t = sharpe(tlt_bh * on_t)
pl = np.array([sharpe(tlt_bh * rng.permutation(on_t)) for _ in range(2000)]); print(f"TLT trend filter: actual {act_t:.2f} (buy&hold {sharpe(tlt_bh):.2f}) | placebo median {np.median(pl):.2f}, 95th {np.percentile(pl, 95):.2f}, p = {(pl >= act_t).mean():.3f}")
stru = cyc(STRu); on_v = (cyc(STR) != 0).values; act_v = sharpe(stru * on_v)
pl = np.array([sharpe(stru * rng.permutation(on_v)) for _ in range(2000)]); print(f"straddle IV-rank filter: actual {act_v:.2f} (always {sharpe(stru):.2f}) | placebo median {np.median(pl):.2f}, 95th {np.percentile(pl, 95):.2f}, p = {(pl >= act_v).mean():.3f}")
print("\n=== 2. trimming: remove the combo's best months / years ===")
for n in (3, 5, 10, 20):
    x = mr.drop(mr.nlargest(n).index); eq = (1 + x).cumprod(); print(f"without best {n:2d} months: cagr={eq.iloc[-1]**(12/len(x))-1:+.1%} sharpe={sharpe(x):.2f} maxdd={(eq/eq.cummax()-1).min():+.1%}")
y = metrics.yearly(e)
for drop in (["2020"], ["2020", "2013"], ["2020", "2013", "2026"], ["2023", "2024", "2025", "2026"]):
    x = mr[~mr.index.year.astype(str).isin(drop)]; eq = (1 + x).cumprod(); print(f"without {'+'.join(drop):20s}: cagr={eq.iloc[-1]**(12/len(x))-1:+.1%} sharpe={sharpe(x):.2f}")
print("\n=== 3. deflated Sharpe: how much of a 1.26 could be the best of N noise strategies over 236 months? ===")
T = len(mr); sk = float(stats.skew(mr)); ku = float(stats.kurtosis(mr, fisher=False)); sr_m = st["sharpe"] / np.sqrt(12)
for N in (10, 30, 100, 300, 1000):
    emax = (1 - 0.5772) * stats.norm.ppf(1 - 1 / N) + 0.5772 * stats.norm.ppf(1 - 1 / (N * np.e))   # expected max of N standard normals
    sr0_m = emax * np.sqrt(1.0 / T)                                                                     # monthly Sharpe hurdle (noise strategies, var 1/T)
    z = (sr_m - sr0_m) * np.sqrt(T - 1) / np.sqrt(1 - sk * sr_m + (ku - 1) / 4 * sr_m ** 2)
    print(f"N={N:4d} trials: hurdle Sharpe (annualised) {sr0_m*np.sqrt(12):.2f}, deflated-Sharpe probability that 1.26 beats it = {stats.norm.cdf(z):.3f}")
print("\n=== 4. sleeve Sharpes vs their documented premia (cycle P&L, 1x, ex cash) ===")
for name, p in (("sector mom top3 + SPY trend", S3), ("regime book", book), ("TLT trend", TLT), ("TLT short straddle (IV rank)", STR)):
    x = cyc(p); print(f"{name:32s} Sharpe={sharpe(x):.2f}  t={x.mean()/x.std()*np.sqrt(len(x)):.1f}  ann={x.mean()*12:+.2%}")
print("DONE")
