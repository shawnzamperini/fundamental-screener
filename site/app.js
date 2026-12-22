import { analyse, DEFAULTS, METHODS, presentValue, impliedGrowth, pct } from "./metrics.js";
import { guide } from "./guide.js";
import { chart } from "./chart.js";

const $ = (s, el = document) => el.querySelector(s);
const main = $("#main");
export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const ok = Number.isFinite;

// ---------- formatting (inputs are in $ millions) ----------
const money = (m) => {
  if (!ok(m)) return "n/a";
  const a = Math.abs(m), s = m < 0 ? "−" : "";
  const [v, u] = a >= 1e6 ? [a / 1e6, "T"] : a >= 1e3 ? [a / 1e3, "B"] : [a, "M"];
  return `${s}$${v >= 100 ? v.toFixed(0) : v.toFixed(1)}${u}`;
};
const usd = (x) => (ok(x) ? `${x < 0 ? "−" : ""}$${Math.abs(x).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : "n/a");
const times = (x) => (ok(x) ? `${x.toFixed(1)}×` : "n/a");
const yearsOf = (x) => (x === Infinity ? "∞" : ok(x) ? (x === 0 ? "none" : x.toFixed(1)) : "n/a");
const fyLabel = (end) => new Date(end + "T12:00").toLocaleDateString("en-US", { month: "short", year: "numeric" });

// ---------- state ----------
const FILTERS = { q: "", sector: "", tests: "", yield: "", roe: "", debt: "", discount: "", hideFin: false, sort: "oeYield", dir: -1, show: 50 };
let opt = { ...DEFAULTS }, f = { ...FILTERS }, data, results;
try {
  const s = JSON.parse(localStorage.getItem("screener") || "{}");
  opt = { ...opt, ...s.opt }; f = { ...f, ...s.f, show: 50 };
} catch { /* private browsing: start from defaults */ }
const save = () => { try { localStorage.setItem("screener", JSON.stringify({ opt, f })); } catch { /* fine */ } };
const recompute = () => { results = data.companies.map((c) => analyse(c, opt)); save(); };

// ---------- screen ----------
const COLS = [
  ["name", "Company", (r) => r.c.n, "co"],
  ["roic", "Return on capital, last 15 years", (r) => r.roic ?? r.roe, "st"],
  ["passed", "Quality tests", (r) => (r.judged ? r.passed / r.judged + r.judged / 1000 : null), "r"],
  ["oeYield", "Owner earnings yield", (r) => r.oeYield, "r"],
  ["growth", "Growth a year", (r) => r.growth, "r"],
  ["roe", "Return on equity", (r) => r.roe, "r"],
  ["debtYears", "Years to repay debt", (r) => r.debtYears, "r"],
  ["discountToValue", "Price against value", (r) => r.discountToValue, "r"],
];
const PRESETS = {
  all: ["Every company", {}],
  quality: ["Wonderful businesses", { tests: 85, sort: "passed" }],
  fair: ["Wonderful at a fair price", { tests: 75, discount: 0, sort: "discountToValue" }],
  cheap: ["Cheap on owner earnings", { yield: 7, sort: "oeYield" }],
  fortress: ["Little debt, high returns", { debt: 2, roe: 20, sort: "roe" }],
};
const against = (d) => !ok(d) ? "n/a" : d >= 0 ? `<span class="good">${Math.round(d * 100)}% below</span>`
  : d < -4 ? `${(1 - d).toFixed(0)}× value` : `${Math.round(-d * 100)}% above`;
const band = (v) => (!ok(v) ? "bx" : v < 0 ? "b0" : v < 0.08 ? "b1" : v < 0.12 ? "b2" : v < 0.2 ? "b3" : v < 0.35 ? "b4" : "b5");
function strip(r) {
  const key = r.usesOE ? "roic" : "roe", v = r.y.slice(-15).map((y) => (ok(y[key]) ? y[key] : y.roe));
  const pad = Array(15 - v.length).fill(null);
  const pos = v.filter((x) => x >= 0.12).length;
  return `<span class="strip" role="img" aria-label="${pos} of ${v.length} years at 12% or more">${[...pad, ...v].map((x) => `<i class="${band(x)}"></i>`).join("")}</span>`;
}
function matching() {
  const q = f.q.trim().toLowerCase(), min = (v, x, k = 100) => x === "" || (ok(v) && v * k >= +x);
  const list = results.filter((r) =>
    (!q || r.c.n.toLowerCase().includes(q) || r.c.t.toLowerCase().startsWith(q)) &&
    (!f.sector || r.c.sec === f.sector) && !(f.hideFin && !r.usesOE) &&
    (f.tests === "" || (r.judged >= 4 && (r.passed / r.judged) * 100 >= +f.tests)) &&
    min(r.oeYield, f.yield) && min(r.roe, f.roe) && min(r.discountToValue, f.discount) &&
    (f.debt === "" || (r.debtYears !== null && r.debtYears <= +f.debt)));
  const get = COLS.find((c) => c[0] === f.sort)[2];
  return list.sort((a, b) => {
    const x = get(a), y = get(b), nx = x === null || x === undefined, ny = y === null || y === undefined;
    if (nx || ny) return nx - ny;      // unknowns always last
    return (typeof x === "string" ? x.localeCompare(y) : x === y ? 0 : x - y) * f.dir;
  });
}
const rowHTML = (r) => {
  const cell = (label, v) => `<span class="r"><span class="lab">${label}</span>${v}</span>`;
  return `<a class="row" href="#co-${esc(r.c.t.replace(".", "-"))}">
    <span class="co"><b>${esc(r.c.n)}</b><small>${esc(r.c.t)}, ${esc(r.c.sub)}</small></span>
    <span class="st">${strip(r)}</span>
    ${cell("Quality tests", `${r.passed} of ${r.judged}`)}
    ${cell("Owner yield", pct(r.oeYield))}${cell("Growth a year", pct(r.growth))}
    ${cell("Return on equity", pct(r.roe))}${cell("Debt, years", yearsOf(r.debtYears))}
    ${cell("Price against value", against(r.discountToValue))}</a>`;
};
function drawRows() {
  const list = matching();
  $("#count").textContent = `${list.length} of ${results.length} companies`;
  $("#rows").innerHTML = list.length ? list.slice(0, f.show).map(rowHTML).join("")
    : `<div class="empty"><h3>No company passes all of these filters</h3><p>Loosen one, starting with the owner earnings yield or the discount to value.</p></div>`;
  $("#more").hidden = list.length <= f.show;
  document.querySelectorAll(".head button").forEach((b) =>
    b.dataset.k === f.sort ? b.setAttribute("aria-sort", f.dir > 0 ? "ascending" : "descending") : b.removeAttribute("aria-sort"));
  save();
}
const settingsLine = () => `${METHODS[opt.capex]} as maintenance spending, ${opt.discount}% discount rate, growth capped at ${opt.growthCap}%`;
const num = (id, label, v, ph = "any") => `<label>${label}<input id="${id}" type="number" inputmode="decimal" step="any" value="${esc(v)}" placeholder="${ph}"></label>`;
function methodButtons() {
  return `<div class="seg" role="group" aria-label="How to estimate maintenance spending">${Object.entries(METHODS).map(([k, v]) =>
    `<button data-method="${k}" aria-pressed="${opt.capex === k}">${v}</button>`).join("")}</div>`;
}
const previewNote = () => data.preview ? `<p class="notice"><b>Preview with three companies.</b> The financial histories are real SEC filings. Prices are recent closes entered by hand, and Snowflake has none (its filings here stop at January 2025). The live site covers the S&amp;P 500.</p>` : "";

function screen() {
  const sectors = [...new Set(data.companies.map((c) => c.sec))].sort();
  main.innerHTML = `${previewNote()}
  <h1>What would an owner take home?</h1>
  <p class="lede">Companies ranked by the cash their owners could withdraw each year without weakening the business, against what the market asks for them.</p>
  <div class="fields">
    <label class="wide">Company or ticker<input id="q" type="search" value="${esc(f.q)}" autocomplete="off"></label>
    <label>Ready-made screens<select id="preset"><option value="">Custom</option>${Object.entries(PRESETS).map(([k, p]) => `<option value="${k}">${p[0]}</option>`).join("")}</select></label>
    <label>Sector<select id="sector"><option value="">All sectors</option>${sectors.map((s) => `<option${s === f.sector ? " selected" : ""}>${esc(s)}</option>`).join("")}</select></label>
  </div>
  <details id="filters"><summary>Filters</summary><div class="fields">
    ${num("tests", "Tests passed, at least %", f.tests)}${num("yield", "Owner yield, at least %", f.yield)}
    ${num("roe", "Return on equity, at least %", f.roe)}${num("debt", "Debt years, at most", f.debt)}
    ${num("discount", "Below value by, at least %", f.discount)}
    <label class="check"><input id="hideFin" type="checkbox"${f.hideFin ? " checked" : ""}> Hide banks and insurers</label>
  </div></details>
  <details id="assume"><summary>Valuation settings</summary><div>
    <p class="note" style="margin-top:0">Maintenance spending is a judgement. Try each method and see which companies hold up.</p>
    ${methodButtons()}
    <div class="fields" style="margin-top:14px">
      <label>Start from<select id="base"><option value="avg3">3-year average</option><option value="latest"${opt.base === "latest" ? " selected" : ""}>Latest year</option></select></label>
      ${num("o-discount", "Discount rate, %", opt.discount)}${num("o-growthCap", "Growth capped at, %", opt.growthCap)}
      ${num("o-terminal", "Growth after year 10, %", opt.terminal)}
      <label class="check"><input id="wc" type="checkbox"${opt.workingCapital ? " checked" : ""}> Subtract working capital growth</label>
    </div><p><button id="reset">Restore defaults</button></p></div></details>
  <div class="tools"><span><b id="count"></b><br><span class="note" id="settings"></span></span>
    <label class="lab" style="flex:1 1 180px">Sort by<select id="sort">${COLS.map((c) => `<option value="${c[0]}"${c[0] === f.sort ? " selected" : ""}>${c[1].replace(", last 15 years", "")}</option>`).join("")}</select></label>
    <button id="copy">Copy table</button></div>
  <div class="key" aria-hidden="true"><b>Yearly return on capital</b><span><i class="b0"></i>loss</span><span><i></i>under 8%</span><span><i class="b2"></i>8–12</span><span><i class="b3"></i>12–20</span><span><i class="b4"></i>20–35</span><span><i class="b5"></i>over 35%</span></div>
  <div class="row head">${COLS.map((c) => `<span class="${c[3]}"><button data-k="${c[0]}">${c[1]}</button></span>`).join("")}</div>
  <div id="rows"></div><p><button id="more">Show 50 more</button></p>`;

  const refresh = () => { recompute(); $("#settings").textContent = settingsLine(); drawRows(); };
  $("#settings").textContent = settingsLine(); drawRows();
  if (!f.sector && !f.hideFin && ["tests", "yield", "roe", "debt", "discount"].every((k) => f[k] === "")) $("#preset").value = "all";
  if (["tests", "yield", "roe", "debt", "discount"].some((k) => f[k] !== "")) $("#filters").open = true;
  for (const id of ["q", "sector", "tests", "yield", "roe", "debt", "discount"])
    $("#" + id).addEventListener("input", (e) => { f[id] = e.target.value; f.show = 50; if (id !== "q") $("#preset").value = ""; drawRows(); });
  $("#hideFin").onchange = (e) => { f.hideFin = e.target.checked; drawRows(); };
  $("#preset").onchange = (e) => {
    const p = PRESETS[e.target.value]; if (!p) return;
    f = { ...FILTERS, dir: -1, ...p[1] };
    screen(); $("#preset").value = Object.keys(PRESETS).find((k) => PRESETS[k] === p); $("#preset").focus();
  };
  $("#sort").onchange = (e) => { f.sort = e.target.value; f.dir = /name|debt/.test(f.sort) ? 1 : -1; drawRows(); };
  $(".head").onclick = (e) => {
    const k = e.target.dataset.k; if (!k) return;
    if (f.sort === k) f.dir = -f.dir; else { f.sort = k; f.dir = /name|debt/.test(k) ? 1 : -1; }
    $("#sort").value = k; drawRows();
  };
  $("#more").onclick = () => { f.show += 50; drawRows(); };
  $("#assume").addEventListener("click", (e) => {
    const m = e.target.dataset.method; if (!m) return;
    opt.capex = m; markMethod(); refresh();
  });
  $("#base").onchange = (e) => { opt.base = e.target.value; refresh(); };
  $("#wc").onchange = (e) => { opt.workingCapital = e.target.checked; refresh(); };
  for (const k of ["discount", "growthCap", "terminal"])
    $("#o-" + k).addEventListener("input", (e) => { const v = parseFloat(e.target.value); if (ok(v) && v >= 0 && v <= 40) { opt[k] = v; refresh(); } });
  $("#reset").onclick = () => { opt = { ...DEFAULTS }; recompute(); screen(); $("#assume").open = true; };
  $("#copy").onclick = async (e) => {
    const rows = matching().map((r) => [r.c.t, r.c.n, r.c.sec, r.passed, r.judged, r.oeYield, r.growth, r.roe, r.roic, r.debtYears, r.pe, r.pb, r.c.price, r.valuePs].map((v) => (typeof v === "number" ? +v.toFixed(4) : v ?? "")).join("\t"));
    const text = ["Ticker\tCompany\tSector\tTests passed\tTests judged\tOwner earnings yield\tGrowth\tROE\tROIC\tDebt years\tP/E\tP/B\tPrice\tValue per share", ...rows].join("\n");
    try { await navigator.clipboard.writeText(text); e.target.textContent = "Copied, paste into a sheet"; } catch { e.target.textContent = "Copying was blocked"; }
    setTimeout(() => { if (e.target.isConnected) e.target.textContent = "Copy table"; }, 2500);
  };
}
const markMethod = () => document.querySelectorAll("[data-method]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.method === opt.capex));

// ---------- company ----------
function company(t) {
  const c = data.companies.find((x) => x.t.replace(".", "-") === t);
  if (!c) { main.innerHTML = `<h1>${esc(t)} isn't in this list</h1><p><a href="#screen">Back to the screen</a></p>`; return; }
  main.innerHTML = `<a class="crumb" href="#screen">All companies</a><h1>${esc(c.n)}</h1><div id="body"></div>`;
  const local = { price: c.price, growth: null };
  drawCompany(c, local);
}

