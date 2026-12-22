// Turns speech into text on the phone itself. The sound never leaves it; only the speech model is downloaded, once.
import { pipeline, env } from "@huggingface/transformers";
env.allowLocalModels = false;
env.useBrowserCache = true;
env.backends.onnx.wasm.numThreads = 1;
env.backends.onnx.wasm.proxy = false;
env.backends.onnx.wasm.wasmPaths = new URL("./", self.location.href).href;
let hear;
const load = (say) => (hear ??= pipeline("automatic-speech-recognition", "onnx-community/whisper-tiny.en", {
  revision: "794207fec2761281fe63a23a94b7e9f53a4efbc1", dtype: "q8", device: "wasm",
  progress_callback: (p) => { if (p.status === "progress" && p.total > 1e6) say({ file: p.file, got: p.loaded, all: p.total }); },
}).catch((e) => { hear = undefined; throw e; }));
self.onmessage = async (e) => {
  const { id, sound } = e.data;
  try {
    const h = await load((p) => self.postMessage({ id, p }));
    self.postMessage({ id, p: { reading: true } });
    const r = await h(sound, { return_timestamps: true, chunk_length_s: 30, stride_length_s: 5 });
    self.postMessage({ id, ok: { text: r.text, parts: (r.chunks || []).map((c) => ({ from: c.timestamp[0], to: c.timestamp[1], text: c.text.trim() })) } });
  } catch (err) { self.postMessage({ id, bad: String((err && err.message) || err).slice(0, 300) }); }
};
