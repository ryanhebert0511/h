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
let mode = "6";
async function readAll(req) {
  while (req) {
    if (req.psm !== mode) await ocr.setParameters({ tessedit_pageseg_mode: (mode = req.psm) });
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
  const ok = () => { end(); yes(); }, bad = () => { end(); no(new Error("this phone can't open that video; MOV and MP4 work")); };
  const timer = setTimeout(bad, ms); t.addEventListener(ev, ok); t.addEventListener("error", bad);
});
const isVideo = (f) => f.type.startsWith("video/") || /\.(mov|mp4|m4v|webm|mkv|avi|3gp|mpe?g)$/i.test(f.name || "");
const isChatFile = (f) => /\.(zip|json|jsonl|html?|txt|log|db)$/i.test(f.name || "");
let enough = false, clips = [];          // clips: the videos whose words were read, in the order of the results
async function readVideo(file, name, say) {
  const v = document.createElement("video"), url = URL.createObjectURL(file);
  // Safari hands over blank frames from a video that is off the page or was never started, so it sits in a corner and is started once
  v.muted = v.playsInline = true; v.setAttribute("playsinline", ""); v.preload = "auto"; v.className = "peek"; v.setAttribute("aria-hidden", "true");
  document.body.append(v);
  try {
    for (let go = 1; ; go++) {                            // a video sometimes fails to open the first time
      const t0 = Date.now(), loaded = once(v, "loadeddata", 30000);
      v.src = url; v.play().catch(() => {});
      try { await loaded; break; } catch (e) { if (go === 4 || Date.now() - t0 > 9000) throw e; v.removeAttribute("src"); v.load(); await new Promise((k) => setTimeout(k, 150 * go)); }
    }
    await new Promise((k) => setTimeout(k, 200));
    v.pause();
    const seek = async (t) => { const s = once(v, "seeked"); v.currentTime = t; await s; if (v.requestVideoFrameCallback) await Promise.race([new Promise((k) => v.requestVideoFrameCallback(k)), new Promise((k) => setTimeout(k, 60))]); };
    if (!isFinite(v.duration)) await seek(1e7);          // some recorders leave the length out until the end was visited
    const long = v.duration, tall = v.videoHeight > v.videoWidth, chatty = tall && long <= 130;
    const step = chatty ? 1 / 6 : Math.max(0.5, long / 960), w = long <= 240 ? 240 : 160, h = Math.round(v.videoHeight * w / v.videoWidth);
    const at = (t) => Math.min(t + 0.02, Math.max(0, long - 0.03)), grab = async (t, W) => {
      const H = Math.round(v.videoHeight * W / v.videoWidth), big = board(W, H);
      await seek(at(t)); big.drawImage(v, 0, 0, W, H);
      return [pixels(big.canvas, W, H), W, H];
    };
    await python("video");
    const count = Math.max(1, Math.ceil(long / step - 0.01)), grey = new Uint8Array(w * h * count), g = board(w, h);
    for (let k = 0; k < count && !enough; k++) {
      await seek(at(k * step)); g.drawImage(v, 0, 0, w, h);
      const d = g.getImageData(0, 0, w, h).data;
      for (let i = 1, o = k * w * h; i < d.length; i += 4) grey[o++] = d[i];
      if (k % 6 === 0) say(`looking through it, ${Math.round(100 * k / count)}%`);
    }
    if (enough) return;
    if (!grey.some((x) => x !== grey[0])) throw new Error("this browser would not show the video's pictures; use screenshots instead");
    if (chatty) {
      const plan = JSON.parse(await python("plan", [grey, w, h], [grey.buffer]));
      if (plan.flat().length <= 60) for (const [i, seg] of plan.entries()) {
        if (enough) break;
        say(`reading screen ${i + 1} of ${plan.length}`);
        const W = Math.min(1000, v.videoWidth);
        for (const [k] of seg) { const p = await grab(k * step, W); await python("add_frame", p, [p[0].buffer]); }
        await readAll(await python("join", [JSON.stringify(seg.map(([, o]) => o * W / w)), name, local(file.lastModified)]));
      }
      if (await python("chats")) return;
    }
    // not a chat: every word it shows, with times
    const gap = chatty ? 0.5 : step, { picks, found } = JSON.parse(await python("scenes", chatty ? [new Uint8Array(0), 0, 0, gap] : [grey, w, h, gap], chatty ? [] : [grey.buffer]));
    for (const [i, [k, since]] of picks.entries()) {
      if (enough) break;
      say(`reading the words in it, picture ${i + 1} of ${picks.length}`);
      const p = await grab(k * gap, Math.min(1600, v.videoWidth));
      await readAll(await python("frame", [...p, since * gap, k * gap, name], [p[0].buffer]));
    }
    const note = enough ? "you stopped it early" : tall && !chatty ? "over two minutes, so it was read as plain words and not sorted into chats" : "";
    if (await python("words", [name, long, found, note])) clips.push(file);
  } finally { v.removeAttribute("src"); v.load(); v.remove(); URL.revokeObjectURL(url); }
}

