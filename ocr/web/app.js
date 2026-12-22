"use strict";
const $ = (id) => document.getElementById(id);
const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; };
const store = {
  get(k, d) { try { return JSON.parse(localStorage.getItem("ocrplus." + k)) ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem("ocrplus." + k, JSON.stringify(v)); } catch { /* private window or full: the list just isn't kept */ } },
  drop() { try { Object.keys(localStorage).filter((k) => k.startsWith("ocrplus.")).forEach((k) => localStorage.removeItem(k)); } catch { /* nothing kept */ } },
};
const local = (d) => new Date(d - new Date(d).getTimezoneOffset() * 60000).toISOString().slice(0, 19);

// ---------------------------------------------------------------- Python and the text reader
let worker, calls = new Map(), n = 0, ocr, boot;
function python(cmd, args = [], move = []) {
  return new Promise((yes, no) => { calls.set(++n, { yes, no }); worker.postMessage({ id: n, cmd, args }, move); });
}
function getReady() {
  boot ??= (async () => {
    // on the very first visit, give the saver a moment to take over so the big files are kept for later
    if (navigator.serviceWorker && !navigator.serviceWorker.controller) await Promise.race([new Promise((k) => navigator.serviceWorker.addEventListener("controllerchange", k, { once: true })), new Promise((k) => setTimeout(k, 2500))]);
    worker = new Worker("reader.js", { type: "module" });
    worker.onmessage = (e) => { const c = calls.get(e.data.id); calls.delete(e.data.id); if (c) "bad" in e.data ? c.no(new Error(e.data.bad)) : c.yes(e.data.ok); };
    worker.onerror = (e) => { calls.forEach((c) => c.no(new Error(e.message || "the reader could not start"))); calls.clear(); };
    const here = new URL("./lib/", location.href).href;
    const make = Tesseract.createWorker("eng", 1, { workerPath: here + "worker.min.js", corePath: here, langPath: here, workerBlobURL: false, gzip: true });
    const [version, w] = await Promise.all([python("ready"), make]);
    ocr = w;
    await ocr.setParameters({ tessedit_pageseg_mode: "6" });
    return version;
  })().catch((e) => { boot = undefined; throw e; });
  return boot;
}
async function readAll(req) {
  while (req) {
    const { data } = await ocr.recognize(new Blob([req.png], { type: "image/png" }), {}, { text: false, tsv: true });
    req = await python("feed", [data.tsv || ""]);
  }
}

