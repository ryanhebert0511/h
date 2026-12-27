// The page's worker: Python (Pyodide) with ocr_plus.py. It loads files from this site only and sends nothing out.
import { loadPyodide } from "./lib/pyodide.mjs";

let py, web;
const ready = (async () => {
  const [p, ...files] = await Promise.all([
    loadPyodide({ indexURL: new URL("./lib/", self.location.href).href }),
    ...["ocr_plus.py", "web.py"].map(async (f) => {
      const r = await fetch(f + "?v=f948b7fcce08");
      if (!r.ok) throw new Error(f + " did not load");
      return r.text();
    }),
  ]);
  py = p;
  py.FS.writeFile("/home/pyodide/ocr_plus.py", files[0]);
  py.FS.writeFile("/home/pyodide/web.py", files[1]);
  web = py.pyimport("web");
  web.begin();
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
    if (cmd === "source" || cmd === "word_file" || cmd === "print") {   // a big download is read from the phone's own copy, a piece at a time
      const [file, ...more] = args, name = (file.name || "messages.txt").replaceAll("/", "_");
      try { py.FS.mkdir("/in"); } catch { /* it is there already */ }
      py.FS.mount(py.FS.filesystems.WORKERFS, { blobs: [{ name, data: file }] }, "/in");
      try { return self.postMessage({ id, ok: cmd === "source" ? web.source("/in/" + name, file.name || name, ...more) : cmd === "print" ? web.fingerprint("/in/" + name) : web.word_file("/in/" + name) }); } finally { py.FS.unmount("/in"); }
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
