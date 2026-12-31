# claudekey

One-file tool that sets up a Claude API key on iPhone in the a-Shell app.
It takes the key from the clipboard, checks it with Claude's servers, saves it
for every new a-Shell window, and never prints it in full. It also reads
screenshots, photos, PDFs and screen recordings with Claude.

Website: https://ryanhebert0511.github.io/h/claudekey/

Set up everything in one run (both tools, the key from the clipboard, the check, and the
website with the result):

    curl -fsSL https://ryanhebert0511.github.io/h/claudekey/go.sh | sh

Install claudekey only, typed or pasted into a-Shell:

    curl -fsSL https://ryanhebert0511.github.io/h/claudekey/install.sh | sh

Install claudekey and OCR Plus together, without a key:

    curl -fsSL https://ryanhebert0511.github.io/h/claudekey/install-all.sh | sh

Status: tool version 1.5.0, website 3.0. Tested on Linux with Python 3.9 to 3.14, and in phone-size Chromium and WebKit (the Safari engine). Not yet run on an iPhone.

## The website

- Home: one red tag that does the whole setup, the result it brings back, one-tap buttons for everyday jobs, whole-site search, how to keep the site as an app, and a preview of what each button prints
- Setup: the six steps one at a time, with ticks that fill in by themselves, the no-download installer, and the Shortcuts recipe
- Commands: a command builder, My buttons (commands kept in this browser), and every command with kind filters and a print view
- Tools: a check-report reader, a chat view of a read (bubbles, number alert, contact card, drafts), a reply request for the Claude app with a length counter, usage meters, a monthly cost estimate with a chart, calendar reminders, and a backup of what the page remembers
- Help: problem finder that quotes the tool's own messages, questions, word list, privacy, and how it was tested

The red tag changes with the result: set up everything, finish with my key, try again,
repair, update, check again, or read my newest screenshot.

When setup ends, the tool opens the site with a short result after the # in the address:
`#setup-VERSION-PASSED-TOTAL-PLUS-KEY`, for example `#setup-1.5.0-40-40-ok-valid`, or
`#tested-ok` after the tiny test. It never holds the key. The page accepts only words on its
own lists, remembers the result in this browser and cleans the address.

The page never asks for the key and sends nothing you type or paste: a content security
policy in the page blocks every request to another place, and a key pasted into any box is
removed at once. It loads nothing from any other site. A small worker (`sw.js`) keeps a copy
so it opens with no signal; it asks the internet first, so a new version shows at once.

## Files

- `claudekey.py`: the tool (standard library only)
- `install.sh`: the installer the Install button runs; it downloads the tool and the tool checks its own fingerprint before it replaces an older copy
- `install-all.sh`: the same, and then claudekey downloads OCR Plus from https://ryanhebert0511.github.io/h/ocr/, checks it against that page's fingerprint and lets it install itself
- `go.sh`: the same, and then claudekey installs OCR Plus, takes the key from the clipboard, checks it, saves it and opens the website with the result
- `index.html`: the website (Home, Setup, Commands, Tools, Help), with the tool also packed inside it for the no-download button
- `site/page.html`, `site/app.css`, `site/app.js`, `site/sw.js`, `site/fonts/`: the website's sources; `build_page.py` joins them into `index.html` (the fonts are under the SIL Open Font License, in `site/fonts/LICENSE.txt`)
- `manifest.webmanifest`, `sw.js`, `icon-180.png`, `icon-512.png`, `icon-maskable-512.png`: what makes the website an app on the Home Screen
- `report.json`: the counts from the last full test run, shown on the website
- `build_page.py`: rebuilds `index.html`, the three installers and the app files from `claudekey.py`; the previews and samples on the site are recorded by running the tool against its own practice server during the build
- `tests/test_claudekey.py`: tool tests, all against practice servers on 127.0.0.1
- `tests/test_page.py`: website tests, including each tap link, the installers and the whole one-tap setup run under `sh`, and every command the builder can produce
- `tests/browser_check.mjs`: phone-size browser check of every tab and tool, over a local web server: the red tag in every state, results good, bad and forged, opening with no signal, updating, setup ticks, preview panel, command builder, My buttons, report reader, chat view, usage meters, cost chart, search, text size, theme, copy, the key guard, blocked sending, the contact card download, printing, keyboard focus, six screen widths at two text sizes, and the page with the clipboard, storage or scripts turned off (needs Playwright)
- `tests/planted_bugs.py`: plants one bug at a time in the tool and checks the tests notice
- `tests/planted_site_bugs.py`: plants one bug at a time in the website's script and checks the browser check notices
- `tests/fuzz_site.mjs`: throws thousands of odd pastes odd addresses and odd backups at the website's readers, forms and command builder
- `tests/fuzz_tool.py`: runs the tool hundreds of times with odd arguments against its practice server; it must never crash, hang or show the key

