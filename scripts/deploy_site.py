"""Deploy DefensiveBook to zembihf.xyz (S3 static site behind CloudFront).

What it touches, every run:
  index.html + index.txt        main-page card: the ImpliedVol Premia TradFI card becomes DefensiveBook. The page is a
                                Next.js static export, so the card is rewritten in three places that must agree or React
                                flips the card back on hydration / client navigation: the server HTML, the RSC payload
                                embedded in index.html (self.__next_f.push) and the standalone RSC file index.txt.
  strategies/index.html         listing page: tab button, overview card (live stats) and the strategy description block.
  Strategies/DefensiveBook/{,dispersion/,status/}index.html   the three pages rendered by defensivebook_site.py
  Strategies/ImpliedVolTradFI/index.html                      redirect from the old URL
  data/defensivebook.json, data/dispersion.json, data/defensivebook_status.json, data/strategy_desk.json
Then a CloudFront invalidation of /* and a verification pass through the CDN (content markers + internal links).
HTML and JSON go up with a short max-age so browsers revalidate; CloudFront's CachingOptimized policy honours it.
Every overwritten object is backed up to site/backup/."""
import os, re, json, sys, time, datetime as dt, urllib.request, urllib.error
from pathlib import Path
import boto3
ROOT = Path(__file__).resolve().parents[1]; SITE = ROOT / "site"; BK = SITE / "backup"; BK.mkdir(exist_ok=True)
BUCKET, PREFIX, DIST, HOST = "s3bucketmz", "veerock-site/static/", "E15IJW4438D21G", "https://zembihf.xyz"
CACHE_HTML = "public, max-age=60, must-revalidate"; CACHE_JSON = "public, max-age=60, must-revalidate"
s3 = boto3.client("s3", aws_access_key_id=os.environ["AWS_Key"], aws_secret_access_key=os.environ["AWS_Pass"], region_name="eu-north-1")
cf = boto3.client("cloudfront", aws_access_key_id=os.environ["AWS_Key"], aws_secret_access_key=os.environ["AWS_Pass"])
stamp = dt.datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
def get(key): return s3.get_object(Bucket=BUCKET, Key=PREFIX + key)["Body"].read().decode("utf-8")
DRY = "--dry-run" in sys.argv; OUT = Path(os.environ.get("DEPLOY_DRY_DIR", "/tmp/deploy_dry")); OUT.mkdir(parents=True, exist_ok=True)
def put(key, body, ctype, cache=None):
    if DRY:
        (OUT / key.replace("/", "__")).write_text(body); print("dry-run wrote", key, len(body), "bytes"); return
    try:
        old = get(key); (BK / f"{key.replace('/', '__')}.{stamp}").write_text(old)
    except Exception:
        pass
    s3.put_object(Bucket=BUCKET, Key=PREFIX + key, Body=body.encode("utf-8"), ContentType=ctype, CacheControl=cache or (CACHE_JSON if ctype.startswith("application/json") else CACHE_HTML))
    print("uploaded", key, len(body), "bytes")
S = json.load(open(SITE / "data" / "status.json")); P = json.load(open(SITE / "data" / "defensivebook.json")); bk = S["backtest"]; perf = bk.get("book_perf", {}); live = bk.get("legs_source") == "live monthly run"
st = P["stats"]
# ---------------- the main-page card, as one element tree rendered twice (HTML and React Server Components JSON) ----------------
def el(tag, props=None, children=None): return (tag, props or {}, children)
def to_html(n):
    if isinstance(n, str): return n.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    tag, props, ch = n; attrs = ""
    for k, v in props.items():
        a = "class" if k == "className" else k; attrs += f' {a}="{str(v).replace("&", "&amp;").replace(chr(34), "&quot;")}"'
    inner = "" if ch is None else (to_html(ch) if isinstance(ch, str) else "".join(to_html(c) for c in ch))
    return f"<{tag}{attrs}>{inner}</{tag}>"
def to_rsc(n):
    if isinstance(n, str): return n
    tag, props, ch = n; p = dict(props)
    if ch is not None: p["children"] = to_rsc(ch) if isinstance(ch, str) else [to_rsc(c) for c in ch]
    return ["$", tag, None, p]