const CHARTS = (r) => {
  const F = (k) => r.c.fy[k], y = (k) => r.y.map((v) => v[k]);
  return [
    ["Owner earnings and reported earnings", "When owner earnings run well below reported earnings, the business is swallowing its profits.", "line", money, [["Owner earnings", r.oe], ["Reported earnings", F("ni")]], r.usesOE],
    ["Return on capital and equity", "High and steady beats high once. Equity returns can be inflated by debt and buybacks.", "line", pct, [["Return on capital", y("roic")], ["Return on equity", y("roe")]]],
    ["Margins", "Steady margins suggest pricing power.", "line", pct, [["Gross", y("gm")], ["Operating", y("om")], ["Net", y("nm")]], r.c.kind !== "financial"],
    ["Where the cash went", "Reinvestment, dividends and buybacks each year.", "stack", money, [["Capital spending", F("capex")], ["Dividends", F("div")], ["Buybacks", F("buyback")]]],
    ["Debt against owner earnings", "How many years of owner earnings would it take to clear the debt?", "line", money, [["Debt", F("debt")], ["Owner earnings", r.oe]], r.usesOE],
    ["Owner earnings per share", "What each share's claim on the business has done.", "stack", usd, [["Per share", y("oePs")]], r.usesOE],
    ["Shares outstanding, millions", "Falling means your slice grows without buying more.", "stack", (v) => (ok(v) ? Math.round(v).toLocaleString("en-US") : "n/a"), [["Diluted shares", F("sh")]]],
    ["Yield at each year-end price", "Higher means the stock was cheaper.", "line", pct, r.usesOE ? [["Owner earnings yield", y("oeYield")], ["Reported earnings yield", y("eYield")]] : [["Earnings yield", y("eYield")]]],
  ].map(([title, sub, type, fmt, s, show = true]) => ({ title, sub, type, fmt, show, series: s.filter(([, v]) => v && v.filter(ok).length > 1) })).filter((x) => x.show && x.series.length);
};

