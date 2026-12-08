"""Render the DefensiveBook pages from site/data/{defensivebook,dispersion,status}.json:
  site/DefensiveBook.html             strategy page (four sleeves)
  site/DefensiveBook_dispersion.html  the dispersion sleeve alone (same stats, monthly table, P&L chart)
  site/DefensiveBook_status.html      what is on now, gates, MTD/QTD/YTD, what's next
Complete, self-contained HTML documents (IBM Plex, white, Chart.js from cdnjs)."""
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; SITE = ROOT / "site"
P = json.load(open(SITE / "data" / "defensivebook.json")); D = json.load(open(SITE / "data" / "dispersion.json")); S = json.load(open(SITE / "data" / "status.json")); MG = json.load(open(SITE / "data" / "margin.json"))
st = P["stats"]; ds = D["stats"]
CSS = """
<style>
:root{color-scheme:light;--bg:#ffffff;--panel:#fcfcfb;--ink:#0b0b0b;--ink2:#52514e;--line:rgba(11,11,11,0.12);--accent:#257de0;--book:#257de0;--spy:#f47230;--tlt:#00b894;--str:#f2a600;--cash:#8a94a0;--pw:#257de0;--co:#9b59b6;--ev:#f2a600;--pos:#008a17;--neg:#ec4647;--warn:#d28e05;--font:'IBM Plex Sans',system-ui,sans-serif;--head:'IBM Plex Sans',system-ui,sans-serif;--mono:'IBM Plex Mono',monospace}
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
.tabs{display:flex;gap:8px;flex-wrap:wrap;margin:10px 0 4px}.tabs a{font-size:.8rem;padding:4px 11px;border-radius:999px;border:1px solid var(--line);color:var(--ink2);text-decoration:none}.tabs a.cur{background:var(--ink);color:#fff;border-color:var(--ink)}
a{color:var(--accent)}
@media (prefers-reduced-motion: reduce){*{animation:none!important;transition:none!important}}
</style>"""
FONTS = '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;600;700&family=IBM+Plex+Mono:wght@400;500&display=swap">'
CHARTJS = '<script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js"></script>'
def tabs(cur):
    items = [("strategy", "/Strategies/DefensiveBook/", "Full book"), ("dispersion", "/Strategies/DefensiveBook/dispersion/", "Dispersion sleeve only"), ("status", "/Strategies/DefensiveBook/status/", "What is on now")]
    return '<div class="tabs">' + "".join(f'<a href="{h}"{" class=\"cur\"" if k == cur else ""}>{t}</a>' for k, h, t in items) + "</div>"
EYEBROW = '<div class="eyebrow"><a href="/">ZembiHF</a> · <a href="/strategies/">Strategies</a> · TradFI · DefensiveBook</div>'
def pct(v, d=1, sign=True):
    if v is None: return "–"
    s = f"{v:+.{d}f}%" if sign else f"{v:.{d}f}%"; return f'<span class="{"pos" if v > 0 else "neg" if v < 0 else ""}">{s}</span>'
def num(v, d=2): return "–" if v is None else f"{v:.{d}f}"
onoff = lambda b: '<span class="pill on">ON</span>' if b else '<span class="pill off">OFF</span>'
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
# ---------- shared blocks ----------
def heat_table(X, label):
    rows = []
    for y in sorted(X["monthly"]):
        my = X["monthly"][y]
        cells = "".join(f'<td class="c">{pct(my[str(m)], 1)}</td>' if str(m) in my else '<td class="c">·</td>' for m in range(1, 13))
        rows.append(f"<tr><td>{y}</td>{cells}<td><b>{pct(X['yearly'].get(y), 1)}</b></td><td>{pct(X['spy_yearly'].get(y), 1)}</td></tr>")
    return f'<div class="tscroll"><table class="heat"><thead><tr><th>Year</th>{"".join(f"<th>{m}</th>" for m in MONTHS)}<th>{label}</th><th>SPY</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
def ep_table(eps, label, bond=False):
    r = "".join(f"<tr><td>{e['name']}<div class='note'>{e['start']} → {e['end']}</div></td><td>{pct(e['spy'])}</td><td>{pct(e['tlt'])}</td><td><b>{pct(e['book'])}</b></td><td>{pct(e['worst'])}</td></tr>" for e in eps)
    return f'<div class="tscroll"><table><thead><tr><th>{"Bond selloff" if bond else "Equity selloff"} (peak to trough)</th><th>SPY</th><th>TLT</th><th>{label}</th><th>worst point in window</th></tr></thead><tbody>{r}</tbody></table></div>'
