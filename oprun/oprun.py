#!/usr/bin/env python3
"""oprun 3.1: lend a key from 1Password to one Python script, for one run. For a-Shell on iPhone.

    python3 oprun.py ANTHROPIC_API_KEY myscript.py   run myscript.py with the copied key
    python3 oprun.py --test                          is the copied key accepted by its company?
    python3 oprun.py --check ANTHROPIC_API_KEY       does it look like a key? (no internet)
    python3 oprun.py --ask "Why is the sky blue?"    ask Claude, then keep talking
    python3 oprun.py --file notes.txt "Sum this up"  ask Claude about a text, PDF or picture
    python3 oprun.py --models                        the Claude models your key can use
    python3 oprun.py --find                          your scripts here, and the key each one wants
    python3 oprun.py --save myscript.py              save copied code as a script
    python3 oprun.py --selftest                      check that oprun works on this phone
    python3 oprun.py --tools                         which of your iPhone tools are here

Copy the key in 1Password, then start oprun: it takes the copied key right away and
puts harmless text on the clipboard in its place. If you had to copy the command,
start it first and copy the key when it asks.

Add right after oprun.py:  --paste  to paste the key by hand,  --model NAME  to pick
the Claude model for --ask and --file.

The key stays in memory for that one run. oprun does not print it or write it to a file.
The script you run can still do either. --test sends the key to the company it belongs to
and nowhere else, and asks for a list or your account name, never for paid work. --ask and
--file send your words and the file to Claude, which uses your credit. A key typed or
pasted by hand is different: a-Shell saves what is on its screen when you leave it, so
oprun clears the screen as soon as it has read the key.
"""
import os  # os and sys are already loaded when any script starts
import sys

if __name__ == "__main__" and sys.path and \
        os.path.realpath(sys.path[0] or ".") == os.path.dirname(os.path.realpath(__file__)):
    del sys.path[0]  # or a script of yours called json.py would be loaded in place of Python's own

import atexit
import base64
import importlib.util
import json
import re
import runpy
import ssl
import subprocess
import time
import types
import urllib.error
import urllib.parse
import urllib.request

VERSION = "3.1"
SITE = "https://ryanhebert0511.github.io/h/oprun/"
DESK = "https://ryanhebert0511.github.io/h/keydesk/"  # the page with every command of all seven tools
TRIES = 5
CLEARED = "(key cleared by oprun)"
CLAUDE = "ANTHROPIC_API_KEY"
CLAUDE_AT = "https://api.anthropic.com"
DATED = "2026-10-21"  # the API version Claude's own library sends
OLDER = "2023-06-01"  # still takes temperature, top_p and top_k, which many scripts set


class Service:
    """One company whose keys oprun knows."""

    def __init__(self, company, starts, shortest, sure, address, sends, page, extra=None):
        self.company = company    # as people say it
        self.starts = starts      # every key starts with one of these; () when there is no rule
        self.shortest = shortest  # the shortest believable length
        self.sure = sure          # a pattern only this company uses, or "" when others share it
        self.address = address    # answers whether a key is good, for free
        self.sends = sends        # the header the key goes in
        self.page = page          # where a new key is made
        self.extra = extra or {}

    def headers(self, value):
        lead = {"bearer": "Bearer ", "token": "Token "}.get(self.sends)
        sent = {"authorization": lead + value} if lead else {self.sends: value}
        sent.update(self.extra)
        return sent


SERVICES = {
    CLAUDE: Service("Claude", ("sk-ant-",), 40, r"sk-ant-", "https://api.anthropic.com/v1/models?limit=1",
                    "x-api-key", "https://platform.claude.com/settings/keys", {"anthropic-version": DATED}),
    "OPENAI_API_KEY": Service("OpenAI", ("sk-",), 40, r"sk-(proj|svcacct|admin)-", "https://api.openai.com/v1/models",
                              "bearer", "https://platform.openai.com/api-keys"),
    "GEMINI_API_KEY": Service("Google Gemini", ("AIza", "AQ."), 30, r"AIza|AQ\.",
                              "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1",
                              "x-goog-api-key", "https://aistudio.google.com/apikey"),
    "GITHUB_TOKEN": Service("GitHub", ("ghp_", "github_pat_", "gho_", "ghu_", "ghs_", "ghr_"), 36,
                            r"gh[pousr]_|github_pat_", "https://api.github.com/user", "bearer",
                            "https://github.com/settings/tokens"),
    "HF_TOKEN": Service("Hugging Face", ("hf_",), 20, r"hf_", "https://huggingface.co/api/whoami-v2", "bearer",
                        "https://huggingface.co/settings/tokens"),
    "RESEND_API_KEY": Service("Resend", ("re_",), 10, r"re_(?=.*\d)[A-Za-z0-9_]{12,}$",
                              "https://api.resend.com/domains", "bearer", "https://resend.com/api-keys"),
    "NOTION_TOKEN": Service("Notion", ("ntn_", "secret_"), 40, r"ntn_", "https://api.notion.com/v1/users/me", "bearer",
                            "https://www.notion.so/profile/integrations", {"notion-version": "2022-06-28"}),
    "FIRECRAWL_API_KEY": Service("Firecrawl", ("fc-",), 20, r"fc-[0-9a-f]{20,}$", "https://api.firecrawl.dev/v1/team/credit-usage",
                                 "bearer", "https://www.firecrawl.dev/app/api-keys"),
    "ELEVENLABS_API_KEY": Service("ElevenLabs", ("sk_",), 32, r"sk_[0-9a-f]{40,}$", "https://api.elevenlabs.io/v1/user",
                                  "xi-api-key", "https://elevenlabs.io/app/developers/api-keys"),
    "GROQ_API_KEY": Service("Groq", ("gsk_",), 40, r"gsk_", "https://api.groq.com/openai/v1/models", "bearer",
                            "https://console.groq.com/keys"),
    "OPENROUTER_API_KEY": Service("OpenRouter", ("sk-or-",), 40, r"sk-or-", "https://openrouter.ai/api/v1/key",
                                  "bearer", "https://openrouter.ai/settings/keys"),
    "MISTRAL_API_KEY": Service("Mistral", (), 20, "", "https://api.mistral.ai/v1/models", "bearer",
                               "https://console.mistral.ai/api-keys"),
    "DEEPGRAM_API_KEY": Service("Deepgram", (), 30, "", "https://api.deepgram.com/v1/projects", "token",
                                "https://console.deepgram.com"),
    "CLOUDFLARE_API_TOKEN": Service("Cloudflare", (), 35, r"cf[ua]t_",
                                    "https://api.cloudflare.com/client/v4/user/tokens/verify", "bearer",
                                    "https://dash.cloudflare.com/profile/api-tokens"),
    "REPLICATE_API_TOKEN": Service("Replicate", ("r8_",), 30, r"r8_", "https://api.replicate.com/v1/account", "bearer",
                                   "https://replicate.com/account/api-tokens"),
    "XAI_API_KEY": Service("xAI", ("xai-",), 40, r"xai-", "https://api.x.ai/v1/api-key", "bearer",
                           "https://console.x.ai"),
}
# Other names that scripts use for the same keys.
SAME = {"CLAUDE_API_KEY": CLAUDE, "GOOGLE_API_KEY": "GEMINI_API_KEY", "GH_TOKEN": "GITHUB_TOKEN",
        "HUGGINGFACEHUB_API_TOKEN": "HF_TOKEN", "HUGGING_FACE_HUB_TOKEN": "HF_TOKEN",
        "NOTION_API_KEY": "NOTION_TOKEN", "ELEVEN_API_KEY": "ELEVENLABS_API_KEY", "CF_API_TOKEN": "CLOUDFLARE_API_TOKEN"}
