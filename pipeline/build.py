"""Build site/data/data.json: S&P 500 list + SEC filings + prices.

    SEC_CONTACT=you@example.com python -m pipeline.build
    python -m pipeline.build --only MA,KO,AAPL      # quick trial run

Stops with an error, leaving the published site alone, when too much is missing.
"""
import argparse
import csv
import gzip
import io
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from pathlib import Path

from .normalize import d, merge_predecessor, normalize

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "site" / "data" / "data.json"
LIST_URL = ("https://raw.githubusercontent.com/datasets/s-and-p-500-companies/"
            "main/data/constituents.csv")
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{:010d}.json"

# Companies that reorganised under a new SEC number. History is joined only if
# net income matches in an overlapping year, so a wrong entry here is harmless.
PREDECESSORS = {
    1652044: [1288776],           # Alphabet <- Google
    1744489: [1001039],           # Disney
    1730168: [1649338, 1441634],  # Broadcom <- Broadcom Ltd <- Avago
    1739940: [701221],            # Cigna
    1613103: [64670],             # Medtronic
    1841666: [6769],              # APA
    2012383: [1364742],           # BlackRock
    2115436: [34088],             # Exxon Mobil
    1835632: [1058057],           # Marvell
    1996862: [1144519],           # Bunge
    1757898: [1624899],           # STERIS
    1811074: [97517],             # Texas Pacific Land
}

# Owner earnings do not describe businesses whose raw material is money.
FINANCIAL = {"Diversified Banks", "Regional Banks", "Consumer Finance",
             "Investment Banking & Brokerage", "Life & Health Insurance", "Multi-line Insurance",
             "Property & Casualty Insurance", "Reinsurance", "Multi-Sector Holdings",
             "Diversified Capital Markets", "Diversified Financial Services"}
FINANCIAL_TICKERS = {"BK", "STT", "NTRS", "APO", "KKR", "BX", "ARES", "AMP"}


def kind(row):
    sub = row["GICS Sub-Industry"]
    if sub in FINANCIAL or row["Symbol"] in FINANCIAL_TICKERS:
        return "financial"
    return "reit" if "REIT" in sub else "normal"


class Refused(RuntimeError):
    """The SEC turned us away. Retrying makes it worse, so the build stops."""


class Sec:
    """Polite SEC client: identifies itself and stays under the 10 requests/second limit."""

    def __init__(self, contact, per_second=6):
        self.ua = f"Fundamental Screener {contact}"
        self.refused = False
        self.gap, self.next, self.lock = 1 / per_second, 0.0, threading.Lock()

    def get(self, url, tries=4):
        for n in range(tries):
            if self.refused:
                raise Refused("stopped after an earlier refusal")
            with self.lock:
                wait = self.next - time.monotonic()
                self.next = max(self.next, time.monotonic()) + self.gap
            if wait > 0:
                time.sleep(wait)
            req = urllib.request.Request(url, headers={"User-Agent": self.ua, "Accept-Encoding": "gzip"})
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    raw = r.read()
                    if r.headers.get("Content-Encoding") == "gzip":
                        raw = gzip.decompress(raw)
                return raw
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    return None
                if e.code == 403:
                    self.refused = True
                    body = e.read()
                    if e.headers.get("Content-Encoding") == "gzip":
                        body = gzip.decompress(body)
                    text = re.sub(r"(?s)<(script|style).*?</\1>|<[^>]+>", " ", body.decode("utf-8", "replace"))
                    raise Refused(" ".join(text.split())[:900]) from None
                err = e
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                err = e
            time.sleep(3 * 2 ** n)
        raise RuntimeError(f"{url}: {err}")


def constituents(sec):
    text = sec.get(LIST_URL).decode("utf-8")
    seen, out = set(), []
    for row in csv.DictReader(io.StringIO(text)):
        cik = int(row["CIK"])
        if cik in seen:         # second share class of the same company
            continue
        seen.add(cik)
        out.append(row)
    return out


def fundamentals(sec, row, px):
    # Yahoo's split list also holds spin-offs as odd ratios (1.253); normalize drops those.
    splits = [(w.isoformat(), k) for w, k in px["splits"]] if px else None

    def load(cik):
        raw = sec.get(FACTS_URL.format(cik))
        return normalize(json.loads(raw), splits) if raw else None

    cik = int(row["CIK"])
    fy = load(cik)
    for number in PREDECESSORS.get(cik, []):
        old = load(number)
        if fy is None:          # the new entity has not filed enough annual reports yet
            fy, ok = old, old is not None
        else:
            fy, ok = merge_predecessor(fy, old)
        print(f"  {row['Symbol']}: earlier registrant {number} {'joined' if ok else 'NOT joined'}")
    if not fy:
        print(f"  {row['Symbol']} (CIK {cik}): too few annual reports")
    return fy


