"""Tests for claudekey.py. Run: python3 tests/test_claudekey.py [path-to-claudekey.py]

Every network call goes to practice servers started here on 127.0.0.1.
"""
import importlib.util
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.abspath(os.environ.get("CLAUDEKEY_TOOL") or os.path.join(HERE, "..", "claudekey.py"))

spec = importlib.util.spec_from_file_location("claudekey", TOOL)
ck = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ck)

GOOD = "sk-ant-api03-" + "TESTtest0123456789abcdefghijklmnopqrstuvwxyzABCDEFGH_-QQQQ"
GOOD2 = "sk-ant-api03-" + "OTHERother0123456789abcdefghijklmnopqrstuvwxyzABCD_-ZZZZ"


def serve(handler):
    server = HTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
    thread.daemon = True
    thread.start()
    return server, "http://127.0.0.1:%d" % server.server_address[1]


def closed_port_url():
    server = HTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
    port = server.server_address[1]
    server.server_close()
    return "http://127.0.0.1:%d" % port


class Sandbox(unittest.TestCase):
    """A throwaway home folder, a practice server, and fake clipboard tools."""

    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="ck-home-")
        self.bin = tempfile.mkdtemp(prefix="ck-bin-")
        self.clip = os.path.join(self.bin, "clipboard.txt")
        open(self.clip, "w").close()
        for name, body in (("pbpaste", 'cat "%s"' % self.clip), ("pbcopy", 'cat > "%s"' % self.clip)):
            path = os.path.join(self.bin, name)
            with open(path, "w") as stream:
                stream.write("#!/bin/sh\n%s\n" % body)
            os.chmod(path, 0o755)  # noqa: S103
        ck.PracticeHandler.seen = []
        self.server, self.root = ck.start_practice_server()
        self._env = dict(os.environ)
        os.environ["CLAUDEKEY_HOME"] = self.home
        os.environ["CLAUDEKEY_BASE_URL"] = self.root
        os.environ.pop(ck.ENV_NAME, None)
        os.environ.pop("CLAUDEKEY_MODEL", None)
        ck._secrets.clear()
        self.outputs = []

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        os.environ.clear()
        os.environ.update(self._env)
        shutil.rmtree(self.home, ignore_errors=True)
        shutil.rmtree(self.bin, ignore_errors=True)

    def set_clip(self, text):
        with open(self.clip, "w") as stream:
            stream.write(text)

    def get_clip(self):
        with open(self.clip) as stream:
            return stream.read()

    def run_tool(self, *args, stdin="", clipboard=True, root=None, extra=None):
        env = dict(os.environ)
        env["CLAUDEKEY_HOME"] = self.home
        env["CLAUDEKEY_BASE_URL"] = root or self.root
        env.pop(ck.ENV_NAME, None)
        base_path = "/usr/bin:/bin"
        env["PATH"] = (self.bin + ":" + base_path) if clipboard else base_path
        env.update(extra or {})
        done = subprocess.run([sys.executable, TOOL] + list(args), input=stdin, env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, timeout=120, check=False)
        self.outputs.append(done.stdout + done.stderr)
        self.assertEqual(done.stderr, "", "nothing should reach stderr: %r" % done.stderr[:300])
        return done.returncode, done.stdout

    def assert_key_never_shown(self, *keys):
        for text in self.outputs:
            for key in keys or (GOOD, GOOD2):
                self.assertNotIn(key, text)
                self.assertNotIn(key[10:40], text)

    def files_holding(self, key):
        found = []
        for folder, _, files in os.walk(self.home):
            for name in files:
                path = os.path.join(folder, name)
                with open(path, "rb") as stream:
                    if key.encode() in stream.read():
                        found.append(os.path.relpath(path, self.home))
        return sorted(found)

    def png(self, name="shot.png", padding=0):
        path = os.path.join(self.home, name)
        with open(path, "wb") as stream:
            stream.write(ck.tiny_png(padding=padding))
        return path


# ------------------------------------------------------------------ pure logic

class KeyText(unittest.TestCase):
    def test_clean_key_variants(self):
        cases = [GOOD, "  %s \n" % GOOD, "'%s'" % GOOD, '"%s"' % GOOD, "`%s`" % GOOD,
                 "export ANTHROPIC_API_KEY=%s" % GOOD, "ANTHROPIC_API_KEY=%s" % GOOD,
                 "ANTHROPIC_API_KEY = '%s'" % GOOD, "ANTHROPIC_API_KEY: %s" % GOOD,
                 "setenv ANTHROPIC_API_KEY %s" % GOOD, "\ufeff%s\u200b" % GOOD,
                 GOOD[:30] + "\n" + GOOD[30:], GOOD[:30] + "\r\n" + GOOD[30:60] + "\n" + GOOD[60:],
                 "my key is %s thanks" % GOOD, "Key:\n%s\n" % GOOD, "hello\n%s" % GOOD]
        for raw in cases:
            self.assertEqual(ck.clean_key(raw), GOOD, raw)

    def test_clean_key_empty_and_junk(self):
        self.assertEqual(ck.clean_key(None), "")
        self.assertEqual(ck.clean_key("   \n"), "")
        self.assertEqual(ck.clean_key("hello world"), "helloworld")
        two = "%s and %s" % (GOOD, GOOD2)
        self.assertFalse(ck.check_shape(ck.clean_key(two))[0])

    def test_check_shape(self):
        self.assertTrue(ck.check_shape(GOOD)[0])
        bad = ["", "hello", "sk-ant-short", GOOD.replace("api03", "admin01"), GOOD + " x",
               GOOD + "!", "sk-proj-" + "a" * 60, "sk-ant-" + "a" * 400, GOOD[3:]]
        for key in bad:
            ok, reason = ck.check_shape(key)
            self.assertFalse(ok, key)
            self.assertTrue(reason)
        self.assertIn("Admin", ck.check_shape(GOOD.replace("api03", "admin01"))[1])

    def test_looks_like_key(self):
        self.assertTrue(ck.looks_like_key(" %s\n" % GOOD))
        for text in ("", "hello", "https://example.com", "import os\nprint(1)\n" * 50):
            self.assertFalse(ck.looks_like_key(text))

    def test_redact_and_scrub(self):
        self.assertEqual(ck.redact(GOOD), "sk-ant-...QQQQ")
        self.assertEqual(ck.redact(""), "(none)")
        self.assertNotIn("short", ck.redact("short"))
        ck._secrets.clear()
        self.assertNotIn(GOOD, ck.scrub("x %s y" % GOOD))  # shaped like a key, even if unknown
        ck.remember_secret("weird-secret-value")
        self.assertNotIn("weird-secret-value", ck.scrub("a weird-secret-value b"))
        self.assertEqual(ck.scrub("plain words 123"), "plain words 123")
        ck._secrets.clear()


class Pictures(unittest.TestCase):
    def test_image_type(self):
        self.assertEqual(ck.image_type(ck.tiny_png()[:16]), "image/png")
        self.assertEqual(ck.image_type(b"\xff\xd8\xff\xe0\x00\x10JFIF"), "image/jpeg")
        self.assertEqual(ck.image_type(b"GIF89a" + b"\0" * 10), "image/gif")
        self.assertEqual(ck.image_type(b"RIFF\x24\0\0\0WEBPVP8 "), "image/webp")
        for junk in (b"", b"hello", b"%PDF-1.7", b"RIFF\0\0\0\0WAVEfmt "):
            self.assertEqual(ck.image_type(junk), "")

    def test_tiny_png_is_a_real_png(self):
        data = ck.tiny_png(3, 2)
        self.assertTrue(data.startswith(b"\x89PNG\r\n\x1a\n") and data.endswith(b"IEND\xaeB`\x82"))

    def test_load_image_problems(self):
        folder = tempfile.mkdtemp()
        try:
            def make(name, data):
                path = os.path.join(folder, name)
                with open(path, "wb") as stream:
                    stream.write(data)
                return path
            self.assertIn("cannot open", ck.load_image(os.path.join(folder, "nope.png"))[2])
            self.assertIn("empty", ck.load_image(make("e.png", b""))[2])
            self.assertIn("HEIC", ck.load_image(make("p.heic", b"\0\0\0\x18ftypheic" + b"\0" * 40))[2])
            self.assertIn("not a PNG", ck.load_image(make("t.png", b"just text"))[2])
            big = make("big.png", ck.tiny_png() + b"\0" * ck.MAX_IMAGE_BYTES)
            self.assertIn("limit is 5 MB", ck.load_image(big)[2])
            kind, data, problem = ck.load_image(make("ok.png", ck.tiny_png()))
            self.assertEqual((kind, problem), ("image/png", ""))
            self.assertEqual(data, ck.tiny_png())
            self.assertIn("cannot open", ck.load_image(folder)[2])
        finally:
            shutil.rmtree(folder)

    def test_phone_numbers(self):
        text = ("call (225) 555-0142 or 225.555.0199, +1 504 555 0101, 3375550123, "
                "again 225-555-0142. order 12345678901234, at 12:30, 2026-12-22, $1,234,567")
        self.assertEqual(ck.phone_numbers(text), ["225-555-0142", "225-555-0199", "504-555-0101", "337-555-0123"])
        self.assertEqual(ck.phone_numbers(""), [])
        self.assertEqual(ck.phone_numbers(None), [])


