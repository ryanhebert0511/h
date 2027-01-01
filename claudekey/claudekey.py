#!/usr/bin/env python3
"""claudekey: set up, check and use a Claude API key on iPhone (a-Shell).

One file, standard library only. Runs in a-Shell on iPhone and on any
computer with Python 3.8 or newer.

    python3 ~/Documents/claudekey.py go         do all of the setup, then show the result on the website
    python3 ~/Documents/claudekey.py            take the key from the clipboard, check it, save it
    python3 ~/Documents/claudekey.py check      report on the setup (the key is never shown)
    python3 ~/Documents/claudekey.py test       send one tiny message to prove the key can be used
    python3 ~/Documents/claudekey.py read X.png read the text in a screenshot (add --chat for chats)
    python3 ~/Documents/claudekey.py usage      paid requests this month, and the monthly limit
    python3 ~/Documents/claudekey.py selftest   practice run on this device, no key or network needed
    python3 ~/Documents/claudekey.py forget     remove the key from this device

The key is typed or pasted on the device only. It is never printed in full,
never put in a report, and never sent anywhere except api.anthropic.com.
"""
import base64
import contextlib
import errno
import getpass
import hashlib
import html
import http.client
import io
import json
import math
import os
import re
import runpy
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import warnings
import zlib
from http.server import BaseHTTPRequestHandler, HTTPServer

VERSION = "1.5.1"
ENV_NAME = "ANTHROPIC_API_KEY"
API_HOST = "https://api.anthropic.com"
API_VERSION = "2026-10-21"
KEY_PAGE = "https://platform.claude.com/keys/api-keys"
PLUS_PAGE = "https://ryanhebert0511.github.io/h/ocr/"
SITE = "https://ryanhebert0511.github.io/h/claudekey/"
BLOCK_START = "# >>> claudekey (managed block, edit with claudekey.py) >>>"
BLOCK_END = "# <<< claudekey <<<"
MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_PDF_BYTES = 20 * 1024 * 1024
MAX_JOIN_PICTURES = 8
MAX_JOIN_BYTES = 20 * 1024 * 1024
OLD_KEY_DAYS = 90
PICTURE_ENDINGS = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".heic", ".heif")
VIDEO_ENDINGS = (".mov", ".mp4", ".m4v")
MAX_TONE_CHARS = 600
MAX_PLUS_BYTES = 8 * 1024 * 1024
LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")
_KEY_CHARS = re.compile(r"^[A-Za-z0-9_\-]+$")
_KEY_FINDER = re.compile(r"sk-ant-[A-Za-z0-9_\-]{20,}")
_SETS_ENV = re.compile(r"^\s*(?:export\s+%s\s*=|setenv\s+%s\s)" % (ENV_NAME, ENV_NAME))
_NAME_OK = re.compile(r"^[A-Za-z0-9_\-]{1,30}$")
_PHONE = re.compile(r"(?<![\w.])(?:\+?1[\s.\-]?)?(?:\(\d{3}\)|\d{3})[\s.\-]?\d{3}[\s.\-]?\d{4}(?!\w)")

_secrets = set()


# ---------------------------------------------------------------- output

def redact(key):
    """Short, safe label for a key: the type prefix and the last 4 characters."""
    if not key:
        return "(none)"
    tail = key[-4:] if len(key) >= 12 else ""
    return "sk-ant-...%s" % tail if key.startswith("sk-ant-") else "...%s" % tail


def scrub(text):
    """Remove every known key, and anything shaped like a key, from text."""
    text = str(text)
    for secret in sorted(_secrets, key=len, reverse=True):
        if secret:
            text = text.replace(secret, redact(secret))
    return _KEY_FINDER.sub(lambda m: redact(m.group(0)), text)


def say(text=""):
    line = scrub(text) + "\n"
    try:
        sys.stdout.write(line)
    except UnicodeEncodeError:  # an emoji on a screen that cannot show it must not stop a paid read
        plain = getattr(sys.stdout, "encoding", None) or "ascii"
        sys.stdout.write(line.encode(plain, "replace").decode(plain, "replace"))
    sys.stdout.flush()


def why(error):
    """A short reason for a file problem, without any path or key in it."""
    return getattr(error, "strerror", None) or type(error).__name__


def next_step(error):
    """What to do about a file problem: only a full device is helped by freeing space."""
    if getattr(error, "errno", None) in (errno.ENOSPC, errno.EDQUOT):
        return "Free some space, then try again."
    return "Close other a-Shell windows and try again. If it repeats, send this line to Claude."


def remember_secret(key):
    if key:
        _secrets.add(key)


# ---------------------------------------------------------------- places

def docs_dir():
    override = os.environ.get("CLAUDEKEY_HOME")
    if override:
        return override
    home = os.path.expanduser("~")
    documents = os.path.join(home, "Documents")
    return documents if os.path.isdir(documents) else home


def key_dir():
    return os.path.join(docs_dir(), ".claudekey")


def key_path():
    return os.path.join(key_dir(), "key")


def profile_path():
    return os.path.join(docs_dir(), ".profile")


def report_path():
    return os.path.join(docs_dir(), "claudekey_report.txt")


def usage_path():
    return os.path.join(key_dir(), "usage.json")


def cap_path():
    return os.path.join(key_dir(), "cap")


def dollar_cap_path():
    return os.path.join(key_dir(), "cap_dollars")


def rates_path():
    return os.path.join(key_dir(), "rates.json")


def me_path():
    return os.path.join(key_dir(), "me")


def tone_path():
    return os.path.join(key_dir(), "tone.txt")


def seen_path():
    return os.path.join(key_dir(), "seen")


def keys_dir():
    return os.path.join(key_dir(), "keys")


def write_private(path, text):
    """Write a file only its owner can read, replacing any old copy in one step."""
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    handle, temp = tempfile.mkstemp(prefix=".tmp-claudekey-", dir=folder)
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
        try:
            os.chmod(temp, 0o600)
        except OSError:
            pass
        os.replace(temp, path)
    except BaseException:
        try:
            os.remove(temp)
        except OSError:
            pass
        raise


# ---------------------------------------------------------------- the key

def clean_key(raw):
    """Turn whatever was pasted into a bare key: no spaces, quotes or 'export X='."""
    if raw is None:
        return ""
    text = str(raw)
    for junk in ("\u200b", "\u200c", "\u200d", "\ufeff", "\u00a0"):
        text = text.replace(junk, "")
    text = text.strip()
    text = re.sub(r"^(?:export|setenv)\s+", "", text)
    text = re.sub(r"^%s\s*[=:\s]\s*" % ENV_NAME, "", text)
    text = text.strip().strip("'\"`").strip()
    unbroken = re.sub(r"[\r\n\t]+", "", text)
    if unbroken.startswith("sk-ant-") and _KEY_CHARS.match(unbroken):
        return unbroken  # a bare key, possibly broken over lines
    tokens = _KEY_FINDER.findall(text)
    if len(tokens) == 1:
        return tokens[0]  # one key inside other words
    return re.sub(r"\s+", "", text)


def check_shape(key):
    """Return (ok, reason). Only says whether it looks like a Claude API key."""
    if not key:
        return False, "nothing was entered"
    if not key.startswith("sk-ant-"):
        return False, "a Claude API key starts with sk-ant-"
    if key.startswith("sk-ant-admin"):
        return False, ("that is an Admin key, which manages an organization. "
                       "Make a normal API key instead")
    if key.count("sk-ant-") > 1:
        return False, "it looks like two keys run together; copy just one"
    if not _KEY_CHARS.match(key):
        return False, "it has characters a key never contains (check for a partial copy)"
    if len(key) < 40:
        return False, "it is too short (%d characters), so part of it is missing" % len(key)
    if len(key) > 300:
        return False, "it is too long (%d characters), so extra text came with it" % len(key)
    return True, "ok"


def looks_like_key(text):
    key = clean_key(text)
    return bool(key) and check_shape(key)[0]


def save_key(key):
    os.makedirs(key_dir(), exist_ok=True)
    try:
        os.chmod(key_dir(), 0o700)
    except OSError:
        pass
    write_private(key_path(), key + "\n")
    os.environ[ENV_NAME] = key


def load_saved_key():
    try:
        with open(key_path(), "r", encoding="utf-8") as stream:
            return clean_key(stream.read())
    except (OSError, UnicodeDecodeError):
        return ""


def find_key():
    """Saved key first, then the environment. Returns (key, where)."""
    key = load_saved_key()
    if key:
        return key, "saved file"
    key = clean_key(os.environ.get(ENV_NAME, ""))
    if key:
        return key, "environment"
    return "", "nowhere"


# ---------------------------------------------------------------- .profile

def _read_profile():
    try:
        with open(profile_path(), "r", encoding="utf-8", errors="replace") as stream:
            return stream.read()
    except OSError:
        return ""


def _strip_block(lines):
    """Take out this tool's two marker lines and the one key line between them. Every
    other line is yours and stays, even when a marker was deleted or cut off."""
    kept, inside = [], False
    for line in lines:
        bare = line.strip()
        if bare == BLOCK_START:
            inside = True
        elif bare == BLOCK_END:
            inside = False
        elif inside and _SETS_ENV.match(line):
            inside = False
        else:
            kept.append(line)
    return kept


def profile_set(key):
    """Put the key in a-Shell's start-up file so every new window has it."""
    old = _read_profile()
    lines = _strip_block(old.replace("\r\n", "\n").replace("\r", "\n").split("\n"))
    while lines and not lines[-1].strip():
        lines.pop()
    backup = profile_path() + ".before-claudekey"
    if lines and not os.path.exists(backup):
        write_private(backup, "\n".join(lines) + "\n")  # your lines only, never the key
    lines += [BLOCK_START, "export %s=%s" % (ENV_NAME, key), BLOCK_END]
    write_private(profile_path(), "\n".join(lines) + "\n")


def profile_remove():
    old = _read_profile()
    if BLOCK_START not in old:
        return False
    lines = _strip_block(old.replace("\r\n", "\n").replace("\r", "\n").split("\n"))
    while lines and not lines[-1].strip():
        lines.pop()
    text = "\n".join(lines)
    if text.strip():
        write_private(profile_path(), text + "\n")
    else:
        try:
            os.remove(profile_path())
        except OSError:
            pass
    return True


def profile_status(key):
    """Return (state, others): state is ok, missing or different; others counts
    lines outside the managed block that also set the key."""
    lines = _read_profile().replace("\r", "\n").split("\n")
    inside, mine, others = False, None, 0
    for line in lines:
        bare = line.strip()
        if bare == BLOCK_START:
            inside = True
        elif bare == BLOCK_END:
            inside = False
        elif _SETS_ENV.match(bare):
            if inside:
                mine = bare.split("=", 1)[1].strip() if "=" in bare else ""
            else:
                others += 1
    if mine is None:
        return "missing", others
    return ("ok" if key and mine == key else "different"), others


# ---------------------------------------------------------------- clipboard

def _run_raw(args, text=None, patience=12):
    """Run a small helper command. Returns (exit code, output, error text), or None if it
    is missing or does not finish in time (so a stuck helper can never freeze the tool).

    A helper that is too slow is left to finish by itself. It must never be given a time
    limit of its own: Python enforces one with a kill signal, and in a-Shell every command
    is a thread of the app, so that signal would close a-Shell."""
    box = []

    def work():
        try:
            helper = subprocess.Popen(args, stdin=None if text is None else subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE, universal_newlines=True, errors="replace")
            out, err = helper.communicate(text)
            box.append((helper.returncode, out or "", err or ""))
        except Exception:  # missing tool, or no way to start one here
            box.append(None)

    thread = threading.Thread(target=work)
    thread.daemon = True
    thread.start()
    thread.join(patience)
    return box[0] if box else None


# Older a-Shell versions share one exit code between commands that run at the same time,
# so below a command is judged by what it did, and its exit code is only a hint.

def _missing(done):
    """True when _run_raw's answer means there is no such command, or it got stuck."""
    return done is None or (done[0] in (126, 127) and not done[1])


def clip_tools():
    """True when this device has the clipboard commands. Asks for pbpaste's help text only:
    really reading the clipboard would make iOS ask for permission to paste."""
    return not _missing(_run_raw(["pbpaste", "-h"]))


PASTE_WAIT = 300  # seconds to answer iPhone's own question about pasting


def clip_read():
    """The clipboard's text, '' when it holds none, or None when it cannot be read here.
    iPhone may ask first, and the answer can take a while when the phone was put down."""
    done = _run_raw(["pbpaste"], patience=PASTE_WAIT)
    if _missing(done):
        return None
    # a-Shell's pbpaste ends with code 1 and no output when there is no text to paste,
    # and prints (null) when iOS was told not to allow the paste.
    return None if done[1].strip() == "(null)" else done[1]


def paste_please():
    say("Reading the clipboard. If iPhone asks, tap Allow Paste.")
    return clip_read()


def clip_write(text):
    """True when the text is on the clipboard."""
    done = _run_raw(["pbcopy"], text=text)
    if _missing(done):
        return False
    return done[0] == 0 or (clip_read() or "").split() == text.split()


# ---------------------------------------------------------------- network

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect would carry the key to another address, so never follow one."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def base_url():
    """Claude's address. A practice address is honoured only on this device."""
    override = os.environ.get("CLAUDEKEY_BASE_URL", "").strip().rstrip("/")
    if override:
        host = urllib.parse.urlsplit(override).hostname or ""
        if host in LOCAL_HOSTS:
            return override
    return API_HOST


def _is_local(url):
    return (urllib.parse.urlsplit(url).hostname or "") in LOCAL_HOSTS


