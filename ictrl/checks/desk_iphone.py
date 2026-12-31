#!/usr/bin/env python3
"""Opens Paper Desk in Mobile Safari on an iPhone simulator (a Mac with Xcode), lets the page test itself,
walks through every screen with the sample pages, and takes a picture of each.   python3 checks/desk_iphone.py OUT-FOLDER
What the page finds decides the result, with every error that it meets or shows on the way. The Mac's pictures don't: on a busy
Mac simctl can take minutes over one, or never answer."""
import base64
import contextlib
import http.server
import json
import mimetypes
import os
import re
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ALL = os.path.join(os.path.dirname(HERE), "all")
OUT = sys.argv[1]
for ext, kind in ((".mjs", "text/javascript"), (".js", "text/javascript"), (".wasm", "application/wasm"), (".webmanifest", "application/manifest+json")):
    mimetypes.add_type(kind, ext)
EARS = """// Runs before the app: whatever goes wrong from the first moment on is told to the Mac, also what the app only shows in a message of its own.
(() => {
  const pause = (ms) => new Promise((y) => setTimeout(y, ms)), told = new Set();
  const send = async (o) => { for (let i = 0; ; i++) try { return await fetch('said', { method: 'POST', body: JSON.stringify(o) }); } catch (e) { if (i > 3) throw e; await pause(1000); } };
  const fail = (e, where = '') => { const t = String(e?.message || e); if (told.has(t)) return Promise.resolve(); told.add(t); return send({ error: t + (where || (e?.sourceURL ? ` (${e.sourceURL.split('/').pop()}:${e.line})` : '')) }).catch(() => {}); };
  addEventListener('error', (e) => { // of the page itself, or of a file or a picture that did not load: the app lets go of its pictures only after it has left their screen
    const at = String(e.target?.src || e.target?.href || '');
    if (at) fail(`${at.startsWith('blob:') ? 'a picture' : at.split('/h/').pop().slice(0, 120)} did not load`, ` (${location.hash || 'at the start'})`); else fail(e.message, ` (${(e.filename || '').split('/').pop()}:${e.lineno})`);
  }, true); addEventListener('unhandledrejection', (e) => fail(e.reason));
  addEventListener('pagehide', () => navigator.sendBeacon('said', JSON.stringify({ note: `the page is being left, or it loads itself again (${location.hash || 'at the start'})` }))); // once the offline copy is there, it answers a reload with the page as it is, without this check: then these are the last words
  for (const k of ['warn', 'error']) { const real = console[k]; console[k] = (...a) => { real.apply(console, a); const e = a.find((x) => x instanceof Error); if (e) fail(e); else send({ note: 'console: ' + a.map(String).join(' ').slice(0, 300) }).catch(() => {}); }; }
  window.walk = { pause, send, fail, told };
})();
"""
WALK = """
const { pause, send, fail, told } = window.walk;
const until = async (f, what) => { for (let i = 0; i < (told.size ? 900 : 3000); i++) { const x = await f(); if (x) return x; await pause(100); } throw new Error('waited too long for ' + what); };
const drawn = async () => { await Promise.race([new Promise((y) => requestAnimationFrame(() => requestAnimationFrame(y))), pause(3000)]); await pause(500); }; // on a slow Mac a picture still showed the screen before
let behind = false;
const shot = async (name) => {
  await drawn();
  if (document.hidden && !behind) { behind = true; await send({ warn: `From the picture of ${name} on, something else lay in front of the page: the pictures may show that` }); }
  const n = Number(await (await send({ shot: name })).text()); for (let i = 0; i < 600; i++) { if (await (await send({ taken: n })).text() === 'yes') return; await pause(500); }
};
const go = async (h) => {
  const name = h.split('--')[0], at = () => document.querySelector(`.view[data-view="${name}"]`), old = location.hash === '#' + h ? null : document.querySelector('.view');
  location.hash = h; await until(() => at() && at() !== old, h); await pause(700);
  if (at().innerText.trim().length < 20) await fail(`${h} is empty`);
  if (document.documentElement.scrollWidth > innerWidth + 1) await fail(`${h} is ${document.documentElement.scrollWidth} wide on ${innerWidth}`);
  await shot(name);
};
(async () => { try {
  await until(() => document.documentElement.dataset.ready, 'the page'); await send({ start: Math.random(), note: navigator.userAgent + ' ' + innerWidth + 'x' + innerHeight }); await shot('empty');
  if (!document.querySelector('.view')) throw new Error('the first screen did not load: ' + document.querySelector('#main').innerText.slice(0, 200));
  const about = await import('./paper/view-about.js'), M = await import('./paper/model.js'), T = await import('./paper/text.js'), store = await import('./paper/store.js');
  const r = await about.runTest((t) => send({ note: t })); await send({ test: r.head, bad: r.bad });
  const read = (re, all) => Number((r.text.match(re) || [0, all])[1]), few = [[read(/reads a letter: ([0-9]+) line/, 13), 13, 'lines'], [read(/details are found: ([0-9]+) bar/, 5), 5, 'private details']].filter(([n, all]) => n < all); // the page's own test lets one of them go missing
  if (few.length) await send({ warn: 'In the sample letter the reader found ' + few.map(([n, all, what]) => `${n} of ${all} ${what}`).join(' and ') });
  document.querySelector('#samples').click(); await until(() => document.querySelector('#clear'), 'the samples'); await until(() => !document.querySelector('dialog'), 'the window to close'); await pause(4500);
  const id = (n) => M.S.docs.find((d) => d.name.startsWith(n)).id; await send({ note: M.S.docs.map((d) => d.kind + ' ' + (d.receipt?.total ?? d.chat?.messages.length ?? d.due?.[0]?.iso ?? '')).join(', ') });
  for (const d of M.S.docs) if (d.receipt?.adds === false) await fail('a sample receipt does not add up: ' + M.linesOf(d).join(' | '));
  const black = Object.assign(document.createElement('canvas'), { width: 60, height: 80 }); black.getContext('2d').fillRect(0, 0, 60, 80); const photo = await new Promise((y) => black.toBlob(y, 'image/jpeg'));
  const c = await M.newCase('Simulator'); await M.logFile(c, new File([photo], 'a.jpg', { type: 'image/jpeg' }), 'a note', ['text']); const wrong = await M.verify(c, M.sealOf(c)); if (wrong.length) throw new Error('evidence: ' + wrong.join('; '));
  for (const h of ['home', 'page--' + id('Rent'), 'chats--' + id('Couch'), 'receipts', 'blackout--' + id('Rent'), 'forms--' + id('Assist'), 'dates', 'compare', 'evidence', 'evidence--Simulator', 'search', 'tool', 'install', 'options', 'help']) { if (h === 'evidence--Simulator') { location.hash = h; await until(() => document.querySelector('main h1')?.textContent === 'Simulator', 'the opened case'); if (!/a note/.test(document.querySelector('#main').textContent)) throw new Error('the case opened without its entry'); await send({ note: 'the case opens with its entry' }); await pause(1500); } await go(h); }
  location.hash = 'blackout--' + id('Rent'); const make = await until(() => document.querySelector('[data-view=blackout] #cover'), 'black out'); make.click(); await until(() => document.querySelector('#clean') || document.querySelector('#leak'), 'the covered copy'); if (document.querySelector('#leak')) throw new Error('leak: ' + document.querySelector('#leak').innerText); await pause(500); await shot('covered');
  const zip = await M.backup(); await store.wipe(); M.S.docs = []; const back = await M.restore(await zip.arrayBuffer()); if (back.docs !== 6 || back.bad) throw new Error('backup: ' + JSON.stringify(back)); await send({ note: 'backup and restore: 6 pages, ' + zip.size + ' bytes' });
  const F = await import('./paper/files.js'), R = await import('./paper/reader.js'), K = await import('./paper/core.js');
  const long = new F.Pdf('long'); for (let i = 1; i <= 43; i++) { if (i > 1) long.page(); long.text(`This is page number ${i} of a long paper, with enough words on it`); } const words = await R.wordsOf(new File([long.data()], 'long.pdf', { type: 'application/pdf' })), nums = words.filter((l) => /page number/.test(l)).length; if (nums !== 43) throw new Error('long PDF: ' + nums + ' pages of 43'); await send({ note: 'a PDF of 43 pages is read whole' });
  const c2 = await M.newCase('Two at once'); await Promise.all(['a', 'b', 'c'].map((n) => M.logFile(c2, new File([n], n + '.txt'), '', []))); const w2 = await M.verify(c2); if (c2.log.length !== 3 || w2.length) throw new Error('log: ' + w2.join('; ')); await send({ note: 'three files logged at once: a whole chain' });
  const deflated = new Uint8Array(await new Response(new Blob(['hello hello hello hello']).stream().pipeThrough(new CompressionStream('deflate-raw'))).arrayBuffer()), kept = F.zip([['a.txt', deflated]]), at = kept.length - 22 - 46 - 5; const v = new DataView(kept.buffer); v.setUint16(at + 10, 8, true); v.setUint32(at + 16, F.crc(F.bytes('hello hello hello hello')), true); v.setUint32(at + 24, 23, true); const opened = await F.openZip(kept); if (new TextDecoder().decode(opened[0][1]) !== 'hello hello hello hello') throw new Error('packed zip'); await send({ note: 'a packed zip opens' });
  location.hash = 'home'; const app = await import('./paper/app.js'); await app.show(); const shown = await until(() => document.querySelectorAll('.list img.thumb').length, 'the small pictures'); await send({ note: shown + ' small pictures, ' + (await store.keys('files')).filter(store.isSmall).length + ' kept' });
  await send({ note: 'can keep the screen on: ' + !!navigator.wakeLock + ', locks: ' + !!navigator.locks + ', offline: ' + ('serviceWorker' in navigator) });
  if ('serviceWorker' in navigator) { const names = await until(async () => { for (const k of await caches.keys()) if (!k.includes('-lib-')) { const n = (await (await caches.open(k)).keys()).length; if (n >= 29) return [k, n]; } return null; }, 'the offline copy'); await send({ note: 'offline copy: ' + names.join(', ') + ' files' }); }
  await send({ done: 1 });
} catch (e) { await fail(e, ' ' + (e.stack || '').slice(0, 300)); await send({ done: 1 }); } })();
"""
SAID, END, SEEN = [], threading.Event(), threading.Event()  # SEEN: Safari has asked for the page
TAKEN, MADE, LOST, ONE = {}, [], [0], threading.Lock()  # numbers of the pictures and whether the page may go on; those that came; seconds lost on them
HEARD = [time.time()]  # when the page last asked or said something
LAST, AGAIN = [b""], [0]  # the picture before, very small; seconds spent on taking pictures again
TRY = [0]  # the number of the newest opening of the page: each opening has an address of its own, and only the newest is answered
STOP = time.time() + 38 * 60  # the job itself is stopped after 45 minutes, without a word about why
left = lambda most: max(1, min(most, STOP - time.time()))


