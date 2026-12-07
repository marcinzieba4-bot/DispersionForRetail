"""Public implied-vol statistics from alphaquery.com (about the last 3 months per request), used to extend the
VolVue archive to the latest date. Values come back as decimals; stored in vol points like VolVue."""
from __future__ import annotations
import json, time, logging
import pandas as pd, requests
from .paths import CACHE
log = logging.getLogger(__name__)
URL = "https://www.alphaquery.com/data/option-statistic-chart"
FIELDS = {"iv_call_30": ("30-Day", "iv-call"), "iv_put_30": ("30-Day", "iv-put"), "iv_mean_30": ("30-Day", "iv-mean"),
          "iv_call_20": ("20-Day", "iv-call"), "iv_call_60": ("60-Day", "iv-call")}
DIR = CACHE / "alphaquery"


def _get(ticker: str, per: str, ident: str, retries=4, pause=0.4):
    for k in range(retries):
        try:
            r = requests.get(URL, params={"ticker": ticker, "perType": per, "identifier": ident}, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
            if r.status_code == 200:
                return r.json()
            if r.status_code == 404:
                return []
        except Exception as ex:
            log.warning("alphaquery %s %s %s: %s", ticker, per, ident, str(ex)[:80])
        time.sleep(pause * (2 ** k))
    return None


def fetch(tickers: list[str], fields=tuple(FIELDS), pause=0.3, max_age_hours=20) -> pd.DataFrame:
    """Long frame ticker,date,<fields> (vol points). Cached per ticker/day in data/cache/alphaquery."""
    DIR.mkdir(parents=True, exist_ok=True); out = []
    for t in tickers:
        f = DIR / f"{t.replace('.', '-')}.json"; rec = None
        if f.exists() and (time.time() - f.stat().st_mtime) < max_age_hours * 3600:
            rec = json.load(open(f))
        if rec is None:
            rec = {}
            for fld in fields:
                per, ident = FIELDS[fld]; d = _get(t.replace(".", "-"), per, ident)
                if d is None:
                    continue
                rec[fld] = {x["x"][:10]: x["value"] for x in d if x.get("value") is not None}
                time.sleep(pause)
            json.dump(rec, open(f, "w"))
        if not rec:
            continue
        df = pd.DataFrame({fld: pd.Series(v) for fld, v in rec.items()}); df.index = pd.to_datetime(df.index); df = df.sort_index() * 100.0
        df["ticker"] = t; df["date"] = df.index; out.append(df.reset_index(drop=True))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame(columns=["ticker", "date", *fields])