def _opener(url, cafile=None):
    handlers = [_NoRedirect()]
    if _is_local(url):
        handlers.append(urllib.request.ProxyHandler({}))
    if url.lower().startswith("https://"):
        context = ssl.create_default_context(cafile=cafile) if cafile else ssl.create_default_context()
        handlers.append(urllib.request.HTTPSHandler(context=context))
    return urllib.request.build_opener(*handlers)


def api_call(method, path, key, body=None, timeout=45, root=None):
    """One request to the Claude API.

    Returns a dict: status (0 when nothing came back), data (parsed JSON or
    None), kind (the API's error type, or offline / timeout / tls / garbled),
    note (a short reason).
    """
    root = (root or base_url()).rstrip("/")
    url = root + path
    if not (url.lower().startswith("https://") or _is_local(url)):
        return {"status": 0, "data": None, "kind": "refused", "note": "the address must use https"}
    payload = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"x-api-key": key, "anthropic-version": API_VERSION,
               "user-agent": "claudekey/%s" % VERSION}
    if payload is not None:
        headers["content-type"] = "application/json"
    cafile = None
    for attempt in (1, 2):
        request = urllib.request.Request(url, data=payload, headers=headers, method=method)
        try:
            with _opener(url, cafile).open(request, timeout=timeout) as reply:
                return _parsed(reply.status, reply.read())
        except urllib.error.HTTPError as error:
            try:
                raw = error.read()
            except Exception:
                raw = b""
            return _parsed(error.code, raw)
        except (socket.timeout, TimeoutError):
            return {"status": 0, "data": None, "kind": "timeout", "note": "no answer in %d seconds" % timeout}
        except urllib.error.URLError as error:
            reason = error.reason
            if isinstance(reason, (socket.timeout, TimeoutError)):
                return {"status": 0, "data": None, "kind": "timeout",
                        "note": "no answer in %d seconds" % timeout}
            if isinstance(reason, ssl.SSLError):
                if attempt == 1 and cafile is None:
                    cafile = _certifi_file()
                    if cafile:
                        continue
                return {"status": 0, "data": None, "kind": "tls",
                        "note": "the secure connection could not be checked"}
            return {"status": 0, "data": None, "kind": "offline", "note": str(reason)[:120]}
        except http.client.HTTPException as error:
            return {"status": 0, "data": None, "kind": "cut_off", "note": type(error).__name__}
        except (OSError, ValueError) as error:
            return {"status": 0, "data": None, "kind": "offline", "note": str(error)[:120]}
    return {"status": 0, "data": None, "kind": "tls", "note": "the secure connection could not be checked"}


def plus_base():
    """Where OCR Plus is downloaded from. A practice address is honoured only on this device."""
    override = os.environ.get("CLAUDEKEY_PLUS_URL", "").strip()
    if override and _is_local(override):
        return override.rstrip("/") + "/"
    return PLUS_PAGE


def fetch_public(url, limit=MAX_PLUS_BYTES, timeout=60):
    """Download one public file from the OCR Plus page. The key and its header are never
    sent on this path. Returns the bytes, or None."""
    if not (url.startswith(PLUS_PAGE) or _is_local(url)):
        return None
    cafile = None
    for attempt in (1, 2):
        request = urllib.request.Request(url, headers={"user-agent": "claudekey/%s" % VERSION}, method="GET")
        try:
            with _opener(url, cafile).open(request, timeout=timeout) as reply:
                data = reply.read(limit + 1)
                return data if reply.status == 200 and 0 < len(data) <= limit else None
        except urllib.error.URLError as error:
            if isinstance(error.reason, ssl.SSLError) and attempt == 1:
                cafile = _certifi_file()
                if cafile:
                    continue
            return None
        except Exception:
            return None
    return None


def _certifi_file():
    try:
        import certifi
        return certifi.where()
    except Exception:
        return None


def _parsed(status, raw):
    try:
        data = json.loads(raw.decode("utf-8")) if raw else None
    except (ValueError, UnicodeDecodeError):
        data = None
    kind, note, code = "", "", ""
    if isinstance(data, dict) and isinstance(data.get("error"), dict):
        details = data["error"].get("details")
        code = str(details.get("error_code") or "") if isinstance(details, dict) else ""
        kind = str(data["error"].get("type") or "")
        note = str(data["error"].get("message") or "")[:200]
    if 200 <= status < 300 and not isinstance(data, dict):
        kind, note = "garbled", "the reply was not what Claude's servers send"
    if 300 <= status < 400:
        kind, note = "redirect", "the server tried to send the request elsewhere; refused"
    return {"status": status, "data": data if isinstance(data, dict) else None, "kind": kind, "note": note,
            "code": code}


def api_call_patiently(method, path, key, body=None, timeout=45, root=None, waits=(1.5, 4.0)):
    """Like api_call, with two more tries when Claude's servers are busy."""
    reply = api_call(method, path, key, body, timeout, root)
    for wait in waits:
        if reply["status"] not in (500, 502, 503, 504, 529):
            break
        time.sleep(wait)
        reply = api_call(method, path, key, body, timeout, root)
    return reply


VERDICTS = {
    "valid": "VALID",
    "bad_key": "NOT ACCEPTED: Claude's servers do not know this key (mistyped, deleted or expired)",
    "no_permission": "ACCEPTED, but this key is not allowed to list models (workspace or organization setting)",
    "billing": "ACCEPTED, but the account has a billing problem: check Billing in the Claude Console",
    "rejected": "COULD NOT CHECK: the request was turned down (often a spend limit or no credit)",
    "busy": "ACCEPTED, but you are being rate limited right now; try again in a minute",
    "spend_limit": "ACCEPTED, but a spend limit is used up: check Limits in the Claude Console",
    "needs_workspace": "NOT USABLE HERE: this key is for the whole organization. Make one with Scope set to a workspace",
    "service_down": "COULD NOT CHECK: Claude's servers are busy or down. Try again shortly",
    "offline": "COULD NOT CHECK: no connection to api.anthropic.com",
    "timeout": "COULD NOT CHECK: the connection timed out",
    "cut_off": "COULD NOT CHECK: the connection broke off before the whole answer arrived. Try again",
    "tls": "COULD NOT CHECK: the secure connection failed (check the date and time on this device)",
    "unexpected": "COULD NOT CHECK: unexpected reply",
    "capped": "NOT SENT: your own monthly limit is used up",
}
KEY_IS_REAL = ("valid", "no_permission", "billing", "busy", "spend_limit")


def verdict_of(reply):
    status, kind = reply["status"], reply["kind"]
    words = reply.get("note", "").lower()
    if status == 400 and ("anthropic-workspace-id" in words or "not scoped to a workspace" in words):
        return "needs_workspace"
    if status in (400, 402, 429) and ("spend_limit" in reply.get("code", "") or re.search(
            r"\bspend(?:ing)?\b.{0,20}\b(?:limit|cap)\b|\bapi usage limits?\b", words)):
        return "spend_limit"
    if status == 400 and "credit balance" in words:
        return "billing"
    if status == 200 and kind == "":
        return "valid"
    if status == 401:
        return "bad_key"
    if status == 403:
        return "no_permission"
    if status == 402:
        return "billing"
    if status == 429:
        return "busy"
    if status == 400:
        return "rejected"
    if status in (500, 502, 503, 504, 529):
        return "service_down"
    if status == 0 and kind in ("offline", "timeout", "tls", "cut_off", "capped"):
        return kind
    return "unexpected"


def verify_key(key, root=None):
    """Ask Claude's servers whether the key works. Listing models costs nothing."""
    reply = api_call_patiently("GET", "/v1/models?limit=100", key, root=root, timeout=30)
    verdict = verdict_of(reply)
    models = []
    if verdict == "valid":
        listed = reply["data"].get("data")
        if isinstance(listed, list):
            models = [m for m in listed if isinstance(m, dict) and m.get("id") and isinstance(m["id"], str)]
            _model_facts.update((m["id"], m) for m in models)
        else:  # a Wi-Fi sign-in page or a proxy answered, not Claude
            verdict = "unexpected"
            reply["note"] = "the reply was not what Claude's servers send"
    return {"verdict": verdict, "status": reply["status"], "kind": reply["kind"],
            "note": reply["note"], "models": models}


_model_facts = {}  # what Claude's own list said about each model, by id


def _can(model, *names):
    """Whether Claude's own list says a model supports something: True, False, or None
    when the list does not say."""
    entry = model.get("capabilities")
    for name in names:
        entry = entry.get(name) if isinstance(entry, dict) else None
    if isinstance(entry, dict):
        entry = entry.get("supported")
    return entry if isinstance(entry, bool) else None


def request_body(model, room, content):
    """One request, set up so that thinking cannot use up the answer.

    Current models think before they answer unless told not to, and that thinking
    counts against max_tokens and is billed. Copying text needs none, so it is
    switched off where the model allows that and kept low where it does not.
    """
    facts = _model_facts.get(model, {})
    most = facts.get("max_tokens")
    if isinstance(most, int) and not isinstance(most, bool) and most > 0:
        room = min(room, most)
    body = {"model": model, "max_tokens": room, "messages": [{"role": "user", "content": content}]}
    if _can(facts, "thinking", "types", "disabled"):
        body["thinking"] = {"type": "disabled"}
    elif _can(facts, "effort", "low"):
        body["output_config"] = {"effort": "low"}
    return body


def pick_model(models, need_images=True, need_pdf=False):
    """Cheapest suitable model: the haiku line first, then sonnet, then anything."""
    forced = os.environ.get("CLAUDEKEY_MODEL", "").strip()
    if forced:
        return forced
    usable = []
    for model in models:
        if model.get("lifecycle") not in (None, "", "active"):
            continue
        if (need_images and _can(model, "image_input") is False) or (need_pdf and _can(model, "pdf_input") is False):
            continue
        usable.append(model)

    def family(model):
        return str(model.get("line") or "") + " " + str(model.get("id") or "")

    for wanted in ("haiku", "sonnet"):
        for model in usable:
            if wanted in family(model).lower():
                return model["id"]
    return usable[0]["id"] if usable else ""


def reply_text(data):
    parts, blocks = [], (data or {}).get("content")
    for block in blocks if isinstance(blocks, list) else []:
        if isinstance(block, dict) and block.get("type") == "text":
            parts.append(str(block.get("text") or ""))
    return "".join(parts)


def no_text_reason(data, otherwise):
    """Why a paid reply came back without words."""
    stop = (data or {}).get("stop_reason")
    if stop == "refusal":
        return "Claude declined this one"
    if stop in ("max_tokens", "model_context_window_exceeded"):
        return "the reply ran out of room before any words came back; try again"
    return otherwise


def _usage(data):
    usage = (data or {}).get("usage")
    return usage if isinstance(usage, dict) else {}


def usage_line(data):
    usage = _usage(data)
    counts = [usage.get(name) for name in ("input_tokens", "output_tokens")]
    return "%s tokens in, %s out" % tuple(count if isinstance(count, int) else "?" for count in counts)


# ---------------------------------------------------------------- usage and limit

def _whole(value):
    try:
        return max(0, int(value))
    except (TypeError, ValueError, OverflowError):
        return 0


def month_now():
    return time.strftime("%Y-%m")


def load_usage():
    try:
        with open(usage_path(), "r", encoding="utf-8") as stream:
            table = json.load(stream)
    except (OSError, ValueError):
        return {}
    return table if isinstance(table, dict) else {}


def month_usage():
    row = load_usage().get(month_now())
    row = row if isinstance(row, dict) else {}
    return {name: _whole(row.get(name)) for name in ("requests", "in", "out")}


def record_usage(data):
    """Count one paid request and its tokens for this month (kept on this device only)."""
    used = _usage(data)
    table = load_usage()
    row = month_usage()
    row["requests"] += 1
    row["in"] += _whole(used.get("input_tokens"))
    row["out"] += _whole(used.get("output_tokens"))
    table[month_now()] = row
    months = sorted(name for name in table if isinstance(name, str))[-12:]
    try:
        write_private(usage_path(), json.dumps({name: table[name] for name in months}, sort_keys=True) + "\n")
    except OSError:
        pass


def load_cap():
    try:
        with open(cap_path(), "r", encoding="utf-8") as stream:
            return _whole(stream.read().strip())
    except (OSError, ValueError):
        return 0


def load_rates():
    """Your own prices, in dollars per million tokens: (in, out), or None."""
    try:
        with open(rates_path(), "r", encoding="utf-8") as stream:
            row = json.load(stream)
        pair = (float(row["in"]), float(row["out"]))
    except (OSError, ValueError, TypeError, KeyError):
        return None
    return pair if all(math.isfinite(price) and price >= 0 for price in pair) else None


def month_dollars():
    """This month's estimated cost at your rates, or None when no rates are set."""
    rates = load_rates()
    if not rates:
        return None
    used = month_usage()
    return used["in"] / 1e6 * rates[0] + used["out"] / 1e6 * rates[1]


def load_dollar_cap():
    try:
        with open(dollar_cap_path(), "r", encoding="utf-8") as stream:
            amount = float(stream.read().strip())
    except (OSError, ValueError):
        return 0.0
    return amount if math.isfinite(amount) and amount > 0 else 0.0


def cap_problem():
    cap = load_cap()
    if cap and month_usage()["requests"] >= cap:
        return ("this month's limit of %d paid requests is used up. "
                "Raise it with: python3 ~/Documents/claudekey.py cap %d" % (cap, cap * 2))
    dollars, limit = month_dollars(), load_dollar_cap()
    if limit and dollars is not None and dollars >= limit:
        return ("this month's limit of $%.2f is used up (about $%.2f so far). "
                "Raise it with: python3 ~/Documents/claudekey.py cap --dollars %g" % (limit, dollars, limit * 2))
    return ""


