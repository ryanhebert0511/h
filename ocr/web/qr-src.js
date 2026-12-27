import jsQR from "jsqr"; import qrcode from "qrcode-generator";
qrcode.stringToBytes = (s) => [...new TextEncoder().encode(s)];
export const find = (data, w, h) => { const r = jsQR(data, w, h, { inversionAttempts: "attemptBoth" }); return r && r.data ? { text: r.data, corners: r.location } : null; };
export function draw(text) { const q = qrcode(0, "M"); q.addData(text, "Byte"); q.make(); const n = q.getModuleCount(); return Array.from({ length: n }, (_, y) => Array.from({ length: n }, (_, x) => q.isDark(y, x))); }