def cond_table(X, label):
    rows = "".join(f"<tr><td>{k}</td><td>{v['n']}</td><td><b>{pct(v['book'], 2)}</b></td><td>{v['hit']}%</td><td>{pct(v['spy'], 2)}</td><td>{pct(v['tlt'], 2)}</td></tr>" for k, v in X["conditional"].items())
    return f'<div class="tscroll"><table><thead><tr><th>Month type ({X["stats"]["start"][:4]}–{X["stats"]["end"][:4]})</th><th>n</th><th>{label} avg</th><th>hit rate</th><th>SPY avg</th><th>TLT avg</th></tr></thead><tbody>{rows}</tbody></table></div>'
def head_tiles(x):
    return f'''<div class="grid">
<div class="tile"><div class="k">CAGR</div><div class="v">{x['cagr']:.1f}%</div><div class="s">cash yield included</div></div>
<div class="tile"><div class="k">Volatility</div><div class="v">{x['vol']:.1f}%</div><div class="s">monthly, annualised</div></div>
<div class="tile"><div class="k">Sharpe · Sortino</div><div class="v">{x['sharpe']:.2f} · {x['sortino']:.2f}</div><div class="s">2nd half {x['sharpe_2h']:.2f}</div></div>
<div class="tile"><div class="k">Max drawdown</div><div class="v">{x['maxdd']:.1f}%</div><div class="s">month-end {x['maxdd_monthly']:.1f}%</div></div>
<div class="tile"><div class="k">Calmar</div><div class="v">{x['calmar']:.2f}</div><div class="s">longest DD {int(x['dd_duration_days'])} days</div></div>
<div class="tile"><div class="k">Beta · down-beta</div><div class="v">{x['beta']:.2f} · {x['down_beta']:.2f}</div><div class="s">vs SPY, monthly</div></div>
</div>'''
def risk_tiles(x):
    return f'''<div class="grid">
<div class="tile"><div class="k">Worst month</div><div class="v">{x['worst_month']:.1f}%</div><div class="s">{x.get('worst_month_label', '')}</div></div>
<div class="tile"><div class="k">Best month</div><div class="v">{x['best_month']:+.1f}%</div><div class="s">{x.get('best_month_label', '')}</div></div>
<div class="tile"><div class="k">Worst 3 months</div><div class="v">{x['worst_3m']:.1f}%</div></div>
<div class="tile"><div class="k">Worst 12 months</div><div class="v">{x['worst_12m']:.1f}%</div></div>
<div class="tile"><div class="k">VaR 95 · CVaR 95</div><div class="v">{x['var95_m']:.1f}% · {x['cvar95_m']:.1f}%</div><div class="s">monthly</div></div>
<div class="tile"><div class="k">Positive months</div><div class="v">{x['pct_pos_months']:.0f}%</div><div class="s">{x['months']} months</div></div>
<div class="tile"><div class="k">Skew · kurtosis</div><div class="v">{x['skew_m']:.2f} · {x['kurt_m']:.1f}</div><div class="s">monthly returns</div></div>
<div class="tile"><div class="k">In SPY down months</div><div class="v">{x['avg_in_spy_down_m']:+.1f}%</div><div class="s">average month</div></div>
<div class="tile"><div class="k">In SPY's 10 worst</div><div class="v">{x['avg_in_spy_worst10']:+.1f}%</div><div class="s">average month</div></div>
</div>'''
def charts_js(X, label, contrib_series):
    """contrib_series: list of (key, legend label, css var)."""
    years = sorted(X["contrib_by_year"]); cb = X["contrib_by_year"]
    data = dict(curve=X["curve"], contrib=dict(years=years, **{k: [cb[y].get(k, 0) for y in years] for k, _, _ in contrib_series}))
    mk = ",".join(f"mk('{lab}',C['{k}'],css('{var}'))" for k, lab, var in contrib_series)
    return f"""<script>
const D={json.dumps(data)};
const css=n=>getComputedStyle(document.documentElement).getPropertyValue(n).trim();
let charts=[];
function build(){{
  charts.forEach(c=>c.destroy());charts=[];
  const ink2=css('--ink2'),line=css('--line'),book=css('--book'),spy=css('--spy'),tlt=css('--tlt');
  Chart.defaults.color=ink2;Chart.defaults.borderColor=line;Chart.defaults.font.family=css('--font');
  const common={{responsive:true,maintainAspectRatio:false,animation:false,interaction:{{mode:'index',intersect:false}},plugins:{{legend:{{display:false}},tooltip:{{callbacks:{{label:c=>` ${{c.dataset.label}}: ${{c.parsed.y.toFixed(1)}}`}}}}}},elements:{{point:{{radius:0,hitRadius:8}},line:{{borderWidth:2,tension:0}}}}}};
  const xs={{ticks:{{maxTicksLimit:10,callback:(v,i)=>D.curve.dates[i].slice(0,4)}},grid:{{display:false}}}};
  charts.push(new Chart(document.getElementById('eq'),{{type:'line',data:{{labels:D.curve.dates,datasets:[{{label:'{label}',data:D.curve.book,borderColor:book}},{{label:'SPY',data:D.curve.spy,borderColor:spy}},{{label:'TLT',data:D.curve.tlt,borderColor:tlt}}]}},options:{{...common,scales:{{x:xs,y:{{type:'logarithmic',ticks:{{callback:v=>[50,100,200,400,800,1600,3200].includes(v)?v:null}},grid:{{color:line}}}}}}}}}}));
  charts.push(new Chart(document.getElementById('dd'),{{type:'line',data:{{labels:D.curve.dates,datasets:[{{label:'{label} DD',data:D.curve.book_dd,borderColor:book,fill:true,backgroundColor:book+'22'}},{{label:'SPY DD',data:D.curve.spy_dd,borderColor:spy}}]}},options:{{...common,scales:{{x:xs,y:{{ticks:{{callback:v=>v+'%'}},grid:{{color:line}}}}}}}}}}));
  const C=D.contrib;const mk=(l,d,c)=>({{label:l,data:d,backgroundColor:c,borderColor:css('--panel'),borderWidth:1,borderSkipped:false,borderRadius:2}});
  charts.push(new Chart(document.getElementById('cb'),{{type:'bar',data:{{labels:C.years,datasets:[{mk}]}},options:{{...common,interaction:{{mode:'index'}},scales:{{x:{{stacked:true,grid:{{display:false}}}},y:{{stacked:true,ticks:{{callback:v=>v+'%'}},grid:{{color:line}}}}}}}}}}));
}}
build();
</script>"""
def legend(items): return '<div class="legend">' + "".join(f'<span style="--c:var({v})">{t}</span>' for t, v in items) + "</div>"
def doc(title, body):
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{title} — ZembiHF</title>{FONTS}{CSS}{CHARTJS}</head><body>
<div class="wrap">{EYEBROW}{body}</div>
<script src="/strategy-desk.js" defer></script></body></html>
"""

# ---------- margin at retail brokers ----------
def margin_section(key, label, disp=False):
    r = MG[key]; adm = MG["admirals_price_sleeves_only"]["usage"]
    def row(name, u, acct, acct70, scale, scale70):
        return f"<tr><td>{name}</td><td>{u['median']:.0f}%</td><td>{u['p95']:.0f}%</td><td><b>{u['max']:.0f}%</b><div class='note'>{u['max_date']}</div></td><td>${acct}k</td><td>${acct70}k</td><td>{scale:.2f}×</td><td>{scale70:.2f}×</td></tr>"
    rows = row("Reg-T (IBKR or tastytrade margin account), TLT via /ZB", r["regt_futures"], r["acct_per_100k_regt"], r["acct_per_100k_regt_70"], r["max_scale_regt_100"], r["max_scale_regt_70"])
    if not disp: rows += row("Reg-T, TLT held as shares", r["regt_shares"], round(r["regt_shares"]["max"]), round(r["regt_shares"]["max"] / 0.7), round(1 / r["regt_shares"]["max"] * 100, 2), round(0.7 / r["regt_shares"]["max"] * 100, 2))
    rows += row("Portfolio margin (IBKR from $110k, tastytrade from $125k)", r["pm_futures"], r["acct_per_100k_pm"], r["acct_per_100k_pm_70"], r["max_scale_pm_100"], r["max_scale_pm_70"])
    rows += row("Portfolio margin, house stress ±15% on every underlying", r["pm_house15"], round(r["pm_house15"]["max"]), round(r["pm_house15"]["max"] / 0.7), round(1 / r["pm_house15"]["max"] * 100, 2), round(0.7 / r["pm_house15"]["max"] * 100, 2))
    pmc = r["pm_components_median"]; rtc = r["regt_components_median"]
    comps = ", ".join(f"{k} {v:.0f}%" for k, v in pmc.items() if v > 0); compsr = ", ".join(f"{k} {v:.0f}%" for k, v in rtc.items() if v > 0)
    one = MG["Dispersion sleeve at 1x"]
    text = (f"<p>Requirement at cycle entry as a share of strategy equity, {MG['cycles']} cycles {MG['period'][0][:4]}–{MG['period'][1][:4]}, from the actual legs: Reg-T per position (naked-short and straddle rules, 50% on stock hedges) and a TIMS-style portfolio-margin stress (SPY ±12%, single names ±15%, no cross-sleeve offsets). "
            f"Sector ETFs at 50% (Reg-T) or 15% (PM), TLT at 4% via /ZB futures, the TLT straddle at 20% of the underlying plus premium plus the hedge (Reg-T) or the stress loss net of premium (PM). "
            f"<b>Account per $100k</b> is the account size that keeps the backtest's worst cycle under 100% (or under a 70% working rail) of equity; <b>max scale</b> is the multiple of the published sizing that fits in a $100k-per-$100k account.</p>")
    concl = (f"<p><b>What this means.</b> Under Reg-T the option book alone needs {rtc['option book']:.0f}% of equity in a median cycle, so {label} does not fit a plain margin account at its published size: the most you can run is {r['max_scale_regt_70']:.2f}× of it with a working buffer "
             f"({'the option book at about ' + str(round(r['max_scale_regt_70'] * 3.75, 1)) + '× notional' if disp else 'sector basket ' + str(round(r['max_scale_regt_70'] * 100)) + '%, option book ' + str(round(r['max_scale_regt_70'] * 3.75, 2)) + '×, TLT ' + str(round(r['max_scale_regt_70'] * 37.5)) + '%, straddle ' + str(round(r['max_scale_regt_70'] * 75)) + '%'}). "
             f"With portfolio margin the median need is {r['pm_futures']['median']:.0f}% ({comps}) and the worst cycle {r['pm_futures']['max']:.0f}%, so the published size fits with room to {r['max_scale_pm_100']:.2f}× before a margin call on the backtest path and {r['max_scale_pm_70']:.2f}× with the 70% rail. "
             f"Portfolio margin is the binding requirement: IBKR enables it from $110k net liquidation and tastytrade from $125k, both drop it below $100k. A {abs((D if disp else P)['stats']['maxdd']):.0f}% drawdown from $125k lands on the $100k floor, so the practical minimum is about $150k and the comfortable size $175k and above; below the PM floor only the Reg-T line above is available. "
             f"Dispersion at 1× notional (no leverage) fits Reg-T at {one['regt_futures']['median']:.0f}% median usage and {one['regt_futures']['max']:.0f}% at the worst cycle, which is the honest size for a sub-$100k account.</p>"
             f"<p><b>Admirals</b> (and any CFD broker) cannot hold the option legs: no listed US options, so neither the option book nor the TLT straddle exists there. The two price sleeves can be run as ETF CFDs at 20% margin ({adm['median']:.0f}% of equity in a median cycle, {adm['max']:.0f}% at most), paying overnight financing of roughly the benchmark rate plus 2.5–3% on the long notional, which is a 3–4 point drag on the sector sleeve in a full year on.</p>")
    return f"""<h2>Margin and account size at retail brokers</h2>{text}