// ---------------------------------------------------------------- pictures and recordings to plain pixels
const TILE = 1500;
function board(w, h) {
  const c = document.createElement("canvas"); c.width = w; c.height = h;
  let g;
  try { g = c.getContext("2d", { willReadFrequently: true, colorSpace: "display-p3" }); } catch { /* older Safari */ }
  return g || c.getContext("2d");
}
function pixels(src, w, h) {
  const rgb = new Uint8Array(w * h * 3), g = board(w, Math.min(TILE, h));
  for (let y = 0, o = 0; y < h; y += TILE) {
    const t = Math.min(TILE, h - y);
    g.clearRect(0, 0, w, t);
    g.drawImage(src, 0, y, w, t, 0, 0, w, t);
    const d = g.getImageData(0, 0, w, t).data;
    for (let i = 0; i < d.length; i += 4) { rgb[o++] = d[i]; rgb[o++] = d[i + 1]; rgb[o++] = d[i + 2]; }
  }
  g.canvas.width = g.canvas.height = 0;
  return rgb;
}
async function openPicture(file) {
  const url = URL.createObjectURL(file);
  try {
    const im = new Image(); im.src = url; await im.decode();
    return { rgb: pixels(im, im.naturalWidth, im.naturalHeight), w: im.naturalWidth, h: im.naturalHeight };
  } finally { URL.revokeObjectURL(url); }
}
const once = (t, ev, ms = 15000) => new Promise((yes, no) => {
  const end = () => { clearTimeout(timer); t.removeEventListener(ev, ok); t.removeEventListener("error", bad); };
  const ok = () => { end(); yes(); }, bad = () => { end(); no(new Error("this recording could not be opened")); };
  const timer = setTimeout(bad, ms); t.addEventListener(ev, ok); t.addEventListener("error", bad);
});
async function readRecording(file, say) {
  const v = document.createElement("video"), url = URL.createObjectURL(file);
  // Safari hands over blank frames from a video that is off the page or was never started, so it sits in a corner and is started once
  v.muted = v.playsInline = true; v.setAttribute("playsinline", ""); v.preload = "auto"; v.className = "peek"; v.setAttribute("aria-hidden", "true");
  document.body.append(v); v.src = url;
  try {
    const loaded = once(v, "loadeddata", 30000);
    v.play().catch(() => {});
    await loaded;
    await new Promise((k) => setTimeout(k, 200));
    v.pause();
    if (v.duration > 130) throw new Error("this recording is too long; keep it under two minutes");
    if (v.videoHeight <= v.videoWidth) throw new Error("this recording is sideways; record with the phone upright");
    const seek = async (t) => { const s = once(v, "seeked"); v.currentTime = t; await s; if (v.requestVideoFrameCallback) await Promise.race([new Promise((k) => v.requestVideoFrameCallback(k)), new Promise((k) => setTimeout(k, 60))]); };
    const step = 1 / 6, count = Math.max(1, Math.floor(v.duration / step)), w = 240, h = Math.round(v.videoHeight * 240 / v.videoWidth);
    const grey = new Uint8Array(w * h * count), g = board(w, h), at = (k) => Math.min(k * step + 0.02, Math.max(0, v.duration - 0.03));
    for (let k = 0; k < count; k++) {
      await seek(at(k)); g.drawImage(v, 0, 0, w, h);
      const d = g.getImageData(0, 0, w, h).data;
      for (let i = 1, o = k * w * h; i < d.length; i += 4) grey[o++] = d[i];
      if (k % 6 === 0) say(`following the scroll, ${Math.round(100 * k / count)}%`);
    }
    if (!grey.some((x) => x !== grey[0])) throw new Error("this browser would not show the recording's pictures; use screenshots instead");
    const plan = JSON.parse(await python("plan", [grey, w, h], [grey.buffer]));
    const W = Math.min(1000, v.videoWidth), H = Math.round(v.videoHeight * W / v.videoWidth), big = board(W, H);
    if (plan.flat().length > 60) throw new Error("this recording is too long; keep it under two minutes");
    for (const [i, seg] of plan.entries()) {
      say(`reading screen ${i + 1} of ${plan.length}`);
      for (const [k] of seg) {
        await seek(at(k)); big.drawImage(v, 0, 0, W, H);
        const rgb = pixels(big.canvas, W, H);
        await python("add_frame", [rgb, W, H], [rgb.buffer]);
      }
      await readAll(await python("join", [JSON.stringify(seg.map(([, o]) => o * W / w)), file.name, local(file.lastModified)]));
    }
  } finally { v.removeAttribute("src"); v.load(); v.remove(); URL.revokeObjectURL(url); }
}

