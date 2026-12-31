"""Tests for the install page. Run: python3 tests/test_page.py

Each tap link is handled the way a-Shell's source handles it: drop the scheme,
percent-decode, run the command from a folder that is NOT Documents.
"""
import base64
import hashlib
import importlib.util
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
import functools
import http.server
import threading
import json
import urllib.parse
from html import escape as html_escape
from html import unescape as html_unescape
from html.parser import HTMLParser

HERE = os.path.dirname(os.path.abspath(__file__))
_UP = os.path.join(HERE, "..")
DIST = os.path.abspath(os.environ.get("CLAUDEKEY_DIST")
                       or (_UP if os.path.exists(os.path.join(_UP, "index.html")) else os.path.join(_UP, "dist")))
PAGE = os.path.join(DIST, "index.html")
TOOL = os.path.join(DIST, "claudekey.py")

spec = importlib.util.spec_from_file_location("claudekey", TOOL)
ck = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ck)
GOOD = "sk-ant-api03-" + "PAGEpage0123456789abcdefghijklmnopqrstuvwxyzABCDEFGH_-WWWW"
_BUILDER = os.path.join(DIST, "build_page.py") if os.path.exists(os.path.join(DIST, "build_page.py")) else os.path.join(DIST, "..", "build_page.py")
spec = importlib.util.spec_from_file_location("build_page", _BUILDER)
bp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bp)


class Reader(HTMLParser):
    def __init__(self):
        HTMLParser.__init__(self, convert_charrefs=True)
        self.links, self.ids, self.scripts, self.metas, self.stack, self.text = {}, [], {}, {}, [], []
        self._script = None
        self.external = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag not in ("meta", "link", "br", "img", "input", "hr"):
            self.stack.append(tag)
        if "id" in a:
            self.ids.append(a["id"])
        if tag == "a":
            self.links[a.get("id") or a.get("href")] = a.get("href")
        if tag == "meta" and a.get("name"):
            self.metas[a["name"]] = a.get("content", "")
        if tag == "script":
            self._script = a.get("id") or "inline"
            self.scripts[self._script] = ""
        for name in ("src", "href"):
            if tag in ("script", "link", "img", "iframe") and a.get(name, "").startswith("http"):
                self.external.append(a[name])

    def handle_endtag(self, tag):
        if tag == "script":
            self._script = None
        if self.stack and self.stack[-1] == tag:
            self.stack.pop()
        else:
            raise AssertionError("tag closed out of order: %s (open: %s)" % (tag, self.stack[-3:]))

    def handle_data(self, data):
        if self._script:
            self.scripts[self._script] += data
        elif "style" not in self.stack:
            self.text.append(data)


with open(PAGE, encoding="utf-8") as stream:
    HTML = stream.read()
DOC = Reader()
DOC.feed(HTML)
DOC.close()


def a_shell_command(link):
    """What a-Shell runs for a link (SceneDelegate.swift, openURLContexts, iPhone branch)."""
    assert link.startswith("ashell:")
    command = link[len("ashell:"):]
    if command.startswith("//"):
        command = command[2:]
    return urllib.parse.unquote(command, errors="strict")


