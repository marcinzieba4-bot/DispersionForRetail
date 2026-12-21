"""80% SPY + 20% T-bills with sleeve H, C or both overlaid on margin: risk statistics, and the margin the sleeve's short legs need.

Portfolio, rebalanced every third-Friday cycle:  r = 0.8 r_SPY + 0.2 r_cash + k (r_sleeve - r_cash)
k = the sleeve's notional as a multiple of the account (1x = the sleeve sized on the whole account, as in the sleeve tables).
The sleeve takes no capital of its own: its long options are paid from the T-bills, its short options are margined
against the SPY and T-bill holdings. Drawdowns on daily marks. Sleeve equity: results/convex_sleeve_equity_VOLVUE.csv.

Margin (estimate, at each cycle's entry): the engine's month records for the sleeves' legs (H = F + wings, C = A + wings;
F: single 25d puts + short XSP 25d put; A: long SPX 5% OTM put; wings: PW, CO, EV), with Cboe Reg-T rules for naked short options (index: premium + 15% of the underlying - OTM,
floor premium + 10%; single names: 20%, floor 10%; short straddle: the larger side + the other premium). Long-option
premium is paid in cash. Portfolio margin needs much less; it is not modelled.
Writes results/overlay_8020.txt, results/overlay_8020_VOLVUE.csv and results/overlay_margin_VOLVUE.csv (cached)."""
import sys, argparse, multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np, pandas as pd
from dispersion import config, bs
from dispersion.backtest import metrics
from dispersion.backtest.engine import Backtest, third_fridays, CBOE_LEGS
from dispersion.data.universe import load_universe
from dispersion.data import rates as R
from dispersion.data.paths import RESULTS

ap = argparse.ArgumentParser(); ap.add_argument("--margin", action="store_true", help="re-run the engine for the margin estimate")
args = ap.parse_args()
H_, C_ = "H: F 1x + defensive wings 1x", "C: puts 1x + defensive wings 1x"
EQ = pd.read_csv(RESULTS / "convex_sleeve_equity_VOLVUE.csv", index_col=0, parse_dates=True)
days = EQ.index
uni = load_universe(); spy = uni.spy.reindex(days).ffill()
cash = (1 + R.fedfunds_daily(days) / 252.0).cumprod()
ent = [d for d in third_fridays(days) if d >= days[0]] + ([days[-1]] if days[-1] > third_fridays(days)[-1] else [])
if ent[0] != days[0]:
    ent = [days[0]] + ent


def curve(sl, w, k):
    """sl: one sleeve's equity, or a list of (equity, k) for a blend (then k is ignored)."""
    parts = sl if isinstance(sl, list) else [(sl, k)]
    out = pd.Series(np.nan, index=days); E = 1.0
    for t0, t1 in zip(ent[:-1], ent[1:]):
        s, c = spy.loc[t0:t1], cash.loc[t0:t1]
        v = w * s / s.iloc[0] + (1 - w) * c / c.iloc[0]
        for h_, k_ in parts:
            h = h_.loc[t0:t1]; v = v + k_ * (h / h.iloc[0] - c / c.iloc[0])
        v = E * v
        out.loc[t0:t1] = v.values; E = float(v.iloc[-1])
    return out.ffill()


EPIS = [("GFC", "2007-10-09", "2009-03-09"), ("Sep-Nov 2008", "2008-09-19", "2008-11-20"), ("Aug 2011", "2011-07-22", "2011-10-03"),
        ("Q4 2018", "2018-09-20", "2018-12-24"), ("Covid", "2020-02-19", "2020-03-23"), ("Bear 2022", "2022-01-03", "2022-10-12"),
        ("Tariffs 2025", "2025-02-19", "2025-04-08")]


def stats(e):
    s = metrics.summary(e, spy)
    ex = (metrics.monthly_returns(e) - metrics.monthly_returns(cash)).dropna()
    dd = metrics.drawdown(e); tr = dd.idxmin(); pk = e.loc[:tr].idxmax()
    row = {"CAGR": s["cagr"] * 100, "vol": s["vol"] * 100, "Sharpe (over T-bills)": ex.mean() / ex.std() * np.sqrt(12),
           "maxDD": s["maxdd"] * 100, "Calmar": s["calmar"], "maxDD peak -> trough": f"{pk.date()} -> {tr.date()}",
           "longest underwater (yrs)": s["dd_duration_days"] / 365.25, "worst month": s["worst_month"] * 100,
           "worst 3 months": s["worst_3m"] * 100, "worst 12 months": s["worst_12m"] * 100,
           "VaR 95% (month)": s["var95_m"] * 100, "CVaR 95% (month)": s["cvar95_m"] * 100, "positive months %": s["pct_pos_months"] * 100,
           "beta to SPY": s["beta"], "down-month beta": s["down_beta"], "avg in SPY's 10 worst months": s["avg_in_spy_worst10"] * 100}
    for n, a, b in EPIS:
        row[n] = float((e.loc[:b].iloc[-1] / e.loc[:a].iloc[-1] - 1) * 100)
    return row


