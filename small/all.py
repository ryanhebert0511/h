#!/usr/bin/env python3
"""Runs the installer of the three tools, then opens the page again with the result, so the page finishes the rest by itself.
Part of OCR Plus, for a-Shell on the iPhone. Standard library only. The only thing it opens is the page below, and all it adds to the
address is the number of tools that passed and the version. They stand behind a ? because a-Shell writes a # as %23 when it opens a page.
Started with the word app, from the page on the Home Screen, it doesn't open Safari: you go back to the page yourself."""
import os
import re
import runpy
import sys

PAGE = os.environ.get("ALL_PAGE") or "https://ryanhebert0511.github.io/h/ocr/"
HERE = os.path.join(os.path.expanduser("~"), "Documents", "mytools")


def run_installer():
    path = os.path.join(HERE, "mytools.py")
    kept = sys.argv
    sys.argv = [path, "install"]
    try:
        runpy.run_path(path, run_name="__main__")
        return 0
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 0 if e.code is None else 1
    except Exception as e:  # never a traceback on the phone
        print("The installer stopped: %s: %s" % (type(e).__name__, " ".join(str(e).split())[:200]))
        return 1
    finally:
        sys.argv = kept


def result():
    """The first line of the installer's own report -> how many of the three passed, and the version of OCR Plus."""
    try:
        with open(os.path.join(HERE, "last-result.txt"), encoding="utf-8") as f:
            said = f.read()
    except OSError:
        return 0, ""
    n = re.search(r"(\d) of 3 installed and tested", said)
    v = re.search(r"^OK +OCR Plus ([\d.]+)", said, re.M)
    return int(n.group(1)) if n else 0, v.group(1) if v else ""


def main(argv=()):
    old = os.path.join(HERE, "last-result.txt")
    if os.path.exists(old):
        os.replace(old, old + ".before")
    code = run_installer()
    n, version = result()
    if not n:
        print("\nNothing could be installed. The lines above say why. Check the connection and tap Install everything again.")
        return code or 1
    if "app" in argv:
        print("\n%d of 3 installed and tested. Go back to OCR Plus on your Home Screen." % n)
        return code
    url = re.sub(r'["$`\\\s]', "", "%s?installed/%d%s" % (PAGE, n, "/" + version if version else ""))
    print("\nOpening the page again. It finishes the rest by itself.\nIf it doesn't open, tap this or copy it into Safari:\n  " + url)
    sys.stdout.flush()
    if os.system('safari "%s"' % url):          # openurl opens whatever browser the phone prefers, and the icon is made in Safari
        os.system('openurl "%s"' % url)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
