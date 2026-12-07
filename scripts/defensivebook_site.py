"""Render site/DefensiveBook.html (strategy page) and site/DefensiveBook_status.html (main-page block)
from site/data/defensivebook.json and site/data/status.json."""
import json, html
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; SITE = ROOT / "site"
P = json.load(open(SITE / "data" / "defensivebook.json")); S = json.load(open(SITE / "data" / "status.json"))
st = P["stats"]
CSS = """
<style>
/* layout: factsheet; one column of 72ch text blocks with full-width chart panels and tables */
:root{color-scheme:light;--bg:#ffffff;--panel:#fcfcfb;--ink:#0b0b0b;--ink2:#52514e;--line:rgba(11,11,11,0.12);--accent:#257de0;--book:#257de0;--spy:#f47230;--tlt:#00b894;--str:#f2a600;--cash:#8a94a0;--pos:#008a17;--neg:#ec4647;--warn:#d28e05;--font:'IBM Plex Sans',system-ui,sans-serif;--head:'IBM Plex Sans',system-ui,sans-serif;--mono:'IBM Plex Mono',monospace}
body{background:var(--bg);color:var(--ink);font-family:var(--font);line-height:1.5;margin:0}
.wrap{max-width:1080px;margin:0 auto;padding-block:28px 48px;padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px))}
h1,h2,h3{font-family:var(--head);text-wrap:balance;line-height:1.15;margin:0}
h1{font-size:30px;font-weight:700;letter-spacing:-0.01em}h2{font-size:1.35rem;margin-top:2.4rem;margin-bottom:.8rem}h3{font-size:1.05rem;margin:1.2rem 0 .5rem}
p,li{max-width:72ch}
.eyebrow{font-size:.75rem;letter-spacing:.08em;text-transform:uppercase;color:var(--ink2);margin-bottom:.4rem}
.lede{font-size:1.05rem;color:var(--ink2);max-width:72ch}
.grid{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(150px,1fr))}
.tile{background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:12px 14px;min-width:0}
.tile .k{font-size:.72rem;letter-spacing:.06em;text-transform:uppercase;color:var(--ink2)}.tile .v{font-family:var(--head);font-size:1.5rem;font-weight:700;font-variant-numeric:tabular-nums}.tile .s{font-size:.78rem;color:var(--ink2)}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:14px 16px;margin:12px 0;min-width:0}
.chart{position:relative;height:320px;max-width:100%}.chart.sm{height:220px}
table{border-collapse:collapse;width:100%;font-size:.86rem;font-variant-numeric:tabular-nums}th,td{padding:6px 8px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}th:first-child,td:first-child{text-align:left}th{color:var(--ink2);font-weight:600;font-size:.75rem;text-transform:uppercase;letter-spacing:.04em}
.tscroll{overflow-x:auto;max-width:100%}
.pos{color:var(--pos)}.neg{color:var(--neg)}
.heat td.c{min-width:46px}
.pill{display:inline-block;padding:2px 9px;border-radius:999px;font-size:.75rem;font-weight:600;letter-spacing:.03em;border:1px solid var(--line)}
.on{background:color-mix(in srgb,var(--pos) 14%,transparent);color:var(--pos);border-color:var(--pos)}.off{background:color-mix(in srgb,var(--cash) 14%,transparent);color:var(--ink2)}.watch{background:color-mix(in srgb,var(--warn) 14%,transparent);color:var(--warn);border-color:var(--warn)}
.legend{display:flex;gap:14px;flex-wrap:wrap;font-size:.8rem;color:var(--ink2);margin-top:6px}.legend span::before{content:"";display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px;vertical-align:-1px;background:var(--c)}
.note{font-size:.82rem;color:var(--ink2)}
ul{padding-left:1.2rem}
.sleeves{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(240px,1fr))}
.sleeve h3{margin-top:0}.sleeve .m{font-size:.82rem;color:var(--ink2)}
.gauge{height:10px;border-radius:5px;background:var(--line);position:relative;margin:6px 0}.gauge i{position:absolute;top:0;bottom:0;left:0;border-radius:5px;background:var(--accent)}.gauge b{position:absolute;top:-4px;width:2px;height:18px;background:var(--neg)}
a{color:var(--accent)}
@media (prefers-reduced-motion: reduce){*{animation:none!important;transition:none!important}}
</style>"""
FONTS = '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;600;700&family=IBM+Plex+Mono:wght@400;500&display=swap">'
CHARTJS = '<script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js"></script>'
def pct(v, d=1, sign=True):
    if v is None: return "–"
    s = f"{v:+.{d}f}%" if sign else f"{v:.{d}f}%"; return f'<span class="{"pos" if v > 0 else "neg" if v < 0 else ""}">{s}</span>'
