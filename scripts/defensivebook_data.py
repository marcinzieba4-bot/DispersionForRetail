"""Page data for DefensiveBook (from the stored backtest legs) and the live status (fresh prices + VolVue)."""
import sys, json, datetime as dt
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np, pandas as pd
from dispersion.backtest import metrics
from dispersion.data import rates as R
from dispersion.data.paths import RESULTS, CACHE
ROOT = Path(__file__).resolve().parents[1]; SITE = ROOT / "site" / "data"; SITE.mkdir(parents=True, exist_ok=True)
import yfinance as yf
# ---------------- fresh prices ----------------
TICK = ["SPY", "TLT", "XLK", "XLF", "XLV", "XLY", "XLP", "XLE", "XLI", "XLB", "XLU"]
px = yf.download(TICK, start="2004-01-01", progress=False, auto_adjust=True)["Close"].ffill()
px.to_csv(CACHE / "live_prices.csv")
spy = px["SPY"]; tlt = px["TLT"]; sec = px[[t for t in TICK if t.startswith("XL")]]
# ---------------- page data from the stored legs (line S, k=1, vol-path marks) ----------------
LIVE = SITE / "live_legs.csv"
if LIVE.exists():
    V = pd.read_csv(LIVE, index_col=0, parse_dates=True); days = V.index; book = V["book_volpath"]; STR = V["straddle"]; legs_source = "live monthly run"
else:
    V = pd.read_csv(RESULTS / "volpath_legs_VOLVUE.csv", index_col=0, parse_dates=True); days = V.index; book = V["book_volpath"]
    STR = pd.read_csv(RESULTS / "tlt_straddle_legs_VOLVUE.csv", index_col=0, parse_dates=True).reindex(days).ffill().fillna(0.0)["short straddle, hedge W"]; legs_source = "stored backtest"
# price-based sleeves rebuilt from the fresh prices over the same days (so they extend to the latest date)
from dispersion.momentum import momentum_leg  # noqa (import kept for parity)
def etf_trend_leg(s, trend=200, trail=0.15, cost_bp=2e-4, notional=1e6):
    cyc = third_fridays(s.index); cyc = cyc.append(pd.DatetimeIndex([s.index[-1]])) if s.index[-1] > cyc[-1] else cyc
    pnl = pd.Series(np.nan, index=s.index); pnl.iloc[0] = 0.0; run = 0.0; ma = s.rolling(trend).mean()
    for a, b in zip(cyc[:-1], cyc[1:]):
        if a < pd.Timestamp("2007-01-01"): continue
        if float(s.loc[a]) < float(ma.loc[a]): pnl.loc[a:b] = run; continue
        seg = s.loc[a:b] / float(s.loc[a]); val = seg.copy(); hi = 1.0; dead = False
        for i in range(1, len(seg)):
            if dead: val.iloc[i] = val.iloc[i - 1]; continue
            p0 = float(seg.iloc[i - 1]); hi = max(hi, p0)
            if i >= 2 and p0 <= hi * (1 - trail): dead = True
        path = notional * (val - 1.0) - notional * cost_bp * 2; pnl.loc[a:b] = run + path.values; run += float(path.iloc[-1])
    return pnl.ffill().fillna(0.0)
