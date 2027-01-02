// A photo of a page is made easy to read: shadows are evened out, a leaning page is set straight, and the printed lines of tables and forms, which hide the words between them, are painted over.
const down = (m, w, h) => {                             // how long the longest path through each dark dot is, going down a row at a time and at most one dot aside: a line that leans a little still counts
  const a = new Uint16Array(w * h), b = new Uint16Array(w * h);
  for (let y = 0, i = 0; y < h; y++) for (let x = 0; x < w; x++, i++) if (m[i]) { let p = 0; if (y) { const u = i - w; p = a[u]; if (x && a[u - 1] > p) p = a[u - 1]; if (x < w - 1 && a[u + 1] > p) p = a[u + 1]; } a[i] = p + 1; }
  for (let y = h - 1, i = w * h - 1; y >= 0; y--) for (let x = w - 1; x >= 0; x--, i--) if (m[i]) { let p = 0; if (y < h - 1) { const u = i + w; p = b[u]; if (x && b[u - 1] > p) p = b[u - 1]; if (x < w - 1 && b[u + 1] > p) p = b[u + 1]; } b[i] = p + 1; }
  for (let i = 0; i < a.length; i++) if (a[i]) a[i] += b[i] - 1; return a;
};
const across = (m, w, h) => { const r = new Uint16Array(w * h); for (let y = 0; y < h; y++) for (let x = 0, i = y * w; x < w;) { if (!m[i + x]) { x++; continue; } let e = x; while (e < w && m[i + e]) e++; r.fill(e - x, i + x, i + e); x = e; } return r; };      // how thick it is there
const turned = (m, w, h, A = Uint8Array) => { const t = new A(w * h); for (let y = 0, i = 0; y < h; y++) for (let x = 0; x < w; x++, i++) t[x * h + y] = m[i]; return t; };
function spread(s, w, h, r) {                           // the sum over a square around each dot
  const t = new Float32Array(w * h), o = new Float32Array(w * h);
  for (let y = 0; y < h; y++) { let n = 0; const i = y * w; for (let x = -r; x < w; x++) { if (x + r < w) n += s[i + x + r]; if (x - r - 1 >= 0) n -= s[i + x - r - 1]; if (x >= 0) t[i + x] = n; } }
  for (let x = 0; x < w; x++) { let n = 0; for (let y = -r; y < h; y++) { if (y + r < h) n += t[(y + r) * w + x]; if (y - r - 1 >= 0) n -= t[(y - r - 1) * w + x]; if (y >= 0) o[y * w + x] = n; } } return o;
}
function paperOf(g, W, H) {                             // how bright the bare paper is around each place, from a copy a quarter the size -> [that map, its width]
  const w = Math.ceil(W / 4), h = Math.ceil(H / 4), r = Math.max(5, Math.round(Math.min(w, h) / 24)), few = new Float32Array(w * h), one = new Float32Array(w * h).fill(1); for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) few[y * w + x] = g[Math.min(H - 1, y * 4 + 1) * W + Math.min(W - 1, x * 4 + 1)];
  const many = spread(one, w, h, r), mean = spread(few, w, h, r), light = new Float32Array(w * h), lit = new Float32Array(w * h); for (let i = 0; i < light.length; i++) { mean[i] /= many[i]; if (few[i] >= mean[i] * 0.97) { light[i] = few[i]; lit[i] = 1; } }
  const a = spread(light, w, h, r), b = spread(lit, w, h, r), paper = new Uint8Array(w * h); for (let i = 0; i < paper.length; i++) paper[i] = b[i] ? a[i] / b[i] : mean[i]; return [paper, w];
}
function greyOf(d, W, H) {                               // -> [the picture in grey, was it turned around?]: light words on a dark ground are turned around, a dark photo of dark words is not
  const N = W * H, g = new Uint8Array(N); let sum = 0; for (let i = 0, j = 0; i < N; i++, j += 4) sum += g[i] = d[j] * 77 + d[j + 1] * 151 + d[j + 2] * 28 >> 8; if (sum / N > 128) return [g, false];
  const k = Math.max(1, Math.round(Math.sqrt(N / 3e5))), w = Math.floor(W / k), h = Math.floor(H / k), s = new Float32Array(w * h); for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) s[y * w + x] = g[y * k * W + x * k];
  const t = Math.min(w, h, Math.max(8, Math.round(Math.min(w, h) / 16))); let bright = 0, dim = 0;      // small tiles with something written on them: writing always covers less of a tile than the ground does, so the ground is what the middle value is nearer to
  for (let y = 0; y + t <= h; y += t) for (let x = 0; x + t <= w; x += t) { let lo = 255, hi = 0, n = 0; for (let j = y; j < y + t; j++) for (let i = x; i < x + t; i++) { const v = s[j * w + i]; n += v; if (v < lo) lo = v; if (v > hi) hi = v; } const m = n / (t * t), c = hi - lo; if (c < 24 + m * 0.3) continue; const at = (m - lo) / c; if (at < 0.44) bright++; else if (at > 0.56) dim++; }
  const flip = bright > dim * 1.3; if (flip) for (let i = 0; i < N; i++) g[i] = 255 - g[i]; return [g, flip];
}
export function evened(canvas) {                        // no shadows: the paper comes out white all over
  const W = canvas.width, H = canvas.height, c = canvas.getContext("2d", { willReadFrequently: true }), img = c.getImageData(0, 0, W, H), d = img.data, [g] = greyOf(d, W, H), [paper, w] = paperOf(g, W, H);
  for (let y = 0, i = 0, j = 0; y < H; y++) { const k = (y >> 2) * w; for (let x = 0; x < W; x++, i++, j += 4) { const q = Math.min(255, g[i] * 252 / Math.max(30, paper[k + (x >> 2)])); d[j] = d[j + 1] = d[j + 2] = q; d[j + 3] = 255; } } c.putImageData(img, 0, 0);
}
export function leanOf(canvas) {                        // how many degrees the lines of words lean, from -6 to 6: at the right angle the rows of ink stand out the most
  const k = Math.min(1, 700 / Math.max(canvas.width, canvas.height)), W = Math.round(canvas.width * k), H = Math.round(canvas.height * k), s = document.createElement("canvas"); s.width = W; s.height = H; const c = s.getContext("2d", { willReadFrequently: true }); c.imageSmoothingQuality = "high"; c.drawImage(canvas, 0, 0, W, H); const [g] = greyOf(c.getImageData(0, 0, W, H).data, W, H); s.width = s.height = 0;
  let xs, ys, ws; for (const ink of [180, 210]) { xs = []; ys = []; ws = []; for (let y = 0, i = 0; y < H; y++) for (let x = 0; x < W; x++, i++) if (g[i] < ink) { xs.push(x - W / 2); ys.push(y); ws.push(255 - g[i]); } if (xs.length > 600) break; } if (xs.length < 200) return 0;
  const sharp = (deg) => { const t = Math.tan(deg * Math.PI / 180), rows = new Float64Array(H + W + 8), off = W / 2 + 2; for (let i = 0; i < xs.length; i++) { const y = ys[i] - xs[i] * t + off, a = Math.floor(y), f = y - a; rows[a] += ws[i] * (1 - f); rows[a + 1] += ws[i] * f; } let e = 0; for (let i = 1; i < rows.length; i++) e += (rows[i] - rows[i - 1]) ** 2; return e; };
  let best = 0, top = sharp(0) * 1.02; for (let a = -6; a <= 6; a += 0.5) { const e = sharp(a); if (e > top) { top = e; best = a; } } for (const step of [0.25, 0.1]) for (const a of [best - step, best + step]) { const e = sharp(a); if (e > top) { top = e; best = a; } } return best;
}
export function unruled(canvas) {                       // paints over the ruled lines in this canvas; -> were there any?
  const W = canvas.width, H = canvas.height, N = W * H; if (W < 60 || H < 30) return false;
  const c = canvas.getContext("2d", { willReadFrequently: true }), img = c.getImageData(0, 0, W, H), d = img.data, [g, flip] = greyOf(d, W, H), [paper, w] = paperOf(g, W, H);
  const ink = new Uint8Array(N); for (let y = 0, i = 0; y < H; y++) { const k = (y >> 2) * w; for (let x = 0; x < W; x++, i++) if (g[i] < paper[k + (x >> 2)] * 0.9 - 5) ink[i] = 1; }
  for (let y = 0, i = 0; y < H; y++, i += W) for (let x = 1; x < W - 2; x++) if (!ink[i + x] && ink[i + x - 1] && (ink[i + x + 1] || ink[i + x + 2])) ink[i + x] = 2;      // a hole of a dot or two is closed
  // pieces of ink that hang together: letters are small, the lines of a table are one big piece
  let n = 0, cap = 1 << 16, ra = new Int32Array(cap), rb = new Int32Array(cap), ry = new Int32Array(cap), up = new Int32Array(cap); const grow = () => { cap *= 2; [ra, rb, ry, up] = [ra, rb, ry, up].map((o) => { const q = new Int32Array(cap); q.set(o); return q; }); }, root = (i) => { while (up[i] !== i) i = up[i] = up[up[i]]; return i; };
  for (let y = 0, last = 0, first = 0; y < H; y++) { const i = y * W, start = n; let p = last; for (let x = 0; x < W;) { if (!ink[i + x]) { x++; continue; } let e = x; while (e < W && ink[i + e]) e++; if (n === cap) grow(); ra[n] = x; rb[n] = e - 1; ry[n] = y; up[n] = n; while (p < first && rb[p] < x - 1) p++; for (let q = p; q < first && ra[q] <= e; q++) { const s = root(q), t = root(n); if (s !== t) up[Math.max(s, t)] = Math.min(s, t); } n++; x = e; } last = start; first = n; }
  const L = new Int32Array(n).fill(W), R = new Int32Array(n), T = new Int32Array(n).fill(H), B = new Int32Array(n), tall = []; for (let i = 0; i < n; i++) { const k = root(i); if (ra[i] < L[k]) L[k] = ra[i]; if (rb[i] > R[k]) R[k] = rb[i]; if (ry[i] < T[k]) T[k] = ry[i]; if (ry[i] > B[k]) B[k] = ry[i]; }
  for (let i = 0; i < n; i++) if (up[i] === i) { const t = B[i] - T[i] + 1, s = R[i] - L[i] + 1; if (t >= 6 && s >= 2 && t < H * 0.2 && s < 6 * t) tall.push(t); } if (tall.length < 6) return false;
  tall.sort((p, q) => p - q); const letter = tall[Math.floor(tall.length * 0.7)], most = Math.max(4, Math.round(letter * 0.34)), big = new Uint8Array(N); let any = false;
  for (let i = 0; i < n; i++) { const k = root(i); if (R[k] - L[k] >= Math.max(8 * letter, W * 0.06) || B[k] - T[k] >= 5 * letter) { big.fill(1, ry[i] * W + ra[i], ry[i] * W + rb[i] + 1); any = true; } } if (!any) return false;
  const v = down(big, W, H), vt = across(big, W, H), bt = turned(big, W, H), ht = turned(down(bt, H, W), H, W, Uint16Array), tt = turned(across(bt, H, W), H, W, Uint16Array), far = 6 * letter, high = Math.round(2.6 * letter), gone = new Uint8Array(N); let count = 0;
  for (let i = 0; i < N; i++) if (big[i] && (ht[i] >= far && (tt[i] <= most || v[i] >= high) || v[i] >= high && vt[i] <= most)) { gone[i] = 1; count++; } if (!count) return false;
  for (let go = 1; go <= 2; go++) for (let y = 1; y < H - 1; y++) for (let x = 1, i = y * W + 1; x < W - 1; x++, i++) if (!gone[i] && ink[i] !== 1 && (gone[i - 1] === go || gone[i + 1] === go || gone[i - W] === go || gone[i + W] === go)) gone[i] = go + 1;      // the soft edge of the line goes too
  for (let i = 0, j = 0; i < N; i++, j += 4) { let q = gone[i] ? paper[(Math.floor(i / W) >> 2) * w + (i % W >> 2)] : g[i]; if (flip) q = 255 - q; d[j] = d[j + 1] = d[j + 2] = q; d[j + 3] = 255; }
  c.putImageData(img, 0, 0); return true;
}
export function under(src) {                             // what a see-through picture is laid on: white, or black where light writing stands on nothing
  const c = document.createElement("canvas"); c.width = c.height = 64; const g = c.getContext("2d", { willReadFrequently: true }); g.drawImage(src, 0, 0, 64, 64); const d = g.getImageData(0, 0, 64, 64).data; c.width = c.height = 0;
  let solid = 0, light = 0; for (let i = 0; i < d.length; i += 4) { solid += d[i + 3]; light += d[i + 3] * (d[i] * 0.299 + d[i + 1] * 0.587 + d[i + 2] * 0.114); }
  return solid && solid < 522240 && light > 160 * solid ? "#000" : "#fff";          // less than half of it is solid, and that is light
}
export function readable(src, W, H, most = 2600, turn = 0) {      // a copy of the page that is easy to read, and the way back: from a place on the copy to the same place in the picture
  const k = Math.min(1, most / Math.max(W, H)), w = Math.max(1, Math.round(W * k)), h = Math.max(1, Math.round(H * k)), ground = under(src), on = (x, y) => { const c = document.createElement("canvas"); c.width = x; c.height = y; const g = c.getContext("2d", { willReadFrequently: true }); g.fillStyle = ground; g.fillRect(0, 0, x, y); g.imageSmoothingQuality = "high"; return [c, g]; }, side = turn % 180 !== 0;
  let [c, g] = on(side ? h : w, side ? w : h); g.translate(c.width / 2, c.height / 2); g.rotate(turn * Math.PI / 180); g.drawImage(src, -w / 2, -h / 2, w, h); g.setTransform(1, 0, 0, 1, 0, 0); evened(c);
  const lean = leanOf(c); if (Math.abs(lean) >= 0.3) { const [q, p] = on(c.width, c.height); p.translate(c.width / 2, c.height / 2); p.rotate(-lean * Math.PI / 180); p.drawImage(c, -c.width / 2, -c.height / 2); c.width = c.height = 0; c = q; } const tilt = Math.abs(lean) >= 0.3 ? lean : 0, ruled = unruled(c), X = c.width / 2, Y = c.height / 2, r = (tilt - turn) * Math.PI / 180, cos = Math.cos(r), sin = Math.sin(r);
  return { canvas: c, lean: tilt, ruled, back: (x, y) => [((x - X) * cos - (y - Y) * sin + w / 2) / k, ((x - X) * sin + (y - Y) * cos + h / 2) / k], scale: 1 / k, turn, free: () => { c.width = c.height = 0; } };
}
export function flattened(src, W, H, most = 2600) {      // a screen with light words on some grounds and dark words on others -> dark words on white all over; null when the picture has no flat grounds
  const k = Math.min(1, most / Math.max(W, H)), w = Math.max(1, Math.round(W * k)), h = Math.max(1, Math.round(H * k)), N = w * h, canvas = document.createElement("canvas"); canvas.width = w; canvas.height = h; const free = () => { canvas.width = canvas.height = 0; };
  const c = canvas.getContext("2d", { willReadFrequently: true }); c.fillStyle = under(src); c.fillRect(0, 0, w, h); c.imageSmoothingQuality = "high"; c.drawImage(src, 0, 0, w, h); const img = c.getImageData(0, 0, w, h), d = img.data, up = new Int32Array(N), like = (i, j) => { i *= 4; j *= 4; return Math.abs(d[i] - d[j]) + Math.abs(d[i + 1] - d[j + 1]) + Math.abs(d[i + 2] - d[j + 2]) <= 9; };
  for (let i = 0; i < N; i++) up[i] = i; const root = (i) => { while (up[i] !== i) i = up[i] = up[up[i]]; return i; }, join = (i, j) => { const a = root(i), b = root(j); if (a < b) up[b] = a; else if (b < a) up[a] = b; };
  for (let y = 0, i = 0; y < h; y++) for (let x = 0; x < w; x++, i++) { if (x && like(i, i - 1)) join(i, i - 1); if (y && like(i, i - w)) join(i, i - w); }
  const size = new Int32Array(N); for (let i = 0; i < N; i++) size[up[i] = root(i)]++; const least = Math.max(400, N * 0.0012); let flat = 0; for (let i = 0; i < N; i++) if (size[up[i]] >= least) flat++; if (flat < 0.55 * N) { free(); return null; }
  const from = new Int32Array(N).fill(-1), line = new Int32Array(N); let a = 0, z = 0; for (let i = 0; i < N; i++) if (size[up[i]] >= least) { from[i] = i; line[z++] = i; }      // the big even patches are the grounds; what stands on one is measured against it
  while (a < z) { const i = line[a++], x = i % w; for (const j of [x ? i - 1 : -1, x < w - 1 ? i + 1 : -1, i - w, i + w]) if (j >= 0 && j < N && from[j] < 0) { from[j] = from[i]; line[z++] = j; } }
  const out = new Uint8ClampedArray(N); for (let i = 0; i < N; i++) { const g = from[i] * 4, p = i * 4; out[i] = 255 - Math.min(255, 1.35 * Math.max(Math.abs(d[p] - d[g]), Math.abs(d[p + 1] - d[g + 1]), Math.abs(d[p + 2] - d[g + 2]))); }
  for (let i = 0, p = 0; i < N; i++, p += 4) { d[p] = d[p + 1] = d[p + 2] = out[i]; d[p + 3] = 255; } c.putImageData(img, 0, 0); return { canvas, scale: 1 / k, free };
}
export function cutsOf(src, W, H) {                      // a long screenshot -> the pages it makes, [from, height]: each about as tall as a sheet of paper, cut where nothing is printed
  if (H < 2.4 * W) return [[0, H]];
  const w = 160, k = Math.min(w / W, 16000 / H), c = document.createElement("canvas"); c.width = Math.max(1, Math.round(W * k)); c.height = Math.max(1, Math.round(H * k)); const g = c.getContext("2d", { willReadFrequently: true }); g.fillStyle = under(src); g.fillRect(0, 0, c.width, c.height); g.drawImage(src, 0, 0, c.width, c.height);
  const d = g.getImageData(0, 0, c.width, c.height).data, busy = new Float32Array(c.height); for (let y = 0, i = 0; y < c.height; y++) { let n = 0; for (let x = 0; x < c.width; x++, i += 4) if (x) n += Math.abs(d[i] - d[i - 4]) + Math.abs(d[i + 1] - d[i - 3]) + Math.abs(d[i + 2] - d[i - 2]); busy[y] = n / c.width; } c.width = c.height = 0;
  const tall = 1.36 * W, out = []; let y = 0;
  while (H - y > 1.2 * tall) {
    const a = Math.floor((y + 0.72 * tall) * k), b = Math.min(busy.length - 1, Math.floor((y + tall) * k)); let low = Infinity; for (let r = a; r <= b; r++) low = Math.min(low, busy[r]);
    let best = [0, b], from = -1; for (let r = a; r <= b + 1; r++) { const calm = r <= b && busy[r] <= low + 1; if (calm && from < 0) from = r; if (!calm && from >= 0) { if (r - from >= best[0]) best = [r - from, (from + r - 1) / 2]; from = -1; } }
    const cut = Math.min(H, Math.max(y + 1, Math.round((best[1] + 0.5) / k))); out.push([y, cut - y]); y = cut;
  }
  out.push([y, H - y]); return out;
}
export function upright(src, W, H, turn, lean) {         // the picture itself, in its own colors, turned and straightened the way the readable copy was
  const side = turn % 180 !== 0, c = document.createElement("canvas"); c.width = side ? H : W; c.height = side ? W : H; const g = c.getContext("2d"); g.fillStyle = under(src); g.fillRect(0, 0, c.width, c.height); g.imageSmoothingQuality = "high"; g.translate(c.width / 2, c.height / 2); g.rotate((turn - lean) * Math.PI / 180); g.drawImage(src, -W / 2, -H / 2, W, H); return c;
}
