# Reply Desk

Five small tools for [a-Shell](https://apps.apple.com/us/app/a-shell/id1473805438) on an iPhone, behind one command, `desk`. They read chat screenshots and a Facebook download, say who is waiting on an answer, look over a draft before you paste it, find phone numbers and warn about scam signs.

Everything runs on the phone. They only read and print: nothing is sent, posted or opened for you.

## Install

Type these into a-Shell, one line at a time (a-Shell has no `&&`):

    curl -fsSL https://raw.githubusercontent.com/ryanhebert0511/h/main/desk/install_desk.py -o i.py
    python3 i.py

Every public iPhone tool at once, each one tested as it goes in:

    curl -fsSL https://raw.githubusercontent.com/ryanhebert0511/h/main/desk/all.py -o a.py
    python3 a.py

Then type `desk`. Run the same two lines again to update; `desk undo` goes back to the copy before.

## What you can type

| Type | What happens |
|---|---|
| `desk photos` | Reads your screenshots, then says who is waiting |
| `desk facebook EXPORT.zip` | The same from a Facebook download |
| `desk next` | The one chat to answer first, and why |
| `desk board` | Every chat, where it stands and the next step |
| `desk plans` | Days and times you two talked about |
| `desk stats` | Who writes when, and how fast each side answers |
| `desk find WORDS` | Every line that holds those words |
| `pbpaste \| desk clean` | Tidies text copied from a screenshot, with 498 rules for what OCR gets wrong |
| `pbpaste \| desk tone` | Measures one draft |
| `desk opener two dogs` | First lines for what is on a profile, 50 characters or less |
| `desk remind "Answer Ann" 2026-12-28 18:30` | A calendar reminder to tap and add |
| `desk numbers EXPORT.zip` | Phone numbers in a Facebook download, with contact cards |
| `desk card NAME APP NUMBER` | One contact card |
| `desk check DRAFTS.txt` | Looks over a file of drafts |
| `desk own 225-555-0100` | Remembers your own number, on this phone only |
| `desk test`, `desk update`, `desk all`, `desk undo`, `desk remove` | Check, update, install everything, go back, take it off |

## Files

- `install_desk.py`: everything in one file. It checks itself before it writes anything.
- `all.py`: installs Reply Desk, the picture reader, OCR Plus, the API key keeper, siri_find, Deal Desk and oprun.
- `desk.py`, `ocrfix.py`, `fbphones.py`, `replydesk.py`, `insight.py`: the source. Standard library only, Python 3.9 or later.
- `test_insight.py`: checks for `insight.py`. Every tool also has `--selftest`; `desk test` runs them all.
- `version.json`: the version and the fingerprints that `desk update` checks.

Every name, number and message in these files is made up.
