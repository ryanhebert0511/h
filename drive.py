"""Runs OCR Plus in Mobile Safari on a simulated iPhone, with a helper the test server adds to the page. Everything in it is made up."""
import glob, http.server, json, os, re, shutil, ssl, subprocess, sys, threading, time, traceback, urllib.request
OUT = "out"; os.makedirs(OUT, exist_ok=True)
log = open(OUT + "/log.txt", "a", buffering=1)
def say(*a):
    t = " ".join(str(x) for x in a); print(t, flush=True); log.write(t + "\n")
def sh(c, t=600):
    r = subprocess.run(c, shell=True, capture_output=True, text=True, timeout=t); return (r.stdout + r.stderr).strip()
WANT, LIVE, PARTS = os.environ.get("WANT_OS", "27"), os.environ.get("LIVE", ""), (os.environ.get("PARTS") or "all").split()
part = lambda p: "all" in PARTS or p in PARTS

# ------------------------------------------------ the phone
FAKE = os.environ.get("FAKE")
if FAKE:
    real = sh
    def sh(c, t=600):
        if "simctl list" in c: return '{"devices":{"com.apple.CoreSimulator.SimRuntime.iOS-27-2":[{"name":"iPhone 18 Pro","udid":"X"}]}}'
        if "openurl" in c: subprocess.Popen(["node", "fake.mjs", re.search(r"'(.*)'", c)[1], FAKE], stdout=open(OUT + "/fake.txt", "w"), stderr=subprocess.STDOUT); return ""
        return "" if re.match("xcrun|sips", c) else real(c, t)
dev = json.loads(sh("xcrun simctl list devices available -j"))["devices"]
pick = sorted(((tuple(int(x) for x in re.findall(r"\d+", k.split("iOS-")[1])), d["name"], d["udid"]) for k, v in dev.items() if ".iOS-" in k for d in v if re.fullmatch(r"iPhone \d+ Pro", d["name"])), reverse=True)
pick = [p for p in pick if ".".join(map(str, p[0])).startswith(WANT)] or pick
(ver, name, udid) = pick[0]; say("PHONE", name, "iOS", ".".join(map(str, ver)), udid)
say(sh(f"xcrun simctl boot {udid}")); say(sh(f"xcrun simctl bootstatus {udid} -b", 900)[-200:])
def shot(n):
    try: sh(f"xcrun simctl io {udid} screenshot {OUT}/{n}.png", 90); sh(f"sips -Z 1100 {OUT}/{n}.png", 60)
    except subprocess.TimeoutExpired: say("      no picture of", n, "(the Mac was busy)")

# ------------------------------------------------ how much room Safari's parts take, and what iOS says when it closes one
memo = open(OUT + "/mem.txt", "w", buffering=1)
def mark(t): memo.write(time.strftime("%H:%M:%S ") + "== " + t + "\n")
if os.uname().sysname == "Darwin" and not FAKE:
    weblog = open(OUT + "/weblog.txt", "w")
    subprocess.Popen(["xcrun", "simctl", "spawn", udid, "log", "stream", "--style", "compact", "--predicate", '(process == "MobileSafari" OR process BEGINSWITH "com.apple.WebKit" OR process == "SpringBoard") AND (eventMessage CONTAINS[c] "reload" OR eventMessage CONTAINS[c] "MainFrameLoad" OR eventMessage CONTAINS[c] "crash" OR eventMessage CONTAINS[c] "unresponsive" OR eventMessage CONTAINS[c] "didBecomeInvalid" OR eventMessage CONTAINS[c] "navigat" OR eventMessage CONTAINS[c] "suspend" OR eventMessage CONTAINS[c] "lock screen" OR eventMessage CONTAINS[c] "backlight" OR category == "Loading" OR category == "PageLoading")'], stdout=weblog, stderr=weblog)
    def sizes():
        while True:
            try: memo.write(time.strftime("%H:%M:%S ") + "  ".join(f"{os.path.basename(c)[:34]}#{p} {int(r) // 1024} MB" for p, r, c in (x.split(None, 2) for x in sh("ps -axo pid=,rss=,comm= | grep -i 'WebKit\\|MobileSafari' | grep -v grep", 20).splitlines())) + "\n")
            except Exception as e: memo.write(str(e)[:80] + "\n")
            try: memo.write(time.strftime("%H:%M:%S ") + "the Mac: " + sh("sysctl -n vm.loadavg; ps -Aro %cpu=,rss=,comm= | head -5 | awk '{n=split($3,a,\"/\"); printf \"%s%% %dMB %s | \", $1, $2/1024, a[n]}'; memory_pressure | tail -1", 20).replace("\n", " ") + "\n")
            except Exception as e: memo.write(str(e)[:80] + "\n")
            time.sleep(4)
    threading.Thread(target=sizes, daemon=True).start()
    def settle(most):                       # a phone that was just made builds its wallpapers and widgets for minutes and leaves nothing for anyone else: wait until that is over
        t, calm = time.time(), 0; cores = os.cpu_count() or 3
        while time.time() - t < most and calm < 5: calm = calm + 1 if float(sh("sysctl -n vm.loadavg").split()[1]) < cores * 0.9 else 0; time.sleep(6)
        say(f"the phone was left alone for {time.time() - t:.0f}s, load now {sh('sysctl -n vm.loadavg')} on {cores} cores")
    if os.environ.get("SETTLE"): settle(int(os.environ["SETTLE"]))

