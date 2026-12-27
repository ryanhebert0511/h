#!/usr/bin/env python3
"""Opens Paper Desk in Mobile Safari on an iPhone simulator (a Mac with Xcode), lets the page test itself,
walks through every screen with the sample pages, and takes a picture of each.   python3 checks/desk_iphone.py OUT-FOLDER"""
import base64
import http.server
import json
import mimetypes
import os
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ALL = os.path.join(os.path.dirname(HERE), "all")
OUT = sys.argv[1]
for ext, kind in ((".mjs", "text/javascript"), (".js", "text/javascript"), (".wasm", "application/wasm"), (".webmanifest", "application/manifest+json")):
    mimetypes.add_type(kind, ext)
WALK = """
const send = (o) => fetch('said', { method: 'POST', body: JSON.stringify(o) });
addEventListener('error', (e) => send({ error: String(e.message) })); addEventListener('unhandledrejection', (e) => send({ error: String(e.reason) }));
const pause = (ms) => new Promise((y) => setTimeout(y, ms)), until = async (f, what) => { for (let i = 0; i < 1200; i++) { const x = await f(); if (x) return x; await pause(100); } throw new Error('waited too long for ' + what); };
const go = async (h) => { location.hash = h; await until(() => document.querySelector(`.view[data-view="${h.split('--')[0]}"]`), h); await pause(700); if (document.documentElement.scrollWidth > innerWidth + 1) await send({ error: `${h} is ${document.documentElement.scrollWidth} wide on ${innerWidth}` }); await send({ shot: h.split('--')[0] }); };
(async () => { try {
  await until(() => document.documentElement.dataset.ready, 'the page'); await send({ note: navigator.userAgent + ' ' + innerWidth + 'x' + innerHeight }); await send({ shot: 'empty' });
  const about = await import('./paper/view-about.js'), M = await import('./paper/model.js'), T = await import('./paper/text.js'), store = await import('./paper/store.js');
  const r = await about.runTest((t) => send({ note: t })); await send({ test: r.head, bad: r.bad });
  document.querySelector('#samples').click(); await until(() => document.querySelector('#clear'), 'the samples'); await until(() => !document.querySelector('dialog'), 'the window to close'); await pause(4500);
  const id = (n) => M.S.docs.find((d) => d.name.startsWith(n)).id; await send({ note: M.S.docs.map((d) => d.kind + ' ' + (d.receipt?.total ?? d.chat?.messages.length ?? d.due?.[0]?.iso ?? '')).join(', ') });
  for (const d of M.S.docs) if (d.receipt?.adds === false) await send({ error: 'a sample receipt does not add up: ' + M.linesOf(d).join(' | ') });
  const c = await M.newCase('Simulator'); await M.logFile(c, new File(['a file kept as it came'], 'a.jpg', { type: 'image/jpeg' }), 'a note', ['text']); const wrong = await M.verify(c, M.sealOf(c)); if (wrong.length) throw new Error('evidence: ' + wrong.join('; '));
  for (const h of ['home', 'page--' + id('Rent'), 'chats--' + id('Couch'), 'receipts', 'blackout--' + id('Rent'), 'forms--' + id('Assist'), 'dates', 'compare', 'evidence', 'evidence--Simulator', 'search', 'tool', 'install', 'options', 'help']) { if (h === 'evidence--Simulator') { location.hash = h; await until(() => document.querySelector('main h1')?.textContent === 'Simulator', 'the opened case'); if (!/a note/.test(document.querySelector('#main').textContent)) throw new Error('the case opened without its entry'); await send({ note: 'the case opens with its entry' }); await pause(1500); } await go(h); }
  location.hash = 'blackout--' + id('Rent'); const make = await until(() => document.querySelector('[data-view=blackout] #cover'), 'black out'); make.click(); await until(() => document.querySelector('#clean') || document.querySelector('#leak'), 'the covered copy'); if (document.querySelector('#leak')) throw new Error('leak: ' + document.querySelector('#leak').innerText); await pause(500); await send({ shot: 'covered' });
  const zip = await M.backup(); await store.wipe(); M.S.docs = []; const back = await M.restore(await zip.arrayBuffer()); if (back.docs !== 6 || back.bad) throw new Error('backup: ' + JSON.stringify(back)); await send({ note: 'backup and restore: 6 pages, ' + zip.size + ' bytes' });
  const F = await import('./paper/files.js'), R = await import('./paper/reader.js'), K = await import('./paper/core.js');
  const long = new F.Pdf('long'); for (let i = 1; i <= 43; i++) { if (i > 1) long.page(); long.text(`This is page number ${i} of a long paper, with enough words on it`); } const words = await R.wordsOf(new File([long.data()], 'long.pdf', { type: 'application/pdf' })), nums = words.filter((l) => /page number/.test(l)).length; if (nums !== 43) throw new Error('long PDF: ' + nums + ' pages of 43'); await send({ note: 'a PDF of 43 pages is read whole' });
  const c2 = await M.newCase('Two at once'); await Promise.all(['a', 'b', 'c'].map((n) => M.logFile(c2, new File([n], n + '.txt'), '', []))); const w2 = await M.verify(c2); if (c2.log.length !== 3 || w2.length) throw new Error('log: ' + w2.join('; ')); await send({ note: 'three files logged at once: a whole chain' });
  const deflated = new Uint8Array(await new Response(new Blob(['hello hello hello hello']).stream().pipeThrough(new CompressionStream('deflate-raw'))).arrayBuffer()), kept = F.zip([['a.txt', deflated]]), at = kept.length - 22 - 46 - 5; const v = new DataView(kept.buffer); v.setUint16(at + 10, 8, true); v.setUint32(at + 16, F.crc(F.bytes('hello hello hello hello')), true); v.setUint32(at + 24, 23, true); const opened = await F.openZip(kept); if (new TextDecoder().decode(opened[0][1]) !== 'hello hello hello hello') throw new Error('packed zip'); await send({ note: 'a packed zip opens' });
  location.hash = 'home'; const app = await import('./paper/app.js'); await app.show(); const shown = await until(() => document.querySelectorAll('.list img.thumb').length, 'the small pictures'); await send({ note: shown + ' small pictures, ' + (await store.keys('files')).filter(store.isSmall).length + ' kept' });
  await send({ note: 'can keep the screen on: ' + !!navigator.wakeLock + ', locks: ' + !!navigator.locks + ', offline: ' + ('serviceWorker' in navigator) });
  if ('serviceWorker' in navigator) { const names = await until(async () => { for (const k of await caches.keys()) if (!k.includes('-lib-')) { const n = (await (await caches.open(k)).keys()).length; if (n >= 29) return [k, n]; } return null; }, 'the offline copy'); await send({ note: 'offline copy: ' + names.join(', ') + ' files' }); }
  await send({ done: 1 });
} catch (e) { await send({ error: e.message + ' ' + (e.stack || '').slice(0, 300), done: 1 }); } })();
"""
SAID, END = [], threading.Event()