def sector_leg(sec, spy, n=3, trend=200, trail=0.15, cost_bp=2e-4, notional=1e6):
    cyc = third_fridays(sec.index); cyc = cyc.append(pd.DatetimeIndex([sec.index[-1]])) if sec.index[-1] > cyc[-1] else cyc
    pnl = pd.Series(np.nan, index=sec.index); pnl.iloc[0] = 0.0; run = 0.0; ma = spy.rolling(trend).mean(); prev = {}
    for a, b in zip(cyc[:-1], cyc[1:]):
        i = sec.index.get_loc(a)
        if i < 260 or a < pd.Timestamp("2007-01-01") or float(spy.loc[a]) < float(ma.loc[a]): pnl.loc[a:b] = run; prev = {}; continue
        r = (sec.iloc[i - 21] / sec.iloc[i - 252] - 1).dropna(); names = r.nlargest(n).index.tolist(); w = 1.0 / n
        seg = sec.loc[a:b, names] / sec.loc[a, names]; val = seg.copy()
        for t in names:
            hi = 1.0; dead = False
            for j in range(1, len(seg)):
                if dead: val.iloc[j, val.columns.get_loc(t)] = val.iloc[j - 1][t]; continue
                p0 = float(seg.iloc[j - 1][t]); hi = max(hi, p0)
                if j >= 2 and p0 <= hi * (1 - trail): dead = True
        turn = sum(abs(w - prev.get(t, 0.0)) for t in names) + sum(v for t, v in prev.items() if t not in names)
        path = notional * ((val * w).sum(axis=1) - 1.0) - notional * turn * cost_bp; pnl.loc[a:b] = run + path.values; run += float(path.iloc[-1]); prev = {t: w for t in names}
    return pnl.ffill().fillna(0.0)
from dispersion.backtest.engine import third_fridays
S3 = sector_leg(sec.reindex(px.index).ffill(), spy).reindex(days).ffill().fillna(0.0)
TLTl = etf_trend_leg(tlt).reindex(days).ffill().fillna(0.0)
comp = pd.read_csv(RESULTS / "volpath_legs_VOLVUE.csv", index_col=0, parse_dates=True)
rf = R.fedfunds_daily(days); cash_acc = (1 + rf / 252.0).cumprod()
ent = list(third_fridays(days)); ent = [d for d in ent if d >= days[0]] + ([days[-1]] if days[-1] > third_fridays(days)[-1] else [])
W = {"sector": (1.0, S3), "book": (3.75, book), "tlt": (0.375, TLTl), "straddle": (0.75, STR)}
def equity(parts, k=1.0):
    """contrib: {sleeve: {cycle end -> $ increment over the cycle}}"""
    E = 1e6; out = pd.Series(np.nan, index=days); out.iloc[0] = E; contrib = {n: {} for n in list(parts) + ["cash"]}
    for a, b in zip(ent[:-1], ent[1:]):
        c = cash_acc.loc[a:b]; seg = E * (c / c.iloc[0]); contrib["cash"][b] = float(E * (c.iloc[-1] / c.iloc[0] - 1))
        for n, (w, p) in parts.items():
            q = p.loc[a:b]; add = k * w * E / 1e6 * (q - q.iloc[0]); seg = seg + add; contrib[n][b] = float(add.iloc[-1])
        out.loc[a:b] = seg.values; E = float(seg.iloc[-1])
    return out.ffill(), contrib
