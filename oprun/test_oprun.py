#!/usr/bin/env python3
"""Checks for oprun.py. Run on a computer:  python3 test_oprun.py
Uses made-up keys and stand-ins for pbpaste and pbcopy that copy a-Shell's behaviour."""
import importlib.util
import os
import random
import re
import stat
import subprocess
import sys
import tempfile
import textwrap
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
OPRUN = os.path.abspath(os.environ.get("OPRUN", os.path.join(HERE, "oprun.py")))
KEY = "sk-ant-api03-" + "Ab3_-" * 18 + "FAKE"
RESEND = "re_FAKEfakeFAKE1234"
CMD = "python3 oprun.py ANTHROPIC_API_KEY s.py"

# a-Shell's pbpaste adds a line end, exits 1 when empty and prints (null) when iOS refuses.
FAKES = """#!%s -I
import os, sys
box = os.environ["BOX"]; queue = os.path.join(box, "queue"); clip = os.path.join(box, "clip")
def flag(n): return os.path.exists(os.path.join(box, n))
open(os.path.join(box, "log"), "a").write(os.path.basename(sys.argv[0]) + "\\n")
if sys.argv[0].endswith("pbcopy"):
    data = sys.stdin.buffer.read()
    if flag("nocopy"): sys.exit(1)
    open(clip, "wb").write(data); open(os.path.join(box, "copied"), "w").close()
else:
    items = sorted(os.listdir(queue))
    if items and not flag("copied"):
        path = os.path.join(queue, items[0]); data = open(path, "rb").read(); open(clip, "wb").write(data)
        if len(items) > 1: os.remove(path)
    data = open(clip, "rb").read() if os.path.exists(clip) else b""
    if data == b"<denied>" or (flag("copied") and flag("denylater")): data = b"(null)"
    if not data: sys.exit(1)
    sys.stdout.buffer.write(data if data.endswith(b"\\n") else data + b"\\n")
"""

PROBE = """
import os, sys, sibling
def main():
    print("RAN", os.environ.get(sys.argv[1]) == os.environ["WANT"], sys.argv[2:], sibling.X)
if __name__ == "__main__":
    main()
"""


