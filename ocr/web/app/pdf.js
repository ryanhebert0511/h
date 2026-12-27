// Writes PDF files on the phone: pages of text, or photos of pages with their words laid invisibly on top, so the file can be searched and copied from.
const enc = new TextEncoder();
const W = {}; [[" !,./:;I[\\]ft", 278], ["\"", 355], ["#$0123456789?L_abdeghnopqu", 556], ["%", 889], ["&ABEKPSVXY", 667], ["'", 191], ["()-`r", 333], ["*", 389], ["+<=>~", 584], ["@", 1015], ["CDHNRUw", 722], ["FTZ", 611], ["GOQ", 778], ["Jcksvxyz", 500], ["Mm", 833], ["W", 944], ["^", 469], ["ijl", 222], ["{}", 334], ["|", 260]].forEach(([s, w]) => { for (const c of s) W[c] = w; });
const CP = "\u20AC\u0000\u201A\u0192\u201E\u2026\u2020\u2021\u02C6\u2030\u0160\u2039\u0152\u0000\u017D\u0000\u0000\u2018\u2019\u201C\u201D\u2022\u2013\u2014\u02DC\u2122\u0161\u203A\u0153\u0000\u017E\u0178";
const code = (c) => { const n = c.codePointAt(0); if (n >= 32 && n < 127 || n >= 160 && n < 256) return n; const i = n ? CP.indexOf(c) : -1; return i >= 0 ? 128 + i : 0; };
// Words as a PDF's plain fonts can show them. Emoji become (emoji), letters from other alphabets become a question mark and are counted.
export function plain(text, lost = { n: 0 }) {
  let out = "";
  for (const c of String(text).replace(/(?:\p{Extended_Pictographic}|\p{Regional_Indicator})(?:[\u200D\uFE0F\u20E3\u{1F3FB}-\u{1F3FF}]|\p{Extended_Pictographic}|\p{Regional_Indicator})*/gu, (m) => /^[\u00A9\u00AE\u2122]$/.test(m) ? m : "(emoji)").replace(/\t/g, "    ").replace(/[\u200B-\u200F\uFE0F\u2060]/g, "").replace(/[\u2028\u2029\r]/g, "\n")) {
    if (c === "\n" || code(c)) { out += c; continue; }
    const d = c.normalize("NFKD").replace(/\p{M}/gu, ""); if (d && [...d].every(code)) out += d; else { out += "?"; lost.n++; }
  }
  return out;
}
const bytes = (s) => { let o = ""; for (const c of s) { const n = code(c) || 63; o += n === 40 || n === 41 || n === 92 ? "\\" + String.fromCharCode(n) : n < 127 ? String.fromCharCode(n) : "\\" + n.toString(8).padStart(3, "0"); } return o; };
export const wide = (s, size, bold) => { let w = 0; for (const c of s) w += W[c] ?? 556; return w * size / 1000 * (bold ? 1.07 : 1); };
export function wrap(text, size, room, bold) {
  const out = [];
  for (const para of text.split("\n")) {
    let line = "";
    for (let word of para.split(" ")) {
      while (wide(word, size, bold) > room) { let k = word.length; while (k > 1 && wide(word.slice(0, k), size, bold) > room) k--; if (line) { out.push(line); line = ""; } out.push(word.slice(0, k)); word = word.slice(k); }
      const next = line ? line + " " + word : word;
      if (wide(next, size, bold) > room) { out.push(line); line = word; } else line = next;
    }
    out.push(line);
  }
  return out;
}
export class Pdf {
  constructor(title) { this.title = title; this.parts = []; this.at = 0; this.where = []; this.pages = []; this.put("%PDF-1.5\n%\u00e2\u00e3\u00cf\u00d3\n"); this.next = 5; this.foot = null; }
  put(x) { const b = typeof x === "string" ? enc.encode(x) : x; this.parts.push(b); this.at += b.length; }
  thing(id, head, data) { this.where[id] = this.at; if (data) { this.put(`${id} 0 obj\n${head.replace(/>>$/, `/Length ${data.length}>>`)}\nstream\n`); this.put(data); this.put("\nendstream\nendobj\n"); } else this.put(`${id} 0 obj\n${head}\nendobj\n`); }
  page(w, h, draw, image) { this.pages.push({ w, h, draw, image }); return this.pages.at(-1); }
  image(jpeg, w, h, grey) { const id = this.next++; this.thing(id, `<</Type/XObject/Subtype/Image/Width ${w}/Height ${h}/ColorSpace/Device${grey ? "Gray" : "RGB"}/BitsPerComponent 8/Filter/DCTDecode>>`, jpeg); return id; }
  done() {
    const kids = [];
    this.pages.forEach((p, i) => { const body = this.next++, id = this.next++; let d = p.draw.join("\n"); if (this.foot) { const t = this.foot(i + 1, this.pages.length); d += `\nBT /F1 8.5 Tf 0.35 g 1 0 0 1 ${((p.w - wide(t, 8.5)) / 2).toFixed(1)} 28 Tm (${bytes(t)}) Tj ET`; } this.thing(body, "<<>>", enc.encode(d)); kids.push(id); this.thing(id, `<</Type/Page/Parent 2 0 R/MediaBox[0 0 ${p.w} ${p.h}]/Contents ${body} 0 R/Resources<</Font<</F1 3 0 R/F2 4 0 R>>${p.image ? `/XObject<</Im ${p.image} 0 R>>` : ""}>>>>`); });
    this.thing(1, "<</Type/Catalog/Pages 2 0 R/Lang(en-US)/ViewerPreferences<</DisplayDocTitle true>>>>"); this.thing(2, `<</Type/Pages/Count ${kids.length}/Kids[${kids.map((k) => k + " 0 R").join(" ")}]>>`);
    this.thing(3, "<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>"); this.thing(4, "<</Type/Font/Subtype/Type1/BaseFont/Helvetica-Bold/Encoding/WinAnsiEncoding>>");
    const info = this.next++, n = info + 1, t = new Date(), z = (x) => String(x).padStart(2, "0"); this.thing(info, `<</Title(${bytes(plain(this.title))})/Producer(OCR Plus)/CreationDate(D:${t.getUTCFullYear()}${z(t.getUTCMonth() + 1)}${z(t.getUTCDate())}${z(t.getUTCHours())}${z(t.getUTCMinutes())}${z(t.getUTCSeconds())}Z)>>`);
    const x = this.at; this.put(`xref\n0 ${n}\n0000000000 65535 f \n${Array.from({ length: n - 1 }, (_, i) => String(this.where[i + 1]).padStart(10, "0") + " 00000 n \n").join("")}trailer\n<</Size ${n}/Root 1 0 R/Info ${info} 0 R>>\nstartxref\n${x}\n%%EOF\n`);
    return new Blob(this.parts, { type: "application/pdf" });
  }
}
// Pages of running text: say(text, {size, bold, gap, left, grey}), rule(), and it starts a new page by itself.
export class Sheet {
  constructor(title) { this.pdf = new Pdf(title); this.lost = { n: 0 }; this.w = 612; this.h = 792; this.m = 54; this.new(); }
  new() { this.now = this.pdf.page(this.w, this.h, []); this.y = this.h - this.m; }
  need(n) { if (this.y - n < this.m) this.new(); }
  say(text, { size = 10.5, bold = false, gap = 0, left = 0, grey = 0, keep = 1, side = "" } = {}) {
    const lead = size * 1.36, room = this.w - 2 * this.m - left, ls = wrap(plain(text, this.lost), size, room, bold); this.y -= gap; this.need(lead * Math.min(ls.length, keep));
    ls.forEach((l, i) => { this.need(lead); this.y -= lead; const t = (x, s, f = bold ? "F2" : "F1", g = grey) => this.now.draw.push(`BT /${f} ${size} Tf ${g} g 1 0 0 1 ${x.toFixed(1)} ${(this.y + size * 0.3).toFixed(1)} Tm (${bytes(s)}) Tj ET`); if (!i && side) t(this.m, plain(side, this.lost), "F1", 0.4); t(this.m + left, l); });
    return this;
  }
  rule(gap = 6) { this.y -= gap; this.need(2); this.now.draw.push(`0.75 G 0.7 w ${this.m} ${this.y.toFixed(1)} m ${this.w - this.m} ${this.y.toFixed(1)} l S`); this.y -= gap / 2; return this; }
  done(foot) { this.pdf.foot = foot; return this.pdf.done(); }
}
// one photographed page: the picture, and every word it holds in see-through letters exactly where it stands
export function scanPage(pdf, jpeg, w, h, lines, grey) {
  const k = 612 / w, H = +(h * k).toFixed(2), im = pdf.image(jpeg, w, h, grey), d = [`q 612 0 0 ${H} 0 0 cm /Im Do Q`, "BT 3 Tr"];
  for (const l of lines) {
    const tall = l.map((q) => q.h).sort((a, b) => a - b)[l.length >> 1], low = Math.max(...l.map((q) => q.y + q.h));
    l.forEach((q, i) => { const s = plain(q.text) + (i < l.length - 1 ? " " : ""), size = Math.max(4, tall * k * 0.95), room = (i < l.length - 1 ? Math.max(q.w, l[i + 1].x - q.x) : q.w) * k, n = wide(s, size); if (!n || !s.trim()) return; d.push(`/F1 ${size.toFixed(2)} Tf ${Math.min(400, Math.max(20, 100 * room / n)).toFixed(1)} Tz 1 0 0 1 ${(q.x * k).toFixed(2)} ${(H - low * k + size * 0.18).toFixed(2)} Tm (${bytes(s)}) Tj`); });
  }
  d.push("ET"); pdf.page(612, H, d, im);
}