MIX = {"100% SPY": (1.0, 0.0, H_), "80% SPY + 20% T-bills": (0.8, 0.0, H_)}
SC, KB = {}, {}
for tag, sl in (("H", H_), ("C", C_)):
    for k in (0.5, 1.0, 1.5, 2.0, 3.0):
        MIX[f"80/20 + {tag} {k:g}x"] = (0.8, k, sl)
    scan = {}
    for k in np.round(np.arange(0.0, 4.0001, 0.05), 2):
        e = curve(EQ[sl], 0.8, k); s = metrics.summary(e)
        scan[k] = dict(cagr=s["cagr"] * 100, maxdd=s["maxdd"] * 100, calmar=s["calmar"])
    SC[tag] = pd.DataFrame(scan).T; KB[tag] = float(SC[tag].calmar.idxmax())
    MIX[f"80/20 + {tag} {KB[tag]:g}x (highest Calmar)"] = (0.8, KB[tag], sl)
# blends: H and C together (their weak spots differ: H fast crashes, C slow bears and carry)
BL = {}
for a in np.arange(0.0, 2.0001, 0.25):
    for b_ in np.arange(0.0, 2.0001, 0.25):
        e = curve([(EQ[H_], a), (EQ[C_], b_)], 0.8, 0); s = metrics.summary(e)
        BL[(a, b_)] = dict(cagr=s["cagr"] * 100, maxdd=s["maxdd"] * 100, calmar=s["calmar"])
BL = pd.DataFrame(BL).T; BL.index.names = ["H", "C"]
ab = BL.calmar.idxmax()
BLENDS = {"80/20 + H 1x + C 1x": (1.0, 1.0), "80/20 + H 1.25x + C 0.75x": (1.25, 0.75), "80/20 + H 1x + C 0.5x": (1.0, 0.5),
          "80/20 + H 0.5x + C 1x": (0.5, 1.0), "80/20 + H 0.75x + C 0.5x": (0.75, 0.5)}   # the last two fit Reg-T after a shock
if ab not in BLENDS.values():
    BLENDS[f"80/20 + H {ab[0]:g}x + C {ab[1]:g}x (highest Calmar)"] = ab
CUR = {n: curve(EQ[sl], w, k) for n, (w, k, sl) in MIX.items()}
for n, (a, b_) in BLENDS.items():
    CUR[n] = curve([(EQ[H_], a), (EQ[C_], b_)], 0.8, 0)
T = pd.DataFrame({n: stats(e) for n, e in CUR.items()})
Y = pd.DataFrame({n: metrics.yearly(e) * 100 for n, e in CUR.items()
                  if n in ("100% SPY", "80% SPY + 20% T-bills", "80/20 + H 1x", "80/20 + C 1x", "80/20 + H 1.5x", "80/20 + H 1x + C 1x")}).T

