#!/usr/bin/env python3
"""Checks for what oprun 3 added: every service, the way back to the website, asking Claude, the
stand-in library, finding and saving scripts. Run on a computer:  python3 test_extras.py
Uses made-up keys and a practice server on 127.0.0.1, so nothing leaves the computer."""
import contextlib
import http.server
import io
import json
import os
import re
import ssl
import threading
import time
import types
import unittest
import urllib.error
import urllib.parse

from test_oprun import HERE, KEY, OPRUN, RESEND, Base, load

HEX = "0123456789abcdef"
KEYS = {
    "ANTHROPIC_API_KEY": KEY, "OPENAI_API_KEY": "sk-proj-" + "Ab3_" * 14, "GEMINI_API_KEY": "AIzaSy" + "Ab3-" * 8 + "x",
    "GITHUB_TOKEN": "ghp_" + "Ab3x" * 9, "HF_TOKEN": "hf_" + "AbCd" * 8, "RESEND_API_KEY": "re_Ab3dEf9h_" + "Ab3x" * 6,
    "NOTION_TOKEN": "ntn_" + "Ab3x" * 11, "FIRECRAWL_API_KEY": "fc-" + HEX * 2, "ELEVENLABS_API_KEY": "sk_" + HEX * 3,
    "GROQ_API_KEY": "gsk_" + "Ab3x" * 13, "OPENROUTER_API_KEY": "sk-or-v1-" + HEX * 4, "MISTRAL_API_KEY": "Ab3x" * 8,
    "DEEPGRAM_API_KEY": HEX * 2 + "01234567", "CLOUDFLARE_API_TOKEN": "cfut_" + "Ab3x" * 12,
    "REPLICATE_API_TOKEN": "r8_" + "Ab3x" * 9 + "a", "XAI_API_KEY": "xai-" + "Ab3x" * 20}
SENDS = {"ANTHROPIC_API_KEY": "x-api-key", "GEMINI_API_KEY": "x-goog-api-key", "ELEVENLABS_API_KEY": "xi-api-key"}
MESSAGE = {"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-haiku-9", "content": [],
           "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 12, "output_tokens": 1}}


def event(kind, **fields):
    return ("event: %s\ndata: %s\n\n" % (kind, json.dumps(dict(type=kind, **fields)))).encode()


class Practice(Base):
    """A copy of oprun whose web addresses all lead to a practice server here."""

    def setUp(self):
        super().setUp()
        self.seen, self.plan = [], {"status": 200, "body": b'{"data": [], "id": "x"}', "say": ["Hel", "lo"], "stop": "end_turn"}
        test = self

        class Server(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def give(self, status, body, kind="application/json"):
                self.send_response(status)
                if status in (301, 302, 307):
                    self.send_header("location", "/elsewhere")
                self.send_header("content-type", kind)
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                test.seen.append((self.path, dict((k.lower(), v) for k, v in self.headers.items()), None))
                if "/v1/models?limit=100" in self.path and test.plan["status"] == 200:
                    return self.give(200, json.dumps({"data": [
                        {"type": "model", "id": name, "display_name": name.title()} for name in
                        test.plan.get("models", ("claude-opus-9", "claude-haiku-9", "claude-haiku-8"))], "has_more": False}).encode())
                return self.give(test.plan["status"], test.plan["body"])

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["content-length"])))
                test.seen.append((self.path, dict((k.lower(), v) for k, v in self.headers.items()), body))
                if test.plan["status"] != 200:
                    return self.give(test.plan["status"], test.plan["body"])
                if not body.get("stream"):
                    return self.give(200, json.dumps(dict(MESSAGE, content=[{"type": "text", "text": "Hello"}])).encode())
                parts = [event("message_start", message=MESSAGE),
                         event("content_block_start", index=0, content_block={"type": "text", "text": ""})]
                parts += [event("content_block_delta", index=0, delta={"type": "text_delta", "text": t}) for t in test.plan["say"]]
                parts += [event("content_block_stop", index=0),
                          event("message_delta", delta={"stop_reason": test.plan["stop"], "stop_sequence": None},
                                usage={"output_tokens": 5}), event("message_stop")]
                if test.plan.get("empty"):
                    parts = [parts[0]] + parts[-2:]
                return self.give(200, b"".join(parts[:test.plan.get("cut", 99)]), "text/event-stream")

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.home = os.path.join(self.dir, "home")
        self.docs = os.path.join(self.home, "Documents")
        os.makedirs(self.docs)
        with open(OPRUN, encoding="utf-8") as stream:
            source = stream.read()
        self.tool = os.path.join(self.docs, "oprun.py")
        local = "http://127.0.0.1:%d/" % self.server.server_address[1]
        source, count = re.subn(r'"https://((?:api\.|generativelanguage\.|huggingface\.co/api|openrouter\.ai/api)[^"]*)"',
                                lambda hit: '"%s%s"' % (local, hit.group(1)), source)
        self.assertEqual(count, 17)  # one for each of the 16 services, and one for Claude's library
        with open(self.tool, "w", encoding="utf-8") as stream:
            stream.write(source)
        opener = os.path.join(self.bin, "openurl")
        with open(opener, "w") as stream:
            stream.write('#!/bin/sh\nprintf "%s\\n" "$@" >> "$BOX/opened"\n')
        os.chmod(opener, 0o755)

    def go(self, *args, **kw):
        env = dict({"HOME": self.home, "no_proxy": "127.0.0.1", "NO_PROXY": "127.0.0.1"}, **kw.pop("env", {}))
        out = self.run_it(*args, tool=self.tool, env=env, **kw)
        for value in KEYS.values():
            self.assertNotIn(value, out)
        return out

    def opened(self):
        path = os.path.join(self.box, "opened")
        if not os.path.exists(path):
            return []
        with open(path) as stream:
            return stream.read().splitlines()

    def doc(self, name, text, mode="w"):
        path = os.path.join(self.docs, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, mode) as stream:
            stream.write(text)
        return path

    def read(self, name):
        with open(os.path.join(self.docs, name), encoding="utf-8") as stream:
            return stream.read()


