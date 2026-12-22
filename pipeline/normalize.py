"""Turn one company's SEC "companyfacts" JSON into clean annual rows.

Pure functions, standard library only, no network: everything here is testable
offline. Money comes out in USD millions, share counts in millions.

The awkward parts of XBRL this module deals with:
  * companies change tags over time            -> ordered fallbacks, applied per year
  * the same year is reported in several filings -> the latest filing wins
  * old filings are not restated for stock splits -> adjusted by the split history, or
    by splits detected from restatements when no history is given
  * proxy statements reuse tags like NetIncomeLoss, often in millions -> ignored
  * share counts are sometimes filed in thousands or millions -> rescaled against a reference
  * fiscal years drift, change, or run 52/53 weeks -> periods are matched by end date
"""
from datetime import date, timedelta
from math import log

ANNUAL_FORMS = ("10-K", "10-K/A", "10-KT", "10-K405", "8-K", "20-F")
FINANCIAL_FORMS = ("10-K", "10-Q", "8-K", "20-F")   # and their amendments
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
# Order is preference, but the choice is made over the whole history (see smoothest):
# "Revenues" is sometimes one component (General Mills), and contract revenue is
# sometimes a gross figure (Mastercard, before customer rebates).
REVENUE = ["Revenues", "RevenuesNetOfInterestExpense",
           "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet",
           "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueGoodsNet",
           "SalesRevenueServicesNet", "RegulatedAndUnregulatedOperatingRevenue",
           "ElectricUtilityRevenue", "RealEstateRevenueNet",
           "OperatingLeaseLeaseIncome", "OperatingLeasesIncomeStatementLeaseRevenue"]
DA = ["DepreciationDepletionAndAmortization", "DepreciationAmortizationAndAccretionNet",
      "DepreciationAndAmortization", "DepreciationAmortizationAndOther"]
IMPAIR = ["AssetImpairmentCharges", "GoodwillAndIntangibleAssetImpairment"]
IMPAIR_INTANG = ["ImpairmentOfIntangibleAssetsExcludingGoodwill",   # overlapping, so only the largest counts
                 "ImpairmentOfIntangibleAssetsIndefinitelivedExcludingGoodwill",
                 "ImpairmentOfIntangibleAssetsFinitelived"]
# Depreciation inside cost of sales. Where it exceeds the main line, the main line leaves it out
# (United Rentals: $2.7B on the rental fleet, $0.4B on everything else).
DA_COST = ["CostOfGoodsAndServicesSoldDepreciationAndAmortization",
           "CostOfGoodsSoldDepreciationAndAmortization", "CostOfServicesDepreciation"]
CAPEX_PPE = ["PaymentsToAcquirePropertyPlantAndEquipment",
             "PaymentsToAcquireOtherPropertyPlantAndEquipment", "PaymentsForCapitalImprovements",
             "PaymentsToAcquireOilAndGasPropertyAndEquipment", "PaymentsToAcquireOilAndGasProperty",
             "PaymentsToExploreAndDevelopOilAndGasProperties",
             "PaymentsForConstructionInProcess", "PaymentsToAcquireMachineryAndEquipment",
             "PaymentsToAcquireOtherProductiveAssets", "PaymentsToDevelopRealEstateAssets"]
CAPEX_ALL = ["PaymentsToAcquireProductiveAssets"]        # already includes software
CAPEX_LAST = ["SegmentExpenditureAdditionToLongLivedAssets",    # segment note, same total
              "SegmentReportingInformationExpendituresForAdditionsToLongLivedAssets",
              "PropertyPlantAndEquipmentAdditions", "PaymentsForProceedsFromProductiveAssets"]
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
    """Facts from financial reports only: proxy statements also use us-gaap tags, on their own scale."""
    return [f for f in ((gaap.get(tag) or {}).get("units") or {}).get(unit) or []
            if f.get("form", "10-K").startswith(FINANCIAL_FORMS)]


def is_annual(f):
    return bool(f.get("start")) and 340 <= (d(f["end"]) - d(f["start"])).days <= 380


def latest_by_end(facts, annual):
    """{end: (value, filed)}, keeping the most recently filed value for each period end.
    For full years, annual reports outrank quarterly ones, which sometimes mislabel periods."""
    out, best = {}, {}
    for f in facts:
        if f.get("val") is None:
            continue
        if annual and not is_annual(f):
            continue
        if not annual and f.get("start"):
            continue
        key = (annual and not f.get("form", "10-K").startswith("10-Q"), f["filed"])
        if f["end"] not in best or key >= best[f["end"]]:
            best[f["end"]] = key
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
    return [(hi, s) for lo, hi, s, n in split_events(gaap) if n >= 2]