# Text that is almost certainly somebody's key, for spotting one where it should not be.
KEYISH = re.compile(
    r"(?<![\w-])(?:sk-ant-[\w-]{20,}|sk-(?:proj|svcacct|admin)-[\w-]{20,}|sk-or-[\w-]{20,}|sk-[A-Za-z0-9]{32,}"
    r"|sk_[0-9a-f]{40,}|[sr]k_(?:live|test)_\w{16,}|hf_[A-Za-z0-9]{20,}|gsk_[A-Za-z0-9]{20,}|r8_[A-Za-z0-9]{20,}"
    r"|xai-[A-Za-z0-9]{20,}|ntn_[A-Za-z0-9]{20,}|secret_[A-Za-z0-9]{30,}|fc-[0-9a-f]{20,}|AIza[\w-]{30,}"
    r"|AQ\.[\w-]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|cf(?:ut|at|k)_[A-Za-z0-9]{20,}"
    r"|re_[A-Za-z0-9]{6,}_[A-Za-z0-9]{16,}|AKIA[0-9A-Z]{16}|xox[abeprs]-[\w-]{10,})")


def about(name):
    """What oprun knows about the key with this name, or None."""
    return SERVICES.get(SAME.get(name, name))


def whose(value):
    """The name of the only key this can be, or None. Never a guess: a key that several
    companies' keys look like could otherwise be sent to the wrong one."""
    for name, service in SERVICES.items():
        if service.sure and re.match(service.sure, value) and len(value) >= service.shortest:
            return name
    return None


# ---- the clipboard, the screen and the way back to the website ----

def run_tool(*command):
    """What a command such as pbpaste printed, or None if it could not be run.

    It gets no time limit, on purpose. pbpaste waits for as long as iOS shows its Allow Paste
    question, and Python ends a helper that is too slow with a kill signal. In a-Shell every
    command is a thread of the app itself, so that signal would close a-Shell."""
    try:
        helper = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return helper.communicate()[0].decode("utf-8", "replace").strip()
    except Exception:  # missing, or not supported here: both mean "not on this device"
        return None


def set_clipboard(text):
    """Overwrite the clipboard. True only if the new text is really there afterwards. It goes
    to pbcopy as a word behind the command: as input it would need a pipe, and a-Shell's
    pbcopy never ends if reading that pipe fails."""
    run_tool("pbcopy", text)
    return run_tool("pbpaste") == text


def wipe_screen():
    """Take a typed key off the screen. a-Shell saves the screen's text when you leave it."""
    run_tool("clear")
    time.sleep(0.4)  # a-Shell clears a moment later, and would take the next lines with it
    print("The screen was cleared so that no typed key is saved with it.")
    print("If you can still see a key, type  clear  before you leave a-Shell.")


def coded(text):
    """Safe in a web address and in a-Shell's command line. A dash separates the parts of
    a result, so a dash inside one is coded too."""
    return re.sub(r"[-.~]", lambda hit: "%%%02X" % ord(hit.group()), urllib.parse.quote(text, safe=""))


def marked(parts):
    return "-".join(["r", coded(VERSION)] + [":".join(coded(x) for x in (p if isinstance(p, tuple) else (p,))) for p in parts])


class Result:
    """What the website is told afterwards. It holds names and one word, never a key.
    The Key Desk page (desk) also gets its own code back and the versions of the other tools.
    With clip the result waits on the clipboard, for a page that was added to the Home Screen:
    a-Shell can only open the one in the browser."""

    def __init__(self, back, clip, desk=""):
        self.back, self.clip, self.desk = back, clip, desk

    def tell(self, *parts):
        if self.desk:
            parts += (("at", self.desk), ("have",) + tuple(state for _, state in other_tools()))
        mark = marked(parts)
        if self.clip:
            if set_clipboard(CLEARED + " " + mark):
                print("The result is on the clipboard. Go back to the app and tap  Bring in the result.")
        # A % code in the address, as in 3%2E1, stops a-Shell coding the # as well.
        if self.desk and not self.clip:
            self.open(DESK, mark)
        elif self.back:
            self.open(SITE, mark)

    @staticmethod
    def open(page, mark):
        sys.stdout.flush()
        if run_tool("openurl", page + "#" + mark) is None:
            print("Go back to %s" % page)


# ---- the other six tools ----

# name: (where it is below Documents, where its installer keeps its last result)
BY_MYTOOLS, BY_ALL = ("mytools", "last-result.txt"), ("replydesk", "out", "all-install.txt")
OTHER_TOOLS = {"claudekey": (("claudekey.py",), BY_MYTOOLS), "ictrl-ocr": (("bin", "ictrl-ocr"), BY_MYTOOLS),
               "OCR Plus": (("ocrplus", "ocr_plus.py"), BY_MYTOOLS), "Reply Desk": (("replydesk", "desk.py"), BY_ALL),
               "siri_find": (("siri_find.py",), BY_ALL), "Deal Desk": (("dealdesk.py",), BY_ALL)}


def tool_state(name):
    """The tool's version, "none" if it is not on this phone, or the version and "-problem" if
    its installer noted a problem and the tool has not been replaced since."""
    tool, result = (os.path.join(documents(), *parts) for parts in OTHER_TOOLS[name])
    try:
        with open(tool, "rb") as stream:
            found = re.search(rb'^VERSION = "([0-9.]{1,12})"', stream.read(), re.M)
    except OSError:
        return "none"
    version = found.group(1).decode("ascii") if found else "0"
    try:
        with open(result, encoding="utf-8", errors="replace") as stream:
            noted = re.search(r"^PROBLEM +%s( |$)" % re.escape(name), stream.read(), re.M)
        if noted and os.path.getmtime(result) >= os.path.getmtime(tool):
            return version + "-problem"
    except OSError:
        pass  # no notes, so nothing is known to be wrong
    return version


def other_tools():
    return [(name, tool_state(name)) for name in OTHER_TOOLS]


def list_tools(result):
    """Say which of the seven tools are here. The Key Desk page asks this right after an install."""
    for name, state in [("oprun", VERSION)] + other_tools():
        version, _, problem = state.partition("-")
        print("  %-10s %s" % (name, "not here" if state == "none" else version + (
            "   its installer noted a problem" if problem else "")))
    result.tell("tools")
    return 0


# ---- reading a key ----

