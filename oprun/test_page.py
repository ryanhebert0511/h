#!/usr/bin/env python3
"""Checks for the oprun page. Run on a computer:  python3 test_page.py
Needs Playwright (pip install playwright, playwright install webkit). Uses Safari's engine, or the
one named in BROWSER. Every button is also run the way a-Shell would run it, with practice servers
on 127.0.0.1 and made-up keys, and the result is taken back into the page."""
import base64
import functools
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.parse

from test_extras import KEYS, MESSAGE, event
from test_oprun import KEY

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = "https://ryanhebert0511.github.io/h/oprun/"
CLEARED = "(key cleared by oprun)"


class Web(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


class Companies(http.server.BaseHTTPRequestHandler):
    """Stands in for all 16 companies, and keeps what it was asked."""

    seen, status = [], 200

    def log_message(self, *_):
        pass

    def give(self, status, body, kind="application/json"):
        self.send_response(status)
        self.send_header("content-type", kind)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.seen.append((self.path, dict(self.headers.items()), None))
        if self.path.startswith("/api.github.com/user/repos"):
            return self.give(200, b'[{"pushed_at":"2026-12-01T00:00:00Z","full_name":"me/x","private":true}]')
        models = [{"type": "model", "id": "claude-haiku-9", "display_name": "Haiku 9"}]
        return self.give(self.status, json.dumps({"data": models, "has_more": False}).encode())

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        self.seen.append((self.path, dict(self.headers.items()), body))
        if "resend" in self.path:
            return self.give(200, b'{"id":"mail_1"}')
        if not body.get("stream"):
            return self.give(200, json.dumps(dict(MESSAGE, content=[{"type": "text", "text": "Hello"}])).encode())
        return self.give(200, b"".join((
            event("message_start", message=MESSAGE), event("content_block_start", index=0, content_block={"type": "text", "text": ""}),
            event("content_block_delta", index=0, delta={"type": "text_delta", "text": "Hello"}), event("content_block_stop", index=0),
            event("message_delta", delta={"stop_reason": "end_turn", "stop_sequence": None}, usage={"output_tokens": 5}),
            event("message_stop"))), "text/event-stream")


def serve(handler):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return "http://127.0.0.1:%d" % server.server_address[1]


class Phone:
    """a-Shell as its source code says it behaves: a link starts in the shared folder, its lines run
    one after another,  cd  goes to Documents, and clipboard commands work."""

    def __init__(self, web, companies):
        self.root = os.path.realpath(tempfile.mkdtemp())
        self.docs, self.group, tools = (os.path.join(self.root, n) for n in ("Documents", "group", "bin"))
        for folder in (self.docs, self.group, tools):
            os.mkdir(folder)
        self.clip, self.opened = os.path.join(self.root, "clip"), os.path.join(self.root, "opened")
        for name, body in (("pbpaste", 'cat "$CLIP"; echo'), ("pbcopy", 'printf "%s" "$*" > "$CLIP"'), ("clear", "true"), ("openurl", 'printf "%s\\n" "$1" > "$OPENED"')):
            with open(os.path.join(tools, name), "w") as stream:
                stream.write("#!/bin/sh\n%s\n" % body)
            os.chmod(os.path.join(tools, name), 0o755)
        self.env = dict(os.environ, HOME=self.root, CLIP=self.clip, OPENED=self.opened, PATH=tools + os.pathsep + os.environ["PATH"],
                        no_proxy="127.0.0.1", NO_PROXY="127.0.0.1", OP_BASE=web, PYTHONNOUSERSITE="1")
        for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "OPRUN"):
            self.env.pop(name, None)
        self.web, self.companies = web, companies

    def copy(self, text):
        with open(self.clip, "w", encoding="utf-8") as stream:
            stream.write(text)

    def clipboard(self):
        with open(self.clip, encoding="utf-8") as stream:
            return stream.read()

    def practice(self):
        """Swap the installed tool for a copy that talks to the practice companies."""
        path = os.path.join(self.docs, "oprun.py")
        shutil.copy(os.path.join(HERE, "oprun.py"), path)
        for name in [path] + [os.path.join(self.docs, n) for n in os.listdir(self.docs) if n in ("email.py", "repos.py")]:
            self.redirect(name)

    def redirect(self, name):
        with open(name, encoding="utf-8") as stream:
            text = stream.read()
        text = re.sub(r'"https://((?:api\.|generativelanguage\.|huggingface\.co/api|openrouter\.ai/api)[^"]*)"',
                      lambda hit: '"%s/%s"' % (self.companies, hit.group(1)), text)
        with open(name, "w", encoding="utf-8") as stream:
            stream.write(text)

    def tap(self, link, typed=""):
        assert link.startswith("ashell:"), link
        if os.path.exists(self.opened):
            os.remove(self.opened)
        where, said = self.group, ""
        for line in urllib.parse.unquote(link[7:]).split("\n"):
            line = line.replace(SITE + "install.sh", self.web + "/install.sh")
            if line == "cd":
                where = self.docs
                continue
            done = subprocess.run(["sh", "-c", line], cwd=where, env=self.env, input=typed.encode("utf-8"),
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=90, check=False)
            said += done.stdout.decode("utf-8", "replace")
        for value in KEYS.values():
            assert value not in said, "a key was printed"
        return said

    def back(self):
        if not os.path.exists(self.opened):
            return ""
        with open(self.opened) as stream:
            return stream.read().strip()