def num(v, d=2): return "–" if v is None else f"{v:.{d}f}"
# ---------- monthly heat table ----------
months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
rows = []
for y in sorted(P["monthly"]):
    cells = "".join(f'<td class="c">{pct(P["monthly"][y].get(str(m)) if str(m) in P["monthly"][y] else P["monthly"][y].get(m), 1)}</td>' if (str(m) in P["monthly"][y] or m in P["monthly"][y]) else '<td class="c">·</td>' for m in range(1, 13))
    rows.append(f"<tr><td>{y}</td>{cells}<td><b>{pct(P['yearly'].get(y), 1)}</b></td><td>{pct(P['spy_yearly'].get(y), 1)}</td></tr>")
heat = f'<div class="tscroll"><table class="heat"><thead><tr><th>Year</th>{"".join(f"<th>{m}</th>" for m in months)}<th>Book</th><th>SPY</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
# ---------- episodes ----------
def ep_table(eps, bond=False):
    r = "".join(f"<tr><td>{e['name']}<div class='note'>{e['start']} → {e['end']}</div></td><td>{pct(e['spy'])}</td><td>{pct(e['tlt'])}</td><td><b>{pct(e['book'])}</b></td><td>{pct(e['worst'])}</td></tr>" for e in eps)
    return f'<div class="tscroll"><table><thead><tr><th>{"Bond selloff" if bond else "Equity selloff"} (peak to trough)</th><th>SPY</th><th>TLT</th><th>DefensiveBook</th><th>worst point in window</th></tr></thead><tbody>{r}</tbody></table></div>'
cond_rows = "".join(f"<tr><td>{k}</td><td>{v['n']}</td><td><b>{pct(v['book'], 2)}</b></td><td>{v['hit']}%</td><td>{pct(v['spy'], 2)}</td><td>{pct(v['tlt'], 2)}</td></tr>" for k, v in P["conditional"].items())
cond = f'<div class="tscroll"><table><thead><tr><th>Month type (2007–2026)</th><th>n</th><th>DefensiveBook avg</th><th>hit rate</th><th>SPY avg</th><th>TLT avg</th></tr></thead><tbody>{cond_rows}</tbody></table></div>'
sl = P["sleeves"]
def sleeve_card(key, title, weight, what, logic, brings):
    d = sl[key]
    return f'''<div class="panel sleeve"><h3>{title}</h3><div class="m">{weight}</div><p>{what}</p><p class="note">{logic}</p>
<div class="m">Alone: CAGR {pct(d["cagr"])}, Sharpe {num(d["sharpe"])}, maxDD {pct(d["maxdd"])}, beta {num(d["beta"])}. Book without it: CAGR {pct(d["without_cagr"])}, Sharpe {num(d["without_sharpe"])}, maxDD {pct(d["without_maxdd"])}.</div><p class="note"><b>What it brings:</b> {brings}</p></div>'''
sleeves_html = sleeve_card("sector", "1 · Sector trend sleeve", "100% of equity · 3 SPDR sector ETFs",
    "Each third Friday, buy the 3 of 9 S&P sector ETFs (XLK, XLF, XLV, XLY, XLP, XLE, XLI, XLB, XLU) with the highest 12-month return measured to one month ago, equal weight, held only while SPY is above its 200-day average. Each ETF carries a 15% trailing stop to cash until the next cycle.",
    "Logic: time-series trend (the 200-day filter) and cross-sectional sector momentum, both documented premia. The filter is what removes 2008 and 2022; the sector pick adds return at lower vol than single stocks.",
    "the return engine in trending years (2013 +38, 2017, 2021, 2023) and zero exposure in slow bears.")
