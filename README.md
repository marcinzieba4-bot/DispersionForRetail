# Mega-cap Call Dispersion (GS institutional + tastytrade retail)

Systematic options strategy: **long single-name upside convexity, short index
upside convexity**, delta- and notional-matched, hedged weekly. Built from
scratch to the specification in the build prompt: point-in-time universe,
monthly cycle, Black-Scholes flat-IV backtest with explicit retail /
institutional costs, and an execution layer for tastytrade (ES/MES futures
options under SPAN) or a prime broker (naked SPY calls under portfolio margin).

```
dispersion/
  config.py              every parameter of the spec (deltas, sizing, costs, rails)
  bs.py                  Black-Scholes pricing/delta + K = S*exp(-z_d*s + s^2/2) strike rule
  data/constituents.py   point-in-time S&P 500 membership (fja05680/sp500, no survivorship)
  data/prices.py         yfinance daily closes / volume / shares / splits, parquet cache
  data/universe.py       top-100 by market cap -> top-30 by trailing-12m median $ volume
  data/rates.py          FRED FEDFUNDS, VIXCLS, CBOE single-name vol indices
  data/iv.py             IV provider interface, CSV loaders (ORATS/IvyDB), labelled PROXY fallback
  data/volvue.py         VolVue /query client: iv_call_30, iv_put_30, iv_mean_30, iv_skew_30 (cached)
  backtest/engine.py     monthly roll, weekly hedge, costs, leverage, Reg-T / naked / ES variants
  backtest/metrics.py    CAGR, vol, Sharpe, Sortino, maxDD, Calmar, beta, yearly, 2nd-half
  execution/strikes.py   listed-chain strike selection from IV30 (furthest strike for the 1-delta wing)
  execution/sizing.py    0.9*L/N sizing, rotating 15-name half, 2x-contract skip, margin/flatten rails
  execution/orders.py    limit-walk algorithm: mid -> far side in 3-4 steps of 20% half-spread, 15-20 s
  execution/hedge.py     weekly net $-delta at entry IVs -> SPY shares or MES
  execution/broker.py    Broker interface + PaperBroker (synthetic chains/quotes for offline validation)
  execution/tastytrade.py OAuth2, chains, quotes, order & margin dry-run, submit/replace/cancel
  execution/institutional.py naked SPY (or 1-delta Reg-T spread) index ticket, GS cost model
  execution/runner.py    CLI: roll / hedge / status, dry-run first, 60% margin rail
scripts/fetch_data.py    download everything
scripts/run_backtest.py  run the variant grid, write results/summary_<TAG>.csv
scripts/report.py        markdown table vs reference numbers + equity chart
scripts/risk_report.py   VaR/CVaR, skew, drawdown duration, down-beta, crisis windows, yearly table
scripts/run_overlay.py   long SPY + sleeve overlay at 1x/3x/5x
scripts/run_defensive.py defensive variants of the dispersion sleeve's wings (PW / CO / EV)
scripts/run_convex.py    convex (crash-hedge) sleeve candidates, dispersion and correlation trades, sleeves A-I
scripts/run_corr_payoff.py single-name vs index put payoffs per cycle (does dispersion pay when stocks fall together?)
scripts/run_sleeve_mix.py SPY / sleeve / T-bill weights under drawdown caps
scripts/run_overlay_8020.py 80% SPY + 20% T-bills + sleeve H, C or both on margin, risk stats and Reg-T margin estimate
scripts/run_target_hc.py    the target (80/20 + H 1x + C 1x): hindsight check of the weights, whole contracts by account size
scripts/trade_list_hc.py    the target's orders for a cycle (from the engine, whole contracts) and its weekly hedge targets
scripts/reconcile.py     accounting-convention reconciliation (costs, additive vs compounded, daily vs monthly DD)
scripts/run_realistic.py most realistic tastytrade cost model, full risk stats across L and account size
tests/                   16 tests: BS/delta targets, strike picks, sizing, rails, hedge, limit walk, engine accounting
```

## Executive summary: what works, the strategy, its profile

Read this first; everything below it is the research trail (hundreds of
variants, most of which failed) that led here. Details and caveats:
"Critical review of the sector-ETF combo", "Institutional execution",
"Account size, and life without portfolio margin".

**What did not work** (all on VolVue IVs, real Cboe index legs, 2007-2026):
the spec's call dispersion book (no gross edge even at zero cost, once
the index call is priced off real SPX option returns); unconditional
dispersion of any kind; short index calls as income; stops on hedged
option sleeves; vol targeting and drawdown breakers on this book; long
single-name or TLT vol; buying momentum through calls; dip-only trading
at leverage; fitted regime weights (no out-of-sample value).

**What works** is four sleeves whose edges are conditional, combined because
their cycle P&Ls are close to uncorrelated (sector basket vs book -0.06,
vs TLT -0.23, book vs TLT -0.18):

