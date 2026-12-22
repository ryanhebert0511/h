#!/usr/bin/env python3
"""Writes ocr.html from ictrl-ocr's own list of features, so that the page can't
say anything the tool doesn't. The checks compare the two.

    python3 make_ocr_page.py
"""

import html
import os
import re
import runpy

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.dirname(HERE)
RAW = "https://raw.githubusercontent.com/ryanhebert0511/h/main/ictrl/"
TOOL = runpy.run_path(os.path.join(SITE, "ictrl_ocr.py"), run_name="page")

BUTTONS = (("last", "Read the newest picture", "ictrl-ocr last"),
           ("copy-text", "Copy its text", "ictrl-ocr last --copy"),
           ("everything", "Find everything in it: numbers, dates, totals ...", "ictrl-ocr last --everything"),
           ("chat", "Chat: who wrote what in the newest three", "ictrl-ocr last 3 --chat"),
           ("receipt", "Receipt: store, total, tax", "ictrl-ocr receipts last"),
           ("pick", "Choose photos and read them", "ictrl-ocr pick"),
           ("evidence", "Log the newest picture as evidence", "ictrl-ocr evidence last"),
           ("test", "Check that it works", "ictrl-ocr test"),
           ("update", "Get the newest version", "ictrl-ocr update"))


def features():
    out, open_ = [], False
    for line in TOOL["FEATURES"].strip().splitlines():
        m = re.match(r"(\d+) (.*)", line)
        if m:
            out.append("      <li>%s</li>" % html.escape(m.group(2), quote=False))
            continue
        if open_:
            out.append("    </ol>\n  </details>")
        number = next(re.match(r"(\d+) ", x).group(1) for x in TOOL["FEATURES"].split("\n" + line + "\n", 1)[-1].splitlines() if x[:1].isdigit())
        out.append('  <details class="card">\n    <summary>%s</summary>\n    <ol start="%s">' % (html.escape(line, quote=False), number))
        open_ = True
    return "\n".join(out + ["    </ol>\n  </details>"])


def style():
    """The same look as the main page's."""
    with open(os.path.join(SITE, "index.html"), encoding="utf-8") as f:
        return re.search(r"<style>.*?</style>", f.read(), re.S).group(0)


PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Read the text in pictures</title>
<link rel="apple-touch-icon" href="apple-touch-icon.png">
@STYLE@
</head>
<body>
<main>
  <h1>Read the text in pictures, on this iPhone</h1>
  <p class="soft">One tap installs it, then it reads a test picture to show that it works. It uses Apple's own text recognition through a-Shell. No computer, no Apple Account sign-in, no developer mode.</p>

  <a class="go" id="install" href="#">Install ictrl-ocr</a>
  <p class="soft">Needs <a href="https://apps.apple.com/app/id1473805438">a-Shell</a> 2.4.1 or <a href="https://apps.apple.com/app/id1543537943">a-Shell mini</a> 2.5.0, or later: update it in the App Store first. If the button does nothing, open a-Shell once, then tap again.</p>

  <div class="card">
    <h2 style="margin-top:0">Then use it</h2>
    <p class="soft">Put a picture where a-Shell can see it: Share &rsaquo; Save to Files &rsaquo; On My iPhone &rsaquo; a-Shell. Or make the one-tap Shortcut below.</p>
