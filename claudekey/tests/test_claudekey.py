"""Tests for claudekey.py. Run: python3 tests/test_claudekey.py [path-to-claudekey.py]

Every network call goes to practice servers started here on 127.0.0.1.
"""
import ast
import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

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


def pbpaste_script(clip):
    """sh lines that act like a-Shell's own pbpaste: code 1 and no output when there is no
    text, a line end added, help text (and no look at the clipboard) when given anything."""
    return ('if [ $# -gt 0 ]; then echo "Usage: pbpaste" >&2; exit 1; fi\necho read >> "%s.log"\n'
            'if [ ! -s "%s" ]; then exit 1; fi\ncat "%s"\n[ -z "$(tail -c 1 "%s")" ] || echo' % (clip, clip, clip, clip))


class Sandbox(unittest.TestCase):
    """A throwaway home folder, a practice server, and fake clipboard tools."""

    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="ck-home-")
        self.bin = tempfile.mkdtemp(prefix="ck-bin-")
        self.clip = os.path.join(self.bin, "clipboard.txt")
        open(self.clip, "w").close()
        for name, body in (("pbpaste", pbpaste_script(self.clip)), ("pbcopy", 'cat > "%s"' % self.clip)):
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
        self._cwd = os.getcwd()
        os.chdir(self.home)  # pictures beside the tests must never look like the phone's pictures

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        os.environ.clear()
        os.environ.update(self._env)
        os.chdir(self._cwd)
        shutil.rmtree(self.home, ignore_errors=True)
        shutil.rmtree(self.bin, ignore_errors=True)

    def set_clip(self, text):
        with open(self.clip, "w") as stream:
            stream.write(text)

    def clipboard_reads(self):
        """How often pbpaste really looked at the clipboard."""
        try:
            with open(self.clip + ".log") as stream:
                return len(stream.read().split())
        except OSError:
            return 0

    def stand_in(self, name, body):
        with open(os.path.join(self.bin, name), "w") as stream:
            stream.write("#!/bin/sh\n%s\n" % body)

    def get_clip(self):
        with open(self.clip) as stream:
            return stream.read()

    def run_tool(self, *args, stdin="", clipboard=True, root=None, extra=None, cwd=None, tools=None):
        env = dict(os.environ)
        env["CLAUDEKEY_HOME"] = self.home
        env["CLAUDEKEY_BASE_URL"] = root or self.root
        env.pop(ck.ENV_NAME, None)
        base_path = "/usr/bin:/bin"
        env["PATH"] = (self.bin + ":" + base_path) if clipboard else base_path
        if tools:
            env["PATH"] = tools + ":" + env["PATH"]
        env.update(extra or {})
        done = subprocess.run([sys.executable, TOOL] + list(args), input=stdin, env=env, cwd=cwd or self.home,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, timeout=240, check=False)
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
        for payload in ({"data": []}, {"data": [1, "x", {"no_id": 1}, {"id": 7}, {"id": "ok"}]}):
            Recorder.plan = [(200, {}, payload, 0)]
            result = ck.verify_key(GOOD, root=self.root)
            self.assertEqual(result["verdict"], "valid")
            self.assertEqual([m["id"] for m in result["models"]], ["ok"] if payload["data"] else [])
        for payload in ({"data": None}, {}, {"data": 5}, {"data": {"a": 1}}, {"data": "x"}):  # not Claude's list at all
            Recorder.plan = [(200, {}, payload, 0)]
            result = ck.verify_key(GOOD, root=self.root)
            self.assertEqual((result["verdict"], result["models"]), ("unexpected", []), payload)
            self.assertIn("not what Claude's servers send", result["note"])

    def test_error_bodies(self):
        Recorder.plan = [(401, {}, {"type": "error", "error": {"type": "authentication_error", "message": "invalid x-api-key"}}, 0)]
        result = ck.verify_key(GOOD, root=self.root)
        self.assertEqual((result["verdict"], result["kind"], result["note"]), ("bad_key", "authentication_error", "invalid x-api-key"))
        Recorder.plan = [(401, {}, b"not json", 0)]
        self.assertEqual(ck.verify_key(GOOD, root=self.root)["verdict"], "bad_key")
        Recorder.plan = [(400, {}, {"type": "error", "error": {"type": "invalid_request_error", "message": "bad header"}}, 0)]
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
        self.assertIn("python3 ~/Documents/claudekey.py", out)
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
        self.assertIn("pbpaste | python3 ~/Documents/claudekey.py --stdin", out)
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
        self.assertIn("Max, Ultra and Team plans include API credits each month", out)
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
        self.assertEqual(json.loads(Recorder.hits[0]["body"])["max_tokens"], 16000)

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


def fake_jpeg(wide, high, padding=0):
    """Bytes that start like a JPEG of the given size. Enough for the size check, not a real picture."""
    head = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    frame = b"\xff\xc0\x00\x11\x08" + high.to_bytes(2, "big") + wide.to_bytes(2, "big") + b"\x03\x01\x22\x00\x02\x11\x01\x03\x11\x01"
    return head + frame + b"\x00" * padding + b"\xff\xd9"


def fake_heic(wide=4032, high=3024):
    """Bytes that start like an iPhone HEIC photo: small tiles first, then the whole picture's size."""
    def box(w, h):
        return b"\x00\x00\x00\x14ispe\x00\x00\x00\x00" + w.to_bytes(4, "big") + h.to_bytes(4, "big")
    return b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00mif1heic" + b"\x00" * 40 + box(512, 512) + box(wide, high) + b"\x00" * 64


REAL_FFMPEG = shutil.which("ffmpeg", path="/usr/bin:/bin")