1. **Equity trend sleeve**: the 3 of 9 SPDR sector ETFs with the highest
   12-1 return, equal weight, held only while SPY is above its 200-day
   average, 15% trailing stop, rebalanced every third Friday. The 200-day
   filter is what removes 2008; the sector pick is incidental (top 3, top
   4, with or without each sector's own trend all land within 0.04 Sharpe).
2. **Regime option book** (the dispersion that survived): short SPY 25d
   put + long single-name 25d puts, split delta-hedged weekly, only when
   the 5-day basket implied correlation (solved from the top-30 names' IVs
   vs SPY's) is above its trailing-2-year 75th percentile, lagged a day;
   short SPY 30d call + long single-name 30d calls only when basket
   correlation is below 0.30 and VIX below 20; short straddles on names
   with front-month event IV always. Cash otherwise. The logic: index
   options carry a correlation premium that single-name options do not,
   and it is only worth being on the other side of it when correlation is
   extreme in either direction.
3. **TLT trend sleeve**: long TLT (as /ZB futures or deep calls) while above
   its 200-day average: negatively correlated with the other two, pays in
   2008 and 2020, and the filter keeps 2022 flat.
4. **TLT short straddle**, delta-hedged weekly, only while TLT 30-day IV is
   above its 1-year median: a thin (0.5 vol point) premium that is worth
   2 points of CAGR and 0.1 of Sharpe at the book level.

**Sizing (k=1)**: sector basket 100% of equity, book 3.75x, TLT 38%,
straddle 75% of equity notional; portfolio-margin account, bills as
collateral, usage 37% in a normal month and 79% at the peak. k=0.75 and
k=1.25 scale everything together; Sharpe and Calmar are flat in k.

**Profile** (retail tastytrade costs, realistic fills, vol-path marks, 2007-2026):

| | k=0.75 | k=1 | k=1.25 |
|---|---|---|---|
| CAGR | +14.5% | +18.9% | +23.3% |
| vol | 10.9% | 14.6% | 18.3% |
| Sharpe / Sortino | 1.30 / 1.36 | 1.26 / 1.31 | 1.24 / 1.31 |
| max drawdown, daily / month-end | -19.2% / -11.4% | -25.6% / -15.4% | -32.0% / -19.3% |
| Calmar | 0.76 | 0.74 | 0.73 |
| worst month / worst 3m / worst 12m | -11.2% / -9.8% / -6.1% | -14.7% / -13.1% / -8.3% | -18.2% / -16.3% / -10.4% |
| VaR95 / CVaR95 (monthly) | -4.1% / -6.1% | -5.5% / -8.1% | -6.9% / -10.1% |
| positive months / longest drawdown | 67% / 495 days | 67% / 496 days | 66% / 496 days |
| beta / corr / down-beta to SPY | 0.30 / 0.42 / 0.11 | 0.40 / 0.42 / 0.14 | 0.50 / 0.42 / 0.18 |
| PM usage median / peak | 28% / 60% | 37% / 79% | 47% / 99% |

Yearly at k=1: 2007 +13, 2008 +6, 2009 +24, 2010 +18, 2011 +18, 2012 +12,
2013 +42, 2014 +10, 2015 -3, 2016 +9, 2017 +32, 2018 0, 2019 +19, 2020
+49, 2021 +35, 2022 +5, 2023 +32, 2024 +19, 2025 +12, 2026 +32.

**Behaviour against SPY** (k=1, monthly): up-capture 0.80, down-capture
0.21. In SPY up months +2.7% (79% hit); in SPY down months -0.8%; in
months SPY falls more than 5%, -1.6% (SPY -7.9%); while SPY is more than
10% below its high, +1.4%/month (69% hit); more than 20% below, +1.6%
(68% hit); in SPY's ten worst months, +0.6%. Peak-to-trough episodes:

| SPY drawdown | SPY | book over the same window | worst point in the window |
|---|---|---|---|
| GFC, Oct 2007 - Mar 2009 | -55% | +10% | -3% |
| flash crash, Apr - Jul 2010 | -16% | -17% | -17% |
| 2011, Apr - Oct | -19% | +3% | -18% |
| 2015-16, May - Feb | -13% | -4% | -13% |
| Q4 2018 | -19% | -2% | -12% |
| Covid, Feb 19 - Mar 23 2020 | -34% | -15% | -25% |
| 2022, Jan - Oct | -24% | +4% | -3% |
| 2025 tariffs, Feb - Apr | -19% | -10% | -12% |

The shape: a slow bear (2008, 2022) is the book's best environment,
because the trend filter has taken the equity sleeve out, TLT is on, and
the correlation gate has the put wing earning the post-spike decay. A
fast crash from a calm market (2010, Covid, 2025) is its worst, because
the basket is still in (SPY was above its 200-day at entry) and the book
takes its intra-cycle mark loss before the regime switches. Drawdowns are
short and V-shaped (496 days at the longest, which is the 2015-16 grind),
which is also why vol targeting and breakers hurt it.

**Candidate defensive change** (not yet in production; "Making the dispersion
sleeve more defensive"): size the put wing by 2-year median SPY IV / IV at
entry and switch event selling off in corr-lo months. On the same data that
takes the dispersion sleeve's worst month from -17.9% to -8.3% and the
book's max drawdown from -25.1% to -21.7% at the same CAGR. Leg
weighting (gamma / vega / theta), single-name put spreads and iron flies
did not help.

**As a crash hedge instead** ("A convex defensive sleeve"): the dispersion
wings are not one (correlation to SPX -0.07, -10% in Sep-Nov 2008). Monthly
SPX 5% OTM puts at 1x the sleeve's notional, financed by the wings at 1x,
rise in 84% of SPX's >5% down months, gain 27% in Sep-Nov 2008 and 21% in
Covid, and cost 0.4%/yr. The classic dispersion trade (long single-name
OTM strangles, short the XSP ATM straddle) is no hedge: it lost 10-17% in
the GFC and 5-8% in 2022, and it cost 1.4-2.9%/yr. Put-spread dispersion
(long single-name 25/10 spreads, short the XSP 25/10 spread) is about
crash-neutral, with or without delta hedging: realised correlation does rise
in a sell-off, but the index put finishes in the money more reliably than the
single names do. Delta-hedging only the XSP leg keeps the single-name crash
payoff and carries about zero (+1.4%/yr with the wings), but it makes a
third of the index put's payoff in a fast crash like Sep-Nov 2008. Combined
with SPY ("SPY + sleeve H"), the mix that never lost more than 5% is 15% SPY,
30% H and 55% T-bills: CAGR 3.1%, Calmar 0.63, against SPY's 0.18. Run on margin
on top of 80% SPY + 20% T-bills, H at 1x gives CAGR 9.1%, maxDD -30% and
Calmar 0.30 (80/20 alone: 8.7%, -46%, 0.19), and fits a Reg-T account.
C instead of H gives the same drawdown (-31%) at 7.5% CAGR, but far
better fast-crash cover. Both at 1x give Calmar 0.46 (CAGR 7.5%, maxDD -16%)
on portfolio margin. Under Reg-T the best is H 0.5x + C 1x: Calmar 0.33,
maxDD -23%. **H 1x + C 1x is the chosen target.** Its edge over H alone
comes almost all from 2008 (insurance, about 1.5%/yr in ordinary years).
It behaves like the model only from about a $500k portfolio-margin account.

**Honest expectation** (see the critical review): CAGR 14-16% at Sharpe
0.9-1.1 with a drawdown near 25-30% at k=1, after the survivorship of a
long search, in-sample correlation thresholds, and fills that remain
unverified on the single-name legs.

## Quick start

```bash
pip install -r requirements.txt
python scripts/fetch_data.py          # ~10 min: 976 historical S&P tickers, shares, splits, FRED
python scripts/fetch_volvue.py        # VOLVUE_API_KEY: traded 30d IVs (else the engine uses the PROXY)
python scripts/run_backtest.py        # all variants, 2007-01 .. today
python scripts/report.py VOLVUE       # table + results/equity_VOLVUE.png
python scripts/risk_report.py VOLVUE  # tails, crisis windows, drawdowns -> results/risk_VOLVUE.md
python -m pytest -q
# execution, offline mechanics check (no credentials needed):
python -m dispersion.execution.runner roll  --paper --dry-run --leverage 3 --index-mode ES
python -m dispersion.execution.runner hedge --paper --dry-run
```

## Implied vols: VolVue (traded) is wired in; the proxy stays as a fallback

`data/volvue.py` pulls daily `iv_call_30` / `iv_put_30` / `iv_mean_30` /
`iv_skew_30` for every universe ticker plus SPY from the VolVue query API
(`VOLVUE_API_KEY`), caches them in `data/cache/volvue_iv30.parquet`, and
`get_provider("auto")` selects them whenever the cache exists. Coverage is
99.8% of the top-30 slots every month from 2006 (VolVue also carries the
delisted 2008 names, but yfinance has no prices for them, so they still cannot
be traded). The engine prices with `iv_call_30`, the wing we trade.

```bash
export VOLVUE_API_KEY=...
python scripts/fetch_volvue.py            # ~3 min, 679 tickers, 3.15M rows
python scripts/run_backtest.py --iv volvue
python scripts/report.py VOLVUE && python scripts/risk_report.py VOLVUE
```

Data check (`results/iv_diagnostic_volvue_vs_proxy.csv`): VolVue's
cross-sectional median single/SPY 30d IV ratio is 1.48 over 2007-2026 (spec:
1.59 traded, 1.57 break-even), its SPY level sits 1-3 points under VIX as an
ATM 30-day IV should, and call minus put IV is +0.4 pts for SPY and +0.2 pts
for singles. Without the key the engine falls back to a VIX-anchored PROXY,
labelled as such on every output (`results/*_PROXY.*`).

## Results on VolVue IV (2007-01 .. 2026-10, net of retail costs)

![equity](results/equity_VOLVUE.png)

Two drawdown columns: `maxdd` on daily marked equity (what a margin desk sees),
`maxdd_m` on month-end equity (the convention behind the spec's reference).

| variant                        | cagr   | vol   | sharpe | sortino | maxdd  | calmar | maxdd_m | calmar_m | calmar_2h | beta | worst_m | 2008   | 2022  | reference (spec section 8) |
|:-------------------------------|:-------|:------|-------:|--------:|:-------|-------:|:--------|---------:|----------:|-----:|:--------|:-------|:------|:---------------------------|
| 1x_30-10_naked_W               | +4.0%  | 2.1%  |   1.85 |    2.38 | -5.4%  |   0.73 | -3.4%   |     1.15 |      0.83 | 0.04 | -1.2%   | +6.2%  | +0.8% | Sharpe 1.36, maxDD -2.9%, Calmar 1.07, gross +2.97%/yr, net +2.2..3.1% |
| 1x_30-10_naked_nohedge         | +3.2%  | 2.5%  |   1.30 |    1.23 | -4.3%  |   0.74 | -2.6%   |     1.23 |      0.75 | -0.01| -2.3%   | +6.6%  | +2.3% | hedge adds ~0.5 Sharpe |
| 1x_30-10_naked_D               | +3.7%  | 2.1%  |   1.78 |    2.84 | -3.9%  |   0.95 | -3.2%   |     1.16 |      1.17 | 0.05 | -1.0%   | +3.7%  | -0.9% | daily: no Sharpe gain |
| 1x_longcall_naked_W            | +3.5%  | 2.9%  |   1.17 |    1.76 | -6.0%  |   0.57 | -5.5%   |     0.62 |      1.11 | 0.03 | -2.0%   | +3.4%  | -1.0% | 30-10 vertical is the structure |
| 1x_30-10_regT_1d_W             | +3.7%  | 2.1%  |   1.77 |    2.29 | -5.4%  |   0.69 | -3.5%   |     1.08 |      0.80 | 0.04 | -1.3%   | +6.0%  | +0.6% | ~0.1 Sharpe below naked |
| 1x_30-10_regT_5d_W(rejected)   | +2.5%  | 2.0%  |   1.26 |    1.55 | -5.5%  |   0.46 | -3.9%   |     0.65 |      0.58 | 0.02 | -1.4%   | +4.7%  | -0.2% | rejected: 5-delta wing |
| 1x_30-10_gs_W                  | +4.8%  | 2.1%  |   2.25 |    2.88 | -4.7%  |   1.03 | -2.7%   |     1.77 |      1.14 | 0.04 | -1.2%   | +7.5%  | +1.7% | institutional costs |
| 5x_30-10_naked_W               | +14.8% | 10.1% |   1.42 |    1.81 | -24.9% |   0.60 | -16.4%  |     0.90 |      0.55 | 0.21 | -6.5%   | +26.8% | -2.3% | +17.7%/yr, vol 11.5%, Sharpe 1.54, Sortino 3.4, maxDD -13.6%, Calmar 1.31, beta 0.37, worst -7.0%, 2008 +15% |
| 5x_30-10_ES_SPAN_W             | +15.0% | 10.1% |   1.43 |    1.83 | -24.7% |   0.61 | -16.3%  |     0.92 |      0.55 | 0.21 | -6.4%   | +27.0% | -2.1% | default retail product |
| 5x_30-10_regT_1d_W             | +13.7% | 10.0% |   1.34 |    1.76 | -24.6% |   0.56 | -16.6%  |     0.82 |      0.51 | 0.19 | -6.3%   | +25.3% | -3.0% | Sharpe 1.46-1.55, Calmar 1.19-1.28 |
| 5x_30-10_gs_W                  | +18.1% | 10.1% |   1.70 |    2.16 | -22.5% |   0.80 | -14.1%  |     1.28 |      0.75 | 0.21 | -6.3%   | +32.0% | +1.1% | |
| 5x_30-10_spec_headline_costs_W | +17.8% | 10.1% |   1.67 |    2.21 | -21.9% |   0.82 | -13.5%  |     1.32 |      0.76 | 0.21 | -6.3%   | +33.5% | +1.7% | flat 0.7%/yr per 1x: reproduces the reference |
| 100k_5x_half_ES_W              | +14.7% | 11.9% |   1.21 |    1.68 | -21.1% |   0.70 | -15.2%  |     0.97 |      0.70 | 0.25 | -7.7%   | +13.5% | -5.4% | +19.6%/yr, Sharpe 1.44, Calmar 1.12 |
| 3x_30-10_ES_SPAN_W             | +9.4%  | 6.1%  |   1.50 |    1.88 | -15.5% |   0.60 | -10.0%  |     0.94 |      0.58 | 0.12 | -3.8%   | +16.2% | -0.6% | recommended live start |

Full risk tables (VaR/CVaR, skew/kurtosis, drawdown duration, down-market
beta, crisis windows, calendar years) are in `results/risk_VOLVUE.md`;
drawdown paths in `results/drawdown_VOLVUE.png`.

![drawdown](results/drawdown_VOLVUE.png)

### Most realistic retail scenario

`scripts/run_realistic.py` -> `results/realistic_VOLVUE.md` / `.png`. Costs:
per-leg half-spreads as specified without the 1.3 exit/roll multiplier (hold
to expiry), tastytrade commissions $1/contract capped at $10/leg, $0.15
clearing+exchange per contract uncapped, ES/MES options $3/contract all-in,
1bp hedge turnover. At 5x on ES/MES: +15.9%/yr, vol 10.1%, Sharpe 1.51,
maxDD -23.8% daily / -15.4% month-end, Calmar 0.67 / 1.03, beta 0.21,
worst month -6.4%, 2008 +28%, all-in cost 4.8%/yr of equity.

### The index leg priced from real trades: the edge disappears

The short 30-delta SPX call can be taken from actual settlement prices
instead of a model: Cboe's BXMD index writes exactly that option every 3rd
Friday since 1986 (BXM at-the-money, BXY 2% OTM), and its return minus the
S&P 500 total return is the realised P&L of the leg, skew included.
`index_leg="BXMD"` in the engine does this (cycle on 3rd Fridays so the
dates align; the singles still use VolVue IV, which the live-chain check
showed prices them within 2%). Scripts: `run_real_index_leg.py`,
`results/index_leg_real_vs_model.csv`, `results/real_index_leg_VOLVUE.md`,
`results/reverse_VOLVUE.csv`, `results/put_overlay_VOLVUE.csv`.

Short 30-delta SPX call held to expiry, 2007-2026, per cycle as % of notional:
real (BXMD) **-0.24%** = -2.9%/yr; flat-IV model **+0.04%** = +0.5%/yr;
correlation of the two series 0.93, and the model exceeds the real leg in 19 of
20 calendar years (1.5-8%/yr). The implied premium actually collected is 0.68
of the model's, against 0.84 measured on today's low-skew chain. The reason is
simple: the SPX 30-delta call trades at roughly realised vol (ATM 15.2 - skew
1.7 vs realised 13.5), so there is no premium in it to sell; the flat-IV engine
sells it at ATM vol and books the ATM variance premium that the market does
not pay on that strike.

Realistic costs, dividends on, 3rd-Friday cycle, VolVue singles:

| variant | CAGR | Sharpe | maxDD daily | 2008 | 2022 |
|---|---|---|---|---|---|
| 5x, index leg model flat IV (as specified) | +11.0% | 1.06 | -23.5% | +36% | -6% |
| 5x, index leg BXMD real | -5.6% | -0.38 | -81% | -11% | -31% |
| 3x, index leg BXMD real | -2.7% | -0.31 | -61% | -5% | -19% |
| 1x, index leg BXMD real | +0.1% | 0.06 | -24% | -1% | -6% |
| 1x, BXMD real, institutional costs | +0.3% | 0.12 | -23% | 0% | -5% |
| 5x, BXM ATM real, delta-matched | -8.0% | -0.71 | -87% | -21% | -28% |
| 5x, singles only (long 30-10 verticals, hedged) | -6.0% | -0.39 | -79% | -29% | -2% |
| 5x, reversed (sell verticals, buy BXMD call) | -4.0% | -0.27 | -63% | -6% | +27% |
| 1x, reversed | +0.4% | 0.16 | -13% | 0% | +7% |
| 3x, BXM ATM real + long 10d put at 1.45x IV | -12.2% | -1.04 | -93% | -16% | -31% |
| 3x, BXMD real + long 5d put at 1.73x IV | -16.2% | -1.39 | -97% | -17% | -40% |

Reading: the single-name call vertical is close to fairly priced (long and
short of it both lose roughly the cost load), the index call wing carries no
premium, and buying OTM puts at their real skew (10-delta at 1.45x ATM, 5-delta
at 1.73x, 0.3-0.6% of equity per month at 3x) only adds a known negative-carry
leg. Variance-risk-premium check on VolVue IV: singles +2.3 pts, SPY +2.3 pts
at the money, with the single/SPY ratio at 1.48 against the spec's 1.57
break-even; the "richness" the thesis needs is not in the data.

### Short ATM call + long 30-delta call on SPY, delta-hedged (real prices)

BXM minus BXMD is this spread's realised P&L with the stock exposure
cancelling exactly; the engine adds the weekly hedge (`index_legs`,
`singles_scale=0`). Unhedged, 2007-2026: -0.21% of notional per cycle
(-2.6%/yr, correlation -0.78 with SPX, i.e. a short-delta bet that lost in a
bull market). Hedged weekly, realistic costs, cash yield included: 1x
+1.4%/yr Sharpe 0.62, 3x +1.0%, 5x +0.4% with a -41% drawdown; ex cash the
sleeve is about -0.5%/yr per turn. Hedge turnover is 0.4x equity per month at
1x and 1.9x at 5x, and daily hedging is worse (-0.9% at 5x, 4.2x turnover).
Each leg alone, hedged, is also flat: short ATM (BXM) -1.7%/yr at 5x, short
30-delta (BXMD) -0.8%/yr. The spread is crisis-positive (2022 +21%, Covid
+7% at 5x) and bleeds in melt-ups, but the ATM variance premium the trade is
meant to collect is consumed by gamma cost, hedge error and spreads. Tables:
`results/atm_vs_30d_spread_VOLVUE.csv`, `results/atm_vs_30d_call_spread_real.csv`.

### Attempts to make it work (all on real index prices, realistic costs, 3x)

`results/filters_VOLVUE.csv`, `results/event_filter_diagnostic.csv`,
`scripts/fetch_volvue_term.py` (iv_call_20/60, 52-week percentile).

| change | singles-only hedged | dispersion, BXMD index leg |
|---|---|---|
| none | -2.9%/yr | -2.7%/yr |
| beta-weighted hedge | -3.2% (beta 0.00) | -2.9% |
| exclude earnings-event names (iv30/iv60 > 1.08, ~4 of 30) | -2.2% | -1.9% |
| short the vertical on event names, long the rest | -2.1% | -2.0% |
| long only names with 30d IV percentile <= 50 | -0.3% | +0.9% |
| long only names with percentile <= 30 | -0.7% | |
| short all verticals | -0.9% | |

Cash yield (~1.9%/yr) is inside every figure, so none of these books earns
its own carry. The event premium is real (event names carry +2.8 pts of IV
over subsequent realised vs +1.9 for the rest) but it is 4 names a month and
worth under 1%/yr; IV-percentile conditioning is the strongest signal and is
still below the retail cost load (~1.2%/yr per turn). The beta hedge only
lowers beta. Nothing tested turns the call-side book positive.

### Put spreads on the index, from real Cboe legs (`results/put_spread_VOLVUE.csv`)

Cboe's PUT (short ATM put), PPUT (long 5% OTM put on the index), RXM (short
25-delta put + long 25-delta call), CNDR (20/5 iron condor) and BXMD give the
put wing from actual settlements; the engine combines them per cycle
(`index_legs`, sign +1 = hold the index's position) and adds the weekly
hedge. 2007-2026, realistic costs, cash yield (~1.9%/yr) included:

| index-only structure | 1x CAGR / Sharpe / maxDD / 2008 | 3x CAGR / Sharpe / maxDD |
|---|---|---|
| short ATM put, unhedged (PUT) | +6.6% / 0.72 / -34% / -24% (beta 0.54) | +9.6% / 0.49 / -81% |
| short ATM put, hedged weekly | +3.9% / 0.75 / -15% / -3% | +7.7% / 0.55 / -47% |
| short 25d put, hedged (RXM + BXMD) | +3.5% / 0.90 / -11% / -1% | +6.8% / 0.62 / -30% |
| **25d / 5%-OTM put spread, hedged** (RXM + BXMD + PPUT) | **+0.9% / 0.58 / -7% / +4%** | -0.4% / -0.05 / -24% |
| ATM / 5%-OTM put spread, unhedged | +3.8% / 0.74 / -15% / -7% | +7.2% / 0.53 / -46% |
| 20/5 iron condor (CNDR) | +0.8% / 0.17 / -18% / -4% | -2.2% / 0.00 / -59% |
| model 25d/5d spread at measured skew (1.16x, 1.73x) | -0.3% unhedged, -1.2% hedged | -4.5% / -6.6% |
| short ATM call + long 30d call, hedged (BXM - BXMD) | +1.3% / 0.55 / -12% | +0.6% / 0.12 / -32% |

The premium is in the short put and it is crash risk: the 5%-OTM wing (a
10-15 delta put at one month) costs ~2.6%/yr of notional, i.e. almost all of
the 25-delta put's hedged premium, so the defined-risk spread is flat ex
cash. The ATM/30-delta call-spread row corrects an earlier run of this
README that had the structure reversed; the conclusion (flat) is unchanged.

### Single-name event selling (`results/event_selling_VOLVUE.csv`, `..._scaling_VOLVUE.csv`)

Short ATM straddles (both legs at VolVue's validated ATM IV) on names whose
30-day IV sits >8% above the 60-day (an earnings event inside the cycle),
weekly hedge, per-name notional 0.9L/N, realistic costs (1.5% ATM
half-spread, capped commissions, fees), 3rd-Friday cycle:

| book (100 most liquid S&P names, ~12 event names/month) | CAGR | Sharpe | maxDD | worst month | 2008 | 2020 | 2022 | cost/yr | deployed |
|---|---|---|---|---|---|---|---|---|---|
| 1x | +2.3% | 1.92 | -3.0% | -1.2% | +3.2% | +1.1% | +3.1% | 0.2% | 0.11x |
| 3x | +3.5% | 1.11 | -9.2% | -3.6% | +5.9% | +2.7% | +6.0% | 0.6% | 0.34x |
| 5x | +4.8% | 0.93 | -16.2% | -6.0% | +8.6% | +4.2% | +9.0% | 1.0% | 0.56x |
| 8x | +6.6% | 0.82 | -27.2% | -9.5% | +12.9% | +6.6% | +13.6% | 1.5% | 0.90x |
| 3x, 3% ATM half-spread | +3.0% | 0.96 | -9.8% | | | | | 1.1% | |
| 5x, no cash yield | +2.9% | 0.59 | -20.3% | | | | | | |
| control: non-event names, 3x | +2.2% | 0.24 | -35.8% | -17.3% | -3.2% | -19.0% | -18.0% | | 2.5x |
| sanity: long straddles on event names, 3x | -1.5% | -0.27 | -32.7% | | | | | | |

This is the only positive, crisis-robust edge found in the whole study: ex
cash about 1%/yr per turn of leverage, positive in 19 of 20 years, positive
in 2008, 2020 and 2022, beta ~0, and the control (same structure on
non-event names) is flat with five times the drawdown. It is small and
capacity-limited (12 names, 0.56x of equity deployed at 5x), the event flag
is a term-structure proxy rather than an earnings calendar, and single-name
straddles are undefined-risk shorts that need a margin plan; but it is real
in the data.

### Two-wing dispersion: short index straddle, long single-name straddles (`results/dispersion_straddles_VOLVUE.csv`)

Short SPX ATM straddle from real settlements (BXM + PUT), long ATM straddles
on the 30 names at VolVue's ATM IV (validated within 5-10% on the live
chain), notional-matched, 3rd-Friday cycle, realistic costs, cash yield
(~1.9%/yr) included. Hedging scopes: net book via SPY, both sides separately
(each single with its own stock, index with SPY), one side, none.

| variant | 1x CAGR / Sharpe / maxDD / 2008 / 2020 / 2022 | 3x CAGR / Sharpe / maxDD | hedge turnover/mo (1x) | cost/yr (1x) |
|---|---|---|---|---|
| net book hedge, weekly | +0.3% / 0.08 / -36% / -0.2% / +2.8% / -8.0% | -3.1% / -0.09 / -74% | 0.5x | 1.8% |
| both sides hedged separately, weekly | +1.2% / 0.25 / -31% / +5.9% / +4.3% / -4.7% | -0.1% / 0.08 / -69% | 1.8x | 1.7% |
| both sides, daily | +0.0% / 0.04 / -28% | -3.4% / -0.14 / -68% | 4.3x | 1.8% |
| singles hedged only (own stock) | -1.1% / -0.06 / -48% / -11.9% | -9.4% / -0.17 / -92% | 0.9x | |
| index hedged only (SPY) | +1.1% / 0.16 / -45% / +4.6% | -2.0% / 0.07 / -84% | 0.9x | |
| no hedge | -0.8% / -0.08 / -37% / -12.2% | -6.5% / -0.25 / -83% | 0 | |
| vega-matched index, both sides hedged | +2.1% / 0.32 / -34% / +7.7% | +1.7% / 0.20 / -74% | 2.3x | |
| both sides hedged, event names excluded from the long side | +1.9% / 0.42 / -24% / +9.3% / +1.9% / -3.1% | +2.3% / 0.24 / -58% | 1.5x | 1.4% |
| reversed (short singles, long index), both sides hedged | -2.4% / -0.40 / -48% | -10.7% / -0.58 / -92% | | |
| component: short index straddle only, SPY-hedged | +3.8% / 0.64 / -14% / +1.6% / -2.6% / -8.1% | +7.3% / 0.48 / -41% | 0.9x | 0.2% |
| component: long single straddles only, own-stock hedged | -1.1% / -0.17 / -43% / +6.2% | -6.9% / -0.36 / -85% | 0.9x | 1.5% |

Reading: the book is the sum of its components. The short index straddle
earns the index variance premium (+3.8%/yr hedged at 1x, Sharpe 0.64), the
long single straddles pay the single-name variance premium (-1.1%/yr hedged),
and the two cancel: the implied-correlation premium that classic dispersion
harvests is not measurably positive here after 1.5-1.8%/yr of single-name
ATM spread cost per turn. Hedging both sides separately is the right
mechanics (it turns 2008 from -12% unhedged to +6%, Covid +4%), daily
hedging only adds turnover, vega-matching adds return with proportionally
more vol, and excluding earnings names from the long side is the best
version (Sharpe 0.42 at 1x, 2008 +9%, Covid +2%, 2022 -3%) but still under
its cash yield. The reversed book loses on both wings. This confirms the
earlier finding from the other direction: the single-name wing is fairly
priced against the index wing on this data; the edge is in the index
premium (crash risk) and in single-name event selling, not in the spread
between them. The previous run of this suite had two engine bugs (a stale
reference price in the per-name stock hedge and a zero index notional under
the straddle structure); both are fixed and this table is from the corrected
engine.

### Short index straddle with a stop-and-reverse futures hedge (`results/band_hedge_VOLVUE.csv`)

Straddle P&L from real settlements (BXM + PUT); overlay: long 1 unit of
futures when the close is >= S0(1+a), short 1 unit when <= S0(1-a), unwind
when the close comes back through S0(1+-b) (b=0: the starting point).
Daily closes (intraday crossings are missed), 3rd-Friday cycle, realistic
costs, 1bp on futures turnover, cash yield included.

| 1x | CAGR | Sharpe | maxDD | worst month | 2008 | 2020 | futures turnover/yr |
|---|---|---|---|---|---|---|---|
| unhedged | +1.4% | 0.19 | -33% | -14.4% | -16% | -16% | 0 |
| weekly BS delta hedge | +3.8% | 0.62 | -14% | -9.9% | +1% | +8% | 29x |
| band 1%, unwind at start (as asked) | +0.7% | 0.12 | -32% | -8.8% | +5% | +9% | 41x |
| band 1%, unwind at 0.5% | -0.3% | 0.00 | -40% | -8.7% | +3% | +7% | 41x |
| band 1%, unwind at 1% (symmetric) | -0.0% | 0.03 | -31% | -7.3% | -3% | +9% | 50x |
| band 0.5%, unwind at start | +1.9% | 0.26 | -26% | -9.7% | +4% | +16% | 59x |
| band 2%, unwind at start | -0.2% | 0.02 | -41% | -11.1% | +1% | +7% | 23x |
| band 3%, unwind at start | +1.4% | 0.21 | -36% | -10.8% | +4% | +20% | 17x |
| band 1%, half-size hedge | +1.3% | 0.24 | -23% | -10.2% | -5% | -3% | 22x |

At 3x every band variant is between -6.6% and -0.5%/yr with 70-88%
drawdowns, against +7.1% / -41% for the weekly delta hedge. The band hedge
does protect the tails (2008 and Covid turn positive, worst month shrinks
from -14% to -9%), but each round trip through the band costs about the band
width in whipsaw, and with 15-20 round trips a year that eats the straddle
premium: it is a worse replication of the option than the continuous delta
hedge, which is what the stop-loss-start-gain literature predicts. Smaller
bands approach the delta hedge (0.5% band: Sharpe 0.26) at higher turnover;
larger bands approach unhedged.

### Short index straddle, weekly delta hedge, and short put with a one-sided stop (`results/band_hedge2_VOLVUE.csv`)

Real settlement prices (BXM + PUT for the straddle, PUT for the put-write),
futures overlay on the SPY close path, 3rd-Friday cycle, realistic costs,
1bp on futures turnover, cash yield (~1.9%/yr) included, 2007-2026.

| short ATM straddle | CAGR | Sharpe | maxDD | worst month | 2008 | 2020 | 2022 | turnover/yr |
|---|---|---|---|---|---|---|---|---|
| 1x weekly delta hedge | +3.8% | 0.62 | -14% | -9.9% | +1% | +8% | -8% | 29x |
| 3x weekly delta hedge | +7.1% | 0.46 | -41% | -28% | -3% | +21% | -27% | 126x |
| 5x weekly delta hedge | +8.8% | 0.43 | -63% | -44% | -12% | +29% | -44% | 260x |
| 1x daily delta hedge | +2.5% | 0.52 | -17% | -9.5% | -8% | +15% | -8% | 48x |
| 1x band 1%, checked weekly | +2.6% | 0.31 | -31% | -17% | +10% | +5% | -7% | 30x |

| short ATM put (PUT index) | CAGR | Sharpe | maxDD | worst month | 2008 | 2020 | 2022 | turnover/yr |
|---|---|---|---|---|---|---|---|---|
| 1x unhedged | +6.6% | 0.71 | -34% | -16% | -24% | +2% | -7% | 0 |
| 1x weekly delta hedge | +3.9% | 0.74 | -15% | -9.6% | -3% | +6% | +3% | 19x |
| **1x stop 2% below, unwind back at start (as asked)** | **+3.8%** | **0.61** | **-21%** | **-9.1%** | **+7%** | **+8%** | **+4%** | 14x |
| 1x stop 2%, unwind at -1% | +4.5% | 0.73 | -18% | -6.6% | +5% | +11% | +1% | 17x |
| 1x stop 1%, unwind at start | +2.7% | 0.49 | -16% | -6.6% | +11% | +8% | +4% | 22x |
| 1x stop 3%, unwind at start | +5.1% | 0.72 | -19% | -9.0% | +6% | +19% | -1% | 9x |
| 1x stop 2%, checked weekly | +5.0% | 0.68 | -19% | -9.9% | -1% | +10% | -1% | 10x |
| 3x stop 2%, unwind at start | +6.8% | 0.44 | -60% | -27% | +16% | +24% | +7% | 52x |
| 3x stop 2%, unwind at -1% | +9.1% | 0.56 | -54% | -19% | +9% | +36% | -3% | 77x |

Reading: the one-sided stop works far better on the short put than the
two-sided band did on the straddle, because the whipsaw cost is paid only
on the downside while the premium accrues untouched on the way up. The
2%-stop put-write keeps most of the unhedged carry (3.8% vs 6.6%), cuts the
drawdown from -34% to -21%, and turns 2008, 2020 and 2022 all positive; its
weak spot is a V-shaped sell-off (Q4 2018 -16%, worst year -17%), where the
stop is in for the fall and unwinds at the start point only after the
recovery. Unwinding at -1% instead of the start, or a 3% trigger, are better
on Sharpe (0.72-0.73) at slightly worse 2008. The weekly delta hedge is
still the most efficient (Sharpe 0.74, -15%) but is crisis-neutral rather
than crisis-positive. Daily checks matter: the weekly-checked stop loses the
2008 protection. The short straddle with a weekly delta hedge is the index
variance premium at Sharpe 0.6 and a 2022-shaped tail (-8% at 1x, -44% at
5x); daily hedging only adds gamma cost.

### 50/50 combo: stop-hedged put-write + delta-hedged straddle (`results/combo_put_straddle_VOLVUE.csv`)

Each cycle half the book is a short ATM put with the one-sided 2% stop
(unwind at the start) and half a short ATM straddle with a weekly delta
hedge, both resized from total equity. Sleeve correlation 0.44 per cycle.

| book | CAGR | Sharpe | maxDD | worst month | 2008 | 2018 | 2020 | 2022 |
|---|---|---|---|---|---|---|---|---|
| 1x combo 50/50 | +3.8% | 0.75 | -15% | -6.0% | +4% | -12% | +8% | -2% |
| 1x put-stop alone | +3.8% | 0.61 | -21% | -9.1% | +7% | -17% | +8% | +4% |
| 1x straddle alone | +3.8% | 0.62 | -14% | -9.9% | +1% | -8% | +8% | -8% |
| 1x combo, put stop unwind at -1% | +4.2% | 0.82 | -13% | -6.0% | +3% | -11% | +9% | -4% |
| 1x combo, put stop 3% | +4.5% | 0.79 | -15% | -5.7% | +4% | -9% | +13% | -4% |
| 1x combo 70/30 put/straddle | +3.8% | 0.71 | -17% | -6.6% | +6% | -14% | +8% | 0% |
| 2x combo 50/50 | +5.8% | 0.59 | -31% | -12% | +6% | -25% | +16% | -6% |
| 2x combo, unwind at -1% | +6.5% | 0.66 | -27% | -12% | +4% | -22% | | -9% |
| 3x combo 50/50 | +7.5% | 0.54 | -45% | -18% | +7% | -36% | +24% | -10% |
| 3x combo, unwind at -1% | +8.6% | 0.61 | -40% | -18% | +4% | -33% | | -15% |
| 5x combo 50/50 | +9.9% | 0.50 | -67% | -30% | +6% | -55% | +40% | -19% |

The combination does what a 0.44 correlation promises: at 1x the same
return as either sleeve at a third less volatility (Sharpe 0.62 -> 0.75,
worst month -10% -> -6%), and the put sleeve's 2008 carries the straddle's
2022. Leverage buys return at a steep price in the 2018 tail: the
volmageddon spike (both sleeves short gamma) followed by the Q4 V-shape
(the put stop whipsaws) cost -12% at 1x and -55% at 5x, and that single year
sets every drawdown figure above 1x. The best version is the combo with the
put stop unwound at -1% at 1x-2x: Sharpe 0.82 / 0.66, maxDD -13% / -27%.

### Fixed-notional sizing and the 33/33/33 book with long single-name 30-delta calls (`results/combo3_fixed_VOLVUE.csv`)

`fixed_notional=True`: every cycle trades w x 0.9 x L x E0 regardless of
drawdown (nothing is shrunk after a losing month); equity = E0 + cumulative
P&L + cash yield on E0, so returns are additive and the leverage in % of
live equity rises inside drawdowns. Third sleeve: long 30-delta calls on the
30 names (outright, or the 30-10 vertical), weekly SPY hedge or unhedged.

| book (fixed notional) | 1x CAGR / Sharpe / maxDD / worst month / 2008 | 2x CAGR / Sharpe / maxDD | 3x CAGR / Sharpe / maxDD |
|---|---|---|---|
| 50/50 put-stop 2% + straddle | +3.1% / 0.74 / -14% / -5.5% / +4.6% | +4.3% / 0.56 / -26% | +5.2% / 0.50 / -38% |
| 50/50 put-stop (unwind -1%) + straddle | +3.3% / 0.81 / -12% / -5.5% / +3.7% | +4.6% / 0.64 / -22% | +5.6% / 0.57 / -32% |
| 33/33/33 + long 30d calls, hedged | +2.4% / 0.73 / -13% / -3.7% / +0.7% | +3.0% / 0.49 / -26% | +3.6% / 0.41 / -39% |
| 33/33/33 + long 30d calls, unhedged | +2.9% / 0.78 / -15% / -4.3% / -1.1% | +3.9% / 0.56 / -29% | +4.8% / 0.48 / -43% |
| 33/33/33 + long 30-10 verticals, hedged | +2.4% / 0.78 / -12% / -3.5% / +1.5% | +3.1% / 0.53 / -23% | +3.7% / 0.44 / -34% |
| 40/40/20 + long 30d calls, unhedged | +3.0% / 0.78 / -14% / -4.5% / +1.2% | +4.1% / 0.57 / -28% | +5.0% / 0.50 / -41% |
| 33/33/33, put unwind -1%, calls unhedged | +3.0% / 0.84 / -13% / -3.3% / -1.6% | +4.1% / 0.62 / -26% | +5.0% / 0.53 / -39% |

Sleeve alone, 1x fixed: put-stop +3.2% (Sharpe 0.61), straddle +3.1%
(0.63), long 30d calls hedged +0.5% (0.12), unhedged +2.4% (0.47, beta 0.20,
2008 -12%), 30-10 vertical hedged +0.7% (0.24). Monthly correlations:
straddle vs hedged long calls -0.31 (the real diversifier: long single-name
gamma against short index gamma), put-stop vs unhedged calls +0.42.

Reading: fixed notional costs little (Sharpe 0.74 vs 0.75 in equity mode at
1x) and makes drawdowns additive, i.e. a -14% drawdown is 14% of the starting
equity at every leverage. The long-call sleeve carries no return of its own
but is negatively correlated with the straddle, so the three-sleeve book has
the smallest worst month of anything in this study (-3.3% to -3.7% at 1x) at
a slightly lower CAGR; it also gives up most of the 2008 positivity because
long single-name calls lose 12% in a crash. The 30-10 vertical is the
cheapest way to buy that diversification (Sharpe 0.78, 2008 +1.5%). Above 1x
the 2018 tail still dominates every variant.

### Strike-selective dispersion: sell the index where the curve is rich, buy singles where it is cheap (`results/curve_dispersion_VOLVUE.csv`, `..._sensitivity_VOLVUE.csv`)

Measured on the live chain (`results/live_single_put_skew.csv`): the index
put wing is steep (25-delta put 1.14x ATM IV, 10-delta 1.41x) while the
single-name put wing is nearly flat (1.01x and 1.06x medians) and the
single-name 30-delta call is 1.00x. So the richest point to sell is the
index OTM put and the cheapest points to buy are single-name OTM puts and
calls. Index legs from real settlements (short 25-delta put = RXM + BXMD),
singles at VolVue IV with the measured skew multiplier, both sides hedged
separately (each single with its own stock, index with SPY), fixed
notional, realistic costs, 3rd-Friday cycle, cash yield included.

| book, 1x | CAGR | Sharpe | maxDD | worst month | 2008 | 2018 | 2020 | 2022 |
|---|---|---|---|---|---|---|---|---|
| short idx 25d put + long single 30d calls | +1.7% | 0.31 | -23% | -11.2% | -8% | -2% | +1% | +4% |
| **short idx 25d put + long single 25d puts (put-wing dispersion)** | **+2.9%** | **1.27** | **-7.6%** | **-2.9%** | **+12%** | **+4%** | **+5%** | **+3%** |
| short idx 25d put + long single wings (30d call + 25d put) | +1.4% | 0.34 | -24% | -9.8% | +5% | +4% | +5% | +5% |
| + short ATM index call | +1.3% | 0.32 | -25% | -7.9% | +9% | +3% | +3% | -6% |
| idx 20/5 condor + single wings | -0.8% | -0.10 | -42% | | +10% | +4% | | |
| idx 25d/5% put spread + single wings | -1.7% | -0.28 | -44% | | +9% | +9% | | |
| put-wing dispersion, book SPY hedge instead of split | +1.5% | 0.59 | -13% | | +6% | | | |
| put-wing dispersion, unhedged | +1.8% | 0.34 | -35% | -12% | -14% | | | |
| component: short idx 25d put alone, hedged | +3.1% | 0.99 | -9.9% | -5.7% | -0.5% | -1% | +4% | +3% |
| component: long single 25d puts alone, stock-hedged | +1.4% | 0.45 | -17% | -2.9% | +14% | +8% | +4% | +3% |
| component: long single wings alone, stock-hedged | -0.7% | -0.11 | -38% | -8.5% | +7% | +10% | +7% | +4% |

The put-wing dispersion is the best risk-adjusted book in this study and
the only one positive in every crisis window: the short index put earns the
index skew premium, the long single-name puts cost almost nothing at a flat
single-name skew and pay off on single-name gaps (2008 +14% on their own),
and the two are negatively correlated. Hedging each side with its own
underlying matters (split 1.27 vs book-SPY 0.59 vs unhedged 0.34).

**It is fragile to one input.** The single-name put skew multiplier is a
one-day measurement (1.014x median) on a low-skew day, and the result scales
with it: 1.02x Sharpe 1.27, 1.05x 0.96, 1.10x 0.39, 1.15x negative (the long
single-put sleeve goes from +0.5% to -1.4%/yr between 1.05x and 1.10x).
VolVue's iv_put_30 already sits ~3.6% above the chain ATM put, so each row
is ~1.04x richer than its label; the 1.05x row is the central case if
today's skew is representative, the 1.10x row is the stressed-skew case.
Other sensitivities at 1.05x: 10-delta single puts Sharpe 1.55 (but their
own multiplier would be higher), excluding event names 1.13, 100-name
universe 0.88, daily hedging 0.76 (worse), vega-matched 0.84; 2x Sharpe
0.69 / maxDD -17% / 2008 +20%, 3x 0.61 / -24% / +29%, 5x 0.55 / -33% / +50%.
Before trading this, the one missing input is a single-name put-skew
history (ORATS `dlt25Iv` per name or an IvyDB surface).

### Long SPY + put-wing dispersion, grid over proportions and leverage (`results/spy_pwd_grid_VOLVUE.csv`)

Both sleeves resized monthly to live equity, SPY above 1x financed at
FEDFUNDS, cash on unused equity. The PWD sleeve's return **ex cash** is what
matters here: +0.43%/yr per 1x at the central 1.05x skew (3.1% vol), about
+1.0% at 1.02x, negative at 1.10x. Most of the Sharpe 1.27 quoted above is the
1.9%/yr cash yield on a 2.3%-vol sleeve; the engine's own edge is small.

| book (central skew) | gross | CAGR | Sharpe | maxDD | Calmar | beta | 2008 | 2020 | 2022 |
|---|---|---|---|---|---|---|---|---|---|
| SPY 1x | 1.0 | +11.0% | 0.76 | -55% | 0.20 | 1.00 | -37% | +18% | -18% |
| SPY 0.25x (best Calmar overall) | 0.25 | +4.3% | 1.12 | -15% | 0.29 | 0.25 | -8% | +6% | -3% |
| SPY 0.25x + PWD 1x | 1.1 | +4.7% | 1.01 | -16% | 0.29 | 0.24 | -1% | +11% | -3% |
| SPY 1x + PWD 2x | 2.8 | +11.5% | 0.75 | -51% | 0.23 | 0.99 | -28% | +29% | -17% |
| SPY 1x + PWD 4x (best Calmar near 5x gross) | 4.6 | +11.5% | 0.68 | -56% | 0.20 | 0.98 | -20% | +39% | -17% |
| SPY 1x + PWD 8x (best near 8x gross) | 8.2 | +10.2% | 0.51 | -71% | 0.14 | 0.96 | -4% | +57% | -16% |
| SPY 1x + PWD 10x (best near 10x gross) | 10.0 | +8.9% | 0.44 | -79% | 0.11 | 0.96 | +2% | +65% | -17% |
| best Calmar at optimistic 1.02x skew: SPY 0.25x + PWD 2x | 2.0 | +6.7% | 1.03 | -19% | 0.36 | 0.22 | +9% | +18% | 0% |
| best Calmar at stressed 1.10x skew | | SPY alone wins at every proportion | | | | | | | |

No proportion lifts Calmar above ~0.3 (0.36 at the optimistic skew), and
5-10x gross buys drawdowns of -56% to -86%. Adding PWD to SPY does what a
crash-positive overlay should (SPY 1x's 2008 goes from -37% to -4% with 8
turns of PWD), but the sleeve's non-crisis drawdowns (2014, 2016, 2010 at
-2 to -3% per turn) scale with leverage while its mean does not, and 2022
(-17% for every row) is a bear market in which the index put premium pays
too little to offset the SPY leg. Leverage is the wrong tool for this
sleeve; it is a hedge with slightly positive carry, not a return engine.

### Equal vs market-cap weighted single-name legs (`results/weighting_VOLVUE.csv`)

`weighting="mcap"` (optionally capped per name), `select="mcap"`; index legs
real, both sides hedged separately, fixed notional 1x, realistic costs.

| book | equal | mcap uncapped (max 22%) | mcap cap 10% | sqrt-mcap | top-50 by cap, cap 8% |
|---|---|---|---|---|---|
| spec call book (30-10 verticals vs idx 30d call) | -0.0% / Sharpe -0.00 / maxDD -23% | -0.1% / -0.01 / -27% | -0.2% / -0.07 / -25% | -0.1% / -0.02 / -24% | -0.1% / -0.02 / -22% |
| long 30d calls vs idx 30d call | -0.3% / -0.10 / -28% | -1.2% / -0.23 / -40% | -1.1% / -0.32 / -35% | -0.7% / -0.20 / -32% | |
| long single straddles vs idx straddle | +1.4% / 0.28 / -30% | +3.0% / 0.36 / -26% (2008 +60%) | +1.1% / 0.23 / -31% | +2.0% / 0.35 / -27% | |
| put-wing dispersion (x1.05) | +2.3% / 0.96 / -9.6% | +4.0% / 0.64 / -10.5% (2008 +48%) | +2.7% / 0.92 / -9.7% | +3.0% / 0.84 / -8.4% | +2.5% / 0.93 / -9.1% |
| long single wings vs idx 25d put | +0.6% / 0.15 / -28% | +2.3% / 0.31 / -28% (2008 +45%) | +0.6% / 0.14 / -29% | +1.3% / 0.26 / -26% | |
| long 30d calls only, stock-hedged | -0.4% / -0.07 / -29% | -1.3% / -0.16 / -42% | -1.1% / -0.22 / -36% | -0.8% / -0.13 / -34% | -1.1% / -0.23 / -33% |

Cap weights do not help the call books (more vol, same or lower mean: the
single-name call wing is fair at every weight). On the put-side books they
raise the mean through concentration: uncapped cap weights put 22% of the
book in one name and the 2008 gain (+48% to +60%) is the largest names'
puts (financials); Sharpe falls (0.96 -> 0.64) because that concentration
adds vol in every other year. A 10% cap or square-root weights keep most of
the Sharpe (0.92 / 0.84) with a modestly higher mean. Weighting is a
second-order choice next to the skew input; equal or 10%-capped is the
defensible default.

### Put-wing dispersion decomposed, and at 5x (`results/pwd_decomposition_VOLVUE.csv`)

Structure: SHORT SPX/SPY 25-delta puts (real settlements, RXM + BXMD),
LONG 25-delta puts on the 30 single names (VolVue put IV x 1.05), each side
hedged with its own underlying weekly, fixed notional. Attribution at 1x:

| component, 1x | CAGR | Sharpe | maxDD | 2008 | 2020 | 2022 |
|---|---|---|---|---|---|---|
| sleeve with cash yield (as reported) | +2.3% | 0.96 | -9.6% | +10.4% | +4.2% | +2.6% |
| sleeve, NO cash yield | +0.4% | 0.19 | -10.7% | +8.1% | +4.3% | +0.6% |
| short SPY 25d put leg alone, hedged, no cash | +1.6% | 0.49 | -10.9% | -2.6% (GFC window) | -0.9% | +0.9% |
| long single 25d puts leg alone, hedged, no cash | -1.7% | -0.45 | -37.2% | +10.7% (GFC window) | +4.5% | -0.8% |

So ~1.9 of the 2.3 points of CAGR is money-market yield on the collateral;
the option book itself earns +0.4%/yr on 2.6% vol (Sharpe 0.19). The short
index put is the carry (+1.6%/yr hedged); the long single-name puts cost
-1.7%/yr in normal years and pay +11% in 2008, +4.5% in Covid. The book is a
crash hedge financed by index put premium, with the carry almost exactly
consumed by the hedge.

| 5x | CAGR | vol | Sharpe | maxDD | worst month | cost/yr | 2008 | 2014 | 2020 | 2022 |
|---|---|---|---|---|---|---|---|---|---|---|
| fixed notional, with cash | +4.7% | 9.4% | 0.55 | -33% | -12.7% | 3.6% | +50% | -10% | +14% | +4.5% |
| fixed notional, no cash | +2.3% | 10.6% | 0.29 | -37% | -14.3% | 3.6% | +49% | | +10% | +2% |
| sized to live equity (compounding), with cash | +5.3% | 13.9% | 0.45 | -45% | -17.6% | 6.4% | +50% | -16% | +26% | +7% |

At 5x the sleeve's own Sharpe is 0.29, costs are 3.6%/yr of equity, and the
drawdown (-33% fixed, -45% compounding) comes from the quiet years (2010,
2014, 2016, 2023-25) when the long single-name puts bleed and the index
premium does not cover five turns of it.

### Short SPY 25-delta put vs long single-name puts: delta ladder (`results/pwd_35d_VOLVUE.csv`)

Same book, single-name put delta varied (IV multiplier per delta from the
live chain: 25d 1.05, 35d 1.03, 45d 1.02, ATM 1.00), both sides hedged
separately, fixed notional, cash yield included unless noted.

| single-name put delta | CAGR | Sharpe | maxDD | worst month | single put premium / yr | 2008 | 2020 | 2022 |
|---|---|---|---|---|---|---|---|---|
| 25d (x1.05) | +2.3% | 0.96 | -9.6% | -3.1% | 15% | +10% | +4% | +3% |
| 35d (x1.03) | +1.6% | 0.60 | -14.3% | -4.6% | 23% | +8% | +4% | +2% |
| 35d (x1.05) | +0.9% | 0.35 | -18.3% | -4.8% | 24% | +7% | | |
| 45d (x1.02) | +0.4% | 0.13 | -24.0% | -6.5% | 33% | +5% | | |
| ATM (x1.00) | +0.3% | 0.12 | -25.3% | -7.2% | 38% | +4% | | |
| 35d, no cash yield | -0.5% | -0.14 | -18.4% | -5.0% | | +6% | | |
| long single 35d puts alone, hedged, no cash | -3.2% | -0.62 | -52.8% | -5.2% | 23% | +8% | +5% | -2% |
| 35d, exclude event names | +1.8% | 0.77 | -11.6% | -2.7% | 19% | +9% | +3% | +2% |
| 35d, vega-matched index | +2.2% | 0.63 | -15.7% | -5.4% | | +9% | +2% | +3% |
| 35d, 2x | +1.7% | 0.35 | -25.6% | -8.4% | | +15% | +5% | +3% |
| 35d, 5x | +2.0% | 0.24 | -48.9% | -16.8% | | +37% | +11% | +5% |

Moving the single-name puts toward the money makes the book worse at every
step: the premium paid rises from 15% to 38% of notional per year while the
crash payoff falls (2008 +10% at 25d, +4% at ATM), because the single-name
skew is flat so a nearer strike buys more theta per unit of tail. The index
skew premium is relatively largest against the far wing; the right pairing
is the index 25d put against the single-name 25d (or further) put, not 35d.

### Short SPY 25-delta put vs long single-name 35-delta calls (`results/rr_dispersion_VOLVUE.csv`)

A dispersion-flavoured risk reversal: both legs are long delta, so unhedged it
is a leveraged long-market position; hedged it is short index put vol
against long single-name call vol. Index leg real (RXM + BXMD), singles at
VolVue call IV (30-45d calls ~1.00x ATM on the live chain), fixed notional.

| 1x | CAGR | Sharpe | maxDD | worst month | beta | 2008 | 2020 | 2022 |
|---|---|---|---|---|---|---|---|---|
| long single 30d calls, both sides hedged | +1.7% | 0.31 | -23% | -11.2% | 0.06 | -8% | +1% | +4% |
| **long single 35d calls, both sides hedged** | **+1.8%** | **0.32** | **-24%** | **-12.2%** | 0.06 | -8% | +1% | +4% |
| long single 40d calls | +2.0% | 0.35 | -24% | -12.9% | 0.07 | -7% | +1% | +5% |
| long single ATM calls | +3.0% | 0.49 | -21% | -12.7% | 0.07 | -4% | +2% | +6% |
| 35d, net SPY hedge instead of split | +1.6% | 0.28 | -29% | -12.8% | 0.08 | -10% | 0% | +2% |
| 35d, unhedged | +4.1% | 0.53 | -41% | -16.2% | 0.46 | -30% | -12% | -5% |
| 35d, hedged, no cash yield | +0.8% | 0.16 | -26% | -12.8% | 0.07 | -10% | +1% | +3% |
| long single 35d calls alone, stock-hedged, no cash | -1.2% | -0.21 | -32% | -11.1% | 0.00 | -7% | +2% | +3% |
| 35d, event names excluded | +1.9% | 0.43 | -18% | -8.5% | 0.06 | -3% | -3% | +4% |
| 35d, 2x hedged / unhedged | +2.1% / +5.9% | 0.22 / 0.38 | -49% / -83% | -25% / -36% | 0.13 / 1.09 | -19% / -63% | | |
| 35d, 5x | equity goes to ~zero in 2008 (hedged -61%, unhedged -95% in the GFC window) | | | | | | | |

Reading: this book is crisis-NEGATIVE by construction (the short index put
loses and the single-name calls expire worthless in the same month), so it
is the mirror of the put-wing book: more carry (+0.8%/yr ex cash hedged, +4%
unhedged with beta 0.46), much worse tails (2008 -8% hedged, -30% unhedged
at 1x). Moving the calls toward the money helps slightly (ATM Sharpe 0.49)
because the single-name call wing is fair at every delta while the hedge
captures more realised vol near the money, but the long single-name calls
on their own still bleed -1.2%/yr. Not viable above 1x.

### Put-wing dispersion + long single-name 35-delta calls, 50/50 (`results/pwd_plus_calls_VOLVUE.csv`)

Fixed notional, sleeves additive, cash yield on E0, calls stock-hedged
(or unhedged, which adds beta). Monthly correlation PWD vs hedged calls: 0.01.

| book | 1x CAGR / Sharpe / maxDD / 2008 | 3x | 5x | 10x |
|---|---|---|---|---|
| PWD alone | +2.0% / 0.82 / -10% / +10% | +2.5% / 0.41 / -25% / +27% | +3.0% / 0.34 / -37% / +47% | +4.2% / 0.31 / -55% / +114% |
| long 35d calls alone, hedged | +0.8% / 0.20 / -24% / -5% | -1.4% / 0.06 / -80% / -19% | wiped out | wiped out |
| 50/50, calls hedged | +1.4% / 0.57 / -14% / +2.5% | +0.9% / 0.15 / -39% / +4% | +0.4% / 0.10 / -60% / +5% | wiped out (-99%) |
| 50/50, calls unhedged | +2.4% / 0.79 / -16% / -2% (beta 0.10) | +3.7% / 0.42 / -47% / -10% (beta 0.33) | +4.7% / 0.33 / -77% / -19% (beta 0.65) | wiped out |
| 50/50, calls hedged, event names excluded | +1.5% / 0.72 / -12% / +4% | +1.3% / 0.23 / -33% / +8% | +1.1% / 0.15 / -50% / +12% | +0.4% / 0.15 / -83% / +25% |

The long single-name calls are uncorrelated with the put-wing book but
carry a negative mean ex cash (-1.2%/yr hedged), so every mix dilutes it:
Sharpe 0.82 -> 0.57 at 1x with calls hedged. Leaving the calls unhedged
restores the return through beta (0.10 at 1x, 0.65 at 5x) and gives the
2008 back. Above 3x the call sleeve's own drawdown (-80% at 3x, -100% at 5x
on fixed notional) dominates; at 10x every version is wiped out except the
event-filtered hedged one, which survives at Sharpe 0.15 with an -83%
drawdown. Hedged, the combined book stays crisis-positive at every leverage
(Covid +2% to +78%, 2022 +3% to +34%), but that is the PWD half doing all
the work.

### Index put ratio spread, and a vega tilt on the put-wing book (`results/put_ratio_vega_VOLVUE.csv`)

Ratio spread from real legs: long 1 ATM SPY put (reverse of PUT) + short 2 x
25-delta puts (RXM + BXMD doubled). Vega tilt: index notional at 1.25x the
single-name notional (and 1.5x, and the engine's IV-ratio vega match ~1.5x).

| 1x | CAGR | Sharpe | maxDD | worst month | 2008 | 2018 | 2020 | 2022 |
|---|---|---|---|---|---|---|---|---|
| put-wing, index x1.0 (reference) | +2.3% | 0.96 | -9.6% | -3.1% | +10% | +3% | +4% | +3% |
| put-wing, index x1.25 | +2.6% | 0.95 | -10.3% | -3.9% | +10% | +2% | +4% | +3% |
| put-wing, index x1.5 | +3.0% | 0.91 | -11.0% | -4.8% | +9% | +2% | +4% | +3% |
| put-wing, vega-matched (IV ratio) | +2.8% | 0.84 | -11.5% | -5.2% | +11% | 0% | +3% | +3% |
| put-wing x1.25 at 2x / 5x | +3.6% / +5.8% | 0.73 / 0.60 | -19% / -36% | -7.5% / -16% | +19% / +48% | | +7% / +14% | |
| idx put ratio spread alone, SPY-hedged weekly | +2.5% | 0.70 | -12.4% | -5.6% | +1% | +2% | | |
| idx put ratio spread alone, unhedged | +1.1% | 0.21 | -21.0% | -13.7% | -6% | +4% | | |
| idx short 25d put alone, hedged (reference) | +3.1% | 0.99 | -9.9% | -5.7% | -1% | -1% | | |
| put-wing with ratio-spread index leg, x1.0 | +1.6% | 0.44 | -19.7% | -3.7% | +12% | +7% | +3% | +2% |
| put-wing with ratio-spread index leg, x1.25 | +1.8% | 0.45 | -21.0% | -4.7% | +12% | +7% | | |
| put-wing with ratio-spread index leg, x0.5 (net one short 25d) | +1.1% | 0.37 | -19.0% | -3.3% | +12% | +7% | | |

Vega tilt: more index notional raises the mean roughly in proportion
(+2.3% -> +2.6% -> +3.0%) at a slightly lower Sharpe and a slightly smaller
2008, because the extra index puts are carry with crash risk; 1.25x is a fair
compromise (Sharpe 0.95, 2008 +10%). Ratio spread: the long ATM put costs
more than the second short 25-delta put earns, so the ratio alone is worse
than the plain short 25-delta put (Sharpe 0.70 vs 0.99 hedged) and loses the
crash protection unhedged (-6% in 2008, -17% in Covid); as the index leg of
the put-wing book it halves the Sharpe (0.44) while adding 2 points of 2008.

### Cost ladder: retail vs institutional vs zero costs, ex cash (`results/cost_ladder_VOLVUE.csv`)

`scripts/run_cost_ladder.py`. Question: does any book work once costs drop
to institutional levels? Every candidate book re-run with cash yield off,
fixed starting notional, third-Friday cycle, at four cost levels: `retail`
(REALISTIC_SPY: capped $10/leg commissions, per-leg half-spreads, SPY/ES
hedge), `GS 1.5% flat` (1.5% of premium on every option leg incl. the index,
1 bp hedge, no commissions), `GS 0.75% flat`, and `zero`. 3x shown at the GS
1.5% level only. Note the 1.5% flat model charges *more* than retail on index
legs (SPX/SPY options are tighter than 1.5% of premium), so for index-only
books the honest institutional comparator is the 0.75% row.

| book | costs | L | CAGR ex cash | Sharpe | maxDD | worst m | cost/yr | 2008 | 2022 |
|---|---|---|---|---|---|---|---|---|---|
| spec call book (30-10 verticals vs real idx 30d call) | retail | 1x | -1.3% | -0.44 | -28.8% | -4.8% | 1.29% | -0.8% | -7.3% |
| | GS 1.5% | 1x | -0.5% | -0.16 | -18.5% | -4.2% | 0.58% | +0.2% | -5.8% |
| | GS 0.75% | 1x | -0.2% | -0.05 | -14.7% | -4.0% | 0.29% | +0.7% | -5.1% |
| | zero | 1x | +0.3% | +0.13 | -10.7% | -3.8% | 0 | +1.3% | -4.3% |
| two-wing straddle dispersion | retail | 1x | -0.2% | +0.01 | -31.8% | -6.9% | 1.73% | +5.9% | -6.3% |
| | GS 0.75% | 1x | +0.5% | +0.11 | -30.1% | -6.7% | 1.10% | +6.8% | -5.2% |
| | zero | 1x | +1.6% | +0.34 | -26.5% | -6.2% | 0 | +9.0% | -3.0% |
| put-wing dispersion (x1.05) | retail | 1x | +0.4% | +0.19 | -10.7% | -3.3% | 0.85% | +8.1% | +0.6% |
| | GS 1.5% | 1x | +0.5% | +0.21 | -10.6% | -3.3% | 0.80% | +8.1% | +0.5% |
| | GS 1.5% | 3x | +1.3% | +0.24 | -26.4% | -9.3% | 2.39% | +26.2% | +1.1% |
| | GS 0.75% | 1x | +0.8% | +0.36 | -9.5% | -3.2% | 0.40% | +8.8% | +0.9% |
| | zero | 1x | +1.3% | +0.54 | -8.1% | -3.1% | 0 | +9.7% | +1.4% |
| put-wing dispersion, ex-event (x1.05) | retail | 1x | +0.6% | +0.29 | -8.6% | -2.8% | 0.72% | +8.4% | -0.3% |
| | GS 1.5% | 3x | +1.6% | +0.32 | -22.0% | -8.0% | 2.01% | +27.1% | -1.0% |
| | GS 0.75% | 1x | +0.9% | +0.45 | -7.5% | -2.7% | 0.34% | +8.9% | 0.0% |
| | zero | 1x | +1.3% | +0.64 | -6.3% | -2.6% | 0 | +9.7% | +0.4% |
| event selling (short straddles on event names, 100 names) | retail | 1x | +0.6% | +0.59 | -3.9% | -1.1% | 0.21% | +1.2% | +1.2% |
| | GS 1.5% | 3x | +1.5% | +0.61 | -10.0% | -3.1% | 0.63% | +3.4% | +3.1% |
| | GS 0.75% | 1x | +0.7% | +0.69 | -3.6% | -1.1% | 0.11% | +1.4% | +1.3% |
| | zero | 1x | +0.8% | +0.80 | -3.3% | -1.1% | 0 | +1.6% | +1.4% |
| short idx 25d put, hedged | retail | 1x | +1.6% | +0.49 | -10.9% | -6.3% | 0.19% | -2.7% | +1.0% |
| | GS 1.5% | 3x | +3.4% | +0.42 | -31.1% | -18.1% | 1.50% | -10.3% | +1.4% |
| | zero | 1x | +1.8% | +0.55 | -10.8% | -6.1% | 0 | -2.3% | +1.2% |
| short idx straddle, delta hedged W | retail | 1x | +1.8% | +0.37 | -14.1% | -9.9% | 0.25% | +0.6% | -6.6% |
| | GS 1.5% | 3x | +3.5% | +0.30 | -41.5% | -30.9% | 2.48% | -1.8% | -15.1% |
| | zero | 1x | +2.1% | +0.42 | -13.7% | -9.7% | 0 | +1.1% | -6.1% |

Reading: costs are not what stops these books. The zero-cost row is the
gross edge, and at 1x it is 0.3-2.1%/yr ex cash for every book; the best
zero-cost Sharpes ex cash are event selling (0.80, but only 0.9% vol and
capacity-bound) and ex-event put-wing dispersion (0.64). The spec call book
has no gross edge at all (+0.3%/yr, Sharpe 0.13 with free trading). Going
from retail to GS 0.75% adds about 0.4%/yr to the single-name books (put-wing
Sharpe 0.19 -> 0.36, ex-event 0.29 -> 0.45) and nothing to the index-only
books, whose retail cost is already 0.2-0.25%/yr. Leverage at institutional
costs scales the cost line with the exposure and leaves the Sharpe where it
was, so 3x triples both the return and the drawdown (put-wing ex-event 3x:
+1.6%/yr, -22% maxDD, +27% in 2008).

### Regime-conditioned dispersion: implied correlation decides which wing to trade (`results/regime_*.csv`)

`dispersion/signals.py`, `scripts/run_regime_sleeves.py`, `run_regime.py`, `run_regime_rules.py`,
`run_regime_book.py`. Signals, all as-of daily: Cboe COR1M/COR3M, a basket implied
correlation `bcor` solved from VolVue iv_mean_30 of the top-30 names vs SPY
(correlates 0.92 with COR1M), realized 21/63-day pairwise correlation, VIX,
single-minus-index vol spread, index and single VRP, and trailing-2-year
percentile ranks (`*_p`). Each sleeve (short SPY straddle / 25d put / 30d call
via real Cboe indices; long single straddles / 25d puts / 30-10 verticals /
30d calls, split-hedged; event short straddles) was run once at fixed notional,
retail costs, ex cash, so monthly P&L is additive and any regime rule is a sum
of rows. Quartile tables are in `results/regime_analysis.txt`, rule scores in
`results/regime_rules.txt`.

What the quartiles say (annualized P&L by entry-date quartile of basket implied corr, Q1 low .. Q4 high):

| book | Q1 | Q2 | Q3 | Q4 |
|---|---|---|---|---|
| put-wing dispersion (short idx 25d put, long single 25d puts) | -2.2% | -2.4% | +0.6% | +4.9% [Sharpe 1.08] |
| outright-call dispersion (short idx 30d call, long single 30d calls) | +0.8% | +1.8% | -3.9% | -3.4% |
| two-wing straddle dispersion | +0.4% | +2.2% | -4.7% | +1.4% |
| short idx 25d put alone | +0.3% | -2.3% | +1.4% | +7.4% |
| long single straddles alone | -2.1% | +0.9% | -5.0% | -3.1% |

Long single-name vol loses in every quartile and loses most when correlation
is high, so the textbook two-wing book has no regime. The put wing is the
exception: when implied correlation is in its top quartile the index put is
rich relative to single puts and the spread earns about 5%/yr while deployed.
The call wing works the other way round: in low-correlation, low-VIX months
single calls (delta hedged) earn their realized idiosyncratic moves and the
index call is dead weight either way. "High correlation and low vol" together
is a rare regime (8-16% of months; implied corr and VIX correlate 0.64) and
nothing earns in it. Short index vol pays with high correlation, not low vol.

Regime book (confirmed through the engine with `trade_mask`, fixed notional,
retail costs, third-Friday cycle, VolVue IV, 2007-2026):

- corr-hi (`bcor_p > 0.75`, 61 of 236 months): put-wing dispersion (x1.05 single put IV) plus a 0.5x short SPY straddle, delta hedged weekly.
- corr-lo (`bcor < 0.30` and VIX < 20, 78 months): outright-call dispersion, split hedged.
- always: event selling (short straddles on 100-name event list, book hedge).
- otherwise cash.

| | L | CAGR | vol | Sharpe | maxDD | Calmar | worst m | Sharpe 2nd half | 2008 | 2020 | 2022 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| put-wing in corr-hi only | 1x | +0.8% | 1.3% | 0.59 | -2.9% | 0.26 | -1.2% | 0.73 | +3.3% | +3.6% | +1.4% |
| 0.5x short idx straddle in corr-hi only | 1x | +0.6% | 1.7% | 0.37 | -5.6% | 0.11 | -2.2% | 0.09 | +2.9% | +4.9% | -3.5% |
| outright-call dispersion in corr-lo only | 1x | +0.8% | 1.3% | 0.59 | -2.1% | 0.36 | -0.9% | 0.75 | +3.1% | -0.2% | 0.0% |
| event selling always | 1x | +0.6% | 0.9% | 0.59 | -3.9% | 0.14 | -1.1% | 0.22 | +1.2% | +0.7% | +1.2% |
| put-wing always (reference) | 1x | +0.4% | 2.6% | 0.19 | -10.7% | 0.04 | -3.3% | 0.19 | +8.1% | +4.3% | +0.6% |
| regime book, ex cash | 1x | +2.3% | 2.4% | 0.94 | -4.8% | 0.48 | -2.0% | 0.79 | +10.4% | +7.3% | -0.7% |
| regime book + cash yield | 1x | +3.4% | 2.3% | 1.47 | -3.2% | 1.05 | -1.8% | 1.67 | +11.9% | +6.9% | +0.5% |
| regime book, ex cash | 3x | +5.2% | 5.7% | 0.91 | -9.5% | 0.54 | -5.1% | 0.79 | +30.7% | +14.5% | -1.4% |
| regime book + cash yield | 3x | +5.9% | 5.5% | 1.06 | -9.0% | 0.65 | -4.5% | 1.08 | +31.4% | +13.8% | -0.5% |
| regime book, ex cash | 5x | +7.0% | 8.3% | 0.86 | -15.4% | 0.46 | -8.5% | 0.79 | +50.6% | +18.0% | -1.6% |

Engine check: put-wing in corr-hi at 3x through the engine ends at +494k vs
+477k for 3x the 1x run (commission caps), so leverage rows are scaled 1x P&L.
Caveats: the two thresholds were picked after looking at quartile tables (four
thresholds and two correlation measures were tried, all positive); both halves
of the sample are positive for every component; the corr-hi sleeve trades only
61 months, mostly 2007-2011, 2015, 2018-2020 and 2022; the corr-lo sleeve is
the 2017-2019 and 2023-2026 regime, which is also where the sample ends. As of
2026-10-02 basket implied corr is 0.06 (8th percentile), VIX 16: corr-lo, so
only the call wing and event selling would be on.

### Regime book: full risk stats and the 30% SPY + 70% regime-book blend (`results/regime_risk_VOLVUE.csv`)

`scripts/run_regime_risk.py`. Regime book ex cash = the four components above
summed at fixed notional (1x = 1M notional on 1M equity). Blend = 30% of
starting equity held in SPY (total return) plus 70% of equity as the regime
book's capital; "b&h" lets the SPY weight drift, "rebalanced" resets 30/70 at
every third-Friday cycle. The book's monthly beta to SPY is 0.01.

| | CAGR | vol | Sharpe | Sortino | maxDD | mDD (month-end) | Calmar | worst m | VaR95 m | CVaR95 m | skew | DD days | beta | down-beta | 2008 | Covid | 2022 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| regime book ex cash 1x | +2.3% | 2.4% | 0.94 | 1.23 | -4.8% | -3.6% | 0.48 | -2.0% | -0.6% | -1.2% | +1.4 | 668 | 0.01 | -0.02 | +10.4% | +1.3% | -0.7% |
| regime book ex cash 3x | +5.2% | 5.7% | 0.91 | 1.22 | -9.5% | -7.9% | 0.54 | -5.1% | -1.3% | -2.7% | +1.6 | 668 | 0.01 | -0.05 | +30.7% | +2.5% | -1.4% |
| SPY buy & hold | +10.9% | 15.4% | 0.76 | 0.67 | -55.2% | -50.8% | 0.20 | -16.5% | -7.2% | -9.7% | -0.6 | 1,772 | 1.00 | 1.00 | -36.8% | -23.4% | -18.2% |
| 30% SPY b&h + 70% book 1x | +6.4% | 6.5% | 0.99 | 0.92 | -16.7% | -13.4% | 0.38 | -5.3% | -2.9% | -4.0% | -0.1 | 884 | 0.39 | 0.32 | -3.9% | -10.8% | -10.5% |
| 30% SPY b&h + 70% book 3x | +7.5% | 6.5% | 1.15 | 1.08 | -13.5% | -10.9% | 0.56 | -5.5% | -2.6% | -3.8% | +0.2 | 474 | 0.31 | 0.24 | +10.4% | -7.6% | -8.7% |
| 30/70 rebalanced, book 1x | +5.6% | 5.1% | 1.09 | 0.99 | -14.8% | -12.5% | 0.38 | -4.7% | -2.2% | -3.1% | -0.1 | 798 | 0.30 | 0.27 | -4.9% | -5.2% | -6.2% |
| 30/70 rebalanced, book 3x | +9.6% | 8.1% | 1.18 | 1.16 | -15.3% | -13.6% | 0.63 | -8.9% | -2.9% | -4.5% | +0.6 | 443 | 0.32 | 0.26 | +9.7% | -3.1% | -8.1% |

Yearly, regime book ex cash 1x: 2007 +0.6, 2008 +10.4, 2009 +1.0, 2010 +4.7,
2011 +7.0, 2012 +0.6, 2013 +0.2, 2014 -0.2, 2015 +3.8, 2016 +0.6, 2017 +3.3,
2018 -1.0, 2019 +0.1, 2020 +7.3, 2021 +1.6, 2022 -0.7, 2023 +4.0, 2024 +0.4,
2025 -0.4, 2026 +2.9. The book earns in correlation spikes (2008, 2010-11,
2015, 2020) and in calm low-correlation years with single-name dispersion
(2017, 2023, 2026); it is flat in 2012-14, 2019, 2021, 2024-25 when neither
regime is on, and its drawdown is a long shallow one (668 days), not a crash; monthly skew is
+1.4 and 64% of months are positive. Blending with SPY adds equity beta (0.3-0.4) and
most of the blend's drawdowns are SPY's; the 3x book inside the blend turns
2008 positive because the put wing pays while SPY falls.

### 30% ES + 70% regime book, rebalanced, cash yield on all equity, ES regime-gated (`results/regime_blend_VOLVUE.csv`)

`scripts/run_regime_blend.py`. Every third-Friday cycle: 30% of equity as ES
futures exposure (gated by regime), 70% of equity as the regime book's
capital at L x fixed notional, FEDFUNDS on all equity (futures tie up no
cash; ES carry = SPY total return minus the cash rate), 1 bp on ES turnover.
First, how SPY itself behaves by regime at entry (forward cycle return,
annualized mean / vol / months): corr-hi +28% / 19.5% / 61, corr-lo +8.7% /
10.6% / 76, mid +4.9% / 21.8% / 99. Correlation spikes mark selloffs that
have mostly already happened, so switching ES off in corr-hi removes the
rebounds; corr-lo is the low-vol, steady part of the equity premium.

| | CAGR | vol | Sharpe | Sortino | maxDD | Calmar | worst m | CVaR95 m | beta | 2008 | 2020 | 2022 | Covid |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| cash only | +1.6% | 0.5% | | | 0 | | | | 0 | +1.9% | +0.4% | +1.7% | |
| 30% ES always, no book | +4.7% | 4.5% | 1.05 | 0.97 | -18.3% | 0.26 | -4.5% | -2.7% | 0.29 | -10.3% | +7.7% | -4.3% | -6.2% |
| 70% book 3x, no ES | +7.7% | 6.4% | 1.19 | 1.53 | -12.4% | 0.62 | -6.3% | -2.9% | 0.02 | +26.3% | +22.0% | -1.1% | +3.7% |
| 30% ES always + 70% book 3x | +10.8% | 8.1% | 1.32 | 1.32 | -14.4% | 0.75 | -8.9% | -4.4% | 0.32 | +11.2% | +29.8% | -7.0% | -3.1% |
| 30% ES only in corr-lo + 70% book 3x | +8.1% | 6.7% | 1.21 | 1.50 | -13.1% | 0.62 | -6.3% | -3.2% | 0.07 | +21.9% | +23.3% | -1.1% | +3.2% |
| 30% ES off in corr-hi + 70% book 3x | +8.7% | 7.1% | 1.22 | 1.34 | -17.9% | 0.49 | -6.3% | -3.8% | 0.23 | +13.7% | +17.2% | -7.8% | -6.5% |
| 70% book 5x, no ES | +11.6% | 10.7% | 1.08 | 1.38 | -20.7% | 0.56 | -10.6% | -5.0% | 0.04 | +44.9% | +37.5% | -3.6% | +6.1% |
| 30% ES always + 70% book 5x | +14.8% | 11.8% | 1.24 | 1.36 | -22.5% | 0.66 | -13.1% | -6.2% | 0.34 | +27.6% | +45.5% | -9.3% | -1.0% |
| 30% ES only in corr-lo + 70% book 5x | +12.1% | 10.8% | 1.11 | 1.40 | -20.7% | 0.58 | -10.6% | -5.1% | 0.09 | +40.0% | +38.9% | -3.6% | +5.6% |
| 70% book 10x, no ES | +21.2% | 21.5% | 1.00 | 1.25 | -38.9% | 0.54 | -21.4% | -10.3% | 0.08 | +101% | +79% | -11.4% | +11.9% |
| 30% ES always + 70% book 10x | +24.5% | 22.2% | 1.10 | 1.31 | -40.2% | 0.61 | -23.9% | -11.2% | 0.38 | +77% | +88% | -16.7% | +4.0% |
| 30% ES only in corr-lo + 70% book 10x | +21.7% | 21.6% | 1.02 | 1.26 | -38.9% | 0.56 | -21.4% | -10.4% | 0.13 | +95% | +81% | -11.4% | +11.4% |
| 30% ES off in corr-hi + 70% book 10x | +22.3% | 21.3% | 1.06 | 1.25 | -42.3% | 0.53 | -21.4% | -10.6% | 0.30 | +81% | +72% | -17.3% | +0.7% |

Gating the ES leg does not improve the mix: "ES always" has the best Sharpe
and Calmar at every leverage, "ES only in corr-lo" is the gate that keeps the
crisis years positive (beta 0.1), and "ES off in corr-hi" is worse than both
because it misses the post-spike rebounds. 10x on the 70% is 7x equity in
option notional: the Sharpe stays about 1.0 because fixed-notional P&L scales,
but the max drawdown is 39-42% and the worst month 21-24%, and a short 25d SPY
put book of 7x equity does not fit any retail margin rail (the spec's 60% rail
caps this book near 3x). Yearly at 10x, ES off in corr-hi: 2008 +81, 2011 +66,
2015 +35, 2017 +42, 2020 +72, 2022 -17, 2023 +58, 2025 -1, 2026 +39.

### Realism checks on the regime book, and the ES + book combo grid (`results/regime_combo_*_VOLVUE.csv`)

`dispersion/backtest/margin.py`, `scripts/run_regime_realism.py`, `run_regime_combo.py`.
Three checks on the regime book before leveraging it:

1. **Signal timing (fails as first built).** Lagging the entry signal by one
   trading day cut the 1x book from Sharpe 0.94 to 0.53 and 2008 from +10% to
   -2%. Cause: basket implied correlation is noisy on third Fridays (the
   30-day IV interpolation jumps across the expiring month); on 17 Oct 2008
   the trailing percentile read 0.68 on the entry day and 0.96 the day before,
   so the unlagged book happened to skip the two worst put-wing months. Fix:
   5-day-smoothed `bcor` and VIX, percentile on the smoothed series, lagged
   one day (`results/regime_robust_VOLVUE.csv`: smoothing 5-21 days and lags
   0-2 all give cycle-P&L Sharpe 0.61-0.77; thresholds 0.60-0.85 / 0.25-0.35
   give 0.49-0.77). The honest book is roughly 30% weaker than the first cut
   and has no 2008 alpha.
2. **Intra-month marks.** With the honest signal the corr-hi sleeve is on in
   Oct-Nov 2008; the 0.5x short SPY straddle lost 5% of equity in the
   calendar month to 20 Nov 2008 at daily marks (cycle P&L -3.5%). Marks are
   at entry IV, so a real vol spike would mark worse. The straddle component
   has Sharpe 0.12 on its own and is dropped from the combo book.
3. **Margin.** Per cycle, from the actual legs: Reg-T (naked-short rule,
   straddle rule, 50% on stock hedges) and a TIMS-style portfolio margin
   (worst loss over +/-12% SPY, +/-15% single-name moves at entry IV, per
   underlying, no cross-name offset). Composite book without the straddle,
   per 1x equity: PM mean 4%, p95 8%, max 12%; Reg-T mean 28%, max 89%. So
   the book needs a portfolio-margin account at any size, and 10x on 70% of
   equity (7x) needs 131% of equity at peak under PM x1.5 house factor.

Honest book (5-day smoothed, 1-day lag, no straddle), 1x ex cash: CAGR
+1.3%, vol 2.1%, Sharpe 0.65, maxDD -5.6%, worst month -3.9%, second-half
Sharpe 0.73. Components: put-wing in corr-hi 59 months Sharpe 0.35, outright
call dispersion in corr-lo 80 months Sharpe 0.30, event selling Sharpe 0.59.

Combo grid: ES exposure 30/45/60% of equity (60% = 2x on a 30% sleeve), ES
always or only in corr-lo, book at L x on 70% of equity, rebalanced each
cycle, FEDFUNDS on all equity, 1 bp ES turnover; feasibility = PM peak x1.5
house + 6% ES initial margin <= 60% of equity.

| | book L | CAGR | vol | Sharpe | maxDD | Calmar | worst m | beta | 2008 | 2020 | 2022 | PM peak | Reg-T peak | fits 60% PM |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0% ES always | 2x | +3.8% | 3.3% | 1.12 | -8.1% | 0.46 | -5.6% | 0.01 | +3% | +6% | +4% | 26% | 125% | yes |
| 0% ES always | 3x | +4.8% | 5.0% | 0.97 | -12.0% | 0.40 | -8.4% | 0.01 | +3% | +10% | +6% | 39% | 187% | yes |
| 30% ES always | 0x | +4.7% | 4.5% | 1.05 | -18.3% | 0.26 | -4.5% | 0.29 | -10% | +8% | -4% | 2% | 2% | yes |
| 30% ES always | 2x | +6.9% | 5.7% | 1.20 | -19.3% | 0.36 | -7.2% | 0.30 | -10% | +14% | -2% | 28% | 127% | yes |
| 30% ES always | 3x | +8.0% | 6.8% | 1.16 | -20.3% | 0.39 | -9.8% | 0.31 | -9% | +17% | -0% | 41% | 189% | yes |
| 30% ES always | 4x | +9.0% | 8.1% | 1.11 | -22.0% | 0.41 | -12.4% | 0.31 | -9% | +20% | +1% | 54% | 252% | yes |
| 30% ES always | 5x | +10.1% | 9.5% | 1.06 | -24.2% | 0.42 | -15.0% | 0.32 | -9% | +23% | +2% | 67% | 314% | no |
| 30% ES corr-lo | 3x | +5.5% | 5.6% | 1.00 | -16.7% | 0.33 | -8.4% | 0.09 | +3% | +0% | +6% | 41% | 189% | yes |
| 45% ES always | 3x | +9.4% | 8.6% | 1.11 | -28.1% | 0.34 | -10.7% | 0.46 | -15% | +20% | -4% | 42% | 190% | yes |
| 45% ES always | 4x | +10.5% | 9.7% | 1.10 | -29.0% | 0.36 | -13.2% | 0.46 | -15% | +23% | -2% | 55% | 252% | yes |
| 60% ES always | 3x | +10.8% | 10.5% | 1.04 | -35.6% | 0.30 | -11.6% | 0.61 | -21% | +23% | -7% | 43% | 191% | yes |
| 60% ES always | 5x | +13.0% | 12.5% | 1.05 | -37.1% | 0.35 | -16.5% | 0.61 | -21% | +29% | -4% | 69% | 316% | no |
| 60% ES always | 10x | +18.1% | 19.0% | 0.98 | -44.5% | 0.41 | -28.2% | 0.64 | -21% | +44% | +2% | 134% | 628% | no |
| 30% ES always | 10x | +15.1% | 17.2% | 0.91 | -37.8% | 0.40 | -27.1% | 0.34 | -9% | +39% | +8% | 133% | 626% | no |

Best feasible by Sharpe: 30% ES + book 2x-3x (Sharpe 1.16-1.20). Best
feasible by Calmar with ES: 30% ES + book 4x (CAGR 9.0%, Sharpe 1.11, maxDD
-22%, PM peak 54%). The asked-for 2x SPX + 10x book is 18.1%/yr at Sharpe
0.98 but a 45% max drawdown, a 28% worst month and 134% of equity in
portfolio margin at peak: it cannot be held. Realistic deductions not in the
grid: cash yield needs T-bill collateral (tastytrade sweep pays less; take
0.5-1%/yr off), ES implied financing has run 0.2-0.5% over fed funds, and
entry-IV marks understate drawdowns in vol spikes.

### Option structures instead of ES as the equity leg (`results/regime_putcall_VOLVUE.csv`)

`scripts/run_regime_putcall.py`. The equity leg of the combo replaced by
unhedged option structures priced off real Cboe indices: short ATM SPX put
(PUT), short ATM put + long 30d call (PUT held, BXMD overlay held short),
short 25d put + long 25d call (RXM), and a covered call (BXMD overlay + ES).
Each at w x equity, 70% of equity in the honest regime book (no straddle)
at L x, cash yield on all equity, rebalanced each cycle. Standalone on a
fixed 100% notional, ex cash: ES Sharpe 0.48 (beta 0.80), short ATM put
0.51 (beta 0.43, 2008 -25%), ATM put + 30d call 0.56 (beta 0.55, 2008 -33%),
RXM 0.57 (beta 0.36, 2008 -23%), covered call + ES 0.71 (beta 0.98).

| equity leg | w | book L | CAGR | vol | Sharpe | Sortino | maxDD | Calmar | worst m | beta | 2008 | 2020 | 2022 | PM peak |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ES | 30% | 3x | +8.0% | 6.8% | 1.16 | 1.11 | -20.3% | 0.39 | -9.8% | 0.31 | -9% | +17% | 0% | 41% |
| ES | 30% | 4x | +9.0% | 8.1% | 1.11 | 1.06 | -22.0% | 0.41 | -12.4% | 0.31 | -9% | +20% | +1% | 54% |
| short ATM put | 30% | 3x | +6.4% | 6.0% | 1.09 | 0.98 | -16.4% | 0.39 | -10.8% | 0.17 | -5% | +11% | +3% | 44% |
| short ATM put + long 30d call | 30% | 3x | +7.2% | 6.2% | 1.17 | 1.09 | -17.3% | 0.42 | -9.5% | 0.23 | -7% | +15% | +3% | 44% |
| short ATM put + long 30d call | 30% | 4x | +8.3% | 7.6% | 1.09 | 1.05 | -19.8% | 0.42 | -12.1% | 0.23 | -7% | +18% | +4% | 57% |
| short ATM put + long 30d call | 45% | 3x | +8.4% | 7.3% | 1.15 | 1.02 | -22.3% | 0.38 | -10.1% | 0.33 | -12% | +17% | +1% | 46% |
| short 25d put + long 25d call (RXM) | 30% | 3x | +6.4% | 5.6% | 1.15 | 1.18 | -14.6% | 0.44 | -7.7% | 0.15 | -4% | +10% | +6% | 44% |
| short 25d put + long 25d call (RXM) | 45% | 3x | +7.2% | 6.2% | 1.15 | 1.11 | -17.5% | 0.41 | -7.4% | 0.22 | -8% | +10% | +6% | 46% |
| covered call + ES | 30% | 3x | +7.2% | 6.5% | 1.11 | 1.03 | -18.8% | 0.38 | -11.1% | 0.25 | -8% | +13% | 0% | 45% |

Vol-matched, the option legs and ES are the same trade: ATM put + 30d call
at 45% has the vol of ES at 30% and gives 8.4% / Sharpe 1.15 / -22% vs
8.0% / 1.16 / -20%. The structures give up upside participation for premium,
so they do better in sideways-down years (2022 +3% vs 0%) and worse in
rebounds (2020 +15% vs +17%), with a lower beta but a higher down-beta. RXM
at 30% is the lowest-drawdown line (Calmar 0.44, -14.6%). None of them is
a free improvement: they add short SPX put exposure on top of the put-wing
sleeve, which is already short the index put in corr-hi months, and they
cost option commissions and margin instead of a futures margin deposit.

Asked-for extreme, 60% short ATM put + long 30d call with the book at 10x on
70% of equity (`results/regime_putcall_60_10x.txt`): CAGR +16.6%, vol 18.1%,
Sharpe 0.95, maxDD -41% (month-end -37%), worst month -28%, worst 12 months
-28%, CVaR95 -11% per month, beta 0.48, 2008 -17%, Covid window -13%, PM
peak 140% of equity (p95 97%), gross option notional about 45x equity. Same
leg at 60% with the book at 4x: +10.5%, Sharpe 1.09, maxDD -29%, PM peak 61%.


### Momentum sleeve instead of the equity leg (`results/momentum_combo_VOLVUE.csv`)

`dispersion/momentum.py`, `scripts/run_momentum.py`. Each third Friday buy
the n point-in-time S&P 500 members with the highest 12-1 return (price 21
days ago over price 252 days ago), ADV above $20M, equal weight, hold to the
next third Friday; 5 bp per side on turnover (about 1.9 of 5 names change
per month). Fixed notional per cycle so it blends like the other sleeves.
Coverage caveat: delisted names are missing from the price panel (83% of
members priced in 2007, 100% now), which biases a long-only screen upward.

Standalone, 100% of equity compounded, ex cash, 2007-2026:

| sleeve | CAGR | vol | Sharpe | maxDD | worst m | beta | 2008 | 2020 | 2022 | Covid |
|---|---|---|---|---|---|---|---|---|---|---|
| mom 12-1, top 5 | +14.8% | 31.2% | 0.61 | -75.3% | -27.8% | 1.33 | -70% | +12% | +3% | -21% |
| mom 12-1, top 10 | +12.7% | 26.9% | 0.59 | -68.1% | -25.6% | 1.27 | -55% | +14% | +4% | -26% |
| mom 12-1, top 20 | +9.4% | 23.0% | 0.52 | -64.7% | -22.5% | 1.16 | -50% | +10% | -2% | -25% |
| mom 6-1, top 5 | +15.6% | 32.8% | 0.61 | -75.1% | -26.0% | 1.36 | -53% | +9% | -16% | -23% |
| mom 12-1 top 5, top-100 mcap only | +9.4% | 26.8% | 0.48 | -62.2% | -28.3% | 1.14 | -43% | +1% | +1% | -26% |
| ES (TR - cash) | +9.1% | 15.4% | 0.66 | -56.6% | -16.6% | 1.00 | -38% | +18% | -20% | -23% |

Inside the combo (w x equity in the sleeve, 70% of equity in the honest regime book at L x, cash on all equity):

| equity leg | w | book L | CAGR | vol | Sharpe | maxDD | Calmar | worst m | beta | 2008 | 2020 | 2022 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ES | 30% | 3x | +8.0% | 6.8% | 1.16 | -20.3% | 0.39 | -9.8% | 0.31 | -9% | +17% | 0% |
| ES | 60% | 3x | +10.8% | 10.5% | 1.04 | -35.6% | 0.31 | -11.6% | 0.61 | -21% | +23% | -7% |
| mom top 5 | 30% | 0x | +7.2% | 9.3% | 0.80 | -29.7% | 0.24 | -8.4% | 0.39 | -25% | +7% | +4% |
| mom top 5 | 30% | 3x | +10.4% | 11.0% | 0.97 | -33.7% | 0.31 | -16.1% | 0.40 | -25% | +16% | +8% |
| mom top 5 | 30% | 4x | +11.5% | 11.9% | 0.98 | -35.8% | 0.32 | -18.6% | 0.40 | -25% | +19% | +9% |
| mom top 5 | 60% | 3x | +15.1% | 19.7% | 0.82 | -54.5% | 0.28 | -23.8% | 0.79 | -47% | +20% | +8% |
| mom top 5 | 60% | 4x | +16.2% | 20.3% | 0.85 | -55.3% | 0.29 | -26.1% | 0.80 | -47% | +23% | +10% |
| mom top 10 | 30% | 4x | +10.7% | 10.5% | 1.03 | -30.8% | 0.35 | -16.1% | 0.39 | -16% | +20% | +9% |
| mom top 5, top-100 mcap | 30% | 4x | +9.7% | 10.3% | 0.96 | -27.2% | 0.36 | -12.9% | 0.35 | -11% | +15% | +8% |

Vol-matched, 30% in top-5 momentum has the vol of 60% in ES and the two
blends are the same line (with the book at 3x: 10.4% / Sharpe 0.97 / -34%
vs 10.8% / 1.04 / -36%). The sleeve replaces index beta with a 5-name,
one-theme bet (2024-2026 picks are all memory and optical names) that lost
70% in 2008; its second-half Sharpe (0.78) is the AI-hardware run.

### Stop-losses on the momentum sleeve (`results/momentum_stops_VOLVUE.csv`)

`scripts/run_momentum_stops.py`; `momentum_leg(stop=, trail=, sleeve_stop=, trend=)`.
Stops trigger on the daily close and are executed at the next close (gap
risk included); a stopped name stays in cash until the next third Friday.
`trend` skips the cycle when SPY is below its 200-day average.

Standalone, top-5 12-1 momentum, 100% of equity compounded, ex cash:

| variant | CAGR | vol | Sharpe | maxDD | Calmar | worst m | beta | 2008 | 2020 | Covid |
|---|---|---|---|---|---|---|---|---|---|---|
| no stop | +14.8% | 31.2% | 0.61 | -75.3% | 0.20 | -27.8% | 1.33 | -70% | +12% | -21% |
| name stop -10% | +13.6% | 26.4% | 0.63 | -63.2% | 0.21 | -32.1% | 0.97 | -54% | +41% | +4% |
| name stop -15% | +13.9% | 28.4% | 0.61 | -62.5% | 0.22 | -26.8% | 1.10 | -54% | +40% | +1% |
| name stop -20% | +15.5% | 29.9% | 0.64 | -68.6% | 0.23 | -27.4% | 1.16 | -62% | +39% | -2% |
| trailing -10% | +11.4% | 24.6% | 0.57 | -57.5% | 0.20 | -25.8% | 0.83 | -47% | +33% | +4% |
| trailing -15% | +12.6% | 27.0% | 0.59 | -62.0% | 0.20 | -29.7% | 1.00 | -52% | +30% | +1% |
| sleeve stop -10% | +11.7% | 27.8% | 0.55 | -63.4% | 0.18 | -35.2% | 1.00 | -52% | +37% | +2% |
| sleeve stop -15% | +15.8% | 30.6% | 0.64 | -63.8% | 0.25 | -32.2% | 1.07 | -56% | +45% | +2% |
| trailing -15% + sleeve -10% | +11.8% | 26.3% | 0.57 | -57.4% | 0.21 | -29.8% | 0.92 | -43% | +25% | +2% |
| SPY > 200d trend filter | +12.0% | 24.3% | 0.60 | -48.0% | 0.25 | -26.0% | 0.75 | -24% | -18% | -36% |
| trend filter + trailing -15% | +11.1% | 22.3% | 0.60 | -34.9% | 0.32 | -24.8% | 0.64 | -19% | +8% | -18% |

Inside the combo (w x equity in the sleeve, 70% of equity in the honest regime book at L x, cash on all equity):

| sleeve | w | book L | CAGR | vol | Sharpe | maxDD | Calmar | worst m | beta | 2008 | 2020 | 2022 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ES (reference) | 30% | 3x | +8.0% | 6.8% | 1.16 | -20.3% | 0.39 | -9.8% | 0.31 | -9% | +17% | 0% |
| mom5 no stop | 30% | 3x | +10.4% | 11.0% | 0.97 | -33.7% | 0.31 | -16.1% | 0.40 | -25% | +16% | +8% |
| mom5 name stop -15% | 30% | 3x | +9.9% | 10.2% | 0.98 | -27.9% | 0.36 | -10.9% | 0.34 | -17% | +23% | +6% |
| mom5 trailing -15% | 30% | 3x | +9.5% | 9.8% | 0.98 | -27.5% | 0.34 | -10.9% | 0.31 | -16% | +20% | +6% |
| mom5 sleeve stop -10% | 30% | 3x | +9.3% | 10.0% | 0.95 | -28.5% | 0.33 | -11.8% | 0.32 | -16% | +22% | +4% |
| mom5 trailing -15% + sleeve -10% | 30% | 3x | +9.2% | 9.5% | 0.98 | -25.3% | 0.36 | -9.9% | 0.29 | -12% | +18% | +4% |
| mom5 trend filter | 30% | 3x | +9.1% | 8.8% | 1.05 | -20.9% | 0.44 | -8.4% | 0.24 | -5% | +5% | +3% |
| mom5 trend + trailing -15% | 30% | 3x | +8.8% | 8.4% | 1.06 | -16.0% | 0.55 | -8.4% | 0.20 | -3% | +13% | +5% |
| mom5 trend + trailing -15% | 30% | 4x | +9.8% | 9.4% | 1.05 | -19.2% | 0.51 | -11.1% | 0.21 | -3% | +16% | +6% |
| mom5 trend + trailing -15% | 60% | 3x | +12.3% | 14.3% | 0.90 | -22.1% | 0.56 | -15.4% | 0.40 | -9% | +15% | +4% |

Per-name and sleeve stops cut the sleeve's drawdown from -75% to about
-60% and 2008 from -70% to about -50% without changing the Sharpe (0.55-0.64
across all of them); they cost 1-3 points of CAGR when the stop is tight
and are paid back in 2020 (+40% vs +12%) because stopped names re-enter
on the next rebalance. The 200-day trend filter is the control that
actually changes the shape: it halves 2008 and the drawdown, at the cost of
missing rebounds (2020 -18% alone, Covid window -36%). Trend filter plus a
15% trailing stop is the best risk-controlled version (maxDD -35%, Calmar
0.32 standalone) and, inside the combo at 30% with the book at 3x, gives
the best Calmar of any combo in this project (8.8%/yr, Sharpe 1.06, maxDD
-16%, Calmar 0.55, 2008 -3%). Caveat: twelve stop variants were tried on
one history, so expect the realised benefit to be smaller than the table.

### Trailing stops with re-entry (`results/momentum_reentry_VOLVUE.csv`)

`scripts/run_momentum_reentry.py`; `momentum_leg(trail=, reentry=)`. After a
trailing stop the name can come back within the cycle when it closes above
its exit price (`above_exit`), 5% or 10% above its post-exit low
(`low+0.05`, `low+0.10`), or above the high it had before the stop
(`new_high`). Signal on the close, trade at the next close, repeated round
trips allowed and paid at 5 bp per side.

Standalone, top-5 12-1 momentum, 100% of equity compounded, ex cash:

| variant | CAGR | vol | Sharpe | maxDD | Calmar | worst m | 2008 | 2020 | Covid | stop+re-entry events per cycle |
|---|---|---|---|---|---|---|---|---|---|---|
| no stop | +14.8% | 31.2% | 0.61 | -75.3% | 0.20 | -27.8% | -70% | +12% | -21% | 0 |
| trail 10%, no re-entry | +11.4% | 24.6% | 0.57 | -57.5% | 0.20 | -25.8% | -47% | +33% | +4% | 0 |
| trail 10%, re-enter above exit | +11.2% | 28.3% | 0.53 | -68.8% | 0.16 | -29.8% | -60% | +30% | -1% | 4.2 |
| trail 10%, re-enter low+5% | +10.7% | 28.1% | 0.51 | -73.2% | 0.15 | -32.2% | -66% | +24% | -6% | 3.8 |
| trail 10%, re-enter new high | +10.7% | 25.7% | 0.53 | -61.0% | 0.18 | -25.8% | -51% | +37% | +2% | 2.5 |
| trail 15%, no re-entry | +12.6% | 27.0% | 0.59 | -62.0% | 0.20 | -29.7% | -52% | +30% | +1% | 0 |
| trail 15%, re-enter above exit | +13.5% | 29.0% | 0.59 | -65.9% | 0.20 | -25.1% | -59% | +24% | -5% | 1.8 |
| trail 15%, re-enter low+5% | +11.9% | 29.5% | 0.54 | -71.2% | 0.17 | -33.0% | -63% | +26% | -6% | 1.7 |
| trail 15%, re-enter low+10% | +11.9% | 28.8% | 0.54 | -69.8% | 0.17 | -29.4% | -60% | +26% | -4% | 1.5 |
| trail 15%, re-enter new high | +12.5% | 28.1% | 0.57 | -63.9% | 0.20 | -29.7% | -55% | +33% | +1% | 1.1 |
| trail 20%, no re-entry | +14.2% | 30.0% | 0.60 | -68.6% | 0.21 | -35.4% | -61% | +32% | -2% | 0 |
| trail 20%, re-enter above exit | +14.5% | 30.9% | 0.60 | -70.9% | 0.20 | -30.2% | -64% | +33% | -2% | 0.9 |
| trend + trail 15%, no re-entry | +11.1% | 22.3% | 0.60 | -34.9% | 0.32 | -24.8% | -19% | +8% | -18% | 0 |
| trend + trail 15%, re-enter above exit | +10.7% | 23.3% | 0.57 | -38.6% | 0.28 | -25.1% | -22% | -2% | -22% | 1.5 |
| trend + trail 15%, re-enter new high | +10.6% | 22.7% | 0.57 | -35.4% | 0.30 | -25.6% | -19% | +8% | -18% | 1.0 |

Inside the combo (30% sleeve, 70% of equity in the honest regime book at 3x, cash on all equity):

| sleeve | CAGR | vol | Sharpe | maxDD | Calmar | worst m | beta | 2008 | 2020 |
|---|---|---|---|---|---|---|---|---|---|
| ES (reference) | +8.0% | 6.8% | 1.16 | -20.3% | 0.39 | -9.8% | 0.31 | -9% | +17% |
| mom5 trail 15%, no re-entry | +9.5% | 9.8% | 0.98 | -27.5% | 0.34 | -10.9% | 0.31 | -16% | +20% |
| mom5 trail 15%, re-enter above exit | +9.8% | 10.3% | 0.97 | -29.4% | 0.33 | -12.3% | 0.35 | -19% | +18% |
| mom5 trail 15%, re-enter low+5% | +9.4% | 10.5% | 0.92 | -32.0% | 0.30 | -14.4% | 0.36 | -21% | +19% |
| mom5 trail 15%, re-enter new high | +9.5% | 10.1% | 0.95 | -28.5% | 0.33 | -12.1% | 0.33 | -17% | +20% |
| mom5 trend + trail 15%, no re-entry | +8.8% | 8.4% | 1.06 | -16.0% | 0.55 | -8.4% | 0.20 | -3% | +13% |
| mom5 trend + trail 15%, re-enter above exit | +8.7% | 8.6% | 1.02 | -17.4% | 0.50 | -8.4% | 0.22 | -4% | +10% |
| mom5 trend + trail 15%, re-enter new high | +8.6% | 8.5% | 1.03 | -16.2% | 0.53 | -8.4% | 0.20 | -3% | +13% |

Re-entry does not pay. Every rule gives back most of the drawdown
protection the stop bought (trail 15%: -62% without re-entry, -66% to -71%
with) and lowers the Sharpe by 0 to 0.08, because in a falling market a
name that bounces 5% off its low and is bought back is usually stopped
again (1.5-4 round trips per cycle at 10%), and each round trip pays
spread. Re-entering only on a new high is the least harmful because it
rarely fires, and then it adds nothing. The one thing re-entry buys is a
higher CAGR at the 15% stop (+13.5% vs +12.6% with "above exit"), at a
higher vol, which is the same Sharpe.

### Momentum sleeve as long ATM calls, or ATM / 20-delta call spreads (`results/momentum_options_VOLVUE.csv`)

`dispersion/momentum_options.py`, `scripts/run_momentum_options.py`. Same 5
momentum names each third Friday, but instead of the stock buy 1-month ATM
calls on them (optionally selling a 20-delta call against each), Black-Scholes
at the VolVue 30-day call IV, marks at entry IV, settled at expiry, spec
half-spreads (1.5% ATM, 3% at 20d) and capped commissions. Share count =
what the stock sleeve would hold ("2x" doubles it to roughly delta-match an
ATM call to stock). 4.9 of 5 names have IV on average. Premium paid: ATM
calls 55% of notional per year, call spread 39%; costs 1.0-1.6%/yr.

Standalone, 100% of equity compounded, ex cash:

| sleeve | CAGR | vol | Sharpe | maxDD | Calmar | worst m | beta | 2008 | 2020 | 2022 | Covid |
|---|---|---|---|---|---|---|---|---|---|---|---|
| stock, no stop | +14.8% | 31.2% | 0.61 | -75.3% | 0.20 | -27.8% | 1.33 | -70% | +12% | +3% | -21% |
| stock, trend + trail 15% | +11.1% | 22.3% | 0.60 | -34.9% | 0.32 | -24.8% | 0.64 | -19% | +8% | -3% | -18% |
| ATM calls | +3.2% | 16.6% | 0.27 | -51.9% | 0.06 | -12.1% | 0.50 | -28% | +17% | -11% | +5% |
| ATM calls, 2x (delta-matched) | +3.6% | 33.1% | 0.27 | -78.6% | 0.05 | -23.1% | 1.00 | -51% | +27% | -23% | +8% |
| ATM / 20d call spread | +3.9% | 11.0% | 0.41 | -33.5% | 0.12 | -8.6% | 0.34 | -22% | +10% | -2% | +1% |
| ATM / 20d call spread, 2x | +6.7% | 22.0% | 0.40 | -57.2% | 0.12 | -16.6% | 0.69 | -40% | +16% | -6% | +2% |
| ATM calls, trend filter | +2.2% | 12.5% | 0.24 | -42.3% | 0.05 | -10.4% | 0.27 | -7% | -1% | -4% | -7% |
| ATM / 20d spread, trend filter | +2.4% | 7.9% | 0.34 | -26.9% | 0.09 | -7.2% | 0.18 | -5% | -3% | 0% | -6% |

Inside the combo (w x equity in the sleeve, 70% of equity in the honest regime book at L x, cash on all equity):

| sleeve | w | book L | CAGR | vol | Sharpe | maxDD | Calmar | worst m | beta | 2008 | 2020 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| ES (reference) | 30% | 3x | +8.0% | 6.8% | 1.16 | -20.3% | 0.39 | -9.8% | 0.31 | -9% | +17% |
| stock, trend + trail 15% | 30% | 3x | +8.8% | 8.4% | 1.06 | -16.0% | 0.55 | -8.4% | 0.20 | -3% | +13% |
| ATM calls | 30% | 3x | +6.1% | 7.5% | 0.83 | -21.9% | 0.28 | -10.7% | 0.16 | -6% | +15% |
| ATM calls | 60% | 3x | +7.1% | 11.7% | 0.65 | -37.0% | 0.19 | -13.0% | 0.31 | -15% | +21% |
| ATM / 20d call spread | 30% | 3x | +6.1% | 6.4% | 0.96 | -15.2% | 0.40 | -10.2% | 0.12 | -4% | +13% |
| ATM / 20d call spread | 60% | 3x | +7.3% | 8.9% | 0.85 | -24.0% | 0.31 | -12.0% | 0.22 | -11% | +16% |
| ATM / 20d call spread | 60% | 4x | +8.4% | 10.1% | 0.85 | -25.6% | 0.33 | -14.6% | 0.22 | -11% | +19% |
| ATM / 20d spread, trend filter | 30% | 3x | +5.6% | 5.6% | 1.01 | -12.1% | 0.47 | -8.4% | 0.07 | +1% | +9% |
| ATM / 20d spread, trend filter | 60% | 3x | +6.4% | 7.0% | 0.92 | -14.2% | 0.45 | -8.4% | 0.12 | 0% | +8% |

Buying the momentum names through ATM calls loses most of the sleeve's
return to premium: 55% of notional per year at the 40-50% IVs these names
carry, so the Sharpe falls from 0.61 (stock) to 0.27 and the 2008 drawdown
is not avoided (-28%, since the calls are rebought every month on the way
down). Selling the 20-delta call back recovers part of it (Sharpe 0.41,
maxDD -34%, worst month -8.6%) because the names' upside beyond 20 delta
in a month is worth less than the skew-rich call sold; it is the only
option version that beats the stock sleeve on drawdown per unit of return,
and only at low vol. Inside the combo the call spread at 30% is close to
the ES line on Sharpe (0.96 vs 1.16) with a smaller drawdown (-15% vs -20%)
and beta 0.12; the stock sleeve with trend filter and trailing stop still
dominates on Calmar.

### Momentum stocks + trailing stop + short SPY 20-delta call (`results/momentum_callwrite_VOLVUE.csv`)

`scripts/run_momentum_callwrite.py`. The income overlay is a short 1-month
SPY 20-delta call on the sleeve's notional (x1.0) or half of it (x0.5),
unhedged, rolled each third Friday. No Cboe index writes a 20-delta call,
so it is the model at the skew-adjusted VolVue SPY IV
(`index_skew_coeff=0.39`); the model 30-delta call under the same settings
realises 1/0.70 of the real BXMD overlay, so the 20-delta numbers below are
still a little generous. BXMD (real 30-delta) is shown as the real-price
alternative. Premium collected: 20d about 3.1% of notional per year, 30d
6.3%; the overlay alone loses 1.4%/yr (20d) and 2.7%/yr (BXMD) over
2007-2026 because the index rose 10%/yr and the calls were run over.

Standalone, 100% of equity compounded, ex cash:

| sleeve | CAGR | vol | Sharpe | maxDD | Calmar | worst m | beta | 2008 | 2020 | 2022 |
|---|---|---|---|---|---|---|---|---|---|---|
| mom5 trail 15% | +12.6% | 27.0% | 0.59 | -62.0% | 0.20 | -29.7% | 1.00 | -52% | +30% | -1% |
| + short SPY 20d x1.0 | +11.4% | 26.0% | 0.56 | -59.5% | 0.19 | -29.4% | 0.92 | -49% | +24% | +1% |
| + short SPY 20d x0.5 | +12.0% | 26.5% | 0.57 | -60.7% | 0.20 | -29.5% | 0.96 | -51% | +27% | 0% |
| + short SPY BXMD 30d x1.0 | +10.2% | 25.3% | 0.52 | -58.8% | 0.17 | -28.4% | 0.83 | -49% | +18% | +2% |
| mom5 trend + trail 15% | +11.1% | 22.3% | 0.60 | -34.9% | 0.32 | -24.8% | 0.64 | -19% | +8% | -3% |
| + short SPY 20d x1.0 | +9.7% | 21.9% | 0.55 | -42.6% | 0.23 | -24.6% | 0.55 | -14% | +1% | -2% |
| + short SPY 20d x0.5 | +10.4% | 22.0% | 0.57 | -38.8% | 0.27 | -24.7% | 0.59 | -17% | +4% | -3% |
| + short SPY BXMD 30d x1.0 | +8.4% | 21.4% | 0.50 | -45.6% | 0.18 | -24.4% | 0.45 | -13% | -5% | -2% |

Inside the combo (30% sleeve, 70% of equity in the honest regime book at 3x, cash on all equity):

| sleeve | CAGR | vol | Sharpe | maxDD | Calmar | worst m | beta | 2008 | 2020 |
|---|---|---|---|---|---|---|---|---|---|
| ES (reference) | +8.0% | 6.8% | 1.16 | -20.3% | 0.39 | -9.8% | 0.31 | -9% | +17% |
| mom5 trail 15% | +9.5% | 9.8% | 0.98 | -27.5% | 0.34 | -10.9% | 0.31 | -16% | +20% |
| mom5 trail 15% + short SPY 20d x1.0 | +9.1% | 9.5% | 0.97 | -26.5% | 0.34 | -11.4% | 0.29 | -15% | +18% |
| mom5 trend + trail 15% | +8.8% | 8.4% | 1.06 | -16.0% | 0.55 | -8.4% | 0.20 | -3% | +13% |
| mom5 trend + trail 15% + short SPY 20d x1.0 | +8.3% | 8.3% | 1.02 | -17.3% | 0.48 | -8.9% | 0.18 | -1% | +11% |
| mom5 trend + trail 15% + short SPY 20d x0.5 | +8.5% | 8.3% | 1.04 | -16.7% | 0.51 | -8.6% | 0.19 | -2% | +12% |
| mom5 trend + trail 15% + short SPY BXMD 30d x1.0 | +7.9% | 8.3% | 0.97 | -18.0% | 0.44 | -9.7% | 0.15 | -1% | +9% |

The call does not add income, it subtracts it: a short SPY 20-delta call
has had negative carry over this sample (the same finding as the index leg
of the spec book), so the overlay costs 0.6-1.4 points of CAGR, lowers the
Sharpe by 0.02-0.05 and barely moves the drawdown, because the momentum
names fall with the index in 2008 and 2020 while the call only pays its
small premium. The trend-filtered sleeve is hurt most (maxDD -35% to -43%)
because the trend filter already removes the months the call would have
protected, leaving only the months where the call caps the rebound.

### Regime allocator: shuffling weights across sleeves by regime (`results/regime_alloc*.txt`, `alloc_*_VOLVUE.csv`)

`scripts/run_regime_alloc.py`, `run_regime_alloc2.py`. Atoms, each at 1x
notional per third-Friday cycle, retail costs, ex cash: PW put-wing
dispersion (unconditional), CO outright-call dispersion (unconditional), IP
short SPY 25d put hedged weekly, EV event selling, MOM top-5 momentum with
15% trailing stop (no trend filter), ES. Regime cells at entry (5-day
smoothed, lagged one day): implied-correlation tercile (lo < 0.33, mid,
hi > 0.75 of the trailing-2y rank) x SPY above/below its 200-day average.

Cycle P&L by cell, annualised mean [Sharpe], 1x notional:

| cell | n | PW | CO | IP | EV | MOM | ES |
|---|---|---|---|---|---|---|---|
| lo / up | 92 | -1.3% [-0.60] | +0.6% [+0.34] | +0.9% [+0.30] | -0.3% [-0.27] | +9.1% [+0.32] | +7.4% [+0.63] |
| lo / down | 5 | -3.1% | -0.7% | -13.2% | +3.5% | -38.1% | -68.9% |
| mid / up | 64 | +0.3% [+0.15] | -0.2% [-0.09] | +1.7% [+0.48] | +0.7% [+1.05] | +33.0% [+1.50] | +7.8% [+0.42] |
| mid / down | 16 | +5.1% [+1.12] | +1.0% [+0.23] | +5.2% [+1.05] | +1.4% [+2.05] | +5.9% [+0.22] | +18.4% [+0.84] |
| hi / up | 25 | +1.0% [+0.51] | -3.2% [-1.90] | +2.3% [+0.82] | +0.4% [+0.68] | +11.6% [+0.48] | +21.2% [+1.62] |
| hi / down | 34 | +3.2% [+0.91] | -7.5% [-2.02] | +5.4% [+1.03] | +2.1% [+1.36] | +17.6% [+0.44] | +24.1% [+0.89] |

Three allocators:

1. **Fitted table** (per cell, weight = Sharpe/vol for atoms with cell Sharpe
   > 0.3, scaled to 10% cell vol, cap 1.5x): full-sample 1x gives CAGR
   11.6%, Sharpe 1.36, maxDD -14.5%, and 48.9%/yr at 5x. It is overfit:
   fitted on 2007-16 and applied to 2017-26 the Sharpe is 0.58 (in-sample
   1.38); fitted on 2017-26 and applied to 2007-16 it is 0.53 (in-sample
   1.50), and the two halves pick different atoms in the same cells.
2. **Walk-forward** (weights for each year fitted only on earlier data,
   2012-2026): 1x CAGR 6.3%, Sharpe 1.04, maxDD -18%; 3x 14.9% / 0.88 /
   -54%; 5x 19.2% / 0.79 / -89%, PM peak 178%. Over the same 2012-2026
   window the static 30% ES + regime book 3x gives 8.9% / 1.38 / -12%.
   Learned regime weights add nothing out of sample.
3. **Hand-set table** (six cells, weights fixed by hand, low parameter count):

| cell | PW | CO | IP | EV | MOM | ES | gross |
|---|---|---|---|---|---|---|---|
| hi / up | 1.0 | 0 | 0.5 | 1.5 | 0 | 0.3 | 3.3 |
| hi / down | 1.0 | 0 | 0.5 | 1.5 | 0 | 0 | 3.0 |
| mid / up | 0 | 0 | 0.5 | 1.5 | 0.3 | 0.3 | 2.6 |
| mid / down | 0.5 | 0 | 0.5 | 1.5 | 0 | 0 | 2.5 |
| lo / up | 0 | 1.0 | 0 | 1.0 | 0.3 | 0.3 | 2.6 |
| lo / down | 0 | 0 | 0 | 1.0 | 0 | 0 | 1.0 |

| | CAGR | vol | Sharpe | Sortino | maxDD | Calmar | worst m | CVaR95 | beta | 2008 | 2020 | 2022 | Covid | PM peak |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| hand table 1x | +10.3% | 9.3% | 1.12 | 1.13 | -19.4% | 0.53 | -9.4% | -5.3% | 0.33 | +5% | +6% | +4% | -16% | 27% |
| hand table 2x | +18.4% | 18.7% | 1.02 | 1.01 | -37.6% | 0.49 | -19.2% | -11.0% | 0.67 | +8% | +7% | +6% | -32% | 53% |
| hand table 3x | +25.6% | 28.4% | 0.97 | 0.96 | -54.4% | 0.47 | -29.4% | -17.0% | 1.03 | +11% | 0% | +7% | -49% | 80% |
| hand table 5x | +34.5% | 49.2% | 0.88 | 0.84 | -86.6% | 0.40 | -51.6% | -30.7% | 1.82 | +16% | -45% | +9% | -81% | 133% |
| ref: 30% ES + regime book 3x | +8.0% | 6.8% | 1.16 | 1.11 | -20.3% | 0.39 | -9.8% | -4.0% | 0.31 | -9% | +17% | 0% | -7% | 41% |

Hand table 1x by half: 2007-16 CAGR 8.5% Sharpe 1.12 maxDD -11.5%; 2017-26
12.1% / 1.12 / -19.4%. Yearly 1x: 2007 +4, 2008 +5, 2009 +15, 2010 +7, 2011
+3, 2012 +9, 2013 +29, 2014 +4, 2015 +2, 2016 +8, 2017 +14, 2018 +2, 2019
+10, 2020 +6, 2021 +7, 2022 +4, 2023 +16, 2024 +22, 2025 +15, 2026 +24. The
hand table's gross is already 2.5-3.3x equity at "1x", so 5x is 13-16x
gross: PM 133% of equity, a -52% month and -81% in the Covid window
(short index puts in the hi cells into the crash). 2x is the most that fits
the 60% margin rail (PM 53%). The hand table was set after seeing the cell
table, so its full-sample Sharpe is optimistic; the equal Sharpe in both
halves is the only defence.

### Stop-losses and SPY overhedging inside the regime book (`results/regime_stops*.csv`)

`scripts/run_regime_stops.py`; engine knobs `cycle_stop` (liquidate the
cycle to cash when its mark-to-market loss reaches that fraction of book
notional, half-spread on the remaining option value), `overhedge_trigger` /
`overhedge_size` (band: add an extra SPY short of size x index-leg notional
when SPY closes that far below the cycle entry, remove when it closes back
above entry), `index_hedge_mult` (hedge the index leg at a multiple of its
model delta), and `hedge_freq="D"`. Sleeves at 1x, ex cash, fixed notional:

| sleeve variant | CAGR | Sharpe | maxDD | worst m | 2008 | 2020 | Covid | stopped cycles |
|---|---|---|---|---|---|---|---|---|
| put-wing (corr-hi) base | +0.55% | 0.35 | -5.8% | -3.4% | -0.7% | +3.7% | +0.9% | 0/59 |
| put-wing stop 1% | +0.29% | 0.18 | -5.1% | -4.1% | -0.1% | +3.8% | +0.9% | 9/59 |
| put-wing stop 2% | +0.42% | 0.25 | -6.0% | -4.3% | -0.9% | +3.8% | +0.9% | 3/59 |
| put-wing band overhedge -2% x0.5 | -4.35% | -0.53 | -64.1% | -12.3% | +8.0% | -20.6% | -12.3% | |
| put-wing band overhedge -4% x0.25 | +0.07% | 0.04 | -11.3% | -4.4% | +1.0% | +1.6% | +1.0% | |
| put-wing delta overhedge 1.25x | +0.32% | 0.19 | -6.0% | -2.6% | -0.3% | +3.5% | +0.9% | |
| put-wing delta overhedge 1.5x | +0.08% | 0.05 | -7.5% | -2.6% | +0.1% | +3.3% | +1.0% | |
| put-wing daily hedge 1.0x | +0.22% | 0.15 | -7.4% | -3.3% | -4.2% | +5.1% | +2.0% | |
| call dispersion (corr-lo) base | +0.35% | 0.30 | -4.0% | -1.6% | 0% | -0.3% | -0.2% | 0/80 |
| call dispersion stop 1% | +0.30% | 0.26 | -4.3% | -1.6% | 0% | -0.3% | -0.2% | 2/80 |
| event selling base | +0.56% | 0.59 | -3.9% | -1.1% | +1.2% | +0.7% | -0.8% | 0/225 |
| event selling stop 0.5% | +0.34% | 0.35 | -4.0% | -1.2% | 0.0% | -0.5% | -1.4% | 19/225 |
| event selling stop 1% | +0.33% | 0.30 | -4.4% | -2.4% | +0.1% | -1.9% | -2.9% | 7/225 |
| event selling stop 2% | +0.43% | 0.40 | -4.2% | -2.3% | +1.2% | -1.9% | -2.8% | 1/225 |

Combo (30% momentum with 200d trend filter and 15% trailing stop, 70% of equity in the regime book at L x, cash on all equity):

| book | L | CAGR | vol | Sharpe | maxDD | Calmar | worst m | 2008 | 2020 | 2022 | Covid |
|---|---|---|---|---|---|---|---|---|---|---|---|
| base | 3x | +8.8% | 8.4% | 1.06 | -16.0% | 0.55 | -8.4% | -3% | +13% | +5% | -6% |
| base | 4x | +9.8% | 9.4% | 1.05 | -19.2% | 0.51 | -11.1% | -3% | +16% | +6% | -6% |
| put-wing stop 2% | 3x | +8.5% | 8.6% | 1.00 | -16.0% | 0.53 | -10.2% | -4% | +13% | +5% | -6% |
| put-wing delta overhedge 1.25x | 3x | +8.2% | 8.4% | 0.99 | -16.4% | 0.50 | -8.4% | -2% | +12% | +2% | -6% |
| put-wing delta overhedge 1.5x | 3x | +7.6% | 8.6% | 0.91 | -16.9% | 0.45 | -8.9% | -2% | +11% | 0% | -6% |
| put-wing daily hedge 1.0x | 3x | +8.0% | 8.3% | 0.97 | -14.3% | 0.56 | -8.4% | -10% | +15% | +1% | -4% |
| put-wing band overhedge -4% x0.25 | 3x | +7.6% | 9.1% | 0.86 | -16.0% | 0.47 | -10.2% | 0% | +7% | 0% | -6% |
| all stops (PW 2%, CO 2%, EV 1%) | 3x | +7.9% | 8.6% | 0.94 | -16.8% | 0.47 | -10.4% | -6% | +6% | +5% | -10% |
| ref: 30% ES + base book | 3x | +8.0% | 6.8% | 1.16 | -20.3% | 0.39 | -9.8% | -9% | +17% | 0% | -7% |

Nothing helps. Cycle stops fire on mark-to-model losses of hedged positions
that mostly recover by expiry, so every stop lowers the Sharpe (put-wing
0.35 -> 0.18-0.25, event selling 0.59 -> 0.30-0.40) and the stopped months
are the ones that would have paid. Overhedging the index leg is directional
noise on a sleeve whose signal switches on after the selloff: with the
lagged signal the put wing is entered in rebound months, so a band that
shorts SPY on a 2% dip is whipsawed (24 Mar 2020 cost 8% of the sleeve) and
a 1.25-1.5x delta multiple just adds beta to a book that was crisis-neutral.
Daily hedging lowers the drawdown (-14%) at a lower Sharpe and a worse 2008.
The regime book's risk is not inside the cycle, it is which months are on,
and that is already the signal's job.

### Dip buying inside the regime book (`results/regime_dipbuy*.csv`)

`scripts/run_regime_dipbuy.py`; engine knob `cycle_addon=((loss, add), ...)`:
when the cycle's P&L reaches -loss x book notional, add `add` x the original
position (every leg, index and singles) at that day's marks, paying entry
half-spreads and commissions, re-hedged from there; each tranche fires at
most once per cycle. The mirror image of the cycle stop. Sleeves at 1x, ex
cash, fixed notional:

| sleeve variant | CAGR | Sharpe | maxDD | worst m | 2008 | 2020 | 2022 | cycles with an add |
|---|---|---|---|---|---|---|---|---|
| put-wing base | +0.55% | 0.35 | -5.8% | -3.4% | -0.7% | +3.7% | +0.5% | 0/59 |
| put-wing add 0.5x at -1% | +0.67% | 0.38 | -6.5% | -3.4% | -1.5% | +3.6% | +1.0% | 9/59 |
| put-wing add 1.0x at -1% | +0.79% | 0.39 | -7.2% | -3.4% | -2.2% | +3.6% | +1.6% | 9/59 |
| put-wing add 1.0x at -2% | +0.63% | 0.39 | -6.4% | -3.0% | -1.3% | +3.6% | +0.5% | 3/59 |
| put-wing add 0.5x at -1% and 0.5x at -2% | +0.77% | 0.43 | -6.4% | -2.8% | -1.4% | +3.6% | +1.0% | 9/59 |
| put-wing add 1.0x at -1% and 1.0x at -2% | +1.11% | 0.41 | -8.1% | -5.7% | -2.2% | +3.4% | +1.5% | 9/59 |
| call dispersion base | +0.35% | 0.30 | -4.0% | -1.6% | 0% | -0.3% | 0% | 0/80 |
| call dispersion add 1.0x at -1% | +0.41% | 0.35 | -4.0% | -1.6% | 0% | -0.3% | 0% | 2/80 |
| event selling base | +0.56% | 0.59 | -3.9% | -1.1% | +1.2% | +0.7% | +1.2% | 0/225 |
| event selling add 0.5x at -0.5% | +0.60% | 0.57 | -4.9% | -1.3% | +1.7% | +1.0% | +1.4% | 19/225 |
| event selling add 1.0x at -0.5% | +0.64% | 0.53 | -5.8% | -1.5% | +2.2% | +1.4% | +1.5% | 19/225 |
| event selling add 1.0x at -1% | +0.70% | 0.64 | -4.1% | -1.4% | +2.2% | +2.8% | +1.2% | 7/225 |
| event selling add 0.5x at -0.5% and 0.5x at -1% | +0.70% | 0.61 | -4.9% | -1.5% | +2.2% | +2.1% | +1.4% | 19/225 |

Combo (30% momentum with 200d trend filter and 15% trailing stop, 70% of equity in the regime book at L x, cash on all equity):

| book | L | CAGR | vol | Sharpe | maxDD | Calmar | worst m | 2nd-half Sharpe | 2008 | 2020 | 2022 | Covid |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| base | 3x | +8.8% | 8.4% | 1.06 | -16.0% | 0.55 | -8.4% | 1.13 | -3% | +13% | +5% | -6% |
| base | 4x | +9.8% | 9.4% | 1.05 | -19.2% | 0.51 | -11.1% | 1.14 | -3% | +16% | +6% | -6% |
| put-wing add 0.5x at -1% and -2% | 3x | +9.3% | 8.4% | 1.11 | -16.0% | 0.58 | -7.9% | 1.19 | -5% | +13% | +6% | -6% |
| put-wing add 1.0x at -1% | 3x | +9.3% | 8.7% | 1.07 | -16.0% | 0.58 | -8.4% | 1.22 | -6% | +13% | +7% | -6% |
| event add 1.0x at -0.5% | 3x | +9.0% | 8.6% | 1.05 | -19.4% | 0.46 | -9.5% | 1.11 | -1% | +14% | +5% | -5% |
| all sleeves, two tranches of 0.5x | 3x | +9.7% | 8.6% | 1.13 | -17.9% | 0.54 | -7.9% | 1.22 | -3% | +16% | +6% | -4% |
| all sleeves, two tranches of 0.5x | 4x | +11.1% | 9.8% | 1.13 | -21.7% | 0.51 | -9.9% | 1.23 | -2% | +20% | +8% | -4% |
| all sleeves, 1.0x at first threshold | 3x | +9.7% | 8.9% | 1.09 | -19.4% | 0.50 | -9.6% | 1.23 | -4% | +14% | +8% | -5% |

Dip buying is the one intra-cycle rule that helps, and it helps in the
direction the stop test predicted: the hedged sleeves' mark-to-model losses
mean-revert by expiry, so adding into them earns the recovery. Two tranches
of 0.5x at -1% and -2% of book (event selling at -0.5% and -1%) lift the
combo from 8.8% / Sharpe 1.06 to 9.7% / 1.13 at 3x with a 2-point larger
drawdown and a slightly better worst month, Calmar 0.55 -> 0.54. Caveats:
the adds fire in 9 of 59 put-wing cycles and 7-19 of 225 event cycles, so
the improvement rests on a few dozen events; fills are at entry IV, which
is optimistic for buying single puts into a selloff (real IV higher) and
for selling more event straddles after a big move (real IV crushed); and
the book's gross doubles exactly in its worst moments, so the margin peak
of a 3x book becomes that of a 6x book in those cycles (about 80% of
equity under PM x1.5). Size the leverage for the post-add exposure.

### Dip-only: money market, enter the regime book only on its dips (`results/dip_only_VOLVUE.csv`)

`scripts/run_dip_only.py`. The isolated dip tranche is (add-on run) - (base
run) of each sleeve: the position is bought at the trigger day's marks when
the sleeve's paper cycle is down the threshold, hedged from there, held to
expiry, costs included; the rest of the time the account is in money
market. L = tranche notional / equity when it fires. Per fire, at 1x: the
put-wing tranche (-1%) fired in 39 of 236 cycles with mean +0.14% of
notional, median 0, hit 54%, worst -1.8%, best +3.1%; the event tranche
(-1%) 95 fires, mean +0.03%; all dips together +0.50% of notional per year.

| strategy | L | CAGR | vol | Sharpe | Sortino | maxDD | Calmar | worst m | CVaR95 | 2008 | 2020 | 2022 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| money market only | | +1.6% | 0.5% | | | 0 | | 0 | | +2% | 0% | +2% |
| PW dip 1.0x at -1% | 5x | +2.9% | 5.2% | 0.57 | 0.21 | -14.6% | 0.20 | -7.3% | -1.1% | -6% | 0% | +8% |
| PW dips 0.5x at -1% and -2% | 5x | +2.8% | 4.2% | 0.68 | 0.17 | -12.1% | 0.23 | -8.0% | -0.9% | -2% | 0% | +5% |
| EV dip 1.0x at -1% | 5x | +2.4% | 2.4% | 0.98 | 0.77 | -5.0% | 0.48 | -1.4% | -0.2% | +7% | +12% | +2% |
| all dips 1.0x (PW -1%, CO -1%, EV -1%) | 1x | +2.1% | 1.2% | 1.71 | 1.11 | -1.7% | 1.28 | -1.1% | -0.1% | +2% | +3% | +3% |
| all dips 1.0x | 3x | +3.1% | 3.3% | 0.94 | 0.58 | -6.6% | 0.47 | -3.5% | -0.5% | +1% | +7% | +5% |
| all dips 1.0x | 5x | +4.0% | 5.4% | 0.75 | 0.49 | -11.3% | 0.36 | -5.8% | -0.9% | 0% | +12% | +8% |
| all dips 1.0x | 10x | +6.2% | 10.8% | 0.61 | 0.41 | -22.3% | 0.28 | -11.6% | -2.0% | -3% | +24% | +14% |
| all dips, two tranches of 0.5x | 3x | +2.9% | 2.6% | 1.14 | 1.01 | -5.4% | 0.55 | -1.7% | -0.6% | +3% | +5% | +4% |
| all dips, two tranches of 0.5x | 5x | +3.8% | 4.2% | 0.90 | 0.75 | -9.4% | 0.40 | -2.9% | -1.0% | +3% | +8% | +6% |
| all dips, two tranches of 0.5x | 10x | +5.7% | 8.3% | 0.71 | 0.59 | -19.0% | 0.30 | -5.8% | -2.2% | +4% | +16% | +10% |

Yearly, all dips two tranches at 5x: 2007 +5.2, 2008 +3.5, 2009 +0.8,
2010-14 +0.1 to +0.2 (never fired, zero rates), 2015 +14.7, 2016 -2.5,
2017 +1.0, 2018 +10.1, 2019 +1.8, 2020 +8.1, 2021 +0.1, 2022 +5.7, 2023
+5.1, 2024 +7.4, 2025 +7.0, 2026 +7.2. The dip tranche alone is worth
about 0.5% of notional per year, so 5x gives 2.2-2.5%/yr over cash with a
9-11% drawdown: the Sharpe above 1 at 1x is the money market's, not the
trade's. It fires in about half the cycles, the median fire is zero and
the mean is carried by a few large recoveries (2015, 2018, 2020, 2025), so
it is a small, lumpy, crisis-positive sleeve, not a strategy. Fills at
entry IV flatter it (see the dip-buying caveats above).

### Dip tranches + momentum sleeve (`results/dip_momentum_VOLVUE.csv`)

`scripts/run_dip_momentum.py`. Momentum (top-5 12-1, 15% trailing stop,
with and without the 200d trend filter) at w of equity, the dip tranches at
L x equity when they fire, money market otherwise, cash yield on all
equity. Momentum with trend filter + two tranches of 0.5x:

| momentum w | dips L | CAGR | vol | Sharpe | Sortino | maxDD | Calmar | worst m | CVaR95 | beta | 2008 | 2020 | 2022 | Covid |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 100% | 0 | +12.9% | 22.3% | 0.67 | 0.65 | -32.8% | 0.39 | -24.7% | -13.5% | 0.64 | -17% | +8% | -2% | -18% |
| 30% | 3x | +6.8% | 7.0% | 0.99 | 1.00 | -9.3% | 0.73 | -7.7% | -4.0% | 0.16 | -3% | +8% | +3% | -3% |
| 30% | 5x | +7.7% | 7.6% | 1.02 | 1.09 | -10.7% | 0.72 | -7.7% | -4.1% | 0.14 | -3% | +11% | +5% | -1% |
| 30% | 10x | +9.7% | 10.2% | 0.96 | 1.22 | -16.3% | 0.60 | -7.7% | -4.9% | 0.09 | -2% | +19% | +9% | +3% |
| 50% | 5x | +10.1% | 11.6% | 0.90 | 0.91 | -15.5% | 0.65 | -12.7% | -6.8% | 0.27 | -7% | +13% | +4% | -5% |
| 50% | 10x | +12.2% | 13.4% | 0.94 | 1.03 | -19.5% | 0.63 | -12.7% | -7.1% | 0.22 | -6% | +21% | +8% | 0% |
| 70% | 10x | +14.5% | 17.1% | 0.89 | 0.92 | -23.4% | 0.62 | -17.6% | -9.7% | 0.35 | -10% | +23% | +7% | -4% |
| 100% | 10x | +17.5% | 23.2% | 0.83 | 0.83 | -30.7% | 0.57 | -24.7% | -13.7% | 0.54 | -15% | +25% | +6% | -10% |

Single-tranche 1.0x dips give the same picture (30% / 5x: 8.0%, Sharpe
0.95, maxDD -10.5%, Calmar 0.76). Without the trend filter the momentum
sleeve's 2008 (-51%) dominates: 30% / 5x gives 8.4% at Sharpe 0.96 but
maxDD -22%. The dips are the low-vol, zero-beta, crisis-positive leg
(2020 +19-27% at 10x), momentum is the return engine; the proportion sets
the drawdown almost linearly with the momentum weight (30% -> -11%, 50% ->
-16 to -20%, 70% -> -23%) while the Sharpe stays 0.9-1.0. Compared with the
full regime-book combo with dip adds (30% momentum, 70% book at 3x: 9.7% /
Sharpe 1.13 / maxDD -17.9%), this dip-only version earns 2 points less
for the same Sharpe but a 7-point smaller drawdown at 30% / 5x, because
the base sleeves of the regime book are not carried between dips.

### Scaling to a 20%/yr target (`results/target20_VOLVUE.csv`)

`scripts/run_target20.py`. The three mixes scaled up, cash yield on all
equity. PM = portfolio margin need as % of equity (stocks 25%, option
sleeves at the TIMS-style stress x1.5 house factor, both dip tranches in);
"typical" is the median cycle, "peak" the worst cycle with every add fired.

| mix | CAGR | vol | Sharpe | Sortino | maxDD | Calmar | worst m | worst 12m | CVaR95 | beta | 2008 | 2020 | 2022 | PM typical / peak |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A: mom 30% + dips 5x | +7.7% | 7.6% | 1.02 | 1.09 | -10.7% | 0.72 | -7.7% | -4.9% | -4.1% | 0.14 | -3% | +11% | +5% | 8% / 52% |
| A: mom 50% + dips 10x | +12.2% | 13.4% | 0.94 | 1.03 | -19.5% | 0.63 | -12.7% | -9.0% | -7.1% | 0.22 | -6% | +21% | +8% | 12% / 102% |
| A: mom 90% + dips 15x | +18.6% | 22.7% | 0.88 | 0.92 | -31.3% | 0.59 | -22.4% | -16.7% | -12.6% | 0.43 | -13% | +33% | +10% | 22% / 158% |
| A: mom 100% + dips 15x | +19.6% | 24.6% | 0.86 | 0.89 | -33.1% | 0.59 | -24.7% | -19.2% | -13.9% | 0.49 | -15% | +33% | +10% | 25% / 160% |
| A: mom 120% + dips 20x | +23.3% | 30.1% | 0.86 | 0.90 | -40.3% | 0.58 | -29.2% | -23.6% | -16.7% | 0.58 | -20% | +43% | +13% | 30% / 210% |
| A: mom 150% + dips 25x | +27.4% | 37.6% | 0.84 | 0.89 | -48.5% | 0.57 | -35.6% | -30.4% | -20.8% | 0.73 | -26% | +52% | +16% | 38% / 262% |
| C: mom 100% + dips 20x | +21.5% | 26.5% | 0.87 | 0.95 | -37.0% | 0.58 | -24.7% | -18.6% | -14.4% | 0.45 | -16% | +42% | +14% | 25% / 205% |
| C: mom 70% + dips 20x | +18.3% | 21.7% | 0.89 | 1.07 | -31.9% | 0.57 | -17.6% | -14.8% | -11.0% | 0.25 | -10% | +40% | +15% | 18% / 198% |
| C: mom 50% + dips 30x | +19.0% | 26.1% | 0.79 | 1.21 | -44.1% | 0.43 | -18.5% | -15.8% | -10.6% | 0.02 | -9% | +54% | +24% | 12% / 282% |
| B: mom 30% + book 2.1x (adds) | +9.7% | 8.6% | 1.13 | 1.16 | -17.9% | 0.54 | -7.9% | -7.3% | -4.9% | 0.18 | -3% | +16% | +6% | 21% / 86% |
| B: mom 60% + book 4.2x | +17.5% | 17.1% | 1.04 | 1.05 | -34.1% | 0.51 | -15.6% | -15.2% | -9.9% | 0.37 | -8% | +32% | +11% | 43% / 172% |
| B: mom 90% + book 6.3x | +24.8% | 25.7% | 1.01 | 1.01 | -47.8% | 0.52 | -22.9% | -23.4% | -14.9% | 0.56 | -14% | +48% | +16% | 64% / 258% |
| B: mom 100% + book 7.0x | +27.2% | 28.6% | 1.00 | 1.00 | -51.8% | 0.52 | -25.3% | -26.1% | -16.5% | 0.62 | -16% | +53% | +17% | 71% / 287% |

Yearly, A at 100% / 15x: 2007 +15, 2008 -15, 2009 +13, 2010 -1, 2011 +1,
2012 +17, 2013 +61, 2014 +3, 2015 +59, 2016 +16, 2017 +9, 2018 +18, 2019
+8, 2020 +33, 2021 -2, 2022 +10, 2023 +24, 2024 +47, 2025 +42, 2026 +64.
Leverage scales return and drawdown together: Sharpe stays 0.85-1.05 and
Calmar 0.5-0.6 across the whole ladder, so 20%/yr costs a 33-37% max
drawdown and a 25% worst month in every mix. Calmar cannot be raised by
leverage; it is set by the sleeves. The cheapest 20% in drawdown terms is
C at 70-100% momentum with dips at 20x (Calmar 0.57-0.58, zero-ish beta,
Covid window flat); the highest Sharpe 20% is B at 60-90% momentum with
the regime book at 4-6x (Sharpe 1.0+), which needs 2-3x the account in
margin at the peak. Momentum on margin above 100% is Reg-T stock leverage
(50% initial), the dip and book sleeves need a portfolio-margin account
and the willingness to post 1-2x the account as additional collateral in
a stress month.

### 10-name momentum, book vs dips vs both, and tastytrade-realistic haircuts (`results/final_mix_VOLVUE.csv`)

`scripts/run_final_mix.py`. (1) Momentum with 10 names instead of 5 (same
12-1 signal, 200d trend filter, 15% trailing stop): alone 10.6%/yr, vol
19.4%, Sharpe 0.63, maxDD -28.8%, worst month -19.1% vs 12.9% / 22.3% /
0.67 / -32.8% / -24.7% for 5 names. In the mixes 10 names cut 2-3 points
of CAGR and 5 points of worst month at the same Sharpe and Calmar.

(2) Which option leg to pair with momentum. Cycle-P&L correlations: base
book vs dip tranches 0.32, momentum vs either about 0. Each alone at 10%
vol: book + adds Sharpe 0.92 / Calmar 0.41, base book 0.82 / 0.35, dips
only 0.71 / 0.30. Next to 100% 10-name momentum at the leverage that
gives about 20%: book + adds 5x 20.8% / Sharpe 0.97 / maxDD -37.5% /
Calmar 0.56; base book 7x 21.5% / 0.92 / -41.2% / 0.52; dips only 20x
18.9% / 0.85 / -34.4% / 0.55. Connecting them (the book with dip adds) is
the best of the three on Sharpe and Calmar; dips alone has the mildest
crisis path (Covid -4% vs -17%) and the lightest margin in normal months.

(3) Haircuts for tastytrade reality: dip-tranche P&L x0.5 (mid-cycle
fills at entry IV are optimistic in a selloff), +0.5%/yr of extra option
spread per 1x of option notional carried (single-name puts and event
straddles in stressed markets), cash yield x0.5 (tastytrade cash interest
is below fed funds unless T-bills are held). Commissions, hedge costs and
the spec half-spreads are already in the model.

| mix | model CAGR | Sharpe | maxDD | Calmar | haircut CAGR | Sharpe | maxDD | Calmar | worst m |
|---|---|---|---|---|---|---|---|---|---|
| mom10 100% + dips 20x | +18.9% | 0.85 | -34.4% | 0.55 | +8.7% | 0.52 | -34.4% | 0.25 | -19.7% |
| mom10 70% + dips 20x | +16.4% | 0.86 | -30.9% | 0.53 | +6.4% | 0.49 | -26.8% | 0.24 | -14.1% |
| mom5 100% + dips 20x | +21.5% | 0.87 | -37.0% | 0.58 | +11.0% | 0.58 | -38.4% | 0.29 | -25.1% |
| mom10 100% + book + adds 5x | +20.8% | 0.97 | -37.5% | 0.56 | +15.9% | 0.79 | -37.6% | 0.42 | -18.5% |
| mom10 60% + book + adds 4.2x | +15.9% | 1.05 | -29.6% | 0.54 | +11.7% | 0.82 | -29.3% | 0.40 | -15.7% |

The dip-only mixes do not survive the haircut: their edge is 0.5% of
notional per year carried on 20x notional, so half a point of extra spread
per turn removes most of it (18.9% -> 8.7%). The book-with-adds mixes
lose 4-5 points and keep Sharpe about 0.8, because most of their return is
the base book's carry, which the haircut touches less. Realistic at
tastytrade: 12-16%/yr at Sharpe 0.8 with a 30-38% drawdown from 60-100%
10-name momentum plus the regime book with dip adds at 4-5x, in a
portfolio-margin account, with 1.5-2.5x the account needed as collateral
at the peak. 20%/yr is a model number.

### Realistic dip fills, and the retraction of the flat haircut (`results/dip_realistic*.csv`)

`scripts/run_dip_realistic.py`; engine knobs `addon_fill_iv=True` (added
single-name and model legs are filled at the VolVue IV of the fill day
while marks stay at entry IV, so a put bought into a selloff is paid for at
the higher IV and settles at intrinsic) and `addon_spread_mult=2.0`
(double the spec half-spread on mid-cycle fills). Index legs were already
realistic (the Cboe index path from the fill day embeds the day's market
value). The flat haircut in the previous section (dips x0.5, +0.5%/yr of
extra spread on all option notional, cash x0.5) was too pessimistic on two
of its three parts: base positions are entered on ordinary third Fridays
at the spec half-spreads, which the model already charges, and the $1 per
contract commission is capped at $10 per leg, so it is irrelevant at any
institutional-size notional; cash can earn the full bill yield in SGOV or
T-bills held as collateral. What the proper fill model shows:

| sleeve, 1x ex cash | base | adds at entry-IV fills | adds at day-of IV, 2x spread |
|---|---|---|---|
| put-wing (corr-hi) | +0.55% / Sharpe 0.35 | +0.77% / 0.43 | +0.69% / 0.39 |
| call dispersion (corr-lo) | +0.35% / 0.30 | +0.38% / 0.33 | +0.38% / 0.33 |
| event selling | +0.56% / 0.59 | +0.70% / 0.61 | +0.58% / 0.48 |
| all dip tranches, per year of 1x | | +0.44% | +0.23% |

Realistic fills take about half of the dip tranche (the earlier guess of
one half was right for that part), mostly from event selling, where the
post-event IV crush means the added straddles collect much less. Final
mixes, full cash yield, realistic fills, tastytrade costs:

| mix | CAGR | vol | Sharpe | Sortino | maxDD | Calmar | worst m | worst 12m | beta | 2008 | 2020 | 2022 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| mom10 100% + book base 5x | +18.5% | 22.2% | 0.89 | 0.89 | -34.7% | 0.53 | -19.2% | -16.5% | 0.66 | -17% | +37% | +6% |
| mom10 100% + book + adds 5x | +19.6% | 22.8% | 0.91 | 0.89 | -41.1% | 0.48 | -20.0% | -18.3% | 0.65 | -18% | +40% | +10% |
| mom5 100% + book + adds 5x | +22.1% | 25.8% | 0.92 | 0.90 | -47.3% | 0.47 | -25.1% | -22.3% | 0.66 | -17% | +34% | +11% |
| mom10 60% + book + adds 4.2x | +14.9% | 15.6% | 0.98 | 0.97 | -32.9% | 0.45 | -16.9% | -15.5% | 0.39 | -10% | +31% | +10% |
| mom10 30% + book + adds 2.1x | +8.4% | 7.8% | 1.09 | 1.09 | -17.0% | 0.50 | -8.6% | -7.5% | 0.19 | -4% | +15% | +6% |
| mom10 100% + dips only 20x | +14.3% | 23.7% | 0.69 | 0.68 | -51.1% | 0.28 | -28.5% | -24.6% | 0.55 | -22% | +26% | +11% |
| mom5 100% + dips only 20x | +16.8% | 26.1% | 0.74 | 0.74 | -52.8% | 0.32 | -28.5% | -21.3% | 0.57 | -21% | +20% | +12% |

With realistic fills the dip adds still add a point of CAGR to the book
but no longer add Calmar (the fill-day IV cost shows up as drawdown), and
the dip-only mixes fall apart (Calmar 0.28-0.32): a half-percent-per-year
edge carried on 20x notional does not survive paying the day's IV. The
realistic 20% line at tastytrade is 100% 10-name momentum with the base
regime book at 5x: 18.5%/yr, Sharpe 0.89, maxDD -35%, worst month -19%,
in a portfolio-margin account with about 60% of equity in margin in a
normal month and 1.5x the account at the peak.

### TLT and GLD with stops as hedges on the core (`results/hedge_etf_mix_VOLVUE.csv`)

`scripts/run_hedge_etfs.py`. Long TLT and GLD sleeves, fixed notional per
third-Friday cycle, trailing stop from the running high since the cycle
entry (signal on the close, exit at the next close, cash until the next
cycle), optional 200d trend filter, 2 bp per side, added at w of equity
to the core (100% 10-name momentum with trend filter and 15% trailing stop
+ base regime book at 5x) and to a lower-leverage core (60% momentum +
book 3x). Full cash yield, realistic costs.

Sleeves alone, 100% of equity with cash, 2007-2026: TLT buy & hold 3.7%/yr
Sharpe 0.32 maxDD -46% (2022 -30%); TLT trail 15% 3.3% / 0.29 / -50%
(the stop fires in 1 of 236 cycles: a 15% fall inside one month is rare
for TLT, so the per-cycle stop does little); TLT trend 200d 4.0% / 0.39 /
-23% (2022 -1%); GLD buy & hold 10.5% / 0.66 / -46%; GLD trail 15% 10.7%
/ 0.67 / -48% (2 stops); GLD trend 200d 7.1% / 0.54 / -43% (the filter
misses too much of gold). Cycle-P&L correlations: TLT vs momentum -0.13
(-0.21 with trend filter), TLT vs book -0.16, GLD vs both about 0.

| core | hedge | TLT w | GLD w | CAGR | vol | Sharpe | Sortino | maxDD | Calmar | worst m | worst 12m | beta | 2008 | 2020 | 2022 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| mom10 100% + book 5x | none | 0 | 0 | +18.5% | 22.2% | 0.89 | 0.89 | -34.7% | 0.53 | -19.2% | -16.5% | 0.66 | -17% | +37% | +6% |
| mom10 100% + book 5x | trail 15% | 30% | 0 | +19.6% | 22.3% | 0.92 | 0.98 | -30.2% | 0.65 | -19.0% | -13.5% | 0.65 | -8% | +41% | -4% |
| mom10 100% + book 5x | trail 15% | 0 | 30% | +21.9% | 22.8% | 1.00 | 1.03 | -30.9% | 0.71 | -17.7% | -13.2% | 0.69 | -13% | +44% | +6% |
| mom10 100% + book 5x | trail 15% | 30% | 30% | +22.9% | 23.1% | 1.02 | 1.10 | -29.4% | 0.78 | -18.5% | -15.4% | 0.68 | -4% | +48% | -5% |
| mom10 100% + book 5x | trail 15% | 50% | 50% | +25.6% | 25.0% | 1.05 | 1.21 | -29.1% | 0.88 | -18.6% | -18.6% | 0.69 | +5% | +56% | -12% |
| mom10 100% + book 5x | trend + trail 15% | 50% | 50% | +23.7% | 23.5% | 1.03 | 1.15 | -32.3% | 0.73 | -18.2% | -16.5% | 0.63 | -3% | +49% | +5% |
| mom10 100% + book 5x | trend + trail 10% | 50% | 50% | +23.7% | 23.4% | 1.04 | 1.15 | -28.4% | 0.83 | -18.2% | -16.5% | 0.61 | -3% | +62% | +5% |
| mom10 100% + book 5x | trail 15% | 100% | 100% | +31.1% | 32.9% | 0.99 | 1.19 | -49.7% | 0.63 | -22.0% | -33.2% | 0.72 | +27% | +75% | -28% |
| mom10 60% + book 3x | none | 0 | 0 | +12.2% | 13.3% | 0.94 | 0.95 | -20.9% | 0.58 | -11.8% | -9.4% | 0.39 | -9% | +22% | +5% |
| mom10 60% + book 3x | trail 15% | 30% | 30% | +16.3% | 15.0% | 1.09 | 1.25 | -17.7% | 0.92 | -11.3% | -10.9% | 0.41 | +4% | +34% | -6% |
| mom10 60% + book 3x | trail 15% | 0 | 50% | +17.4% | 15.9% | 1.10 | 1.28 | -19.4% | 0.90 | -10.1% | -11.2% | 0.44 | -4% | +35% | +4% |
| mom10 60% + book 3x | trail 15% | 50% | 50% | +18.7% | 17.9% | 1.06 | 1.25 | -27.0% | 0.69 | -12.0% | -16.4% | 0.42 | +13% | +41% | -13% |
| mom10 60% + book 3x | trend + trail 15% | 50% | 50% | +16.9% | 15.8% | 1.07 | 1.23 | -20.8% | 0.81 | -11.1% | -12.1% | 0.36 | +4% | +35% | +3% |

The two ETFs are the first additions in the project that raise Calmar at
a given return: TLT is negatively correlated with both momentum and the
book and pays in 2008 and 2020, GLD is uncorrelated and compounds. At
30% each with a 15% trailing stop the full core goes from 18.5% / Calmar
0.53 to 22.9% / 0.78 with a 5-point smaller drawdown; the lower-leverage
core goes to 16.3% / 0.92 with maxDD -17.7%. The stop itself is nearly
inert on a monthly cycle; the trend filter is what protects TLT in 2022
(-1% vs -30%) at the cost of some 2008 and 2020 gain, and it hurts GLD.
Caveats: gold's 2004-2026 return (10.5%/yr) is a strong sample and
2024-2026 alone contribute a large share; TLT's 2022 is the risk the
trend filter is for; both ETFs on margin add about 10-15% of equity to
the portfolio-margin need per 100% of exposure.

### Momentum + regime book + TLT (200d) at the highest leverage that survives tastytrade portfolio margin (`results/tlt_maxlev_VOLVUE.csv`)

`scripts/run_tlt_maxlev.py`. Mix = 10-name momentum (trend + trail 15%)
+ base regime book + TLT with the 200d trend filter, scaled by k. Survival
= portfolio-margin requirement never above daily equity (no margin call,
no cash added): stocks 25% of notional (TIMS +/-15% plus concentration),
TLT 12%, book at its per-cycle TIMS-style stress x1.5 house factor. Full
cash yield, realistic costs, 2007-2026.

| mix | CAGR | vol | Sharpe | Sortino | maxDD | Calmar | worst m | worst 12m | beta | 2008 | 2020 | 2022 | PM usage median / p95 / max |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| mom 30% + book 1.5x + TLT 15% | +7.5% | 6.6% | 1.14 | 1.19 | -8.7% | 0.87 | -5.5% | -3.2% | 0.17 | +1% | +15% | +3% | 18 / 28 / 37% |
| mom 45% + book 2.2x + TLT 22% (60% rail) | +10.4% | 9.9% | 1.06 | 1.09 | -13.2% | 0.79 | -8.3% | -5.0% | 0.26 | 0% | +22% | +3% | 27 / 41 / 56% |
| mom 60% + book 3x + TLT 30% | +13.2% | 13.2% | 1.02 | 1.05 | -17.5% | 0.76 | -11.1% | -6.9% | 0.35 | -1% | +30% | +4% | 36 / 55 / 76% |
| **mom 75% + book 3.75x + TLT 38% (survives, max 99%)** | +16.0% | 16.5% | 0.99 | 1.02 | -21.7% | 0.74 | -13.8% | -8.8% | 0.44 | -2% | +38% | +4% | 45 / 69 / 99% |
| mom 100% + book 3x + TLT 50% (survives, max 96%) | +17.3% | 20.2% | 0.90 | 0.94 | -26.1% | 0.66 | -18.5% | -11.0% | 0.57 | -4% | +40% | +1% | 47 / 67 / 96% |
| mom 90% + book 4.5x + TLT 45% | +18.7% | 19.8% | 0.98 | 1.01 | -25.7% | 0.73 | -16.5% | -10.8% | 0.52 | -3% | +46% | +4% | 54 / 83 / 124% |
| mom 100% + book 5x + TLT 50% | +20.5% | 22.0% | 0.97 | 1.00 | -28.3% | 0.73 | -18.2% | -12.1% | 0.58 | -3% | +51% | +5% | 60 / 92 / 142% |
| mom 125% + book 6.25x + TLT 62% | +24.8% | 27.6% | 0.95 | 0.98 | -34.5% | 0.72 | -22.5% | -15.7% | 0.73 | -5% | +65% | +5% | 75 / 116 / 192% |
| mom 150% + book 7.5x + TLT 75% | +28.8% | 33.1% | 0.94 | 0.98 | -40.2% | 0.72 | -26.8% | -19.3% | 0.89 | -7% | +79% | +5% | 90 / 140 / 250% |
| mom 200% + book 10x + TLT 100% | +36.1% | 44.4% | 0.93 | 0.97 | -50.7% | 0.71 | -34.9% | -27.0% | 1.20 | -11% | +107% | +6% | 119 / 189 / 403% |

TLT at 100% of the momentum weight instead of 50% (mix C in the file) adds
1.5 points of CAGR and turns 2008 positive (+10% at mom 100% / book 5x)
at the same Calmar, but survives only at half the scale. Sharpe and Calmar
are flat in k (0.93-1.0 and 0.72-0.74 from k=0.75 to 2), so the leverage
decision is purely a margin and drawdown decision: the highest scale that
never needs a margin call is momentum 75% + book 3.75x + TLT 38% (16%/yr,
maxDD -22%, worst month -14%); momentum 100% + book 5x + TLT 50% gives
20.5%/yr with a 28% drawdown but runs at 60% median usage and needs about
40% of equity added in the worst cycle (2008 and March 2020); 2x that
(36%/yr) needs 3x the account at the peak. Yearly, mom 125% / book 6.25x
/ TLT 62%: 2007 +22, 2008 -5, 2009 +15, 2010 +18, 2011 +37, 2012 +33,
2013 +59, 2014 +4, 2015 +7, 2016 +20, 2017 +42, 2018 -8, 2019 +17, 2020
+65, 2021 0, 2022 +5, 2023 +53, 2024 +40, 2025 +29, 2026 +73.

### Account size, and life without portfolio margin (`results/size_granularity_VOLVUE.csv`, `regt_ladder_VOLVUE.csv`)

`scripts/run_size_regt.py`. (a) The regime book at 3.75x with whole-contract
rounding (one contract minimum, a name is skipped when one contract exceeds
twice its target notional), P&L as % of equity, ex cash:

| equity | CAGR | vol | Sharpe | maxDD | worst m | names traded per cycle (put-wing / call wing / event list) |
|---|---|---|---|---|---|---|
| continuous | +4.01% | 6.3% | 0.66 | -17.4% | -12.3% | 29.8 / 29.9 / 99.7 |
| $100k | +3.67% | 5.8% | 0.66 | -15.6% | -9.5% | 27.2 / 21.9 / 92.6 |
| $250k | +3.83% | 6.4% | 0.62 | -17.8% | -12.5% | 29.5 / 28.6 / 97.0 |
| $500k | +3.95% | 6.4% | 0.64 | -17.9% | -12.7% | 29.8 / 29.9 / 98.7 |
| $1M | +4.01% | 6.3% | 0.66 | -17.3% | -12.3% | 29.8 / 29.9 / 99.6 |
| $3M | +4.11% | 6.2% | 0.68 | -17.3% | -12.3% | 29.8 / 29.9 / 99.7 |

Granularity is not what limits size: at $250k the book is within 0.2
points of the continuous model and at $100k it still runs, with a quarter
of the call-wing names dropped and single-contract positions that are up
to twice their target. The binding constraint is the margin account type.
Tastytrade lists options on TLT (liquid) and offers /ZB and /UB Treasury
futures, so the TLT leg can be held as shares (Reg-T 50%, PM about 12%),
as deep-ITM calls (premium only) or as futures (about 4%).

(b) Without portfolio margin the book's Reg-T requirement is 40% of
notional per 1x in a median cycle (p95 56%, max 89%), stocks 50%, TLT
shares 50%. Reg-T ladder (usage = requirement / daily equity, no cash
added):

| mix | TLT held as | CAGR | vol | Sharpe | maxDD | Calmar | worst m | 2008 | 2020 | 2022 | Reg-T usage median / p95 / max |
|---|---|---|---|---|---|---|---|---|---|---|---|
| mom 30% + book 0.5x + TLT 15% | shares | +5.9% | 5.9% | 1.02 | -8.2% | 0.72 | -5.8% | 0% | +10% | +1% | 38 / 49 / 67% |
| mom 45% + book 0.75x + TLT 22% | shares | +8.0% | 8.8% | 0.93 | -12.2% | 0.66 | -8.7% | -1% | +15% | 0% | 57 / 74 / 103% |
| mom 45% + book 0.75x + TLT 22% | /ZB futures | +8.0% | 8.8% | 0.93 | -12.2% | 0.66 | -8.7% | -1% | +15% | 0% | 53 / 64 / 92% |
| mom 60% + book 1x + TLT 30% | /ZB futures | +10.0% | 11.8% | 0.88 | -16.0% | 0.63 | -11.6% | -2% | +20% | 0% | 71 / 86 / 127% |
| mom 75% + book 1.25x + TLT 38% | /ZB futures | +12.0% | 14.7% | 0.85 | -19.7% | 0.61 | -14.5% | -3% | +25% | -1% | 89 / 108 / 163% |
| mom 75% + book 3.75x + TLT 38% (the PM line) | shares | +16.0% | 16.5% | 0.99 | -21.6% | 0.74 | -13.8% | -2% | +38% | +4% | 203 / 258 / 444% |
| mom 100% + book 5x + TLT 50% | shares | +20.5% | 22.0% | 0.97 | -28.3% | 0.73 | -18.2% | -3% | +51% | +5% | 269 / 348 / 635% |

Under Reg-T the book is capped near 0.75x and the whole mix near 8%/yr
(Sharpe 0.93, maxDD -12%) with TLT in futures, or 6%/yr with TLT in
shares. The 16-20% lines need 2-6x the account under Reg-T: they exist
only in a portfolio-margin account. Tastytrade's portfolio-margin minimum
is a six-figure net liquidation value (it has been quoted in the
$125k-$175k range; check the current figure), and the spec's own
small-account rule (`SMALL_ACCOUNT_EQUITY` = $276k x L/5) says the same:
below roughly $250k at 3.75x the book is coarse, below the PM minimum it
cannot be levered at all. So the practical floor for the levered mix is
the PM minimum, and the comfortable size is $250k and above.

### Hedged TLT straddles (`results/tlt_straddle*_VOLVUE.csv`)

`dispersion/tlt_straddle.py`, `scripts/run_tlt_straddle.py`. TLT 30-day IV
from VolVue (median 13.4, range 5-48), monthly ATM straddle or 25-delta
strangle at the third-Friday cycle, Black-Scholes, marks at entry IV,
settled at expiry; delta hedge none / weekly / daily / band (hedge the
losing side fully beyond +/-1-2% from entry, unwind at the entry level);
1.5% half-spread on premium, capped commissions, 1 bp on hedges. The
implied-minus-realised gap on TLT over 2007-2026 is only +0.5 vol points.

| sleeve, 100% notional, with cash | CAGR | vol | Sharpe | maxDD | Calmar | worst m | 2008 | 2020 | 2022 | ex-cash per 1x |
|---|---|---|---|---|---|---|---|---|---|---|
| short straddle, unhedged | +3.1% | 9.3% | 0.38 | -23.3% | 0.13 | -12.5% | -12% | +12% | -13% | +1.9%/yr |
| short straddle, hedge weekly | +3.9% | 4.4% | 0.90 | -10.1% | 0.39 | -5.8% | +4% | +7% | -1% | +2.4%/yr |
| short straddle, hedge daily | +2.0% | 3.4% | 0.59 | -12.5% | 0.16 | -10.2% | +3% | -3% | 0% | +0.4%/yr |
| short straddle, band +/-1% | +1.0% | 7.5% | 0.17 | -30.1% | 0.03 | -11.9% | +3% | +1% | +12% | -0.4%/yr |
| short 25d strangle, hedge weekly | +3.1% | 3.2% | 0.96 | -9.6% | 0.32 | -3.8% | -1% | +2% | +5% | +1.5%/yr |
| short straddle weekly, only IV rank > 50% | +3.9% | 3.3% | 1.18 | -8.4% | 0.47 | -3.9% | +3% | +7% | 0% | +2.3%/yr |
| short straddle weekly, only IV rank > 70% | +2.8% | 3.0% | 0.93 | -8.4% | 0.33 | -3.9% | +1% | +4% | 0% | +1.2%/yr |
| short straddle weekly, only TLT > 200d | +2.8% | 3.5% | 0.81 | -10.1% | 0.28 | -3.9% | +3% | +6% | +1% | +1.2%/yr |
| long straddle, hedge weekly | -2.6% | 4.4% | -0.57 | -47.4% | | -5.2% | -2% | -8% | +2% | -4.1%/yr |
| long straddle weekly, only IV rank < 30% | +1.6% | 2.9% | 0.56 | -8.6% | 0.18 | -2.4% | +2% | 0% | +2% | 0.0%/yr |
| short straddle weekly, filled 10% under VolVue IV | +0.1% | 4.4% | 0.03 | -23.3% | 0.00 | -6.5% | 0% | +2% | -6% | -1.5%/yr |

Cycle-P&L correlation of the weekly-hedged short straddle: +0.11 with
momentum, +0.16 with the book, -0.13 with the TLT trend leg. Inside the
core (mom 75% + book 3.75x + TLT(200d) 38%):

| addition | w | CAGR | vol | Sharpe | Sortino | maxDD | Calmar | worst m | 2008 | 2020 | 2022 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| core alone | | +16.0% | 16.5% | 0.99 | 1.02 | -21.7% | 0.74 | -13.8% | -2% | +38% | +4% |
| short straddle, hedge weekly | 0.5x | +17.3% | 16.8% | 1.04 | 1.13 | -23.3% | 0.74 | -14.6% | -1% | +42% | +3% |
| short straddle, hedge weekly | 1.0x | +18.5% | 17.4% | 1.07 | 1.16 | -28.2% | 0.65 | -15.5% | 0% | +45% | +1% |
| short straddle weekly, IV rank > 50% | 0.5x | +17.3% | 16.6% | 1.05 | 1.10 | -22.9% | 0.76 | -13.8% | -1% | +42% | +3% |
| short straddle weekly, IV rank > 50% | 1.0x | +18.5% | 16.9% | 1.10 | 1.17 | -26.6% | 0.70 | -13.8% | -1% | +46% | +2% |
| short straddle weekly, IV rank > 50% | 2.0x | +21.0% | 17.9% | 1.17 | 1.25 | -35.0% | 0.60 | -13.8% | 0% | +53% | 0% |
| short 25d strangle, hedge weekly | 1.0x | +17.6% | 17.2% | 1.04 | 1.10 | -27.7% | 0.63 | -15.0% | -4% | +39% | +7% |
| short straddle, band +/-1% | 1.0x | +15.2% | 18.5% | 0.87 | 0.91 | -34.4% | 0.44 | -14.5% | 0% | +35% | +15% |
| long straddle weekly, IV rank < 30% | 1.0x | +16.0% | 16.5% | 0.99 | 1.04 | -20.6% | 0.78 | -12.5% | -2% | +37% | +4% |
| replace TLT shares with short straddle weekly 1x | | +17.0% | 17.6% | 0.99 | 1.02 | -31.4% | 0.54 | -16.4% | -11% | +35% | +3% |

Short TLT vol is a thin edge: about 2.3% of notional per year when hedged
weekly, gone if fills are 10% under the VolVue mid, and the band hedge and
daily hedging both destroy it (the band whipsaws, daily hedging pays the
realised vol back). Conditioned on IV rank above its 1-year median it is
the best version (Sharpe 1.18 alone). Added to the core at 0.5-1x it lifts
the Sharpe from 0.99 to 1.05-1.10 and adds 1-2.5 points of CAGR for 1-5
points of drawdown; it cannot replace the TLT shares, which are the 2008
hedge (replacing them costs 9 points in 2008). The long straddle is not a
hedge (it pays the vol premium and loses in both 2008 and 2020 after
hedging); only the cheap-vol version is flat. Option margin for a short
TLT straddle is modest under PM (about 6-8% of notional) and the TLT
option market is liquid enough for the sizes here.

### The combined book (`results/best_combo_VOLVUE.csv`, `best_combo_{A,B}_equity_VOLVUE.csv`)

`scripts/run_best_combo.py`. Four sleeves, all rebalanced to equity each
third Friday, full cash yield (bills as collateral), realistic costs:

1. **Momentum**: 10 S&P names with the highest 12-1 return, equal weight,
   only when SPY is above its 200-day average, 15% trailing stop per name
   (exit next close, cash until the next cycle).
2. **Regime book**, base version: put-wing dispersion (short SPY 25d put,
   long single-name 25d puts, split delta hedge weekly) when the 5-day
   basket implied correlation is above its 2-year 75th percentile (lagged
   a day); outright-call dispersion (short SPY 30d call, long single 30d
   calls) when basket correlation is below 0.30 and VIX below 20; event
   selling (short straddles on names with front-month event IV, book
   hedge) always; otherwise cash.
3. **TLT** long, only when above its 200-day average (shares, deep calls
   or /ZB futures).
4. **TLT short ATM straddle**, hedged weekly, only when TLT 30-day IV is
   above its 1-year median.

Weights at k=1: momentum 75% of equity, book 3.75x, TLT 38%, straddle
75% of equity notional. PM usage = stocks 25%, TLT 12% (4% as futures),
book at its per-cycle TIMS-style stress x1.5, straddle 7% x1.5.

| k | CAGR | vol | Sharpe | Sortino | maxDD | mDD (month-end) | Calmar | worst m | worst 12m | CVaR95 | beta | 2008 | 2020 | 2022 | PM usage med / p95 / max |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0.5 | +9.9% | 8.4% | 1.18 | 1.22 | -12.5% | -9.1% | 0.79 | -6.9% | -4.9% | -4.3% | 0.24 | +1% | +21% | +2% | 26 / 37 / 51% |
| 0.75 | +13.9% | 12.5% | 1.11 | 1.16 | -18.6% | -13.6% | 0.75 | -10.4% | -7.4% | -6.5% | 0.37 | 0% | +32% | +3% | 39 / 55 / 78% |
| 1.0 | +17.9% | 16.7% | 1.08 | 1.13 | -24.7% | -17.9% | 0.73 | -13.8% | -10.0% | -8.7% | 0.49 | -1% | +44% | +3% | 51 / 74 / 109% |
| 1.25 | +21.8% | 20.9% | 1.06 | 1.12 | -30.7% | -22.1% | 0.71 | -17.1% | -12.5% | -10.9% | 0.61 | -2% | +55% | +3% | 64 / 93 / 144% |
| 1.5 | +25.6% | 25.2% | 1.04 | 1.10 | -36.8% | -26.1% | 0.70 | -20.4% | -15.1% | -13.0% | 0.74 | -3% | +67% | +3% | 76 / 112 / 183% |
| 2.0 | +32.9% | 33.7% | 1.03 | 1.09 | -48.8% | -33.7% | 0.67 | -26.8% | -20.3% | -17.3% | 0.99 | -5% | +91% | +3% | 100 / 150 / 277% |
| k=1, no straddle | +16.0% | 16.5% | 0.99 | 1.02 | -21.7% | -17.9% | 0.74 | -13.8% | -8.8% | -8.7% | 0.44 | -2% | +38% | +4% | 45 / 69 / 99% |

Line A (k=1, TLT as futures): CAGR 17.9%, Sharpe 1.08, maxDD -24.7%,
usage median 49%, above 80% in 10 months, above 100% in one (late 2008,
106%). Yearly: 2007 +15, 2008 -1, 2009 +13, 2010 +16, 2011 +26, 2012 +24,
2013 +36, 2014 +5, 2015 0, 2016 +16, 2017 +26, 2018 -3, 2019 +11, 2020
+44, 2021 +5, 2022 +3, 2023 +36, 2024 +26, 2025 +26, 2026 +45. Crises:
2008 -1% (SPY -36), Aug 2011 +14%, Feb 2018 -7%, Q4 2018 -8%, Covid -13%
(SPY -23), 2022 +4% (SPY -19), Apr 2025 +2%.
Line B (k=1.25): CAGR 21.8%, Sharpe 1.06, maxDD -30.7%, usage median 61%,
above 100% in 12 months (max 139%): the 20% line, needing about 40% of
the account posted in the worst cycle. Reg-T account (no portfolio
margin): momentum 45%, book 0.75x, TLT 22% as futures, straddle 45%
gives 9.1%/yr, Sharpe 1.03, maxDD -13.1%, usage max 71%.

Sharpe and Calmar are flat in k (1.03-1.18 and 0.67-0.79), so the only
choice is the drawdown: k=1 for a quarter, k=1.25 for 30% with cash on
call, k=0.75 for under 20%. The straddle adds 2 points of CAGR and 0.09
of Sharpe at k=1 for 3 points of drawdown. Everything above the Reg-T line
needs a portfolio-margin account ($250k and up is comfortable).

### Critical review of the combined book (`results/critique.txt`)

`scripts/run_critique.py`, on line A (k=1: momentum 75%, book 3.75x, TLT
38%, straddle 75%; CAGR 17.9%, Sharpe 1.08, maxDD -24.7%).

**Attribution** (each sleeve alone at its weight, and the combo without it):

| sleeve | alone: CAGR / Sharpe / maxDD | combo without it: CAGR / Sharpe / maxDD |
|---|---|---|
| momentum 75% | +8.7% / 0.66 / -21.9% | +10.2% / 1.04 / -15.9% |
| regime book 3.75x | +7.3% / 0.84 / -20.5% | +11.8% / 0.84 / -20.1% |
| TLT 38% (200d) | +2.6% / 0.63 / -9.0% | +16.5% / 1.00 / -28.4% |
| TLT straddle 75% | +3.4% / 1.33 / -6.3% | +16.0% / 0.99 / -21.7% |

Cash yield is 1.9 of the 17.9 points. Momentum is the return engine and
the lowest-Sharpe sleeve; the book is most of the complexity for 6 points
of CAGR and 0.24 of Sharpe; TLT is 1.4 points and 4 points of drawdown;
the straddle 1.9 points and 0.09 of Sharpe.

**Sub-periods**: 2007-2012 16.4% / Sharpe 1.09; 2013-2019 12.0% / 0.83;
2020-2026 25.8% / 1.30; 2007-2022 14.0% / 0.93. Rolling 36-month Sharpe:
min 0.33, 10th percentile 0.61, median 0.96. The last seven years supply
a third of the headline, and 2007-2022 alone is 14%/yr at Sharpe 0.93.

**Block bootstrap** of the model's monthly returns (6-month blocks, 2000
draws): Sharpe 0.80 / 1.09 / 1.40 at the 5th / 50th / 95th percentile,
CAGR 12.4% / 18.0% / 24.4%, maxDD -27.5% / -19.5% / -14.8%. This is
sampling error only; it does not price model error.

**Sensitivity to the in-sample choices** (swap one for its plain alternative):

| change | CAGR | Sharpe | maxDD | Calmar | worst m |
|---|---|---|---|---|---|
| momentum without the 200d trend filter | +20.5% | 1.06 | -45.6% | 0.45 | -16.9% |
| TLT buy & hold instead of 200d | +17.9% | 1.05 | -24.7% | 0.72 | -14.8% |
| straddle without the IV-rank filter | +17.9% | 1.06 | -25.8% | 0.69 | -15.1% |
| book unconditional (no correlation regimes) | +9.8% | 0.55 | -59.6% | 0.16 | -23.0% |
| ES 75% instead of momentum | +17.8% | 1.17 | -43.2% | 0.41 | -15.1% |
| all four plain alternatives | +12.3% | 0.61 | -65.9% | 0.19 | -21.5% |

Two choices carry the result: the correlation regime masks on the book
(without them the book is a -60% drawdown) and the 200d trend filter on
momentum (without it the drawdown doubles). The trend filter is a
pre-existing rule, not fitted here. The correlation thresholds were
chosen on this history after looking at quartile tables; they are stable
across both halves and across the 0.60-0.85 / 0.25-0.35 grid, which
limits but does not remove the selection. The TLT and straddle filters
barely matter, which is reassuring. Replacing momentum with plain ES
keeps the Sharpe and doubles the drawdown: the momentum sleeve's value is
its trend filter, not its stock picking.

**Tail dependence**: in SPY's ten worst months the combo averages +0.1%
(SPY -10.1%). The combo's own worst months are momentum's worst months
(mean -6.9% when momentum has its ten worst), not the book's.

**What the model does not capture, in order of importance**

1. Marks between rolls are at entry IV. Intra-month drawdowns and margin
   usage in vol spikes (Oct 2008, Mar 2020) are understated; the model's
   106% peak usage was likely 150%+ at real marks and real house
   requirements, which is when brokers raise them. The +44% of 2020
   assumes the book was not cut in March.
2. The momentum universe has survivorship bias in the early years (83% of
   members priced in 2007); 2007-2012 momentum is flattered.
3. Single-name option prices are Black-Scholes at VolVue 30-day mids with
   a 5% markup on puts; real quotes on names 20-30 of the list are wider,
   and the 25-delta put skew is only approximated.
4. The index put leg is synthesised from RXM + BXMD (a residual long 25d
   call / short 30d call); it uses real prices but is not exactly one
   short 25d put.
5. Operational load: about 60-100 option tickets per month plus weekly
   hedges on 30 names and the TLT straddle. Each is small, and together
   they are a job, with slippage from working orders that the spec
   half-spreads only partly cover.
6. Search effort: dozens of books were tried in this project and this is
   the survivor. The in-sample Sharpe of a survivor overstates its live
   Sharpe even when each piece is economically motivated.

A realistic live expectation for line A is therefore CAGR 12-14% at Sharpe
0.7-0.9 with a 30% drawdown, with the same sign in crises (flat 2008, flat
2022), not the 17.9% / 1.08 / -25% of the table. The 20% line (k=1.25)
is then 15-17% at a 35% drawdown with a margin call in the worst cycle.

### Vol-path marks, vol targeting and a circuit breaker (`results/volpath*.csv`)

`scripts/run_volpath.py`; engine knob `vol_path_marks=True` (every
single-name and model leg is marked, and delta-hedged, at its entry IV
times the VolVue call- or put-panel IV of the day over the IV at entry,
strikes fixed; NaN days fall back to entry IV); `tlt_option_leg(vol_path=True)`
does the same for the TLT straddle. Index legs were already real Cboe
prices.

| sleeve, 1x ex cash | entry-IV marks: CAGR / Sharpe / maxDD / worst m | vol-path marks: CAGR / Sharpe / maxDD / worst m |
|---|---|---|
| put-wing (corr-hi) | +0.55% / 0.35 / -5.8% / -3.4% | +0.47% / 0.27 / -5.6% / -4.1% |
| call dispersion (corr-lo) | +0.35% / 0.30 / -4.0% / -1.6% | +0.32% / 0.24 / -3.8% / -1.9% |
| event selling | +0.56% / 0.59 / -3.9% / -1.1% | +0.56% / 0.56 / -3.5% / -1.3% |
| TLT short straddle (IV rank > 50%) | +1.93% / 0.68 / -7.2% / -4.0% | +1.82% / 0.63 / -7.9% / -4.8% |
| **line A (k=1)** | **+17.9% / 1.08 / -24.7% / -13.8%** | **+17.3% / 1.04 / -24.4% / -14.9%** |

The change is small because the book's large short-vol exposure (the
SPY put) was already marked at real prices, and its single-name legs are
long options whose marks rise in a selloff; only the small short event
straddles and the TLT straddle lose a little. The 2020 line goes from
+44% to +41%, the Covid window from -13% to -10%. The margin path is not
recomputed intraday (requirements are taken at cycle entry), so the
peak-usage caveat from the critique stands.

Vol targeting (k = target / EWMA-63d realised vol of the book, capped,
set each cycle) and a drawdown circuit breaker (halve exposure while
below the peak by x), on the vol-path book:

| rule | CAGR | vol | Sharpe | Sortino | maxDD | Calmar | worst m | worst 12m | 2008 | 2020 | 2022 | PM usage med / max | k med / min / max |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| none (line A) | +17.3% | 16.9% | 1.04 | 1.11 | -24.4% | 0.71 | -14.9% | -9.5% | -4% | +41% | +2% | 49 / 105% | 1 / 1 / 1 |
| vol target 12%, cap 1.5x | +14.1% | 13.3% | 1.07 | 1.14 | -20.5% | 0.69 | -12.9% | -9.4% | -3% | +20% | +3% | 35 / 98% | 0.82 / 0.39 / 1.50 |
| vol target 15%, cap 1.5x | +15.5% | 14.8% | 1.05 | 1.12 | -23.0% | 0.67 | -14.4% | -10.8% | -3% | +22% | +3% | 39 / 102% | 0.91 / 0.43 / 1.50 |
| vol target 15%, cap 2x | +15.5% | 14.8% | 1.06 | 1.13 | -23.0% | 0.68 | -14.4% | -10.8% | -3% | +22% | +3% | 39 / 102% | 0.91 / 0.43 / 1.92 |
| vol target 18%, cap 2x | +16.8% | 16.2% | 1.05 | 1.12 | -25.6% | 0.65 | -15.7% | -12.2% | -4% | +24% | +3% | 42 / 113% | 1.00 / 0.48 / 2.00 |
| vol target 20%, cap 2.5x | +17.6% | 17.1% | 1.04 | 1.12 | -27.3% | 0.64 | -16.6% | -13.0% | -4% | +25% | +3% | 44 / 120% | 1.04 / 0.50 / 2.22 |
| breaker: x0.5 below -20% | +17.3% | 16.9% | 1.04 | 1.11 | -24.4% | 0.71 | -14.9% | -9.5% | -4% | +41% | +2% | 49 / 105% | never fired |
| breaker: x0.5 below -15% | +15.6% | 16.5% | 0.97 | 1.00 | -24.4% | 0.64 | -14.9% | -10.8% | -4% | +31% | +2% | 46 / 105% | 1 / 0.5 / 1 |
| breaker: x0.5 below -10% | +12.8% | 14.8% | 0.90 | 0.94 | -27.5% | 0.47 | -11.6% | -10.4% | -7% | +26% | +1% | 31 / 105% | 1 / 0.5 / 1 |

Neither helps. Vol targeting keeps the Sharpe (1.04-1.07) but lowers
the Calmar, because this book's best months come right after vol spikes
(the put wing and the straddle earn the post-spike decay and momentum
re-enters on the trend signal), which is exactly when a trailing-vol rule
has cut exposure in half: 2020 falls from +41% to +20-25%. The
drawdown breaker never fires at 20% (the daily drawdown touched 24% only
once, and the month-end path did not reach 20%), and at 15% or 10% it
halves the recovery and lowers the Sharpe. The book's drawdowns are short
and V-shaped, which is the one shape these rules penalise. The right
way to cut this book's drawdown remains a smaller k, which keeps the
Calmar at 0.7-0.8, or fewer stocks in the momentum sleeve.

### Trend-filtered sector ETFs instead of the 10 stocks (`results/sector_etf*_VOLVUE.csv`)

`scripts/run_sector_etf.py`. Nine SPDR sector ETFs (XLK, XLF, XLV, XLY,
XLP, XLE, XLI, XLB, XLU; 2004+), fixed notional per third-Friday cycle,
2 bp per side, 15% trailing stop per ETF (exit next close, cash until the
next cycle). Baskets: top-3 or top-4 by 12-1 return while SPY is above its
200d; top-3 among sectors above their own 200d; all sectors above their
own 200d equal-weight; top-3 with no filter.

| equity sleeve alone, 100% of equity with cash | CAGR | vol | Sharpe | Sortino | maxDD | Calmar | worst m | worst 12m | beta | 2008 | 2020 | 2022 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 10-stock momentum, trend + trail 15% | +10.6% | 19.4% | 0.63 | 0.60 | -28.8% | 0.37 | -19.1% | -23.3% | 0.63 | -18% | +13% | -3% |
| ES | +10.9% | 15.4% | 0.76 | 0.67 | -55.2% | 0.20 | -16.5% | -43.4% | 1.00 | -37% | +18% | -18% |
| sector mom top 3, SPY > 200d, trail 15% | +10.0% | 11.5% | 0.89 | 0.75 | -21.2% | 0.47 | -11.9% | -13.4% | 0.45 | -2% | +15% | +1% |
| sector mom top 4, SPY > 200d, trail 15% | +9.6% | 11.1% | 0.89 | 0.73 | -20.8% | 0.46 | -11.6% | -12.0% | 0.45 | -3% | +9% | 0% |
| sector mom top 3, own 200d + SPY > 200d | +9.6% | 11.4% | 0.87 | 0.71 | -21.7% | 0.44 | -11.9% | -13.9% | 0.44 | -2% | +15% | +5% |
| sector mom top 3, own 200d only | +10.4% | 13.8% | 0.79 | 0.66 | -29.9% | 0.35 | -15.5% | -26.5% | 0.67 | -23% | +20% | +1% |
| all sectors above own 200d, equal weight | +9.9% | 13.1% | 0.79 | 0.66 | -31.7% | 0.31 | -15.5% | -27.4% | 0.67 | -24% | +13% | -10% |
| sector mom top 3, no filter | +12.9% | 14.9% | 0.89 | 0.80 | -47.9% | 0.27 | -13.3% | -37.9% | 0.77 | -23% | +41% | +8% |

The sector basket earns what the 10 stocks earn at 60% of the vol and
half the worst month; the SPY 200d filter is again the ingredient that
removes 2008. Cycle-P&L correlation with the 10-stock sleeve 0.68, with
the book -0.06, with TLT -0.23.

Combined book, vol-path marks, k=1 (equity sleeve w + book 3.75x + TLT 38% as futures + straddle 75%; PM: stocks 25%, ETFs 15%, TLT 4%, straddle 10.5%, book at its cycle stress x1.5):

| equity sleeve | w | CAGR | vol | Sharpe | Sortino | maxDD | Calmar | worst m | worst 12m | beta | 2008 | 2020 | 2022 | PM med / max |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 10 stocks (line A) | 75% | +17.4% | 16.9% | 1.04 | 1.11 | -24.6% | 0.71 | -14.7% | -9.4% | 0.42 | -5% | +44% | +2% | 39 / 98% |
| 10 stocks | 100% | +19.5% | 20.9% | 0.97 | 1.02 | -29.2% | 0.67 | -18.1% | -13.8% | 0.58 | -10% | +47% | +1% | 42 / 104% |
| **sector mom top 3** | **75%** | +16.7% | 12.7% | 1.28 | 1.36 | -22.0% | 0.76 | -14.7% | -6.3% | 0.29 | +7% | +45% | +5% | 35 / 79% |
| **sector mom top 3** | **100%** | +18.9% | 14.6% | 1.26 | 1.31 | -25.6% | 0.74 | -14.7% | -8.3% | 0.40 | +6% | +49% | +5% | 37 / 79% |
| sector mom top 4 | 100% | +18.5% | 14.3% | 1.26 | 1.31 | -28.6% | 0.65 | -14.7% | -10.0% | 0.41 | +5% | +41% | +4% | 37 / 79% |
| sector mom top 3 + own 200d | 100% | +18.5% | 14.5% | 1.24 | 1.28 | -25.6% | 0.72 | -14.7% | -8.3% | 0.39 | +6% | +49% | +9% | 37 / 79% |
| all sectors above own 200d | 100% | +18.6% | 15.8% | 1.16 | 1.08 | -37.1% | 0.50 | -16.8% | -28.1% | 0.62 | -18% | +47% | -7% | 44 / 79% |
| ES | 100% | +19.4% | 17.9% | 1.10 | 1.06 | -53.8% | 0.36 | -19.5% | -42.9% | 0.95 | -31% | +49% | -15% | 37 / 85% |

Ladder with sector top 3 at 100%: k=0.75 14.5% / Sharpe 1.30 / maxDD
-19.2% / PM max 60%; k=1 18.9% / 1.26 / -25.6% / 79%; k=1.25 23.3% / 1.24
/ -32.0% / 99%; k=1.5 27.6% / 1.22 / -38.4% / 119%. Yearly at k=1: 2007
+13, 2008 +6, 2009 +24, 2010 +18, 2011 +18, 2012 +12, 2013 +42, 2014 +10,
2015 -3, 2016 +9, 2017 +32, 2018 0, 2019 +19, 2020 +49, 2021 +35, 2022
+5, 2023 +32, 2024 +19, 2025 +12, 2026 +32.

The swap raises the book's Sharpe from 1.04 to 1.26 at the same CAGR and
Calmar, halves the worst 12 months, turns 2008 positive, cuts the peak
margin from 98% to 79% so k=1.25 now survives without a cash call, and
replaces 10 stock tickets and 10 stops with 3 ETFs. The sector-mom
variants (top 3, top 4, with or without the own-trend condition) are
within 0.04 Sharpe of each other, so the choice of 3 is not what drives
it; the SPY filter and the sector diversification are.

### Critical review of the sector-ETF combo (`results/critique2.txt`)

`scripts/run_critique2.py`, line S (sector top-3 100% + book 3.75x + TLT
38% + straddle 75%, vol-path marks): CAGR 18.9%, Sharpe 1.26, maxDD
-25.6%, Calmar 0.74.

| sleeve | alone: CAGR / Sharpe / maxDD | combo without it: CAGR / Sharpe / maxDD / Calmar |
|---|---|---|
| sector basket 100% | +10.0% / 0.89 / -21.2% | +9.8% / 0.93 / -19.2% / 0.51 |
| regime book 3.75x | +6.8% / 0.73 / -22.6% | +13.1% / 1.07 / -20.8% / 0.63 |
| TLT 38% (200d) | +2.6% / 0.63 / -9.0% | +17.5% / 1.18 / -25.0% / 0.70 |
| TLT straddle 75% | +3.4% / 1.33 / -6.3% | +17.0% / 1.17 / -20.1% / 0.85 |

Cash yield is 1.9 of the 18.9 points. Sub-periods: 2007-2012 16.5% /
Sharpe 1.01; 2013-2019 14.4% / 1.21; 2020-2026 25.9% / 1.55; 2007-2022
17.4% / 1.16; 2023-2026 25.7% / 1.72. Rolling 36-month Sharpe: min 0.44,
10th percentile 0.83, median 1.26, four months below 0.5 (the 10-stock
version had six and a 10th percentile of 0.61). Bootstrap (6-month
blocks): Sharpe 0.96 / 1.27 / 1.60, CAGR 14.0% / 18.8% / 23.8%, maxDD
-23.9% / -16.6% / -13.0% at 5 / 50 / 95.

| change | CAGR | Sharpe | maxDD | Calmar | worst m |
|---|---|---|---|---|---|
| sector basket without the SPY 200d filter | +21.8% | 1.21 | -50.5% | 0.43 | -15.4% |
| sector top 4 instead of 3 | +18.5% | 1.26 | -28.6% | 0.65 | -14.7% |
| sector top 3 + own 200d | +18.5% | 1.24 | -25.6% | 0.72 | -14.7% |
| book unconditional (no correlation regimes) | +11.2% | 0.62 | -55.8% | 0.20 | -24.2% |
| TLT buy & hold instead of 200d | +18.8% | 1.22 | -25.6% | 0.73 | -14.7% |
| straddle without IV-rank filter | +18.8% | 1.23 | -25.7% | 0.73 | -14.7% |
| ES 100% instead of the sector basket | +19.4% | 1.10 | -53.8% | 0.36 | -19.5% |
| all plain alternatives | +13.9% | 0.68 | -62.5% | 0.22 | -21.8% |

Tails: in SPY's ten worst months the combo averages +0.6%. The combo's
five worst months and their causes: 2008-11 -14.7% (book -15.5%, TLT
+5.1%), 2020-02 -13.0% (basket -4.4%, book -3.5%), 2010-05 -10.1%
(basket -7.3%), 2015-08 -8.8% (basket -4.1%), 2018-10 -8.7% (basket
-5.1%). The worst month is the book's (Nov 2008, with the honest lagged
signal the put wing was on through the Nov 20 low); the next four are
the basket's, each a month when SPY was still above its 200d at entry.