def say(text):
    """One line, in one piece: the page's requests speak at the same time."""
    sys.stdout.write(text + "\n")
    sys.stdout.flush()


def tell(kind, texts):
    """The same on the run's own page at GitHub: a long log is hard to read on a phone."""
    for t in texts[:8] if os.environ.get("GITHUB_ACTIONS") else ():
        say("::%s title=Paper Desk on an iPhone::%s" % (kind, re.sub(r"[%\r\n]", lambda m: "%%%02X" % ord(m[0]), t[:600])))


def stop(why):
    tell("error", [why])
    sys.exit(why)


def quick(limit, *command):
    """Runs a command. Gives back nothing when it went well, and else what went wrong. One that hangs is stopped."""
    with tempfile.TemporaryFile() as said:
        p = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=said)
        try:
            code = p.wait(limit)
        except subprocess.TimeoutExpired:
            p.kill()
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                pass
            return "no answer in %d seconds" % limit
        said.seek(0)
        return "" if code == 0 else " ".join(said.read().decode("utf-8", "replace").split())[-200:] or "it ended with %d" % code


def snap(path, limit):
    """One picture of the simulator. Gives back nothing when it came, and else why not: simctl fails or hangs on a busy Mac."""
    began = time.time()
    why = quick(limit, "xcrun", "simctl", "io", PHONE, "screenshot", path)
    if not why and not (os.path.exists(path) and os.path.getsize(path) > 0):
        why = "simctl wrote no picture"
    if why:
        LOST[0] += time.time() - began
    return why