# ------------------------------------------------------------------ margin estimate (Reg-T, at entry)
MF = RESULTS / "overlay_margin_VOLVUE.csv"
OLD_M = pd.read_csv(MF, parse_dates=["t0"]) if MF.exists() and not args.margin else pd.DataFrame(columns=["leg"])
NEED = [g for g in ("A", "F", "PW", "CO", "EV") if g not in set(OLD_M["leg"])]
if NEED:
    from dispersion.data.volvue import VolVueIV, CACHE_FILE
    from dispersion.signals import build_signals
    iv_long = pd.read_parquet(CACHE_FILE); iv_long["date"] = pd.to_datetime(iv_long["date"])
    iv = VolVueIV("iv_call_30", long_df=iv_long); uni100 = load_universe(); uni100.top_liq = 100; uni100._cache = {}
    sig = build_signals(uni, iv); b = sig.bcor.rolling(5).mean(); v = sig.vix.rolling(5).mean()
    HI = (b.rolling(504, min_periods=250).rank(pct=True) > 0.75).shift(1).fillna(False).astype(bool)
    LO = ((b < 0.30) & (v < 0.20)).shift(1).fillna(False).astype(bool)
    BASE = dict(cycle="third_friday", dividends=True, fixed_notional=True, equity=1e6, cash_yield=False, costs=config.REALISTIC_SPY,
                vol_path_marks=True, end="2026-11-20")
    LEGCFG = {   # the sleeves' legs, as in run_convex.py (F, A) and run_defensive.py (the defensive wings)
        "A": (dict(singles_scale=0.0, index_legs=(("PPUT", +1, 1.0),), hedge_freq=None), None, uni),
        "F": (dict(singles_structure="put", short_wing_delta=None, single_put_delta=25, single_put_iv_mult=1.05, single_put_skew_fit=(0.006, 0.17),
                   index_legs=(("RXM", +1, 1.0), ("BXMD", +1, 1.0)), hedge_freq="W", hedge_scope="index"), None, uni),
        "PW": (dict(index_legs=(("RXM", +1, 1.0), ("BXMD", +1, 1.0)), singles_structure="put", short_wing_delta=None, single_put_iv_mult=1.05,
                    iv_budget=True, hedge_scope="split"), HI, uni),
        "CO": (dict(index_leg="BXMD", singles_structure="vertical", short_wing_delta=None, hedge_scope="split"), LO, uni),
        "EV": (dict(index_notional_scale=0.0, singles_structure="straddle", singles_sign=-1, term_filter="event_only", n_names=100,
                    hedge_scope="book"), ~LO, uni100),
    }

    def _naked(short_units, S, K, kind, prem, index):
        """Cboe Reg-T requirement of naked short options: premium + pct x underlying - OTM, floor premium + 10%."""
        otm = max(K - S, 0.0) if kind == "call" else max(S - K, 0.0)
        return short_units * (prem + max((0.15 if index else 0.20) * S - otm, 0.10 * (K if kind == "put" else S)))

    def _req(pos, shock, T):
        """Reg-T requirement of the short legs, every underlying moved by `shock` (beta 1), IV x 1.6 and half the tenor
        left when shocked. pos: (ticker, kind, K, signed units, S0, iv, is_index)."""
        ivm, Tr = (1.6, T / 2) if shock < 1 else (1.0, T)
        px = lambda kind, S, K, v: float(bs.put_price(S, K, Tr, v, 0.0, 0.0) if kind == "put" else bs.call_price(S, K, Tr, v, 0.0, 0.0))
        req, sing = 0.0, {}
        for kind in ("call", "put"):   # index: pair short and long options of a kind as vertical spreads, the rest naked
            sh = sorted([x for x in pos if x[6] and x[1] == kind and x[3] < 0], key=lambda x: x[2])
            lo = [list(x) for x in sorted([x for x in pos if x[6] and x[1] == kind and x[3] > 0], key=lambda x: x[2])]
            for _, _, K, uu, S0, v, _ in sh:
                q = -uu
                for x in lo:
                    if q <= 0 or x[3] <= 0:
                        continue
                    c = min(q, x[3])
                    req += c * max((x[2] - K) if kind == "call" else (K - x[2]), 0.0)   # spread: the strike width at risk
                    x[3] -= c; q -= c
                if q > 0:
                    S = S0 * shock
                    req += _naked(q, S, K, kind, px(kind, S, K, v * ivm), True)
        for tk, kind, K, uu, S0, v, ix in pos:
            if not ix and uu < 0:
                S = S0 * shock; p_ = px(kind, S, K, v * ivm)
                sing.setdefault(tk, []).append((_naked(-uu, S, K, kind, p_, False), -uu * p_))
        for sides in sing.values():   # single-name short straddle: the larger side + the other side's premium
            if len(sides) == 2:
                (r1, p1), (r2, p2) = sides
                req += max(r1 + p2, r2 + p1)
            else:
                req += sum(r for r, _ in sides)
        return req

    def _months(name):
        kw, mask, u = LEGCFG[name]
        res = Backtest(config.StrategyConfig(**{**BASE, **kw, "trade_mask": mask}), u, iv).run()
        out = []
        for m in res.months:
            T = (m.expiry - m.entry).days / 365.0
            pos, prem = [], 0.0
            for l in m.legs:
                if l.units == 0:
                    continue
                if l.kind == "cboe":   # the Cboe index's own option legs on this notional
                    sgn = -np.sign(l.units)   # +1: we hold the index's options as they are
                    for kind, kk, sg_ in CBOE_LEGS[l.ticker]:
                        K = Backtest._cboe_strike(kk, l.S0, l.iv, T, 0.0)
                        pos.append((l.ticker, kind, K, sgn * sg_ * abs(l.units), l.S0, l.iv, True))
                else:
                    pos.append((l.ticker, l.kind, l.K, l.units, l.S0, l.iv, l.is_index))
            for tk, kind, K, uu, S0, v, ix in pos:
                if uu > 0:
                    prem += uu * float(bs.put_price(S0, K, T, v, 0.0, 0.0) if kind == "put" else bs.call_price(S0, K, T, v, 0.0, 0.0))
            out.append(dict(t0=m.entry, leg=name, req=_req(pos, 1.0, T) / 1e6 * 100, req_shock=_req(pos, 0.8, T) / 1e6 * 100,
                            prem=prem / 1e6 * 100, on=bool(m.legs)))
        return out

    with ProcessPoolExecutor(max_workers=4, mp_context=mp.get_context("fork")) as ex:
        M = pd.DataFrame([r for rows in ex.map(_months, NEED) for r in rows])
    pd.concat([OLD_M, M], ignore_index=True).to_csv(MF, index=False)