What changed versus the 10-stock review: the result is more stable
(sub-period Sharpes 1.0-1.5 instead of 0.8-1.3, bootstrap 5th percentile
0.96 instead of 0.80) and less dependent on the equity sleeve's
particulars (top 3 vs 4, own-trend or not: within 0.04 Sharpe). What did
not change: the two load-bearing choices are still the SPY trend filter
(without it the drawdown doubles) and the correlation regimes on the
book (without them the book is a -56% drawdown), and 2023-2026 is still
the best stretch. The sector basket removes the survivorship-bias
concern (ETF prices are complete) and most of the execution concern on
the equity leg; the remaining unverified assumptions are the single-name
option fills, intraday margin in a vol spike, and the in-sample origin of
the correlation thresholds. Realistic live expectation for line S: CAGR
14-16% at Sharpe 0.9-1.1 with a drawdown near 25-30%.

### Institutional execution on the sector-ETF combo (`results/inst_combo_VOLVUE.csv`)

`scripts/run_inst_combo.py`. The regime book sleeves and the TLT straddle
re-run with vol-path marks under: retail (tastytrade: spec half-spreads,
capped commissions, 1 bp hedges), institutional 1.5% flat half-spread on
single-name legs (0.3% index, 0.5 bp hedges, no commissions),
institutional 0.75% flat, and zero. ETF legs already pay 2 bp.

