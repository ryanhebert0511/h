#!/usr/bin/env python3
"""Checks for the page: that it is up to date, asks no other site for anything, and says
nothing that is not so. Run on a computer:  python3 tests/test_page.py   (needs Node)

    LINKS=1 python3 tests/test_page.py      also opens every outside link once
    DESK_ALL=/path/to/all.py                also reads the lines of the other six tools' installer
"""
import ast
import collections
import contextlib
import hashlib
import html.parser
import importlib.util
import io
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_practice  # noqa: E402

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
NEAR = os.path.join(HERE, "..")
OWN = "https://ryanhebert0511.github.io/h/keydesk/"
HOME = "https://ryanhebert0511.github.io/h/"
OUTSIDE = {one.page for one in test_practice.load().SERVICES.values()} | {"https://apps.apple.com/us/app/a-shell/id1473805438", "https://apps.apple.com/app/id1473805438", "https://platform.claude.com/", "https://support.1password.com/", "https://support.apple.com/", "https://github.com/ryanhebert0511/h",
           "https://rcheber76-siri-find.static.hf.space/", "https://dealdesk-install.khqg4xpthj.workers.dev/", "https://api.anthropic.com/", "https://raw.githubusercontent.com/ryanhebert0511/h/", HOME, "https://claude.ai/", "https://status.claude.com", "https://github.com/holzschu/", "https://holzschu.github.io/a-Shell_iOS/",
           "https://letsdatascience.com/", "https://releasebot.io/", "https://developer.apple.com/"}
REPORT = {"date", "oprun", "claudekey", "page", "browser", "practice", "planted", "caught"}


def read(*parts):
    with open(os.path.join(HERE, *parts), encoding="utf-8") as handle:
        return handle.read()


class Tags(html.parser.HTMLParser):
    """Every opening tag of a page with its attributes, and which tags were left open"""
    EMPTY = {"meta", "link", "br", "img", "input", "hr", "use", "path", "circle", "rect", "stop", "line", "polyline", "ellipse", "polygon"}

    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.tags, self.open, self.words, self.wrong = [], [], [], []
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))
        if tag not in self.EMPTY:
            self.open.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def handle_endtag(self, tag):
        if tag in self.EMPTY:
            return
        if not self.open or self.open.pop() != tag:
            self.wrong.append((tag, self.getpos()))

    def handle_data(self, data):
        if self.open and self.open[-1] not in ("script", "style"):
            self.words.append(data)