<div class="panel"><div class="tscroll"><table><thead><tr><th>Account type</th><th>median</th><th>p95</th><th>worst cycle</th><th>account per $100k (100%)</th><th>account per $100k (70% rail)</th><th>max scale (100%)</th><th>max scale (70%)</th></tr></thead><tbody>{rows}</tbody></table></div></div>
{concl}"""

# ================= strategy page =================
sl = P["sleeves"]
def sleeve_card(key, title, weight, what, logic, brings, extra=""):
    d = sl[key]
    return f'''<div class="panel sleeve"><h3>{title}</h3><div class="m">{weight}</div><p>{what}</p><p class="note">{logic}</p>
<div class="m">Alone: CAGR {pct(d["cagr"])}, Sharpe {num(d["sharpe"])}, maxDD {pct(d["maxdd"])}, beta {num(d["beta"])}. Book without it: CAGR {pct(d["without_cagr"])}, Sharpe {num(d["without_sharpe"])}, maxDD {pct(d["without_maxdd"])}.</div><p class="note"><b>What it brings:</b> {brings}</p>{extra}</div>'''
sleeves_html = sleeve_card("sector", "1 · Sector trend sleeve", "100% of equity · 3 SPDR sector ETFs",
    "Each third Friday, buy the 3 of 9 S&P sector ETFs (XLK, XLF, XLV, XLY, XLP, XLE, XLI, XLB, XLU) with the highest 12-month return measured to one month ago, equal weight, held only while SPY is above its 200-day average. Each ETF carries a 15% trailing stop to cash until the next cycle.",
    "Logic: time-series trend (the 200-day filter) and cross-sectional sector momentum, both documented premia. The filter is what removes 2008 and 2022; the sector pick adds return at lower vol than single stocks.",
    "the return engine in trending years (2013, 2017, 2021, 2023) and zero exposure in slow bears.")
sleeves_html += sleeve_card("book", "2 · Regime option book (dispersion)", "3.75× equity notional · SPY vs. 30 single names",
    "Put wing: short SPY 25Δ put, long 25Δ puts on the 30 most liquid mega-caps, each delta-hedged weekly, on only when basket implied correlation is above its trailing 2-year 75th percentile (5-day smoothed, 1-day lag). Call wing: short SPY 30Δ call, long single-name 30Δ calls, on only when basket correlation is below 0.30 and VIX below 20. Event wing: short straddles on names with front-month event IV, always on. Cash otherwise.",
    "Logic: index options carry a correlation premium that single-name options do not. It is only worth taking the other side when correlation is extreme in one direction or the other; unconditional dispersion has no edge in this data.",
    "crisis carry: +15 in 2020, +7 in 2022, the post-spike decay months; the book's worst month (Nov 2008) is also its own.",
    '<p class="note"><a href="/Strategies/DefensiveBook/dispersion/">Full tear sheet of this sleeve alone →</a></p>')
sleeves_html += sleeve_card("tlt", "3 · TLT trend sleeve", "38% of equity · /ZB futures or deep calls",
    "Long 20-year Treasuries while TLT is above its 200-day average, rebalanced each third Friday, 15% trailing stop.",
    "Logic: duration pays in equity drawdowns driven by growth fear (2008, 2011, 2020); the trend filter steps aside in rate-driven bear markets (2022).",
    "the 2008 hedge (+13 contribution) and negative correlation with the other sleeves; it costs nothing in 2022 because the filter is off.")
sleeves_html += sleeve_card("straddle", "4 · TLT short straddle", "75% of equity notional · weekly delta hedge",
    "Short 1-month ATM TLT straddle each third Friday, delta-hedged weekly, always on, filled near mid.",
    "Logic: Treasury variance risk premium, about half a vol point on average. Thin, so execution quality decides it; daily or band hedging destroys it.",
    "2 points of CAGR and 0.1 of Sharpe for 3 points of drawdown; uncorrelated with the rest.")
strategy_body = f"""{tabs("strategy")}
<h1>DefensiveBook</h1>
<p class="lede">A four-sleeve book that earns in trends and in correlation spikes and steps aside in between: sector trend, a correlation-gated index-vs-single-name option book, trend-filtered Treasuries and a hedged Treasury straddle. Backtest {st['start']} to {st['end']}, VolVue implied vols, real Cboe index legs, tastytrade costs, portfolio margin. Option legs marked at each day's implied vols through {st['end']}; price sleeves from live ETF prices. Page data as of {P['generated']}.</p>
{head_tiles(st)}

