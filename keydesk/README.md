# Key Desk

One page in front of seven free tools for [a-Shell](https://apps.apple.com/us/app/a-shell/id1473805438)
on iPhone: oprun, claudekey, ictrl-ocr, OCR Plus, Reply Desk, siri_find and Deal Desk.
One tap installs them, tests each one and comes back with the result. After that every
command of every tool can be run, copied, or hung up as a tag.

Page: https://ryanhebert0511.github.io/h/keydesk/

## Install the tools without the page

Paste this into a-Shell. It is the same install the red tag runs:

    curl -fsSL https://ryanhebert0511.github.io/h/tackle/install.sh | sh

## How an answer gets back

A tag ends with `python3 ~/Documents/oprun.py --test --desk CODE` or `--tools --desk CODE`.
oprun then opens the page again, with its answer after the `#` sign, so the browser keeps
it on the phone. The answer holds one word, a key's name, the names of your scripts when
you asked for them, and the versions of the seven tools. It never holds a key. For a copy of
the page on the Home Screen, which a-Shell cannot open, `--clip` leaves the same answer on
the clipboard.

## Files

| File | What it is |
| --- | --- |
| `index.html`, `version.json`, `sw.js` | The page, written by `build_page.py` from `site/` |
| `site/core.js` | The rules: Practice, tags, commands, Fix it, answers. No page needed. |
| `site/content.js` | The words: commands, messages, questions, tools |
| `site/app.js`, `site/app.css`, `site/page.html` | What you see |
| `site/facts.json`, `report.json` | Versions of the tools that live elsewhere, and the numbers under Proof |

The page is one file with its style, script and typeface inside. Its own rules let it talk to
this site only. What it remembers stays in the browser. It works without a connection once it
has been open.

What it knows about oprun and claudekey is read out of `../oprun/oprun.py` and
`../claudekey/claudekey.py` when it is built, and it looks up the newest versions by itself.

## Change something

    python3 build_page.py

Then run the tests. They need Node, and the last one needs Playwright with Chromium and WebKit.
None of them needs a real key.

    python3 tests/test_practice.py
    python3 tests/test_page.py
    node tests/test_browser.mjs

The first one plays thousands of made-up runs on the page and on the real oprun.py and
compares every line.

The typeface is Overpass, under the SIL Open Font License in `site/OFL.txt`.
