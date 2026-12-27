#!/usr/bin/env python3
"""Second half of the oprun installer. Not something to run by hand.

install.sh downloads oprun.py as oprun.new, saves this file next to it as
oprun-finish.py, and runs:

    python3 oprun-finish.py <fingerprint> <folder>

This checks oprun.new against the fingerprint, tries it, and only then puts it
in place as oprun.py. An older oprun.py stays untouched unless the new one has
passed. This file deletes itself when it is done. It never asks for a key.
"""
import contextlib
import hashlib
import io
import os
import sys


def remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


def shown(path):
    """The path the way a-Shell users type it, with ~ for the home folder."""
    home = os.path.expanduser("~")
    if home and home != os.sep and (path == home or path.startswith(home + os.sep)):
        return "~" + path[len(home):]
    return path


def trial(data, final):
    """Load the new file without running a key through it. Returns (version, problem)."""
    try:
        code = compile(data, final, "exec")
        space = {"__name__": "oprun_trial", "__file__": final}
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            exec(code, space)  # only defines things: the file runs main() under __main__ alone
            result = space["main"]([])
        if result != 2 or "oprun.py --check" not in out.getvalue():
            return None, "it did not answer the way oprun should"
        return str(space["VERSION"]), None
    except BaseException as error:  # a broken download must never take the installer down
        return None, "it could not be loaded (%s)" % type(error).__name__


def finish(want, folder):
    new = os.path.join(folder, "oprun.new")
    final = os.path.join(folder, "oprun.py")
    had_one = os.path.isfile(final)
    kept = "The copy you already had is untouched." if had_one else "Nothing was installed."
    try:
        with open(new, "rb") as handle:
            data = handle.read()
    except OSError:
        print("The download is missing. Paste the install line again.")
        print(kept)
        return 1
    if hashlib.sha256(data).hexdigest() != want.strip().lower():
        remove(new)
        print("The download does not match its fingerprint, so it was thrown away.")
        print("This often means the site was updated a moment ago. Wait ten minutes,")
        print("then paste the install line again.")
        print(kept)
        return 1
    version, problem = trial(data, final)
    if problem:
        remove(new)
        print("The new oprun was not put in place: %s." % problem)
        print(kept)
        return 1
    try:
        os.replace(new, final)
    except OSError:
        remove(new)
        print("Could not write %s." % shown(final))
        print(kept)
        return 1
    where = shown(final)
    print("oprun %s is %s at %s" % (version, "updated" if had_one else "installed", where))
    print("")
    print("Check a key. Start this first, then copy the key in 1Password:")
    print("  python3 %s --check ANTHROPIC_API_KEY" % where)
    print("")
    print("Run a script with a key, without saving the key:")
    # Full path: tapping a link leaves a-Shell in another folder, where a bare name is not found.
    print("  python3 %s ANTHROPIC_API_KEY %s" % (where, os.path.join(shown(folder), "myscript.py")))
    return 0


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 2
    try:
        return finish(argv[0], argv[1])
    finally:
        me = os.path.abspath(__file__)
        if os.path.basename(me) == "oprun-finish.py":  # the installed helper, never the site's copy
            remove(me)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