<h2>Growth of 100 (log scale)</h2>
<div class="panel"><div class="chart"><canvas id="eq"></canvas></div>{legend([("DefensiveBook (k=1)", "--book"), ("SPY total return", "--spy"), ("TLT total return", "--tlt")])}</div>
<div class="panel"><div class="chart sm"><canvas id="dd"></canvas></div>{legend([("DefensiveBook drawdown", "--book"), ("SPY drawdown", "--spy")])}</div>

<h2>The four sleeves and what each brings</h2>
<div class="sleeves">{sleeves_html}</div>
<p class="note">Sizing at k=1: sector basket 100% of equity, option book 3.75× equity notional, TLT 38%, straddle 75%. All four rebalance to equity every third Friday. Portfolio-margin usage 37% in a normal month, 79% at the 2008 peak. k scales every sleeve together; Sharpe and Calmar are flat in k, so k is purely a drawdown choice (k=0.75: CAGR 14.5%, maxDD −19%; k=1.25: 23.3%, −32%).</p>

<h2>Contribution by sleeve, per year</h2>
<div class="panel"><div class="chart"><canvas id="cb"></canvas></div>{legend([("sector trend", "--book"), ("option book", "--spy"), ("TLT trend", "--tlt"), ("TLT straddle", "--str"), ("cash yield", "--cash")])}<p class="note">Each bar is the sleeve's dollar P&L in the year as a percentage of equity at the start of that year.</p></div>

