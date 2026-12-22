"""Show which SEC tags a company uses, for tracking down a wrong or missing number.

    SEC_CONTACT=you@example.com python -m pipeline.inspect_tags KO,GIS "Revenue|Sales"
"""
import json
import os
import re
import sys

from .build import FACTS_URL, Sec, constituents, prices
from .normalize import effective_splits, is_annual, normalize, split_events


def main(tickers, pattern, years=3):
    sec = Sec(os.environ["SEC_CONTACT"])
    ciks = {r["Symbol"]: int(r["CIK"]) for r in constituents(sec)}
    for t in tickers.upper().split(","):
        cik = int(t) if t.isdigit() else ciks[t]
        raw = sec.get(FACTS_URL.format(cik))
        if not raw:
            print(f"== {t}: no data")
            continue
        facts = json.loads(raw)
        print(f"== {t} {cik} {facts['entityName']}")
        px = prices([t.replace(".", "-")]).get(t.replace(".", "-"))
        known = [(w.isoformat(), k) for w, k in px["splits"]] if px else None
        gaap = facts["facts"].get("us-gaap") or {}
        print(f"  Splits: price history {known}; filings {split_events(gaap)}; used {effective_splits(gaap, known or [])}")
        fy = normalize(facts, known)
        if fy:
            print("  Shares: " + ", ".join(f"{e[:7]} {v}" for e, v in zip(fy["end"], fy["sh"])))
        for space, tags in facts["facts"].items():
            for tag, body in sorted(tags.items()):
                if not re.search(pattern, tag):
                    continue
                for unit, items in body["units"].items():
                    rows = {}
                    for f in items:
                        if (is_annual(f) if f.get("start") else True) and f.get("form", "").startswith(("10-K", "20-F", "8-K") if f.get("start") or space != "dei" else "10"):
                            rows.setdefault(f["end"], []).append((f["filed"], f["val"]))
                    if rows:
                        last = sorted(rows)[-years:]
                        print(f"  {tag} [{unit}] n={len(rows)} " + " ; ".join(
                            f"{e}: " + "/".join(dict.fromkeys((f"{v:g}" if abs(v) < 1e5 else f"{v / 1e6:.6g}M") for _, v in sorted(rows[e]))) for e in last))


if __name__ == "__main__":
    main(*sys.argv[1:3])
