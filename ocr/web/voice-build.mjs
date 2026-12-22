// Builds dist/voice.js: the Whisper parts of Transformers.js, without its other models and without what only Node needs.
import { build } from "esbuild";
import fs from "node:fs";
const none = /^(node:.*|fs|path|url|sharp|onnxruntime-node)$|\/onnx-node\.js$/;
await build({ entryPoints: ["worker_src.js"], bundle: true, minify: true, format: "esm", platform: "browser", outfile: "dist/voice.js", logLevel: "warning",
  alias: { "onnxruntime-web/webgpu": "onnxruntime-web/wasm" },
  plugins: [{ name: "browser-only", setup(b) {
    b.onResolve({ filter: none }, (a) => ({ path: a.path, namespace: "none" }));
    b.onLoad({ filter: /.*/, namespace: "none" }, () => ({ contents: "export default {}; export const pipeline = undefined, Readable = undefined, createRequire = undefined;" }));
    b.onLoad({ filter: /modeling_whisper\.js$/ }, (a) => ({ contents: fs.readFileSync(a.path, "utf8").replace(/ ?See https:\/\/gist\.github\.com\/\S+ on how to add this property to the generation config\.?/, ""), loader: "js" }));  // a link id that GitHub's secret scan takes for a key
  } }] });
