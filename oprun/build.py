#!/usr/bin/env python3
"""Puts the pieces of the oprun page together. Run on a computer after any change:

    python3 build.py

It copies what the page needs to know from oprun.py, pagedata.py and starters/ into
index.html, and writes the fingerprints into install.sh, index.html, version.json and sw.js.
Running it twice changes nothing."""
import base64
import hashlib
import importlib.util
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))


def read(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as stream:
        return stream.read()


def write(name, text):
    with open(os.path.join(HERE, name), "w", encoding="utf-8") as stream:
        stream.write(text)


def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def put(text, pattern, new):
    changed, count = re.subn(pattern, lambda hit: hit.group(1) + new + hit.group(2), text, flags=re.S)
    assert count == 1, (pattern, count)
    return changed


def data(tool, words):
    return {
        "services": {name: {"company": s.company, "starts": list(s.starts), "shortest": s.shortest, "sure": s.sure,
                            "page": s.page} for name, s in tool.SERVICES.items()},
        "same": tool.SAME, "keyish": tool.KEYISH.pattern,
        "starters": [{"file": file, "key": key, "title": title, "about": about, "code": read("starters/" + file)}
                     for file, key, title, about in words.STARTERS],
        "commands": words.COMMANDS,
        "fixes": [{"says": says, "match": match, "fix": fix} for says, match, fix in words.FIXES]}


def main():
    tool, words = load("oprun"), load("pagedata")
    sha = hashlib.sha256(read("oprun.py").encode("utf-8")).hexdigest()
    install = put(read("install.sh"), r'(OP_SHA=")[0-9a-f]{64}(")', sha)
    write("install.sh", put(install, r'(echo "Downloading oprun )[\d.]+( \.\.\.")', tool.VERSION))
    write("version.json", json.dumps({"version": tool.VERSION, "sha256": sha}, indent=1) + "\n")
    page = read("index.html")
    inside = json.dumps(data(tool, words), ensure_ascii=True, separators=(",", ":")).replace("</", "<\\/")
    page = put(page, r"(/\*DATA\*/var DATA = ).*?(;/\*END\*/)", inside)
    page = put(page, r'(var VERSION = ")[\d.]+(")', tool.VERSION)
    page = put(page, r'(<span id="ver">)[\d.]+(</span>)', tool.VERSION)
    page = put(page, r'(<p class="fp" id="fp">)\w+(</p>)', sha)
    script = re.search(r"<script>(.*?)</script>", page, re.S).group(1)
    mark = base64.b64encode(hashlib.sha256(script.encode("utf-8")).digest()).decode("ascii")
    page = put(page, r"(script-src 'sha256-)[^']+(')", mark)
    write("index.html", page)
    everything = hashlib.sha256(page.encode("utf-8") + read("manifest.webmanifest").encode("utf-8"))
    for name in ("zilla.woff2", "icon-180.png", "icon-192.png", "icon-512.png", "icon-maskable-512.png"):
        with open(os.path.join(HERE, name), "rb") as stream:
            everything.update(stream.read())
    write("sw.js", put(read("sw.js"), r'(var CACHE = "oprun-site-)\w+(")', everything.hexdigest()[:12]))
    print("oprun %s, fingerprint %s" % (tool.VERSION, sha))


if __name__ == "__main__":
    main()