def small(path):
    """The picture in some twenty thousand plain bytes, or nothing: enough to tell whether two of them show the same screen."""
    if quick(30, "sips", "-s", "format", "bmp", "--resampleWidth", "60", path + ".png", "--out", path + ".bmp"):
        return b""
    with contextlib.suppress(OSError), open(path + ".bmp", "rb") as f:
        return f.read()
    return b""


def alike(a, b):
    """On real Macs one screen taken twice differed by 0.01 at most, also with another minute on its clock. Two screens differed by 0.58 at least."""
    return 0 < len(a) == len(b) and sum(abs(x - y) for x, y in zip(a, b)) < 0.15 * len(a)


def picture(k, path):
    """Two tries for each screen, and none once five minutes were lost on tries that gave nothing: a missing picture says nothing about the page.
    A slow simulator goes on showing the screen before for ten seconds and more: then it is taken again, for a minute at most."""
    try:
        began, why = time.time(), "the simulator was too slow with the ones before"
        while True:
            for limit in (60, 120):  # 25 seconds was the slowest seen here after the first, but others saw two minutes on GitHub's busy Macs
                if LOST[0] < 300:
                    why = snap(path + ".png", limit)
                    if not why:
                        break
            if why:
                break
            at, now = time.time(), small(path)
            if not alike(now, LAST[0]):
                LAST[0] = now
                break
            if at - began > 45 or AGAIN[0] > 240:
                why = "the simulator went on showing the screen before"
                break
            time.sleep(3)
            AGAIN[0] += time.time() - at
        why = why or quick(60, "sips", "-s", "format", "jpeg", "-s", "formatOptions", "55", "--resampleWidth", "400", path + ".png", "--out", path + ".jpg")
        if why:
            say("   (no picture of %s: %s)" % (os.path.basename(path), why))
        else:
            MADE.append(path + ".jpg")
            if time.time() - began > 10:
                say("   (the picture of %s took %d seconds)" % (os.path.basename(path), time.time() - began))
    except Exception as e:
        say("   (no picture of %s: %s)" % (os.path.basename(path), e))
    finally:
        TAKEN[k] = True


