import test from "node:test";
import assert from "node:assert/strict";
import { analyse, maintenance, ownerEarnings, presentValue, impliedGrowth, retainedDollar, trendGrowth } from "../site/metrics.js";

const near = (a, b, t = 1e-6) => assert.ok(Math.abs(a - b) <= t, `${a} is not close to ${b}`);
const years = (n) => Array.from({ length: n }, (_, i) => `${2016 + i}-12-31`);
const flat = (n, v) => Array(n).fill(v);
// A business growing sales by 100 a year: plant is half of sales, capex is 80.
const firm = (extra = {}) => ({
  t: "X", n: "X", sec: "", sub: "", kind: "normal", price: 10, shares: 100,
  fy: { end: years(10), rev: years(10).map((_, i) => 1000 + 100 * i), ni: flat(10, 100), da: flat(10, 30),
        capex: flat(10, 80), ppegross: years(10).map((_, i) => 500 + 50 * i), equity: flat(10, 500),
        opinc: flat(10, 130), tax: flat(10, 26), pretax: flat(10, 130), debt: flat(10, 200), cash: flat(10, 100),
        sh: flat(10, 100), px: years(10).map((_, i) => 5 + i), div: flat(10, 50), ...extra } });

test("Buffett's Scott Fetzer identity: when (c) equals (b), owner earnings equal earnings", () => {
  assert.deepEqual(ownerEarnings(firm(), { capex: "depreciation" }).map((x) => x.oe), flat(10, 100));
});
test("average method scales five years of capex to current sales", () => {
  const c = firm(), r = [1500, 1600, 1700, 1800, 1900].reduce((s, v) => s + 80 / v, 0) / 5;
  near(maintenance(c, "average")[9], r * 1900);
});
test("Greenwald removes plant bought for growth: 80 - 0.5 x 100 = 30", () => {
  const c = firm(), r = [1500, 1600, 1700, 1800, 1900].reduce((s, v) => s + 30 / v, 0) / 5;
  near(maintenance(c, "greenwald")[9], r * 1900);
});
test("present value matches the closed-form growing perpetuity", () => {
  // the same growth in both stages collapses to base x (1+g) / (r-g)
  near(presentValue(100, 3, 9, 3), (100 * 1.03) / 0.06, 1e-6);
  assert.equal(presentValue(-5, 3, 9, 3), null);
  assert.equal(presentValue(100, 3, 2, 3), null);
});
test("implied growth inverts present value", () => near(impliedGrowth(100, presentValue(100, 7.5, 9, 2.5), 9, 2.5), 7.5, 1e-6));
test("trend growth recovers a constant rate and refuses mostly negative series", () => {
  near(trendGrowth(years(10).map((_, i) => 50 * 1.08 ** i)), 0.08);
  assert.equal(trendGrowth([-1, -2, 3, 4, 5, 6, 7, -3, -4]), null);
});
test("retained dollar: price up 9, kept 0.50 a share for 9 years", () => near(retainedDollar(firm()).ratio, 9 / 4.5));
test("hand-worked ratios", () => {
  const r = analyse(firm(), { capex: "depreciation", base: "latest" });
  near(r.roe, 0.2); near(r.roic, (130 * 0.8) / 600); near(r.pe, 10); near(r.oeYield, 0.1); near(r.debtYears, 2);
});
test("missing data gives n/a, never a pass", () => {
  const r = analyse(firm({ capex: flat(10, null), da: flat(10, null) }));
  assert.equal(r.base, null); assert.equal(r.value, null);
  assert.equal(r.tests.find((t) => t.id === "debt").pass, null);
});
test("negative equity does not produce a return on equity", () => {
  assert.equal(analyse(firm({ equity: flat(10, -50) })).roe, null);
});
test("banks are not judged on owner earnings", () => {
  const r = analyse({ ...firm(), kind: "financial" });
  assert.equal(r.value, null); assert.ok(!r.tests.some((t) => t.id === "debt"));
});