class Choices(unittest.TestCase):
    def setUp(self):
        self._forced = os.environ.pop("CLAUDEKEY_MODEL", None)

    def tearDown(self):
        if self._forced is not None:
            os.environ["CLAUDEKEY_MODEL"] = self._forced
        else:
            os.environ.pop("CLAUDEKEY_MODEL", None)

    def test_pick_model(self):
        img = {"image_input": {"supported": True}}
        models = [{"id": "opus-1", "line": "opus", "lifecycle": "active", "capabilities": img},
                  {"id": "haiku-old", "line": "haiku", "lifecycle": "retired", "capabilities": img},
                  {"id": "haiku-noimg", "line": "haiku", "lifecycle": "active",
                   "capabilities": {"image_input": {"supported": False}}},
                  {"id": "sonnet-1", "line": "sonnet", "lifecycle": "active", "capabilities": img},
                  {"id": "claude-haiku-9", "lifecycle": "active", "capabilities": img}]
        self.assertEqual(ck.pick_model(models), "claude-haiku-9")
        self.assertEqual(ck.pick_model(models, need_images=False), "haiku-noimg")
        self.assertEqual(ck.pick_model(models[:4]), "sonnet-1")
        self.assertEqual(ck.pick_model(models[:2]), "opus-1")
        self.assertEqual(ck.pick_model([]), "")
        self.assertEqual(ck.pick_model([{"id": "bare"}]), "bare")
        self.assertEqual(ck.pick_model([{"id": "x", "lifecycle": "deprecated"}]), "")
        os.environ["CLAUDEKEY_MODEL"] = "my-choice"
        self.assertEqual(ck.pick_model(models), "my-choice")

    def test_verdicts(self):
        def reply(status, kind=""):
            return {"status": status, "kind": kind, "data": None, "note": ""}
        table = {(200, ""): "valid", (401, "authentication_error"): "bad_key", (403, "permission_error"): "no_permission",
                 (402, "billing_error"): "billing", (429, "rate_limit_error"): "busy",
                 (400, "invalid_request_error"): "rejected", (500, "api_error"): "service_down",
                 (529, "overloaded_error"): "service_down", (504, "timeout_error"): "service_down",
                 (0, "offline"): "offline", (0, "timeout"): "timeout", (0, "tls"): "tls",
                 (302, "redirect"): "unexpected", (200, "garbled"): "unexpected", (404, "not_found_error"): "unexpected",
                 (0, "refused"): "unexpected"}
        for (status, kind), want in table.items():
            self.assertEqual(ck.verdict_of(reply(status, kind)), want, (status, kind))
            self.assertIn(want, ck.VERDICTS)
        for name in ck.KEY_IS_REAL:
            self.assertIn(name, ck.VERDICTS)

    def test_reply_helpers(self):
        data = {"content": [{"type": "text", "text": "a"}, {"type": "tool_use"}, {"type": "text", "text": "b"}],
                "usage": {"input_tokens": 5, "output_tokens": 2}}
        self.assertEqual(ck.reply_text(data), "ab")
        self.assertEqual(ck.reply_text(None), "")
        self.assertEqual(ck.usage_line(data), "5 tokens in, 2 out")
        self.assertEqual(ck.usage_line({}), "? tokens in, ? out")


class Addresses(unittest.TestCase):
    def setUp(self):
        self._old = os.environ.get("CLAUDEKEY_BASE_URL")

    def tearDown(self):
        if self._old is None:
            os.environ.pop("CLAUDEKEY_BASE_URL", None)
        else:
            os.environ["CLAUDEKEY_BASE_URL"] = self._old

    def test_only_this_device_can_stand_in(self):
        for ok in ("http://127.0.0.1:9", "http://localhost:8080/", "http://[::1]:5"):
            os.environ["CLAUDEKEY_BASE_URL"] = ok
            self.assertEqual(ck.base_url(), ok.rstrip("/"))
        for evil in ("http://evil.example", "https://evil.example", "http://127.0.0.1.evil.example",
                     "http://localhost@evil.example", "http://evil.example/127.0.0.1", "ftp://x", "nonsense", ""):
            os.environ["CLAUDEKEY_BASE_URL"] = evil
            self.assertEqual(ck.base_url(), ck.API_HOST, evil)

    def test_plain_http_to_the_internet_is_refused(self):
        reply = ck.api_call("GET", "/v1/models", GOOD, root="http://example.com")
        self.assertEqual((reply["status"], reply["kind"]), (0, "refused"))


# ------------------------------------------------------------------ files

class ProfileFile(Sandbox):
    def read(self):
        with open(ck.profile_path(), "rb") as stream:
            return stream.read().decode()

    def write(self, text):
        with open(ck.profile_path(), "wb") as stream:
            stream.write(text.encode())

    def test_new_file(self):
        self.assertEqual(ck.profile_status(GOOD), ("missing", 0))
        ck.profile_set(GOOD)
        self.assertEqual(self.read(), "%s\nexport ANTHROPIC_API_KEY=%s\n%s\n" % (ck.BLOCK_START, GOOD, ck.BLOCK_END))
        self.assertEqual(ck.profile_status(GOOD), ("ok", 0))
        self.assertFalse(os.path.exists(ck.profile_path() + ".before-claudekey"))

    def test_every_line_is_one_a_shell_command(self):
        ck.profile_set(GOOD)
        for line in self.read().split("\n"):
            if line and not line.startswith("#"):
                self.assertRegex(line, r"^export ANTHROPIC_API_KEY=[A-Za-z0-9_\-]+$")
        self.assertNotIn("\r", self.read())

    def test_keeps_other_lines_and_is_repeatable(self):
        for original in ("alias ll='ls -l'\nexport PATH=$PATH:~/Documents/bin\n", "alias a=b", "alias a=b\r\nalias c=d\r\n",
                         "alias a=b\n\n\n"):
            self.write(original)
            for _ in range(3):
                ck.profile_set(GOOD)
            text = self.read()
            self.assertEqual(text.count("export ANTHROPIC_API_KEY="), 1)
            self.assertEqual(text.count(ck.BLOCK_START), 1)
            kept = original.replace("\r\n", "\n").rstrip("\n")
            self.assertTrue(text.startswith(kept + "\n" + ck.BLOCK_START), repr(text))
            self.assertTrue(ck.profile_remove())
            self.assertEqual(self.read(), kept + "\n")
            self.assertFalse(ck.profile_remove())
            os.remove(ck.profile_path() + ".before-claudekey")

    def test_new_key_replaces_old(self):
        ck.profile_set(GOOD)
        self.assertEqual(ck.profile_status(GOOD2)[0], "different")
        ck.profile_set(GOOD2)
        self.assertNotIn(GOOD, self.read())
        self.assertEqual(ck.profile_status(GOOD2), ("ok", 0))

    def test_backup_holds_no_key(self):
        self.write("alias a=b\n")
        ck.profile_set(GOOD)
        backup = ck.profile_path() + ".before-claudekey"
        with open(backup) as stream:
            self.assertEqual(stream.read(), "alias a=b\n")
        os.remove(backup)
        ck.profile_set(GOOD2)
        with open(backup) as stream:
            self.assertEqual(stream.read(), "alias a=b\n")

    def test_counts_other_lines_that_set_it(self):
        self.write("export ANTHROPIC_API_KEY=old\nsetenv ANTHROPIC_API_KEY older\n# export ANTHROPIC_API_KEY=x\n"
                   "export ANTHROPIC_API_KEY_BACKUP=y\n")
        ck.profile_set(GOOD)
        self.assertEqual(ck.profile_status(GOOD), ("ok", 2))
        ck.profile_remove()
        self.assertEqual(ck.profile_status(GOOD), ("missing", 2))

    def test_remove_deletes_file_it_created(self):
        ck.profile_set(GOOD)
        self.assertTrue(ck.profile_remove())
        self.assertFalse(os.path.exists(ck.profile_path()))

    def test_save_and_load_key_private(self):
        ck.save_key(GOOD)
        self.assertEqual(ck.load_saved_key(), GOOD)
        self.assertEqual(stat.S_IMODE(os.stat(ck.key_path()).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(ck.key_dir()).st_mode), 0o700)
        self.assertEqual(os.environ[ck.ENV_NAME], GOOD)
        self.assertEqual(ck.find_key(), (GOOD, "saved file"))
        os.remove(ck.key_path())
        self.assertEqual(ck.find_key(), (GOOD, "environment"))
        del os.environ[ck.ENV_NAME]
        self.assertEqual(ck.find_key(), ("", "nowhere"))

    def test_no_stray_temp_files(self):
        ck.save_key(GOOD)
        ck.profile_set(GOOD)
        leftovers = [n for _, _, files in os.walk(self.home) for n in files if n.startswith(".tmp-claudekey")]
        self.assertEqual(leftovers, [])


# ------------------------------------------------------------------ network

