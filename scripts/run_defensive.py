"""Making the dispersion sleeve more defensive: index-leg weighting (vega / gamma / theta), single-name put
spreads, entry-IV sizing, and iron flies on the event wing. Production settings (vol-path marks, smoothed and
lagged correlation gates, third-Friday cycle, realistic retail costs, split hedge), same data path as
scripts/monthly_run.py, but nothing under site/ is written.

Writes results/defensive_legs_VOLVUE.csv (daily $ P&L per leg on 1M notional), results/defensive_VOLVUE.csv
(sleeve at 3.75x and the DefensiveBook at k=1 for every variant) and results/defensive.txt."""
import ast, sys, subprocess, argparse, multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np, pandas as pd
from dispersion import config
from dispersion.backtest import metrics
from dispersion.backtest.engine import Backtest, third_fridays
from dispersion.data.universe import load_universe
from dispersion.data import alphaquery, rates as R
from dispersion.data.volvue import VolVueIV, CACHE_FILE, TERM_FILE
from dispersion.data.paths import RESULTS, CACHE
from dispersion.signals import build_signals
from dispersion.tlt_straddle import tlt_option_leg

ROOT = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser(); ap.add_argument("--no-fetch", action="store_true"); ap.add_argument("--legs-only", action="store_true")
ap.add_argument("--report-only", action="store_true"); args = ap.parse_args()
LEGS_FILE = RESULTS / "defensive_legs_VOLVUE.csv"
END = "2026-11-20"   # last complete third-Friday cycle in the data

# ---------------------------------------------------------------- variants
PW0 = dict(index_legs=(("RXM", +1, 1.0), ("BXMD", +1, 1.0)), singles_structure="put", short_wing_delta=None, single_put_iv_mult=1.05)
CO0 = dict(index_leg="BXMD", singles_structure="vertical", short_wing_delta=None)
EV0 = dict(index_notional_scale=0.0, singles_structure="straddle", singles_sign=-1, term_filter="event_only", n_names=100, hedge_scope="book")
VARIANTS = {   # name: (wing, overrides, mask: HI | LO | ALL | NOT_LO)
    "PW base (notional = vega-neutral)": ("PW", {}, "HI"),
    "PW index x1.5 (theta-ish)": ("PW", dict(index_notional_scale=1.5), "HI"),
    "PW gamma-neutral index": ("PW", dict(index_notional_mode="gamma"), "HI"),
    "PW index x0.75": ("PW", dict(index_notional_scale=0.75), "HI"),
    "PW 25/10 put spreads": ("PW", dict(single_put_short_delta=10, single_put_wing_iv_mult=1.10), "HI"),
    "PW 25/10 put spreads, wing IV x1.05": ("PW", dict(single_put_short_delta=10, single_put_wing_iv_mult=1.05), "HI"),
    "PW 25/5 put spreads": ("PW", dict(single_put_short_delta=5, single_put_wing_iv_mult=1.15), "HI"),
    "PW 25/10 spreads + long SPY 10d put": ("PW", dict(single_put_short_delta=10, single_put_wing_iv_mult=1.10, put_delta=10, put_iv_mult=1.40), "HI"),
    "PW entry-IV sizing": ("PW", dict(iv_budget=True), "HI"),
    "PW entry-IV sizing + 25/10 spreads": ("PW", dict(iv_budget=True, single_put_short_delta=10, single_put_wing_iv_mult=1.10), "HI"),
    "PW entry-IV sizing, cap 1.5": ("PW", dict(iv_budget=True, iv_budget_cap=1.5), "HI"),
    "PW entry-IV sizing, floor 0.5": ("PW", dict(iv_budget=True, iv_budget_floor=0.5), "HI"),
    "PW cut only above 2x median IV (fitted)": ("PW", dict(iv_budget=True, iv_budget_threshold=0.5), "HI"),
    "CO base": ("CO", {}, "LO"),
    "EV base (short straddles)": ("EV", {}, "ALL"),
    "EV iron fly 20d wings": ("EV", dict(straddle_wing_delta=20), "ALL"),
    "EV iron fly 10d wings": ("EV", dict(straddle_wing_delta=10), "ALL"),
    "EV off in corr-lo": ("EV", {}, "NOT_LO"),
}
BASE = dict(cycle="third_friday", dividends=True, fixed_notional=True, equity=1e6, cash_yield=False, costs=config.REALISTIC_SPY,
            hedge_scope="split", vol_path_marks=True, end=END)   # complete cycles only (no open-cycle marks)