@BUTTONS@
    <p class="soft">To keep these buttons at hand: Share &rsaquo; Add to Home Screen, with Open as Web App off if it shows that switch.</p>
  </div>

  <details class="card">
    <summary>Read a screenshot in one tap (a Shortcut, made once)</summary>
    <ol>
      <li>Open <a href="shortcuts://create-shortcut">a new Shortcut</a>.</li>
      <li>Add <b>Get Latest Screenshots</b>.</li>
      <li>Add a-Shell's <b>Put File</b>. File: Latest Screenshots. Overwrite existing file: on.</li>
      <li>Add a-Shell's <b>Execute Command</b>. Command: <code>ictrl-ocr last --copy --once</code>. Open the app to execute the commands: yes.</li>
      <li>Name it Read Screenshot. Put it on the Home Screen, the Action Button or Back Tap.</li>
    </ol>
    <p class="soft">It takes the newest screenshot, reads it, and leaves the text on the clipboard. <code>--once</code> deletes the copy that step 3 made, not your screenshot.</p>
  </details>

  <details class="card">
    <summary>Receipts, chats and an evidence log</summary>
    <ol>
      <li><code>ictrl-ocr receipts Receipts --xlsx spending</code><br>A folder of receipts as an Excel sheet.</li>
      <li><code>ictrl-ocr last 3 --chat --them Ann --docx talk</code><br>Three chat screenshots as one conversation, in a Word file.</li>
      <li><code>ictrl-ocr evidence photo.jpg --note "leak under the sink"</code><br>Logs the photo with its SHA-256 fingerprint and the time, and keeps an untouched copy.</li>
      <li><code>ictrl-ocr evidence export</code><br>The log as one page to print or send.</li>
    </ol>
    <p class="soft">A matching fingerprint shows that a file has not changed since it was logged. It does not show who took it or when.</p>
  </details>

  <details class="card">
    <summary>What stays on the iPhone, and what doesn't</summary>
    <p class="soft">Reading is done on the iPhone. Pictures are never changed. What was read is kept in Documents/ictrl-ocr, so the same picture isn't read twice; <code>--private</code> keeps nothing and <code>ictrl-ocr forget</code> deletes it all. Text leaves the iPhone only when you ask: <code>--translate</code> hands it to Google, and <code>--shortcut</code>, <code>--sms</code>, <code>--mail</code>, <code>--map</code> and <code>--open</code> hand it to the app they name.</p>
  </details>

  <details class="card">
    <summary>If the button does nothing</summary>
    <p class="soft">Paste this line into a-Shell and press Return. It does the same thing.</p>
    <textarea id="line" rows="3" readonly></textarea>
    <button id="copy" type="button">Copy the line</button>
  </details>

  <h2>All @COUNT@ features</h2>
@FEATURES@

  <p class="soft" style="margin-top:1.5rem">Version @VERSION@. @TRIED@ The main setup page is <a href="./">here</a>.</p>
</main>
<script>
  const line = "curl -fsSL @RAW@ocr.sh | sh";
  document.getElementById("install").href = "ashell:" + encodeURIComponent(line);
  const commands = @COMMANDS@;
  for (const [id, command] of Object.entries(commands)) {
    document.getElementById(id).href = "ashell:" + encodeURIComponent(command);
  }
  const box = document.getElementById("line");
  box.value = line;
  document.getElementById("copy").addEventListener("click", async (e) => {
    box.select();
    try { await navigator.clipboard.writeText(line); e.target.textContent = "Copied"; }
    catch (err) { document.execCommand("copy"); e.target.textContent = "Copied"; }
  });
</script>
</body>
</html>
"""
TRIED = ("Each feature is checked by itself on real pictures, on a Mac with Apple's own text recognition and on Linux with another one. "
         "None has run on an iPhone yet.")


def page():
    commands = "{\n%s\n  }" % ",\n".join('    "%s": "%s"' % (name, command) for name, _, command in BUTTONS)
    out = PAGE
    for mark, value in (("STYLE", style()), ("BUTTONS", "\n".join('    <a class="alt" id="%s" href="#">%s</a>' % (name, label) for name, label, _ in BUTTONS)),
                        ("COUNT", str(len(re.findall(r"(?m)^\d+ ", TOOL["FEATURES"])))), ("FEATURES", features()), ("VERSION", TOOL["VERSION"]),
                        ("TRIED", TRIED), ("RAW", RAW), ("COMMANDS", commands)):
        out = out.replace("@%s@" % mark, value)
    return out


if __name__ == "__main__":
    with open(os.path.join(SITE, "ocr.html"), "w", encoding="utf-8") as f:
        f.write(page())
    print("ocr.html: version %s" % TOOL["VERSION"])
