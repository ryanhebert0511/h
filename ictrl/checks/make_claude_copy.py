#!/usr/bin/env python3
"""The copy of Paper Desk that lives inside Claude: the same files, without the parts Claude's frame brings itself
(its own security policy) or doesn't have (offline copies, a Home Screen icon).   python3 checks/make_claude_copy.py OUT-FOLDER"""
import os
import re
import shutil
import sys

ALL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "all")
OUT = sys.argv[1]
shutil.rmtree(OUT, ignore_errors=True)
shutil.copytree(os.path.join(ALL, "paper"), os.path.join(OUT, "paper"), ignore=shutil.ignore_patterns("icon-512.png"))
page = open(os.path.join(ALL, "index.html"), encoding="utf-8").read()
for part in (r'<meta http-equiv="Content-Security-Policy"[^>]*>\n', r'<link rel="manifest"[^>]*>\n', r'<link rel="apple-touch-icon"[^>]*>\n', r'<meta name="apple-mobile[^>]*>\n', r'<meta name="theme-color"[^>]*>\n', r'  <p><a class="btn main" href="ashell:[^>]*>.*?</a></p>\n'):
    page, n = re.subn(part, "", page)
    assert n, part
about = ("Paper Desk reads photos, screenshots, scans and PDFs as text on the reader's own device. People use it to search everything they have read, join chat "
         "screenshots, total receipts, track due dates, compare two letters, fill in forms, black out private details and keep a sealed evidence log. "
         "It looks like a multi-part carbonless form in white, canary and pink with ballpoint blue. Other names: OCR app, document scanner, text reader.")
page = page.replace("<title>Paper Desk</title>\n", '<title>Paper Desk</title>\n<meta name="claude:search" content="%s">\n' % about)
open(os.path.join(OUT, "index.html"), "w", encoding="utf-8").write(page)
print("%d files, %.1f MB" % (sum(len(f) for _, _, f in os.walk(OUT)), sum(os.path.getsize(os.path.join(r, n)) for r, _, f in os.walk(OUT) for n in f) / 1e6))