class Testing(Practice):
    def test_each_key_goes_to_its_own_company_only(self):
        services = load().SERVICES
        self.assertEqual(set(services), set(KEYS))
        for name, value in KEYS.items():
            for typed in ((name,), ()):
                if not typed and not services[name].sure:
                    continue
                with self.subTest(name=name, typed=typed):
                    self.setUp()
                    self.clip(value)
                    self.go("--test", *typed)
                    self.assertEqual(self.rc, 0, self.out)
                    self.assertIn("The key works: %s accepted it." % services[name].company, self.out)
                    self.assertEqual(len(self.seen), 1)
                    path, headers, _ = self.seen[0]
                    self.assertEqual(path, services[name].address.replace("https:/", ""))
                    header = SENDS.get(name, "authorization")
                    lead = "" if name in SENDS else "Token " if name == "DEEPGRAM_API_KEY" else "Bearer "
                    self.assertEqual(headers[header], lead + value)
                    self.assertEqual([k for k, v in headers.items() if value in v], [header])
                    for wanted, said in services[name].extra.items():
                        self.assertEqual(headers[wanted.lower()], said)
                    self.assertNotIn(value, path)
                    self.assertEqual(self.clip_now(), "(key cleared by oprun)")
        self.setUp()
        self.clip(KEYS["GITHUB_TOKEN"])
        self.go("--test", "GH_TOKEN")
        self.assertIn("GitHub accepted it", self.out)

    def test_never_guesses_whose_key_it_is(self):
        for value in ("sk-" + "Ab3x" * 12, KEYS["MISTRAL_API_KEY"], KEYS["DEEPGRAM_API_KEY"], "secret_" + "Ab3x" * 11,
                      "sk_live_" + "Ab3x" * 8, "hunter2-my-bank-password", "re_compile_something_long"):
            with self.subTest(value=value[:8]):
                self.setUp()
                self.clip(value)
                self.go("--test", typed="q\n")
                self.assertEqual((self.rc, self.seen), (1, []))
                self.assertIn("can't tell which company", self.out)
                self.setUp()
                self.clip(value)
                self.go("--setup", "--back")
                self.assertEqual((self.rc, self.seen), (0, []))
                self.assertIn("No key was copied", self.out)
                self.assertEqual(self.clip_now(), value)  # not a key: left alone

    def test_wrong_company_is_never_asked(self):
        for name, value in (("OPENAI_API_KEY", KEY), ("OPENAI_API_KEY", KEYS["OPENROUTER_API_KEY"]), ("MISTRAL_API_KEY", KEY),
                            ("CLOUDFLARE_API_TOKEN", KEYS["HF_TOKEN"]), ("ANTHROPIC_API_KEY", KEYS["XAI_API_KEY"])):
            with self.subTest(name=name):
                self.setUp()
                self.clip(value)
                self.go("--test", name, typed="q\n")
                self.assertEqual((self.rc, self.seen), (1, []))
                self.assertRegex(self.out, r"that is a key for .*, not for ")

    def test_what_each_answer_means(self):
        good = b'{"data": []}'
        for name, status, body, rc, word in (
                ("ANTHROPIC_API_KEY", 200, good, 0, "works"), ("ANTHROPIC_API_KEY", 200, b"<html>hotel sign in</html>", 1, "unsure"),
                ("ANTHROPIC_API_KEY", 200, b"[]", 1, "unsure"), ("ANTHROPIC_API_KEY", 200, b"\xff", 1, "unsure"),
                ("ANTHROPIC_API_KEY", 401, b'{"type":"error","error":{"type":"authentication_error","message":"invalid x-api-key"}}', 1, "refused"),
                ("ANTHROPIC_API_KEY", 402, b"{}", 1, "billing"),
                ("ANTHROPIC_API_KEY", 400, b'{"error":{"message":"Your credit balance is too low"}}', 1, "billing"),
                ("ANTHROPIC_API_KEY", 403, b'{"error":{"type":"permission_error"}}', 0, "limited"),
                ("ANTHROPIC_API_KEY", 403, b"<html>blocked</html>", 1, "unsure"), ("ANTHROPIC_API_KEY", 429, b"", 1, "busy"),
                ("ANTHROPIC_API_KEY", 529, b"", 1, "unsure"), ("ANTHROPIC_API_KEY", 302, b"", 1, "unsure"),
                ("ANTHROPIC_API_KEY", 307, b"", 1, "unsure"), ("ANTHROPIC_API_KEY", 500, b'{"error":{"message":"api key service down"}}', 1, "unsure"),
                ("OPENAI_API_KEY", 403, b'{"error":{"message":"You have insufficient permissions for this operation. Missing scopes: api.model.read."}}', 0, "limited"),
                ("OPENAI_API_KEY", 403, b'{"error":{"code":"unsupported_country_region_territory"}}', 1, "unsure"),
                ("RESEND_API_KEY", 400, b'{"statusCode":400,"message":"API key is invalid","name":"validation_error"}', 1, "refused"),
                ("RESEND_API_KEY", 401, b'{"statusCode":401,"name":"restricted_api_key","message":"This API key is restricted to only send emails"}', 0, "limited"),
                ("ELEVENLABS_API_KEY", 401, b'{"detail":{"status":"missing_permissions","message":"x"}}', 0, "limited"),
                ("ELEVENLABS_API_KEY", 401, b'{"detail":{"status":"invalid_api_key"}}', 1, "refused"),
                ("GEMINI_API_KEY", 400, b'{"error":{"code":400,"message":"API key not valid. Please pass a valid API key."}}', 1, "refused"),
                ("XAI_API_KEY", 400, b'{"code":"x","error":"Incorrect API key provided: ab***yz."}', 1, "refused"),
                ("XAI_API_KEY", 200, b'{"api_key_blocked":true,"api_key_disabled":false}', 1, "blocked"),
                ("XAI_API_KEY", 200, b'{"api_key_blocked":false,"api_key_disabled":false,"team_blocked":false}', 0, "works"),
                ("CLOUDFLARE_API_TOKEN", 400, b'{"success":false,"errors":[{"code":6003,"message":"Invalid request headers"}]}', 1, "refused"),
                ("CLOUDFLARE_API_TOKEN", 200, b'{"success":true,"result":{"status":"active"}}', 0, "works"),
                ("CLOUDFLARE_API_TOKEN", 200, b'{"success":true,"result":{"status":"expired"}}', 1, "blocked"),
                ("CLOUDFLARE_API_TOKEN", 200, b'{"success":false}', 1, "refused")):
            with self.subTest(name=name, status=status, body=body):
                self.setUp()
                self.clip(KEYS[name])
                self.plan.update(status=status, body=body)
                self.go("--back", "--test", name)
                self.assertEqual("make a new one at https://" in self.out, word in ("refused", "blocked"))
                self.assertEqual(self.rc, rc, self.out)
                self.assertEqual(len(self.seen), 1)
                self.assertEqual(self.opened(), ["https://ryanhebert0511.github.io/h/oprun/#r-3%%2E1-test-%s-%s" % (name, word)])
                self.assertNotIn("Traceback", self.out)

    def test_offline_account_tokens_and_unknown_keys(self):
        self.clip(KEY)
        self.server.shutdown()
        self.server.server_close()
        self.go("--back", "--test")
        self.assertIn("no usable answer. Check the internet", self.out)
        self.assertTrue(self.opened()[0].endswith("-offline"))
        self.setUp()
        self.clip("cfat_" + "Ab3x" * 12)
        self.go("--test", "CLOUDFLARE_API_TOKEN")
        self.assertEqual((self.rc, self.seen), (1, []))
        self.assertIn("account token", self.out)
        self.setUp()
        self.clip("abcd-1234-efgh")
        self.go("--test", "MY_TOKEN")
        self.assertEqual((self.rc, self.seen), (1, []))
        self.assertIn("does not know that key's company", self.out)

    def test_your_own_files_never_get_in_the_way(self):
        for name in ("json", "ssl", "certifi", "socket", "types", "base64", "urllib", "re", "runpy", "atexit", "importlib"):
            self.doc(name + ".py", "raise SystemExit('WRONG FILE')\n")
        self.clip(KEY)
        self.go("--test", cwd=self.docs)
        self.assertIn("The key works", self.out)