class Site(http.server.SimpleHTTPRequestHandler):
    def route(self):
        """The number of the opening that asks (0: none), and the path without that number and without a query."""
        m = re.match(r"/t(\d+)(/.*)", self.path)
        n, path = (int(m[1]), m[2]) if m else (0, self.path)
        return n, path.split("?")[0]

    def answer(self, code, body, kind="text/plain"):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def translate_path(self, path):
        path = re.sub(r"^/t\d+(?=/)", "", path.split("?")[0])
        return os.path.join(ALL, path[3:] if path.startswith("/h/") else path.lstrip("/"))

    def do_GET(self):
        n, path = self.route()
        with ONE:  # together with the choice to open the page again: a tab is either the newest, or it gets nothing
            live = n > 0 and n == TRY[0]
            if live:
                HEARD[0] = time.time()
            if live and self.path.endswith("/h/"):
                SEEN.set()
        if n and not live:
            self.answer(410, b"An earlier opening of this page. The newest one is being tested.")
        elif live and path in PAGES and "?" not in self.path:  # the offline copy asks with ?v= and compares fingerprints: it gets the page as it is
            self.answer(200, PAGES[path].encode(), "text/html" if path == "/h/" else "text/javascript")
        else:
            super().do_GET()

    def do_POST(self):
        n, _ = self.route()
        said = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if n != TRY[0]:  # an earlier opening has no say
            return self.answer(410, b"")
        HEARD[0], answer = time.time(), b""
        if "taken" in said:
            answer = b"yes" if TAKEN.get(said["taken"], True) else b"no"
        else:
            SAID.append(said)
            say("   " + json.dumps(said)[:400])
        if "shot" in said:  # answered at once, the picture is taken beside it: Safari gives up on a request after 60 seconds without a word
            with ONE:
                k = len(TAKEN) + 1
                TAKEN[k] = False
            answer = str(k).encode()
            threading.Thread(target=picture, args=(k, os.path.join(OUT, "%02d-%s" % (k, re.sub(r"\W", "", str(said["shot"]))[:40]))), daemon=True).start()
        self.answer(200, answer)
        if "done" in said:
            END.set()

    def log_message(self, *a):
        pass