def split_events(gaap):
    """[(last filing on the old basis, first on the new, factor, confirmations)]"""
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
    return sorted((e["lo"], e["hi"], e["s"], e["n"]) for e in events)


def effective_splits(gaap, known):
    """Split history as [(first filing date on the new basis, factor)].

    Monthly price data dates a split to the first of its month, so every report filed
    after that month is on the new basis. Reports filed in the weeks before a split may
    already be restated too; the restatements themselves show that."""
    seen, out, used = split_events(gaap), [], set()
    for when, x in known:
        k = near_split(x)
        if not k:
            continue
        month_end = (d(when) + timedelta(31)).isoformat()
        early = (d(when) - timedelta(60)).isoformat()
        match = [ev for ev in seen if ev[2] == k and ev[3] >= 2 and ev not in used
                 and ev[0] <= month_end and ev[1] >= early]
        used.update(match)
        out.append((min([month_end] + [ev[1] for ev in match]), k))
    # Strongly evidenced splits the price history lacks, such as one merged with a spin-off.
    out += [(ev[1], ev[2]) for ev in seen if ev[3] >= 4 and ev not in used
            and not any(abs((d(ev[1]) - d(o)).days) < 200 for o, _ in out)]
    return sorted(out)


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


def smoothest(options):
    """One value per year from [(value, preference rank), ...], choosing the path with the
    least year-to-year jumping. Preference only settles near-ties."""
    best, out, years = None, [None] * len(options), []
    for i, opts in enumerate(options):
        if not opts:
            continue
        if best is None:
            best = [(0.02 * rank, [v]) for v, rank in opts]
        else:
            best = [min(((c + abs(log(v / path[-1])) + 0.02 * rank, path + [v]) for c, path in best),
                        key=lambda x: x[0]) for v, rank in opts]
        years.append(i)
    if best:
        for i, v in zip(years, min(best, key=lambda x: x[0])[1]):
            out[i] = v
    return out


def rescale(v, ref):
    """Undo a share count filed in thousands or millions, judged against a rough reference."""
    if v and ref and not 0.01 < v / ref < 100:
        for k in (1e3, 1e6, 1e-3):
            if 1 / 3 < v * k / ref < 3:
                return v * k
    return v