WING0 = {"PW": PW0, "CO": CO0, "EV": EV0}
_G = {}


def _run(name):
    wing, kw, mask = VARIANTS[name]
    uni, uni100, iv, masks = _G["uni"], _G["uni100"], _G["iv"], _G["masks"]
    cfg = config.StrategyConfig(**{**BASE, **WING0[wing], **kw, "trade_mask": masks[mask]})
    res = Backtest(cfg, uni100 if wing == "EV" else uni, iv).run()
    on = [m for m in res.months if m.legs]
    sc = [m.size_scale for m in on]
    return name, res.equity.ffill() - 1e6, dict(cycles_on=len(on), mean_size=float(np.mean(sc)) if sc else np.nan)


if not args.report_only:
    # 1. IV caches (S3 archive) extended with alphaquery, exactly as the monthly run does
    if not CACHE_FILE.exists():
        subprocess.run([sys.executable, str(ROOT / "scripts" / "volvue_from_s3.py")], check=True)
    iv_long = pd.read_parquet(CACHE_FILE); term_long = pd.read_parquet(TERM_FILE)
    iv_long["date"] = pd.to_datetime(iv_long["date"]); term_long["date"] = pd.to_datetime(term_long["date"])
    vv_end = iv_long["date"].max(); print("VolVue archive through", vv_end.date(), flush=True)
    uni = load_universe(); uni100 = load_universe(); uni100.top_liq = 100; uni100._cache = {}
    if not args.no_fetch:
        need = ["SPY", "TLT"] + [t for t in uni100.tradable(third_fridays(uni.spy.index)[-1]) if t not in ("SPY", "TLT")]
        aq = alphaquery.fetch(need); aq = aq[aq["date"] > vv_end]
        if len(aq):
            add_iv = aq[["ticker", "date", "iv_call_30", "iv_put_30", "iv_mean_30"]].copy(); add_iv["iv_skew_30"] = np.nan
            add_term = aq[["ticker", "date", "iv_call_20", "iv_call_60"]].copy()
            for c in ("iv_call_30_perc", "iv_call_30_rank", "hv_cc_20"): add_term[c] = np.nan
            iv_long = pd.concat([iv_long[iv_long["date"] <= vv_end], add_iv], ignore_index=True).sort_values(["ticker", "date"])
            term_long = pd.concat([term_long[term_long["date"] <= vv_end], add_term], ignore_index=True).sort_values(["ticker", "date"])
            iv_long.to_parquet(CACHE_FILE, index=False); term_long.to_parquet(TERM_FILE, index=False)
            iv_long[iv_long.ticker == "TLT"].to_parquet(CACHE / "volvue_tlt.parquet", index=False)
            print("alphaquery extension:", aq["ticker"].nunique(), "names through", aq["date"].max().date(), flush=True)
    iv = VolVueIV("iv_call_30", long_df=iv_long)
    # 2. gates, as in production: 5-day smoothed basket implied corr and VIX, lagged a day
    sig = build_signals(uni, iv)
    b = sig.bcor.rolling(5).mean(); v = sig.vix.rolling(5).mean(); bp = b.rolling(504, min_periods=250).rank(pct=True)
    HI = (bp > 0.75).shift(1).fillna(False).astype(bool); LO = ((b < 0.30) & (v < 0.20)).shift(1).fillna(False).astype(bool)
    masks = {"HI": HI, "LO": LO, "ALL": None, "NOT_LO": ~LO}
    print("signals through", sig.index[-1].date(), flush=True)
    _G.update(uni=uni, uni100=uni100, iv=iv, masks=masks)
    # 3. every variant, in parallel (fork shares the loaded data)
    legs, info = {}, {}
    old_L = pd.read_csv(LEGS_FILE, index_col=0, parse_dates=True) if LEGS_FILE.exists() else pd.DataFrame()
    todo = [k for k in VARIANTS if k not in old_L.columns]
    print("variants to run:", len(todo), "of", len(VARIANTS), flush=True)
    with ProcessPoolExecutor(max_workers=4, mp_context=mp.get_context("fork")) as ex:
        for name, pnl, inf in ex.map(_run, todo):
            legs[name] = pnl; info[name] = inf; print(f"{name}: cycles on {inf['cycles_on']}, mean size {inf['mean_size']:.2f}, total ${pnl.iloc[-1]:,.0f}", flush=True)
    days = old_L.index if len(old_L) else legs["PW base (notional = vega-neutral)"].index
    L = pd.DataFrame({**{k: old_L[k] for k in old_L.columns if k in VARIANTS},
                      **{k: s.reindex(days).ffill().fillna(0.0) for k, s in legs.items()}})[[k for k in VARIANTS]]
    L.to_csv(LEGS_FILE)
    # the TLT straddle leg of the full book (production settings)
    tiv = iv.field_panel("iv_mean_30")["TLT"].dropna() / 100.0
    if "TLT" in uni.close_adj.columns:
        tlt_px = uni.close_adj["TLT"]
    else:   # TLT is not an S&P member: adjusted closes as defensivebook_data.py caches them
        import yfinance as yf
        if not (CACHE / "live_prices.csv").exists():
            yf.download(["SPY", "TLT", "XLK", "XLF", "XLV", "XLY", "XLP", "XLE", "XLI", "XLB", "XLU"], start="2004-01-01", progress=False,
                        auto_adjust=True)["Close"].ffill().to_csv(CACHE / "live_prices.csv")
        tlt_px = pd.read_csv(CACHE / "live_prices.csv", index_col=0, parse_dates=True)["TLT"]
    stl, _ = tlt_option_leg(tlt_px.reindex(days).ffill(), tiv, R.fedfunds_daily(days), side=-1, hedge="W", vol_path=True)
    L["TLT straddle"] = stl.reindex(days).ffill().fillna(0.0)
    L.to_csv(LEGS_FILE)
    print("legs written through", days[-1].date(), flush=True)
    if args.legs_only:
        sys.exit(0)

