# oprun

Lends a key you copy in 1Password to one Python script in a-Shell on iPhone, for one run.
The site is https://ryanhebert0511.github.io/h/oprun/ and it is also a Home Screen app.

This is tool version 3.1. It is one file, `oprun.py`, with nothing else to install.

## Install

Tap **Set up oprun** on the site, or paste this line into a-Shell:

    curl -fsSL https://ryanhebert0511.github.io/h/oprun/install.sh | sh

## Use

    python3 ~/Documents/oprun.py ANTHROPIC_API_KEY ~/Documents/myscript.py
    python3 ~/Documents/oprun.py --test
    python3 ~/Documents/oprun.py --ask "Why is the sky blue?"
    python3 ~/Documents/oprun.py --file notes.txt "Sum this up"
    python3 ~/Documents/oprun.py --find
    python3 ~/Documents/oprun.py --selftest
    python3 ~/Documents/oprun.py --tools

Run it with no words after it for the whole list.

`--tools` lists which of the seven iPhone tools on this site are in a-Shell, with their versions. The
[Key Desk](https://ryanhebert0511.github.io/h/keydesk/) page adds `--desk` and a one-time code to a command, so the
result and that list come back to it. No key is ever part of that.

## What it does with a key

- Reads it from the clipboard, then puts harmless text there in its place.
- Keeps it in memory for one run. It is not printed, not written to a file and never in a web address.
- `--test` sends it to the company it belongs to and nowhere else. If more than one company's keys
  look the same, oprun asks for the name instead of guessing.
- The script you run can still print or save it.

## Scripts that use Claude's library

`pip install anthropic` fails in a-Shell, because the library needs compiled parts. When a script that
oprun runs asks for it, a small stand-in inside `oprun.py` is used. It covers `messages.create`,
`messages.stream`, `messages.count_tokens`, `models.list` and `models.retrieve`.

## Files

| File | What it is |
| --- | --- |
| `oprun.py` | The tool |
| `install.sh`, `finish.py` | The installer: checks the fingerprint, tries the file, keeps your old copy until the new one passes |
| `index.html`, `sw.js`, `manifest.webmanifest`, `icon-*.png`, `zilla.woff2` | The site and app |
| `pagedata.py`, `starters/` | The words and ready-made scripts the page shows |
| `build.py` | Run after any change. Puts the pieces and fingerprints together |
| `version.json` | The version and fingerprint, for other installers |
| `test_*.py` | The tests, with made-up keys. `test_page.py` needs Playwright |

The heading font is Zilla Slab, under the license in `zilla-license.txt`.

## Helpers and time limits

`pbpaste` waits for as long as iOS shows its Allow Paste question. oprun gives it no time limit, and must not get one:
Python ends a slow helper with a kill signal, and in a-Shell every command is a thread of the app, so the signal closes
a-Shell. Version 3.0 had a limit of 60 seconds. `test_oprun.py` keeps it from coming back.

## Tested

On a computer with Python 3.8 to 3.14, in Safari's engine and in Chrome, and against a-Shell's published
source code. Not yet on a real iPhone, or with a real working key.