def share_reference(facts):
    """Median shares outstanding from filing covers, or balance sheets."""
    dei = facts["facts"].get("dei") or {}
    for space, tag in ((dei, "EntityCommonStockSharesOutstanding"),
                       (facts["facts"].get("us-gaap") or {}, "CommonStockSharesOutstanding")):
        v = sorted(f["val"] for f in facts_for(space, tag, "shares") if f.get("val"))
        if v:
            return v[len(v) // 2]
    return None


def r1(x):
    return None if x is None else round(x / 1e6, 1)


def normalize(facts, known_splits=None, max_years=20):
    """companyfacts JSON -> {"end": [...], "rev": [...], ...} or None when unusable.

    known_splits: [("YYYY-MM-DD", factor)], preferred over detection when given."""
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
    splits = find_splits(gaap) if known_splits is None else effective_splits(gaap, known_splits)
    ref = share_reference(facts)

    def shares(space, tag, annual):
        return {e: (rescale(v, ref) * split_factor(splits, filed), filed) for e, (v, filed)
                in latest_by_end(facts_for(space, tag, "shares"), annual).items()}

    weighted = [shares(gaap, t, True) for t in SHARES]
    outstanding = shares(gaap, "CommonStockSharesOutstanding", False)
    cover = shares(facts["facts"].get("dei") or {}, "EntityCommonStockSharesOutstanding", False)
    eps = [{e: (v / split_factor(splits, filed), filed) for e, (v, filed)
            in latest_by_end(facts_for(gaap, t, "USD/shares"), True).items()} for t in EPS]

    for e in ends:
        ni = first(["NetIncomeLoss"], e)
        if ni is None:
            total = first(["ProfitLoss"], e)
            if total is not None:   # leave out the part belonging to minority owners
                minority = first(["NetIncomeLossAttributableToNoncontrollingInterest"], e) or 0
                ni = total - minority
                # Some report minority interests elsewhere and call the total net income.
                # Their own earnings per share says which figure belongs to shareholders.
                ps = next((v for x in eps if (v := at(x, e))), None)
                count = next((v for w in weighted if (v := at(w, e))), None)
                if ps and count and abs(total - ps * count) < abs(ni - ps * count):
                    ni = total
            else:
                ni = first(["NetIncomeLossAvailableToCommonStockholdersBasic"], e)
        rows["ni"].append(r1(ni))

        da = first(DA, e)
        if da is None:
            dep, am = first(["Depreciation"], e), first(["AmortizationOfIntangibleAssets"], e)
            da = None if dep is None and am is None else (dep or 0) + (am or 0)
        cost = first(DA_COST, e)
        if cost and cost > 2 * (da or 0):   # clearly a separate, larger pool
            da = (da or 0) + cost
        elif cost and da:                   # may be the same total, so don't add
            da = max(da, cost)
        rows["da"].append(r1(da))

        imp = every(IMPAIR, e)
        good, other = first(["GoodwillImpairmentLoss"], e), every(IMPAIR_INTANG, e)
        if good is not None or other:
            imp.append((good or 0) + max(other, default=0))
        rows["imp"].append(r1(max(imp) if imp else None))

        cap = first(CAPEX_PPE, e)
        if cap is not None:
            soft = every(CAPEX_SOFT, e)
            cap = abs(cap) + (max(soft) if soft else 0)
        broad = first(CAPEX_ALL, e)
        if broad is not None:
            cap = max(cap or 0, broad)
        if cap is None:
            cap = first(CAPEX_LAST, e)
        if cap is None and every(CAPEX_SOFT, e):    # software is all some companies buy
            cap = max(every(CAPEX_SOFT, e))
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

        sh = next((v for w in weighted if (v := at(w, e))), None) \
            or at(outstanding, e) or at(cover, e, 75)
        if not sh and ni:       # last resort: earnings over earnings per share
            ps = next((v for x in eps if (v := at(x, e))), None)
            sh = ni / ps if ps and abs(ps) >= 0.2 and ni / ps > 0 else None
        rows["sh"].append(None if not sh else round(sh / 1e6, 3))

    def revenues(end):
        found = ((at(series(t, True), end), rank) for rank, t in enumerate(REVENUE))
        return [(v, rank) for v, rank in found if v and v > 0]

    rows["rev"] = [r1(v) for v in smoothest([revenues(e) for e in ends])]

    # No operating income line: profit before tax and interest is the closest equivalent.
    for i, v in enumerate(rows["opinc"]):
        if v is None and rows["pretax"][i] is not None:
            rows["opinc"][i] = round(rows["pretax"][i] + (rows["interest"][i] or 0), 1)

    # Derive gross profit where only cost of sales is reported.
    for i, g in enumerate(rows["gross"]):
        if g is None and rows["rev"][i] and rows["cogs"][i]:
            rows["gross"][i] = round(rows["rev"][i] - rows["cogs"][i], 1)
    del rows["cogs"]

    latest = latest_shares(facts, splits)
    return {"end": ends, **rows, "latestShares": latest, "splits": splits}


def latest_shares(facts, splits):
    """Most recent diluted share count, quarterly or annual: [millions, period end, filed]."""
    gaap, ref = facts["facts"].get("us-gaap") or {}, share_reference(facts)
    best = None
    for tag in SHARES:
        for f in facts_for(gaap, tag, "shares"):
            if not f.get("val") or not f.get("start"):
                continue
            days = (d(f["end"]) - d(f["start"])).days
            # newest period wins; among equals prefer the shortest, then latest filing
            key = (f["end"], -days, f["filed"])
            if best is None or key > best[0]:
                best = (key, rescale(f["val"], ref) * split_factor(splits, f["filed"]) / 1e6, f["end"], f["filed"])
        if best:
            break
    # Two-class companies often give no combined average: use the filing cover instead.
    if best is None:
        for f in facts_for(facts["facts"].get("dei") or {}, "EntityCommonStockSharesOutstanding", "shares"):
            if f.get("val") and (best is None or f["end"] > best[2]):
                best = (None, rescale(f["val"], ref) * split_factor(splits, f["filed"]) / 1e6, f["end"], f["filed"])
    return None if not best else [round(best[1], 3), best[2], best[3]]


def merge_predecessor(new, old):
    """Prepend an older registrant's years when both report the same net income
    for an overlapping year. Returns (merged, ok)."""
    if not new or not old:
        return new, False
    by_end = {e: i for i, e in enumerate(old["end"])}
    checks = [(new["ni"][i], old["ni"][by_end[e]]) for i, e in enumerate(new["end"])
              if e in by_end and new["ni"][i] and old["ni"][by_end[e]]]
    # Only the earliest shared year counts: a subsidiary may go on reporting its own results.
    if not checks or abs(checks[0][0] - checks[0][1]) > 0.05 * abs(checks[0][0]):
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
