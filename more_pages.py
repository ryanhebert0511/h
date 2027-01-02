# the parts that are new in 4.2: photos of pages, the better picture tools, tables, binder, timeline, front page
if part("pages"):
    PT = json.load(open("fix/pages.json"))
    KIND.setdefault(".jpg", "image/jpeg")
    js("""window.saved = []; navigator.canShare = () => true; navigator.share = async (d) => { for (const f of d.files) window.saved.push([f.name, f.type, f.size, new TextDecoder('latin1').decode((await f.arrayBuffer()).slice(0, 8))]); };
      window.tap = (name, root = document) => { const all = [...root.querySelectorAll('button, a')].filter((b) => b.offsetParent !== null || b.closest('dialog')), b = all.find((x) => x.textContent.trim() === name) || all.find((x) => x.textContent.trim().startsWith(name)); if (!b) throw new Error('no button: ' + name + ' in ' + all.map((x) => x.textContent.trim()).join(' | ').slice(0, 300)); b.click(); return true; };
      window.shutAll = () => document.querySelectorAll('dialog[open]').forEach((d) => d.close());
      window.give = async (id, names) => { const d = new DataTransfer(); for (const n of names) d.items.add(new File([await (await fetch('__fix/' + n)).arrayBuffer()], n, { type: n.endsWith('.pdf') ? 'application/pdf' : n.endsWith('.png') ? 'image/png' : 'image/jpeg' })); const i = document.querySelector(id); i.files = d.files; i.dispatchEvent(new Event('change', { bubbles: true })); };""")
    def pto(h, s=0.8): js("location.hash = arguments[0]", h); time.sleep(s)
    def ptap(n, s=0.4): js("return tap(arguments[0])", n); time.sleep(s)
    def psaved(n=1): return wait("for (let i = 0; i < 900 && saved.length < a[0]; i++) await new Promise((k) => setTimeout(k, 100)); const s = saved.splice(0); shutAll(); return s;", n)
    def phits(words, t):
        bag = t.split(); n = 0
        for w in words:
            if w in bag: bag.remove(w); n += 1
        return n
    def pages_read():
        for f in ("p05.jpg", "side90.jpg", "receipt.jpg"):
            r = add(f, tag="asPaper"); i = r["files"][0][4] if r["files"] else ""; pto("#file/" + str(i)); t = text(); n = phits(PT[f], t); check(f"a photo of a page, {f}: {n} of {len(PT[f])} words, {r['secs']}s", n >= 0.95 * len(PT[f]), t[:900])
            if f == "p05.jpg": shot("q1_bill"); check("with its total and who sent it", ("%.2f" % PT["p05"]["total"]) in text("#facts") and PT["p05"]["who"].split()[0].lower() in text("#facts").lower(), text("#facts"))
    def pages_text():
        pto("#tool/text"); t0 = time.time(); wait("await give('#picture', ['dark.png']); for (let i = 0; i < 900 && !document.querySelector('#main textarea'); i++) await new Promise((k) => setTimeout(k, 100));"); t = js("return document.querySelector('#main textarea')?.value || ''"); n = phits(PT["dark.png"], t); check(f"picture to text, a dark chat: {n} of {len(PT['dark.png'])} words, {time.time() - t0:.0f}s", n >= 0.9 * len(PT["dark.png"]), t); shot("q2_text")
    def pages_cover():
        pto("#tools", 0.3); pto("#tool/cover"); t0 = time.time(); wait("await give('#picture', ['private.jpg']); for (let i = 0; i < 900 && !document.querySelector('.cover button'); i++) await new Promise((k) => setTimeout(k, 100));"); on = js("return [...document.querySelectorAll('.cover button[aria-pressed=true]')].map((b) => b.getAttribute('aria-label'))"); left = [w for w in PT["private"] if w not in on and w.rstrip(",") not in on]; check(f"private words are covered by themselves, {len(PT['private']) - len(left)} of {len(PT['private'])}, {time.time() - t0:.0f}s", len(left) <= 1, [left, on]); shot("q3_cover")
    def pages_table():
        pto("#tool/table"); t0 = time.time(); wait("tap('Choose a picture or PDF'); await give('#any', ['table_photo.jpg']); for (let i = 0; i < 900 && !document.querySelector('.grid'); i++) await new Promise((k) => setTimeout(k, 100));"); time.sleep(0.5); g = js("return [...document.querySelectorAll('.grid tr')].map((r) => [...r.querySelectorAll('input')].map((i) => i.value))"); flat = [c for r in g for c in r]; want = ["Date", "Item", "Hours", "Amount", "Fence posts, 12", "2.5", "$184.20", "Gate hinges", "$36.75", "Paint, two coats", "$212.00", "Porch light", "0.5", "$48.90", "Gravel, 3 yards", "$165.00", "Mailbox", "1.5", "$59.99"]; n = sum(c in flat for c in want); check(f"a table out of a photo: {n} of {len(want)} cells looked for, {time.time() - t0:.0f}s", n >= len(want) - 1 and len(g) == 7, g); shot("q4_table"); ptap("Save as spreadsheet"); s = psaved()[0]; check("it comes out as a spreadsheet", s[0].endswith(".csv") and s[2] > 120, s)
    def pages_binder():
        pto("#tool/binder"); wait("tap('Choose PDFs and photos'); await give('#any', ['bill.pdf', 'IMG_4821.jpg', 'form.pdf']); for (let i = 0; i < 600 && document.querySelectorAll('#stack > li').length < 3; i++) await new Promise((k) => setTimeout(k, 100));"); check("three parts are in the binder", js("return document.querySelectorAll('#stack > li').length") == 3, text()[:400]); shot("q5_binder"); t0 = time.time(); ptap("Make one PDF"); s = psaved()[0]; check(f"they come out as one PDF, {time.time() - t0:.0f}s", s[3].startswith("%PDF-1.") and s[2] > 30000, s)
    def pages_shrink():
        pto("#tool/shrink"); wait("tap('Choose pictures'); await give('#any', ['IMG_4821.jpg']); for (let i = 0; i < 600 && !/1 picture:/.test(document.querySelector('#main').innerText); i++) await new Promise((k) => setTimeout(k, 100));"); ptap("Save it"); s = psaved()[0]; was = os.path.getsize("fix/IMG_4821.jpg"); check("a smaller picture", s[1] == "image/jpeg" and 20000 < s[2] < was, [s, was]); shot("q6_small")
    def pages_scan():
        pto("#tool/scan"); wait("await give('#pages', ['side90.jpg']); await new Promise((k) => setTimeout(k, 800));"); t0 = time.time(); ptap("Make the PDF"); s = psaved()[0]; check(f"a page on its side becomes an upright PDF, {time.time() - t0:.0f}s", s[3].startswith("%PDF-1.") and s[2] > 30000, s)
    def pages_long():
        pto("#tools", 0.3); pto("#tool/text"); t0 = time.time(); wait("await give('#picture', ['long.png']); for (let i = 0; i < 2400 && !document.querySelector('#main textarea'); i++) await new Promise((k) => setTimeout(k, 100));"); t = js("return document.querySelector('#main textarea')?.value || ''"); n = phits(PT["long.png"], t); check(f"a screenshot 15,000 dots long: {n} of {len(PT['long.png'])} words, {time.time() - t0:.0f}s", n >= 0.97 * len(PT["long.png"]), t[:500])
        pto("#tool/scan"); wait("await give('#pages', ['long.png']); await new Promise((k) => setTimeout(k, 800));"); t0 = time.time(); ptap("Make the PDF"); s = psaved()[0]; time.sleep(0.5); m = re.search(r"(\d+) pages, ([\d,]+) words", text()); check(f"it becomes a PDF of several pages, {time.time() - t0:.0f}s", s[3].startswith("%PDF-1.") and m and int(m.group(1)) >= 8 and int(m.group(2).replace(",", "")) > 1100, [s, m and m.group(0)]); shot("q9_long")
    def pages_days():
        pto("#timeline"); t = text(); check("the timeline has the papers", re.search(r"\$\d", t) and "Write something down" in t, t[:500]); shot("q7_timeline")
        pto("#tool/compare"); js("const t = document.querySelectorAll('#main textarea'); t[0].value = 'The rent is 840 dollars'; t[1].value = 'The rent is 865 dollars'; for (const x of t) x.dispatchEvent(new InputEvent('input', { bubbles: true }))"); ptap("Compare"); check("two texts are compared", js("return [...document.querySelectorAll('#diff ins, #diff del')].map((x) => x.innerText).join()").count("8") == 2, text("#diff")); shot("q8_compare")
    def pages_fit():
        for s in ["start", "timeline", "install", "guide", "more", "tools", "tool/binder", "tool/table", "tool/shrink", "tool/compare", "tool/tidy", "tool/days", "tool/cover", "tool/text"]:
            pto("#" + s); w = js("return [document.documentElement.scrollWidth, innerWidth, /This screen hit a problem/.test(document.querySelector('#main').innerText), document.querySelector('#main').innerText.length]"); check(f"{s} fits the screen", w[0] <= w[1] and not w[2] and w[3] > 40, w); shot("r_" + s.replace("/", "_"))
    for f in (pages_read, pages_text, pages_cover, pages_table, pages_binder, pages_shrink, pages_scan, pages_long, pages_days, pages_fit): guard(f)
