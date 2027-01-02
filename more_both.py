# Two things at once, on the iPhone itself: somebody keeps asking for words while videos are read, and the reader of letters is closed behind each of them. And what you do in a tool stays yours when a file is done behind it.
if part("both"):
    import random, struct
    def fresh(name):                                       # the same clip, but one the page has not seen
        b = open("fix/" + name, "rb").read() + struct.pack(">I", 16) + b"free" + bytes(random.randrange(256) for _ in range(8)); k = f"new_{random.randrange(10 ** 9)}_{name}"; open("fix/" + k, "wb").write(b); return k
    def both():
        wait("""window.__ask = { go: true, got: 0, bad: [], open: 0 }; const e = await import(document.querySelector('script[src*=main]').src.replace('main.js', 'engine.js')), c = document.createElement('canvas'); c.width = 620; c.height = 120; const g = c.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, 620, 120); g.fillStyle = '#111'; g.font = '44px Arial'; g.fillText('Dinner Friday at seven', 24, 76);
          for (const i of [0, 1]) (async () => { while (__ask.go) { __ask.open++; try { const w = (await e.wordsIn(c, 620, 120, '6')).flat().map((x) => x.text).join(' '); if (/Dinner Friday at seven/.test(w)) __ask.got++; else __ask.bad.push(w); } catch (x) { __ask.bad.push(String(x.message)); } __ask.open--; } })();""")
        fs = [fresh(x) for x in ("captions.mp4", "slides.mp4", "slides_hevc.mov")]; r = add_(*fs); a = wait("__ask.go = false; for (let i = 0; i < 600 && __ask.open; i++) await new Promise((k) => setTimeout(k, 100)); return __ask;")
        check(f"three videos read while somebody else kept asking for words, {r['secs']}s", len([x for x in r["files"] if x[1] in fs]) == 3 and not r["problems"], r); check(f"all {a['got']} questions in between were answered", not a["open"] and not a["bad"] and a["got"] > 10, a)
    guard(both)
    def marks():
        js("location.hash = '#tool/cover'"); time.sleep(0.5)
        wait("const f = new File([await (await fetch('__fix/chat.png')).arrayBuffer()], 'chat.png', { type: 'image/png' }), d = new DataTransfer(); d.items.add(f); const i = document.querySelector('#picture'); i.files = d.files; i.dispatchEvent(new Event('change', { bubbles: true })); for (let k = 0; k < 900 && !document.querySelector('.cover button'); k++) await new Promise((r) => setTimeout(r, 100));")
        f = fresh("slides.mp4"); r = wait("""const w = document.querySelector('.cover button'), was = w.getAttribute('aria-pressed'); w.click(); const fs = [new File([await (await fetch('__fix/' + a[0], { cache: 'no-store' })).arrayBuffer()], a[0], { type: 'video/mp4' })], p = ocr.read(fs); await new Promise((k) => setTimeout(k, 900)); w.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true })); await p; await __idle();
          return { hash: location.hash, was, is: document.querySelector('.cover button')?.getAttribute('aria-pressed'), same: w.isConnected, said: document.querySelector('#toast').innerText, files: ocr.S.files.slice(0, 1).map((x) => x.name), problems: ocr.S.problems };""", f)
        check("a video done behind the cover-up tool leaves the tool and its marks alone", r["hash"] == "#tool/cover" and r["same"] and r["is"] != r["was"] and "Show" in r["said"] and r["files"] == [f] and not r["problems"], r); shot("b1_cover_stays")
    guard(marks)
