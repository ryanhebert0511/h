#!/usr/bin/env python3
"""Checks that the page and the program say the same.

    python3 tests/test_practice.py        (needs Node; PRACTICE_RUNS=20000 for a longer run)

Practice, Fix it and the tags are written in JavaScript, oprun in Python. Here both get
the same made-up situations, thousands of them, and every line, question and step has to
be the same. The commands the page writes are cut into words the way a-Shell does it.
"""
import builtins
import contextlib
import importlib.util
import io
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.environ.get("SITE", os.path.join(HERE, "..", "site"))
OPRUN = os.path.join(HERE, "..", "..", "oprun", "oprun.py")
NODE = shutil.which("node")
RUNS = int(os.environ.get("PRACTICE_RUNS", "4000"))
KEY = "sk-ant-api03-" + "Ab3_-" * 18 + "FAKE"
RESEND = "re_FAKEfakeFAKE1234"

# Runs core.js and content.js without a page. One line of JSON in, one out.
HARNESS = r"""
const fs = require("fs"), lines = require("readline").createInterface({ input: process.stdin });
const site = process.argv[1], facts = JSON.parse(process.argv[2]), names = "program,problemWith,judge,whose,aboutKey,strip,commandFor,installLines,shellLink,quoteWord,splitWords,parseSaid,sayAgain,wayBack,compareVersions,"
  + "cleanTags,cleanTag,packTags,unpackTags,cleanState,learn,learnScripts,diagnose,plainPaste,coverKeys,looksLikeKey,libraryItem,libraryLine,tagLines,withBack,comesBack,"
  + "calendarFile,daysLeft,matcher,versionsFrom,newToken,cleanCare,scriptPath,MESSAGES,LIBRARY,SCENES,SAMPLES,TOOLS,JOBS,FAQ,PLACES,NEWS,TOUR,OTHERS,COLORS,MODES,PRACTICE_KEY,CLEARED,DESK,LENDER";
const page = { exports: {} };
new Function("module", "btoa", "atob", "FACTS", fs.readFileSync(site + "/core.js", "utf8") + "\n" + fs.readFileSync(site + "/content.js", "utf8") + "\nmodule.exports = {" + names + "};")(page, btoa, atob, facts);
const all = page.exports;
all.answerTo = (text) => { const found = all.diagnose(text, all.MESSAGES); return found.main && { id: found.main.message.id, all: found.hits.map((hit) => hit.message.id) }; };
function play(one) {
  const seen = [], typed = one.typed.slice(), clips = one.clips.slice();
  const phone = { help: one.help, version: one.version, savedKey: one.savedKey, others: one.others, script: (name) => one.scripts[name] };
  const run = all.program(one.argv, phone);
  let next = run.next(), last = "";
  while (!next.done) {
    const now = next.value;
    let answer;
    if ("say" in now) now.say.split("\n").forEach((line) => seen.push(["say", line]));
    else if ("ask" in now) { answer = typed.length ? typed.shift() : null; seen.push(["ask", now.ask]); }
    else if (now.wipe) seen.push(["wipe"]);
    else if ("copy" in now) { last = now.copy; seen.push(["copy", now.copy]); }
    else if (now.claude) { answer = [one.status, one.status === null ? null : one.body]; seen.push(["claude"]); }
    else if (now.open) seen.push(["open", now.open]);
    else if (now.skip) { seen.push(["skip"]); return { seen, code: 0 }; }
    else if (now.run) { seen.push(["run", now.run.path, now.words, now.key]); return { seen, code: 0 }; }
    else if (now.paste) { answer = now.again ? (one.after === "same" ? last + "\n" : one.after) : clips.length ? clips.shift() : null; seen.push(["paste"]); }
    next = run.next(answer);
  }
  return { seen, code: next.value };
}
lines.on("line", (line) => {
  const asked = JSON.parse(line);
  let answer;
  try { answer = asked.play ? play(asked.play) : { value: all[asked.name](...asked.with) }; } catch (error) { answer = { error: String(error.stack) }; }
  process.stdout.write(JSON.stringify(answer === undefined ? null : answer) + "\n");
});
const plain = (key, value) => value instanceof RegExp ? { source: value.source, flags: value.flags } : typeof value === "function" ? undefined : value;
process.stdout.write(JSON.stringify(all, plain) + "\n");
"""


def load(path=OPRUN):
    spec = importlib.util.spec_from_file_location("for_practice_" + os.path.basename(path)[:-3], path)
    module = importlib.util.module_from_spec(spec)
    before, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    spec.loader.exec_module(module)
    sys.dont_write_bytecode = before
    return module


def facts():
    """What the page is built with, straight from the tools"""
    with open(os.path.join(SITE, "facts.json"), encoding="utf-8") as stream:
        known = json.load(stream)
    known.update(load(os.path.join(HERE, "..", "build_page.py")).knowledge())
    return known