# ---------------------------------------------------------------- sleeve and book, compounded per cycle as on the site
L = pd.read_csv(LEGS_FILE, index_col=0, parse_dates=True).loc[:END]; days = L.index
# same average size as entry-IV sizing (0.67), without the timing: is the gain only from trading smaller?
L["PW base x0.67 (same average size)"] = 0.67 * L["PW base (notional = vega-neutral)"]
import yfinance as yf
TICK = ["SPY", "TLT", "XLK", "XLF", "XLV", "XLY", "XLP", "XLE", "XLI", "XLB", "XLU"]
px = yf.download(TICK, start="2004-01-01", progress=False, auto_adjust=True)["Close"].ffill()
spy, tlt, sec = px["SPY"], px["TLT"], px[[t for t in TICK if t.startswith("XL")]]
# the price sleeves come from scripts/defensivebook_data.py itself (its functions, not a copy)
src = (ROOT / "scripts" / "defensivebook_data.py").read_text(); ns = dict(np=np, pd=pd, third_fridays=third_fridays)
for node in ast.parse(src).body:
    if isinstance(node, ast.FunctionDef) and node.name in ("etf_trend_leg", "sector_leg"):
        exec(compile(ast.Module([node], []), "defensivebook_data.py", "exec"), ns)
S3 = ns["sector_leg"](sec.reindex(px.index).ffill(), spy).reindex(days).ffill().fillna(0.0)
TLTl = ns["etf_trend_leg"](tlt).reindex(days).ffill().fillna(0.0)
rf = R.fedfunds_daily(days); cash_acc = (1 + rf / 252.0).cumprod()
ent = [d for d in third_fridays(days) if d >= days[0]] + ([days[-1]] if days[-1] > third_fridays(days)[-1] else [])
spy_d = spy.reindex(days).ffill()


def equity(parts, k=1.0):
    E = 1e6; out = pd.Series(np.nan, index=days); out.iloc[0] = E
    for a, b in zip(ent[:-1], ent[1:]):
        c = cash_acc.loc[a:b]; seg = E * (c / c.iloc[0])
        for w, p in parts:
            q = p.loc[a:b]; seg = seg + k * w * E / 1e6 * (q - q.iloc[0])
        out.loc[a:b] = seg.values; E = float(seg.iloc[-1])
    return out.ffill()


EPIS = [("GFC", "2007-10-09", "2009-03-09"), ("Nov-Dec 2008", "2008-11-04", "2008-12-24"), ("Covid", "2020-02-19", "2020-03-23"),
        ("Tariffs 2025", "2025-02-19", "2025-04-08")]