class Version13(Sandbox):
    def ready(self):
        self.set_clip(GOOD)
        code, out = self.run_tool()
        self.assertEqual(code, 0, out)

    def usage(self):
        try:
            with open(os.path.join(self.home, ".claudekey", "usage.json")) as stream:
                return json.load(stream)[time.strftime("%Y-%m")]
        except OSError:
            return {"requests": 0}

    def png(self, name="shot.png", padding=0, age=None):
        path = super().png(name, padding)
        if age is not None:
            when = time.time() - age
            os.utime(path, (when, when))
        return path

    def fake_tools(self, body):
        """A folder holding a stand-in ffmpeg that runs the given sh lines."""
        folder = tempfile.mkdtemp(prefix="ck-ff-")
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "ffmpeg")
        with open(path, "w") as stream:
            stream.write("#!/bin/sh\n%s\n" % body)
        os.chmod(path, 0o755)  # noqa: S103
        return folder

    def scratch_left(self):
        return [n for n in os.listdir(self.home) if n.startswith(".tmp-claudekey")]

    # ---- your own number
    def test_me_command(self):
        code, out = self.run_tool("me")
        self.assertEqual(code, 0)
        self.assertIn("No number saved", out)
        for bad in (("me", "123"), ("me", "abc"), ("me", "22555501999"), ("me", "225-555")):
            self.assertEqual(self.run_tool(*bad)[0], 2, bad)
        self.assertFalse(os.path.exists(os.path.join(self.home, ".claudekey", "me")))
        code, out = self.run_tool("me", "+1", "(225)", "555-0199")
        self.assertEqual(code, 0, out)
        self.assertIn("Saved on this device only: 225-555-0199.", out)
        path = os.path.join(self.home, ".claudekey", "me")
        self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
        self.assertIn("Your number on this device: 225-555-0199", self.run_tool("me")[1])
        self.assertIn("your number: saved (ends 0199)", self.run_tool("check", "--offline")[1])
        code, out = self.run_tool("me", "off")
        self.assertIn("was removed", out)
        self.assertFalse(os.path.exists(path))
        self.assertIn("No number was saved", self.run_tool("me", "off")[1])
        self.assertIn("your number: not saved", self.run_tool("check", "--offline")[1])

    def test_tidy_number(self):
        self.assertEqual(ck.tidy_number("(225) 555-0199"), "225-555-0199")
        self.assertEqual(ck.tidy_number("12255550199"), "225-555-0199")
        for bad in ("", None, "22255550199", "555-0199", "2255550199 4"):
            self.assertEqual(ck.tidy_number(bad), "", bad)

    def test_saved_number_is_left_out_and_passed_on(self):
        self.ready()
        a, b = self.png("a.png"), self.png("b.png")
        code, out = self.run_tool("read", a, b, "--join", "--chat", "--no-save")
        self.assertIn("your own side also shows 225-555-0199", out)
        self.run_tool("me", "2255550199")
        os.makedirs(os.path.join(self.home, "ocrplus"))
        with open(os.path.join(self.home, "ocrplus", "ocr_plus.py"), "w") as stream:
            stream.write("import sys\nprint('ARGS', [x for x in sys.argv[1:] if not x.endswith('.json')])\n")
        code, out = self.run_tool("read", a, b, "--join", "--chat", "--no-save", "--plus", "--name", "Anna", "--app", "Hinge")
        self.assertEqual(code, 0, out)
        self.assertNotIn("your own side also shows", out)
        self.assertIn("PHONE NUMBER(S) IN THIS PICTURE: 225-555-0142\n", out)
        self.assertIn("'--my-number', '225-555-0199'", out)
        with open(os.path.join(self.home, "Anna Hinge.vcf")) as stream:
            card = stream.read()
        self.assertIn("+12255550142", card)
        self.assertNotIn("0199", card)

    # ---- tone notes and the invitation to text
    def test_tone_command(self):
        self.assertIn("No tone notes", self.run_tool("tone")[1])
        code, out = self.run_tool("tone", "short", "and   warm,", "a little playful")
        self.assertEqual(code, 0)
        self.assertIn("Drafts will follow: short and warm, a little playful", out)
        self.assertIn("Your tone notes: short and warm, a little playful", self.run_tool("tone")[1])
        self.assertIn("tone notes: saved", self.run_tool("check", "--offline")[1])
        code, out = self.run_tool("tone", "x" * 601)
        self.assertEqual(code, 2)
        self.assertIn("Nothing was saved", out)
        self.assertEqual(ck.load_tone(), "short and warm, a little playful")
        self.assertEqual(self.run_tool("tone", "x" * 600)[0], 0)
        self.assertIn("removed", self.run_tool("tone", "off")[1])
        self.assertIn("No tone notes were saved", self.run_tool("tone", "off")[1])
        self.assertIn("tone notes: none", self.run_tool("check", "--offline")[1])

    def test_draft_prompt(self):
        chat = "ME: Hi\nTHEM: Hello there"
        plain = ck.draft_prompt(chat)
        self.assertTrue(plain.startswith(ck.DRAFT_PROMPT + "\n\nME: Hi"))
        self.assertNotIn("move to text", plain)
        self.assertNotIn("how ME writes", plain)
        both = ck.draft_prompt(chat, "225-555-0199", "short and warm")
        self.assertIn("move to text at 225-555-0199, worded differently", both)
        self.assertIn("how ME writes: short and warm\n\nME: Hi", both)
        for given in ("ME: text me at (225) 555-0199\nTHEM: ok", "THEM: is 225.555.0199 you?\nME: yes"):
            self.assertNotIn("move to text", ck.draft_prompt(given, "225-555-0199"))
        self.assertIn("move to text", ck.draft_prompt("THEM: my code is 22555501991", "225-555-0199"), "a longer run of digits is not your number")

    def test_drafts_use_number_and_tone(self):
        self.ready()
        shot = self.png()
        code, out = self.run_tool("read", shot, "--chat", "--drafts", "--skip", "2255550142", "--no-save")
        self.assertNotIn("invites her", out)
        self.assertNotIn("written to your notes", out)
        self.run_tool("me", "2255550199")
        self.run_tool("tone", "short and warm")
        code, out = self.run_tool("read", shot, "--chat", "--drafts", "--skip", "2255550142", "--no-save")
        self.assertEqual(code, 0, out)
        self.assertIn("3. I am in. What time?\n(each one invites her to text 225-555-0199)\n(written to your notes: short and warm)", out)
        a, b = self.png("a.png"), self.png("b.png")
        code, out = self.run_tool("read", a, b, "--join", "--chat", "--drafts", "--skip", "2255550142", "--no-save")
        self.assertIn("THREE REPLY DRAFTS", out)
        self.assertNotIn("invites her", out, "your number is already in that chat")
        self.assertIn("written to your notes: short and warm", out)
        code, out = self.run_tool("read", shot, "--chat", "--drafts", "--no-save")
        self.assertIn("They sent a phone number, so no reply was drafted", out)

    # ---- pictures saved since the last run
    def test_new_reads_only_what_was_saved_since(self):
        self.ready()
        code, out = self.run_tool("read", "--new")
        self.assertEqual(code, 1)
        self.assertIn("no picture in the a-Shell folder", out)
        self.png("a.png", age=300)
        self.png("b.png", age=200)
        code, out = self.run_tool("read", "--new", "--chat")
        self.assertEqual(code, 0, out)
        self.assertIn("First run: reading only the newest picture", out)
        self.assertIn("== b.png", out)
        self.assertNotIn("== a.png", out)
        self.assertEqual(self.usage()["requests"], 1)
        code, out = self.run_tool("read", "--new", "--chat")
        self.assertEqual(code, 0)
        self.assertIn("No new pictures since the last run.", out)
        self.assertEqual(self.usage()["requests"], 1)
        self.png("d.png", age=50)
        self.png("c.png", age=100)
        code, out = self.run_tool("read", "--new", "--chat")
        self.assertEqual(code, 0, out)
        self.assertLess(out.index("== c.png"), out.index("== d.png"))
        self.assertNotIn("== b.png", out)
        self.assertEqual(self.usage()["requests"], 3)
        self.assertIn("No new pictures", self.run_tool("read", "--new")[1])
        for bad in (("read", "--new", "a.png"), ("read", "--new", "--join"), ("read", "--new", "--latest")):
            code, out = self.run_tool(*bad)
            self.assertEqual(code, 2, bad)
            self.assertIn("--new picks the pictures itself", out)
        self.assertEqual(self.usage()["requests"], 3)

    def test_new_takes_eight_at_a_time(self):
        self.ready()
        self.png("first.png", age=900)
        self.assertEqual(self.run_tool("read", "--new")[0], 0)
        for number in range(10):
            self.png("p%02d.png" % number, age=500 - number * 10)
        code, out = self.run_tool("read", "--new")
        self.assertEqual(code, 0, out)
        self.assertIn("2 more new pictures are waiting", out)
        self.assertEqual(out.count("\n== p"), 8)
        self.assertIn("== p07.png", out)
        self.assertNotIn("== p08.png", out)
        code, out = self.run_tool("read", "--new")
        self.assertEqual(out.count("== p"), 2)
        self.assertNotIn("waiting", out)
        self.assertEqual(self.usage()["requests"], 11)

    def test_new_skips_a_bad_file_and_stops_on_a_refusal(self):
        self.ready()
        self.png("first.png", age=900)
        self.run_tool("read", "--new")
        with open(os.path.join(self.home, "broken.png"), "w") as stream:
            stream.write("not a picture")
        when = time.time() - 400
        os.utime(os.path.join(self.home, "broken.png"), (when, when))
        self.png("good.png", age=300)
        code, out = self.run_tool("read", "--new")
        self.assertEqual(code, 1, out)
        self.assertIn("== broken.png\nSkipped: it is not a PNG", out)
        self.assertIn("== good.png\nHey there", out)
        self.assertIn("No new pictures", self.run_tool("read", "--new")[1])
        self.png("later.png", age=100)
        self.png("last.png", age=50)
        self.run_tool("cap", "2")
        code, out = self.run_tool("read", "--new")
        self.assertEqual(code, 1)
        self.assertIn("== later.png\nCould not read it: NOT SENT", out)
        self.assertIn("Stopped here. Run it again to carry on from this picture.", out)
        self.assertNotIn("== last.png", out)
        self.run_tool("cap", "off")
        code, out = self.run_tool("read", "--new")
        self.assertEqual(code, 0, out)
        self.assertLess(out.index("== later.png"), out.index("== last.png"))

    def test_new_pictures_rules(self):
        self.assertEqual(ck.new_pictures(), ([], 0, True))
        e, f = self.png("e.png"), self.png("f.png")
        for path in (e, f):
            os.utime(path, (5000, 5000))
        self.assertEqual([item[1] for item in ck.new_pictures()[0]], ["f.png"])
        ck.mark_seen(5000.0, "e.png")
        self.assertEqual(ck.load_seen(), (5000.0, "e.png"))
        self.assertEqual([item[1] for item in ck.new_pictures()[0]], ["f.png"], "same second, later name")
        ck.mark_seen(5000.0, "f.png")
        self.assertEqual(ck.new_pictures(), ([], 0, False))
        self.assertEqual(stat.S_IMODE(os.stat(ck.seen_path()).st_mode), 0o600)
        for junk in ("", "abc\nx\n", "12"):
            with open(ck.seen_path(), "w") as stream:
                stream.write(junk)
            self.assertIsNone(ck.load_seen(), junk)

    def test_pictures_in_the_folder_a_shortcut_uses(self):
        self.ready()
        self.png("old.png", age=500)
        inbox = tempfile.mkdtemp(prefix="ck-shortcuts-")
        self.addCleanup(shutil.rmtree, inbox, True)
        with open(os.path.join(inbox, "shared.png"), "wb") as stream:
            stream.write(ck.tiny_png())
        code, out = self.run_tool("read", "--latest", "--chat", cwd=inbox)
        self.assertEqual(code, 0, out)
        self.assertIn("== shared.png", out)
        code, out = self.run_tool("read", "--latest", "--chat")
        self.assertIn("== old.png", out)
        here = os.getcwd()
        try:
            os.chdir(self.home)
            self.assertEqual(ck.picture_folders(), [self.home])
            os.chdir(inbox)
            self.assertEqual([os.path.realpath(p) for p in ck.picture_folders()], [os.path.realpath(self.home), os.path.realpath(inbox)])
        finally:
            os.chdir(here)

    # ---- HEIC photos
    def heic(self, name="IMG_1.HEIC", wide=4032, high=3024):
        path = os.path.join(self.home, name)
        with open(path, "wb") as stream:
            stream.write(fake_heic(wide, high))
        return path

    def converter(self, wide, high, padding=0):
        jpeg = os.path.join(self.bin, "out-%dx%d-%d.jpg" % (wide, high, padding))
        with open(jpeg, "wb") as stream:
            stream.write(fake_jpeg(wide, high, padding))
        return self.fake_tools('for last; do :; done\ncp "%s" "$last"' % jpeg)

    def test_heic_is_converted_when_whole(self):
        self.ready()
        photo = self.heic()
        for wide, high in ((4032, 3024), (3024, 4032), (4000, 3000)):
            code, out = self.run_tool("read", photo, "--no-save", tools=self.converter(wide, high))
            self.assertEqual(code, 0, out)
            self.assertIn("Hey there\nCall me at (225) 555-0142", out)
        self.assertEqual(self.usage()["requests"], 3)
        self.assertEqual(self.scratch_left(), [])
        code, out = self.run_tool("read", "--latest", "--no-save", tools=self.converter(4032, 3024))
        self.assertIn("== IMG_1.HEIC", out)

    def test_heic_is_refused_when_only_part_converts(self):
        self.ready()
        photo = self.heic()
        code, out = self.run_tool("read", photo, tools=self.converter(512, 512))
        self.assertEqual(code, 1)
        self.assertIn("only part of it converted on this device (512x512 of 4032x3024); save it as JPEG or PNG first", out)
        code, out = self.run_tool("read", photo, tools=self.converter(3600, 3024))
        self.assertEqual(code, 1, "under nine tenths of the picture is not the whole picture")
        code, out = self.run_tool("read", photo, tools=self.converter(4032, 3024, padding=ck.MAX_IMAGE_BYTES))
        self.assertEqual(code, 1)
        self.assertIn("over 5 MB once converted", out)
        self.assertEqual(self.usage()["requests"], 0)
        self.assertEqual(self.scratch_left(), [])

    def test_heic_is_judged_by_the_picture_not_the_exit_code(self):
        self.ready()
        photo, good, cut = self.heic(), os.path.join(self.bin, "good.jpg"), os.path.join(self.bin, "cut.jpg")
        for path, data in ((good, fake_jpeg(4032, 3024)), (cut, fake_jpeg(4032, 3024)[:-2])):
            with open(path, "wb") as stream:
                stream.write(data)
        code, out = self.run_tool("read", photo, "--no-save", tools=self.fake_tools('for last; do :; done; cp "%s" "$last"; exit 1' % good))
        self.assertEqual(code, 0, out)
        before = self.usage()["requests"]
        code, out = self.run_tool("read", photo, "--no-save", tools=self.fake_tools('for last; do :; done; cp "%s" "$last"' % cut))
        self.assertEqual(code, 1, out)
        self.assertIn("it could not be converted on this device", out)
        self.assertEqual(self.usage()["requests"], before, "a picture cut short is never paid for")
        self.assertEqual(self.scratch_left(), [])

    def test_heic_when_the_converter_fails_or_is_missing(self):
        self.ready()
        photo = self.heic()
        text = self.fake_tools('for last; do :; done\necho "not a jpeg" > "$last"')
        for tools in (self.fake_tools("exit 1"), self.fake_tools("exit 0"), text):
            code, out = self.run_tool("read", photo, tools=tools)
            self.assertEqual(code, 1)
            self.assertIn("it is a HEIC photo and it could not be converted on this device; save it as JPEG or PNG first", out)
        code, out = self.run_tool("read", photo, extra={"PATH": self.bin})
        self.assertEqual(code, 1)
        self.assertIn("could not be converted on this device", out)
        self.assertEqual(self.usage()["requests"], 0)
        self.assertEqual(self.scratch_left(), [])

    def test_picture_sizes(self):
        self.assertEqual(ck.jpeg_size(fake_jpeg(4032, 3024)), (4032, 3024))
        self.assertEqual(ck.jpeg_size(fake_jpeg(10, 20).replace(b"\xff\xc0", b"\xff\xc2")), (10, 20))
        self.assertEqual(ck.jpeg_size(b"\xff\xd8\xff\xc4\x00\x04\x00\x00" + fake_jpeg(7, 9)[20:]), (7, 9), "a table before the size is stepped over")
        for junk in (b"", b"\xff\xd8", b"\xff\xd8\x00\x00\x00\x00\x00\x00\x00\x00\x00", fake_jpeg(5, 5)[:24]):
            self.assertEqual(ck.jpeg_size(junk), (0, 0))
        self.assertEqual(ck.heic_size(fake_heic(4032, 3024)), (4032, 3024))
        self.assertEqual(ck.heic_size(fake_heic(100, 100)), (512, 512), "the largest one wins")
        self.assertEqual(ck.heic_size(b"no boxes here"), (0, 0))
        self.assertEqual(ck.heic_size(b"....ispe\x00\x00"), (0, 0))
        self.assertTrue(ck.is_heic(fake_heic()[:16]))
        self.assertFalse(ck.is_video(fake_heic()[:16]))
        self.assertTrue(ck.is_video(b"\x00\x00\x00\x14ftypqt  \x00\x00\x00\x00"))
        self.assertTrue(ck.is_video(b"\x00\x00\x00\x08wide\x00\x00\x00\x00mdat"))
        self.assertFalse(ck.is_video(ck.tiny_png()[:16]))

    # ---- screen recordings
    def make_clip(self, name="clip.mov", seconds=10):
        path = os.path.join(self.home, name)
        made = subprocess.run([REAL_FFMPEG, "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                               "testsrc=duration=%s:size=640x480:rate=10" % seconds, "-c:v", "mpeg4", "-f", "mov", path],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120, check=False)
        self.assertEqual(made.returncode, 0, made.stderr[-300:])
        return path

    @unittest.skipUnless(REAL_FFMPEG, "ffmpeg is not on this computer")
    def test_screen_recording_is_read_as_pictures(self):
        self.ready()
        clip = self.make_clip()
        self.assertAlmostEqual(ck.video_seconds(clip), 10.0, delta=0.3)
        folder, frames, note, problem = ck.video_frames(clip)
        try:
            self.assertEqual((problem, len(frames), note), ("", 8, "8 pictures from a 10 second recording"))
            for frame in frames:
                with open(frame, "rb") as stream:
                    self.assertEqual(ck.jpeg_size(stream.read()), (1080, 810))
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        code, out = self.run_tool("read", clip, "--chat")
        self.assertEqual(code, 0, out)
        self.assertIn("== clip.mov\n(8 pictures from a 10 second recording)\n[Today 9:41 AM]\nME: Hey there, text me at 225-555-0199", out)
        self.assertIn("PHONE NUMBER(S) IN THIS PICTURE: 225-555-0142", out)
        self.assertIn("saved as clip.mov.txt", out)
        self.assertEqual(self.usage()["requests"], 1, "one request for the whole recording")
        self.assertEqual(self.scratch_left(), [])
        short = self.make_clip("short.mp4", seconds=1)
        code, out = self.run_tool("read", short, "--chat", "--no-save")
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"\((1 picture|2 pictures) from a 1 second recording\)")
        code, out = self.run_tool("read", clip, self.png(), "--join")
        self.assertEqual(code, 1)
        self.assertIn("clip.mov: it is a video; read it on its own, without --join", out)
        self.assertEqual(self.scratch_left(), [])

    @unittest.skipUnless(REAL_FFMPEG, "ffmpeg is not on this computer")
    def test_screen_recording_sends_each_picture_once(self):
        Recorder.hits, Recorder.plan = [], [(200, {}, {"content": [{"type": "text", "text": "ok"}], "usage": {}}, 0)]
        server, root = serve(Recorder)
        folder, frames, _, _ = ck.video_frames(self.make_clip(seconds=6))
        try:
            ck.read_pictures(GOOD, "m", frames, chat=True, root=root)
        finally:
            server.shutdown()
            server.server_close()
            shutil.rmtree(folder, ignore_errors=True)
        blocks = json.loads(Recorder.hits[0]["body"])["messages"][0]["content"]
        self.assertEqual([b["type"] for b in blocks], ["image"] * len(frames) + ["text"])
        self.assertEqual(len(set(b["source"]["data"] for b in blocks[:-1])), len(frames))
        self.assertIn("repeated lines only once", blocks[-1]["text"])

    def test_screen_recording_without_a_working_ffmpeg(self):
        self.ready()
        clip = os.path.join(self.home, "clip.mov")
        with open(clip, "wb") as stream:
            stream.write(b"\x00\x00\x00\x14ftypqt  \x00\x00\x00\x00qt  " + b"\x00" * 200)
        for kind in ({"tools": self.fake_tools("exit 1")}, {"extra": {"PATH": self.bin}}):
            code, out = self.run_tool("read", clip, **kind)
            self.assertEqual(code, 1)
            self.assertIn("no pictures could be taken from this video on this device", out)
        jpeg = os.path.join(self.bin, "frame.jpg")
        with open(jpeg, "wb") as stream:
            stream.write(fake_jpeg(1080, 2340))
        unknown = self.fake_tools('for last; do :; done\ncase "$*" in *-vf*) cp "%s" "$(dirname "$last")/frame-01.jpg"; cp "%s" "$(dirname "$last")/frame-02.jpg";; esac\nexit 0' % (jpeg, jpeg))
        code, out = self.run_tool("read", clip, "--no-save", tools=unknown)
        self.assertEqual(code, 0, out)
        self.assertIn("(2 pictures, one every 2 seconds (its length could not be read, so a long recording is cut short))", out)
        self.assertEqual(self.usage()["requests"], 1)
        self.assertEqual(self.scratch_left(), [])
        named = os.path.join(self.home, "odd.mov")
        with open(named, "wb") as stream:
            stream.write(b"plain text in a file named like a video")
        self.assertTrue(ck.looks_like_video(named))
        self.assertFalse(ck.looks_like_video(self.png("really.mov")))
        self.assertFalse(ck.looks_like_video(os.path.join(self.home, "missing.mov")))

    def test_recording_pictures_span_the_whole_clip(self):
        self.ready()
        clip = os.path.join(self.home, "clip.mov")
        with open(clip, "wb") as stream:
            stream.write(b"\x00\x00\x00\x14ftypqt  \x00\x00\x00\x00qt  " + b"\x00" * 200)
        jpeg, log = os.path.join(self.bin, "frame.jpg"), os.path.join(self.bin, "ffmpeg.log")
        with open(jpeg, "wb") as stream:
            stream.write(fake_jpeg(1080, 2340))
        for length, want in (("00:01:20.00", ["0.00", "11.39", "22.77", "34.16", "45.54", "56.93", "68.31", "79.70"]),
                             ("00:00:02.50", ["0.00", "1.10", "2.20"]), ("00:00:00.40", ["0.00"])):
            open(log, "w").close()
            tools = self.fake_tools('for last; do :; done\ncase "$*" in *-ss*) echo "$*" >> "%s"; cp "%s" "$last";; '
                                    '*) echo "  Duration: %s, start: 0.000000" >&2; exit 1;; esac' % (log, jpeg, length))
            code, out = self.run_tool("read", clip, "--no-save", tools=tools)
            self.assertEqual(code, 0, out)
            with open(log) as stream:
                calls = stream.read().strip().split("\n")
            self.assertEqual([call.split("-ss ")[1].split(" ")[0] for call in calls], want)
            self.assertIn("(%d pictures from a " % len(want) if len(want) > 1 else "(1 picture from a 1 second recording)", out)
        self.assertEqual(self.scratch_left(), [])

    def test_report_says_whether_ffmpeg_is_there(self):
        self.assertIn("ffmpeg (HEIC photos, screen recordings): found",
                      self.run_tool("check", "--offline", tools=self.fake_tools("echo ffmpeg version 6.0; exit 1"))[1], "the exit code does not matter")
        self.assertIn("ffmpeg (HEIC photos, screen recordings): not available here",
                      self.run_tool("check", "--offline", tools=self.fake_tools("exit 0"))[1])
        self.assertIn("ffmpeg (HEIC photos, screen recordings): not available here", self.run_tool("check", "--offline", extra={"PATH": self.bin})[1])

    # ---- OCR Plus download
    def plus_site(self, body, sha=None, with_version=True):
        folder = tempfile.mkdtemp(prefix="ck-plus-site-")
        self.addCleanup(shutil.rmtree, folder, True)
        with open(os.path.join(folder, "ocr_plus.py"), "w") as stream:
            stream.write(body)
        if with_version:
            import hashlib
            with open(os.path.join(folder, "ocr_plus.py"), "rb") as stream:
                real = hashlib.sha256(stream.read()).hexdigest()
            with open(os.path.join(folder, "version.json"), "w") as stream:
                json.dump({"version": "9.9.9", "sha256": sha or real}, stream)
        return self.serve_folder(folder)

    def serve_folder(self, folder):
        import functools
        import http.server
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=folder)
        handler.log_message = lambda *args: None
        site = http.server.HTTPServer(("127.0.0.1", 0), handler)
        thread = threading.Thread(target=site.serve_forever, kwargs={"poll_interval": 0.02})
        thread.daemon = True
        thread.start()
        self.addCleanup(site.server_close)
        self.addCleanup(site.shutdown)
        return "http://127.0.0.1:%d/" % site.server_address[1]

    FAKE_PLUS = ("import os, sys\nhere = os.path.abspath(__file__)\n"
                 "if '--finish-install' in sys.argv:\n    os.replace(here, os.path.join(os.path.dirname(here), 'ocr_plus.py'))\n"
                 "    print('FAKE PLUS INSTALLED')\nelse:\n    print('FAKE PLUS REPORT', sys.argv[1])\n")

    def test_get_plus_installs_it(self):
        self.ready()
        base = self.plus_site(self.FAKE_PLUS)
        code, out = self.run_tool("get-plus", extra={"CLAUDEKEY_PLUS_URL": base})
        self.assertEqual(code, 0, out)
        self.assertIn("Downloading OCR Plus ...\nFAKE PLUS INSTALLED\n\nOCR Plus is installed.", out)
        self.assertEqual(os.listdir(os.path.join(self.home, "ocrplus")), ["ocr_plus.py"])
        code, out = self.run_tool("read", self.png(), "--chat", "--plus", "--no-save")
        self.assertIn("== OCR Plus report\nFAKE PLUS REPORT --boxes", out)
        self.assertIn("OCR Plus: found", self.run_tool("check", "--offline")[1])

    def test_get_plus_refuses_a_download_it_cannot_confirm(self):
        wrong = self.plus_site(self.FAKE_PLUS, sha="0" * 64)
        bare = self.plus_site(self.FAKE_PLUS, with_version=False)
        for base in (wrong, bare):
            code, out = self.run_tool("get-plus", extra={"CLAUDEKEY_PLUS_URL": base})
            self.assertEqual(code, 1, out)
            self.assertIn("does not match its fingerprint", out)
            self.assertIn("Nothing was changed", out)
            self.assertNotIn("FAKE PLUS", out)
            self.assertFalse(os.path.exists(os.path.join(self.home, "ocrplus")))
        code, out = self.run_tool("get-plus", extra={"CLAUDEKEY_PLUS_URL": "http://127.0.0.1:9/"})
        self.assertEqual(code, 1)
        self.assertIn("Could not download OCR Plus", out)
        self.assertFalse(os.path.exists(os.path.join(self.home, "ocrplus")))

    def test_get_plus_when_its_own_install_fails(self):
        for body, words in (("raise ValueError('no')\n", "did not finish installing (it stopped with ValueError)"),
                            ("import sys\nsys.exit(3)\n", "did not finish installing."), ("print('did nothing')\n", "did not finish installing.")):
            base = self.plus_site(body)
            code, out = self.run_tool("get-plus", extra={"CLAUDEKEY_PLUS_URL": base})
            self.assertEqual(code, 1, out)
            self.assertIn("OCR Plus %s" % words, out)
            self.assertEqual(os.listdir(os.path.join(self.home, "ocrplus")), [], "the download is not left behind")

    def test_downloads_never_carry_the_key_and_stay_on_the_right_site(self):
        self.ready()
        os.environ[ck.ENV_NAME] = GOOD
        Recorder.hits, Recorder.plan = [], [(200, {}, b"file body", 0)]
        server, root = serve(Recorder)
        try:
            self.assertEqual(ck.fetch_public(root + "/ocr_plus.py"), b"file body")
            self.assertIsNone(ck.fetch_public(root + "/big", limit=4))
            Recorder.plan = [(404, {}, b"missing", 0)]
            self.assertIsNone(ck.fetch_public(root + "/nothing"))
            Recorder.plan = [(302, {"location": root + "/elsewhere"}, b"", 0)]
            self.assertIsNone(ck.fetch_public(root + "/moved"), "a redirect is not followed")
        finally:
            server.shutdown()
            server.server_close()
        for hit in Recorder.hits:
            self.assertNotIn("x-api-key", hit["headers"])
            self.assertNotIn(GOOD, repr(hit))
        self.assertEqual(len(Recorder.hits), 4)
        touched, real = [], ck._opener
        ck._opener = lambda *a, **k: touched.append(a) or real(*a, **k)
        try:
            for other in ("https://example.com/ocr_plus.py", "http://ryanhebert0511.github.io/h/ocr/ocr_plus.py",
                          "https://ryanhebert0511.github.io/h/other/x.py", "https://ryanhebert0511.github.io.evil.example/h/ocr/x"):
                self.assertIsNone(ck.fetch_public(other), other)
        finally:
            ck._opener = real
        self.assertEqual(touched, [], "a refused address is never contacted")
        os.environ["CLAUDEKEY_PLUS_URL"] = "https://example.com/ocr/"
        self.assertEqual(ck.plus_base(), ck.PLUS_PAGE)
        os.environ["CLAUDEKEY_PLUS_URL"] = "http://127.0.0.1:5/x"
        self.assertEqual(ck.plus_base(), "http://127.0.0.1:5/x/")
        os.environ.pop("CLAUDEKEY_PLUS_URL")
        self.assertEqual(ck.plus_base(), "https://ryanhebert0511.github.io/h/ocr/")

    def test_get_plus_with_the_real_ocr_plus(self):
        real = os.environ.get("CLAUDEKEY_OCR_PLUS") or os.path.join(HERE, "..", "..", "ocr", "ocr_plus.py")
        if not (os.path.isfile(real) and os.path.isfile(os.path.join(os.path.dirname(real), "version.json"))):
            self.skipTest("the real ocr_plus.py and version.json are not beside this copy; set CLAUDEKEY_OCR_PLUS")
        self.ready()
        base = self.serve_folder(os.path.dirname(os.path.abspath(real)))
        # OCR Plus checks that nothing new appears in the temp folder while it runs, so it gets
        # a temp folder of its own here; other test runs on this computer use the shared one.
        quiet = tempfile.mkdtemp(prefix="ck-quiet-tmp-")
        self.addCleanup(shutil.rmtree, quiet, True)
        code, out = self.run_tool("get-plus", extra={"CLAUDEKEY_PLUS_URL": base, "TMPDIR": quiet})
        self.assertEqual(code, 0, out[-600:])
        self.assertRegex(out, r"\d+ checks, 0 failed", "OCR Plus ran its own check")
        self.assertIn("OCR Plus is installed.", out)
        self.assertTrue(os.path.isfile(os.path.join(self.home, "ocrplus", "ocr_plus.py")))
        self.assertFalse(os.path.exists(os.path.join(self.home, "ocrplus", "ocr_plus.new")))
        a, b = self.png("a.png"), self.png("b.png")
        code, out = self.run_tool("read", a, b, "--join", "--chat", "--plus", "--app", "Hinge", "--no-save")
        self.assertEqual(code, 0, out)
        self.assertRegex(out.split("== OCR Plus report")[1], r"HER\s+Mine is \(225\) 555-0142")

    def test_install_all(self):
        import hashlib
        new = os.path.join(self.home, "claudekey.new")
        shutil.copy(TOOL, new)
        with open(TOOL, "rb") as stream:
            sha = hashlib.sha256(stream.read()).hexdigest()
        env = dict(os.environ, CLAUDEKEY_HOME=self.home, PATH="/usr/bin:/bin", CLAUDEKEY_PLUS_URL=self.plus_site(self.FAKE_PLUS))
        done = subprocess.run([sys.executable, new, "finish-install", sha, "all"], env=env, cwd=self.home, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, timeout=240, check=False)
        self.assertEqual((done.returncode, done.stderr), (0, ""), done.stdout[-500:])
        self.assertRegex(done.stdout, r"PRACTICE RUN: (\d+) of \1 passed")
        self.assertIn("FAKE PLUS INSTALLED", done.stdout)
        self.assertIn("INSTALL ALL: claudekey ok, OCR Plus ok", done.stdout)
        self.assertEqual(sorted(os.listdir(self.home)), ["claudekey.py", "ocrplus"])
        shutil.copy(TOOL, new)
        env["CLAUDEKEY_PLUS_URL"] = "http://127.0.0.1:9/"
        done = subprocess.run([sys.executable, new, "finish-install", sha, "all"], env=env, cwd=self.home, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, timeout=240, check=False)
        self.assertEqual(done.returncode, 1)
        self.assertIn("INSTALL ALL: claudekey ok, OCR Plus PROBLEM", done.stdout)
        shutil.copy(TOOL, new)
        done = subprocess.run([sys.executable, new, "finish-install", sha], env=env, cwd=self.home, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, timeout=240, check=False)
        self.assertEqual(done.returncode, 0)
        self.assertNotIn("INSTALL ALL", done.stdout)
        self.assertNotIn("Downloading OCR Plus", done.stdout)

    def test_forget_clears_number_tone_and_place(self):
        self.ready()
        self.run_tool("me", "2255550199")
        self.run_tool("tone", "short")
        self.png()
        self.run_tool("read", "--new")
        self.assertEqual(sorted(os.listdir(os.path.join(self.home, ".claudekey"))), ["key", "me", "seen", "tone.txt", "usage.json"])
        self.assertEqual(self.run_tool("forget")[0], 0)
        self.assertFalse(os.path.exists(os.path.join(self.home, ".claudekey")))


