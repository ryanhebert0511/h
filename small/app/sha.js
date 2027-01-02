// The fingerprint of a file (SHA-256), worked out a piece at a time, so a big video never has to fit in memory.
const K = new Int32Array(64), H = new Int32Array(8);
for (let n = 2, k = 0; k < 64; n++) { let d = 2; while (d * d <= n && n % d) d++; if (d * d <= n) continue; const part = (x) => ((x - Math.floor(x)) * 4294967296) | 0; if (k < 8) H[k] = part(Math.sqrt(n)); K[k++] = part(Math.cbrt(n)); }
const w = new Int32Array(64);
function blocks(h, b, end) {
  for (let p = 0; p < end; p += 64) {
    for (let i = 0, j = p; i < 16; i++, j += 4) w[i] = b[j] << 24 | b[j + 1] << 16 | b[j + 2] << 8 | b[j + 3];
    for (let i = 16; i < 64; i++) { const x = w[i - 15], y = w[i - 2]; w[i] = (w[i - 16] + w[i - 7] + ((x >>> 7 | x << 25) ^ (x >>> 18 | x << 14) ^ x >>> 3) + ((y >>> 17 | y << 15) ^ (y >>> 19 | y << 13) ^ y >>> 10)) | 0; }
    let a = h[0], c = h[1], d = h[2], e = h[3], f = h[4], g = h[5], i7 = h[6], z = h[7];
    for (let i = 0; i < 64; i++) {
      const s = (z + ((f >>> 6 | f << 26) ^ (f >>> 11 | f << 21) ^ (f >>> 25 | f << 7)) + (f & g ^ ~f & i7) + K[i] + w[i]) | 0, t = (((a >>> 2 | a << 30) ^ (a >>> 13 | a << 19) ^ (a >>> 22 | a << 10)) + (a & c ^ a & d ^ c & d)) | 0;
      z = i7; i7 = g; g = f; f = (e + s) | 0; e = d; d = c; c = a; a = (s + t) | 0;
    }
    h[0] += a; h[1] += c; h[2] += d; h[3] += e; h[4] += f; h[5] += g; h[6] += i7; h[7] += z;
  }
}
const hex = (b) => [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
export async function sha256(file, big = 8e6, step = 1 << 22) {
  if (file.size <= big) return hex(new Uint8Array(await crypto.subtle.digest("SHA-256", await file.arrayBuffer())));
  const h = Int32Array.from(H), n = file.size;
  for (let at = 0; ; at += step) {
    const b = new Uint8Array(await file.slice(at, at + step).arrayBuffer());
    if (at + step < n) { if (b.length !== step) throw new Error("the file changed while it was read"); blocks(h, b, step); continue; }
    const last = new Uint8Array((b.length + 72) >> 6 << 6); last.set(b); last[b.length] = 128; new DataView(last.buffer).setBigUint64(last.length - 8, BigInt(n) * 8n); blocks(h, last, last.length);
    return hex(new Uint8Array(new Int32Array(h).buffer).map((_, i, x) => x[i - i % 4 + 3 - i % 4]));
  }
}