| cost model | book 1x ex cash: CAGR / Sharpe | straddle 1x: CAGR / Sharpe | combo k=1: CAGR / vol / Sharpe / Sortino / maxDD / Calmar / worst m / worst 12m | combo k=1.25: CAGR / maxDD / Calmar |
|---|---|---|---|---|
| retail (tastytrade) | +1.25% / 0.54 | +1.82% / 0.63 | +18.7% / 14.6% / 1.25 / 1.28 / -25.4% / 0.74 / -14.9% / -8.4% | +23.0% / -31.7% / 0.73 |
| institutional 1.5% flat | +1.48% / 0.65 | +1.85% / 0.64 | +20.0% / 14.6% / 1.33 / 1.38 / -25.2% / 0.79 / -14.5% / -7.4% | +24.8% / -31.5% / 0.78 |
| institutional 0.75% flat | +1.64% / 0.72 | +1.96% / 0.68 | +21.1% / 14.5% / 1.39 / 1.45 / -25.2% / 0.84 / -14.2% / -6.7% | +26.2% / -31.4% / 0.83 |
| zero | +1.84% / 0.82 | +2.10% / 0.74 | +22.6% / 14.5% / 1.48 / 1.56 / -25.0% / 0.90 / -13.8% / -5.7% | +28.0% / -31.3% / 0.90 |

