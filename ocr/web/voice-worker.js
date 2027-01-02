// Turns speech into text on the phone itself. The sound never leaves it, and the speech model comes from this same site.
// Built from the Whisper parts of Transformers.js alone: none of its other models are in this file.
import { env } from "./node_modules/@huggingface/transformers/src/env.js";
import { MODEL_TYPE_MAPPING, MODEL_NAME_TO_CLASS_MAPPING, MODEL_CLASS_TO_NAME_MAPPING } from "./node_modules/@huggingface/transformers/src/models/modeling_utils.js";
import { MODEL_TYPES } from "./node_modules/@huggingface/transformers/src/models/session_config.js";
import { WhisperForConditionalGeneration } from "./node_modules/@huggingface/transformers/src/models/whisper/modeling_whisper.js";
import { WhisperTokenizer } from "./node_modules/@huggingface/transformers/src/models/whisper/tokenization_whisper.js";
import { WhisperFeatureExtractor } from "./node_modules/@huggingface/transformers/src/models/whisper/feature_extraction_whisper.js";
import { AutomaticSpeechRecognitionPipeline } from "./node_modules/@huggingface/transformers/src/pipelines/automatic-speech-recognition.js";
const NAME = "WhisperForConditionalGeneration";
MODEL_TYPE_MAPPING.set(NAME, MODEL_TYPES.Seq2Seq); MODEL_NAME_TO_CLASS_MAPPING.set(NAME, WhisperForConditionalGeneration); MODEL_CLASS_TO_NAME_MAPPING.set(WhisperForConditionalGeneration, NAME);
env.allowRemoteModels = false; env.allowLocalModels = true; env.localModelPath = "./";      // beside this file
env.useBrowserCache = false;                           // the page's own keeper (sw.js) holds on to the files
env.backends.onnx.wasm.numThreads = 1;
env.backends.onnx.wasm.proxy = false;
env.backends.onnx.wasm.wasmPaths = new URL("./", self.location.href).href;
// a busy site turns people away for a moment: wait and ask again
env.fetch = async (url, how) => {
  for (const wait of [2, 6, 15, 30, 0]) {
    const r = await fetch(url, how);
    if ((r.status !== 429 && r.status < 500) || !wait) { if (r.status === 429 || r.status >= 500) busy = true; return r; }
    await new Promise((k) => setTimeout(k, wait * 1000));
  }
};
let busy = false;
const MODEL = "model";                                 // whisper-tiny.en, https://huggingface.co/onnx-community/whisper-tiny.en at 794207fec2761281fe63a23a94b7e9f53a4efbc1
let hear;
async function make(say) {
  const progress_callback = (p) => { if (p.status === "progress" && p.total > 1e6) say({ file: p.file, got: p.loaded, all: p.total }); };
  const [model, tokenizer, features] = await Promise.all([
    WhisperForConditionalGeneration.from_pretrained(MODEL, { dtype: "q8", device: "wasm", progress_callback }),
    WhisperTokenizer.from_pretrained(MODEL),
    WhisperFeatureExtractor.from_pretrained(MODEL),
  ]);
  const processor = Object.assign((x) => features(x), { feature_extractor: features });
  return new AutomaticSpeechRecognitionPipeline({ task: "automatic-speech-recognition", model, tokenizer, processor });
}
self.onmessage = async (e) => {
  const { id, sound } = e.data;
  try {
    const h = await (hear ??= make((p) => self.postMessage({ id, p })).catch((x) => { hear = undefined; throw x; }));
    self.postMessage({ id, p: { reading: true } });
    const r = await h(sound, { return_timestamps: true, chunk_length_s: 30, stride_length_s: 5 });
    self.postMessage({ id, ok: { text: r.text, parts: (r.chunks || []).map((c) => ({ from: c.timestamp[0], to: c.timestamp[1], text: c.text.trim() })) } });
  } catch (err) { self.postMessage({ id, bad: busy ? "the site is busy. Try again in a few minutes" : String((err && err.message) || err).slice(0, 200) }); busy = false; }
};
