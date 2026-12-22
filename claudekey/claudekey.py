#!/usr/bin/env python3
"""claudekey: set up, check and use a Claude API key on iPhone (a-Shell).

One file, standard library only. Runs in a-Shell on iPhone and on any
computer with Python 3.8 or newer.

    python3 claudekey.py            take the key from the clipboard, check it, save it
    python3 claudekey.py check      report on the setup (the key is never shown)
    python3 claudekey.py test       send one tiny message to prove the key can be used
    python3 claudekey.py read X.png read the text in a screenshot (add --chat for chats)
    python3 claudekey.py usage      paid requests this month, and the monthly limit
    python3 claudekey.py selftest   practice run on this device, no key or network needed
    python3 claudekey.py forget     remove the key from this device

The key is typed or pasted on the device only. It is never printed in full,
never put in a report, and never sent anywhere except api.anthropic.com.
"""
import base64
import getpass
import json
import os
import re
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

VERSION = "1.1.0"
ENV_NAME = "ANTHROPIC_API_KEY"
API_HOST = "https://api.anthropic.com"
API_VERSION = "2026-10-21"
KEY_PAGE = "https://platform.claude.com/settings/keys"
BLOCK_START = "# >>> claudekey (managed block, edit with claudekey.py) >>>"
BLOCK_END = "# <<< claudekey <<<"
MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_JOIN_PICTURES = 8
MAX_JOIN_BYTES = 20 * 1024 * 1024
OLD_KEY_DAYS = 90
PICTURE_ENDINGS = (".png", ".jpg", ".jpeg", ".webp", ".gif")
LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")
_KEY_CHARS = re.compile(r"^[A-Za-z0-9_\-]+$")
_KEY_FINDER = re.compile(r"sk-ant-[A-Za-z0-9_\-]{20,}")
_SETS_ENV = re.compile(r"^\s*(?:export\s+%s\s*=|setenv\s+%s\s)" % (ENV_NAME, ENV_NAME))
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
    sys.stdout.write(scrub(text) + "\n")
    sys.stdout.flush()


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
    kept, inside = [], False
    for line in lines:
        bare = line.strip()
        if bare == BLOCK_START:
            inside = True
            continue
        if bare == BLOCK_END:
            inside = False
            continue
        if not inside:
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

def _run_tool(args, text=None, patience=12):
    """Run a small helper command. Returns its output, or None if it is missing,
    fails, or does not finish in time (so a stuck helper can never freeze the tool)."""
    box = []

    def work():
        try:
            done = subprocess.run(args, input=text, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  timeout=max(2, patience - 4), universal_newlines=True, check=False)
            box.append(done.stdout if done.returncode == 0 else None)
        except Exception:  # missing tool, no subprocess support, timeout
            box.append(None)

    thread = threading.Thread(target=work)
    thread.daemon = True
    thread.start()
    thread.join(patience)
    return box[0] if box else None


def clip_read():
    return _run_tool(["pbpaste"])


def clip_write(text):
    return _run_tool(["pbcopy"], text=text) is not None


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
        except (OSError, ValueError) as error:
            return {"status": 0, "data": None, "kind": "offline", "note": str(error)[:120]}
    return {"status": 0, "data": None, "kind": "tls", "note": "the secure connection could not be checked"}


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
    kind, note = "", ""
    if isinstance(data, dict) and isinstance(data.get("error"), dict):
        kind = str(data["error"].get("type") or "")
        note = str(data["error"].get("message") or "")[:200]
    if 200 <= status < 300 and not isinstance(data, dict):
        kind, note = "garbled", "the reply was not what Claude's servers send"
    if 300 <= status < 400:
        kind, note = "redirect", "the server tried to send the request elsewhere; refused"
    return {"status": status, "data": data if isinstance(data, dict) else None, "kind": kind, "note": note}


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
    "service_down": "COULD NOT CHECK: Claude's servers are busy or down. Try again shortly",
    "offline": "COULD NOT CHECK: no connection to api.anthropic.com",
    "timeout": "COULD NOT CHECK: the connection timed out",
    "tls": "COULD NOT CHECK: the secure connection failed (check the date and time on this device)",
    "unexpected": "COULD NOT CHECK: unexpected reply",
    "capped": "NOT SENT: your own monthly limit is used up",
}
KEY_IS_REAL = ("valid", "no_permission", "billing", "busy")


