#!/usr/bin/env python3
"""oprun 2.1: run one Python script with a key copied from 1Password. For a-Shell on iPhone.

    python3 oprun.py --check ANTHROPIC_API_KEY          does the copied text look like the key?
    python3 oprun.py --test ANTHROPIC_API_KEY           do Claude's servers accept it?
    python3 oprun.py ANTHROPIC_API_KEY myscript.py      run myscript.py with the key
    python3 oprun.py --paste ANTHROPIC_API_KEY myscript.py
                                    paste the key by hand instead (it shows briefly)

Copy the key in 1Password, then start oprun: it uses the copied key right away.
If you have to copy this command first, start it, then copy the key when asked.
oprun keeps the key in memory for that one run, and does not print it or write it
to a file. The script you run can still do either. --test sends the key to
api.anthropic.com only, and asks for the list of models, not for a message. A key typed or pasted by hand
is different: a-Shell saves what is on its screen when you leave the app, so
oprun clears the screen as soon as it has read the key.
"""
import atexit
import os
import re
import runpy
import subprocess
import sys
import time

VERSION = "2.1"
TRIES = 5
CLEARED = "(key cleared by oprun)"
# name: (what the key starts with, shortest believable length)
CLAUDE = "https://api.anthropic.com/v1/models?limit=1"
KNOWN = {"ANTHROPIC_API_KEY": ("sk-ant-", 40), "RESEND_API_KEY": ("re_", 10)}


def run_tool(command, text=None):
    """What a clipboard command printed, or None if it could not be run."""
    try:
        done = subprocess.run([command], input=None if text is None else text.encode("utf-8"),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60, check=False)
        return done.stdout.decode("utf-8", "replace").strip()
    except Exception:  # missing, too slow, or not supported here: all mean "no clipboard"
        return None


def clear_clipboard():
    """Overwrite the clipboard. True only if the new text is really there afterwards."""
    run_tool("pbcopy", CLEARED)
    return run_tool("pbpaste") == CLEARED


def wipe_screen():
    """Take a typed key off the screen. a-Shell saves the screen's text when you leave it."""
    run_tool("clear")
    time.sleep(0.4)  # a-Shell clears a moment later, and would take the next lines with it
    print("The screen was cleared so that no typed key is saved with it.")
    print("If you can still see a key, type  clear  before you leave a-Shell.")


def problem_with(name, value):
    """Why this cannot be the key, or None if it can. Never repeats the value."""
    if value is None:
        return "the clipboard could not be read"
    if not value:
        return "there is no text to use"
    if value == "(null)":
        return "iOS did not allow the paste (tap Allow Paste when it asks)"
    if value == CLEARED:
        return "the key was used and cleared, so copy it again"
    if re.search(r"\s", value):
        return "that text has spaces or more than one line, so it is not a key"
    if not re.fullmatch(r"[!-~]+", value):
        return "that text has a character no key contains, so copy the key again"
    if re.match(r"[a-z]+://", value, re.I):
        return "that is a link, not a key"
    prefix, shortest = KNOWN.get(name, ("", 8))
    if not value.startswith(prefix):
        return "%s should start with %s" % (name, prefix)
    if value.startswith("sk-ant-admin"):
        return "that is a Claude Admin key, and scripts need a normal API key"
    if len(value) < shortest:
        return "it is only %d characters, so part of it is missing" % len(value)
    return None


def ask(prompt):
    """One typed line, or None if nobody can answer."""
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt, OSError, RuntimeError, ValueError):
        print()
        return None


def from_typing(name):
    typed = ask("Paste %s here, then press return: " % name)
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
        typed = ask("Copy %s in 1Password, come back, press return (q to stop): " % name)
        if typed is None or typed.lower() in ("q", "quit", "exit"):
            return None
        if len(typed) >= 8:  # long enough to be a key, whole or in part
            wipe_screen()
        if typed and name in KNOWN and problem_with(name, typed) is None:
            return typed
        if typed:
            print("Leave that line empty: copy the key, then press return.")
    return None


def leave_own_folder():
    """Stop Python looking for modules next to oprun, where a script of yours called
    json.py, say, would be loaded in place of Python's own."""
    here = os.path.dirname(os.path.realpath(__file__))
    if sys.path and os.path.realpath(sys.path[0] or ".") == here:
        del sys.path[0]