sleeves_html += sleeve_card("book", "2 · Regime option book (dispersion)", "3.75× equity notional · SPY vs. 30 single names",
    "Put wing: short SPY 25Δ put, long 25Δ puts on the 30 most liquid mega-caps, each delta-hedged weekly, on only when basket implied correlation is above its trailing 2-year 75th percentile (5-day smoothed, 1-day lag). Call wing: short SPY 30Δ call, long single-name 30Δ calls, on only when basket correlation is below 0.30 and VIX below 20. Event wing: short straddles on names with front-month event IV, always on. Cash otherwise.",
    "Logic: index options carry a correlation premium that single-name options do not. It is only worth taking the other side when correlation is extreme in one direction or the other; unconditional dispersion has no edge in this data.",
    "crisis carry: +15 in 2020, +7 in 2022, the post-spike decay months; the book's worst month (Nov 2008) is also its own.")
sleeves_html += sleeve_card("tlt", "3 · TLT trend sleeve", "38% of equity · /ZB futures or deep calls",
    "Long 20-year Treasuries while TLT is above its 200-day average, rebalanced each third Friday, 15% trailing stop.",
    "Logic: duration pays in equity drawdowns driven by growth fear (2008, 2011, 2020); the trend filter steps aside in rate-driven bear markets (2022).",
    "the 2008 hedge (+13 contribution) and negative correlation with the other sleeves; it costs nothing in 2022 because the filter is off.")
sleeves_html += sleeve_card("straddle", "4 · TLT short straddle", "75% of equity notional · weekly delta hedge",
    "Short 1-month ATM TLT straddle each third Friday, delta-hedged weekly, always on, filled near mid.",
    "Logic: Treasury variance risk premium, about half a vol point on average. Thin, so execution quality decides it; daily or band hedging destroys it.",
    "2 points of CAGR and 0.1 of Sharpe for 3 points of drawdown; uncorrelated with the rest.")
contrib_years = sorted(P["contrib_by_year"]); cb = P["contrib_by_year"]
data_js = json.dumps(dict(curve=P["curve"], contrib=dict(years=contrib_years, **{k: [cb[y][k] for y in contrib_years] for k in ("sector", "book", "tlt", "straddle", "cash")})))
iv = S["iv"]; bk = S["book"]
onoff = lambda b: '<span class="pill on">ON</span>' if b else '<span class="pill off">OFF</span>'
page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>DefensiveBook — ZembiHF</title></head><body>
{FONTS}{CSS}{CHARTJS}
<div class="wrap">
<div class="eyebrow"><a href="/">ZembiHF</a> · <a href="/strategies/">Strategies</a> · TradFI · <a href="/Strategies/DefensiveBook/status/">current status →</a></div>
<h1>DefensiveBook</h1>
<p class="lede">A four-sleeve book that earns in trends and in correlation spikes and steps aside in between: sector trend, a correlation-gated index-vs-single-name option book, trend-filtered Treasuries and a hedged Treasury straddle. Backtest {st['start']} to {st['end']}, VolVue implied vols, real Cboe index legs, tastytrade costs, portfolio margin. Data as of {P['generated']}.</p>

<div class="grid">
<div class="tile"><div class="k">CAGR</div><div class="v">{st['cagr']:.1f}%</div><div class="s">cash yield included</div></div>
<div class="tile"><div class="k">Volatility</div><div class="v">{st['vol']:.1f}%</div><div class="s">monthly, annualised</div></div>
<div class="tile"><div class="k">Sharpe · Sortino</div><div class="v">{st['sharpe']:.2f} · {st['sortino']:.2f}</div><div class="s">2nd half {st['sharpe_2h']:.2f}</div></div>
<div class="tile"><div class="k">Max drawdown</div><div class="v">{st['maxdd']:.1f}%</div><div class="s">month-end {st['maxdd_monthly']:.1f}%</div></div>
<div class="tile"><div class="k">Calmar</div><div class="v">{st['calmar']:.2f}</div><div class="s">longest DD {int(st['dd_duration_days'])} days</div></div>
<div class="tile"><div class="k">Beta · down-beta</div><div class="v">{st['beta']:.2f} · {st['down_beta']:.2f}</div><div class="s">vs SPY, monthly</div></div>
</div>