Institutional costs add 1.3-2.4 points of CAGR and 0.08-0.14 of Sharpe
at k=1, all of it through the book (3.75x of a sleeve whose retail cost
is about 0.4%/yr per turn) and a little through the straddle; the
max drawdown does not move because it is the Nov 2008 and Feb 2020
months, which are P&L, not cost. Calmar rises from 0.74 to 0.79-0.84
because the numerator rises. Not modelled, and larger than the spread
saving: a prime-broker margin model would lower the book's requirement
and let k rise, and institutional desks can work single-name fills in
stress that a retail account cannot. Also not modelled: the costs above
assume mid-based fills on normal days for both; the institutional
advantage is mainly in stress months, which is where the model already
charges double spreads on dip fills only.

### The combo without the sector sleeve (`results/profile_nosector.txt`)

`scripts/run_profile_nosector.py`. Book 3.75x + TLT(200d) 38% + TLT
straddle 75% at k=1, scaled; no equity sleeve. Retail costs, vol-path
marks, cash yield; PM usage = book stress x1.5 + TLT 4% + straddle 10.5%.

| | k=1 | k=1.5 | k=2 | k=2.5 |
|---|---|---|---|---|
| CAGR | +9.8% | +13.7% | +17.6% | +21.4% |
| vol | 10.6% | 15.8% | 21.1% | 26.5% |
| Sharpe / Sortino | 0.93 / 1.12 | 0.89 / 1.07 | 0.87 / 1.06 | 0.86 / 1.07 |
| maxDD daily / month-end | -19.2% / -14.7% | -27.5% / -21.6% | -35.0% / -28.1% | -41.9% / -34.3% |
| Calmar | 0.51 | 0.50 | 0.50 | 0.51 |
| worst month / 12m | -14.7% / -9.2% | -21.6% / -13.7% | -28.1% / -18.1% | -34.3% / -22.5% |
| CVaR95 monthly | -5.5% | -8.1% | -10.8% | -13.4% |
| skew / positive months / longest DD | +0.64 / 60% / 833 d | +0.73 / 60% / 897 d | +0.82 / 59% / 938 d | +0.90 / 59% / 938 d |
| beta / corr / down-beta to SPY | -0.05 / -0.07 / -0.07 | -0.08 / -0.07 / -0.11 | -0.10 / -0.07 / -0.15 | -0.13 / -0.08 / -0.20 |
| PM usage median / peak | 34% / 79% | 52% / 119% | 69% / 159% | 86% / 199% |