class Site(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path):
        path = path.split("?")[0]
        return os.path.join(ALL, path[3:] if path.startswith("/h/") else path.lstrip("/"))

    def do_GET(self):
        if self.path in ("/h/", "/h/walk.js"):
            page = self.path == "/h/"
            body = (open(os.path.join(ALL, "index.html"), encoding="utf-8").read().replace("</body>", '<script type="module" src="walk.js"></script></body>') if page else WALK).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html" if page else "text/javascript")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            super().do_GET()

    def do_POST(self):
        said = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        SAID.append(said)
        print("  ", json.dumps(said)[:400], flush=True)
        if "shot" in said:
            path = os.path.join(OUT, "%02d-%s" % (sum("shot" in x for x in SAID), said["shot"]))
            try:  # a slow Mac can miss a picture; that says nothing about the page
                subprocess.run(["xcrun", "simctl", "io", PHONE, "screenshot", path + ".png"], capture_output=True, timeout=120)
            except subprocess.TimeoutExpired:
                print("   (no picture of this one)")
            subprocess.run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", "55", "--resampleWidth", "400", path + ".png", "--out", path + ".jpg"], capture_output=True)
        self.send_response(204)
        self.end_headers()
        if "done" in said:
            END.set()

    def log_message(self, *a):
        pass


def sim(*a, **k):
    return subprocess.run(["xcrun", "simctl", *a], capture_output=True, text=True, timeout=k.get("timeout", 600))


os.makedirs(OUT, exist_ok=True)
phones = json.loads(sim("list", "devices", "available", "-j").stdout)["devices"]
version = lambda r: [int(x) for x in r.split("iOS-")[1].split("-")]
runtime = max((r for r in phones if "iOS-" in r and any("iPhone" in d["name"] for d in phones[r])), key=version)
phone = [d for d in phones[runtime] if "iPhone" in d["name"]][0]
PHONE = phone["udid"]
print("iPhone simulator: %s, iOS %s" % (phone["name"], ".".join(map(str, version(runtime)))), flush=True)
sim("boot", PHONE)
sim("bootstatus", PHONE, "-b", timeout=900)
time.sleep(20)  # the first minute after starting is the slowest
server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
threading.Thread(target=server.serve_forever, daemon=True).start()
url = "http://localhost:%d/h/" % server.server_port
for _ in range(4):
    r = sim("openurl", PHONE, url)
    if r.returncode == 0 and END.wait(90 if not SAID else 1) or SAID:
        break
    time.sleep(10)
END.wait(900)
errors = [x["error"] for x in SAID if "error" in x]
test = next((x for x in SAID if "test" in x), None)
if "--log-pictures" in sys.argv:
    for name in sorted(os.listdir(OUT)):
        if name.endswith(".jpg"):
            data = base64.b64encode(open(os.path.join(OUT, name), "rb").read()).decode()
            for i in range(0, len(data), 6000):
                print("PICTURE %s %s" % (name, data[i:i + 6000]))
print("\nMobile Safari on %s, iOS %s: %s; %d pictures; %d errors" % (phone["name"], ".".join(map(str, version(runtime))), test and test["test"], sum("shot" in x for x in SAID), len(errors)))
for e in errors:
    print("ERROR", e)
sys.exit(0 if END.is_set() and test and not test["bad"] and not errors else 1)
