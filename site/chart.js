// Small SVG charts drawn at their real width: lines or stacked bars, one axis, hover or tap for values.
const ok = Number.isFinite;
const NS = "http://www.w3.org/2000/svg";
const add = (p, tag, a, text) => { const e = document.createElementNS(NS, tag); for (const k in a) e.setAttribute(k, a[k]); if (text !== undefined) e.textContent = text; p.append(e); return e; };

function ticks(lo, hi) {
  const raw = (hi - lo) / 3 || 1, mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw);
  const out = [];
  for (let v = Math.ceil(lo / step) * step; v < hi + step * 0.999; v += step) out.push(+v.toPrecision(12));
  return out;
}

export function chart(parent, { title, sub, type, fmt, series, labels, full }) {
  const fig = document.createElement("figure");
  fig.innerHTML = `<figcaption>${title}<small>${sub}</small></figcaption>
    <div class="leg ${type === "stack" ? "bars" : ""}">${series.length > 1 ? series.map(([n], i) => `<span><i style="background:var(--s${i + 1})"></i>${n}</span>`).join("") : ""}</div>
    <div class="plot"><svg role="img" aria-label="${title}, ${labels[0]} to ${labels.at(-1)}"></svg><div class="tip" hidden></div></div>`;
  parent.append(fig);
  const svg = fig.querySelector("svg"), tip = fig.querySelector(".tip"), plot = fig.querySelector(".plot");
  const n = labels.length, H = 200, T = 10, B = 24;
  let x, W, mark;

  function draw() {
    W = plot.clientWidth; if (!W) return;
    svg.replaceChildren(); svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    let lo = 0, hi = 0;
    if (type === "stack") for (let i = 0; i < n; i++) {
      hi = Math.max(hi, series.reduce((s, [, v]) => s + Math.max(0, v[i] || 0), 0));
      lo = Math.min(lo, series.reduce((s, [, v]) => s + Math.min(0, v[i] || 0), 0));
    } else for (const [, v] of series) for (const q of v) if (ok(q)) { hi = Math.max(hi, q); lo = Math.min(lo, q); }
    // Extreme percentages (tiny equity) would flatten every other year: clip the axis, the tooltip keeps the value.
    const all = series.flatMap(([, v]) => v.filter(ok)).map(Math.abs).sort((a, b) => a - b);
    const p80 = all[Math.floor(all.length * 0.8)];
    if (type === "line" && hi > p80 * 6) hi = p80 * 2;
    if (type === "line" && -lo > p80 * 6) lo = -p80;
    const tk = ticks(lo, hi); lo *= 1.06; hi = tk.at(-1);
    const texts = tk.map((v) => (v === 0 ? "0" : fmt(v).replace(/\.0+(?=\D|$)/, "")));
    const L = Math.max(...texts.map((s) => s.length)) * 8.2 + 10;
    const y = (v) => T + (hi - Math.min(hi, Math.max(lo, v))) / (hi - lo) * (H - T - B);
    const slot = (W - L - 12) / n; x = (i) => L + slot * (i + 0.5);
    tk.forEach((v, i) => {
      add(svg, "line", { x1: L, x2: W, y1: y(v), y2: y(v), stroke: v === 0 ? "var(--soft)" : "var(--line)" });
      add(svg, "text", { x: L - 8, y: y(v) + 4, "text-anchor": "end" }, texts[i]);
    });
    const every = Math.ceil(44 / slot);
    for (let i = n - 1; i >= 0; i -= every) add(svg, "text", { x: x(i), y: H - 6, "text-anchor": "middle" }, labels[i]);
    mark = add(svg, "line", { y1: T, y2: H - B, stroke: "var(--soft)", visibility: "hidden" });
    if (type === "stack") {
      const w = Math.min(26, slot * 0.68);
      for (let i = 0; i < n; i++) {
        let up = 0, down = 0;
        series.forEach(([, v], s) => {
          if (!ok(v[i]) || !v[i]) return;
          const from = v[i] > 0 ? up : down, to = from + v[i];
          if (v[i] > 0) up = to; else down = to;
          const top = Math.min(y(from), y(to)), h = Math.abs(y(from) - y(to));
          add(svg, "rect", { x: x(i) - w / 2, y: top, width: w, height: Math.max(0.5, h - (from && h > 3 ? 1.5 : 0)), fill: `var(--s${s + 1})`, rx: 1.5 });
        });
      }
    } else series.forEach(([, v], s) => {
      let d = "", pen = false;
      v.forEach((q, i) => { if (!ok(q)) { pen = false; return; } d += `${pen ? "L" : "M"}${x(i).toFixed(1)} ${y(q).toFixed(1)}`; pen = true; });
      add(svg, "path", { d, fill: "none", stroke: `var(--s${s + 1})`, "stroke-width": 2, "stroke-linejoin": "round" });
      const last = v.findLastIndex(ok);
      add(svg, "circle", { cx: x(last), cy: y(v[last]), r: 4, fill: `var(--s${s + 1})`, stroke: "var(--bg)", "stroke-width": 2 });
    });
  }
  const show = (e) => {
    const px = e.clientX - plot.getBoundingClientRect().left;
    const i = Math.max(0, Math.min(n - 1, Math.round((px - x(0)) / (x(1) - x(0)))));
    tip.replaceChildren(...[full[i], ...series.map(([name, v]) => `${name}: ${fmt(v[i])}`)].map((t) => { const q = document.createElement("div"); q.textContent = t; return q; }));
    tip.hidden = false;
    const w = tip.offsetWidth; tip.style.left = `${Math.max(0, Math.min(W - w, x(i) + (x(i) > W / 2 ? -w - 10 : 10)))}px`;
    mark.setAttribute("x1", x(i)); mark.setAttribute("x2", x(i)); mark.setAttribute("visibility", "visible");
  };
  plot.onpointermove = show; plot.onpointerdown = show;
  plot.onpointerleave = () => { tip.hidden = true; mark.setAttribute("visibility", "hidden"); };
  const watch = new ResizeObserver(draw); watch.observe(plot);
}
