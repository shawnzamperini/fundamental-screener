// All the investing arithmetic, in one place. No DOM, no network: the same file
// runs in the browser and in the tests. Money is in USD millions.

export const DEFAULTS = {
  capex: "average",      // "average" | "depreciation" | "greenwald"
  workingCapital: false, // also subtract growth in working capital
  base: "avg3",          // start valuations from "avg3" (3-year average) or "latest"
  discount: 9,           // % a year
  growthCap: 6,          // % a year, ceiling on assumed growth
  terminal: 2.5,         // % a year after year 10
  margin: 25,            // % margin of safety wanted
};

export const METHODS = {
  average: "Average total capex",
  depreciation: "Depreciation",
  greenwald: "Greenwald",
};

const ok = (x) => x !== null && x !== undefined && Number.isFinite(x);
export const mean = (a) => { const v = a.filter(ok); return v.length ? v.reduce((s, x) => s + x, 0) / v.length : null; };
export const median = (a) => {
  const v = a.filter(ok).sort((x, y) => x - y), h = v.length >> 1;
  return !v.length ? null : v.length % 2 ? v[h] : (v[h - 1] + v[h]) / 2;
};
const div = (a, b) => (ok(a) && ok(b) && b !== 0 ? a / b : null);
const col = (c, k) => c.fy[k] || c.fy.end.map(() => null);
const window5 = (i) => Math.max(0, i - 4);

/** Estimated maintenance capital spending for every year: Buffett's (c). */
export function maintenance(c, method) {
  const rev = col(c, "rev"), capex = col(c, "capex"), da = col(c, "da");
  const gross = col(c, "ppegross"), net = col(c, "ppenet");
  const ppe = gross.filter(ok).length >= net.filter(ok).length * 0.8 ? gross : net;
  const n = c.fy.end.length;

  if (method === "depreciation") return da.slice();

  // Trailing five-year average of a yearly spending figure, taken relative to sales
  // so that a growing company is charged at its present size.
  const averaged = (spend) => spend.map((s, i) => {
    const from = window5(i), ratios = [];
    for (let j = from; j <= i; j++) if (ok(spend[j]) && rev[j] > 0) ratios.push(spend[j] / rev[j]);
    // A missing year is filled from its neighbours, but only with two of them to go on.
    if (!ok(s) && ratios.length < 2) return null;
    return rev[i] > 0 && ratios.length ? mean(ratios) * rev[i] : s;
  });
  if (method === "average") return averaged(capex);

  // Greenwald: growth capex = (plant / sales) x increase in sales; the rest is maintenance.
  const maint = Array(n).fill(null);
  for (let i = 0; i < n; i++) {
    if (!ok(capex[i])) continue;
    const ratios = [];
    for (let j = window5(i); j <= i; j++) if (ok(ppe[j]) && rev[j] > 0) ratios.push(ppe[j] / rev[j]);
    const rise = i > 0 && ok(rev[i]) && ok(rev[i - 1]) ? Math.max(0, rev[i] - rev[i - 1]) : 0;
    const growth = ratios.length ? mean(ratios) * rise : 0;
    maint[i] = Math.max(0, capex[i] - growth);
  }
  return averaged(maint);
}

/** Average yearly rise in receivables + inventory - payables over five years, never below zero. */
export function workingCapitalNeed(c) {
  const ar = col(c, "ar"), inv = col(c, "inv"), ap = col(c, "ap");
  const wc = ar.map((x, i) => (ok(x) || ok(inv[i])) ? (x || 0) + (inv[i] || 0) - (ap[i] || 0) : null);
  return wc.map((_, i) => {
    const steps = [];
    for (let j = Math.max(1, i - 4); j <= i; j++) if (ok(wc[j]) && ok(wc[j - 1])) steps.push(wc[j] - wc[j - 1]);
    return steps.length ? Math.max(0, mean(steps)) : 0;
  });
}

/** Owner earnings by year: (a) reported earnings + (b) non-cash charges - (c) maintenance. */
export function ownerEarnings(c, opt) {
  const ni = col(c, "ni"), da = col(c, "da"), imp = col(c, "imp");
  const m = maintenance(c, opt.capex);
  const wc = opt.workingCapital ? workingCapitalNeed(c) : null;
  return c.fy.end.map((_, i) => {
    const a = ni[i], b = ok(da[i]) ? da[i] + (imp[i] || 0) : null;
    const keep = ok(m[i]) ? m[i] + (wc ? wc[i] : 0) : null;
    return { a, b, c: keep, oe: ok(a) && ok(b) && ok(keep) ? a + b - keep : null };
  });
}

/** Yearly growth from a straight-line fit through log(value); steadier than end-to-end growth. */
export function trendGrowth(values, minPoints = 5) {
  const pts = values.map((v, i) => [i, v]).filter(([, v]) => ok(v) && v > 0);
  if (pts.length < minPoints || pts.length < values.filter(ok).length * 0.8) return null;
  const mx = mean(pts.map((p) => p[0])), my = mean(pts.map((p) => Math.log(p[1])));
  let sxy = 0, sxx = 0;
  for (const [x, v] of pts) { sxy += (x - mx) * (Math.log(v) - my); sxx += (x - mx) ** 2; }
  return Math.exp(sxy / sxx) - 1;
}