EQ = [("GFC", "2007-10-09", "2009-03-09"), ("Flash crash 2010", "2010-04-23", "2010-07-02"), ("Debt ceiling 2011", "2011-04-29", "2011-10-03"), ("2015-16", "2015-05-21", "2016-02-11"), ("Q4 2018", "2018-09-20", "2018-12-24"), ("Covid 2020", "2020-02-19", "2020-03-23"), ("Bear 2022", "2022-01-03", "2022-10-12"), ("Tariffs 2025", "2025-02-19", "2025-04-08")]
BD = [("Taper tantrum 2013", "2013-05-01", "2013-12-31"), ("Rates up 2016-18", "2016-07-08", "2018-10-05"), ("Bond bear 2020-23", "2020-08-04", "2023-10-19"), ("2022 calendar year", "2022-01-03", "2022-12-30"), ("Autumn 2023", "2023-07-19", "2023-10-19")]
spy_d = spy.reindex(days).ffill(); tlt_d = tlt.reindex(days).ffill(); sm = metrics.monthly_returns(spy_d); tm = metrics.monthly_returns(tlt_d)
spy_yearly = {str(k): round(float(v) * 100, 1) for k, v in metrics.yearly(spy_d).items()}
def analyse(e, contrib, parts):
    """Everything the page needs for one equity path: stats, monthly table, yearly, per-part contribution, selloff episodes, conditional table, weekly curves."""
    st = metrics.summary(e, spy_d); mr = metrics.monthly_returns(e)
    tbl = {}
    for d, v in mr.items():
        tbl.setdefault(str(d.year), {})[d.month] = round(float(v) * 100, 2)
    yearly = {str(k): round(float(v) * 100, 1) for k, v in metrics.yearly(e).items()}
    cy = {}
    for yr in sorted(set(days.year)):
        e0 = float(e[e.index.year == yr].iloc[0]); cy[str(yr)] = {n: round(sum(v for b, v in contrib[n].items() if b.year == yr) / e0 * 100, 1) for n in list(parts) + ["cash"]}
    def episode(a, b):
        s0, s1 = spy_d.loc[:a].iloc[-1], spy_d.loc[:b].iloc[-1]; t0, t1 = tlt_d.loc[:a].iloc[-1], tlt_d.loc[:b].iloc[-1]; q0 = e.loc[:a].iloc[-1]; seg = e.loc[a:b]
        return dict(spy=round((s1 / s0 - 1) * 100, 1), tlt=round((t1 / t0 - 1) * 100, 1), book=round((seg.iloc[-1] / q0 - 1) * 100, 1), worst=round((seg.min() / q0 - 1) * 100, 1))
    eq_ep = [dict(name=n, start=a, end=b, **episode(a, b)) for n, a, b in EQ]; bd_ep = [dict(name=n, start=a, end=b, **episode(a, b)) for n, a, b in BD]
    j = mr.index.intersection(sm.index).intersection(tm.index); cond = {}
    for name, m in (("SPY up months", sm[j] > 0), ("SPY down months", sm[j] < 0), ("SPY down >5%", sm[j] < -0.05), ("TLT up months", tm[j] > 0), ("TLT down months", tm[j] < 0), ("TLT down >3%", tm[j] < -0.03), ("Both SPY and TLT down", (sm[j] < 0) & (tm[j] < 0))):
        x = mr[j][m.values]; cond[name] = dict(n=int(len(x)), book=round(float(x.mean()) * 100, 2), hit=round(float((x > 0).mean()) * 100), spy=round(float(sm[j][m.values].mean()) * 100, 2), tlt=round(float(tm[j][m.values].mean()) * 100, 2))
    wk = e.resample("W-FRI").last().dropna(); spy_w = spy_d.resample("W-FRI").last().reindex(wk.index).ffill(); tlt_w = tlt_d.resample("W-FRI").last().reindex(wk.index).ffill()
    curve = dict(dates=[d.strftime("%Y-%m-%d") for d in wk.index], book=[round(float(v / wk.iloc[0]) * 100, 2) for v in wk], spy=[round(float(v / spy_w.iloc[0]) * 100, 2) for v in spy_w], tlt=[round(float(v / tlt_w.iloc[0]) * 100, 2) for v in tlt_w],
                 book_dd=[round(float(v) * 100, 2) for v in (wk / wk.cummax() - 1)], spy_dd=[round(float(v) * 100, 2) for v in (spy_w / spy_w.cummax() - 1)])
    stats = {k: (round(float(v) * 100, 2) if k in ("cagr", "vol", "maxdd", "maxdd_monthly", "worst_month", "best_month", "var95_m", "cvar95_m", "worst_3m", "worst_12m", "pct_pos_months", "avg_in_spy_down_m", "avg_in_spy_worst10") else round(float(v), 3)) for k, v in st.items() if k != "months"}
    stats["sharpe_2h"] = round(float(metrics.second_half(e)["sharpe"]), 2); stats["months"] = int(st["months"]); stats["start"] = days[0].strftime("%Y-%m-%d"); stats["end"] = days[-1].strftime("%Y-%m-%d")
    wm = mr.idxmin(); stats["worst_month_label"] = wm.strftime("%b %Y"); stats["best_month_label"] = mr.idxmax().strftime("%b %Y")
    return dict(stats=stats, monthly=tbl, yearly=yearly, spy_yearly=spy_yearly, contrib_by_year=cy, equity_episodes=eq_ep, bond_episodes=bd_ep, conditional=cond, curve=curve)