def cap_warning():
    cap, used = load_cap(), month_usage()["requests"]
    if cap and used * 5 >= cap * 4:
        return "Heads up: %d of this month's %d paid requests are used." % (used, cap)
    dollars, limit = month_dollars(), load_dollar_cap()
    if limit and dollars is not None and dollars * 5 >= limit * 4:
        return "Heads up: about $%.2f of this month's $%.2f limit is used." % (dollars, limit)
    return ""


def paid_call(key, body, root=None):
    """A request that costs money: checked against the monthly limit, then counted.

    Nothing comes back until the whole reply is written, so the wait grows with the
    room given. Giving up early would lose a reply that is billed all the same.
    """
    timeout = 60 + body["max_tokens"] // 40
    problem = cap_problem()
    if problem:
        return {"status": 0, "data": None, "kind": "capped", "note": problem}
    reply = api_call_patiently("POST", "/v1/messages", key, body, timeout=timeout, root=root)
    extras = [name for name in ("thinking", "output_config") if name in body]
    if reply["status"] == 400 and extras and re.search(r"thinking|output_config|effort", reply["note"], re.I):
        # The model turned the setting down (not billed), so ask once more without it.
        plain = {name: value for name, value in body.items() if name not in extras}
        reply = api_call_patiently("POST", "/v1/messages", key, plain, timeout=timeout, root=root)
    if reply["status"] == 200 and reply["data"]:
        record_usage(reply["data"])
    return reply


def paid_problem(reply):
    """What went wrong with a paid request, in words."""
    verdict = verdict_of(reply)
    detail = VERDICTS.get(verdict, verdict)
    if verdict in ("unexpected", "rejected", "capped", "spend_limit") and reply["note"]:
        detail = "%s (%s)" % (detail, reply["note"])
    if verdict in ("timeout", "cut_off"):
        detail += " (it may have been billed all the same)"
    return detail


# ---------------------------------------------------------------- images

def image_type(head):
    """Media type from the first bytes of a file, or '' when it is not usable."""
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    return ""


def is_pdf(head):
    return head.startswith(b"%PDF-")


def is_heic(head):
    return head[4:8] == b"ftyp" and head[8:12] in (b"heic", b"heix", b"hevc", b"mif1", b"msf1", b"heim", b"heis")


def is_video(head):
    return head[4:8] in (b"ftyp", b"moov", b"mdat", b"wide", b"free") and not is_heic(head)


def looks_like_video(path):
    try:
        with open(path, "rb") as stream:
            head = stream.read(16)
    except OSError:
        return False
    if image_type(head) or is_pdf(head) or is_heic(head):
        return False
    return is_video(head) or path.lower().endswith(VIDEO_ENDINGS)


def heic_size(data):
    """The largest width and height a HEIC file names for its pictures, or (0, 0)."""
    best, at = (0, 0), 0
    while True:
        at = data.find(b"ispe", at)
        if at < 0 or at + 16 > len(data):
            return best
        wide, high = struct.unpack(">II", data[at + 8:at + 16])
        if 0 < wide <= 65535 and 0 < high <= 65535 and wide * high > best[0] * best[1]:
            best = (wide, high)
        at += 4


def jpeg_size(data):
    """Width and height of a JPEG, or (0, 0) when they cannot be read."""
    at = 2
    while at + 9 <= len(data):
        if data[at] != 0xFF:
            return 0, 0
        marker = data[at + 1]
        if marker == 0xFF:
            at += 1
            continue
        if marker == 0x01 or 0xD0 <= marker <= 0xD9:
            at += 2
            continue
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            high, wide = struct.unpack(">HH", data[at + 5:at + 9])
            return wide, high
        at += 2 + struct.unpack(">H", data[at + 2:at + 4])[0]
    return 0, 0


def _scratch(ending):
    """A scratch file name in the a-Shell folder. The caller removes it."""
    handle, temp = tempfile.mkstemp(prefix=".tmp-claudekey-", suffix=ending, dir=docs_dir())
    os.close(handle)
    return temp


HEIC_HELP = "save it as JPEG or PNG first (screenshots are already PNG)"


def convert_heic(path, data):
    """Turn a HEIC photo into a JPEG with ffmpeg. Returns (jpeg bytes, problem).

    Some ffmpeg builds decode only one tile of an iPhone photo, so the result is
    checked against the size the photo itself names and refused when it is smaller.
    """
    try:
        out = _scratch(".jpg")
    except OSError:
        return b"", "it is a HEIC photo; %s" % HEIC_HELP
    try:
        done = _run_raw(["ffmpeg", "-y", "-loglevel", "error", "-i", path, "-frames:v", "1", "-q:v", "3", out], patience=60)
        try:
            with open(out, "rb") as stream:
                jpeg = stream.read(MAX_IMAGE_BYTES + 1)
        except OSError:
            jpeg = b""
    finally:
        try:
            os.remove(out)
        except OSError:
            pass
    if done is None or image_type(jpeg[:16]) != "image/jpeg" or (
            len(jpeg) <= MAX_IMAGE_BYTES and not jpeg.endswith(b"\xff\xd9")):  # cut short
        return b"", "it is a HEIC photo and it could not be converted on this device; %s" % HEIC_HELP
    want, got = heic_size(data), jpeg_size(jpeg)
    if want[0] and got[0] * got[1] < 0.9 * want[0] * want[1]:
        return b"", "it is a HEIC photo and only part of it converted on this device (%dx%d of %dx%d); %s" % (
            got[0], got[1], want[0], want[1], HEIC_HELP)
    if len(jpeg) > MAX_IMAGE_BYTES:
        return b"", "it is a HEIC photo over 5 MB once converted; crop it first"
    return jpeg, ""


def video_seconds(path):
    """Length of a video in seconds from ffmpeg's own description, or 0 when unknown."""
    done = _run_raw(["ffmpeg", "-hide_banner", "-i", path], patience=30)
    found = re.search(r"Duration:\s*(\d+):(\d\d):(\d\d(?:\.\d+)?)", (done[1] + done[2]) if done else "")
    if not found:
        return 0.0
    return int(found.group(1)) * 3600 + int(found.group(2)) * 60 + float(found.group(3))


def video_frames(path):
    """Still pictures from a screen recording, spread over its length.

    Returns (folder, [frame paths], note, problem). The caller removes the folder.
    """
    try:
        folder = tempfile.mkdtemp(prefix=".tmp-claudekey-frames-", dir=docs_dir())
    except OSError:
        return "", [], "", "no room to work in the a-Shell folder"
    seconds = video_seconds(path)
    if seconds:
        # One picture per moment, spread from the first frame to just before the end,
        # so the last screen of a recording is never the part that is missed.
        count = min(MAX_JOIN_PICTURES, max(1, int(seconds) + 1))
        last = max(0.0, seconds - 0.3)
        for number in range(count):
            moment = last * number / (count - 1) if count > 1 else 0.0
            _run_raw(["ffmpeg", "-y", "-loglevel", "error", "-ss", "%.2f" % moment, "-i", path, "-frames:v", "1",
                      "-vf", "scale=1080:-2", "-q:v", "4", os.path.join(folder, "frame-%02d.jpg" % (number + 1))], patience=60)
    else:
        _run_raw(["ffmpeg", "-y", "-loglevel", "error", "-i", path, "-vf", "fps=1/2,scale=1080:-2",
                  "-frames:v", str(MAX_JOIN_PICTURES), "-q:v", "4", os.path.join(folder, "frame-%02d.jpg")], patience=180)
    frames = []
    for name in sorted(os.listdir(folder)):
        full = os.path.join(folder, name)
        try:
            with open(full, "rb") as stream:
                usable = image_type(stream.read(16)) == "image/jpeg" and os.path.getsize(full) <= MAX_IMAGE_BYTES
        except OSError:
            usable = False
        if usable:
            frames.append(full)
    if not frames:
        return folder, [], "", "no pictures could be taken from this video on this device (it needs a-Shell's ffmpeg)"
    if seconds:
        note = "%d picture%s from a %d second recording" % (len(frames), "" if len(frames) == 1 else "s", max(1, round(seconds)))
    else:
        note = "%d pictures, one every 2 seconds (its length could not be read, so a long recording is cut short)" % len(frames)
    return folder, frames, note, ""


def load_image(path):
    """Return (media_type, bytes, problem) for a picture or PDF. problem is '' when usable."""
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as stream:
            data = stream.read(MAX_PDF_BYTES + 1)
    except OSError as error:
        return "", b"", "cannot open it (%s)" % (error.strerror or "no such file")
    if size == 0:
        return "", b"", "the file is empty"
    if is_pdf(data[:8]):
        if size > MAX_PDF_BYTES:
            return "", b"", "it is %.0f MB; the limit for a PDF is 20 MB" % (size / 1048576.0)
        return "application/pdf", data, ""
    kind = image_type(data[:16])
    if not kind:
        if is_heic(data[:16]):
            jpeg, problem = convert_heic(path, data)
            return ("image/jpeg", jpeg, "") if not problem else ("", b"", problem)
        if is_video(data[:16]):
            return "", b"", "it is a video; read it on its own, without --join"
        return "", b"", "it is not a PNG, JPEG, GIF or WebP picture or a PDF"
    if size > MAX_IMAGE_BYTES:
        return "", b"", "it is %.1f MB; the limit is 5 MB, so crop it or take a smaller screenshot" % (size / 1048576.0)
    return kind, data, ""


PLAIN_PROMPT = ("Transcribe all the text in this picture or document exactly as written, top to bottom. "
                "Keep the line breaks. Do not correct, add or guess words; write [unreadable] "
                "where you cannot read. Output only the text.")
CHAT_PROMPT = ("This is a screenshot of a chat. Transcribe every message in order. Start a message "
               "with THEM: when its bubble is on the left and ME: when it is on the right. Put names, "
               "dates and times on their own lines in [brackets]. Do not correct, add or guess words; "
               "write [unreadable] where you cannot read. Output only the transcript.")


JOIN_NOTE = (" These pictures are consecutive parts of the same thing, in order. Write it out once as a "
             "single text. Where two pictures overlap, write the repeated lines only once.")


def find_picture(path):
    """A name typed without a folder is also looked for in the a-Shell folder."""
    if os.path.exists(path) or os.path.isabs(path):
        return path
    inside = os.path.join(docs_dir(), path)
    return inside if os.path.exists(inside) else path


def picture_folders():
    """The a-Shell folder, and the folder the command runs in when that is another one
    (a Shortcut puts its files in a folder of its own)."""
    folders = [docs_dir()]
    try:
        here = os.getcwd()
        if os.path.realpath(here) != os.path.realpath(folders[0]):
            folders.append(here)
    except OSError:
        pass
    return folders


def all_pictures():
    """Every picture in those folders as (changed, name, full path), oldest first."""
    found = []
    for folder in picture_folders():
        try:
            names = os.listdir(folder)
        except OSError:
            continue
        for name in names:
            full = os.path.join(folder, name)
            if name.startswith(".") or not name.lower().endswith(PICTURE_ENDINGS) or not os.path.isfile(full):
                continue
            try:
                found.append((os.path.getmtime(full), name, full))
            except OSError:
                continue
    return sorted(found)


def newest_picture():
    found = all_pictures()
    return found[-1][2] if found else ""


def load_seen():
    """The last picture a --new run finished, as (changed, name), or None before the first run."""
    try:
        with open(seen_path(), encoding="utf-8") as stream:
            when, name = stream.read().split("\n")[:2]
        return float(when), name
    except (OSError, ValueError):
        return None


def mark_seen(when, name):
    try:
        write_private(seen_path(), "%r\n%s\n" % (when, name))
    except OSError:
        pass


def new_pictures():
    """Pictures saved since the last --new run. Returns ([(changed, name, path)], left over, first run)."""
    found, mark = all_pictures(), load_seen()
    if mark is None:
        return found[-1:], 0, True
    fresh = [item for item in found if (item[0], item[1]) > mark]
    return fresh[:MAX_JOIN_PICTURES], max(0, len(fresh) - MAX_JOIN_PICTURES), False


def read_pictures(key, model, paths, chat=False, root=None):
    """Send one or more pictures to Claude in a single request. Returns (text, note, problem)."""
    blocks, total = [], 0
    if len(paths) > MAX_JOIN_PICTURES:
        return "", "", "that is %d pictures; join at most %d at a time" % (len(paths), MAX_JOIN_PICTURES)
    for path in paths:
        kind, data, problem = load_image(path)
        if problem:
            return "", "", "%s: %s" % (os.path.basename(path), problem) if len(paths) > 1 else problem
        total += len(data)
        blocks.append({"type": "document" if kind == "application/pdf" else "image",
                       "source": {"type": "base64", "media_type": kind,
                                  "data": base64.b64encode(data).decode("ascii")}})
    if total > MAX_JOIN_BYTES:
        return "", "", "together they are %.0f MB; the limit is 20 MB, so join fewer at a time" % (total / 1048576.0)
    prompt = (CHAT_PROMPT if chat else PLAIN_PROMPT) + (JOIN_NOTE if len(paths) > 1 else "")
    long_job = len(paths) > 1 or any(block["type"] == "document" for block in blocks)
    body = request_body(model, 16000 if long_job else 8000, blocks + [{"type": "text", "text": prompt}])
    reply = paid_call(key, body, root=root)
    if reply["status"] != 200 or not reply["data"]:
        return "", "", paid_problem(reply)
    text = reply_text(reply["data"]).strip()
    note = usage_line(reply["data"])
    if not text:
        return "", note, no_text_reason(reply["data"], "Claude found no text in it")
    if reply["data"].get("stop_reason") in ("max_tokens", "model_context_window_exceeded"):
        note += "; CUT OFF: the picture has more text than one reply holds, so crop it in two"
    elif reply["data"].get("stop_reason") == "refusal":
        note += "; CUT OFF: Claude stopped before the end"
    return text, note, ""