/** Present value of ten years of growing owner earnings plus a growing perpetuity. Rates in %. */
export function presentValue(base, growth, discount, terminal) {
  const g = growth / 100, r = discount / 100, t = terminal / 100;
  if (!(base > 0) || r <= t) return null;
  let v = 0, cash = base;
  for (let y = 1; y <= 10; y++) { cash *= 1 + g; v += cash / (1 + r) ** y; }
  return v + (cash * (1 + t)) / (r - t) / (1 + r) ** 10;
}

/** The ten-year growth rate (%) that would justify the market value. */
export function impliedGrowth(base, value, discount, terminal) {
  if (!(base > 0) || !(value > 0)) return null;
  let lo = -30, hi = 60;
  if (presentValue(base, hi, discount, terminal) < value) return hi;
  if (presentValue(base, lo, discount, terminal) > value) return lo;
  for (let i = 0; i < 60; i++) {
    const mid = (lo + hi) / 2;
    if (presentValue(base, mid, discount, terminal) < value) lo = mid; else hi = mid;
  }
  return (lo + hi) / 2;
}

/** $ of share price gained per $ of earnings kept per share, over up to ten years. */
export function retainedDollar(c) {
  const ni = col(c, "ni"), dv = col(c, "div"), sh = col(c, "sh"), px = col(c, "px");
  const end = px.length - 1;
  let start = Math.max(0, end - 10);
  while (start < end && !ok(px[start])) start++;
  if (end - start < 5 || !ok(px[end])) return null;
  let kept = 0;
  for (let i = start + 1; i <= end; i++) {
    if (!ok(ni[i]) || !sh[i]) return null;
    kept += (ni[i] - (dv[i] || 0)) / sh[i];
  }
  return kept > 0 ? { ratio: (px[end] - px[start]) / kept, years: end - start } : null;
}

/** Every number the site shows for one company. */
export function analyse(c, options = {}) {
  const opt = { ...DEFAULTS, ...options };
  const n = c.fy.end.length, last = n - 1, ten = Math.max(0, n - 10);
  const ni = col(c, "ni"), rev = col(c, "rev"), eq = col(c, "equity"), debt = col(c, "debt");
  const cash = col(c, "cash"), st = col(c, "stinv"), op = col(c, "opinc"), sh = col(c, "sh"), px = col(c, "px");
  const tax = col(c, "tax"), pre = col(c, "pretax");
  const usesOE = c.kind !== "financial";

  const parts = ownerEarnings(c, opt);
  const oe = parts.map((p) => (usesOE ? p.oe : null));
  const y = c.fy.end.map((_, i) => {
    const e0 = i ? eq[i - 1] : null;
    const avgEq = ok(eq[i]) ? (ok(e0) ? (eq[i] + e0) / 2 : eq[i]) : null;
    const rate = pre[i] > 0 && ok(tax[i]) ? Math.min(0.4, Math.max(0, tax[i] / pre[i])) : 0.21;
    const capital = ok(eq[i]) ? eq[i] + (debt[i] || 0) - (cash[i] || 0) - (st[i] || 0) : null;
    const cap = ok(px[i]) && sh[i] ? px[i] * sh[i] : null;
    const tangible = ok(eq[i]) ? eq[i] - (col(c, "goodwill")[i] || 0) - (col(c, "intang")[i] || 0) : null;
    return {
      // Return on equity means nothing once buybacks or losses have shrunk equity to a sliver.
      roe: avgEq > 0 && eq[i] > 0 && !(eq[i] < 0.05 * col(c, "assets")[i]) ? div(ni[i], avgEq) : null,
      roic: usesOE && capital > 0 && ok(op[i]) ? (op[i] * (1 - rate)) / capital : null,
      rota: tangible > 0 ? div(ni[i], tangible) : null,
      gm: rev[i] > 0 ? div(col(c, "gross")[i], rev[i]) : null,
      om: rev[i] > 0 ? div(op[i], rev[i]) : null,
      nm: rev[i] > 0 ? div(ni[i], rev[i]) : null,
      oePs: div(oe[i], sh[i]), eps: div(ni[i], sh[i]),
      oeYield: div(oe[i], cap), eYield: div(ni[i], cap),
      cover: op[i] > 0 && col(c, "interest")[i] > 0 ? op[i] / col(c, "interest")[i] : null,
      bvps: div(eq[i], sh[i]),
    };
  });

  const oe10 = oe.slice(ten), y10 = y.slice(ten), ni10 = ni.slice(ten).filter(ok);
  const recent = oe.slice(-3).filter(ok);
  const base = !ok(oe[last]) ? null : opt.base === "latest" ? oe[last] : mean(recent);
  const mcap = ok(c.price) && c.shares > 0 ? c.price * c.shares : null;
  const growth = usesOE ? trendGrowth(oe10) : null;

  // Share count change, starting after any jump of 2x or more (a listing or a merger).
  let s0 = ten;
  for (let i = ten + 1; i < n; i++) if (sh[i] > 0 && sh[i - 1] > 0 && sh[i] / sh[i - 1] >= 2) s0 = i;
  while (s0 < last && !sh[s0]) s0++;
  const shareChange = s0 < last && sh[s0] && sh[last] ? sh[last] / sh[s0] - 1 : null;

  const om = y10.map((v) => v.om).filter(ok), omMean = mean(om);
  const omSpread = om.length >= 5 && omMean > 0
    ? Math.sqrt(mean(om.map((v) => (v - omMean) ** 2))) / omMean : null;

  // Interest without matching debt means the debt was filed under a tag we don't read.
  const paid = col(c, "interest")[last];
  const debtUnknown = usesOE && paid > 5 && paid > 0.2 * (debt[last] || 0);

  const g = Math.max(0, Math.min(opt.growthCap, ok(growth) ? growth * 100 : 0));
  const value = usesOE ? presentValue(base, g, opt.discount, opt.terminal) : null;
  const out = {
    c, opt, parts, oe, y, years: n, base, mcap, usesOE, growth, assumedGrowth: g,
    oeYield: base !== null ? div(base, mcap) : null,
    pe: ni[last] > 0 ? div(mcap, ni[last]) : null,
    pb: eq[last] > 0 ? div(mcap, eq[last]) : null,
    // medians, so one freak year cannot make or break a decade
    roe: median(y10.map((v) => v.roe)), roic: median(y10.map((v) => v.roic)),
    gm: mean(y10.map((v) => v.gm)), omMean, omSpread,
    profitable: ni10.filter((v) => v > 0).length, counted: ni10.length,
    debtYears: !usesOE || debtUnknown ? null : !(debt[last] > 0) ? 0 : base > 0 ? debt[last] / base : Infinity,
    shareChange, shareSince: c.fy.end[s0].slice(0, 4),
    dollar: retainedDollar(c),
    sbcShare: base > 0 ? div(col(c, "sbc")[last], base) : null,
    payout: ni[last] > 0 ? div(col(c, "div")[last] || 0, ni[last]) : null,
    value, valuePs: div(value, c.shares),
    implied: usesOE ? impliedGrowth(base, mcap, opt.discount, opt.terminal) : null,
  };
  out.discountToValue = value && mcap ? 1 - mcap / value : null;
  out.tests = tests(out);
  const judged = out.tests.filter((t) => t.pass !== null);
  out.passed = judged.filter((t) => t.pass).length;
  out.judged = judged.length;
  return out;
}