def problem_with(name, value):
    """Why this cannot be the key, or None if it can. Never repeats the value.
    With no name, the key has to be one that oprun can recognize."""
    if value is None:
        return "the clipboard could not be read"
    if not value:
        return "there is no text to use"
    if value == "(null)":
        return "iOS did not allow the paste (tap Allow Paste when it asks)"
    if value.startswith(CLEARED):
        return "the key was used and cleared, so copy it again"
    if re.search(r"\s", value):
        return "that text has spaces or more than one line, so it is not a key"
    if not re.fullmatch(r"[!-~]+", value):
        return "that text has a character no key contains, so copy the key again"
    if re.match(r"[a-z]+://", value, re.I):
        return "that is a link, not a key"
    if value.startswith("sk-ant-admin"):
        return "that is a Claude Admin key, and scripts need a normal API key"
    service, owner = about(name), whose(value)
    if service and owner and about(owner) is not service:
        return "that is a key for %s, not for %s" % (about(owner).company, service.company)
    if service and service.starts and not value.startswith(service.starts):
        return "%s should start with %s" % (name, " or ".join(service.starts))
    if len(value) < (service.shortest if service else 8):
        return "it is only %d characters, so part of it is missing" % len(value)
    if not name and not owner:
        return "oprun can't tell which company that is for, so add its name, such as  --test OPENAI_API_KEY"
    return None


def ask(prompt):
    """One typed line, or None if nobody can answer."""
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt, OSError, RuntimeError, ValueError):
        print()
        return None


def from_typing(name):
    typed = ask("Paste %s here, then press return: " % (name or "the key"))
    if typed:
        wipe_screen()
    problem = problem_with(name, typed or "")
    if problem:
        print("Not used: %s." % problem)
        return None
    return typed


def from_clipboard(name):
    for left in range(TRIES, -1, -1):
        value = run_tool("pbpaste")
        problem = problem_with(name, value)
        if problem is None:
            return value
        print("No key yet: %s." % problem)
        if value is None:
            print("To paste it by hand, run this again with --paste right after oprun.py.")
            return None
        if not left:
            return None
        if left == TRIES:
            print("If a-Shell restarts while you are away, just start oprun again.")
        typed = ask("Copy %s in 1Password, come back, press return (q to stop): " % (name or "the key"))
        if typed is None or typed.lower() in ("q", "quit", "exit"):
            return None
        if len(typed) >= 8:  # long enough to be a key, whole or in part
            wipe_screen()
        if typed and (about(name) or whose(typed)) and problem_with(name, typed) is None:
            return typed
        if typed:
            print("Leave that line empty: copy the key, then press return.")
    return None


def get_key(name, by_hand):
    """(the key's name, the key), with the clipboard already cleared, or (name, None)."""
    try:
        value = from_typing(name) if by_hand else from_clipboard(name)
    except KeyboardInterrupt:  # Ctrl-C while iOS asks about the paste
        value = None
        print()
    if value is None:
        print("Stopped: no key, so nothing was run.")
        return name, None
    if not set_clipboard(CLEARED):
        print("The clipboard could not be cleared. Copy any other text to replace the key.")
    name = name or whose(value)
    print("%s looks right: %d characters." % (name, len(value)))
    return name, value


# ---- asking a company whether it accepts a key ----

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):  # following one would pass the key on
        return None


def web_openers():
    """One opener that trusts the phone's own certificate list, then one that uses certifi's."""
    stores = [None]
    try:
        import certifi
        stores.append(certifi.where())
    except Exception:  # not installed: the phone's own list has to do
        pass
    for store in stores:
        secure = urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=store))
        yield urllib.request.build_opener(NoRedirect, secure)


def web_open(request, timeout):
    """The open reply. Raises what urllib raises; tries the second certificate list if the first fails."""
    last = None
    for opener in web_openers():
        try:
            return opener.open(request, timeout=timeout)
        except urllib.error.HTTPError:
            raise
        except urllib.error.URLError as error:
            if not isinstance(error.reason, ssl.SSLError):
                raise
            last = error
    raise last


def fetch(service, value):
    """(status code or None, the reply as data or None) for one free question with this key."""
    sent = dict(service.headers(value), accept="application/json")
    sent["user-agent"] = "oprun/" + VERSION
    request = urllib.request.Request(service.address, headers=sent)
    try:
        try:
            with web_open(request, 30) as reply:
                status, raw = reply.status, reply.read(2000000)
        except urllib.error.HTTPError as error:
            status, raw = error.code, error.read(200000)
    except Exception:  # offline, too slow or garbled; never shown, in case it holds the key
        return None, None
    try:
        return status, json.loads(raw.decode("utf-8"))
    except ValueError:
        return status, None


def judge(status, body):
    """One word for what the company said: works, limited, blocked, refused, billing, busy or unsure."""
    text = json.dumps(body).lower() if body is not None else ""

    def says(*words):
        return any(word in text for word in words)

    if status == 200:
        if not isinstance(body, dict):  # a hotel's sign-in page also answers 200
            return "unsure"
        state = body.get("result")
        off = isinstance(state, dict) and state.get("status") in ("disabled", "expired")
        if off or any(body.get(flag) is True for flag in ("api_key_blocked", "api_key_disabled", "team_blocked")):
            return "blocked"
        return "refused" if body.get("success") is False else "works"
    if status == 402 or says("credit balance"):
        return "billing"
    if status == 429:
        return "busy"
    if says("restricted_api_key", "missing_permissions", "insufficient permissions", "missing scopes"):
        return "limited"
    if status == 403:
        return "limited" if says("permission", "scope") else "unsure"
    if status == 401 or status == 400 and says("api key", "api_key", "request headers", "authorization header"):
        return "refused"
    return "unsure"


def test_key(name, value, result):
    """Say whether the key's company accepts it. Returns the exit code."""
    service = about(name)
    if service is None:
        print("oprun can't test %s: it does not know that key's company. Its shape looks fine." % name)
        result.tell("test", name, "unknown")
        return 1
    if value.startswith("cfat_"):
        print("Not tested: that is a Cloudflare account token, and testing one needs your account's number too.")
        result.tell("test", name, "unsure")
        return 1
    print("Asking %s ..." % service.company)
    sys.stdout.flush()
    status, body = fetch(service, value)
    word = "offline" if status is None else judge(status, body)
    told = {
        "works": "The key works: %s accepted it." % service.company,
        "limited": "The key is real: %s knows it, but limits what it may do." % service.company,
        "blocked": "The key is real, but it is switched off or out of date at %s." % service.company,
        "refused": "The key does not work: %s refused it." % service.company,
        "billing": "%s reports a billing problem on that account." % service.company,
        "busy": "Not tested: %s says there were too many requests. Wait a minute, then try again." % service.company,
        "offline": "Not tested: no usable answer. Check the internet connection, then try again.",
        "unsure": "Not tested: %s gave an answer oprun can't read (code %s). Try again in a few minutes."
                  % (service.company, status),
    }
    print(told[word])
    if word == "works":
        print("This does not check how much credit the account has.")
    if word in ("refused", "blocked"):
        print("Copy the whole key again, or make a new one at %s" % service.page)
    result.tell("test", name, word)
    return 0 if word in ("works", "limited") else 1


# ---- a small stand-in for Claude's Python library ----
# The real one needs compiled parts (jiter and pydantic) that have no iPhone version. This covers
# what most scripts use: messages, streaming, token counts and the list of models. It is only used
# by scripts that oprun runs, and only when the real library is not there.