def read_image(key, model, path, chat=False, root=None):
    """Send one picture to Claude and return (text, note, problem)."""
    return read_pictures(key, model, [path], chat=chat, root=root)


def phone_numbers(text):
    seen, found = set(), []
    for match in _PHONE.finditer(text or ""):
        digits = re.sub(r"\D", "", match.group(0))[-10:]
        if digits not in seen:
            seen.add(digits)
            found.append("%s-%s-%s" % (digits[:3], digits[3:6], digits[6:]))
    return found


def numbers_by_side(text, skip=()):
    """Split the numbers in a chat transcript into (theirs, yours).

    A number first written on a ME: line is yours, so it never lands in
    someone else's contact card. Text with no ME:/THEM: marks is all 'theirs'.
    """
    skipped = set(re.sub(r"\D", "", str(item))[-10:] for item in skip)
    theirs, yours, side = [], [], "them"
    for line in (text or "").split("\n"):
        bare = line.strip()
        if bare.upper().startswith("ME:"):
            side = "me"
        elif bare.upper().startswith("THEM:"):
            side = "them"
        for number in phone_numbers(bare):
            if number.replace("-", "") in skipped or number in theirs or number in yours:
                continue
            (yours if side == "me" else theirs).append(number)
    return theirs, yours


def contact_name(name, app=""):
    """The contact is filed as the person's name plus the app they came from."""
    return " ".join(part for part in (str(name or "").strip(), str(app or "").strip()) if part)


def vcard(full_name, numbers, note=""):
    def safe(text):
        text = str(text).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
        return re.sub(r"[\r\n]+", " ", text)
    lines = ["BEGIN:VCARD", "VERSION:3.0", "N:;%s;;;" % safe(full_name), "FN:%s" % safe(full_name)]
    lines += ["TEL;TYPE=CELL:+1%s" % number.replace("-", "") for number in numbers]
    if note:
        lines.append("NOTE:%s" % safe(note))
    lines.append("END:VCARD")
    return "\r\n".join(lines) + "\r\n"


def save_contact(full_name, numbers):
    """Write a contact card into the a-Shell folder. Returns its file name, or ''."""
    stem = re.sub(r"[^A-Za-z0-9 ._\-]+", "", full_name).strip(" .") or "contact"
    name = stem[:60] + ".vcf"
    note = "From a screenshot read on %s" % time.strftime("%Y-%m-%d")
    try:
        with open(os.path.join(docs_dir(), name), "w", encoding="utf-8", newline="") as stream:
            stream.write(vcard(full_name, numbers, note))
    except OSError:
        return ""
    return name


DRAFT_PROMPT = ("Below is a chat. ME is the person asking for help and THEM is the other person. Write three "
                "different short replies ME could send next. Make each one specific to what THEM last said, "
                "natural and honest, one or two sentences, with no emojis unless THEM used them. Number them "
                "1 to 3 and output only the three replies.")
INVITE_NOTE = (" ME has not given THEM a phone number yet. Each reply should also invite THEM, with no "
               "pressure, to move to text at %s, worded differently each time.")
TONE_NOTE = " Follow these notes from ME about how ME writes: %s"


def tidy_number(text):
    """A US phone number as 225-555-0100, or '' when it is not ten digits."""
    digits = re.sub(r"\D", "", str(text or ""))
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    return "%s-%s-%s" % (digits[:3], digits[3:6], digits[6:]) if len(digits) == 10 else ""


def load_my_number():
    try:
        with open(me_path(), encoding="utf-8") as stream:
            return tidy_number(stream.read())
    except OSError:
        return ""


def load_tone():
    try:
        with open(tone_path(), encoding="utf-8") as stream:
            return " ".join(stream.read().split())[:MAX_TONE_CHARS]
    except OSError:
        return ""


def draft_prompt(transcript, my_number="", tone=""):
    """The request for three drafts. The invitation to text is added only while your
    number is saved on this device and is not in the chat yet."""
    prompt = DRAFT_PROMPT
    if my_number and my_number not in phone_numbers(transcript):
        prompt += INVITE_NOTE % my_number
    if tone:
        prompt += TONE_NOTE % tone
    return prompt + "\n\n" + transcript


def has_sides(text):
    return bool(re.search(r"^\s*(?:ME|THEM):", text or "", re.I | re.M))


def draft_replies(key, model, transcript, root=None):
    """Ask Claude for three replies to pick from. Nothing is ever sent for you."""
    body = request_body(model, 4000, draft_prompt(transcript, load_my_number(), load_tone()))
    reply = paid_call(key, body, root=root)
    if reply["status"] != 200 or not reply["data"]:
        return "", "", paid_problem(reply)
    text = reply_text(reply["data"]).strip()
    return text, usage_line(reply["data"]), "" if text else no_text_reason(reply["data"], "Claude returned nothing")


def plus_path():
    """Where OCR Plus lives once its own page has installed it."""
    for place in (os.path.join(docs_dir(), "ocrplus", "ocr_plus.py"), os.path.join(docs_dir(), "ocr_plus.py")):
        if os.path.isfile(place):
            return place
    return ""


def transcript_boxes(text, width=1206):
    """Turn a ME:/THEM: transcript into word boxes, left for them and right for you,
    which is the form OCR Plus reads to know who said what."""
    boxes, top, side = [], 300, "them"
    for raw in (text or "").split("\n"):
        line, where = raw.strip(), side
        if line.upper().startswith("ME:"):
            side = where = "me"
            line = line[3:].strip()
        elif line.upper().startswith("THEM:"):
            side = where = "them"
            line = line[5:].strip()
        elif line.startswith("[") and line.endswith("]"):
            where, line = "middle", line[1:-1].strip()
        if not line:
            continue
        wide = min(width * 0.7, 22.0 * len(line))
        left = 60.0 if where == "them" else (width - 60.0 - wide if where == "me" else (width - wide) / 2.0)
        boxes.append({"text": line, "x": left, "y": float(top), "w": wide, "h": 44.0, "conf": 96})
        top += 120
    return {"words": boxes}


def run_plus(text, app="", my_number=""):
    """Hand a transcript to OCR Plus and return (its report, problem)."""
    script = plus_path()
    if not script:
        return "", "it is not installed; its page is %s" % PLUS_PAGE
    try:
        handle, temp = tempfile.mkstemp(prefix=".tmp-claudekey-", suffix=".json" if has_sides(text) else ".txt", dir=docs_dir())
    except OSError as error:
        return "", "no room to work in the a-Shell folder (%s)" % why(error)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            if has_sides(text):
                json.dump(transcript_boxes(text), stream)
                argv = ["--boxes", temp, "--force", "chat"]
            else:
                stream.write(text + "\n")
                argv = ["--text", temp]
        if app:
            argv += ["--app", app]
        if my_number:
            argv += ["--my-number", my_number]
        out, err = io.StringIO(), io.StringIO()
        old_argv = sys.argv
        try:
            sys.argv = [script] + argv
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                runpy.run_path(script, run_name="__main__")
        except SystemExit:
            pass
        except Exception as error:  # the other tool failed; say so and carry on
            return "", "it stopped with %s" % type(error).__name__
        finally:
            sys.argv = old_argv
    finally:
        try:
            os.remove(temp)
        except OSError:
            pass
    report = out.getvalue().strip()
    if not report:
        return "", "it returned nothing%s" % (" (%s)" % err.getvalue().strip()[:120] if err.getvalue().strip() else "")
    return report, ""


def _run_python_file(script, argv):
    """Run another Python tool inside this one. Returns (exit code, problem)."""
    old_argv, old_dir = sys.argv, None
    try:
        old_dir = os.getcwd()
    except OSError:
        pass
    code = 0
    try:
        sys.argv = [script] + list(argv)
        runpy.run_path(script, run_name="__main__")
    except SystemExit as stop:
        code = stop.code if isinstance(stop.code, int) else (0 if stop.code is None else 1)
    except Exception as error:  # the other tool failed; say so and carry on
        return 1, "it stopped with %s" % type(error).__name__
    finally:
        sys.argv = old_argv
        if old_dir:
            try:
                os.chdir(old_dir)
            except OSError:
                pass
    return code, ""


def cmd_get_plus(args):
    """Download OCR Plus from its page, check it, and let it install itself."""
    base = plus_base()
    say("Downloading OCR Plus ...")
    data = fetch_public(base + "ocr_plus.py")
    info = fetch_public(base + "version.json", limit=4096)
    if not data:
        say("Could not download OCR Plus. Check the connection and try again. Nothing was changed.")
        return 1
    try:
        want = str(json.loads(info.decode("utf-8")).get("sha256", "")).strip().lower() if info else ""
    except (ValueError, AttributeError):
        want = ""
    if not want or hashlib.sha256(data).hexdigest() != want:
        say("The OCR Plus download does not match its fingerprint (the site may still be updating).")
        say("Nothing was changed. Try again in a few minutes, or use its own page: %s" % PLUS_PAGE)
        return 1
    folder = os.path.join(docs_dir(), "ocrplus")
    new = os.path.join(folder, "ocr_plus.new")
    try:
        os.makedirs(folder, exist_ok=True)
        with open(new, "wb") as stream:
            stream.write(data)
    except OSError:
        say("Could not write in the a-Shell folder. Nothing was changed.")
        return 1
    code, problem = _run_python_file(new, ["--finish-install"])
    try:
        os.remove(new)
    except OSError:
        pass
    if problem or code or not plus_path():
        say("OCR Plus did not finish installing%s. Its own page: %s" % (" (%s)" % problem if problem else "", PLUS_PAGE))
        return 1
    say("")
    say("OCR Plus is installed. Use it from here with: python3 ~/Documents/claudekey.py read --latest --chat --plus")
    return 0


def cmd_me(args):
    """Your own number, kept on this device only."""
    if not args:
        mine = load_my_number()
        if mine:
            say("Your number on this device: %s. Remove it with: python3 ~/Documents/claudekey.py me off" % mine)
        else:
            say("No number saved. Save yours with: python3 ~/Documents/claudekey.py me 2255550100")
        return 0
    if args == ["off"]:
        try:
            os.remove(me_path())
            say("Your number was removed from this device.")
        except OSError:
            say("No number was saved.")
        return 0
    mine = tidy_number(" ".join(args))
    if not mine:
        say("Give a ten digit number. Example: python3 ~/Documents/claudekey.py me 2255550100")
        return 2
    write_private(me_path(), mine + "\n")
    say("Saved on this device only: %s." % mine)
    say("It is left out of contact cards. With --drafts, each draft invites her to text you at it until it is in the chat.")
    return 0


def cmd_tone(args):
    """Notes on how you write, kept on this device, which the drafts follow."""
    if not args:
        tone = load_tone()
        if tone:
            say("Your tone notes: %s" % tone)
            say("Remove them with: python3 ~/Documents/claudekey.py tone off")
        else:
            say('No tone notes. Save some with: python3 ~/Documents/claudekey.py tone "short, warm, a little playful"')
        return 0
    if args == ["off"]:
        try:
            os.remove(tone_path())
            say("Tone notes removed.")
        except OSError:
            say("No tone notes were saved.")
        return 0
    tone = " ".join(" ".join(args).split())
    if len(tone) > MAX_TONE_CHARS:
        say("Keep the notes under %d characters. Nothing was saved." % MAX_TONE_CHARS)
        return 2
    write_private(tone_path(), tone + "\n")
    say("Saved on this device only. Drafts will follow: %s" % tone)
    return 0


# ---------------------------------------------------------------- commands

def ask_for_key():
    say("Paste or type the key here, then press return.")
    say("(It stays on this device. Nothing you type is shown to Claude chat.)")
    if sys.stdin is None:
        return ""
    try:
        if sys.stdin.isatty():
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                return getpass.getpass("key: ")
    except (EOFError, KeyboardInterrupt):
        return ""
    except Exception:  # hidden entry is not possible here; fall back to plain entry
        pass
    try:
        sys.stdout.write("key: ")
        sys.stdout.flush()
        typed = sys.stdin.readline()
        say("")
        return typed
    except (EOFError, KeyboardInterrupt, OSError, ValueError):
        return ""


def cmd_setup(args):
    return setup_key(args)[0]