class WayBack(Practice):
    def test_result_in_the_address_and_on_the_clipboard(self):
        self.clip(KEY)
        self.go("--back", "--clip", "--check", "ANTHROPIC_API_KEY")
        mark = "r-3%2E1-check-ANTHROPIC_API_KEY-looksright"
        self.assertEqual(self.opened(), ["https://ryanhebert0511.github.io/h/oprun/#" + mark])
        self.assertEqual(self.clip_now(), "(key cleared by oprun) " + mark)
        self.assertEqual(self.seen, [])
        self.setUp()  # that text is never taken for a key afterwards
        self.clip("(key cleared by oprun) " + mark)
        self.go("--check", "MY_TOKEN", typed="q\n")
        self.assertIn("copy it again", self.out)

    def test_nothing_is_opened_unless_asked(self):
        self.clip(KEY)
        self.go("--test")
        self.assertEqual((self.opened(), self.clip_now()), ([], "(key cleared by oprun)"))

    def test_no_key_and_no_openurl(self):
        self.clip("hello there")
        self.go("--back", "--test", "OPENAI_API_KEY", typed="q\n")
        self.assertTrue(self.opened()[0].endswith("#r-3%2E1-test-OPENAI_API_KEY-nokey"))
        self.setUp()
        os.remove(os.path.join(self.bin, "openurl"))
        self.clip(KEY)
        self.go("--back", "--test")
        self.assertIn("Go back to https://ryanhebert0511.github.io/h/oprun/", self.out)

    def test_codes_survive_a_round_trip(self):
        module = load()
        for text in ("a-b.py", "my notes/x y.py", "50%.py", "a:b#c&d;e|f'g\"h$i`j*k?l(m)~.py", "caf\u00e9.py", "_x_"):
            code = module.coded(text)
            self.assertRegex(code, r"\A[A-Za-z0-9_%]+\Z")
            self.assertEqual(urllib.parse.unquote(code), text)