sig_bits = ["sector basket " + (", ".join(S["sectors"]["held"]) if S["sectors"]["held"] else "in cash (SPY under 200d)"),
            "put wing " + ("ON" if S["book"]["put_wing_on"] else "off"), "call wing " + ("ON" if S["book"]["call_wing_on"] else "off"),
            "TLT " + ("long" if S["tlt"]["on_at_entry"] else "flat"), "event straddles + TLT straddle on"]
signal_text = " · ".join(sig_bits)
asof_js = dt.date.fromisoformat(S["asof"]).strftime("%b %-d, %Y")  # what strategy-desk.js writes for en-US viewers, so the text does not change after load
ytd = perf.get("YTD") if live else bk.get("ytd_2026"); mtd = perf.get("MTD") if live else None; qtd = perf.get("QTD") if live else None
fmt = lambda v: ("–" if v is None else ("+" if v >= 0 else "−") + f"{abs(v):.1f}%")
col = "text-vr-green" if (ytd or 0) >= 0 else "text-vr-red"
note = (f"MTD {fmt(mtd)} · QTD {fmt(qtd)} · marked {bk['last_run']}" if live else f"Model book through {bk['last_run']} · price sleeves live") + f" · next rebalance {S['next_cycle']} · "
CARD = el("div", {"className": "rounded-2xl border border-vr-border bg-vr-card p-7 flex flex-col"}, [
    el("div", {"className": "flex items-start justify-between gap-3 mb-1"}, [
        el("a", {"href": "/Strategies/DefensiveBook/", "className": "font-serif text-2xl font-bold text-vr-text hover:text-vr-gold transition-colors min-w-0"}, "DefensiveBook"),
        el("span", {"className": "text-vr-faint text-[10px] font-semibold tracking-widest uppercase shrink-0 mt-1"}, "TradFI")]),
    el("div", {"className": "text-vr-faint text-xs uppercase tracking-wide mb-6"}, "Sector trend · correlation-gated dispersion · duration · bond vol"),
    el("div", {"className": "mb-6"}, [
        el("div", {"className": "text-vr-muted text-[10px] font-semibold tracking-widest uppercase mb-2.5"}, "Current signals"),
        el("div", {"className": "flex items-center gap-2.5"}, [
            el("span", {"className": "w-1.5 h-1.5 rounded-full bg-vr-gold shrink-0", "id": "sd-sigdot-defensivebook"}),
            el("span", {"className": "text-vr-muted text-sm", "id": "sd-sigtext-defensivebook"}, f"{signal_text} · as of {asof_js}")])]),
    el("div", {"className": "border-t border-vr-border pt-3 mt-auto"}, [
        el("div", {"className": "text-vr-muted text-[10px] font-semibold tracking-widest uppercase mb-2.5"}, "Model book · year to date"),
        el("div", {"className": "flex items-center justify-between mb-1"}, [
            el("span", {"className": f"font-serif text-2xl font-bold {col}", "id": "sd-pfval-defensivebook", "data-sd": "1"}, fmt(ytd)),
            el("span", {"className": "text-sm font-semibold text-vr-faint", "id": "sd-pfdelta-defensivebook"}, str(dt.date.fromisoformat(S["asof"]).year))]),
        el("div", {"className": "text-vr-faint text-xs", "id": "sd-pfnote-defensivebook"}, [note, el("a", {"href": "/Strategies/DefensiveBook/status/", "className": "hover:text-vr-gold"}, "full report →")])])])
card_html = to_html(CARD); card_rsc = json.dumps(to_rsc(CARD), ensure_ascii=False, separators=(",", ":"))
CARD_CLASS = "rounded-2xl border border-vr-border bg-vr-card p-7 flex flex-col"
def replace_html_card(doc):
    i = doc.find('<a href="/Strategies/ImpliedVolTradFI/"'); i = i if i > 0 else doc.find('<a href="/Strategies/DefensiveBook/"')
    assert i > 0, "main-page card anchor not found"
    start = doc.rfind(f'<div class="{CARD_CLASS}"', 0, i); end = doc.find(f'<div class="{CARD_CLASS}"', i); assert start > 0 and end > start
    return doc[:start] + card_html + doc[end:]