function drawCompany(c, local) {
  const r = analyse({ ...c, price: local.price }, opt), i = r.years - 1, p = r.parts[i], F = c.fy;
  const body = $("#body");
  const byMethod = Object.keys(METHODS).map((m) => [m, analyse(c, { ...opt, capex: m })]);
  body.innerHTML = `<p class="lede">${esc(c.t)}, ${esc(c.sub)}. Fiscal year ended ${fyLabel(F.end[i])}. <a href="https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=${+c.cik}&type=10-K">Annual reports at the SEC</a></p>
  ${r.usesOE ? `<div class="eq" aria-label="Owner earnings for the latest year">
      <div><b>${money(p.a)}</b><p>reported earnings</p></div><span>+</span>
      <div><b>${money(p.b)}</b><p>depreciation, amortization and write-downs</p></div><span>−</span>
      <div><b>${money(p.c)}</b><p>spending needed to stand still${opt.workingCapital ? ", with working capital" : ""}</p></div><span>=</span>
      <div class="res"><b>${money(p.oe)}</b><p>owner earnings</p></div></div>
    <p class="note" style="margin-bottom:6px">The third number is an estimate. Choose how to make it:</p>${methodButtons()}
    <p class="note">${byMethod.map(([m, x]) => `${METHODS[m]}: ${money(x.oe[i])}`).join(". ")}.</p>`
  : `<p class="notice"><b>Owner earnings don't suit this company.</b> For banks, insurers and holding companies, borrowing and lending are the business itself, so capital spending and debt repayment say little. Judge it on return on equity, book value growth and price to book.</p>`}
  ${r.usesOE && !ok(p.c) ? `<p class="notice"><b>Capital spending is missing.</b> This company files it under a label of its own, so owner earnings can't be worked out with this method. The Depreciation method may still work; check capital spending in the annual report.</p>` : ""}
  ${c.kind === "reit" ? `<p class="notice"><b>Property company.</b> Depreciation often overstates real wear on buildings, and property purchases may not appear as capital spending. Compare owner earnings with the company's own funds-from-operations figure.</p>` : ""}
  <div class="two"><section><h2>Quality: ${r.passed} of ${r.judged} tests passed</h2><ul class="tests">${r.tests.map((x) =>
    `<li><b class="${x.pass === null ? "" : x.pass ? "good" : "bad"}">${x.pass === null ? "Unclear" : x.pass ? "✓ Pass" : "✕ Fail"}</b><span>${x.label}<small>${esc(x.value)}</small></span></li>`).join("")}</ul>
    <p class="note">The cut-offs are common rules of thumb, not Buffett's own. <a href="#guide">Why these tests</a></p></section>
  <section id="val"></section></div>
  <h2>${r.years} years of history</h2><div class="charts" id="charts"></div>
  <details><summary>All the numbers</summary><div class="scroll">${table(r)}</div></details>`;
  body.querySelectorAll("[data-method]").forEach((b) => b.onclick = () => { opt.capex = b.dataset.method; recompute(); drawCompany(c, local); $(`[data-method=${opt.capex}]`).focus({ preventScroll: true }); });
  valuation(c, r, local);
  for (const x of CHARTS(r)) chart($("#charts"), { ...x, labels: F.end.map((e) => e.slice(0, 4)), full: F.end.map(fyLabel) });
}

function valuation(c, r, local) {
  const el = $("#val"), multiples = `<div><b>${times(r.pe)}</b><span>price to last fiscal year's earnings</span></div><div><b>${times(r.pb)}</b><span>price to book</span></div>`;
  const priceField = `<label>Share price, $<input id="price" type="number" inputmode="decimal" step="any" value="${local.price ?? ""}" placeholder="Enter a price"></label>`;
  if (!r.usesOE || !(r.base > 0)) {
    el.innerHTML = `<h2>Price</h2>${r.usesOE ? "<p>Owner earnings are negative or can't be worked out, so there is nothing to discount. A value here would rest on hope alone.</p>" : ""}${priceField}<div class="pairs">${multiples}</div>`;
    $("#price").onchange = (e) => { local.price = parseFloat(e.target.value) || null; drawCompany(c, local); };
    return;
  }
  const g0 = local.growth ?? +r.assumedGrowth.toFixed(1);
  const slide = (id, label, v, min, max) => `<label class="slide">${label}<output id="${id}-o"></output><input id="${id}" type="range" min="${min}" max="${max}" step="0.5" value="${v}"></label>`;
  el.innerHTML = `<h2>What it might be worth</h2><p id="verdict" class="big"></p><div class="pairs" id="vals"></div>
    ${slide("g", "Growth for 10 years", g0, -5, 20)}${slide("disc", "Discount rate", opt.discount, 5, 15)}${slide("mos", "Margin of safety", opt.margin, 0, 50)}${priceField}
    <p class="note">Starts from ${money(r.base)} of owner earnings (${opt.base === "avg3" ? "3-year average" : "latest year"}), then ${opt.terminal}% growth forever. ${ok(r.growth) ? `Its own trend is ${pct(r.growth)} a year; the starting assumption is capped at ${opt.growthCap}%.` : "There is no steady growth trend, so the starting assumption is zero."}</p>`;
  const update = () => {
    const g = +$("#g").value, d = +$("#disc").value, m = +$("#mos").value, price = parseFloat($("#price").value) || null;
    local.growth = g; local.price = price;
    const v = presentValue(r.base, g, d, opt.terminal) / c.shares, cap = price ? price * c.shares : null;
    const imp = impliedGrowth(r.base, cap, d, opt.terminal);
    $("#g-o").textContent = `${g}%`; $("#disc-o").textContent = `${d}%`; $("#mos-o").textContent = `${m}%`;
    $("#verdict").textContent = !price ? `About ${usd(v)} a share` : price <= v * (1 - m / 100) ? "Below value, with your margin" : price <= v ? "Below value, but inside your margin" : "Priced above this estimate";
    $("#vals").innerHTML = `<div><b>${usd(v)}</b><span>estimated value a share</span></div><div><b>${usd(v * (1 - m / 100))}</b><span>price with your margin of safety</span></div>
      <div><b>${cap ? pct(r.base / cap) : "n/a"}</b><span>owner earnings yield${data.treasury ? `, against ${data.treasury}% on 10-year Treasuries` : ""}</span></div>
      <div><b>${imp === null ? "n/a" : (imp >= 60 ? "over 60" : imp.toFixed(1)) + "%"}</b><span>yearly growth the price already assumes</span></div>
      <div><b>${r.c.fy.ni[r.years - 1] > 0 && cap ? times(cap / r.c.fy.ni[r.years - 1]) : "n/a"}</b><span>price to last fiscal year's earnings</span></div><div><b>${ok(r.sbcShare) ? pct(r.sbcShare) : "n/a"}</b><span>stock pay as a share of owner earnings, already deducted</span></div>`;
  };
  el.addEventListener("input", update); update();
}