MISSING = ("oprun's stand-in for the anthropic library does not have %s. It covers messages.create, "
           "messages.stream, messages.count_tokens, models.list and models.retrieve.")


class NotGiven:
    def __bool__(self):
        return False

    def __repr__(self):
        return "NOT_GIVEN"


NOT_GIVEN = NotGiven()


class AnthropicError(Exception):
    pass


class APIError(AnthropicError):
    def __init__(self, message, request=None, body=None):
        super().__init__(message)
        self.message, self.request, self.body = message, request, body


class APIConnectionError(APIError):
    def __init__(self, message="Connection error.", request=None):
        super().__init__(message, request)


class APITimeoutError(APIConnectionError):
    def __init__(self, message="Request timed out.", request=None):
        super().__init__(message, request)


class APIStatusError(APIError):
    def __init__(self, message, response=None, body=None):
        super().__init__(message, None, body)
        inner = body.get("error") if isinstance(body, dict) else None
        inner = inner if isinstance(inner, dict) else {}
        self.response, self.status_code = response, getattr(response, "status_code", None)
        self.request_id = response.headers.get("request-id") if response else None
        self.type, self.api_message = inner.get("type"), inner.get("message")


class InternalServerError(APIStatusError):
    pass


# The library's own names for each refusal.
BY_CODE = {code: type(name, (InternalServerError if code >= 500 else APIStatusError,), {}) for code, name in (
    (400, "BadRequestError"), (401, "AuthenticationError"), (402, "PaymentRequiredError"),
    (403, "PermissionDeniedError"), (404, "NotFoundError"), (408, "RequestTimeoutError"), (409, "ConflictError"),
    (412, "PreconditionFailedError"), (413, "ContentTooLargeError"), (422, "UnprocessableEntityError"),
    (429, "RateLimitError"), (501, "HTTPNotImplementedError"), (503, "ServiceUnavailableError"),
    (504, "GatewayTimeoutError"), (529, "OverloadedError"))}


class Thing:
    """Part of a reply, with its fields as attributes, the way the library gives them."""

    unset = ()  # fields the library gives as None when Claude leaves them out

    def __init__(self, **fields):
        for name, value in fields.items():
            setattr(self, name, value if name in ("input", "partial_json") else wrap(value))

    def __getattr__(self, name):
        if name in type(self).unset:
            return None
        raise AttributeError("%r object has no attribute %r" % (type(self).__name__, name))

    def to_dict(self, **_):
        return {name: unwrap(value) for name, value in vars(self).items()}

    def to_json(self, indent=2, **_):
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False)

    def model_dump(self, **_):
        return self.to_dict()

    def model_dump_json(self, indent=None, **_):
        return self.to_json(indent=indent)

    def __repr__(self):
        return "%s(%s)" % (type(self).__name__, ", ".join("%s=%r" % pair for pair in vars(self).items()))

    def __eq__(self, other):
        return type(self) is type(other) and vars(self) == vars(other)

    __hash__ = None


class Message(Thing):
    unset = ("container", "stop_details", "stop_reason", "stop_sequence")


class TextBlock(Thing):
    unset = ("citations",)


class ThinkingBlock(Thing):
    pass


class RedactedThinkingBlock(Thing):
    pass


class ToolUseBlock(Thing):
    pass


class ServerToolUseBlock(Thing):
    pass


class Usage(Thing):
    unset = ("cache_creation", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens_details",
             "server_tool_use", "service_tier", "inference_geo")


class ModelInfo(Thing):
    pass


class MessageTokensCount(Thing):
    pass


KINDS = {"message": Message, "text": TextBlock, "thinking": ThinkingBlock, "redacted_thinking": RedactedThinkingBlock,
         "tool_use": ToolUseBlock, "server_tool_use": ServerToolUseBlock, "model": ModelInfo}


def wrap(value):
    if isinstance(value, list):
        return [wrap(item) for item in value]
    if not isinstance(value, dict):
        return value
    kind = value.get("type")
    kind = KINDS.get(kind if isinstance(kind, str) else None, Usage if "output_tokens" in value else Thing)
    return kind(**{str(name): item for name, item in value.items()})


def unwrap(value):
    if isinstance(value, Thing):
        return value.to_dict()
    if isinstance(value, (list, tuple)):
        return [unwrap(item) for item in value]
    if isinstance(value, dict):
        return {name: unwrap(item) for name, item in value.items()}
    return value


class Reply:
    """The parts of a web reply that a script may look at on an error or a stream."""

    def __init__(self, raw, status, address):
        self.raw, self.status_code, self.headers, self.url = raw, status, raw.headers, address


class Stream:
    """What messages.create(stream=True) gives: the events, one at a time."""

    def __init__(self, reply):
        self.response = reply
        self.events = self.read()

    def read(self):
        kind, data, ended = "", [], False
        try:
            for line in self.response.raw:
                line = line.decode("utf-8").rstrip("\r\n")
                if line.startswith("event:"):
                    kind = line[6:].strip()
                elif line.startswith("data:"):
                    data.append(line[5:].lstrip(" "))
                elif not line and (kind or data):
                    event, kind, data = (kind, "\n".join(data)), "", []
                    if event[0] == "error":
                        raise status_error(self.response, event[1], in_stream=True)
                    if event[0] in ("", "ping") or not event[1]:
                        continue
                    ended = event[0] == "message_stop"
                    yield Thing(**json.loads(event[1]))
            if not ended:
                raise no_answer(EOFError("the answer was cut off"), self.response.url)
        except (OSError, ValueError, urllib.error.URLError) as error:
            raise no_answer(error, self.response.url) from None
        except AnthropicError:
            raise
        except Exception as error:  # http.client's own errors: the connection broke off
            raise no_answer(error, self.response.url) from None
        finally:
            self.close()

    def __iter__(self):
        return self.events

    def __next__(self):
        return next(self.events)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        self.response.raw.close()