class Tools(Practice):
    """The list of the seven tools, and the Key Desk page's own way back."""

    PLACES = (("claudekey", "claudekey.py", "1.5.1"), ("ictrl-ocr", "bin/ictrl-ocr", "2.2"), ("OCR Plus", "ocrplus/ocr_plus.py", "4.1.1"),
              ("Reply Desk", "replydesk/desk.py", "1.2.0"), ("siri_find", "siri_find.py", "5.1"), ("Deal Desk", "dealdesk.py", "1.0.2"))
    FIRST, OTHER = "mytools/last-result.txt", "replydesk/out/all-install.txt"

    def all_tools(self):
        for _, place, version in self.PLACES:
            self.doc(place, '#!/usr/bin/env python3\nimport os\nVERSION = "%s"\nOTHER = 1\n' % version)
        os.makedirs(os.path.join(self.docs, "mytools"), exist_ok=True)
        os.makedirs(os.path.join(self.docs, "replydesk", "out"), exist_ok=True)

    def states(self):
        """What the Key Desk page is told about the six tools"""
        before = len(self.opened())
        self.go("--tools", "--desk", "abcd1234")
        self.assertEqual((self.rc, self.reads(), self.seen), (0, 0, []))
        page, mark = self.opened()[before].split("#")
        self.assertEqual((page, len(self.opened())), ("https://ryanhebert0511.github.io/h/keydesk/", before + 1))
        parts = mark.split("-")
        self.assertEqual(parts[:4], ["r", "3%2E1", "tools", "at:abcd1234"])
        self.assertEqual(len(parts), 5)
        have = [urllib.parse.unquote(one) for one in parts[4].split(":")]
        self.assertEqual((have[0], len(have)), ("have", 7))
        return have[1:]

    def test_none_and_all(self):
        self.go("--tools")
        self.assertEqual(self.opened(), [])
        self.assertEqual(self.out.splitlines()[:3], ["oprun 3.1", "  oprun      3.1", "  claudekey  not here"])
        self.assertEqual(self.out.count("not here"), 6)
        self.assertEqual(self.states(), ["none"] * 6)
        self.all_tools()
        self.assertEqual(self.states(), [version for _, _, version in self.PLACES])
        self.assertIn("  siri_find  5.1\n", self.out)
        self.doc("siri_find.py", "print(1)\n")
        self.assertEqual(self.states()[4], "0")

    def test_problems_their_installers_noted(self):
        self.all_tools()
        for notes, text, bad in ((self.FIRST, "DONE: 3 of 3 installed and tested.\nOK       ictrl-ocr 2.2\nOK       claudekey 1.5.1\n", ()),
                                 (self.FIRST, "2 of 3 installed and tested.\nPROBLEM  OCR Plus 4.1.1: It is there, but its test found a problem.\n", (2,)),
                                 (self.FIRST, "PROBLEM  ictrl-ocr : Couldn't download it.\nPROBLEM  OCR Plus 4.1.1: x\nPROBLEM  claudekey 1.5.1: x\n", (0, 1, 2)),
                                 (self.FIRST, "PROBLEM  OCR Plusses 1\nNo PROBLEM  ictrl-ocr 2.2\nPROBLEM  siri_find 5.1\nclaudekey: x\n", ()), (self.FIRST, "", ()),
                                 (self.OTHER, "DONE: 3 of 5\nPROBLEM   Reply Desk 1.2.0\nOK        siri_find 5.1\nPROBLEM   Deal Desk\n\n== Reply Desk\n", (3, 5)),
                                 (self.OTHER, "PROBLEM   Picture reader, OCR Plus, API key\nPROBLEM   claudekey 1.5.1\nPROBLEM   oprun 3.1\n", ()), (self.OTHER, "", ())):
            self.doc(notes, text)
            self.assertEqual(self.states(), [version + ("-problem" if n in bad else "") for n, (_, _, version) in enumerate(self.PLACES)], text)
            self.assertEqual(self.out.count("its installer noted a problem"), len(bad))

    def test_an_old_note_does_not_blame_a_newer_file(self):
        self.all_tools()
        notes, tool = self.doc(self.OTHER, "PROBLEM   siri_find 5.1\n"), os.path.join(self.docs, "siri_find.py")
        now = time.time()
        for noted, changed, state in ((now, now - 9, "5.1-problem"), (now, now, "5.1-problem"), (now - 9, now, "5.1")):
            os.utime(notes, (noted, noted))
            os.utime(tool, (changed, changed))
            self.assertEqual(self.states()[4], state)

    def test_every_result_can_go_to_the_key_desk(self):
        for key, words, middle in ((KEY, ["--test"], "test-ANTHROPIC_API_KEY-works"), (KEY, ["--check", "MY_TOKEN"], "check-MY_TOKEN-looksright"), ("", ["--setup"], "setup-ready"),
                                   ("", ["--find"], "find"), ("x y", ["--test", "HF_TOKEN"], "test-HF_TOKEN-nokey"), (KEY, ["--setup"], "test-ANTHROPIC_API_KEY-works")):
            self.setUp()
            self.clip(key)
            self.go("--desk", "k2345678b", *words, typed="q\n")
            self.assertEqual(self.opened(), ["https://ryanhebert0511.github.io/h/keydesk/#r-3%2E1-" + middle + "-at:k2345678b-have:none:none:none:none:none:none"])
        self.setUp()
        os.remove(os.path.join(self.bin, "openurl"))
        self.go("--tools", "--desk", "abcd1234")
        self.assertIn("Go back to https://ryanhebert0511.github.io/h/keydesk/", self.out)

    def test_the_home_screen_copy_gets_it_from_the_clipboard(self):
        self.all_tools()
        self.clip(KEY)
        self.go("--test", "--clip", "--desk", "x2345678b")
        self.assertEqual((self.rc, self.opened()), (0, []))
        self.assertIn("The result is on the clipboard.", self.out)
        self.assertEqual(self.clip_now(), "(key cleared by oprun) r-3%2E1-test-ANTHROPIC_API_KEY-works-at:x2345678b-have:1%2E5%2E1:2%2E2:4%2E1%2E1:1%2E2%2E0:5%2E1:1%2E0%2E2")

    def test_only_a_plain_code_is_taken(self):
        for words in (["--desk"], ["--tools", "--desk"], ["--desk", "Abcd1234", "--tools"], ["--desk", "abc", "--tools"], ["--desk", "a" * 17, "--tools"], ["--desk", "ab-d", "--tools"]):
            self.go(*words)
            self.assertEqual((self.rc, self.opened()), (2, []), words)
            self.assertIn("python3 oprun.py --test", self.out)

    def test_the_places_match_the_other_tools(self):
        """The names and files are the ones the two installers use, where they are here to compare.
        DESK_ALL is desk/all.py from the main branch of the same repository."""
        module = load()
        self.assertEqual([(name, "/".join(place)) for name, (place, _) in module.OTHER_TOOLS.items()], [(name, place) for name, place, _ in self.PLACES])
        self.assertEqual(["/".join(notes) for _, notes in module.OTHER_TOOLS.values()], [self.FIRST] * 3 + [self.OTHER] * 3)
        first, other = os.path.join(HERE, "..", "mytools.py"), os.environ.get("DESK_ALL", "")
        if not os.path.isfile(first) or not os.path.isfile(other):
            self.skipTest("mytools.py or desk/all.py is not here")
        with open(first, encoding="utf-8") as stream:
            source = stream.read()
        for name, place, _ in self.PLACES[:3]:
            self.assertIn('("%s", ' % name, source)
            self.assertIn('"%s"' % place.split("/")[-1], source)
        self.assertIn('os.path.join(HERE, "last-result.txt")', source)
        self.assertIn('lines.append("PROBLEM  %s %s: %s" % (name, version, why))', source)
        with open(other, encoding="utf-8") as stream:
            source = stream.read()
        for name, place, _ in self.PLACES[3:]:
            self.assertIn('("%s", ' % name, source)
            self.assertIn("there(%s)" % ", ".join('"%s"' % part for part in place.split("/")), source)
        self.assertIn('HOME = os.path.join(DOCS, "replydesk", "out")', source)
        self.assertIn('os.path.join(HOME, "all-install.txt")', source)
        self.assertIn('"%s  %s%s" % ("OK      " if ok else "PROBLEM ", name, " " + version if version else "")', source)