Yearly at k=1: 2007 +13, 2008 +11, 2009 +2, 2010 +12, 2011 +26, 2012 +8,
2013 +1, 2014 +10, 2015 +1, 2016 +6, 2017 +17, 2018 +1, 2019 +2, 2020
+31, 2021 +6, 2022 +6, 2023 +13, 2024 +4, 2025 +8, 2026 +19. Monthly
behaviour at k=1: SPY up months +0.7% (61% hit), SPY down months +1.1%
(59% hit), SPY down more than 5% +1.6%, SPY more than 10% below its high
+1.5%/month, more than 20% below +1.3%; up-capture 0.20, down-capture
-0.29 (it makes money when SPY falls).

| SPY drawdown | SPY | no-sector book | worst point in window |
|---|---|---|---|
| GFC, Oct 2007 - Mar 2009 | -55% | +15% | -3% |
| flash crash 2010 | -16% | +4% | -2% |
| 2011 | -19% | +23% | -1% |
| 2015-16 | -13% | +3% | -9% |
| Q4 2018 | -19% | +5% | -2% |
| Covid 2020 | -34% | +1% | -10% |
| 2022 | -24% | +7% | -2% |
| 2025 tariffs | -19% | -3% | -5% |

Without the equity sleeve the book is a crisis-alpha vehicle: positive
in every SPY drawdown episode but 2025, zero beta, positive skew, but
its return comes in lumps (2011, 2020, 2026) around long flat years
(2009, 2013, 2015, 2018-19: +1 to +2%), so the drawdowns are long
(833 days) rather than deep, and the Sharpe is 0.9 instead of 1.26. It
is what the sector sleeve is diversifying, not a standalone replacement:
at matched vol (k=1.5, 15.8%) it earns 13.7% against the full combo's
18.9% at 14.6% vol.

### Luck or edge? (`results/luck.txt`)

`scripts/run_luck.py`, on line S (k=1). Monthly t-statistic of the excess
return: 5.1 over 236 months.

**Placebo regimes** (same on-fraction, random months, 2000 draws; cycle
P&L Sharpe, 1x, ex cash): the correlation-gated book 0.74 vs a placebo
median of 0.13 and 95th percentile 0.42 (p < 0.001; with 6-cycle blocks
permuted to keep the regimes' persistence, median 0.18, 95th 0.49,
p = 0.002). The SPY 200d filter on the sector basket: 1.03 vs placebo
median 0.66, 95th 0.85 (p = 0.001; the unfiltered basket is 0.75). The
TLT 200d filter: 0.56 vs placebo 0.17, 95th 0.37 (p = 0.001; buy and
hold 0.21). The TLT straddle's IV-rank filter: 0.28 vs placebo median
0.38 (p = 0.76): the filter has no information, the always-on straddle
has the higher ex-cash Sharpe (0.50), and its apparent benefit in the
with-cash tables was only the halved exposure. Use the straddle without
the filter (the combo is unchanged: 18.8% / 1.23 vs 18.9% / 1.26).

**Trimming**: without the best 3 / 5 / 10 / 20 months the combo is 16.6%
/ 15.5% / 13.4% / 9.7% CAGR at Sharpe 1.19 / 1.15 / 1.03 / 0.81; without
2020 it is 17.4% / 1.24; without 2020, 2013 and 2026 it is 15.0% / 1.09;
without 2023-2026 it is 17.4% / 1.16. No single stretch carries it.

**Deflated Sharpe** (Bailey and Lopez de Prado) for a search of N
strategies over 236 months: the hurdle Sharpe that the best of N noise
strategies would reach is 0.36 (N=10), 0.57 (N=100), 0.73 (N=1000); the
probability that the observed 1.26 exceeds it is 0.997 at N=100 and
0.984 at N=1000. This project tried on the order of 100 distinct books.

**The premia behind each sleeve are documented, not discovered here**:
time-series momentum / trend following in equities and bonds (the 200d
rule), cross-sectional sector momentum, the index-versus-single-name
correlation risk premium (the reason index options are rich relative to
single names), the earnings-announcement volatility premium (event
selling), and the Treasury variance risk premium (the TLT straddle).
Sleeve Sharpes at 1x ex cash: sector trend 0.77 (t = 3.4), book 0.67
(t = 3.0), TLT trend 0.26 (t = 1.2), straddle 0.64 (t = 2.8). The
combination's Sharpe of 1.26 comes from their low correlation, which is
structural (trend, correlation premium, duration, bond vol are different
risks), not from a parameter.

