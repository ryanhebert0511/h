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
import urllib.parse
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
        self.assertLess(len(DOC.metas["claude:search"]), 600)
        self.assertIn("width=device-width", DOC.metas["viewport"])
        self.assertNotIn("viewport-fit", DOC.metas["viewport"])

    def test_only_allowed_outside_files(self):
        for url in DOC.external:
            self.assertTrue(url.startswith(("https://fonts.googleapis.com", "https://apps.apple.com", "https://platform.claude.com")), url)
        self.assertIn('<link rel="apple-touch-icon" href="icon-180.png">', HTML)
        with open(os.path.join(DIST, "icon-180.png"), "rb") as stream:
            self.assertTrue(stream.read(8) == b"\x89PNG\r\n\x1a\n")
        self.assertNotIn("fetch(", HTML)
        self.assertNotIn("XMLHttpRequest", HTML)

    def test_no_unfilled_marks_and_no_secret(self):
        for mark in ("__VERSION__", "__CHECKS__", "__SHA__", "__INSTALL_LINK__", "__OFFLINE_LINK__", "__SAVE_LINK__", "__CHECK_LINK__", "__LATEST_LINK__", "__SOURCE_B64__"):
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
        self.assertIn("claudekey %s" % ck.VERSION, visible)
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
        for typed in re.findall(r"python3 claudekey\.py[ a-z\-.]*", visible):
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
        for banned in ("alert(", "confirm(", "prompt(", "window.open", "localStorage", "clipboard.read"):
            self.assertNotIn(banned, script)


SITE = "https://ryanhebert0511.github.io/h/claudekey"
with open(os.path.join(DIST, "install.sh"), encoding="utf-8") as stream:
    INSTALL_SH = stream.read()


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
        for name, body in (("pbpaste", 'cat "%s"' % self.clip), ("pbcopy", 'cat > "%s"' % self.clip),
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
                "save": "python3 ~/Documents/claudekey.py",
                "check": "python3 ~/Documents/claudekey.py check --copy",
                "latest": "python3 ~/Documents/claudekey.py read --latest --chat"}
        for link_id, line in want.items():
            link = DOC.links[link_id]
            self.assertRegex(link, r"^ashell:[A-Za-z0-9\-._~%]+$", link_id)
            self.assertEqual(a_shell_command(link), line)
            self.assertEqual(link, "ashell:" + urllib.parse.quote(line, safe=""))
        self.assertIn("#   %s\n" % want["install"], INSTALL_SH)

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
        code = [line for line in INSTALL_SH.split("\n") if line.strip() and not line.lstrip().startswith("#")]
        body = "\n".join(code)
        for banned in ("exit", "cd ", "|", "<<", "python3 -c", "`", "$("):
            self.assertNotIn(banned, body, banned)
        self.assertIn("python3 ", code[-1])
        self.assertEqual(sum("python3" in line for line in code), 1, "Python starts once, on the last line")
        self.assertTrue(INSTALL_SH.startswith("#!/bin/sh\n"))
        self.assertNotIn("\r", INSTALL_SH)
        with open(TOOL, "rb") as stream:
            self.assertIn('CK_SHA="%s"' % hashlib.sha256(stream.read()).hexdigest(), INSTALL_SH)
        self.assertIn('CK_BASE="${CK_BASE:-%s}"' % SITE, INSTALL_SH)
        self.assertEqual(subprocess.run(["sh", "-n", os.path.join(DIST, "install.sh")], check=False).returncode, 0)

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

    def test_home_without_documents(self):
        os.rmdir(self.docs)
        base = self.serve(DIST)
        code, out, err = self.shell("sh %s" % shlex.quote(os.path.join(DIST, "install.sh")), extra={"CK_BASE": base})
        self.assertEqual(code, 0, out + err)
        self.assertEqual(sorted(n for n in os.listdir(self.home) if not n.startswith(".")), ["claudekey.py"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
