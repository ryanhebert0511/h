# oprun

Runs one Python script in a-Shell on iPhone with a key copied from 1Password.
The key is kept in memory for that one run. oprun does not print it or write it
to a file, and it clears the clipboard afterward. The script you run can still
print or save the key.

Page: https://ryanhebert0511.github.io/h/oprun/

Install, typed or pasted into a-Shell:

    curl -fsSL https://ryanhebert0511.github.io/h/oprun/install.sh | sh

Use:

    python3 ~/Documents/oprun.py --test ANTHROPIC_API_KEY
    python3 ~/Documents/oprun.py --check ANTHROPIC_API_KEY
    python3 ~/Documents/oprun.py ANTHROPIC_API_KEY ~/Documents/myscript.py
    python3 ~/Documents/oprun.py --paste ANTHROPIC_API_KEY ~/Documents/myscript.py

`--test` sends the key to `api.anthropic.com` only and asks for the list of
models, not for a message. `--check` looks at the shape of the key, offline.

Copy the key in 1Password first, then start oprun. It uses the copied key right
away, so nothing is lost if iOS closes a-Shell while you are in 1Password.

Keep the full `~/Documents/` paths: a tapped `ashell:` link starts in another
folder. The buttons on the page run `cd` first, which goes back to Documents.

With `--paste` the key is typed on the screen, and a-Shell saves its screen text
when you leave it, so oprun clears the screen as soon as it has read the key.

Status: tool version 2.1. Tested on Linux only. Not yet run on an iPhone.

## Files

- `oprun.py`: the tool (standard library only)
- `install.sh`: the installer the Install button runs. It downloads `oprun.py` and `finish.py` into Documents
- `finish.py`: checks the download against its fingerprint, tries it, puts it in place, then deletes itself. An older copy stays unless the new one passes
- `index.html`: the page, with the one-tap buttons and a form that makes a button for your own script
- `test_oprun.py`: tool tests, with made-up keys and stand-ins for a-Shell's clipboard commands
- `test_install.py`: installer tests, run under `sh` against a practice server on 127.0.0.1

## Run the tests

    python3 test_oprun.py
    python3 test_install.py

## Changing oprun.py

`install.sh` and `index.html` carry the SHA-256 of `oprun.py`. After any change
to `oprun.py`, update both, or the installer will refuse the download.
`test_install.py` fails until they match.