def load():
    spec = importlib.util.spec_from_file_location("oprun_under_test", OPRUN)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = os.path.realpath(self.tmp.name)
        self.box = os.path.join(self.dir, "box")
        self.bin = os.path.join(self.dir, "bin")
        self.work = os.path.join(self.dir, "my scripts")
        for folder in (self.box, self.bin, self.work, os.path.join(self.box, "queue")):
            os.mkdir(folder)
        for tool in ("pbpaste", "pbcopy", "clear"):
            path = os.path.join(self.bin, tool)
            with open(path, "w") as stream:
                stream.write(FAKES % sys.executable if tool != "clear" else "#!/bin/sh\necho x >> \"$BOX/wiped\"\n")
            os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
        self.script("sibling.py", "X = 'sib'\n")
        self.script("s.py", PROBE)

    def script(self, name, text):
        path = os.path.join(self.work, name)
        with open(path, "w") as stream:
            stream.write(textwrap.dedent(text))
        return path

    def clip(self, *items):
        for number, item in enumerate(items):
            with open(os.path.join(self.box, "queue", "%02d" % number), "wb") as stream:
                stream.write(item.encode("utf-8") if isinstance(item, str) else item)

    def flag(self, name):
        open(os.path.join(self.box, name), "w").close()

    def clip_now(self):
        path = os.path.join(self.box, "clip")
        if not os.path.exists(path):
            return ""
        with open(path, "rb") as stream:
            return stream.read().decode("utf-8", "replace")

    def wiped(self):
        path = os.path.join(self.box, "wiped")
        if not os.path.exists(path):
            return 0
        with open(path) as stream:
            return len(stream.readlines())

    def reads(self):
        path = os.path.join(self.box, "log")
        if not os.path.exists(path):
            return 0
        with open(path) as stream:
            return stream.read().count("pbpaste")

    def run_it(self, *args, **kw):
        typed, tools, tool = kw.pop("typed", ""), kw.pop("tools", True), kw.pop("tool", OPRUN)
        env = dict(os.environ, BOX=self.box, WANT=kw.pop("want", KEY), PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
        env.pop("ANTHROPIC_API_KEY", None)
        env["PATH"] = (self.bin + os.pathsep if tools else "") + "/usr/bin:/bin"
        env.update(kw.pop("env", {}))
        done = subprocess.run([sys.executable, tool] + list(args), input=typed.encode("utf-8"), cwd=kw.pop("cwd", self.work),
                              env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
        self.out, self.rc = done.stdout.decode("utf-8", "replace"), done.returncode
        for secret in (KEY, RESEND):
            self.assertNotIn(secret, self.out, "the key was printed")
            for folder, _, names in os.walk(self.dir):
                for name in names:
                    path = os.path.join(folder, name)
                    if os.path.join(self.box, "") in path:
                        continue
                    with open(path, "rb") as stream:
                        self.assertNotIn(secret.encode(), stream.read(), "the key was saved in " + name)
        return self.out


class Running(Base):
    def test_key_reaches_script(self):
        self.clip(KEY)
        self.run_it("ANTHROPIC_API_KEY", "s.py", "ANTHROPIC_API_KEY", "a b", "--flag")
        self.assertIn("RAN True ['a b', '--flag'] sib", self.out)
        self.assertEqual((self.rc, self.reads()), (0, 2))
        self.assertIn("oprun 2.1\n", self.out)
        self.assertEqual(self.wiped(), 0)
        self.assertNotIn("could not be cleared", self.out)
        self.assertEqual(self.clip_now(), "(key cleared by oprun)")

    def test_same_as_plain_python(self):
        probe = self.script("p.py", """
            import os, sys
            print(sys.argv, __name__, __file__, sys.path[0], os.getcwd(), not __package__, __spec__, sys.modules["__main__"].__dict__ is globals())
            print(any(os.path.exists(os.path.join(p, "oprun.py")) for p in sys.path if p and p != sys.path[0]))
            """)
        plain = subprocess.run([sys.executable, probe, "x"], stdout=subprocess.PIPE, cwd=self.work).stdout.decode()
        self.clip(KEY)
        self.run_it("ANTHROPIC_API_KEY", probe, "x")
        self.assertTrue(self.out.endswith(plain), self.out + "\n!=\n" + plain)

    def test_from_other_folder_link_and_home(self):
        self.clip(KEY)
        self.run_it("ANTHROPIC_API_KEY", os.path.join("my scripts", "s.py"), "ANTHROPIC_API_KEY", cwd=self.dir)
        self.assertIn("RAN True", self.out)

    def test_symlinked_script(self):
        os.symlink(os.path.join(self.work, "s.py"), os.path.join(self.dir, "link.py"))
        self.clip(KEY)
        self.run_it("ANTHROPIC_API_KEY", "link.py", "ANTHROPIC_API_KEY", cwd=self.dir)
        self.assertIn("RAN True [] sib", self.out)

    def test_home_shortcut(self):
        self.clip(KEY)
        self.run_it("ANTHROPIC_API_KEY", "~/s.py", "ANTHROPIC_API_KEY", cwd=self.dir, env={"HOME": self.work})
        self.assertIn("RAN True", self.out)

    def test_exit_codes(self):
        for body, code in (("pass", 0), ("import sys; sys.exit(7)", 7), ("import sys; sys.exit('bye')", 1), ("1/0", 1)):
            self.setUp()
            self.script("e.py", body)
            self.clip(KEY)
            self.run_it("ANTHROPIC_API_KEY", "e.py")
            self.assertEqual(self.rc, code, body)

    def test_threads_exit_hooks_and_child_commands_have_it(self):
        self.script("late.py", """
            import atexit, os, subprocess, sys, threading, time
            def ok(): return os.environ.get("ANTHROPIC_API_KEY") == os.environ["WANT"]
            def work(): time.sleep(0.3); print("THREAD", ok(), flush=True)
            threading.Thread(target=work).start()
            atexit.register(lambda: print("HOOK", ok(), flush=True))
            subprocess.run([sys.executable, "-c", "import os; print('CHILD', os.environ['ANTHROPIC_API_KEY'] == os.environ['WANT'])"])
            """)
        self.clip(KEY)
        self.run_it("ANTHROPIC_API_KEY", "late.py")
        for word in ("THREAD True", "HOOK True", "CHILD True"):
            self.assertIn(word, self.out)

    def harness(self, before):
        self.script("h.py", """
            import atexit, os, runpy, sys
            atexit.register(lambda: print("AFTER", repr(os.environ.get("ANTHROPIC_API_KEY"))))
            sys.argv = [%r, "ANTHROPIC_API_KEY", "s.py", "ANTHROPIC_API_KEY"]
            runpy.run_path(%r, run_name="__main__")
            """ % (OPRUN, OPRUN))
        self.clip(KEY)
        env = dict(os.environ, BOX=self.box, WANT=KEY, PATH=self.bin + ":/usr/bin:/bin", PYTHONDONTWRITEBYTECODE="1")
        env.pop("ANTHROPIC_API_KEY", None)
        env.update(before)
        return subprocess.run([sys.executable, "h.py"], cwd=self.work, env=env, stdout=subprocess.PIPE).stdout.decode()

    def test_key_is_taken_back(self):
        out = self.harness({})
        self.assertIn("RAN True", out)
        self.assertIn("AFTER None", out)

    def test_older_value_is_put_back(self):
        out = self.harness({"ANTHROPIC_API_KEY": "older"})
        self.assertIn("RAN True", out)
        self.assertIn("AFTER 'older'", out)

    def test_error_report_with_variables_hides_key(self):
        self.script("boom.py", """
            import sys, traceback
            def show(kind, error, tb):
                for part in traceback.TracebackException(kind, error, tb, capture_locals=True).format(): print(part, end="")
            sys.excepthook = show
            raise RuntimeError("boom")
            """)
        self.clip(KEY)
        self.run_it("ANTHROPIC_API_KEY", "boom.py")  # run_it fails if the key shows
        self.assertIn("RuntimeError: boom", self.out)
        self.assertIn("mode = ", self.out)

    def test_script_still_gets_typed_input(self):
        self.script("i.py", "print('GOT', input())")
        self.clip(KEY)
        self.run_it("ANTHROPIC_API_KEY", "i.py", typed="hello\n")
        self.assertIn("GOT hello", self.out)


class Waiting(Base):
    def test_command_on_clipboard_then_key(self):
        self.clip(CMD, KEY)
        self.run_it("ANTHROPIC_API_KEY", "s.py", "ANTHROPIC_API_KEY", typed="\n")
        self.assertIn("spaces or more than one line", self.out)
        self.assertIn("Copy ANTHROPIC_API_KEY in 1Password", self.out)
        self.assertIn("RAN True", self.out)
        self.assertEqual(self.clip_now(), "(key cleared by oprun)")

    def test_refused_empty_then_allowed(self):
        self.clip(b"<denied>", b"", KEY)
        self.run_it("ANTHROPIC_API_KEY", "s.py", "ANTHROPIC_API_KEY", typed="\n\n")
        self.assertIn("did not allow the paste", self.out)
        self.assertIn("no text to use", self.out)
        self.assertIn("RAN True", self.out)

    def test_last_try_counts(self):
        self.clip(*([CMD] * 5 + [KEY]))
        self.run_it("ANTHROPIC_API_KEY", "s.py", "ANTHROPIC_API_KEY", typed="\n" * 5)
        self.assertIn("RAN True", self.out)

    def test_gives_up(self):
        self.clip(CMD)
        self.run_it("ANTHROPIC_API_KEY", "s.py", "ANTHROPIC_API_KEY", typed="\n" * 50)
        self.assertNotIn("RAN", self.out)
        self.assertIn("nothing was run", self.out)
        self.assertEqual((self.rc, self.reads(), self.out.count("press return")), (1, 6, 5))
        self.assertEqual(self.clip_now(), CMD)

    def test_quit_and_no_input(self):
        for typed in ("q\n", "QUIT\n", ""):
            self.setUp()
            self.clip(CMD, KEY)
            self.run_it("ANTHROPIC_API_KEY", "s.py", typed=typed)
            self.assertNotIn("RAN", self.out)
            self.assertNotIn("Traceback", self.out)
            self.assertEqual((self.rc, self.reads()), (1, 1))

    def test_key_pasted_at_the_wait_line(self):
        self.clip(CMD)
        self.run_it("ANTHROPIC_API_KEY", "s.py", "ANTHROPIC_API_KEY", typed=KEY + "\n")
        self.assertIn("The screen was cleared", self.out)
        self.assertEqual(self.wiped(), 1)
        self.assertIn("RAN True", self.out)

    def test_part_of_a_key_or_an_unknown_key_is_wiped_too(self):
        for name, typed, times in (("ANTHROPIC_API_KEY", KEY[:30], 1), ("MY_TOKEN", RESEND, 1), ("MY_TOKEN", "a1b2c3d4", 1),
                                   ("ANTHROPIC_API_KEY", "ok done", 0), ("ANTHROPIC_API_KEY", "", 0)):
            self.setUp()
            self.clip(CMD)
            self.run_it(name, "s.py", typed=typed + "\nq\n")
            self.assertEqual((self.rc, self.wiped()), (1, times), typed)

    def test_restart_advice_is_given_once(self):
        self.clip(CMD, CMD, KEY)
        self.run_it("ANTHROPIC_API_KEY", "s.py", "ANTHROPIC_API_KEY", typed="\n\n")
        self.assertEqual(self.out.count("just start oprun again"), 1)
        self.setUp()
        self.clip(KEY)
        self.run_it("ANTHROPIC_API_KEY", "s.py", "ANTHROPIC_API_KEY")
        self.assertNotIn("restarts", self.out)
        self.assertNotIn("press return", self.out)
        self.assertIn("RAN True", self.out)

    def test_real_test_uses_the_copied_key_and_only_the_right_address(self):
        import http.server
        import threading
        seen = []
        plan = {}

        class Server(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(self):
                seen.append((self.path, self.headers.get("x-api-key"), self.headers.get("anthropic-version")))
                self.send_response(plan["status"])
                if plan["status"] in (301, 302, 307):
                    self.send_header("location", "/elsewhere")
                self.end_headers()
                self.wfile.write(plan["body"])

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        with open(OPRUN) as stream:
            source = stream.read()
        self.assertEqual(source.count("https://api.anthropic.com/v1/models?limit=1"), 1)
        self.assertEqual(sorted(set(re.findall(r"https?://[a-z.]+", source))),
                         ["https://api.anthropic.com", "https://platform.claude.com"])
        practice = os.path.join(self.dir, "practice.py")
        with open(practice, "w") as stream:
            stream.write(source.replace("https://api.anthropic.com/", "http://127.0.0.1:%d/" % server.server_address[1]))
        good = b'{"data": [], "has_more": false}'
        for status, body, rc, words in ((200, good, 0, "The key works"), (200, b"<html>sign in</html>", 1, "no usable answer"),
                                        (200, b"[]", 1, "no usable answer"), (200, b"7", 1, "no usable answer"), (200, b"\xff", 1, "no usable answer"),
                                        (401, b"{}", 1, "does not work"), (402, b"{}", 1, "billing problem"), (403, b"", 1, "error 403"),
                                        (429, b"", 1, "error 429"), (529, b"", 1, "error 529"), (302, b"", 1, "error 302"), (307, b"", 1, "error 307")):
            self.setUp()
            self.clip(KEY)
            plan.update(status=status, body=body)
            del seen[:]
            self.run_it("--test", "ANTHROPIC_API_KEY", tool=practice, env={"no_proxy": "127.0.0.1"})
            self.assertEqual(self.rc, rc, self.out)
            self.assertIn(words, self.out)
            self.assertEqual(seen, [("/v1/models?limit=1", KEY, "2023-06-01")])
            self.assertNotIn(KEY, self.out)
            self.assertEqual(self.clip_now(), "(key cleared by oprun)")
        for name in ("json.py", "ssl.py", "certifi.py", "socket.py"):  # your own files must not get in the way
            with open(os.path.join(self.dir, name), "w") as stream:
                stream.write("raise SystemExit('WRONG FILE')\n")
        practice_too = os.path.join(self.dir, "practice.py")
        with open(practice) as old, open(practice_too, "w") as stream:
            stream.write(old.read())
        plan.update(status=200, body=good)
        self.clip(KEY)
        os.remove(os.path.join(self.box, "copied"))
        self.run_it("--test", "ANTHROPIC_API_KEY", tool=practice_too, env={"no_proxy": "127.0.0.1"})
        self.assertIn("The key works", self.out)
        self.setUp()
        self.clip(KEY)
        server.shutdown()
        server.server_close()
        self.run_it("--test", "ANTHROPIC_API_KEY", tool=practice, env={"no_proxy": "127.0.0.1"})
        self.assertEqual(self.rc, 1)
        self.assertIn("no usable answer", self.out)
        self.assertNotIn("Traceback", self.out)

    def test_stops_when_claudekey_would_use_its_saved_key(self):
        home = os.path.join(self.dir, "home")
        folder = os.path.join(home, "Documents", ".claudekey")
        os.makedirs(folder)
        tool = os.path.join(home, "Documents", "claudekey.py")
        with open(tool, "w") as stream:
            stream.write("print('RAN')\n")
        self.clip(KEY)
        self.run_it("ANTHROPIC_API_KEY", tool, "test", env={"HOME": home})
        self.assertIn("RAN", self.out)
        with open(os.path.join(folder, "key"), "w") as stream:
            stream.write("x")
        self.run_it("ANTHROPIC_API_KEY", tool, "test", env={"HOME": home})
        self.assertEqual(self.rc, 2)
        self.assertNotIn("RAN", self.out)
        self.assertIn("uses that one instead", self.out)
        os.remove(os.path.join(self.box, "copied"))  # the key is copied again
        self.clip(KEY)
        self.run_it("ANTHROPIC_API_KEY", "s.py", "ANTHROPIC_API_KEY", env={"HOME": home})
        self.assertIn("RAN True", self.out)

    def test_short_name_is_found_in_documents(self):
        home = os.path.join(self.dir, "home")
        documents, elsewhere = os.path.join(home, "Documents"), os.path.join(self.dir, "elsewhere")
        os.makedirs(os.path.join(documents, "sub"))
        os.mkdir(elsewhere)
        for name, word in (("mine.py", "DOCS"), (os.path.join("sub", "deep.py"), "DEEP")):
            with open(os.path.join(documents, name), "w") as stream:
                stream.write("print('RAN', '%s', __file__)\n" % word)
        for args, words in ((("mine.py",), "RAN DOCS"), (("sub/deep.py",), "RAN DEEP"), (("~/Documents/mine.py",), "RAN DOCS")):
            self.clip(KEY)
            self.run_it("ANTHROPIC_API_KEY", *args, cwd=elsewhere, env={"HOME": home})
            self.assertIn(words, self.out)
            os.remove(os.path.join(self.box, "copied"))
        with open(os.path.join(elsewhere, "mine.py"), "w") as stream:
            stream.write("print('RAN HERE')\n")
        self.run_it("ANTHROPIC_API_KEY", "mine.py", cwd=elsewhere, env={"HOME": home})
        self.assertIn("RAN HERE", self.out)
        self.run_it("ANTHROPIC_API_KEY", "/nope/mine.py", cwd=elsewhere, env={"HOME": home})
        self.assertIn("no file at /nope/mine.py", self.out)
        self.run_it("ANTHROPIC_API_KEY", "gone.py", cwd=elsewhere, env={"HOME": home})
        self.assertIn("no file at %s" % os.path.join(elsewhere, "gone.py"), self.out)

    def test_stray_words_are_never_taken_as_a_key(self):
        self.clip(CMD, RESEND)
        self.run_it("MY_TOKEN", "s.py", "MY_TOKEN", typed="yes-I-did-it\n", want=RESEND)
        self.assertIn("Leave that line empty", self.out)
        self.assertIn("RAN True", self.out)


class Refusing(Base):
    def test_bad_values(self):
        for name, text, why in (
                ("ANTHROPIC_API_KEY", KEY[:20] + "\u200b" + KEY[20:], "character no key contains"),
                ("ANTHROPIC_API_KEY", KEY + "\n" + KEY, "more than one line"),
                ("ANTHROPIC_API_KEY", KEY[:30], "only 30 characters"),
                ("ANTHROPIC_API_KEY", KEY.replace("api03", "admin01"), "Admin key"),
                ("ANTHROPIC_API_KEY", RESEND, "should start with sk-ant-"),
                ("ANTHROPIC_API_KEY", b"\xff\xfe\x00", "character no key contains"),
                ("RESEND_API_KEY", KEY, "should start with re_"),
                ("MY_TOKEN", "https://example.com/abc", "link"),
                ("MY_TOKEN", b"<denied>", "did not allow"),
                ("MY_TOKEN", "(key cleared by oprun)", "copy it again"),
                ("MY_TOKEN", "short12", "only 7 characters")):
            self.setUp()
            self.clip(text)
            self.run_it(name, "s.py", name, typed="q\n")
            self.assertIn(why, self.out)
            self.assertNotIn("RAN", self.out)
            self.assertEqual(self.rc, 1)

    def test_other_key_types(self):
        for name, value in (("RESEND_API_KEY", RESEND), ("MY_TOKEN", "abcd1234")):
            self.setUp()
            self.clip(value)
            self.run_it(name, "s.py", name, want=value)
            self.assertIn("RAN True", self.out)

    def test_bad_commands(self):
        self.clip(KEY)
        os.mkdir(os.path.join(self.work, "folder.py"))
        for args, words in (((), "python3 oprun.py --check"), (("--help",), "python3 oprun.py --check"), (("--chekc", "ANTHROPIC_API_KEY"), "python3 oprun.py --check"), (("ANTHROPIC_API_KEY",), "myscript.py"),
                            (("--paste", "ANTHROPIC_API_KEY"), "myscript.py"), (("--check",), "myscript.py"),
                            (("ANTHROPIC_API_KEY", "nope.py"), "no file at"), (("ANTHROPIC_API_KEY", "folder.py"), "no file at"),
                            (("A B", "s.py"), "key's name"), (("9A", "s.py"), "key's name"), (("A=b", "s.py"), "key's name"),
                            ((KEY, "s.py"), "has the key itself in it"), ((RESEND + "x" * 9, "s.py"), "has the key itself in it"),
                            (("--check", KEY), "replace that key"), (("ANTHROPIC_API_KEY=" + KEY, "s.py"), "replace that key"),
                            (("ANTHROPIC_API_KEY", KEY), "replace that key"), (("--test", KEY), "replace that key"),
                            (("--test", "RESEND_API_KEY"), "--test knows ANTHROPIC_API_KEY only"), (("--test",), "python3 oprun.py --test")):
            self.run_it(*args)
            self.assertIn(words, self.out)
            self.assertEqual((self.rc, self.reads()), (2, 0), args)

    def test_claudekey_setup_is_stopped(self):
        self.script("claudekey.py", "import sys; print('RAN', sys.argv[1:])")
        self.clip(KEY)
        self.run_it("ANTHROPIC_API_KEY", "claudekey.py")
        self.assertIn("saves the key on this phone", self.out)
        self.assertEqual((self.rc, self.reads()), (2, 0))
        self.run_it("ANTHROPIC_API_KEY", "claudekey.py", "test")
        self.assertIn("RAN ['test']", self.out)


class Clipboard(Base):
    def test_check_only(self):
        self.clip(KEY)
        self.run_it("--check", "ANTHROPIC_API_KEY")
        self.assertIn("looks right: %d characters" % len(KEY), self.out)
        self.assertEqual((self.rc, self.clip_now()), (0, "(key cleared by oprun)"))

    def test_not_cleared_is_said(self):
        for name in ("nocopy", "denylater"):
            self.setUp()
            self.flag(name)
            self.clip(KEY)
            self.run_it("ANTHROPIC_API_KEY", "s.py", "ANTHROPIC_API_KEY")
            self.assertIn("could not be cleared", self.out)
            self.assertIn("RAN True", self.out)

    def test_no_clipboard_commands(self):
        self.run_it("ANTHROPIC_API_KEY", "s.py", tools=False, typed="\n\n")
        self.assertIn("--paste", self.out)
        self.assertEqual(self.rc, 1)
        self.assertNotIn("Copy ANTHROPIC", self.out)
        self.run_it("--paste", "ANTHROPIC_API_KEY", "s.py", "ANTHROPIC_API_KEY", tools=False, typed=KEY + "\n")
        self.assertIn("RAN True", self.out)
        self.assertIn("The screen was cleared", self.out)
        self.assertIn("type  clear  before you leave a-Shell", self.out)
        self.assertIn("clipboard could not be cleared", self.out)

    def test_paste_mode(self):
        for typed, words in (("\n", "no text to use"), ("", "no text to use"), ("nope\n", "should start with")):
            self.run_it("--paste", "ANTHROPIC_API_KEY", "s.py", typed=typed)
            self.assertIn(words, self.out)
            self.assertNotIn("Traceback", self.out)
            self.assertEqual((self.rc, self.reads()), (1, 0))
        self.assertEqual(self.wiped(), 1)  # only the time something was typed
        self.run_it("--paste", "MY_TOKEN", "s.py", "MY_TOKEN", typed=RESEND + "\n", want=RESEND)
        self.assertIn("RAN True", self.out)
        self.assertEqual(self.wiped(), 2)
        self.assertLess(self.out.index("The screen was cleared"), self.out.index("looks right"))


class Inside(unittest.TestCase):
    def test_frozen_or_odd_clipboard_command(self):
        module = load()
        real = module.subprocess.run
        self.addCleanup(setattr, module.subprocess, "run", real)
        for error in (subprocess.TimeoutExpired("pbpaste", 60), OSError(8, "exec"), ValueError("x"), TypeError("x"), NotImplementedError()):
            def broken(*a, **k):
                self.assertTrue(0 < k["timeout"] <= 60)
                raise error
            module.subprocess.run = broken
            self.assertIsNone(module.run_tool("pbpaste"))
            self.assertFalse(module.clear_clipboard())

    def test_random_clipboards(self):
        module, rng = load(), random.Random(7)
        pools = ("abcXYZ019_-", "abc \n\t", "sk-ant-api03", "\u00e9\u200b\ufeff\u202e\x00\x07", "(null)https://", "\U0001f600\u2014'\"`$;|&")
        for turn in range(60000):
            text = rng.choice(("", "sk-ant-", "re_", "sk-ant-admin")) + "".join(rng.choice(rng.choice(pools)) for _ in range(rng.randrange(70)))
            name = rng.choice(("ANTHROPIC_API_KEY", "RESEND_API_KEY", "MY_TOKEN"))
            reason = module.problem_with(name, text)
            if reason is None:
                self.assertRegex(text, r"\A[!-~]{8,}\Z")
                if name == "ANTHROPIC_API_KEY":
                    self.assertTrue(text.startswith("sk-ant-") and len(text) >= 40)
                os.environ["OPRUN_FUZZ"] = text
                text.encode("latin-1")
            elif len(text) > 22:
                self.assertNotIn(text, reason)
        os.environ.pop("OPRUN_FUZZ", None)

    def test_help_matches_program(self):
        module = load()
        with open(OPRUN, encoding="utf-8") as stream:
            source = stream.read()
        source.encode("ascii")
        self.assertIn("oprun %s:" % module.VERSION, module.__doc__)
        for flag in set(re.findall(r"--[a-z]+", source)):
            self.assertIn(flag, module.__doc__)


if __name__ == "__main__":
    unittest.main()
