"""Trade list for the target portfolio: 80% SPY + 20% T-bills + sleeve H 1x + sleeve C 1x (README, "The target portfolio").

Entry, each third Friday (the backtest's cycle), on data through the entry day:
    python scripts/trade_list_hc.py --equity 500000 --xsp 692.40 [--entry 2027-01-15] [--refresh]
Weekly hedge (5th, 10th, 15th trading day after entry), from the ticket the entry run saved:
    python scripts/trade_list_hc.py --hedge results/trade_lists/hc_2027-01-15_500000.csv [--refresh]

The legs come from the backtest engine itself (Backtest._open_month on the entry day, the target's settings, whole
contracts at the account size), so the strikes, gates and sizes are the ones the backtest traded. 1x = 0.9 x the account.
  F    1x  long single-name 25d puts on the 30 most liquid names, unhedged; and the XSP legs of RXM + BXMD (short 25d
           put, long 25d call, short 30d call), those delta-hedged with SPY
  PPUT 1x  long XSP put 5% out of the money, unhedged
  PW   2x  high implied-correlation months: long single-name 25d puts, each delta-hedged with its own stock, and the
           XSP legs of RXM + BXMD hedged with SPY; sized by the 2-year median SPY IV / today's (0.25 .. 1)
  CO   2x  low-correlation calm months: long single-name 30d calls, each hedged with its stock, short XSP 30d call
  EV   2x  months that are not low-correlation: short ATM straddles on the top-100 names whose 30d / 60d IV > 1.08
           (an event in the cycle), the straddles' net delta hedged with SPY
Index legs are computed on SPY and traded as XSP (Mini-SPX: European, cash-settled): strike = moneyness x XSP level,
contracts = SPY units x SPY / (100 x XSP). Pass the XSP level with --xsp (default: the SPY close, an estimate).
Model prices are Black-Scholes at the engine's IV (index legs at ATM IV, no skew): a sanity check, not a limit price.
Pick the listed strike nearest the model strike and work orders at the live mid. Edit a ticket's `contracts` column if
your fills differ: the hedge run uses it.
Writes results/trade_lists/hc_<entry>_<equity>.csv (the ticket) and .txt (what is printed)."""
import sys, argparse
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np, pandas as pd
from dispersion import config, bs
from dispersion.backtest.engine import Backtest, CBOE_LEGS
from dispersion.data.paths import RESULTS

OUT = RESULTS / "trade_lists"
CORE_SPY, CORE_CASH = 0.80, 0.20
BASE = dict(cycle="third_friday", dividends=True, fixed_notional=True, cash_yield=False, costs=config.REALISTIC_SPY,
            vol_path_marks=True, contract_granularity=True)
# name: (overrides, gate, universe, leverage); as in scripts/run_target_hc.py
SLEEVES = {
    "F": (dict(singles_structure="put", short_wing_delta=None, single_put_delta=25, single_put_iv_mult=1.05,
               single_put_skew_fit=(0.006, 0.17), index_legs=(("RXM", +1, 1.0), ("BXMD", +1, 1.0)), hedge_freq="W",
               hedge_scope="index"), "ALL", "uni", 1.0),
    "PPUT": (dict(singles_scale=0.0, index_legs=(("PPUT", +1, 1.0),), hedge_freq=None), "ALL", "uni", 1.0),
    "PW": (dict(hedge_scope="split", index_legs=(("RXM", +1, 1.0), ("BXMD", +1, 1.0)), singles_structure="put",
                short_wing_delta=None, single_put_iv_mult=1.05, iv_budget=True), "HI", "uni", 2.0),
    "CO": (dict(hedge_scope="split", index_leg="BXMD", singles_structure="vertical", short_wing_delta=None), "LO", "uni", 2.0),
    "EV": (dict(index_notional_scale=0.0, singles_structure="straddle", singles_sign=-1, term_filter="event_only",
                n_names=100, hedge_scope="book"), "NOT_LO", "uni100", 2.0),
}
SCOPE = {"F": "index", "PPUT": "none", "PW": "split", "CO": "split", "EV": "book"}
GATE_TXT = {"ALL": "every cycle", "HI": "high implied correlation (5d basket corr in its top quarter of 2 years)",
            "LO": "low correlation and calm (basket corr < 0.30 and VIX < 20)", "NOT_LO": "every cycle that is not low-correlation"}


def third_friday(y, m):
    d = pd.Timestamp(y, m, 15)
    return d + pd.Timedelta(days=(4 - d.weekday()) % 7)