## Run the tests

    python3 tests/test_claudekey.py
    python3 tests/test_page.py
    python3 tests/planted_bugs.py claudekey.py tests/test_claudekey.py
    node tests/browser_check.mjs "$PWD/index.html"
    ENGINE=webkit node tests/browser_check.mjs "$PWD/index.html"     the same checks in the Safari engine
    python3 tests/planted_site_bugs.py "$PWD/index.html" "$PWD/tests/browser_check.mjs"
    node tests/fuzz_site.mjs "$PWD/index.html" 3000
    python3 tests/fuzz_tool.py claudekey.py 400

Two tool tests run the OCR Plus file from `../ocr/` when it is there. The
screen recording tests need ffmpeg and are skipped without it.

## Commands

    python3 ~/Documents/claudekey.py go              finish or repair the whole setup, then open the website
    python3 ~/Documents/claudekey.py                 set up from the clipboard
    python3 ~/Documents/claudekey.py check           report, key never shown
    python3 ~/Documents/claudekey.py test            one tiny paid message
    python3 ~/Documents/claudekey.py read shot.png --chat
    python3 ~/Documents/claudekey.py read --latest --chat --page    also as a page with bubbles and copy buttons
    python3 ~/Documents/claudekey.py read --latest --chat --drafts
    python3 ~/Documents/claudekey.py read --new --chat      every picture saved since the last --new run
    python3 ~/Documents/claudekey.py read a.png b.png --join --chat --plus --app Hinge
    python3 ~/Documents/claudekey.py read letter.pdf
    python3 ~/Documents/claudekey.py read clip.mov --chat   a screen recording, as up to 8 pictures
    python3 ~/Documents/claudekey.py me 2255550100   your own number, kept on the device
    python3 ~/Documents/claudekey.py tone "short, warm"     notes the drafts follow
    python3 ~/Documents/claudekey.py get-plus        download and install OCR Plus
    python3 ~/Documents/claudekey.py usage
    python3 ~/Documents/claudekey.py cap 100         stop after 100 requests a month
    python3 ~/Documents/claudekey.py rates 1 5       your prices per million tokens, in and out
    python3 ~/Documents/claudekey.py cap --dollars 5 stop at about $5 a month
    python3 ~/Documents/claudekey.py save-as work    keep the key in use under a name
    python3 ~/Documents/claudekey.py use work        switch to a named key
    python3 ~/Documents/claudekey.py keys            list named keys, never shown in full
    python3 ~/Documents/claudekey.py selftest        practice run, no key or internet
    python3 ~/Documents/claudekey.py forget          remove every key, your number and your notes

`--drafts` writes three reply drafts and sends nothing. It writes none when the
other person's phone number is in the picture. While your own number is saved
with `me` and is not in the chat yet, each draft invites her to text you at it.

HEIC photos and screen recordings are converted with a-Shell's ffmpeg. A photo
that only partly converts is refused, not read in part.

The key is sent only to api.anthropic.com. `get-plus` and Install all download
OCR Plus from this site and send nothing.
