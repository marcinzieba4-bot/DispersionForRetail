"""Monthly production run for DefensiveBook: refresh IVs (VolVue, incremental), rebuild the regime signals, run the
option book sleeves and the TLT straddle through the latest date with production settings (vol-path marks,
smoothed/lagged correlation gates), save the live legs, then regenerate the site data and pages.
Needs: the price cache (scripts/fetch_data.py) and an active VolVue subscription (VOLVUE_API_KEY)."""
import sys, subprocess, logging
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np, pandas as pd
from dispersion import config
from dispersion.backtest.engine import Backtest
from dispersion.data.universe import load_universe
from dispersion.data import volvue
from dispersion.data.volvue import VolVueIV
from dispersion.data.paths import RESULTS, CACHE
from dispersion.signals import build_signals
from dispersion.tlt_straddle import tlt_option_leg
from dispersion.data import rates as R
logging.basicConfig(level=logging.WARNING)
ROOT = Path(__file__).resolve().parents[1]; SITE = ROOT / "site" / "data"
# 1. IVs: every ticker in the price cache + SPY + TLT, incremental
tick = sorted(p.stem for p in (CACHE / "prices").glob("*.parquet")); tick = ["SPY", "TLT"] + [t for t in tick if t not in ("SPY", "TLT")]
df = volvue.fetch_history(tick, start="2006-01-01")
last_iv = pd.to_datetime(df["date"]).max(); print("IV through", last_iv.date(), "tickers", df["ticker"].nunique())
# term-structure fields for the event filter (iv_call_20 / iv_call_60): same incremental fetch as scripts/fetch_volvue_term.py
subprocess.run([sys.executable, str(ROOT / "scripts" / "fetch_volvue_term.py")], check=False)
# 2. universe, signals, masks
uni = load_universe(); iv = VolVueIV("iv_call_30")
sig = build_signals(uni, iv); sig.to_parquet(RESULTS / "regime_signals.parquet")
b = sig.bcor.rolling(5).mean(); v = sig.vix.rolling(5).mean(); bp = b.rolling(504, min_periods=250).rank(pct=True)
HI = (bp > 0.75).shift(1).fillna(False); LO = ((b < 0.30) & (v < 0.20)).shift(1).fillna(False)
# 3. sleeves through the latest date
uni100 = load_universe(); uni100.top_liq = 100; uni100._cache = {}
base = dict(cycle="third_friday", dividends=True, fixed_notional=True, equity=1e6, cash_yield=False, costs=config.REALISTIC_SPY, hedge_scope="split", vol_path_marks=True)
SL = {"PW": (dict(index_legs=(("RXM", +1, 1.0), ("BXMD", +1, 1.0)), singles_structure="put", short_wing_delta=None, single_put_iv_mult=1.05, trade_mask=HI), uni),
      "CO": (dict(index_leg="BXMD", singles_structure="vertical", short_wing_delta=None, trade_mask=LO), uni),
      "EV": (dict(index_notional_scale=0.0, singles_structure="straddle", singles_sign=-1, term_filter="event_only", n_names=100, hedge_scope="book"), uni100)}
legs = {}
for k, (kw, u) in SL.items():
    res = Backtest(config.StrategyConfig(**{**base, **kw}), u, iv).run(); legs[k] = res.equity.ffill() - 1e6
    print(k, "through", legs[k].index[-1].date(), "cycles", len(res.months), "last-cycle P&L %.0f" % (legs[k].iloc[-1] - legs[k].loc[:res.months[-1].entry].iloc[-1]))
days = legs["PW"].index
book = sum(legs.values())
tlt_px = pd.read_csv(CACHE / "live_prices.csv", index_col=0, parse_dates=True)["TLT"].reindex(days).ffill()
tiv = iv.field_panel("iv_mean_30")["TLT"].dropna() / 100.0
rf = R.fedfunds_daily(days)
straddle, _ = tlt_option_leg(tlt_px, tiv, rf, side=-1, hedge="W", vol_path=True)
out = pd.DataFrame({"book_volpath": book, **{f"{k}_volpath": v for k, v in legs.items()}, "straddle": straddle.reindex(days).ffill().fillna(0.0)})
out.to_csv(SITE / "live_legs.csv"); print("live legs written through", days[-1].date())
# 4. pages
subprocess.run([sys.executable, str(ROOT / "scripts" / "defensivebook_data.py")], check=True)
subprocess.run([sys.executable, str(ROOT / "scripts" / "defensivebook_site.py")], check=True)
print("DONE")