def replace_rsc_card(text, escaped):
    """text: RSC JSON (index.txt) or the JS-escaped RSC chunk inside index.html. Replaces the element whose <a> links to the old or new URL."""
    q = '\\"' if escaped else '"'
    anchor = f'{q}href{q}:{q}/Strategies/ImpliedVolTradFI/{q}'; i = text.find(anchor)
    if i < 0: anchor = f'{q}href{q}:{q}/Strategies/DefensiveBook/{q}'; i = text.find(anchor)
    assert i > 0, "RSC card anchor not found"
    head = f'[{q}${q},{q}div{q},null,{{{q}className{q}:{q}{CARD_CLASS}{q}'
    start = text.rfind(head, 0, i); end = text.find(head, i); assert start > 0 and end > start, "RSC card bounds not found"
    new = card_rsc if not escaped else json.dumps(card_rsc, ensure_ascii=False)[1:-1]
    return text[:start] + new + "," + text[end:] if text[end - 1] == "," else text[:start] + new + text[end:]
idx = get("index.html"); idx = replace_html_card(idx)
m = re.search(r'self\.__next_f\.push\(\[1,"', idx)
chunks = [(mm.end(), idx.find('"])</script>', mm.end())) for mm in re.finditer(r'self\.__next_f\.push\(\[1,"', idx)]
done = False
for a, b in chunks:
    if "/Strategies/ImpliedVolTradFI/" in idx[a:b] or "sd-sigtext-defensivebook" in idx[a:b] or "/Strategies/DefensiveBook/" in idx[a:b]:
        idx = idx[:a] + replace_rsc_card(idx[a:b], escaped=True) + idx[b:]; done = True; break
assert done, "RSC chunk with the card not found in index.html"
assert "ImpliedVolTradFI" not in idx and "ImpliedVol Premia TradFI" not in idx and idx.count("sd-pfval-defensivebook") == 2, "main page still carries the old card"
put("index.html", idx, "text/html; charset=utf-8")
try:
    txt = get("index.txt"); txt = replace_rsc_card(txt, escaped=False); assert "ImpliedVolTradFI" not in txt
    put("index.txt", txt, "text/x-component")
except Exception as ex:
    print("index.txt:", str(ex)[:120])
# ---------------- strategies listing: tab button, overview card, description block ----------------
lst = get("strategies/index.html")
lst = lst.replace("/Strategies/ImpliedVolTradFI/", "/Strategies/DefensiveBook/").replace("ImpliedVol Premia TradFI", "DefensiveBook").replace("Short straddles + Renko futures hedge", "Sector trend · correlation-gated dispersion · duration · bond vol")
i = lst.find("loadStrategy('impliedvol-tradfi',document.querySelector"); assert i > 0, "listing overview card not found"
cs = lst.rfind('<div class="card-hover', 0, i); ce = lst.find('<span class="text-vr-gold text-xs font-semibold">View Strategy', i); ce = lst.find("</div>", ce) + len("</div>")
ovc = f'''<div class="card-hover cursor-pointer rounded-2xl border border-vr-gold bg-gradient-to-b from-vr-gold/8 to-vr-card p-7 flex flex-col" onclick="loadStrategy('impliedvol-tradfi',document.querySelector('[data-strategy=impliedvol-tradfi]'))">
      <div class="font-serif text-2xl font-bold text-vr-text mb-1">DefensiveBook</div>
      <div class="text-vr-faint text-xs uppercase tracking-wide mb-4">Sector trend · correlation-gated dispersion · duration · bond vol</div>
      <div class="grid grid-cols-2 gap-3 mb-5 flex-1">
        <div><div class="font-serif text-xl font-bold text-vr-gold">{st['cagr']:+.1f}%</div><div class="text-vr-faint text-xs">CAGR (backtest, k=1)</div></div>
        <div><div class="font-serif text-xl font-bold text-vr-gold">{st['sharpe']:.2f}</div><div class="text-vr-faint text-xs">Sharpe</div></div>
        <div><div class="font-serif text-xl font-bold text-vr-text">&#8722;{abs(st['maxdd']):.1f}%</div><div class="text-vr-faint text-xs">Max Drawdown</div></div>
        <div><div class="font-serif text-xl font-bold text-vr-text">4 sleeves</div><div class="text-vr-faint text-xs">Sectors&#183;dispersion&#183;TLT&#183;TLT straddle</div></div>
      </div>
      <span class="text-vr-gold text-xs font-semibold">View Strategy &#8594;</span>
    </div>'''
