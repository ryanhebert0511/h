# OCR Plus

Reads screenshots and scrolling screen recordings of chats on an iPhone, and lists who is waiting on a reply, oldest first.

**Use it now, nothing to install:** https://ryanhebert0511.github.io/h/ocr/

Everything is read on the phone. Pictures are never uploaded, and it never sends a message for you.

## One-tap install in a-Shell

Open the page above on the iPhone, tap **Install it in a-Shell too**, then **Install in a-Shell**. Or paste this into [a-Shell](https://apps.apple.com/app/id1473805438):

    curl -fsSL https://raw.githubusercontent.com/ryanhebert0511/h/main/ocr/install.sh | sh

Then type `ocrplus`.

| Type | What happens |
|---|---|
| `ocrplus` | Reads the new pictures in `Documents/ocrplus/shots` and writes reports to `ocr_out` |
| `ocrplus --photos` | Reads the screenshots you let a-Shell see |
| `ocrplus --waiting` | Prints only who is waiting on you |
| `ocrplus --done NAME` | You answered her; takes her off the list |
| `ocrplus --who NAME`, `--find WORDS` | One person, or a search |
| `ocrplus --update` | Gets the newest version, checked before it is swapped in |
| `ocrplus --doctor` | What this phone can do |
| `ocrplus --list` | Every feature, numbered |

Reading pictures inside a-Shell needs its `ocr` command. `ocrplus --doctor` says whether your version has it. If not, use the web page.

## What it knows

Facebook Dating was tuned on real screenshots. Messenger, Messages and WhatsApp, and dark mode everywhere, were tested on generated screens only.

A bubble that the edge of the screen cuts in half may be misread; it is marked so you can check it.

## Files

- `ocr_plus.py`: the whole program, one file, Python 3.9 or later, no packages needed. `python3 ocr_plus.py --selftest` checks it.
- `install.sh`: the a-Shell install.
- `version.json`: the version and SHA-256 that `--update` checks.
- `NOTICES.txt`: credits and licences.
- `web/`: the page's own source. The served copy, with its libraries, is on the `gh-pages` branch.
