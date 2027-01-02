# Low Power Mode, or Auto-Play Video Previews off: iPhone then opens and plays no video without a tap. The page is woken by the first tap and reads videos all the same.
if part("power"):
    PROBE = """const b = await (await fetch('__fix/slides.mp4')).arrayBuffer(), url = URL.createObjectURL(new File([b], 'slides.mp4', { type: 'video/mp4' })), v = document.createElement('video'), out = [], t0 = performance.now(), by = (p, ms, t) => Promise.race([p, new Promise((k) => setTimeout(() => k(t), ms))]);
      v.muted = v.playsInline = true; v.setAttribute('playsinline', ''); v.preload = 'auto'; v.className = 'peek'; for (const e of ['loadstart', 'loadedmetadata', 'loadeddata', 'canplay', 'error', 'stalled', 'suspend', 'playing', 'seeked']) v.addEventListener(e, () => out.push(e + ' ' + Math.round(performance.now() - t0)));
      document.body.append(v); v.src = url; const plays = await by(v.play().then(() => 'plays', (e) => e.name), 8000, 'no answer'); await new Promise((k) => setTimeout(k, 4000)); const first = v.readyState; let seek = 'not tried'; v.pause();
      if (v.readyState) { seek = await by(new Promise((k) => { v.addEventListener('seeked', () => k('seeked'), { once: true }); v.currentTime = 5.02; }), 6000, 'never'); await new Promise((k) => setTimeout(k, 500)); }
      const c = document.createElement('canvas'); c.width = c.height = 60; const g = c.getContext('2d'); g.drawImage(v, 0, 0, 60, 60); const d = g.getImageData(0, 0, 60, 60).data; let lit = 0; for (let i = 0; i < d.length; i += 4) if (d[i] + d[i + 1] + d[i + 2] > 30) lit++;
      const r = { plays, first, seek, then: v.readyState, lit, out }; v.removeAttribute('src'); v.load(); v.remove(); return r;"""
    def power():
        T = json.load(open("fix/truth.json"))
        if not sh("which xcodegen"): say("xcodegen", sh("brew install xcodegen 2>&1 | tail -1", 900))
        say(sh("cd taps && xcodegen generate 2>&1 | tail -2")); dest = f"-project Taps.xcodeproj -scheme Taps -destination 'id={udid}' -derivedDataPath dd"
        b = sh(f"cd taps && xcodebuild build-for-testing {dest} 2>&1 | grep -E 'error|BUILD|TEST BUILD' | tail -25", 1500); check("the tapping test is built", "SUCCEEDED" in b, b)
        def ui(name): r = sh(f"cd taps && xcodebuild test-without-building {dest} -only-testing:Taps/Power/{name} 2>&1 | grep -v '^ *t = ' | tail -60", 600); say("     ", name, "passed" if "TEST EXECUTE SUCCEEDED" in r else r[-2500:]); return r
        def probe(what): r = wait(PROBE); say("PROBE", what, json.dumps(r)); return r
        def films(what):
            for f, k, least in [("slides.mp4", "slides.mp4", 16), ("slides_hevc.mov", "slides.mp4", 16), ("camera.mp4", "camera.mp4", 5)]:
                r = add(f); got = low(js("const v = ocr.S.last?.result.videos.find((x) => x.file === arguments[0]); return v ? v.lines.map((x) => x.text).join(' ') : ''", f)); hit = sum(low(x) in got for x in T[k]); check(f"{what}, {f}: {hit} of {len(T[k])} lines, {r['secs']}s", hit >= least, [r, got[:200]])
        def round_(what):
            p = probe(what); stops = p["plays"] == "NotAllowedError"; say("     ", what, "stops videos that were not started by a tap" if stops else "does not stop them here")
            r = add("captions.mp4"); say("      without a tap:", r["problems"] or [x[:3] for x in r["files"]]); check(f"{what}: without a tap a video is read, or the page says what to do", bool(r["files"]) or any("Tap anywhere" in x["why"] for x in r["problems"]), r)
            js("window.__tapped = 0; const d = document.createElement('div'); d.textContent = 'tap here'; d.style.cssText = 'position:fixed;inset:20% 5%;z-index:99;background:#fff;color:#000'; d.onclick = (e) => { window.__tapped = e.isTrusted ? 2 : 1; d.remove(); }; document.body.append(d)")
            ui("testTap"); check("a real tap came through", js("return window.__tapped") == 2, js("return window.__tapped")); films(what + ", after one tap"); return stops
        probe("as it comes")
        say("switching on Low Power Mode:", sh(f"xcrun simctl spawn {udid} notifyutil -s com.apple.system.lowpowermode 1 -p com.apple.system.lowpowermode; xcrun simctl spawn {udid} notifyutil -g com.apple.system.lowpowermode")); time.sleep(3); go()
        a = round_("Low Power Mode")
        say("switching it off:", sh(f"xcrun simctl spawn {udid} notifyutil -s com.apple.system.lowpowermode 0 -p com.apple.system.lowpowermode")); ui("testNoPreviews"); wait("await (await import(document.querySelector('script[src*=main]').src.replace('main.js', 'state.js'))).forgetAll()"); go()
        b = round_("Auto-Play Video Previews off"); say("SWITCHES THAT STOPPED VIDEOS:", {"Low Power Mode": a, "Auto-Play off": b})
    guard(power)
