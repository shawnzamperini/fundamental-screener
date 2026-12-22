"""Offline tests against real SEC filings (trimmed to the tags in use)."""
import gzip
import io
import json
import sys
import types
import unittest
import urllib.error
from datetime import date
from pathlib import Path
from unittest import mock

from pipeline import build
from pipeline.normalize import effective_splits, find_splits, merge_predecessor, normalize, rescale, smoothest

FX = Path(__file__).parent / "fixtures"
load = lambda t: json.loads(gzip.decompress((FX / f"{t}.json.gz").read_bytes()))


class Mastercard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fy = normalize(load("ma"))

    def year(self, key, y):
        return self.fy[key][[e[:4] for e in self.fy["end"]].index(str(y))]

    def test_net_revenue_not_gross(self):
        # contract revenue before rebates was 29,845 in 2021
        self.assertEqual(self.year("rev", 2021), 18884)
        self.assertEqual(self.year("rev", 2018), 14950)

    def test_net_income_across_tag_change(self):
        self.assertEqual(self.year("ni", 2013), 3116)
        self.assertEqual(self.year("ni", 2023), 11195)

    def test_capex_includes_software(self):
        self.assertEqual(self.year("capex", 2025), 489 + 726)

    def test_ten_for_one_split(self):
        self.assertEqual([s for _, s in self.fy["splits"]], [10])
        self.assertEqual(self.year("sh", 2010), 1310)

    def test_nineteen_years(self):
        self.assertEqual(self.fy["end"][0], "2007-12-31")
        self.assertEqual(len(self.fy["end"]), 19)


class Others(unittest.TestCase):
    def test_changed_fiscal_year(self):
        ends = normalize(load("elf"))["end"]
        self.assertIn("2018-12-31", ends)
        self.assertIn("2020-03-31", ends)

    def test_no_false_splits(self):
        self.assertEqual(find_splits(load("elf")["facts"]["us-gaap"]), [])

    def test_predecessor_must_match(self):
        ma, elf = normalize(load("ma")), normalize(load("elf"))
        self.assertFalse(merge_predecessor(ma, elf)[1])
        young = {k: (v if k in ("latestShares", "splits") else v[-3:]) for k, v in ma.items()}
        joined, ok = merge_predecessor(young, ma)
        self.assertTrue(ok)
        self.assertEqual(joined["sh"], ma["sh"])

    def test_year_end_price_for_52_week_years(self):
        months = [(date(2022, 12, 1), 10.0), (date(2023, 1, 1), 20.0)]
        self.assertEqual(build.price_near(months, "2023-01-01"), 10)
        self.assertEqual(build.price_near(months, "2023-01-31"), 20)

    def test_split_history(self):
        missing = normalize(load("ma"), [])         # absent from the price history, plain in the filings
        known = normalize(load("ma"), [("2014-01-22", 10.0), ("2016-05-01", 1.253)])
        later = normalize(load("ma"), [("2014-01-22", 10.0), ("2026-12-01", 2.0)])
        self.assertEqual(known["sh"], normalize(load("ma"))["sh"])      # same as detection
        self.assertEqual(missing["sh"], known["sh"])
        self.assertAlmostEqual(later["latestShares"][0], 2 * known["latestShares"][0])

    def test_split_restated_before_it_took_effect(self):
        f = load("ma")          # restated in the 10-K of 2014-02-14; pretend the split came in March
        self.assertEqual(normalize(f, [("2014-03-10", 10.0)])["sh"], normalize(f)["sh"])

    def test_split_stamped_before_an_unadjusted_report(self):
        # the price history says 1 September; the 10-K of 6 September still used old shares
        def f(start, end, val, filed, form="10-Q"):
            return {"start": start, "end": end, "val": val, "filed": filed, "form": form}
        new = "2023-05-24"
        w = [f("2019-08-01", "2020-07-31", 97e6, "2022-09-06", "10-K"),
             f("2021-08-01", "2021-10-31", 97e6, "2021-11-20"), f("2021-08-01", "2021-10-31", 291e6, new)]
        gaap = {t: {"units": {"shares": w}} for t in ("WeightedAverageNumberOfDilutedSharesOutstanding",
                                                      "WeightedAverageNumberOfSharesOutstandingBasic")}
        self.assertEqual(effective_splits(gaap, [("2022-09-01", 3.0)]), [("2022-10-02", 3)])

    def test_annual_report_outranks_a_mislabelled_quarterly(self):
        f = load("ma")
        f["facts"]["us-gaap"]["Revenues"]["units"]["USD"].append(
            {"start": "2025-01-01", "end": "2025-12-31", "val": 8e9, "form": "10-Q", "filed": "2026-04-30"})
        self.assertEqual(normalize(f)["rev"][-1], 32791)

    def test_depreciation_in_cost_of_sales(self):
        def da(cost):
            f = load("ma")
            f["facts"]["us-gaap"]["CostOfGoodsAndServicesSoldDepreciationAndAmortization"] = {"units": {"USD": [
                {"start": "2025-01-01", "end": "2025-12-31", "val": cost, "form": "10-K", "filed": "2026-02-11"}]}}
            return normalize(f)["da"][-1]
        self.assertEqual(da(5000e6), 6143)      # a separate fleet: 1,143 + 5,000
        self.assertEqual(da(1300e6), 1300)      # probably the same total
        self.assertEqual(da(400e6), 1143)       # already inside the main line

    def test_proxy_statement_figures_are_ignored(self):
        f = load("ma")
        f["facts"]["us-gaap"]["ProfitLoss"]["units"]["USD"].append(
            {"start": "2025-01-01", "end": "2025-12-31", "val": 14968, "form": "DEF 14A", "filed": "2026-04-30"})
        self.assertEqual(normalize(f)["ni"][-1], 14968)

    def test_revenue_follows_the_consistent_line(self):
        # a stray component reported under the preferred tag for two years
        self.assertEqual(smoothest([[(100, 0)], [(12, 0), (105, 2)], [(13, 0), (110, 2)], [(115, 0)]]),
                         [100, 105, 110, 115])
        self.assertEqual(smoothest([[], [(5, 1)], [], [(6, 0), (6, 1)]]), [None, 5, None, 6])

    def test_share_units(self):
        self.assertEqual(rescale(716.4, 705e6), 716.4e6)
        self.assertEqual(rescale(192058, 192e6), 192058000)
        self.assertEqual(rescale(50e6, 60e6), 50e6)
        self.assertEqual(rescale(1e6, 300e6), 1e6)      # small, but not a unit error


