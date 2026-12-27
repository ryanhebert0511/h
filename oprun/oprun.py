#!/usr/bin/env python3
"""oprun 2: run one Python script with a key copied from 1Password. For a-Shell on iPhone.

    python3 oprun.py --check ANTHROPIC_API_KEY          is the copied key usable?
    python3 oprun.py ANTHROPIC_API_KEY myscript.py      run myscript.py with the key
    python3 oprun.py --paste ANTHROPIC_API_KEY myscript.py
                                    paste the key by hand instead (it shows on screen)

Start the command first. oprun then waits while you copy the key in 1Password.
It keeps the key in memory for that one run, and does not print it or write it
to a file. The script you run can still do either.
"""
import atexit
import os
import re
import runpy
import subprocess
import sys

VERSION = "2"
TRIES = 5
CLEARED = "(key cleared by oprun)"
# name: (what the key starts with, shortest believable length)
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
    problem = problem_with(name, typed or "")
    if problem:
        print("Not used: %s." % problem)
        return None
    print("The key is visible above. Type  clear  when you are done.")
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
        typed = ask("Copy %s in 1Password, come back, press return (q to stop): " % name)
        if typed is None or typed.lower() in ("q", "quit", "exit"):
            return None
        if typed and name in KNOWN and problem_with(name, typed) is None:
            print("The key is visible above. Type  clear  when you are done.")
            return typed
        if typed:
            print("Leave that line empty: copy the key, then press return.")
    return None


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


def run_script(script, arguments):
    """Run the script the way  python3 script  would."""
    here = os.path.dirname(os.path.realpath(__file__))
    if sys.path and os.path.realpath(sys.path[0] or ".") == here:
        del sys.path[0]
    sys.path.insert(0, os.path.dirname(os.path.realpath(script)))
    sys.argv = [script] + arguments
    sys.stdout.flush()
    runpy.run_path(script, run_name="__main__")


def main(argv):
    mode = argv[0] if argv[:1] in (["--check"], ["--paste"]) else ""
    words = argv[1:] if mode else argv
    if not words or words[0].startswith("-") or (mode != "--check" and len(words) < 2):
        print(__doc__)
        return 2
    print("oprun %s" % VERSION)
    name = words[0]
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
        print("Stopped: start with the key's name, such as ANTHROPIC_API_KEY.")
        return 2
    script = ""
    if mode != "--check":
        script = os.path.abspath(os.path.expanduser(words[1]))
        if not os.path.isfile(script):
            print("Stopped: there is no file at %s" % script)
            return 2
        if os.path.basename(script) == "claudekey.py" and len(words) == 2:
            print("Stopped: claudekey.py with nothing after it saves the key on this phone.")
            print("If you want that, run:  python3 claudekey.py")
            print("If not, add a command after it, such as:  claudekey.py test")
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
    lend(name, value)
    del value  # so no error report that lists variables can show it
    run_script(script, words[2:])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
