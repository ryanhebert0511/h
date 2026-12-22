# claudekey

One-file tool that sets up a Claude API key on iPhone in the a-Shell app.
It takes the key from the clipboard, checks it with Claude's servers, saves it
for every new a-Shell window, and never prints it in full.

Install page: https://ryanhebert0511.github.io/h/claudekey/

Status: version 1.1.0. Tested on Linux with Python 3.9 to 3.14. Not yet run on an iPhone.

## Files

- `claudekey.py`: the tool (standard library only)
- `index.html`: the install page, with the tool packed inside it
- `build_page.py`: rebuilds `index.html` from `claudekey.py`
- `tests/test_claudekey.py`: tool tests, all against practice servers on 127.0.0.1
- `tests/test_page.py`: install page tests, including each tap link
- `tests/planted_bugs.py`: plants one bug at a time and checks the tests notice

## Run the tests

    python3 tests/test_claudekey.py
    python3 tests/test_page.py
    python3 tests/planted_bugs.py claudekey.py tests/test_claudekey.py

## Commands

    python3 claudekey.py            set up from the clipboard
    python3 claudekey.py check      report, key never shown
    python3 claudekey.py test       one tiny paid message
    python3 claudekey.py read shot.png --chat
    python3 claudekey.py usage
    python3 claudekey.py cap 100
    python3 claudekey.py selftest   practice run, no key or internet
    python3 claudekey.py forget