<h2>Growth of 100 (log scale)</h2>
<div class="panel"><div class="chart"><canvas id="eq"></canvas></div><div class="legend"><span style="--c:var(--book)">DefensiveBook (k=1)</span><span style="--c:var(--spy)">SPY total return</span><span style="--c:var(--tlt)">TLT total return</span></div></div>
<div class="panel"><div class="chart sm"><canvas id="dd"></canvas></div><div class="legend"><span style="--c:var(--book)">DefensiveBook drawdown</span><span style="--c:var(--spy)">SPY drawdown</span></div></div>

<h2>The four sleeves and what each brings</h2>
<div class="sleeves">{sleeves_html}</div>
<p class="note">Sizing at k=1: sector basket 100% of equity, option book 3.75× equity notional, TLT 38%, straddle 75%. All four rebalance to equity every third Friday. Portfolio-margin usage 37% in a normal month, 79% at the 2008 peak. k scales every sleeve together; Sharpe and Calmar are flat in k, so k is purely a drawdown choice (k=0.75: CAGR 14.5%, maxDD −19%; k=1.25: 23.3%, −32%).</p>

<h2>Contribution by sleeve, per year</h2>
<div class="panel"><div class="chart"><canvas id="cb"></canvas></div><div class="legend"><span style="--c:var(--book)">sector trend</span><span style="--c:var(--spy)">option book</span><span style="--c:var(--tlt)">TLT trend</span><span style="--c:var(--str)">TLT straddle</span><span style="--c:var(--cash)">cash yield</span></div><p class="note">Each bar is the sleeve's dollar P&L in the year as a percentage of equity at the start of that year.</p></div>

<h2>Monthly returns</h2>
<div class="panel">{heat}</div>

<h2>Risk statistics</h2>
<div class="grid">
<div class="tile"><div class="k">Worst month</div><div class="v">{st['worst_month']:.1f}%</div><div class="s">Nov 2008 (option book)</div></div>
<div class="tile"><div class="k">Worst 3 months</div><div class="v">{st['worst_3m']:.1f}%</div></div>
<div class="tile"><div class="k">Worst 12 months</div><div class="v">{st['worst_12m']:.1f}%</div></div>
<div class="tile"><div class="k">VaR 95 · CVaR 95</div><div class="v">{st['var95_m']:.1f}% · {st['cvar95_m']:.1f}%</div><div class="s">monthly</div></div>
<div class="tile"><div class="k">Positive months</div><div class="v">{st['pct_pos_months']:.0f}%</div><div class="s">{st['months']} months</div></div>
<div class="tile"><div class="k">Skew · kurtosis</div><div class="v">{st['skew_m']:.2f} · {st['kurt_m']:.1f}</div><div class="s">monthly returns</div></div>
<div class="tile"><div class="k">In SPY down months</div><div class="v">{st['avg_in_spy_down_m']:+.1f}%</div><div class="s">average month</div></div>
<div class="tile"><div class="k">In SPY's 10 worst</div><div class="v">{st['avg_in_spy_worst10']:+.1f}%</div><div class="s">average month</div></div>
</div>

<h2>How it reacts to equity and bond selloffs</h2>
<div class="panel">{ep_table(P['equity_episodes'])}</div>
<div class="panel">{ep_table(P['bond_episodes'], bond=True)}</div>
<div class="panel">{cond}</div>
<p>The pattern is consistent. A slow equity bear (2008, 2022) is the book's best environment: the trend filter has taken the sector sleeve out, TLT is on where the trend allows, and the correlation gate has the put wing earning the post-spike decay. A fast crash from a calm market (2010, Covid, April 2025) is its worst: the basket is still in because SPY was above its 200-day at entry, and the option book takes an intra-cycle mark loss before the regime switches. A bond selloff is handled by the TLT trend filter: the 2013 taper tantrum, the 2016–18 rate rise and the 2020–23 bond bear were all positive for the book, with TLT exposure off for most of them; the one bond episode that hurt is autumn 2023, when both SPY and TLT fell together and the filter was still on. Months in which both SPY and TLT fall are the book's weakest state, with a 28% hit rate.</p>