# ------------------------------------------------ the site, over https with a certificate the phone trusts
net = {"up": True}
import hashlib
AGENT_TAG = b'<script type="module" src="__agent.js"></script></body>'
if not LIVE:
    _ix = open("site/index.html", "rb").read(); PRINTS = [hashlib.sha256(x).hexdigest().encode() for x in (_ix, _ix.replace(b"</body>", AGENT_TAG))]; assert PRINTS[0] in open("site/sw.js", "rb").read()
    sh("openssl req -x509 -newkey rsa:2048 -nodes -days 30 -keyout ca.key -out ca.pem -subj '/CN=OCR Plus test' -addext 'basicConstraints=critical,CA:TRUE' -addext 'keyUsage=critical,keyCertSign'")
    open("leaf.ext", "w").write("subjectAltName=DNS:localhost\nextendedKeyUsage=serverAuth\nbasicConstraints=CA:FALSE\n")
    sh("openssl req -newkey rsa:2048 -nodes -keyout leaf.key -out leaf.csr -subj '/CN=localhost' && openssl x509 -req -in leaf.csr -CA ca.pem -CAkey ca.key -CAcreateserial -days 30 -extfile leaf.ext -out leaf.pem")
    say("trust", sh(f"xcrun simctl keychain {udid} add-root-cert ca.pem") or "ok")
    TYPES = {".html": "text/html", ".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css", ".woff2": "font/woff2", ".wasm": "application/wasm", ".json": "application/json", ".webmanifest": "application/manifest+json", ".png": "image/png", ".txt": "text/plain", ".py": "text/plain", ".zip": "application/zip", ".gz": "application/gzip"}
    class H(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        def do_GET(self):
            if special(self): return
            p = "site" + self.path.split("?")[0].replace("/h/ocr", "", 1); p += "index.html" if p.endswith("/") else ""
            ok = net["up"] and os.path.isfile(p) and ".." not in p; b = open(p, "rb").read() if ok else b""
            if ok and p.endswith("/index.html"): b = b.replace(b"</body>", AGENT_TAG)
            if ok and p.endswith("/sw.js"): b = b.replace(*PRINTS)      # the page carries the helper here, so its fingerprint is another one
            self.send_response(200 if ok else 503 if not net["up"] else 404); self.send_header("content-type", TYPES.get(os.path.splitext(p)[1], "application/octet-stream")); self.send_header("content-length", str(len(b))); self.send_header("cache-control", "max-age=600"); self.end_headers()
            try: self.wfile.write(b)
            except OSError: pass
        def log_message(self, *a): pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8443), H); c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); c.load_cert_chain("leaf.pem", "leaf.key"); srv.socket = c.wrap_socket(srv.socket, server_side=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = LIVE or "https://localhost:8443/h/ocr/"

# ------------------------------------------------ the driver: the page asks this server what to do next and tells it what came of it
import queue
todo, hello, results = queue.Queue(), queue.Queue(), {}
now, code, num, ev = {"me": ""}, {}, 0, threading.Condition()
AGENT = """
const post = (what, body) => fetch('__' + what, { method: 'POST', body: JSON.stringify(body), cache: 'no-store' });
const me = Math.random().toString(36).slice(2), tell = (w) => { try { navigator.sendBeacon('__note', JSON.stringify(new Date().toISOString().slice(11, 23) + ' ' + w)); } catch {} };
for (const [o, e] of [[window, 'pagehide'], [window, 'pageshow'], [window, 'beforeunload'], [document, 'visibilitychange'], [document, 'freeze'], [document, 'resume'], [window, 'offline'], [window, 'online'], [window, 'blur'], [window, 'focus']]) o.addEventListener(e, (x) => tell(me + ' ' + e + ' ' + document.visibilityState + ' ' + (x.persisted ?? '')), true);
window.navigation?.addEventListener('navigate', (e) => tell(me + ' navigate ' + e.navigationType + ', by the person: ' + e.userInitiated + ', only the #: ' + e.hashChange + ', ' + String(new Error().stack).split(String.fromCharCode(10)).join(' < ').slice(0, 300)));
setInterval(async () => { const s = globalThis.__D?.state ? JSON.stringify(globalThis.__D.state()) : ''; try { const r = await fetch('__alive', { method: 'POST', body: JSON.stringify(s), cache: 'no-store' }); if ((await r.json()).ping) globalThis.__D?.ping(); } catch {} }, 10000);
let last = performance.now(); setInterval(() => { const t = performance.now(); if (t - last > 4000) tell(me + ' stood still for ' + Math.round((t - last) / 1000) + 's'); last = t; }, 1000);
await post('hello', { me, at: location.href });
for (;;) {
  let c; try { c = await (await fetch('__next?' + me + Date.now(), { cache: 'no-store' })).json(); } catch { await new Promise((k) => setTimeout(k, 500)); continue; }
  if (!c.n) continue;
  let r; try { const m = await import('./__cmd/' + c.n + '.js'); r = { ok: (await m.default(...c.args)) ?? null }; } catch (e) { r = { bad: String(e) + ' ' + String(e && e.stack || '').slice(0, 500) }; }
  await post('done', { n: c.n, ...r });
}
"""
def reply(h, body, kind="application/json"):
    b = body.encode(); h.send_response(200); h.send_header("content-type", kind); h.send_header("content-length", str(len(b))); h.send_header("cache-control", "no-store"); h.end_headers(); h.wfile.write(b)
def special(h):
    p = h.path.split("?")[0].replace("/h/ocr/", "", 1)
    alive["at"] = time.time()
    if p == "__agent.js": reply(h, AGENT, "text/javascript"); return True
    if p.startswith("__cmd/"): reply(h, code[int(p[6:-3])][0], "text/javascript"); return True
    if p.startswith("__fix/"):
        b = open("fix/" + os.path.basename(p), "rb").read(); h.send_response(200); h.send_header("content-length", str(len(b))); h.send_header("cache-control", "no-store"); h.end_headers(); h.wfile.write(b); return True
    if p == "__next":
        me, end, n = h.path.split("?")[1][:-13], time.time() + 20, 0
        while time.time() < end and now["me"] == me and not n:
            try: n = todo.get(timeout=0.25)
            except queue.Empty: pass
        if n and now["me"] != me: todo.put(n); n = 0      # that page is gone: the next one gets it
        try: reply(h, json.dumps({"n": n, "args": code[n][1] if n else []}))
        except OSError:
            if n: todo.put(n)
        return True
def do_POST(h):
    d = json.loads(h.rfile.read(int(h.headers.get("content-length") or 0)) or b"{}"); alive["at"] = time.time()
    if h.path.endswith("__alive"):                            # a sign of life every ten seconds, on the debug build with what the page is waiting for
        alive["same"] = alive.get("same", 0) + 1 if d == alive.get("dbg") or re.sub(r'",\d+\]', '"]', str(d)) == re.sub(r'",\d+\]', '"]', str(alive.get("dbg"))) else 0; alive["dbg"] = d
        try: s = json.loads(d) if d else {}
        except ValueError: s = {}
        if s.get("busy") and alive["same"] >= 7 and alive.get("seen") != s["log"][-1:]: alive["seen"] = s["log"][-1:]; threading.Thread(target=look_at, args=(d,), daemon=True).start(); alive["ping"] = True
        return reply(h, json.dumps({"ping": alive.pop("ping", False)}))
    reply(h, "{}")
    if h.path.endswith("__note"):
        mark("page: " + str(d))
        if "HUNG" in str(d): say("      THE WATCH:", str(d)[:2600])
        return
    if h.path.endswith("__hello"): now["me"] = d["me"]; hello.put(d)
    else:
        with ev: results[d["n"]] = d; ev.notify_all()
H.do_POST = do_POST
class Reopened(RuntimeError): pass
looks = 0
def look_at(d):                                           # busy, and nothing has moved for more than a minute: what does it wait for, and what do its threads do?
    global looks
    looks += 1; k = looks; say(f"      NOTHING MOVES for 70s, load {sh('sysctl -n vm.loadavg')}; it waits for:", d[:2600])
    for p in sh("pgrep -f 'com.apple.WebKit.WebContent'").split()[:3] + sh("pgrep -f 'com.apple.WebKit.GPU'").split()[:1]: open(f"{OUT}/stack_{k}_{p}.txt", "w").write(sh(f"sample {p} 3 2>/dev/null", 90))
    time.sleep(22); say("      after a knock on Python's door:", str(alive.get("dbg", ""))[-900:])
class Stood(RuntimeError): pass
alive = {"at": time.time()}
def afresh():                                             # Safari is closed and opened again, like a person would do it
    global started
    say("      Safari is closed and opened again", sh(f"xcrun simctl terminate {udid} com.apple.mobilesafari", 120)); time.sleep(5); started = False; now["me"] = ""
    while not hello.empty(): hello.get()
    while not todo.empty(): todo.get()
    go()
filters = 0
def by_safari():                                          # Safari opens its pages again by itself when iOS changes the phone's web content filter; a phone that was just made does that once, some ten minutes after it started
    global filters
    time.sleep(3); k = filters
    try: k = open(OUT + "/weblog.txt", errors="replace").read().count("Reloading non-hibernated tabs due to web content filter change")
    except OSError: pass
    yes, filters = k > filters, k; return yes
def run(src, args, t=900):
    global num
    num += 1; n = num; code[n] = (src, args); todo.put(n); end = time.time() + t
    with ev:
        while n not in results:
            ev.wait(1)
            if not hello.empty() and not quiet_: raise Reopened("the phone closed the page and opened it again")
            if time.time() - alive["at"] > 240 and not quiet_ and not FAKE: raise Stood(f"the page gave no sign of life for 240s; load {sh('sysctl -n vm.loadavg')}, {sh('memory_pressure | tail -1')}")
            if time.time() >= end: raise RuntimeError(f"no answer after {t}s")
        r = results.pop(n)
    if "bad" in r: raise RuntimeError(r["bad"][:900])
    return r["ok"]
quiet_ = False
def send(c, *a):                                          # something after which the page goes away: its answer may get lost with it, so nobody waits for one
    global num
    num += 1; code[num] = ("export default async function () {" + c + "\n}", list(a)); todo.put(num)
def js(c, *a): return run("export default async function () {" + c + "\n}", list(a), 120)
def wait(c, *a): return run("export default async function () { const a = [...arguments];" + c + "\n}", list(a))
bad, n = [], 0
def check(what, ok, more=""):
    global n; n += 1; say("ok  " if ok else "BAD ", what, "" if ok else str(more)[:900]); mark(what[:90])
    if not ok: bad.append(what)
started = False
def go(h=""):
    global started
    if not started:
        for k in range(8):
            say("open", sh(f"xcrun simctl openurl {udid} '{BASE + h}'", 120) or "ok")
            try: say("hello", hello.get(timeout=90)); started = True; break
            except queue.Empty: shot(f"00_open_{k}")
        if not started: raise SystemExit("the page never answered")
    else:
        while not hello.empty(): hello.get()
        send("const h = arguments[0]; setTimeout(() => { history.replaceState(null, '', location.pathname + h); location.reload(); }, 50);", h); hello.get(timeout=180)
    ready()
def ready():
    for _ in range(120):
        if js("return !!window.ocr"): break
        time.sleep(0.5)
    js("""window.__bad = []; addEventListener('error', (e) => __bad.push(e.message)); addEventListener('unhandledrejection', (e) => __bad.push(String(e.reason && e.reason.message || e.reason)));
      window.__idle = async () => { await new Promise((k) => setTimeout(k, 60)); for (;;) { if (!ocr.S.busy && !ocr.S.adding) { await new Promise((k) => setTimeout(k, 120)); if (!ocr.S.busy && !ocr.S.adding) return; } await new Promise((k) => setTimeout(k, 100)); } };""")
KIND = {".mp4": "video/mp4", ".mov": "video/quicktime", ".png": "image/png", ".pdf": "application/pdf", ".wav": "audio/wav", ".html": "text/html", ".txt": "text/plain", ".zip": "application/zip", ".db": "", ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}
def add(*fs, tag="", kind=""):
    had = js("return ocr.S.files.map((f) => f.id)")
    for go_ in range(3):
        try: return add_(*fs, tag=tag, kind=kind)
        except Reopened:
            if go_ == 2 or not by_safari(): raise
            while not hello.empty(): hello.get()
            ready(); s = wait("for (let i = 0; i < 200 && !document.querySelector('#nav a'); i++) await new Promise((k) => setTimeout(k, 100)); await new Promise((k) => setTimeout(k, 500)); return { files: ocr.S.files.map((f) => [f.id, f.name]), problems: ocr.S.problems, said: document.querySelector('#toast')?.innerText || '' }"); names = [x[1] for x in s["files"]]; left = [f for f in fs if f not in names]; shot("z_reopened")
            check(f"iOS changed its web content filter, so Safari opened the page again while {' and '.join(fs)} was read: what was there is kept ({len(had)} files), and it says what is missing", set(had) <= {x[0] for x in s["files"]} and set(left) <= {p["file"] for p in s["problems"]} and (not left or "closed before" in s["said"]), [had, s]); say("      the page says:", s["said"]); fs = left or fs
def add_(*fs, tag="", kind=""):
    t = time.time(); mark("adding " + " ".join(fs))
    r = wait("const fs = []; for (const [n, t] of a[0]) fs.push(new File([await (await fetch('__fix/' + n, { cache: 'no-store' })).arrayBuffer()], n, { type: t, lastModified: Date.now() })); if (a[1]) fs.forEach((f) => { f[a[1]] = true; }); await ocr.read(fs); await __idle(); return { problems: ocr.S.problems, files: ocr.S.files.slice(0, a[0].length).map((f) => [f.kind, f.name, f.lines, f.messages, f.id]) };", [[f, kind or KIND[os.path.splitext(f)[1]]] for f in fs], tag)
    r["secs"] = round(time.time() - t); return r
quiet_ = False; stood = 0
def guard(f, twice=True):
    try: f()
    except Exception as e:
        if isinstance(e, Reopened) and twice and by_safari():
            say("      iOS changed its web content filter and Safari opened the page again: the step", f.__name__, "starts over")
            while not hello.empty(): hello.get()
            ready(); return guard(f, False)
        if isinstance(e, Stood):                          # once it can be the overloaded Mac, twice it is the page
            global stood
            stood += 1; say("STOOD STILL in the step", f.__name__, "-", e); shot(f"stood_{stood}"); say(sh("for p in $(pgrep -f 'com.apple.WebKit.(WebContent|GPU)'); do echo \"== $p\"; sample $p 2 2>/dev/null | grep -v '^$' | head -45; done", 90)[:7000]); afresh()
            if twice: return guard(f, False)
        again = not hello.empty()
        check(f.__name__ + " ran to the end", False, str(e)[:700] or traceback.format_exc()[-500:])
        if again:
            try: go()
            except Exception as e2: say("      could not go on:", e2)
low = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
def text(sel="#main"): return js("const n = document.querySelector(arguments[0]); return n ? n.innerText : ''", sel)
SCREENS = ["today", "chats", "people", "plans", "insights", "search", "more", "connect", "tools", "files", "settings", "backup", "install", "guide", "check"]

def start():
    go(); say("version", js("return ocr.version")); shot("01_welcome")
    say("CAN", js("""return JSON.stringify({ ua: navigator.userAgent, secure: isSecureContext, folder: 'webkitdirectory' in document.createElement('input'), share: !!navigator.canShare && navigator.canShare({ files: [new File(['x'], 'a.txt', { type: 'text/plain' })] }), badge: 'setAppBadge' in navigator, clip: !!(navigator.clipboard && navigator.clipboard.read), wake: !!navigator.wakeLock, mic: !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia), rec: typeof MediaRecorder !== 'undefined' && ['audio/mp4', 'audio/webm;codecs=opus'].map((t) => MediaRecorder.isTypeSupported(t)), key: typeof PublicKeyCredential !== 'undefined', speak: 'speechSynthesis' in window, size: [innerWidth, innerHeight, devicePixelRatio], cores: navigator.hardwareConcurrency })"""))
    check("the page is a secure one", js("return isSecureContext"))
def pictures():
    r = add("chat.png"); check(f"a screenshot is read, {r['secs']}s", all(p.get("same") for p in r["problems"]), r)
    r = add("live.txt", "message_1.html", "sms.db"); check(f"a log, a web page and a message database are read, {r['secs']}s", not r["problems"] and js("return ocr.S.last.result.chats.length") >= 4, r)
    r = add("facebook-big.zip"); check(f"a Facebook zip with 598 chats is read, {r['secs']}s", js("return ocr.S.last.result.chats.length") > 590, r)
    t = time.time(); r = add("demo.txt"); check(f"a small log on top of it, {r['secs']}s", not r["problems"], r)
    js("location.hash = '#today'"); time.sleep(1); shot("02_today_big"); check("the big list is on screen", js("return document.querySelectorAll('.slip').length") >= 40)
def videos():
    T = json.load(open("fix/truth.json"))
    for f, k, least in [("slides.mp4", "slides.mp4", 16), ("slides_hevc.mov", "slides.mp4", 16), ("captions.mp4", "captions.mp4", 10), ("article.mp4", "article.mp4", 19), ("camera.mp4", "camera.mp4", 5)]:
        r = add(f); got = low(js("const v = ocr.S.last.result.videos.find((x) => x.file === arguments[0]); return v ? v.lines.map((x) => x.text).join(' ') : ''", f)); hit = sum(low(x) in got for x in T[k]); check(f"{f}: {hit} of {len(T[k])} lines, {r['secs']}s", hit >= least, [r, got[:200]])
        if f == "captions.mp4": js("window.__hits = 0; window.__tap = setInterval(() => { const v = document.querySelector('video.peek'); if (!v || !v.src || !v.currentTime || __hits >= 3) return; if (__hits++ % 2) v.load(); else v.dispatchEvent(new Event('error')); }, 2500)")
        if f == "article.mp4": n_ = js("clearInterval(window.__tap); return window.__hits || 0"); check(f"and that although its player was closed {n_} times in the middle", n_ > 0)
    r = add("rec_chat.mov", "broken.mov"); m = js("return ocr.S.last.result.chats.filter((c) => c.files.includes('rec_chat.mov')).flatMap((c) => c.messages).filter((m) => m.side !== 'SYSTEM').length"); check(f"a chat recording becomes a chat, {m} of 28 messages, {r['secs']}s", m >= 27, r); check("a broken video says why", any("open that video" in p["why"] for p in r["problems"]), r["problems"]); shot("03_after_video")
def papers():
    for f, want in [("bill.pdf", ""), ("letter.docx", ""), ("scan.pdf", ""), ("scan_g4.pdf", ""), ("scan_jp2.pdf", "")]:
        r = add(f, tag="asPaper"); time.sleep(0.4); w = text(); check(f"{f} gives its words, {r['secs']}s", r["files"][0][0] == "paper" and r["files"][0][2] > 1 and not r["problems"], r); say("     ", " / ".join(w.split("\n")[2:9])[:200])
    shot("04_paper")
def voice():
    r = add("silent.mp4", tag="asSound", kind="audio/mp4"); check("a silent recording says so", any(re.search("silent|no sound", p["why"], re.I) for p in r["problems"]), r)
    for f, k in [("jfk.wav", "audio/wav"), ("voice.mp4", "audio/mp4")]:
        r = add(f, tag="asSound", kind=k); time.sleep(0.4); w = text(); check(f"speech from {f}, {r['secs']}s", "ask not what your country can do for you" in w.lower(), [r, w[:300]])
    shot("05_voice")
def keeps():
    a = js("return [ocr.S.files.length, ocr.S.last.result.chats.length]"); time.sleep(1); t = time.time(); go(); wait("while (!ocr.S.last) await new Promise((k) => setTimeout(k, 50));"); check(f"a reload brings it all back, {time.time() - t:.1f}s", js("return [ocr.S.files.length, ocr.S.last.result.chats.length]") == a, a)
def offline():
    for _ in range(60):
        if js("return !!navigator.serviceWorker.controller"): break
        time.sleep(1)
    k = wait("return (await caches.keys())"); check("its parts are saved for offline use", len(k) >= 2, k)
    if LIVE: return
    net["up"] = False
    try:
        go("#guide"); time.sleep(1); check("with no signal it opens", "Questions" in text(), text()[:200]); r = add("dark.png"); check(f"and still reads a screenshot, {r['secs']}s", r["files"][0][0] == "chat", r)
    finally: net["up"] = True
def dump():
    """How a video opens on a phone that has just started, and the very pictures Safari hands over."""
    for f in ("slides.mp4", "slides.mp4", "slides_hevc.mov"):
        r = wait("""const b = await (await fetch('__fix/' + a[0])).arrayBuffer(), url = URL.createObjectURL(new File([b], a[0], { type: a[1] })), v = document.createElement('video'), out = []; const t0 = performance.now(), at = () => Math.round(performance.now() - t0);
          v.muted = v.playsInline = true; v.setAttribute('playsinline', ''); v.preload = 'auto'; v.className = 'peek'; for (const e of ['loadstart', 'loadedmetadata', 'loadeddata', 'canplay', 'error', 'stalled', 'suspend', 'playing', 'seeked']) v.addEventListener(e, () => out.push(e + ' ' + at() + (v.error ? ' ' + v.error.code + ' ' + v.error.message : ''))); document.body.append(v); v.src = url; v.play().catch((e) => out.push('play ' + e.name + ' ' + at()));
          for (let i = 0; i < 600 && v.readyState < 2 && !v.error; i++) await new Promise((k) => setTimeout(k, 100)); return out;""", f, KIND[os.path.splitext(f)[1]]); say("OPEN", f, r)
    for f in ("slides.mp4", "slides_hevc.mov"):
        r = wait("""const b = await (await fetch('__fix/' + a[0])).arrayBuffer(), v = document.createElement('video'); v.muted = v.playsInline = true; v.className = 'peek'; v.setAttribute('playsinline', ''); document.body.append(v); v.src = URL.createObjectURL(new File([b], a[0], { type: a[1] })); await v.play(); v.pause();
          await new Promise((k) => { v.addEventListener('seeked', k, { once: true }); v.currentTime = 5.02; }); await new Promise((k) => setTimeout(k, 300)); const c = document.createElement('canvas'); c.width = v.videoWidth; c.height = v.videoHeight; const g = c.getContext('2d', { willReadFrequently: true }); g.drawImage(v, 0, 0); const d = c.toDataURL('image/png'); return [c.width, c.height, d];""", f, KIND[os.path.splitext(f)[1]])
        import base64; open(f"{OUT}/frame_{f}.png", "wb").write(base64.b64decode(r[2].split(",")[1])); say("FRAME", f, r[0], r[1])
def screens():
    for s in SCREENS:
        js("location.hash = '#' + arguments[0]", s); time.sleep(0.7); w = js("return [document.documentElement.scrollWidth, innerWidth, document.querySelector('#main').innerText.length, /This screen hit a problem/.test(document.querySelector('#main').innerText)]")
        check(f"{s} fits and shows", w[0] <= w[1] and w[2] > 20 and not w[3], w); shot("s_" + s)
def passcode():
    r = wait("const db = await import(document.querySelector('script[src*=main]').src.replace('main.js', 'db.js')); await db.lockWith('blue heron'); return db.hasLock()"); go(); time.sleep(1); check("with a passcode it asks first", "locked" in text().lower(), text()[:120]); shot("06_locked")
    js("const i = document.querySelector('#locked input'); i.value = 'blue heron'; i.form.requestSubmit()"); wait("for (let i = 0; i < 300 && !ocr.S.files.length; i++) await new Promise((k) => setTimeout(k, 100));"); check("the right one opens it", js("return ocr.S.files.length > 0"))
def selfcheck():
    js("location.hash = '#check'"); time.sleep(0.6); js("[...document.querySelectorAll('button')].find((b) => /Start the check/.test(b.textContent)).click()"); wait("for (let i = 0; i < 6000 && !document.querySelector('#verdict'); i++) await new Promise((k) => setTimeout(k, 100));"); v = text("#verdict"); check("its own check: " + v, "Everything works" in v, text("#checks")); say(text("#checks")); shot("07_check")
def fresh_dates():                                        # the made-up log is always from the last days, its weekdays too
    import datetime as D
    t = open("fix/demo_now.txt", encoding="utf-8").read(); last = max(D.date.fromisoformat(x) for x in re.findall(r"^\d{4}-\d\d-\d\d", t, re.M)); d = (D.date.today() - last).days; W = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    t = re.sub(r"^\d{4}-\d\d-\d\d", lambda m: str(D.date.fromisoformat(m[0]) + D.timedelta(d)), t, flags=re.M); open("fix/demo_now.txt", "w", encoding="utf-8").write(re.sub("|".join(W), lambda m: W[(W.index(m[0]) + d) % 7], t))
fresh_dates()
T0, rounds = time.time(), 1
try:
    guard(start)
    while True:
        for extra in sorted(x for x in os.listdir(".") if x.startswith("more_") and x.endswith(".py")): exec(compile(open(extra).read(), extra, "exec"))
        for f, p in [] if PARTS == ["taps"] else [(pictures, "pictures"), (videos, "videos"), (papers, "papers"), (voice, "voice"), (keeps, "pictures"), (screens, "screens"), (offline, "offline"), (selfcheck, "check")]:
            if part(p): guard(f)
        if time.time() - T0 > 60 * float(os.environ.get("AGAIN") or 0): break
        rounds += 1; say(f"===== round {rounds}: everything is erased and comes once more, {(time.time() - T0) / 60:.0f} minutes in, load", sh("sysctl -n vm.loadavg"))
        wait("const st = await import(document.querySelector('script[src*=main]').src.replace('main.js', 'state.js')); await st.forgetAll(); return 1"); go()
    if part("lock"): guard(passcode)
    def behind():
        e = js("return window.__bad || []"); check("nothing failed behind the scenes", not e, e)
    if PARTS != ["taps"]: guard(behind)
    time.sleep(3); died = sorted(glob.glob(os.path.expanduser("~/Library/Logs/DiagnosticReports/**/*"), recursive=True), key=os.path.getmtime) if os.uname().sysname == "Darwin" else []; died = [x for x in died if os.path.isfile(x) and ("WebKit" in x or "Safari" in x or "webapp" in x.lower() or "WebApp" in x)]; say("crash reports:", [os.path.basename(x) for x in died])
    for x in died[-6:]: say(sh(f"head -c 2500 '{x}'")); shutil.copy(x, OUT)
    check("the page's process never crashed", not any("WebContent" in x for x in died), died)
finally:
    if stood: say(f"the phone stood still {stood} times")
    say(f"{len(bad)} BAD of {n}: {bad}" if bad else f"ALL OK ({n})")