def setup_key(args, pasted=""):
    """Take, check and save a key. pasted is clipboard text that was read already.
    Returns (exit code, what Claude's servers said about the key)."""
    one_button = bool(pasted)  # the one-button setup says what comes next by itself
    force = "--save-anyway" in args
    ask = "--type" in args or "--stdin" in args
    say("claudekey %s" % VERSION)
    key, source = "", ""
    if not ask:
        pasted = pasted or paste_please()
        if pasted and looks_like_key(pasted):
            key, source = clean_key(pasted), "clipboard"
    if not key:
        saved, where = find_key()
        if saved and not ask:
            remember_secret(saved)
            say("No new key on the clipboard. Re-checking the key already here (%s)." % redact(saved))
            key, source = saved, where
        else:
            if not ask and pasted is None:
                say("This device did not let the tool read the clipboard.")
                say("If iPhone asked about pasting, run this again and tap Allow Paste. If it never asked, copy the key and run")
                say("  pbpaste | python3 ~/Documents/claudekey.py --stdin")
                say("Or enter it now:")
            elif not ask:
                say("No key on the clipboard.")
                say("Make one at %s (Create key), copy it, and run this again." % KEY_PAGE)
                say("Or enter it now:")
            key, source = clean_key(ask_for_key()), "typed"
    remember_secret(key)
    ok, reason = check_shape(key)
    if not ok:
        say("That does not look like a Claude API key: %s." % reason)
        say("Nothing was saved.")
        return 1, "shape"
    say("1. Key found (%s): %s, %d characters." % (source, redact(key), len(key)))
    result = verify_key(key)
    verdict = result["verdict"]
    say("2. Check with Claude's servers: %s" % VERDICTS[verdict])
    if verdict in ("unexpected", "rejected", "spend_limit"):
        say("   (HTTP %s %s %s)" % (result["status"], result["kind"], result["note"]))
    if verdict == "needs_workspace":
        say("Nothing was saved. At %s make a new key," % KEY_PAGE)
        say("and under Scope pick one workspace, not Organization. Copy it and run this again.")
        return 1, verdict
    if verdict == "bad_key":
        say("Nothing was saved. Copy the whole key again from %s" % KEY_PAGE)
        return 1, verdict
    if verdict not in KEY_IS_REAL and not force:
        say("Nothing was saved, because the key could not be checked.")
        say("Run this again when you are online, or add --save-anyway to save it unchecked.")
        return 1, verdict
    try:
        save_key(key)
    except OSError as error:
        say("3. NOT SAVED: this device could not write the key (%s). %s" % (why(error), next_step(error)))
        return 1, "not_saved"
    try:
        profile_set(key)
    except OSError as error:
        say("3. The key is saved for this tool, but the start-up file (.profile) could not be written (%s)," % why(error))
        say("   so new a-Shell windows will not have %s set. %s" % (ENV_NAME, next_step(error)))
        return 1, "not_saved"
    say("3. Saved on this device. Every new a-Shell window will have %s set." % ENV_NAME)
    _, others = profile_status(key)
    if others:
        say("Note: %d older line(s) in .profile also set %s. This one runs last, so it wins." % (others, ENV_NAME))
    if not one_button:
        say("")
        say("Next: open a NEW a-Shell window, then run")
        say("  python3 ~/Documents/claudekey.py test")
    if source == "typed":
        say("")
        say("If the key is visible above, type: clear")
    if source in ("clipboard", "typed"):
        say("")
        left = clip_read() if clip_write("") else None
        if left is not None and key not in clean_key(left):
            say("Clipboard cleared, so the key is not left there.")
        else:
            say("The key may still be on the clipboard. Copy something else over it.")
    return 0, verdict


# ---------------------------------------------------------------- one button for everything

_practice = [0, 0]  # checks passed and run by the last practice run in this window

GO_NEXT = {
    "none": "One thing is left: your key. Make one at %s, copy it, then tap the same button again." % KEY_PAGE,
    "blocked": "iPhone did not allow the paste. Tap the same button again, and tap Allow Paste when it asks.",
    "shape": "Copy the whole Claude API key again, then tap the same button again.",
    "not_saved": "The key works but could not be saved everywhere. The reason is above. Then tap the same button again.",
    "bad_key": "Make a new key at %s, copy it, then tap the same button again." % KEY_PAGE,
    "needs_workspace": "Make a new key at %s with Scope set to one workspace, copy it, then tap the same button again." % KEY_PAGE,
}


def open_site(mark):
    """Open the website with a short result after the #. Nothing private is ever in it:
    only the version, two counts, and one word each for OCR Plus and the key.
    a-Shell's openurl rewrites a # unless the address already holds a % code, so one is always there."""
    address = "%s#%s" % (SITE, mark.replace(".", "%2E"))
    if "%" not in address:
        address += "%2E"
    if _missing(_run_raw(["openurl", address])):
        say("Open this page to carry on: %s" % address)
    else:
        say("The website shows this result. If it did not open: %s" % address)


def cmd_go(args):
    """The one button: OCR Plus, the key and the start-up file, then back to the website.
    Safe to run again at any time. It only does what is still missing."""
    say("Setting up. Leave this open until the website comes back.")
    say("")
    plus = "ok"
    if "fresh" in args or not plus_path():
        plus = "ok" if cmd_get_plus([]) == 0 else "problem"
        say("")
    key, verdict = load_saved_key(), ""
    remember_secret(key)
    if key:
        verdict = verify_key(key)["verdict"]
        say("Your saved key (%s): %s" % (redact(key), VERDICTS[verdict]))
        if verdict not in ("bad_key", "needs_workspace") and profile_status(key)[0] != "ok":  # a dead key is replaced below instead
            try:
                profile_set(key)
                say("Put the key back into the start-up file (.profile).")
            except OSError as error:
                say("The start-up file (.profile) could not be written (%s). %s" % (why(error), next_step(error)))
                verdict = "not_saved" if verdict in KEY_IS_REAL else verdict
    if not key or verdict in ("bad_key", "needs_workspace"):
        pasted = paste_please()
        if pasted and looks_like_key(pasted) and clean_key(pasted) != key:
            verdict = setup_key([], pasted=pasted)[1]
        elif not key and pasted and "sk-ant-" in pasted:
            verdict = "shape"
            say("What you copied cannot be used: %s." % check_shape("sk-ant-" + clean_key(pasted).split("sk-ant-", 1)[-1])[1])  # the reason never holds the key
        elif not key:
            verdict = "blocked" if pasted is None else "none"
            say("No key yet.")
    ready = verdict in KEY_IS_REAL
    say("")
    say("SETUP: claudekey %s, OCR Plus %s, key %s" % (
        "ok" if _practice[0] == _practice[1] else "PROBLEM", "ok" if plus == "ok" else "PROBLEM",
        "ok" if verdict == "valid" else "SAVED" if ready else "MISSING" if verdict in ("none", "blocked") else "PROBLEM"))
    if verdict in GO_NEXT:
        say(GO_NEXT[verdict])
    elif not ready:
        say("The key could not be checked. Tap the same button again in a few minutes.")
    elif verdict != "valid":
        say("The key is saved. %s." % VERDICTS[verdict])
    if "--stay" not in args:
        open_site("setup-%s-%d-%d-%s-%s" % (VERSION, _practice[0], _practice[1], plus, verdict))
    return 0 if ready and plus == "ok" and _practice[0] == _practice[1] else 1


