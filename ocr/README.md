# OCR Plus

Reads screenshots and scrolling screen recordings of chats on an iPhone, and lists who is waiting on a reply, oldest first. Give it any other video and it returns the words on screen, with times.

**Use it now, nothing to install:** https://ryanhebert0511.github.io/h/ocr/

Everything is read on the phone. Pictures and sound are never uploaded, and it never sends a message for you.

**Install all of it with one link, on the phone:** https://ryanhebert0511.github.io/h/ocr/#go

## The website

Open that link in Safari, or tap **Install everything** on the page, and tap Open when iPhone asks. It installs and tests the three a-Shell tools and brings you back to the page, where a note shows each tap that puts the icon on your Home Screen. The first time you open the icon it fetches its readers by itself, checks each against its SHA-256, reads a test line, and works with no signal from then on.

| Part | What it does |
|---|---|
| Today | A slip for everyone waiting on you, oldest first, with why: a question, a number, a plan, a message request. Write the reply there from a few starters, mark it answered, put it off, or pick several at once |
| Chats | Every chat from every app in one list. Search inside, fix a line that was read wrong, copy it, print it |
| People | One page per person: every app she writes from, notes, tags, numbers, plans, a contact card. Join two entries that are the same person |
| Plans | Dates found in the messages, with a calendar file for each |
| Timeline | Messages, papers, plans, recordings and your own notes in one order, day by day, saved as a PDF or a spreadsheet |
| Papers | Bills, letters and notices you photograph or add. It finds who sent it, the total and the date it's due, and puts the dates in Calendar |
| Search, Insights | Search every message. Charts of who writes, when, and how fast each side answers, down to the hour of the week |
| Tools, reading | Words in a video with times and subtitles, voice messages, PDF, Word files and photographed pages (shadows, a lean, printed lines and pages on their side included), long Full Page screenshots, a table out of a picture as a spreadsheet with doubtful cells marked, what a message says, two texts compared word by word |
| Tools, making | A binder: PDFs, photos and chat records in one PDF with contents, page numbers and exhibit marks. Photos of pages to one PDF, upright, straight and searchable. Smaller pictures without place or camera details. Names covered before you share. QR codes. A text tidied and counted. Days counted, working days too. Contact cards |
| Records | Any chat as a dated, numbered PDF that lists the files it came from and their SHA-256 fingerprints, and a day sheet to print |
| Connect | How to get Messages, Messenger and Facebook Dating in, step by step |
| Backup | One file with everything, with a passcode if you want. The page itself can be locked with one, and opened with Face ID |
| Check that it works | Runs the program's own test on your phone |

It keeps what you add on that phone only. Safari may clear a page you have not opened for about a week, the Home Screen one it leaves alone, so add it there or keep a backup.

Everything the page needs comes from its own address: the letter reader, Python, the video and PDF readers and the speech model. No other site is contacted. An update is checked file by file and takes over only when all of it is right.

## One-tap install in a-Shell