e, contrib = equity(W)
A = analyse(e, contrib, W); stats = A["stats"]; yearly = A["yearly"]
sleeves_alone = {}
for n, (w, p) in W.items():
    ea, _ = equity({n: (w, p)}); sa = metrics.summary(ea, spy_d); sleeves_alone[n] = dict(cagr=round(sa["cagr"] * 100, 1), sharpe=round(sa["sharpe"], 2), maxdd=round(sa["maxdd"] * 100, 1), beta=round(sa.get("beta", 0), 2))
    ew, _ = equity({m: W[m] for m in W if m != n}); sw = metrics.summary(ew, spy_d); sleeves_alone[n]["without_cagr"] = round(sw["cagr"] * 100, 1); sleeves_alone[n]["without_sharpe"] = round(sw["sharpe"], 2); sleeves_alone[n]["without_maxdd"] = round(sw["maxdd"] * 100, 1)
page = dict(generated=dt.date.today().isoformat(), legs_source=legs_source, sleeves=sleeves_alone, **A)
# ---- dispersion-only version: the regime option book alone at its in-book sizing (3.75x equity notional), cash yield on the equity ----
WINGS = {"PW": (3.75, V["PW_volpath"]), "CO": (3.75, V["CO_volpath"]), "EV": (3.75, V["EV_volpath"])}
ed, contrib_d = equity(WINGS); D = analyse(ed, contrib_d, WINGS)
e1, c1 = equity(WINGS, k=1 / 3.75); s1 = metrics.summary(e1, spy_d)
D["at_1x"] = dict(cagr=round(s1["cagr"] * 100, 1), sharpe=round(s1["sharpe"], 2), maxdd=round(s1["maxdd"] * 100, 1), vol=round(s1["vol"] * 100, 1))
# wing activity: share of cycles each wing was on (non-zero P&L change over the cycle)
act = {}
for n, (w, p) in WINGS.items():
    on = [abs(float(p.loc[:b].iloc[-1] - p.loc[:a].iloc[-1])) > 1e-9 for a, b in zip(ent[:-1], ent[1:])]; act[n] = round(100 * sum(on) / len(on))
D["wing_on_pct"] = act; D["generated"] = page["generated"]; D["legs_source"] = legs_source
json.dump(D, open(SITE / "dispersion.json", "w"))
print("dispersion-only: cagr", D["stats"]["cagr"], "sharpe", D["stats"]["sharpe"], "maxdd", D["stats"]["maxdd"], "| 1x", D["at_1x"], "| on%", act)
json.dump(page, open(SITE / "defensivebook.json", "w"))
print("page data: cagr", stats["cagr"], "sharpe", stats["sharpe"], "maxdd", stats["maxdd"], "months", stats["months"])
# ---------------- live status ----------------
today = px.index[-1]
ma_spy = spy.rolling(200).mean(); ma_tlt = tlt.rolling(200).mean()
r121 = sec.shift(21).iloc[-1] / sec.shift(252).iloc[-1] - 1
rank = r121.sort_values(ascending=False)
tf = third_fridays(px.index); last_tf = tf[tf <= today][-1]
# next third Friday
nxt = None; d = today + pd.Timedelta(days=1)
while nxt is None:
    if d.weekday() == 4 and 15 <= d.day <= 21: nxt = d
    d += pd.Timedelta(days=1)
