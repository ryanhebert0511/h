# claudekey

One-file tool that sets up a Claude API key on iPhone in the a-Shell app.
It takes the key from the clipboard, checks it with Claude's servers, saves it
for every new a-Shell window, and never prints it in full. It also reads
screenshots, photos, PDFs and screen recordings with Claude.

Website: https://ryanhebert0511.github.io/h/claudekey/

Install claudekey, typed or pasted into a-Shell:

    curl -fsSL https://ryanhebert0511.github.io/h/claudekey/install.sh | sh

Install claudekey and OCR Plus together:

    curl -fsSL https://ryanhebert0511.github.io/h/claudekey/install-all.sh | sh

Status: version 1.3.0. Tested on Linux with Python 3.9 to 3.14. Not yet run on an iPhone.

## Files

- `claudekey.py`: the tool (standard library only)
- `install.sh`: the installer the Install button runs; it downloads the tool and the tool checks its own fingerprint before it replaces an older copy
- `install-all.sh`: the same, and then claudekey downloads OCR Plus from https://ryanhebert0511.github.io/h/ocr/, checks it against that page's fingerprint and lets it install itself
- `index.html`: the website, with the tool also packed inside it for the no-download button
- `icon-180.png`: Home Screen icon for the website
- `report.json`: the counts from the last full test run, shown on the website
- `build_page.py`: rebuilds `index.html`, both installers and the icon from `claudekey.py`
- `tests/test_claudekey.py`: tool tests, all against practice servers on 127.0.0.1
- `tests/test_page.py`: website tests, including each tap link, both installers run under `sh`, and every command the builder can produce
- `tests/browser_check.mjs`: phone-size browser check of the tabs, command builder, cost estimate, search, theme and copy (needs Playwright)
- `tests/planted_bugs.py`: plants one bug at a time and checks the tests notice

## Run the tests

    python3 tests/test_claudekey.py
    python3 tests/test_page.py
    python3 tests/planted_bugs.py claudekey.py tests/test_claudekey.py
    node tests/browser_check.mjs "$PWD/index.html"

Two tool tests run the OCR Plus file from `../ocr/` when it is there. The
screen recording tests need ffmpeg and are skipped without it.

## Commands

    python3 claudekey.py                 set up from the clipboard
    python3 claudekey.py check           report, key never shown
    python3 claudekey.py test            one tiny paid message
    python3 claudekey.py read shot.png --chat
    python3 claudekey.py read --latest --chat --drafts
    python3 claudekey.py read --new --chat      every picture saved since the last --new run
    python3 claudekey.py read a.png b.png --join --chat --plus --app Hinge
    python3 claudekey.py read letter.pdf
    python3 claudekey.py read clip.mov --chat   a screen recording, as up to 8 pictures
    python3 claudekey.py me 2255550100   your own number, kept on the device
    python3 claudekey.py tone "short, warm"     notes the drafts follow
    python3 claudekey.py get-plus        download and install OCR Plus
    python3 claudekey.py usage
    python3 claudekey.py cap 100         stop after 100 requests a month
    python3 claudekey.py rates 1 5       your prices per million tokens, in and out
    python3 claudekey.py cap --dollars 5 stop at about $5 a month
    python3 claudekey.py save-as work    keep the key in use under a name
    python3 claudekey.py use work        switch to a named key
    python3 claudekey.py keys            list named keys, never shown in full
    python3 claudekey.py selftest        practice run, no key or internet
    python3 claudekey.py forget          remove every key, your number and your notes

`--drafts` writes three reply drafts and sends nothing. It writes none when the
other person's phone number is in the picture. While your own number is saved
with `me` and is not in the chat yet, each draft invites her to text you at it.

HEIC photos and screen recordings are converted with a-Shell's ffmpeg. A photo
that only partly converts is refused, not read in part.

The key is sent only to api.anthropic.com. `get-plus` and Install all download
OCR Plus from this site and send nothing.