class MessageStream:
    """What  with client.messages.stream(...) as stream  gives."""

    def __init__(self, stream):
        self.stream, self.snapshot, self.half = stream, None, {}
        self.events = self.follow()
        self.response = stream.response
        self.request_id = stream.response.headers.get("request-id")

    def follow(self):
        for event in self.stream:
            for made in self.add(event):
                yield made

    def add(self, event):
        """Fold one event into the message so far, and give the events a script sees for it."""
        if event.type == "message_start":
            self.snapshot = Message(**event.message.to_dict())
            return [event]
        message = self.snapshot
        if message is None:
            return [event]
        if event.type == "content_block_start":
            message.content.append(wrap(unwrap(event.content_block)))
        elif event.type == "content_block_stop":
            block = message.content[event.index]
            return [Thing(type="content_block_stop", index=event.index, content_block=block.to_dict())]
        elif event.type == "message_delta":
            for name, value in vars(event.delta).items():
                setattr(message, name, value)
            for name, value in vars(event.usage).items():
                if value is not None:
                    setattr(message.usage, name, value)
        elif event.type == "message_stop":
            return [Thing(type="message_stop", message=message.to_dict())]
        elif event.type == "content_block_delta":
            block, delta = message.content[event.index], event.delta
            if delta.type == "text_delta" and block.type == "text":
                block.text += delta.text
                return [event, Thing(type="text", text=delta.text, snapshot=block.text)]
            if delta.type == "thinking_delta" and block.type == "thinking":
                block.thinking += delta.thinking
                return [event, Thing(type="thinking", thinking=delta.thinking, snapshot=block.thinking)]
            if delta.type == "signature_delta" and block.type == "thinking":
                block.signature = delta.signature
                return [event, Thing(type="signature", signature=block.signature)]
            if delta.type == "input_json_delta" and block.type in ("tool_use", "server_tool_use"):
                self.half[event.index] = self.half.get(event.index, "") + delta.partial_json
                try:
                    block.input = json.loads(self.half[event.index] or "{}")
                except ValueError:
                    pass  # only part of it has come so far
                made = Thing(type="input_json", partial_json=delta.partial_json)
                made.snapshot = block.input  # plain data, as a tool's input always is
                return [event, made]
            if delta.type == "citations_delta" and block.type == "text":
                block.citations = (block.citations or []) + [delta.citation]
        return [event]

    @property
    def text_stream(self):
        for event in self.events:
            if event.type == "text":
                yield event.text

    @property
    def current_message_snapshot(self):
        assert self.snapshot is not None
        return self.snapshot

    def until_done(self):
        for _ in self.events:
            pass

    def get_final_message(self):
        self.until_done()
        return self.current_message_snapshot

    def get_final_text(self):
        parts = [block.text for block in self.get_final_message().content if block.type == "text"]
        if not parts:
            raise RuntimeError(".get_final_text() can only be called when the API returns a `text` content block.")
        return "".join(parts)

    def __iter__(self):
        return self.events

    def __next__(self):
        return next(self.events)

    def close(self):
        self.stream.close()


class Opening:
    """messages.stream(...) asks Claude only when the  with  block starts."""

    def __init__(self, start):
        self.start, self.stream = start, None

    def __enter__(self):
        self.stream = MessageStream(self.start())
        return self.stream

    def __exit__(self, *_):
        if self.stream:
            self.stream.close()


class Page:
    """A list of models that fetches the next part by itself when looped over."""

    def __init__(self, body, more):
        self.data = [wrap(item) for item in body.get("data") or []]
        self.has_more, self.first_id, self.last_id = body.get("has_more"), body.get("first_id"), body.get("last_id")
        self.more = more

    def __iter__(self):
        page = self
        while page:
            for item in page.data:
                yield item
            page = page.more(page.last_id) if page.has_more and page.last_id else None


def no_answer(error, address, wait=None):
    host, reason = urllib.parse.urlsplit(address).netloc, getattr(error, "reason", error)
    if isinstance(reason, TimeoutError) or "timed out" in str(reason):
        return APITimeoutError("Request to %s timed out%s" % (host, " after %gs" % wait if wait else ""))
    return APIConnectionError("Connection to %s failed: %s" % (host, reason or type(reason).__name__))


def status_error(reply, raw, in_stream=False):
    """The library's error for a refusal, worded the way the library words it."""
    try:
        body = json.loads(raw)
        inner = body["error"]
        said = "%s (request_id: %s, path: %s, type: %s)" % (
            inner["message"], reply.headers.get("request-id"), urllib.parse.urlsplit(reply.url).path, inner["type"])
        said = said if in_stream else "%s %s" % (reply.status_code, said)
    except (ValueError, KeyError, TypeError):
        body, said = raw, "%s %s (request_id: %s, path: %s)" % (
            reply.status_code, raw[:200], reply.headers.get("request-id"), urllib.parse.urlsplit(reply.url).path)
    kind = BY_CODE.get(reply.status_code, InternalServerError if reply.status_code >= 500 else APIStatusError)
    return kind(said, reply, body)


def pause(tries, headers):
    """How long to wait before trying again: what Claude asks for, or half a second and up."""
    for name, part in (("retry-after-ms", 1000.0), ("retry-after", 1.0)):
        try:
            asked = float(headers.get(name)) / part
            if asked > 0:
                return asked
        except (AttributeError, TypeError, ValueError):
            pass
    return min(0.5 * 2 ** tries, 8.0)


class Messages:
    def __init__(self, client):
        self._client = client

    def _ask(self, path, fields, stream=False):
        headers = dict(fields.pop("extra_headers", None) or {})
        timeout, more = fields.pop("timeout", NOT_GIVEN), fields.pop("extra_body", None) or {}
        query = dict(fields.pop("extra_query", None) or {})
        betas = fields.pop("betas", None)
        if betas:
            headers["anthropic-beta"] = ",".join(betas)
        body = {name: unwrap(value) for name, value in fields.items() if not isinstance(value, NotGiven)}
        body.update(more)
        return self._client._send("POST", path, body, query, headers, timeout, stream)

    def create(self, *, model, max_tokens, messages, stream=False, **rest):
        fields = dict(rest, model=model, max_tokens=max_tokens, messages=messages)
        if stream is True:
            return Stream(self._ask("/v1/messages", dict(fields, stream=True), True))
        if max_tokens * 3600 / 128000 > 600 and isinstance(rest.get("timeout", NOT_GIVEN), NotGiven):
            raise ValueError("Streaming is required for operations that may take longer than 10 minutes. "
                             "Use messages.stream, or a max_tokens of 21333 or less.")
        return wrap(self._ask("/v1/messages", fields))

    def stream(self, *, model, max_tokens, messages, **rest):
        fields = dict(rest, model=model, max_tokens=max_tokens, messages=messages, stream=True)
        return Opening(lambda: Stream(self._ask("/v1/messages", fields, True)))

    def count_tokens(self, *, model, messages, **rest):
        return MessageTokensCount(**self._ask("/v1/messages/count_tokens", dict(rest, model=model, messages=messages)))

    def __getattr__(self, name):
        raise AttributeError(MISSING % ("messages." + name))


class Models:
    def __init__(self, client):
        self._client = client

    def list(self, *, limit=NOT_GIVEN, after_id=NOT_GIVEN, before_id=NOT_GIVEN, **_):
        query = {name: value for name, value in (("limit", limit), ("after_id", after_id), ("before_id", before_id))
                 if not isinstance(value, NotGiven)}
        return Page(self._client._send("GET", "/v1/models", None, query),
                    lambda last: self.list(limit=limit, after_id=last))

    def retrieve(self, model_id, **_):
        return wrap(self._client._send("GET", "/v1/models/" + urllib.parse.quote(model_id, safe="")))


class Beta:
    def __init__(self, client):
        self.messages, self.models = Messages(client), Models(client)

    def __getattr__(self, name):
        raise AttributeError(MISSING % ("beta." + name))