// ---------------------------------------------------------------- one batch
let last, busy = false;
async function read(files) {
  if (busy || !files.length) return;
  busy = true; $("pick").classList.add("busy"); $("trouble").hidden = true; $("work").hidden = false;
  const bar = $("bar"), line = $("line"), say = (t) => { line.textContent = t; };
  bar.removeAttribute("value");
  try {
    say("Getting the reader ready. The first time downloads about 20 MB; after that it works offline.");
    await getReady();
    await python("begin");
    bar.max = files.length;
    for (const [i, f] of files.entries()) {
      bar.value = i;
      say(`Reading ${i + 1} of ${files.length}`);
      try {
        if (f.type.startsWith("video/")) await readRecording(f, (t) => say(`Recording ${i + 1} of ${files.length}: ${t}`));
        else {
          const [p, head] = await Promise.all([openPicture(f), f.slice(0, 262144).arrayBuffer()]);
          await readAll(await python("start", [p.rgb, p.w, p.h, f.name || `picture ${i + 1}`, new Uint8Array(head), local(f.lastModified)], [p.rgb.buffer]));
        }
      } catch (e) { await python("fail", [f.name || `file ${i + 1}`, e.message || "could not be opened"]); }
    }
    bar.value = files.length;
    const mine = store.get("settings", {});
    last = JSON.parse(await python("finish", [JSON.stringify({ now: local(Date.now()), my_number: mine.number || "", ignore: (mine.ignore || "").split(",").map((x) => x.trim()).filter(Boolean), history: store.get("history", {}) })]));
    store.set("history", last.history);
    show(last);
  } catch (e) {
    $("trouble").hidden = false;
    $("trouble").textContent = navigator.onLine === false ? "You're offline and the reader isn't saved on this phone yet. Connect once, then it works without a signal." : `The reader stopped: ${e.message}. Reload the page and try again.`;
  } finally { busy = false; $("pick").classList.remove("busy"); $("work").hidden = true; $("files").value = ""; }
}

// ---------------------------------------------------------------- results
const plural = (k, one, many = one + "s") => `${k} ${k === 1 ? one : many}`;
function person(it, withButton) {
  const li = el("li", "who"), d = it.days;
  const age = el("div", "age" + (d >= 7 ? " old" : d >= 3 ? " mid" : ""));
  age.append(el("b", "", d === null ? "?" : d === 0 ? "0" : String(d)), el("span", "", d === null ? "day not read" : d === 1 ? "day" : "days"));
  const body = el("div", "body");
  const top = el("div", "name", it.name);
  if (it.new) top.append(el("i", "tag", "new"));
  body.append(top, el("p", "said", (it.last || "message not read").replaceAll("[emoji]", "(emoji)")));
  if (it.marks.length) body.append(el("p", "soft", it.marks.join("; ")));
  li.append(age, body);
  if (withButton) {
    const b = el("button", "done", "Answered"); b.setAttribute("aria-label", "I answered " + it.name);
    b.onclick = async () => { b.disabled = true; store.set("history", JSON.parse(await python("answered", [JSON.stringify(store.get("history", {})), it.name]))); li.classList.add("gone"); setTimeout(() => { li.remove(); count(); }, 220); };
    li.append(b);
  }
  return li;
}
function count() {
  const k = $("waiting").children.length;
  $("headline").textContent = k ? `${plural(k, "person is", "people are")} waiting on you` : "Nobody is waiting on you";
}
function section(title, items, open = false) {
  if (!items.length) return;
  const d = el("details"); d.open = open; d.append(el("summary", "", `${title} (${items.length})`), ...items); $("more").append(d);
}
function show({ result: r }) {
  $("results").hidden = false; $("waiting").replaceChildren(...r.waiting.map((i) => person(i, true))); $("more").replaceChildren(); count();
  const shots = [...r.chats, ...r.inbox].map((x) => x.shot).filter(Boolean).sort(), newest = shots.at(-1);
  const old = newest ? Math.floor((Date.parse(r.made.slice(0, 10)) - Date.parse(newest.slice(0, 10))) / 864e5) : 0;
  $("asof").textContent = old > 0 ? `Newest screenshot: ${newest.slice(0, 10)}, ${plural(old, "day")} ago. Anything you answered since then isn't counted.` : "";
  const nums = r.chats.flatMap((c) => c.numbers.map((p) => ({ c, p })));
  $("numbers").hidden = !nums.length;
  $("numlist").replaceChildren(...nums.map(({ c, p }) => { const li = el("li"); const a = el("a", "", p.pretty); a.href = "tel:" + p.e164; li.append(el("b", "", c.label + " "), a, el("span", "soft", " " + [p.area, p.check ? "check the digits" : "", p.toll_free ? "toll-free, not a personal phone" : ""].filter(Boolean).join(", "))); return li; }));
  $("card").hidden = !last.vcf;
  section("Chats", r.chats.map((c) => {
    const d = el("details", "chat"); d.append(el("summary", "", c.label + (c.town ? ", " + c.town : "")));
    if (c.scam_level !== "none") d.append(el("p", "warn", `${c.scam_level}: ${c.scam_why.join(", ")}`));
    if (c.stop) d.append(el("p", "warn", "She asked you to stop. Leave this one alone."));
    if (c.open_questions.length) d.append(el("p", "soft", "She asked: " + c.open_questions.join(" ")));
    let day = "";
    for (const m of c.messages) {
      if (m.ts && m.ts !== day) { day = m.ts; d.append(el("p", "when", m.ts.replace("T", " "))); }
      d.append(el("p", "msg " + (m.side === "ME" ? "me" : m.side === "HER" ? "her" : "un"), m.text.replaceAll("[emoji]", "(emoji)") + (m.clipped ? " (cut off by the screen edge)" : m.needs_review ? " (check)" : "")));
    }
    return d;
  }), !r.waiting.length);
  section("Inbox rows", r.inbox.map((x) => { const p = el("p", "row"); p.append(el("b", "", (x.person || x.label) + " "), document.createTextNode((x.from_me ? "You: " : "") + (x.preview || "not read").replaceAll("[emoji]", "(emoji)")), el("span", "soft", " " + x.when)); return p; }));
  const list = (a) => { const u = el("ol", "people"); u.append(...a.map((i) => person(i))); return a.length ? Object.assign([u], { n: a.length }) : []; };
  for (const [t, a] of [["Went quiet after you wrote", r.quiet], ["Leave alone, asked you to stop", r.alone]]) if (a.length) { section(t, list(a)); $("more").lastChild.firstChild.textContent = `${t} (${a.length})`; }
  section("Not read", [...r.errors.map((e) => el("p", "row", `${e.file}: ${e.error}`)), ...r.not_chats.map((e) => el("p", "row", `${e.file}: ${e.why}`)), ...r.skipped.map((f) => el("p", "row", `${f}: same screen as another one`))]);
  $("headline").focus({ preventScroll: true }); $("results").scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
}
async function copy(b, text) {
  const was = b.textContent;
  try { await navigator.clipboard.writeText(text); b.textContent = "Copied"; } catch { b.textContent = "Couldn't copy"; }
  setTimeout(() => { b.textContent = was; }, 1500);
}
async function hand(name, type, text) {
  const f = new File([text], name, { type });
  if (navigator.canShare?.({ files: [f] })) { try { await navigator.share({ files: [f] }); return; } catch (e) { if (e.name === "AbortError") return; } }
  const a = el("a"); a.href = URL.createObjectURL(f); a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 60000);
}

