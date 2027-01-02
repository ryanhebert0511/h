
# Is one player for several videos fine on an iPhone, or does each need its own? The same steps with one player used again and again, and with a new one each time.
if part("reuse"):
    ROUND = """const names = ['slides.mp4', 'slides_hevc.mov', 'captions.mp4', 'article.mp4', 'camera.mp4', 'slides.mp4', 'slides_hevc.mov'], out = [], same = a[0], by = (p, ms, t) => Promise.race([p, new Promise((k) => setTimeout(() => k(t), ms))]), made = () => { const v = document.createElement('video'); v.muted = v.playsInline = true; v.setAttribute('playsinline', ''); v.preload = 'auto'; v.className = 'peek'; return v; };
      let one; const note = (t) => { try { navigator.sendBeacon('__note', JSON.stringify('round ' + (same ? 'one player' : 'new players') + ': ' + t)); } catch {} };
      for (const n of names) {
        const b = await (await fetch('__fix/' + n)).arrayBuffer(), url = URL.createObjectURL(new File([b], n, { type: /mov$/.test(n) ? 'video/quicktime' : 'video/mp4' })), v = same ? (one ??= made()) : made(), t0 = performance.now(); document.body.append(v); note(n + ' opens');
        const open = by(new Promise((k) => { v.addEventListener('loadeddata', () => k('open'), { once: true }); v.addEventListener('error', () => k('error'), { once: true }); }), 60000, 'never opened'); v.src = url; v.play().catch(() => {}); const how = await open; await new Promise((k) => setTimeout(k, 200)); v.pause(); note(n + ' ' + how);
        const c = document.createElement('canvas'); c.width = 240; c.height = 135; const g = c.getContext('2d', { willReadFrequently: true }); let seeks = 0, lit = 0;
        if (how === 'open') for (let t = 0.02; t < Math.min(v.duration, 12); t += 0.4) { const s = await by(new Promise((k) => v.addEventListener('seeked', () => k(1), { once: true })).then(() => 1), 20000, 0, v.currentTime = t); if (s) seeks++; g.drawImage(v, 0, 0, 240, 135); const d = g.getImageData(0, 0, 240, 135).data; let l = 0; for (let i = 0; i < d.length; i += 400) if (d[i] > 40) l++; if (l) lit++; }
        out.push([n, how, seeks, lit, Math.round(performance.now() - t0)]); note(n + ' done ' + seeks + ' seeks, ' + lit + ' pictures'); v.removeAttribute('src'); v.load(); v.remove(); URL.revokeObjectURL(url);
      }
      return out;"""
    def reuse():
        for what, same in (("new players", False), ("one player", True), ("new players", False), ("one player", True)):
            t = time.time()
            try: say("REUSE", what, json.dumps(run("export default async function () { const a = [...arguments];" + ROUND + "\n}", [same], 400)), f"{time.time() - t:.0f}s")
            except Exception as e:
                say("REUSE", what, "STOOD STILL:", str(e)[:300], "load", sh("sysctl -n vm.loadavg")); shot("stuck_" + what.replace(" ", "_")); say(sh(f"P=$(pgrep -f 'com.apple.WebKit.WebContent' | head -1); sample $P 3 2>/dev/null | head -60; P=$(pgrep -f 'com.apple.WebKit.GPU' | head -1); sample $P 3 2>/dev/null | head -60", 60)[:6000]); afresh()
    guard(reuse)