def cmd_check(args):
    say("Checking this device (about 10 seconds) ...")
    say("")
    lines = ["claudekey %s report, %s" % (VERSION, time.strftime("%Y-%m-%d %H:%M"))]
    machine = ""
    try:
        machine = os.uname().machine
    except Exception:
        pass
    lines.append("device: python %s, %s %s" % (sys.version.split()[0], sys.platform, machine))
    folder = docs_dir()
    lines.append("folder writable: %s" % ("yes" if os.access(folder, os.W_OK) else "NO"))
    key, where = find_key()
    remember_secret(key)
    env_key = clean_key(os.environ.get(ENV_NAME, ""))
    remember_secret(env_key)
    problems = 0
    if not key:
        lines.append("key: NONE on this device. Run: python3 ~/Documents/claudekey.py")
        problems += 1
    else:
        ok, reason = check_shape(key)
        lines.append("key: %s, %d characters, from %s" % (redact(key), len(key), where))
        lines.append("key shape: %s" % ("ok" if ok else "PROBLEM: " + reason))
        try:
            days = int((time.time() - os.path.getmtime(key_path())) // 86400)
            lines.append("key saved: %d day(s) ago%s" % (days, "" if days <= OLD_KEY_DAYS else
                         " (over %d days: think about making a fresh key and deleting this one)" % OLD_KEY_DAYS))
        except OSError:
            pass
        problems += 0 if ok else 1
        state, others = profile_status(key)
        lines.append("start-up file (.profile): %s%s" % (
            {"ok": "ok", "missing": "MISSING, run: python3 ~/Documents/claudekey.py",
             "different": "HOLDS A DIFFERENT KEY, run: python3 ~/Documents/claudekey.py"}[state],
            ", plus %d other line(s) that set it" % others if others else ""))
        problems += 0 if state == "ok" else 1
        if not env_key:
            lines.append("this window: %s not set yet (open a new a-Shell window)" % ENV_NAME)
        elif env_key == key:
            lines.append("this window: %s is set and matches" % ENV_NAME)
        else:
            lines.append("this window: %s is set to a DIFFERENT key (%s)" % (ENV_NAME, redact(env_key)))
            problems += 1
    used, cap = month_usage(), load_cap()
    lines.append("paid requests this month: %d%s" % (used["requests"], " of your limit of %d" % cap if cap else " (no limit set)"))
    if month_dollars() is not None:
        lines.append("estimated cost this month: $%.4f%s" % (month_dollars(), " of your $%.2f limit" % load_dollar_cap() if load_dollar_cap() else ""))
    if _saved_names():
        lines.append("named keys saved: %s" % ", ".join(_saved_names()))
    lines.append("OCR Plus: %s" % ("found" if plus_path() else "not installed"))
    lines.append("your number: %s" % ("saved (ends %s)" % load_my_number()[-4:] if load_my_number() else "not saved"))
    lines.append("tone notes: %s" % ("saved" if load_tone() else "none"))
    lines.append("ffmpeg (HEIC photos, screen recordings): %s" % (
        "found" if "ffmpeg version" in "".join((_run_raw(["ffmpeg", "-version"], patience=20) or (0, "", ""))[1:]) else "not available here"))
    lines.append("clipboard tools: %s" % ("ok" if clip_tools() else "not available here"))
    if key and "--offline" not in args:
        result = verify_key(key)
        lines.append("live check: %s" % VERDICTS[result["verdict"]])
        if result["verdict"] in ("unexpected", "rejected", "spend_limit"):
            lines.append("  HTTP %s %s %s" % (result["status"], result["kind"], result["note"]))
        if result["verdict"] == "valid":
            chosen = pick_model(result["models"])
            lines.append("models this key can use: %d; for screenshots: %s" % (len(result["models"]), chosen or "none"))
            problems += 0 if chosen else 1
        else:
            problems += 1
    lines.append("RESULT: %s" % ("ALL GOOD" if problems == 0 else "%d PROBLEM(S)" % problems))
    text = scrub("\n".join(lines))
    say(text)
    try:
        write_private(report_path(), text + "\n")
        say("")
        say("Saved as claudekey_report.txt (the key is not in it).")
    except OSError as error:
        say("")
        say("This report could not be saved as a file (%s)." % why(error))
    if "--copy" in args:
        say("Copied. Paste it to Claude." if clip_write(text) else
            "It could not be copied on this device. Press and hold the report above, copy it, and paste it to Claude.")
    return 0 if problems == 0 else 1


def _key_or_complain():
    key, _ = find_key()
    remember_secret(key)
    if not key:
        say("No key on this device yet. Run: python3 ~/Documents/claudekey.py")
        return ""
    ok, reason = check_shape(key)
    if not ok:
        say("The saved key has a problem: %s. Run: python3 ~/Documents/claudekey.py" % reason)
        return ""
    return key


def _model_or_complain(key, need_images, need_pdf=False):
    result = verify_key(key)
    if result["verdict"] != "valid":
        say("Key check: %s" % VERDICTS[result["verdict"]])
        return ""
    model = pick_model(result["models"], need_images, need_pdf)
    if not model:
        say("This key cannot use any model that fits. Check the workspace in the Claude Console.")
    return model


def cmd_test(args):
    """One tiny paid message. With --back the website opens again with the outcome."""
    code, outcome = send_test()
    if "--back" in args:
        say("")
        open_site("tested-%s" % outcome)
    return code


def send_test():
    key = _key_or_complain()
    if not key:
        return 1, "none"
    model = _model_or_complain(key, need_images=False)
    if not model:
        return 1, "no_model"
    say("Sending one tiny message to %s ..." % model)
    body = request_body(model, 1000, "Reply with the single word OK.")
    reply = paid_call(key, body)
    if reply["status"] == 200 and reply["data"]:
        say("Claude answered: %s" % (reply_text(reply["data"]).strip()[:60] or "(no words: %s)" % no_text_reason(
            reply["data"], "an empty reply")))
        say("Used %s. The key works for real requests." % usage_line(reply["data"]))
        if cap_warning():
            say(cap_warning())
        return 0, "ok"
    verdict = verdict_of(reply)
    say("It did not go through: %s" % VERDICTS.get(verdict, verdict))
    if verdict == "capped":
        say("Reason: %s" % reply["note"])
    elif reply["note"]:
        say(("Claude's servers said: %s" if reply["status"] else "Detail: %s") % reply["note"])
    if verdict in ("timeout", "cut_off"):
        say("It may have been billed all the same.")
    if verdict in ("billing", "rejected", "spend_limit"):
        say("Add credit under Billing in the Claude Console. Max, Ultra and Team plans include API credits each month: claude.ai, Settings, Billing, API credits.")
    return 1, verdict


READ_FLAGS = ("--chat", "--no-save", "--join", "--latest", "--new", "--plus", "--clean", "--drafts", "--page")
READ_VALUES = ("--name", "--app", "--skip")


def split_args(args, flags, valued):
    """Sort arguments into (flags, values, others, problem)."""
    on, values, others, index = set(), {}, [], 0
    while index < len(args):
        arg = args[index]
        if arg in valued:
            if index + 1 >= len(args) or args[index + 1].startswith("--"):
                return on, values, others, "%s needs a value after it" % arg
            values.setdefault(arg, []).append(args[index + 1])
            index += 2
            continue
        if arg.startswith("--"):
            if arg not in flags:
                return on, values, others, "%s is not an option here" % arg
            on.add(arg)
        else:
            others.append(arg)
        index += 1
    return on, values, others, ""


PAGE_STYLE = """:root{color-scheme:light dark;--bg:#f4f7f7;--card:#fff;--ink:#0e2529;--soft:#4b6166;--line:#cfdcdc;--teal:#0b4f5c;--red:#c4321a}
@media(prefers-color-scheme:dark){:root{--bg:#071c21;--card:#0f2a31;--ink:#e8f1f0;--soft:#a3b8ba;--line:#24434b;--teal:#7fd0dc;--red:#ff9a80}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:17px/1.5 -apple-system,system-ui,sans-serif}
main{max-width:40rem;margin:0 auto;padding:1rem 1rem 4rem}h1{font-size:1.5rem;margin:2rem 0 .5rem}h2{font-size:1.1rem;margin:1.6rem 0 .6rem}
p{margin:.5rem 0}.soft{color:var(--soft);font-size:.92rem}.say{max-width:82%;width:fit-content;padding:.6rem .85rem;border-radius:1rem;margin:.4rem 0;background:var(--card);border:1px solid var(--line);white-space:pre-wrap;overflow-wrap:anywhere}
.me{margin-left:auto;background:#0b4f5c;color:#fff;border-color:#0b4f5c}.who{color:var(--soft);font-size:.8rem}.alert{border:2px solid var(--red);border-radius:.9rem;padding:.9rem;margin:1rem 0;background:var(--card)}
.alert b{font-size:1.5rem;display:block}.plain,.draft{background:var(--card);border:1px solid var(--line);border-radius:.9rem;padding:.9rem;margin:.6rem 0;white-space:pre-wrap;overflow-wrap:anywhere}
button{font-family:inherit;font-size:1rem;font-weight:700;min-height:2.9rem;padding:0 1.1rem;border-radius:.7rem;border:2px solid var(--teal);background:transparent;color:var(--teal);margin:.3rem .4rem .3rem 0}"""
PAGE_SCRIPT = """document.addEventListener("click",function(e){var b=e.target;if(b.nodeName!=="BUTTON")return;var t=document.getElementById(b.getAttribute("data-copy"));
var done=function(){b.textContent="Copied"};var old=function(){var a=document.createElement("textarea");a.value=t.textContent;document.body.appendChild(a);a.select();
try{if(document.execCommand("copy"))done();else b.textContent="Press and hold the text to copy it"}catch(x){b.textContent="Press and hold the text to copy it"}a.remove()};
if(navigator.clipboard&&navigator.clipboard.writeText)navigator.clipboard.writeText(t.textContent).then(done,old);else old()});"""


def page_path():
    return os.path.join(docs_dir(), "claudekey_page.html")


def split_drafts(text):
    """The numbered replies as a list, or the whole text as one when it is not numbered."""
    parts = [part.strip() for part in re.split(r"(?m)^\s*\d[.)]\s+", text or "") if part.strip()]
    return parts if len(parts) > 1 else [text.strip()] if (text or "").strip() else []


def page_html(readings):
    """The readings as one page that needs no internet. Every word from a picture or from
    Claude is escaped, and only this page's own script, named by a one-time code, may run."""
    code = base64.b64encode(os.urandom(18)).decode("ascii")
    body, count = [], 0

    def block(kind, text):
        nonlocal count
        count += 1
        return '<div class="%s" id="t%d">%s</div>\n' % (kind, count, html.escape(text))

    def copy_button(label, number):
        return '<button type="button" data-copy="t%d">%s</button>\n' % (number, html.escape(label))

    for item in readings:
        body.append("<h1>%s</h1>\n" % html.escape(item["title"]))
        if item["theirs"]:
            body.append('<div class="alert">They sent a phone number<b>%s</b>' % html.escape(", ".join(item["theirs"])))
            body.append('<span hidden id="n%d">%s</span>' % (count, html.escape(item["theirs"][0])))
            body.append('<button type="button" data-copy="n%d">Copy the number</button>' % count)
            body.append("<p>%s</p></div>\n" % html.escape(
                "The contact card is saved. In Files, open the a-Shell folder and tap %s." % item["card"] if item["card"] else
                "No reply was drafted. Text or call instead."))
        if has_sides(item["text"]):
            for line in item["text"].split("\n"):
                found = re.match(r"^\s*(ME|THEM):\s?(.*)$", line, re.I)
                if found:
                    body.append('<div class="say%s">%s</div>\n' % (" me" if found.group(1).upper() == "ME" else "", html.escape(found.group(2))))
                elif line.strip():
                    body.append('<p class="who">%s</p>\n' % html.escape(line.strip()))
            count += 1
            body.append('<div hidden id="t%d">%s</div>' % (count, html.escape(item["text"])))
        else:
            body.append(block("plain", item["text"]))
        body.append(copy_button("Copy all of it", count))
        if item["drafts"]:
            body.append("<h2>Reply drafts</h2>\n<p class=\"soft\">Nothing is sent for you. Copy one and paste it yourself.</p>\n")
            for draft in split_drafts(item["drafts"]):
                body.append(block("draft", draft))
                body.append(copy_button("Copy this one", count))
        if item["plus"]:
            body.append("<h2>OCR Plus report</h2>\n" + block("plain", item["plus"]) + copy_button("Copy the report", count))
        body.append('<p class="soft">%s</p>\n' % html.escape(item["note"]))
    return ('<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">\n'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'nonce-%s\'; script-src \'nonce-%s\'">\n'
            '<title>What it says</title>\n<style nonce="%s">%s</style></head><body><main>\n%s</main>\n<script nonce="%s">%s</script></body></html>\n' % (
                code, code, code, PAGE_STYLE, "".join(body), code, PAGE_SCRIPT))


def show_page(readings):
    """Write the page into the a-Shell folder and open it in a-Shell's own browser."""
    if not readings:
        return
    say("")
    try:
        write_private(page_path(), scrub(page_html(readings)).encode("utf-8", "replace").decode("utf-8"))
    except OSError as error:
        say("The page could not be written (%s). The text is above." % why(error))
        return
    if _missing(_run_raw(["internalbrowser", page_path()])):
        say("The page is saved as claudekey_page.html, but it could not be opened here. The text is above.")
    else:
        say("Opened as a page. Close it to come back to a-Shell. It is also saved as claudekey_page.html.")


def _show_reading(text, note, out_path, options, values, key="", model=""):
    """Print one transcript, then its numbers, contact card, drafts and saved copies.
    Returns the same things for the page."""
    shown = {"title": os.path.basename(out_path)[:-4], "text": text, "note": note, "theirs": [], "card": "", "drafts": "", "plus": ""}
    say(text)
    skip = values.get("--skip", []) + ([load_my_number()] if load_my_number() else [])
    theirs, yours = numbers_by_side(text, skip=skip)
    shown["theirs"] = theirs
    app = (values.get("--app") or [""])[-1]
    if theirs:
        say("")
        say("PHONE NUMBER(S) IN THIS PICTURE: %s" % ", ".join(theirs))
    if yours:
        say("(your own side also shows %s; left out of any contact card)" % ", ".join(yours))
    person = contact_name((values.get("--name") or [""])[-1], app)
    if theirs and values.get("--name"):
        card = save_contact(person, theirs)
        shown["card"] = card
        if card:
            say("CONTACT CARD saved: %s (in Files, open the a-Shell folder and tap it to add the contact)" % card)
        else:
            say("Could not save a contact card.")
    elif theirs:
        say("To make a contact card, add: --name Her-name --app App-name")
    if "--drafts" in options:
        say("")
        if theirs:
            say("They sent a phone number, so no reply was drafted. Text or call instead.")
        elif not has_sides(text):
            say("Replies are only drafted for chats. Add --chat.")
        else:
            drafts, used, problem = draft_replies(key, model, text)
            if problem:
                say("No drafts: %s" % problem)
            else:
                shown["drafts"] = drafts
                say("THREE REPLY DRAFTS (nothing is sent; you paste the one you pick):")
                say(drafts)
                say("(%s)" % used)
    wants_plus = "--plus" in options or "--clean" in options
    if "--no-save" in options:
        say("(%s)" % note)
    else:
        try:
            with open(out_path, "w", encoding="utf-8", errors="replace") as stream:
                stream.write(text + "\n")
            say("(saved as %s; %s)" % (os.path.basename(out_path), note))
        except OSError:
            say("(could not save a text copy; %s)" % note)
    if wants_plus:
        report, problem = run_plus(text, app, skip[0] if skip else "")
        say("")
        if problem:
            say("OCR Plus not run: %s." % problem)
        else:
            shown["plus"] = report
            say("== OCR Plus report")
            say(report)
    return shown


def cmd_read(args):
    options, values, paths, problem = split_args(args, READ_FLAGS, READ_VALUES)
    if problem:
        say("%s. See: python3 ~/Documents/claudekey.py --help" % problem)
        return 2
    marks = {}
    if "--new" in options:
        if "--join" in options or "--latest" in options or paths:
            say("--new picks the pictures itself, so use it without --join, --latest or file names.")
            return 2
        fresh, left, first = new_pictures()
        if not fresh:
            say("No new pictures since the last run." if not first else
                "There is no picture in the a-Shell folder yet. In Photos, tap Share, Save to Files, a-Shell.")
            return 0 if not first else 1
        if first:
            say("First run: reading only the newest picture. Later runs read everything saved after it.")
        if left:
            say("%d more new pictures are waiting. Run this again after this batch." % left)
        paths = [item[2] for item in fresh]
        marks = dict((item[2], (item[0], item[1])) for item in fresh)
    if "--latest" in options:
        newest = newest_picture()
        if not newest:
            say("There is no picture in the a-Shell folder yet. In Photos, tap Share, Save to Files, a-Shell.")
            return 1
        paths = [newest]
    paths = [find_picture(path) for path in paths]
    if not paths:
        say("Name a picture: python3 ~/Documents/claudekey.py read screenshot.png --chat")
        return 2
    if "--join" in options and len(paths) < 2:
        say("--join needs two or more pictures, in order.")
        return 2
    key = _key_or_complain()
    if not key:
        return 1
    model = _model_or_complain(key, need_images=True, need_pdf=any(p.lower().endswith(".pdf") for p in paths))
    if not model:
        return 1
    chat = "--chat" in options
    failures, shown = 0, []
    if "--join" in options:
        say("== %d pictures as one text" % len(paths))
        text, note, problem = read_pictures(key, model, paths, chat=chat)
        if problem:
            say("Could not read them: %s" % problem)
            failures += 1
        else:
            shown.append(_show_reading(text, note, paths[0] + ".joined.txt", options, values, key, model))
    else:
        for path in paths:
            say("== %s" % os.path.basename(path))
            unusable = load_image(path)[2] if path in marks else ""
            if unusable:
                say("Skipped: %s" % unusable)  # a file that can never be read must not block the rest
                mark_seen(*marks[path])
                failures += 1
                continue
            if looks_like_video(path):
                folder, frames, about, problem = video_frames(path)
                try:
                    if not problem:
                        say("(%s)" % about)
                        text, note, problem = read_pictures(key, model, frames, chat=chat)
                finally:
                    if folder:
                        _remove_tree(folder)
            else:
                text, note, problem = read_image(key, model, path, chat=chat)
            if problem:
                say("Could not read it: %s" % problem)
                failures += 1
                if path in marks:
                    say("Stopped here. Run it again to carry on from this picture.")
                    break
                continue
            shown.append(_show_reading(text, note, path + ".txt", options, values, key, model))
            if path in marks:
                mark_seen(*marks[path])
    if cap_warning():
        say("")
        say(cap_warning())
    if "--page" in options:
        show_page(shown)
    return 1 if failures else 0


def cmd_usage(args):
    used, cap = month_usage(), load_cap()
    say("This month (%s): %d paid requests, %d tokens in, %d out." % (month_now(), used["requests"], used["in"], used["out"]))
    dollars, limit = month_dollars(), load_dollar_cap()
    if dollars is None:
        say("No prices set, so no dollar estimate. Set yours with: python3 ~/Documents/claudekey.py rates IN OUT")
    else:
        rates = load_rates()
        say("About $%.4f at your rates ($%g in, $%g out per million tokens)." % (dollars, rates[0], rates[1]))
    if cap:
        say("Your limit: %d paid requests a month. Change it with: python3 ~/Documents/claudekey.py cap NUMBER" % cap)
    if limit:
        say("Your limit: $%.2f a month. Change it with: python3 ~/Documents/claudekey.py cap --dollars NUMBER" % limit)
    if not cap and not limit:
        say("No monthly limit set. Set one with: python3 ~/Documents/claudekey.py cap 100")
    say("This counts only requests made with this tool. The bill itself is in the Claude Console.")
    return 0


def _number(word):
    try:
        value = float(word)
    except (TypeError, ValueError):
        return None
    return value if 0 <= value < 1e7 and value == value else None


def cmd_cap(args):
    if not args:
        return cmd_usage(args)
    if args[0] == "--dollars":
        word = args[1].lower() if len(args) == 2 else ""
        if word in ("off", "none", "0"):
            try:
                os.remove(dollar_cap_path())
            except OSError:
                pass
            say("Dollar limit removed.")
            return 0
        amount = _number(word)
        if amount is None or amount <= 0:
            say("Give an amount, or off. Example: python3 ~/Documents/claudekey.py cap --dollars 5")
            return 2
        if not load_rates():
            say("Set your prices first, so dollars can be worked out: python3 ~/Documents/claudekey.py rates IN OUT")
            return 1
        write_private(dollar_cap_path(), "%.2f\n" % amount)
        say("Monthly limit set: $%.2f. This tool stops sending when its estimate reaches it." % amount)
        return 0
    word = args[0].lower()
    if word in ("off", "none", "0"):
        try:
            os.remove(cap_path())
        except OSError:
            pass
        say("Monthly limit removed.")
        return 0
    if not word.isdigit() or len(args) != 1:
        say("Give a number of paid requests a month, or off. Example: python3 ~/Documents/claudekey.py cap 100")
        return 2
    write_private(cap_path(), "%d\n" % int(word))
    say("Monthly limit set: %d paid requests. This tool stops sending when it is reached." % int(word))
    return 0


def cmd_rates(args):
    """Your own prices in dollars per million tokens, used only for the estimate."""
    if not args:
        rates = load_rates()
        if rates:
            say("Your rates: $%g in, $%g out, per million tokens." % rates)
        else:
            say("No rates set. Copy the two prices for your model from Claude's pricing page, then:")
            say("  python3 ~/Documents/claudekey.py rates IN OUT")
        return 0
    if args[0].lower() in ("off", "none"):
        for path in (rates_path(), dollar_cap_path()):
            try:
                os.remove(path)
            except OSError:
                pass
        say("Rates removed, and the dollar limit with them.")
        return 0
    pair = [_number(word) for word in args]
    if len(pair) != 2 or None in pair:
        say("Give two prices in dollars per million tokens: input first, then output.")
        say("Example: python3 ~/Documents/claudekey.py rates 1 5")
        return 2
    write_private(rates_path(), json.dumps({"in": pair[0], "out": pair[1]}) + "\n")
    say("Rates saved: $%g in, $%g out, per million tokens." % (pair[0], pair[1]))
    return 0


def _named_key_path(name):
    return os.path.join(keys_dir(), name) if _NAME_OK.match(name or "") else ""


def _saved_names():
    try:
        return sorted(name for name in os.listdir(keys_dir()) if _NAME_OK.match(name))
    except OSError:
        return []


def cmd_keys(args):
    active = load_saved_key()
    remember_secret(active)
    names = _saved_names()
    say("In use now: %s" % (redact(active) if active else "no key"))
    if not names:
        say("No extra keys saved. Keep the current one under a name with: python3 ~/Documents/claudekey.py save-as NAME")
        return 0
    for name in names:
        try:
            with open(_named_key_path(name), "r", encoding="utf-8") as stream:
                key = clean_key(stream.read())
        except OSError:
            key = ""
        remember_secret(key)
        say("  %s: %s%s" % (name, redact(key), "  (in use)" if key and key == active else ""))
    say("Switch with: python3 ~/Documents/claudekey.py use NAME")
    return 0


def cmd_save_as(args):
    path = _named_key_path(args[0]) if len(args) == 1 else ""
    if not path:
        say("Give one name made of letters, digits, - or _. Example: python3 ~/Documents/claudekey.py save-as work")
        return 2
    key = _key_or_complain()
    if not key:
        return 1
    os.makedirs(keys_dir(), exist_ok=True)
    try:
        os.chmod(keys_dir(), 0o700)
    except OSError:
        pass
    write_private(path, key + "\n")
    say("Saved the key in use (%s) under the name %s." % (redact(key), args[0]))
    return 0


def cmd_use(args):
    path = _named_key_path(args[0]) if len(args) == 1 else ""
    if not path:
        say("Give the name of a saved key. See them with: python3 ~/Documents/claudekey.py keys")
        return 2
    try:
        with open(path, "r", encoding="utf-8") as stream:
            key = clean_key(stream.read())
    except OSError:
        say("There is no saved key named %s. See them with: python3 ~/Documents/claudekey.py keys" % args[0])
        return 1
    remember_secret(key)
    ok, reason = check_shape(key)
    if not ok:
        say("The key saved as %s has a problem: %s." % (args[0], reason))
        return 1
    save_key(key)
    try:
        profile_set(key)
    except OSError as error:
        say("Now using %s in this tool, but the start-up file (.profile) could not be written (%s)." % (args[0], why(error)))
        return 1
    say("Now using %s (%s). Open a NEW a-Shell window, then run: python3 ~/Documents/claudekey.py check" % (args[0], redact(key)))
    return 0


def cmd_finish_install(args):
    """Second half of the one-tap install: check the download, swap it in, practice run."""
    me = os.path.abspath(__file__)
    target = os.path.join(os.path.dirname(me), "claudekey.py")
    want = args[0].strip().lower() if args else ""
    try:
        with open(me, "rb") as stream:
            got = hashlib.sha256(stream.read()).hexdigest()
    except OSError:
        say("Could not read the download. Tap the same button again.")
        return 1
    if want and got != want:
        if me != target:
            try:
                os.remove(me)
            except OSError:
                pass
        say("The download does not match this page yet (the site may still be updating).")
        say("Nothing was changed. Tap the same button again in a few minutes.")
        return 1
    if me != target:
        os.replace(me, target)
    say("Installed claudekey %s. Running a practice run ..." % VERSION)
    say("")
    result = cmd_selftest([])
    if "go" in args[1:]:
        say("")
        return cmd_go(["fresh"])
    if "all" in args[1:]:
        say("")
        extra = cmd_get_plus([])
        say("")
        say("INSTALL ALL: claudekey %s, OCR Plus %s" % ("ok" if result == 0 else "PROBLEM", "ok" if extra == 0 else "PROBLEM"))
        return result or extra
    return result


def forget_everything():
    removed = []
    key = load_saved_key()
    remember_secret(key)
    try:
        os.remove(key_path())
        removed.append("saved key file")
    except OSError:
        pass
    names = _saved_names()
    for name in names:
        try:
            os.remove(_named_key_path(name))
        except OSError:
            pass
    gone = len(names) - len(_saved_names())
    if gone:
        removed.append("%d named key(s)" % gone)
    for extra in (page_path(), usage_path(), cap_path(), dollar_cap_path(), rates_path(), me_path(), tone_path(), seen_path()):
        try:
            os.remove(extra)
        except OSError:
            pass
    for folder in (keys_dir(), key_dir()):
        try:
            os.rmdir(folder)
        except OSError:
            pass
    try:
        if profile_remove():
            removed.append("line in .profile")
    except OSError:
        pass  # cmd_forget says so
    if os.environ.pop(ENV_NAME, None) is not None:
        removed.append("%s in this window" % ENV_NAME)
    try:
        os.remove(report_path())
        removed.append("report file")
    except OSError:
        pass
    return removed


def cmd_forget(args):
    removed = forget_everything()
    say("Removed: %s." % ", ".join(removed) if removed else "There was nothing to remove.")
    if load_saved_key() or _saved_names():
        say("NOT REMOVED: a saved key file is still on this device. Delete the .claudekey folder in Files.")
    if BLOCK_START in _read_profile():
        say("NOT REMOVED: this tool's line in .profile could not be taken out. Remove it by hand.")
    if profile_status("")[1]:
        say("Your own line(s) in .profile still set %s. This tool never edits those, so remove them yourself." % ENV_NAME)
    try:
        with open(profile_path() + ".before-claudekey", encoding="utf-8", errors="replace") as stream:
            if _KEY_FINDER.search(stream.read()):
                say("The copy of your old start-up file (.profile.before-claudekey) also holds a key. Delete it in Files.")
    except OSError:
        pass
    say("To switch the key off everywhere, also delete it at %s" % KEY_PAGE)
    return 0


# ---------------------------------------------------------------- practice server

_YES, _NO = {"supported": True}, {"supported": False}
PRACTICE_MODELS = [
    {"id": "claude-opus-practice", "line": "opus", "lifecycle": "active", "type": "model", "max_tokens": 128000,
     "capabilities": {"image_input": _YES, "pdf_input": _YES, "effort": {"supported": True, "low": _YES},
                      "thinking": {"supported": True, "types": {"adaptive": _YES, "disabled": _NO}}}},
    {"id": "claude-haiku-nopdf", "line": "haiku", "lifecycle": "active", "type": "model",
     "capabilities": {"image_input": {"supported": False}, "pdf_input": {"supported": False}}},
    {"id": "claude-haiku-retired", "line": "haiku", "lifecycle": "retired", "type": "model",
     "capabilities": {"image_input": {"supported": True}}},
    {"id": "claude-haiku-practice", "line": "haiku", "lifecycle": "active", "type": "model", "max_tokens": 64000,
     "capabilities": {"image_input": _YES, "pdf_input": _YES, "effort": {"supported": True, "low": _YES},
                      "thinking": {"supported": True, "types": {"adaptive": _YES, "disabled": _YES}}}},
]
PRACTICE_CHAT = "[Today 9:41 AM]\nME: Hey there\nTHEM: Call me at (225) 555-0142"
PRACTICE_JOINED = "[Today 9:41 AM]\nME: Hey there, text me at 225-555-0199\nTHEM: Mine is (225) 555-0142\nTHEM: See you at 8"
_PRACTICE_FAILS = {"BADKEY": (401, "authentication_error"), "NOPERM": (403, "permission_error"),
                   "BILLING": (402, "billing_error"), "RATELIM": (429, "rate_limit_error"),
                   "DOWNNOW": (529, "overloaded_error"), "SPENT": (400, "invalid_request_error"),
                   "ORGWIDE": (400, "invalid_request_error")}
_PRACTICE_WORDS = {"ORGWIDE": "This API key is not scoped to a workspace, so this request must include the "
                              "anthropic-workspace-id header with the ID of the workspace to use."}


class PracticeHandler(BaseHTTPRequestHandler):
    """Stands in for Claude's servers so the tool can be tried with no key."""

    seen = []

    def log_message(self, *args):
        pass

    def _send(self, status, body):
        raw = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _gate(self):
        key = self.headers.get("x-api-key", "")
        type(self).seen.append((self.command, self.path.split("?")[0], key))
        if not self.headers.get("anthropic-version"):
            self._send(400, {"type": "error", "error": {"type": "invalid_request_error",
                                                       "message": "anthropic-version header is required"}})
            return False
        for marker, (status, kind) in _PRACTICE_FAILS.items():
            if marker in key:
                self._send(status, {"type": "error", "error": {
                    "type": kind, "message": _PRACTICE_WORDS.get(marker, "practice " + kind)}})
                return False
        if "BROKEN" in key:  # the connection drops half way through the answer
            self.send_response(200)
            self.send_header("content-length", "500")
            self.end_headers()
            self.wfile.write(b'{"data": [')
            return False
        if not key.startswith("sk-ant-"):
            self._send(401, {"type": "error", "error": {"type": "authentication_error", "message": "invalid x-api-key"}})
            return False
        return True

    def do_GET(self):
        if not self._gate():
            return
        if self.path.split("?")[0] == "/v1/models":
            self._send(200, {"data": PRACTICE_MODELS, "has_more": False})
        else:
            self._send(404, {"type": "error", "error": {"type": "not_found_error", "message": "no such path"}})

    def do_POST(self):
        length = int(self.headers.get("content-length") or 0)
        raw = self.rfile.read(length) if length else b""
        if not self._gate():
            return
        if self.path.split("?")[0] != "/v1/messages":
            self._send(404, {"type": "error", "error": {"type": "not_found_error", "message": "no such path"}})
            return
        try:
            body = json.loads(raw.decode("utf-8"))
            content = body["messages"][0]["content"]
            assert body["model"] and int(body["max_tokens"]) > 0
        except Exception:
            self._send(400, {"type": "error", "error": {"type": "invalid_request_error", "message": "bad body"}})
            return
        # Today's models think before they answer unless told not to, and the thinking
        # comes out of max_tokens, so a small limit can leave no words at all.
        able = [m for m in PRACTICE_MODELS if m["id"] == body["model"]]
        thinks = bool(able and _can(able[0], "thinking"))
        if (body.get("thinking") or {}).get("type") == "disabled":
            if thinks and not _can(able[0], "thinking", "types", "disabled"):
                self._send(400, {"type": "error", "error": {"type": "invalid_request_error", "message":
                                                           '"thinking.type.disabled" is not supported for this model.'}})
                return
            thinks = False
        thought = (600 if (body.get("output_config") or {}).get("effort") == "low" else 3000) if thinks else 0
        if thought and int(body["max_tokens"]) <= thought:
            self._send(200, {"type": "message", "role": "assistant", "model": body["model"], "stop_reason": "max_tokens",
                             "content": [{"type": "thinking", "thinking": "", "signature": "practice"}],
                             "usage": {"input_tokens": 12, "output_tokens": int(body["max_tokens"])}})
            return
        text, stop = "OK", "end_turn"
        if isinstance(content, str) and "three different short replies" in content:
            text = "1. Saturday works for me.\n2. Sounds fun, where?\n3. I am in. What time?"
            invited = re.search(r"move to text at (\d{3}-\d{3}-\d{4})", content)
            if invited:
                text += "\n(each one invites her to text %s)" % invited.group(1)
            if "how ME writes: " in content:
                text += "\n(written to your notes: %s)" % content.split("how ME writes: ")[1].split("\n")[0]
        if isinstance(content, list):
            image = [b for b in content if isinstance(b, dict) and b.get("type") == "image"]
            words = " ".join(str(b.get("text", "")) for b in content if isinstance(b, dict))
            for one in image:
                source = one.get("source") or {}
                try:
                    picture = base64.b64decode(source.get("data", ""), validate=True)
                except Exception:
                    picture = b""
                if image_type(picture[:16]) != source.get("media_type"):
                    self._send(400, {"type": "error", "error": {"type": "invalid_request_error",
                                                               "message": "image does not match media_type"}})
                    return
                if len(picture) > 4000:
                    stop = "max_tokens"
            papers = [b for b in content if isinstance(b, dict) and b.get("type") == "document"]
            for one in papers:
                source = one.get("source") or {}
                try:
                    paper = base64.b64decode(source.get("data", ""), validate=True)
                except Exception:
                    paper = b""
                if not is_pdf(paper[:8]) or source.get("media_type") != "application/pdf":
                    self._send(400, {"type": "error", "error": {"type": "invalid_request_error",
                                                               "message": "document is not a PDF"}})
                    return
            if papers:
                text = "Page 1\nCall the office at (225) 555-0177"
            elif len(image) > 1:
                joined = "single text" in words
                text = (PRACTICE_JOINED if "THEM:" in words else "Hey there\nSee you at 8") if joined else "NOT ASKED TO JOIN"
            elif image:
                text = PRACTICE_CHAT if "THEM:" in words else "Hey there\nCall me at (225) 555-0142"
        self._send(200, {"type": "message", "role": "assistant", "model": body["model"],
                         "content": ([{"type": "thinking", "thinking": "", "signature": "practice"}] if thinks else [])
                         + [{"type": "text", "text": text}], "stop_reason": stop,
                         "usage": {"input_tokens": 12, "output_tokens": 3 + thought}})


def start_practice_server(handler=PracticeHandler):
    server = HTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
    thread.daemon = True
    thread.start()
    return server, "http://127.0.0.1:%d" % server.server_address[1]


def tiny_png(width=4, height=4, padding=0):
    """A valid PNG made from scratch, for the practice run."""
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    rows = b"".join(b"\x00" + b"\xff\xff\xff" * width for _ in range(height))
    extra = chunk(b"tEXt", b"pad\x00" + b"x" * padding) if padding else b""
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + extra + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def cmd_selftest(args):
    """Practice run: every part of the tool against a stand-in server on this device."""
    results = []

    def check(name, passed):
        results.append((name, bool(passed)))
        say("  %s  %s" % ("ok  " if passed else "FAIL", name))

    good = "sk-ant-api03-" + "PRACTICEpractice0123456789abcdefghijklmnopqrstuv-AAAA"
    saved_env = {name: os.environ.get(name) for name in ("CLAUDEKEY_HOME", "CLAUDEKEY_BASE_URL", ENV_NAME, "CLAUDEKEY_MODEL")}
    workdir = tempfile.mkdtemp(prefix="claudekey-practice-", dir=docs_dir() if os.access(docs_dir(), os.W_OK) else None)
    server, root = None, ""
    say("claudekey %s practice run (no key, no internet needed)" % VERSION)
    try:
        os.environ["CLAUDEKEY_HOME"] = workdir
        os.environ.pop(ENV_NAME, None)
        os.environ.pop("CLAUDEKEY_MODEL", None)
        server, root = start_practice_server()
        os.environ["CLAUDEKEY_BASE_URL"] = root
        remember_secret(good)

        check("cleans a pasted key", clean_key("  export %s='%s'\n" % (ENV_NAME, good)) == good)
        check("accepts a well-formed key", check_shape(good)[0])
        check("rejects a short key", not check_shape("sk-ant-short")[0])
        check("rejects an admin key", not check_shape(good.replace("api03", "admin01"))[0])
        check("never prints a key", good not in scrub("the key is %s." % good))

        check("good key is VALID", verify_key(good)["verdict"] == "valid")
        check("wrong key is refused", verify_key(good + "BADKEY")["verdict"] == "bad_key")
        check("billing problem is named", verify_key(good + "BILLING")["verdict"] == "billing")
        check("rate limit is named", verify_key(good + "RATELIM")["verdict"] == "busy")
        check("the results page keeps pictures' words as words", "<script>alert" not in page_html([{
            "title": "a", "text": "THEM: <script>alert(1)</script>", "note": "", "theirs": [], "card": "", "drafts": "", "plus": ""}]))
        check("busy servers are named", api_call("GET", "/v1/models", good + "DOWNNOW")["status"] == 529)
        check("a key for the whole organization is named", verify_key(good + "ORGWIDE")["verdict"] == "needs_workspace")
        check("a broken connection is named", verify_key(good + "BROKEN")["verdict"] == "cut_off")
        check("picks the cheapest live model", pick_model(verify_key(good)["models"]) == "claude-haiku-practice")
        check("thinking cannot use up a reply", all(reply_text(api_call("POST", "/v1/messages", good, request_body(
            model, 1000, "Say OK"))["data"]) == "OK" for model in ("claude-haiku-practice", "claude-opus-practice")))

        with open(profile_path(), "w", encoding="utf-8") as stream:
            stream.write("alias ll='ls -l'\n")
        save_key(good)
        profile_set(good)
        profile_set(good)
        text = _read_profile()
        check("saves the key and reads it back", load_saved_key() == good)
        check("start-up file has one key line", text.count("export %s=" % ENV_NAME) == 1 and profile_status(good)[0] == "ok")
        check("start-up file keeps your other lines", text.startswith("alias ll='ls -l'\n"))

        picture = os.path.join(workdir, "shot.png")
        with open(picture, "wb") as stream:
            stream.write(tiny_png())
        words, _, problem = read_image(good, "claude-haiku-practice", picture, chat=True)
        check("reads a chat screenshot", words == PRACTICE_CHAT and not problem)
        check("finds the phone number", phone_numbers(words) == ["225-555-0142"])
        second = os.path.join(workdir, "shot2.png")
        with open(second, "wb") as stream:
            stream.write(tiny_png(5, 5))
        joined = read_pictures(good, "claude-haiku-practice", [picture, second], chat=True)[0]
        check("joins two screenshots into one chat", joined == PRACTICE_JOINED)
        check("keeps your own number out of her contact", numbers_by_side(joined) == (["225-555-0142"], ["225-555-0199"]))
        card = save_contact(contact_name("Anna", "Hinge"), ["225-555-0142"])
        with open(os.path.join(workdir, card), "rb") as stream:
            check("writes a contact card", b"FN:Anna Hinge\r\nTEL;TYPE=CELL:+12255550142\r\n" in stream.read())
        check("finds the newest picture", newest_picture() == second or os.path.getmtime(picture) == os.path.getmtime(second))
        check("counts paid requests", month_usage()["requests"] == 2)
        paper = os.path.join(workdir, "letter.pdf")
        with open(paper, "wb") as stream:
            stream.write(b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n")
        check("reads a PDF", "Page 1" in read_image(good, "claude-haiku-practice", paper)[0])
        check("drafts three replies", draft_replies(good, "claude-haiku-practice", PRACTICE_CHAT)[0].count("\n") == 2)
        write_private(rates_path(), json.dumps({"in": 1000000.0, "out": 0.0}) + "\n")
        check("estimates cost from your rates", abs(month_dollars() - month_usage()["in"]) < 1e-6)
        os.remove(rates_path())
        boxes = transcript_boxes(PRACTICE_JOINED)["words"]
        check("marks who said what for OCR Plus", len(boxes) == 4 and boxes[1]["x"] > boxes[2]["x"] == 60.0)
        os.makedirs(keys_dir(), exist_ok=True)
        write_private(_named_key_path("spare"), good + "\n")
        check("keeps a second key by name", _saved_names() == ["spare"])
        sent = month_usage()["requests"]
        write_private(cap_path(), "%d\n" % sent)
        check("monthly limit stops paid requests", "limit" in read_image(good, "m", picture)[2] and month_usage()["requests"] == sent)
        os.remove(cap_path())
        with open(picture, "wb") as stream:
            stream.write(b"\x00\x00\x00\x18ftypheic" + b"\x00" * 32)
        check("explains a HEIC photo", "HEIC" in read_image(good, "m", picture)[2])
        os.remove(picture)

        write_private(me_path(), "2255550199\n")
        write_private(tone_path(), "short and warm\n")
        check("keeps your own number out of contact cards", numbers_by_side(PRACTICE_JOINED, skip=[load_my_number()]) == (["225-555-0142"], []))
        drafts = draft_replies(good, "m", "ME: Hi\nTHEM: Hello there")[0]
        check("drafts invite her to text your saved number", "text 225-555-0199" in drafts)
        check("drafts follow your tone notes", "short and warm" in drafts)
        check("no invitation once your number is in the chat", "move to text" not in draft_prompt("ME: I am at 225-555-0199\nTHEM: ok", load_my_number()))
        first = os.path.join(workdir, "IMG_1.png")
        with open(first, "wb") as stream:
            stream.write(tiny_png())
        later = time.time() + 1000
        os.utime(first, (later, later))
        check("first --new run takes only the newest picture", [item[1] for item in new_pictures()[0]] == ["IMG_1.png"] and new_pictures()[2])
        mark_seen(later, "IMG_1.png")
        second = os.path.join(workdir, "IMG_2.png")
        with open(second, "wb") as stream:
            stream.write(tiny_png())
        os.utime(second, (later + 1000, later + 1000))
        check("later --new runs take only newer pictures", [item[1] for item in new_pictures()[0]] == ["IMG_2.png"])
        check("checks a converted photo is whole", jpeg_size(b"\xff\xd8\xff\xc0\x00\x11\x08\x02\x00\x01\x00\x03") == (256, 512)
              and heic_size(b"\x00\x00\x00\x14ispe\x00\x00\x00\x00\x00\x00\x0f\xc0\x00\x00\x0b\xd0") == (4032, 3024))
        os.remove(first)
        os.remove(second)

        os.environ[ENV_NAME] = good
        forget_everything()
        check("forget removes everything", not load_saved_key() and profile_status(good)[0] == "missing"
              and _read_profile() == "alias ll='ls -l'\n" and ENV_NAME not in os.environ)
    except Exception as error:  # a crash is a failed run, never a silent pass
        check("ran without crashing (%s: %s)" % (type(error).__name__, str(error)[:80]), False)
    finally:
        if server is not None:
            server.shutdown()
            server.server_close()
        for name, value in saved_env.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        _remove_tree(workdir)
    passed = sum(1 for _, ok in results if ok)
    _practice[:] = [passed, len(results)]
    say("")
    say("PRACTICE RUN: %d of %d passed%s" % (passed, len(results), "" if passed == len(results) else "  <-- send this to Claude"))
    say("clipboard tools on this device: %s" % ("found" if clip_tools() else "not found (you will type the key instead)"))
    return 0 if passed == len(results) else 1


def _remove_tree(path):
    for folder, dirs, files in os.walk(path, topdown=False):
        for name in files:
            try:
                os.remove(os.path.join(folder, name))
            except OSError:
                pass
        for name in dirs:
            try:
                os.rmdir(os.path.join(folder, name))
            except OSError:
                pass
    try:
        os.rmdir(path)
    except OSError:
        pass


HELP = """claudekey %s: Claude API key for iPhone (a-Shell)

  python3 ~/Documents/claudekey.py go           do all of the setup and show the result on the website
  python3 ~/Documents/claudekey.py              set up: takes the key from the clipboard, checks it, saves it
  python3 ~/Documents/claudekey.py --type       set up by typing or pasting the key instead
  pbpaste | python3 ~/Documents/claudekey.py --stdin    set up when the clipboard cannot be read directly
  python3 ~/Documents/claudekey.py check        report on the setup; add --copy to copy it for Claude
  python3 ~/Documents/claudekey.py test         send one tiny message (costs a fraction of a cent)
  python3 ~/Documents/claudekey.py read A.png   read the text in a picture; add --chat for chat screenshots
      --latest                                  read the newest picture in the a-Shell folder
      --new                                     read every picture saved since the last --new run
      --join A.png B.png                        read several pictures as one text, overlaps written once
      --name Anna --app Hinge                   save a contact card when her number is in the picture
      --skip 2255550100                         a number to ignore (your own)
      --drafts                                  three reply drafts to pick from (nothing is sent for you)
      --page                                    show the result as a page inside a-Shell, with copy buttons
      --plus                                    also pass the chat to OCR Plus for its full report
  python3 ~/Documents/claudekey.py read letter.pdf      read a PDF the same way
  python3 ~/Documents/claudekey.py read clip.mov --chat    read a screen recording as up to 8 pictures (needs ffmpeg)
  python3 ~/Documents/claudekey.py me 2255550100        your own number, kept on this device for --drafts
  python3 ~/Documents/claudekey.py tone "short, warm"   notes the drafts follow; tone off removes them
  python3 ~/Documents/claudekey.py get-plus     download and install OCR Plus for --plus
  python3 ~/Documents/claudekey.py usage        paid requests this month
  python3 ~/Documents/claudekey.py cap 100      stop after 100 paid requests a month (cap off removes it)
  python3 ~/Documents/claudekey.py rates 1 5    your prices per million tokens, for a dollar estimate
  python3 ~/Documents/claudekey.py cap --dollars 5      stop at about $5 a month (needs rates)
  python3 ~/Documents/claudekey.py keys         saved keys; save-as NAME keeps one, use NAME switches
  python3 ~/Documents/claudekey.py selftest     practice run, no key or internet needed
  python3 ~/Documents/claudekey.py forget       remove the key from this device

Get a key: %s
The key is never shown in full and never put in a report.""" % (VERSION, KEY_PAGE)

COMMANDS = {"go": cmd_go, "setup": cmd_setup, "check": cmd_check, "doctor": cmd_check, "test": cmd_test,
            "read": cmd_read, "ocr": cmd_read, "forget": cmd_forget, "selftest": cmd_selftest,
            "usage": cmd_usage, "cap": cmd_cap, "rates": cmd_rates, "keys": cmd_keys,
            "save-as": cmd_save_as, "use": cmd_use, "finish-install": cmd_finish_install,
            "me": cmd_me, "tone": cmd_tone, "get-plus": cmd_get_plus}


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    for arg in args:
        if "sk-ant-" in arg:
            remember_secret(clean_key(arg))
            say("Do not put the key on the command line: a-Shell keeps typed commands in its history.")
            say("Copy the key, then run: python3 ~/Documents/claudekey.py")
            return 2
    if any(a in ("-h", "--help", "help") for a in args):
        say(HELP)
        return 0
    if any(a in ("-V", "--version", "version") for a in args):
        say("claudekey %s" % VERSION)
        return 0
    name = "setup"
    if args and not args[0].startswith("-"):
        name, args = args[0].lower(), args[1:]
    command = COMMANDS.get(name)
    if command is None:
        say("Unknown command: %s" % name)
        say(HELP)
        return 2
    try:
        return command(args)
    except KeyboardInterrupt:
        say("")
        say("Stopped.")
        return 130
    except BrokenPipeError:  # the output was piped into something that stopped reading
        return 1
    except OSError as error:
        say("")
        say("STOPPED: this device could not write or read a file (%s). %s" % (why(error), next_step(error)))
        return 1


if __name__ == "__main__":
    sys.exit(main())