function table(r) {
  const F = r.c.fy, y = (k) => r.y.map((v) => v[k]), one = (v) => (ok(v) ? v.toFixed(1) : "");
  const rows = [
    ["Revenue", F.rev, money], ["Gross margin", y("gm"), pct], ["Operating margin", y("om"), pct], ["Net margin", y("nm"), pct],
    ["(a) Reported earnings", F.ni, money], ...(r.usesOE ? [["(b) Non-cash charges", r.parts.map((p) => p.b), money], ["(c) Maintenance spending", r.parts.map((p) => p.c), money], ["Owner earnings", r.oe, money], ["Owner earnings a share", y("oePs"), usd]] : []),
    ["Earnings a share", y("eps"), usd], ["Operating cash flow", F.cfo, money], ["Total capital spending", F.capex, money], ["Stock-based pay", F.sbc, money],
    ["Return on equity", y("roe"), pct], ["Return on invested capital", y("roic"), pct], ["Return on net tangible assets", y("rota"), pct],
    ["Debt", F.debt, money], ["Cash", F.cash, money], ["Shareholders' equity", F.equity, money], ["Book value a share", y("bvps"), usd], ["Interest cover, times", y("cover"), one],
    ["Dividends", F.div, money], ["Buybacks", F.buyback, money], ["Diluted shares, millions", F.sh, one], ["Year-end price", F.px, usd],
  ].filter(([, v]) => v && v.some(ok));
  const order = F.end.map((_, i) => i).reverse();
  return `<table class="data"><thead><tr><th>Year ended</th>${order.map((i) => `<th>${fyLabel(F.end[i])}</th>`).join("")}</tr></thead><tbody>${rows.map(([n, v, fmt]) =>
    `<tr><th>${n}</th>${order.map((i) => `<td>${ok(v[i]) ? fmt(v[i]) : ""}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
}

// ---------- routing ----------
function route(moved) {
  const h = location.hash.slice(1) || "screen";
  document.querySelectorAll("nav a").forEach((a) => a.hash === "#" + h ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  if (h.startsWith("co-")) company(h.slice(3)); else if (h === "guide") main.innerHTML = guide(); else screen();
  if (moved) scrollTo(0, 0);
}
let screenY = 0;
addEventListener("click", (e) => { if (e.target.closest?.("a.row")) screenY = scrollY; }, true);
try {
  const res = await fetch("data/data.json");
  if (!res.ok) throw new Error(res.status);
  data = await res.json();
  recompute(); route();
  $("#built").textContent = `Data built ${new Date(data.built + "T12:00").toLocaleDateString("en-US", { dateStyle: "long" })}.`;
  addEventListener("hashchange", (e) => { const back = e.oldURL.includes("#co-") && !/#(co-|guide)/.test(e.newURL); route(true); if (back) scrollTo(0, screenY); });
} catch (e) {
  console.error(e);
  main.innerHTML = `<h1>The company data didn't load</h1><p>Reload the page. If this is a new site, the first data build may still be running: check the Actions tab of the repository.</p>`;
}
addEventListener("claude:export", (e) => {
  if ($("#rows")) e.detail.setRows("#rows", matching().map((r) => ({ Company: r.c.n, Ticker: r.c.t, "Quality tests": `${r.passed} of ${r.judged}`, "Owner earnings yield": pct(r.oeYield), "Return on equity": pct(r.roe) })));
});