def default_expiry(entry):
    """The next third Friday at least two weeks after entry (the backtest holds from one third Friday to the next)."""
    for k in range(0, 3):
        y, m = entry.year + (entry.month - 1 + k) // 12, (entry.month - 1 + k) % 12 + 1
        tf = third_friday(y, m)
        if (tf - entry).days >= 14:
            return tf
    raise ValueError("no expiry found")


def refresh_data():
    """Best effort, as the monthly run: prices of the index members (yfinance), IVs extended with alphaquery."""
    from dispersion.data import prices, constituents, alphaquery
    from dispersion.data.volvue import CACHE_FILE, TERM_FILE
    from dispersion.data.paths import CACHE
    tick = sorted(set(constituents.members_on(pd.Timestamp.today())) | {"SPY"})
    print(f"refreshing prices for {len(tick)} names (yfinance) ...", flush=True)
    try:
        got = prices.fetch_prices(tick, start="2004-01-01", force=True)
        print(f"  prices: {len(got)} of {len(tick)} names refreshed")
    except Exception as e:   # noqa: BLE001
        print("  price refresh failed:", repr(e)[:200])
    from dispersion.data.universe import load_universe
    uni100 = load_universe(); uni100.top_liq = 100; uni100._cache = {}
    d = uni100.spy.dropna().index[-1]
    need = ["SPY"] + [t for t in uni100.tradable(d) if t != "SPY"]
    iv_long = pd.read_parquet(CACHE_FILE); term_long = pd.read_parquet(TERM_FILE)
    iv_long["date"] = pd.to_datetime(iv_long["date"]); term_long["date"] = pd.to_datetime(term_long["date"])
    vv_end = iv_long["date"].max()
    try:
        aq = alphaquery.fetch(need); aq = aq[aq["date"] > vv_end]
    except Exception as e:   # noqa: BLE001
        print("  IV refresh failed:", repr(e)[:200]); return
    if len(aq):
        add_iv = aq[["ticker", "date", "iv_call_30", "iv_put_30", "iv_mean_30"]].copy(); add_iv["iv_skew_30"] = np.nan
        add_term = aq[["ticker", "date", "iv_call_20", "iv_call_60"]].copy()
        for c in ("iv_call_30_perc", "iv_call_30_rank", "hv_cc_20"):
            add_term[c] = np.nan
        iv_long = pd.concat([iv_long[iv_long["date"] <= vv_end], add_iv], ignore_index=True).sort_values(["ticker", "date"])
        term_long = pd.concat([term_long[term_long["date"] <= vv_end], add_term], ignore_index=True).sort_values(["ticker", "date"])
        iv_long.to_parquet(CACHE_FILE, index=False); term_long.to_parquet(TERM_FILE, index=False)
        iv_long[iv_long.ticker == "TLT"].to_parquet(CACHE / "volvue_tlt.parquet", index=False)
    print(f"  IVs: {aq['ticker'].nunique() if len(aq) else 0} names extended through {aq['date'].max().date() if len(aq) else vv_end.date()}")


def load_inputs():
    from dispersion.data.universe import load_universe
    from dispersion.data.volvue import VolVueIV, CACHE_FILE
    from dispersion.signals import build_signals
    iv_long = pd.read_parquet(CACHE_FILE); iv_long["date"] = pd.to_datetime(iv_long["date"])
    iv = VolVueIV("iv_call_30", long_df=iv_long)
    uni = load_universe(); uni100 = load_universe(); uni100.top_liq = 100; uni100._cache = {}
    sig = build_signals(uni, iv)
    b = sig.bcor.rolling(5).mean(); v = sig.vix.rolling(5).mean(); bp = b.rolling(504, min_periods=250).rank(pct=True)
    HI = (bp > 0.75).shift(1).fillna(False).astype(bool); LO = ((b < 0.30) & (v < 0.20)).shift(1).fillna(False).astype(bool)
    gates = dict(corr_pct=float(bp.iloc[-1]), corr=float(b.iloc[-1]), vix=float(v.iloc[-1]) * (100 if v.iloc[-1] < 5 else 1))
    return uni, uni100, iv, {"ALL": None, "HI": HI, "LO": LO, "NOT_LO": ~LO}, gates