# cycle-to-date / MTD / QTD / YTD for the price-based sleeves (sector basket chosen at the last third Friday, TLT trend)
spy_on_entry = float(spy.loc[last_tf]) > float(ma_spy.loc[last_tf]); r_entry = (sec.shift(21).loc[last_tf] / sec.shift(252).loc[last_tf] - 1).sort_values(ascending=False); top3 = r_entry.index[:3].tolist()
def ret(series, a, b): return float(series.loc[:b].iloc[-1] / series.loc[:a].iloc[-1] - 1) if len(series.loc[:a]) else float("nan")
def basket_ret(a, b): return float(np.mean([ret(sec[t], a, b) for t in top3])) if spy_on_entry else 0.0
tlt_on_entry = float(tlt.loc[last_tf]) > float(ma_tlt.loc[last_tf])
periods = {"cycle (since %s)" % last_tf.date(): (last_tf, today), "MTD": (today.replace(day=1) - pd.Timedelta(days=1), today), "QTD": (pd.Timestamp(today.year, 3 * ((today.month - 1) // 3) + 1, 1) - pd.Timedelta(days=1), today), "YTD": (pd.Timestamp(today.year - 1, 12, 31), today)}
live = {}
for k, (a, b) in periods.items():
    a2 = max(a, last_tf) if k.startswith("cycle") else a
    live[k] = dict(sector_sleeve=round(basket_ret(max(a, last_tf), b) * 100, 2), tlt_sleeve=round((ret(tlt, max(a, last_tf), b) if tlt_on_entry else 0.0) * 100 * 0.375, 2), spy=round(ret(spy, a, b) * 100, 2), tlt=round(ret(tlt, a, b) * 100, 2))
# whole-book figures from the equity path (live when live legs exist, else through the last stored run)
def eret(a, b):
    ea = e.loc[:a]; eb = e.loc[:b]; return float(eb.iloc[-1] / ea.iloc[-1] - 1) if len(ea) and len(eb) else float("nan")
book_perf = {k: round(eret(a, b) * 100, 2) for k, (a, b) in periods.items()}
def dret(a, b):
    ea = ed.loc[:a]; eb = ed.loc[:b]; return float(eb.iloc[-1] / ea.iloc[-1] - 1) if len(ea) and len(eb) else float("nan")
disp_perf = {k: round(dret(a, b) * 100, 2) for k, (a, b) in periods.items()}
wing_cycle = {n: round(float(p.loc[:today].iloc[-1] - p.loc[:last_tf].iloc[-1]) / 1e4 * 3.75, 2) for n, (w, p) in WINGS.items()} if days[-1] >= last_tf else {}
bt_ytd = eret(pd.Timestamp(today.year - 1, 12, 31), today); bt_q4 = eret(pd.Timestamp(today.year, 3 * ((today.month - 1) // 3) + 1, 1) - pd.Timedelta(days=1), today)
# correlation gate: VolVue basket implied correlation when the key works, else Cboe COR1M (0.92 correlated with it) as the proxy
status_iv = {}
try:
    sigp = pd.read_parquet(RESULTS / "regime_signals.parquet")
    if (today - sigp.index[-1]).days > 10: raise RuntimeError("production signals stale: %s" % sigp.index[-1].date())
    bcor = sigp.bcor.dropna(); vix = sigp.spy_iv.dropna() * 100; src = "basket implied correlation from the production run (VolVue archive + alphaquery), through %s" % sigp.index[-1].date()
    raise StopIteration
except StopIteration:
    pass
except Exception as ex0:
  try:
    from dispersion.data import volvue
    from dispersion.signals import basket_implied_corr
    MEGA = ["AAPL", "MSFT", "NVDA", "AMZN", "META", "GOOGL", "AVGO", "TSLA", "BRK.B", "JPM", "LLY", "V", "XOM", "UNH", "MA", "COST", "HD", "PG", "JNJ", "ABBV", "NFLX", "BAC", "CRM", "ORCL", "AMD", "WMT", "KO", "CVX", "MRK", "PEP"]
    d = volvue.query(MEGA + ["SPY", "TLT"], (today - pd.Timedelta(days=3 * 365 + 30)).strftime("%Y-%m-%d"), today.strftime("%Y-%m-%d"))
    d["date"] = pd.to_datetime(d["date"]); pan = d.pivot_table(index="date", columns="ticker", values="iv_mean_30").astype(float) / 100.0
    names = [t for t in MEGA if t in pan.columns]
    bcor = pd.Series({dd: basket_implied_corr(pan.loc[dd, names], float(pan.loc[dd, "SPY"])) for dd in pan.index}).dropna(); src = "VolVue basket implied correlation (%d names)" % len(names)
    vix = pan["SPY"] * 100
  except Exception as ex:
    def cboe(name):
        c = pd.read_csv(CACHE / f"cboe_{name}.csv"); c["DATE"] = pd.to_datetime(c["DATE"]); return c.set_index("DATE")["CLOSE"].astype(float)
    bcor = cboe("COR1M") / 100.0; vix = cboe("VIX"); src = "Cboe COR1M (proxy: %s; %s)" % (str(ex0)[:50], str(ex)[:40])
b5 = bcor.rolling(5).mean(); bp = b5.rolling(504, min_periods=250).rank(pct=True); v5 = vix.rolling(5).mean()
status_iv = dict(source=src, date=bcor.index[-1].strftime("%Y-%m-%d"), bcor=round(float(bcor.iloc[-1]), 3), bcor_5d=round(float(b5.iloc[-1]), 3), bcor_pct_2y=round(float(bp.iloc[-1]), 3),
                 bcor_75pct_threshold=round(float(b5.rolling(504, min_periods=250).quantile(0.75).iloc[-1]), 3), bcor_2y_median=round(float(b5.rolling(504, min_periods=250).median().iloc[-1]), 3),
                 vix=round(float(vix.iloc[-1]), 1), vix_5d=round(float(v5.iloc[-1]), 1),
                 history=dict(dates=[dd.strftime("%Y-%m-%d") for dd in b5.index[-504:]], bcor_5d=[round(float(x), 3) for x in b5.iloc[-504:]], pct=[round(float(x), 3) if np.isfinite(x) else None for x in bp.iloc[-504:]], vix_5d=[round(float(x), 1) for x in v5.iloc[-504:]]))
hi_on = bool(status_iv["bcor_pct_2y"] > 0.75); lo_on = bool(status_iv["bcor_5d"] < 0.30 and status_iv["vix_5d"] < 20)
status = dict(asof=today.strftime("%Y-%m-%d"), last_cycle=last_tf.strftime("%Y-%m-%d"), next_cycle=nxt.strftime("%Y-%m-%d"),
              spy=dict(px=round(float(spy.iloc[-1]), 2), ma200=round(float(ma_spy.iloc[-1]), 2), above=bool(spy.iloc[-1] > ma_spy.iloc[-1]), dist_pct=round(float(spy.iloc[-1] / ma_spy.iloc[-1] - 1) * 100, 1), on_at_entry=spy_on_entry),
              sectors=dict(rank_now=[(t, round(float(v) * 100, 1)) for t, v in rank.items()], held=top3 if spy_on_entry else [], top3_now=rank.index[:3].tolist()),
              tlt=dict(px=round(float(tlt.iloc[-1]), 2), ma200=round(float(ma_tlt.iloc[-1]), 2), above=bool(tlt.iloc[-1] > ma_tlt.iloc[-1]), dist_pct=round(float(tlt.iloc[-1] / ma_tlt.iloc[-1] - 1) * 100, 1), on_at_entry=tlt_on_entry),
              iv=status_iv, book=dict(put_wing_on=hi_on, call_wing_on=lo_on, event_selling="always on", straddle="always on (weekly hedge)", put_wing_gap_pct=round((status_iv["bcor_pct_2y"] - 0.75) * 100, 1), call_wing_corr_gap=round((0.30 - status_iv["bcor_5d"]), 3), call_wing_vix_gap=round(20 - status_iv["vix_5d"], 1)),
              live_sleeves=live, backtest=dict(last_run=days[-1].strftime("%Y-%m-%d"), legs_source=legs_source, ytd_2026=round(bt_ytd * 100, 1), q4_2026_to_last_run=round(bt_q4 * 100, 1), yearly_2026=yearly.get("2026"), book_perf=book_perf, disp_perf=disp_perf, wing_cycle_pct=wing_cycle, disp_ytd=D["yearly"].get(str(today.year))))
json.dump(status, open(SITE / "status.json", "w"), indent=1)
print(json.dumps(status, indent=1)[:3000])