class PageShape(unittest.TestCase):
    def test_document_basics(self):
        self.assertTrue(HTML.startswith("<!DOCTYPE html>"))
        self.assertEqual(DOC.stack, [], "every tag is closed")
        self.assertEqual(len(DOC.ids), len(set(DOC.ids)), "ids are unique")
        self.assertIn("<title>Claude key setup</title>", HTML)
        self.assertLess(len(DOC.metas["description"]), 300)
        self.assertIn("width=device-width", DOC.metas["viewport"])
        self.assertIn("viewport-fit=cover", DOC.metas["viewport"])
        for side in ("top", "bottom", "left", "right"):
            self.assertIn("env(safe-area-inset-%s,0px)" % side, HTML, "nothing sits under the notch or the home bar")
        self.assertIn('<body data-version="%s">' % ck.VERSION, HTML, "the page compares this with the phone's version")

    def test_no_outside_files_at_all(self):
        self.assertEqual(DOC.external, [], "scripts, styles, pictures and fonts all come from this site")
        self.assertIn('<link rel="apple-touch-icon" href="icon-180.png">', HTML)
        self.assertNotIn("fonts.googleapis.com", HTML)
        self.assertNotRegex(HTML.split("<style>")[1].split("</style>")[0], r"url\((?!data:font/woff2;base64,)", "styles load nothing by address")
        self.assertEqual(HTML.count("@font-face{"), 4)
        for name, size in (("icon-180.png", 180), ("icon-512.png", 512), ("icon-maskable-512.png", 512)):
            with open(os.path.join(DIST, name), "rb") as stream:
                head = stream.read(24)
            self.assertEqual(head[:8], b"\x89PNG\r\n\x1a\n", name)
            self.assertEqual((int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")), (size, size), name)
        self.assertNotIn("fetch(", HTML)
        self.assertNotIn("XMLHttpRequest", HTML)

    def test_no_unfilled_marks_and_no_secret(self):
        for mark in ("__VERSION__", "__CHECKS__", "__SHA__", "__INSTALL_LINK__", "__OFFLINE_LINK__", "__SAVE_LINK__", "__CHECK_LINK__", "__LATEST_LINK__", "__SOURCE_B64__",
                     "__ALL_LINK__", "__TASKS_JSON__", "__FIXES_HTML__", "__COMMANDS_HTML__", "__REPORT_HTML__", "__SHORTCUT_LINE__", "__ALL__",
                     "__GO_LINK__", "__TINY_LINK__", "__NEWS_HTML__", "__FONTS__", "__STAMP__", "__CSS__", "__JS__"):
            self.assertNotIn(mark, HTML)
        visible = " ".join(DOC.text)
        self.assertIsNone(re.search(r"sk-ant-[A-Za-z0-9_\-]{20,}", visible))

    def test_house_style(self):
        visible = " ".join(DOC.text)
        self.assertNotIn("\u2014", visible)
        self.assertNotIn("\u2013", visible)

    def test_facts_on_the_page_match_the_tool(self):
        visible = re.sub(r"\s+", " ", " ".join(DOC.text))
        with open(TOOL, "rb") as stream:
            data = stream.read()
        self.assertIn("Tool version %s." % ck.VERSION, visible)
        self.assertIn("Tool %s" % ck.VERSION, visible, "What is new names this version")
        self.assertIn("Site %s" % bp.SITE_VERSION, visible)
        self.assertIn(hashlib.sha256(data).hexdigest(), visible)
        self.assertIn(ck.KEY_PAGE, HTML)
        home = tempfile.mkdtemp()
        try:
            done = subprocess.run([sys.executable, TOOL, "selftest"], env=dict(os.environ, CLAUDEKEY_HOME=home),
                                  stdout=subprocess.PIPE, universal_newlines=True, timeout=120, check=False)
        finally:
            shutil.rmtree(home, ignore_errors=True)
        line = re.search(r"PRACTICE RUN: \d+ of \d+ passed", done.stdout).group(0)
        self.assertIn(line, visible)
        typed_commands = [html_unescape(found) for found in re.findall(r"<code>(python3 ~/Documents/claudekey\.py[^<]*)</code>", HTML)]
        self.assertGreater(len(typed_commands), 30)
        for typed in typed_commands:
            words = typed.split()[2:]
            if words and not words[0].startswith("-"):
                self.assertIn(words[0], ck.COMMANDS, typed)
            for flag in [w for w in words if w.startswith("--")]:
                self.assertIn(flag, ck.HELP + " --copy --chat --offline", typed)

    def test_copy_button_carries_the_exact_tool(self):
        with open(TOOL, "rb") as stream:
            data = stream.read()
        self.assertEqual(base64.b64decode(DOC.scripts["packed"].strip(), validate=True), data)
        self.assertTrue(all(byte < 128 for byte in data), "plain ASCII survives any clipboard")
        self.assertNotIn(b"\r", data)
        script = DOC.scripts["inline"]
        for needed in ("navigator.clipboard.writeText", "catch", "addEventListener(\"click\"", "showBox"):
            self.assertIn(needed, script)
        self.assertEqual(re.findall(r"(?<![.\w])(?:alert|confirm|prompt)\(", script), [], "no pop-up boxes")
        for banned in ("window.open", "clipboard.read", "sessionStorage", "document.cookie",
                       "fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket", "EventSource", "importScripts", "innerHTML", "document.write", "eval("):
            self.assertNotIn(banned, script)
        stored = [line.strip() for line in script.split("\n") if "localStorage" in line]
        self.assertEqual(len(stored), 3, "storage is touched in two guarded helpers and the Clear button only")
        for line in stored:
            self.assertTrue("try {" in line and '"claudekey-" + name' in line and "catch (error)" in line, line)
        self.assertEqual(sorted(set(re.findall(r'(?:recall|keep)\("([a-z]+)"', script))), ["favs", "last", "size", "steps", "theme"],
                         "only the theme, text size, ticks, last result and saved buttons are remembered")


SITE = "https://ryanhebert0511.github.io/h/claudekey"
with open(os.path.join(DIST, "install.sh"), encoding="utf-8") as stream:
    INSTALL_SH = stream.read()
with open(os.path.join(DIST, "install-all.sh"), encoding="utf-8") as stream:
    INSTALL_ALL_SH = stream.read()
with open(os.path.join(DIST, "go.sh"), encoding="utf-8") as stream:
    GO_SH = stream.read()
TASKS = json.loads(DOC.scripts["tasks"])
FAKE_PLUS = ("import os, sys\nhere = os.path.abspath(__file__)\n"
             "if '--finish-install' in sys.argv:\n    os.replace(here, os.path.join(os.path.dirname(here), 'ocr_plus.py'))\n"
             "    print('FAKE PLUS INSTALLED')\nelse:\n    print('FAKE PLUS REPORT')\n")


def pbpaste_script(clip):
    """sh lines that act like a-Shell's own pbpaste: code 1 and no output when there is no
    text, a line end added, help text (and no look at the clipboard) when given anything."""
    return ('if [ $# -gt 0 ]; then echo "Usage: pbpaste" >&2; exit 1; fi\necho read >> "%s.log"\n'
            'if [ ! -s "%s" ]; then exit 1; fi\ncat "%s"\n[ -z "$(tail -c 1 "%s")" ] || echo' % (clip, clip, clip, clip))


class Phone(unittest.TestCase):
    """A stand-in iPhone: a home folder with Documents, another current folder, fake clipboard tools."""

    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="ck-phone-")
        self.docs = os.path.join(self.home, "Documents")
        os.mkdir(self.docs)
        self.elsewhere = tempfile.mkdtemp(prefix="ck-group-")
        self.bin = tempfile.mkdtemp(prefix="ck-bin-")
        self.clip = os.path.join(self.bin, "clipboard.txt")
        open(self.clip, "w").close()
        for name, body in (("pbpaste", pbpaste_script(self.clip)), ("pbcopy", 'cat > "%s"' % self.clip),
                           ("python3", 'exec "%s" "$@"' % sys.executable)):
            path = os.path.join(self.bin, name)
            with open(path, "w") as out:
                out.write("#!/bin/sh\n%s\n" % body)
            os.chmod(path, 0o755)  # noqa: S103
        ck.PracticeHandler.seen = []
        self.server, self.root = ck.start_practice_server()
        self.env = {"HOME": self.home, "PATH": self.bin + ":/usr/local/bin:/usr/bin:/bin", "CLAUDEKEY_BASE_URL": self.root}

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        for folder in (self.home, self.elsewhere, self.bin):
            shutil.rmtree(folder, ignore_errors=True)

    def shell(self, line, stdin=None, extra=None):
        done = subprocess.run(["sh", "-c", line], cwd=self.elsewhere, env=dict(self.env, **(extra or {})), input=stdin,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, timeout=180, check=False)
        return done.returncode, done.stdout, done.stderr

    def tap(self, link_id):
        return self.shell(a_shell_command(DOC.links[link_id]))

    def tap_offline(self):
        argv = shlex.split(a_shell_command(DOC.links["install-offline"]))
        self.assertEqual(argv[0], "python3")
        done = subprocess.run(argv, cwd=self.elsewhere, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, timeout=120, check=False)
        return done.returncode, done.stdout, done.stderr

    def serve(self, folder):
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=folder)
        handler.log_message = lambda *args: None
        site = http.server.HTTPServer(("127.0.0.1", 0), handler)
        thread = threading.Thread(target=site.serve_forever, kwargs={"poll_interval": 0.02})
        thread.daemon = True
        thread.start()
        self.addCleanup(site.server_close)
        self.addCleanup(site.shutdown)
        return "http://127.0.0.1:%d" % site.server_address[1]