def leg_rows(rec, sleeve, uni, t0, t1, xsp):
    """One row per option to trade. Engine units are share-equivalents of the adjusted price (+ long); Cboe index legs
    expand into the options the index holds (CBOE_LEGS): option units = -leg units x sign per unit of index."""
    T = (t1 - t0).days / 365.0
    spy_raw = uni.raw_price("SPY", t0)
    rows = []
    for l in rec.legs:
        parts = []
        if l.kind in ("call", "put"):
            if l.units != 0:
                parts.append((l.kind, l.units, l.K, l.iv, ""))
        else:
            for kind, kk, sg_ in CBOE_LEGS[l.ticker]:
                parts.append((kind, -l.units * sg_, Backtest._cboe_strike(kk, l.S0, l.iv, T, 0.0 - l.q), l.iv, l.ticker))
        for kind, units, K, ivl, cb in parts:
            idx = l.is_index
            raw0 = spy_raw if idx else uni.raw_price(l.ticker, t0)
            f = (xsp if idx else raw0) / l.S0          # adjusted-SPY / adjusted-stock terms -> traded terms
            contracts = units * l.S0 / (100.0 * (xsp if idx else raw0))
            px = float(bs.put_price(l.S0, K, T, ivl, 0.0, l.q) if kind == "put" else bs.call_price(l.S0, K, T, ivl, 0.0, l.q)) * f
            dl = float(bs.put_delta(l.S0, K, T, ivl, 0.0, l.q) if kind == "put" else bs.call_delta(l.S0, K, T, ivl, 0.0, l.q))
            rows.append(dict(entry=t0.date(), expiry=t1.date(), sleeve=sleeve, hedge=SCOPE[sleeve], cboe=cb,
                             underlying="XSP" if idx else l.ticker, right="P" if kind == "put" else "C",
                             side="BUY" if units > 0 else "SELL", contracts=int(abs(np.round(contracts))),
                             strike=round(K * f, 0 if idx else 2), strike_model=round(K * f, 2), delta=round(dl, 3),
                             iv=round(ivl, 4), q=round(l.q, 4), beta=l.beta, S0=round(l.S0 * f, 4), spy0=spy_raw, xsp0=xsp,
                             model_price=round(px, 2), premium=round(abs(np.round(contracts)) * 100 * px, 0)))
    return rows


