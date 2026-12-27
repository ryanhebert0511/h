// Small charts drawn as SVG: two people as two colours, one colour for plain amounts, and a table behind every one.
import { h } from "./core.js?v=f948b7fcce08";
const NS = "http://www.w3.org/2000/svg", svg = (t, a = {}, ...k) => { const n = document.createElementNS(NS, t); for (const [x, v] of Object.entries(a)) n.setAttribute(x, v); n.append(...k); return n; };
const nice = (m) => { if (m <= 4) return Math.max(1, m); const p = 10 ** Math.floor(Math.log10(m)); return [1, 2, 4, 5, 10].map((x) => x * p).find((x) => x >= m); };
const COLOR = ["var(--you)", "var(--them)"], num = (n) => n.toLocaleString("en-US");
export const tiles = (xs) => h("div", { class: "tiles" }, xs.map(([b, t, href]) => h(href ? "a" : "div", { class: "tile", href }, h("b", {}, b), h("span", {}, t))));
const table = (heads, rows) => h("details", {}, h("summary", { class: "soft", style: "cursor:pointer;padding-top:0.5rem" }, "Show as a table"), h("div", { class: "scroll" }, h("table", {}, h("thead", {}, h("tr", {}, heads.map((x) => h("th", { scope: "col" }, x)))), h("tbody", {}, rows.map((r) => h("tr", {}, r.map((x) => h("td", {}, x))))))));
const cap = (x, y, w, t, r) => t <= 0 ? "" : `M${x} ${y + t}V${y + Math.min(r, t)}Q${x} ${y} ${x + Math.min(r, w / 2)} ${y}H${x + w - Math.min(r, w / 2)}Q${x + w} ${y} ${x + w} ${y + Math.min(r, t)}V${y + t}Z`;
export function columns(title, data, sides) {
  const W = 340, H = 150, L = 26, B = 20, T = 8, top = nice(Math.max(1, ...data.map((d) => d.values[0] + d.values[1]))), slot = (W - L) / data.length, w = Math.min(24, Math.max(2, slot - Math.max(2, slot * 0.28))), y = (v) => T + (H - T - B) * (1 - v / top);
  const tip = h("p", { class: "tip soft", role: "status" }, "Tap a column for its numbers."), g = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": `${title}. The numbers are in the table below.` });
  for (const v of top > 1 ? [0, top / 2, top] : [0, top]) if (Number.isInteger(v)) g.append(svg("line", { class: "grid", x1: L, x2: W, y1: y(v), y2: y(v) }), svg("text", { x: L - 6, y: y(v) + 4, "text-anchor": "end" }, num(v)));
  const every = data.some((d) => d.tick !== undefined) ? 0 : Math.ceil(data.length / 5);
  data.forEach((d, i) => {
    const x = L + i * slot + (slot - w) / 2, [a, b] = d.values, both = a && b ? 2 : 0, base = y(0), ha = base - y(a), hb = base - y(b), q = svg("g", {});
    if (a) q.append(svg("path", { d: b ? `M${x} ${base}V${base - ha}H${x + w}V${base}Z` : cap(x, base - ha, w, ha, 4), fill: COLOR[0] }));
    if (b) q.append(svg("path", { d: cap(x, base - ha - both - Math.max(1, hb - both), w, Math.max(1, hb - both), 4), fill: COLOR[1] }));
    const hit = svg("rect", { x: L + i * slot, y: T, width: slot, height: H - T - B, fill: "transparent" }), show = () => { tip.replaceChildren(h("b", {}, d.long || d.label), ` ${sides[0]} ${num(a)}, ${sides[1].toLowerCase()} ${num(b)}`); g.querySelectorAll("g").forEach((n) => { n.style.opacity = n === q ? 1 : 0.45; }); };
    hit.addEventListener("pointerenter", show); hit.addEventListener("pointerdown", show); q.append(hit); g.append(q);
    const t = every ? (data.length < 6 || i % every === Math.floor(every / 2) ? d.label : "") : d.tick; if (t) g.append(svg("text", { x: x + w / 2, y: H - 5, "text-anchor": "middle" }, String(t)));
  });
  g.addEventListener("pointerleave", () => { g.querySelectorAll("g").forEach((n) => { n.style.opacity = 1; }); });
  return h("figure", { class: "plot" }, h("figcaption", {}, h("h2", {}, title)), h("div", { class: "legend" }, sides.map((s, i) => h("span", {}, h("i", { style: `background:${COLOR[i]}` }), s))), g, tip, table(["When", ...sides], data.filter((d) => d.values[0] + d.values[1]).map((d) => [d.long || d.label, num(d.values[0]), num(d.values[1])])));
}
export function heat(title, rows) {                    // seven days by twenty-four hours, one colour from faint to full
  const W = 340, L = 30, w = (W - L) / 24, H = 20, max = Math.max(1, ...rows.flat()), days = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"], hour = (i) => `${i % 12 || 12} ${i < 12 ? "AM" : "PM"}`, tip = h("p", { class: "tip soft", role: "status" }, "Tap a square for its number."), g = svg("svg", { viewBox: `0 0 ${W} ${7 * H + 18}`, role: "img", "aria-label": `${title}. The numbers are in the table below.` });
  rows.forEach((r, y) => { g.append(svg("text", { x: L - 6, y: y * H + 14, "text-anchor": "end" }, days[y])); r.forEach((v, x) => { const q = svg("rect", { x: (L + x * w + 1).toFixed(1), y: y * H + 1, width: (w - 2).toFixed(1), height: H - 2, rx: 2, class: v ? "" : "none" }); if (v) { q.setAttribute("fill", COLOR[0]); q.setAttribute("fill-opacity", (0.18 + 0.82 * v / max).toFixed(2)); } const show = () => tip.replaceChildren(h("b", {}, `${days[y]} at ${hour(x)}`), ` ${num(v)} ${v === 1 ? "message" : "messages"}`); q.addEventListener("pointerenter", show); q.addEventListener("pointerdown", show); g.append(q); }); });
  for (const x of [0, 6, 12, 18]) g.append(svg("text", { x: L + x * w, y: 7 * H + 14 }, hour(x)));
  return h("figure", { class: "plot" }, h("figcaption", {}, h("h2", {}, title)), g, tip, table(["Day and hour", "Messages"], rows.flatMap((r, y) => r.map((v, x) => [`${days[y]}, ${hour(x)}`, num(v), v])).filter((r) => r[2]).sort((a, b) => b[2] - a[2]).slice(0, 30).map((r) => r.slice(0, 2))));
}
export const grid = (heads, rows) => h("div", { class: "box scroll", tabindex: "0", role: "region", "aria-label": "Table" }, h("table", { class: "table people" }, h("thead", {}, h("tr", {}, heads.map((x) => h("th", { scope: "col" }, x)))), h("tbody", {}, rows.map((r) => h("tr", {}, r.map((x) => h("td", {}, x)))))));
export function bars(title, rows, unit) {
  const W = 340, RH = 30, max = Math.max(1, ...rows.map((r) => r[1])), H = rows.length * RH, g = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": `${title}: ${rows.map((r) => `${r[0]} ${r[1]}`).join(", ")} ${unit}` });
  rows.forEach(([label, v], i) => { const L = 108, y = i * RH + 7, w = (W - L - 36) * v / max; const short = String(label).length > 17 ? String(label).slice(0, 16) + "…" : String(label); g.append(svg("text", { x: L - 8, y: y + 12, "text-anchor": "end" }, short, svg("title", {}, String(label)))); if (v) g.append(svg("path", { d: `M${L} ${y}H${L + Math.max(1, w - 4)}Q${L + w} ${y} ${L + w} ${y + 4}V${y + 12}Q${L + w} ${y + 16} ${L + Math.max(1, w - 4)} ${y + 16}H${L}Z`, fill: COLOR[0] })); g.append(svg("text", { class: "val", x: L + w + 6, y: y + 12 }, num(v))); });
  return h("figure", { class: "plot" }, h("figcaption", {}, h("h2", {}, title)), g);
}