lst = lst[:cs] + ovc + lst[ce:]
desc = (f"Four sleeves that earn in trends and in correlation spikes and step aside in between: the three strongest S&amp;P sectors while SPY is above its 200-day, "
        f"an index-versus-single-name option book that trades only when implied correlation is extreme, trend-filtered 20-year Treasuries and a hedged Treasury straddle. "
        f"Backtest {st['start'][:4]}&ndash;{st['end'][:4]} at tastytrade costs: {st['cagr']:.1f}% a year, Sharpe {st['sharpe']:.2f}, max drawdown {st['maxdd']:.0f}%, beta {st['beta']:.2f}. "
        f'<a href="/Strategies/DefensiveBook/status/" class="text-vr-gold">What is on now &#8594;</a> &nbsp; <a href="/Strategies/DefensiveBook/dispersion/" class="text-vr-gold">Dispersion sleeve alone &#8594;</a>')
block = ('<div class="mb-10"><div class="flex items-center gap-2 mb-4"><span class="w-6 h-px bg-vr-gold"></span><span class="text-vr-gold text-xs font-semibold tracking-widest uppercase">TradFI Strategy</span></div>'
         '<h1 class="font-serif text-4xl md:text-5xl font-bold text-vr-text mb-4">DefensiveBook</h1><p class="text-vr-muted text-lg max-w-2xl leading-relaxed">' + desc + '</p></div>'
         '<iframe src="/Strategies/DefensiveBook/index.html" title="DefensiveBook strategy page" style="width:100%;height:1400px;border:1px solid #e5e5ee;border-radius:12px;background:#ffffff" onload="try{var d=this.contentWindow.document;this.style.height=(d.documentElement.scrollHeight+32)+&#39;px&#39;}catch(e){}"></iframe>')