def entry(args):
    uni, uni100, iv, masks, gates = load_inputs()
    days = uni.spy.dropna().index
    want = pd.Timestamp(args.entry) if args.entry else days[-1]
    t0 = days[days <= want][-1]
    if (want - t0).days > 3 and not args.allow_stale:
        sys.exit(f"data end {t0.date()} is more than 3 days before the entry {want.date()}: run with --refresh "
                 "(or --allow-stale for a preview)")
    t1 = pd.Timestamp(args.expiry) if args.expiry else default_expiry(want)
    spy_raw = uni.raw_price("SPY", t0)
    xsp = args.xsp or spy_raw
    E = float(args.equity)
    rows, info = [], {}
    for name, (kw, gate, u, lev) in SLEEVES.items():
        cfg = config.StrategyConfig(**{**BASE, **kw, "equity": E, "leverage": lev, "trade_mask": masks[gate]})
        rec = Backtest(cfg, uni100 if u == "uni100" else uni, iv)._open_month(0, t0, t1, E)
        skipped = [s for s in rec.skipped if not str(s).startswith(("ADD", "STOP"))]
        info[name] = dict(on=bool(rec.legs), gate=gate, scale=rec.size_scale, lev=lev, skipped=skipped)
        rows += leg_rows(rec, name, uni, t0, t1, xsp)
    T = pd.DataFrame(rows)
    spy_sh = int(np.floor(CORE_SPY * E / spy_raw))
    net_prem = float(T["premium"].where(T["side"] == "BUY", -T["premium"]).sum()) if len(T) else 0.0
    core = pd.DataFrame([dict(entry=t0.date(), expiry=t1.date(), sleeve="CORE", hedge="none", underlying="SPY", right="S",
                              side="HOLD", contracts=spy_sh, strike=np.nan, spy0=spy_raw, xsp0=xsp, premium=spy_sh * spy_raw),
                         dict(entry=t0.date(), expiry=t1.date(), sleeve="CORE", hedge="none", underlying="T-BILLS", right="$",
                              side="HOLD", contracts=0, strike=np.nan, spy0=spy_raw, xsp0=xsp, premium=CORE_CASH * E - net_prem)])
    ticket = pd.concat([core, T], ignore_index=True)
    OUT.mkdir(parents=True, exist_ok=True)
    stem = OUT / f"hc_{t0.date()}_{int(E)}"
    ticket.to_csv(stem.with_suffix(".csv"), index=False)

    L = [f"Target portfolio (80% SPY + 20% T-bills + H 1x + C 1x): trade list for a ${E:,.0f} account",
         f"entry {t0.date()} (data through {days[-1].date()}), expiry {t1.date()} ({(t1 - t0).days} days)."
         f" SPY {spy_raw:.2f}, XSP {xsp:.2f}{'' if args.xsp else ' (estimate: SPY close; pass --xsp)'}",
         f"gates: basket implied corr {gates['corr']:.3f} (2-year percentile {gates['corr_pct']:.2f}), VIX {gates['vix']:.1f}"
         " (5-day means, as of the latest close; the gates use the day before entry)", ""]
    L.append(f"CORE  hold {spy_sh:,} SPY (${spy_sh * spy_raw:,.0f}, 80%) and ${CORE_CASH * E - net_prem:,.0f} in T-bills "
             f"(20% less the net option debit of ${net_prem:,.0f} at model prices)")
    for name in SLEEVES:
        i = info[name]; sub = T[T["sleeve"] == name] if len(T) else T
        head = f"{name:4s}  {i['lev']:g}x, {GATE_TXT[i['gate']]}: " + ("ON" if i["on"] else "OFF this cycle")
        if name == "PW" and i["on"]:
            head += f", size x{i['scale']:.2f} (2y median SPY IV / IV)"
        L.append("\n" + head)
        if not i["on"]:
            continue
        hedge_txt = {"index": "the XSP legs are delta-hedged with SPY; the stock puts are not hedged", "none": "not hedged",
                     "split": "each stock option is delta-hedged with its own stock, the XSP legs with SPY",
                     "book": "the straddles' net delta is hedged with SPY"}[SCOPE[name]]
        L.append(f"      hedge: {hedge_txt}")
        if i["skipped"]:
            L.append(f"      skipped (one contract > 2x the name's target, or no IV): {', '.join(map(str, i['skipped']))}")
        for _, r in sub.sort_values(["underlying", "right", "strike"]).iterrows():
            if r["contracts"] == 0:
                continue
            tag = f" [{r['cboe']}]" if r["cboe"] else ""
            L.append(f"      {r['side']:4s} {abs(r['contracts']):4d} {r['underlying']:6s} {t1.date()} {r['right']} {r['strike']:>9}"
                     f"   delta {r['delta']:+.2f}  IV {r['iv']:.1%}  model {r['model_price']:7.2f}  ${r['premium']:>9,.0f}{tag}")
        zero = sub[sub["contracts"] == 0]
        if len(zero):
            L.append(f"      rounded to 0 contracts: {', '.join(sorted(set(zero['underlying'] + ' ' + zero['right'])))}")
    n_orders = int((T["contracts"] != 0).sum()) if len(T) else 0
    sp = T[(T.underlying == "XSP") & (T.side == "SELL") & (T.right == "P")]["contracts"].sum() if len(T) else 0
    held = {s: int(T[(T.sleeve == s) & (T.underlying != "XSP") & (T.contracts > 0)]["underlying"].nunique()) for s in SLEEVES} if len(T) else {}
    L += ["", f"{n_orders} option orders. Short XSP puts: {sp} contracts (${sp * 100 * xsp:,.0f} of notional, "
          f"{sp * 100 * xsp / E:.0%} of the account). Stocks with options: "
          + ", ".join(f"{s} {n}" for s, n in held.items() if info[s]["on"] and s != "PPUT") + ".",
          "Hedge (the backtest's rule): none at entry; on the 5th, 10th, 15th ... trading day after entry run",
          f"   python scripts/trade_list_hc.py --hedge {stem.with_suffix('.csv').relative_to(RESULTS.parent)}",
          "and trade SPY and the hedged stocks to the targets it prints. Hold every option to expiry.",
          f"ticket: {stem.with_suffix('.csv').relative_to(RESULTS.parent)}"]
    txt = "\n".join(L)
    stem.with_suffix(".txt").write_text(txt + "\n")
    print(txt)