class Recorder(BaseHTTPRequestHandler):
    hits = []
    plan = []

    def log_message(self, *args):
        pass

    def _answer(self):
        cls = type(self)
        length = int(self.headers.get("content-length") or 0)
        body = self.rfile.read(length) if length else b""
        cls.hits.append({"method": self.command, "path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()},
                         "body": body})
        step = cls.plan.pop(0) if len(cls.plan) > 1 else cls.plan[0]
        status, headers, payload, delay = step
        if delay:
            time.sleep(delay)
        raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        try:
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name, value)
            self.send_header("content-length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        except OSError:
            pass

    do_GET = _answer
    do_POST = _answer


class Network(unittest.TestCase):
    def setUp(self):
        Recorder.hits, Recorder.plan = [], []
        self.server, self.root = serve(Recorder)
        ck._secrets.clear()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def test_request_shape(self):
        Recorder.plan = [(200, {}, {"data": [{"id": "m1"}]}, 0)]
        result = ck.verify_key(GOOD, root=self.root)
        self.assertEqual(result["verdict"], "valid")
        self.assertEqual([m["id"] for m in result["models"]], ["m1"])
        hit = Recorder.hits[0]
        self.assertEqual((hit["method"], hit["path"]), ("GET", "/v1/models?limit=100"))
        self.assertEqual(hit["headers"]["x-api-key"], GOOD)
        self.assertEqual(hit["headers"]["anthropic-version"], ck.API_VERSION)
        self.assertNotIn("authorization", hit["headers"])
        self.assertNotIn("content-type", hit["headers"])
        ck.api_call("POST", "/v1/messages", GOOD, {"a": 1}, root=self.root)
        post = Recorder.hits[1]
        self.assertEqual(post["headers"]["content-type"], "application/json")
        self.assertEqual(json.loads(post["body"]), {"a": 1})

    def test_redirect_never_carries_the_key_onward(self):
        Recorder2 = type("Recorder2", (Recorder,), {"hits": [], "plan": [(200, {}, {"data": []}, 0)]})
        other, other_root = serve(Recorder2)
        try:
            for code in (301, 302, 303, 307, 308):
                Recorder.plan = [(code, {"location": other_root + "/v1/models"}, b"", 0)]
                result = ck.verify_key(GOOD, root=self.root)
                self.assertEqual(result["verdict"], "unexpected", code)
                self.assertEqual(result["kind"], "redirect")
            self.assertEqual(Recorder2.hits, [])
        finally:
            other.shutdown()
            other.server_close()

    def test_garbled_replies(self):
        for payload in (b"<html>captive portal</html>", b"", b"[1, 2]", b"\xff\xfe", b'"text"'):
            Recorder.plan = [(200, {}, payload, 0)]
            result = ck.verify_key(GOOD, root=self.root)
            self.assertEqual(result["verdict"], "unexpected", payload)
            self.assertEqual(result["models"], [])

    def test_valid_with_odd_model_lists(self):
        for payload in ({"data": None}, {}, {"data": [1, "x", {"no_id": 1}, {"id": "ok"}]}):
            Recorder.plan = [(200, {}, payload, 0)]
            result = ck.verify_key(GOOD, root=self.root)
            self.assertEqual(result["verdict"], "valid")
            self.assertLessEqual(len(result["models"]), 1)

    def test_error_bodies(self):
        Recorder.plan = [(401, {}, {"type": "error", "error": {"type": "authentication_error", "message": "invalid x-api-key"}}, 0)]
        result = ck.verify_key(GOOD, root=self.root)
        self.assertEqual((result["verdict"], result["kind"], result["note"]), ("bad_key", "authentication_error", "invalid x-api-key"))
        Recorder.plan = [(401, {}, b"not json", 0)]
        self.assertEqual(ck.verify_key(GOOD, root=self.root)["verdict"], "bad_key")
        Recorder.plan = [(400, {}, {"type": "error", "error": {"type": "invalid_request_error", "message": "spend limit"}}, 0)]
        self.assertEqual(ck.verify_key(GOOD, root=self.root)["verdict"], "rejected")

    def test_error_note_cannot_leak_a_key(self):
        Recorder.plan = [(401, {}, {"type": "error", "error": {"type": "authentication_error", "message": "bad key " + GOOD}}, 0)]
        result = ck.verify_key(GOOD, root=self.root)
        self.assertNotIn(GOOD, ck.scrub(result["note"]))

    def test_busy_then_fine(self):
        busy = (529, {}, {"type": "error", "error": {"type": "overloaded_error", "message": "x"}}, 0)
        Recorder.plan = [busy, busy, (200, {}, {"data": []}, 0)]
        reply = ck.api_call_patiently("GET", "/v1/models", GOOD, root=self.root, waits=(0.01, 0.01))
        self.assertEqual(reply["status"], 200)
        self.assertEqual(len(Recorder.hits), 3)

    def test_busy_gives_up_after_three(self):
        Recorder.plan = [(503, {}, b"", 0)]
        reply = ck.api_call_patiently("GET", "/v1/models", GOOD, root=self.root, waits=(0.01, 0.01))
        self.assertEqual(reply["status"], 503)
        self.assertEqual(len(Recorder.hits), 3)
        self.assertEqual(ck.verdict_of(reply), "service_down")

    def test_no_retry_on_a_refused_key(self):
        Recorder.plan = [(401, {}, b"{}", 0)]
        ck.api_call_patiently("GET", "/v1/models", GOOD, root=self.root, waits=(0.01, 0.01))
        self.assertEqual(len(Recorder.hits), 1)

    def test_timeout(self):
        Recorder.plan = [(200, {}, {"data": []}, 2.5)]
        started = time.time()
        reply = ck.api_call("GET", "/v1/models", GOOD, root=self.root, timeout=1)
        self.assertEqual((reply["status"], reply["kind"]), (0, "timeout"))
        self.assertLess(time.time() - started, 2.4)

    def test_offline(self):
        reply = ck.api_call("GET", "/v1/models", GOOD, root=closed_port_url(), timeout=5)
        self.assertEqual((reply["status"], reply["kind"]), (0, "offline"))
        self.assertEqual(ck.verdict_of(reply), "offline")


class Reading(Sandbox):
    def test_plain_and_chat(self):
        path = self.png()
        text, note, problem = ck.read_image(GOOD, "m", path)
        self.assertEqual((text, problem), ("Hey there\nCall me at (225) 555-0142", ""))
        self.assertEqual(note, "12 tokens in, 3 out")
        text, _, problem = ck.read_image(GOOD, "m", path, chat=True)
        self.assertEqual((text, problem), (ck.PRACTICE_CHAT, ""))

    def test_every_picture_type_is_labelled_right(self):
        samples = {"a.jpg": b"\xff\xd8\xff\xe0\x00\x10JFIF" + b"\0" * 20, "a.gif": b"GIF89a" + b"\0" * 20,
                   "a.webp": b"RIFF\x24\0\0\0WEBPVP8 " + b"\0" * 20, "wrong-name.txt": ck.tiny_png()}
        for name, data in samples.items():
            path = os.path.join(self.home, name)
            with open(path, "wb") as stream:
                stream.write(data)
            text, _, problem = ck.read_image(GOOD, "m", path)
            self.assertEqual(problem, "", name)  # the practice server rejects a wrong media_type
            self.assertTrue(text)

    def test_cut_off_is_reported(self):
        _, note, problem = ck.read_image(GOOD, "m", self.png(padding=6000))
        self.assertEqual(problem, "")
        self.assertIn("CUT OFF", note)

    def test_failures_are_explained(self):
        path = self.png()
        self.assertIn("NOT ACCEPTED", ck.read_image(GOOD + "BADKEY", "m", path)[2])
        self.assertIn("billing", ck.read_image(GOOD + "BILLING", "m", path)[2])
        self.assertIn("practice invalid_request_error", ck.read_image(GOOD + "SPENT", "m", path)[2])
        self.assertIn("no connection", ck.read_image(GOOD, "m", path, root=closed_port_url())[2])
        self.assertIn("cannot open", ck.read_image(GOOD, "m", path + ".missing")[2])
        self.assertEqual(len([s for s in ck.PracticeHandler.seen if s[1] == "/v1/messages"]), 3)


# ------------------------------------------------------------------ whole program

class Program(Sandbox):
    def test_help_version_unknown(self):
        code, out = self.run_tool("--help")
        self.assertEqual(code, 0)
        self.assertIn("python3 claudekey.py", out)
        for word in ("check", "test", "read", "selftest", "forget", "--stdin"):
            self.assertIn(word, out)
        self.assertEqual(self.run_tool("--version"), (0, "claudekey %s\n" % ck.VERSION))
        code, out = self.run_tool("nonsense")
        self.assertEqual(code, 2)
        self.assertIn("Unknown command", out)

    def test_key_on_command_line_is_refused_and_not_echoed(self):
        for args in ((GOOD,), ("setup", GOOD), ("--key=" + GOOD,)):
            code, out = self.run_tool(*args)
            self.assertEqual(code, 2)
            self.assertIn("history", out)
        self.assert_key_never_shown()
        self.assertEqual(self.files_holding(GOOD), [])
        self.assertEqual(ck.PracticeHandler.seen, [])

    def test_setup_from_clipboard(self):
        self.set_clip(GOOD + "\n")
        code, out = self.run_tool()
        self.assertEqual(code, 0, out)
        self.assertIn("VALID", out)
        self.assertIn("sk-ant-...QQQQ", out)
        self.assertIn("Clipboard cleared", out)
        self.assertNotIn("type: clear", out)
        self.assertEqual(self.get_clip(), "")
        self.assertEqual(self.files_holding(GOOD), [".claudekey/key", ".profile"])
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(self.home, ".claudekey", "key")).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(self.home, ".profile")).st_mode), 0o600)
        self.assert_key_never_shown()
        self.assertEqual([s[1] for s in ck.PracticeHandler.seen], ["/v1/models"])

    def test_setup_again_rechecks_saved_key(self):
        self.set_clip(GOOD)
        self.run_tool()
        code, out = self.run_tool()
        self.assertEqual(code, 0)
        self.assertIn("Re-checking the key already here", out)
        self.assertEqual(self.files_holding(GOOD), [".claudekey/key", ".profile"])
        self.assert_key_never_shown()

    def test_setup_replaces_key(self):
        self.set_clip(GOOD)
        self.run_tool()
        self.set_clip(GOOD2)
        code, out = self.run_tool()
        self.assertEqual(code, 0)
        self.assertIn("ZZZZ", out)
        self.assertEqual(self.files_holding(GOOD), [])
        self.assertEqual(self.files_holding(GOOD2), [".claudekey/key", ".profile"])

    def test_setup_refused_key_saves_nothing(self):
        self.set_clip(GOOD + "BADKEY")
        code, out = self.run_tool()
        self.assertEqual(code, 1)
        self.assertIn("NOT ACCEPTED", out)
        self.assertIn("Nothing was saved", out)
        self.assertEqual(os.listdir(self.home), [])
        self.assertEqual(self.get_clip(), GOOD + "BADKEY")
        self.assert_key_never_shown(GOOD + "BADKEY")

    def test_setup_refused_key_is_never_saved_even_when_forced(self):
        self.set_clip(GOOD + "BADKEY")
        code, out = self.run_tool("--save-anyway")
        self.assertEqual(code, 1)
        self.assertIn("Nothing was saved", out)
        self.assertEqual(os.listdir(self.home), [])

    def test_setup_refused_new_key_keeps_working_old_key(self):
        self.set_clip(GOOD)
        self.run_tool()
        self.set_clip(GOOD2 + "BADKEY")
        code, _ = self.run_tool()
        self.assertEqual(code, 1)
        self.assertEqual(self.files_holding(GOOD), [".claudekey/key", ".profile"])

    def test_setup_real_but_limited_keys_are_saved(self):
        for marker, words in (("BILLING", "billing problem"), ("RATELIM", "rate limited"), ("NOPERM", "not allowed")):
            self.set_clip(GOOD + marker)
            code, out = self.run_tool()
            self.assertEqual(code, 0, out)
            self.assertIn(words, out)
            self.assertEqual(self.files_holding(GOOD + marker), [".claudekey/key", ".profile"])

    def test_setup_offline(self):
        self.set_clip(GOOD)
        dead = closed_port_url()
        code, out = self.run_tool(root=dead)
        self.assertEqual(code, 1)
        self.assertIn("COULD NOT CHECK", out)
        self.assertEqual(os.listdir(self.home), [])
        code, out = self.run_tool("--save-anyway", root=dead)
        self.assertEqual(code, 0)
        self.assertEqual(self.files_holding(GOOD), [".claudekey/key", ".profile"])

    def test_setup_spend_limit_shows_server_words(self):
        self.set_clip(GOOD + "SPENT")
        code, out = self.run_tool()
        self.assertEqual(code, 1)
        self.assertIn("practice invalid_request_error", out)
        self.assertEqual(os.listdir(self.home), [])

    def test_setup_without_clipboard_tools(self):
        code, out = self.run_tool(clipboard=False)
        self.assertEqual(code, 1)
        self.assertIn("pbpaste | python3 claudekey.py --stdin", out)
        self.assertIn("nothing was entered", out)
        code, out = self.run_tool("--stdin", stdin=GOOD + "\n", clipboard=False)
        self.assertEqual(code, 0, out)
        self.assertIn("copy something else", out.lower())
        self.assertEqual(self.files_holding(GOOD), [".claudekey/key", ".profile"])
        self.assert_key_never_shown()

    def test_setup_typed_when_clipboard_has_other_text(self):
        self.set_clip("just a grocery list")
        code, out = self.run_tool(stdin="  export ANTHROPIC_API_KEY='%s'\n" % GOOD)
        self.assertEqual(code, 0, out)
        self.assertIn("No key on the clipboard", out)
        self.assertIn("Or enter it now", out)
        self.assertIn("type: clear", out)
        self.assertEqual(self.get_clip(), "")
        self.assert_key_never_shown()

    def test_setup_type_flag_ignores_clipboard(self):
        self.set_clip(GOOD2)
        code, out = self.run_tool("--type", stdin=GOOD + "\n")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.files_holding(GOOD), [".claudekey/key", ".profile"])
        self.assertEqual(self.files_holding(GOOD2), [])

    def test_setup_bad_shapes(self):
        for typed in ("", "\n", "hello\n", "sk-ant-short\n", GOOD.replace("api03", "admin01") + "\n", "sk-proj-" + "a" * 60 + "\n"):
            code, out = self.run_tool("--type", stdin=typed)
            self.assertEqual(code, 1, typed)
            self.assertIn("Nothing was saved", out)
        self.assertEqual(os.listdir(self.home), [])
        self.assertEqual(ck.PracticeHandler.seen, [])

    def test_setup_notes_older_profile_lines(self):
        with open(os.path.join(self.home, ".profile"), "w") as stream:
            stream.write("export ANTHROPIC_API_KEY=%s\nalias a=b\n" % GOOD2)
        self.set_clip(GOOD)
        code, out = self.run_tool()
        self.assertEqual(code, 0)
        self.assertIn("1 older line(s)", out)
        with open(os.path.join(self.home, ".profile")) as stream:
            text = stream.read()
        self.assertTrue(text.rstrip().endswith(ck.BLOCK_END))
        self.assertIn("alias a=b", text)
        self.assert_key_never_shown()

    def test_check_all_good_and_report(self):
        self.set_clip(GOOD)
        self.run_tool()
        code, out = self.run_tool("check", extra={ck.ENV_NAME: GOOD})
        self.assertEqual(code, 0, out)
        for words in ("RESULT: ALL GOOD", "live check: VALID", "is set and matches", "for screenshots: claude-haiku-practice",
                      "sk-ant-...QQQQ", "start-up file (.profile): ok"):
            self.assertIn(words, out)
        with open(os.path.join(self.home, "claudekey_report.txt")) as stream:
            report = stream.read()
        self.assertIn("RESULT: ALL GOOD", report)
        self.assertNotIn(GOOD, report)
        self.assertEqual(self.files_holding(GOOD), [".claudekey/key", ".profile"])
        self.assert_key_never_shown()

    def test_check_copy(self):
        self.set_clip(GOOD)
        self.run_tool()
        code, out = self.run_tool("check", "--copy")
        self.assertEqual(code, 0)
        self.assertIn("Copied", out)
        self.assertIn("RESULT: ALL GOOD", self.get_clip())
        self.assertNotIn(GOOD, self.get_clip())

    def test_check_finds_problems(self):
        code, out = self.run_tool("check")
        self.assertEqual(code, 1)
        self.assertIn("key: NONE", out)
        self.assertIn("1 PROBLEM(S)", out)
        self.set_clip(GOOD)
        self.run_tool()
        code, out = self.run_tool("check", extra={ck.ENV_NAME: GOOD2})
        self.assertEqual(code, 1)
        self.assertIn("DIFFERENT key (sk-ant-...ZZZZ)", out)
        ck_profile = os.path.join(self.home, ".profile")
        os.remove(ck_profile)
        code, out = self.run_tool("check")
        self.assertEqual(code, 1)
        self.assertIn("MISSING", out)
        code, out = self.run_tool("check", root=closed_port_url())
        self.assertEqual(code, 1)
        self.assertIn("COULD NOT CHECK", out)
        code, out = self.run_tool("check", "--offline", root=closed_port_url())
        self.assertNotIn("live check", out)
        self.assert_key_never_shown()

    def test_check_with_key_only_in_environment(self):
        code, out = self.run_tool("check", extra={ck.ENV_NAME: GOOD})
        self.assertEqual(code, 1)
        self.assertIn("from environment", out)
        self.assertIn("MISSING", out)
        self.assert_key_never_shown()

    def test_test_command(self):
        code, out = self.run_tool("test")
        self.assertEqual(code, 1)
        self.assertIn("No key on this device yet", out)
        self.set_clip(GOOD)
        self.run_tool()
        code, out = self.run_tool("test")
        self.assertEqual(code, 0, out)
        self.assertIn("Claude answered: OK", out)
        self.assertIn("claude-haiku-", out)
        sent = [s for s in ck.PracticeHandler.seen if s[1] == "/v1/messages"]
        self.assertEqual(len(sent), 1)

    def test_test_command_explains_billing(self):
        # models list works, messages are refused: a key with no credit behaves this way
        class NoCredit(ck.PracticeHandler):
            def do_POST(self):
                self._send(400, {"type": "error", "error": {"type": "invalid_request_error", "message": "credit balance is too low"}})
        server, root = ck.start_practice_server(NoCredit)
        try:
            self.set_clip(GOOD)
            self.run_tool(root=root)
            code, out = self.run_tool("test", root=root)
        finally:
            server.shutdown()
            server.server_close()
        self.assertEqual(code, 1)
        self.assertIn("credit balance is too low", out)
        self.assertIn("paid separately", out)
        self.assertFalse(os.path.exists(os.path.join(self.home, ".claudekey", "usage.json")), "a refused request is not counted")

    def test_read_command(self):
        self.set_clip(GOOD)
        self.run_tool()
        shot = self.png()
        code, out = self.run_tool("read", shot, "--chat")
        self.assertEqual(code, 0, out)
        self.assertIn("ME: Hey there", out)
        self.assertIn("PHONE NUMBER(S) IN THIS PICTURE: 225-555-0142", out)
        self.assertIn("To make a contact card, add: --name", out)
        with open(shot + ".txt") as stream:
            self.assertEqual(stream.read(), ck.PRACTICE_CHAT + "\n")
        os.remove(shot + ".txt")
        code, out = self.run_tool("ocr", shot, "--no-save")
        self.assertEqual(code, 0)
        self.assertIn("Hey there", out)
        self.assertFalse(os.path.exists(shot + ".txt"))
        code, out = self.run_tool("read")
        self.assertEqual(code, 2)
        code, out = self.run_tool("read", shot + ".nope", shot)
        self.assertEqual(code, 1)
        self.assertIn("Could not read it: cannot open", out)
        self.assertIn("Hey there", out)
        self.assert_key_never_shown()

    def test_read_without_key(self):
        code, out = self.run_tool("read", self.png())
        self.assertEqual(code, 1)
        self.assertIn("No key on this device yet", out)

    def test_forget(self):
        with open(os.path.join(self.home, ".profile"), "w") as stream:
            stream.write("alias a=b\n")
        self.set_clip(GOOD)
        self.run_tool()
        self.run_tool("check")
        code, out = self.run_tool("forget")
        self.assertEqual(code, 0)
        self.assertIn("saved key file", out)
        self.assertEqual(self.files_holding(GOOD), [])
        with open(os.path.join(self.home, ".profile")) as stream:
            self.assertEqual(stream.read(), "alias a=b\n")
        self.assertFalse(os.path.exists(os.path.join(self.home, ".claudekey")))
        self.assertFalse(os.path.exists(os.path.join(self.home, "claudekey_report.txt")))
        code, out = self.run_tool("forget")
        self.assertIn("nothing to remove", out)
        code, out = self.run_tool("check")
        self.assertEqual(code, 1)
        self.assertIn("key: NONE", out)

    def test_selftest_leaves_nothing_behind_and_touches_no_real_key(self):
        self.set_clip(GOOD)
        self.run_tool()
        before = sorted(os.listdir(self.home))
        code, out = self.run_tool("selftest", extra={ck.ENV_NAME: GOOD})
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"PRACTICE RUN: (\d\d) of \1 passed")
        self.assertNotIn("FAIL", out)
        self.assertEqual(sorted(os.listdir(self.home)), before)
        self.assertEqual(self.files_holding(GOOD), [".claudekey/key", ".profile"])
        self.assertEqual(len(ck.PracticeHandler.seen), 1)  # only the setup call reached this server

    def test_selftest_without_clipboard_or_writable_docs(self):
        code, out = self.run_tool("selftest", clipboard=False)
        self.assertEqual(code, 0, out)
        self.assertIn("you will type the key instead", out)

    def test_forced_model(self):
        self.set_clip(GOOD)
        self.run_tool()
        code, out = self.run_tool("test", extra={"CLAUDEKEY_MODEL": "my-model"})
        self.assertEqual(code, 0)
        self.assertIn("my-model", out)

    def test_documents_folder_is_used_when_present(self):
        fake_home = tempfile.mkdtemp(prefix="ck-realhome-")
        try:
            os.mkdir(os.path.join(fake_home, "Documents"))
            self.set_clip(GOOD)
            env = dict(os.environ, HOME=fake_home, PATH=self.bin + ":/usr/bin:/bin", CLAUDEKEY_BASE_URL=self.root)
            env.pop("CLAUDEKEY_HOME")
            done = subprocess.run([sys.executable, TOOL], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  universal_newlines=True, timeout=60, check=False)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertTrue(os.path.exists(os.path.join(fake_home, "Documents", ".claudekey", "key")))
            self.assertTrue(os.path.exists(os.path.join(fake_home, "Documents", ".profile")))
            self.assertEqual(sorted(os.listdir(fake_home)), ["Documents"])
        finally:
            shutil.rmtree(fake_home)


