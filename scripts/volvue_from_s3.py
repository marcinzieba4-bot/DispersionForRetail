"""Rebuild the local VolVue caches from the S3 archive (monthly parquet, column projection, ticker filter)."""
import os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pandas as pd, pyarrow.parquet as pq, pyarrow.fs as pafs, pyarrow as pa, pyarrow.compute as pc
from dispersion.data.paths import CACHE
BUCKET = "volvue-archive-905418356298"
fs = pafs.S3FileSystem(access_key=os.environ["AWS_Key"], secret_key=os.environ["AWS_Pass"], region="eu-north-1")
tick = sorted(p.stem for p in (CACHE / "prices").glob("*.parquet")); tick = set(tick) | {"SPY", "TLT", "GLD"}
IV = ["iv_call_30", "iv_put_30", "iv_mean_30", "iv_skew_30"]; TERM = ["iv_call_20", "iv_call_60", "iv_call_30_perc", "iv_call_30_rank", "hv_cc_20"]
keys = sorted(k for k in fs.get_file_info(pafs.FileSelector(f"{BUCKET}/volvue/parquet", recursive=True)) if k.path.endswith(".parquet")) if False else None
sel = fs.get_file_info(pafs.FileSelector(f"{BUCKET}/volvue/parquet", recursive=True)); paths = sorted(f.path for f in sel if f.path.endswith(".parquet") and "year=20" in f.path and int(f.path.split("year=")[1][:4]) >= 2006)
print("months:", len(paths), paths[0], paths[-1], flush=True)
iv_parts, term_parts = [], []; t0 = time.time()
for i, p in enumerate(paths):
    pf = pq.ParquetFile(fs.open_input_file(p)); cols = [c for c in ["ticker", "date"] + IV + TERM if c in pf.schema_arrow.names]
    tb = pf.read(columns=cols); tb = tb.filter(pc.is_in(tb["ticker"], value_set=pa.array(sorted(tick))))
    df = tb.to_pandas(); df["date"] = pd.to_datetime(df["date"])
    iv_parts.append(df[["ticker", "date"] + [c for c in IV if c in df]]); term_parts.append(df[["ticker", "date"] + [c for c in TERM if c in df]])
    if i % 12 == 0: print(f"{i+1}/{len(paths)} {p.split('/')[-1]} rows {len(df)} elapsed {time.time()-t0:.0f}s", flush=True)
iv = pd.concat(iv_parts, ignore_index=True).sort_values(["ticker", "date"]); term = pd.concat(term_parts, ignore_index=True).sort_values(["ticker", "date"])
iv.to_parquet(CACHE / "volvue_iv30.parquet", index=False); term.to_parquet(CACHE / "volvue_term.parquet", index=False)
iv[iv.ticker == "TLT"].to_parquet(CACHE / "volvue_tlt.parquet", index=False)
print("DONE iv rows", len(iv), "tickers", iv.ticker.nunique(), "range", iv.date.min().date(), iv.date.max().date(), flush=True)