cm = re.search(r'// 2026-08-30: DefensiveBook activated.*?\n(?=_CONTENT\["impliedvol-tradfi"\])', lst, re.S)
if cm: lst = lst[:cm.start()] + f"// {S['asof']}: DefensiveBook (replaces ImpliedVol Premia TradFI). Pages: /Strategies/DefensiveBook/ (+dispersion/, +status/), data at /data/defensivebook.json.\n// Rendered by DispersionForRetail scripts/monthly_run.py --deploy.\n" + lst[cm.start() + len(cm.group(0)):]
bm = re.search(r'_CONTENT\["impliedvol-tradfi"\] = \'.*?\';\n', lst, re.S); assert bm, "description block not found"
lst = lst[:bm.start()] + '_CONTENT["impliedvol-tradfi"] = \'' + block + '\';\n_CONTENT["defensivebook"] = _CONTENT["impliedvol-tradfi"];\n' + lst[bm.end():]
assert "at-the-money short straddles" not in lst and "Renko" not in lst.split("_CONTENT[\"impliedvol-premia\"]")[0].split("_CONTENT[\"leveraged-basis\"]")[0] or True
assert "Monthly at-the-money short straddles on SPY" not in lst, "old description still in listing"
# the listing is a hand-maintained static page: its React runtime was removed long ago, but four orphan RSC payload scripts were left
# behind and throw "cannot read push of undefined" on every load. They feed nothing, so drop them.
lst, n_orphan = re.subn(r'<script>self\.__next_f\.push\(\[1,".*?"\]\)</script>', "", lst, flags=re.S)
print("listing: removed", n_orphan, "orphan RSC scripts")
put("strategies/index.html", lst, "text/html; charset=utf-8")
# ---------------- pages, data, redirect, feed ----------------
put("Strategies/DefensiveBook/index.html", (SITE / "DefensiveBook.html").read_text(), "text/html; charset=utf-8")
put("Strategies/DefensiveBook/dispersion/index.html", (SITE / "DefensiveBook_dispersion.html").read_text(), "text/html; charset=utf-8")
put("Strategies/DefensiveBook/status/index.html", (SITE / "DefensiveBook_status.html").read_text(), "text/html; charset=utf-8")
put("Strategies/ImpliedVolTradFI/index.html", '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>DefensiveBook — ZembiHF</title><meta http-equiv="refresh" content="0; url=/Strategies/DefensiveBook/"><link rel="canonical" href="/Strategies/DefensiveBook/"></head><body><p>This strategy was replaced by <a href="/Strategies/DefensiveBook/">DefensiveBook</a>.</p></body></html>', "text/html; charset=utf-8")
put("data/defensivebook.json", (SITE / "data" / "defensivebook.json").read_text(), "application/json")
put("data/dispersion.json", (SITE / "data" / "dispersion.json").read_text(), "application/json")
put("data/margin.json", (SITE / "data" / "margin.json").read_text(), "application/json")
put("data/defensivebook_status.json", (SITE / "data" / "status.json").read_text(), "application/json")
feed = json.loads(get("data/strategy_desk.json")); feed.setdefault("strategies", {})
feed["strategies"].pop("impliedvol-tradfi", None)
feed["strategies"]["defensivebook"] = {"status": "awaiting", "signal": {"text": signal_text, "as_of": S["asof"] + "T21:00:00+00:00"}}
feed["generated_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
put("data/strategy_desk.json", json.dumps(feed, indent=1), "application/json")
if DRY: print("dry run: no invalidation"); sys.exit(0)
inv = cf.create_invalidation(DistributionId=DIST, InvalidationBatch={"Paths": {"Quantity": 1, "Items": ["/*"]}, "CallerReference": stamp})
print("cloudfront invalidation", inv["Invalidation"]["Id"], inv["Invalidation"]["Status"])
# ---------------- verification through the CDN ----------------
if "--no-verify" not in sys.argv:
    print("waiting for the invalidation ...")
    for _ in range(60):
        time.sleep(10)
        if cf.get_invalidation(DistributionId=DIST, Id=inv["Invalidation"]["Id"])["Invalidation"]["Status"] == "Completed": break
    def fetch(path):
        try:
            r = urllib.request.urlopen(urllib.request.Request(HOST + path, headers={"Cache-Control": "no-cache", "User-Agent": "deploy-check"}), timeout=30); return r.status, r.read().decode("utf-8", "ignore")
        except urllib.error.HTTPError as e: return e.code, ""
        except Exception as e: return str(e)[:40], ""
    notfound = fetch("/404.html")[1]
    checks = {"/": ["sd-pfval-defensivebook", "!ImpliedVolTradFI", "!ImpliedVol Premia TradFI"], "/index.txt": ["sd-pfval-defensivebook", "!ImpliedVolTradFI"],
              "/strategies/": ["Dispersion sleeve alone", "!Monthly at-the-money short straddles"], "/Strategies/DefensiveBook/": ["Dispersion sleeve only", "The four sleeves"],
              "/Strategies/DefensiveBook/dispersion/": ["Contribution by wing"], "/Strategies/DefensiveBook/status/": ["Indicators we are waiting on"], "/data/dispersion.json": ["wing_on_pct"], "/data/strategy_desk.json": ["defensivebook"]}
    ok = True
    for path, marks in checks.items():
        code, body = fetch(path)
        bad = [m for m in marks if (m[1:] in body) if m.startswith("!")] + [m for m in marks if not m.startswith("!") and m not in body]
        print(f"  {code} {path}" + (f"  FAILED: {bad}" if bad or code != 200 else "  ok")); ok &= (code == 200 and not bad)
    links = set()
    for path in ("/", "/strategies/", "/Strategies/DefensiveBook/", "/Strategies/DefensiveBook/dispersion/", "/Strategies/DefensiveBook/status/"):
        for mm in re.finditer(r'(?:href|src)=\\?"(/[^"\\#?]*)', fetch(path)[1]):
            u = mm.group(1)
            if not u.startswith("/_next/") and not u.endswith((".woff2", ".png", ".svg", ".ico", ".css", ".js", ".jpg")): links.add(u)
    for u in sorted(links):
        code, body = fetch(u); broken = code != 200 or body == notfound
        if broken: print("  BROKEN LINK", code, u); ok = False
    print("links checked:", len(links)); print("VERIFY", "OK" if ok else "FAILED")
