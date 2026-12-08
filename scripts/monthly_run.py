"""Monthly production run for DefensiveBook.
1. IV data: the VolVue archive on S3 (scripts/volvue_from_s3.py builds the local caches), extended to the latest
   date with alphaquery's public statistics for the names the book needs.
2. Regime signals, then the put wing, call wing, event selling and the TLT straddle through the latest date with
   production settings (vol-path marks, smoothed and lagged correlation gates).
3. site/data/live_legs.csv, then the site data and pages; --deploy uploads to zembihf.xyz."""
import sys, subprocess, logging, argparse
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np, pandas as pd
from dispersion import config
from dispersion.backtest.engine import Backtest, third_fridays
from dispersion.data.universe import load_universe
from dispersion.data import alphaquery
from dispersion.data.volvue import VolVueIV, CACHE_FILE, TERM_FILE
from dispersion.data.paths import RESULTS, CACHE
from dispersion.signals import build_signals
from dispersion.tlt_straddle import tlt_option_leg
from dispersion.data import rates as R
logging.basicConfig(level=logging.WARNING)
ROOT = Path(__file__).resolve().parents[1]; SITE = ROOT / "site" / "data"; SITE.mkdir(parents=True, exist_ok=True)
ap = argparse.ArgumentParser(); ap.add_argument("--deploy", action="store_true"); ap.add_argument("--no-fetch", action="store_true"); args = ap.parse_args()
# 1. IV caches from the S3 archive, extended with alphaquery
if not CACHE_FILE.exists():
    subprocess.run([sys.executable, str(ROOT / "scripts" / "volvue_from_s3.py")], check=True)
iv_long = pd.read_parquet(CACHE_FILE); term_long = pd.read_parquet(TERM_FILE)
iv_long["date"] = pd.to_datetime(iv_long["date"]); term_long["date"] = pd.to_datetime(term_long["date"])
vv_end = iv_long["date"].max(); print("VolVue archive through", vv_end.date())
uni = load_universe(); uni100 = load_universe(); uni100.top_liq = 100; uni100._cache = {}
latest_tf = third_fridays(uni.spy.index)[-1]
need = ["SPY", "TLT"] + [t for t in uni100.tradable(latest_tf) if t not in ("SPY", "TLT")]
if not args.no_fetch:
    aq = alphaquery.fetch(need); aq = aq[aq["date"] > vv_end]
    if len(aq):
        add_iv = aq[["ticker", "date", "iv_call_30", "iv_put_30", "iv_mean_30"]].copy(); add_iv["iv_skew_30"] = np.nan
        add_term = aq[["ticker", "date", "iv_call_20", "iv_call_60"]].copy()
        for c in ("iv_call_30_perc", "iv_call_30_rank", "hv_cc_20"): add_term[c] = np.nan
        iv_long = pd.concat([iv_long[~((iv_long["date"] > vv_end))], add_iv], ignore_index=True).sort_values(["ticker", "date"])
        term_long = pd.concat([term_long[~((term_long["date"] > vv_end))], add_term], ignore_index=True).sort_values(["ticker", "date"])
        iv_long.to_parquet(CACHE_FILE, index=False); term_long.to_parquet(TERM_FILE, index=False); iv_long[iv_long.ticker == "TLT"].to_parquet(CACHE / "volvue_tlt.parquet", index=False)
        print("alphaquery extension:", aq["ticker"].nunique(), "names through", aq["date"].max().date())
iv = VolVueIV("iv_call_30", long_df=iv_long)
# 2. signals and masks
sig = build_signals(uni, iv); sig.to_parquet(RESULTS / "regime_signals.parquet")
b = sig.bcor.rolling(5).mean(); v = sig.vix.rolling(5).mean(); bp = b.rolling(504, min_periods=250).rank(pct=True)
HI = (bp > 0.75).shift(1).fillna(False); LO = ((b < 0.30) & (v < 0.20)).shift(1).fillna(False)
print("signals through", sig.index[-1].date(), "| corr pct %.2f, corr %.3f, vix %.1f | put wing %s, call wing %s" % (bp.iloc[-1], b.iloc[-1], v.iloc[-1], bool(HI.iloc[-1]), bool(LO.iloc[-1])))
# 3. sleeves through the latest date
base = dict(cycle="third_friday", dividends=True, fixed_notional=True, equity=1e6, cash_yield=False, costs=config.REALISTIC_SPY, hedge_scope="split", vol_path_marks=True, open_last_cycle=True)
SL = {"PW": (dict(index_legs=(("RXM", +1, 1.0), ("BXMD", +1, 1.0)), singles_structure="put", short_wing_delta=None, single_put_iv_mult=1.05, trade_mask=HI), uni),
      "CO": (dict(index_leg="BXMD", singles_structure="vertical", short_wing_delta=None, trade_mask=LO), uni),
      "EV": (dict(index_notional_scale=0.0, singles_structure="straddle", singles_sign=-1, term_filter="event_only", n_names=100, hedge_scope="book"), uni100)}
legs = {}
for k, (kw, u) in SL.items():
    res = Backtest(config.StrategyConfig(**{**base, **kw}), u, iv).run(); legs[k] = res.equity.ffill() - 1e6
    on = [m for m in res.months if m.legs]; print(k, "through", legs[k].index[-1].date(), "cycles", len(res.months), "on", len(on), "last entry", res.months[-1].entry.date(), "on" if res.months[-1].legs else "off")
days = legs["PW"].index; book = sum(legs.values())
tlt_px = uni.close_adj["TLT"] if "TLT" in uni.close_adj.columns else pd.read_csv(CACHE / "live_prices.csv", index_col=0, parse_dates=True)["TLT"]
tlt_px = tlt_px.reindex(days).ffill()
tiv = iv.field_panel("iv_mean_30")["TLT"].dropna() / 100.0
straddle, _ = tlt_option_leg(tlt_px, tiv, R.fedfunds_daily(days), side=-1, hedge="W", vol_path=True, open_last=True)
out = pd.DataFrame({"book_volpath": book, **{f"{k}_volpath": s for k, s in legs.items()}, "straddle": straddle.reindex(days).ffill().fillna(0.0)})
out.to_csv(SITE / "live_legs.csv"); print("live legs written through", days[-1].date())
# 4. pages (+ deploy)
subprocess.run([sys.executable, str(ROOT / "scripts" / "run_margin_retail.py")], check=True)
subprocess.run([sys.executable, str(ROOT / "scripts" / "defensivebook_data.py")], check=True)
subprocess.run([sys.executable, str(ROOT / "scripts" / "defensivebook_site.py")], check=True)
if args.deploy:
    subprocess.run([sys.executable, str(ROOT / "scripts" / "deploy_site.py")], check=True)
print("DONE")