class TapLinks(Phone):
    def test_every_link_is_the_exact_line_it_should_be(self):
        want = {"install": "curl -fsSL %s/install.sh | sh" % SITE,
                "install-all": "curl -fsSL %s/install-all.sh | sh" % SITE,
                "t-all": "curl -fsSL %s/install-all.sh | sh" % SITE,
                "t-save": "python3 ~/Documents/claudekey.py",
                "t-check": "python3 ~/Documents/claudekey.py check --copy",
                "go": "curl -fsSL %s/go.sh | sh" % SITE,
                "again": "curl -fsSL %s/go.sh | sh" % SITE,
                "tiny": "python3 ~/Documents/claudekey.py test --back",
                "t-latest": "python3 ~/Documents/claudekey.py read --latest --chat --page",
                "t-new": "python3 ~/Documents/claudekey.py read --new --chat --page",
                "t-usage": "python3 ~/Documents/claudekey.py usage",
                "t-selftest": "python3 ~/Documents/claudekey.py selftest",
                "t-plus": "python3 ~/Documents/claudekey.py get-plus",
                "save": "python3 ~/Documents/claudekey.py",
                "check": "python3 ~/Documents/claudekey.py check --copy",
                "latest": "python3 ~/Documents/claudekey.py read --latest --chat --page"}
        for link_id, line in want.items():
            link = DOC.links[link_id]
            self.assertRegex(link, r"^ashell:[A-Za-z0-9\-._~%]+$", link_id)
            self.assertEqual(a_shell_command(link), line)
            self.assertEqual(link, "ashell:" + urllib.parse.quote(line, safe=""))
        self.assertIn("#   %s\n" % want["install"], INSTALL_SH)
        self.assertIn("#   %s\n" % want["install-all"], INSTALL_ALL_SH)
        self.assertIn("#   %s\n" % want["go"], GO_SH)

    def test_offline_link_is_plain_and_decodable(self):
        link = DOC.links["install-offline"]
        self.assertRegex(link, r"^ashell:[A-Za-z0-9\-._~%]+$")
        command = a_shell_command(link)
        self.assertRegex(command, r"^[A-Za-z0-9 _\-=.,'()\"]+$")
        self.assertEqual(command.count('"'), 2)
        for risky in ("$", "~", "`", "\\", ";", "|", "&", ">", "<", "*", "?", "[", "#", "!", "/", "\n"):
            self.assertNotIn(risky, command)
        self.assertLess(len(link), 48000)

    def test_offline_install_tap(self):
        code, out, err = self.tap_offline()
        self.assertEqual((code, err), (0, ""), out[-400:] + err[-400:])
        self.assertRegex(out, r"PRACTICE RUN: (\d+) of \1 passed")
        with open(os.path.join(self.docs, "claudekey.py"), "rb") as got, open(TOOL, "rb") as want:
            self.assertEqual(got.read(), want.read())
        self.assertEqual(sorted(os.listdir(self.docs)), ["claudekey.py"])
        self.assertEqual(os.listdir(self.elsewhere), [])
        self.assertEqual(ck.PracticeHandler.seen, [])

    def test_damaged_offline_link_writes_nothing(self):
        link = DOC.links["install-offline"]
        middle = len(link) // 2
        swapped = link[:middle] + ("A" if link[middle] != "A" else "B") + link[middle + 1:]
        argv = shlex.split(a_shell_command(swapped))
        done = subprocess.run([sys.executable] + argv[1:], cwd=self.elsewhere, env={"HOME": self.home, "PATH": "/usr/bin:/bin"},
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, timeout=60, check=False)
        self.assertNotEqual(done.returncode, 0)
        self.assertEqual(os.listdir(self.docs), [])

    def test_install_then_save_then_check_then_latest(self):
        self.tap_offline()
        with open(self.clip, "w") as stream:
            stream.write(GOOD)
        code, out, err = self.tap("save")
        self.assertEqual((code, err), (0, ""), out + err)
        self.assertIn("VALID", out)
        self.assertNotIn(GOOD, out)
        with open(os.path.join(self.docs, ".claudekey", "key")) as stream:
            self.assertEqual(stream.read().strip(), GOOD)
        with open(self.clip) as stream:
            self.assertEqual(stream.read(), "")
        code, out, err = self.tap_offline()  # an update must keep the saved key
        self.assertEqual((code, err), (0, ""), out[-300:])
        with open(os.path.join(self.docs, ".claudekey", "key")) as stream:
            self.assertEqual(stream.read().strip(), GOOD)
        code, out, err = self.tap("check")
        self.assertEqual(err, "")
        self.assertIn("live check: VALID", out)
        self.assertIn("Copied", out)
        with open(self.clip) as stream:
            report = stream.read()
        self.assertIn("claudekey %s report" % ck.VERSION, report)
        self.assertNotIn(GOOD, report)
        code, out, err = self.tap("latest")
        self.assertEqual((code, err), (1, ""), out)
        self.assertIn("no picture in the a-Shell folder", out)
        with open(os.path.join(self.docs, "IMG_0001.png"), "wb") as stream:
            stream.write(ck.tiny_png())
        code, out, err = self.tap("latest")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("== IMG_0001.png", out)
        self.assertIn("PHONE NUMBER(S) IN THIS PICTURE: 225-555-0142", out)
        self.assertEqual(os.listdir(self.elsewhere), [])

    def test_save_tap_before_install_fails_plainly(self):
        code, out, err = self.tap("save")
        self.assertNotEqual(code, 0)
        self.assertNotIn("VALID", out)
        self.assertIn("claudekey.py", err)