<h2>What is behind the edge, and what is not</h2>
<ul>
<li>Placebo test: random regime months with the same on-fraction give the option book a median Sharpe of 0.13 against the actual 0.74 (p &lt; 0.001); random months for the SPY and TLT trend filters give 0.66 and 0.17 against 1.03 and 0.56 (p = 0.001). The IV-rank filter on the straddle failed the same test and was dropped.</li>
<li>Removing the best 10 of 236 months leaves Sharpe 1.03; removing 2020, 2013 and 2026 leaves 15.0% at Sharpe 1.09. Deflated Sharpe against a search of 100 to 1000 strategies: 0.997 to 0.984.</li>
<li>Not captured: intraday margin in a vol spike (requirements are measured at cycle entry), fills on the single-name legs in stress, and the in-sample origin of the correlation thresholds (they hold in both halves of the sample). Realistic live expectation: 14–16% a year at Sharpe 0.9–1.1 with a drawdown near 25–30% at k=1.</li>
</ul>
<p class="note">Full research trail and code: the DispersionForRetail repository README (every variant tried, including the ones that failed).</p>
</div>
<script>
const D={data_js};
const css=n=>getComputedStyle(document.documentElement).getPropertyValue(n).trim();
let charts=[];
function build(){{
  charts.forEach(c=>c.destroy());charts=[];
  const ink2=css('--ink2'),line=css('--line'),book=css('--book'),spy=css('--spy'),tlt=css('--tlt'),str=css('--str'),cash=css('--cash');
  Chart.defaults.color=ink2;Chart.defaults.borderColor=line;Chart.defaults.font.family=css('--font');
  const common={{responsive:true,maintainAspectRatio:false,animation:false,interaction:{{mode:'index',intersect:false}},plugins:{{legend:{{display:false}},tooltip:{{callbacks:{{label:c=>` ${{c.dataset.label}}: ${{c.parsed.y.toFixed(1)}}`}}}}}},elements:{{point:{{radius:0,hitRadius:8}},line:{{borderWidth:2,tension:0}}}}}};
  const dl=D.curve.dates.map(d=>d.slice(0,7));
  charts.push(new Chart(document.getElementById('eq'),{{type:'line',data:{{labels:D.curve.dates,datasets:[{{label:'DefensiveBook',data:D.curve.book,borderColor:book}},{{label:'SPY',data:D.curve.spy,borderColor:spy}},{{label:'TLT',data:D.curve.tlt,borderColor:tlt}}]}},options:{{...common,scales:{{x:{{ticks:{{maxTicksLimit:10,callback:(v,i)=>D.curve.dates[i].slice(0,4)}},grid:{{display:false}}}},y:{{type:'logarithmic',ticks:{{callback:v=>[100,200,400,800,1600,3200].includes(v)?v:null}},grid:{{color:line}}}}}}}}}}));
  charts.push(new Chart(document.getElementById('dd'),{{type:'line',data:{{labels:D.curve.dates,datasets:[{{label:'DefensiveBook DD',data:D.curve.book_dd,borderColor:book,fill:true,backgroundColor:book+'22'}},{{label:'SPY DD',data:D.curve.spy_dd,borderColor:spy}}]}},options:{{...common,scales:{{x:{{ticks:{{maxTicksLimit:10,callback:(v,i)=>D.curve.dates[i].slice(0,4)}},grid:{{display:false}}}},y:{{ticks:{{callback:v=>v+'%'}},grid:{{color:line}}}}}}}}}}));
  const C=D.contrib;const mk=(l,d,c)=>({{label:l,data:d,backgroundColor:c,borderColor:css('--panel'),borderWidth:1,borderSkipped:false,borderRadius:2}});
  charts.push(new Chart(document.getElementById('cb'),{{type:'bar',data:{{labels:C.years,datasets:[mk('sector trend',C.sector,book),mk('option book',C.book,spy),mk('TLT trend',C.tlt,tlt),mk('TLT straddle',C.straddle,str),mk('cash',C.cash,cash)]}},options:{{...common,interaction:{{mode:'index'}},scales:{{x:{{stacked:true,grid:{{display:false}}}},y:{{stacked:true,ticks:{{callback:v=>v+'%'}},grid:{{color:line}}}}}}}}}}));
}}
build();
try{{matchMedia('(prefers-color-scheme: dark)').addEventListener('change',build);new MutationObserver(build).observe(document.documentElement,{{attributes:true,attributeFilter:['data-theme']}});}}catch(e){{}}
</script>
<script src="/strategy-desk.js" defer></script></body></html>
"""
(SITE / "DefensiveBook.html").write_text(page)
# ---------- status block ----------
ls = S["live_sleeves"]; rank = S["sectors"]["rank_now"]
g_pct = iv["bcor_pct_2y"]; g_vix = iv["vix_5d"]
def gauge(val, lo, hi, thr):
    w = max(0, min(100, (val - lo) / (hi - lo) * 100)); t = max(0, min(100, (thr - lo) / (hi - lo) * 100))
    return f'<div class="gauge"><i style="width:{w:.0f}%"></i><b style="left:{t:.0f}%"></b></div>'
bt = S["backtest"]; live_book = bt.get("legs_source") == "live monthly run"; bperf = bt.get("book_perf", {})
perf_rows = "".join(f"<tr><td>{k}</td><td><b>{pct(bperf.get(k), 2) if live_book else '–'}</b></td><td>{pct(v['sector_sleeve'], 2)}</td><td>{pct(v['tlt_sleeve'], 2)}</td><td>{pct(v['spy'], 2)}</td><td>{pct(v['tlt'], 2)}</td></tr>" for k, v in ls.items())
perf_note = (f"Whole-book figures are from the monthly production run through {bt['last_run']} (option book and straddle marked at the day's implied vols, price sleeves from ETF prices)." if live_book else
             f"Price-based sleeves are marked live from ETF prices. The option book and the straddle are marked at each monthly production run, which needs the VolVue implied-vol feed; the last full run is {bt['last_run']} (2026 year-to-date through that run {bt['ytd_2026']:+.1f}%). Whole-book MTD/QTD/YTD appear once the run is current.")
status = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>DefensiveBook status — ZembiHF</title></head><body>
{FONTS}{CSS}
<div class="wrap">
<div class="eyebrow"><a href="/">ZembiHF</a> · <a href="/strategies/">Strategies</a> · TradFI · <a href="/Strategies/DefensiveBook/">strategy page →</a></div>
<h1>DefensiveBook — what is on now</h1>
<p class="lede">Signals as of {S['asof']}. Last rebalance {S['last_cycle']}; next third Friday {S['next_cycle']}. Correlation source: {iv['source']}.</p>

<div class="grid">
<div class="tile"><div class="k">Sector trend sleeve</div><div class="v">{onoff(S['spy']['on_at_entry'])}</div><div class="s">SPY {S['spy']['px']} vs 200d {S['spy']['ma200']} ({S['spy']['dist_pct']:+.1f}%)</div></div>
<div class="tile"><div class="k">Put wing (corr-hi)</div><div class="v">{onoff(bk['put_wing_on'])}</div><div class="s">corr pct {g_pct:.2f} vs 0.75 gate</div></div>
<div class="tile"><div class="k">Call wing (corr-lo)</div><div class="v">{onoff(bk['call_wing_on'])}</div><div class="s">corr {iv['bcor_5d']:.2f} &lt; 0.30 and VIX {g_vix:.1f} &lt; 20</div></div>
<div class="tile"><div class="k">Event selling</div><div class="v"><span class="pill on">ON</span></div><div class="s">always</div></div>
<div class="tile"><div class="k">TLT trend sleeve</div><div class="v">{onoff(S['tlt']['on_at_entry'])}</div><div class="s">TLT {S['tlt']['px']} vs 200d {S['tlt']['ma200']} ({S['tlt']['dist_pct']:+.1f}%)</div></div>
<div class="tile"><div class="k">TLT straddle</div><div class="v"><span class="pill on">ON</span></div><div class="s">weekly hedge, always</div></div>
</div>

<h2>What the book is playing</h2>
<div class="panel">
<p><b>Equities:</b> {"the sector basket holds " + ", ".join(S['sectors']['held']) if S['sectors']['held'] else "no sector exposure; SPY closed below its 200-day average at the " + S['last_cycle'] + " rebalance, so the sector sleeve is in cash"}. Today's momentum ranking: {", ".join(f"{t} {v:+.0f}%" for t, v in rank[:5])}; the top three on the ranking would be {", ".join(S['sectors']['top3_now'])}.</p>
<p><b>Option book:</b> {"put-wing dispersion is on (short SPY 25Δ put against long single-name 25Δ puts)" if bk['put_wing_on'] else "put wing off"}; {"call-wing dispersion is on (short SPY 30Δ call against long single-name 30Δ calls, delta-hedged weekly)" if bk['call_wing_on'] else "call wing off"}; event straddles on this month's event names.</p>
<p><b>Rates:</b> {"long TLT via /ZB" if S['tlt']['on_at_entry'] else "no duration; TLT is below its 200-day average"}; short TLT ATM straddle, hedged weekly.</p>
</div>

<h2>Indicators we are waiting on</h2>
<div class="panel">
<p><b>Correlation percentile (2-year), gate 0.75 for the put wing</b> — now {g_pct:.2f}{" (ON)" if bk['put_wing_on'] else f", {bk['put_wing_gap_pct']:+.0f} points from switching on"}</p>{gauge(g_pct, 0, 1, 0.75)}
<p><b>Basket correlation level, gate 0.30 for the call wing</b> — now {iv['bcor_5d']:.2f}{" (below gate)" if iv['bcor_5d'] < 0.30 else f", {iv['bcor_5d']-0.30:+.2f} above the gate"}</p>{gauge(iv['bcor_5d'], 0, 0.8, 0.30)}
<p><b>VIX (5-day), gate 20 for the call wing</b> — now {g_vix:.1f}{" (below gate)" if g_vix < 20 else f", {g_vix-20:+.1f} above the gate"}</p>{gauge(g_vix, 10, 40, 20)}
<p><b>SPY vs 200-day</b> — {S['spy']['dist_pct']:+.1f}%; a close above {S['spy']['ma200']} by {S['next_cycle']} would put the sector sleeve back on with the top three sectors by 12-1 momentum.</p>
<p><b>TLT vs 200-day</b> — {S['tlt']['dist_pct']:+.1f}%; a close above {S['tlt']['ma200']} by {S['next_cycle']} switches the duration sleeve on.</p>
<p class="note">The call wing sits on the VIX edge: a 5-day VIX above 20 at the next rebalance turns it off; a correlation percentile above 0.75 would turn the put wing on. The two wings are mutually exclusive by construction.</p>
</div>

<h2>Performance</h2>
<div class="panel"><div class="tscroll"><table><thead><tr><th>Period</th><th>DefensiveBook (k=1)</th><th>Sector sleeve</th><th>TLT sleeve</th><th>SPY</th><th>TLT</th></tr></thead><tbody>{perf_rows}</tbody></table></div>
<p class="note">{perf_note}</p></div>

<h2>What's next</h2>
<ul>
<li>{S['next_cycle']}: rebalance. Sector sleeve re-enters only if SPY closes above its 200-day; TLT sleeve only if TLT does.</li>
<li>Option book: roll the call wing if VIX stays under 20 and correlation under 0.30 at the close; otherwise it goes to cash. Event straddles roll on the new month's event list.</li>
<li>Straddle: re-sell the ATM TLT straddle at the roll, hedge each Friday.</li>
<li>A correlation spike (percentile above 0.75) is the trigger that would move the book to its crisis posture: put wing on, call wing off.</li>
</ul>
</div>
<script src="/strategy-desk.js" defer></script></body></html>
"""
(SITE / "DefensiveBook_status.html").write_text(status)
print("written", (SITE / "DefensiveBook.html").stat().st_size, (SITE / "DefensiveBook_status.html").stat().st_size)