class Anthropic:
    """The part of Claude's Python library that most scripts use."""

    def __init__(self, *, api_key=None, auth_token=None, base_url=None, timeout=NOT_GIVEN, max_retries=2,
                 default_headers=None, default_query=None, **_):
        self.api_key = api_key if api_key is not None else os.environ.get("ANTHROPIC_API_KEY")
        self.auth_token = auth_token if auth_token is not None else os.environ.get("ANTHROPIC_AUTH_TOKEN")
        self.base_url = (base_url or os.environ.get("ANTHROPIC_BASE_URL") or CLAUDE_AT).rstrip("/")
        self.timeout, self.max_retries = timeout, max_retries
        self.default_headers, self.default_query = dict(default_headers or {}), dict(default_query or {})
        self.messages, self.models, self.beta = Messages(self), Models(self), Beta(self)

    def with_options(self, **changes):
        now = {"api_key": self.api_key, "auth_token": self.auth_token, "base_url": self.base_url,
               "timeout": self.timeout, "max_retries": self.max_retries, "default_headers": self.default_headers,
               "default_query": self.default_query}
        now.update(changes)
        return type(self)(**now)

    copy = with_options

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def __getattr__(self, name):
        raise AttributeError(MISSING % name)

    def _headers(self, body, extra):
        # Newer rules, unless the script sets something that they no longer take.
        old = any(name in (body or {}) for name in ("temperature", "top_p", "top_k"))
        sent = {"anthropic-version": OLDER if old else DATED, "accept": "application/json",
                "user-agent": "oprun/" + VERSION}
        if body is not None:
            sent["content-type"] = "application/json"
        if self.api_key:
            sent["x-api-key"] = self.api_key
        if self.auth_token:
            sent["authorization"] = "Bearer " + self.auth_token
        for more in (self.default_headers, extra or {}):
            sent.update({name.lower(): value for name, value in more.items() if isinstance(value, str)})
        if "x-api-key" not in sent and "authorization" not in sent:
            raise TypeError('"Could not resolve authentication method. Expected api_key or auth_token to be set."')
        return sent

    def _send(self, method, path, body=None, query=None, headers=None, timeout=NOT_GIVEN, stream=False):
        """The reply as data, or for a stream the open reply. Tries again the way the library does."""
        query = dict(self.default_query, **(query or {}))
        address = self.base_url + path + ("?" + urllib.parse.urlencode(query, quote_via=urllib.parse.quote) if query else "")
        sent = self._headers(body, headers)
        data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
        wait = next((t for t in (timeout, self.timeout) if isinstance(t, (int, float))), 600)
        for tries in range(self.max_retries + 1):
            hints = None
            request = urllib.request.Request(address, data=data, headers=sent, method=method)
            try:
                raw = web_open(request, wait)
                if stream:
                    return Reply(raw, raw.status, address)
                with raw:
                    return json.loads(raw.read().decode("utf-8"))
            except urllib.error.HTTPError as error:
                reply, hints = Reply(error, error.code, address), error.headers
                failed = status_error(reply, error.read().decode("utf-8", "replace"))
                again = {"true": True, "false": False}.get(
                    hints.get("x-should-retry"), error.code in (408, 409, 429) or error.code >= 500)
            except Exception as error:  # no connection, too slow, or cut off part way
                failed, again = no_answer(error, address, wait), True
            if not again or tries == self.max_retries:
                raise failed from None
            time.sleep(pause(tries, hints))


class AsyncAnthropic:
    def __init__(self, *_, **__):
        raise AnthropicError(MISSING % "AsyncAnthropic. Use Anthropic, without async and await")


def library():
    """The stand-in as a module named anthropic, with anthropic.types in it."""
    module, kinds = types.ModuleType("anthropic"), types.ModuleType("anthropic.types")
    module.__path__ = []  # so that  import anthropic.types  works
    for item in (Anthropic, AsyncAnthropic, Stream, NotGiven, AnthropicError, APIError, APIConnectionError,
                 APITimeoutError, APIStatusError, InternalServerError) + tuple(BY_CODE.values()):
        setattr(module, item.__name__, item)
    module.RequestTooLargeError = BY_CODE[413]  # an older name for it
    module.Client, module.AsyncClient, module.types = Anthropic, AsyncAnthropic, kinds
    module.NOT_GIVEN = module.not_given = module.omit = NOT_GIVEN
    module.__version__ = "0.0.0"  # "is this new enough" checks should fail loudly, not guess
    module.OPRUN_STAND_IN = VERSION
    for item in tuple(KINDS.values()) + (Usage, MessageTokensCount):
        setattr(kinds, item.__name__, item)

    def missing(where):
        def look(name):
            if where == "anthropic.types" and name.endswith("Param"):
                return dict  # only used to describe a plain dictionary
            raise AttributeError(MISSING % (where + "." + name))
        return look

    module.__getattr__, kinds.__getattr__ = missing("anthropic"), missing("anthropic.types")
    return module, kinds


class StandIn:
    """Finds "anthropic" for a script, when nothing else has."""

    made = {}

    @classmethod
    def find_spec(cls, name, path=None, target=None):
        if name in ("anthropic", "anthropic.types"):
            return importlib.util.spec_from_loader(name, cls, is_package=name == "anthropic")
        return None

    @classmethod
    def create_module(cls, spec):
        if not cls.made:
            cls.made["anthropic"], cls.made["anthropic.types"] = library()
            print("Note: Claude's Python library is not on this iPhone, so oprun's small stand-in is used.",
                  file=sys.stderr)
        return cls.made[spec.name]

    @staticmethod
    def exec_module(module):
        pass


def offer_stand_in():
    """Step in only if the real library is missing, or there without the parts it needs."""
    try:
        real = importlib.util.find_spec("anthropic")
        folder = os.path.dirname(real.origin) if real and real.origin else ""
        broken = os.path.isfile(os.path.join(folder, "_client.py")) and not all(
            importlib.util.find_spec(part) for part in ("pydantic", "jiter"))
    except (ImportError, ValueError, AttributeError):
        real, broken = None, False
    if broken:
        sys.meta_path.insert(0, StandIn)
    elif real is None:
        sys.meta_path.append(StandIn)


# ---- running a script ----

def lend(name, value):
    """Put the key in this process only, and take it back at the very end, after the
    script's own threads and exit hooks have finished with it. Returns the taking back."""
    before = os.environ.get(name)

    def forget():
        if before is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = before

    atexit.register(forget)
    os.environ[name] = value
    return forget


def documents():
    folder = os.path.join(os.path.expanduser("~"), "Documents")
    return folder if os.path.isdir(folder) else os.path.expanduser("~")


def find_file(name):
    """The file's full path. A short name is also looked for in Documents, because a
    tapped link can leave a-Shell in another folder."""
    typed = os.path.expanduser(name)
    path = os.path.abspath(typed)
    if not os.path.isfile(path) and not os.path.isabs(typed):
        other = os.path.join(os.path.expanduser("~"), "Documents", typed)
        if os.path.isfile(other):
            return other
    return path


def run_script(script, arguments):
    """Run the script the way  python3 script  would."""
    sys.path.insert(0, os.path.dirname(os.path.realpath(script)))
    offer_stand_in()
    sys.argv = [script] + arguments
    sys.stdout.flush()
    runpy.run_path(script, run_name="__main__")


# ---- asking Claude ----

PICTURES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp"}
LONG = 100000  # characters of text; past this it is worth asking first, because reading it costs credit