def hedge_targets(ticket, uni, iv, asof):
    """Target hedge positions on `asof`, as the engine computes them on a hedge day: option deltas at the day's price,
    the remaining tenor and the entry IV moved by the IV panel's ratio since entry (Cboe legs: entry IV, calls x0.9).
    Returns ({stock: shares}, {sleeve: SPY shares})."""
    t0, t1 = pd.Timestamp(ticket["entry"].iloc[0]), pd.Timestamp(ticket["expiry"].iloc[0])
    Trem = max((t1 - asof).days, 0) / 365.0
    spy_now = uni.raw_price("SPY", asof)
    panels = {"P": iv.field_panel("iv_put_30"), "C": iv.field_panel("iv_call_30")}
    stock, spy = {}, {}
    for _, r in ticket[(ticket["sleeve"] != "CORE") & (ticket["hedge"] != "none")].iterrows():
        idx = r["underlying"] == "XSP"
        if idx:   # back to SPY terms: units and strike scaled by XSP / SPY at entry
            S, K = spy_now, r["strike"] / r["xsp0"] * r["spy0"]; units = r["contracts"] * 100 * r["xsp0"] / r["spy0"] * (1 if r["side"] == "BUY" else -1)
        else:
            S, K = uni.raw_price(r["underlying"], asof), r["strike"]; units = r["contracts"] * 100 * (1 if r["side"] == "BUY" else -1)
        if isinstance(r["cboe"], str) and r["cboe"]:
            v = r["iv"] * (0.9 if r["right"] == "C" else 1.0)
        else:
            v = r["iv"]
            pan = panels[r["right"]]; tk = "SPY" if idx else r["underlying"]
            if tk in pan.columns:
                s_ = pan[tk].dropna(); a, b = s_.loc[:t0], s_.loc[:asof]
                if len(a) and len(b) and (asof - b.index[-1]).days <= 7 and float(a.iloc[-1]) > 0:
                    v = max(r["iv"] * float(b.iloc[-1]) / float(a.iloc[-1]), 0.02)
        dl = float(bs.put_delta(S, K, Trem, v, 0.0, r["q"]) if r["right"] == "P" else bs.call_delta(S, K, Trem, v, 0.0, r["q"]))
        dd = units * dl * S   # dollar delta
        if r["hedge"] == "split" and not idx:
            stock[r["underlying"]] = stock.get(r["underlying"], 0.0) - dd / S
        elif r["hedge"] == "book":
            spy[r["sleeve"]] = spy.get(r["sleeve"], 0.0) - dd * r["beta"] / spy_now
        elif idx:   # index scope, and the index legs of split
            spy[r["sleeve"]] = spy.get(r["sleeve"], 0.0) - dd / spy_now
    return stock, spy


def hedge(args):
    uni, _, iv, _, _ = load_inputs()
    tk = pd.read_csv(args.hedge)
    days = uni.spy.dropna().index
    asof = days[days <= pd.Timestamp(args.asof)][-1] if args.asof else days[-1]
    t0, t1 = pd.Timestamp(tk["entry"].iloc[0]), pd.Timestamp(tk["expiry"].iloc[0])
    k = int(((days > t0) & (days <= asof)).sum())
    stock, spy = hedge_targets(tk, uni, iv, asof)
    core = int(tk[(tk.sleeve == "CORE") & (tk.underlying == "SPY")]["contracts"].iloc[0])
    L = [f"Hedge targets on {asof.date()} (trading day {k} of the cycle {t0.date()} -> {t1.date()};"
         f" the backtest hedges on days 5, 10, 15, ...{'' if k > 0 and k % 5 == 0 else ' - today is not one of them'})"]
    if (pd.Timestamp.today().normalize() - asof).days > 3:
        L.append(f"WARNING: prices end {asof.date()}; run with --refresh for today's targets")
    hs = int(np.round(sum(spy.values())))
    L.append(f"SPY: hold {core + hs:,} shares = core {core:,} + hedge {hs:+,}  (" +
             ", ".join(f"{s} {v:+,.0f}" for s, v in spy.items()) + ")")
    for n, v in sorted(stock.items()):
        L.append(f"{n:6s} hold {int(np.round(v)):+,} shares")
    if not stock:
        L.append("no stock hedges this cycle (PW and CO are off)")
    print("\n".join(L))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--equity", type=float, help="account net liquidation value, $")
    ap.add_argument("--entry", help="entry date (default: the latest data date)")
    ap.add_argument("--expiry", help="expiry (default: the next third Friday at least 14 days after entry)")
    ap.add_argument("--xsp", type=float, help="XSP level at entry (default: the SPY close)")
    ap.add_argument("--hedge", help="ticket CSV from an entry run: print the hedge targets")
    ap.add_argument("--asof", help="hedge date (default: the latest data date)")
    ap.add_argument("--refresh", action="store_true", help="refresh prices (yfinance) and IVs (alphaquery) first")
    ap.add_argument("--allow-stale", action="store_true", help="build a ticket on data that ends before the entry date")
    a = ap.parse_args()
    if a.refresh:
        refresh_data()
    if a.hedge:
        hedge(a)
    elif a.equity:
        entry(a)
    else:
        ap.error("give --equity for an entry, or --hedge TICKET")