def describe(e):
    s = metrics.summary(e, spy_d); mr = metrics.monthly_returns(e); yr = metrics.yearly(e)
    row = dict(cagr=s["cagr"] * 100, vol=s["vol"] * 100, sharpe=s["sharpe"], maxdd=s["maxdd"] * 100, calmar=s["calmar"],
               worst_month=s["worst_month"] * 100, worst_12m=s["worst_12m"] * 100, cvar95_m=s["cvar95_m"] * 100, skew_m=s["skew_m"],
               spy_down5_avg=float(mr[metrics.monthly_returns(spy_d).reindex(mr.index) < -0.05].mean() * 100),
               y2008=float(yr.get(2008, np.nan) * 100), y2020=float(yr.get(2020, np.nan) * 100))
    for n, a, b in EPIS:
        q0 = float(e.loc[:a].iloc[-1]); seg = e.loc[a:b]
        row[f"{n} worst"] = (seg.min() / q0 - 1) * 100
    return row


PW, CO, EV = "PW base (notional = vega-neutral)", "CO base", "EV base (short straddles)"
SLEEVES = {k: k for k in L.columns if k.startswith(("PW", "EV"))}
combos = {n: (n if n.startswith("PW") else PW, CO, n if n.startswith("EV") else EV) for n in SLEEVES}
combos["PW 25/10 spreads + EV iron fly 20d"] = ("PW 25/10 put spreads", CO, "EV iron fly 20d wings")
combos["PW entry-IV sizing + EV iron fly 20d"] = ("PW entry-IV sizing", CO, "EV iron fly 20d wings")
combos["PW entry-IV sizing + EV off in corr-lo"] = ("PW entry-IV sizing", CO, "EV off in corr-lo")
combos["PW cut only above 2x median IV + EV off in corr-lo"] = ("PW cut only above 2x median IV (fitted)", CO, "EV off in corr-lo")
rows = {}
for n, (p, c, ev) in combos.items():
    wings = [(3.75, L[p]), (3.75, L[c]), (3.75, L[ev])]
    r = {f"sleeve {k}": v for k, v in describe(equity(wings)).items()}
    w_alone = L[p] if n.startswith("PW") else L[ev]
    a = describe(equity([(3.75, w_alone)])); r.update({f"wing {k}": a[k] for k in ("cagr", "sharpe", "maxdd", "worst_month")})
    book = equity([(1.0, S3), (3.75, L[p] + L[c] + L[ev]), (0.375, TLTl), (0.75, L["TLT straddle"])])
    r.update({f"book {k}": v for k, v in describe(book).items()})
    for h, (a, b) in (("07-16", ("2007", "2016")), ("17-26", ("2017", "2026"))):
        es = equity(wings).loc[a:b]; sh = metrics.summary(es, spy_d)
        r[f"sleeve {h} sharpe"] = sh["sharpe"]; r[f"sleeve {h} cagr"] = sh["cagr"] * 100; r[f"sleeve {h} maxdd"] = sh["maxdd"] * 100
    rows[n] = r
T = pd.DataFrame(rows).T
T.to_csv(RESULTS / "defensive_VOLVUE.csv")
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 50)
cols_s = ["sleeve cagr", "sleeve vol", "sleeve sharpe", "sleeve maxdd", "sleeve worst_month", "sleeve worst_12m", "sleeve cvar95_m",
          "sleeve spy_down5_avg", "sleeve y2008", "sleeve y2020", "sleeve Nov-Dec 2008 worst", "sleeve Covid worst", "sleeve Tariffs 2025 worst"]
cols_b = ["book cagr", "book vol", "book sharpe", "book maxdd", "book calmar", "book worst_month", "book y2008", "book y2020", "book Covid worst", "book Tariffs 2025 worst"]
cols_h = [f"sleeve {h} {k}" for h in ("07-16", "17-26") for k in ("cagr", "sharpe", "maxdd")]
with open(RESULTS / "defensive.txt", "w") as f:
    f.write(f"Dispersion sleeve at 3.75x (cash on equity) and DefensiveBook k=1, {days[0].date()} .. {days[-1].date()}\n\n")
    f.write(T[cols_s].round(2).to_string() + "\n\n" + T[["wing cagr", "wing sharpe", "wing maxdd", "wing worst_month"]].round(2).to_string() + "\n\n" + T[cols_b].round(2).to_string() + "\n\nSleeve by half (3.75x):\n" + T[cols_h].round(2).to_string() + "\n")
print(open(RESULTS / "defensive.txt").read())