class Server(http.server.ThreadingHTTPServer):
    request_queue_size = 64  # the page asks for some thirty files at once

    def handle_error(self, request, client_address):
        if isinstance(sys.exc_info()[1], ConnectionError):  # Safari let go of a request: one line, not a page of traceback
            say("   (Safari let go of a request: %s)" % sys.exc_info()[1])
        else:
            super().handle_error(request, client_address)


def sim(*a, most=300):
    try:
        return subprocess.run(["xcrun", "simctl", *a], capture_output=True, text=True, timeout=left(most))
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(a, 124, "", "simctl %s didn't answer in %d seconds" % (a[0], most))
    except FileNotFoundError:
        stop("This needs a Mac with Xcode: there is no xcrun here")


with open(os.path.join(ALL, "index.html"), encoding="utf-8") as f:
    index = f.read()
if index.count("<head>") != 1 or index.count("</body>") != 1:
    stop("index.html needs one <head> and one </body>: that is where this check adds itself")
PAGES = {"/h/": index.replace("<head>", '<head><script src="ears.js"></script>').replace("</body>", '<script type="module" src="walk.js"></script></body>'), "/h/ears.js": EARS, "/h/walk.js": WALK}
os.makedirs(OUT, exist_ok=True)
for _ in range(3):
    r = sim("list", "devices", "available", "-j")
    if r.returncode == 0:
        break
else:
    stop("The Mac's simulators can't be listed: " + r.stderr[:300])
try:  # the newest iOS that has a plain Pro, and the newest of those: not whichever iPhone comes first in the list, which could be a folding one
    phones = json.loads(r.stdout)["devices"]
    found = [([int(x) for x in re.findall(r"\d+", name.split("iOS-")[1])], int((re.findall(r"\d+", d["name"]) or [0])[0]), d) for name in phones if "iOS-" in name for d in phones[name] if "iPhone" in d["name"]]
    when, _, phone = max([x for x in found if re.fullmatch(r"iPhone \d+ Pro", x[2]["name"])] or found, key=lambda x: x[:2])
except (ValueError, KeyError, TypeError):
    stop("This Mac has no iPhone simulator to use: " + r.stdout[:300])
PHONE, when = phone["udid"], ".".join(map(str, when))
print("iPhone simulator: %s, iOS %s" % (phone["name"], when), flush=True)
start = time.time()
sim("boot", PHONE)
r = sim("bootstatus", PHONE, "-b", most=480)  # seen to wait for ever on iOS 26, with the phone long started: the pictures below tell too
if r.returncode:
    print("The simulator didn't say that it had started: " + (r.stderr or r.stdout).strip()[-300:], flush=True)