**What is still path-dependent**: the edge is concentrated in correlation
spikes (2008, 2011, 2020) and the calm years in between earn 12-14% at
Sharpe 0.8-1.2 (2013-2019); the TLT leg had a 2007-2020 bond bull behind
it and its 2022 escape is one event; the correlation thresholds were set
on this sample (they survive both halves and the placebo, which is the
strongest evidence available short of live data); and the vol-selling
pieces were tested through two vol regimes only. Verdict: the sources
are edges with long records, the gates add information beyond chance at
p < 0.01, and the result survives trimming and the multiple-testing
hurdle; the size of the edge is overstated by the search, the
in-sample thresholds and the model's fills, which is why the realistic
expectation is two-thirds of the table.

### Making the dispersion sleeve more defensive (`results/defensive*.csv`, `results/defensive.txt`)

`scripts/run_defensive.py`: production settings (vol-path marks, the
smoothed and lagged gates, third-Friday cycle, realistic retail costs,
split hedge), complete cycles 2007-02 .. 2026-11-20. The sleeve is PW + CO
+ EV at 3.75x with cash on equity, compounded per cycle as on the site.
The book is DefensiveBook at k=1. The base put wing reproduces the
production leg to the dollar ($92,637 vs $92,638 at 2026-11-20). New
engine knobs: `index_notional_mode="gamma"`,
`single_put_short_delta` / `single_put_wing_iv_mult`,
`straddle_wing_delta`, and `iv_budget` (with `_floor`, `_cap` and
`_threshold`).

**Leg weighting, the theory.** The strike rule fixes d1 at the delta's
z-score, so per $ of notional at a given delta: vol-point vega is
phi(z)·sqrt(T) for every underlying, dollar gamma is phi(z)/(IV·sqrt(T)),
and theta scales with IV. Notional matching at equal delta (production)
is therefore already **vega-neutral**. Gamma-neutral needs index notional
× IV_index_leg / IV_single (0.6-0.85, highest in the high-correlation
months the put wing trades). The engine's `index_notional_mode="vega"`
(single IV / index IV, the "vega-matched ~1.5x" row of the vega-tilt
table) is really a theta / premium match.

| sleeve variant (3.75x) | CAGR | vol | Sharpe | maxDD | worst month | worst 12m | 2008 | 2020 | Sharpe 07-16 / 17-26 | book Sharpe / maxDD / worst m |
|---|---|---|---|---|---|---|---|---|---|---|
| **production** (index notional = vega-neutral) | 6.8% | 9.6% | 0.73 | -22.6% | -17.9% | -14.7% | -1% | +16% | 0.55 / 0.94 | 1.10 / -25.1% / -14.9% |
| PW index x1.5 (theta match) | 8.7% | 11.2% | 0.80 | -26.8% | -17.2% | -15.5% | -2% | +34% | 0.64 / 0.98 | 1.15 / -26.8% / -14.2% |
| PW gamma-neutral index | 6.3% | 9.7% | 0.68 | -21.8% | -18.3% | -14.6% | -5% | +12% | 0.48 / 0.91 | 1.07 / -25.1% / -15.3% |
| PW index x0.75 | 5.8% | 9.3% | 0.66 | -21.6% | -18.4% | -14.5% | -1% | +8% | 0.47 / 0.87 | 1.05 / -25.1% / -15.4% |
| PW 25/10 single-name put spreads | 5.5% | 9.3% | 0.62 | -24.0% | -14.8% | -17.7% | -9% | +24% | 0.48 / 0.75 | 1.00 / -31.0% / -13.4% |
| PW 25/5 single-name put spreads | 5.7% | 9.2% | 0.64 | -22.7% | -16.2% | -16.7% | -7% | +21% | 0.50 / 0.79 | 1.02 / -29.8% / -13.1% |
| PW 25/10 spreads + long SPY 10d put | 1.1% | 10.5% | 0.16 | -34.5% | -28.1% | -28.9% | -23% | +10% | -0.12 / 0.51 | 0.71 / -35.6% / -25.4% |
| PW base at x0.67 (same average size as IV sizing) | 6.3% | 8.2% | 0.78 | -17.0% | -13.3% | -10.0% | +1% | +12% | 0.66 / 0.91 | 1.11 / -25.1% / -13.1% |
| **PW entry-IV sizing** (x clip(2y median SPY IV / IV, 0.25, 1), mean 0.67) | 6.2% | 7.7% | 0.82 | -15.2% | -8.3% | -8.1% | +6% | +7% | 0.79 / 0.86 | 1.11 / -25.1% / -13.1% |
| PW entry-IV sizing, floor 0.5 | 6.2% | 8.0% | 0.79 | -15.4% | -10.9% | -8.2% | +3% | +10% | 0.71 / 0.88 | 1.11 / -25.1% / -13.1% |
| PW cut only above 2x median IV (fitted, mean 0.89) | 6.9% | 8.7% | 0.81 | -15.8% | -8.3% | -8.7% | +10% | +8% | 0.75 / 0.87 | 1.13 / -25.1% / -13.1% |
| EV iron fly, 20d wings | 3.0% | 9.0% | 0.37 | -22.5% | -19.4% | -18.8% | -7% | +8% | 0.17 / 0.61 | 0.88 / -21.9% / -16.4% |
| EV iron fly, 10d wings | 4.7% | 9.1% | 0.55 | -21.7% | -18.1% | -15.6% | -2% | +12% | 0.37 / 0.76 | 0.98 / -22.1% / -15.1% |
| **EV off in corr-lo months** | 7.3% | 9.3% | 0.80 | -22.6% | -17.9% | -14.7% | -1% | +21% | 0.50 / 1.16 | 1.15 / -21.7% / -14.9% |
| **PW entry-IV sizing + EV off in corr-lo** | 6.7% | 7.3% | 0.92 | -12.3% | -8.3% | -5.0% | +6% | +12% | 0.73 / 1.11 | 1.17 / -21.7% / -10.6% |
| PW cut above 2x median IV + EV off in corr-lo (fitted) | 7.3% | 8.3% | 0.89 | -12.3% | -8.3% | -4.5% | +10% | +12% | 0.69 / 1.11 | 1.18 / -21.7% / -10.5% |

Book CAGR: production 17.1%, entry-IV sizing 16.4%, the two combinations
17.0% and 17.7%. Full columns (CVaR, Covid and 2025 windows, each wing
alone) are in `results/defensive.txt`.

What it says:

* **Leg weighting does not make the put wing defensive.** Shrinking the
  index leg toward gamma-neutral lowers the mean and the Sharpe and
  leaves the drawdown where it is (-21.8% vs -22.6%). The worst cycle is
  not the crash: it is the one entered on 2008-11-21, the day after the
  low. The long single-name puts were bought at peak IV and lost to the
  rebound and the vol crush (-12.1% of the sleeve), while the short index
  put lost little. More index (theta match) raises CAGR and Sharpe but
  deepens the drawdown, so it is a return lever, not a defensive one.
* **Single-name put spreads are worse.** The short index 25d put stays
  uncapped while the single-name payoff is capped at the 10d (or 5d)
  strike, so the wing turns net short the crash. The 2025 tariff window
  goes from -5% to -15%, and the book drawdown from -25% to -30/-31%.
  Buying a SPY 10d put to close that gap costs more than the wing earns.
* **Iron flies on the event straddles cost more than they save.** 20d
  wings take EV from +3.6% to -0.2%/yr. They do cut the Covid drawdown
  (book -24.9% -> -21.8%), but the book Sharpe falls to 0.88-0.98.
* **Entry-IV sizing of the put wing is the defensive lever.** Sizing it by
  the 2-year median SPY IV over IV at entry (floor 0.25, cap 1, not tuned)
  halves the worst month (-17.9% -> -8.3%) and worst 12 months (-14.7% ->
  -8.1%), and raises the sleeve Sharpe 0.73 -> 0.82. About half of that
  is just trading a third smaller. The base at the same average size
  (x0.67) has a -13.3% worst month and Sharpe 0.78; the rest is timing.
  The 11 cycles entered with SPY IV above 2x its median earned +1.2% of
  the sleeve in total, yet hold its worst (-12.1%, Nov 2008) and best
  (+9.2%, Mar 2020) cycles: high variance, no mean. The cost is 2020
  (+16% -> +7%), and the gain sits in 2007-16 (Sharpe 0.55 -> 0.79; 2017-26
  0.94 -> 0.86). Cap 1.5 changes nothing (in corr-hi months IV is almost
  always above its median); floor 0.5 keeps less of the gain.
* **Cutting only above 2x median IV** keeps the production return (6.9%
  vs 6.8%) with the same -8.3% worst month. The threshold was read off the
  cycle table above, so it is fitted, not tested.
* **EV off when the call wing is on (corr-lo)** removes the short
  single-name straddles exactly when the call wing is long single-name
  vol and idiosyncratic moves are large. Sleeve Sharpe 0.73 -> 0.80,
  Covid window -4.9% -> -3.2%, book drawdown -25.1% -> -21.7% (the Covid
  cycle was entered in corr-lo) and Calmar 0.68 -> 0.81. The evidence is
  almost all 2017-26 (Sharpe 0.94 -> 1.16). Only 11 corr-lo cycles fall in
  2007-16, where EV earned and the gate cost 0.05 of Sharpe. Treat it as
  plausible, not proven.
* **Together** (entry-IV sizing + EV gate, both untuned): sleeve Sharpe
  0.92, maxDD -12.3%, worst month -8.3%, worst 12m -5.0%, both halves
  better than production. DefensiveBook at k=1: CAGR 17.0% vs 17.1%,
  Sharpe 1.17 vs 1.10, maxDD -21.7% vs -25.1%, worst month -10.6% vs
  -14.9%, 2008 +4% vs -3%. This is a candidate for production, not yet
  adopted (`monthly_run.py` and the site are unchanged).

Caveats: 59 put-wing cycles, 11 of them at extreme IV; vol-path marks
move every strike's IV by the same ratio (no skew dynamics), which
matters for the spread and iron-fly wings; and the 10d single-name put
skew (1.10x ATM) is from one low-skew day of the live chain, with 1.05x
as the sensitivity (worse). Separately, `third_fridays` accepts a last
data date up to three days before an expiry Friday, so a run on the
Tuesday-Thursday of expiry week treats that day as the expiry. This
section therefore stops at the last complete cycle.

### A convex defensive sleeve: what pays when SPX falls (`results/convex*.csv`, `results/convex.txt`)

`scripts/run_convex.py`. The goal changes here from return to hedging: a
sleeve that rises strongly when SPX falls, with CAGR near zero or slightly
negative. Same production settings (vol-path marks, third-Friday cycle,
realistic costs), complete cycles 2007-02 .. 2026-11-20, every candidate
at 1x fixed notional ex cash. The candidates are built from the sleeve's
own parts (single-name puts, the index put from real Cboe legs, the
correlation gates) and benchmarked against two real-priced tail hedges:
PPUT (long SPX 5% OTM put, monthly) and VXTH minus the S&P 500 total
return (30-delta VIX calls). For a fair comparison each candidate is
scaled to the same cost, **3% of equity a year ex cash**; "SPY+" is 100%
SPY with the scaled hedge overlaid. SPX over the windows: GFC -55%,
Sep-Nov 2008 -39%, Covid -34%, 2022 -24%, tariffs 2025 -19%. SPY alone:
CAGR 10.2%, maxDD -55.2%, worst month -16.5%.

| hedge, scaled to 3%/yr | cost at 1x | scale | SPX down >5% months | SPX worst 10 months | GFC | Sep-Nov 2008 | Covid | 2022 | tariffs 2025 | SPY+ maxDD / worst month |
|---|---|---|---|---|---|---|---|---|---|---|
| **SPX 5% OTM put (PPUT, real prices)** | -3.1% | 1.0x | +2.4% | +3.5% | +19% | +26% | +20% | +2% | +8% | -42.8% / -9.0% |
| SPX 5% OTM put, entry-IV sizing | -2.3% | 1.3x | +2.7% | +3.8% | +14% | +18% | +21% | +4% | +8% | -46.1% / -9.3% |
| single-name 25d puts, unhedged | -3.4% | 0.9x | +3.0% | +4.1% | +15% | +16% | +20% | +6% | +8% | -44.7% / -9.6% |
| single-name 10d puts, skew 1.10x (flat, as measured Oct 2026) | -1.1% | 2.8x | +6.3% | +8.9% | +35% | +32% | +56% | +6% | +15% | -32.5% / -10.6% |
| single-name 10d puts, time-varying skew (fitted) | -2.3% | 1.3x | +2.7% | +3.8% | +13% | +14% | +25% | +1% | +7% | -46.6% / -10.8% |
| single-name 10d puts, skew 1.20x | -2.9% | 1.0x | +2.1% | +2.9% | +8% | +11% | +20% | +0% | +5% | -49.1% / -10.9% |
| single-name 25d puts, delta-hedged | -1.3% | 2.3x | +2.4% | +3.8% | +25% | +19% | +18% | +1% | +10% | -40.8% / -15.5% |
| long correlation (long idx 25d put, short single 25d puts), always | -2.3% | 1.3x | -0.7% | -1.6% | -17% | +2% | -5% | -3% | +2% | -62.4% / -18.5% |
| VIX 30d calls (VXTH, real), benchmark | -1.6% | 1.9x | +9.3% | +16.8% | +40% | +47% | +122% | -14% | +20% | -41.1% / -11.8% |

At 1x, carrying about zero: the 2:1 single-name 10d/25d backspread
(+8% in Covid, -2% in 2022), 10d puts bought only when VIX < 20 (+0.2%/yr,
but +20% in Covid and nothing in Sep-Nov 2008), and long correlation only
in corr-lo (-4% in Covid).

* **The single-name advantage is a skew artefact.** Single-name put skew
  is flat and correlation goes to 1 in a crash, so a basket of OTM
  single-name puts looks like a cheaper index put. At the 1.10x 10d skew
  measured on the live chain, it is twice as efficient as PPUT. But that
  day was unusually flat: VolVue single-name skew/ATM was 0.03, against a
  2006-2026 median of 0.15 (SPY 0.41 vs 0.52). Across the 17 names,
  10d IV / ATM = 1.045 + 0.60 x skew/ATM (correlation 0.87; new engine knob
  `single_put_skew_fit`). Priced with that history (median about 1.13x),
  the 10d basket costs 2.3%/yr at 1x instead of 1.1%, and it is less
  efficient than the real index put. The 5d rows in `results/convex.txt`
  use an uncalibrated 1.15x and are not reliable.
* **Long correlation is not crash-convex.** Weekly-hedged long index put
  vol against short single-name put vol lost in Covid and the GFC: the
  single names' realised vol rose with the index's.
* **The index put is the hedge.** Real-priced, one ticket, and it pays in
  every window, including the slow ones (2022 +2%, tariffs +8%). Sizing it
  by entry IV (a fixed premium budget) helps crashes that start from calm
  but gives up a third of the 2008 payoff. VIX calls are the most
  explosive per dollar but lose in slow bears (2022 -14%) and are not in
  the engine.

**The opposite bet, classic dispersion: long single-name OTM strangles,
short the XSP ATM straddle.** This is short correlation, the same family as
the sleeve's wings, but always on and with the index sold at the money.
The index legs are real Cboe prices: PUT minus its T-bill collateral is
the short ATM put, and BXM minus the S&P 500 TR is the short ATM call.
Monthly on the third Friday, held to expiry, at 1x notional ex cash:

| at 1x notional | carry / yr | corr SPX | SPX down >5% months | GFC | Sep-Nov 2008 | Covid | 2022 | tariffs 2025 |
|---|---|---|---|---|---|---|---|---|
| long single 25d strangles, short XSP ATM straddle, unhedged | -2.9% | +0.07 | -1.2% | -17% | -12% | -2% | -8% | -5% |
| same, delta-hedged weekly | -1.4% | -0.01 | -0.2% | -11% | -0% | +1% | -7% | -4% |
| same, vega-matched (index 0.80x), delta-hedged | -1.9% | -0.09 | +0.1% | -10% | +1% | +2% | -5% | -2% |
| single 10d strangles, vega-matched (index 0.44x), delta-hedged | -2.1% | -0.15 | +0.2% | -3% | +2% | +5% | -6% | -1% |
| *leg: short XSP ATM put (PUT, real)* | +5.9% | +0.86 | -5.7% | -40% | -38% | -31% | -15% | -17% |
| *leg: short XSP ATM call (BXM, real)* | -5.4% | -0.73 | +1.7% | +27% | +10% | +5% | +8% | +4% |
| *leg: long single 25d puts* | -3.4% | -0.82 | +3.4% | +18% | +18% | +22% | +7% | +9% |
| SPX 5% OTM put (PPUT), for reference | -3.1% | -0.66 | +2.4% | +19% | +27% | +21% | +2% | +8% |
| current dispersion wings at 1x, for reference | +1.4% | -0.07 | +0.2% | +2% | -3% | -1% | +2% | -1% |

* **It does not rise when SPX falls.** The short ATM index put is in the
  money from the first point down and lost 31-38% in Covid and Sep-Nov
  2008. The long single-name 25d puts start 5-10% out of the money (more
  when IV is high) and gained only 18-22%: correlation goes to 1 in a crash, so the stocks fall
  together and their spread does not close the gap. Correlation to SPX is
  about zero in every version, and 100% SPY with it overlaid at 3%/yr has
  a deeper drawdown (-58% to -67%) than SPY alone (-55%).
* **It does not pay for itself either.** The short ATM put earned 5.9%/yr,
  but the short ATM call cost 5.4%/yr in the 2007-2026 bull market, so the
  straddle nets about +0.5%/yr, and the single-name puts cost 3.4%/yr (the
  calls about break even). The correlation premium sits in the index's OTM
  put skew, sold when implied correlation is high. The production put wing
  does that (+1.4%/yr at 1x, about flat in crashes); an always-on ATM
  straddle does not.

**Does dispersion pay when stocks fall together?** (`scripts/run_corr_payoff.py`,
`results/corr_payoff.txt`). The intuition goes like this: in a sell-off,
realised correlation rises, more single-name puts finish deep in the money,
and index options carry an implied correlation premium. To test it, take each
third-Friday cycle 2007-2026, the sleeve's 30 names and SPY, and place 25d and
10d put strikes the way the engine does. The expiry payoffs and premiums below
are per $1 of notional on each side, before costs. "Same-move basket" means
every stock returns exactly what the index returned (correlation 1, beta 1).
So "dispersion" is what the stocks' spread adds, and "strike" is what their
further-OTM strikes (higher IV) take away.

| SPX over the cycle | cycles | realised corr | stock dispersion | names ITM at 25d | index put ITM | basket 25d puts pay | index 25d put pays | of which dispersion | of which strike | net P&L, puts | net P&L, 25/10 spreads |
|---|---|---|---|---|---|---|---|---|---|---|---|
| below -10% | 7 | 0.66 | 10.8% | 81% | 100% | 11.6% | 12.8% | +1.0 | -2.1 | -1.74% | +0.05% |
| -10% to -5% | 16 | 0.49 | 7.1% | 65% | 100% | 4.1% | 3.7% | +2.2 | -1.8 | -0.12% | -0.15% |
| -5% to -2% | 23 | 0.50 | 7.0% | 44% | 74% | 2.1% | 0.9% | +1.8 | -0.6 | +0.75% | +0.20% |
| -2% to +2% | 81 | 0.33 | 6.5% | 24% | 3% | 0.8% | 0.0% | +0.8 | -0.0 | +0.34% | +0.30% |
| +2% to +5% | 79 | 0.30 | 6.2% | 8% | 0% | 0.3% | 0.0% | +0.3 | 0.0 | -0.11% | -0.03% |
| above +5% | 31 | 0.37 | 8.8% | 4% | 0% | 0.2% | 0.0% | +0.2 | 0.0 | -0.28% | -0.21% |
| all cycles | 237 | 0.36 | 6.9% | 22% | 18% | 1.2% | 0.7% | +0.7 | -0.2 | +0.05% | +0.08% |

* **The premise holds, and it does not help.** In the 7 cycles where SPX
  fell more than 10%, realised correlation doubled and 81% of single-name
  puts finished in the money. But the index put finished in the money
  every time: averaging removes the idiosyncratic noise, and some stocks
  rise even in a crash month. In the Covid cycle every one of the 30 puts
  finished in the money, and the basket still paid 27.2% against the
  index put's 28.5%, because single-name strikes sit further out.
* **Correlation goes up, and so does dispersion.** Stocks fall together,
  not identically: the cross-sectional spread of returns rose from 6.5%
  to 10.8%. The basket's dispersion bonus is still there in a crash (+1.0),
  but the strike placement costs more (-2.1). The net P&L is uncorrelated
  with realised correlation (-0.04 for puts, +0.01 for spreads).
* **The implied correlation premium is real, and it is paid for crash
  insurance.** Index 25d puts returned 0.74 per $1 of premium, single-name
  25d puts 0.86 (spreads: 0.76 vs 0.96). The short-index side collects
  that in flat and mildly down months, and gives it back (puts) or breaks
  even (spreads) in the crash months. Index puts carry the premium because
  they are the instrument that reliably pays in a crash, so you cannot
  collect it and own the crash payoff at the same time.

**Put spreads and delta hedging, in the engine** (retail costs, real Cboe
25d index put from RXM + BXMD, XSP 10d put at 1.29x ATM IV: SPY's IV at
the engine's 10d strike on the live chain, Dec 2026, where 25d was 1.15x;
single-name 25d and 10d IVs from the time-varying skew fits). At 1x
notional, ex cash:

| at 1x notional | carry / yr | corr SPX | SPX down >5% months | GFC | Sep-Nov 2008 | Aug 2011 | Covid | 2022 | at 3%/yr: Sep-Nov 2008 / Covid, SPY+ maxDD |
|---|---|---|---|---|---|---|---|---|---|
| long single 25/10 put spreads, short XSP 25/10 spread, 1:1 | -1.2% | -0.43 | +0.6% | -0% | -2% | +3% | +3% | +3% | -6% / +9%, -57% |
| same, XSP 10d IV at 1.20x / 1.40x | -0.1% / -2.5% | -0.43 | +0.7% / +0.4% | +2% / -3% | -2% / -3% | +3% | +4% / +3% | +4% / +1% | |
| same, XSP side 0.5x | -1.6% | -0.73 | +0.9% | +3% | +2% | +3% | +3% | +4% | +5% / +6%, -52% |
| same, XSP side 1.5x | -0.7% | -0.19 | +0.2% | -3% | -7% | +2% | +4% | +1% | -30% / +17%, -70% |
| same, 1:1, high-correlation entries only | -0.4% | -0.22 | +0.3% | -3% | -1% | +1% | -0% | +1% | |
| same, 1:1, delta-hedged weekly / daily | -0.5% / -0.4% | -0.22 / -0.17 | +0.3% / +0.4% | -1% / -3% | -0% / -3% | +2% | +3% | -0% / +1% | |
| same, XSP side 0.5x, delta-hedged weekly | -0.9% | -0.34 | +0.3% | -1% | +1% | +1% | +2% | +1% | +3% / +5%, -56% |
| long single 25/10 put spreads alone | -2.0% | -0.84 | +1.2% | +6% | +7% | +3% | +3% | +5% | +11% / +4%, -49% |
| long corr with spreads: short single 25/10, long XSP 25/10, 1:1 | -1.9% | +0.47 | -0.9% | -7% | +1% | -3% | -4% | -5% | |
| textbook dispersion: long single ATM straddles, short XSP ATM straddle, delta-hedged daily | -1.6% | -0.08 | +0.5% | -12% | -3% | +6% | +4% | -2% | -5% / +7%, -66% |
| long corr: long XSP ATM straddle, short single ATM straddles, delta-hedged daily | -2.2% | +0.10 | -0.9% | +3% | +2% | -7% | -5% | -2% | +2% / -6%, -58% |
| same, XSP side 1.5x | -3.1% | -0.05 | -0.5% | +9% | +7% | -8% | -4% | +0% | +7% / -4%, -54% |
| SPX 5% OTM put (PPUT), for reference | -3.1% | -0.66 | +2.4% | +19% | +27% | +8% | +21% | +2% | +26% / +20%, -43% |

* **Put spreads make dispersion crash-neutral, not crash-positive.** Both
  sides are capped, and in a deep crash each pays its full width, so the
  net is the difference in widths. Single-name spreads are wider in % (the
  higher IV pushes the 10d strike out), which is worth a little, but you
  pay for that width up front. At 1:1 the 2008 crash cost 2%, and the
  position is mildly defensive in ordinary down months (correlation to SPX
  -0.43). Before costs the payoff study puts it at about +1%/yr. With retail
  costs on 60 single-name option legs a month, and real index prices, it is
  -0.1% to -1.2%/yr (-2.5% if the XSP 10d put costs 1.40x ATM), depending
  mostly on what that put costs. The
  model prices the index 25d put about 0.5%/yr richer than the real RXM +
  BXMD legs, so the cheaper end is more likely.
* **To make it pay in a crash you have to sell less XSP**, and then it is
  just long single-name put spreads. Those are capped at their width, a few
  percent per cycle: at the same 3%/yr cost they made +5% to +11% in
  Sep-Nov 2008, against +26% for the index put.
* **Delta hedging removes what was left of the hedge.** A delta-hedged
  book earns gamma times realised variance minus theta. The correlation
  effect is then the gap between realised and implied correlation, about
  0.1-0.2 in a crash, applied to variance, instead of the whole index
  move an unhedged put captures. Hedged, the put-spread version is flat in
  crashes (-0.4% to -0.5%/yr). Even the pure long-correlation bet (long
  XSP ATM straddle, short single-name straddles, hedged daily) made only
  +2% to +7% in Sep-Nov 2008 and lost 4-5% in Covid, when single names'
  realised vol rose faster than the index's. It pays the correlation
  premium the rest of the time (-2% to -3%/yr).

**Delta-hedging only the XSP side.** Here the long single-name 25d puts (or
25/10 spreads) stay unhedged, and only the short XSP 25d put (real RXM +
BXMD) is delta-hedged with SPY (engine `hedge_scope="index"`). The single
names keep their crash payoff, and the index side earns the variance
premium instead of the full put premium. At 1x notional, ex cash:

| at 1x notional | carry / yr | corr SPX | GFC | Sep-Nov 2008 | Covid | 2022 | tariffs 2025 |
|---|---|---|---|---|---|---|---|
| *short XSP 25d put, unhedged* | +2.3% | +0.64 | -14% | -24% | -23% | -3% | -11% |
| *short XSP 25d put, hedged daily* | +0.7% | +0.35 | -4% | -8% | -1% | -2% | -5% |
| *short XSP 25d put, hedged weekly* | +1.7% | +0.32 | -2% | -10% | -5% | +0% | -6% |
| *long single 25d puts, unhedged* | -3.2% | -0.82 | +18% | +18% | +22% | +7% | +9% |
| single puts + XSP put hedged daily, 1:1 | -2.5% | -0.66 | +14% | +11% | +22% | +5% | +4% |
| single puts + XSP put hedged weekly, 1:1 (range over the 5 hedge weekdays) | -1.0% to -2.1% | -0.6 | +16% to +24% | +8% to +12% | +18% to +22% | +4% to +10% | +1% to +4% |
| single puts + XSP put hedged weekly, XSP side 2x | +0.2% | -0.31 | +14% | -2% | +13% | +7% | -3% |
| single puts + XSP ATM put (PUT) hedged daily | -2.5% | -0.68 | +14% | +13% | +20% | +6% | +6% |
| single 25/10 spreads + XSP 25/10 spread hedged daily / weekly | -1.6% / -1.3% | -0.6 | +4% / +5% | +4% / +5% | +7% / +5% | +3% / +4% | +1% / -0% |
| SPX 5% OTM put (PPUT), for reference | -3.1% | -0.66 | +19% | +27% | +21% | +2% | +8% |

* **Hedging the XSP side works as intended, and it gives up most of the
  income.** The short put's crash loss falls from 24% to 8-10% in
  Sep-Nov 2008, and from 23% to 1-5% in Covid. But it earns +0.7%/yr
  hedged daily and +1.7%/yr hedged weekly, against +2.3% unhedged. That
  pays for a fifth to a half of the single-name puts' 3.2%/yr.
* **Hedged daily, it is no better than the index put** at the same
  3%/yr cost: SPY+ maxDD -44.6% vs -42.8%, Sep-Nov 2008 +13% vs +26%.
* **Weekly hedging earns 0.7-1.3%/yr more than daily in every five-year
  block** (2007-11, 2012-16, 2017-21, 2022-26). That is SPX's short-term
  mean reversion: a daily hedge pays for daily moves that partly reverse
  within the week. It loses more in trending crashes (Sep-Nov 2008 -10%
  vs -8%, Covid -5% vs -1%). It also depends on the hedge day: across the
  five weekday phases the cost is 1.0-2.1%/yr and the GFC payoff +16% to
  +24% (engine knob `hedge_offset`). The honest version is a staggered
  hedge, a fifth rebalanced every day, which equals the mean of the five
  phases. That is F in the sleeve table below.
* Put spreads cap the payoff again: +4-5% in Sep-Nov 2008.

The sleeve, with cash on equity and compounded per cycle:

| sleeve | CAGR | vol | maxDD | corr SPX | SPX down >5% months (hit rate) | SPX worst 10 | Sep-Nov 2008 | Covid | 2022 | Aug 2024 | tariffs 2025 | SPY+ CAGR / maxDD / worst month |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| current (dispersion wings at 3.75x) | +6.8% | 9.6% | -22.6% | -0.07 | +1.0% (56%) | +1.3% | -9.8% | -1.8% | +7.5% | -4.8% | -3.1% | 15.2% / -57.4% / -26.5% |
| A: SPX 5% OTM puts, 1x notional | -1.7% | 5.4% | -46.5% | -0.67 | +2.5% (72%) | +3.5% | +28.8% | +21.0% | +3.2% | +2.2% | +8.5% | 7.8% / -42.5% / -9.0% |
| B: puts 1x + current wings 1x | -0.3% | 5.8% | -36.3% | -0.66 | +2.7% (84%) | +3.8% | +25.7% | +20.5% | +5.0% | +0.9% | +7.4% | 9.3% / -41.7% / -9.1% |
| **C: puts 1x + defensive wings 1x** | **-0.4%** | 5.7% | -37.9% | -0.67 | **+2.7% (84%)** | +3.8% | **+26.9%** | **+21.5%** | +5.0% | +2.0% | +7.5% | 9.3% / -41.0% / -9.1% |
| D: puts 1.5x + defensive wings 1x | -2.2% | 8.1% | -57.0% | -0.68 | +3.8% (76%) | +5.3% | +42.3% | +32.1% | +6.1% | +2.9% | +11.5% | 7.8% / -34.2% / -9.0% |
| E: puts 2x + defensive wings 2x | -2.8% | 11.0% | -66.6% | -0.68 | +5.1% (84%) | +7.1% | +56.4% | +43.4% | +8.9% | +3.6% | +14.5% | 7.7% / -26.8% / -9.4% |
| F: single 25d puts + XSP 25d put hedged weekly (staggered), 1x | +0.1% | 6.2% | -35.6% | -0.69 | +3.1% (88%) | +4.8% | +9.5% | +19.6% | +8.3% | +2.3% | +2.8% | 9.5% / -42.4% / -11.3% |
| G: F at 2x | -1.9% | 12.2% | -60.8% | -0.69 | +5.9% (88%) | +9.3% | +19.2% | +39.0% | +16.1% | +4.2% | +4.9% | 8.2% / -30.5% / -10.3% |
| H: F 1x + defensive wings 1x | +1.4% | 7.0% | -29.8% | -0.64 | +3.3% (84%) | +5.1% | +7.7% | +20.2% | +10.3% | +2.0% | +1.8% | 10.9% / -41.3% / -11.0% |
| I: F 2x + defensive wings 1x | -0.6% | 12.9% | -57.8% | -0.67 | +6.2% (88%) | +9.6% | +17.4% | +39.6% | +18.1% | +3.9% | +3.8% | 9.6% / -30.8% / -10.4% |

"Defensive wings" are the put wing with entry-IV sizing, the call wing,
and event selling off in corr-lo (previous section). Yearly figures are in
`results/convex_sleeve_years_VOLVUE.csv`; C: 2008 +20%, 2009 -12%, 2021
-7%, other years between -4% and +8%.

* The current sleeve is not a hedge: overlaid on SPY it makes the drawdown
  worse (-57% vs -55%) and the worst month much worse (-26.5% vs -16.5%).
* **C does what a defensive sleeve should.** It rises in 84% of the months
  SPX falls more than 5% (+2.7% on average), gains 27% in Sep-Nov 2008 and
  21% in Covid, and costs 0.4%/yr. The wings at 1x pay for most of the
  puts' bleed without denting the crash payoff. D and E buy more
  protection at -2.2% and -2.8%/yr.
* The price is a long bleed in bull markets: the sleeve on its own falls
  38% (C) to 67% (E) peak to trough between 2009 and 2019, and 2009 is
  its worst year (puts bought after the crash are expensive). It is
  insurance: judge it with the portfolio it protects (SPY+ maxDD -41% for
  C, -27% for E, against -55%), not on its own.
* **F-I (single-name puts, XSP side hedged weekly) carry better and
  protect less in fast crashes.** H earns +1.4%/yr, with GFC +29% and
  2022 +10% (C: +26% and +5%). But it makes +8% in Sep-Nov 2008 against
  C's +27%, +2% in the 2025 tariff drop against +7.5%, and its SPY+ worst
  month is -11.0% against -9.1%. G and I match E in the GFC (+53% to +56%
  vs +48%) for 1-2%/yr less, but make a third of E's Sep-Nov 2008 payoff.
  They also need 30 single-name puts a month and a daily-tranche SPY hedge,
  where C needs one index put. For a sleeve that must rise when SPX falls
  fast, C stays ahead. H fits better if slow bear markets matter more and
  some carry is wanted.
* Implementation: SPX / XSP / SPY puts about 5% OTM on the monthly
  expiry, held to expiry and rolled on the third Friday, notional 1x the
  sleeve's equity (one SPY or XSP put is about $69k of notional, so a
  $100k sleeve holds 1-2 a month). The engine prices them off PPUT, so the index skew is in the
  prices.

### SPY + sleeve H: Calmar, and the mix that kept drawdowns within 5% (`results/sleeve_mix.txt`)

`scripts/run_sleeve_mix.py`. Each portfolio holds w in SPY (total return), k
in sleeve H and the rest in T-bills (FEDFUNDS). It is rebalanced every
third-Friday cycle, and drawdowns are on daily marks, 2007-02 .. 2026-11.
H's equity already earns cash on its collateral, so w + k <= 1 is a fully
funded account. A grid search over w (step 1%) and k (step 2%) finds the
highest CAGR under each drawdown cap. Letting the sleeve run on margin
against the SPY holding (k up to 3x) changes nothing up to a 10% cap: the
cap binds first.