class Page:
    """core.js and content.js in Node"""

    def __init__(self):
        self.node = subprocess.Popen([NODE, "-e", HARNESS, SITE, json.dumps(facts())], stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8")
        self.data = json.loads(self.node.stdout.readline())

    def ask(self, message):
        self.node.stdin.write(json.dumps(message) + "\n")
        self.node.stdin.flush()
        answer = json.loads(self.node.stdout.readline())
        if isinstance(answer, dict) and "error" in answer and len(answer) == 1:
            raise AssertionError("the page's code stopped: " + answer["error"])
        return answer

    def call(self, name, *given):
        return self.ask({"name": name, "with": given}).get("value")

    def close(self):
        self.node.stdin.close()
        self.node.stdout.close()
        self.node.wait()


# Every kind of blank Python knows, and characters that only look like one
BLANKS = ["\t", "\n", "\x0b", "\x0c", "\r", "\x1c", "\x1d", "\x1e", "\x1f", " ", "\x85", "\xa0", "\u1680", "\u2000", "\u2005", "\u200a", "\u2028", "\u2029", "\u202f", "\u205f", "\u3000"]
NOT_BLANK = ["\u200b", "\ufeff", "\u180e", "\u2060", "\x00", "\x1b", "\x7f"]
CLEARED = "(key cleared by oprun)"
# One made-up key in the shape of each company's, and some that only come close
OF_OTHERS = ["sk-proj-" + "a1B2" * 12, "sk-" + "a1B2" * 12, "sk-svcacct-" + "x" * 40, "AIza" + "Sy_-" * 9, "AQ." + "x" * 30, "ghp_" + "a" * 36, "github_pat_" + "A1" * 30, "hf_" + "a" * 34, "ntn_" + "a" * 46, "secret_" + "b" * 43, "fc-" + "0a" * 16,
             "sk_" + "0a" * 24, "gsk_" + "a" * 52, "sk-or-v1-" + "0" * 64, "M" * 32, "0a" * 20, "cfut_" + "a" * 40, "cfat_" + "a" * 40, "r8_" + "a" * 37, "xai-" + "a" * 80, "sk-proj-short", "hf_short", "fc-" + "z" * 32, "sk_live_" + "a" * 24, "re_" + "a" * 30]
VALUES = [KEY, KEY, KEY, RESEND, RESEND, "", "(null)", " (null) ", CLEARED, CLEARED + " r-3%2E1-tools", "python3 oprun.py --test ANTHROPIC_API_KEY", "https://platform.claude.com", "HTTP://x", "a-b+c.d://x",
          "1a://x", KEY.replace("api03", "admin01"), KEY + KEY, "sk-ant-", "sk-ant-short", "sk-ant-" + "x" * 32, "sk-ant-" + "x" * 33, "re_1234567", "re_123456", "short", "eightchr", "sevench",
          KEY[:50] + "\u00e9" + KEY[50:], KEY[:20] + "\U0001f511" + KEY[20:], "caf\u00e9", KEY.upper(), "key\u200b" + KEY, "\u201c" + KEY + "\u201d", "SK-ANT-" + "x" * 40, "/" * 9, "~!@#$%^&*()"] + OF_OTHERS
TYPED = ["", "", "", "q", "Q", " quit ", "EXIT", "x", "1234567", "12345678", KEY, KEY + " ", RESEND, "sk-ant-half-of-it", "yes", "\U0001f511" * 7, "\U0001f511" * 8, "Q\u0130", "ghp_" + "a" * 36]
NAMES = ["ANTHROPIC_API_KEY"] * 6 + ["RESEND_API_KEY"] * 3 + ["GITHUB_TOKEN"] * 3 + ["OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "CLAUDE_API_KEY", "MISTRAL_API_KEY", "CLOUDFLARE_API_TOKEN", "ELEVENLABS_API_KEY", "HF_TOKEN", "GH_TOKEN"] + [
    "_x", "anthropic_api_key", "Resend_Api_Key", "my_token", "1BAD", "", "MY-KEY", "A B", KEY, "re_" + "a" * 17, "re_" + "a" * 18, "re_x", "re_" + "\U0001f511" * 9, "re_" + "\U0001f511" * 18, "K\u00c9Y", "\u212aEY", "ghp_" + "a" * 36, "constructor", "__proto__"]
OPTIONS = ["--test"] * 5 + ["--check"] * 3 + ["--paste"] * 3 + ["--tools"] * 2 + ["--back", "--back", "--clip", "--clip", "--version", "--ask", "--file", "--models", "--find", "--save", "--selftest", "--setup",
                                                                                   "\u2014test", "\u2014check", "\u2014", "--", "-", "--test=1", "--Test", "-t", "--help", "--model", "--desk"]
TOKENS = ["abcd", "abcd1234", "a" * 16, "a" * 17, "abc", "ABCD", "ab-cd", ""]
STATES = ["none", "1.4.1", "2.2-problem", "0", "4.1.1", "10.20.30.40"]
BODIES = [{}, {"data": []}, {"data": [], "has_more": False}, {"success": False}, {"success": True, "result": {"status": "active"}}, {"success": True, "result": {"status": "disabled"}}, {"result": {"status": "expired"}}, {"result": []}, {"result": None},
          {"api_key_blocked": True}, {"api_key_disabled": True, "team_blocked": False}, {"team_blocked": True}, {"api_key_blocked": "true"}, [], None, "<html>", 5, True, {"error": {"type": "authentication_error", "message": "invalid x-api-key"}},
          {"error": {"message": "API key not valid. Please pass a valid API key."}}, {"name": "restricted_api_key", "message": "This API key is restricted to only send emails"}, {"detail": {"status": "missing_permissions"}}, {"error": "Insufficient permissions"},
          {"error": {"message": "Your credit balance is too low"}}, {"message": "Resource not accessible by personal access token, missing scopes"}, {"message": "Invalid request headers"}, {"message": "Invalid Authorization header"}, {"error": "scope"}, {"caf\u00e9": "\u2028"}]
STATUSES = [200, 200, 200, 400, 401, 402, 403, 403, 404, 429, 500, 529, None]
OTHER_MODES = ("--ask", "--file", "--models", "--find", "--save", "--selftest", "--setup")


def situation(chance):
    """One made-up run: what was typed on the command line, what is on the clipboard, and so on"""
    argv = [chance.choice(OPTIONS) for _ in range(chance.choice([0, 0, 1, 1, 1, 2, 2, 3]))]
    for at in range(len(argv) - 1, -1, -1):
        if argv[at] == "--model" and chance.random() < 0.9:
            argv.insert(at + 1, chance.choice(["claude-opus-5-6", "--test", ""]))
        elif argv[at] == "--desk" and chance.random() < 0.95:
            argv.insert(at + 1, chance.choice(TOKENS[:3] if chance.random() < 0.8 else TOKENS))
    if chance.random() < 0.35:
        at = chance.randrange(len(argv) + 1)
        argv[at:at] = chance.choice([["--desk", "x2345678b"], ["--clip", "--desk", "x2345678b"]])
    if not set(argv) & {"--tools", "--version"} or chance.random() < 0.2:
        argv += [chance.choice(NAMES)][:chance.choice([0, 1, 1, 1, 1, 1, 1, 1])]
    if len(argv) and (not any(one.startswith(("--test", "--check", "\u2014")) for one in argv) or chance.random() < 0.1):
        argv += [chance.choice(["good.py", "good.py", "good.py", "missing.py", "broken.py", "claudekey.py", "ClaudeKey.py", "link.py", "folder", "sub/good.py", "two words.py", "web.py"])][:chance.choice([0, 1, 1, 1, 1])]
        argv += [chance.choice(["read", "TEST", "ocr", "setup", "--month", "a b", "", KEY, "x" + KEY, "check"]) for _ in range(chance.choice([0, 0, 1, 1, 2]))]
    clips = []
    for _ in range(8):
        value = chance.choice(VALUES)
        if chance.random() < 0.3:
            value = "".join(chance.choice(BLANKS + NOT_BLANK[:2]) for _ in range(chance.randrange(1, 3))) * chance.randrange(2) + value + chance.choice(["\n", " ", "", chance.choice(BLANKS)])
        if chance.random() < 0.1:
            at = chance.randrange(len(value) + 1)
            value = value[:at] + chance.choice(BLANKS + NOT_BLANK) + value[at:]
        clips.append(None if chance.random() < 0.06 else value)
    return {"argv": argv, "clips": clips, "after": chance.choice(["same", "same", "same", "same", "", "(null)", KEY, CLEARED + "\n", None, "\n"]),
            "typed": [None if chance.random() < 0.05 else chance.choice(TYPED) for _ in range(chance.choice([8, 8, 8, 2]))],
            "status": chance.choice(STATUSES), "body": chance.choice(BODIES), "savedKey": chance.random() < 0.3,
            "others": [chance.choice(STATES) for _ in range(6)]}


class Skipped(Exception):
    """The rest of this one is not part of Practice"""


@unittest.skipUnless(NODE, "Node is not installed")
class SameWords(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load()
        cls.page = Page()
        cls.tmp = tempfile.TemporaryDirectory()
        cls.home = os.path.realpath(cls.tmp.name)
        docs = os.path.join(cls.home, "Documents")
        for name in ("sub", "folder", ".claudekey"):
            os.makedirs(os.path.join(docs, name))
        os.makedirs(os.path.join(cls.home, "elsewhere"))
        for name, text in (("good.py", "print(1)\n"), ("sub/good.py", "print(2)\n"), ("two words.py", "print(3)\n"), ("broken.py", "x = 1\ny = = 2\n"), ("web.py", "<!DOCTYPE html>\n"), ("claudekey.py", "print(4)\n")):
            with open(os.path.join(docs, name), "w") as stream:
                stream.write(text)
        os.symlink("claudekey.py", os.path.join(docs, "link.py"))
        cls.docs = docs

    @classmethod
    def tearDownClass(cls):
        cls.page.close()
        cls.tmp.cleanup()

    def keep_key(self, wanted):
        path = os.path.join(self.docs, ".claudekey", "key")
        if wanted and not os.path.exists(path):
            with open(path, "w"):
                pass
        elif not wanted and os.path.exists(path):
            os.remove(path)

    def real(self, one):
        """oprun.py itself, with a stand-in for the phone around it. Gives what was said and done, in order."""
        seen, typed, tool = [], list(one["typed"]), self.tool
        state = {"clips": list(one["clips"]), "copied": None, "name": ""}

        class Screen:
            rest = ""

            def write(self, text):
                self.rest += text
                while "\n" in self.rest:
                    line, self.rest = self.rest.split("\n", 1)
                    seen.append(["say", line])

            def flush(self):
                pass

        def run_tool(*command):
            if command == ("clear",):
                seen.append(["wipe"])
                return ""
            if command[0] == "pbcopy":
                state["copied"] = command[1]
                seen.append(["copy", command[1]])
                return ""
            if command[0] == "openurl":
                seen.append(["open", command[1]])
                return ""
            self.assertEqual(command, ("pbpaste",))
            seen.append(["paste"])
            if state["copied"] is not None:
                value = state["copied"] + "\n" if one["after"] == "same" else one["after"]
                state["copied"] = None
            else:
                value = state["clips"].pop(0) if state["clips"] else None
            return None if value is None else value.strip()

        def answer(prompt=""):
            seen.append(["ask", prompt])
            value = typed.pop(0) if typed else None
            if value is None:
                seen.append(["eof"])
                raise EOFError
            return value

        def fetch(service, value):
            seen.append(["claude"])
            return one["status"], None if one["status"] is None else one["body"]

        def run_script(script, words):
            seen.append(["run", script, words, os.environ[state["name"]]])

        really_lend, really_get = tool.lend, tool.get_key

        def lend(name, value):
            state["name"] = name
            return really_lend(name, value)

        def skip(*_):
            raise Skipped

        states = dict(zip(tool.OTHER_TOOLS, one["others"]))
        words, mode = list(one["argv"]), ""
        while words and words[0].startswith("-") and not mode:
            word = words.pop(0)
            mode = word if word in tool.MODES else ""
            if words and (word == "--model" or word == "--desk" and re.fullmatch("[a-z0-9]{4,16}", words[0])):
                words.pop(0)
        self.keep_key(one["savedKey"])
        with mock.patch.dict(os.environ, {"HOME": self.home}), mock.patch.object(builtins, "input", answer), mock.patch.object(tool.time, "sleep", lambda wait: None), \
                mock.patch.multiple(tool, run_tool=run_tool, fetch=fetch, run_script=run_script, lend=lend, tool_state=lambda name: states[name], selftest=skip, set_up=skip, list_scripts=skip, save_script=skip,
                                    attach=skip, get_key=skip if mode in OTHER_MODES else really_get), \
                mock.patch.object(tool.atexit, "register", lambda act: None), contextlib.redirect_stdout(Screen()):
            before = dict(os.environ)
            try:
                code = tool.main(list(one["argv"]))
            except Skipped:
                seen.append(["skip"])
                code = 0
            finally:
                os.environ.clear()
                os.environ.update(before)
        kept = []
        for step in seen:  # Python ends the line of a question nobody answered; the page has no such line
            if kept and kept[-1] == ["eof"]:
                kept.pop()
                self.assertEqual(step, ["say", ""])
                continue
            kept.append(step)
        return kept, code

    def scripts(self, argv):
        """What each word would lead to if it were the script"""
        found = {}
        with mock.patch.dict(os.environ, {"HOME": self.home}):
            for word in argv:
                path = self.tool.find_file(word)
                found[word] = {"path": path, "name": os.path.basename(path), "missing": not os.path.isfile(path)}
        return found

    def compare(self, one):
        real, code = self.real(one)
        played = self.page.ask({"play": dict(one, help=self.tool.__doc__, version=self.tool.VERSION, scripts=self.scripts(one["argv"]), others=[[name, state] for name, state in zip(self.tool.OTHER_TOOLS, one["others"])])})
        self.assertEqual(played["seen"], real, one)
        self.assertEqual(played["code"], code, one)
        return real

    def test_random_situations(self):
        chance, kinds = random.Random(5), set()
        here = os.getcwd()
        self.addCleanup(os.chdir, here)
        for turn in range(RUNS):
            os.chdir(self.docs if turn % 3 else os.path.join(self.home, "elsewhere"))
            for step in self.compare(situation(chance)):
                kinds.add(re.sub(r"\d+|/\S+", "#", step[1])[:46] if step[0] in ("say", "ask") else step[0])
        if RUNS < 2000:
            return  # too few for every ending to turn up
        for wanted in ("wipe", "claude", "open", "run", "paste", "copy", "skip", "The key works: Claude accepted it.", "Leave that line empty: copy the key, then press", "Stopped: claudekey.py has a key saved on this ", "The result is on the clipboard.", "  OCR Plus   "):
            self.assertTrue(any(kind.startswith(wanted[:46]) for kind in kinds), wanted)
        self.assertGreater(len(kinds), 70)

    def test_every_value_has_the_same_fault(self):
        names = ["", "GITHUB_KEY_OF_MINE", "constructor"] + list(self.tool.SERVICES) + list(self.tool.SAME)
        for name in names:
            values = VALUES + [None] + (BLANKS + NOT_BLANK + [KEY[:9] + one + KEY[9:] for one in BLANKS + NOT_BLANK] if name in ("", "ANTHROPIC_API_KEY") else [])
            for value in values:
                self.assertEqual(self.page.call("problemWith", name, value), self.tool.problem_with(name, value), (name, value))
        for value in VALUES:
            self.assertEqual(self.page.call("whose", value), self.tool.whose(value) or "", value)
            self.assertEqual(self.page.call("looksLikeKey", value), bool("sk-ant-" in value or self.tool.KEYISH.search(value)), value)
        for blank in BLANKS + NOT_BLANK:
            self.assertEqual(self.page.call("strip", blank + "a" + blank + "b" + blank), (blank + "a" + blank + "b" + blank).strip(), repr(blank))

    def test_every_answer_gets_the_same_word(self):
        words = set()
        for status in sorted({one for one in STATUSES if one is not None}):
            for body in BODIES:
                word = self.tool.judge(status, body)
                words.add(word)
                self.assertEqual(self.page.call("judge", status, body), word, (status, body))
        self.assertEqual(words, {"works", "limited", "blocked", "refused", "billing", "busy", "unsure"})

    def test_it_knows_the_same_companies(self):
        for name in list(self.tool.SERVICES) + list(self.tool.SAME):
            one = self.tool.about(name)
            self.assertEqual({key: value for key, value in self.page.call("aboutKey", name).items() if key in ("company", "starts", "shortest", "page")}, {"company": one.company, "starts": list(one.starts), "shortest": one.shortest, "page": one.page})
        self.assertEqual(self.page.data["MODES"], list(self.tool.MODES))
        self.assertEqual(self.page.data["OTHERS"], list(self.tool.OTHER_TOOLS))
        self.assertEqual((self.page.data["CLEARED"], self.page.data["DESK"], self.page.data["LENDER"]), (self.tool.CLEARED, self.tool.DESK, self.tool.SITE))

    def test_the_scenes_go_as_their_names_say(self):
        """Practice's own situations, played on the real program"""
        os.chdir(self.docs)
        self.addCleanup(os.chdir, HERE)
        with open(os.path.join(self.docs, "hello.py"), "w") as stream:
            stream.write("print(5)\n")
        ends = {"fine": "The key works", "command": "The key works", "deny": "The key works", "half": "The key works", "company": "The key works", "admin": "The key works", "refused": "The key does not work", "offline": "Not tested",
                "hand": "The key works", "missing": "Stopped: there is no file", "leak": "a-Shell saves the commands", "script": "run", "other": "run", "tools": "  Deal Desk"}
        self.assertEqual({one["id"] for one in self.page.data["SCENES"]}, set(ends))
        for scene in self.page.data["SCENES"]:
            clips = list(scene["clip"])
            if scene.get("ask") == "deny":
                clips = ["(null)"] + clips
            by_hand = "--paste" in scene["run"]
            real = self.compare({"argv": scene["run"].split()[2:], "clips": clips, "after": "same", "typed": [clips[0]] if by_hand else ["", "", ""],
                                 "status": scene["claude"][0], "body": scene["claude"][1], "savedKey": False, "others": ["none"] * 6})
            words = [step[1] if step[0] == "say" else step[0] for step in real]
            self.assertTrue(any(word.startswith(ends[scene["id"]]) for word in words[-3:]), (scene["id"], words))
            self.assertEqual("No key yet" in " ".join(words), len(clips) > 1, scene["id"])


# ---- a-Shell's own way of reading a line, after ios_system.m ------------------------------

def unescaped(text, start, wanted):
    """nextUnescapedCharacter()"""
    at = text.find(wanted, start)
    if text[start:start + 1] == "\\" and text[start + 1:start + 2] == wanted:
        at = text.find(wanted, start + 2)
    while at >= 0:
        if at > start + 1 and text[at - 1] == "\\":
            slashes, back = 0, at - 1
            while back > start and text[back] == "\\":
                slashes, back = slashes + 1, back - 1
            if slashes % 2 == 0:
                return at
        else:
            return at
        at = text.find(wanted, at + 1)
    return -1


def outside_quotes(text, signs):
    """strstrquoted(): is one of these signs there, outside quotes?"""
    quote = ""
    for letter in text:
        if quote:
            quote = "" if letter == quote else quote
        elif letter in "\"'":
            quote = letter
        elif letter in signs:
            return True
    return False


def ashell_words(line, home="/HOME"):
    """The words a command gets when a-Shell runs this line. Only for lines without backslashes."""
    assert "\\" not in line and not outside_quotes(line, "<>|&"), line
    words, at = [], 0
    while at < len(line):
        if line[at] in "\"'":
            end = unescaped(line, at + 1, line[at])
            if end < 0:
                stop = -1
            elif end + 1 >= len(line) or line[end + 1] == " ":
                stop = end + 1
            else:
                stop = unescaped(line, end + 1, " ")
        else:
            stop = unescaped(line, at + 1, " ")
        word = line[at:] if stop < 0 else line[at:stop]
        literal = word[0] in "\"'"
        if literal and word[-1] == word[0] and len(word) > 1:
            word = word[1:-1]
        elif not literal and words:
            assert "$" not in word and not outside_quotes(word, "*?["), "a-Shell would change " + word
            if word == "~" or word.startswith(("~/", "~:")):
                word = home + word[1:]
            else:
                assert not word.startswith("~"), word
        words.append(word)
        if stop < 0 or stop >= len(line):
            break
        at = stop + 1
        while line[at:at + 1] == " ":
            at += 1
    return words


def understood(tool, words):
    """What oprun makes of these words, with everything it would then do taken out. None when it shows its help."""
    seen = {}

    class Result(tool.Result):
        def __init__(self, back, clip, desk=""):
            super().__init__(back, clip, desk)
            seen.update(back=back, clip=clip, desk=desk)

        def tell(self, *parts):
            seen["told"] = list(parts)

    def note(answer, **what):
        seen.update(what)
        return answer

    with mock.patch.multiple(
            tool, Result=Result, find_file=lambda name: name, get_key=lambda name, by_hand: note((name or "NO_NAME", "value"), name=name, by_hand=by_hand),
            test_key=lambda name, value, result: note(0, did="test"), lend=lambda name, value: note(None, lent=name), run_script=lambda script, rest: note(None, did="run", script=script, rest=rest),
            talk=lambda value, first, piece, model: note(0, did="ask", first=first), list_models=lambda value: note(0, did="models"), attach=lambda path: note(("piece", None), file=path), selftest=lambda: note((1, 1), did="selftest"),
            list_scripts=lambda result: note(0, did="find"), save_script=lambda name, result: note(0, did="save", save=name), list_tools=lambda result: note(0, did="tools")), \
            mock.patch.object(os.path, "isfile", lambda path: not path.endswith("key")), contextlib.redirect_stdout(io.StringIO()) as said:
        code = tool.main(list(words))
    if "Usage" in said.getvalue() or tool.__doc__.strip().splitlines()[0] in said.getvalue():
        return None
    seen.update(code=code, said=said.getvalue())
    return seen


@unittest.skipUnless(NODE, "Node is not installed")
class Commands(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load()
        cls.page = Page()

    @classmethod
    def tearDownClass(cls):
        cls.page.close()

    def opened(self, lines):
        """What a-Shell runs when a link with these lines is opened: it decodes the link and splits it"""
        link = self.page.call("shellLink", lines)
        self.assertTrue(link.startswith("ashell:"))
        self.assertNotRegex(link[7:], r"[^A-Za-z0-9%_.!~*'()-]")
        self.assertNotRegex(link[7:], r"%(?![0-9A-F]{2})")
        return urllib.parse.unquote(link[7:], errors="strict").split("\n")

    def ways(self):
        """How a command can be asked to come back: not at all, to Safari, or to the Home Screen copy"""
        return (("", {"desk": "", "clip": False}), ("--desk abcd1234", {"desk": "abcd1234", "clip": False}), ("--clip --desk abcd1234", {"desk": "abcd1234", "clip": True}))

    def test_the_ways_back(self):
        for (made, _), given in zip(self.ways(), (("", True), ("abcd1234", False), ("abcd1234", True))):
            self.assertEqual(self.page.call("wayBack", *given), made)
        self.assertEqual(self.page.call("wayBack", "", False), "")

    def test_tags_say_what_was_meant(self):
        """Random tags: a-Shell cuts the line, oprun reads the words, and both match the form"""
        chance, good, bad = random.Random(7), 0, 0
        letters = "abcXYZ019._-/ @%+=:,~é日🔑#*?[]{}()<>|&;$`!\"'\\\t"
        for _ in range(RUNS):
            mode = chance.choice(["run", "run", "run", "test", "check"])
            name = "".join(chance.choice(letters) for _ in range(chance.randrange(1, 14)))
            given = ["".join(chance.choice(letters.replace("\t", "")) for _ in range(chance.randrange(1, 9))) for _ in range(chance.randrange(0, 4))]
            given = [one.replace('"', "") if "'" in one else one for one in given]  # no way to type a word that has both kinds of quote
            given = [one or "x" for one in given]
            typed = " ".join('"%s"' % one if '"' not in one else "'%s'" % one for one in given)
            tag = {"mode": mode, "key": chance.choice(["ANTHROPIC_API_KEY", "GITHUB_TOKEN", "GH_TOKEN", "MY_TOKEN", "1x", "anthropic_api_key", ""]), "script": chance.choice(["my.py", "a b.py", "~/x y/z.py", "/tmp/q.py", name]), "words": typed, "paste": chance.random() < 0.3}
            back, asked_back = chance.choice(self.ways())
            made = self.page.call("commandFor", tag, back)
            if "error" in made:
                bad += 1
                self.assertIn(made["field"], ("key", "script", "words"))
                continue
            good += 1
            self.assertEqual(self.opened(made["lines"]), ["cd", made["line"]])
            words = ashell_words(made["line"])
            self.assertEqual(words[:2], ["python3", "/HOME/Documents/oprun.py"])
            asked = understood(self.tool, words[2:])
            self.assertIsNotNone(asked, made["line"])
            self.assertNotIn("Stopped", asked["said"], made["line"])
            self.assertEqual((asked["by_hand"], asked["name"]), (tag["paste"], tag["key"]), made["line"])
            self.assertFalse(asked["back"])
            self.assertEqual({name: asked[name] for name in asked_back}, asked_back if mode != "run" else {"desk": "", "clip": False}, made["line"])
            if mode == "run":
                meant = tag["script"].strip()
                for curly, plain in (("\u201c", '"'), ("\u201d", '"'), ("\u2019", "'")):
                    meant = meant.replace(curly, plain)
                meant = "/HOME" + meant[1:] if meant.startswith("~/") else meant if meant[0] in "~/" else "/HOME/Documents/" + re.sub(r"^(\./)+", "", meant)
                got = asked["script"]  # a-Shell leaves a quoted ~ alone, and oprun reads it as the home folder
                self.assertEqual("/HOME" + got[1:] if got.startswith("~/") else got, meant, tag)
                self.assertEqual((asked["did"], asked["rest"], asked["lent"]), ("run", given, tag["key"]), tag)
            elif mode == "test":
                self.assertEqual(asked["did"], "test")
            else:
                self.assertEqual(asked["told"], ["check", tag["key"], "looksright"])
            self.assertNotIn("sk-ant-", made["line"])
        self.assertGreater(good, RUNS // 5)
        self.assertGreater(bad, RUNS // 10)

    def test_the_library_is_made_of_commands_a_shell_can_run(self):
        for group in self.page.data["LIBRARY"]:
            for item in group["items"]:
                made = self.page.call("libraryLine", item, {})
                self.assertNotIn("error", made, item["id"])
                if item["id"] == "op-all":  # the install line has a pipe, and it is the Install tag's own
                    for back, _ in self.ways():
                        self.assertEqual(self.page.call("tagLines", {"mode": "line", "line": "op-all"}, back)["lines"], self.page.call("installLines", "all", back, False))
                    self.assertEqual(self.page.call("installLines", "all", "", False)[1], made["line"])
                    continue
                words = ashell_words(made["line"])
                self.assertEqual(self.opened(["cd", made["line"]])[1], made["line"])
                ours = words[1:2] == ["/HOME/Documents/oprun.py"]
                if ours and "--help" not in words:
                    asked = understood(self.tool, words[2:])
                    self.assertIsNotNone(asked, item["id"])
                    self.assertNotIn("Stopped", asked["said"], item["id"])
                    self.assertEqual(bool(item.get("key")), "name" in asked, item["id"] + " takes a key, or not")
                    if item.get("key") not in (None, "any"):
                        self.assertEqual(self.tool.SAME.get(asked["name"], asked["name"]), item["key"], item["id"])
                if "first" in item:  # a ready-made script: the line before gets the file that the command then runs
                    get = ashell_words(item["first"])
                    self.assertEqual(get[:2] + get[3:], ["curl", "-fsSL", "-o", words[-1]])
                    there = "https://ryanhebert0511.github.io/h/"
                    self.assertTrue(get[2].startswith(there))
                    self.assertTrue(os.path.isfile(os.path.join(HERE, "..", "..", get[2][len(there):])), get[2])
                    self.assertEqual(self.page.call("tagLines", {"mode": "line", "line": item["id"]}, "")["lines"], ["cd", item["first"], made["line"]])
                for name, blank in item.get("blanks", {}).items():
                    for text in ("a b", "it's", 'say "hi"', "$HOME", "`x`", "don't \"mix\"", "12", "0", "-x", "--yes", "", KEY, "a\\b", "x" * 200, "é", "a;b", "a|b", ">x", "\u201cquoted\u201d", "my file.py", "oprun.py", "../x.py", "GITHUB_TOKEN", "github_token", "MY_TOKEN"):
                        filled = self.page.call("libraryLine", item, {name: text})
                        if "error" in filled:
                            self.assertEqual(filled["field"], name)
                            continue
                        plain = text.replace("\u201c", '"').replace("\u201d", '"').strip()
                        words = ashell_words(filled["line"])
                        self.assertIn(plain, words, (item["id"], text, filled["line"]))
                        self.assertNotIn("sk-ant-", filled["line"])
                        if blank["kind"] == "number":
                            self.assertRegex(plain, r"^[1-9][0-9]{0,5}$")
                        if blank["kind"] == "key":
                            self.assertIsNotNone(self.tool.about(plain))
                        if blank["kind"] == "script":
                            self.assertTrue(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_. -]*\.py", plain) and plain != "oprun.py", plain)

    def test_oprun_commands_can_come_back(self):
        back = {item["id"] for group in self.page.data["LIBRARY"] for item in group["items"] if self.page.call("comesBack", item["line"])}
        self.assertEqual(back, {"op-test", "op-claude", "op-other", "op-check", "op-hand", "op-find", "op-save", "op-tools", "op-all"})
        for one in back - {"op-all"}:
            line = self.page.call("libraryLine", self.page.call("libraryItem", one), {})["line"]
            before = understood(self.tool, ashell_words(line)[2:])
            for way, asked_back in self.ways()[1:]:
                after = understood(self.tool, ashell_words(self.page.call("withBack", line, way))[2:])
                self.assertEqual(after, dict(before, **asked_back), (one, way))

    def test_the_install_tag(self):
        home = "https://ryanhebert0511.github.io/h/"
        for kit, files in (("all", ["tackle/install.sh"]), ("keys", ["oprun/install.sh", "claudekey/install.sh"]), ("oprun", ["oprun/install.sh"])):
            for one in files:
                self.assertTrue(os.path.isfile(os.path.join(HERE, "..", "..", one)), one)
            for way, asked_back in self.ways():
                for after in (False, True):
                    lines = self.opened(self.page.call("installLines", kit, way, after))
                    self.assertEqual(lines[0], "cd")
                    self.assertEqual(lines[1:1 + len(files)], ["curl -fsSL " + home + one + " | sh" for one in files])
                    rest = lines[1 + len(files):]
                    self.assertEqual(len(rest), 1 if after or way else 0)
                    for line in rest:
                        words = ashell_words(line)
                        self.assertEqual(words[:2], ["python3", "/HOME/Documents/oprun.py"])
                        asked = understood(self.tool, words[2:])
                        self.assertEqual(asked["did"], "test" if after else "tools")
                        self.assertEqual({name: asked[name] for name in asked_back}, asked_back)

    def reported(self, *parts, others, clip=False, desk="abcd1234"):
        """What the page gets when oprun tells it this"""
        opened, copied, states = [], [], dict(zip(self.tool.OTHER_TOOLS, others))

        def run_tool(*command):
            if command[0] == "openurl":
                opened.append(command[1])
            elif command[0] == "pbcopy":
                copied.append(command[1])
            return copied[-1] if command[0] == "pbpaste" else ""

        with mock.patch.multiple(self.tool, run_tool=run_tool, tool_state=lambda name: states[name]), contextlib.redirect_stdout(io.StringIO()):
            self.tool.Result(False, clip, desk).tell(*parts)
        self.assertEqual((len(opened), len(copied)), (0, 1) if clip else (1, 0))
        if clip:
            self.assertTrue(copied[0].startswith(self.tool.CLEARED + " "))
            return copied[0]
        head, _, part = opened[0].partition("#")
        self.assertEqual(head, self.tool.DESK)
        self.assertRegex(opened[0], "%[0-9A-F]{2}")  # so that a-Shell leaves the address alone
        return part

    def test_what_comes_back_is_understood(self):
        """Every answer oprun can give, by link and by clipboard"""
        files = [("my.py", "ANTHROPIC_API_KEY"), ("sub folder/b-c.py", "GITHUB_TOKEN", "written"), ("é: 100% 'x'.py", "MY_TOKEN")]
        told = [(("tools",), {"kind": "tools"}), (("setup", "ready"), {"kind": "setup", "word": "ready"}), (("setup", "problem"), {"kind": "setup", "word": "problem"}),
                (("check", "ANTHROPIC_API_KEY", "looksright"), {"kind": "check", "key": "ANTHROPIC_API_KEY", "word": "looksright"}), (("check", "key", "nokey"), {"kind": "check", "key": "", "word": "nokey"}),
                (("find",), {"kind": "find", "files": []}), (("find",) + tuple(files), {"kind": "find", "files": [{"path": one[0], "key": one[1], "written": len(one) > 2} for one in files]}),
                (("save", ("my.py", "")), {"kind": "save", "files": [{"path": "my.py", "key": "", "written": False}]}), (("save", files[0]), {"kind": "save", "files": [{"path": "my.py", "key": "ANTHROPIC_API_KEY", "written": False}]})]
        told += [(("test", name, word), {"kind": "test", "key": name, "word": word}) for word in ("works", "limited", "blocked", "refused", "billing", "busy", "offline", "unsure", "unknown", "nokey") for name in ("ANTHROPIC_API_KEY", "_x9")]
        for others in (["none"] * 6, ["1.5.1", "2.2-problem", "4.1.1", "0", "5.1", "1.0.2-problem"]):
            shown = {name: {"version": "" if one == "none" else one.split("-")[0], "problem": one.endswith("-problem")} for name, one in zip(self.tool.OTHER_TOOLS, others)}
            for parts, meant in told:
                for clip in (False, True):
                    said = self.page.call("parseSaid", self.reported(*parts, others=others, clip=clip))
                    self.assertEqual(said, dict(meant, token="abcd1234", oprun=self.tool.VERSION, others=shown), parts)
                    self.assertEqual(self.page.call("parseSaid", self.page.call("sayAgain", said)), said)
                    self.assertEqual(self.page.call("cleanState", {"log": [{"at": 1e12, "label": "x", "said": said}]})["log"][0]["said"], said)

    def test_nothing_else_is_taken_for_an_answer(self):
        good = self.reported("test", "ANTHROPIC_API_KEY", "works", others=["1.5.1"] + ["none"] * 5)
        self.assertIsNotNone(self.page.call("parseSaid", good))
        parts = good.split("-")
        for wrong in ("", "r", "#desk", "tags/new", "%E0%A4%A", good[1:], good.replace("r-", "s-", 1), good.replace("works", "working"), good.replace("test", "check"), good.replace("3%2E1", "3%2E1b"), good.replace("abcd1234", "ABCD1234"),
                      good.replace("abcd1234", "abc"), good.replace("at:", "to:"), good.replace("have:", "got:"), good.replace("1%2E5%2E1", "%3Cb%3E"), good.replace("none", "gone", 1), "-".join(parts[:-1]), "-".join(parts[:-2]), good.replace("ANTHROPIC_API_KEY", "A%20B"),
                      good.replace("ANTHROPIC_API_KEY", KEY.replace("-", "%2D")), good.replace("-works", "-works-works"), good.replace("test-ANTHROPIC_API_KEY-works", "tools-works"), good.replace("test-ANTHROPIC_API_KEY-works", "setup-works"),
                      good.replace("test-ANTHROPIC_API_KEY-works", "save"), good.replace("test-ANTHROPIC_API_KEY-works", "save-%2E%2E%2Fx%2Epy:"), good.replace("test-ANTHROPIC_API_KEY-works", "save-x%2Epy:-y%2Epy:"), "r-" + "-".join(["a"] * 80), good + "\n" + good):
            self.assertIsNone(self.page.call("parseSaid", wrong), wrong)
        # from an oprun that knew fewer tools, or knows more
        self.assertEqual([one["version"] for one in self.page.call("parseSaid", good.split("-have")[0] + "-have:1%2E5%2E1")["others"].values()], ["1.5.1"] + [""] * 5)
        self.assertEqual(len(self.page.call("parseSaid", good + ":7%2E0")["others"]), 6)
        # a file name nobody would give a script is left out, the others stay
        found = self.page.call("parseSaid", good.replace("test-ANTHROPIC_API_KEY-works", "find-a%2Epy:K-..%2Fb%2Epy:K-c%2Etxt:K-d%2Epy:" + KEY.replace("-", "%2D") + "-e%2Epy:K:written"))
        self.assertEqual([one["path"] for one in found["files"]], ["a.py", "e.py"])

    def test_what_the_page_remembers(self):
        """Good memory comes back as it was, for every choice. Odd memory becomes something usable."""
        clean = lambda raw: self.page.call("cleanState", raw)  # noqa: E731
        good = clean({"tags": [{"id": "abcd1", "name": "Mine", "color": "olive", "mode": "run", "key": "GH_TOKEN", "script": "a b.py", "words": "--x 1", "paste": True},
                               {"id": "abcd2", "name": "Word", "color": "rose", "mode": "line", "line": "deal-words", "fill": {"word": "sofa"}}],
                      "care": [{"name": "Claude key", "made": "2026-12-27", "days": 30, "where": "a-Shell"}], "scripts": [{"path": "a b.py", "key": "GH_TOKEN", "written": True}],
                      "pending": {"token": "a2345678b", "at": 1e12, "what": "install", "label": "Install everything", "tab": "desk", "back": True}, "build": "abc"})
        self.assertEqual([len(good[name]) for name in ("tags", "care", "scripts")], [2, 1, 1])
        self.assertEqual((good["tags"][0]["words"], good["tags"][1]["fill"], good["pending"]["token"], good["scripts"][0]["written"]), ("--x 1", {"word": "sofa"}, "a2345678b", True))
        self.assertEqual(clean(good), good)
        for name, choices in (("night", ("auto", "on", "off")), ("size", ("normal", "big", "huge")), ("kit", ("all", "keys", "oprun")), ("after", (True, False)), ("back", (True, False)), ("fresh", (True, False))):
            for choice in choices:
                self.assertEqual(clean(dict(good, **{name: choice}))[name], choice, name)
            self.assertEqual(clean(dict(good, **{name: "odd"}))[name], name == "back" or (False if name in ("after", "fresh") else choices[0]), name)
        for days in (30, 90, 180, 365):
            self.assertEqual(clean({"care": [dict(good["care"][0], days=days)]})["care"][0]["days"], days)
        self.assertEqual(clean({"care": [dict(good["care"][0], days=7)]})["care"][0]["days"], 90)
        for wrong in ({"name": ""}, {"made": "27.12.2026"}, {"made": "2026-13-41"}, {"name": KEY}, {"where": KEY}):
            self.assertEqual(clean({"care": [dict(good["care"][0], **wrong)]})["care"], [], wrong)
        tag = good["tags"][0]
        kept = clean({"tags": [tag, dict(tag, name="B"), dict(tag, id="<b>x</b>"), dict(tag, id=""), dict(tag, id=12345), dict(tag, mode="odd"), dict(tag, script=""), dict(tag, mode="line", line="nope"), None, 5, "x"]})["tags"]
        self.assertEqual([one["name"] for one in kept], ["Mine", "B", "Mine", "Mine", "Mine"])
        self.assertEqual((kept[0]["id"], len({one["id"] for one in kept})), ("abcd1", 5))
        for one in kept:
            self.assertRegex(one["id"], r"\A[a-z0-9]{4,16}\Z")
        for odd in (None, 5, "x", [], [1], {"tags": 5, "log": {}, "care": "x", "scripts": 7, "pending": 3, "seen": "x"}):
            fresh = clean(odd)
            self.assertEqual(([one["name"] for one in fresh["tags"]], fresh["log"], fresh["care"], fresh["scripts"], fresh["pending"], fresh["seen"]), (["Test my key", "Ask Claude", "What is installed?"], [], [], [], None, None))


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0], *sys.argv[1:]])
