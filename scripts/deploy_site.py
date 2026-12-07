"""Deploy DefensiveBook to zembihf.xyz (S3 static site behind CloudFront): strategy page, status page, data JSON,
the main-page card (replacing the ImpliedVol Premia TradFI card), a redirect from the old strategy URL, the
strategy_desk.json feed entry, and a CloudFront invalidation. Backs up every file it overwrites to site/backup/."""
import os, re, json, datetime as dt
from pathlib import Path
import boto3
ROOT = Path(__file__).resolve().parents[1]; SITE = ROOT / "site"; BK = SITE / "backup"; BK.mkdir(exist_ok=True)
BUCKET, PREFIX, DIST = "s3bucketmz", "veerock-site/static/", "E15IJW4438D21G"
s3 = boto3.client("s3", aws_access_key_id=os.environ["AWS_Key"], aws_secret_access_key=os.environ["AWS_Pass"], region_name="eu-north-1")
cf = boto3.client("cloudfront", aws_access_key_id=os.environ["AWS_Key"], aws_secret_access_key=os.environ["AWS_Pass"])
stamp = dt.datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
def get(key):
    return s3.get_object(Bucket=BUCKET, Key=PREFIX + key)["Body"].read().decode("utf-8", "ignore")
def put(key, body, ctype):
    try:
        old = get(key); (BK / f"{key.replace('/', '__')}.{stamp}").write_text(old)
    except Exception:
        pass
    s3.put_object(Bucket=BUCKET, Key=PREFIX + key, Body=body.encode("utf-8"), ContentType=ctype, CacheControl="max-age=300")
    print("uploaded", key, len(body), "bytes")
S = json.load(open(SITE / "data" / "status.json")); bk = S["backtest"]; perf = bk.get("book_perf", {}); live = bk.get("legs_source") == "live monthly run"
# ---- main-page card ----
idx = get("index.html")
i = idx.find('<a href="/Strategies/ImpliedVolTradFI/"')
if i < 0: i = idx.find('<a href="/Strategies/DefensiveBook/"')
assert i > 0, "card anchor not found"
start = idx.rfind('<div class="rounded-2xl', 0, i); end = idx.find('<div class="rounded-2xl', i)
card_open = idx[start: idx.find(">", start) + 1]
sig_bits = []
sig_bits.append("sector basket " + (", ".join(S["sectors"]["held"]) if S["sectors"]["held"] else "in cash (SPY under 200d)"))
sig_bits.append("put wing " + ("ON" if S["book"]["put_wing_on"] else "off")); sig_bits.append("call wing " + ("ON" if S["book"]["call_wing_on"] else "off"))
sig_bits.append("TLT " + ("long" if S["tlt"]["on_at_entry"] else "flat")); sig_bits.append("event straddles + TLT straddle on")
signal_text = " · ".join(sig_bits)
ytd = perf.get("YTD") if live else bk.get("ytd_2026"); mtd = perf.get("MTD") if live else None; qtd = perf.get("QTD") if live else None
fmt = lambda v: ("–" if v is None else ("+" if v >= 0 else "−") + f"{abs(v):.1f}%")
col = "text-vr-green" if (ytd or 0) >= 0 else "text-vr-red"
note = (f"MTD {fmt(mtd)} · QTD {fmt(qtd)} · marked {bk['last_run']}" if live else f"Model book through {bk['last_run']} · price sleeves live") + f" · next rebalance {S['next_cycle']}"
card = f'''{card_open}<div class="flex items-start justify-between gap-3 mb-1"><a href="/Strategies/DefensiveBook/" class="font-serif text-2xl font-bold text-vr-text hover:text-vr-gold transition-colors min-w-0">DefensiveBook</a><span class="text-vr-faint text-[10px] font-semibold tracking-widest uppercase shrink-0 mt-1">TradFI</span></div><div class="text-vr-faint text-xs uppercase tracking-wide mb-6">Sector trend · correlation-gated dispersion · duration · bond vol</div><div class="mb-6"><div class="text-vr-muted text-[10px] font-semibold tracking-widest uppercase mb-2.5">Current signals</div><div class="flex items-center gap-2.5"><span class="w-1.5 h-1.5 rounded-full bg-vr-gold shrink-0" id="sd-sigdot-defensivebook"></span><span class="text-vr-muted text-sm" id="sd-sigtext-defensivebook">{signal_text} · as of {S['asof']}</span></div></div><div class="border-t border-vr-border pt-3 mt-auto"><div class="text-vr-muted text-[10px] font-semibold tracking-widest uppercase mb-2.5">Model book · year to date</div><div class="flex items-center justify-between mb-1"><span class="font-serif text-2xl font-bold {col}" id="sd-pfval-defensivebook" data-sd="1">{fmt(ytd)}</span><span class="text-sm font-semibold text-vr-faint" id="sd-pfdelta-defensivebook">2026</span></div><div class="text-vr-faint text-xs" id="sd-pfnote-defensivebook">{note} · <a href="/Strategies/DefensiveBook/status/" class="hover:text-vr-gold">full report →</a></div></div></div>'''
new_idx = idx[:start] + card + idx[end:]
put("index.html", new_idx, "text/html; charset=utf-8")
# ---- strategies listing: retitle the old card if present ----
try:
    lst = get("strategies/index.html")
    if "ImpliedVolTradFI" in lst or "ImpliedVol Premia TradFI" in lst:
        lst = lst.replace("/Strategies/ImpliedVolTradFI/", "/Strategies/DefensiveBook/").replace("ImpliedVol Premia TradFI", "DefensiveBook").replace("Short straddles + Renko futures hedge", "Sector trend · correlation-gated dispersion · duration · bond vol")
        put("strategies/index.html", lst, "text/html; charset=utf-8")
except Exception as ex:
    print("strategies listing:", str(ex)[:80])
# ---- pages, data, redirect, feed ----
put("Strategies/DefensiveBook/index.html", (SITE / "DefensiveBook.html").read_text(), "text/html; charset=utf-8")
put("Strategies/DefensiveBook/status/index.html", (SITE / "DefensiveBook_status.html").read_text(), "text/html; charset=utf-8")
put("Strategies/ImpliedVolTradFI/index.html", '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>DefensiveBook — ZembiHF</title><meta http-equiv="refresh" content="0; url=/Strategies/DefensiveBook/"><link rel="canonical" href="/Strategies/DefensiveBook/"></head><body><p>This strategy was replaced by <a href="/Strategies/DefensiveBook/">DefensiveBook</a>.</p></body></html>', "text/html; charset=utf-8")
put("data/defensivebook.json", (SITE / "data" / "defensivebook.json").read_text(), "application/json")
put("data/defensivebook_status.json", (SITE / "data" / "status.json").read_text(), "application/json")
feed = json.loads(get("data/strategy_desk.json")); feed.setdefault("strategies", {})
feed["strategies"].pop("impliedvol-tradfi", None)
feed["strategies"]["defensivebook"] = {"status": "awaiting", "signal": {"text": signal_text, "as_of": S["asof"] + "T21:00:00+00:00"}}
feed["generated_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
put("data/strategy_desk.json", json.dumps(feed, indent=1), "application/json")
inv = cf.create_invalidation(DistributionId=DIST, InvalidationBatch={"Paths": {"Quantity": 6, "Items": ["/", "/index.html", "/strategies/*", "/Strategies/DefensiveBook/*", "/Strategies/ImpliedVolTradFI/*", "/data/*"]}, "CallerReference": stamp})
print("cloudfront invalidation", inv["Invalidation"]["Id"], inv["Invalidation"]["Status"])
