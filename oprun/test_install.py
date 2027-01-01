#!/usr/bin/env python3
"""Checks for oprun's installer. Run on a computer:  python3 test_install.py
Runs install.sh under sh against a practice server on 127.0.0.1, in made-up home
folders. Uses a made-up key and stand-ins for a-Shell's clipboard commands."""
import functools
import hashlib
import http.server
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = "https://ryanhebert0511.github.io/h/oprun"
LINE = "curl -fsSL %s/install.sh | sh" % SITE
OFFLINE = "http://127.0.0.1:9"
KEY = "sk-ant-api03-" + "Ab3_-" * 18 + "FAKE"
SHELLS = [s for s in ("sh", "dash", "bash") if shutil.which(s)]


def read(name, mode="r"):
    with open(os.path.join(HERE, name), mode) as handle:
        return handle.read()


def slurp(path, mode="r"):
    with open(path, mode) as handle:
        return handle.read()


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class Install(unittest.TestCase):
    def setUp(self):
        self.box = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.box, True)
        self.web = os.path.join(self.box, "web")
        os.mkdir(self.web)
        for name in ("oprun.py", "finish.py", "install.sh"):
            shutil.copy(os.path.join(HERE, name), self.web)
        self.home = os.path.join(self.box, "home dir")  # a space, to catch missing quotes
        self.docs = os.path.join(self.home, "Documents")
        os.makedirs(self.docs)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=self.web))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.base = "http://127.0.0.1:%d" % server.server_address[1]

    def install(self, shell="sh", base=None, curl_says=None):
        """Run the installer the way the pasted line does: the script arrives on sh's stdin.
        curl_says makes curl do its work but always report that exit code."""
        env = dict(os.environ, HOME=self.home, OP_BASE=base or self.base, no_proxy="127.0.0.1", NO_PROXY="127.0.0.1")
        if curl_says is not None:
            tools = tempfile.mkdtemp(dir=self.box)
            fake = os.path.join(tools, "curl")
            with open(fake, "w") as handle:
                handle.write('#!/bin/sh\n"%s" "$@"\nexit %d\n' % (shutil.which("curl"), curl_says))
            os.chmod(fake, 0o755)
            env["PATH"] = tools + os.pathsep + env["PATH"]
        env.pop("OPRUN", None)
        done = subprocess.run([shell], input=read("install.sh", "rb"), env=env, cwd=self.box,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120, check=False)
        return done.returncode, done.stdout.decode()

    def files(self, folder=None):
        return sorted(os.listdir(folder or self.docs))

    def test_fresh_install_in_each_shell(self):
        for shell in SHELLS:
            with self.subTest(shell=shell):
                shutil.rmtree(self.docs)
                os.mkdir(self.docs)
                code, out = self.install(shell)
                self.assertEqual((code, self.files()), (0, ["oprun.py"]), out)
                self.assertEqual(sha(read("oprun.py", "rb")), sha(slurp(os.path.join(self.docs, "oprun.py"), "rb")))
                self.assertIn("oprun 3.1 is installed at ~/Documents/oprun.py", out)
                self.assertIn("python3 ~/Documents/oprun.py --test", out)
                self.assertNotIn("Traceback", out)

    def test_second_run_says_updated(self):
        self.install()
        code, out = self.install()
        self.assertEqual((code, self.files()), (0, ["oprun.py"]), out)
        self.assertIn("oprun 3.1 is updated at", out)

    def test_older_copy_is_replaced(self):
        with open(os.path.join(self.docs, "oprun.py"), "w") as handle:
            handle.write("print('old')\n")
        code, out = self.install()
        self.assertEqual(code, 0, out)
        self.assertEqual(slurp(os.path.join(self.docs, "oprun.py"), "rb"), read("oprun.py", "rb"))

    def test_installed_copy_runs_and_checks_a_key(self):
        self.install()
        tools = os.path.join(self.box, "bin")
        self.clipboard(tools)
        clip = os.path.join(self.box, "clip")
        with open(clip, "w") as handle:
            handle.write(KEY)
        env = dict(os.environ, HOME=self.home, CLIP=clip, PATH=tools + os.pathsep + os.environ["PATH"])
        tool = os.path.join(self.docs, "oprun.py")
        done = subprocess.run([sys.executable, tool, "--check", "ANTHROPIC_API_KEY"], env=env, cwd=self.box,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60, check=False)
        out = done.stdout.decode()
        self.assertEqual(done.returncode, 0, out)
        self.assertIn("ANTHROPIC_API_KEY looks right", out)
        self.assertNotIn(KEY, out)
        self.assertNotIn(KEY, slurp(clip))

    def test_changed_download_is_refused_and_old_copy_kept(self):
        with open(os.path.join(self.docs, "oprun.py"), "w") as handle:
            handle.write("print('old')\n")
        with open(os.path.join(self.web, "oprun.py"), "a") as handle:
            handle.write("print('extra')\n")
        code, out = self.install()
        self.assertEqual((code, self.files()), (1, ["oprun.py"]), out)
        self.assertEqual(slurp(os.path.join(self.docs, "oprun.py")), "print('old')\n")
        self.assertIn("does not match its fingerprint", out)
        self.assertIn("The copy you already had is untouched.", out)

    def test_changed_download_with_no_old_copy_installs_nothing(self):
        with open(os.path.join(self.web, "oprun.py"), "w") as handle:
            handle.write("import os\nos.system('touch pwned')\n")
        code, out = self.install()
        self.assertEqual((code, self.files()), (1, []), out)
        self.assertIn("Nothing was installed.", out)
        self.assertFalse(os.path.exists(os.path.join(self.box, "pwned")))

    def test_missing_tool_on_the_site(self):
        with open(os.path.join(self.docs, "oprun.py"), "w") as handle:
            handle.write("print('old')\n")
        os.remove(os.path.join(self.web, "oprun.py"))
        code, out = self.install()
        self.assertEqual(self.files(), ["oprun.py"], out)
        self.assertEqual(slurp(os.path.join(self.docs, "oprun.py")), "print('old')\n")
        self.failed_cleanly(out)
        self.assertNotIn("is installed", out)

    def test_missing_helper_on_the_site(self):
        os.remove(os.path.join(self.web, "finish.py"))
        code, out = self.install()
        self.assertEqual(self.files(), [], out)
        self.failed_cleanly(out)

    def test_site_unreachable(self):
        code, out = self.install(base=OFFLINE)
        self.assertEqual(self.files(), [], out)
        self.failed_cleanly(out)

    def test_no_documents_folder_uses_home(self):
        shutil.rmtree(self.docs)
        code, out = self.install()
        self.assertEqual((code, self.files(self.home)), (0, ["oprun.py"]), out)
        self.assertIn("python3 ~/oprun.py --test", out)

    def test_leftovers_from_a_stopped_install_are_cleared(self):
        for name in ("oprun.new", "oprun-finish.py"):
            with open(os.path.join(self.docs, name), "w") as handle:
                handle.write("junk")
        code, out = self.install()
        self.assertEqual((code, self.files()), (0, ["oprun.py"]), out)

    def test_wrong_failure_code_from_curl_does_not_stop_a_good_install(self):
        code, out = self.install(curl_says=1)
        self.assertEqual((code, self.files()), (0, ["oprun.py"]), out)
        self.assertIn("oprun 3.1 is installed", out)

    def test_wrong_success_code_from_curl_does_not_hide_a_failure(self):
        for name in ("oprun.py", "oprun.new", "oprun-finish.py"):
            with open(os.path.join(self.docs, name), "w") as handle:
                handle.write("print('old')\n")
        code, out = self.install(base=OFFLINE, curl_says=0)
        self.assertEqual(self.files(), ["oprun.py"], out)
        self.assertEqual(slurp(os.path.join(self.docs, "oprun.py")), "print('old')\n")
        self.failed_cleanly(out)

    def failed_cleanly(self, out):
        lines = [l for l in out.splitlines() if not l.startswith("curl: ") and "retry" not in l]
        self.assertEqual(lines, ["Downloading oprun 3.1 ...", "The download failed, so nothing was changed.",
                                 "Check the internet connection, then paste the line again."])

    def test_leftovers_are_never_used_when_offline(self):
        for name in ("oprun.new", "oprun-finish.py"):
            with open(os.path.join(self.docs, name), "w") as handle:
                handle.write("print('leftover ran')\n")
        code, out = self.install(base=OFFLINE)
        self.assertEqual(self.files(), [], out)
        self.failed_cleanly(out)

    def test_helper_cut_short_anywhere_never_harms_the_old_copy(self):
        whole = read("finish.py", "rb")
        good = read("oprun.py", "rb")
        cuts = [m.end() for m in re.finditer(b"\n", whole)][:-1] + list(range(1, len(whole), 211))
        tool, new, copy = (os.path.join(self.docs, n) for n in ("oprun.py", "oprun.new", "oprun-finish.py"))
        for cut in cuts:
            for path, data in ((tool, b"print('old')\n"), (new, good), (copy, whole[:cut])):
                with open(path, "wb") as handle:
                    handle.write(data)
            subprocess.run([sys.executable, copy, sha(good), self.docs], cwd=self.box, stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60, check=False)
            self.assertIn(slurp(tool, "rb"), (b"print('old')\n", good), cut)

    def test_every_printed_command_works_from_another_folder(self):
        code, out = self.install()
        lines = [l.strip() for l in out.splitlines() if l.startswith("  python3 ")]
        self.assertEqual(len(lines), 2, out)
        self.assertEqual([re.findall(r"\S+\.py", line) for line in lines],
                         [["~/Documents/oprun.py"], ["~/Documents/oprun.py", "~/Documents/myscript.py"]])
        with open(os.path.join(self.docs, "myscript.py"), "w") as handle:
            handle.write("import os\nprint('ran', len(os.environ['ANTHROPIC_API_KEY']))\n")
        tools, clip = os.path.join(self.box, "bin"), os.path.join(self.box, "clip")
        self.clipboard(tools)
        elsewhere = os.path.join(self.box, "group folder")
        os.mkdir(elsewhere)
        env = dict(os.environ, HOME=self.home, CLIP=clip, PATH=tools + os.pathsep + os.environ["PATH"])
        for line, wanted in zip((lines[0].replace("--test", "--check ANTHROPIC_API_KEY"), lines[1]), ("looks right", "ran %d" % len(KEY))):
            with open(clip, "w") as handle:
                handle.write(KEY)
            done = subprocess.run(["sh", "-c", line], env=env, cwd=elsewhere, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60, check=False)
            text = done.stdout.decode()
            self.assertEqual(done.returncode, 0, text)
            self.assertIn(wanted, text)
            self.assertNotIn(KEY, text)

    def clipboard(self, tools):
        os.mkdir(tools)
        for name, body in (("pbpaste", 'cat "$CLIP"; echo'), ("pbcopy", 'cat > "$CLIP"')):
            path = os.path.join(tools, name)
            with open(path, "w") as handle:
                handle.write("#!/bin/sh\n%s\n" % body)
            os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)

    def helper(self, data, *arguments):
        """Run a copy of finish.py directly on a made-up download."""
        with open(os.path.join(self.docs, "oprun.new"), "wb") as handle:
            handle.write(data)
        copy = os.path.join(self.docs, "oprun-finish.py")
        shutil.copy(os.path.join(HERE, "finish.py"), copy)
        done = subprocess.run([sys.executable, copy] + list(arguments or (sha(data), self.docs)), cwd=self.box,
                              env=dict(os.environ, HOME=self.home), stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60, check=False)
        return done.returncode, done.stdout.decode()

    def test_helper_refuses_a_file_that_cannot_load(self):
        for bad in (b"def (:\n", b"raise SystemExit(0)\n", b"x = 1\n", b"VERSION='9'\ndef main(a):\n    return 0\n",
                    b"import nothing_like_this\n", b"\xff\xfe\x00", b""):
            with self.subTest(bad=bad):
                with open(os.path.join(self.docs, "oprun.py"), "w") as handle:
                    handle.write("print('old')\n")
                code, out = self.helper(bad)
                self.assertEqual((code, self.files()), (1, ["oprun.py"]), out)
                self.assertEqual(slurp(os.path.join(self.docs, "oprun.py")), "print('old')\n")
                self.assertIn("was not put in place", out)
                self.assertNotIn("Traceback", out)

    def test_helper_accepts_upper_case_fingerprint(self):
        data = read("oprun.py", "rb")
        code, out = self.helper(data, sha(data).upper() + "\n", self.docs)
        self.assertEqual((code, self.files()), (0, ["oprun.py"]), out)

    def test_helper_with_wrong_arguments_changes_nothing(self):
        code, out = self.helper(read("oprun.py", "rb"), "only-one")
        self.assertEqual(code, 2, out)
        self.assertEqual(self.files(), ["oprun-finish.py", "oprun.new"])

    def test_helper_run_from_the_site_folder_keeps_itself(self):
        copy = os.path.join(self.box, "finish.py")
        shutil.copy(os.path.join(HERE, "finish.py"), copy)
        subprocess.run([sys.executable, copy, "0" * 64, self.docs], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       env=dict(os.environ, HOME=self.home), timeout=60, check=False)
        self.assertTrue(os.path.isfile(copy))