class SettingUp(Practice):
    def test_one_button(self):
        self.clip(KEY)
        self.go("--back", "--setup")
        self.assertIn("Self-check: 4 of 4 passed.", self.out)
        self.assertIn("Found a copied key for Claude", self.out)
        self.assertIn("The key works", self.out)
        self.assertTrue(self.opened()[0].endswith("#r-3%2E1-test-ANTHROPIC_API_KEY-works"))
        self.assertEqual(sorted(os.listdir(self.docs)), ["oprun.py"])

    def test_without_a_key(self):
        for text in ("", "a shopping list", KEY[:20], KEY.replace("api03", "admin01")):
            self.setUp()
            self.clip(text)
            self.go("--back", "--setup")
            self.assertEqual((self.rc, self.seen, self.clip_now()), (0, [], text))
            self.assertTrue(self.opened()[0].endswith("#r-3%2E1-setup-ready"))
            self.assertNotIn("press return", self.out)
        self.setUp()
        self.go("--setup", tools=False)
        self.assertEqual(self.rc, 0)

    def test_selftest_alone_touches_nothing(self):
        self.clip(KEY)
        self.go("--selftest")
        self.assertEqual((self.rc, self.reads(), self.seen), (0, 0, []))

    def test_selftest_says_what_is_wrong(self):
        with open(self.tool) as stream:
            source = stream.read()
        with open(self.tool, "w") as stream:
            stream.write(source.replace("def library():", "def library():\n    raise OSError\n"))
        self.clip(KEY)
        self.go("--back", "--setup")
        self.assertIn("PROBLEM  the stand-in", self.out)
        self.assertEqual((self.rc, self.reads(), self.seen), (1, 0, []))
        self.assertTrue(self.opened()[0].endswith("#r-3%2E1-setup-problem"))
        self.go("--selftest")
        self.assertEqual(self.rc, 1)