// ---------------------------------------------------------------- one batch
let last, busy = false;
async function read(files, words = "") {
  if (busy || !(files.length || words)) return;
  busy = true; $("pick").classList.add("busy"); $("trouble").hidden = true; $("work").hidden = false;
  const bar = $("bar"), line = $("line"), say = (t) => { line.textContent = t; };
  bar.removeAttribute("value"); enough = false; clips = []; $("enough").hidden = !files.some(isVideo); $("enough").disabled = false;
  let awake; try { awake = await navigator.wakeLock?.request("screen"); } catch { /* the phone may dim: fine */ }
  try {
    say("Getting the reader ready. The first time downloads about 20 MB; after that it works offline.");
    await getReady();
    await python("begin");
    bar.max = Math.max(1, files.length);
    if (words) await python("text", [words, local(Date.now())]);
    for (const [i, f] of files.entries()) {
      if (enough) break;
      bar.value = i;
      say(`Reading ${i + 1} of ${files.length}`);
      try {
        if (isChatFile(f)) { say(`Reading the messages in ${f.name}`); await python("source", [f, store.get("settings", {}).number || "", local(Date.now())]); }
        else if (isVideo(f)) await readVideo(f, f.name || `video ${i + 1}`, (t) => say(`Video${files.length > 1 ? ` ${i + 1} of ${files.length}` : ""}: ${t}`));
        else {
          const [p, head] = await Promise.all([openPicture(f), f.slice(0, 262144).arrayBuffer()]);
          await readAll(await python("start", [p.rgb, p.w, p.h, f.name || `picture ${i + 1}`, new Uint8Array(head), local(f.lastModified)], [p.rgb.buffer]));
        }
      } catch (e) { await python("fail", [f.name || `file ${i + 1}`, e.message || "could not be opened"]); }
    }
    bar.value = bar.max;
    const mine = store.get("settings", {});
    last = JSON.parse(await python("finish", [JSON.stringify({ now: local(Date.now()), my_number: mine.number || "", ignore: (mine.ignore || "").split(",").map((x) => x.trim()).filter(Boolean), history: store.get("history", {}), remind: Math.min(60, parseInt(mine.days, 10) || 3) })]));
    store.set("history", last.history);
    show(last);
  } catch (e) {
    $("trouble").hidden = false;
    $("trouble").textContent = navigator.onLine === false ? "You're offline and the reader isn't saved on this phone yet. Connect once, then it works without a signal." : `The reader stopped: ${e.message}. Reload the page and try again.`;
  } finally { awake?.release?.().catch(() => {}); busy = false; $("pick").classList.remove("busy"); $("work").hidden = true; $("files").value = $("sources").value = ""; }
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
  if (withButton && it.links?.length) {
    const go = el("p", "go");
    for (const [t, u] of it.links) { const a = el("a", "", t); a.href = u; a.setAttribute("aria-label", `${t} for ${it.name}`); go.append(a); }
    li.go = go;
  }
  li.append(age, body);
  if (withButton) {
    const b = el("button", "done", "Answered"); b.setAttribute("aria-label", "I answered " + it.name);
    b.onclick = async () => { b.disabled = true; store.set("history", JSON.parse(await python("answered", [JSON.stringify(store.get("history", {})), it.name]))); li.classList.add("gone"); setTimeout(() => { li.remove(); count(); }, 220); };
    li.append(b);
  }
  if (li.go) li.append(li.go);
  return li;
}
function count() {
  const k = $("waiting").children.length, r = last.result, only = r.videos.length && !r.chats.length && !r.inbox.length;
  $("chatacts").hidden = only;
  if (only) { $("headline").textContent = r.videos.length === 1 ? "Here are the words in your video" : `Here are the words in your ${r.videos.length} videos`; return; }
  $("headline").textContent = k ? `${plural(k, "person is", "people are")} waiting on you` : "Nobody is waiting on you";
}
function section(title, items, open = false) {
  if (!items.length) return;
  const d = el("details"); d.open = open; d.append(el("summary", "", `${title} (${items.length})`), ...items); $("more").append(d);
}
function clip(v, i) {
  const box = el("div", "clip"), c = last.clips[i], file = clips[i], stem = v.file.replace(/\.[^.]+$/, "");
  box.append(el("p", "soft", [v.file, plural(v.lines.length, "line"), ...v.notes].join("; ")));
  v.lines.forEach((x, k) => { const p = el("p", "row"); p.append(el("span", "soft", c.clocks[k] + "  "), x.text); box.append(p); });
  const acts = el("div", "acts"), button = (t, f) => { const b = el("button", "", t); b.onclick = () => f(b); acts.append(b); };
  button("Copy the words", (b) => copy(b, v.lines.map((x) => x.text).join("\n")));
  button("Save with times", () => hand(stem + ".txt", "text/plain", c.words + "\n"));
  button("Save as subtitles", () => hand(stem + ".srt", "application/x-subrip", c.srt));
  if (file) button("Write down what's said too", () => { $("voice").open = true; $("voice").scrollIntoView(); listen(file); });
  box.append(acts);
  return box;
}
function show({ result: r }) {
  $("results").hidden = false; $("waiting").replaceChildren(...r.waiting.map((i) => person(i, true))); $("more").replaceChildren(); $("clips").replaceChildren(...r.videos.map(clip)); count();
  const shots = [...r.chats, ...r.inbox].map((x) => x.shot).filter(Boolean).sort(), newest = shots.at(-1);
  const old = newest ? Math.floor((Date.parse(r.made.slice(0, 10)) - Date.parse(newest.slice(0, 10))) / 864e5) : 0;
  $("asof").textContent = old > 0 ? `Newest screenshot: ${newest.slice(0, 10)}, ${plural(old, "day")} ago. Anything you answered since then isn't counted.` : "";
  const nums = r.chats.flatMap((c) => c.numbers.map((p) => ({ c, p })));
  $("numbers").hidden = !nums.length;
  $("numlist").replaceChildren(...nums.map(({ c, p }) => { const li = el("li"); const a = el("a", "", p.pretty); a.href = "tel:" + p.e164; li.append(el("b", "", c.label + " "), a, el("span", "soft", " " + [p.area, p.check ? "check the digits" : "", p.toll_free ? "toll-free, not a personal phone" : ""].filter(Boolean).join(", "))); return li; }));
  $("card").hidden = !last.vcf; $("plans").hidden = !/BEGIN:VEVENT/.test(last.ics || ""); $("remind").hidden = !last.reminder; $("copytime").hidden = !last.timeline;
  if (last.reminder) $("remind").textContent = `Remind me to answer ${last.late === 1 ? "her" : "these " + last.late}`;
  section("New in your apps", (r.news || []).map((x) => { const p = el("p", "row"); p.append(el("b", "", x.name + " "), x.what, el("span", "soft", " " + [x.app, x.when.replace("T", " ")].filter(Boolean).join(", "))); return p; }), true);
  section("Chats", r.chats.map((c) => {
    const d = el("details", "chat"); d.append(el("summary", "", c.label + (c.town ? ", " + c.town : "")));
    if (c.scam_level !== "none") d.append(el("p", "warn", `${c.scam_level}: ${c.scam_why.join(", ")}`));
    if (c.stop) d.append(el("p", "warn", "She asked you to stop. Leave this one alone."));
    if (c.open_questions.length) d.append(el("p", "soft", "She asked: " + c.open_questions.join(" ")));
    let day = "";
    for (const m of c.messages) {
      if (m.ts && m.ts !== day) { day = m.ts; d.append(el("p", "when", m.ts.replace("T", " "))); }
      const p = el("p", "msg " + (m.side === "ME" ? "me" : m.side === "HER" ? "her" : "un"));
      if (m.from) p.append(el("b", "quote", m.from));
      if (m.reply_to) p.append(el("span", "quote", m.reply_to));
      p.append(m.text.replaceAll("[emoji]", "(emoji)") + (m.clipped ? " (cut off by the screen edge)" : m.needs_review ? " (check)" : ""));
      d.append(p);
      if (m.reactions?.length) d.append(el("p", "react" + (m.side === "ME" ? " mine" : ""), "Reacted " + m.reactions.join(" ").replaceAll("[emoji]", "(emoji)")));
    }
    return d;
  }), !r.waiting.length);
  section("One timeline per person", (last.people || []).filter((t) => t.apps.length > 1).map((t) => {
    const d = el("details", "chat"); d.append(el("summary", "", `${t.name}, ${t.apps.join(" + ")}`));
    for (const e of t.events) d.append(el("p", "row", `${e.when ? e.when.replace("T", " ") + "  " : ""}${e.side === "ME" ? "You" : e.side === "HER" ? "Her" : "?"}: ${e.text} (${e.app})`));
    return d;
  }));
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

// ---------------------------------------------------------------- the clipboard, and words handed over by a Shortcut
const oops = (t) => { $("trouble").textContent = t; $("trouble").hidden = false; };
async function paste() {
  if (busy) return;
  $("trouble").hidden = true;
  let files = [], words = "";
  try {
    for (const [i, it] of (await navigator.clipboard.read()).entries()) {
      const kind = it.types.find((t) => t.startsWith("image/"));
      if (kind) files.push(new File([await it.getType(kind)], `Pasted screenshot ${i + 1}.${kind.slice(6)}`, { type: kind, lastModified: Date.now() }));
      else if (it.types.includes("text/plain")) words += (words ? "\n" : "") + await (await it.getType("text/plain")).text();
    }
  } catch { return oops("Nothing came through. Copy a screenshot first, tap Paste a screenshot, then tap the small Paste bubble that iPhone shows."); }
  if (!files.length && !words.trim()) return oops("There's no screenshot on the clipboard. Take one, tap Done, then Copy and Delete, and come back here.");
  read(files, files.length ? "" : words);
}
function handed() {
  const t = new URLSearchParams(location.hash.slice(1)).get("text");
  if (!t) return;
  history.replaceState(null, "", location.pathname);          // her words don't stay in the address bar or the history
  read([], t);
}

// ---------------------------------------------------------------- voice messages
let ear, hearing = false;
async function soundOf(file) {
  const C = window.AudioContext || window.webkitAudioContext, c = new C(), raw = await file.arrayBuffer();
  let b;
  try { b = await new Promise((yes, no) => { const p = c.decodeAudioData(raw, yes, no); p?.catch?.(no); }); }
  catch { throw new Error("There's no sound this phone can open in that file."); }
  finally { c.close?.(); }
  if (b.duration > 600) throw new Error("That's over ten minutes. Trim it to the voice message first.");
  const o = new OfflineAudioContext(1, Math.max(1, Math.ceil(b.duration * 16000)), 16000), s = o.createBufferSource();
  s.buffer = b; s.connect(o.destination); s.start();
  const w = (await o.startRendering()).getChannelData(0);
  let top = 0; for (const x of w) top = Math.max(top, Math.abs(x));
  if (top < 0.004) throw new Error("That recording is silent. Screen recordings only keep sound that played out loud, not a call.");
  if (top < 0.5) for (let i = 0; i < w.length; i++) w[i] *= 0.7 / top;
  return w;
}
async function listen(file) {
  if (hearing || !file) return;
  hearing = true; $("pickvoice").classList.add("busy"); $("vwork").hidden = false; $("vtrouble").hidden = $("vout").hidden = true;
  const bar = $("vbar"), line = $("vline"), got = {};
  bar.removeAttribute("value"); line.textContent = "Getting the sound out of the recording";
  try {
    const sound = await soundOf(file);
    line.textContent = "Getting the speech reader ready";
    ear ??= new Worker("voice/voice.js", { type: "module" });
    const r = await new Promise((yes, no) => {
      ear.onerror = (e) => { ear = undefined; no(new Error(e.message || "The speech reader could not start.")); };
      ear.onmessage = ({ data: d }) => {
        if (d.ok) return yes(d.ok);
        if (d.bad) return no(new Error(navigator.onLine === false ? "You're offline and the speech reader isn't saved yet. Connect once first." : "The speech reader stopped: " + d.bad));
        if (d.p.reading) { bar.removeAttribute("value"); line.textContent = "Listening"; return; }
        got[d.p.file] = d.p;
        const a = Object.values(got).reduce((n, x) => n + x.got, 0), z = Object.values(got).reduce((n, x) => n + x.all, 0);
        bar.max = z; bar.value = a; line.textContent = `Downloading the speech reader, ${Math.round(a / 1e6)} of ${Math.round(z / 1e6)} MB`;
      };
      ear.postMessage({ id: 1, sound }, [sound.buffer]);
    });
    const parts = r.parts.filter((p) => p.text && !/^[[(*].*[\])*]$/.test(p.text));
    if (!parts.length) throw new Error("No words were heard in that recording.");
    const clock = (t) => `${Math.floor((t || 0) / 60)}:${String(Math.floor((t || 0) % 60)).padStart(2, "0")}`;
    $("vtext").replaceChildren(...parts.map((p) => { const q = el("p", "row"); q.append(el("span", "soft", clock(p.from) + "  "), p.text); return q; }));
    $("vcopy").onclick = (e) => copy(e.target, parts.map((p) => p.text).join(" "));
    $("vout").hidden = false;
  } catch (e) { $("vtrouble").textContent = e.message; $("vtrouble").hidden = false; }
  finally { hearing = false; $("pickvoice").classList.remove("busy"); $("vwork").hidden = true; $("sound").value = ""; }
}

// ---------------------------------------------------------------- wiring
$("paste").onclick = paste;
$("enough").onclick = (e) => { enough = true; e.target.disabled = true; $("line").textContent = "Stopping after this picture"; };
document.addEventListener("paste", (e) => { const f = [...(e.clipboardData?.files || [])].filter((x) => x.type.startsWith("image/")); if (f.length) { e.preventDefault(); read(f); } });
$("sound").addEventListener("change", (e) => listen(e.target.files[0]));
$("copyurl").onclick = (e) => copy(e.target, location.origin + location.pathname);
$("copytime").onclick = (e) => copy(e.target, last.timeline);
$("plans").onclick = () => hand("plans.ics", "text/calendar", last.ics);
$("remind").onclick = () => hand("answer reminder.ics", "text/calendar", last.reminder);
for (const k of ["files", "sources"]) $(k).addEventListener("change", (e) => read([...e.target.files]));
$("picksource").addEventListener("click", () => { getReady().catch(() => {}); });
$("pick").addEventListener("click", () => { getReady().catch(() => {}); });
$("copylist").onclick = (e) => copy(e.target, last.waiting || "Nobody is waiting on you.");
$("copyall").onclick = (e) => copy(e.target, last.report);
$("save").onclick = () => hand("chat report.csv", "text/csv", last.csv);
$("card").onclick = () => hand("new contacts.vcf", "text/vcard", last.vcf);
const s = store.get("settings", {});
$("number").value = s.number || ""; $("ignore").value = s.ignore || ""; $("days").value = s.days || "";
for (const k of ["number", "ignore", "days"]) $(k).addEventListener("change", () => store.set("settings", { number: $("number").value, ignore: $("ignore").value, days: $("days").value }));
$("forget").onclick = (e) => { store.drop(); $("number").value = $("ignore").value = $("days").value = ""; e.target.textContent = "Forgotten"; };
const LINE = "curl -fsSL https://raw.githubusercontent.com/ryanhebert0511/h/main/ocr/install.sh | sh";
$("ashell").href = "ashell:" + encodeURIComponent(LINE);
$("copyline").onclick = (e) => copy(e.target, LINE);
$("copylog").onclick = (e) => copy(e.target, "Current Date | Messenger | Title | Body");
$("features").addEventListener("toggle", async () => { const b = $("featurelist"); if (!b.childElementCount) b.append(...(await (await fetch("features.txt")).text()).trim().split("\n").map((t) => el("li", "", t))); }, { once: true });
if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => {});
addEventListener("hashchange", handed); handed();