def attach(path):
    """(what to send for this file, None) or (None, why not)."""
    name, ending = os.path.basename(path), os.path.splitext(path)[1].lower()
    most = 5000000 if ending in PICTURES else 10000000
    try:
        if os.path.getsize(path) > most:
            return None, "%s is larger than %d MB" % (name, most // 1000000)
        with open(path, "rb") as stream:
            data = stream.read()
    except OSError:
        return None, "there is no file at %s, or it can't be read" % path
    if not data:
        return None, "%s is empty" % name
    if ending in PICTURES or ending == ".pdf":
        return {"type": "image" if ending in PICTURES else "document",
                "source": {"type": "base64", "media_type": PICTURES.get(ending, "application/pdf"),
                           "data": base64.b64encode(data).decode("ascii")}}, None
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = "\0"
    if "\0" in text:
        return None, "%s is not text, a PDF or a picture that Claude can read (PNG, JPG, GIF, WebP)" % name
    text, hidden = KEYISH.subn("[key hidden by oprun]", text)
    if hidden:
        print("Hid %d key%s in that file before sending it." % (hidden, "" if hidden == 1 else "s"))
    if len(text) > LONG:
        print("That file is long: about %d tokens, which cost credit to read." % (len(text) // 4))
        if (ask("Send it anyway? (y or n) ") or "").lower() not in ("y", "yes"):
            return None, "you chose not to send it"
    return {"type": "text", "text": "The file %s:\n\n%s" % (name, text)}, None


def explain(error):
    """An error from Claude in plain words."""
    status, said = getattr(error, "status_code", None), str(getattr(error, "api_message", None) or "")
    if "credit balance" in said.lower() or status == 402:
        return "the account is out of credit. Add some at https://platform.claude.com/settings/billing"
    if status is None:
        return "no usable answer. Check the internet connection, then try again."
    return {401: "Claude refused the key. Copy the whole key again.",
            403: "that key is not allowed to do this.",
            404: "Claude does not know that model. See the list with  oprun.py --models",
            413: "that is too much to send at once.",
            429: "too many requests. Wait a minute, then try again.",
            529: "Claude is very busy. Try again in a few minutes."}.get(
                status, "error %d. %s" % (status, KEYISH.sub("[key]", said)[:300]))


def pick_model(client):
    """The newest low-cost model this key can use. Asked each time, so it never goes out of date."""
    names = [model.id for model in client.models.list(limit=100).data]
    return next((name for name in names if "haiku" in name), names[0] if names else None)


def list_models(value):
    try:
        found = list(Anthropic(api_key=value, base_url=CLAUDE_AT).models.list(limit=100))
    except AnthropicError as error:
        print("Stopped: %s" % explain(error))
        return 1
    for model in found:
        print("  %s   %s" % (model.id, getattr(model, "display_name", "")))
    print("%d models. Use one with  --model NAME  right after oprun.py." % len(found))
    return 0


def talk(value, first, piece, model):
    """Ask Claude, show the answer as it comes, and go on until an empty line."""
    client, history, used = Anthropic(api_key=value, base_url=CLAUDE_AT), [], [0, 0]
    if piece and not first:
        first = "Sum this up in plain words."
    try:
        model = model or pick_model(client)
        if not model:
            print("Stopped: that key can't use any model.")
            return 1
        print("Using %s. Press return on an empty line to stop." % model)
        question = first or ask("\nYou: ")
        while question:
            if KEYISH.search(question):
                wipe_screen()
                print("That has a key in it, so it was not sent.")
                question = ask("\nYou: ")
                continue
            content = [piece, {"type": "text", "text": question}] if piece else question
            piece = None  # it stays in the conversation, so it goes along once
            history.append({"role": "user", "content": content})
            print("\nClaude: ", end="")
            with client.messages.stream(model=model, max_tokens=4000, messages=history) as stream:
                for text in stream.text_stream:
                    print(text, end="")
                    sys.stdout.flush()
                answer = stream.get_final_message()
            print()
            if answer.stop_reason == "max_tokens":
                print("(That reached the length limit. Type  go on  for the rest.)")
            used[0] += answer.usage.input_tokens or 0
            used[1] += answer.usage.output_tokens or 0
            if answer.content:
                history.append({"role": "assistant", "content": answer.content})
            else:  # it declined, and an empty turn would make the next question fail
                print("(No answer came. Try asking it another way.)")
                history.pop()
            question = ask("\nYou: ")
    except AnthropicError as error:
        print("\nStopped: %s" % explain(error))
        return 1
    except KeyboardInterrupt:
        print()
    print("Used %d tokens in and %d out." % tuple(used))
    return 0


# ---- your scripts ----

WANTS = re.compile(r"""(?:environ(?:\.get)?\s*[\[(]|getenv\s*\()\s*["']([A-Za-z_]\w*)["']""")
SKIP = {"site-packages", "node_modules", "__pycache__", "lib", "bin", "venv", "oprun.py", "oprun-finish.py"}
KEY_WORDS = re.compile(r"KEY|TOKEN|SECRET|PASS")


def scripts(folder):
    """(path below the folder, the key it wants or "", whether a key is written in it) for each script."""
    found = []
    for where, folders, names in os.walk(folder):
        deep = 0 if where == folder else os.path.relpath(where, folder).count(os.sep) + 1
        folders[:] = sorted(f for f in folders if not f.startswith(".") and f not in SKIP and deep < 2)
        for name in sorted(names):
            path = os.path.join(where, name)
            if not name.endswith(".py") or name in SKIP or name.startswith("."):
                continue
            try:
                if os.path.getsize(path) > 1000000:
                    continue
                with open(path, encoding="utf-8", errors="replace") as stream:
                    text = stream.read()
            except OSError:
                continue
            wants = [w for w in WANTS.findall(text) if about(w) or KEY_WORDS.search(w.upper())]
            if not wants and re.search(r"^\s*(?:import|from)\s+anthropic\b", text, re.M):
                wants = [CLAUDE]
            found.append((os.path.relpath(path, folder), wants[0] if wants else "", bool(KEYISH.search(text))))
    return sorted(found, key=lambda row: (not row[1], row[0].count(os.sep), row[0].lower()))


def list_scripts(result):
    folder = documents()
    found = scripts(folder)
    keyed = [row for row in found if row[1]]
    print("Scripts that use a key: %d. Other scripts: %d." % (len(keyed), len(found) - len(keyed)))
    for path, wants, _ in keyed:
        print("  %s   wants %s" % (path, wants))
    for path, _, written in found:
        if written:
            print("Careful: %s has a key written in it. Take it out, and replace that key with a new one." % path)
    result.tell("find", *[(path, wants) + (("written",) if written else ()) for path, wants, written in keyed[:12]])
    return 0


def save_script(name, result):
    """Put copied code in a file. Never a key, and never code that can't run."""
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_. -]*\.py", name) or name == "oprun.py":
        print("Stopped: give a name such as  myscript.py  with letters, numbers, spaces and . _ - only.")
        return 2
    code = run_tool("pbpaste")
    if not code or code == "(null)" or code.startswith(CLEARED):
        print("Stopped: there is no copied code. Copy the script, then run this again.")
        return 1
    if KEYISH.search(code):
        print("Stopped: that has a key written in it, so it was not saved.")
        print("The script checker on the page takes it out for you: %s#scripts" % SITE)
        return 1
    code = "\n".join(code.splitlines()) + "\n"
    try:
        compile(code, name, "exec")
    except (SyntaxError, ValueError) as error:
        print("Stopped: that is not a working Python script (line %s). Nothing was saved."
              % (getattr(error, "lineno", None) or "unknown"))
        return 1
    path = os.path.join(documents(), name)
    if os.path.isfile(path):
        os.replace(path, path + ".old")
        print("The %s you had is now %s.old" % (name, name))
    with open(path + ".new", "w", encoding="utf-8") as stream:
        stream.write(code)
    os.replace(path + ".new", path)
    print("Saved %s in a-Shell's Documents folder: %d lines." % (name, len(code.splitlines())))
    wants = [row for row in scripts(documents()) if row[0] == name]
    result.tell("save", (name, wants[0][1] if wants else ""))
    return 0


# ---- checking oprun itself ----

def selftest():
    """Try the parts that differ from phone to phone, with a made-up key and no internet.
    Returns how many of the four passed."""
    def runs_a_script():
        name, value = "OPRUN_SELFTEST", "made-up-key-for-a-test"
        path = os.path.join(documents(), ".oprun-selftest-%d.py" % os.getpid())
        try:
            with open(path, "w", encoding="utf-8") as stream:
                stream.write("import os\nseen = os.environ.get(%r)\n" % name)
            forget = lend(name, value)
            seen = runpy.run_path(path)["seen"]
            forget()
            return seen == value and name not in os.environ
        finally:
            if os.path.isfile(path):
                os.remove(path)

    def knows_websites():
        for opener in web_openers():
            for handler in opener.handlers:
                context = getattr(handler, "_context", None)
                if context is not None and (context.cert_store_stats()["x509_ca"] or os.path.isdir(
                        ssl.get_default_verify_paths().capath or "")):
                    return True
        return False

    def stand_in_loads():
        module, kinds = library()
        reply = wrap({"type": "message", "content": [{"type": "text", "text": "hi"}]})
        return isinstance(reply.content[0], kinds.TextBlock) and bool(module.Anthropic(api_key="x").messages)

    checks = (("Python is new enough", lambda: sys.version_info >= (3, 8)),
              ("a script gets the key, then it is taken back", runs_a_script),
              ("this phone can check websites are genuine", knows_websites),
              ("the stand-in for Claude's library loads", stand_in_loads))
    good = 0
    for words, check in checks:
        try:
            passed = bool(check())
        except Exception:  # a failure here is the answer, not a crash
            passed = False
        good += passed
        print("  %s  %s" % ("OK     " if passed else "PROBLEM", words))
    print("Self-check: %d of %d passed." % (good, len(checks)))
    return good, len(checks)


def set_up(result):
    """What the page's one button runs after installing: a self-check, then the copied key's test."""
    good, checks = selftest()
    if good < checks:
        result.tell("setup", "problem")
        return 1
    value = run_tool("pbpaste")
    name = whose(value or "")
    if not name or problem_with(name, value):
        print("oprun is ready. No key was copied, so nothing was tested.")
        result.tell("setup", "ready")
        return 0
    if not set_clipboard(CLEARED):
        print("The clipboard could not be cleared. Copy any other text to replace the key.")
    print("Found a copied key for %s: %d characters." % (about(name).company, len(value)))
    return test_key(name, value, result)


# ---- the command line ----

MODES = ("--check", "--test", "--ask", "--file", "--models", "--find", "--save", "--selftest", "--setup", "--tools", "--version")


def main(argv):
    words, flags, mode, model, told, desk = list(argv), set(), "", "", "", ""
    while words and words[0].startswith("-"):
        word = words.pop(0)
        if word in MODES and not mode:
            mode = word
        elif word in ("--paste", "--back", "--clip"):
            flags.add(word)
        elif word == "--model" and words:
            model = words.pop(0)
        elif word == "--desk" and words and re.fullmatch(r"[a-z0-9]{4,16}", words[0]):
            desk = words.pop(0)  # the Key Desk page's code for this one tap
        elif word == "--words" and words:  # how the page sends a question that has any characters in it
            sent = words.pop(0)
            try:
                told = base64.urlsafe_b64decode(sent + "==").decode("utf-8")
            except ValueError:
                told = ""
            if not told or not re.fullmatch(r"[\w-]+", sent):
                words = ["-"]
                break
        else:
            words = ["-"]  # not something oprun knows: show the help
            break
    if mode == "--version":
        print("oprun %s" % VERSION)
        return 0
    if words[:1] == ["-"] or not words and mode in ("", "--check", "--file", "--save") or \
            not mode and len(words) < 2:
        print(__doc__)
        return 2
    print("oprun %s" % VERSION)
    if any(KEYISH.search(word) for word in words + [told]) or any("sk-ant-" in word for word in words) or \
            words and words[0].startswith("re_") and len(words[0]) > 20:
        print("Stopped: that has the key itself in it. Give its name only, such as ANTHROPIC_API_KEY.")
        print("a-Shell saves the commands you type, so replace that key with a new one.")
        return 2
    result, by_hand = Result("--back" in flags, "--clip" in flags, desk), "--paste" in flags
    if mode == "--selftest":
        good, checks = selftest()
        return 0 if good == checks else 1
    if mode == "--setup":
        return set_up(result)
    if mode == "--tools":
        return list_tools(result)
    if mode == "--find":
        return list_scripts(result)
    if mode == "--save":
        return save_script(" ".join(words), result)

    if mode in ("--ask", "--file", "--models"):
        piece = None
        if mode == "--file":
            piece, problem = attach(find_file(words[0]))
            if problem:
                print("Stopped: %s." % problem)
                return 2
            words = words[1:]
        _, value = get_key(CLAUDE, by_hand)
        if value is None:
            return 1
        return list_models(value) if mode == "--models" else talk(value, " ".join(words) or told, piece, model)

    name = words[0] if words else ""
    if name and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
        print("Stopped: start with the key's name, such as ANTHROPIC_API_KEY.")
        return 2
    script = ""
    if not mode:
        script = find_file(words[1])
        if not os.path.isfile(script):
            print("Stopped: there is no file at %s" % script)
            return 2
        if os.path.basename(script) == "claudekey.py" and len(words) == 2:
            print("Stopped: claudekey.py with nothing after it saves the key on this phone.")
            print("If you want that, run:  python3 claudekey.py")
            print("If not, add a command after it, such as:  claudekey.py test")
            return 2
        saved = os.path.join(os.path.expanduser("~"), "Documents", ".claudekey", "key")
        if os.path.basename(script) == "claudekey.py" and os.path.isfile(saved):
            print("Stopped: claudekey.py has a key saved on this phone, and uses that one instead.")
            print("Run it without oprun. To test the key you copied:  oprun.py --test ANTHROPIC_API_KEY")
            return 2
    name, value = get_key(name, by_hand)
    if value is None:
        if mode:
            result.tell(mode.strip("-"), name or "key", "nokey")
        return 1
    if mode == "--check":
        result.tell("check", name, "looksright")
        return 0
    if mode == "--test":
        return test_key(name, value, result)
    lend(name, value)
    del value  # so no error report that lists variables can show it
    run_script(script, words[2:])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