M = pd.read_csv(MF, parse_dates=["t0"])
pv = {c: M.pivot_table(index="t0", columns="leg", values=c, aggfunc="sum").fillna(0.0) for c in ("req", "req_shock", "prem")}
for c in pv:
    wings = pv[c][["PW", "CO", "EV"]].sum(axis=1)
    pv[c]["H total (F + wings)"] = pv[c]["F"] + wings; pv[c]["C total (A + wings)"] = pv[c]["A"] + wings
    pv[c]["H 1x + C 1x (F + A + 2 x wings)"] = pv[c]["F"] + pv[c]["A"] + 2 * wings
# margin of each blend, cycle by cycle (H a x + C b x = F a + A b + wings (a + b))
wsh = pv["req_shock"][["PW", "CO", "EV"]].sum(axis=1)
BM = pd.DataFrame({(a, b_): [(a * pv["req_shock"]["F"] + b_ * pv["req_shock"]["A"] + (a + b_) * wsh).max()]
                   for a, b_ in BL.index}).T[0]
BM.index.names = ["H", "C"]
CAP = 65.0   # roughly what an 80% SPY + 20% T-bills Reg-T account can carry after a 20% fall (see the README)
ok = BL[BM.reindex(BL.index) <= CAP]
ab_ok = ok.calmar.idxmax()
MS = pd.DataFrame({"requirement: mean": pv["req"].mean(), "median": pv["req"].median(), "95th pct": pv["req"].quantile(0.95),
                   "max": pv["req"].max(), "after a -20% shock: mean": pv["req_shock"].mean(), "shock max": pv["req_shock"].max(),
                   "long premium paid: mean": pv["prem"].mean(), "premium max": pv["prem"].max()})

T.round(2).to_csv(RESULTS / "overlay_8020_VOLVUE.csv")
pd.set_option("display.width", 260); pd.set_option("display.max_columns", 30); pd.set_option("display.max_colwidth", 40)
with open(RESULTS / "overlay_8020.txt", "w") as f:
    f.write(f"80% SPY + 20% T-bills + sleeve overlay, {days[0].date()} .. {days[-1].date()}, rebalanced each third-Friday cycle, %\n")
    f.write("r = 0.8 r_SPY + 0.2 r_cash + k (r_sleeve - r_cash); daily drawdowns\n\n")
    f.write(T.round(2).to_string() + "\n\n")
    f.write("Yearly, %:\n" + Y.round(1).to_string() + "\n\n")
    for tag in SC:
        f.write(f"{tag} size scan (80% SPY): CAGR / maxDD / Calmar by k\n" + SC[tag].iloc[::5].round(2).T.to_string() + "\n\n")
    f.write("Blends, 80% SPY + 20% T-bills + H a x + C b x (rows a, columns b): Calmar / CAGR / maxDD\n")
    for c in ("calmar", "cagr", "maxdd"):
        f.write(BL[c].unstack().round(2).to_string() + "\n\n")
    f.write("Blends' Reg-T margin after a -20% shock, cycle maximum, % of account (rows H, columns C):\n")
    f.write(BM.unstack().round(0).to_string() + "\n")
    f.write(f"Highest Calmar with the shock maximum within {CAP:.0f}%: H {ab_ok[0]:g}x + C {ab_ok[1]:g}x, Calmar "
            f"{ok.calmar[ab_ok]:.2f}, CAGR {ok.cagr[ab_ok]:.2f}%, maxDD {ok.maxdd[ab_ok]:.2f}%\n\n")
    f.write("Margin for the sleeves at 1x, % of account (Reg-T estimate at each cycle's entry, and after every underlying falls 20% with IV x1.6 and\n"
            "half the tenor left; hedges get no credit under Reg-T; portfolio margin needs much less). Scale with k.\n"
            + MS.round(1).to_string() + "\n")
print(open(RESULTS / "overlay_8020.txt").read())