On the page, tap **Install everything**. By hand, paste this into [a-Shell mini](https://apps.apple.com/app/id1543537943) or [a-Shell](https://apps.apple.com/app/id1473805438), both free; the mini is four times smaller and does all of this. It installs and tests OCR Plus, ictrl-ocr and claudekey, then opens the page with the result:

    curl -fsSL https://ryanhebert0511.github.io/h/ocr/all.sh | sh

Only OCR Plus:

    curl -fsSL https://ryanhebert0511.github.io/h/ocr/install.sh | sh

Then type `ocrplus`.

| Type | What happens |
|---|---|
| `ocrplus` | Reads the new pictures in `Documents/ocrplus/shots` and writes reports to `ocr_out` |
| `ocrplus --photos` | Reads the screenshots and screen recordings you let a-Shell see. When the iPhone asks, tap Select Photos (Limit Access on iOS 26) and pick only those: a-Shell copies every photo it may see |
| `ocrplus --waiting` | Prints only who is waiting on you |
| `ocrplus --remind 3` | Lists who has waited 3 days or more and makes a calendar reminder |
| `ocrplus --timeline` | One timeline per person across every app |
| `ocrplus --same "A=B"` | A in one app is B in another; joins their timelines |
| `ocrplus connect` | Shows what Messages, Messenger and Facebook Dating have handed over, and how to connect the rest |
| `ocrplus open NAME` | Opens her chat; add `text`, `call` or `facetime` to use her number. You write and send it yourself |
| `ocrplus facebook.zip --days 90` | Reads a Facebook download, 90 days back (60 unless you say, 0 for everything) |
| `ocrplus --texts FILE` | Adds saved text messages (JSON) to the same list |
| `ocrplus --done NAME` | You answered her; takes her off the list |
| `ocrplus --who NAME`, `--find WORDS` | One person, or a search |
| `ocrplus --plain-emoji` | Writes `[emoji]` in place of each emoji, for other scripts |
| `ocrplus doc FILE` | Reads a photographed document instead of a chat. A bill's labels and amounts come out side by side when they can be checked against each other |
| `ocrplus --update` | Gets the newest version, checked before it is swapped in |
| `ocrplus --doctor` | What this phone can do |
| `ocrplus --list`, `--entries` | Every feature; every emoji, phrase and town it knows |

Reading pictures inside a-Shell needs its `ocr` command, which came in December 2026. `ocrplus --doctor` says whether your version has it. If not, update a-Shell in the App Store, or use the web page.

## Connecting Messenger, Facebook Dating and Messages

None of the three lets another program sign in, so each hands its messages over as a file. Put the files in `Documents/ocrplus/connect`, or choose them on the web page. They are only read.

| File | What it holds |
|---|---|
| Facebook download (the zip, or the folder once unzipped, JSON or HTML) | Messenger chats, groups and message requests. For Dating, Facebook includes only your own side |
| Messenger's secure storage download | End-to-end encrypted chats. Messenger makes it on a computer |
| `live.txt` | New texts and alerts, added by two or three Shortcuts automations. In iOS 27, Shortcuts can build them from a description, which the Connect page has ready to copy. `ocrplus connect` lists the steps |
| `sms.db` or `chat.db` | The Messages database, from a computer backup without a password, or from a Mac |

One chat that arrives from several places, screenshots included, becomes one chat with each message once. The settings file takes `days`, `my_names` (your name on Facebook, if it is guessed wrong) and `usernames` (`{"Greta Brooks": "greta.b"}` opens that exact Messenger chat).

It also knows 1,397 lines these apps write themselves: reactions, missed and finished calls, receipts, requests, matches, likes, group notices and so on. A reaction or a theme change no longer looks like a message to answer, a missed call does. The wording was written down by hand and from public pages; apps change theirs, so some lines may read differently on your phone.

## Only on the web page

- **Paste a screenshot.** Take one, tap Done, then Copy and Delete, open the page and paste.
- **Voice messages to text.** Pick a sound file or a screen recording, or record right there. English only. Without the full install, the first use downloads about 60 MB.
- **From a Shortcut.** Copy to Clipboard, then Open URLs with the page's address. A Shortcut can also hand over words it already read: URL-encode them and open `https://ryanhebert0511.github.io/h/ocr/#text=` followed by the encoded words. The part after `#` stays on the phone. Plain words carry no colours, so who said what is then a guess.

## Tested on

Every release runs through its own checks, then through Chromium and WebKit with an iPhone's screen, then in Mobile Safari on Apple's iPhone 18 Pro simulator with iOS 27.3. The install and the typed commands are also run there in the real a-Shell and a-Shell mini, on iOS 26.5, 27.2 and 27.3. A simulator is not a phone: **More, Check that it works** runs the same checks on yours, and `ocrplus --doctor` tries out a picture and a tiny video in a-Shell.

## What it knows

Tuned on real Facebook Dating screenshots and on public screenshots of Messages, WhatsApp, Tinder, Hinge, Messenger and Snapchat, light and dark. On public screenshots it had never seen, it got about seven answers in ten right the first time: names, messages, sides, times and emoji counted one by one. Who said what was right every time a message was found.

It struggles with small pictures, chat over a photo background, writing under a scribble, and accents such as ã. Lines it doubts are marked so you can check them.

## Files

- `ocr_plus.py`: the whole program, one file, Python 3.9 or later, no packages needed. `python3 ocr_plus.py --selftest` checks it.
- `all.sh`, `all.py`: the one tap that installs and tests all three tools and opens the page again. `all-app.sh` is the same for the Home Screen app.
- `install.sh`: the a-Shell install of OCR Plus alone.
- `version.json`: the version and SHA-256 that `--update` checks.
- `NOTICES.txt`: credits and licences.
- `web/`: the page's own source. The served copy, with its libraries, is on the `gh-pages` branch.
