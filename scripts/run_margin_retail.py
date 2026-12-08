"""Margin and account size at retail brokers (IBKR, tastytrade, Admirals) for DefensiveBook (k=1) and for the
dispersion sleeve alone (3.75x). Per third-Friday cycle, requirement as a fraction of strategy equity:

  option book   results/regime_margin_VOLVUE.csv: Reg-T (naked-short rule, straddle rule, 50% on hedges) and a
                TIMS-style stress (SPY +/-12%, singles +/-15%) per 1x notional, from the actual legs; x3.75
  sector ETFs   100% of equity while SPY > 200d: Reg-T 50% initial (25% maintenance), portfolio margin 15% stress
  TLT trend     37.5% of equity while TLT > 200d: /ZB futures at ~4% exchange margin, or shares (Reg-T 50%, PM 15%)
  TLT straddle  75% notional, ATM, weekly hedge: Reg-T = 20% of underlying + straddle premium + 50% of the average
                hedge (25% of notional); PM = worst of +/-12% at entry (~ stress - premium) on the hedged position
No cross-sleeve offsets (conservative). Writes results/margin_retail.csv and site/data/margin.json."""
import sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np, pandas as pd
from dispersion import bs
from dispersion.backtest.engine import third_fridays
from dispersion.data.paths import RESULTS, CACHE
SITE = Path(__file__).resolve().parents[1] / "site" / "data"
M = pd.read_csv(RESULTS / "regime_margin_VOLVUE.csv", index_col=0, parse_dates=True)
px = pd.read_csv(CACHE / "live_prices.csv", index_col=0, parse_dates=True).ffill(); spy, tlt = px["SPY"], px["TLT"]
tiv = pd.read_parquet(CACHE / "volvue_tlt.parquet"); tiv["date"] = pd.to_datetime(tiv["date"]); tiv = tiv.set_index("date")["iv_mean_30"].astype(float) / 100.0
LB, W_SEC, W_TLT, W_STR = 3.75, 1.0, 0.375, 0.75
# ---- per-cycle sleeve states and straddle requirement ----
rows = []
for d in M.index:
    on_sec = float(spy.loc[:d].iloc[-1]) > float(spy.rolling(200).mean().loc[:d].iloc[-1])
    on_tlt = float(tlt.loc[:d].iloc[-1]) > float(tlt.rolling(200).mean().loc[:d].iloc[-1])
    iv = float(tiv.loc[:d].iloc[-1]) if len(tiv.loc[:d]) else 0.13
    T = 30 / 365; prem = (bs.call_price(1.0, 1.0, T, iv) + bs.put_price(1.0, 1.0, T, iv))  # straddle premium per $1 of TLT
    str_regt = 0.20 + prem + 0.5 * 0.25                       # naked straddle rule + 50% on the average hedge
    str_pm12 = max(0.0, 0.12 - prem); str_pm15 = max(0.0, 0.15 - prem)
    rows.append(dict(date=d, on_sec=on_sec, on_tlt=on_tlt, tlt_iv=iv, str_prem=prem, book_regt=M.loc[d, "regt"], book_pm=M.loc[d, "pm"], str_regt=str_regt, str_pm=str_pm12, str_pm15=str_pm15))
X = pd.DataFrame(rows).set_index("date")
def usage(book_mult, sec, tltw, strw, regt=True, tlt_mode="futures", house15=False):
    """requirement / equity per cycle"""
    b = X["book_regt"] if regt else X["book_pm"]
    s = X["on_sec"] * sec * (0.50 if regt else (0.15 if not house15 else 0.15))
    t = X["on_tlt"] * tltw * (0.04 if tlt_mode == "futures" else (0.50 if regt else 0.15))
    st = strw * (X["str_regt"] if regt else (X["str_pm15"] if house15 else X["str_pm"]))
    return book_mult * b + s + t + st