<h2>Monthly returns</h2>
<div class="panel">{heat_table(P, "Book")}</div>

<h2>Risk statistics</h2>
{risk_tiles(st)}

<h2>How it reacts to equity and bond selloffs</h2>
<div class="panel">{ep_table(P['equity_episodes'], "DefensiveBook")}</div>
<div class="panel">{ep_table(P['bond_episodes'], "DefensiveBook", bond=True)}</div>
<div class="panel">{cond_table(P, "DefensiveBook")}</div>
<p>The pattern is consistent. A slow equity bear (2008, 2022) is the book's best environment: the trend filter has taken the sector sleeve out, TLT is on where the trend allows, and the correlation gate has the put wing earning the post-spike decay. A fast crash from a calm market (2010, Covid, April 2025) is its worst: the basket is still in because SPY was above its 200-day at entry, and the option book takes an intra-cycle mark loss before the regime switches. A bond selloff is handled by the TLT trend filter: the 2013 taper tantrum, the 2016–18 rate rise and the 2020–23 bond bear were all positive for the book, with TLT exposure off for most of them; the one bond episode that hurt is autumn 2023, when both SPY and TLT fell together and the filter was still on. Months in which both SPY and TLT fall are the book's weakest state.</p>

{margin_section("DefensiveBook (k=1)", "DefensiveBook")}