def verdict_of(reply):
    status, kind = reply["status"], reply["kind"]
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
    if status == 0 and kind in ("offline", "timeout", "tls", "capped"):
        return kind
    return "unexpected"


def verify_key(key, root=None):
    """Ask Claude's servers whether the key works. Listing models costs nothing."""
    reply = api_call_patiently("GET", "/v1/models?limit=100", key, root=root, timeout=30)
    verdict = verdict_of(reply)
    models = []
    if verdict == "valid":
        models = [m for m in (reply["data"].get("data") or []) if isinstance(m, dict) and m.get("id")]
    return {"verdict": verdict, "status": reply["status"], "kind": reply["kind"],
            "note": reply["note"], "models": models}


def pick_model(models, need_images=True):
    """Cheapest suitable model: the haiku line first, then sonnet, then anything."""
    forced = os.environ.get("CLAUDEKEY_MODEL", "").strip()
    if forced:
        return forced
    usable = []
    for model in models:
        if model.get("lifecycle") not in (None, "", "active"):
            continue
        caps = model.get("capabilities")
        if need_images and isinstance(caps, dict):
            if not (caps.get("image_input") or {}).get("supported", True):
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
    parts = []
    for block in (data or {}).get("content") or []:
        if isinstance(block, dict) and block.get("type") == "text":
            parts.append(str(block.get("text") or ""))
    return "".join(parts)


def usage_line(data):
    usage = (data or {}).get("usage") or {}
    return "%s tokens in, %s out" % (usage.get("input_tokens", "?"), usage.get("output_tokens", "?"))


# ---------------------------------------------------------------- usage and limit

def _whole(value):
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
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
    used = (data or {}).get("usage") or {}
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


def cap_problem():
    cap = load_cap()
    if cap and month_usage()["requests"] >= cap:
        return ("this month's limit of %d paid requests is used up. "
                "Raise it with: python3 claudekey.py cap %d" % (cap, cap * 2))
    return ""


def cap_warning():
    cap, used = load_cap(), month_usage()["requests"]
    if cap and used * 5 >= cap * 4:
        return "Heads up: %d of this month's %d paid requests are used." % (used, cap)
    return ""


def paid_call(key, body, timeout=120, root=None):
    """A request that costs money: checked against the monthly limit, then counted."""
    problem = cap_problem()
    if problem:
        return {"status": 0, "data": None, "kind": "capped", "note": problem}
    reply = api_call_patiently("POST", "/v1/messages", key, body, timeout=timeout, root=root)
    if reply["status"] == 200 and reply["data"]:
        record_usage(reply["data"])
    return reply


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


def is_heic(head):
    return head[4:8] == b"ftyp" and head[8:12] in (b"heic", b"heix", b"hevc", b"mif1", b"msf1", b"heim", b"heis")


def load_image(path):
    """Return (media_type, bytes, problem). problem is '' when the file is usable."""
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as stream:
            data = stream.read(MAX_IMAGE_BYTES + 1)
    except OSError as error:
        return "", b"", "cannot open it (%s)" % (error.strerror or "no such file")
    if size == 0:
        return "", b"", "the file is empty"
    kind = image_type(data[:16])
    if not kind:
        if is_heic(data[:16]):
            return "", b"", "it is a HEIC photo; save it as JPEG or PNG first (screenshots are already PNG)"
        return "", b"", "it is not a PNG, JPEG, GIF or WebP picture"
    if size > MAX_IMAGE_BYTES:
        return "", b"", "it is %.1f MB; the limit is 5 MB, so crop it or take a smaller screenshot" % (size / 1048576.0)
    return kind, data, ""


