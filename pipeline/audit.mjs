// Prints a data-quality report for site/data/data.json, using the site's own formulas.
//   node pipeline/audit.mjs            companies with something suspicious
//   node pipeline/audit.mjs --all      plus one line of key figures per company
import fs from "node:fs";
import { analyse } from "../site/metrics.js";

const data = JSON.parse(fs.readFileSync(new URL("../site/data/data.json", import.meta.url)));
const ok = Number.isFinite;
const n0 = (x) => (ok(x) ? Math.round(x) : "-"), p = (x) => (ok(x) ? (x * 100).toFixed(1) : "-");
const count = {}, lines = [];
const built = new Date(data.built);

for (const c of data.companies) {
  const r = analyse(c), F = c.fy, i = F.end.length - 1, at = (k, j = i) => F[k]?.[j] ?? null;
  const flags = [];
  const flag = (kind, detail = "") => { flags.push(kind + (detail && `(${detail})`)); count[kind] = (count[kind] || 0) + 1; };
  if ((built - new Date(F.end[i])) / 864e5 > 470) flag("stale", F.end[i]);
  if (F.end.length < 8) flag("short", F.end.length);
  for (let j = 1; j <= i; j++) if ((new Date(F.end[j]) - new Date(F.end[j - 1])) / 864e5 > 400) flag("gap", F.end[j - 1]);
  const need = c.kind === "financial" ? ["ni", "equity", "sh"] : ["rev", "ni", "da", "capex", "opinc", "equity", "sh"];
  for (const k of need) {
    if (at(k) === null) flag("no-" + k);
    else { const holes = F.end.filter((_, j) => at(k, j) === null).length; if (holes > 2) flag("holes-" + k, holes); }
  }
  if (!c.shares) flag("no-shares"); if (!c.price) flag("no-price");
  if (at("rev") > 0 && c.kind !== "financial" && at("ni") > at("rev")) flag("ni>rev");
  if (at("rev") > 0 && c.kind !== "financial" && r.y[i].gm > 1) flag("gm>100%");
  for (let j = Math.max(1, i - 9); j <= i; j++) {
    const a = at("rev", j - 1), b = at("rev", j), s = at("sh", j) / at("sh", j - 1);
    if (a > 0 && b > 0 && (b / a > 2.2 || b / a < 0.45) && c.kind !== "financial") flag("rev-jump", `${F.end[j].slice(0, 4)}:${(b / a).toFixed(2)}`);
    if (at("sh", j) && at("sh", j - 1) && (s > 1.8 || s < 0.6)) flag("share-jump", `${F.end[j].slice(0, 4)}:${s.toFixed(2)}`);
  }
  if (c.shares && at("sh") && (c.shares / at("sh") > 1.5 || c.shares / at("sh") < 0.67)) flag("shares-vs-year", `${c.shares}/${at("sh")}`);
  if (r.usesOE && r.debtYears === null && r.base !== null) flag("debt-unclear");
  if (r.pe && (r.pe < 5 || r.pe > 300)) flag("odd-pe", r.pe.toFixed(1));
  if (r.oeYield > 0.12) flag("high-yield", p(r.oeYield));
  if (flags.length) lines.push(`${c.t.padEnd(6)} ${flags.join(" ")}`);
  if (process.argv.includes("--all")) lines.push(`#${c.t}|${c.kind[0]}|${F.end[0].slice(0, 4)}-${F.end[i]}|px ${c.price}|cap ${n0(r.mcap)}|rev ${n0(at("rev"))}|ni ${n0(at("ni"))}|da ${n0(at("da"))}|imp ${n0(at("imp"))}|capex ${n0(at("capex"))}|op ${n0(at("opinc"))}|oe ${n0(r.oe[i])}|debt ${n0(at("debt"))}|eq ${n0(at("equity"))}|y ${p(r.oeYield)}|roe ${p(r.roe)}|roic ${p(r.roic)}|g ${p(r.growth)}|d2v ${p(r.discountToValue)}|${r.passed}/${r.judged}`);
}
console.log(`Data check: ${data.companies.length} companies, Treasury ${data.treasury}`);
console.log(Object.entries(count).sort((a, b) => b[1] - a[1]).map(([k, v]) => `${k} ${v}`).join(", "));
console.log(lines.join("\n"));
