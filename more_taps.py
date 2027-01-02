# the one-tap install, tapped through on the phone itself: Safari, the question, a stand-in for a-Shell, back again, the icon, and the first run from it
if part("taps"):
    import signal
    quiet_, seen, goon, old_post, old_special = True, queue.Queue(), {"yes": False}, H.do_POST, special
    SHARE = "<!doctype html><meta name=viewport content='width=device-width'><title>Share test</title><button style='font-size:30px;margin:60px' onclick=\"navigator.share({ title: 'OCR Plus', url: 'https://localhost:8443/h/ocr/' })\">Share this page</button>"
    def post2(h):
        if not h.path.endswith("__say"): return old_post(h)
        d = json.loads(h.rfile.read(int(h.headers.get("content-length") or 0)) or b"{}")
        if "ok" in d: check(d["t"], d["ok"] == "yes", d.get("more", ""))
        elif d["t"] != "end": say("  >", d["t"])
        if d.get("snap"): shot(d["snap"])
        if d.get("event"): seen.put(d["event"])
        reply(h, "{}")
    H.do_POST = post2
    def special(h):
        p = h.path.split("?")[0].replace("/h/ocr/", "", 1)
        if p == "__share.html": reply(h, SHARE, "text/html"); return True
        if p == "__more": reply(h, json.dumps("go on" if goon["yes"] else "wait")); return True
        return old_special(h)
    def inside():
        s = js("return { home: navigator.standalone, at: location.href, setup: localStorage.getItem('ocrplus.setup'), on: !document.querySelector('#setup').hidden, line: document.querySelector('#setup').innerText, version: ocr.version }")
        check("the icon opens it as an app of its own", s["home"] is True, s); check("the rest of the install starts there without a tap", s["on"] or '"parts"' in (s["setup"] or ""), s); say("     ", s); shot("t13_finishing"); t = time.time()
        r = wait("for (let i = 0; i < 2400; i++) { const s = JSON.parse(localStorage.getItem('ocrplus.setup') || '{}'); if (s.parts) return s; if (i > 40 && document.querySelector('#setup').hidden) { location.hash = '#install'; await new Promise((k) => setTimeout(k, 600)); return { stopped: document.querySelector('.coming').innerText }; } await new Promise((k) => setTimeout(k, 250)); } return { slow: document.querySelector('#setup').innerText }")
        check(f"every part arrived, was checked, and the reader read a line, {time.time() - t:.0f}s", bool(r.get("parts")), r); say("     ", r)
        js("location.hash = '#install'"); time.sleep(1.5); shot("t13_installed"); say("     ", text("#one")[:900])
        net["up"] = False
        try:
            while not hello.empty(): hello.get()
            send("setTimeout(() => location.reload(), 50)"); hello.get(timeout=120)
            for _ in range(60):
                if js("return !!window.ocr"): break
                time.sleep(0.5)
            js("window.__idle = async () => { await new Promise((k) => setTimeout(k, 60)); for (;;) { if (!ocr.S.busy && !ocr.S.adding) { await new Promise((k) => setTimeout(k, 120)); if (!ocr.S.busy && !ocr.S.adding) return; } await new Promise((k) => setTimeout(k, 100)); } };")
            r = add("chat.png"); check(f"with no signal the app reads a screenshot, {r['secs']}s", r["files"] and r["files"][0][0] == "chat" and r["files"][0][3] >= 3, r)
            r = add("jfk.wav", tag="asSound", kind="audio/wav"); time.sleep(0.4); w = text(); check(f"and a voice message, {r['secs']}s", "ask not what your country can do for you" in w.lower(), [r, w[:300]])
            r = add("bill.pdf", tag="asPaper"); check(f"and a PDF, {r['secs']}s", r["files"] and r["files"][0][0] == "paper" and r["files"][0][2] > 1, r)
        finally: net["up"] = True
        js("location.hash = '#install'"); time.sleep(1); shot("t13_offline")
    def taps():
        if not sh("which xcodegen"): say("xcodegen", sh("brew install xcodegen 2>&1 | tail -1", 900))
        say(sh("cd taps && xcodegen generate 2>&1 | tail -2"))
        b = sh(f"cd taps && xcodebuild build-for-testing -project Taps.xcodeproj -scheme Taps -destination 'id={udid}' -derivedDataPath dd 2>&1 | grep -E 'error|BUILD|TEST BUILD' | tail -25", 1500); check("the tapping test is built", "SUCCEEDED" in b, b)
        if "SUCCEEDED" not in b: return
        app = sh("ls -d taps/dd/Build/Products/*iphonesimulator/StandIn.app | head -1").strip(); say("stand-in", app, sh(f"xcrun simctl install {udid} '{app}' 2>&1; xcrun simctl launch {udid} test.ocrplus.ashell 2>&1; sleep 4; xcrun simctl terminate {udid} test.ocrplus.ashell 2>&1; xcrun simctl listapps {udid} | grep -c test.ocrplus.ashell"))
        film = subprocess.Popen(["xcrun", "simctl", "io", udid, "recordVideo", "--codec", "h264", "-f", OUT + "/install.mp4"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        t = subprocess.Popen(f"cd taps && xcodebuild test-without-building -project Taps.xcodeproj -scheme Taps -destination 'id={udid}' -derivedDataPath dd > ../{OUT}/xcode.txt 2>&1", shell=True); end = time.time() + 1700
        while time.time() < end:
            try: e = seen.get(timeout=1)
            except queue.Empty:
                if t.poll() is not None: break
                continue
            if e == "icon": guard(inside); goon["yes"] = True
            if e == "end": break
        film.send_signal(signal.SIGINT)
        try: film.wait(60); t.wait(120)
        except subprocess.TimeoutExpired: t.kill()
        try: sh(f"cd {OUT} && avconvert --source install.mp4 --preset Preset960x540 --output small.mp4 --replace && mv small.mp4 install.mp4", 900)
        except subprocess.TimeoutExpired: say("      the Mac was too busy to shrink the recording of the taps"); sh(f"rm -f {OUT}/install.mp4 {OUT}/small.mp4*")
        if os.path.exists(OUT + "/install.mp4") and os.path.getsize(OUT + "/install.mp4") > 9e7: os.remove(OUT + "/install.mp4")      # GitHub keeps no file over 100 MB
        tail = sh(f"grep -E 'error:|failed|passed|Executed' {OUT}/xcode.txt | tail -12"); check("the walk ran to its end", t.returncode == 0, tail); say(tail)
    guard(taps)