class RawServer:
    """Answers with exact bytes, for replies an ordinary web server never sends."""

    def __init__(self, answer):
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(8)
        self.root = "http://127.0.0.1:%d" % self.sock.getsockname()[1]
        self.answer = answer
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            with conn:
                try:
                    conn.settimeout(5)
                    data = conn.recv(65536)
                    while b"\r\n\r\n" not in data:
                        data += conn.recv(65536)
                    head, _, rest = data.partition(b"\r\n\r\n")
                    want = re.search(rb"content-length: (\d+)", head, re.I)
                    while want and len(rest) < int(want.group(1)):
                        rest += conn.recv(65536)
                    conn.sendall(self.answer(head))
                except OSError:
                    pass

    def close(self):
        self.sock.close()


class Version14(Sandbox):
    """Faults found by checking 1.3.0 against Claude's current documentation and bad conditions."""

    def ready(self):
        ck.save_key(GOOD)
        ck.profile_set(GOOD)

    def sent(self, model, facts, reply=None, plan=None, call=None):
        """What one paid request really contains, for a model described by facts."""
        Recorder.hits = []
        Recorder.plan = plan or [(200, {}, reply or {"content": [{"type": "text", "text": "ok"}], "usage": {}}, 0)]
        server, root = serve(Recorder)
        ck._model_facts.clear()
        ck._model_facts.update({model: facts})
        try:
            result = (call or (lambda r: ck.read_pictures(GOOD, model, [self.png()], root=r)))(root)
        finally:
            ck._model_facts.clear()
            server.shutdown()
            server.server_close()
        return [json.loads(hit["body"]) for hit in Recorder.hits], result

    YES, NO = {"supported": True}, {"supported": False}

    # ---- thinking must not use up the answer

    def test_thinking_is_off_where_the_model_allows_it(self):
        facts = {"capabilities": {"thinking": {"types": {"disabled": self.YES}}, "effort": {"low": self.YES}}}
        bodies, result = self.sent("m", facts)
        self.assertEqual(bodies[0]["thinking"], {"type": "disabled"})
        self.assertNotIn("output_config", bodies[0])
        self.assertEqual(result[0], "ok")

    def test_thinking_is_kept_low_where_it_cannot_be_off(self):
        facts = {"capabilities": {"thinking": {"types": {"disabled": self.NO}}, "effort": {"low": self.YES}}}
        bodies, _ = self.sent("m", facts)
        self.assertNotIn("thinking", bodies[0])
        self.assertEqual(bodies[0]["output_config"], {"effort": "low"})

    def test_nothing_extra_is_sent_when_the_list_does_not_say(self):
        for facts in ({}, {"capabilities": None}, {"capabilities": [1]}, {"capabilities": {"thinking": True, "effort": 3}},
                      {"capabilities": {"thinking": {"types": {"disabled": {"supported": "yes"}}}}}):
            bodies, _ = self.sent("m", facts)
            self.assertEqual(sorted(bodies[0]), ["max_tokens", "messages", "model"], facts)

    def test_never_asks_for_more_than_the_model_can_write(self):
        for most, want in ((5000, 5000), (64000, 8000), (None, 8000), (0, 8000), ("x", 8000), (True, 8000)):
            self.assertEqual(self.sent("m", {"max_tokens": most})[0][0]["max_tokens"], want, most)

    def test_no_setting_the_api_refuses_is_ever_sent(self):
        facts = {"capabilities": {"thinking": {"types": {"disabled": self.YES}}}}
        for body in self.sent("m", facts)[0]:
            for name in ("temperature", "top_p", "top_k", "budget_tokens"):
                self.assertNotIn(name, json.dumps(body))

    def test_a_refused_setting_is_dropped_and_asked_again_once(self):
        no = (400, {}, {"type": "error", "error": {"type": "invalid_request_error",
                                                    "message": '"thinking.type.disabled" is not supported for this model.'}}, 0)
        ok = (200, {}, {"content": [{"type": "text", "text": "fine"}], "usage": {"input_tokens": 5, "output_tokens": 1}}, 0)
        facts = {"capabilities": {"thinking": {"types": {"disabled": self.YES}}}}
        bodies, result = self.sent("m", facts, plan=[no, ok])
        self.assertEqual((len(bodies), "thinking" in bodies[0], "thinking" in bodies[1], result[0]), (2, True, False, "fine"))
        self.assertEqual(ck.month_usage()["requests"], 1)  # only the answered one is counted
        other = (400, {}, {"type": "error", "error": {"type": "invalid_request_error", "message": "image too large"}}, 0)
        self.assertEqual(len(self.sent("m", facts, plan=[other, ok])[0]), 1)  # any other refusal is not repeated

    def test_real_commands_get_words_from_a_model_that_thinks(self):
        self.ready()
        self.png()
        code, out = self.run_tool("test")
        self.assertEqual(code, 0, out)
        self.assertIn("Claude answered: OK", out)
        self.assertIn("Claude answered: OK", self.run_tool("test", extra={"CLAUDEKEY_MODEL": "claude-opus-practice"})[1])
        for forced in ("claude-haiku-practice", "claude-opus-practice"):
            code, out = self.run_tool("read", "shot.png", "--chat", "--no-save", extra={"CLAUDEKEY_MODEL": forced})
            self.assertEqual(code, 0, out)
            self.assertIn("THEM: Call me at (225) 555-0142", out)
        ck.verify_key(GOOD)
        for model in ("claude-haiku-practice", "claude-opus-practice"):
            text, _, problem = ck.draft_replies(GOOD, model, "ME: Hi\nTHEM: Hello")
            self.assertEqual((text.count("\n"), problem), (2, ""))

    def test_practice_server_shows_the_fault_this_guards_against(self):
        body = {"model": "claude-haiku-practice", "max_tokens": 500, "messages": [{"role": "user", "content": "x"}]}
        reply = ck.api_call("POST", "/v1/messages", GOOD, body)
        self.assertEqual((ck.reply_text(reply["data"]), reply["data"]["stop_reason"]), ("", "max_tokens"))
        body.update(model="claude-opus-practice", thinking={"type": "disabled"})
        self.assertEqual(ck.api_call("POST", "/v1/messages", GOOD, body)["status"], 400)

    def test_a_reply_without_words_says_why(self):
        thought = [{"type": "thinking", "thinking": "", "signature": "x"}]
        for stop, words in (("refusal", "Claude declined this one"), ("max_tokens", "ran out of room"),
                            ("model_context_window_exceeded", "ran out of room"), ("end_turn", "found no text")):
            for content in (thought, []):
                _, (text, _, problem) = self.sent("m", {}, {"content": content, "stop_reason": stop, "usage": {}})
                self.assertEqual(text, "")
                self.assertIn(words, problem)
            _, (text, _, problem) = self.sent("m", {}, {"content": thought, "stop_reason": stop, "usage": {}},
                                              call=lambda root: ck.draft_replies(GOOD, "m", "THEM: Hi", root=root))
            self.assertIn(words if stop != "end_turn" else "returned nothing", problem)

    def test_a_reply_that_stops_early_is_marked(self):
        for stop, words in (("max_tokens", "CUT OFF"), ("model_context_window_exceeded", "CUT OFF"), ("refusal", "stopped before the end")):
            _, (text, note, _) = self.sent("m", {}, {"content": [{"type": "text", "text": "half"}], "stop_reason": stop, "usage": {}})
            self.assertEqual(text, "half")
            self.assertIn(words, note)
        self.assertNotIn("CUT OFF", self.sent("m", {}, {"content": [{"type": "text", "text": "all"}], "stop_reason": "end_turn"})[1][1])

    # ---- keys and accounts

    def test_whole_organization_key_is_named_and_not_saved(self):
        key = GOOD[:-4] + "ORGWIDE"
        self.set_clip(key)
        code, out = self.run_tool()
        self.assertEqual(code, 1)
        self.assertIn("NOT USABLE HERE: this key is for the whole organization", out)
        self.assertIn("under Scope pick one workspace, not Organization", out)
        self.assertEqual(self.files_holding(key), [])
        code, out = self.run_tool("--save-anyway")
        self.assertEqual((code, self.files_holding(key)), (1, []))

    def test_spend_limits_are_not_called_a_wait_a_minute_problem(self):
        def verdict(status, message, code=""):
            error = {"type": "x", "message": message}
            if code:
                error["details"] = {"error_code": code}
            return ck.verdict_of(ck._parsed(status, json.dumps({"type": "error", "error": error}).encode()))
        self.assertEqual(verdict(429, "You have reached your monthly spend cap."), "spend_limit")
        self.assertEqual(verdict(400, "You have reached your specified API usage limits."), "spend_limit")
        self.assertEqual(verdict(429, "no", "enforced_spend_limit_reached"), "spend_limit")
        self.assertEqual(verdict(402, "no", "linked_organization_spend_limit_reached"), "spend_limit")
        self.assertEqual(verdict(429, "This request would exceed your rate limit of 50 requests per minute"), "busy")
        self.assertEqual(verdict(400, "Your credit balance is too low to access the API."), "billing")
        self.assertEqual(verdict(400, "max_tokens is too large"), "rejected")
        self.assertEqual(verdict(401, "spend limit"), "bad_key")
        self.assertIn("spend_limit", ck.KEY_IS_REAL)
        self.assertNotIn("needs_workspace", ck.KEY_IS_REAL)

    def test_key_page_is_the_current_one(self):
        self.assertEqual(ck.KEY_PAGE, "https://platform.claude.com/keys/api-keys")

    def test_no_usable_model_is_a_problem(self):
        self.ready()
        server, root = serve(type("Blind", (Recorder,), {"hits": [], "plan": [(200, {}, {"data": [
            {"id": "a", "capabilities": {"image_input": self.NO}}]}, 0)]}))
        try:
            code, out = self.run_tool("check", root=root)
        finally:
            server.shutdown()
            server.server_close()
        self.assertEqual(code, 1)
        self.assertIn("for screenshots: none", out)
        self.assertIn("RESULT: 1 PROBLEM(S)", out)

    # ---- bad networks and odd replies

    def test_broken_connections_never_crash(self):
        self.ready()
        self.png()
        models = json.dumps({"data": [{"id": "claude-haiku-x"}]}).encode()
        good = b"HTTP/1.1 200 OK\r\ncontent-length: %d\r\n\r\n%s" % (len(models), models)
        cut = b"HTTP/1.1 200 OK\r\ncontent-length: 500\r\n\r\n{\"data\": ["
        for raw in (b"\x00\x01 garbage\r\n\r\n", cut, b"HTTP/1.1 200 OK\r\ntransfer-encoding: chunked\r\n\r\n400\r\n{", b"HTTP/1.1 abc\r\n\r\n"):
            server = RawServer(lambda head, raw=raw: raw)
            code, out = self.run_tool("check", root=server.root)
            server.close()
            self.assertEqual(code, 1)
            self.assertIn("live check: COULD NOT CHECK: the connection broke off before the whole answer arrived. Try again", out)
        server = RawServer(lambda head: good if head.startswith(b"GET") else cut)
        code, out = self.run_tool("read", "shot.png", root=server.root)
        server.close()
        self.assertEqual(code, 1)
        self.assertIn("the connection broke off", out)
        server = RawServer(lambda head: b"")
        code, out = self.run_tool("check", root=server.root)
        server.close()
        self.assertEqual(code, 1)

    def test_odd_reply_bodies_never_crash(self):
        for data in ({"content": 5}, {"content": "OK"}, {"content": {"a": 1}}, {"content": [1, None, {"type": "text", "text": 5}]},
                     {"usage": [1]}, {"usage": 7}, {"usage": {"input_tokens": "a", "output_tokens": None}}, {}):
            self.assertIsInstance(ck.reply_text(data), str)
            self.assertRegex(ck.usage_line(data), r"^\? tokens in, \? out$")
            before = ck.month_usage()["requests"]
            ck.record_usage(data)
            self.assertEqual(ck.month_usage()["requests"], before + 1)

    def test_odd_capabilities_never_crash(self):
        for caps in (None, [1], 3, {"image_input": None}, {"image_input": True}, {"image_input": self.YES}, {"image_input": {"supported": None}}):
            self.assertEqual(ck.pick_model([{"id": "a", "capabilities": caps}]), "a", caps)
        for caps in ({"image_input": False}, {"image_input": self.NO}):
            self.assertEqual(ck.pick_model([{"id": "a", "capabilities": caps}]), "", caps)
            self.assertEqual(ck.pick_model([{"id": "a", "capabilities": caps}], need_images=False), "a", caps)
        self.assertEqual(ck.pick_model([{"id": "a", "capabilities": {"pdf_input": self.NO}}], need_pdf=True), "")

    # ---- the start-up file

    def test_no_line_of_yours_is_lost_when_a_marker_is_missing(self):
        mine = ["alias ll='ls -l'", "export PATH=$PATH:~/bin", "alias gs='git status'"]
        start, end, line = ck.BLOCK_START, ck.BLOCK_END, "export %s=%s" % (ck.ENV_NAME, GOOD2)
        shapes = {"no end": [mine[0], start, line, mine[1], mine[2]], "no start": [mine[0], line and end, mine[1], mine[2]],
                  "no key line": [mine[0], start, mine[1], mine[2]], "yours inside": [mine[0], start, line, mine[1], end, mine[2]],
                  "two starts": [start, line, mine[0], start, line, end, mine[1], mine[2]]}
        for name, lines in shapes.items():
            with open(ck.profile_path(), "w") as stream:
                stream.write("\n".join(lines) + "\n")
            ck.profile_set(GOOD)
            with open(ck.profile_path()) as stream:
                text = stream.read()
            for wanted in mine:
                self.assertEqual(text.count(wanted), 1, (name, wanted))
            self.assertNotIn(GOOD2, text, name)
            self.assertEqual((text.count(start), text.count(end), text.count(GOOD)), (1, 1, 1), name)
            self.assertEqual(ck.profile_status(GOOD), ("ok", 0), name)
            ck.profile_remove()
            with open(ck.profile_path()) as stream:
                self.assertEqual(stream.read(), "\n".join(mine) + "\n", name)

    def test_your_own_key_line_after_a_cut_block_is_not_taken(self):
        with open(ck.profile_path(), "w") as stream:
            stream.write("\n".join([ck.BLOCK_START, "export %s=old" % ck.ENV_NAME, "alias a=b", "export %s=mine" % ck.ENV_NAME]) + "\n")
        ck.profile_set(GOOD)
        with open(ck.profile_path()) as stream:
            text = stream.read()
        self.assertIn("export %s=mine" % ck.ENV_NAME, text)
        self.assertNotIn("=old", text)
        self.assertEqual(ck.profile_status(GOOD), ("ok", 1))

    def test_forget_says_what_it_leaves(self):
        with open(ck.profile_path(), "w") as stream:
            stream.write("export %s=%s\n" % (ck.ENV_NAME, GOOD2))
        self.ready()
        code, out = self.run_tool("forget")
        self.assertEqual(code, 0)
        self.assertIn("Your own line(s) in .profile still set %s" % ck.ENV_NAME, out)
        self.assertIn("(.profile.before-claudekey) also holds a key", out)
        self.assertNotIn("NOT REMOVED", out)
        self.assert_key_never_shown()
        os.remove(ck.profile_path())
        os.remove(ck.profile_path() + ".before-claudekey")
        self.ready()
        out = self.run_tool("forget")[1]
        self.assertNotIn("Your own line", out)
        self.assertNotIn("before-claudekey", out)

    def test_forget_admits_when_a_file_will_not_go(self):
        self.ready()
        os.remove(ck.key_path())
        os.makedirs(ck.key_path())
        with mock.patch.object(ck, "profile_remove", side_effect=OSError(1, "no")), mock.patch.object(ck, "load_saved_key", return_value=GOOD):
            out = self.inside("forget")[1]
        self.assertIn("NOT REMOVED: a saved key file is still on this device", out)
        self.assertIn("NOT REMOVED: this tool's line in .profile", out)

    def test_forget_counts_only_the_named_keys_that_went(self):
        self.ready()
        os.makedirs(os.path.join(ck.keys_dir(), "stuck"))  # a folder in place of a key file cannot be removed
        ck.write_private(ck._named_key_path("work"), GOOD2 + "\n")
        out = self.inside("forget")[1]
        self.assertIn("1 named key(s)", out)
        self.assertIn("NOT REMOVED: a saved key file", out)

    # ---- a full or locked device

    def inside(self, *args, stdin=""):
        """Run a command in this process, so a full device can be imitated."""
        out = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO(stdin)), contextlib.redirect_stdout(out):
            code = ck.main(list(args))
        self.outputs.append(out.getvalue())
        return code, out.getvalue()

    def test_a_full_device_is_named_and_never_crashes(self):
        self.ready()
        os.makedirs(ck.keys_dir())
        ck.write_private(ck._named_key_path("work"), GOOD2 + "\n")
        ck.write_private(ck.rates_path(), '{"in": 1, "out": 5}\n')
        full = OSError(28, "No space left on device")
        for args in (["me", "2255550199"], ["tone", "warm"], ["cap", "5"], ["cap", "--dollars", "5"], ["rates", "1", "5"],
                     ["save-as", "x"], ["use", "work"]):
            with mock.patch.object(ck, "write_private", side_effect=full):
                code, out = self.inside(*args)
            self.assertEqual(code, 1, args)
            self.assertIn("STOPPED: this device could not write or read a file (No space left on device)", out)
        with mock.patch.object(ck, "write_private", side_effect=full):
            code, out = self.inside("check", "--offline")
        self.assertIn("This report could not be saved as a file (No space left on device)", out)
        self.assertNotIn("Saved as claudekey_report.txt", out)
        self.assert_key_never_shown()

    def test_only_a_full_device_is_told_to_free_space(self):
        for number, words in ((28, "Free some space"), (13, "Close other a-Shell windows"), (21, "Close other a-Shell windows")):
            with mock.patch.object(ck, "write_private", side_effect=OSError(number, "reason")):
                out = self.inside("cap", "5")[1]
                self.assertIn(words, out, number)
                self.assertIn(words, self.inside("--stdin", stdin=GOOD + "\n")[1], number)
            self.assertEqual("Free some space" in out, number == 28)

    def test_piping_into_something_that_stops_is_quiet(self):
        with mock.patch.dict(ck.COMMANDS, {"usage": mock.Mock(side_effect=BrokenPipeError(32, "Broken pipe"))}):
            self.assertEqual(self.inside("usage"), (1, ""))

    def test_the_wait_fits_the_reply_that_is_allowed(self):
        waits = []

        def answer(method, path, key, body, timeout, root):
            waits.append((body["max_tokens"], timeout))
            return {"status": 200, "data": {"content": [{"type": "text", "text": "x"}], "usage": {}}, "kind": "", "note": ""}
        paper = os.path.join(self.home, "p.pdf")
        with open(paper, "wb") as stream:
            stream.write(b"%PDF-1.7\n")
        with mock.patch.object(ck, "api_call_patiently", side_effect=answer):
            ck.read_pictures(GOOD, "m", [self.png()])
            ck.read_pictures(GOOD, "m", [paper])
            ck.draft_replies(GOOD, "m", "THEM: hi")
        self.assertEqual([room for room, _ in waits], [8000, 16000, 4000])
        for room, wait in waits:
            self.assertGreaterEqual(wait, room / 40)  # a slow 40 tokens a second still arrives in time
            self.assertLess(wait, 600)

    def test_a_lost_paid_reply_says_it_may_be_billed(self):
        for kind in ("timeout", "cut_off"):
            lost = {"status": 0, "data": None, "kind": kind, "note": "x"}
            self.assertIn("may have been billed", ck.paid_problem(lost))
        for kind in ("offline", "tls"):
            self.assertNotIn("billed", ck.paid_problem({"status": 0, "data": None, "kind": kind, "note": "x"}))

    def test_words_are_only_put_in_claudes_mouth_when_it_answered(self):
        self.ready()
        models = json.dumps({"data": [{"id": "claude-haiku-x"}]}).encode()
        good = b"HTTP/1.1 200 OK\r\ncontent-length: %d\r\n\r\n%s" % (len(models), models)
        no = b'{"type": "error", "error": {"type": "invalid_request_error", "message": "bad thing"}}'
        for raw, words, never in ((b"HTTP/1.1 200 OK\r\ncontent-length: 500\r\n\r\n{", "Detail: IncompleteRead\nIt may have been billed all the same.", "servers said"),
                                  (b"HTTP/1.1 400 X\r\ncontent-length: %d\r\n\r\n%s" % (len(no), no), "Claude's servers said: bad thing", "billed all the same")):
            server = RawServer(lambda head, raw=raw: good if head.startswith(b"GET") else raw)
            code, out = self.run_tool("test", root=server.root)
            server.close()
            self.assertEqual(code, 1)
            self.assertIn(words, out)
            self.assertNotIn(never, out)

    def test_setup_says_exactly_what_was_saved(self):
        full = OSError(28, "No space left on device")
        with mock.patch.object(ck, "write_private", side_effect=full):
            code, out = self.inside("--stdin", stdin=GOOD + "\n")
        self.assertEqual(code, 1)
        self.assertIn("3. NOT SAVED", out)
        self.assertNotIn("3. Saved", out)
        with mock.patch.object(ck, "profile_set", side_effect=full):
            code, out = self.inside("--stdin", stdin=GOOD + "\n")
        self.assertEqual((code, ck.load_saved_key()), (1, GOOD))
        self.assertIn("The key is saved for this tool, but the start-up file (.profile) could not be written", out)
        self.assertNotIn("3. Saved", out)
        ck.write_private(ck._named_key_path("b"), GOOD2 + "\n")
        with mock.patch.object(ck, "profile_set", side_effect=full):
            code, out = self.inside("use", "b")
        self.assertEqual(code, 1)
        self.assertIn("Now using b in this tool, but the start-up file", out)

    def test_odd_saved_numbers_never_crash(self):
        month = time.strftime("%Y-%m")
        ck.write_private(ck.usage_path(), '{"%s": {"requests": 1e400, "in": 5, "out": -2}}' % month)
        self.assertEqual(ck.month_usage(), {"requests": 0, "in": 5, "out": 0})
        for text in ('{"in": Infinity, "out": 1}', '{"in": NaN, "out": 1}', '{"in": 1, "out": -1}', "[1]", "{}"):
            ck.write_private(ck.rates_path(), text)
            self.assertIsNone(ck.load_rates(), text)
        for text in ("nan", "inf", "-3", "x", ""):
            ck.write_private(ck.dollar_cap_path(), text)
            self.assertEqual(ck.load_dollar_cap(), 0.0, text)
        ck.write_private(ck.dollar_cap_path(), "2.50\n")
        self.assertEqual(ck.load_dollar_cap(), 2.5)

    # ---- what is said about the clipboard and the screen

    def test_clipboard_claims_are_true(self):
        for name, body in (("pbcopy", "cat > /dev/null; exit 0"),):  # says yes, does nothing
            with open(os.path.join(self.bin, name), "w") as stream:
                stream.write("#!/bin/sh\n%s\n" % body)
        self.set_clip(GOOD)
        code, out = self.run_tool()
        self.assertEqual(code, 0, out)
        self.assertNotIn("Clipboard cleared", out)
        self.assertIn("The key may still be on the clipboard", out)
        with open(os.path.join(self.bin, "pbcopy"), "w") as stream:
            stream.write("#!/bin/sh\nexit 1\n")
        out = self.run_tool("check", "--copy")[1]
        self.assertIn("It could not be copied on this device", out)
        self.assertNotIn("Copied. Paste it", out)
        self.assertNotIn("could not be copied", self.run_tool("check")[1])

    def test_empty_clipboard_is_not_called_blocked(self):
        code, out = self.run_tool()
        self.assertEqual(code, 1)
        self.assertIn("No key on the clipboard.", out)
        self.assertNotIn("did not let the tool read", out)
        self.assertIn("clipboard tools: ok", self.run_tool("check", "--offline")[1])

    def test_a_refused_paste_says_so(self):
        self.stand_in("pbpaste", 'echo "(null)"')
        code, out = self.run_tool()
        self.assertEqual(code, 1)
        self.assertIn("did not let the tool read the clipboard", out)
        self.assertIn("tap Allow Paste", out)
        self.assertIn("  pbpaste | python3 ~/Documents/claudekey.py --stdin\n", out)
        self.assertNotIn("No key on the clipboard", out)

    def test_clearing_is_not_claimed_when_the_clipboard_cannot_be_read_back(self):
        self.set_clip(GOOD)
        once = pbpaste_script(self.clip) + '\nprintf "#!/bin/sh\\necho \\"(null)\\"\\n" > "$0"'
        self.stand_in("pbpaste", once)
        code, out = self.run_tool()
        self.assertEqual(code, 0, out)
        self.assertIn("The key may still be on the clipboard", out)
        self.assertNotIn("Clipboard cleared", out)

    def test_only_setup_ever_reads_the_clipboard(self):
        """A read makes iOS ask for permission to paste, so nothing else may do it."""
        self.set_clip("something private")
        for args in (("check",), ("check", "--offline"), ("selftest",), ("usage",), ("keys",), ("--help",), ("forget",)):
            self.run_tool(*args)
            self.assertEqual(self.clipboard_reads(), 0, args)
        self.run_tool()
        self.assertEqual(self.clipboard_reads(), 1)

    def test_a_wrong_exit_code_from_the_clipboard_does_not_matter(self):
        """Older a-Shell versions share one exit code between commands running at once."""
        self.stand_in("pbpaste", pbpaste_script(self.clip) + "\nexit 1")
        self.stand_in("pbcopy", 'cat > "%s"\nexit 1' % self.clip)
        self.set_clip(GOOD)
        code, out = self.run_tool()
        self.assertEqual(code, 0, out)
        self.assertIn("3. Saved on this device", out)
        self.assertIn("Clipboard cleared", out)
        self.assertEqual(self.get_clip(), "")
        out = self.run_tool("check", "--copy")[1]
        self.assertIn("Copied. Paste it to Claude.", out)
        self.assertIn("claudekey %s report" % ck.VERSION, self.get_clip())
        self.assert_key_never_shown()

    def test_every_command_the_tool_prints_has_its_full_path(self):
        """A tapped link leaves a-Shell in another folder, where the short name is not found."""
        with open(TOOL, encoding="utf-8") as stream:
            source = stream.read()
        self.assertEqual(re.findall(r"python3 (?!~/Documents/claudekey\.py|this)[^\s\"]*claudekey[^\s\"]*", source), [])
        self.assertGreater(source.count("python3 ~/Documents/claudekey.py"), 50)
        docs, group = os.path.join(self.home, "Documents"), os.path.join(self.home, "group")
        os.mkdir(docs)
        os.mkdir(group)
        shutil.copy(TOOL, os.path.join(docs, "claudekey.py"))
        self.stand_in("python3", 'exec "%s" "$@"' % sys.executable)
        os.chmod(os.path.join(self.bin, "python3"), 0o755)  # noqa: S103
        env = {"HOME": self.home, "PATH": self.bin + ":/usr/bin:/bin", "CLAUDEKEY_BASE_URL": self.root}
        self.set_clip(GOOD)

        def typed(line):
            done = subprocess.run(["sh", "-c", line], cwd=group, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, universal_newlines=True, timeout=60, check=False)
            self.outputs.append(done.stdout)
            return done.returncode, done.stdout

        code, out = typed("python3 ~/Documents/claudekey.py")
        self.assertEqual(code, 0, out)
        following = out.split("Next: open a NEW a-Shell window, then run\n")[1].split("\n")[0].strip()
        code, out = typed(following)
        self.assertEqual(code, 0, out)
        self.assertEqual(os.listdir(group), [], "nothing is written where Files cannot show it")
        self.assert_key_never_shown()

    def test_an_emoji_never_stops_a_paid_read(self):
        ck._model_facts.clear()
        code = ("import sys, importlib.util as u; s=u.spec_from_file_location('c', %r); c=u.module_from_spec(s); s.loader.exec_module(c); "
                "c.say('caf\\u00e9 \\U0001F600 ok'); c.say('half \\ud83d ok')" % TOOL)
        for coding in ("ascii", "latin-1", "utf-8"):
            done = subprocess.run([sys.executable, "-c", code], env=dict(os.environ, PYTHONIOENCODING=coding, PYTHONUTF8="0"),
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
            self.assertEqual((done.returncode, done.stderr), (0, b""), coding)
            self.assertEqual(done.stdout.count(b"ok"), 2, coding)

    def test_no_room_for_ocr_plus_is_a_message(self):
        os.makedirs(os.path.join(self.home, "ocrplus"))
        open(os.path.join(self.home, "ocrplus", "ocr_plus.py"), "w").close()
        with mock.patch.object(ck.tempfile, "mkstemp", side_effect=OSError(28, "No space left on device")):
            self.assertEqual(ck.run_plus("THEM: hi"), ("", "no room to work in the a-Shell folder (No space left on device)"))

    def test_ocr_plus_has_room_to_grow(self):
        self.assertGreaterEqual(ck.MAX_PLUS_BYTES, 8 * 1024 * 1024)
        Recorder.hits, Recorder.plan = [], [(200, {}, b"x" * (3 * 1024 * 1024), 0)]
        server, root = serve(Recorder)
        try:
            self.assertEqual(len(ck.fetch_public(root + "/ocr_plus.py")), 3 * 1024 * 1024)
        finally:
            server.shutdown()
            server.server_close()


class OneButton(Sandbox):
    """go: the one button that does the whole setup and opens the website with the result."""

    def setUp(self):
        super().setUp()
        self.opened = os.path.join(self.bin, "opened.txt")
        self.stand_in("openurl", 'echo "$1" >> "%s"' % self.opened)
        os.chmod(os.path.join(self.bin, "openurl"), 0o755)  # noqa: S103
        os.makedirs(os.path.join(self.home, "ocrplus"))
        with open(os.path.join(self.home, "ocrplus", "ocr_plus.py"), "w") as stream:
            stream.write("print('here')\n")

    def addresses(self):
        if not os.path.exists(self.opened):
            return []
        with open(self.opened) as stream:
            return stream.read().split()

    def go(self, clip="", *args, **more):
        self.set_clip(clip)
        before = len(self.addresses())
        code, out = self.run_tool("go", *args, **more)
        new = self.addresses()[before:]
        self.assertLessEqual(len(new), 1, "the website is opened once")
        return code, out, new[0].rsplit("-", 1)[1] if new else ""

    def paid(self):
        return [s for s in ck.PracticeHandler.seen if s[1] == "/v1/messages"]

    def test_each_outcome_is_named_once_and_nothing_is_paid(self):
        for marker, want in (("BADKEY", "bad_key"), ("ORGWIDE", "needs_workspace"), ("BROKEN", "cut_off")):
            code, out, word = self.go("sk-ant-api03-" + marker + "x" * 60)
            self.assertEqual((code, word), (1, want), out)
            self.assertIn("SETUP: claudekey ok, OCR Plus ok, key PROBLEM", out)
            self.assertEqual(ck.load_saved_key(), "", "a key that failed is not kept")
        for piece, reason in (("sk-ant-api03-short", "too short"), ("my key is sk-ant-api03-ab", "too short"), (GOOD[:24], "too short"),
                              ("sk-ant-api03-abc...WXYZ" + "." * 40, "characters a key never contains"),
                              ("sk-ant-admin01-" + "q" * 60, "Admin key"), (GOOD + GOOD2, "two keys run together")):
            code, out, word = self.go(piece)
            self.assertEqual((code, word), (1, "shape"), out)
            self.assertIn("What you copied cannot be used: ", out)
            self.assertIn(reason, out)
            self.assertIn("Copy the whole Claude API key again", out)
            self.assertNotIn(piece, out)
        code, out, word = self.go("")
        self.assertEqual((code, word), (1, "none"), out)
        self.assertIn("One thing is left: your key.", out)
        self.assertIn(ck.KEY_PAGE, out)
        code, out, word = self.go("dinner at eight?")
        self.assertEqual((code, word), (1, "none"), out)
        self.assertEqual(self.get_clip(), "dinner at eight?")
        code, out, word = self.go(GOOD)
        self.assertEqual((code, word), (0, "valid"), out)
        self.assertIn("SETUP: claudekey ok, OCR Plus ok, key ok", out)
        self.assertNotIn("open a NEW a-Shell window", out, "one button never hands out homework")
        self.assertEqual(self.get_clip(), "")
        self.assertEqual(self.paid(), [], "setup never sends a paid request")
        self.assert_key_never_shown()

    def test_a_refused_paste_is_not_called_no_key(self):
        self.stand_in("pbpaste", "echo '(null)'")
        code, out = self.run_tool("go")
        self.assertEqual(code, 1)
        self.assertTrue(self.addresses()[0].endswith("-blocked"))
        self.assertIn("tap Allow Paste", out)
        self.assertNotIn("(null)", out)

    def test_a_slow_answer_to_the_paste_question_is_waited_for(self):
        self.assertGreaterEqual(ck.PASTE_WAIT, 60)
        self.set_clip(GOOD)
        self.stand_in("pbpaste", 'sleep 9\ncat "%s"' % self.clip)
        code, out = self.run_tool("go")
        self.assertEqual(code, 0, out)
        self.assertTrue(self.addresses()[0].endswith("-valid"))

    def test_a_saved_key_is_checked_and_the_clipboard_left_alone(self):
        self.go(GOOD)
        reads = self.clipboard_reads()
        code, out, word = self.go(GOOD2)
        self.assertEqual((code, word), (0, "valid"), out)
        self.assertEqual(ck.load_saved_key(), GOOD)
        self.assertEqual(self.clipboard_reads(), reads, "no paste question when nothing is missing")
        self.assertEqual(self.get_clip(), GOOD2)
        self.assert_key_never_shown()

    def test_a_dead_saved_key_is_replaced_by_the_new_one(self):
        dead = "sk-ant-api03-BADKEY" + "y" * 60
        ck.save_key(dead)
        ck.profile_set(dead)
        code, out, word = self.go("")
        self.assertEqual((code, word), (1, "bad_key"), out)
        self.assertIn("Make a new key", out)
        code, out, word = self.go(dead)
        self.assertEqual((code, word), (1, "bad_key"), "the same dead key again changes nothing")
        code, out, word = self.go(GOOD)
        self.assertEqual((code, word), (0, "valid"), out)
        self.assertEqual(ck.load_saved_key(), GOOD)
        self.assertEqual(ck.profile_status(GOOD), ("ok", 0))
        self.assert_key_never_shown(GOOD, dead)

    def test_a_missing_start_up_line_is_put_back(self):
        self.go(GOOD)
        os.remove(ck.profile_path())
        code, out, word = self.go("")
        self.assertEqual((code, word), (0, "valid"), out)
        self.assertIn("Put the key back into the start-up file", out)
        self.assertEqual(ck.profile_status(GOOD), ("ok", 0))

    def test_a_start_up_file_that_cannot_be_written_is_named(self):
        self.go(GOOD)
        os.remove(ck.profile_path())
        os.mkdir(ck.profile_path())  # nothing can be written there, not even by an owner with every right
        code, out, word = self.go("")
        self.assertEqual((code, word), (1, "not_saved"), out)
        self.assertIn("The start-up file (.profile) could not be written", out)
        self.assertIn("could not be saved everywhere", out)
        self.assertEqual(ck.load_saved_key(), GOOD)
        code, out, word = self.go("", root="http://127.0.0.1:9")
        self.assertEqual((code, word), (1, "offline"), "a key that was not checked is not said to work")
        self.assertNotIn("The key works", out)
        self.assert_key_never_shown()

    def test_a_dead_key_is_not_put_back_into_the_start_up_file(self):
        dead = "sk-ant-api03-BADKEY" + "y" * 60
        ck.save_key(dead)
        code, out, word = self.go("")
        self.assertEqual((code, word), (1, "bad_key"), out)
        self.assertEqual(ck.profile_status(dead)[0], "missing")
        os.mkdir(ck.profile_path())
        code, out, word = self.go("")
        self.assertEqual((code, word), (1, "bad_key"), "a full or locked start-up file does not hide a dead key")
        self.assert_key_never_shown(dead)

    def test_no_signal_keeps_the_saved_key(self):
        self.go(GOOD)
        code, out, word = self.go("", root="http://127.0.0.1:9")
        self.assertEqual((code, word), (1, "offline"), out)
        self.assertIn("could not be checked", out)
        self.assertEqual(ck.load_saved_key(), GOOD)

    def test_a_start_up_file_that_cannot_be_written(self):
        os.mkdir(ck.profile_path())
        code, out, word = self.go(GOOD)
        self.assertEqual((code, word), (1, "not_saved"), out)
        self.assertIn("The key works but could not be saved everywhere", out)

    def test_ocr_plus_is_fetched_only_when_missing(self):
        code, out, _ = self.go(GOOD, extra={"CLAUDEKEY_PLUS_URL": "http://127.0.0.1:9/"})
        self.assertEqual(code, 0, out)
        self.assertNotIn("Downloading OCR Plus", out)
        shutil.rmtree(os.path.join(self.home, "ocrplus"))
        code, out, word = self.go("", extra={"CLAUDEKEY_PLUS_URL": "http://127.0.0.1:9/"})
        self.assertEqual((code, word), (1, "valid"), out)
        self.assertIn("OCR Plus PROBLEM, key ok", out)
        self.assertIn("-problem-valid", self.addresses()[-1])

    def test_the_downloaded_file_finishes_the_whole_setup(self):
        arrived = os.path.join(self.home, "claudekey.new")
        shutil.copyfile(TOOL, arrived)
        self.set_clip(GOOD)
        env = dict(os.environ, PATH=self.bin + ":/usr/bin:/bin", CLAUDEKEY_PLUS_URL="http://127.0.0.1:9/")
        done = subprocess.run([sys.executable, arrived, "finish-install", "", "go"], env=env, cwd=self.home, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, universal_newlines=True, timeout=240, check=False)
        self.assertIn("Installed claudekey %s." % ck.VERSION, done.stdout)
        count = re.search(r"PRACTICE RUN: (\d+) of \1 passed", done.stdout).group(1)
        self.assertIn("Downloading OCR Plus", done.stdout, "a fresh install brings OCR Plus up to date as well")
        self.assertIn("SETUP: claudekey ok, OCR Plus PROBLEM, key ok", done.stdout)
        self.assertTrue(self.addresses()[0].endswith("-%s-%s-problem-valid" % (count, count)), self.addresses())
        self.assertEqual(done.returncode, 1)
        self.assertEqual(ck.load_saved_key(), GOOD)
        self.assertNotIn(GOOD, done.stdout)
        self.assertFalse(os.path.exists(arrived))

    def test_stay_does_not_leave_a_shell(self):
        code, out, word = self.go(GOOD, "--stay")
        self.assertEqual((code, word), (0, ""), out)
        self.assertEqual(self.addresses(), [])
        self.assertIn("SETUP:", out)

    def test_the_address_holds_nothing_private(self):
        self.run_tool("me", "2255550199")
        self.go(GOOD)
        self.run_tool("test", "--back")
        for address in self.addresses():
            self.assertRegex(address, r"^https://ryanhebert0511\.github\.io/h/claudekey/#(setup-\d+%2E\d+%2E\d+-0-0-ok-valid|tested-ok%2E)$")
            self.assertIn("%", address, "without a % code a-Shell's openurl would rewrite the #")
            for private in (GOOD, GOOD[-4:], "5550199", self.home):
                self.assertNotIn(private, address)

    def test_the_tiny_test_reports_back(self):
        code, _ = self.run_tool("test", "--back")
        self.assertEqual(code, 1)
        self.assertTrue(self.addresses()[-1].endswith("#tested-none%2E"))
        self.go(GOOD)
        code, _ = self.run_tool("test")
        self.assertEqual((code, len(self.addresses())), (0, 2), "without --back it stays in a-Shell")
        code, _ = self.run_tool("test", "--back")
        self.assertEqual(code, 0)
        self.assertTrue(self.addresses()[-1].endswith("#tested-ok%2E"))
        self.run_tool("cap", "2")
        code, out = self.run_tool("test", "--back")
        self.assertEqual(code, 1, out)
        self.assertTrue(self.addresses()[-1].endswith("#tested-capped%2E"))
        self.assertEqual(len(self.paid()), 2)

    def test_without_openurl_the_address_is_printed(self):
        os.remove(os.path.join(self.bin, "openurl"))
        _, out, _ = self.go(GOOD)
        self.assertRegex(out, r"Open this page to carry on: https://ryanhebert0511\.github\.io/h/claudekey/#setup-")


class ReadAsAPage(Sandbox):
    """read --page: the same reading as a page that opens in a-Shell's own browser."""

    def setUp(self):
        super().setUp()
        self.shown = os.path.join(self.bin, "shown.txt")
        self.stand_in("internalbrowser", 'echo "$1" >> "%s"' % self.shown)
        os.chmod(os.path.join(self.bin, "internalbrowser"), 0o755)  # noqa: S103
        self.set_clip(GOOD)
        self.run_tool()

    def page(self):
        with open(ck.page_path(), encoding="utf-8") as stream:
            return stream.read()

    def test_page_has_the_chat_the_number_and_no_key(self):
        self.png("IMG_1.png")
        code, out = self.run_tool("read", "--latest", "--chat", "--page")
        self.assertEqual(code, 0, out)
        self.assertIn("Opened as a page.", out)
        self.assertIn("THEM: Call me at (225) 555-0142", out, "the text is printed as well")
        with open(self.shown) as stream:
            self.assertEqual(stream.read().strip(), ck.page_path())
        page = self.page()
        self.assertIn('<div class="say me">Hey there</div>', page)
        self.assertIn('<div class="say">Call me at (225) 555-0142</div>', page)
        self.assertIn("They sent a phone number<b>225-555-0142</b>", page)
        self.assertNotIn(GOOD, page)
        self.assertNotIn("http", re.sub(r'http-equiv="Content-Security-Policy"', "", page), "nothing on it points outside")
        self.assertEqual(os.stat(ck.page_path()).st_mode & 0o077, 0, "only this app can read it")

    def test_drafts_are_separate_and_only_when_no_number_came(self):
        self.png("IMG_1.png")
        self.run_tool("read", "IMG_1.png", "--chat", "--drafts", "--page")
        self.assertNotIn("Reply drafts", self.page(), "she sent a number, so no reply")
        self.run_tool("read", "IMG_1.png", "--chat", "--drafts", "--page", "--skip", "2255550142")
        page = self.page()
        self.assertEqual(page.count('class="draft"'), 3)
        self.assertEqual(page.count("Copy this one"), 3)

    def test_nothing_from_a_picture_can_run_on_the_page(self):
        nasty = 'THEM: <img src=x onerror="alert(1)"></div><script>alert(2)</script>\nME: a & b "c"'
        reading = {"title": "<b>IMG</b>.png", "text": nasty, "note": "<i>n</i>", "theirs": ["225-555-0142"], "card": "<u>x</u>.vcf",
                   "drafts": "1. <script>a</script>\n2. two\n3. three", "plus": "<script>p</script>"}
        page = ck.page_html([reading, reading])
        self.assertEqual(page.count("<script"), 1, "only its own script")
        for tag in ("<img", "<b>IMG", "<i>", "<u>"):
            self.assertNotIn(tag, page)
        ids = re.findall(r'\sid="([^"]+)"', page)
        self.assertEqual(len(ids), len(set(ids)), "each copy button has its own text")
        for wanted in re.findall(r'data-copy="([^"]+)"', page):
            self.assertIn(wanted, ids)
        codes = set(re.findall(r"nonce[-=]\"?([A-Za-z0-9+/]{24})", page))
        self.assertEqual(len(codes), 1)
        self.assertNotEqual(codes, set(re.findall(r"nonce[-=]\"?([A-Za-z0-9+/]{24})", ck.page_html([reading]))), "a new code each time")
        self.assertIn("default-src 'none'", page)

    def test_several_pictures_are_on_one_page_and_forget_removes_it(self):
        for name in ("a.png", "b.png"):
            self.png(name)
        self.run_tool("read", "a.png", "b.png", "--chat", "--page")
        page = self.page()
        self.assertIn("a.png", page)
        self.assertIn("b.png", page)
        self.run_tool("forget")
        self.assertFalse(os.path.exists(ck.page_path()))

    def test_a_key_in_a_picture_is_hidden_on_the_page(self):
        ck.remember_secret(GOOD2)
        reading = {"title": "x.png", "text": "ME: my key is " + GOOD2, "note": "", "theirs": [], "card": "", "drafts": "", "plus": ""}
        with contextlib.redirect_stdout(io.StringIO()):
            ck.show_page([reading])
        self.assertIn("my key is", self.page())
        self.assertNotIn(GOOD2, self.page())

    def test_no_page_when_nothing_was_read(self):
        code, _ = self.run_tool("read", "missing.png", "--page")
        self.assertEqual(code, 1)
        self.assertFalse(os.path.exists(ck.page_path()))
        self.assertFalse(os.path.exists(self.shown))

    def test_without_internalbrowser_it_says_where_the_page_is(self):
        os.remove(os.path.join(self.bin, "internalbrowser"))
        self.png("IMG_1.png")
        code, out = self.run_tool("read", "--latest", "--page")
        self.assertEqual(code, 0)
        self.assertIn("The page is saved as claudekey_page.html, but it could not be opened here.", out)

    def test_the_page_is_never_read_as_a_new_picture(self):
        self.png("IMG_1.png")
        self.run_tool("read", "--new", "--page")
        _, out = self.run_tool("read", "--new", "--page")
        self.assertIn("No new pictures since the last run.", out)

    def test_split_drafts(self):
        self.assertEqual(ck.split_drafts("1. one\n2) two\nmore\n3. three"), ["one", "two\nmore", "three"])
        self.assertEqual(ck.split_drafts("just one, no numbers"), ["just one, no numbers"])
        self.assertEqual(ck.split_drafts(""), [])
        self.assertEqual(ck.split_drafts(None or " "), [])


class SlowHelpers(Sandbox):
    """In a-Shell every command is a thread of the app, so a kill signal aimed at a helper closes a-Shell.
    A helper that takes its time, such as pbpaste while iOS asks to Allow Paste, must only ever be waited for."""

    def slow(self, name, seconds, words):
        path = os.path.join(self.bin, name)
        with open(path, "w") as stream:
            stream.write("#!/bin/sh\nsleep %s\nprintf '%%s' '%s'\n" % (seconds, words))
        os.chmod(path, 0o755)  # noqa: S103

    def no_signals(self):
        """A start-up file that ends the tool, loudly, the moment it sends any signal."""
        folder = os.path.join(self.bin, "app")
        os.mkdir(folder)
        with open(os.path.join(folder, "sitecustomize.py"), "w") as stream:
            stream.write("import os\ndef closed(*a):\n    os.write(1, b'APP CLOSED')\n    os._exit(137)\nos.kill = os.killpg = closed\n")
        return {"PYTHONPATH": folder}

    def test_a_slow_allow_paste_answer_still_saves_the_key(self):
        self.slow("pbpaste", 13, GOOD)  # longer than the old limits: 8 seconds for the helper, 12 for the tool
        code, out = self.run_tool(extra=self.no_signals())
        self.assertNotIn("APP CLOSED", out)
        self.assertEqual(code, 0, out)
        self.assertIn("1. Key found (clipboard)", out)
        self.assertIn("3. Saved on this device.", out)
        self.assert_key_never_shown()

    def test_a_stuck_helper_is_left_alone(self):
        self.slow("stuck", 6, "late")
        sent = []
        real = os.kill
        os.kill = lambda *a: sent.append(a)
        os.environ["PATH"] = self.bin + ":" + os.environ["PATH"]
        try:
            began = time.time()
            self.assertIsNone(ck._run_raw(["stuck"], patience=2))
            self.assertLess(time.time() - began, 5)
            time.sleep(5)
        finally:
            os.kill = real
        self.assertEqual(sent, [])

    def test_helper_results(self):
        os.environ["PATH"] = self.bin + ":" + os.environ["PATH"]
        with open(os.path.join(self.bin, "both"), "w") as stream:
            stream.write("#!/bin/sh\ncat\necho bad >&2\nexit 3\n")
        os.chmod(os.path.join(self.bin, "both"), 0o755)  # noqa: S103
        self.assertEqual(ck._run_raw(["both"], text="in\n"), (3, "in\n", "bad\n"))
        self.assertIsNone(ck._run_raw(["no-such-command-here"]))

    def test_no_helper_ever_gets_a_time_limit(self):
        with open(TOOL, encoding="utf-8") as stream:
            tree = ast.parse(stream.read())
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "subprocess":
                self.assertIn(node.attr, ("Popen", "PIPE"))
            if isinstance(node, ast.Attribute):
                self.assertNotIn(node.attr, ("kill", "killpg", "terminate", "send_signal", "pthread_kill"))
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "communicate":
                self.assertEqual((len(node.args), node.keywords), (1, []))
        self.assertGreaterEqual(ck.PASTE_WAIT, 120)


if __name__ == "__main__":
    if len(sys.argv) > 1 and os.path.exists(sys.argv[1]):
        sys.argv.pop(1)
    unittest.main(verbosity=1)
