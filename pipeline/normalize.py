"""Turn one company's SEC "companyfacts" JSON into clean annual rows.

Pure functions, standard library only, no network: everything here is testable
offline. Money comes out in USD millions, share counts in millions.

The awkward parts of XBRL this module deals with:
  * companies change tags over time            -> ordered fallbacks, applied per year
  * the same year is reported in several filings -> the latest filing wins
  * old filings are not restated for stock splits -> splits are detected from restatements
  * fiscal years drift, change, or run 52/53 weeks -> periods are matched by end date
"""
from datetime import date

ANNUAL_FORMS = ("10-K", "10-K/A", "10-KT", "10-K405", "8-K", "20-F")
SPLITS = (1.5, 2, 3, 4, 5, 6, 7, 8, 10, 12, 15, 20, 25, 30, 40, 50)

# Each line item: a list of tags tried in order for each year.
FLOWS = {
    "cfo": ["NetCashProvidedByUsedInOperatingActivities",
            "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"],
    "opinc": ["OperatingIncomeLoss"],
    "gross": ["GrossProfit"],
    "cogs": ["CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold",
             "CostOfGoodsAndServiceExcludingDepreciationDepletionAndAmortization"],
    "tax": ["IncomeTaxExpenseBenefit"],
    "pretax": ["IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
               "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
               "IncomeLossFromContinuingOperationsBeforeIncomeTaxes"],
    "interest": ["InterestExpense", "InterestExpenseNonoperating", "InterestExpenseDebt",
                 "InterestAndDebtExpense", "InterestPaidNet", "InterestPaid"],
    "sbc": ["ShareBasedCompensation", "AllocatedShareBasedCompensationExpense"],
    "div": ["PaymentsOfDividendsCommonStock", "PaymentsOfDividends",
            "PaymentsOfOrdinaryDividends", "DividendsCommonStockCash", "DividendsCommonStock"],
    "buyback": ["PaymentsForRepurchaseOfCommonStock", "PaymentsForRepurchaseOfEquity"],
}
# "Revenues" must come first: Mastercard, for one, also reports contract revenue
# before customer rebates, which is far larger than its actual net revenue.
REVENUE = ["Revenues", "RevenuesNetOfInterestExpense",
           "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet",
           "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueGoodsNet",
           "SalesRevenueServicesNet", "RegulatedAndUnregulatedOperatingRevenue",
           "ElectricUtilityRevenue", "RealEstateRevenueNet"]
DA = ["DepreciationDepletionAndAmortization", "DepreciationAmortizationAndAccretionNet",
      "DepreciationAndAmortization", "DepreciationAmortizationAndOther"]
IMPAIR = ["AssetImpairmentCharges", "GoodwillAndIntangibleAssetImpairment"]
IMPAIR_PARTS = ["GoodwillImpairmentLoss", "ImpairmentOfIntangibleAssetsExcludingGoodwill",
                "ImpairmentOfIntangibleAssetsIndefinitelivedExcludingGoodwill",
                "ImpairmentOfIntangibleAssetsFinitelived", "ImpairmentOfLongLivedAssetsHeldForUse"]
CAPEX_PPE = ["PaymentsToAcquirePropertyPlantAndEquipment",
             "PaymentsToAcquireOtherPropertyPlantAndEquipment", "PaymentsForCapitalImprovements",
             "PaymentsToAcquireOilAndGasPropertyAndEquipment", "PaymentsToAcquireOilAndGasProperty",
             "PaymentsToExploreAndDevelopOilAndGasProperties"]
CAPEX_ALL = ["PaymentsToAcquireProductiveAssets"]        # already includes software
CAPEX_SOFT = ["PaymentsToAcquireSoftware", "PaymentsToDevelopSoftware",
              "PaymentsForSoftware"]