def prices(tickers):
    """{ticker: {"m": [(date, close)], "splits": [(date, factor)]}} from Yahoo, monthly.

    Closes are adjusted for splits but not dividends."""
    import yfinance as yf
    out = {}
    for i in range(0, len(tickers), 60):
        chunk = tickers[i:i + 60]
        for attempt in range(3):
            todo = [t for t in chunk if t not in out]
            if not todo:
                break
            try:
                df = yf.download(todo, period="max", interval="1mo", auto_adjust=False, actions=True,
                                 group_by="ticker", progress=False, threads=4, timeout=30)
            except Exception as e:      # network trouble: try the chunk again
                print("  price download:", e)
                df = None
            for t in todo:
                try:
                    p = df[t]
                    m = [(ix.date(), float(v)) for ix, v in p["Close"].items() if v == v and v > 0]
                    s = [(ix.date(), float(v)) for ix, v in p["Stock Splits"].items() if v == v and v > 0]
                except (KeyError, TypeError):
                    continue
                if m:
                    out[t] = {"m": m, "splits": s}
            if any(t not in out for t in chunk):
                time.sleep(10 * (attempt + 1))
    return out


def price_near(monthly, end):
    """Close of the month containing `end`. Monthly bars are stamped on the 1st."""
    e = d(end)
    if e.day <= 5:              # a 52/53-week year ending in the first days of a month
        e = date(e.year - (e.month == 1), (e.month - 2) % 12 + 1, 28)
    for when, close in monthly:
        if (when.year, when.month) == (e.year, e.month):
            return round(close, 2)
    return None


def assemble(row, fy, px, market_cap=None):
    c = {"t": row["Symbol"], "n": row["Security"], "sec": row["GICS Sector"],
         "sub": row["GICS Sub-Industry"], "cik": int(row["CIK"]), "kind": kind(row)}
    fy = dict(fy)
    shares = fy.pop("latestShares")
    fy.pop("splits")
    fy["px"] = [price_near(px["m"], e) if px else None for e in fy["end"]]
    c["shares"] = shares[0] if shares else None
    c["price"] = round(px["m"][-1][1], 2) if px else None
    if market_cap and c["price"]:
        c["shares"] = round(market_cap / 1e6 / c["price"], 3)
    # Drop columns that are empty for every year, to keep the file small.
    c["fy"] = {key: v for key, v in fy.items() if any(x is not None for x in v)}
    return c


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="comma-separated tickers")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    contact = os.environ.get("SEC_CONTACT")
    if not contact:
        sys.exit("SEC_CONTACT is not set. Add your email address as a repository secret with that name; "
                 "the SEC refuses automated tools that do not identify themselves.")
    sec = Sec(contact)
    rows = constituents(sec)
    if args.only:
        want = set(args.only.upper().split(","))
        rows = [r for r in rows if r["Symbol"] in want]
    print(f"{len(rows)} companies")

    # One request first: if the SEC says no, stop here instead of asking 500 times.
    try:
        sec.get(FACTS_URL.format(int(rows[0]["CIK"])))
    except Refused as e:
        sys.exit(f"The SEC refused the request. Its answer: {e}\n"
                 "Check that SEC_CONTACT is a real email address you read.")

    yahoo = lambda t: t.replace(".", "-")
    px = prices([yahoo(r["Symbol"]) for r in rows] + ["^TNX"])

    def job(row):
        try:
            return fundamentals(sec, row, px.get(yahoo(row["Symbol"])))
        except Exception as e:
            print(f"  {row['Symbol']}: {type(e).__name__}: {e}")
            return None

    with ThreadPoolExecutor(4) as pool:
        funds = list(pool.map(job, rows))
    if sec.refused:
        sys.exit("The SEC started refusing requests part-way; keeping the previously published site.")
    ok = [(r, f) for r, f in zip(rows, funds) if f]
    print(f"fundamentals for {len(ok)}; missing: {[r['Symbol'] for r, f in zip(rows, funds) if not f]}")

    priced = sum(yahoo(r["Symbol"]) in px for r, _ in ok)
    print(f"prices for {priced}")
    if len(ok) < 0.9 * len(rows) or priced < 0.8 * len(ok):
        sys.exit("Too much data missing; keeping the previously published site.")

    import yfinance as yf
    companies = []
    for row, fy in ok:
        cap, quote = None, px.get(yahoo(row["Symbol"]))
        shares = fy["latestShares"] and fy["latestShares"][0]
        yearly = next((v for v in reversed(fy["sh"]) if v), None)
        # No share count, one that makes an index member worth under $2 billion (Berkshire
        # counts in A shares), or one far from the last annual figure (often a single share
        # class): take Yahoo's market value instead.
        if quote and (not shares or shares * quote["m"][-1][1] < 2000
                      or (yearly and not 0.75 < shares / yearly < 1.4)):
            try:
                cap = yf.Ticker(yahoo(row["Symbol"])).info.get("marketCap")
            except Exception as e:
                print(f"  {row['Symbol']}: no market value: {e}")
            print(f"  {row['Symbol']}: {shares}M shares filed, {yearly}M last year; market value {cap}")
        companies.append(assemble(row, fy, quote, cap))
    tnx = px.get("^TNX")
    data = {"built": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "treasury": round(tnx["m"][-1][1], 2) if tnx else None,
            "companies": companies}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(data, separators=(",", ":")))
    print(f"wrote {args.out} ({args.out.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