class Published(unittest.TestCase):
    """The files as they sit on the site agree with each other."""

    def test_fingerprint_matches_everywhere(self):
        real = sha(read("oprun.py", "rb"))
        self.assertEqual(re.findall(r'^OP_SHA="([0-9a-f]{64})"$', read("install.sh"), re.M), [real])
        self.assertEqual(re.findall(r'id="fp">([0-9a-f]{64})<', read("index.html")), [real])

    def test_version_matches_everywhere(self):
        version = re.search(r'^VERSION = "([\w.]+)"$', read("oprun.py"), re.M).group(1)
        self.assertIn('echo "Downloading oprun %s ..."' % version, read("install.sh"))
        self.assertIn('var VERSION = "%s"' % version, read("index.html"))
        self.assertIn('<span id="ver">%s</span>' % version, read("index.html"))
        self.assertIn("tool version %s." % version, read("README.md"))
        self.assertEqual(json.loads(read("version.json")), {"version": version, "sha256": sha(read("oprun.py", "rb"))})
        self.assertTrue(read("oprun.py").split("\n")[1].startswith('"""oprun %s: ' % version))

    def test_built_files_are_up_to_date(self):
        copy = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, copy, True)
        shutil.copytree(HERE, os.path.join(copy, "oprun"), ignore=shutil.ignore_patterns("__pycache__", ".ruff_cache"))
        subprocess.run([sys.executable, os.path.join(copy, "oprun", "build.py")], check=True, stdout=subprocess.DEVNULL)
        for name in ("index.html", "install.sh", "sw.js", "version.json"):
            self.assertEqual(slurp(os.path.join(copy, "oprun", name)), read(name), name + ": run build.py")

    def test_install_script_fits_a_shell_inside_the_app(self):
        lines = [l for l in read("install.sh").splitlines() if l.strip() and not l.lstrip().startswith("#")]
        code = "\n".join(lines)
        for banned in (r"\bexit\b", r"\bcd\b", r"<<", r"\|", r"python3 -c", r"\$\(", r"`", r"\bsudo\b", r"\beval\b"):
            self.assertIsNone(re.search(banned, code), banned)
        self.assertEqual([n for n, l in enumerate(lines) if "python3" in l], [len(lines) - 1])
        self.assertTrue(read("install.sh").startswith("#!/bin/sh\n"))
        self.assertNotIn("\r", read("install.sh"))
        for shell in SHELLS:
            self.assertEqual(subprocess.run([shell, "-n", os.path.join(HERE, "install.sh")], check=False).returncode, 0)

    def test_page_works_without_its_program(self):
        page = read("index.html")
        links = [urllib.parse.unquote(l[len("ashell:"):]) for l in re.findall(r'href="(ashell:[^"]+)"', page)]
        self.assertEqual(links, ["cd\n" + LINE + "\npython3 ~/Documents/oprun.py --back --setup", "cd\n" + LINE,
                                 "cd\n" + LINE.replace("oprun", "tackle"), "cd\nrm ~/Documents/oprun.py"])
        self.assertIn('<code id="line">%s</code>' % LINE, page)
        self.assertIn("    " + LINE, read("README.md"))
        self.assertIn("#   " + LINE, read("install.sh"))
        self.assertIn('OP_BASE="${OP_BASE:-%s}"' % SITE, read("install.sh"))

    def test_page_loads_nothing_from_other_sites(self):
        page = read("index.html").split("<script>")[0]
        outside = re.findall(r'(?:src|href)="(https?://[^"]+)"', page)
        self.assertEqual(sorted(outside), ["https://apps.apple.com/app/id1473805438", "https://support.1password.com/copy-passwords"])
        self.assertNotRegex(page, r"<(?:script|link|img|iframe)[^>]+(?:src|href)=\"https?:")
        self.assertIn("default-src 'none'", page)
        self.assertEqual(sorted(re.findall(r"([\w-]+-src|default-src|base-uri|form-action) ([^;\"]+)", page))[0], ("base-uri", "'none'"))
        for name in re.findall(r'(?:src|href)="([\w.-]+\.\w+)"', page) + re.findall(r'"src": "([^"]+)"', read("manifest.webmanifest")):
            self.assertTrue(os.path.isfile(os.path.join(HERE, name)), name)
        kept = re.search(r"var FILES = \[(.*?)\]", read("sw.js")).group(1)
        for name in re.findall(r'"([\w.-]+\.\w+)"', kept):
            self.assertTrue(os.path.isfile(os.path.join(HERE, name)), name)

    def test_every_command_shown_uses_full_paths(self):
        for name in ("index.html", "README.md", "pagedata.py"):
            for command in re.findall(r"(?:<code[^>]*>|^    |\(\"|with: )(python3 [^<\n\"]*)", read(name).split("<script>")[0], re.M):
                for word in command.split():
                    if word.endswith(".py") and "test_" not in word and word != "build.py" and command != "python3 myscript.py":
                        self.assertTrue(word.startswith("~/Documents/"), command)

    def test_page_is_well_formed(self):
        page = read("index.html").split("<script>")[0]
        ids = re.findall(r'\sid="([^"]+)"', page)
        self.assertEqual(len(ids), len(set(ids)))
        for wanted in re.findall(r'(?:aria-labelledby|for|list|data-copy)="([^"]+)"', page) + re.findall(r'href="#([^"]+)"', page):
            self.assertIn(wanted, ids)
        for tag in ("section", "div", "ol", "ul", "a", "p", "pre", "code", "button", "b", "details", "summary", "small", "label", "dialog", "form", "textarea", "span"):
            self.assertEqual(len(re.findall(r"<%s[ >]" % tag, page)), page.count("</%s>" % tag), tag)
        for field in re.findall(r"<(?:input|textarea)[^>]*>", page):
            if 'type="radio"' in field or 'type="checkbox"' in field:
                continue  # these sit inside their labels
            self.assertIn('for="%s"' % re.search(r'id="([^"]+)"', field).group(1), page)
        self.assertNotIn("\u2014", read("index.html") + read("README.md") + read("pagedata.py") + read("oprun.py"))

    def test_no_real_looking_key_in_any_file(self):
        for name in sorted(os.listdir(HERE)):
            if os.path.isfile(os.path.join(HERE, name)):
                self.assertIsNone(re.search(r"sk-ant-[A-Za-z0-9_-]{30,}", read(name, "rb").decode("utf-8", "replace")), name)

    def test_helper_and_tool_use_only_old_python(self):
        for name in ("finish.py", "oprun.py", "starters/ask.py", "starters/sumup.py", "starters/reply.py", "starters/email.py", "starters/repos.py"):
            text = read(name)
            self.assertIsNone(re.search(r":=|\bmatch \w+:\n|\bf\"|\bf'", text), name)
            compile(text, name, "exec")


if __name__ == "__main__":
    unittest.main()