<h2>What is behind the edge, and what is not</h2>
<ul>
<li>Placebo test: random regime months with the same on-fraction give the option book a median Sharpe of 0.13 against the actual 0.74 (p &lt; 0.001); random months for the SPY and TLT trend filters give 0.66 and 0.17 against 1.03 and 0.56 (p = 0.001). The IV-rank filter on the straddle failed the same test and was dropped.</li>
<li>Removing the best 10 of {st['months']} months leaves Sharpe 1.03; removing 2020, 2013 and 2026 leaves 15.0% at Sharpe 1.09. Deflated Sharpe against a search of 100 to 1000 strategies: 0.997 to 0.984.</li>
<li>Not captured: intraday margin in a vol spike (requirements are measured at cycle entry), fills on the single-name legs in stress, and the in-sample origin of the correlation thresholds (they hold in both halves of the sample). Realistic live expectation: 14–16% a year at Sharpe 0.9–1.1 with a drawdown near 25–30% at k=1.</li>
</ul>
<p class="note">Full research trail and code: the DispersionForRetail repository README (every variant tried, including the ones that failed). <a href="/Strategies/DefensiveBook/status/">Current status and what the book is playing now →</a></p>
{charts_js(P, "DefensiveBook", [("sector", "sector trend", "--book"), ("book", "option book", "--spy"), ("tlt", "TLT trend", "--tlt"), ("straddle", "TLT straddle", "--str"), ("cash", "cash", "--cash")])}"""
(SITE / "DefensiveBook.html").write_text(doc("DefensiveBook", strategy_body))
# ================= dispersion-only page =================
bk = S["book"]; iv = S["iv"]; act = D["wing_on_pct"]; x1 = D["at_1x"]
disp_body = f"""{tabs("dispersion")}
<h1>DefensiveBook — the dispersion sleeve alone</h1>
<p class="lede">The regime option book on its own: SPY index options against options on the 30 most liquid mega-caps, traded only when basket implied correlation is extreme, plus event straddles, with everything else in T-bills. Sized as inside DefensiveBook (3.75× equity notional), so the figures below are the sleeve's own contribution path. Backtest {ds['start']} to {ds['end']}, VolVue implied vols, real Cboe index legs, tastytrade costs. Page data as of {D['generated']}.</p>
{head_tiles(ds)}
<p class="note">At 1× notional (no leverage) the same sleeve returns {x1['cagr']:.1f}% a year at {x1['vol']:.1f}% vol with a {x1['maxdd']:.1f}% drawdown, of which roughly the cash yield is {x1['cagr'] - (ds['cagr'] - x1['cagr']) / 2.75:.1f} points. Sharpe is computed on raw monthly returns including the cash yield.</p>

<h2>What it trades</h2>
<div class="sleeves">
<div class="panel sleeve"><h3>Put wing · correlation high</h3><div class="m">on {act['PW']}% of cycles</div><p>Short SPY 25Δ put, long 25Δ puts on the 30 mega-caps, each leg delta-hedged weekly with stock or SPY. Switched on at the third Friday only when the basket's 5-day implied correlation is above its trailing 2-year 75th percentile (1-day lag).</p><p class="note">Logic: after a correlation spike the index put is rich against the single-name puts; as correlation decays the index leg decays faster than the basket. It is the sleeve's crisis-carry engine (2008 Q4 excepted, 2011, 2020, 2022).</p></div>
<div class="panel sleeve"><h3>Call wing · correlation low</h3><div class="m">on {act['CO']}% of cycles</div><p>Short SPY 30Δ call, long single-name 30Δ calls, delta-hedged weekly. On only when basket correlation is below 0.30 and the 5-day VIX below 20; off otherwise. The two wings are mutually exclusive by construction.</p><p class="note">Logic: in calm, low-correlation tapes single-name upside is cheap relative to index upside and stock-specific moves pay the long legs. It is the sleeve's bull-market earner (2017, 2023, 2026).</p></div>
<div class="panel sleeve"><h3>Event wing · always on</h3><div class="m">on {act['EV']}% of cycles</div><p>Short front-month straddles on the names whose implied vol carries an earnings or event premium at the roll, delta-hedged weekly, sized small per name.</p><p class="note">Logic: the single-name event premium is the most persistent piece of the variance risk premium. It is steady carry that loses in fast crashes (Nov 2008, Mar 2020 before the put wing is on) and in months with large idiosyncratic moves (Nov 2026).</p></div>
</div>
<p class="note">Entry each third Friday, one-month tenor, weekly hedging, fills at the day's implied vols with tastytrade commissions and realistic spreads. Index legs are the real Cboe put-write and buy-write index legs; single-name legs are Black-Scholes at VolVue implied vols with a daily vol-path mark. Cash earns the fed funds rate.</p>

