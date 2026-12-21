"""SPY + a convex sleeve: Calmar, and the mix that kept the historical drawdown within a cap.

Portfolio, rebalanced every third-Friday cycle (the sleeve's own cycle):
    w_spy in SPY (total return), the rest in T-bills (FEDFUNDS), and the sleeve's option P&L on k x equity:
    r = w_spy * r_SPY + (1 - w_spy) * r_cash + k * (r_sleeve - r_cash)
The sleeve's equity already earns cash on its collateral, so k is also its capital weight: w_spy + k <= 1 is a fully
funded account with 1 - w_spy - k in T-bills, and w_spy + k > 1 runs the sleeve on margin against the SPY holding.
Drawdowns are on daily marks. Inputs: results/convex_sleeve_equity_VOLVUE.csv (scripts/run_convex.py).
Writes results/sleeve_mix_VOLVUE.csv (the frontier) and results/sleeve_mix.txt."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np, pandas as pd
from dispersion.backtest import metrics
from dispersion.backtest.engine import third_fridays
from dispersion.data.universe import load_universe
from dispersion.data import rates as R
from dispersion.data.paths import RESULTS

SLEEVE, OTHER = "H: F 1x + defensive wings 1x", "C: puts 1x + defensive wings 1x"
CAPS = [0.04, 0.05, 0.10, 0.15, 0.20, 0.30]   # 4%: the 5% cap with a 1-point buffer
W = np.round(np.arange(0.0, 1.0001, 0.01), 2)          # SPY weight
K = np.round(np.arange(0.0, 3.0001, 0.02), 2)          # sleeve weight / overlay scale
EQ = pd.read_csv(RESULTS / "convex_sleeve_equity_VOLVUE.csv", index_col=0, parse_dates=True)
days = EQ.index
spy = load_universe().spy.reindex(days).ffill()
cash = (1 + R.fedfunds_daily(days) / 252.0).cumprod()
ent = [d for d in third_fridays(days) if d >= days[0]] + ([days[-1]] if days[-1] > third_fridays(days)[-1] else [])
if ent[0] != days[0]:
    ent = [days[0]] + ent


def grid(sl: pd.Series, a=None, b=None):
    """CAGR and daily max drawdown for every (w_spy, k) on the grid, over [a, b] (cycle dates)."""
    e_ = [d for d in ent if (a is None or d >= pd.Timestamp(a)) and (b is None or d <= pd.Timestamp(b))]
    ws, ks = np.meshgrid(W, K, indexing="ij"); ws, ks = ws.ravel(), ks.ravel()
    E = np.ones(ws.size); peak = np.ones(ws.size); mdd = np.zeros(ws.size)
    for t0, t1 in zip(e_[:-1], e_[1:]):
        s = spy.loc[t0:t1].to_numpy(); c = cash.loc[t0:t1].to_numpy(); h = sl.loc[t0:t1].to_numpy()
        A, C, H = s / s[0], c / c[0], h / h[0]
        f = ws[:, None] * A[None, 1:] + (1 - ws[:, None]) * C[None, 1:] + ks[:, None] * (H - C)[None, 1:]
        v = E[:, None] * f
        pk = np.maximum(peak[:, None], np.maximum.accumulate(v, axis=1))
        mdd = np.minimum(mdd, (v / pk - 1).min(axis=1))
        peak = pk[:, -1]; E = v[:, -1]
    yrs = (e_[-1] - e_[0]).days / 365.25
    return pd.DataFrame(dict(w_spy=ws, k=ks, cagr=E ** (1 / yrs) - 1, maxdd=mdd))


def curve(sl, w, k):
    """Daily equity of one mix, $1 start."""
    out = pd.Series(np.nan, index=days); E = 1.0
    for t0, t1 in zip(ent[:-1], ent[1:]):
        s, c, h = spy.loc[t0:t1], cash.loc[t0:t1], sl.loc[t0:t1]
        v = E * (w * s / s.iloc[0] + (1 - w) * c / c.iloc[0] + k * (h / h.iloc[0] - c / c.iloc[0]))
        out.loc[t0:t1] = v.values; E = float(v.iloc[-1])
    return out.ffill()


EPIS = [("GFC", "2007-10-09", "2009-03-09"), ("Sep-Nov 2008", "2008-09-19", "2008-11-20"), ("Aug 2011", "2011-07-22", "2011-10-03"),
        ("Q4 2018", "2018-09-20", "2018-12-24"), ("Covid", "2020-02-19", "2020-03-23"), ("Bear 2022", "2022-01-03", "2022-10-12"),
        ("Tariffs 2025", "2025-02-19", "2025-04-08")]


def stats(e, label):
    s = metrics.summary(e)
    dd = metrics.drawdown(e); trough = dd.idxmin(); peak = e.loc[:trough].idxmax()
    ex = (metrics.monthly_returns(e) - metrics.monthly_returns(cash)).dropna()   # Sharpe on returns over T-bills
    row = dict(mix=label, cagr=s["cagr"] * 100, vol=s["vol"] * 100, maxdd=s["maxdd"] * 100, calmar=s["calmar"],
               sharpe=float(ex.mean() / ex.std() * np.sqrt(12)) if ex.std() > 0 else np.nan,
               worst_month=s["worst_month"] * 100, maxdd_from=peak.date(), maxdd_to=trough.date())
    for n, a, b in EPIS:
        row[n] = float((e.loc[:b].iloc[-1] / e.loc[:a].iloc[-1] - 1) * 100)
    return row


def best(G, cap, funded):
    g = G[(G.maxdd >= -cap - 1e-12)]
    if funded:
        g = g[g.w_spy + g.k <= 1.0 + 1e-9]
    return g.loc[g.cagr.idxmax()]


out, rows, front = [], [], []
G = grid(EQ[SLEEVE]); Gc = grid(EQ[OTHER])
G["calmar"] = G.cagr / -G.maxdd.where(G.maxdd < 0); Gc["calmar"] = Gc.cagr / -Gc.maxdd.where(Gc.maxdd < 0)
H, Cs = EQ[SLEEVE], EQ[OTHER]
rows.append(stats(cash / cash.iloc[0], "T-bills alone"))
rows.append(stats(spy / spy.iloc[0], "SPY alone"))
rows.append(stats(H / H.iloc[0], "H alone"))
rows.append(stats(curve(H, 1.0, 1.0), "100% SPY + H overlaid at 1x (margin)"))
rows.append(stats(curve(H, 0.5, 0.5), "50% SPY / 50% H"))
for name, GG, sl in (("H", G, H), ("C", Gc, Cs)):
    for cap in CAPS:
        for funded in (True, False):
            b = best(GG, cap, funded)
            front.append(dict(sleeve=name, cap=cap * 100, funded=funded, w_spy=b.w_spy, k=b.k, cash=max(0.0, 1 - b.w_spy - b.k),
                              cagr=b.cagr * 100, maxdd=b.maxdd * 100, calmar=b.calmar))
            if (cap <= 0.05 and (funded or name == "H")) or (name == "H" and funded):
                lab = f"{name}, maxDD <= {cap:.0%}, {'funded' if funded else 'sleeve on margin'}: SPY {b.w_spy:.0%} + {name} {b.k:.0%}" + \
                      (f" + T-bills {1 - b.w_spy - b.k:.0%}" if b.w_spy + b.k < 0.999 else "")
                rows.append(stats(curve(sl, b.w_spy, b.k), lab))
F = pd.DataFrame(front); T = pd.DataFrame(rows).set_index("mix")

# out of sample: fit the 5% mix on one half, run it on the other
oos = []
for fit, test in ((("2007-02-01", "2016-12-31"), ("2016-12-01", "2026-12-31")), (("2016-12-01", "2026-12-31"), ("2007-02-01", "2016-12-31"))):
    g = grid(H, *fit); b = best(g, 0.05, True)
    t = grid(H, *test); tt = t[(t.w_spy == b.w_spy) & (t.k == b.k)].iloc[0]
    oos.append(dict(fit=f"{fit[0][:4]}-{fit[1][:4]}", test=f"{test[0][:4]}-{test[1][:4]}", w_spy=b.w_spy, k=b.k, fit_cagr=b.cagr * 100,
                    fit_maxdd=b.maxdd * 100, test_cagr=tt.cagr * 100, test_maxdd=tt.maxdd * 100))
O = pd.DataFrame(oos)
# sensitivity around the funded 5% mix
b5 = best(G, 0.05, True)
nb = G[(G.w_spy.between(b5.w_spy - 0.05, b5.w_spy + 0.05)) & (G.k.between(b5.k - 0.10, b5.k + 0.10))]
sens = nb.pivot(index="w_spy", columns="k", values="maxdd").mul(100).round(1)

F.to_csv(RESULTS / "sleeve_mix_VOLVUE.csv", index=False)
pd.set_option("display.width", 260); pd.set_option("display.max_columns", 30); pd.set_option("display.max_colwidth", 90)
with open(RESULTS / "sleeve_mix.txt", "w") as f:
    f.write(f"SPY + convex sleeve, {days[0].date()} .. {days[-1].date()}, rebalanced each third-Friday cycle, daily drawdowns, %\n")
    f.write("r = w_spy r_SPY + (1 - w_spy) r_cash + k (r_sleeve - r_cash); w_spy + k <= 1 is fully funded\n\n")
    f.write(T.round(2).to_string() + "\n\n")
    f.write("Best CAGR under each drawdown cap (funded: w_spy + k <= 1; else the sleeve runs on margin, k <= 3):\n" + F.round(2).to_string(index=False) + "\n\n")
    f.write("Out of sample: the funded 5%-cap mix fitted on one half, run on the other:\n" + O.round(2).to_string(index=False) + "\n\n")
    f.write(f"Max drawdown around the funded 5% mix (rows SPY weight, columns H weight):\n" + sens.to_string() + "\n")
print(open(RESULTS / "sleeve_mix.txt").read())