def summ(u): return dict(median=round(float(u.median()) * 100, 1), p95=round(float(u.quantile(0.95)) * 100, 1), max=round(float(u.max()) * 100, 1), max_date=u.idxmax().strftime("%Y-%m-%d"))
books = {"DefensiveBook (k=1)": dict(book_mult=LB, sec=W_SEC, tltw=W_TLT, strw=W_STR), "Dispersion sleeve alone (3.75x)": dict(book_mult=LB, sec=0, tltw=0, strw=0), "Dispersion sleeve at 1x": dict(book_mult=1.0, sec=0, tltw=0, strw=0)}
out = {}
for name, kw in books.items():
    r = {}
    r["regt_futures"] = summ(usage(regt=True, tlt_mode="futures", **kw)); r["regt_shares"] = summ(usage(regt=True, tlt_mode="shares", **kw))
    r["pm_futures"] = summ(usage(regt=False, tlt_mode="futures", **kw)); r["pm_house15"] = summ(usage(regt=False, tlt_mode="futures", house15=True, **kw))
    # scale that keeps peak usage under a rail (100% = no call ever on the backtest path; 70% = working buffer)
    u_regt = usage(regt=True, tlt_mode="futures", **kw); u_pm = usage(regt=False, tlt_mode="futures", **kw)
    r["max_scale_regt_100"] = round(1.0 / float(u_regt.max()), 2); r["max_scale_regt_70"] = round(0.7 / float(u_regt.max()), 2)
    r["max_scale_pm_100"] = round(1.0 / float(u_pm.max()), 2); r["max_scale_pm_70"] = round(0.7 / float(u_pm.max()), 2)
    # account needed per $100k of strategy equity so that the peak never exceeds 100% / 70% of the account
    r["acct_per_100k_regt"] = round(100 * float(u_regt.max())); r["acct_per_100k_regt_70"] = round(100 * float(u_regt.max()) / 0.7)
    r["acct_per_100k_pm"] = round(100 * float(u_pm.max())); r["acct_per_100k_pm_70"] = round(100 * float(u_pm.max()) / 0.7)
    # component medians (PM, futures)
    comp = {"option book": float((kw["book_mult"] * X["book_pm"]).median()), "sector ETFs": float((X["on_sec"] * kw["sec"] * 0.15).median()), "TLT futures": float((X["on_tlt"] * kw["tltw"] * 0.04).median()), "TLT straddle": float((kw["strw"] * X["str_pm"]).median())}
    r["pm_components_median"] = {k: round(v * 100, 1) for k, v in comp.items()}
    compr = {"option book": float((kw["book_mult"] * X["book_regt"]).median()), "sector ETFs": float((X["on_sec"] * kw["sec"] * 0.50).median()), "TLT futures": float((X["on_tlt"] * kw["tltw"] * 0.04).median()), "TLT straddle": float((kw["strw"] * X["str_regt"]).median())}
    r["regt_components_median"] = {k: round(v * 100, 1) for k, v in compr.items()}
    out[name] = r
    print(f"== {name}\n  Reg-T (TLT futures) median/p95/max usage: {r['regt_futures']}\n  Reg-T (TLT shares): {r['regt_shares']}\n  PM: {r['pm_futures']}  | PM house 15%: {r['pm_house15']}\n  max scale Reg-T 100%/70%: {r['max_scale_regt_100']} / {r['max_scale_regt_70']} | PM: {r['max_scale_pm_100']} / {r['max_scale_pm_70']}\n  PM comps median: {r['pm_components_median']} | RegT comps: {r['regt_components_median']}")
# Admirals: CFDs only (no listed US options): sector ETF CFDs 20%, TLT CFD 20% -> usage of the two price sleeves; option book and straddle not available
adm = X["on_sec"] * W_SEC * 0.20 + X["on_tlt"] * W_TLT * 0.20
out["admirals_price_sleeves_only"] = dict(usage=summ(adm), note="ETF CFDs at 20% margin (retail, ETFs above $5bn AUM); no listed options, so the option book and the TLT straddle cannot be held; overnight financing on the long CFD notional (benchmark + ~2.5-3%) is an extra drag on the sector sleeve")
out["brokers"] = {
    "IBKR": dict(regt="Reg-T margin account, no minimum beyond the broker's", pm="Portfolio margin from $110k net liquidation to enable, $100k to keep", futures="/ZB and /UB listed; options on SPY, TLT and all 30 names", pm_stress="house stress +/-15% on stocks and ETFs (our model: SPY +/-12%, singles +/-15%)"),
    "tastytrade": dict(regt="Reg-T margin account (The Works permissions for naked options)", pm="Portfolio margin from $125k to enable, $100k to keep", futures="/ZB and /UB listed; options on SPY, TLT and all 30 names", pm_stress="TIMS-style stress; house rules add concentration and vega haircuts"),
    "Admirals": dict(regt="CFD account (ESMA retail leverage): ETF CFDs 20% margin, index CFDs 5%", pm="n/a", futures="no US Treasury futures; bond CFDs", options="no listed options: option book and TLT straddle cannot be run"),
}
out["generated"] = pd.Timestamp.today().strftime("%Y-%m-%d"); out["cycles"] = int(len(X)); out["period"] = [X.index[0].strftime("%Y-%m-%d"), X.index[-1].strftime("%Y-%m-%d")]
X.to_csv(RESULTS / "margin_retail.csv"); json.dump(out, open(SITE / "margin.json", "w"), indent=1)
print("Admirals (price sleeves only):", out["admirals_price_sleeves_only"]["usage"]); print("DONE")