<h2>Growth of 100 (log scale)</h2>
<div class="panel"><div class="chart"><canvas id="eq"></canvas></div>{legend([("Dispersion sleeve (3.75×)", "--book"), ("SPY total return", "--spy"), ("TLT total return", "--tlt")])}</div>
<div class="panel"><div class="chart sm"><canvas id="dd"></canvas></div>{legend([("Dispersion sleeve drawdown", "--book"), ("SPY drawdown", "--spy")])}</div>

<h2>Contribution by wing, per year</h2>
<div class="panel"><div class="chart"><canvas id="cb"></canvas></div>{legend([("put wing", "--pw"), ("call wing", "--co"), ("event straddles", "--ev"), ("cash yield", "--cash")])}<p class="note">Each bar is the wing's dollar P&L in the year as a percentage of equity at the start of that year.</p></div>

<h2>Monthly returns</h2>
<div class="panel">{heat_table(D, "Sleeve")}</div>

<h2>Risk statistics</h2>
{risk_tiles(ds)}

<h2>How it reacts to equity and bond selloffs</h2>
<div class="panel">{ep_table(D['equity_episodes'], "Dispersion sleeve")}</div>
<div class="panel">{ep_table(D['bond_episodes'], "Dispersion sleeve", bond=True)}</div>
<div class="panel">{cond_table(D, "Sleeve")}</div>
<p>On its own the sleeve is a low-beta carry book with a crisis convexity that arrives late: the first leg down of a crash hurts (the event straddles and any open call wing are short vol), then the correlation gate flips the put wing on and the decay months pay. That is why it fits the trend sleeves in DefensiveBook rather than replacing them: alone, 2008 is flat and 2019 is negative; inside the book those years are carried by TLT and by being in cash.</p>

{margin_section("Dispersion sleeve alone (3.75x)", "the dispersion sleeve", disp=True)}

<h2>What is on now</h2>
<div class="grid">
<div class="tile"><div class="k">Put wing</div><div class="v">{onoff(bk['put_wing_on'])}</div><div class="s">corr pct {iv['bcor_pct_2y']:.2f} vs 0.75 gate</div></div>
<div class="tile"><div class="k">Call wing</div><div class="v">{onoff(bk['call_wing_on'])}</div><div class="s">corr {iv['bcor_5d']:.2f} &lt; 0.30 · VIX {iv['vix_5d']:.1f} &lt; 20</div></div>
<div class="tile"><div class="k">Event straddles</div><div class="v"><span class="pill on">ON</span></div><div class="s">always</div></div>
<div class="tile"><div class="k">Year to date</div><div class="v">{S['backtest'].get('disp_perf', {}).get('YTD', 0):+.1f}%</div><div class="s">marked {S['backtest']['last_run']}</div></div>
</div>
<p class="note">Signals as of {S['asof']}; next roll {S['next_cycle']}. Live cycle, MTD, QTD and YTD for the sleeve and for the whole book: <a href="/Strategies/DefensiveBook/status/">status page →</a></p>
{charts_js(D, "Dispersion sleeve", [("PW", "put wing", "--pw"), ("CO", "call wing", "--co"), ("EV", "event straddles", "--ev"), ("cash", "cash", "--cash")])}"""
(SITE / "DefensiveBook_dispersion.html").write_text(doc("DefensiveBook dispersion sleeve", disp_body))
# ================= status page =================
ls = S["live_sleeves"]; rank = S["sectors"]["rank_now"]
g_pct = iv["bcor_pct_2y"]; g_vix = iv["vix_5d"]
def gauge(val, lo, hi, thr):
    w = max(0, min(100, (val - lo) / (hi - lo) * 100)); t = max(0, min(100, (thr - lo) / (hi - lo) * 100))
    return f'<div class="gauge"><i style="width:{w:.0f}%"></i><b style="left:{t:.0f}%"></b></div>'
bt = S["backtest"]; live_book = bt.get("legs_source") == "live monthly run"; bperf = bt.get("book_perf", {}); dperf = bt.get("disp_perf", {})
perf_rows = "".join(f"<tr><td>{k}</td><td><b>{pct(bperf.get(k), 2) if live_book else '–'}</b></td><td>{pct(dperf.get(k), 2) if live_book else '–'}</td><td>{pct(v['sector_sleeve'], 2)}</td><td>{pct(v['tlt_sleeve'], 2)}</td><td>{pct(v['spy'], 2)}</td><td>{pct(v['tlt'], 2)}</td></tr>" for k, v in ls.items())
perf_note = (f"Whole-book and dispersion-sleeve figures are from the monthly production run through {bt['last_run']} (option legs marked at the day's implied vols, price sleeves from ETF prices). Sector and TLT sleeve columns are their contribution to book equity." if live_book else
             f"Price-based sleeves are marked live from ETF prices. The option book and the straddle are marked at each monthly production run; the last full run is {bt['last_run']}.")
wc = bt.get("wing_cycle_pct", {})
status_body = f"""{tabs("status")}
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
<p><b>Option book:</b> {"put-wing dispersion is on (short SPY 25Δ put against long single-name 25Δ puts)" if bk['put_wing_on'] else "put wing off"}; {"call-wing dispersion is on (short SPY 30Δ call against long single-name 30Δ calls, delta-hedged weekly)" if bk['call_wing_on'] else "call wing off"}; event straddles on this month's event names. Cycle-to-date by wing: {", ".join(f"{n} {v:+.2f}%" for n, v in wc.items()) if wc else "–"} of equity.</p>
<p><b>Rates:</b> {"long TLT via /ZB" if S['tlt']['on_at_entry'] else "no duration; TLT is below its 200-day average"}; short TLT ATM straddle, hedged weekly.</p>
</div>