class Asking(Practice):
    def test_a_conversation(self):
        self.clip(KEY)
        self.go("--ask", "Why", "is it blue?", typed="And red?\n\n")
        self.assertEqual(self.rc, 0, self.out)
        self.assertEqual(self.out.count("Claude: Hello"), 2)
        self.assertIn("Using claude-haiku-9.", self.out)
        self.assertIn("Used 24 tokens in and 10 out.", self.out)
        path, headers, body = self.seen[2]
        self.assertEqual((len(self.seen), headers["x-api-key"]), (3, KEY))
        self.assertTrue(path.endswith("/v1/messages"))
        self.assertEqual(body["messages"], [
            {"role": "user", "content": "Why is it blue?"}, {"role": "assistant", "content": [{"type": "text", "text": "Hello"}]},
            {"role": "user", "content": "And red?"}])
        self.assertEqual(self.clip_now(), "(key cleared by oprun)")

    def test_a_file_goes_along_once(self):
        self.doc("notes.txt", "milk")
        self.clip(KEY)
        self.go("--file", "notes.txt", "one", typed="two\n\n")
        sent = [message["content"] for message in self.seen[2][2]["messages"]]
        self.assertEqual((len(sent[0]), sent[2]), (2, "two"))

    def test_an_empty_answer_does_not_break_the_next_question(self):
        self.plan["empty"] = True
        self.clip(KEY)
        self.go("--ask", "one", typed="two\n\n")
        self.assertEqual(self.out.count("(No answer came."), 2)
        self.assertEqual(self.seen[2][2]["messages"], [{"role": "user", "content": "two"}])

    def test_question_from_the_page_model_and_length(self):
        import base64
        words = "What's \"this\"? $HOME `ls` | caf\u00e9 \u2603"
        self.plan["stop"] = "max_tokens"
        self.clip(KEY)
        self.go("--ask", "--model", "claude-x", "--words", base64.urlsafe_b64encode(words.encode()).decode().rstrip("="), typed="")
        self.assertEqual((self.seen[0][2]["messages"][0]["content"], self.seen[0][2]["model"]), (words, "claude-x"))
        self.assertIn("reached the length limit", self.out)
        self.go("--ask", "--words", "%%%")
        self.assertEqual(self.rc, 2)
        self.setUp()
        self.doc("my notes.txt", "milk")
        self.clip(KEY)
        self.go("--file", "--words", base64.urlsafe_b64encode(words.encode()).decode().rstrip("="), "my notes.txt")
        self.assertEqual([part["text"] for part in self.seen[1][2]["messages"][0]["content"]], ["The file my notes.txt:\n\nmilk", words])
        self.setUp()
        self.clip(KEY)
        self.go("--ask", "--words", base64.urlsafe_b64encode(KEY.encode()).decode().rstrip("="))
        self.assertEqual((self.rc, self.reads(), self.seen), (2, 0, []))

    def test_no_haiku_and_no_models(self):
        self.plan["models"] = ("claude-big-9",)
        self.clip(KEY)
        self.go("--ask", "hi")
        self.assertIn("Using claude-big-9.", self.out)
        self.setUp()
        self.plan["models"] = ()
        self.clip(KEY)
        self.go("--ask", "hi")
        self.assertEqual(self.rc, 1)
        self.assertIn("can't use any model", self.out)

    def test_ask_ignores_a_stray_address(self):
        self.clip(KEY)
        self.go("--ask", "hi", env={"ANTHROPIC_BASE_URL": "http://127.0.0.1:9"})
        self.assertIn("Claude: Hello", self.out)

    def test_typed_question_and_empty_stop(self):
        self.clip(KEY)
        self.go("--ask", typed="hello\n\n")
        self.assertIn("Claude: Hello", self.out)
        self.setUp()
        self.clip(KEY)
        self.go("--ask", typed="\n")
        self.assertEqual((self.rc, len(self.seen)), (0, 1))

    def test_without_a_key_nothing_is_sent(self):
        self.script("notes.txt", "words")
        for words in (("--ask", "hi"), ("--file", "notes.txt"), ("--models",)):
            self.go(*words)
            self.assertIn("no key", self.out, words)
            self.assertEqual((self.rc, self.seen), (1, []), words)
            self.assertNotIn("Traceback", self.out)

    def test_a_key_typed_as_a_question_is_never_sent(self):
        self.clip(KEY)
        self.go("--ask", typed="is %s ok?\nhello\n\n" % KEYS["GROQ_API_KEY"])
        self.assertIn("it was not sent", self.out)
        self.assertEqual(self.wiped(), 1)
        self.assertEqual([body["messages"][-1]["content"] for _, _, body in self.seen if body], ["hello"])

    def test_problems_in_plain_words(self):
        for status, body, words in ((401, b'{"error":{"type":"authentication_error","message":"invalid x-api-key"}}', "refused the key"),
                                    (400, b'{"error":{"type":"x","message":"Your credit balance is too low"}}', "out of credit"),
                                    (404, b'{"error":{"type":"not_found_error","message":"model: x"}}', "does not know that model"),
                                    (400, b'{"error":{"type":"x","message":"odd thing"}}', "error 400. odd thing"), (403, b"no", "not allowed")):
            self.setUp()
            self.plan.update(status=status, body=body)
            self.clip(KEY)
            self.go("--ask", "--model", "claude-x", "hi")
            self.assertEqual(self.rc, 1)
            self.assertIn(words, self.out)
            self.assertNotIn("Traceback", self.out)
        self.setUp()
        self.plan["cut"] = 4
        self.clip(KEY)
        self.go("--ask", "hi")
        self.assertIn("Claude: Hello", self.out)
        self.assertIn("no usable answer", self.out)
        self.assertEqual(self.rc, 1)

    def test_files(self):
        self.doc("notes.txt", "milk and eggs\nkey: %s\n" % KEYS["HF_TOKEN"])
        self.clip(KEY)
        env = {"HOME": self.home}
        self.run_it("--file", "notes.txt", "How many?", tool=self.tool, env=dict(env, no_proxy="127.0.0.1"))
        said = self.seen[1][2]["messages"][0]["content"]
        self.assertEqual(said[0]["text"], "The file notes.txt:\n\nmilk and eggs\nkey: [key hidden by oprun]\n")
        self.assertEqual(said[1], {"type": "text", "text": "How many?"})
        self.assertIn("Hid 1 key in that file", self.out)
        for name, kind, media in (("a.PDF", "document", "application/pdf"), ("b.jpg", "image", "image/jpeg"), ("c.png", "image", "image/png")):
            self.setUp()
            self.doc(name, b"\x00\x01\xff", "wb")
            self.clip(KEY)
            self.go("--file", name)
            said = self.seen[1][2]["messages"][0]["content"]
            self.assertEqual((said[0]["type"], said[0]["source"]), (kind, {"type": "base64", "media_type": media, "data": "AAH/"}))
            self.assertEqual(said[1]["text"], "Sum this up in plain words.")

    def test_files_that_cannot_be_sent(self):
        for name, data, words in (("x.heic", b"\x00\xff", "not text, a PDF or a picture"), ("x.bin", b"ab\x00", "not text"),
                                  ("empty.txt", b"", "is empty"), ("big.txt", b"a" * 10000001, "larger than 10 MB"), ("big.png", b"a" * 5000001, "larger than 5 MB")):
            self.setUp()
            self.doc(name, data, "wb")
            self.clip(KEY)
            self.go("--file", name, "hi")
            self.assertEqual((self.rc, self.reads(), self.seen), (2, 0, []))
            self.assertIn(words, self.out)

    def test_long_files_ask_first(self):
        for typed, sent in (("n\n", 0), ("", 0), ("y\n", 2)):
            self.setUp()
            self.doc("long.txt", "word " * 30000)
            self.clip(KEY)
            self.go("--file", "long.txt", "hi", typed=typed)
            self.assertIn("about 37", self.out)
            self.assertEqual(len(self.seen), sent)

    def test_models(self):
        self.clip(KEY)
        self.go("--models")
        self.assertIn("claude-haiku-8   Claude-Haiku-8", self.out)
        self.assertIn("3 models.", self.out)
        self.setUp()
        self.plan.update(status=401, body=b"{}")
        self.clip(KEY)
        self.go("--models")
        self.assertEqual(self.rc, 1)
        self.assertIn("refused the key", self.out)


