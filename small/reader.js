// The page's worker: Python (Pyodide) with ocr_plus.py. It loads files from this site only and sends nothing out.
import { loadPyodide } from "./lib/pyodide.mjs";

let py, web;
// When a part of it can't be fetched, or its engine finds no room in memory, Pyodide only writes a note to the console and then never answers. Here that becomes an answer.
let lost; const failed = new Promise((_, no) => { lost = no; }); failed.catch(() => {});
const heed = (o, f) => { const was = o[f]; if (was) o[f] = function (...a) { return was.apply(this, a).catch((e) => { lost(e); throw e; }); }; }, get = self.fetch;
self.fetch = async (...a) => { const r = await get(...a); if (!r.ok) throw new Error(`a part of the reader did not load (${r.status})`); return r; };
heed(self, "fetch"); heed(Response.prototype, "arrayBuffer"); heed(WebAssembly, "instantiate"); heed(WebAssembly, "instantiateStreaming");
const ready = (async () => {
  const [p, ...files] = await Promise.all([
    Promise.race([loadPyodide({ indexURL: new URL("./lib/", self.location.href).href }), failed]),
    ...["ocr_plus.py", "web.py"].map(async (f) => {
      return (await fetch(f + "?v=9e84d16a818a")).text();
    }),
  ]);
  py = p;
  py.FS.writeFile("/home/pyodide/ocr_plus.py", files[0]);
  py.FS.writeFile("/home/pyodide/web.py", files[1]);
  web = py.pyimport("web");
  web.begin();
  // while it works through something big, Python says now and then that it is still there: each time it tidies its memory, at most once a second
  let last = 0; self.sign = () => { const t = Date.now(); if (t - last > 1000) { last = t; self.postMessage({}); } };
  py.runPython("import gc, js\ngc.callbacks.append(lambda phase, info: js.sign() if phase == 'start' else None)");
  return py.runPython("import ocr_plus; ocr_plus.VERSION");
})();

function out(r) {
  if (r === null || r === undefined) return null;
  if (typeof r === "string") return r;
  const [png, psm] = [r.get(0), r.get(1)];
  const bytes = png.toJs();
  png.destroy();
  r.destroy();
  return { png: bytes.slice(), psm };
}

self.onmessage = async (e) => {
  const { id, cmd, args = [] } = e.data;
  try {
    const version = await ready;
    if (cmd === "ready") return self.postMessage({ id, ok: version });
    if (cmd === "room") return self.postMessage({ id, ok: py._module.HEAPU8.length });     // how much memory Python has taken so far
    if (cmd === "source" || cmd === "word_file") {   // a big download is read from the phone's own copy, a piece at a time
      const [file, ...more] = args, name = (file.name || "messages.txt").replaceAll("/", "_");
      try { py.FS.mkdir("/in"); } catch { /* it is there already */ }
      py.FS.mount(py.FS.filesystems.WORKERFS, { blobs: [{ name, data: file }] }, "/in");
      try { return self.postMessage({ id, ok: cmd === "source" ? web.source("/in/" + name, file.name || name, ...more) : web.word_file("/in/" + name) }); } finally { py.FS.unmount("/in"); }
    }
    if (cmd === "folder") {                          // an unzipped download: the message files of the folder that was picked
      const [name, files, ...more] = args;
      try { py.FS.mkdir("/in"); } catch { /* it is there already */ }
      py.FS.mount(py.FS.filesystems.WORKERFS, { blobs: files.map(([path, data]) => ({ name: path, data })) }, "/in");
      try { return self.postMessage({ id, ok: web.source("/in/" + files[0][0].split("/")[0], name, ...more) }); } finally { py.FS.unmount("/in"); }
    }
    const a = args.map((x) => (x instanceof Uint8Array || Array.isArray(x) ? py.toPy(x) : x));
    const r = out(web[cmd](...a));
    a.forEach((x) => x && x.destroy && x.destroy());
    self.postMessage({ id, ok: r }, r && r.png ? [r.png.buffer] : []);
  } catch (err) {
    self.postMessage({ id, bad: String(err && err.message ? err.message : err).split("\n").slice(-3).join(" ").slice(0, 300) });
  }
};