<h2>Indicators we are waiting on</h2>
<div class="panel">
<p><b>Correlation percentile (2-year), gate 0.75 for the put wing</b> — now {g_pct:.2f}{" (ON)" if bk['put_wing_on'] else f", {bk['put_wing_gap_pct']:+.0f} points from switching on"}</p>{gauge(g_pct, 0, 1, 0.75)}
<p><b>Basket correlation level, gate 0.30 for the call wing</b> — now {iv['bcor_5d']:.2f}{" (below gate)" if iv['bcor_5d'] < 0.30 else f", {iv['bcor_5d']-0.30:+.2f} above the gate"}</p>{gauge(iv['bcor_5d'], 0, 0.8, 0.30)}
<p><b>VIX (5-day), gate 20 for the call wing</b> — now {g_vix:.1f}{" (below gate)" if g_vix < 20 else f", {g_vix-20:+.1f} above the gate"}</p>{gauge(g_vix, 10, 40, 20)}
<p><b>SPY vs 200-day</b> — {S['spy']['dist_pct']:+.1f}%; a close above {S['spy']['ma200']} by {S['next_cycle']} would put the sector sleeve back on with the top three sectors by 12-1 momentum.</p>
<p><b>TLT vs 200-day</b> — {S['tlt']['dist_pct']:+.1f}%; a close above {S['tlt']['ma200']} by {S['next_cycle']} switches the duration sleeve on.</p>
<p class="note">A 5-day VIX above 20 at the next rebalance turns the call wing off; a correlation percentile above 0.75 turns the put wing on. The two wings are mutually exclusive by construction.</p>
</div>

<h2>Performance</h2>
<div class="panel"><div class="tscroll"><table><thead><tr><th>Period</th><th>DefensiveBook (k=1)</th><th>Dispersion sleeve</th><th>Sector sleeve</th><th>TLT sleeve</th><th>SPY</th><th>TLT</th></tr></thead><tbody>{perf_rows}</tbody></table></div>
<p class="note">{perf_note}</p></div>

<h2>What's next</h2>
<ul>
<li>{S['next_cycle']}: rebalance. Sector sleeve re-enters only if SPY closes above its 200-day; TLT sleeve only if TLT does.</li>
<li>Option book: roll the call wing if VIX stays under 20 and correlation under 0.30 at the close; otherwise it goes to cash. Event straddles roll on the new month's event list.</li>
<li>Straddle: re-sell the ATM TLT straddle at the roll, hedge each Friday.</li>
<li>A correlation spike (percentile above 0.75) is the trigger that would move the book to its crisis posture: put wing on, call wing off.</li>
</ul>"""
(SITE / "DefensiveBook_status.html").write_text(doc("DefensiveBook status", status_body))
print("written", *(f"{n}={(SITE / n).stat().st_size}" for n in ("DefensiveBook.html", "DefensiveBook_dispersion.html", "DefensiveBook_status.html")))