@unittest.skipUnless(sync_playwright, "Playwright is not installed")
class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.web, cls.companies = serve(functools.partial(Web, directory=HERE)), serve(Companies)
        cls.play = sync_playwright().start()
        kind = os.environ.get("BROWSER", "webkit")
        options = {"executable_path": os.environ["CHROME"]} if kind == "chromium" and os.environ.get("CHROME") else {}
        cls.browser = getattr(cls.play, kind).launch(**options)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.play.stop()

    def setUp(self):
        self.start(service_workers="block")

    def start(self, **more):
        self.context = self.browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, **more)
        self.addCleanup(self.context.close)
        # a stand-in clipboard, and no jump to a-Shell: the link is kept for the test instead
        self.context.add_init_script("""
            Object.defineProperty(navigator, "clipboard", {configurable: true, value: {
                writeText: t => { sessionStorage.clip = t; return Promise.resolve(); }, readText: () => Promise.resolve(sessionStorage.clip || "")}});
            document.addEventListener("click", e => { const a = e.target.closest && e.target.closest("a[href]");
                if (a && /^(ashell|onepassword):/.test(a.getAttribute("href"))) { e.preventDefault(); } });
        """)
        self.errors = []
        self.page = self.open()
        del Companies.seen[:]
        Companies.status = 200

    def tearDown(self):
        self.assertEqual(self.errors, [])

    def open(self, mark=""):
        page = self.context.new_page()
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.on("console", lambda m: self.errors.append(m.text) if m.type == "error" and "scheme" not in m.text else None)
        page.goto(self.web + "/" + mark)
        return page

    def tab(self, name):
        self.page.click('.tabs a[href="#%s"]' % name)

    def fold(self, name):
        if not self.page.evaluate("n => document.getElementById(n).open", name):
            self.page.click("#%s > summary" % name)

    def href(self, selector):
        return self.page.get_attribute(selector, "href")

    def line(self, selector):
        return urllib.parse.unquote(self.href(selector)[7:]).split("\n")

    def state(self):
        return json.loads(self.page.evaluate("localStorage.getItem('oprun-site')"))

    def clipped(self):
        return self.page.evaluate("() => sessionStorage.clip || ''")

    def news(self):
        return self.page.inner_text("#news").replace("\u2011", "-")

    # ---- the whole way round ----

    def test_set_up_then_every_kind_of_button(self):
        phone = Phone(self.web, self.companies)
        self.assertEqual(self.page.inner_text("#setup"), "Set up oprun")
        phone.copy("not a key")
        said = phone.tap(self.href("#setup"))
        self.assertIn("oprun 3.1 is installed at ~/Documents/oprun.py", said)
        self.assertIn("Self-check: 4 of 4 passed.", said)
        self.assertEqual(sorted(os.listdir(phone.docs)), ["oprun.py"])
        self.page = self.open(phone.back().replace(SITE, ""))
        self.assertIn("oprun 3.1 is ready.", self.news())
        self.assertEqual(self.page.evaluate("location.hash"), "")
        self.assertEqual(self.page.inner_text("#setup"), "Test the copied key")
        self.assertEqual(self.page.locator("#todo .done").count() >= 2, True)

        phone.practice()
        phone.copy(KEY)
        phone.tap(self.href("#setup"))
        self.assertEqual(phone.clipboard(), CLEARED)
        self.page = self.open(phone.back().replace(SITE, ""))
        self.assertIn("Claude: the key works.", self.news())
        self.assertIn("Works", self.page.inner_text('#rack [data-key="ANTHROPIC_API_KEY"]'))

        self.tab("keys")
        for name, value in KEYS.items():  # every company's own button
            self.page.click("#key-%s button" % name)
            phone.copy(value)
            said = phone.tap(self.href("#kbody .btn.main"))
            self.assertIn("The key works", said, name)
            self.assertTrue(phone.back().endswith("-test-%s-works" % name))
            phone.copy(value)
            self.assertIn("%s looks right" % name, phone.tap(self.href("#kbody a:text-matches('shape')")))
            self.page.click("#keybox >> text=Close")
        self.assertEqual(len(Companies.seen), 17)

        for number, name in enumerate(("ask.py", "sumup.py", "reply.py", "email.py", "repos.py")):  # save each ready-made script
            self.tab("scripts")
            self.fold("starters")
            link = self.save_link(lambda n=number: self.page.click("#starterlist .btn.main >> nth=%d" % n), name)
            phone.copy(self.clipped())
            said = phone.tap(link)
            self.assertIn("Saved %s in a-Shell's Documents folder" % name, said)
            self.page = self.open(phone.back().replace(SITE, ""))
            self.assertIn(name + " is saved in a-Shell.", self.news())
            with open(os.path.join(phone.docs, name), encoding="utf-8") as mine, open(os.path.join(HERE, "starters", name), encoding="utf-8") as theirs:
                self.assertEqual(mine.read(), theirs.read())
        phone.practice()

        phone.tap(self.href("#findscripts"))
        self.page = self.open(phone.back().replace(SITE, ""))
        self.assertIn("Found 5 scripts that use a key.", self.news())
        for _ in range(5):
            self.page.click("#found button >> nth=0")
        self.assertEqual([r["script"] for r in self.state()["runs"]], ["ask.py", "email.py", "reply.py", "repos.py", "sumup.py"])
        with open(os.path.join(phone.docs, "notes.txt"), "w") as stream:
            stream.write("milk")
        self.tab("home")
        for number, (key, typed, wanted) in enumerate((
                (KEY, "hi\n", "Your question: Hello"), (KEYS["RESEND_API_KEY"], "\nme@example.com\nHi\nBody\n\ny\n", "Sent. Resend's number for it: mail_1"),
                (KEY, "can you come?\n\nyes\n", "Hello"), (KEYS["GITHUB_TOKEN"], "", "2026-12-01  me/x  (private)"), (KEY, "1\n", "Saved as notes-summary.txt"))):
            phone.copy(key)
            self.assertIn(wanted, phone.tap(self.href("#runs .run a >> nth=%d" % number), typed))

        self.page.fill("#q", "What's \"this\"? $HOME; rm -rf / | caf\u00e9\nsecond line")
        phone.copy(KEY)
        self.assertIn("Claude: Hello", phone.tap(self.href("#qgo")))
        self.assertEqual(Companies.seen[-1][2]["messages"][0]["content"], "What's \"this\"? $HOME; rm -rf / | caf\u00e9\nsecond line")
        with open(os.path.join(phone.docs, "my notes.txt"), "w") as stream:
            stream.write("eggs")
        self.page.fill("#qfile", "my notes.txt")
        phone.copy(KEY)
        self.assertIn("Claude: Hello", phone.tap(self.href("#qgo")))
        self.assertIn("eggs", Companies.seen[-1][2]["messages"][0]["content"][0]["text"])

        said = phone.tap(self.href("#remove a.btn"))
        self.assertEqual(said, "")
        self.assertNotIn("oprun.py", os.listdir(phone.docs))

    def save_link(self, press, name):
        """Press a Save button and give the a-Shell link the page then goes to."""
        self.page.evaluate("() => { sessionStorage.clip = ''; }")
        press()
        self.page.wait_for_function("() => sessionStorage.clip !== ''")
        flags = "" if not self.state()["back"] else " --back"
        return "ashell:" + urllib.parse.quote("cd\npython3 ~/Documents/oprun.py%s --save %s" % (flags, name))

    # ---- results ----

    def test_only_real_results_are_taken(self):
        before = self.state()
        for mark in ("#r-3%2E1-test-ANTHROPIC_API_KEY-hacked", "#r-x-test-ANTHROPIC_API_KEY-works", "#r-3%2E1-boom-a-b", "#r-", "#r-%-%-%",
                     "#r-3%2E1-save-..%2Fevil%2Epy:X", "#r-3%2E1-save-%3Cimg%20src%3Dx%3E:X", "#r-3%2E1-test-" + KEY + "-works", "#r-3%2E1-check-" + KEYS["HF_TOKEN"] + "-unknown", "#nothere", "#r-3%2E1-find-" + "a" * 4000):
            page = self.open(mark)
            self.assertEqual(page.inner_text("#news"), "", mark)
            now = json.loads(page.evaluate("localStorage.getItem('oprun-site')"))
            self.assertEqual((now["log"], now["keys"], now["found"]), (before["log"], before["keys"], before["found"]), mark)
            page.close()

    def test_results_add_up(self):
        for mark in ("save-a%2Epy:K_KEY", "save-b%2Epy:K_KEY", "save-a%2Epy:", "test-HF_TOKEN-works", "test-HF_TOKEN-nokey", "find-a%2F%2Fb%2Epy:K_KEY"):
            before = json.loads(self.page.evaluate("localStorage.getItem('oprun-site')"))
            self.page.close()
            self.page = self.open("#r-3%2E1-" + mark)
        self.assertEqual([f["path"] for f in before["found"]], ["a.py", "b.py"])
        self.assertEqual(self.state()["keys"]["HF_TOKEN"]["said"], "works")  # "no key was copied" says nothing new about it
        self.page.click("#found button")
        self.assertIn("Give a file name", self.page.inner_text("#toast"))
        self.assertEqual(self.state()["runs"], [])

    def test_an_older_oprun_is_offered_the_update(self):
        for version, words, lines in (("2%2E1", "Update oprun to 3.1", 3), ("3%2E0", "Update oprun to 3.1", 3), ("3%2E0%2E9", "Update oprun to 3.1", 3), ("3%2E1", "Test the copied key", 2),
                                      ("3%2E1%2E1", "Test the copied key", 2), ("10%2E0", "Test the copied key", 2)):
            self.page = self.open("#r-%s-setup-ready" % version)
            self.assertEqual((self.page.inner_text("#setup"), len(self.line("#setup"))), (words, lines), version)

    def test_starting_over_in_the_middle_of_a_change(self):
        self.other_window([{"label": "a", "key": "K_KEY", "script": "a.py", "args": "", "hand": False}])
        self.page.click("#runs summary")
        self.page.click("#runs >> text=Edit")
        self.tab("help")
        self.fold("remove")
        self.page.click("#wipe")
        for name in ("one", "two"):
            self.tab("scripts")
            self.fold("maker")
            self.assertEqual(self.page.inner_text("#rsave"), "Save the button")
            self.page.fill("#rkey", "K_KEY")
            self.page.fill("#rfile", name + ".py")
            self.page.click("#rsave")
        self.assertEqual([r["label"] for r in self.state()["runs"]], ["One", "Two"])

    def test_each_tab_remembers_its_place(self):
        self.tab("keys")
        self.page.evaluate("scrollTo(0, 500)")
        self.tab("home")
        self.assertEqual(self.page.evaluate("scrollY"), 0)
        self.tab("keys")
        self.assertEqual(self.page.evaluate("scrollY"), 500)

    def test_strange_names_are_only_ever_text(self):
        self.page = self.open("#r-3%2E1-find-%3Cb%3Ex%2Epy:K-ok%2Epy:MY_KEY-a%22b%2Epy:K-a%3Bb%2Epy:K-%2E%2E%2Fx%2Epy:K-ok2%2Epy:bad%20key")
        self.assertEqual([f["path"] for f in self.state()["found"]], ["ok.py"])
        self.assertEqual(self.page.locator("#found b").count(), 1)

    def test_result_from_the_clipboard(self):
        self.tab("help")
        self.page.uncheck("#comeback")
        self.tab("home")
        self.assertEqual(self.line("#setup")[2], "python3 ~/Documents/oprun.py --setup")
        self.assertTrue(self.page.is_visible("#bring"))
        for text, words in ((KEY, "not a result"), ("shopping", "no result to bring in"), ("x" * len(CLEARED) + " r-3%2E1-test-HF_TOKEN-works", "no result to bring in"), (CLEARED, "left no result")):
            self.page.evaluate("t => { sessionStorage.clip = t; }", text)
            self.page.click("#bring")
            self.page.wait_for_function("w => document.getElementById('toast').innerText.includes(w)", arg=words)
            self.assertEqual(self.news(), "")
        self.assertNotIn(KEY, self.page.evaluate("JSON.stringify(localStorage)"))
        self.page.evaluate("t => { sessionStorage.clip = t; }", CLEARED + " r-3%2E1-test-HF_TOKEN-refused")
        self.page.click("#bring")
        self.page.wait_for_selector("#news .bad")
        self.assertIn("Hugging Face: the key was refused.", self.news())
        self.assertEqual(self.page.get_attribute("#news a", "href"), "https://huggingface.co/settings/tokens")

    def test_every_word_oprun_can_send_is_known(self):
        with open(os.path.join(HERE, "oprun.py"), encoding="utf-8") as stream:
            source = stream.read()
        words = set(re.findall(r'^        "([a-z]+)": "', source, re.M)) | {"nokey", "looksright", "unknown"}
        self.assertGreater(len(words), 9)
        for word in words:
            self.page = self.open("#r-3%2E1-test-OPENAI_API_KEY-" + word)
            self.assertIn("OpenAI: ", self.news(), word)
            self.assertNotIn("undefined", self.page.inner_text("body"))

    def test_result_shows_once_and_only_where_it_belongs(self):
        self.page = self.open("#r-3%2E1-test-OPENAI_API_KEY-works")
        self.page.reload()
        self.assertEqual(self.news(), "")
        self.assertEqual(len(self.state()["log"]), 1)
        self.page = self.open("#r-3%2E1-test-OPENAI_API_KEY-works")
        self.tab("keys")
        self.tab("home")
        self.assertEqual(self.news(), "")

    def test_two_windows_agree(self):
        other = self.open("#r-3%2E1-test-GROQ_API_KEY-works")
        self.page.wait_for_selector('#rack [data-key="GROQ_API_KEY"]')
        other.close()

    # ---- keys never stay ----

    def test_a_key_in_any_box_is_wiped(self):
        for tab, folds, box in (("home", (), "#q"), ("home", (), "#qfile"), ("scripts", ("maker",), "#rname"), ("scripts", ("maker",), "#rkey"),
                                ("scripts", ("maker",), "#rfile"), ("scripts", ("maker",), "#rargs"), ("scripts", ("checker",), "#codename"),
                                ("keys", (), "#ownname"), ("help", (), "#err")):
            self.tab(tab)
            for name in folds:
                self.fold(name)
            self.page.fill(box, "x " + KEYS["OPENAI_API_KEY"] if box != "#ownname" else KEYS["OPENAI_API_KEY"])
            self.assertEqual(self.page.input_value(box), "", box)
        self.tab("keys")
        self.page.click("#key-OPENAI_API_KEY button")
        self.page.fill("#kblink", KEY)
        self.assertEqual(self.page.input_value("#kblink"), "")
        self.page.click("#keybox >> text=Close")
        self.fold("leaks")
        self.page.fill("#leak", "\n".join(KEYS.values()))
        self.tab("scripts")
        self.fold("checker")
        self.page.fill("#code", "k = '%s'" % KEY)
        everything = self.page.evaluate("JSON.stringify(localStorage)") + self.page.url
        for value in KEYS.values():
            self.assertNotIn(value, everything)

    def test_leak_finder(self):
        self.tab("keys")
        self.fold("leaks")
        marked = [v for n, v in KEYS.items() if n not in ("MISTRAL_API_KEY", "DEEPGRAM_API_KEY")]
        self.page.fill("#leak", "start\n" + "\n".join("a=%s;" % v for v in marked) + "\nend")
        self.assertIn("Found %d keys" % len(marked), self.page.inner_text("#leaksays"))
        self.page.click("text=Copy the safe version")
        self.assertEqual(self.clipped(), "start\n" + "a=[key hidden];\n" * len(marked) + "end")
        self.page.fill("#leak", "nothing here, task_0123456789abcdef0123456789abcdef")
        self.assertIn("No keys that this page knows", self.page.inner_text("#leaksays"))
        self.page.fill("#leak", "")
        self.assertEqual(self.page.inner_text("#leaksays"), "")

    # ---- buttons ----

    def test_button_maker(self):
        self.tab("scripts")
        self.fold("maker")
        for name, script, args, words in (("MY KEY", "a.py", "", "letters, numbers and _ only"), ("K", "a.txt", "", "ends in .py"), ("K", "../a.py", "", "ends in .py"),
                                          ("K", "a;b.py", "", "ends in .py"), ("K", "a\"b.py", "", "ends in .py"), ("K", "a.py", "$(x)", "The words after it"), ("K", "a.py", "a | b", "The words after it"),
                                          ("K", "a.py", "~/x", "The words after it"), ("K", "x/claudekey.py", "", "claudekey.py needs"), ("K", "a//b.py", "", "ends in .py"), ("K", "/etc/a.py", "", "ends in .py")):
            for box, value in (("#rkey", name), ("#rfile", script), ("#rargs", args)):
                self.page.fill(box, value)
            self.assertIn(words, self.page.inner_text("#rwhy"), (name, script, args))
            self.assertIsNone(self.href("#rtry"))
            self.page.click("#rsave")
            self.assertEqual(self.state()["runs"], [])
        for script, args, hand, line in (("a.py", "", False, "ANTHROPIC_API_KEY ~/Documents/a.py"), ("sub/a b.py", "--n 3 x=1", False, 'ANTHROPIC_API_KEY "sub/a b.py" --n 3 x=1'),
                                         ("~/Documents/c.py", "", True, "--paste ANTHROPIC_API_KEY ~/Documents/c.py")):
            for box, value in (("#rname", "B"), ("#rkey", "ANTHROPIC_API_KEY"), ("#rfile", script), ("#rargs", args)):
                self.page.fill(box, value)
            self.page.set_checked("#rhand", hand)
            self.assertEqual(self.line("#rtry"), ["cd", "python3 ~/Documents/oprun.py " + line])
            self.assertEqual(self.page.inner_text("#rshow"), "python3 ~/Documents/oprun.py " + line)
            self.page.click("#rsave")
            self.assertTrue(self.page.is_visible("#runs"))
            self.tab("scripts")
        self.assertEqual(len(self.state()["runs"]), 3)

    def test_change_move_remove_and_undo(self):
        self.page = self.open("#r-3%2E1-find-a%2Epy:K_KEY-b%2Epy:K_KEY-morning_report%2Epy:K_KEY")
        for _ in range(3):
            self.page.click("#found button >> nth=0")
        self.tab("home")
        self.page.click("#runs li >> nth=2 >> summary")
        self.page.click("#runs li >> nth=2 >> text=Move up")
        self.assertEqual([r["label"] for r in self.state()["runs"]], ["A", "Morning report", "B"])
        self.page.click("#runs li >> nth=0 >> summary")
        self.page.click("#runs li >> nth=0 >> text=Remove")
        self.assertEqual(len(self.state()["runs"]), 2)
        self.page.click("#toast button")
        self.assertEqual([r["label"] for r in self.state()["runs"]], ["A", "Morning report", "B"])
        self.page.click("#runs li >> nth=1 >> summary")
        self.page.click("#runs li >> nth=1 >> text=Copy link")
        self.assertEqual(self.clipped(), "ashell:cd%0Apython3%20~%2FDocuments%2Foprun.py%20K_KEY%20~%2FDocuments%2Fmorning_report.py")
        self.page.click("#runs li >> nth=1 >> text=Edit")
        self.assertEqual(self.page.input_value("#rname"), "Morning report")
        self.page.fill("#rname", "Dawn")
        self.assertEqual(self.page.inner_text("#rsave"), "Save the change")
        self.page.click("#rsave")
        self.assertEqual([r["label"] for r in self.state()["runs"]], ["A", "Dawn", "B"])

    def test_ask(self):
        self.assertIsNone(self.href("#qgo"))
        self.page.fill("#q", "hi")
        self.assertEqual(self.line("#qgo")[1], "python3 ~/Documents/oprun.py --ask --words aGk")
        words = "~~~???>>>\u00ff\u2603 $(ls)"  # gives the two signs that a link must not hold
        self.page.fill("#q", words)
        coded = self.line("#qgo")[1].split(" ")[-1]
        self.assertRegex(coded, r"\A[A-Za-z0-9_-]+\Z")
        self.assertRegex(coded, "[_-]")
        self.assertEqual(base64.urlsafe_b64decode(coded + "=" * (-len(coded) % 4)).decode("utf-8"), words)
        self.page.fill("#q", "hi")
        self.page.fill("#qfile", "../x.txt")
        self.assertIsNone(self.href("#qgo"))
        self.page.fill("#qfile", "a.pdf")
        self.assertEqual(self.line("#qgo")[1], "python3 ~/Documents/oprun.py --file --words aGk ~/Documents/a.pdf")
        self.page.fill("#q", "")
        self.assertEqual(self.line("#qgo")[1], "python3 ~/Documents/oprun.py --file ~/Documents/a.pdf")
        self.page.fill("#qfile", "")
        self.page.fill("#q", "x" * 5000)
        self.assertIn("too long", self.page.inner_text("#qwhy"))

    # ---- the checker ----

    def check(self, code):
        self.page.fill("#code", code)
        return self.page.inner_text("#codesays").replace("\u2011", "-")

    def test_script_checker(self):
        self.tab("scripts")
        self.fold("checker")
        for code, wanted, unwanted in (
                ("import anthropic\nc = anthropic.Anthropic()\n", ("That works here", "ANTHROPIC_API_KEY"), ("may print",)),
                ("import openai\n", ("OpenAI's library, which has no iPhone version",), ()), ("from google import genai\n", ("Google's Gemini library",), ()),
                ("import anthropic\nx = anthropic.AsyncAnthropic()\n", ("AsyncAnthropic, which",), ("That works here",)),
                ("import os\nk = os.environ['OPENAI_API_KEY']\nprint(k)\n", ("Line 3 may print the key", "OPENAI_API_KEY"), ()),
                ("import os\nk = os.environ['OPENAI_API_KEY']\nprint('ok')\nprint(len('k'))\n", ("OPENAI_API_KEY",), ("may print",)),
                ("import os\nprint(os.getenv('MY_TOKEN'))\n", ("Line 2 may print the key", "MY_TOKEN"), ()),
                ("import os\nkey = os.getenv('MY_TOKEN')\nopen('x','w').write(key)\n", ("Line 3 may write the key",), ()),
                ("print('hello')\n", ("does not ask for a key",), ("may print",)), ("# print(api_key)\n", ("does not ask for a key",), ("may print",)),
                ("import os\nk = os.environ['MY_TOKEN']\n# print(k)\n", ("MY_TOKEN",), ("may print",)),
                ("import os\nprint(os.environ['HOME'])\n", ("does not ask for a key",), ("may print",))):
            said = self.check(code)
            for words in wanted:
                self.assertIn(words, said, code)
            for words in unwanted:
                self.assertNotIn(words, said, code)

    def test_taking_a_key_out(self):
        self.tab("scripts")
        self.fold("checker")
        claude, openai, odd = KEY, KEYS["OPENAI_API_KEY"], "sk_live_" + "Ab3x" * 8
        for code, wanted in (
                ('k = "%s"\nprint(1)\n' % claude, 'import os\nk = os.environ["ANTHROPIC_API_KEY"]\nprint(1)\n'),
                ("import os\nk = '%s'\n" % openai, 'import os\nk = os.environ["OPENAI_API_KEY"]\n'),
                ('import json, os\nh = {"a": "Bearer %s"}\n' % openai, 'import json, os\nh = {"a": "Bearer " + os.environ["OPENAI_API_KEY"]}\n'),
                ('u = "https://x/?k=%s&b=1"\n' % openai, 'import os\nu = "https://x/?k=" + os.environ["OPENAI_API_KEY"] + "&b=1"\n'),
                ('"""Notes."""\nfrom __future__ import annotations\nk = "%s"\n' % claude, '"""Notes."""\nfrom __future__ import annotations\nimport os\nk = os.environ["ANTHROPIC_API_KEY"]\n'),
                ('#!/usr/bin/env python3\n"""Two\nlines."""\nk = "%s"\n' % odd, '#!/usr/bin/env python3\n"""Two\nlines."""\nimport os\nk = os.environ["MY_KEY"]\n'),
                ('k = b"%s"\n' % openai, 'k = b"KEY_REMOVED"\n'), ('k = "%s %s"\n' % (openai, claude), 'k = "KEY_REMOVED KEY_REMOVED"\n'),
                ("# %s\nx = 1\n" % claude, "# KEY_REMOVED\nx = 1\n")):
            self.page.fill("#code", code)
            self.assertTrue(self.page.is_visible("#codefix"))
            self.page.click("#codefix")
            got = self.page.input_value("#code")
            self.assertEqual(got, wanted)
            compile(got, "x", "exec")
            self.assertFalse(self.page.is_visible("#codefix"))

    def test_saving_needs_a_name_and_no_key(self):
        self.tab("scripts")
        self.fold("checker")
        for code, name, words in (("", "a.py", "Paste a script first"), ("x = 1", "", "Give it a name"), ("x = 1", "a.txt", "ends in .py"), ("x = 1", "../a.py", "ends in .py"),
                                  ("x = 1", "oprun.py", "ends in .py"), ("k = '%s'" % KEY, "a.py", "Take the key out first")):
            self.page.fill("#code", code)
            self.page.fill("#codename", name)
            self.page.click("#codesave")
            self.assertIn(words, self.page.inner_text("#codewhy"), name)
        self.assertEqual(self.clipped(), "")

    # ---- keys ----

    def test_key_details(self):
        self.tab("keys")
        self.page.click("#key-HF_TOKEN button")
        self.page.fill("#kblink", "javascript:alert(1)")
        self.assertIn("Use a link copied in 1Password", self.page.inner_text("#kbody"))
        self.page.fill("#kblink", "https://start.1password.com/open/i?a=1&v=2&i=3&h=my.1password.com")
        self.assertEqual(self.href("#kbody a:has-text('Open it in 1Password')"), "https://start.1password.com/open/i?a=1&v=2&i=3&h=my.1password.com")
        self.page.fill("#kbrenew", "2027-03-31")
        self.page.check("#kbody input[type=checkbox]")
        self.page.click("#keybox >> text=Close")
        self.assertEqual({k: v for k, v in self.state()["keys"]["HF_TOKEN"].items() if k in ("renew", "shown")}, {"renew": "2027-03-31", "shown": True})
        self.page.fill("#ownname", "MY SERVICE")
        self.page.click("#ownadd")
        self.assertIn("letters, numbers and _ only", self.page.inner_text("#ownwhy"))
        self.page.fill("#ownname", "MY_SERVICE_KEY")
        self.page.click("#ownadd")
        self.page.click("#key-MY_SERVICE_KEY button")
        self.assertEqual(self.line("#kbody .btn.main")[1], "python3 ~/Documents/oprun.py --back --check MY_SERVICE_KEY")
        self.page.click("text=Remove this key's name")
        self.assertEqual(self.page.locator("#key-MY_SERVICE_KEY").count(), 0)

    def test_calendar_reminder(self):
        self.tab("keys")
        self.page.click("#key-HF_TOKEN button")
        self.page.click("text=Add a calendar reminder")
        self.assertIn("Choose a date first", self.page.inner_text("#toast"))
        self.page.fill("#kbrenew", "2026-12-31")
        self.page.evaluate("navigator.canShare = () => true; navigator.share = d => { d.files[0].text().then(t => { window.__file = [d.files[0].name, d.files[0].type, t]; }); return Promise.resolve(); }; 0")
        self.page.click("text=Add a calendar reminder")
        self.page.wait_for_function("() => window.__file")
        name, kind, text = self.page.evaluate("window.__file")
        self.assertEqual((name, kind), ("new-key.ics", "text/calendar"))
        self.assertIn("DTSTART;VALUE=DATE:20261231\r\nDTEND;VALUE=DATE:20270101\r\nSUMMARY:Make a new Hugging Face key\r\n", text)
        self.assertTrue(text.startswith("BEGIN:VCALENDAR\r\n") and text.endswith("END:VCALENDAR\r\n"))

    # ---- help ----

    def test_every_message_oprun_prints_finds_its_fix(self):
        self.tab("help")
        for message, fix in (("No key yet: there is no text to use.", "clears what you copied after 90"), ("No key yet: iOS did not allow the paste (tap Allow Paste when it asks).", "tap Allow Paste"),
                             ("No key yet: the clipboard could not be read.", "Add --paste"), ("oprun can't tell which company that is for, so add its name", "More than one company"),
                             ("The key does not work: Claude refused it.", "The company refused it"), ("Stopped: the account is out of credit.", "Max, Ultra and Team"),
                             ("ModuleNotFoundError: No module named 'anthropic'", "through oprun"), ("ModuleNotFoundError: No module named 'pandas'", "Try pip install"),
                             ("can't open file '/x/oprun.py': [Errno 2] No such file or directory", "not installed"), ("Stopped: there is no file at /x/a.py", "Find my scripts"),
                             ("The download does not match its fingerprint, so it was thrown away.", "ten minutes"), ("Not an actual shell", "Update a-Shell"),
                             ("Not tested: no usable answer. Check the internet", "VPN"), ("Stopped: Claude is very busy.", "Nothing is wrong"), ("nothing happens", "Type q")):
            self.page.fill("#err", message)
            said = self.page.inner_text("#fixes").replace("\u2011", "-")
            self.assertIn(fix, said, message)
            self.assertLessEqual(self.page.locator("#fixes li").count(), 2, message)
        self.page.fill("#err", "zzz")
        self.assertIn("No match for that", self.page.inner_text("#fixes"))

    def test_search(self):
        for words, wanted, there in (("dark", "Colors and text size", "look"), ("groq", "Groq", "key-GROQ_API_KEY"), ("a-shell commands", "a-Shell commands", "commands"),
                                     ("back up", "Back up and restore", "backup"), ("reply", "Write a reply", "starters"), ("pickfolder", "pickFolder", None)):
            self.page.click("#find")
            self.page.fill("#sq", words)
            first = self.page.locator("#hits button").first
            self.assertIn(wanted, first.inner_text().replace("\u2011", "-"), words)
            self.page.keyboard.press("Enter")
            self.assertFalse(self.page.is_visible("#search"))
            if there:
                self.assertTrue(self.page.is_visible("#" + there), words)
                box = self.page.locator("#" + there).bounding_box()
                self.assertTrue(-5 <= box["y"] < 800, (words, box))
        self.page.click("#find")
        self.page.fill("#sq", "qqqq")
        self.assertIn("Nothing here", self.page.inner_text("#hits"))
        self.page.click("#search >> text=Close")

    def test_backup_round_trip_and_bad_backups(self):
        self.page = self.open("#r-3%2E1-find-a%2Epy:K_KEY")
        self.page.click("#found button")
        self.tab("help")
        self.fold("backup")
        self.page.click("#bcopy")
        saved = self.clipped()
        self.fold("remove")
        self.page.click("#wipe")
        self.assertEqual(self.state()["runs"], [])
        for bad in ("", "x", "[]", "{}", '{"v":2}', "null"):
            self.page.fill("#btext", bad)
            self.page.click("#brestore")
            self.assertIn("not a backup", self.page.inner_text("#bwhy"))
        self.page.fill("#btext", saved)
        self.page.click("#brestore")
        self.assertIn("Restored 1 button.", self.page.inner_text("#bwhy"))
        self.assertEqual(self.state()["runs"][0]["script"], "a.py")
        nasty = {"v": 3, "tab": "<x>", "runs": [{"label": "x", "key": "K", "script": "a.py", "args": "; rm -rf /"}, {"label": KEY, "key": "K", "script": "b.py", "args": ""}, None, 7],
                 "keys": {"A B": {"shown": True}, "OK_KEY": {"shown": True, "link": "javascript:alert(1)", "said": "constructor"}}, "drafts": {"q": KEY}, "log": [{"words": KEY}], "size": "9", "top": None}
        self.page.fill("#btext", json.dumps(nasty))
        self.page.click("#brestore")
        now = self.state()
        self.assertEqual((now["runs"], list(now["keys"]), now["keys"]["OK_KEY"]["link"], now["keys"]["OK_KEY"]["said"], now["log"], now["size"]),
                         ([{"label": "", "key": "K", "script": "b.py", "args": "", "hand": False}], ["OK_KEY"], "", "", [], "normal"))
        self.assertNotIn(KEY, self.page.evaluate("JSON.stringify(localStorage)"))
        self.page.click("#toast button")
        self.assertEqual(self.state()["runs"][0]["script"], "a.py")

    def test_fingerprint_button(self):
        self.tab("help")
        self.fold("files")
        self.page.click("#fpgo")
        self.page.wait_for_selector("#fpsays.good")
        for name in ("oprun.py", "install.sh"):
            self.context.route("**/" + name, lambda route: route.fulfill(body="changed"))
            self.page.click("#fpgo")
            self.page.wait_for_selector("#fpsays.bad")
            self.context.unroute("**/" + name)
            self.page.click("#fpgo")
            self.page.wait_for_selector("#fpsays.good")

    # ---- keeping and looking ----

    def test_everything_is_kept(self):
        self.page.fill("#q", "a draft")
        self.tab("scripts")
        self.fold("maker")
        self.page.fill("#rfile", "kept.py")
        self.page.set_checked("#rhand", True)
        self.tab("help")
        self.page.check("input[name=look][value=dark]", force=True)
        self.page.check("input[name=size][value=big]", force=True)
        self.page.evaluate("scrollTo(0, 400)")
        self.page.wait_for_timeout(100)
        self.page.reload()
        self.page.wait_for_timeout(200)
        self.assertTrue(self.page.is_visible("#help"))
        self.assertEqual(self.page.evaluate("[document.documentElement.dataset.look, document.documentElement.dataset.size]"), ["dark", "big"])
        self.assertAlmostEqual(self.page.evaluate("scrollY"), 400, delta=3)
        self.tab("scripts")
        self.assertEqual((self.page.input_value("#rfile"), self.page.is_checked("#rhand")), ("kept.py", True))
        self.assertTrue(self.page.evaluate("document.getElementById('maker').open"))
        self.tab("home")
        self.assertEqual(self.page.input_value("#q"), "a draft")
        self.assertTrue(self.href("#qgo"))

    def test_damaged_or_missing_storage(self):
        for bad in ("{", "7", "null", '{"v":3,"keys":7,"runs":{},"log":"x","found":[1],"drafts":[],"open":[5]}', '{"v":3,"keys":{"A":null}}',
                    '{"v":3,"tab":["home"],"look":["dark"],"size":["big"],"setup":{"version":["3.0"],"at":1},"found":[{"path":["a.py"],"key":["K"]}],"keys":{"A":{"shown":true,"said":["works"],"renew":["2027-01-01"]}}}'):
            self.page.evaluate("b => localStorage.setItem('oprun-site', b)", bad)
            self.page.reload()
            self.assertTrue(self.page.is_visible("#setup"), bad)
        context = self.browser.new_context()
        context.add_init_script("Object.defineProperty(window, 'localStorage', {get() { throw new Error('no'); }})")
        page = context.new_page()
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.goto(self.web + "/")
        self.assertIn("not letting the page save", page.inner_text("#toast"))
        page.click('.tabs a[href="#keys"]')
        self.assertTrue(page.is_visible("#shelf"))
        context.close()

    def test_fits_every_width_and_text_size(self):
        for width in (320, 375, 430, 1100):
            self.page.set_viewport_size({"width": width, "height": 800})
            for size in ("normal", "big", "huge"):
                self.page.evaluate("s => document.documentElement.dataset.size = s", size)
                for tab in ("home", "scripts", "keys", "help"):
                    self.tab(tab)
                    self.page.evaluate("t => document.querySelectorAll('#' + t + ' details').forEach(d => { d.open = true; })", tab)
                    wide = self.page.evaluate("""() => [...document.querySelectorAll('main *, .tabs *, .top *')].filter(e => { const r = e.getBoundingClientRect();
                        return r.width && (r.right > innerWidth + 1 || r.left < -1) && !e.closest('pre,.sr,datalist'); }).map(e => e.tagName + '.' + e.className + '#' + e.id + ' ' + e.textContent.slice(0, 30)).slice(0, 5)""")
                    self.assertEqual(wide, [], (width, size, tab))
                    self.assertLessEqual(self.page.evaluate("document.documentElement.scrollWidth"), width)

    def test_targets_are_big_enough_to_tap(self):
        for tab in ("home", "scripts", "keys", "help"):
            self.tab(tab)
            self.page.evaluate("t => document.querySelectorAll('#' + t + ' details').forEach(d => { d.open = true; })", tab)
            small = self.page.evaluate("""() => [...document.querySelectorAll('button, .btn, input, textarea, summary, .tabs a, .tag')].filter(e => { const r = (e.closest('label.check, .seg label') || e).getBoundingClientRect();
                return r.width && (r.height < 43.5 || r.width < 43.5); }).map(e => e.outerHTML.slice(0, 80))""")
            self.assertEqual(small, [], tab)

    def test_security_rule(self):
        self.start()
        page = self.open("#r-3%2E1-test-ANTHROPIC_API_KEY-works")
        page.wait_for_selector("#news .good")
        self.assertEqual(page.inner_text('#rack [data-key="ANTHROPIC_API_KEY"] .name'), "Claude")
        self.assertEqual(self.errors, [])
        page.evaluate("""() => { const s = document.createElement('script'); s.textContent = 'window.__bad = 1'; document.body.appendChild(s); }""")
        self.assertIsNone(page.evaluate("() => window.__bad || null"))  # nothing but the page's own program runs
        self.assertEqual(page.evaluate("() => fetch('%s/x').then(() => 'sent', () => 'stopped')" % self.companies), "stopped")
        self.assertEqual(Companies.seen, [])
        self.errors[:] = []

    def test_an_old_window_never_writes_over_a_newer_result(self):
        self.page.evaluate("""() => { const s = JSON.parse(localStorage.getItem('oprun-site'));
            s.keys.HF_TOKEN = {shown: true, said: 'works', at: 1, link: '', renew: ''}; localStorage.setItem('oprun-site', JSON.stringify(s)); }""")
        self.page.evaluate("dispatchEvent(new Event('pagehide'))")
        self.assertEqual(self.state()["keys"]["HF_TOKEN"]["said"], "works")
        self.page.evaluate("dispatchEvent(new Event('pageshow'))")
        self.assertTrue(self.page.is_visible('#rack [data-key="HF_TOKEN"]'))

    def other_window(self, runs=None, said=""):
        """What a second window saves while this one is open."""
        self.page.evaluate("""([runs, said]) => { const s = JSON.parse(localStorage.getItem('oprun-site'));
            if (runs) { s.runs = runs; } if (said) { s.keys.HF_TOKEN = Object.assign({shown: false, link: '', renew: ''}, s.keys.HF_TOKEN, {said: said, at: Date.now() + Math.random()}); }
            localStorage.setItem('oprun-site', JSON.stringify(s)); dispatchEvent(new Event('pageshow')); }""", [runs, said])

    def test_an_open_key_card_keeps_its_edits_after_a_newer_result(self):
        self.tab("keys")
        self.page.click("#key-HF_TOKEN button")
        for change in (lambda: self.page.fill("#kbrenew", "2027-03-31"), lambda: self.page.fill("#kblink", "https://start.1password.com/open/i?a=1"),
                       lambda: self.page.check("#kbody input[type=checkbox]")):
            self.other_window(said="works")
            change()
        kept = self.state()["keys"]["HF_TOKEN"]
        self.assertEqual((kept["said"], kept["renew"], kept["link"], kept["shown"]), ("works", "2027-03-31", "https://start.1password.com/open/i?a=1", True))

    def test_a_change_never_lands_on_the_wrong_button(self):
        one, two = ({"label": n, "key": "K_KEY", "script": n + ".py", "args": "", "hand": False} for n in ("a", "b"))
        self.other_window([one, two])
        for name in ("b", "c"):
            self.page.click("#runs li:nth-child(2) summary")
            self.page.click("#runs li:nth-child(2) >> text=Edit")
            self.page.evaluate("dispatchEvent(new Event('pageshow'))")  # back again, with nothing new
            self.page.fill("#rname", name)
            self.page.click("#rsave")
            self.assertEqual([r["label"] for r in self.state()["runs"]], ["a", name])
        self.page.click("#runs li:nth-child(2) summary")
        self.page.click("#runs li:nth-child(2) >> text=Edit")
        self.other_window([two, one])
        self.page.fill("#rname", "changed")
        self.page.click("#rsave")
        self.assertEqual([r["label"] for r in self.state()["runs"]], ["b", "a", "changed"])

    def test_opens_with_no_signal(self):
        self.start()
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Web, directory=HERE))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        page = self.context.new_page()
        page.goto("http://127.0.0.1:%d/" % server.server_address[1])
        page.wait_for_selector("#todo li.done:last-child")  # "Opens with no signal" gets its tick
        page.reload()
        page.wait_for_function("() => navigator.serviceWorker.controller !== null")
        server.shutdown()
        server.server_close()
        page.goto("about:blank")
        page.goto("http://127.0.0.1:%d/" % server.server_address[1])
        self.assertEqual(page.inner_text("h1 >> nth=0"), "Lend a key to a script, for one run")
        page.click('.tabs a[href="#keys"]')
        self.assertEqual(page.locator("#shelf li").count(), 16)
        self.assertEqual(page.evaluate("() => document.fonts.load('700 20px Zilla').then(f => f.length)"), 1)

    def test_works_as_a_home_screen_app(self):
        self.context.add_init_script("Object.defineProperty(navigator, 'standalone', {value: true})")
        self.page = self.open()
        self.assertEqual(self.line("#setup")[2], "python3 ~/Documents/oprun.py --clip --setup")
        self.assertTrue(self.page.is_visible("#bring"))
        phone = Phone(self.web, self.companies)
        phone.copy(KEY)
        shutil.copy(os.path.join(HERE, "oprun.py"), phone.docs)
        phone.practice()
        self.page.click("#setup")
        phone.tap(urllib.parse.quote("ashell:cd\npython3 ~/Documents/oprun.py --clip --setup", safe=":"))
        self.assertEqual(phone.back(), "")
        self.page.evaluate("Object.defineProperty(document, 'hidden', {configurable: true, value: false}); document.dispatchEvent(new Event('visibilitychange'))")
        self.assertIn("Back from a-Shell?", self.news())
        for ago, told in ((1000, True), (2000000, False)):  # half an hour later it is no longer about that
            self.tab("keys")
            self.page.evaluate("""ago => { const s = JSON.parse(localStorage.getItem('oprun-site')); s.away = Date.now() - ago; localStorage.setItem('oprun-site', JSON.stringify(s));
                dispatchEvent(new Event('pageshow')); document.dispatchEvent(new Event('visibilitychange')); }""", ago)
            self.assertEqual("Back from a-Shell?" in self.news(), told)
            self.assertEqual(self.page.is_visible("#home"), told)
        self.tab("home")
        self.page.evaluate("t => { sessionStorage.clip = t; }", phone.clipboard())
        self.page.click("#bring")
        self.page.wait_for_selector("#news .good")
        self.assertIn("Claude: the key works.", self.news())


if __name__ == "__main__":
    print("Using", os.environ.get("BROWSER", "webkit"), "and Python", sys.version.split()[0])
    unittest.main()