STOCKS = {
    "assets": ["Assets"],
    "equity": ["StockholdersEquity",
               "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
    "goodwill": ["Goodwill"],
    "cash": ["CashAndCashEquivalentsAtCarryingValue",
             "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents", "Cash"],
    "stinv": ["ShortTermInvestments", "MarketableSecuritiesCurrent",
              "AvailableForSaleSecuritiesDebtSecuritiesCurrent", "AvailableForSaleSecuritiesCurrent",
              "InvestmentsCurrent", "OtherShortTermInvestments"],
    "ppenet": ["PropertyPlantAndEquipmentNet",
               "PropertyPlantAndEquipmentAndFinanceLeaseRightOfUseAssetAfterAccumulatedDepreciationAndAmortization"],
    "ppegross": ["PropertyPlantAndEquipmentGross",
                 "PropertyPlantAndEquipmentAndFinanceLeaseRightOfUseAssetBeforeAccumulatedDepreciationAndAmortization"],
    "ar": ["AccountsReceivableNetCurrent", "ReceivablesNetCurrent", "AccountsNotesAndLoansReceivableNetCurrent"],
    "inv": ["InventoryNet"],
    "ap": ["AccountsPayableCurrent", "AccountsPayableTradeCurrent", "AccountsPayableAndAccruedLiabilitiesCurrent"],
}
INTANG = ["IntangibleAssetsNetExcludingGoodwill", "FiniteLivedIntangibleAssetsNet"]
DEBT_TOTAL = ["LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities",
              "LongTermDebt", "DebtLongtermAndShorttermCombinedAmount", "NotesPayable"]
DEBT_LONG = ["LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations",
             "SeniorLongTermNotes", "ConvertibleDebtNoncurrent", "ConvertibleNotesPayableNoncurrent", "ConvertibleLongTermNotesPayable",
             "OtherLongTermDebtNoncurrent"]
DEBT_CUR = ["LongTermDebtCurrent", "LongTermDebtAndCapitalLeaseObligationsCurrent"]
DEBT_SHORT = ["ShortTermBorrowings", "CommercialPaper", "OtherShortTermBorrowings"]
SHARES = ["WeightedAverageNumberOfDilutedSharesOutstanding",
          "WeightedAverageNumberOfShareOutstandingBasicAndDiluted",
          "WeightedAverageNumberOfSharesOutstandingBasic"]
EPS = ["EarningsPerShareDiluted", "EarningsPerShareBasicAndDiluted", "EarningsPerShareBasic"]


def d(s):
    return date.fromisoformat(s)


def facts_for(gaap, tag, unit):
    return ((gaap.get(tag) or {}).get("units") or {}).get(unit) or []


def is_annual(f):
    return bool(f.get("start")) and 340 <= (d(f["end"]) - d(f["start"])).days <= 380


def latest_by_end(facts, annual):
    """{end: (value, filed)}, keeping the most recently filed value for each period end."""
    out = {}
    for f in facts:
        if f.get("val") is None:
            continue
        if annual and not is_annual(f):
            continue
        if not annual and f.get("start"):
            continue
        cur = out.get(f["end"])
        if cur is None or f["filed"] >= cur[1]:
            out[f["end"]] = (f["val"], f["filed"])
    return out


def at(series, end, tol=8):
    """Value in `series` at `end`, allowing a few days of drift."""
    if end in series:
        return series[end][0]
    e = d(end)
    best = min(series, key=lambda k: abs((d(k) - e).days), default=None)
    if best is not None and abs((d(best) - e).days) <= tol:
        return series[best][0]
    return None


def near_split(r):
    """Return the split factor r is close to (reverse splits give <1), else None."""
    for s in SPLITS:
        if abs(r / s - 1) < 0.02:
            return s
        if abs(r * s - 1) < 0.02:
            return 1 / s
    return None


def find_splits(gaap):
    """Detect splits from restatements: the same period re-reported at N times the shares
    (or 1/N the earnings per share). Needs two independent confirmations.

    Returns [(date of first filing on the new basis, factor)], oldest first."""
    seen = []
    for tags, unit, inverse in ((SHARES, "shares", False), (EPS, "USD/shares", True)):
        for tag in tags:
            periods = {}
            for f in facts_for(gaap, tag, unit):
                if f.get("start") and f.get("val"):
                    periods.setdefault((f["start"], f["end"]), {})[f["filed"]] = f["val"]
            for vals in periods.values():
                v = sorted(vals.items())
                for (f0, a), (f1, b) in zip(v, v[1:]):
                    if a * b <= 0:
                        continue
                    # EPS is rounded to cents, so small values make noisy ratios
                    if inverse and min(abs(a), abs(b)) < 0.5:
                        continue
                    s = near_split(a / b if inverse else b / a)
                    if s:
                        seen.append([f0, f1, s, tag])
    events = []
    for f0, f1, s, tag in sorted(seen, key=lambda x: x[1]):
        for ev in events:
            if ev["s"] == s and f0 < ev["hi"] and f1 > ev["lo"]:
                ev["lo"], ev["hi"] = max(ev["lo"], f0), min(ev["hi"], f1)
                ev["n"] += 1
                break
        else:
            events.append({"lo": f0, "hi": f1, "s": s, "n": 1})
    return sorted((e["hi"], e["s"]) for e in events if e["n"] >= 2)


def split_factor(splits, filed):
    k = 1.0
    for when, s in splits:
        if filed < when:
            k *= s
    return k


def fiscal_ends(gaap):
    """Fiscal year ends, oldest first, at least ten months apart."""
    ends = {}
    for tag in ("NetIncomeLoss", "ProfitLoss", "NetIncomeLossAvailableToCommonStockholdersBasic",
                "OperatingIncomeLoss"):
        for f in facts_for(gaap, tag, "USD"):
            if is_annual(f) and f["form"] in ANNUAL_FORMS:
                ends[f["end"]] = max(ends.get(f["end"], ""), f["filed"])
    # Anchor on the newest annual report, then walk back; this drops trailing-twelve-month
    # columns and handles changes of fiscal year.
    keep = []
    for e in sorted(ends, reverse=True):
        if not keep or (d(keep[-1]) - d(e)).days >= 300:
            keep.append(e)
    return keep[::-1]


def r1(x):
    return None if x is None else round(x / 1e6, 1)


def normalize(facts, max_years=20):
    """companyfacts JSON -> {"end": [...], "rev": [...], ...} or None when unusable."""
    gaap = (facts.get("facts") or {}).get("us-gaap") or {}
    ends = fiscal_ends(gaap)[-max_years:]
    if len(ends) < 2:
        return None
    cache = {}

    def series(tag, annual):
        key = (tag, annual)
        if key not in cache:
            cache[key] = latest_by_end(facts_for(gaap, tag, "USD"), annual)
        return cache[key]

    def first(tags, end, annual=True):
        for t in tags:
            v = at(series(t, annual), end)
            if v is not None:
                return v
        return None

    def every(tags, end, annual=True):
        return [v for v in (at(series(t, annual), end) for t in tags) if v is not None]

    rows = {k: [] for k in ["ni", "rev", "da", "imp", "capex", "debt", "intang", "sh",
                            *FLOWS, *STOCKS]}
    splits = find_splits(gaap)
    share_series = {}
    for t in SHARES:
        share_series[t] = {e: (v * split_factor(splits, filed), filed) for e, (v, filed)
                           in latest_by_end(facts_for(gaap, t, "shares"), True).items()}

    for e in ends:
        ni = first(["NetIncomeLoss"], e)
        if ni is None:
            total = first(["ProfitLoss"], e)
            if total is not None:   # strip out the part belonging to minority owners
                minority = first(["NetIncomeLossAttributableToNoncontrollingInterest"], e) or 0
                ni = total - minority
            else:
                ni = first(["NetIncomeLossAvailableToCommonStockholdersBasic"], e)
        rows["ni"].append(r1(ni))

        rows["rev"].append(r1(first(REVENUE, e)))

        da = first(DA, e)
        if da is None:
            dep, am = first(["Depreciation"], e), first(["AmortizationOfIntangibleAssets"], e)
            da = None if dep is None and am is None else (dep or 0) + (am or 0)
        rows["da"].append(r1(da))

        imp = every(IMPAIR, e)
        parts = every(IMPAIR_PARTS, e)
        rows["imp"].append(r1(max(imp + [sum(parts)]) if imp or parts else None))

        cap = first(CAPEX_PPE, e)
        if cap is not None:
            soft = every(CAPEX_SOFT, e)
            cap = abs(cap) + (max(soft) if soft else 0)
        broad = first(CAPEX_ALL, e)
        if broad is not None:
            cap = max(cap or 0, broad)
        rows["capex"].append(r1(cap))

        for k, tags in FLOWS.items():
            rows[k].append(r1(first(tags, e)))
        for k, tags in STOCKS.items():
            rows[k].append(r1(first(tags, e, False)))

        rows["intang"].append(r1(first(INTANG, e, False)))

        lng, cur = first(DEBT_LONG, e, False), first(DEBT_CUR, e, False)
        short = first(DEBT_SHORT, e, False)
        combined_cur = first(["DebtCurrent"], e, False)
        built = None
        if any(x is not None for x in (lng, cur, short, combined_cur)):
            near = combined_cur if combined_cur is not None else (cur or 0) + (short or 0)
            built = (lng or 0) + near
        totals = every(DEBT_TOTAL, e, False)
        total = max(totals) + (short or 0) if totals else None
        cands = [x for x in (built, total) if x is not None]
        rows["debt"].append(r1(max(cands) if cands else None))

        sh = None
        for t in SHARES:
            sh = at(share_series[t], e)
            if sh:
                break
        rows["sh"].append(None if not sh else round(sh / 1e6, 3))

    # Derive gross profit where only cost of sales is reported.
    for i, g in enumerate(rows["gross"]):
        if g is None and rows["rev"][i] and rows["cogs"][i]:
            rows["gross"][i] = round(rows["rev"][i] - rows["cogs"][i], 1)
    del rows["cogs"]

    latest = latest_shares(facts, splits)
    return {"end": ends, **rows, "latestShares": latest, "splits": splits}


def latest_shares(facts, splits):
    """Most recent diluted share count, quarterly or annual: [millions, period end, filed]."""
    gaap = facts["facts"].get("us-gaap") or {}
    best = None
    for tag in SHARES:
        for f in facts_for(gaap, tag, "shares"):
            if not f.get("val") or not f.get("start"):
                continue
            days = (d(f["end"]) - d(f["start"])).days
            # newest period wins; among equals prefer the shortest, then latest filing
            key = (f["end"], -days, f["filed"])
            if best is None or key > best[0]:
                best = (key, f["val"] * split_factor(splits, f["filed"]) / 1e6, f["end"], f["filed"])
        if best:
            break
    return None if not best else [round(best[1], 3), best[2], best[3]]


def merge_predecessor(new, old):
    """Prepend an older registrant's years when both report the same net income
    for an overlapping year. Returns (merged, ok)."""
    if not new or not old:
        return new, False
    by_end = {e: i for i, e in enumerate(old["end"])}
    checks = [(new["ni"][i], old["ni"][by_end[e]]) for i, e in enumerate(new["end"])
              if e in by_end and new["ni"][i] and old["ni"][by_end[e]]]
    if not checks or any(abs(a - b) > 0.05 * abs(a) for a, b in checks):
        return new, False
    cut = [i for i, e in enumerate(old["end"]) if e < new["end"][0]]
    # Put old share counts on the new basis using an overlapping year.
    k = 1.0
    for i, e in enumerate(new["end"]):
        if e in by_end and new["sh"][i] and old["sh"][by_end[e]]:
            k = new["sh"][i] / old["sh"][by_end[e]]
            break
    out = dict(new)
    for key, vals in new.items():
        if key in ("latestShares", "splits"):
            continue
        prev = [old[key][i] for i in cut]
        if key == "sh":
            prev = [None if v is None else round(v * k, 3) for v in prev]
        out[key] = prev + vals
    return out, True