began, awake, took = time.time(), False, []
while not awake and len(took) < 3 and time.time() - began < left(300):  # the first picture after starting is the slow one (18 and 30 seconds on two Macs, over 60 on a third): have it before the page opens
    at = time.time()
    why = snap(os.path.join(OUT, "awake.png"), 60 if took else 180)
    took.append("%d s%s" % (time.time() - at, " (%s)" % why[-70:] if why else ""))
    awake = not why and time.time() - at < 10
    if not awake:
        time.sleep(5)
LOST[0], LAST[0] = 0, small(os.path.join(OUT, "awake"))  # the first picture of the page mustn't be one of the phone's own first screen
print("The simulator started in %d seconds and %s after %d more. Its first pictures took: %s" % (began - start, "was awake" if awake else "was still slow", time.time() - began, ", ".join(took)), flush=True)
server = Server(("127.0.0.1", 0), Site)
threading.Thread(target=server.serve_forever, daemon=True).start()
for opened in range(1, 5):  # again only while Safari hasn't asked for the page. Each opening has its own address and only the newest is answered: a late first tab can't walk beside a second
    with ONE:
        if SEEN.is_set():
            break
        TRY[0] = opened
    at = time.time()
    r = sim("openurl", PHONE, "http://localhost:%d/t%d/h/" % (server.server_port, opened), most=300)
    say("Safari was told to open the page: %s, %d seconds" % ("done" if r.returncode == 0 else r.stderr.strip()[-200:] or "it ended with %d" % r.returncode, time.time() - at))
    if SEEN.wait(left(180 if r.returncode == 0 else 90 if r.returncode == 124 else 10)):
        break
    say("Safari hasn't asked for the page")
QUIET, end = 600, time.time() + max(60, left(3600))  # the page's longest silence is five minutes. One that crashed says nothing more: no need to wait for it until the end
while SEEN.is_set() and not END.wait(2) and time.time() < end and time.time() - HEARD[0] < QUIET:
    pass
errors = [x["error"] for x in SAID if "error" in x] + [x["note"] for x in SAID if x.get("note", "").startswith("FAIL")]
if not END.is_set():
    why = "Safari never asked for the page" if not SEEN.is_set() else "the page stopped answering: it hangs, crashed or was left" if time.time() - HEARD[0] >= QUIET else "the page did not finish in time"
    errors.append(why + ". The last it said: " + (json.dumps(SAID[-1])[:200] if SAID else "nothing"))
starts = len({x["start"] for x in SAID if "start" in x})
if starts > 1:
    errors.append("the page started %d times: it crashed or loaded itself again" % starts)
test = next((x for x in SAID if "test" in x), None)
if "--log-pictures" in sys.argv:
    for path in sorted(MADE):
        data = base64.b64encode(open(path, "rb").read()).decode()
        for i in range(0, len(data), 6000):
            print("PICTURE %s %s" % (os.path.basename(path), data[i:i + 6000]))
good = END.is_set() and test and not test["bad"] and not errors
if not good and not errors:
    errors.append("the page's own test says: " + test["test"] if test else "the page's own test did not run")
warnings = [x["warn"] for x in SAID if "warn" in x]
if len(MADE) < len(TAKEN):
    warnings.append("The simulator gave %d of %d pictures. The page's own checks don't depend on them." % (len(MADE), len(TAKEN)))
result = "Mobile Safari on %s, iOS %s: %s; %d of %d pictures; %d errors" % (phone["name"], when, test and test["test"], len(MADE), len(TAKEN), len(errors))
print("\n" + result)
for kind, texts in (("WARNING", warnings), ("ERROR", errors)):
    for t in texts:
        print(kind, t)
tell("warning", warnings)
tell("error", errors)
if os.environ.get("GITHUB_ACTIONS"):
    with contextlib.suppress(KeyError, OSError), open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
        f.write("### %s\n\n%s\n\n%s" % ("Paper Desk works on the iPhone" if good else "Paper Desk failed on the iPhone", result, "".join("- %s: `%s`\n" % (k, " ".join(t[:600].replace("`", "'").split())) for k, ts in (("Error", errors), ("Warning", warnings)) for t in ts)))
sys.exit(0 if good else 1)
