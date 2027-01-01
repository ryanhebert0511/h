#!/usr/bin/env python3
"""Builds the Key Desk page.

    python3 build_page.py            write index.html, sw.js and version.json
    python3 build_page.py --check    say whether they are up to date

index.html is one file with its style, script and typeface inside, so the page never asks another
site for anything. What the page knows about the tools is read out of the tools themselves, which
live next to this folder: ../oprun, ../claudekey, ../ocr and ../tools.json. Run this after any
change to them or to the files in site/. The page also looks up the newest versions by itself, so
it stays right in between.
"""
import base64
import hashlib
import html
import importlib.util
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def read(*parts):
    with open(os.path.join(HERE, *parts), encoding="utf-8") as handle:
        return handle.read()


def raw(*parts):
    with open(os.path.join(HERE, *parts), "rb") as handle:
        return handle.read()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fill(text, **words):
    """Put each word in place of @@WORD@@. Every one must be used, and none may be left."""
    for name, value in words.items():
        if "@@%s@@" % name not in text:
            raise SystemExit("build_page.py: @@%s@@ is not used" % name)
        text = text.replace("@@%s@@" % name, value)
    left = re.findall(r"@@[A-Z_]+@@", text)
    if left:
        raise SystemExit("build_page.py: nothing was given for %s" % ", ".join(sorted(set(left))))
    return text


def load(*parts):
    """One of the tools, as a module. Loading it runs nothing but its definitions."""
    path = os.path.join(HERE, *parts)
    spec = importlib.util.spec_from_file_location("tool_" + re.sub(r"\W", "_", parts[-1]), path)
    module = importlib.util.module_from_spec(spec)
    before, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    spec.loader.exec_module(module)
    sys.dont_write_bytecode = before
    return module


def for_browser(pattern):
    r"""A Python pattern for JavaScript's u flag. Only \w means something else there: letters of any
    language count in Python."""
    out, inside, at = "", False, 0
    while at < len(pattern):
        two = pattern[at:at + 2]
        if two == r"\w":
            out += r"\p{L}\p{N}_" if inside else r"[\p{L}\p{N}_]"
            at += 2
            continue
        if two[0] == "\\":
            out += two
            at += 2
            continue
        inside = (inside or two[0] == "[") and two[0] != "]"
        out += two[0]
        at += 1
    return out


def version_of(*parts):
    return re.search(r'^VERSION = "([0-9.]+)"', read(*parts), re.M).group(1)


def knowledge():
    """What the page has to know about the tools, from the tools themselves."""
    oprun, tools = load("..", "oprun", "oprun.py"), json.loads(read("..", "tools.json"))
    return {
        "version": oprun.VERSION, "help": oprun.__doc__, "keyish": for_browser(oprun.KEYISH.pattern), "same": oprun.SAME,
        "services": [[name, one.company, list(one.starts), one.shortest, one.sure, one.page] for name, one in oprun.SERVICES.items()],
        "claudekey": version_of("..", "claudekey", "claudekey.py"), "ocrplus": json.loads(read("..", "ocr", "version.json"))["version"],
        "ictrl": tools["ictrl-ocr"]["version"], "mytools": tools["mytools"]["version"],
    }


def dark_before_script(style):
    """The night colors once more, for the moment before the script has run and for browsers without it."""
    night = re.search(r':root\[data-night="on"\]\{(.*?)\}', style, re.S)
    if not night:
        raise SystemExit("build_page.py: app.css has no night colors")
    return style + "\n@media (prefers-color-scheme:dark){:root:not([data-night]){%s}}\n" % night.group(1)


def digest(text):
    return "'sha256-%s'" % base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode("ascii")


def script_safe(value):
    """JSON that can sit inside a script element."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def build():
    facts = json.loads(read("site", "facts.json"))
    facts.update(knowledge(), report=json.loads(read("report.json")))
    style = dark_before_script(read("site", "app.css")).replace("@@FONT@@", base64.b64encode(raw("site", "overpass.woff2")).decode("ascii"))
    logic = "\n".join(read("site", name) for name in ("core.js", "content.js", "app.js"))
    stamp = facts["build"] = sha("\n".join((style, logic, script_safe(facts), read("site", "page.html"))).encode("utf-8"))[:12]
    code = "(function(){\n\"use strict\";\nvar FACTS=" + script_safe(facts) + ";\n" + logic + "\n})();"
    if "</script" in code.lower() or "</style" in style.lower():
        raise SystemExit("build_page.py: a closing tag inside the script or style would end it early")
    policy = "; ".join(("default-src 'none'", "script-src " + digest(code), "style-src " + digest(style), "font-src data:", "img-src 'self' data:",
                        "connect-src 'self'", "manifest-src 'self'", "worker-src 'self'", "base-uri 'none'", "form-action 'none'"))
    return {
        "index.html": fill(read("site", "page.html"), POLICY=html.escape(policy, quote=False), STYLE=style, SCRIPT=code),
        "version.json": json.dumps({"page": facts["page"], "build": stamp}, indent=1) + "\n",
        "sw.js": fill(read("site", "sw.js.in"), BUILD=stamp),
    }


def main():
    check = sys.argv[1:] == ["--check"]
    stale = []
    for name, text in build().items():
        path = os.path.join(HERE, name)
        try:
            same = raw(name) == text.encode("utf-8")
        except OSError:
            same = False
        if not same:
            stale.append(name)
            if not check:
                with open(path, "w", encoding="utf-8", newline="\n") as handle:
                    handle.write(text)
    print(("Out of date: " if check else "Wrote: ") + ", ".join(stale) if stale else "Everything is up to date.")
    return 1 if check and stale else 0


if __name__ == "__main__":
    sys.exit(main())