class Extras(Sandbox):
    """Version 1.1: joining, newest picture, contact cards, usage, monthly limit, key age, cleaner."""

    def ready(self):
        self.set_clip(GOOD)
        code, out = self.run_tool()
        self.assertEqual(code, 0, out)

    def usage(self):
        with open(os.path.join(self.home, ".claudekey", "usage.json")) as stream:
            return json.load(stream)[time.strftime("%Y-%m")]

    def test_numbers_by_side(self):
        text = "[Mon]\nME: text me 225-555-0199\nmore from me (504) 555-0101\nTHEM: ok mine is 225.555.0142\nand 3375550123\nME: got 225-555-0142"
        self.assertEqual(ck.numbers_by_side(text), (["225-555-0142", "337-555-0123"], ["225-555-0199", "504-555-0101"]))
        self.assertEqual(ck.numbers_by_side("Call 225-555-0142"), (["225-555-0142"], []))
        self.assertEqual(ck.numbers_by_side("them: 225-555-0142\nme: 225-555-0199"), (["225-555-0142"], ["225-555-0199"]))
        self.assertEqual(ck.numbers_by_side(text, skip=["(337) 555-0123", "+1 225 555 0199"]), (["225-555-0142"], ["504-555-0101"]))
        self.assertEqual(ck.numbers_by_side(""), ([], []))
        self.assertEqual(ck.numbers_by_side(None), ([], []))

    def test_vcard_text(self):
        card = ck.vcard("Anna; B, C\\D\nE", ["225-555-0142", "337-555-0123"], "a note; x")
        self.assertEqual(card, "BEGIN:VCARD\r\nVERSION:3.0\r\nN:;Anna\\; B\\, C\\\\D E;;;\r\nFN:Anna\\; B\\, C\\\\D E\r\n"
                               "TEL;TYPE=CELL:+12255550142\r\nTEL;TYPE=CELL:+13375550123\r\nNOTE:a note\\; x\r\nEND:VCARD\r\n")
        self.assertNotIn("NOTE", ck.vcard("A", ["225-555-0142"]))
        self.assertEqual(ck.contact_name(" Anna ", " Facebook Dating "), "Anna Facebook Dating")
        self.assertEqual(ck.contact_name("Anna"), "Anna")
        self.assertEqual(ck.contact_name("", "Hinge"), "Hinge")

    def test_split_args(self):
        on, values, others, problem = ck.split_args(["a.png", "--chat", "--name", "Anna", "b.png", "--skip", "1", "--skip", "2"], ck.READ_FLAGS, ck.READ_VALUES)
        self.assertEqual((on, values, others, problem), ({"--chat"}, {"--name": ["Anna"], "--skip": ["1", "2"]}, ["a.png", "b.png"], ""))
        self.assertIn("needs a value", ck.split_args(["--name"], ck.READ_FLAGS, ck.READ_VALUES)[3])
        self.assertIn("needs a value", ck.split_args(["--name", "--chat"], ck.READ_FLAGS, ck.READ_VALUES)[3])
        self.assertIn("not an option", ck.split_args(["--chta"], ck.READ_FLAGS, ck.READ_VALUES)[3])

    def test_unknown_option_is_refused_before_any_paid_request(self):
        self.ready()
        code, out = self.run_tool("read", self.png(), "--chta")
        self.assertEqual(code, 2)
        self.assertIn("--chta is not an option here", out)
        code, out = self.run_tool("read", self.png(), "--name")
        self.assertEqual(code, 2)
        self.assertEqual([s for s in ck.PracticeHandler.seen if s[1] == "/v1/messages"], [])

    def test_contact_card(self):
        self.ready()
        shot = self.png()
        code, out = self.run_tool("read", shot, "--chat", "--name", "Anna", "--app", "Facebook Dating")
        self.assertEqual(code, 0, out)
        self.assertIn("CONTACT CARD saved: Anna Facebook Dating.vcf", out)
        with open(os.path.join(self.home, "Anna Facebook Dating.vcf"), "rb") as stream:
            card = stream.read()
        self.assertIn(b"FN:Anna Facebook Dating\r\nTEL;TYPE=CELL:+12255550142\r\nNOTE:", card)
        self.assertEqual(card.count(b"TEL;"), 1)
        self.assertTrue(card.endswith(b"END:VCARD\r\n"))

    def test_contact_card_leaves_out_your_own_number(self):
        self.ready()
        a, b = self.png("a.png"), self.png("b.png")
        code, out = self.run_tool("read", "--join", a, b, "--chat", "--name", "Anna", "--app", "Hinge")
        self.assertEqual(code, 0, out)
        self.assertIn("PHONE NUMBER(S) IN THIS PICTURE: 225-555-0142", out)
        self.assertIn("your own side also shows 225-555-0199", out)
        with open(os.path.join(self.home, "Anna Hinge.vcf"), "rb") as stream:
            card = stream.read()
        self.assertIn(b"+12255550142", card)
        self.assertNotIn(b"0199", card)

    def test_skip_number_and_no_card_without_a_number(self):
        self.ready()
        code, out = self.run_tool("read", self.png(), "--chat", "--name", "Anna", "--skip", "225-555-0142")
        self.assertEqual(code, 0, out)
        self.assertNotIn("PHONE NUMBER", out)
        self.assertNotIn("CONTACT CARD", out)
        self.assertEqual([n for n in os.listdir(self.home) if n.endswith(".vcf")], [])

    def test_contact_file_name_is_made_safe(self):
        self.ready()
        code, out = self.run_tool("read", self.png(), "--chat", "--name", "../An/na: <3", "--app", "x*y")
        self.assertEqual(code, 0, out)
        cards = [n for n in os.listdir(self.home) if n.endswith(".vcf")]
        self.assertEqual(len(cards), 1)
        self.assertRegex(cards[0], r"^[A-Za-z0-9 ._\-]+\.vcf$")
        self.assertNotIn("..", cards[0])

    def test_join(self):
        self.ready()
        a, b = self.png("a.png"), self.png("b.png")
        code, out = self.run_tool("read", a, b, "--join", "--chat")
        self.assertEqual(code, 0, out)
        self.assertIn("== 2 pictures as one text", out)
        self.assertIn("THEM: See you at 8", out)
        with open(a + ".joined.txt") as stream:
            self.assertEqual(stream.read(), ck.PRACTICE_JOINED + "\n")
        sent = [s for s in ck.PracticeHandler.seen if s[1] == "/v1/messages"]
        self.assertEqual(len(sent), 1)
        self.assertEqual(self.usage()["requests"], 1)
        code, out = self.run_tool("read", a, b, "--join")
        self.assertIn("Hey there\nSee you at 8", out)

    def test_join_problems(self):
        self.ready()
        a = self.png("a.png")
        code, out = self.run_tool("read", a, "--join")
        self.assertEqual(code, 2)
        self.assertIn("two or more", out)
        code, out = self.run_tool("read", a, a + ".missing", "--join")
        self.assertEqual(code, 1)
        self.assertIn("a.png.missing: cannot open", out)
        many = [self.png("p%d.png" % i) for i in range(ck.MAX_JOIN_PICTURES + 1)]
        code, out = self.run_tool("read", "--join", *many)
        self.assertEqual(code, 1)
        self.assertIn("join at most %d" % ck.MAX_JOIN_PICTURES, out)
        self.assertEqual([s for s in ck.PracticeHandler.seen if s[1] == "/v1/messages"], [])

    def test_join_size_limit(self):
        old = ck.MAX_JOIN_BYTES
        ck.MAX_JOIN_BYTES = 100
        try:
            problem = ck.read_pictures(GOOD, "m", [self.png("a.png"), self.png("b.png")])[2]
        finally:
            ck.MAX_JOIN_BYTES = old
        self.assertIn("join fewer", problem)

    def test_latest(self):
        self.ready()
        code, out = self.run_tool("read", "--latest")
        self.assertEqual(code, 1)
        self.assertIn("no picture in the a-Shell folder", out)
        old, new = self.png("old.png"), self.png("new.jpg.png")
        with open(os.path.join(self.home, "notes.txt"), "w") as stream:
            stream.write("x")
        os.mkdir(os.path.join(self.home, "folder.png"))
        past = time.time() - 500
        os.utime(old, (past, past))
        os.utime(new, (past + 100, past + 100))
        self.assertEqual(ck.newest_picture(), new)
        code, out = self.run_tool("read", "--latest", "--chat")
        self.assertEqual(code, 0, out)
        self.assertIn("== new.jpg.png", out)

    def test_picture_named_without_folder_is_found_in_the_a_shell_folder(self):
        self.ready()
        self.png("here.png")
        elsewhere = tempfile.mkdtemp()
        try:
            env = dict(os.environ, CLAUDEKEY_HOME=self.home, CLAUDEKEY_BASE_URL=self.root, PATH="/usr/bin:/bin")
            done = subprocess.run([sys.executable, TOOL, "read", "here.png"], cwd=elsewhere, env=env, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, universal_newlines=True, timeout=60, check=False)
        finally:
            shutil.rmtree(elsewhere)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("Hey there", done.stdout)

    def test_usage_and_cap_commands(self):
        code, out = self.run_tool("usage")
        self.assertEqual(code, 0)
        self.assertIn("0 paid requests, 0 tokens in, 0 out", out)
        self.assertIn("No monthly limit set", out)
        self.ready()
        self.run_tool("test")
        self.run_tool("read", self.png())
        self.assertEqual(self.usage(), {"requests": 2, "in": 24, "out": 6})
        code, out = self.run_tool("usage")
        self.assertIn("2 paid requests, 24 tokens in, 6 out", out)
        for bad in (("cap", "lots"), ("cap", "-5"), ("cap", "5", "6"), ("cap", "1.5")):
            self.assertEqual(self.run_tool(*bad)[0], 2, bad)
        code, out = self.run_tool("cap", "3")
        self.assertEqual(code, 0)
        self.assertIn("Monthly limit set: 3", out)
        code, out = self.run_tool("cap")
        self.assertIn("Your limit: 3 paid requests", out)
        code, out = self.run_tool("check", "--offline")
        self.assertIn("paid requests this month: 2 of your limit of 3", out)
        code, out = self.run_tool("cap", "off")
        self.assertIn("removed", out)
        self.assertFalse(os.path.exists(os.path.join(self.home, ".claudekey", "cap")))
        self.assertEqual(self.run_tool("cap", "off")[0], 0)

    def test_cap_warns_then_stops(self):
        self.ready()
        self.run_tool("cap", "5")
        shot = self.png()
        for count in (1, 2, 3):
            code, out = self.run_tool("read", shot, "--no-save")
            self.assertEqual(code, 0, count)
            self.assertNotIn("Heads up", out)
        code, out = self.run_tool("read", shot, "--no-save")
        self.assertIn("Heads up: 4 of this month's 5", out)
        code, out = self.run_tool("test")
        self.assertEqual(code, 0)
        self.assertIn("Heads up: 5 of this month's 5", out)
        before = len(ck.PracticeHandler.seen)
        code, out = self.run_tool("read", shot)
        self.assertEqual(code, 1)
        self.assertIn("limit of 5 paid requests is used up", out)
        self.assertIn("claudekey.py cap 10", out)
        code, out = self.run_tool("test")
        self.assertEqual(code, 1)
        self.assertIn("NOT SENT", out)
        self.assertIn("Reason: this month's limit", out)
        self.assertNotIn("Claude's servers said", out)
        self.assertEqual([s[1] for s in ck.PracticeHandler.seen[before:]].count("/v1/messages"), 0)
        self.assertEqual(self.usage()["requests"], 5)
        self.run_tool("cap", "off")
        self.assertEqual(self.run_tool("test")[0], 0)

    def test_failed_requests_are_not_counted(self):
        self.set_clip(GOOD + "BILLING")
        self.run_tool()
        code, out = self.run_tool("read", self.png())
        self.assertEqual(code, 1)
        self.assertIn("billing", out)
        self.assertFalse(os.path.exists(os.path.join(self.home, ".claudekey", "usage.json")))

    def test_usage_file_damage_is_survived(self):
        self.ready()
        path = os.path.join(self.home, ".claudekey", "usage.json")
        for junk in ("not json", "[1,2]", '{"%s": "x"}' % time.strftime("%Y-%m"), '{"%s": {"requests": "many", "in": -4}}' % time.strftime("%Y-%m")):
            with open(path, "w") as stream:
                stream.write(junk)
            self.assertEqual(ck.month_usage(), {"requests": 0, "in": 0, "out": 0}, junk)
            self.assertEqual(self.run_tool("test")[0], 0, junk)
            self.assertEqual(self.usage()["requests"], 1)
        with open(os.path.join(self.home, ".claudekey", "cap"), "w") as stream:
            stream.write("junk")
        self.assertEqual(ck.load_cap(), 0)

    def test_usage_keeps_twelve_months(self):
        self.ready()
        path = os.path.join(self.home, ".claudekey", "usage.json")
        with open(path, "w") as stream:
            json.dump({"20%02d-01" % y: {"requests": 1, "in": 1, "out": 1} for y in range(1, 20)}, stream)
        self.run_tool("test")
        with open(path) as stream:
            table = json.load(stream)
        self.assertEqual(len(table), 12)
        self.assertIn(time.strftime("%Y-%m"), table)

    def test_key_age_in_check(self):
        self.ready()
        code, out = self.run_tool("check", "--offline")
        self.assertEqual(code, 0)
        self.assertIn("key saved: 0 day(s) ago\n", out)
        old = time.time() - 100 * 86400
        os.utime(os.path.join(self.home, ".claudekey", "key"), (old, old))
        code, out = self.run_tool("check", "--offline")
        self.assertIn("key saved: 100 day(s) ago (over 90 days", out)
        self.assertIn("RESULT: ALL GOOD", out)

    def test_forget_removes_usage_and_limit(self):
        self.ready()
        self.run_tool("test")
        self.run_tool("cap", "9")
        self.run_tool("forget")
        self.assertFalse(os.path.exists(os.path.join(self.home, ".claudekey")))

    def test_plus_not_installed(self):
        self.ready()
        code, out = self.run_tool("read", self.png(), "--chat", "--plus")
        self.assertEqual(code, 0, out)
        self.assertIn("OCR Plus not run: it is not installed; its page is %s" % ck.PLUS_PAGE, out)
        code, out = self.run_tool("check", "--offline")
        self.assertIn("OCR Plus: not installed", out)

    def plant_plus(self, body, folder="ocrplus"):
        os.makedirs(os.path.join(self.home, folder), exist_ok=True)
        path = os.path.join(self.home, folder, "ocr_plus.py") if folder else os.path.join(self.home, "ocr_plus.py")
        with open(path, "w") as stream:
            stream.write(body)
        return path

    def test_plus_gets_sides_app_and_own_number(self):
        self.ready()
        self.plant_plus("import json, sys\na = sys.argv[1:]\nprint('ARGS', [x for x in a if not x.endswith('.json')])\n"
                        "words = json.load(open(a[a.index('--boxes') + 1]))['words']\n"
                        "for w in words:\n    print('LEFT' if w['x'] == 60 else ('RIGHT' if w['x'] + w['w'] == 1146 else 'MIDDLE'), w['text'])\n")
        code, out = self.run_tool("read", self.png(), "--chat", "--plus", "--app", "Hinge", "--skip", "225-555-0199", "--no-save")
        self.assertEqual(code, 0, out)
        self.assertIn("== OCR Plus report\nARGS ['--boxes', '--force', 'chat', '--app', 'Hinge', '--my-number', '225-555-0199']", out)
        self.assertIn("MIDDLE Today 9:41 AM\nRIGHT Hey there\nLEFT Call me at (225) 555-0142", out)
        self.assertEqual([n for n in os.listdir(self.home) if n.startswith(".tmp-claudekey")], [])
        code, out = self.run_tool("check", "--offline")
        self.assertIn("OCR Plus: found", out)

    def test_plus_plain_text_and_old_flag_and_other_folder(self):
        self.ready()
        self.plant_plus("import sys\nprint('GOT', sys.argv[1], open(sys.argv[2]).read().strip().upper())\n", folder="")
        code, out = self.run_tool("read", self.png(), "--clean")
        self.assertEqual(code, 0, out)
        self.assertIn("== OCR Plus report\nGOT --text HEY THERE\nCALL ME AT (225) 555-0142", out)

    def test_plus_failures_are_reported_not_fatal(self):
        self.ready()
        for body, words in (("raise ValueError('boom')\n", "it stopped with ValueError"), ("import sys\nsys.exit(3)\n", "it returned nothing"),
                            ("import sys\nprint('bad thing', file=sys.stderr)\n", "it returned nothing (bad thing)"), ("def broken(:\n", "it stopped with SyntaxError")):
            self.plant_plus(body)
            code, out = self.run_tool("read", self.png(), "--chat", "--plus")
            self.assertEqual(code, 0, out)
            self.assertIn("OCR Plus not run: %s." % words, out)
            self.assertIn("saved as shot.png.txt", out)

    def test_plus_in_process_leaves_argv_alone(self):
        self.plant_plus("import sys\nprint('ran')\nsys.exit(0)\n")
        before = list(sys.argv)
        report, problem = ck.run_plus("ME: hi\nTHEM: hello", "Hinge")
        self.assertEqual((report, problem), ("ran", ""))
        self.assertEqual(sys.argv, before)

    def test_plus_with_the_real_ocr_plus(self):
        real = os.environ.get("CLAUDEKEY_OCR_PLUS") or os.path.join(HERE, "..", "..", "ocr", "ocr_plus.py")
        if not os.path.isfile(real):
            self.skipTest("the real ocr_plus.py is not beside this copy; set CLAUDEKEY_OCR_PLUS")
        os.makedirs(os.path.join(self.home, "ocrplus"))
        shutil.copy(real, os.path.join(self.home, "ocrplus", "ocr_plus.py"))
        self.ready()
        a, b = self.png("a.png"), self.png("b.png")
        code, out = self.run_tool("read", a, b, "--join", "--chat", "--plus", "--app", "Hinge", "--no-save")
        self.assertEqual(code, 0, out)
        report = out.split("== OCR Plus report")[1]
        self.assertRegex(report, r"YOU\s+Hey there, text me at 225-555-0199")
        self.assertRegex(report, r"HER\s+Mine is \(225\) 555-0142")
        self.assertRegex(report, r"HER\s+See you at 8")
        self.assertIn("225-555-0142", report.split("Hinge")[0])
        self.assertNotIn("225-555-0199", report.split("(Hinge)")[0], "your own number is not alerted as hers")
        self.assertIn("(Hinge)", report)

    def test_transcript_boxes(self):
        words = ck.transcript_boxes("[Mon 9:41]\nME: one\nstill me\nTHEM: " + "long " * 80 + "\n\n[Tue]\nplain after note\nme: lower")["words"]
        self.assertEqual([w["text"][:10] for w in words], ["Mon 9:41", "one", "still me", "long long ", "Tue", "plain afte", "lower"])
        sides = ["L" if w["x"] == 60 else ("R" if abs(w["x"] + w["w"] - 1146) < 1e-6 else "M") for w in words]
        self.assertEqual(sides, ["M", "R", "R", "L", "M", "L", "R"])
        self.assertTrue(all(0 <= w["x"] and w["x"] + w["w"] <= 1206 for w in words))
        self.assertEqual([w["y"] for w in words], sorted(w["y"] for w in words))
        self.assertEqual(ck.transcript_boxes("")["words"], [])
        self.assertTrue(ck.has_sides(" them: hi"))
        self.assertFalse(ck.has_sides("Call them: later") or ck.has_sides(None))

    def test_drafts(self):
        self.ready()
        shot = self.png()
        code, out = self.run_tool("read", shot, "--chat", "--drafts", "--no-save")
        self.assertEqual(code, 0, out)
        self.assertIn("They sent a phone number, so no reply was drafted", out)
        self.assertNotIn("THREE REPLY DRAFTS", out)
        self.assertEqual(self.usage()["requests"], 1)
        code, out = self.run_tool("read", shot, "--chat", "--drafts", "--skip", "2255550142", "--no-save")
        self.assertEqual(code, 0, out)
        self.assertIn("THREE REPLY DRAFTS (nothing is sent; you paste the one you pick):\n1. Saturday works for me.\n2. Sounds fun, where?\n3. I am in. What time?", out)
        self.assertEqual(self.usage()["requests"], 3)
        code, out = self.run_tool("read", shot, "--drafts", "--skip", "2255550142", "--no-save")
        self.assertIn("Replies are only drafted for chats. Add --chat.", out)
        self.run_tool("cap", "5")
        code, out = self.run_tool("read", shot, "--chat", "--drafts", "--skip", "2255550142", "--no-save")
        self.assertEqual(code, 0)
        self.assertIn("No drafts: NOT SENT", out)
        self.assertEqual(self.usage()["requests"], 5)

    def test_pdf(self):
        self.ready()
        paper = os.path.join(self.home, "letter.PDF")
        with open(paper, "wb") as stream:
            stream.write(b"%PDF-1.7\n%%EOF\n")
        code, out = self.run_tool("read", paper)
        self.assertEqual(code, 0, out)
        self.assertIn("Page 1\nCall the office at (225) 555-0177", out)
        self.assertIn("PHONE NUMBER(S) IN THIS PICTURE: 225-555-0177", out)
        code, out = self.run_tool("read", paper, self.png(), "--join")
        self.assertEqual(code, 0, out)
        self.assertIn("Page 1", out)
        with open(paper, "wb") as stream:
            stream.write(b"not a pdf at all")
        code, out = self.run_tool("read", paper)
        self.assertEqual(code, 1)
        self.assertIn("it is not a PNG, JPEG, GIF or WebP picture or a PDF", out)

    def test_pdf_rules(self):
        self.assertTrue(ck.is_pdf(b"%PDF-1.4"))
        self.assertFalse(ck.is_pdf(b" %PDF-1.4") or ck.is_pdf(b""))
        old = ck.MAX_PDF_BYTES
        ck.MAX_PDF_BYTES = 50
        try:
            big = os.path.join(self.home, "big.pdf")
            with open(big, "wb") as stream:
                stream.write(b"%PDF-1.4" + b"x" * 100)
            self.assertIn("limit for a PDF is 20 MB", ck.load_image(big)[2])
        finally:
            ck.MAX_PDF_BYTES = old
        yes, no = {"supported": True}, {"supported": False}
        models = [{"id": "haiku-a", "capabilities": {"image_input": yes, "pdf_input": no}},
                  {"id": "sonnet-b", "capabilities": {"image_input": yes, "pdf_input": yes}}]
        self.assertEqual(ck.pick_model(models), "haiku-a")
        self.assertEqual(ck.pick_model(models, need_pdf=True), "sonnet-b")
        self.assertEqual(ck.pick_model(models[:1], need_pdf=True), "")
        kind, _, problem = ck.load_image(self.png())
        self.assertEqual((kind, problem), ("image/png", ""))

    def test_pdf_goes_as_a_document_block(self):
        Recorder.hits, Recorder.plan = [], [(200, {}, {"content": [{"type": "text", "text": "ok"}], "usage": {}}, 0)]
        server, root = serve(Recorder)
        try:
            paper = os.path.join(self.home, "p.pdf")
            with open(paper, "wb") as stream:
                stream.write(b"%PDF-1.7\n%%EOF\n")
            ck.read_pictures(GOOD, "m", [paper, self.png()], root=root)
        finally:
            server.shutdown()
            server.server_close()
        blocks = json.loads(Recorder.hits[0]["body"])["messages"][0]["content"]
        self.assertEqual([(b["type"], b.get("source", {}).get("media_type")) for b in blocks],
                         [("document", "application/pdf"), ("image", "image/png"), ("text", None)])
        self.assertEqual(json.loads(Recorder.hits[0]["body"])["max_tokens"], 4000)

    def test_rates_and_dollar_limit(self):
        self.ready()
        code, out = self.run_tool("rates")
        self.assertIn("No rates set", out)
        for bad in (("rates", "1"), ("rates", "a", "b"), ("rates", "1", "2", "3"), ("rates", "-1", "2"), ("rates", "nan", "1"), ("rates", "inf", "1")):
            self.assertEqual(self.run_tool(*bad)[0], 2, bad)
        code, out = self.run_tool("cap", "--dollars", "5")
        self.assertEqual(code, 1)
        self.assertIn("Set your prices first", out)
        code, out = self.run_tool("rates", "1000000", "0")
        self.assertEqual(code, 0)
        self.assertIn("Rates saved: $1e+06 in, $0 out", out)
        for bad in (("cap", "--dollars"), ("cap", "--dollars", "lots"), ("cap", "--dollars", "-3"), ("cap", "--dollars", "1", "2")):
            self.assertEqual(self.run_tool(*bad)[0], 2, bad)
        code, out = self.run_tool("cap", "--dollars", "30")
        self.assertIn("Monthly limit set: $30.00", out)
        shot = self.png()
        code, out = self.run_tool("read", shot, "--no-save")
        self.assertEqual(code, 0)
        self.assertNotIn("Heads up", out)
        code, out = self.run_tool("read", shot, "--no-save")
        self.assertIn("Heads up: about $24.00 of this month's $30.00 limit is used.", out)
        code, out = self.run_tool("usage")
        self.assertIn("About $24.0000 at your rates", out)
        self.assertIn("Your limit: $30.00 a month", out)
        code, out = self.run_tool("check", "--offline")
        self.assertIn("estimated cost this month: $24.0000 of your $30.00 limit", out)
        code, out = self.run_tool("read", shot, "--no-save")
        self.assertEqual(code, 0)
        code, out = self.run_tool("test")
        self.assertEqual(code, 1)
        self.assertIn("limit of $30.00 is used up (about $36.00 so far)", out)
        self.assertIn("cap --dollars 60", out)
        self.assertEqual(self.usage()["requests"], 3)
        code, out = self.run_tool("cap", "--dollars", "off")
        self.assertEqual(self.run_tool("test")[0], 0)
        self.run_tool("cap", "--dollars", "1")
        code, out = self.run_tool("rates", "off")
        self.assertIn("Rates removed", out)
        self.assertEqual(self.run_tool("test")[0], 0, "no rates means no dollar limit")
        self.assertEqual(sorted(os.listdir(os.path.join(self.home, ".claudekey"))), ["key", "usage.json"])
        code, out = self.run_tool("usage")
        self.assertIn("No prices set", out)

    def test_forget_clears_rates_limits_and_counts(self):
        self.ready()
        self.assertEqual(self.run_tool("rates", "1", "5")[0], 0)
        self.assertEqual(self.run_tool("cap", "--dollars", "5")[0], 0)
        self.assertEqual(self.run_tool("cap", "10")[0], 0)
        self.assertEqual(self.run_tool("test")[0], 0)
        self.assertEqual(sorted(os.listdir(os.path.join(self.home, ".claudekey"))), ["cap", "cap_dollars", "key", "rates.json", "usage.json"])
        self.assertEqual(self.run_tool("forget")[0], 0)
        self.assertFalse(os.path.exists(os.path.join(self.home, ".claudekey")))

    def test_rates_file_damage(self):
        os.makedirs(os.path.join(self.home, ".claudekey"))
        for junk in ("x", "[]", '{"in": "a", "out": 1}', '{"in": -1, "out": 1}', '{"in": 1}'):
            with open(os.path.join(self.home, ".claudekey", "rates.json"), "w") as stream:
                stream.write(junk)
            self.assertIsNone(ck.load_rates(), junk)
            self.assertIsNone(ck.month_dollars())
        with open(os.path.join(self.home, ".claudekey", "cap_dollars"), "w") as stream:
            stream.write("junk")
        self.assertEqual(ck.load_dollar_cap(), 0.0)

    def test_named_keys(self):
        code, out = self.run_tool("save-as", "work")
        self.assertEqual(code, 1)
        self.assertIn("No key on this device yet", out)
        code, out = self.run_tool("keys")
        self.assertIn("In use now: no key", out)
        self.ready()
        for bad in (("save-as",), ("save-as", "a b"), ("save-as", "../x"), ("save-as", "x" * 31), ("save-as", "a", "b"), ("use",), ("use", "../key")):
            self.assertEqual(self.run_tool(*bad)[0], 2, bad)
        code, out = self.run_tool("save-as", "work")
        self.assertEqual(code, 0)
        self.assertIn("under the name work", out)
        self.set_clip(GOOD2)
        self.run_tool()
        self.run_tool("save-as", "side-project_2")
        code, out = self.run_tool("keys")
        self.assertIn("In use now: sk-ant-...ZZZZ", out)
        self.assertIn("  side-project_2: sk-ant-...ZZZZ  (in use)", out)
        self.assertIn("  work: sk-ant-...QQQQ\n", out)
        code, out = self.run_tool("use", "work")
        self.assertEqual(code, 0, out)
        self.assertIn("Now using work (sk-ant-...QQQQ)", out)
        self.assertEqual(self.files_holding(GOOD), [".claudekey/key", ".claudekey/keys/work", ".profile"])
        self.assertEqual(self.files_holding(GOOD2), [".claudekey/keys/side-project_2"])
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(self.home, ".claudekey", "keys", "work")).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(self.home, ".claudekey", "keys")).st_mode), 0o700)
        code, out = self.run_tool("check", "--offline")
        self.assertIn("named keys saved: side-project_2, work", out)
        self.assertIn("start-up file (.profile): ok", out)
        code, out = self.run_tool("use", "nope")
        self.assertEqual(code, 1)
        with open(os.path.join(self.home, ".claudekey", "keys", "work"), "w") as stream:
            stream.write("garbage")
        code, out = self.run_tool("use", "work")
        self.assertEqual(code, 1)
        self.assertIn("has a problem", out)
        code, out = self.run_tool("forget")
        self.assertIn("2 named key(s)", out)
        self.assertFalse(os.path.exists(os.path.join(self.home, ".claudekey")))
        self.assert_key_never_shown()

    def finish(self, *args, plant=True):
        new = os.path.join(self.home, "claudekey.new")
        if plant:
            shutil.copy(TOOL, new)
        env = dict(os.environ, CLAUDEKEY_HOME=self.home, PATH="/usr/bin:/bin")
        done = subprocess.run([sys.executable, new, "finish-install"] + list(args), env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, timeout=120, check=False)
        return done.returncode, done.stdout + done.stderr

    def test_finish_install(self):
        import hashlib
        with open(TOOL, "rb") as stream:
            data = stream.read()
        sha = hashlib.sha256(data).hexdigest()
        target = os.path.join(self.home, "claudekey.py")
        with open(target, "w") as stream:
            stream.write("OLD COPY\n")
        code, out = self.finish("0" * 64)
        self.assertEqual(code, 1, out)
        self.assertIn("Nothing was changed", out)
        self.assertFalse(os.path.exists(os.path.join(self.home, "claudekey.new")))
        with open(target) as stream:
            self.assertEqual(stream.read(), "OLD COPY\n")
        code, out = self.finish(sha.upper())
        self.assertEqual(code, 0, out)
        self.assertIn("Installed claudekey %s" % ck.VERSION, out)
        self.assertRegex(out, r"PRACTICE RUN: (\d+) of \1 passed")
        with open(target, "rb") as stream:
            self.assertEqual(stream.read(), data)
        self.assertEqual(sorted(os.listdir(self.home)), ["claudekey.py"])
        code, out = self.finish()
        self.assertEqual(code, 0, out)
        self.assertEqual(sorted(os.listdir(self.home)), ["claudekey.py"])


if __name__ == "__main__":
    if len(sys.argv) > 1 and os.path.exists(sys.argv[1]):
        sys.argv.pop(1)
    unittest.main(verbosity=1)