// ---------------------------------------------------------------- wiring
$("files").addEventListener("change", (e) => read([...e.target.files]));
$("pick").addEventListener("click", () => { getReady().catch(() => {}); });
$("copylist").onclick = (e) => copy(e.target, last.waiting || "Nobody is waiting on you.");
$("copyall").onclick = (e) => copy(e.target, last.report);
$("save").onclick = () => hand("chat report.csv", "text/csv", last.csv);
$("card").onclick = () => hand("new contacts.vcf", "text/vcard", last.vcf);
const s = store.get("settings", {});
$("number").value = s.number || ""; $("ignore").value = s.ignore || "";
for (const k of ["number", "ignore"]) $(k).addEventListener("change", () => store.set("settings", { number: $("number").value, ignore: $("ignore").value }));
$("forget").onclick = (e) => { store.drop(); $("number").value = $("ignore").value = ""; e.target.textContent = "Forgotten"; };
const LINE = "curl -fsSL https://raw.githubusercontent.com/ryanhebert0511/h/main/ocr/install.sh | sh";
$("ashell").href = "ashell:" + encodeURIComponent(LINE);
$("copyline").onclick = (e) => copy(e.target, LINE);
$("features").addEventListener("toggle", async () => { const b = $("featurelist"); if (!b.childElementCount) b.append(...(await (await fetch("features.txt")).text()).trim().split("\n").map((t) => el("li", "", t))); }, { once: true });
if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => {});