class Refusal(unittest.TestCase):
    def test_403_stops_at_once_and_reports_why(self):
        err = lambda *a, **k: (_ for _ in ()).throw(urllib.error.HTTPError(
            "u", 403, "Forbidden", {}, io.BytesIO(b"<h1>Undeclared tool</h1><style>x</style>")))
        sec = build.Sec("t@example.com")
        with mock.patch("urllib.request.urlopen", side_effect=err) as call:
            with self.assertRaisesRegex(build.Refused, "^Undeclared tool$"):
                sec.get("https://data.sec.gov/x")
            with self.assertRaises(build.Refused):
                sec.get("https://data.sec.gov/y")
        self.assertEqual(call.call_count, 1)


class WholeBuild(unittest.TestCase):
    def test_end_to_end_without_network(self):
        try:
            import pandas as pd
        except ImportError:
            self.skipTest("pandas not installed")
        listing = ("Symbol,Security,GICS Sector,GICS Sub-Industry,Headquarters Location,Date added,CIK,Founded,Exchange\n"
                   "MA,Mastercard,Financials,Transaction & Payment Processing Services,,,1141391,,NYSE\n"
                   "MA.B,Mastercard B,Financials,Transaction & Payment Processing Services,,,1141391,,NYSE\n"
                   "ELF,e.l.f.,Consumer Staples,Personal Care Products,,,1600033,,NYSE\n").encode()

        def get(self, url, tries=4):
            return listing if url.endswith(".csv") else json.dumps(load("ma" if "1141391" in url else "elf")).encode()

        def download(tickers, **kw):
            ix = pd.date_range("2006-06-01", "2026-12-01", freq="MS")
            return pd.concat({t: pd.DataFrame({"Close": 100.0, "Stock Splits": 0.0}, index=ix) for t in tickers}, axis=1)

        out = Path(self.id().replace(".", "_") + ".json")
        fake = types.SimpleNamespace(download=download)
        try:
            with mock.patch.object(build.Sec, "get", get), mock.patch.dict(sys.modules, yfinance=fake), \
                    mock.patch.dict("os.environ", SEC_CONTACT="t@example.com"), \
                    mock.patch.object(sys, "argv", ["build", "--out", str(out)]):
                build.main()
            data = json.loads(out.read_text())
        finally:
            out.unlink(missing_ok=True)
        self.assertEqual([c["t"] for c in data["companies"]], ["MA", "ELF"])
        ma = data["companies"][0]
        self.assertEqual((ma["price"], ma["shares"], ma["kind"]), (100, 876, "normal"))
        self.assertEqual(ma["fy"]["px"][-1], 100)
        self.assertEqual(data["treasury"], 100)


if __name__ == "__main__":
    unittest.main()