/** Business-quality tests. Price is judged separately. `pass` is null when it can't be judged. */
export function tests(r) {
  const T = (id, label, pass, value) => ({ id, label, pass, value });
  const enough = r.counted >= 7;
  const list = [
    T("steady", "Profitable every year", enough ? r.profitable === r.counted : null,
      `${r.profitable} of ${r.counted} years`),
    T("roe", "Typical return on equity 15% or more", ok(r.roe) ? r.roe >= 0.15 : null, pct(r.roe)),
  ];
  if (r.usesOE) list.push(
    T("roic", "Typical return on capital 12% or more", ok(r.roic) ? r.roic >= 0.12 : null, pct(r.roic)),
    T("growth", "Owner earnings growing 5% a year or more",
      ok(r.growth) ? r.growth >= 0.05 : r.base !== null && r.base <= 0 ? false : null,
      ok(r.growth) ? `${pct(r.growth)} a year` : "no steady trend"),
    T("debt", "Debt under 4 years of owner earnings", r.base === null || r.debtYears === null ? null : r.debtYears <= 4,
      r.debtYears === null ? "not clearly reported" : r.debtYears === 0 ? "none reported" : r.debtYears === Infinity ? "nothing to repay it with" : `${r.debtYears?.toFixed(1)} years`),
    T("margins", "Steady operating margin",
      ok(r.omSpread) ? r.omSpread <= 0.25 : ok(r.omMean) && r.omMean <= 0 ? false : null,
      ok(r.omSpread) ? `varies ±${Math.round(r.omSpread * 100)}% around ${pct(r.omMean)}` : ok(r.omMean) ? `averages ${pct(r.omMean)}` : "not reported"),
  );
  list.push(
    T("shares", "Share count flat or falling", ok(r.shareChange) ? r.shareChange <= 0.005 : null,
      ok(r.shareChange) ? `${pct(r.shareChange, true)} since ${r.shareSince}` : "not enough years"),
    T("dollar", "Each $1 kept added at least $1 of market value", r.dollar ? r.dollar.ratio >= 1 : null,
      r.dollar ? `$${r.dollar.ratio.toFixed(2)} over ${r.dollar.years} years` : "needs 5 years of prices"),
  );
  return list;
}

export function pct(x, signed) {
  if (!ok(x)) return "n/a";
  const v = x * 100, s = Math.abs(v) >= 99.5 ? Math.round(v).toLocaleString("en-US") : v.toFixed(1);
  return (signed && v > 0 ? "+" : "") + s.replace("-", "−") + "%";
}
