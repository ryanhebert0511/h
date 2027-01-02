# The second video stood still twice on an overloaded Mac. Here the same steps come again and again, each time with a file the page has not seen, and when it stands still it is looked at from inside and outside.
if part("hang"):
    import random, struct
    STILL = int(os.environ.get("STILL", "200"))
    def fresh_file(name):
        b = open("fix/" + name, "rb").read() + struct.pack(">I", 16) + b"free" + bytes(random.randrange(256) for _ in range(8)); k = f"again_{random.randrange(10 ** 9)}_{name}"; open("fix/" + k, "wb").write(b); return k
    def look_at(k, t):
        say(f"STANDS STILL at round {k} after {t:.0f}s, load", sh("sysctl -n vm.loadavg")); say("  inside:", alive.get("dbg", ""))
        for p in sh("pgrep -f 'com.apple.WebKit.WebContent'").split()[:3] + sh("pgrep -f 'com.apple.WebKit.GPU'").split()[:1]: open(f"{OUT}/stack_{k}_{p}.txt", "w").write(sh(f"sample {p} 3 2>/dev/null", 90))
    def hang():
        if not FAKE: r = add_("facebook-big.zip"); say("with a library of 598 chats,", r["secs"], "s, load", sh("sysctl -n vm.loadavg"))
        t0 = time.time(); n_ = 0; seen = 0
        while time.time() - t0 < 60 * int(os.environ.get("MINUTES", "60")) and seen < 3:
            n_ += 1; f = fresh_file(("slides_hevc.mov", "slides.mp4", "slides_hevc.mov", "camera.mp4")[n_ % 4]); t = time.time()
            box = {}
            def go_():
                try: box["r"] = add_(f)
                except Exception as e: box["e"] = e
            th = threading.Thread(target=go_); th.start(); told = False
            while th.is_alive():
                th.join(5)
                if time.time() - t > STILL and not told and alive.get("same", 0) >= STILL // 33: told = True; seen += 1; look_at(n_, time.time() - t); js_ping = alive.__setitem__("ping", True); time.sleep(25); say("  after a knock:", alive.get("dbg", "")); break
            os.remove("fix/" + f)
            if told: shot(f"still_{n_}"); afresh(); continue
            if "e" in box: raise box["e"]
            r = box["r"]; say(f"round {n_} {f.split('_', 2)[2]}: {r['secs']}s, {r['files'][0][2] if r['files'] else '-'} lines {r['problems'] or ''} load {sh('sysctl -n vm.loadavg')}")
            if len(json.loads(alive.get("dbg") or "{}").get("log", [])) == 0: say("      no notes came from inside")
        check(f"{n_} videos one after the other, none stood still", seen == 0, seen)
    guard(hang)