class InstallScript(Phone):
    def test_keeps_to_the_rules_for_a_shell(self):
        for name, text in (("install.sh", INSTALL_SH), ("install-all.sh", INSTALL_ALL_SH), ("go.sh", GO_SH)):
            code = [line for line in text.split("\n") if line.strip() and not line.lstrip().startswith("#")]
            body = "\n".join(code)
            for banned in ("exit", "cd ", "|", "<<", "python3 -c", "`", "$("):
                self.assertNotIn(banned, body, banned)
            self.assertIn("python3 ", code[-1])
            self.assertEqual(sum("python3" in line for line in code), 1, "Python starts once, on the last line")
            self.assertTrue(text.startswith("#!/bin/sh\n"))
            self.assertNotIn("\r", text)
            self.assertNotIn("__", text)
            with open(TOOL, "rb") as stream:
                self.assertIn('CK_SHA="%s"' % hashlib.sha256(stream.read()).hexdigest(), text)
            self.assertIn('CK_BASE="${CK_BASE:-%s}"' % SITE, text)
            self.assertEqual(subprocess.run(["sh", "-n", os.path.join(DIST, name)], check=False).returncode, 0)
            self.assertNotRegex(body, r"(if|&&|\|\|)[^\n]*curl|\$\?", "the file is what counts, not curl's exit code")
        self.assertTrue(INSTALL_SH.rstrip().endswith('finish-install "$CK_SHA"; fi'))
        self.assertTrue(INSTALL_ALL_SH.rstrip().endswith('finish-install "$CK_SHA" all; fi'))
        self.assertTrue(GO_SH.rstrip().endswith('finish-install "$CK_SHA" go; fi'))

    def plus_site(self):
        folder = tempfile.mkdtemp(prefix="ck-plus-")
        self.addCleanup(shutil.rmtree, folder, True)
        with open(os.path.join(folder, "ocr_plus.py"), "w") as stream:
            stream.write(FAKE_PLUS)
        with open(os.path.join(folder, "ocr_plus.py"), "rb") as stream, open(os.path.join(folder, "version.json"), "w") as out:
            json.dump({"version": "9.9.9", "sha256": hashlib.sha256(stream.read()).hexdigest()}, out)
        return self.serve(folder) + "/"

    def test_install_all_the_way_the_tap_runs_it(self):
        base = self.serve(DIST)
        code, out, err = self.shell("curl -fsSL %s/install-all.sh | sh" % base, extra={"CK_BASE": base, "CLAUDEKEY_PLUS_URL": self.plus_site()})
        self.assertEqual((code, err), (0, ""), out[-500:] + err[-500:])
        self.assertRegex(out, r"PRACTICE RUN: (\d+) of \1 passed")
        self.assertIn("FAKE PLUS INSTALLED", out)
        self.assertIn("INSTALL ALL: claudekey ok, OCR Plus ok", out)
        self.assertEqual(sorted(os.listdir(self.docs)), ["claudekey.py", "ocrplus"])
        self.assertEqual(os.listdir(os.path.join(self.docs, "ocrplus")), ["ocr_plus.py"])
        self.assertEqual(os.listdir(self.elsewhere), [])

    def phone_that_opens_pages(self):
        """a-Shell's openurl, played by a script that writes down each address it was given."""
        opened = os.path.join(self.bin, "opened.txt")
        path = os.path.join(self.bin, "openurl")
        with open(path, "w") as stream:
            stream.write('#!/bin/sh\necho "$1" >> "%s"\n' % opened)
        os.chmod(path, 0o755)  # noqa: S103

        def read():
            if not os.path.exists(opened):
                return []
            with open(opened) as stream:
                return stream.read().split()
        return read

    def one_tap(self, base, clip, plus=None):
        with open(self.clip, "w") as stream:
            stream.write(clip)
        line = a_shell_command(DOC.links["go"]).replace(SITE, base)
        code, out, err = self.shell(line, extra={"CK_BASE": base, "CLAUDEKEY_PLUS_URL": plus or self.plus_site()})
        self.assertNotIn(GOOD, out + err)
        self.assertEqual(err, "")
        return code, out

    def test_one_tap_does_the_whole_setup(self):
        opened, base = self.phone_that_opens_pages(), self.serve(DIST)
        code, out = self.one_tap(base, GOOD)
        self.assertEqual(code, 0, out[-700:])
        checks = re.search(r"PRACTICE RUN: (\d+) of \1 passed", out).group(1)
        self.assertIn("FAKE PLUS INSTALLED", out)
        self.assertIn("SETUP: claudekey ok, OCR Plus ok, key ok", out)
        with open(os.path.join(self.docs, ".claudekey", "key")) as stream:
            self.assertEqual(stream.read().strip(), GOOD)
        with open(os.path.join(self.docs, ".profile")) as stream:
            self.assertIn("export ANTHROPIC_API_KEY=%s" % GOOD, stream.read(), "every new window has the key")
        with open(self.clip) as stream:
            self.assertEqual(stream.read(), "", "the key is off the clipboard")
        self.assertEqual(opened(), ["%s/#setup-%s-%s-%s-ok-valid" % (SITE, ck.VERSION.replace(".", "%2E"), checks, checks)])
        self.assertEqual([seen for seen in ck.PracticeHandler.seen if "messages" in str(seen)], [], "no paid request")
        self.assertEqual(os.listdir(self.elsewhere), [])
        # the same tap again keeps the key and asks for nothing
        code, out = self.one_tap(base, "just some words I copied")
        self.assertEqual(code, 0, out[-500:])
        self.assertTrue(opened()[-1].endswith("-ok-valid"))
        with open(self.clip) as stream:
            self.assertEqual(stream.read(), "just some words I copied", "a clipboard that holds no key is left alone")

    def test_one_tap_without_a_key_says_what_is_left(self):
        opened, base = self.phone_that_opens_pages(), self.serve(DIST)
        code, out = self.one_tap(base, "")
        self.assertEqual(code, 1, "setup is not finished without a key")
        self.assertIn("SETUP: claudekey ok, OCR Plus ok, key MISSING", out)
        self.assertIn("No key yet.", out)
        self.assertTrue(opened()[0].endswith("-ok-none"), opened())
        self.assertFalse(os.path.exists(os.path.join(self.docs, ".claudekey", "key")))
        # then the key is copied and the tag, which now runs the short command, is tapped
        with open(self.clip, "w") as stream:
            stream.write(GOOD)
        code, out, err = self.shell("python3 ~/Documents/claudekey.py go")
        self.assertEqual((code, err), (0, ""), out)
        self.assertNotIn(GOOD, out)
        self.assertTrue(opened()[1].endswith("-valid"), opened())
        self.assertRegex(opened()[1], r"#setup-[0-9%E]+-0-0-ok-valid$", "the practice run was not repeated")

    def test_one_tap_when_ocr_plus_fails_still_saves_the_key(self):
        opened, base = self.phone_that_opens_pages(), self.serve(DIST)
        _, out = self.one_tap(base, GOOD, plus="http://127.0.0.1:9/")
        self.assertIn("OCR Plus PROBLEM", out)
        self.assertTrue(opened()[0].endswith("-problem-valid"), opened())
        self.assertTrue(os.path.exists(os.path.join(self.docs, ".claudekey", "key")))

    def test_one_tap_on_a_phone_that_cannot_open_pages_prints_the_address(self):
        base = self.serve(DIST)
        code, out = self.one_tap(base, GOOD)
        self.assertEqual(code, 0)
        self.assertRegex(out, r"Open this page to carry on: %s/#setup-" % re.escape(SITE))

    def test_install_all_says_so_when_ocr_plus_cannot_be_fetched(self):
        base = self.serve(DIST)
        _, out, _ = self.shell("curl -fsSL %s/install-all.sh | sh" % base, extra={"CK_BASE": base, "CLAUDEKEY_PLUS_URL": "http://127.0.0.1:9/"})
        self.assertRegex(out, r"PRACTICE RUN: (\d+) of \1 passed")
        self.assertIn("INSTALL ALL: claudekey ok, OCR Plus PROBLEM", out)
        self.assertEqual(sorted(os.listdir(self.docs)), ["claudekey.py"], "claudekey is still installed")

    def test_piped_install_the_way_the_tap_runs_it(self):
        base = self.serve(DIST)
        with open(os.path.join(self.docs, "claudekey.py"), "w") as stream:
            stream.write("OLD COPY\n")
        code, out, err = self.shell("curl -fsSL %s/install.sh | sh" % base, extra={"CK_BASE": base})
        self.assertEqual((code, err), (0, ""), out[-500:] + err[-500:])
        self.assertIn("Downloading claudekey %s" % ck.VERSION, out)
        self.assertIn("Installed claudekey %s" % ck.VERSION, out)
        self.assertRegex(out, r"PRACTICE RUN: (\d+) of \1 passed")
        with open(os.path.join(self.docs, "claudekey.py"), "rb") as got, open(TOOL, "rb") as want:
            self.assertEqual(got.read(), want.read())
        self.assertEqual(sorted(os.listdir(self.docs)), ["claudekey.py"])
        self.assertEqual(os.listdir(self.elsewhere), [])

    def test_install_keeps_a_saved_key(self):
        base = self.serve(DIST)
        self.shell("sh %s" % shlex.quote(os.path.join(DIST, "install.sh")), extra={"CK_BASE": base})
        with open(self.clip, "w") as stream:
            stream.write(GOOD)
        self.assertEqual(self.tap("save")[0], 0)
        code, out, err = self.shell("sh %s" % shlex.quote(os.path.join(DIST, "install.sh")), extra={"CK_BASE": base})
        self.assertEqual(code, 0, out + err)
        with open(os.path.join(self.docs, ".claudekey", "key")) as stream:
            self.assertEqual(stream.read().strip(), GOOD)

    def test_changed_download_is_refused_and_old_copy_kept(self):
        fake = tempfile.mkdtemp(prefix="ck-fake-")
        self.addCleanup(shutil.rmtree, fake, True)
        with open(TOOL, "rb") as stream, open(os.path.join(fake, "claudekey.py"), "wb") as out:
            out.write(stream.read() + b"\n# changed on the way\n")
        shutil.copy(os.path.join(DIST, "install.sh"), fake)
        base = self.serve(fake)
        with open(os.path.join(self.docs, "claudekey.py"), "w") as stream:
            stream.write("OLD COPY\n")
        _, out, _ = self.shell("curl -fsSL %s/install.sh | sh" % base, extra={"CK_BASE": base})
        self.assertIn("Nothing was changed", out)
        self.assertNotIn("PRACTICE RUN", out)
        with open(os.path.join(self.docs, "claudekey.py")) as stream:
            self.assertEqual(stream.read(), "OLD COPY\n")
        self.assertEqual(sorted(os.listdir(self.docs)), ["claudekey.py"])

    def test_no_connection_says_so_and_leaves_nothing(self):
        _, out, _ = self.shell("sh %s" % shlex.quote(os.path.join(DIST, "install.sh")), extra={"CK_BASE": "http://127.0.0.1:9"})
        self.assertIn("The download failed", out)
        self.assertNotIn("Installed", out)
        self.assertEqual(os.listdir(self.docs), [])

    def curl_that_says(self, code):
        """A curl that does its work and then always ends with this exit code."""
        real = shutil.which("curl", path="/usr/local/bin:/usr/bin:/bin")
        path = os.path.join(self.bin, "curl")
        with open(path, "w") as stream:
            stream.write('#!/bin/sh\n"%s" "$@"\nexit %d\n' % (real, code))
        os.chmod(path, 0o755)  # noqa: S103

    def test_wrong_failure_code_from_curl_does_not_stop_a_good_install(self):
        self.curl_that_says(1)
        base = self.serve(DIST)
        _, out, _ = self.shell("curl -fsSL %s/install.sh | sh" % base, extra={"CK_BASE": base})
        self.assertRegex(out, r"PRACTICE RUN: (\d+) of \1 passed")
        self.assertNotIn("The download failed", out)
        self.assertEqual(sorted(os.listdir(self.docs)), ["claudekey.py"])

    def test_wrong_success_code_from_curl_does_not_hide_a_failure(self):
        self.curl_that_says(0)
        for name in ("claudekey.py", "claudekey.new"):
            with open(os.path.join(self.docs, name), "w") as stream:
                stream.write("print('old copy ran')\n")
        _, out, _ = self.shell("sh %s" % shlex.quote(os.path.join(DIST, "install.sh")), extra={"CK_BASE": "http://127.0.0.1:9"})
        self.assertIn("The download failed", out)
        self.assertNotIn("old copy ran", out)
        self.assertEqual(sorted(os.listdir(self.docs)), ["claudekey.py"])
        with open(os.path.join(self.docs, "claudekey.py")) as stream:
            self.assertEqual(stream.read(), "print('old copy ran')\n")

    def test_download_cut_short_anywhere_never_harms_the_old_copy(self):
        with open(TOOL, "rb") as stream:
            whole = stream.read()
        new, tool = os.path.join(self.docs, "claudekey.new"), os.path.join(self.docs, "claudekey.py")
        with open(tool, "wb") as stream:
            stream.write(b"OLD COPY\n")
        ends = [found.end() for found in re.finditer(b"\n(?=\\S)", whole)]
        cuts = ends[::max(1, len(ends) // 40)] + ends[-6:-1] + [len(whole) - n for n in (1, 3, 9)] + list(range(1, len(whole), 9001))
        sha = hashlib.sha256(whole).hexdigest()
        for cut in cuts:
            with open(new, "wb") as stream:
                stream.write(whole[:cut])
            _, out, _ = self.shell('python3 "%s" finish-install %s' % (new, sha))
            self.assertNotIn("Installed", out, cut)
            with open(tool, "rb") as stream:
                self.assertEqual(stream.read(), b"OLD COPY\n", cut)

    def test_typed_install_lines_work_from_another_folder(self):
        with open(TOOL) as source, open(self.clip, "w") as clip:
            clip.write(source.read())
        typed = [html_unescape(line) for line in re.findall(r"<code>([^<]*)</code>", HTML.split('id="source"')[1].split("</div>")[0])]
        self.assertEqual(typed, ["pbpaste > ~/Documents/claudekey.py", "python3 ~/Documents/claudekey.py selftest"])
        self.assertEqual(self.shell(typed[0])[0], 0)
        code, out, err = self.shell(typed[1])
        self.assertEqual((code, err), (0, ""), out[-300:])
        self.assertRegex(out, r"PRACTICE RUN: (\d+) of \1 passed")
        self.assertEqual((os.listdir(self.elsewhere), os.listdir(self.docs)), ([], ["claudekey.py"]))

    def test_no_short_command_anywhere_on_the_page(self):
        words = html_unescape(re.sub(r"<[^>]+>", "", HTML.split('id="packed"')[0]))
        self.assertEqual(re.findall(r"python3 (?!~/Documents/)\S*claudekey\S*", words), [])
        with open(os.path.join(os.path.dirname(os.path.abspath(bp.__file__)), "README.md"), encoding="utf-8") as stream:
            self.assertEqual(re.findall(r"python3 claudekey\.py.*", stream.read()), [])

    def test_home_without_documents(self):
        os.rmdir(self.docs)
        base = self.serve(DIST)
        code, out, err = self.shell("sh %s" % shlex.quote(os.path.join(DIST, "install.sh")), extra={"CK_BASE": base})
        self.assertEqual(code, 0, out + err)
        self.assertEqual(sorted(n for n in os.listdir(self.home) if not n.startswith(".")), ["claudekey.py"])


class Website(Phone):
    """The tabs, the command builder's list, the problem finder and the command list."""

    def test_five_tabs_and_their_sections(self):
        hrefs = re.findall(r'<a href="#([a-z]+)"(?: class="on")?><svg class="ico" aria-hidden="true"><use href="#i-\1"/></svg>([A-Za-z]+)</a>',
                           HTML.split('<nav class="tabs"')[1].split("</nav>")[0])
        self.assertEqual(hrefs, [("home", "Home"), ("setup", "Setup"), ("commands", "Commands"), ("tools", "Tools"), ("help", "Help")])
        sections = re.findall(r'<section class="tab(?: on)?" id="([a-z]+)">', HTML)
        self.assertEqual(sections, [name for name, _ in hrefs])
        self.assertEqual(HTML.count('<section class="tab on"'), 1, "without scripts the first tab is the open one")
        self.assertIn("html.js section.tab:not(.on){display:none}", HTML, "tabs hide only when scripts run")
        drawn = set(re.findall(r'<symbol id="(i-[a-z]+)"', HTML))
        self.assertEqual(set(re.findall(r'<use href="#([a-z-]+)"', HTML)) - drawn, set(), "every icon used is in the page")

    def test_builder_only_offers_what_the_tool_has(self):
        self.assertEqual(TASKS, json.loads(json.dumps(bp.TASKS)))
        self.assertEqual(len(set(task["id"] for task in TASKS)), len(TASKS))
        for task in TASKS:
            words = task["base"].split()
            self.assertIn(words[0], ck.COMMANDS, task["id"])
            reading = words[0] == "read"
            for flag in words[1:] + task.get("fixed", []) + [option[0] for option in task.get("options", [])]:
                self.assertIn(flag, ck.READ_FLAGS if reading else ("--copy", "--offline", "--stay"), task["id"])
            for field in task.get("fields", []):
                self.assertIn(field["flag"], ck.READ_VALUES)
                self.assertEqual(field["kind"], "word")
            for chosen in task.get("on", []):
                self.assertIn(chosen, [option[0] for option in task["options"]])
            if "value" in task:
                self.assertIn(task["value"]["kind"], ("int", "phone", "words"))
        self.assertEqual([task["id"] for task in TASKS if task.get("danger")], ["forget"])
        self.assertIn('var TOOL = "python3 ~/Documents/claudekey.py";', DOC.scripts["inline"])

    def test_every_built_command_runs(self):
        self.tap_offline()
        with open(self.clip, "w") as stream:
            stream.write(GOOD)
        self.assertEqual(self.tap("save")[0], 0)
        for name in ("a.png", "b.png"):
            with open(os.path.join(self.docs, name), "wb") as stream:
                stream.write(ck.tiny_png())
        samples = {"int": "100", "phone": "2255550100", "words": "short, warm, a little playful"}
        ordered = [task for task in TASKS if not task.get("danger")] + [task for task in TASKS if task.get("danger")]
        for task in ordered:
            for full in (False, True):
                parts = ["python3 ~/Documents/claudekey.py", task["base"]]
                if task.get("files"):
                    parts.append("a.png b.png" if task["files"] > 1 else "a.png")
                parts += task.get("fixed", [])
                if "value" in task:
                    parts.append(samples[task["value"]["kind"]])
                parts += [option[0] for option in task.get("options", []) if full or option[0] in task.get("on", [])]
                if full:
                    for field in task.get("fields", []):
                        parts += [field["flag"], "Anna" if field["flag"] == "--name" else "Hinge"]
                command = " ".join(parts)
                self.assertRegex(command, r"^[A-Za-z0-9 ._,~/-]+$")
                code, out, err = self.shell(command, extra={"CLAUDEKEY_PLUS_URL": "http://127.0.0.1:9/"})
                self.assertEqual(err, "", command)
                self.assertIn(code, (0, 1), command + "\n" + out[-300:])
                for wrong in ("Unknown command", "is not an option here", "needs a value after it", "See: python3 ~/Documents/claudekey.py --help"):
                    self.assertNotIn(wrong, out, command)
                if task["id"] in ("latest", "file", "join") or (task["id"] == "new" and not full):
                    self.assertEqual(code, 0, command + "\n" + out[-300:])
                    self.assertIn("PHONE NUMBER(S) IN THIS PICTURE: 225-555-0142", out, command)
        self.assertFalse(os.path.exists(os.path.join(self.docs, ".claudekey")), "the last command was forget")

    def test_problem_finder_quotes_the_tool(self):
        with open(TOOL, encoding="utf-8") as stream:
            source = stream.read()
        listed = HTML.split('<ul class="found" id="fixes">')[1].split("</ul>")[0]
        self.assertEqual(listed.count("<li>"), len(bp.FIXES) + len(bp.OTHER_FIXES))
        for says, do, command in bp.FIXES:
            self.assertIn(says, source, "the tool no longer prints this")
            self.assertIn("<b>%s</b>" % says.replace("'", "&#x27;"), listed)
            self.assertTrue(do.endswith("."))
            if command:
                words = command.split()
                self.assertEqual(words[:2], ["python3", "~/Documents/claudekey.py"])
                if len(words) > 2 and not words[2].startswith("-"):
                    self.assertIn(words[2], ck.COMMANDS, command)
                for flag in [w for w in words if w.startswith("--")]:
                    self.assertIn(flag, ck.HELP + " --copy --offline", command)
        self.assertEqual(len(set(says for says, _, _ in bp.FIXES)), len(bp.FIXES))

    def test_command_list_is_the_tools_own_help(self):
        listed = HTML.split('<ul class="found" id="all-commands">')[1].split("</ul>")[0]
        rows = bp.help_rows(TOOL)
        self.assertEqual(listed.count("<li data-group="), len(rows))
        self.assertGreaterEqual(len(rows), 25)
        groups = re.findall(r'<li data-group="([a-z]+)">', listed)
        self.assertEqual(sorted(set(groups)), sorted(bp.GROUPS), "every kind chip has commands under it")
        chips = re.findall(r'data-group="([a-z]+)" aria-pressed', HTML)
        self.assertEqual(chips, ["all"] + list(bp.GROUPS))
        for command, _ in rows:
            words = command.split()
            paid = ("paid", "paid request") in bp.command_badges(command)
            self.assertEqual(paid, (len(words) > 2 and words[2] in ("read", "test")) or words[0] == "--drafts", command)
        self.assertEqual(bp.command_group("python3 ~/Documents/claudekey.py read --new --chat"), "reading")
        self.assertEqual(bp.command_group("--drafts"), "reading")
        self.assertEqual(bp.command_group("python3 ~/Documents/claudekey.py cap --dollars 5"), "money")
        self.assertEqual(bp.command_group("python3 ~/Documents/claudekey.py use work"), "keys")
        self.assertEqual(bp.command_group("python3 ~/Documents/claudekey.py get-plus"), "extras")
        self.assertEqual(bp.command_group("pbpaste | python3 ~/Documents/claudekey.py --stdin"), "setup")
        self.assertEqual(bp.command_group("python3 ~/Documents/claudekey.py"), "setup")
        lines = [line for line in ck.HELP.split("\n")[2:] if line.startswith(("  python3", "  pbpaste", "      --"))]
        self.assertEqual(len(rows), len(lines), "every help line is on the page")
        for command, does in rows:
            self.assertIn(command, ck.HELP)
            self.assertIn(does, ck.HELP)
            self.assertIn("<code>%s</code>" % command.replace("&", "&amp;").replace('"', "&quot;").replace(">", "&gt;"), listed)

    def test_shortcut_line_and_report(self):
        self.assertIn('<div class="out" id="shortcut-line">python3 ~/Documents/claudekey.py read --latest --chat</div>', HTML)
        self.assertIn("have not been tried on an iPhone yet", HTML)
        report = os.path.join(DIST, "report.json")
        if os.path.exists(report):
            with open(report) as stream:
                r = json.load(stream)
            visible = re.sub(r"\s+", " ", " ".join(DOC.text))
            self.assertIn("%d tool tests and %d page tests passed on Python %s" % (r["tool_tests"], r["page_tests"], r["pythons"]), visible)
            self.assertIn("%d of %d planted bugs were caught" % (r["planted_caught"], r["planted"]), visible)
            self.assertEqual(r["planted_caught"], r["planted"])

    def test_every_tap_link_on_the_page_is_a_known_command(self):
        known = set(a_shell_command(DOC.links[name]) for name in ("install", "install-all", "install-offline", "save", "check", "latest"))
        known |= set("python3 ~/Documents/claudekey.py " + rest for rest in ("usage", "selftest", "get-plus"))
        found = re.findall(r'href="(ashell:[^"]+)"', HTML)
        known |= set("python3 ~/Documents/claudekey.py " + rest for rest in ("read --new --chat --page", "test --back"))
        known.add("curl -fsSL %s/go.sh | sh" % SITE)
        self.assertEqual(len(found), 17)
        for link in found:
            self.assertIn(a_shell_command(html_unescape(link)), known)
        for other in re.findall(r'href="([a-z]+):', HTML):
            self.assertIn(other, ("https", "ashell"), "the page itself carries no other kind of link")

    def test_samples_are_real_tool_output(self):
        samples = json.loads(DOC.scripts["samples"])
        self.assertEqual([p["id"] for p in samples["previews"]], ["go", "all", "save", "check", "latest", "drafts", "new", "usage", "selftest", "plus"])
        everything = json.dumps(samples)
        self.assertNotRegex(everything, r"sk-ant-[A-Za-z0-9_-]{20,}", "no key, real or practice, is in the page")
        self.assertNotIn("/" + "tmp/", everything)
        self.assertIn("sk-ant-...DEMO", everything)
        self.assertIn("claudekey %s report" % ck.VERSION, samples["report"])
        self.assertTrue(samples["report"].rstrip().endswith("RESULT: ALL GOOD"))
        self.assertIn("THEM: Call me at (225) 555-0142", samples["chat"])
        self.assertIn("PHONE NUMBER(S) IN THIS PICTURE: 225-555-0142", samples["chat"])
        self.assertIn("THREE REPLY DRAFTS", samples["drafts"])
        self.assertRegex(samples["usage"], r"This month \(\d{4}-\d{2}\): \d+ paid requests, \d+ tokens in, \d+ out\.")
        self.assertIn("Your limit: 200 paid requests a month", samples["usage"])
        self.assertIn("Your limit: $5.00 a month", samples["usage"])
        by_id = dict((p["id"], p) for p in samples["previews"])
        self.assertRegex(by_id["selftest"]["output"], r"PRACTICE RUN: (\d+) of \1 passed")
        self.assertIn("INSTALL ALL: claudekey ok, OCR Plus ok", by_id["all"]["output"])
        self.assertIn("OCR Plus is installed.", by_id["plus"]["output"])
        self.assertIn("SETUP: claudekey ok, OCR Plus ok, key ok", by_id["go"]["output"])
        self.assertIn("Opened as a page.", by_id["latest"]["output"])
        for preview in samples["previews"]:
            self.assertRegex(preview["command"], r"^(python3 ~/Documents/claudekey\.py|curl -fsSL https://ryanhebert0511\.github\.io/h/claudekey/(install-all|go)\.sh \| sh)")
        # the report reader's rules name the same labels the tool writes
        with open(TOOL, encoding="utf-8") as stream:
            source = stream.read()
        rules = re.findall(r'^    \["([^"]+)", function', DOC.scripts["inline"], re.M)
        self.assertEqual(len(rules), 16)
        for label in rules:
            self.assertIn('"%s' % label, source, "the tool no longer writes a report line that starts with %r" % label)
        for line in samples["report"].split("\n")[1:]:
            label = line.split(": ")[0]
            self.assertTrue(label == "device" or any(label.startswith(rule) for rule in rules), "no rule reads the line %r" % line)

    def test_questions_and_words(self):
        faq = HTML.split('id="faq">', 1)[1].split("</div>", 1)[0]
        self.assertEqual(faq.count("<details><summary>"), len(bp.FAQ))
        self.assertGreaterEqual(len(bp.FAQ), 12)
        for question, answer in bp.FAQ:
            self.assertTrue(question.endswith("?") and answer.endswith("."), question)
            self.assertIn("<summary>%s</summary>" % question.replace("'", "&#x27;"), HTML)
        self.assertEqual(HTML.count("<dt>"), len(bp.GLOSS))
        self.assertEqual(len(set(word for word, _ in bp.GLOSS)), len(bp.GLOSS))

    def test_page_is_built_from_the_site_files(self):
        self.assertIn(bp.read_site("app.js").strip(), HTML)
        styles = bp.read_site("app.css").strip()
        self.assertEqual(styles.count("__FONTS__"), 1)
        self.assertIn(styles.replace("__FONTS__", bp.fonts_css()), HTML)
        self.assertEqual(HTML.count("<script>"), 1)
        self.assertEqual(HTML.count("<style>"), 1)
        for needed in ("site-q", "progress-bar", "term-pick", "term-out", "task", "favs", "cmd-groups", "tool-pick", "rep-in", "chat-in",
                       "use-in", "c-chart", "c-table", "fix-q", "faq", "gloss", "print", "size-up", "size-down", "theme",
                       "go", "go-title", "go-sub", "shade", "before", "result", "facts", "tiny", "again", "app-card", "re-in", "re-out", "rm-date", "rm-save", "bk-in"):
            self.assertEqual(HTML.count('id="%s"' % needed), 1, needed)
        ids = re.findall(r'\sid="([^"]+)"', HTML)
        self.assertEqual(len(ids), len(set(ids)), "every id on the page is used once")
        self.assertEqual(sorted(re.findall(r'data-step="(\d)"', HTML)), list("12345"), "each setup step has one tick")

    def test_the_page_may_send_nothing(self):
        policy = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]+)">', HTML)
        self.assertTrue(policy)
        rules = dict(part.strip().split(" ", 1) for part in policy.group(1).split(";"))
        for name in ("default-src", "connect-src", "form-action", "base-uri"):
            self.assertEqual(rules[name], "'none'", name)
        self.assertEqual((rules["script-src"], rules["img-src"]), ("'unsafe-inline'", "'self'"))
        self.assertEqual((rules["font-src"], rules["manifest-src"], rules["worker-src"]), ("data:", "'self'", "'self'"))
        self.assertLess(HTML.index("Content-Security-Policy"), HTML.index("<link"))  # it must come before anything loads
        self.assertLess(HTML.index("Content-Security-Policy"), HTML.index("<script"))

    def test_key_page_link_is_the_one_the_tool_prints(self):
        with open(TOOL, encoding="utf-8") as stream:
            printed = re.search(r'^KEY_PAGE = "([^"]+)"', stream.read(), re.M).group(1)
        self.assertIn('href="%s"' % printed, HTML)
        self.assertNotIn("platform.claude.com/settings/keys", HTML)

    def test_every_live_check_message_has_a_fix(self):
        # The report reader looks a failed live check up on the Help tab, so each one must be there.
        keys = [fix[0] for fix in bp.FIXES]
        for name, text in ck.VERDICTS.items():
            if name == "valid":
                continue
            matching = [key for key in keys if key in text]
            self.assertEqual(len(matching), 1, "live check %r needs exactly one fix on the Help tab, found %r" % (text, matching))
            self.assertIn("<b>%s</b>" % html_escape(matching[0]), HTML)
        self.assertEqual(len(keys), len(set(keys)), "no problem is listed twice")

    def test_the_page_knows_every_word_the_tool_can_send_back(self):
        script = DOC.scripts["inline"]
        key = script.split("var KEY = {")[1].split("\n  };")[0]
        words = re.findall(r'^    ([a-z_]+): \["(ok|look|fix|todo)", "([^"]+)", "([^"]+)"', key, re.M)
        listed = set(word for word, _, _, _ in words)
        self.assertEqual(len(words), key.count(': ["'), "every line in the list is read here")
        self.assertEqual((set(ck.VERDICTS) | {"none", "blocked", "shape", "not_saved"}) - listed, {"capped"}, "capped comes only from the tiny test")
        tested = set(re.findall(r'([a-z_]+): "', script.split("var TESTED = {")[1].split("};")[0]))
        self.assertEqual(tested, {"ok", "none", "no_model", "capped"})
        saved = re.search(r"var SAVED = \[([^\]]*)\]", script).group(1)
        self.assertEqual(set(re.findall(r'"([a-z_]+)"', saved)), set(ck.KEY_IS_REAL))
        for _, _, title, told in words:
            self.assertFalse(title.endswith("."))
            self.assertTrue(told.endswith("."), told)

    def test_every_result_the_tool_can_send_is_one_the_page_reads(self):
        with open(TOOL, encoding="utf-8") as stream:
            source = stream.read()
        self.assertEqual(re.findall(r'open_site\("([^"]+)"', source), ["setup-%s-%d-%d-%s-%s", "tested-%s"])
        script = DOC.scripts["inline"]
        self.assertIn(r"/^setup-(\d{1,3}\.\d{1,3}\.\d{1,3})-(\d{1,3})-(\d{1,3})-(ok|problem)-([a-z_]{2,20})$/", script)
        self.assertIn("/^tested-([a-z_]{2,20})$/", script)
        for word in list(ck.VERDICTS) + ["none", "blocked", "shape", "not_saved", "no_model", "capped", "ok"]:
            self.assertRegex(word, r"^[a-z_]{2,20}$")
        self.assertRegex(ck.VERSION, r"^\d{1,3}\.\d{1,3}\.\d{1,3}$")

    def test_app_files(self):
        with open(os.path.join(DIST, "manifest.webmanifest"), encoding="utf-8") as stream:
            app = json.load(stream)
        self.assertEqual((app["start_url"], app["scope"], app["display"]), ("./", "./", "standalone"))
        self.assertEqual(app["id"], "/h/claudekey/")
        self.assertLessEqual(len(app["short_name"]), 12, "the name fits under a Home Screen icon")
        for icon in app["icons"]:
            self.assertTrue(os.path.exists(os.path.join(DIST, icon["src"])), icon)
        self.assertEqual([icon["sizes"] for icon in app["icons"] if icon.get("purpose") == "maskable"], ["512x512"])
        for shortcut in app["shortcuts"]:
            self.assertIn('<section class="tab" id="%s">' % shortcut["url"].split("#")[1], HTML)
        self.assertIn('<link rel="manifest" href="manifest.webmanifest">', HTML)
        with open(os.path.join(DIST, "sw.js"), encoding="utf-8") as stream:
            worker = stream.read()
        stamp = re.search(r'var CACHE = "claudekey-site-([0-9a-f]{12})";', worker)
        self.assertTrue(stamp)
        self.assertEqual(stamp.group(1), hashlib.sha256(HTML.encode("utf-8")).hexdigest()[:12], "a changed page gets a new cache")
        for name in re.findall(r'"([a-z0-9-]+\.(?:png|webmanifest))"', worker.split("var FILES")[1].split("];")[0]):
            self.assertTrue(os.path.exists(os.path.join(DIST, name)), name)
        self.assertNotIn("claudekey.py", worker, "the installer always comes from the internet")
        self.assertIn('name.indexOf("claudekey-site-") === 0', worker, "other tools' caches are left alone")
        self.assertNotIn("http", re.sub(r"/\*.*?\*/", "", worker, flags=re.S))

    def test_the_site_root_installer_can_still_read_ours(self):
        # The installer at the site's root (mytools.py) reads this line from install.sh
        # and then runs: claudekey.new finish-install <that fingerprint>
        found = re.search(r'(?m)^CK_SHA="([0-9a-f]{64})"', INSTALL_SH)
        self.assertTrue(found)
        with open(TOOL, "rb") as stream:
            self.assertEqual(found.group(1), hashlib.sha256(stream.read()).hexdigest())
        self.assertIn("finish-install", ck.COMMANDS)

    def test_privacy_words_are_true_of_the_tool(self):
        with open(TOOL, encoding="utf-8") as stream:
            source = stream.read()
        self.assertIn("The key is sent only to api.anthropic.com.", HTML)
        self.assertEqual(source.count('"x-api-key": key'), 1, "the key header is built in one place only")
        self.assertIn('headers = {"x-api-key": key', source.split("def api_call(")[1].split("\ndef ")[0])
        self.assertIn('API_HOST = "https://api.anthropic.com"', source)
        fetch = source.split("def fetch_public(")[1].split("\ndef ")[0]
        for word in ("x-api-key", "find_key", "load_saved_key", "ENV_NAME", "api_call"):
            self.assertNotIn(word, fetch)
        for path in ("me_path()", "tone_path()", "seen_path()", "rates_path()", "cap_path()"):
            self.assertIn(path, source.split("def forget_everything():")[1].split("\ndef ")[0])


if __name__ == "__main__":
    unittest.main(verbosity=1)
