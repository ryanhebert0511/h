# the parts that are new in 4.1, by tapping the page's own buttons
if part("new"):
    js("""window.saved = []; navigator.canShare = () => true; navigator.share = async (d) => { for (const f of d.files) window.saved.push([f.name, f.type, f.size, new TextDecoder('latin1').decode((await f.arrayBuffer()).slice(0, 8))]); };
      window.tap = (name, root = document) => { const all = [...root.querySelectorAll('button, a')].filter((b) => b.offsetParent !== null || b.closest('dialog')), b = all.find((x) => x.textContent.trim() === name) || all.find((x) => x.textContent.trim().startsWith(name)); if (!b) throw new Error('no button: ' + name + ' in ' + all.map((x) => x.textContent.trim()).join(' | ').slice(0, 300)); b.click(); return true; };
      window.shutAll = () => document.querySelectorAll('dialog[open]').forEach((d) => d.close());""")
    def to(h, s=0.8): js("location.hash = arguments[0]", h); time.sleep(s)
    def tap(n, root="document", s=0.4): js(f"return tap(arguments[0], {root})", n); time.sleep(s)
    def saved(): return wait("for (let i = 0; i < 300 && !saved.length; i++) await new Promise((k) => setTimeout(k, 100)); const s = saved.shift() || ['', '', 0, '']; shutAll(); return s;")
    PAD = "[...document.querySelectorAll('dialog[open]')].at(-1)"
    def slip(n): return "[...document.querySelectorAll('#waiting .slip')].find((s) => s.querySelector('h2, h3')?.textContent.trim() === '" + n + "')"
    def new_reply():
        add("demo_now.txt"); to("#today"); tap("Reply", slip("Greta Brooks")); shot("n1_reply")
        check("starters come with the reply box", js(f"return {PAD}.querySelectorAll('.lines button').length") >= 2, js(f"return {PAD}.innerText"))
        js(f"{PAD}.querySelector('.lines button').click()"); time.sleep(0.2); check("a starter lands in the box", len(js(f"return {PAD}.querySelector('textarea').value")) > 10); js("shutAll()"); time.sleep(0.3)
        tap("Number", slip("Ona")); check("someone who gave a number gets no draft first", js(f"return /gave you a number/.test({PAD}.innerText) && !{PAD}.querySelector('textarea')"), js(f"return {PAD}.innerText")); js("shutAll()"); time.sleep(0.3)
        tap("Pick several"); js("document.querySelectorAll('.pickbox input')[1].click()"); time.sleep(0.4); shot("n2_picking"); check("picking counts", "1 picked" in text("#pickbar"), text("#pickbar")); tap("Done", "document.querySelector('#pickbar')")
    def new_papers():
        r = add("bill2.pdf", "notice.pdf", tag="asPaper"); to("#papers"); w = text(); shot("n3_papers"); check("two papers with their dates and total", len(js("return [...document.querySelectorAll('#main a.row')].map((x) => x.innerText)")) >= 2 and "$" in w and re.search("due|late", w), w[:500])
        tap("Put the dates in Calendar"); s = saved(); check("the dates come out as a calendar file", s[0].endswith(".ics") and s[2] > 100, s)
        tap("Save as spreadsheet"); s = saved(); check("the papers come out as a spreadsheet", s[0].endswith(".csv") and s[2] > 40, s)
    def new_records():
        pk = js("return ocr.S.last.result.chats.find((c) => c.name === 'Greta Brooks' && c.app === 'Messenger').pk"); js("location.hash = '#chat/' + encodeURIComponent(arguments[0])", pk); time.sleep(0.8)
        tap("Copy or export"); tap("Dated record, PDF"); s = saved(); check("a dated record of a chat, as a PDF", s[3].startswith("%PDF-1.") and s[2] > 1500, s)
        to("#today"); tap("Save or share"); tap("Day sheet to print"); s = saved(); check("the day sheet, as a PDF", s[3].startswith("%PDF-1.") and s[2] > 1500, s)
    def new_scan():
        to("#tool/scan"); wait("const fs = []; for (const n of a[0]) fs.push(new File([await (await fetch('__fix/' + n)).arrayBuffer()], n, { type: 'image/png' })); const d = new DataTransfer(); fs.forEach((f) => d.items.add(f)); const i = document.querySelector('#pages'); i.files = d.files; i.dispatchEvent(new Event('change', { bubbles: true }));", ["page1.png", "page2.png"])
        time.sleep(1); check("two photographed pages are listed", js("return document.querySelectorAll('#shots li').length") == 2, text()[:300]); shot("n4_scan"); t0 = time.time(); tap("Make the PDF"); s = saved(); check(f"they come out as one PDF, {time.time() - t0:.0f}s", s[3].startswith("%PDF-1.") and s[2] > 20000, s)
    def new_qr():
        for f, want in [("qr_short.png", "http"), ("qr_wifi.png", "Wi-Fi")]:
            to("#tools", 0.3); to("#tool/qr"); wait("const f = new File([await (await fetch('__fix/' + a[0])).arrayBuffer()], a[0], { type: 'image/png' }), d = new DataTransfer(); d.items.add(f); tap('Choose a picture with a code'); const i = document.querySelector('#picture'); i.files = d.files; i.dispatchEvent(new Event('change', { bubbles: true })); for (let k = 0; k < 200 && !document.querySelector('#qrsays'); k++) await new Promise((r) => setTimeout(r, 100));", f)
            w = text("#qrsays"); check(f"{f} is read", want in w, w or text()[:300])
        shot("n5_qr"); js("const t = document.querySelector('#main textarea'); t.value = 'https://example.org/hello'; t.dispatchEvent(new Event('input', { bubbles: true }))"); tap("Make the code"); check("a code is drawn", js("return !!document.querySelector('#main canvas, #main .qr svg, #main svg.qr, #main img[alt*=ode]')"), js("return document.querySelector('#main').innerHTML.slice(-600)"))
    def new_look():
        for s in ["papers", "tool/scan", "tool/qr", "tool/voice", "insights", "settings"]:
            to("#" + s); w = js("return [document.documentElement.scrollWidth, innerWidth, /This screen hit a problem/.test(document.querySelector('#main').innerText)]"); check(f"{s} fits the screen", w[0] <= w[1] and not w[2], w)
        to("#insights"); js("scrollTo(0, 900)"); time.sleep(0.3); shot("n6_insights"); js("scrollTo(0, 0)")
    def new_pic():
        to("#settings"); js("[...document.querySelectorAll('[role=switch]')].find((x) => /small copy/.test(x.getAttribute('aria-label') || x.closest('label, div').innerText)).click()"); time.sleep(0.3); add("chat.png"); time.sleep(1.5)
        i = js("return ocr.S.files.find((f) => f.name === 'chat.png').id"); go("#today"); wait("for (let i = 0; i < 300 && !ocr.S.files.length; i++) await new Promise((k) => setTimeout(k, 100));"); js("location.hash = '#file/' + arguments[0]", i); time.sleep(1.2)
        check("the kept screenshot is there after a reload", js("return ocr.S.files.find((f) => f.id === arguments[0]).pic === true || !!ocr.S.files.find((f) => f.id === arguments[0]).pic", i)); shot("n7_kept")
    for f in (new_reply, new_papers, new_records, new_scan, new_qr, new_look, new_pic): guard(f)