| portfolio | CAGR | vol | maxDD | Calmar | Sharpe over T-bills | worst month | GFC | Covid | 2022 |
|---|---|---|---|---|---|---|---|---|---|
| T-bills | 1.7% | 0.5% | 0% | - | - | 0% | +3% | +0% | +1% |
| SPY | 10.2% | 15.5% | -55.2% | 0.18 | 0.61 | -16.5% | -55% | -34% | -25% |
| H alone | 1.4% | 7.0% | -29.8% | 0.05 | 0.00 | -6.8% | +29% | +20% | +10% |
| 100% SPY + H overlaid at 1x (margin) | 10.8% | 12.3% | -41.2% | 0.26 | 0.78 | -11.7% | -41% | -14% | -17% |
| 50% SPY + 50% H | 6.4% | 6.2% | -21.3% | 0.30 | 0.80 | -5.4% | -21% | -7% | -8% |
| **15% SPY + 30% H + 55% T-bills (maxDD <= 5%)** | **3.1%** | 2.0% | **-4.97%** | **0.63** | 0.75 | -1.6% | -1% | +1% | -0% |
| 12% SPY + 24% H + 64% T-bills (<= 4%: a 1-point buffer) | 2.8% | 1.7% | -3.95% | 0.72 | 0.75 | -1.3% | -0% | +1% | -0% |
| 30% SPY + 60% H + 10% T-bills (<= 10%) | 4.6% | 4.0% | -10.0% | 0.46 | 0.74 | -3.2% | -5% | +2% | -2% |
| 48% SPY + 52% H (<= 20%) | 6.3% | 5.9% | -19.8% | 0.32 | 0.80 | -4.9% | -20% | -6% | -7% |

* **H lifts SPY's Calmar** from 0.18 to 0.26 overlaid at 1x, to 0.30 at
  50/50, and to 0.63 in the 5% mix. It also lifts the Sharpe over T-bills
  from 0.61 to 0.75-0.80. On its own H earns slightly less than T-bills
  (1.4% vs 1.7%): it is insurance, and it pays through the mix.
* **A 5% cap leaves little room for SPY.** The binding stretch is
  Sep 2008 - Mar 2009, when SPY fell 46% and H, weak in fast crashes,
  rose only about 8-10%. So 55% sits in T-bills, and the mix earns 3.1%,
  1.5 points over T-bills, with a worst month of -1.6%.
* **The 5% mix sits on a knife edge.** One point more SPY (16%) or ten
  points more H (40%) breaks the cap. The 4% target (12% / 24% / 64%)
  leaves a buffer for 0.3%/yr.
* **Out of sample, the cap holds only if the fit saw a GFC-class crash.**
  Fitted on 2007-2016, the 15/30 mix stayed within -3.0% over 2017-2026 and
  earned 4.6%. Fitted on 2017-2026, the search picks 29% SPY + 36% H,
  which would have lost 11.2% in 2007-2016. The next crash can be worse
  than any in the sample.
* **C does the same at tight caps and worse at loose ones.** At a 4-5% cap,
  C earns the same 2.9-3.1% (with more SPY: 23% SPY + 46% C). At 10% it
  earns 4.0% against H's 4.6%, and at 20% 5.4% against 6.3%. H's carry
  pays off once the cap allows more SPY.

### 80% SPY + 20% T-bills with sleeve H, C or both on margin (`results/overlay_8020.txt`)

`scripts/run_overlay_8020.py`. The sleeve takes no capital of its own here. Its
long options are paid from the T-bills, and its short options are margined
against the SPY and T-bill holdings: r = 0.8 r_SPY + 0.2 r_cash +
k (r_H - r_cash), and the same with C (PPUT + the defensive wings) or with
both sleeves at once. The portfolio is rebalanced every third-Friday cycle,
with drawdowns on daily marks, 2007-02 .. 2026-11.

| portfolio | CAGR | vol | Sharpe over T-bills | maxDD | Calmar | worst month | worst 12 months | CVaR 95% (month) | down-month beta | SPY's 10 worst months, avg |
|---|---|---|---|---|---|---|---|---|---|---|
| 100% SPY | 10.2% | 15.5% | 0.61 | -55.2% | 0.18 | -16.5% | -43.4% | -9.8% | 1.00 | -10.1% |
| 80% SPY + 20% T-bills | 8.7% | 12.3% | 0.62 | -46.3% | 0.19 | -12.8% | -35.6% | -7.7% | 0.79 | -8.0% |
| 80/20 + H 0.5x | 9.0% | 10.4% | 0.74 | -38.7% | 0.23 | -10.5% | -29.4% | -6.3% | 0.52 | -5.3% |
| **80/20 + H 1x** | **9.1%** | **9.7%** | **0.80** | **-30.2%** | **0.30** | -8.1% | -23.5% | -5.8% | 0.26 | -2.6% |
| 80/20 + H 1.5x | 9.1% | 10.5% | 0.75 | -25.8% | 0.35 | -8.5% | -19.9% | -5.6% | -0.00 | +0.0% |
| 80/20 + H 2x | 9.0% | 12.3% | 0.64 | -29.3% | 0.31 | -9.2% | -17.9% | -6.0% | -0.26 | +2.6% |
| 80/20 + H 3x | 8.5% | 17.8% | 0.45 | -45.8% | 0.18 | -12.0% | -24.1% | -7.9% | -0.77 | +7.8% |
| 80/20 + C 0.5x | 8.2% | 10.5% | 0.66 | -38.6% | 0.21 | -7.8% | -28.4% | -6.0% | 0.49 | -5.7% |
| 80/20 + C 1x | 7.5% | 9.6% | 0.65 | -30.7% | 0.25 | -7.4% | -21.3% | -5.6% | 0.22 | -3.6% |
| 80/20 + C 1.5x | 6.7% | 9.6% | 0.57 | -24.1% | 0.28 | -7.8% | -19.0% | -5.6% | -0.05 | -1.7% |
| 80/20 + C 1.75x (highest Calmar for C) | 6.2% | 9.9% | 0.50 | -21.6% | 0.29 | -7.9% | -19.3% | -5.6% | -0.18 | -0.7% |
| 80/20 + C 2x | 5.7% | 10.4% | 0.44 | -21.5% | 0.26 | -8.1% | -19.6% | -5.6% | -0.30 | +0.2% |
| 80/20 + C 3x | 3.4% | 13.5% | 0.19 | -24.3% | 0.14 | -8.9% | -20.9% | -6.3% | -0.77 | +3.7% |
| **80/20 + H 1x + C 1x** | **7.5%** | **10.1%** | **0.62** | **-16.4%** | **0.46** | -6.9% | -11.1% | -4.5% | -0.28 | +1.5% |
| 80/20 + H 1.25x + C 0.75x | 7.9% | 10.4% | 0.63 | -17.6% | 0.45 | -6.7% | -12.2% | -4.6% | -0.28 | +1.8% |
| 80/20 + H 1x + C 0.5x | 8.4% | 9.5% | 0.74 | -22.0% | 0.38 | -6.5% | -17.1% | -4.6% | -0.02 | -0.5% |
| 80/20 + H 0.5x + C 1x (best that fits Reg-T) | 7.6% | 9.1% | 0.68 | -22.7% | 0.33 | -7.1% | -14.8% | -4.6% | -0.04 | -1.1% |
| 80/20 + H 0.75x + C 0.5x (fits Reg-T) | 8.4% | 9.2% | 0.76 | -25.7% | 0.33 | -6.7% | -18.9% | -4.7% | 0.11 | -1.8% |

| portfolio | GFC | Sep-Nov 2008 | Aug 2011 | Q4 2018 | Covid | 2022 | tariffs 2025 |
|---|---|---|---|---|---|---|---|
| 80% SPY + 20% T-bills | -46% | -32% | -14% | -16% | -27% | -20% | -15% |
| 80/20 + H 1x | -30% | -26% | -4% | -13% | -8% | -12% | -14% |
| 80/20 + H 1.5x | -21% | -23% | +1% | -12% | +2% | -7% | -13% |
| 80/20 + H 2x | -11% | -19% | +7% | -11% | +12% | -3% | -13% |
| 80/20 + C 1x | -31% | -10% | -4% | -10% | -7% | -16% | -9% |
| 80/20 + C 1.5x | -23% | +3% | +1% | -8% | +4% | -14% | -5% |
| 80/20 + C 2x | -14% | +16% | +6% | -5% | +14% | -12% | -2% |
| **80/20 + H 1x + C 1x** | **-11%** | **-2%** | **+7%** | **-8%** | **+13%** | **-7%** | **-8%** |
| 80/20 + H 0.5x + C 1x | -22% | -6% | +1% | -9% | +3% | -12% | -8% |

* **H adds return as well as protection.** At 1x it lifts the 80/20's
  CAGR from 8.7% to 9.1% while cutting vol to 9.7% and the drawdown from
  -46% to -30%. Calmar rises from 0.19 to 0.30 and Sharpe from 0.62 to
  0.80. The monthly rebalance sells the sleeve's crash gains into cheap
  SPY. Calmar peaks at 1.5-1.65x (0.35-0.36, maxDD -25%). Beyond 2x,
  H's bull-market bleed becomes the drawdown (2008-09 -> 2010-07).
* **It protects in slow and gap-free crashes, not in fast ones.** Covid
  -8% instead of -27%, 2022 -12% instead of -20%, Aug 2011 -4% instead of
  -14%. Sep-Nov 2008, Q4 2018 and the 2025 tariff drop hardly change
  (-26% vs -32%, -13% vs -16%, -14% vs -15%): there the delta-hedged short
  XSP put gives back most of what the single-name puts make. That is the
  price of H's carry; C 1x cuts Sep-Nov 2008 to -10% but earns 1.6%/yr
  less.
* The cost shows in bull years: 2009 +9.7% vs +21.0%, 2019 +16.7% vs
  +25.0%, 2023 +14.6% vs +21.8%, 2025 +7.2% vs +15.2%. It pays back in
  2008 (-16.5% vs -29.6%), 2020 (+42.5% vs +16.5%) and 2026 so far (+14.0%
  vs +2.4%).
* **Margin.** These are Reg-T estimates from the engine's legs, per cycle,
  for H at 1x (scale with k). The short legs need about 20% of the account
  at entry (median 22%, worst cycle 35%). After every underlying falls 20%
  with IV up 60%, they need about 35% (worst 59%). Hedges get no credit
  under Reg-T. Long premium paid from the T-bills averages 2.6% of the
  account a month (up to 9.5% in crises). An 80/20 account has about 60%
  of Reg-T capacity at entry (half the SPY plus the T-bills), and about 65%
  after a 20% fall. So 1x fits Reg-T even in the stress. From 1.5x the
  worst cycles would exceed it and need portfolio margin, which is much
  lower for hedged index positions.

**H against C, on the same 80/20 base.**

* **At 1x, the drawdown is the same (-30% vs -31%), but H earns 1.6%/yr
  more** (9.1% vs 7.5%). Calmar is 0.30 vs 0.25 and Sharpe 0.80 vs 0.65.
  C's PPUT costs its premium every month; H's short XSP put pays for its
  single-name puts.
* **They lose in different crashes.** C protects in the fast ones:
  Sep-Nov 2008 -10% vs -26%, the 2025 tariff drop -9% vs -14%, Q4 2018 -10%
  vs -13%. There, H's delta-hedged short XSP put gives back what the single
  names make, while C's index put just pays. H protects in the slow ones:
  2022 -12% vs -16% (-7.6% vs -14.5% for the calendar year), 2011 +6.6% vs
  +0.2%, 2015 +3.6% vs -3.0%. There, the puts expire worthless each month,
  and only H earns carry.
* **Scaling up favours C in crashes and H in Calmar.** C 2x makes money in
  Sep-Nov 2008 (+16%) and Covid (+14%), but its CAGR falls to 5.7%. C's
  best Calmar is 0.29 at 1.75x, below H's 0.36 at 1.65x. C 3x is a bad
  trade (CAGR 3.4%, Calmar 0.14).
* **Margin: C needs about 40% of H's.** At 1x, C needs 8% of the account
  at entry (worst 24%) and 9% after the -20% shock (worst 35%). It pays
  1.2%/month of long premium (worst 6.7%). So C fits Reg-T up to about
  1.75x (shock worst ~60%), and H only up to about 1x.
* **Both at once is best: Calmar 0.46, maxDD -16%** (H 1x + C 1x, which is
  F 1x + PPUT 1x + the wings 2x). The two sleeves cover each other's weak
  spot, so no crash costs more than -11%: GFC -11%, Sep-Nov 2008 -2%,
  Covid +13%, 2022 -7%, tariffs -8%. The worst 12 months are -11% (80/20
  alone: -36%), and 2008 ends at +1.7%. The price is CAGR 7.5% (vs 9.1%
  for H alone) and flat bull years: 2009 -3.7%, 2019 +9.8%, 2023 +10.4%,
  2025 +4.4%. Over a grid of 0-2x each, Calmar is at least 0.43 on the
  ridge H + C ~ 2x with H 0.75-1.25x. It falls off fast once the total goes
  above 2x, where the bleed takes over.
* **But the blend needs portfolio margin.** H 1x + C 1x needs about 28%
  of the account at entry (worst 58%) and up to 94% after the shock, which
  is above the ~65% an 80/20 Reg-T account has. The best blend that stays
  within 65% is **H 0.5x + C 1x**: CAGR 7.6%, maxDD -23%, Calmar 0.33,
  Sep-Nov 2008 -6%, worst 12 months -15%. That is better than either
  sleeve alone at 1x. H 0.75x + C 0.5x (CAGR 8.4%, maxDD -26%, Calmar
  0.33) keeps more return. The full margin grid is in
  `results/overlay_8020.txt`.

### The target portfolio: 80% SPY + 20% T-bills + H 1x + C 1x (`results/target_hc.txt`)

`scripts/run_target_hc.py`. This is the chosen target (December 2026). H 1x
+ C 1x is F 1x + PPUT 1x + the defensive wings 2x, all on the account's
notional and on portfolio margin. Two checks before trading it.

**Was 1x + 1x picked with hindsight?** Partly. Pick the H/C weights by
Calmar in one half of the history, then test them in the other:

| weights picked on | best weights there | tested on | picked weights | H 1x + C 1x | H 1x | C 1x | 80/20 alone |
|---|---|---|---|---|---|---|---|
| 2007-16 | H 1.25x + C 0.5x | 2017-26, Calmar | 0.81 | 0.82 | 0.86 | 0.66 | 0.43 |
| 2017-26 | H 0.75x + C 0.75x | 2007-16, Calmar | 0.19 | 0.22 | 0.18 | 0.14 | 0.12 |

| 5-year block, CAGR / maxDD | 2007-11 | 2012-16 | 2017-21 | 2022-26 |
|---|---|---|---|---|
| 80/20 alone | -0.0% / -46.3% | 11.4% / -10.4% | 15.1% / -27.2% | 8.4% / -19.7% |
| H 1x | 0.6% / -30.2% | 9.9% / -10.2% | 17.5% / -15.2% | 8.5% / -14.1% |
| C 1x | 0.5% / -30.7% | 7.7% / -11.8% | 14.3% / -10.3% | 7.5% / -16.5% |
| **H 1x + C 1x** | 0.7% / **-16.4%** | 6.2% / -11.8% | 15.6% / -14.1% | 7.4% / -13.8% |

* **The region is stable.** H 0.75-1.25x with C 0.5-1x is near the top
  in both halves. 1x + 1x ranks third in 2007-16 (0.22 vs 0.23). In each
  test half it does as well as or better than the weights picked in the
  other.
* **Its edge over H alone comes from one episode, the GFC.** In 2007-11
  it cut the drawdown from -30% to -16%. In 2017-26 its drawdown was -14%
  against -15% for H, at 1.5%/yr less CAGR (11.6% vs 13.0%). In 2012-16
  it made 6.2%/yr against 9.9% for H and 11.4% for 80/20. So adding C to H
  is insurance against a 2008-style fast crash, and it costs about
  1.5%/yr in ordinary years.

**What account size does it need?** Every leg was re-run with whole
contracts (100 shares an option; a name is skipped when one contract is
more than twice its target notional):

| account | CAGR | vol | Sharpe | maxDD | Calmar | 2008 | 2020 | 2022 | names held per cycle (F / PW / CO / EV) |
|---|---|---|---|---|---|---|---|---|---|
| continuous model | 7.5% | 10.1% | 0.62 | -16.4% | 0.46 | +1.7% | +48.6% | -8.1% | 29.5 / 29.5 / 29.1 / 10.8 |
| $150k | 6.7% | 9.6% | 0.57 | -20.0% | 0.33 | -3.5% | +41.9% | -16.5% | 19.1 / 23.2 / 19.7 / 6.9 |
| $250k | 7.1% | 9.7% | 0.60 | -19.2% | 0.37 | -1.0% | +41.6% | -13.0% | 23.4 / 26.2 / 23.8 / 8.4 |
| **$500k** | **7.6%** | 9.9% | 0.63 | **-16.7%** | **0.45** | +1.9% | +46.0% | -8.7% | 26.9 / 28.5 / 27.9 / 9.8 |
| $1M | 7.6% | 10.2% | 0.62 | -16.1% | 0.47 | +2.4% | +49.0% | -7.0% | 28.9 / 29.3 / 29.1 / 10.5 |
| $2M | 7.7% | 10.1% | 0.63 | -16.0% | 0.48 | +2.2% | +49.0% | -8.2% | 29.5 / 29.5 / 29.1 / 10.8 |

* **From about $500k the real portfolio matches the model.**
* **Below that, the book gets lumpy.** The expensive names drop out (one
  contract is more than twice their target). The rest hold one or two
  contracts, up to twice their target. The XSP legs, which the engine
  sizes to the stock puts actually held, round to whole contracts. The
  short index side and the long single-name side then match poorly, and
  2022 shows it: -16.5% at $150k against -8.1% in the model. Trading fewer,
  cheaper names might help (not tested).
* **At today's share prices the threshold is higher.** The trade list for
  the cycle from 2026-12-15 holds F puts on 15 of the 30 names at $500k,
  24 at $750k, 25 at $1M and 28 at $2M. The historical average at $500k
  was 27. Read the $500k row as about $1M today.
* Portfolio margin is not optional. Under Reg-T the blend would need up
  to 94% of the account after a -20% shock (see the section above).
* The engine re-runs reproduce the stored legs (F and PPUT exactly; the
  wings at 2x within 0.01 per $1 over 20 years).

**What it holds, each third-Friday cycle** (next entry 2027-01-15, expiry
2027-02-19). 1x = 0.9 x the account in notional (the engine's book
fraction). With SPY near $689, one XSP contract is about $69k of notional.

1. Rebalance to 80% SPY and 20% T-bills.
2. F: buy 25-delta puts on the 30 most liquid names, each 1/30 of 0.9 x
   the account. Sell XSP 25-delta puts for 0.9 x the account (about 6-7
   contracts per $500k), and delta-hedge only those with SPY, weekly.
3. C's put: buy XSP 5%-OTM puts for 0.9 x the account (about 6-7
   contracts per $500k).
4. The defensive wings at 2x, each on its own gate. PW, in
   high-correlation months: single-name 25d puts against a short XSP 25d
   put, sized by the 2-year median SPY IV over today's IV (0.25-1). CO, in
   low-correlation calm months. EV (short event straddles), in every month
   that is not low-correlation.
5. Hold to expiry, then repeat.

**The trade list** (`scripts/trade_list_hc.py`). It builds the cycle's
legs with the backtest engine itself (`Backtest._open_month` on the entry
day, the target's settings, whole contracts at the account size), so the
strikes, gates and sizes are the ones the backtest traded. It turns them
into orders: stock options at the raw strike, index legs as XSP (moneyness
x the XSP level). It also prints the core SPY and T-bill holdings.

```bash
python scripts/trade_list_hc.py --equity 1000000 --xsp 692.40 --refresh
```

On the entry day (a third Friday, after the close) this prints the
orders and saves a ticket, `results/trade_lists/hc_<entry>_<equity>.csv`.
`--refresh` updates prices (yfinance) and IVs (alphaquery) first. The
script refuses data that ends more than three days before the entry,
unless you pass `--allow-stale` for a preview. Then, on the 5th, 10th and
15th trading day of the cycle:

```bash
python scripts/trade_list_hc.py --hedge results/trade_lists/hc_2027-01-15_1000000.csv --refresh
```

This prints the target SPY holding (core plus each sleeve's hedge) and,
when PW or CO is on, a target share count for each hedged stock. If your
fills differ, edit the ticket's `contracts` column first. Model prices use
the engine's IV, with index legs at ATM IV and no skew. They are a sanity
check, not limits: pick the listed strike nearest the model strike and
work at the live mid. `tests/test_trade_list.py` checks the XSP mapping of
the Cboe legs and the hedge against the engine's formula.

RXM + BXMD, which the backtest priced from real Cboe index values, is
three XSP options: a short 25d put, a short 30d call and a long 25d call.
The call pair is a small bear call spread. Trade all three to match the
backtest.

### Are the numbers real? A critical check (read this before trading)

Three things were measured rather than assumed (`results/live_*.csv`,
`results/skew_adjusted_VOLVUE.md`, `results/skew_timevarying_VOLVUE.csv`).

**1. The VolVue IV series is sound.** 3.15M daily rows, 679 tickers, no stale
runs, zero-day staleness at every month-end entry, call-put IV within +-4 pts
for 90% of observations. Against the independent CBOE single-name vol indices
(AAPL, AMZN, GS, IBM) and VIX it correlates 0.96-0.99 in level and sits ~2 pts
below, which is where an ATM 30-day IV should sit relative to a
variance-strip index. Its 30-day level matches the live chain's ATM IV on the
month-end expiry within +-10% name by name (SPY 13.0 vs 13.6). The ATM level
is not the problem.

**2. The single-name legs price realistically; the index leg does not.**
On the CBOE closing chain for the Oct-30 month-end expiry, at the engine's own
strikes, market mid / engine price was: long 30d call 1.00 (median), short 10d
call 1.10 (the call smile pays us more than modelled, as the spec says),
vertical debit 0.98. Half-spreads were 3.8% at 30d and 7.3% at 10d against the
spec's 3% / 8%, and open interest at the 10d strike a median 258 contracts,
thin but fine for retail size. **The short 30-delta SPY call, however, traded
at 0.84 of the engine's price**: the real call wing is 1.7 vol points under
ATM (chain 11.9 vs VolVue 13.0) and a flat-IV engine collects ~16% more index
premium than the market pays. The spec states the opposite bias for index
wings; that is true for the 1-delta wing (market 0.87 of model, cheaper to
buy) but not for the 30-delta leg we sell every month, which is the whole
short side of the book.

**3. That one bias is first-order.** Re-pricing the index leg at the measured
ratio, everything else unchanged (realistic costs, 5x, ES/MES):

| index 30d call IV vs ATM | CAGR | Sharpe | maxDD daily / monthly | Calmar daily / monthly | 2008 | 2022 |
|---|---|---|---|---|---|---|
| flat (engine as specified) | +15.9% | 1.51 | -23.8% / -15.4% | 0.67 / 1.03 | +28% | -1% |
| 0.95 (mild) | +12.3% | 1.21 | -26.4% / -18.3% | 0.47 / 0.67 | +23% | -4% |
| 0.915 (measured today) | +8.7% | 0.89 | -28.8% / -21.2% | 0.30 / 0.41 | +17% | -8% |
| time-varying, half of today's calibration | +6.5% | 0.68 | -30.8% / -24.6% | 0.21 / 0.26 | +19% | -8% |
| time-varying, today's calibration (0.39 x VolVue skew) | -1.3% | -0.09 | -59% / -57% | n/a | +8% | -15% |

Today is a low-skew day (VolVue SPY `iv_skew_30` 4.4 vs a 2006-2026 median of
8.7 and 13.4 in 2008), so the measured 0.915 is probably the mild end of the
historical bias. The time-varying rows scale the call-wing discount with that
skew history; the linear extrapolation from one day is itself uncertain (in
high-skew regimes the put wing steepens more than the call wing flattens), so
treat them as a range, not a point. The range runs from "half the headline" to
"no edge at all". The structural conclusions (weekly hedge, 30-10 vertical,
breadth, crisis-positive 2008) survive in every row; the level does not.

**4. Quoting and execution at tastytrade.** Equity-option spreads and fees are
realistic as modelled. ES options at 0.3% half-spread are fair for ES; MES
options are thinner (expect 1-2x that, and partial fills on the walk). The
month-end cycle lands on weekly expiries, whose 10-delta strikes carry a
fraction of the monthly's open interest; the 3rd-Friday monthly would fill
better at the cost of a 3-week instead of month-end cycle. The sandbox
serves no quotes, so none of the fill assumptions have been validated against
live tastytrade markets; that is what the L=1-3 live period in the spec is
for. Margin: SPAN on $4.5M of short ES calls is roughly 25-40% of a $1M
account in calm markets and will trip the 60% rail in stress; naked SPY calls
under portfolio margin at 5x are unlikely to fit under the rail at all.

**What would make the numbers real.** A per-delta IV history for SPX/SPY and
the names (ORATS `dlt30Iv`/`dlt10Iv`, IvyDB surface, or VolVue if it exposes
delta-bucket fields). The engine already prices every leg at its own IV
(`iv_mult_*`, `index_skew_coeff`); with a real call-wing series those knobs
become data instead of a sensitivity. Until then the honest statement is:
Sharpe 0.7-1.2 and Calmar 0.2-0.5 at 5x on daily marks, with the flat-IV
+15.9% as an upper bound.

### Reconciliation with the reference numbers

`scripts/reconcile.py` (table in `results/reconcile_VOLVUE.md`) isolates the
conventions. On the same VolVue data and engine, the reference's 5x headline
(+17.7%/yr, maxDD -13.6%, Calmar 1.31, second-half Calmar ~1.05-1.1) is
reproduced to within rounding by the `spec_headline_costs` row: costs as a
flat 0.7%/yr per turn of leverage and drawdown on month-end equity
(+17.8%, -13.5%, 1.32, 2nd-half 0.76 daily / 1.21 monthly). The strategy,
data and P&L path agree; the differences are:

* **Cost convention.** Applying the spec's per-leg half-spreads (3% / 8% /
  0.3% x 1.3) to every leg costs 1.6%/yr per 1x; the spec's own "~0.7%/yr
  retail" headline is the 30-delta leg alone. At 5x that is an 8%/yr swing
  in CAGR and the whole Calmar gap. The 1.3 multiplier is meant for ITM
  exits and rolls, which a hold-to-expiry book rarely does, so 1.0-1.3%/yr
  per 1x is the defensible middle (`5x_no_1.3_mult_no_comm`: +16.6%,
  Calmar 1.10 monthly).
* **Commissions.** The first version charged $1/contract uncapped; tastytrade
  caps at $10 per leg, so a $1M book at 5x was overcharged ~4x. Fixed;
  it lifted 5x CAGR from +12.9% to +15.0%.
* **Drawdown granularity.** Daily marks make every max drawdown ~1.5x the
  month-end figure (-24.7% vs -16.3% at 5x). Both are reported; the daily
  one is what a margin call is computed on.
* **Calmar flat in leverage** holds in this engine too (0.60 / 0.61 / 0.51 /
  0.52 daily at 3x / 5x / 8x / 10x), so it is not evidence of either
  convention.
* **Beta 0.21 vs 0.37** and vol 10.1% vs 11.5% remain the one unexplained
  residual; it is consistent with the reference hedging less exactly or using
  a different IV field, and it does not move Calmar.

### Long SPY + sleeve overlay

`scripts/run_overlay.py` layers the sleeve on a 100% long-SPY book (equity in
SPY shares, so the sleeve earns no cash yield; sized monthly off total equity).
Tables in `results/overlay_VOLVUE.md`, chart `results/overlay_VOLVUE.png`.
On VolVue IV, 2007-2026: SPY alone +10.9%/yr, Sharpe 0.75, maxDD -55%;
SPY + 3x sleeve +17.3%, Sharpe 0.98, maxDD -52%; SPY + 5x sleeve +21.6%,
Sharpe 1.05, maxDD -51%, beta 1.19. The overlay adds return almost
one-for-one but barely touches the equity drawdown: the sleeve's 2008 gain
(+13..23%) offsets a third of SPY's loss, while 2020-2022 the sleeve and SPY
draw down together.

### Earlier PROXY-IV run (no licensed data)

Kept for comparison in `results/summary_PROXY.*`: the proxy gave the same
structural rankings but +2.4%/yr, Sharpe 1.00 at 1x and only +5%/yr at 5x,
confirming the spec's warning that proxied IVs are not a substitute.

## Mechanics implemented (spec sections)

* **Universe (2):** PIT S&P membership -> top-100 by market cap (raw close x
  shares; Yahoo shares history starts 2015, earlier dates back-fill through
  splits) -> top-30 by trailing-12m median daily dollar volume, shifted one
  month. Breadth floor 13 names (skip the month below it). No other filters.
* **Cycle (3):** month-end to month-end, one expiry. Long 30d / short 10d call
  per name at 0.9*L*E/N; short 30d index calls notional-matched to what was
  actually deployed; naked (PM / SPAN) or 1-delta wing (Reg-T). MES below
  $300k short notional, ES above. Strike rule
  `K = S*exp(-z_d*s + s^2/2)`, z = -0.5244 / -1.2816 / -2.3263; live chains
  take the nearest listed strike, furthest listed for an off-chain 1-delta wing.
* **Hedge (4):** every 5th trading day, sum of BS dollar deltas at entry IV
  with remaining time, neutralised in SPY shares (backtest) or SPY / MES (live).
  Measured turnover ~0.3x book/month.
* **Sizing (5):** reset from equity monthly; `Rails.never_scale_up_after_loss`
  blocks recovery sizing; margin > 60% of equity cuts L by one at the next roll;
  equity under floor + 10% buffer flattens the short leg first. Small accounts
  (< $276k x L/5) trade the rotating 15-name half and skip any name whose single
  contract exceeds 2x its target notional.
* **Costs (6):** half-spread % of premium x1.3 (1.5/3/8/15% singles by delta,
  0.5% SPY, 0.3% ES/MES), 1bp of hedge turnover, $1/contract to open on
  real (unadjusted) contract counts, GS 1.5% flat. Cash on equity at FEDFUNDS.
* **Execution (10):** limit at mid walked toward the far side in 4 steps of 20%
  of the half-spread, 15-20 s apart; verticals as single 2-leg tickets; every
  ticket dry-run first; whole-roll margin dry-run (`POST /margin/accounts/{acct}/dry-run`)
  before any submit; unique `external-identifier` on every order and a
  live-orders lookup before any resubmit (tastytrade does not deduplicate).

## Going live on tastytrade

1. Create an OAuth app and a personal grant on my.tastytrade.com (sandbox and
   production are separate apps). Export `TT_ENV=sandbox|prod`,
   `TT_CLIENT_SECRET`, `TT_REFRESH_TOKEN`, optionally `TT_ACCOUNT`.
   The sandbox serves no market data: set `TT_PROD_REFRESH_TOKEN` /
   `TT_PROD_CLIENT_SECRET` and quotes come from production while orders go to
   the sandbox (sandbox fills are synthetic: limits under $3 fill, above never).
2. `python -m dispersion.execution.runner status`
3. On the last trading day of the month:
   `python -m dispersion.execution.runner roll --leverage 3 --index-mode ES --dry-run`
   then without `--dry-run`. Compare realized entry debits/credits against the
   `model` block (BS at the live ATM-implied IV30) for 3+ months at L=1-3 before L=5.
4. Weekly: `python -m dispersion.execution.runner hedge --index-mode ES`.
5. `--index-mode SPY` for a portfolio-margin account (naked SPY calls),
   `--index-mode SPY_REGT` for a Reg-T account (30-delta / 1-delta credit spread).

## Rejected by the spec and deliberately absent

Short puts anywhere; put-side ladders, ATM short legs, strangles;
momentum / top-10 name selection; regime filters on the short index leg;
un-rebalanced drift; loss-scaled sizing; index wings nearer than ~2-delta.

### Margin at retail brokers (`scripts/run_margin_retail.py`, `results/margin_retail.csv`, `site/data/margin.json`)

Per cycle, from the actual legs, as a share of strategy equity. Option book
Reg-T and PM from `regime_margin_VOLVUE.csv` (x3.75); sector ETFs 50%
Reg-T / 15% PM; TLT 4% via /ZB; TLT straddle 20% of underlying + premium +
hedge (Reg-T) or stress minus premium (PM). No cross-sleeve offsets.

| book | account | median | p95 | worst cycle | max scale at 100% / 70% rail |
|---|---|---|---|---|---|
| DefensiveBook k=1 | Reg-T | 242% | 289% | 426% | 0.23x / 0.16x |
| DefensiveBook k=1 | portfolio margin | 36% | 59% | 81% | 1.23x / 0.86x |
| Dispersion sleeve 3.75x | Reg-T | 173% | 219% | 367% | 0.27x / 0.19x |
| Dispersion sleeve 3.75x | portfolio margin | 21% | 37% | 59% | 1.71x / 1.20x |
| Dispersion sleeve 1x | Reg-T | 46% | 58% | 98% | 1.02x / 0.72x |

Portfolio margin is the binding requirement (IBKR from $110k, tastytrade
from $125k, both lost below $100k): practical minimum about $150k,
comfortable $175k+. Under Reg-T the book is capped near a quarter of its
published size (option book about 0.75-1x). Admirals and other CFD brokers
cannot hold the option legs; the two price sleeves run there as ETF CFDs at
20% margin with financing drag. Both report pages carry this section;
`monthly_run.py` refreshes it.

## Website pages (zembihf.xyz, DefensiveBook)

Three pages, rendered by `python scripts/defensivebook_site.py` from
`site/data/{defensivebook,dispersion,status}.json` (written by
`python scripts/defensivebook_data.py`):

- `/Strategies/DefensiveBook/` — the full book: sleeves and what each brings,
  log equity and drawdown, contribution by sleeve and year, monthly table,
  risk statistics, equity- and bond-selloff behaviour, evidence.
- `/Strategies/DefensiveBook/dispersion/` — the dispersion sleeve alone at its
  in-book sizing (3.75x equity notional, cash yield on the equity): the three
  wings and their gates, the same statistics, monthly table, P&L chart,
  contribution by wing, selloff tables, and what is on now.
- `/Strategies/DefensiveBook/status/` — what is on now, the gate gauges,
  cycle/MTD/QTD/YTD for the book and the dispersion sleeve, what's next.

`python scripts/deploy_site.py` uploads them, rewrites the main-page card and
the strategies listing, and verifies through the CDN. The main page is a
Next.js static export: the card has to be rewritten identically in the
server HTML, the React payload embedded in `index.html` and `index.txt`,
otherwise React restores the old card on hydration (the "flip back on
refresh" seen before). The listing page carried four orphan payload scripts
that threw on every load; they are stripped. HTML and JSON go up with
`max-age=60` and every deploy invalidates `/*`. `--dry-run` writes the
files to `DEPLOY_DRY_DIR` instead of S3; `--no-verify` skips the CDN check.
`python scripts/monthly_run.py --deploy` runs the whole chain.
