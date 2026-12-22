"""Show which SEC tags a company uses, for tracking down a wrong or missing number.

    SEC_CONTACT=you@example.com python -m pipeline.inspect_tags KO,GIS "Revenue|Sales"
"""
import json
import os
import re
import sys

from .build import FACTS_URL, Sec, constituents
from .normalize import is_annual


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
                        if last[-1] < "2024-06":
                            continue
                        print(f"  {tag} [{unit}] n={len(rows)} " + " ; ".join(
                            f"{e}: " + "/".join(dict.fromkeys(f"{v:g}" if abs(v) < 1e5 else f"{v / 1e6:.6g}M" for _, v in sorted(rows[e]))) for e in last))


if __name__ == "__main__":
    main(*sys.argv[1:3])