@unittest.skipUnless(test_practice.NODE, "Node is not installed")
class ThePage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = test_practice.load()
        cls.page = test_practice.Page()
        cls.data = cls.page.data
        cls.built = read("index.html")
        cls.facts = json.loads(re.search(r"^var FACTS=(.*);$", cls.built, re.M).group(1))
        cls.items = collections.OrderedDict((item["id"], item) for group in cls.data["LIBRARY"] for item in group["items"])

    @classmethod
    def tearDownClass(cls):
        cls.page.close()

    def test_built_files_are_up_to_date(self):
        done = subprocess.run([sys.executable, "-B", os.path.join(HERE, "build_page.py"), "--check"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
        self.assertEqual((done.returncode, done.stdout.decode().strip()), (0, "Everything is up to date."))

    def test_versions_agree(self):
        """The page must not offer an update that does not exist, nor hide one"""
        live = json.loads(read("version.json"))
        self.assertEqual(live, {"page": self.facts["page"], "build": self.facts["build"]})
        self.assertIn('"key-desk-%s"' % live["build"], read("sw.js"))
        self.assertEqual((self.facts["version"], self.facts["help"]), (self.tool.VERSION, self.tool.__doc__))
        found = self.page.call("versionsFrom", json.loads(read("..", "tools.json")), json.loads(read("..", "ocr", "version.json")), read("..", "claudekey", "install.sh"), json.loads(read("..", "oprun", "version.json")))
        self.assertEqual(found, {"oprun": self.facts["version"], "claudekey": self.facts["claudekey"], "ictrl-ocr": self.facts["ictrl"], "OCR Plus": self.facts["ocrplus"]})
        for odd in ("<b>", "1.2.x", "", None, 5, "1.2.3.4.5", "99999", ["3.1"]):
            self.assertEqual(self.page.call("versionsFrom", {"ictrl-ocr": {"version": odd}}, {"version": odd}, 'echo "Downloading claudekey 1.2.3.4.5 ..."', {"version": odd}), {}, odd)
        self.assertEqual(self.page.call("versionsFrom", None, None, None, None), {})
        news = {(one[0], one[1]) for one in self.data["NEWS"]}
        for name, version in (("oprun", self.facts["version"]), ("claudekey", self.facts["claudekey"]), ("Key Desk", self.facts["page"])):
            self.assertIn((name, version), news)

    def test_the_fingerprints_proof_compares(self):
        """Every program Proof looks at, and the list it compares it with"""
        code = read("site", "app.js")
        rows = re.findall(r'\{ name: "([^"]+)", file: "([^"]+)", list: "([^"]+)", read: function', code)
        self.assertEqual([one[0] for one in rows], ["oprun", "claudekey", "ictrl-ocr", "OCR Plus", "mytools"])
        for name, file, where in rows:
            with open(os.path.join(HERE, file), "rb") as handle:
                print_ = hashlib.sha256(handle.read()).hexdigest()
            self.assertIn(print_, read(*where.split("/")), name)

    def test_report_has_real_numbers(self):
        report = self.facts["report"]
        self.assertEqual(set(report), REPORT)
        for name in REPORT - {"date"}:
            self.assertGreater(report[name], 0, name)
        self.assertLessEqual(report["caught"], report["planted"])
        self.assertRegex(report["date"], r"^20\d\d-\d\d-\d\d$")

    # ---- nothing comes from anywhere else ----------------------------------------------

    def test_the_page_asks_no_other_site(self):
        seen = Tags(self.built)
        self.assertEqual((seen.open, seen.wrong), ([], []))
        for tag, about in seen.tags:
            for name, value in about.items():
                if name in ("src", "href", "srcset", "poster", "data", "xlink:href", "action") and value and not value.startswith("#"):
                    if tag == "a":
                        self.assertTrue(value.startswith("ashell:") or any(value.startswith(one) for one in OUTSIDE) or os.path.exists(os.path.join(HERE, value)), value)
                    else:
                        self.assertNotRegex(value, r"^(?:https?:)?//", (tag, value))
                self.assertNotEqual(name, "style", tag)      # the page's own rule would refuse it
                self.assertFalse(name.startswith("on"), (tag, name))
        style = re.search(r"<style>(.*?)</style>", self.built, re.S).group(1)
        self.assertNotRegex(style, r"@import|url\((?!data:|#|\"data:|'data:)")
        code = re.search(r"<script>(.*?)</script>", self.built, re.S).group(1)
        self.assertNotRegex(code, r"\beval\(|new Function|innerHTML|outerHTML|insertAdjacentHTML|document\.write|\.cssText|importScripts|XMLHttpRequest|sendBeacon|WebSocket|EventSource|document\.cookie")
        self.assertEqual(sorted(set(re.findall(r'(?:fetch|read|get)\(\s*"([^"]+)"', code))), ["../claudekey/install.sh", "../ocr/version.json", "../oprun/oprun.py", "../oprun/version.json", "../tools.json", "version.json"])

    def test_the_rules_for_the_browser(self):
        rules = next(about["content"] for tag, about in Tags(self.built).tags if about.get("http-equiv") == "Content-Security-Policy")
        said = dict(rule.strip().split(" ", 1) for rule in rules.split(";"))
        for name, inside in (("script-src", "script"), ("style-src", "style")):
            text = re.findall(r"<%s>(.*?)</%s>" % (inside, inside), self.built, re.S)
            self.assertEqual(len(text), 1)
            import base64
            self.assertEqual(said[name], "'sha256-%s'" % base64.b64encode(hashlib.sha256(text[0].encode()).digest()).decode())
        self.assertEqual((said["default-src"], said["connect-src"], said["base-uri"], said["form-action"], said["img-src"]), ("'none'", "'self'", "'none'", "'none'", "'self' data:"))
        self.assertNotIn("unsafe", rules)

    def links(self):
        """Every outside address the page can open"""
        found = set()
        for text in (read("site", "content.js"), read("site", "app.js"), read("site", "core.js"), read("site", "page.html"), read("README.md"), " ".join(one.page for one in self.tool.SERVICES.values())):
            found.update(re.findall(r"https://[^\s\"'<>)`\\]+", text))
        return sorted({link.rstrip(".,") for link in found})

    def test_outside_links_are_known_ones(self):
        for link in self.links():
            self.assertTrue(any(link.startswith(one) for one in OUTSIDE), link)

    @unittest.skipUnless(os.environ.get("LINKS"), "LINKS=1 opens every outside link")
    def test_outside_links_open(self):
        for link in self.links():
            if "@@" in link:
                continue
            if link.startswith(HOME):  # these go up together with the page
                self.assertTrue(os.path.exists(os.path.join(NEAR, link[len(HOME):].split("#")[0])), link)
                continue
            done = subprocess.run(["curl", "-sSL", "-o", os.devnull, "-w", "%{http_code}", "--max-time", "40", link], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
            self.assertIn(done.stdout.decode(), ("200", "401", "403", "000"), link)

    # ---- what it says ------------------------------------------------------------------

    def test_ids_are_there_and_used_once(self):
        every = [item["id"] for group in self.data["LIBRARY"] for item in group["items"]]
        self.assertEqual(len(every), len(set(every)))
        self.assertEqual(len({one["id"] for one in self.data["MESSAGES"]}), len(self.data["MESSAGES"]))
        for one in self.data["TOOLS"]:
            for name in one["try"]:
                self.assertIn(name, self.items, one["name"])
            self.assertIn(one["color"], self.data["COLORS"])
        for job in self.data["JOBS"]:
            for name in job["items"]:
                self.assertIn(name, self.items, job["title"])
        self.assertEqual([one["name"] for one in self.data["TOOLS"]][1:], self.data["OTHERS"])
        code = read("site", "app.js")
        for name in set(re.findall(r'libraryItem\("([^"]+)"\)', code)):
            self.assertIn(name, self.items)
        for name in re.findall(r'icon\("([a-z0-9]+)"', code):
            self.assertIn('id="i-%s"' % name, read("site", "page.html"))
        for color in self.data["COLORS"]:
            self.assertIn('id="g-%s"' % color, read("site", "page.html"))

    def test_names_fit_on_a_tag(self):
        for item in self.items.values():
            self.assertLessEqual(len(item.get("tag") or item["name"]), 24, item["id"])
            self.assertTrue(item["about"].endswith((".", "?", "!")) or len(item["about"]) < 46, item["id"])

    def test_the_words_read_well(self):
        """Straight facts in plain signs: no long dashes, no doubled words, no spaces before a full stop"""
        texts = [(name, read("site", name)) for name in ("content.js", "app.js", "page.html")]
        for name, text in texts:
            self.assertNotIn("\u2014", text.replace('"\\u2014"', ""), name)
            self.assertNotIn("\u2013", text, name)
            for found in re.findall(r"\b([A-Za-z]{2,}) \1\b", re.sub(r"[^\w' .]", "|", text)):
                self.assertIn(found.lower(), ("that", "had"), (name, found))
            for said in re.findall(r'"([^"\n]*)"', text) if name == "content.js" else []:
                self.assertIsNone(re.search(r"[a-z] [.,;!?](?: |$)", said), said)
            self.assertIsNone(re.search(r"\b(?:delve|seamless|leverage|robust|effortless|unlock|elevate)\w*\b", text, re.I), name)

    def test_no_real_looking_key_in_any_file(self):
        for folder, _, names in os.walk(HERE):
            for name in names:
                with open(os.path.join(folder, name), "rb") as handle:
                    text = handle.read().decode("utf-8", "replace")
                for found in re.findall(r"sk-ant-[A-Za-z0-9_-]{30,}", text):
                    self.assertRegex(found, "FAKE|PRETEND|EXAMPLE|(.)\\1{7}|pretend|practice", name)

    def test_manifest_and_pictures(self):
        about = json.loads(read("manifest.webmanifest"))
        self.assertEqual((about["start_url"], about["scope"], about["display"]), ("./#desk", "./", "standalone"))
        for one in about["icons"]:
            with open(os.path.join(HERE, one["src"]), "rb") as handle:
                head = handle.read(24)
            self.assertEqual(head[:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual("%dx%d" % (int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")), one["sizes"])

    def test_readme_matches(self):
        text = read("README.md")
        self.assertIn(OWN, text)
        self.assertIn("curl -fsSL %stackle/install.sh | sh" % HOME, text)
        for name in re.findall(r"`((?:site|tests)/[\w./-]+|[\w-]+\.(?:py|sh|json|js|html))`", text):
            self.assertTrue(os.path.exists(os.path.join(HERE, name)), name)
        for where, name, about in self.data["PLACES"]:
            self.assertTrue(name and about)
            if not where.startswith("https:"):
                self.assertTrue(os.path.exists(os.path.join(HERE, where)), where)

    def test_the_tour_finds_its_lines(self):
        """The page leaves out a stop whose line it cannot find, so nobody would notice it is gone"""
        text = read("..", "oprun", "oprun.py")
        for first, title, about in self.data["TOUR"]:
            self.assertEqual(text.split("\n").count(first), 1, first)
        questions = re.search(r"\ndef problem_with\(.*?\n\n\n", text, re.S).group(0).count("\n    if ")
        self.assertEqual(questions, 12)   # "Twelve questions" in the tour
        self.assertIn("Twelve questions", [about.split(",")[0] for _, _, about in self.data["TOUR"]])

    def test_tools_and_jobs_name_commands_that_exist(self):
        ready = json.loads(re.search(r"^var READY = (\[.*\]);$", read("site", "app.js"), re.M).group(1))
        for name, ids in [(one["name"], one["try"]) for one in self.data["TOOLS"]] + [(one["title"], one["items"]) for one in self.data["JOBS"]] + [("READY", ready)]:
            self.assertGreaterEqual(len(ids), 3, name)
            for one in ids:
                self.assertIn(one, self.items, name)
        self.assertEqual([one["name"] for one in self.data["TOOLS"]], ["oprun"] + list(self.tool.OTHER_TOOLS))

    def test_every_answer_has_words(self):
        """Each word oprun can send back leads to an entry of Fix it, and that leads on to a page or a command that exists"""
        known = {one["id"]: one for one in self.data["MESSAGES"]}
        for word in ("works", "limited", "blocked", "refused", "billing", "busy", "offline", "unsure", "unknown", "nokey", "looksright"):
            self.assertIn(word, known)
        pages = set(re.findall(r'\{ id: "([a-z0-9]+)", name: "', read("site", "app.js")))
        self.assertGreater(len(pages), 12)
        for one in known.values():
            act = one.get("act") or {}
            self.assertLessEqual(set(act), {"go", "href", "tag", "label"}, one["id"])
            if "go" in act:
                page, _, rest = act["go"].partition("/")
                self.assertIn(page, pages, one["id"])
                if page == "commands" and rest:
                    self.assertIn(rest, self.items, one["id"])
            if "tag" in act:
                self.assertIn(act["tag"], ("test", "install"), one["id"])

    # ---- Fix it knows every line ---------------------------------------------------------

    def unknown(self, lines):
        """The lines Fix it has no answer for"""
        entries = [(one["id"], re.compile(one["re"]["source"], re.I if "i" in one["re"]["flags"] else 0)) for one in self.data["MESSAGES"]]
        return sorted({line for line in lines if line.strip() and not any(rule.search(line) for _, rule in entries)})

    def test_fix_it_knows_what_oprun_says(self):
        """Two ways: lines from thousands of made-up runs, and every line that stands in the program"""
        lines, chance = set(), random.Random(11)
        maker = test_practice.SameWords("test_random_situations")
        test_practice.SameWords.setUpClass()
        try:
            here = os.getcwd()
            for turn in range(3000):
                os.chdir(maker.docs if turn % 3 else os.path.join(maker.home, "elsewhere"))
                seen, _ = maker.real(test_practice.situation(chance))
                said = [step[1] for step in seen if step[0] in ("say", "ask")]
                if any("lend a key from 1Password" in line for line in said):
                    continue  # the help text
                lines.update(said)
        finally:
            os.chdir(here)
            test_practice.SameWords.tearDownClass()
        self.assertGreater(len(lines), 150)
        self.assertEqual(self.unknown(lines), [])
        source = read("..", "oprun", "oprun.py")
        written = printed(source)
        written.update("Stopped: " + text for text in given_back(source, "explain"))
        written.update("Stopped: %s." % text for text in given_back(source, "attach"))
        for text in ("is larger than 7 MB", "the account is out of credit", "that is too much to send at once.", "error 7."):
            self.assertTrue(any(text in line for line in written), text)
        self.assertGreater(len(written), 65)
        self.assertEqual(set(self.unknown(written)), FRAMES)   # every other line has its answer
        self.assertEqual(self.unknown(["  claude-opus-5-6   Claude Opus 5.6", "  OK       Python is new enough", "  PROBLEM  this phone can check websites are genuine", "Go back to " + self.tool.DESK, "Go back to " + self.tool.SITE, "Hid 1 key in that file before sending it.",
                                       "Hid 2 keys in that file before sending it."]), [])

    def test_fix_it_knows_what_the_installers_say(self):
        lines = set()
        for name in ("oprun/install.sh", "claudekey/install.sh", "tackle/install.sh"):
            lines.update(re.findall(r'^\s*echo "([^"]*)"', read("..", *name.split("/")), re.M))
        for line in printed(read("..", "oprun", "finish.py")):
            if line == "oprun x is x at x":
                lines.update(("oprun 3.1 is installed at ~/Documents/oprun.py", "oprun 3.1 is updated at ~/Documents/oprun.py"))
            elif not line.startswith("  python3 "):
                lines.add(line)
        keeper = read("..", "claudekey", "claudekey.py")
        lines.update(line.replace("claudekey x", "claudekey 1.5") for line in printed(re.search(r"\ndef cmd_finish_install\(.*?\n\n\n", keeper, re.S).group(0).strip() + "\n"))
        lines.remove("INSTALL ALL: claudekey 1.5, OCR Plus x")
        lines.update("INSTALL ALL: claudekey %s, OCR Plus %s" % (one, two) for one in ("ok", "PROBLEM") for two in ("ok", "PROBLEM"))
        with tempfile.TemporaryDirectory() as box:  # the same for real, with its practice run
            path = os.path.join(os.path.realpath(box), "claudekey.new")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(keeper)
            done = subprocess.run([sys.executable, "-B", path, "finish-install", hashlib.sha256(keeper.encode()).hexdigest()], cwd=box, env=dict(os.environ, HOME=os.path.dirname(path)), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, check=False)
            self.assertIn(b"passed", done.stdout)
            lines.update(done.stdout.decode().split("\n"))
        self.assertGreater(len(lines), 60)
        self.assertEqual(self.unknown(lines), [])

    @unittest.skipUnless(os.environ.get("DESK_ALL"), "DESK_ALL is not set")
    def test_fix_it_knows_what_the_other_installer_says(self):
        """all.py itself, with stand-ins for the five sets it gets: all well, one that stops, one with a problem"""
        spec = importlib.util.spec_from_file_location("the_other_installer", os.environ["DESK_ALL"])
        other = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(other)
        real, lines = other.SETS, set()

        def stops():
            raise OSError("The download did not arrive. Check the internet connection.")

        ends = ((True, "1.2.0", ""), (True, "", ""), (False, "2.2", "Testing\n  PROBLEM  ictrl-ocr 2.2\n     | It could not read the test picture\n"), None)
        self.assertEqual(len(real), 5)
        for turn in ((0, 0, 0, 0, 0), (1, 0, 2, 1, 0), (3, 0, 2, 3, 1), (3, 3, 3, 2, 3)):
            other.SETS = tuple((name, what, how, (lambda end=ends[pick]: end) if ends[pick] else stops) for (name, what, how, _), pick in zip(real, turn))
            with tempfile.TemporaryDirectory() as box, contextlib.redirect_stdout(io.StringIO()) as said, mock.patch.object(sys, "argv", ["all.py", "--to", box]):
                other.main()
            lines.update(said.getvalue().split("\n"))
        with contextlib.redirect_stdout(io.StringIO()) as said, mock.patch.object(sys, "argv", ["all.py", "--to", "/nowhere"]):
            other.main()
        lines.update(said.getvalue().split("\n"))
        self.assertGreater(len(lines), 15)
        self.assertEqual(self.unknown(lines), [])

    def test_fix_it_answers_every_example(self):
        for name, text in self.data["SAMPLES"]:
            self.assertIsNotNone(self.page.call("answerTo", text), name)


# Parts of print calls whose blanks hold the whole message. What goes in there is looked at on its own.
FRAMES = {"oprun x", "  x   x", "  x  x", "  x x", "Go back to x", "Hid 7 keyx in that file before sending it.", "No key yet: x.", "Not used: x.", "Stopped: x", "Stopped: x.", "Stopped: The file x:\n\nx."}


def spelled(node):
    """The text this piece of a program stands for, with its blanks filled in, or None"""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod):
        text = spelled(node.left)
        return None if text is None else re.sub(r"%[-\d.]*([sdr])", lambda found: "7" if found.group(1) == "d" else "x", text)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = spelled(node.left), spelled(node.right)
        return None if left is None and right is None else (left or "x") + (right or "x")
    if isinstance(node, ast.JoinedStr):
        return "".join(part.value if isinstance(part, ast.Constant) else "x" for part in node.values)
    return None


def printed(source):
    """The lines a program can print"""
    out = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("print", "say", "note"):
            for value in node.args:
                for piece in ([value.body, value.orelse] if isinstance(value, ast.IfExp) else [value]):
                    out.update((spelled(piece) or "").split("\n"))
    return out - {""}


def given_back(source, name):
    """The sentences one function can hand back to the one that prints them"""
    function = next(node for node in ast.walk(ast.parse(source)) if isinstance(node, ast.FunctionDef) and node.name == name)
    out = set()
    for node in ast.walk(function):
        if isinstance(node, ast.Return):
            for piece in ast.walk(node):
                text = spelled(piece)
                if text and " " in text and not re.search("%[sd]", text):
                    out.add(text)
    return out


if __name__ == "__main__":
    with contextlib.suppress(AttributeError):
        sys.stdout.reconfigure(line_buffering=True)
    unittest.main()