class Library(Practice):
    USES = """
        import anthropic
        client = anthropic.Anthropic()
        print("SAID", client.messages.create(model="m", max_tokens=9, messages=[{"role": "user", "content": "hi"}]).content[0].text)
        with client.messages.stream(model="m", max_tokens=9, messages=[], temperature=0.5) as stream:
            print("TOLD", "".join(stream.text_stream))
        """

    def use(self, text, **files):
        self.script("s.py", text)
        self.clip(KEY)
        return self.go("ANTHROPIC_API_KEY", os.path.join(self.work, "s.py"), env={"PYTHONNOUSERSITE": "1"})

    def test_steps_in_and_says_so(self):
        self.use(self.USES)
        self.assertIn("SAID Hello\nTOLD Hello", self.out)
        self.assertEqual(self.out.count("oprun's small stand-in is used"), 1)
        self.assertEqual([h["anthropic-version"] for _, h, _ in self.seen], ["2026-10-21", "2023-06-01"])  # temperature needs the older rules

    def test_yours_or_the_real_one_comes_first(self):
        self.script("anthropic.py", "class Anthropic:\n    pass\nMINE = 1\n")
        self.use("import anthropic\nprint('MINE', anthropic.MINE)\n")
        self.assertIn("MINE 1", self.out)
        self.assertNotIn("stand-in", self.out)
        self.setUp()
        os.makedirs(os.path.join(self.work, "anthropic"))
        for name in ("__init__.py", "_client.py"):  # a real copy that lacks its compiled parts
            self.script(os.path.join("anthropic", name), "import jiter\n")
        self.use(self.USES)
        self.assertIn("SAID Hello", self.out)
        self.assertIn("stand-in", self.out)

    def test_what_it_lacks_is_said(self):
        for use, words in (("client.messages.batches", "does not have messages.batches"), ("client.files", "does not have files"),
                           ("client.beta.files", "does not have beta.files"), ("anthropic.AsyncAnthropic()", "does not have AsyncAnthropic"),
                           ("anthropic.Vertex", "does not have anthropic.Vertex"), ("anthropic.types.Odd", "does not have anthropic.types.Odd")):
            self.setUp()
            self.use("import anthropic\nclient = anthropic.Anthropic()\n%s\n" % use)
            self.assertIn(words, self.out)
            self.assertEqual(self.rc, 1)

    def test_scripts_that_do_not_use_it_see_no_change(self):
        self.use("import sys\nprint('PLAIN', 'anthropic' in sys.modules)\ntry:\n    import nothing_here\nexcept ImportError as e:\n    print(e)\n")
        self.assertIn("PLAIN False\nNo module named 'nothing_here'", self.out)
        self.assertNotIn("stand-in", self.out)


    def test_asks_again_only_when_that_can_help(self):
        for status, times in ((400, 1), (401, 1), (404, 1), (500, 2), (529, 2)):
            self.setUp()
            self.plan.update(status=status, body=b'{"error":{"type":"x","message":"odd"}}')
            self.use("""
                import anthropic
                try:
                    anthropic.Anthropic(max_retries=1).messages.create(model="m", max_tokens=9, messages=[])
                except anthropic.APIStatusError as error:
                    print("CODE", error.status_code)
                """)
            self.assertEqual((len(self.seen), "CODE %d" % status in self.out), (times, True))


class Reply:
    """A made-up web reply that gives the lines it was made with."""

    status_code, url, headers = 200, "https://api.example.com/v1/messages", {"request-id": "req_1"}

    def __init__(self, *events):
        self.raw = io.BytesIO(b"".join(events))


class StandInParts(unittest.TestCase):
    """The stand-in for Claude's library, piece by piece."""

    def setUp(self):
        self.tool = load()

    def test_fields_claude_leaves_out(self):
        message = self.tool.wrap(dict(MESSAGE))
        self.assertIsNone(message.container)
        with self.assertRaises(AttributeError):
            message.nothing_like_this
        block = self.tool.wrap({"type": "tool_use", "id": "t", "name": "n", "input": {"type": "text", "text": "x"}})
        self.assertEqual(block.input, {"type": "text", "text": "x"})  # a tool's input stays plain data
        self.assertIsInstance(block.input, dict)

    def test_events(self):
        ping, start, stop = event("ping"), event("message_start", message=MESSAGE), event("message_stop")
        kinds = [made.type for made in self.tool.Stream(Reply(ping, start, ping, stop))]
        self.assertEqual(kinds, ["message_start", "message_stop"])
        with self.assertRaises(self.tool.APIStatusError) as caught:
            list(self.tool.Stream(Reply(start, event("error", error={"type": "overloaded_error", "message": "Busy"}))))
        self.assertIn("Busy", str(caught.exception))
        with self.assertRaises(self.tool.APIConnectionError):
            list(self.tool.Stream(Reply(start)))

    def test_a_tool_call_as_it_comes(self):
        stream = self.tool.MessageStream(self.tool.Stream(Reply(
            event("message_start", message=MESSAGE),
            event("content_block_start", index=0, content_block={"type": "tool_use", "id": "t", "name": "n", "input": {}}),
            event("content_block_delta", index=0, delta={"type": "input_json_delta", "partial_json": '{"a": '}),
            event("content_block_delta", index=0, delta={"type": "input_json_delta", "partial_json": "1}"}),
            event("content_block_stop", index=0),
            event("message_delta", delta={"stop_reason": "tool_use", "stop_sequence": None}, usage={"output_tokens": 7}),
            event("message_stop"))))
        kinds = [made.type for made in stream]
        self.assertEqual(kinds[0], "message_start")
        self.assertEqual(kinds.count("input_json"), 2)
        done = stream.get_final_message()
        self.assertEqual((done.content[0].input, done.stop_reason, done.usage.output_tokens, done.usage.input_tokens), ({"a": 1}, "tool_use", 7, 12))

    def test_every_page_of_a_list(self):
        def more(last):
            asked.append(last)
            return self.tool.Page({"data": [{"type": "model", "id": "c"}], "has_more": False, "last_id": "c"}, more)

        asked, first = [], {"data": [{"type": "model", "id": "a"}, {"type": "model", "id": "b"}], "has_more": True, "last_id": "b"}
        self.assertEqual([model.id for model in self.tool.Page(first, more)], ["a", "b", "c"])
        self.assertEqual(asked, ["b"])

    def test_how_long_it_waits(self):
        waits = [self.tool.pause(1, headers) for headers in (
            {"retry-after": "7"}, {"retry-after-ms": "250", "retry-after": "7"}, {"retry-after": "0"}, {"retry-after": "soon"}, {}, None)]
        self.assertEqual(waits, [7, 0.25, 1, 1, 1, 1])
        self.assertEqual(self.tool.pause(9, None), 8)

    def test_the_note_stays_out_of_a_scripts_own_output(self):
        said, noted = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(noted):
            self.tool.StandIn.create_module(self.tool.StandIn.find_spec("anthropic"))
        self.assertEqual(said.getvalue(), "")
        self.assertIn("small stand-in", noted.getvalue())

    def test_the_second_certificate_list_is_for_certificates_only(self):
        def opener(name, problem):
            def answer(*_, **__):
                asked.append(name)
                if problem:
                    raise problem
                return name
            return types.SimpleNamespace(open=answer)

        for problem, wanted in ((urllib.error.URLError(ssl.SSLError("certificate")), ["one", "two"]),
                                (urllib.error.URLError(OSError("no internet")), ["one"])):
            asked = []
            self.tool.web_openers = lambda problem=problem: [opener("one", problem), opener("two", None)]
            if len(wanted) == 2:
                self.assertEqual(self.tool.web_open(None, 1), "two")
            else:
                self.assertRaises(urllib.error.URLError, self.tool.web_open, None, 1)
            self.assertEqual(asked, wanted)

    def test_selftest_notices_a_key_that_stays(self):
        real = self.tool.lend

        def lend(name, value):
            self.addCleanup(real(name, value))
            return lambda: None

        self.tool.lend = lend
        with contextlib.redirect_stdout(io.StringIO()) as said:
            good = self.tool.selftest()
        self.assertEqual(good, (3, 4))
        self.assertIn("PROBLEM", said.getvalue())