def ask_claude(value):
    """The status code Claude's servers give this key, or None if there was no answer."""
    leave_own_folder()
    import json
    import ssl
    import urllib.error
    import urllib.request

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *_):  # following one would pass the key on
            return None

    stores = [None]
    try:
        import certifi
        stores.append(certifi.where())
    except Exception:  # not installed: the phone's own list has to do
        pass
    for store in stores:
        secure = urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=store))
        request = urllib.request.Request(CLAUDE, headers={
            "x-api-key": value, "anthropic-version": "2023-06-01", "user-agent": "oprun/" + VERSION})
        try:
            with urllib.request.build_opener(NoRedirect, secure).open(request, timeout=30) as reply:
                return 200 if "data" in json.loads(reply.read().decode("utf-8")) else None
        except urllib.error.HTTPError as error:
            return error.code
        except Exception as error:  # offline, too slow or garbled; never shown, in case it holds the key
            if not isinstance(getattr(error, "reason", error), ssl.SSLError):
                return None
    return None


def test_key(value):
    """Say whether Claude's servers accept the key. Returns the exit code."""
    print("Asking Claude's servers ...")
    sys.stdout.flush()
    status = ask_claude(value)
    if status == 200:
        print("The key works: Claude's servers accepted it.")
        print("This does not check how much credit the account has.")
        return 0
    if status == 401:
        print("The key does not work: Claude's servers refused it.")
        print("Copy the whole key again, or make a new one at https://platform.claude.com/settings/keys")
    elif status is None:
        print("Not tested: no usable answer. Check the internet connection, then try again.")
    elif status == 402:
        print("Claude's servers report a billing problem. See https://platform.claude.com/settings/billing")
    else:
        print("Not tested: Claude's servers answered with error %d. Try again in a few minutes." % status)
    return 1


def lend(name, value):
    """Put the key in this process only, and take it back at the very end, after the
    script's own threads and exit hooks have finished with it."""
    before = os.environ.get(name)

    def forget():
        if before is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = before

    atexit.register(forget)
    os.environ[name] = value


def find_script(name):
    """The script's full path. A short name is also looked for in Documents, because a
    tapped link can leave a-Shell in another folder."""
    typed = os.path.expanduser(name)
    script = os.path.abspath(typed)
    if not os.path.isfile(script) and not os.path.isabs(typed):
        other = os.path.join(os.path.expanduser("~"), "Documents", typed)
        if os.path.isfile(other):
            return other
    return script


def run_script(script, arguments):
    """Run the script the way  python3 script  would."""
    leave_own_folder()
    sys.path.insert(0, os.path.dirname(os.path.realpath(script)))
    sys.argv = [script] + arguments
    sys.stdout.flush()
    runpy.run_path(script, run_name="__main__")


def main(argv):
    mode = argv[0] if argv[:1] in (["--check"], ["--test"], ["--paste"]) else ""
    words = argv[1:] if mode else argv
    runs = mode in ("", "--paste")
    if not words or words[0].startswith("-") or (runs and len(words) < 2):
        print(__doc__)
        return 2
    print("oprun %s" % VERSION)
    name = words[0]
    if name.startswith("re_") and len(name) > 20 or any("sk-ant-" in word for word in words):
        print("Stopped: that has the key itself in it. Give its name only, such as ANTHROPIC_API_KEY.")
        print("a-Shell saves the commands you type, so replace that key with a new one.")
        return 2
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
        print("Stopped: start with the key's name, such as ANTHROPIC_API_KEY.")
        return 2
    if mode == "--test" and name != "ANTHROPIC_API_KEY":
        print("Stopped: --test knows ANTHROPIC_API_KEY only. Use --check for other keys.")
        return 2
    script = ""
    if runs:
        script = find_script(words[1])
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

    value = from_typing(name) if mode == "--paste" else from_clipboard(name)
    if value is None:
        print("Stopped: no key, so nothing was run.")
        return 1
    if not clear_clipboard():
        print("The clipboard could not be cleared. Copy any other text to replace the key.")
    print("%s looks right: %d characters." % (name, len(value)))
    if mode == "--check":
        return 0
    if mode == "--test":
        return test_key(value)
    lend(name, value)
    del value  # so no error report that lists variables can show it
    run_script(script, words[2:])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