PLAIN_PROMPT = ("Transcribe all the text in this image exactly as written, top to bottom. "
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


def newest_picture():
    best, when = "", -1.0
    try:
        names = os.listdir(docs_dir())
    except OSError:
        return ""
    for name in names:
        full = os.path.join(docs_dir(), name)
        if name.startswith(".") or not name.lower().endswith(PICTURE_ENDINGS) or not os.path.isfile(full):
            continue
        try:
            changed = os.path.getmtime(full)
        except OSError:
            continue
        if changed > when:
            best, when = full, changed
    return best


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
        blocks.append({"type": "image", "source": {"type": "base64", "media_type": kind,
                                                   "data": base64.b64encode(data).decode("ascii")}})
    if total > MAX_JOIN_BYTES:
        return "", "", "together they are %.0f MB; the limit is 20 MB, so join fewer at a time" % (total / 1048576.0)
    prompt = (CHAT_PROMPT if chat else PLAIN_PROMPT) + (JOIN_NOTE if len(paths) > 1 else "")
    body = {"model": model, "max_tokens": 2000 if len(paths) == 1 else 4000,
            "messages": [{"role": "user", "content": blocks + [{"type": "text", "text": prompt}]}]}
    reply = paid_call(key, body, timeout=120 if len(paths) == 1 else 240, root=root)
    if reply["status"] != 200 or not reply["data"]:
        verdict = verdict_of(reply)
        detail = VERDICTS.get(verdict, verdict)
        if verdict in ("unexpected", "rejected", "capped") and reply["note"]:
            detail = "%s (%s)" % (detail, reply["note"])
        return "", "", detail
    text = reply_text(reply["data"]).strip()
    note = usage_line(reply["data"])
    if reply["data"].get("stop_reason") == "max_tokens":
        note += "; CUT OFF: the picture has more text than one reply holds, so crop it in two"
    if not text:
        return "", note, "Claude found no text in it"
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


def run_cleaner(text_path):
    """Pass a saved transcript through ocr_plus.py when that tool is in the a-Shell folder."""
    script = os.path.join(docs_dir(), "ocr_plus.py")
    if not os.path.isfile(script):
        return "", "ocr_plus.py is not in the a-Shell folder, so the text was left as read"
    cleaned = _run_tool(["python3", script, "chat", text_path], patience=60)
    if cleaned is None or not cleaned.strip():
        return "", "ocr_plus.py did not return cleaned text, so the text was left as read"
    return cleaned.strip(), ""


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
    force = "--save-anyway" in args
    ask = "--type" in args or "--stdin" in args
    say("claudekey %s" % VERSION)
    key, source, pasted = "", "", ""
    if not ask:
        pasted = clip_read()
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
                say("Copy the key, then run:  pbpaste | python3 claudekey.py --stdin")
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
        return 1
    say("1. Key found (%s): %s, %d characters." % (source, redact(key), len(key)))
    result = verify_key(key)
    verdict = result["verdict"]
    say("2. Check with Claude's servers: %s" % VERDICTS[verdict])
    if verdict in ("unexpected", "rejected"):
        say("   (HTTP %s %s %s)" % (result["status"], result["kind"], result["note"]))
    if verdict == "bad_key":
        say("Nothing was saved. Copy the whole key again from %s" % KEY_PAGE)
        return 1
    if verdict not in KEY_IS_REAL and not force:
        say("Nothing was saved, because the key could not be checked.")
        say("Run this again when you are online, or add --save-anyway to save it unchecked.")
        return 1
    save_key(key)
    profile_set(key)
    say("3. Saved on this device. Every new a-Shell window will have %s set." % ENV_NAME)
    _, others = profile_status(key)
    if others:
        say("Note: %d older line(s) in .profile also set %s. This one runs last, so it wins." % (others, ENV_NAME))
    say("")
    say("Next: open a NEW a-Shell window, then run")
    say("  python3 claudekey.py test")
    if source == "typed":
        say("")
        say("If the key is visible above, type: clear")
    if source in ("clipboard", "typed"):
        say("")
        if clip_write(""):
            say("Clipboard cleared, so the key is not left there.")
        else:
            say("The key may still be on the clipboard. Copy something else over it.")
    return 0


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
        lines.append("key: NONE on this device. Run: python3 claudekey.py")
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
            {"ok": "ok", "missing": "MISSING, run: python3 claudekey.py",
             "different": "HOLDS A DIFFERENT KEY, run: python3 claudekey.py"}[state],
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
    lines.append("clipboard tools: %s" % ("ok" if clip_read() is not None else "not available here"))
    if key and "--offline" not in args:
        result = verify_key(key)
        lines.append("live check: %s" % VERDICTS[result["verdict"]])
        if result["verdict"] in ("unexpected", "rejected"):
            lines.append("  HTTP %s %s %s" % (result["status"], result["kind"], result["note"]))
        if result["verdict"] == "valid":
            lines.append("models this key can use: %d; for screenshots: %s" % (
                len(result["models"]), pick_model(result["models"]) or "none"))
        else:
            problems += 1
    lines.append("RESULT: %s" % ("ALL GOOD" if problems == 0 else "%d PROBLEM(S)" % problems))
    text = scrub("\n".join(lines))
    say(text)
    try:
        write_private(report_path(), text + "\n")
        say("")
        say("Saved as claudekey_report.txt (the key is not in it).")
    except OSError:
        pass
    if "--copy" in args and clip_write(text):
        say("Copied. Paste it to Claude.")
    return 0 if problems == 0 else 1


def _key_or_complain():
    key, _ = find_key()
    remember_secret(key)
    if not key:
        say("No key on this device yet. Run: python3 claudekey.py")
        return ""
    ok, reason = check_shape(key)
    if not ok:
        say("The saved key has a problem: %s. Run: python3 claudekey.py" % reason)
        return ""
    return key


def _model_or_complain(key, need_images):
    result = verify_key(key)
    if result["verdict"] != "valid":
        say("Key check: %s" % VERDICTS[result["verdict"]])
        return ""
    model = pick_model(result["models"], need_images)
    if not model:
        say("This key cannot use any model that fits. Check the workspace in the Claude Console.")
    return model


def cmd_test(args):
    key = _key_or_complain()
    if not key:
        return 1
    model = _model_or_complain(key, need_images=False)
    if not model:
        return 1
    say("Sending one tiny message to %s ..." % model)
    body = {"model": model, "max_tokens": 16,
            "messages": [{"role": "user", "content": "Reply with the single word OK."}]}
    reply = paid_call(key, body, timeout=60)
    if reply["status"] == 200 and reply["data"]:
        say("Claude answered: %s" % (reply_text(reply["data"]).strip()[:60] or "(empty)"))
        say("Used %s. The key works for real requests." % usage_line(reply["data"]))
        if cap_warning():
            say(cap_warning())
        return 0
    verdict = verdict_of(reply)
    say("It did not go through: %s" % VERDICTS.get(verdict, verdict))
    if verdict == "capped":
        say("Reason: %s" % reply["note"])
    elif reply["note"]:
        say("Claude's servers said: %s" % reply["note"])
    if verdict in ("billing", "rejected"):
        say("API use is paid separately from a Claude app plan. Add credit under Billing in the Claude Console.")
    return 1


READ_FLAGS = ("--chat", "--no-save", "--join", "--latest", "--clean")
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


def _show_reading(text, note, out_path, options, values):
    """Print one transcript, then its numbers, contact card and saved copies."""
    say(text)
    theirs, yours = numbers_by_side(text, skip=values.get("--skip", []))
    if theirs:
        say("")
        say("PHONE NUMBER(S) IN THIS PICTURE: %s" % ", ".join(theirs))
    if yours:
        say("(your own side also shows %s; left out of any contact card)" % ", ".join(yours))
    person = contact_name((values.get("--name") or [""])[-1], (values.get("--app") or [""])[-1])
    if theirs and values.get("--name"):
        card = save_contact(person, theirs)
        if card:
            say("CONTACT CARD saved: %s (in Files, open the a-Shell folder and tap it to add the contact)" % card)
        else:
            say("Could not save a contact card.")
    elif theirs:
        say("To make a contact card, add: --name Her-name --app App-name")
    if "--no-save" in options and "--clean" not in options:
        say("(%s)" % note)
        return
    try:
        with open(out_path, "w", encoding="utf-8") as stream:
            stream.write(text + "\n")
        say("(saved as %s; %s)" % (os.path.basename(out_path), note))
    except OSError:
        say("(could not save a text copy; %s)" % note)
        return
    if "--clean" in options:
        cleaned, problem = run_cleaner(out_path)
        say("")
        if problem:
            say("Not cleaned: %s." % problem)
        else:
            say("== cleaned by ocr_plus.py")
            say(cleaned)


def cmd_read(args):
    options, values, paths, problem = split_args(args, READ_FLAGS, READ_VALUES)
    if problem:
        say("%s. See: python3 claudekey.py --help" % problem)
        return 2
    if "--latest" in options:
        newest = newest_picture()
        if not newest:
            say("There is no picture in the a-Shell folder yet. In Photos, tap Share, Save to Files, a-Shell.")
            return 1
        paths = [newest]
    paths = [find_picture(path) for path in paths]
    if not paths:
        say("Name a picture: python3 claudekey.py read screenshot.png --chat")
        return 2
    if "--join" in options and len(paths) < 2:
        say("--join needs two or more pictures, in order.")
        return 2
    key = _key_or_complain()
    if not key:
        return 1
    model = _model_or_complain(key, need_images=True)
    if not model:
        return 1
    chat = "--chat" in options
    failures = 0
    if "--join" in options:
        say("== %d pictures as one text" % len(paths))
        text, note, problem = read_pictures(key, model, paths, chat=chat)
        if problem:
            say("Could not read them: %s" % problem)
            failures += 1
        else:
            _show_reading(text, note, paths[0] + ".joined.txt", options, values)
    else:
        for path in paths:
            say("== %s" % os.path.basename(path))
            text, note, problem = read_image(key, model, path, chat=chat)
            if problem:
                say("Could not read it: %s" % problem)
                failures += 1
                continue
            _show_reading(text, note, path + ".txt", options, values)
    if cap_warning():
        say("")
        say(cap_warning())
    return 1 if failures else 0


def cmd_usage(args):
    used, cap = month_usage(), load_cap()
    say("This month (%s): %d paid requests, %d tokens in, %d out." % (month_now(), used["requests"], used["in"], used["out"]))
    if cap:
        say("Your limit: %d paid requests a month. Change it with: python3 claudekey.py cap NUMBER" % cap)
    else:
        say("No monthly limit set. Set one with: python3 claudekey.py cap 100")
    say("This counts only requests made with this tool. The bill itself is in the Claude Console.")
    return 0


def cmd_cap(args):
    if not args:
        return cmd_usage(args)
    word = args[0].lower()
    if word in ("off", "none", "0"):
        try:
            os.remove(cap_path())
        except OSError:
            pass
        say("Monthly limit removed.")
        return 0
    if not word.isdigit() or len(args) != 1:
        say("Give a number of paid requests a month, or off. Example: python3 claudekey.py cap 100")
        return 2
    write_private(cap_path(), "%d\n" % int(word))
    say("Monthly limit set: %d paid requests. This tool stops sending when it is reached." % int(word))
    return 0


def forget_everything():
    removed = []
    key = load_saved_key()
    remember_secret(key)
    try:
        os.remove(key_path())
        removed.append("saved key file")
    except OSError:
        pass
    for extra in (usage_path(), cap_path()):
        try:
            os.remove(extra)
        except OSError:
            pass
    try:
        os.rmdir(key_dir())
    except OSError:
        pass
    if profile_remove():
        removed.append("line in .profile")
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
    say("To switch the key off everywhere, also delete it at %s" % KEY_PAGE)
    return 0


# ---------------------------------------------------------------- practice server

PRACTICE_MODELS = [
    {"id": "claude-opus-practice", "line": "opus", "lifecycle": "active", "type": "model",
     "capabilities": {"image_input": {"supported": True}}},
    {"id": "claude-haiku-retired", "line": "haiku", "lifecycle": "retired", "type": "model",
     "capabilities": {"image_input": {"supported": True}}},
    {"id": "claude-haiku-practice", "line": "haiku", "lifecycle": "active", "type": "model",
     "capabilities": {"image_input": {"supported": True}}},
]
PRACTICE_CHAT = "[Today 9:41 AM]\nME: Hey there\nTHEM: Call me at (225) 555-0142"
PRACTICE_JOINED = "[Today 9:41 AM]\nME: Hey there, text me at 225-555-0199\nTHEM: Mine is (225) 555-0142\nTHEM: See you at 8"
_PRACTICE_FAILS = {"BADKEY": (401, "authentication_error"), "NOPERM": (403, "permission_error"),
                   "BILLING": (402, "billing_error"), "RATELIM": (429, "rate_limit_error"),
                   "DOWNNOW": (529, "overloaded_error"), "SPENT": (400, "invalid_request_error")}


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
                self._send(status, {"type": "error", "error": {"type": kind, "message": "practice " + kind}})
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
        text, stop = "OK", "end_turn"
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
            if len(image) > 1:
                joined = "single text" in words
                text = (PRACTICE_JOINED if "THEM:" in words else "Hey there\nSee you at 8") if joined else "NOT ASKED TO JOIN"
            elif image:
                text = PRACTICE_CHAT if "THEM:" in words else "Hey there\nCall me at (225) 555-0142"
        self._send(200, {"type": "message", "role": "assistant", "model": body["model"],
                         "content": [{"type": "text", "text": text}], "stop_reason": stop,
                         "usage": {"input_tokens": 12, "output_tokens": 3}})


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
        check("busy servers are named", api_call("GET", "/v1/models", good + "DOWNNOW")["status"] == 529)
        check("picks the cheapest live model", pick_model(verify_key(good)["models"]) == "claude-haiku-practice")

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
        write_private(cap_path(), "2\n")
        check("monthly limit stops paid requests", "limit" in read_image(good, "m", picture)[2] and month_usage()["requests"] == 2)
        os.remove(cap_path())
        with open(picture, "wb") as stream:
            stream.write(b"\x00\x00\x00\x18ftypheic" + b"\x00" * 32)
        check("explains a HEIC photo", "HEIC" in read_image(good, "m", picture)[2])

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
    say("")
    say("PRACTICE RUN: %d of %d passed%s" % (passed, len(results), "" if passed == len(results) else "  <-- send this to Claude"))
    say("clipboard tools on this device: %s" % ("found" if clip_read() is not None else "not found (you will type the key instead)"))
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

  python3 claudekey.py              set up: takes the key from the clipboard, checks it, saves it
  python3 claudekey.py --type       set up by typing or pasting the key instead
  pbpaste | python3 claudekey.py --stdin    set up when the clipboard cannot be read directly
  python3 claudekey.py check        report on the setup; add --copy to copy it for Claude
  python3 claudekey.py test         send one tiny message (costs a fraction of a cent)
  python3 claudekey.py read A.png   read the text in a picture; add --chat for chat screenshots
      --latest                      read the newest picture in the a-Shell folder
      --join A.png B.png            read several pictures as one text, overlaps written once
      --name Anna --app Hinge       save a contact card when her number is in the picture
      --skip 2255550100             a number to ignore (your own)
      --clean                       also run the text through ocr_plus.py if it is in the folder
  python3 claudekey.py usage        paid requests this month
  python3 claudekey.py cap 100      stop after 100 paid requests a month (cap off removes it)
  python3 claudekey.py selftest     practice run, no key or internet needed
  python3 claudekey.py forget       remove the key from this device

Get a key: %s
The key is never shown in full and never put in a report.""" % (VERSION, KEY_PAGE)

COMMANDS = {"setup": cmd_setup, "check": cmd_check, "doctor": cmd_check, "test": cmd_test,
            "read": cmd_read, "ocr": cmd_read, "forget": cmd_forget, "selftest": cmd_selftest,
            "usage": cmd_usage, "cap": cmd_cap}


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    for arg in args:
        if "sk-ant-" in arg:
            remember_secret(clean_key(arg))
            say("Do not put the key on the command line: a-Shell keeps typed commands in its history.")
            say("Copy the key, then run: python3 claudekey.py")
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


if __name__ == "__main__":
    sys.exit(main())
