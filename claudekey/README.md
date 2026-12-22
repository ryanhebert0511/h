# claudekey

One-file tool that sets up a Claude API key on iPhone in the a-Shell app.
It takes the key from the clipboard, checks it with Claude's servers, saves it
for every new a-Shell window, and never prints it in full. It can also read
screenshots and PDFs with Claude.

Install page: https://ryanhebert0511.github.io/h/claudekey/

One-line install, typed or pasted into a-Shell:

    curl -fsSL https://ryanhebert0511.github.io/h/claudekey/install.sh | sh

Status: version 1.2.0. Tested on Linux with Python 3.9 to 3.14. Not yet run on an iPhone.

## Files

- `claudekey.py`: the tool (standard library only)
- `install.sh`: the installer the Install button runs; it downloads the tool and the tool checks its own fingerprint before it replaces an older copy
- `index.html`: the install page, with the tool also packed inside it for the no-download button
- `icon-180.png`: Home Screen icon for the page
- `build_page.py`: rebuilds `index.html`, `install.sh` and the icon from `claudekey.py`
- `tests/test_claudekey.py`: tool tests, all against practice servers on 127.0.0.1
- `tests/test_page.py`: install page tests, including each tap link and the installer run under `sh`
- `tests/planted_bugs.py`: plants one bug at a time and checks the tests notice

## Run the tests

    python3 tests/test_claudekey.py
    python3 tests/test_page.py
    python3 tests/planted_bugs.py claudekey.py tests/test_claudekey.py

One tool test runs the OCR Plus file from `../ocr/ocr_plus.py` when it is there.

## Commands

    python3 claudekey.py                 set up from the clipboard
    python3 claudekey.py check           report, key never shown
    python3 claudekey.py test            one tiny paid message
    python3 claudekey.py read shot.png --chat
    python3 claudekey.py read --latest --chat --drafts
    python3 claudekey.py read a.png b.png --join --chat --plus --app Hinge
    python3 claudekey.py read letter.pdf
    python3 claudekey.py usage
    python3 claudekey.py cap 100         stop after 100 requests a month
    python3 claudekey.py rates 1 5       your prices per million tokens, in and out
    python3 claudekey.py cap --dollars 5 stop at about $5 a month
    python3 claudekey.py save-as work    keep the key in use under a name
    python3 claudekey.py use work        switch to a named key
    python3 claudekey.py keys            list named keys, never shown in full
    python3 claudekey.py selftest        practice run, no key or internet
    python3 claudekey.py forget          remove every key from this device

`--drafts` writes three reply drafts and sends nothing. It writes none when the
other person's phone number is in the picture. `--plus` hands the chat to
OCR Plus (https://ryanhebert0511.github.io/h/ocr/) when that is installed.