class Scripts(Practice):
    def test_finding(self):
        self.doc("a.py", "import os\nk = os.environ['OPENAI_API_KEY']\nh = os.environ['HOME']\n")
        self.doc("b.py", "from anthropic import Anthropic\n")
        self.doc("c d-e.py", "import os\nos.getenv( \"MY_TOKEN\" )\n")
        self.doc("plain.py", "import os\nprint(os.environ.get('HOME'))\n")
        self.doc("bad.py", "k = '%s'\nimport anthropic\n" % KEYS["GROQ_API_KEY"])
        self.doc("sub/f.py", "import os; os.environ.get('GH_TOKEN')\n")
        self.doc("one/two/three/deep.py", "import anthropic\n")
        self.doc("site-packages/lib.py", "import anthropic\n")
        self.doc(".hidden/x.py", "import anthropic\n")
        self.doc("notes.txt", "import anthropic\n")
        self.go("--back", "--find")
        self.assertEqual(self.rc, 0)
        self.assertIn("Scripts that use a key: 5. Other scripts: 1.", self.out)
        self.assertIn("Careful: bad.py has a key written in it", self.out)
        self.assertNotIn("deep.py", self.out)
        parts = self.opened()[0].split("#")[1].split("-")
        self.assertEqual(parts[:3], ["r", "3%2E1", "find"])
        self.assertEqual([[urllib.parse.unquote(x) for x in p.split(":")] for p in parts[3:]], [
            ["a.py", "OPENAI_API_KEY"], ["b.py", "ANTHROPIC_API_KEY"], ["bad.py", "ANTHROPIC_API_KEY", "written"],
            ["c d-e.py", "MY_TOKEN"], ["sub/f.py", "GH_TOKEN"]])
        self.assertEqual(self.reads(), 0)

    def test_finding_nothing_and_many(self):
        self.go("--back", "--find")
        self.assertTrue(self.opened()[0].endswith("#r-3%2E1-find"))
        self.setUp()
        for n in range(40):
            self.doc("script-with-a-long-name-%02d.py" % n, "import anthropic\n")
        self.go("--back", "--find")
        self.assertLess(len(self.opened()[0]), 1500)

    def test_saving(self):
        self.clip("import os\r\nprint(os.environ['GROQ_API_KEY'])\r\n")
        self.go("--back", "--save", "my script.py")
        self.assertEqual(self.read("my script.py"), "import os\nprint(os.environ['GROQ_API_KEY'])\n")
        self.assertTrue(self.opened()[0].endswith("#r-3%2E1-save-my%20script%2Epy:GROQ_API_KEY"))
        self.assertIn("2 lines", self.out)
        self.setUp()
        self.doc("x.py", "old = 1\n")
        self.clip("new = 1")
        self.go("--save", "x.py")
        self.assertEqual((self.read("x.py"), self.read("x.py.old")), ("new = 1\n", "old = 1\n"))

    def test_what_is_never_saved(self):
        for text, name, rc, words in (("k = '%s'" % KEYS["GROQ_API_KEY"], "x.py", 1, "has a key written in it"), ("def (", "x.py", 1, "not a working Python script (line 1)"),
                                      ("", "x.py", 1, "no copied code"), ("(key cleared by oprun)", "x.py", 1, "no copied code"),
                                      ("a = 1", "../x.py", 2, "give a name"), ("a = 1", "oprun.py", 2, "give a name"), ("a = 1", "x.txt", 2, "give a name"),
                                      ("a = 1", ".x.py", 2, "give a name"), ("a = 1", "a;b.py", 2, "give a name")):
            with self.subTest(text=text[:9], name=name):
                self.setUp()
                self.clip(text)
                self.go("--save", name)
                self.assertEqual(self.rc, rc, self.out)
                self.assertIn(words, self.out)
                self.assertEqual(os.listdir(self.docs), ["oprun.py"])


class Patterns(unittest.TestCase):
    def test_every_kind_of_key_is_spotted_in_text(self):
        module = load()
        for name, value in KEYS.items():
            if name in ("MISTRAL_API_KEY", "DEEPGRAM_API_KEY"):
                continue  # nothing marks these as keys
            for around in ("%s", "key = '%s'", "KEY=%s\n", "Bearer %s,", "(%s)"):
                self.assertEqual(module.KEYISH.search(around % value).group(), value, name)
            self.assertEqual(module.whose(value), name)
            self.assertNotEqual(module.whose(value[:9]), name)  # half a key is nobody's
        for text in ("sk-ant", "risk-assessment-of-the-very-long-kind-of-thing", "re_compile", "https://github.com/a/b",
                     "sha256 " + HEX * 4, "task_0123456789abcdef0123456789abcdef0123456789", RESEND[:12], "AIza", "ask-proj-" + "a" * 40):
            self.assertIsNone(module.KEYISH.search(text), text)

    def test_services_are_filled_in(self):
        for name, service in load().SERVICES.items():
            self.assertRegex(name, r"\A[A-Z_]+\Z")
            self.assertTrue(service.address.startswith("https://") and service.page.startswith("https://"))
            self.assertGreater(service.shortest, 9)


if __name__ == "__main__":
    unittest.main()
