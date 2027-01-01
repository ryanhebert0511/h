/* content.js: what the page says. Every line oprun or an installer can print has an entry in MESSAGES;
   tests/test_page.py collects those lines from the programs themselves and fails if one is missing here. */
var REASON = "^(?:No key yet|Not used): ";
var KEYPAGE = "https://platform.claude.com/settings/keys", BILLING = "https://platform.claude.com/settings/billing", SHELL_STORE = "https://apps.apple.com/app/id1473805438";
var MESSAGES = [
  /* the key is fine */
  { id: "works", kind: "good", re: /^The key works: .+ accepted it\./, title: "Your key works", what: "The company it belongs to accepted it. Only the key was sent, no question, so the test cost nothing.", todo: ["The clipboard was cleared. Copy the key again before the next command."], act: { go: "tags", label: "Make a tag for your script" } },
  { id: "credit", kind: "info", re: /^This does not check how much credit the account has\./, title: "Credit is not checked", what: "A key can be right while the account has no credit left. Your script would then stop with a billing message.", todo: ["Look at the balance on the company's billing page. Claude's is linked here."], act: { href: BILLING, label: "Open Claude's billing page" } },
  { id: "looksright", kind: "good", re: /looks right: \d+ characters\./, title: "The copied text looks like the key", what: "It is one word, long enough, and starts the way that kind of key starts, if oprun knows the kind. Only its length was shown.", todo: ["This does not ask anybody whether the key is active. Test my key does that."] },
  { id: "found-key", kind: "good", re: /^Found a copied key for /, title: "A copied key was there, so it is tested too", what: "oprun saw whose key it is by the way it starts.", todo: [] },
  { id: "limited", kind: "good", re: /^The key is real: .+ knows it, but limits what it may do\./, title: "The key is real, with limits", what: "The company knows it, but this key may not do everything. That is often on purpose, such as a key that can only send email.", todo: ["Try your script with it. If the script says it may not do something, make a key with more rights."] },
  { id: "installed", kind: "good", re: /^oprun [\d.]+ is (?:installed|updated) at /, title: "oprun is installed", what: "The file matched its fingerprint, passed a trial run, and is now in your Documents folder in a-Shell.", todo: ["Copy your key in 1Password, then test it."], act: { tag: "test", label: "Test my key" } },
  { id: "ck-installed", kind: "good", re: /^Installed claudekey [\d.]+\. Running a practice run \.\.\.|^INSTALL ALL: claudekey ok, OCR Plus ok/, title: "claudekey is installed", what: "The file matched its fingerprint. It now tries itself out, with a made-up key and without the internet.", todo: ["Copy your Claude key in 1Password, then save it on this iPhone with Save my key."], act: { go: "commands/ck-setup", label: "Save my key" } },
  { id: "ck-practice", kind: "good", re: /^PRACTICE RUN: (\d+) of \1 passed/, title: "claudekey works on this iPhone", what: "Each of its parts did what it should, with a made-up key.", todo: [] },
  { id: "ck-practice-bad", kind: "stop", re: /^PRACTICE RUN: \d+ of \d+ passed|^ {2}FAIL {2}/, title: "A part of claudekey does not work here", what: "The line that says FAIL names it. The others work.", todo: ["Update a-Shell in the App Store, open it once, then tap Install again.", "If it stays, copy the text from a-Shell and paste it into your Claude chat."], act: { tag: "install", label: "Install again" } },
  { id: "ck-practice-ok", kind: "info", re: /^ {2}ok {4}\S/, title: "One part of claudekey works", what: "It tries its parts one after the other.", todo: [] },
  { id: "ck-clip", kind: "info", re: /^clipboard tools on this device: /, title: "Can claudekey read the clipboard?", what: "If it cannot, it asks you to paste the key by hand.", todo: [] },
  { id: "alldone", kind: "good", re: /^DONE: (\d) of \1 installed and tested/, title: "All seven tools are installed and tested", what: "Each one was downloaded from its own page, installed and tested on your iPhone.", todo: [] },
  { id: "tool-problem", kind: "warn", re: /^ {2}(?:claudekey|ictrl-ocr|OCR Plus|Reply Desk|siri_find|Deal Desk) +[\d.]+ {3}its installer noted a problem/, title: "One tool is there, but its installer noted a problem", what: "Its test failed, or a newer version could not be downloaded. It may still do what you need.", todo: ["Tap Install everything again."], act: { tag: "install", label: "Install everything again" } },
  { id: "tool-here", kind: "info", re: /^ {2}(?:oprun|claudekey|ictrl-ocr|OCR Plus|Reply Desk|siri_find|Deal Desk) +\d[\d.]*$/, title: "This tool is here", what: "The number is its version.", todo: [] },
  { id: "tool-away", kind: "warn", re: /^ {2}(?:claudekey|ictrl-ocr|OCR Plus|Reply Desk|siri_find|Deal Desk) +not here$/, title: "One of the seven is not here", what: "It was never installed, or its install did not finish.", todo: ["Tap Install everything. What is there already is only brought up to date."], act: { tag: "install", label: "Install everything" } },

  /* no key yet */
  { id: "denied", kind: "stop", re: new RegExp(REASON + "iOS did not allow the paste"), title: "iPhone did not share the clipboard", what: "Don't Allow was tapped, or the setting for a-Shell is on Deny.", todo: ["Press return and tap Allow Paste when iPhone asks.", "If it never asks: open Settings, Apps, a-Shell, Paste from Other Apps, and choose Ask. The line appears there only after a-Shell has asked once.", "Or paste the key by hand: add --paste right after oprun.py."] },
  { id: "notext", kind: "stop", re: new RegExp(REASON + "there is no text to use"), title: "The clipboard is empty", what: "Nothing was copied, a picture was copied, or 1Password already cleared it. 1Password removes a copied item after 90 seconds.", todo: ["Copy the key again in 1Password, come straight back and press return."] },
  { id: "used", kind: "stop", re: new RegExp(REASON + "the key was used and cleared"), title: "The key was already used once", what: "oprun clears the clipboard as soon as it has the key, so each command needs a fresh copy.", todo: ["Copy the key again in 1Password, then press return."] },
  { id: "spaces", kind: "stop", re: new RegExp(REASON + "that text has spaces or more than one line"), title: "Something other than the key was copied", what: "The copied text has spaces or more than one line. It is usually the command you just pasted.", todo: ["Copy the key itself in 1Password: tap the field, then Copy. Then press return."] },
  { id: "odd", kind: "stop", re: new RegExp(REASON + "that text has a character no key contains"), title: "The copied text has a character no key has", what: "An invisible character or an accent came along, which happens when a key was copied out of a message or a document.", todo: ["Copy it from 1Password, not from a message.", "If it was saved with the odd character, make a new key and save that one."] },
  { id: "link", kind: "stop", re: new RegExp(REASON + "that is a link, not a key"), title: "A link was copied, not the key", what: "1Password can copy a link to an item as well as the item's key.", todo: ["Open the item, tap the key field, then Copy."] },
  { id: "admin", kind: "stop", re: new RegExp(REASON + "that is a Claude Admin key"), title: "This is an Admin key", what: "Admin keys manage a Claude organization. Scripts that talk to Claude need a normal API key.", todo: ["Make a normal key on Claude's key page and save it in 1Password."], act: { href: KEYPAGE, label: "Open Claude's key page" } },
  { id: "other-company", kind: "stop", re: new RegExp(REASON + "that is a key for .+, not for "), title: "That key belongs to another company", what: "The way it starts gives it away. oprun never sends a key to a company it does not belong to.", todo: ["Copy the right one in 1Password, then press return.", "Or leave the name out: Test my key finds out by itself whose key it is."] },
  { id: "whose", kind: "stop", re: new RegExp(REASON + "oprun can't tell which company that is for"), title: "oprun cannot see whose key that is", what: "Several companies' keys look alike, or part of this one is missing. oprun does not guess, because a guess could send the key to the wrong company.", todo: ["Copied the whole key? Then tell oprun the name: Test another company's key, under Commands."], act: { go: "commands/op-other", label: "Give it a name" } },
  { id: "prefix", kind: "stop", re: new RegExp(REASON + "\\w+ should start with "), title: "This is a different kind of key", what: "Each company's keys start in their own way: Claude's with sk-ant-, GitHub's with ghp_ or github_pat_. The copied text starts another way.", todo: ["Check that you copied from the right item in 1Password."] },
  { id: "short", kind: "stop", re: new RegExp(REASON + "it is only \\d+ characters"), title: "Part of the key is missing", what: "It starts right but stops too early.", todo: ["Copy the whole key again.", "If 1Password itself holds only a part, make a new key. Most companies show a key once, when it is made."], act: { go: "care", label: "Where new keys are made" } },
  { id: "noclip", kind: "stop", re: new RegExp(REASON + "the clipboard could not be read"), title: "The clipboard cannot be read here", what: "a-Shell's own paste command did not start. This also happens on a computer, where oprun is not meant to run.", todo: ["Close a-Shell fully and open it again.", "Or paste the key by hand: add --paste right after oprun.py."] },
  { id: "nokey", kind: "stop", re: /^Stopped: no key, so nothing was run\./, title: "oprun stopped without a key", what: "You typed q, or the key did not come after six tries. Nothing was run.", todo: ["Copy the key in 1Password, then start again."] },
  { id: "ready-nokey", kind: "good", re: /^oprun is ready\. No key was copied, so nothing was tested\./, title: "oprun is ready", what: "It is installed and passed its own check. There was no key on the clipboard to test.", todo: ["Copy your key in 1Password, then test it."], act: { tag: "test", label: "Test my key" } },
  { id: "notcleared", kind: "warn", re: /^The clipboard could not be cleared\./, title: "The clipboard still has the key", what: "oprun tried to replace it and a second look says it is still there, or iPhone did not allow the second look.", todo: ["Copy any other text. That replaces the key."] },
  { id: "restart", kind: "info", re: /^If a-Shell restarts while you are away/, title: "iPhone may close a-Shell while you are away", what: "iPhone can close an app you left to free memory. Pressing return then does nothing, because oprun is gone.", todo: ["Start oprun again. If you copy the key first, there is nothing to wait for."] },
  { id: "wait-copy", kind: "info", re: /^Copy (?:\w+|the key) in 1Password, come back, press return/, title: "oprun is waiting for you", what: "Copy the key in 1Password, come back to a-Shell and press return. Type q to stop.", todo: [] },
  { id: "leave-empty", kind: "warn", re: /^Leave that line empty: copy the key, then press return\./, title: "Nothing needs to be typed there", what: "That line only waits for the return key. oprun reads the key from the clipboard by itself.", todo: ["Copy the key, then press return on the empty line."] },
  { id: "by-hand", kind: "info", re: /^To paste it by hand, run this again with --paste/, title: "You can paste the key yourself", what: "With --paste right after oprun.py, oprun asks you to paste the key on a line instead of reading the clipboard.", todo: [], act: { go: "commands/op-hand", label: "The command for that" } },
  { id: "paste-here", kind: "info", re: /^Paste (?:\w+|the key) here, then press return:/, title: "oprun waits for you to paste the key", what: "Touch and hold the line, tap Paste, then press return. The screen is cleared right after.", todo: [] },
  { id: "wiped", kind: "info", re: /^The screen was cleared so that no typed key is saved/, title: "The screen was wiped on purpose", what: "a-Shell saves the text on its screen when you leave the app. Clearing it keeps a pasted key out of that.", todo: [] },
  { id: "see-key", kind: "info", re: /^If you can still see a key, type {2}clear/, title: "Look whether a key is still on screen", what: "If you see one, type clear and press return before you leave a-Shell.", todo: [] },

  /* asking the key's company */
  { id: "asking", kind: "info", re: /^Asking .+ \.\.\.$/, title: "The key is being tested", what: "oprun asks the company the key belongs to, and nobody else, whether it knows the key.", todo: [] },
  { id: "refused", kind: "stop", re: /^The key does not work: .+ refused it\./, title: "The key was refused", what: "It was deleted, has expired, or is not complete.", todo: ["Copy the whole key again and test once more.", "Still refused? Make a new key, save it in 1Password over the old one, and test that."], act: { go: "care", label: "Where new keys are made" } },
  { id: "blocked", kind: "stop", re: /^The key is real, but it is switched off or out of date at /, title: "The key is switched off", what: "The company knows the key, but it was turned off or has passed its last day.", todo: ["Turn it on again on the company's key page, or make a new one."], act: { go: "care", label: "Where new keys are made" } },
  { id: "new-key", kind: "info", re: /^Copy the whole key again, or make a new one at /, title: "Where a new key is made", what: "The address on that line is the company's own key page. Save a new key in 1Password before you close it: most are shown once.", todo: [] },
  { id: "billing", kind: "stop", re: /reports a billing problem on that account\./, title: "The account has a billing problem", what: "The key is right, but there is something wrong with the account's payment or credit.", todo: ["Open the company's billing page and add credit or fix the card."], act: { href: BILLING, label: "Open Claude's billing page" } },
  { id: "busy", kind: "stop", re: /^Not tested: .+ says there were too many requests\./, title: "Too many requests", what: "The company wants a short break. This says nothing about the key.", todo: ["Wait a minute, then test again."] },
  { id: "offline", kind: "stop", re: /^Not tested: no usable answer\./, title: "Nobody could be reached", what: "The iPhone is offline, the connection is very slow, or a Wi-Fi sign-in page answered instead. This says nothing about the key.", todo: ["Open any website in Safari to see if the internet works.", "On hotel or store Wi-Fi, sign in there first, or switch Wi-Fi off.", "Turn a VPN or ad blocker off for a minute, then test again."] },
  { id: "account-token", kind: "stop", re: /^Not tested: that is a Cloudflare account token/, title: "This Cloudflare token cannot be tested", what: "An account token can only be asked about together with the account's number, which oprun does not have.", todo: ["Try your script with it."] },
  { id: "unsure", kind: "stop", re: /^Not tested: .+ gave an answer oprun can't read \(code (\d+)\)/, title: "The answer was not clear", what: "The company's servers may have trouble, or a Wi-Fi sign-in page got in between. None of this means the key is wrong.", todo: ["Wait a few minutes and test again.", "For Claude, its status page shows when something is down."], act: { href: "https://status.claude.com", label: "Open Claude's status page" } },
  { id: "unknown", kind: "info", re: /^oprun can't test \w+: it does not know that key's company\./, title: "oprun does not know this kind of key", what: "It can test the keys of " + FACTS.services.length + " companies. Any other key works with your scripts too, it just cannot be tested here.", todo: [] },
  { id: "on-clipboard", kind: "info", re: /^The result is on the clipboard\. Go back to the app/, title: "The answer is waiting on the clipboard", what: "a-Shell cannot open the copy of this page on your Home Screen, so it leaves the answer on the clipboard. It holds a word and version numbers, never the key.", todo: ["Open Key Desk on your Home Screen and tap Bring in the result."] },
  { id: "go-back", kind: "info", re: /^Go back to https:/, title: "a-Shell could not open this page", what: "Everything worked, only the way back did not.", todo: ["Open this page yourself, and tap It worked."] },

  /* talking to Claude */
  { id: "stand-in", kind: "info", re: /^Note: Claude's Python library is not on this iPhone/, title: "oprun helps out with Claude's library", what: "Claude's own Python library needs parts that iPhone cannot run. oprun brings a small replacement that covers what most scripts use.", todo: [] },
  { id: "using", kind: "info", re: /^Using \S+\. Press return on an empty line to stop\./, title: "You are talking to Claude", what: "That is the model that answers. oprun picks the newest low-cost one unless you name another.", todo: ["Type your question. An empty line ends the talk."] },
  { id: "you", kind: "info", re: /^(?:You|Claude): /, title: "A talk with Claude", what: "You is your line, Claude is the answer.", todo: [] },
  { id: "used-tokens", kind: "info", re: /^Used \d+ tokens in and \d+ out\./, title: "What the talk used", what: "A token is a piece of a word. Your API credit pays for them, at the prices on Claude's site.", todo: [] },
  { id: "longer", kind: "info", re: /^\(That reached the length limit\./, title: "The answer was cut at the limit", what: "Nothing went wrong, the answer was just long.", todo: ["Type go on for the rest."] },
  { id: "no-answer", kind: "warn", re: /^\(No answer came\. Try asking it another way\.\)/, title: "Claude did not answer that", what: "It happens with some questions.", todo: ["Ask it in other words."] },
  { id: "key-in-question", kind: "stop", re: /^That has a key in it, so it was not sent\./, title: "There was a key in your question", what: "oprun saw it before it was sent and cleared the screen.", todo: ["Ask again without the key."] },
  { id: "hid-key", kind: "warn", re: /^Hid \d+ keys? in that file before sending it\./, title: "There was a key in that file", what: "oprun covered it in the copy it sent. The file itself still has it.", todo: ["Take the key out of the file, and replace that key with a new one."], act: { go: "care", label: "What to do about a leaked key" } },
  { id: "long-file", kind: "warn", re: /^That file is long: about \d+ tokens|^Send it anyway\? \(y or n\)/, title: "That file is long", what: "Claude charges for reading, so oprun asks first.", todo: ["Type y to send it, or n to stop."] },
  { id: "models", kind: "info", re: /^\d+ models\. Use one with {2}--model NAME|^ {2}claude-[\w.-]+ {3}/, title: "The models your key can use", what: "To pick one, put --model and its name right after oprun.py.", todo: [] },
  { id: "no-model", kind: "stop", re: /^Stopped: (?:that key can't use any model|Claude does not know that model)\./, title: "No such model for this key", what: "The name has a typo, the model is retired, or the key's workspace does not allow it.", todo: ["Leave --model out, then oprun picks one that works.", "Or look at the list."], act: { go: "commands/op-models", label: "List the models" } },
  { id: "no-credit", kind: "stop", re: /^Stopped: the account is out of credit\./, title: "The account is out of credit", what: "The key is fine. API use is paid separately from a Claude subscription.", todo: ["Add credit on Claude's billing page."], act: { href: BILLING, label: "Open Claude's billing page" } },
  { id: "claude-refused", kind: "stop", re: /^Stopped: (?:Claude refused the key|that key is not allowed to do this)\./, title: "Claude did not accept the key for this", what: "The key was deleted, is not complete, or belongs to a workspace with limits.", todo: ["Test the key by itself first."], act: { tag: "test", label: "Test my key" } },
  { id: "claude-busy", kind: "stop", re: /^Stopped: (?:too many requests|Claude is very busy|that is too much to send at once|no usable answer|error \d+\.)/, title: "Claude could not answer just now", what: "The line says why: too many requests, too much text at once, a busy moment, or no internet.", todo: ["Wait a minute and try again.", "If it stays, look at Claude's status page."], act: { href: "https://status.claude.com", label: "Open Claude's status page" } },
  { id: "cannot-send", kind: "stop", re: /^Stopped: (?:.+ is larger than \d+ MB|there is no file at .+, or it can't be read|.+ is empty|.+ is not text, a PDF or a picture that Claude can read.*|you chose not to send it)\.$/, title: "That file was not sent", what: "It is missing, empty, too large, or not something Claude can read. Text, PDF, PNG, JPG, GIF and WebP work.", todo: ["Type ls to see your files. Mind capital letters and the ending of the name."] },

  /* your scripts */
  { id: "scripts", kind: "info", re: /^Scripts that use a key: \d+\. Other scripts: \d+\./, title: "Your scripts in a-Shell", what: "oprun looked through the Python files in Documents for the names of keys.", todo: [] },
  { id: "wants", kind: "info", re: /^ {2}\S.* {3}wants \w+$/, title: "This script asks for a key", what: "The last word is the name of the key it looks for.", todo: ["Make a tag for it, and it runs with one tap."], act: { go: "tags", label: "Make a tag" } },
  { id: "written-key", kind: "stop", re: /^Careful: .+ has a key written in it\./, title: "A key stands in that script", what: "Anyone who gets the file gets the key.", todo: ["Take it out and read it by name instead: os.environ[\"ANTHROPIC_API_KEY\"].", "Replace that key with a new one."], act: { go: "care", label: "What to do about a leaked key" } },
  { id: "saved-script", kind: "good", re: /^Saved .+ in a-Shell's Documents folder: \d+ lines\./, title: "The script is saved", what: "It is in Documents, and Python can read it from start to end.", todo: ["Make a tag for it."], act: { go: "tags", label: "Make a tag" } },
  { id: "old-script", kind: "info", re: /^The .+ you had is now .+\.old$/, title: "The older file was kept", what: "It has .old at the end now, so you can go back.", todo: [] },
  { id: "bad-name", kind: "stop", re: /^Stopped: give a name such as {2}myscript\.py/, title: "That name will not do", what: "A script's name ends in .py and has only letters, numbers, spaces, dots, _ and - before that.", todo: [] },
  { id: "no-code", kind: "stop", re: /^Stopped: there is no copied code\./, title: "No code was copied", what: "The clipboard was empty or iPhone did not share it.", todo: ["Copy the whole script, come back and tap again. Tap Allow Paste when iPhone asks."] },
  { id: "code-key", kind: "stop", re: /^Stopped: that has a key written in it, so it was not saved\.|^The script checker on the page takes it out for you/, title: "A key stands in that code", what: "oprun does not save a script with a key in it.", todo: ["oprun's own page has a checker that takes the key out for you.", "Or ask Claude to read the key with os.environ instead."], act: { href: "https://ryanhebert0511.github.io/h/oprun/#scripts", label: "Open the script checker" } },
  { id: "not-working", kind: "stop", re: /^Stopped: that is not a working Python script/, title: "That is not a whole Python script", what: "Python could not read it from start to end. Part of it is missing, or words around the code were copied too.", todo: ["Use the copy button of the code box in your chat, then try again."] },
  { id: "self-ok", kind: "info", re: /^ {2}OK {7}\S/, title: "One check passed", what: "oprun tries the parts that can differ from phone to phone.", todo: [] },
  { id: "self-check", kind: "good", re: /^Self-check: (\d) of \1 passed\./, title: "oprun works on this iPhone", what: "All of its own checks passed, without a key and without the internet.", todo: [] },
  { id: "self-check-bad", kind: "stop", re: /^Self-check: \d of \d passed\./, title: "One of oprun's checks failed", what: "The line that says PROBLEM names it.", todo: ["Update a-Shell in the App Store, open it once, then run the check again."], act: { href: SHELL_STORE, label: "Open a-Shell in the App Store" } },

  /* the command itself */
  { id: "key-in-command", kind: "stop", re: /^Stopped: that has the key itself in it\./, title: "The key itself was in the command", what: "a-Shell remembers commands, so that key is now written down in the app. oprun did not use it.", todo: ["Make a new key and delete the old one on the company's key page.", "In commands, write only the key's name, such as ANTHROPIC_API_KEY."], act: { go: "care", label: "Open the leaked key steps" } },
  { id: "key-in-command-2", kind: "warn", re: /^a-Shell saves the commands you type, so replace that key/, title: "Replace that key", what: "A key that was typed as part of a command should be treated as leaked.", todo: [], act: { go: "care", label: "Open the leaked key steps" } },
  { id: "need-name", kind: "stop", re: /^Stopped: start with the key's name/, title: "The key's name is missing or misspelled", what: "Right after oprun.py comes the name of the key: letters, numbers and _ only.", todo: ["For Claude the name is ANTHROPIC_API_KEY.", "Or let the page write the command for you."], act: { go: "tags", label: "Build the command here" } },
  { id: "nofile", kind: "stop", re: /^Stopped: there is no file at (.+)/, title: "That script is not there", what: "oprun looked in the folder you are in and in Documents.", todo: ["Type ls to see the files. Mind capital letters and the .py at the end.", "To bring a file in: in the Files app, move it to On My iPhone, a-Shell."], act: { go: "commands/op-find", label: "Find my scripts" } },
  { id: "ck-alone", kind: "stop", re: /^Stopped: claudekey\.py with nothing after it saves the key/, title: "That command would save the key", what: "oprun exists so that the key is not stored. claudekey without another word stores it, so the two do not go together.", todo: ["To test the copied key, use Test my key.", "To keep a key on the iPhone, run claudekey without oprun."], act: { href: "https://ryanhebert0511.github.io/h/claudekey/", label: "Open claudekey's page" } },
  { id: "ck-alone-2", kind: "info", re: /^If you want that, run: {2}python3 claudekey\.py|^If not, add a command after it, such as: {2}claudekey\.py test/, title: "Two ways to go on", what: "Run claudekey by itself to save the key, or add a word such as test to use it once.", todo: [] },
  { id: "ck-saved", kind: "stop", re: /^Stopped: claudekey\.py has a key saved on this phone, and uses that one instead\./, title: "claudekey already has its own key", what: "It would use the saved key and ignore the one you copied, so its test could say all is well about the wrong key.", todo: ["To test the copied key, use Test my key.", "To use the saved key, run claudekey without oprun."], act: { tag: "test", label: "Test my key" } },
  { id: "ck-saved-2", kind: "info", re: /^Run it without oprun\. To test the key you copied:/, title: "Two keys, one command", what: "claudekey always prefers the key it saved.", todo: [] },
  { id: "usage", kind: "warn", re: /^oprun [\d.]+: lend a key from 1Password to one Python script/, title: "oprun showed its help", what: "The command was not complete, or had an option this version of oprun does not know. Nothing was read or run.", todo: ["Update oprun, then tap again.", "Or compare your command with the examples it printed."], act: { tag: "install", label: "Update everything" } },
  { id: "started", kind: "info", re: /^oprun [\d.]+$/, title: "oprun has started", what: "The first line is always its version.", todo: [] },

  /* the installers */
  { id: "dl", kind: "info", re: /^(?:Downloading (?:oprun|claudekey) [\d.]+|Checking it) \.\.\.$|^Getting the Tackle Box installer\.\.\.$|^Checking it\. If the next line does not say Installed/, title: "The installer is working", what: "It gets the files, then checks them against their fingerprints.", todo: ["Keep a-Shell open until it is done."] },
  { id: "dl-failed", kind: "stop", re: /^The download failed(?:, so nothing was changed)?\.|^Couldn't download it\. Check the connection/, title: "The download did not arrive", what: "a-Shell could not reach this site, or the connection dropped halfway.", todo: ["Open any website in Safari to see if the internet works, then tap Install again.", "Turn a VPN or ad blocker off for a minute."], act: { tag: "install", label: "Install again" } },
  { id: "dl-old", kind: "info", re: /^Couldn't download it; using the copy already here\./, title: "An older installer is used", what: "The newest one could not be downloaded, so the one from last time does the work. The tools themselves still come fresh.", todo: [] },
  { id: "dl-again", kind: "info", re: /^Check the internet connection, then paste the line again\.|^then paste the install line again\.|^This often means the site was updated a moment ago|^Open one of them and paste the line there\.|^Nothing was changed\. Tap the same button again/, title: "Try the install again", what: "Nothing on your iPhone was changed by the failed try.", todo: [] },
  { id: "missing", kind: "stop", re: /^The download is missing\. Paste the install line again\.|^Could not read the download\. Tap the same button again\./, title: "The downloaded file disappeared", what: "It was there a moment ago. Two installs at the same time can cause this.", todo: ["Run one install at a time. Tap Install again."], act: { tag: "install", label: "Install again" } },
  { id: "mismatch", kind: "stop", re: /^The download does not match (?:its fingerprint, so it was thrown away|this page yet)/, title: "The file was not the expected one", what: "The site was probably updated a minute ago and half of it is still the old version. The file was not used.", todo: ["Wait ten minutes, then tap Install again.", "If it happens again an hour later, do not install. Compare the files on the Proof page."], act: { go: "proof", label: "Compare the files" } },
  { id: "not-placed", kind: "stop", re: /^The new oprun was not put in place: /, title: "The new version failed its trial run", what: "It downloaded correctly but would not start on this a-Shell, so it was not installed.", todo: ["Update a-Shell in the App Store, open it once, then tap Install again."], act: { tag: "install", label: "Install again" } },
  { id: "not-written", kind: "stop", re: /^Could not write |^Can't write in /, title: "a-Shell could not save the file", what: "The iPhone may be out of space, or there is a folder with that name.", todo: ["Look at Settings, General, iPhone Storage.", "Then tap Install again."], act: { tag: "install", label: "Install again" } },
  { id: "kept", kind: "info", re: /^The copy you already had is untouched\.|^Nothing was installed\./, title: "What the installer left behind", what: "A failed install never damages what was there before.", todo: [] },
  { id: "next-steps", kind: "info", re: /^Test a key\. Copy it in 1Password, then tap its tag|^Run a script with a key, without saving the key:|^ {2}python3 \S+oprun\.py /, title: "What to do next", what: "The installer prints the two commands you need most. The page has a tag for each.", todo: [] },
  { id: "others-start", kind: "info", re: /^Installing (?:your )?\d+ (?:sets of )?tools\./, title: "The tools are on their way", what: "oprun, claudekey, ictrl-ocr, OCR Plus, Reply Desk, siri_find and Deal Desk. Each one is tested, so this takes a few minutes.", todo: ["Keep a-Shell open."] },
  { id: "others-step", kind: "info", re: /^\d of \d {2}\S.*: |^ {8}(?:downloading|installing and testing)\.\.\.$/, title: "One tool after the other", what: "The first number counts up. Each set is downloaded, installed and tested before the next one starts.", todo: [] },
  { id: "others-ok", kind: "info", re: /^ {8}OK(?:, version [\d., ]+)?, tested in \d+ s\./, title: "This one is in", what: "It passed its own test on your iPhone. The words after Type are the command that starts it.", todo: [] },
  { id: "old-ashell", kind: "stop", re: /This a-Shell(?: mini)? has no ocr command yet/, title: "a-Shell is too old for the picture reader", what: "Reading text in pictures needs a-Shell 2.4.1 or newer, or a-Shell mini 2.5.0 or newer. The other tools do not mind.", todo: ["Update a-Shell in the App Store and open it once.", "Then tap Install everything again."], act: { href: SHELL_STORE, label: "Open a-Shell in the App Store" } },
  { id: "old-ashell-2", kind: "info", re: /\(a-Shell 2\.4\.1, a-Shell mini 2\.5\.0 or later\), then try again\./, title: "Which a-Shell is new enough", what: "a-Shell 2.4.1 or newer, or a-Shell mini 2.5.0 or newer.", todo: [] },
  { id: "others-some", kind: "stop", re: /^(?:DONE: )?(\d) of (\d) installed and tested\./, title: "Some tools are in and some are not", what: "The lines that start with PROBLEM say which. Everything else is ready to use.", todo: ["Tap Install everything again.", "If the same tool fails twice, tap Copy a report on this page and paste it into your Claude chat."], act: { tag: "install", label: "Install everything again" } },
  { id: "others-some-2", kind: "info", re: /^(?:What says OK is ready to use\. )?Run the install again for the rest\.|^The whole log: Files > a-Shell > /, title: "What is in, stays in", what: "Every tool that says OK can be used right away. The full log is in the Files app, in a-Shell's folder.", todo: [] },
  { id: "others-problem", kind: "warn", re: /^[\s|]*PROBLEM[.: ] *(.+)|^INSTALL ALL: .*PROBLEM/, title: "One of the tools reported a problem", what: "The lines under PROBLEM are that tool's own explanation.", todo: ["Tap Install everything again.", "If it stays, copy the text from a-Shell and paste it into your Claude chat."] },
  { id: "others-why", kind: "info", re: /^ {8}\| /, title: "That tool's own words", what: "The installer passes on what the tool said when it had trouble.", todo: [] },
  { id: "no-documents", kind: "stop", re: /^Can't find .+\. Run this in a-Shell\./, title: "The line was run outside a-Shell", what: "The tools go into a-Shell's own Documents folder, and there is none here.", todo: ["Open a-Shell on the iPhone and paste the line there."] },
  { id: "wrong-app", kind: "stop", re: /^This runs in a-Shell or a-Shell mini/, title: "The line was pasted somewhere else", what: "The install line works in a-Shell on the iPhone, not in another terminal.", todo: ["Open a-Shell and paste it there."], act: { href: SHELL_STORE, label: "Get a-Shell" } },

  /* a-Shell and Python themselves */
  { id: "no-oprun", kind: "stop", re: /can't open file '?[^']*oprun\.py'?: \[Errno 2\]/, title: "oprun is not on this iPhone yet", what: "Python looked for oprun.py in the folder you are in and did not find it. It was never installed, or a-Shell is in another folder.", todo: ["Install it with one tap.", "Or, if it is installed, use the full name: ~/Documents/oprun.py"], act: { tag: "install", label: "Install" } },
  { id: "no-script", kind: "stop", re: /can't open file '?([^']*)'?: \[Errno 2\]/, title: "Python did not find that file", what: "The name is misspelled, or the file is in another folder.", todo: ["Type cd to go back to Documents, then ls to see your files.", "Mind capital letters and the .py at the end."] },
  { id: "no-command", kind: "stop", re: /^(\S+): command not found/, title: "a-Shell does not know that command", what: "It is misspelled, or it belongs to a tool that is not installed.", todo: ["desk, siri, mytools, ocrplus and ictrl-ocr come with Install everything.", "Python scripts need python3 in front."], act: { tag: "install", label: "Install everything" } },
  { id: "not-a-shell", kind: "stop", re: /^Not an actual shell\. sh is provided/, title: "This a-Shell cannot run the install line", what: "In older versions, sh does not read a script that is handed to it.", todo: ["Update a-Shell in the App Store, open it once, then tap Install again.", "Or fetch oprun by itself: curl -fsSL https://ryanhebert0511.github.io/h/oprun/oprun.py -o ~/Documents/oprun.py"], act: { href: "https://apps.apple.com/app/id1473805438", label: "Open a-Shell in the App Store" } },
  { id: "sh-busy", kind: "stop", re: /^Sorry, you cannot run sh while another sh command is running/, title: "Another install is still running", what: "a-Shell runs one of these at a time.", todo: ["Wait until the other one is done, or close a-Shell fully and open it again."] },
  { id: "too-many", kind: "stop", re: /^Too many instances of this command are already running/, title: "a-Shell has no Python left to give", what: "Only a few Python programs can run at once, and one that is waiting for input still counts.", todo: ["Close a-Shell fully (swipe it up in the app switcher) and open it again."] },
  { id: "curl-dns", kind: "stop", re: /curl: \((?:5|6|7)\)/, title: "The site could not be found", what: "The iPhone is offline, or something blocks the address.", todo: ["Open this page in Safari with Wi-Fi off, then try again.", "Turn a VPN, ad blocker or iCloud Private Relay off for a minute."] },
  { id: "curl-slow", kind: "stop", re: /curl: \((?:18|28|52|55|56)\)/, title: "The connection was too slow or was cut off", what: "The download did not finish.", todo: ["Move closer to the router or use cellular, then try again."] },
  { id: "curl-tls", kind: "stop", re: /curl: \((?:35|51|58|60|77)\)|CERTIFICATE_VERIFY_FAILED|unable to get local issuer certificate/, title: "The secure connection could not be checked", what: "a-Shell carries its own list of trusted certificates. An old list, a Wi-Fi sign-in page or a filter can cause this.", todo: ["Update a-Shell in the App Store: recent versions renewed that list.", "Look at the date and time in Settings, General.", "Try cellular instead of Wi-Fi."] },
  { id: "curl-404", kind: "stop", re: /curl: \(22\).*?(\d{3})?/, title: "The site answered, but not with the file", what: "The address may have a typo, or the site is being updated right now.", todo: ["Copy the line from this page again instead of typing it.", "Wait ten minutes, then try again."] },
  { id: "no-module", kind: "stop", re: /No module named '?([\w.]+)'?/, title: "Your script needs a package that is not there", what: "Python on the iPhone has only part of what a computer has.", todo: ["Try pip install and the name in the message.", "Packages with compiled parts cannot be added on iPhone. The anthropic package is one: it needs jiter. Scripts can call Claude with Python's own urllib instead."] },
  { id: "no-env", kind: "stop", re: /KeyError: '([A-Z][A-Z0-9_]*)'/, title: "The script did not get its key", what: "It looks for a key under that name and found nothing. It was probably started without oprun, or under another name.", todo: ["Start it with oprun and the exact name from the message."], act: { go: "tags", label: "Make a tag for it" } },
  { id: "api-key", kind: "stop", re: /authentication_error|invalid x-api-key|API key is invalid/i, title: "The key was refused inside your script", what: "The script reached the server, and the server did not accept the key.", todo: ["Test the key by itself first."], act: { tag: "test", label: "Test my key" } },
  { id: "api-credit", kind: "stop", re: /credit balance is too low|billing_error/i, title: "The account is out of credit", what: "The key is fine. API use is paid separately from a Claude subscription.", todo: ["Add credit on Claude's billing page."], act: { href: "https://platform.claude.com/settings/billing", label: "Open Claude's billing page" } },
  { id: "api-busy", kind: "stop", re: /rate_limit_error|overloaded_error|\b(?:429|529)\b/, title: "Claude is busy, or a limit was reached", what: "429 means too many requests or a spending limit. 529 means Claude is very busy.", todo: ["Wait a few minutes and run the script again.", "Look at the limits page if it keeps happening."], act: { href: "https://platform.claude.com/settings/limits", label: "Open Claude's limits page" } },
  { id: "no-cd", kind: "stop", re: /^cd: .*: no such file or directory/, title: "That folder is not there", what: "The name is misspelled, or it is inside another folder.", todo: ["Type cd alone to go back to Documents, then ls."] },
  { id: "not-permitted", kind: "stop", re: /Operation not permitted|Permission denied/i, title: "a-Shell may not write there", what: "On iPhone an app can change only its own folder and folders you opened for it.", todo: ["Type cd to go back to Documents.", "For another folder: type pickFolder and choose it."] },
  { id: "exception", kind: "stop", re: /^Command \S+ was interrupted because it triggered a system exception/, title: "a-Shell caught a crash", what: "The command broke inside a-Shell itself.", todo: ["Close a-Shell fully, open it, and try once more.", "If it happens again, update a-Shell in the App Store."] },
  { id: "traceback", kind: "stop", re: /^(\w*(?:Error|Exception)): ?(.*)$/, title: "Your script stopped with an error", what: "The last line of the report names the problem. The lines above it show where in the script it happened.", todo: ["If the line does not make sense to you, paste the whole report into your Claude chat. This page covers keys, so copy the text from the box above."] },
  { id: "claudekey", kind: "info", re: /^claudekey [\d.]+\b/, title: "This comes from claudekey", what: "claudekey has its own page that explains every line it prints.", todo: [], act: { href: "https://ryanhebert0511.github.io/h/claudekey/", label: "Open claudekey's page" } }
];

/* Commands of the seven tools, of mytools and of a-Shell itself. {word} is a blank to fill in. tag is a shorter name for a tag.
   first is a line that runs before it. key says which key to copy first. */
var STARTERS = "https://ryanhebert0511.github.io/h/oprun/starters/";
function starter(id, name, file, key, about) {
  return { id: id, name: name, line: "python3 ~/Documents/oprun.py " + key + " ~/Documents/" + file, first: "curl -fsSL " + STARTERS + file + " -o ~/Documents/" + file, about: about, key: key };
}
var LIBRARY = [
  { group: "A key from 1Password, not saved", from: "oprun", items: [
    { id: "op-test", name: "Test my key", line: "python3 ~/Documents/oprun.py --test", about: "Sees whose key it is and asks that company whether it works. Free.", key: "any" },
    { id: "op-claude", name: "Test my Claude key", line: "python3 ~/Documents/oprun.py --test ANTHROPIC_API_KEY", about: "The same, and it stops if the copied key is not Claude's.", key: "ANTHROPIC_API_KEY" },
    { id: "op-other", name: "Test another company's key", tag: "Test that key", line: "python3 ~/Documents/oprun.py --test {name}", blanks: { name: { label: "The key's name", start: "OPENAI_API_KEY", kind: "key" } }, about: "For keys that do not show whose they are, such as Mistral's. The names are under Key care.", key: "any" },
    { id: "op-check", name: "Check the copied text", tag: "Check the key", line: "python3 ~/Documents/oprun.py --check ANTHROPIC_API_KEY", about: "Looks at the shape of the copied key. Works offline.", key: "ANTHROPIC_API_KEY" },
    { id: "op-hand", name: "Test a key pasted by hand", tag: "Test a pasted key", line: "python3 ~/Documents/oprun.py --paste --test", about: "For when iPhone will not share the clipboard. The screen is cleared after you paste.", key: "any" },
    { id: "op-ask", name: "Talk with Claude", tag: "Ask Claude", line: "python3 ~/Documents/oprun.py --ask", about: "Type a question, and go on as long as you like. Paid from your API credit.", key: "ANTHROPIC_API_KEY" },
    { id: "op-file", name: "Ask Claude about a file", tag: "Ask about a file", line: "python3 ~/Documents/oprun.py --file {file}", blanks: { file: { label: "File name", start: "letter.pdf", kind: "file" } }, about: "A text, PDF or picture in a-Shell's Documents. It sums it up, then you can ask more.", key: "ANTHROPIC_API_KEY" },
    { id: "op-models", name: "Which Claude models can I use?", tag: "My Claude models", line: "python3 ~/Documents/oprun.py --models", about: "The list for the key you copied. Free.", key: "ANTHROPIC_API_KEY" },
    { id: "op-find", name: "Find my scripts", line: "python3 ~/Documents/oprun.py --find", about: "Which Python files are in a-Shell, and which key each one wants. The list comes back to this page." },
    { id: "op-save", name: "Save copied code as a script", tag: "Save copied code", line: "python3 ~/Documents/oprun.py --save {name}", blanks: { name: { label: "A name for it", start: "myscript.py", kind: "script" } }, about: "Copy a script in your Claude chat first. Checked before it is saved, and an older one is kept." },
    { id: "op-tools", name: "What is installed?", line: "python3 ~/Documents/oprun.py --tools", about: "Names all seven tools with their versions, and tells this page." },
    { id: "op-all", name: "Update everything", line: "curl -fsSL https://ryanhebert0511.github.io/h/tackle/install.sh | sh", about: "Gets the newest of all seven tools and tests each one. The same as the red Install tag." },
    { id: "op-self", name: "Check oprun itself", tag: "Check oprun", line: "python3 ~/Documents/oprun.py --selftest", about: "Tries the parts that differ from phone to phone. No key, no internet." },
    { id: "op-help", name: "oprun's own help", line: "python3 ~/Documents/oprun.py --help", about: "Prints how oprun is used." }] },
  { group: "Ready-made scripts", from: "oprun", items: [
    starter("st-ask", "Ask Claude one question", "ask.py", "ANTHROPIC_API_KEY", "Type it, and watch the answer appear."),
    starter("st-sumup", "Sum up a text file", "sumup.py", "ANTHROPIC_API_KEY", "Pick one of the .txt or .md files in a-Shell. The summary is saved next to it."),
    starter("st-reply", "Write a reply", "reply.py", "ANTHROPIC_API_KEY", "Paste a message you got and say what you want to get across. Three replies to pick from."),
    starter("st-email", "Send one email", "email.py", "RESEND_API_KEY", "With a key from Resend. Shows the whole email and asks before it sends."),
    starter("st-repos", "List my GitHub projects", "repos.py", "GITHUB_TOKEN", "The latest changes first.")] },
  { group: "Your key, saved on the iPhone", from: "claudekey", items: [
    { id: "ck-setup", name: "Save a key in a-Shell", tag: "Save my key", line: "python3 ~/Documents/claudekey.py", about: "Takes the copied key, checks it, and keeps it on this iPhone.", key: "ANTHROPIC_API_KEY" },
    { id: "ck-check", name: "Is the setup all right?", tag: "Check the setup", line: "python3 ~/Documents/claudekey.py check", about: "A report on the saved key and the tools around it." },
    { id: "ck-test", name: "Send Claude one tiny message", tag: "One tiny message", line: "python3 ~/Documents/claudekey.py test", about: "Uses the saved key. Costs a fraction of a cent." },
    { id: "ck-latest", name: "Read my newest picture", tag: "Claude reads it", line: "python3 ~/Documents/claudekey.py read --latest", about: "Claude reads the text in the newest picture in a-Shell's folder. Paid from your API credit." },
    { id: "ck-chat", name: "Read a chat and draft replies", tag: "Draft replies", line: "python3 ~/Documents/claudekey.py read --latest --chat --drafts", about: "Who said what, and three drafts to pick from. Nothing is sent for you." },
    { id: "ck-page", name: "Read a chat as a page", tag: "Chat as a page", line: "python3 ~/Documents/claudekey.py read --latest --chat --drafts --page", about: "The same with chat bubbles and copy buttons, inside a-Shell." },
    { id: "ck-new", name: "Read everything new", line: "python3 ~/Documents/claudekey.py read --new", about: "Every picture saved since the last time." },
    { id: "ck-pdf", name: "Read a PDF or one picture", tag: "Claude reads a file", line: "python3 ~/Documents/claudekey.py read {file}", blanks: { file: { label: "File name", start: "letter.pdf", kind: "file" } }, about: "A file in a-Shell's Documents." },
    { id: "ck-tone", name: "How my drafts should sound", tag: "My tone", line: "python3 ~/Documents/claudekey.py tone {words}", blanks: { words: { label: "In a few words", start: "short, warm", kind: "word" } }, about: "Every draft follows it from now on." },
    { id: "ck-usage", name: "Paid requests this month", line: "python3 ~/Documents/claudekey.py usage", about: "How many times claudekey asked Claude." },
    { id: "ck-cap", name: "Stop after so many requests", tag: "Set a limit", line: "python3 ~/Documents/claudekey.py cap {number}", blanks: { number: { label: "Requests a month", start: "100", kind: "number" } }, about: "A limit claudekey keeps by itself." },
    { id: "ck-keys", name: "Which keys are saved?", line: "python3 ~/Documents/claudekey.py keys", about: "Their names, never the keys." },
    { id: "ck-self", name: "Practice run", line: "python3 ~/Documents/claudekey.py selftest", about: "Tests claudekey without a key or internet." },
    { id: "ck-forget", name: "Take the saved key off this iPhone", tag: "Forget the saved key", line: "python3 ~/Documents/claudekey.py forget", about: "Removes the key claudekey saved. The key itself keeps working elsewhere.", careful: true }] },
  { group: "Text in pictures", from: "ictrl-ocr", items: [
    { id: "ocr-last", name: "Read the newest picture", tag: "Read a picture", line: "ictrl-ocr last", about: "Read on the iPhone itself, free. Save the picture to a-Shell first." },
    { id: "ocr-total", name: "The total and the dates", tag: "Total and dates", line: "ictrl-ocr last --total --dates", about: "Just the numbers you need from a bill." },
    { id: "ocr-file", name: "Read one file", line: "ictrl-ocr {file}", blanks: { file: { label: "File name", start: "photo.png", kind: "file" } }, about: "A picture or a PDF in a-Shell's Documents." },
    { id: "ocr-blackout", name: "Cover private details", tag: "Cover details", line: "ictrl-ocr blackout {file}", blanks: { file: { label: "File name", start: "letter.png", kind: "file" } }, about: "Makes a copy with the private lines covered." },
    { id: "ocr-search", name: "Find a word in all I have read", tag: "Find in my pictures", line: "ictrl-ocr search {word}", blanks: { word: { label: "Word", start: "rent", kind: "word" } }, about: "Searches every picture read before." },
    { id: "ocr-coming", name: "Every due date", tag: "Due dates", line: "ictrl-ocr coming", about: "From everything it has read." },
    { id: "ocr-test", name: "Test the reader", line: "ictrl-ocr test", about: "Proves that it works on this iPhone." }] },
  { group: "Chats", from: "OCR Plus", items: [
    { id: "plus-run", name: "Read my screenshots", line: "ocrplus", about: "Reads what is in a-Shell, ocrplus, shots." },
    { id: "plus-photos", name: "Read straight from Photos", tag: "Read from Photos", line: "ocrplus --photos", about: "The screenshots you let a-Shell see." },
    { id: "plus-waiting", name: "Who is waiting on me?", tag: "Who waits on me?", line: "ocrplus --waiting", about: "Oldest first." },
    { id: "plus-timeline", name: "One timeline for each person", tag: "Timelines", line: "ocrplus --timeline", about: "Across all your chat apps." },
    { id: "plus-remind", name: "Remind me about old chats", tag: "Remind me", line: "ocrplus --remind {days}", blanks: { days: { label: "Days without an answer", start: "2", kind: "number" } }, about: "Makes a calendar reminder." }] },
  { group: "Who to answer first", from: "Reply Desk", items: [
    { id: "desk-photos", name: "Read my chats, then sort them", tag: "Read my chats", line: "desk photos", about: "Reads the screenshots and says who is waiting on you. Do this one first." },
    { id: "desk-next", name: "Which chat comes first?", tag: "Who comes first?", line: "desk next", about: "One name, and why." },
    { id: "desk-board", name: "Every chat and its next step", tag: "Every chat", line: "desk board", about: "Where each one stands." },
    { id: "desk-plans", name: "Days we talked about", tag: "Our plans", line: "desk plans", about: "Dates and times from your chats, in one list." },
    { id: "desk-stats", name: "Who writes when?", line: "desk stats", about: "And how fast each side answers." },
    { id: "desk-find", name: "Find a word in my chats", line: "desk find {word}", blanks: { word: { label: "Word", start: "Friday", kind: "word" } }, about: "Every line that holds it." },
    { id: "desk-opener", name: "First lines to send", tag: "First lines", line: "desk opener {about}", blanks: { about: { label: "What the profile shows", start: "two dogs", kind: "word" } }, about: "Short openers, 50 characters or less. You pick and send." },
    { id: "desk-card", name: "Make a contact card", tag: "Contact card", line: "desk card {name} {app} {number}", blanks: { name: { label: "Name", start: "Anna", kind: "word" }, app: { label: "Where you met", start: "Hinge", kind: "word" }, number: { label: "Phone number", start: "225-555-0100", kind: "word" } }, about: "A card you tap to add to Contacts, with the app in the name." },
    { id: "desk-facebook", name: "Read a Facebook download", tag: "Facebook download", line: "desk facebook {file}", blanks: { file: { label: "File name", start: "facebook.zip", kind: "file" } }, about: "Says who is waiting, from the download Facebook gives you." },
    { id: "desk-help", name: "What Reply Desk can do", line: "desk", about: "Its versions and every command." },
    { id: "desk-test", name: "Test Reply Desk", line: "desk test", about: "Runs all its built-in checks." },
    { id: "desk-undo", name: "Back to the version before", tag: "Undo the update", line: "desk undo", about: "If a new Reply Desk is worse than the old one.", careful: true }] },
  { group: "An old talk with Siri", from: "siri_find", items: [
    { id: "siri-ask", name: "Find something Siri said", tag: "Old Siri talks", line: "siri --ask", about: "Asks for the words, then searches the files in a-Shell." },
    { id: "siri-plain", name: "Ask in my own words", tag: "Ask Siri talks", line: "siri --plain {question}", blanks: { question: { label: "What are you looking for?", start: "the talk about moving", kind: "word" } }, about: "Finds other forms of the words too." },
    { id: "siri-last", name: "What did the last search find?", tag: "Last search again", line: "siri --last", about: "Says it again without searching." },
    { id: "siri-doctor", name: "What can be searched here?", tag: "What can I search?", line: "siri --doctor", about: "Lists what it can read, and how to bring in more." }] },
  { group: "Deals", from: "Deal Desk", items: [
    { id: "deal-now", name: "What was posted today?", tag: "New deals", line: "python3 ~/Documents/dealdesk.py now", about: "Today's deals, newest first, read from the web as you ask." },
    { id: "deal-words", name: "Search the deals", tag: "Find a deal", line: "python3 ~/Documents/dealdesk.py deals {word}", blanks: { word: { label: "What do you want?", start: "tv", kind: "word" } }, about: "The saved list, with prices and links. It works without a connection." },
    { id: "deal-clear", name: "Clearance by store", tag: "Clearance", line: "python3 ~/Documents/dealdesk.py clearance", about: "How far each store has marked things down, and when it goes lower." },
    { id: "deal-stores", name: "Which stores are open now?", tag: "Open stores", line: "python3 ~/Documents/dealdesk.py stores", about: "Hours by your iPhone's clock." },
    { id: "deal-off", name: "What is the price after two discounts?", tag: "Two discounts", line: "python3 ~/Documents/dealdesk.py off {price} {first} {second}", blanks: { price: { label: "Price", start: "100", kind: "number" }, first: { label: "First discount in percent", start: "20", kind: "number" }, second: { label: "Second discount in percent", start: "10", kind: "number" } }, about: "Percents come off one after the other, not added up." },
    { id: "deal-update", name: "Get the newest deals", line: "python3 ~/Documents/dealdesk.py update", about: "Fetches a new Deal Desk with a fresh list." },
    { id: "deal-cart", name: "Price out my Amazon cart", tag: "My cart", line: "python3 ~/Documents/dealdesk.py cart {file}", blanks: { file: { label: "File name", start: "cart.webarchive", kind: "file" } }, about: "In Safari, open the cart, tap Share, Options, Web Archive, and save it to a-Shell." }] },
  { group: "All tools together", from: "mytools", items: [
    { id: "my-status", name: "What is installed, what is newer?", tag: "What is newer?", line: "mytools status", about: "Compares claudekey, ictrl-ocr and OCR Plus with this site, and says what is newer." },
    { id: "my-all", name: "Update from inside a-Shell", tag: "Update inside", line: "desk all", about: "The same as Update everything, for when you are in a-Shell already." },
    { id: "my-update", name: "Update the key and picture tools", tag: "Update three tools", line: "mytools", about: "claudekey, ictrl-ocr and OCR Plus, each one tested." },
    { id: "my-report", name: "The last result again", line: "mytools report", about: "Shows it and copies it, ready to paste into a Claude chat." },
    { id: "my-help", name: "What mytools can do", line: "mytools help", about: "One page of commands." },
    { id: "my-remove", name: "Take the tools off", line: "mytools remove", about: "First shows what would go. Nothing is removed until you add --yes yourself.", careful: true }] },
  { group: "Finding your way in a-Shell", from: "a-Shell", items: [
    { id: "sh-ls", name: "Show my files", line: "ls", about: "The files in the folder you are in." },
    { id: "sh-cd", name: "Go back to Documents", line: "cd", about: "The folder a-Shell starts in." },
    { id: "sh-pwd", name: "Where am I?", line: "pwd", about: "Prints the folder you are in." },
    { id: "sh-clear", name: "Clear the screen", line: "clear", about: "Also takes the text out of what a-Shell saves." },
    { id: "sh-pick", name: "Open another folder", line: "pickFolder", about: "Choose a folder in Files, iCloud Drive included." },
    { id: "sh-pip", name: "Add a Python package", line: "pip install {package}", blanks: { package: { label: "Package", start: "requests", kind: "word" } }, about: "Only packages without compiled parts work on iPhone." },
    { id: "sh-version", name: "Which Python is this?", line: "python3 --version", about: "Good to know when you ask for help." },
    { id: "sh-help", name: "a-Shell's own help", line: "help", about: "What a-Shell can do." }] }
];

/* Practice: situations to try. clip is what was copied, one entry for each time the person copies again. claude is what the
   key's company answers: [status, body] */
var PRACTICE_KEY = "sk-ant-practice-not-a-real-key-0000000000000000";
var YES = [200, { data: [] }];
var SCENES = [
  { id: "fine", name: "Everything goes right", about: "You copied the key in 1Password, then tapped Test my key.", run: "python3 oprun.py --test", clip: [PRACTICE_KEY], claude: YES },
  { id: "command", name: "I copied the command", about: "You pasted the command, so the command is on the clipboard and not the key.", run: "python3 oprun.py --test ANTHROPIC_API_KEY", clip: ["python3 oprun.py --test ANTHROPIC_API_KEY", PRACTICE_KEY], claude: YES },
  { id: "deny", name: "I tapped Don't Allow", about: "iPhone asks before a-Shell may read the clipboard. Tap Don't Allow Paste the first time and see what happens.", run: "python3 oprun.py --test", clip: [PRACTICE_KEY], claude: YES, ask: "deny" },
  { id: "script", name: "Run my own script", about: "hello.py is a tiny script that uses the key and says how long it is.", run: "python3 oprun.py ANTHROPIC_API_KEY hello.py", clip: [PRACTICE_KEY], claude: YES },
  { id: "half", name: "Half the key is missing", about: "The copied key stops too early.", run: "python3 oprun.py --test ANTHROPIC_API_KEY", clip: ["sk-ant-practice-not", PRACTICE_KEY], claude: YES },
  { id: "company", name: "A key from another company", about: "A GitHub key was copied, and the command asks for Claude's.", run: "python3 oprun.py --test ANTHROPIC_API_KEY", clip: ["ghp_practice0not0a0real0key00000000000000", PRACTICE_KEY], claude: YES },
  { id: "admin", name: "The wrong kind of key", about: "An Admin key was copied by mistake.", run: "python3 oprun.py --test ANTHROPIC_API_KEY", clip: ["sk-ant-admin-practice-not-a-real-key-000000000000", PRACTICE_KEY], claude: YES },
  { id: "refused", name: "The key is refused", about: "The key looks right but was deleted on Claude's key page.", run: "python3 oprun.py --test", clip: [PRACTICE_KEY], claude: [401, { error: { type: "authentication_error" } }] },
  { id: "offline", name: "No internet", about: "The Wi-Fi has a sign-in page, so nobody can be reached.", run: "python3 oprun.py --test", clip: [PRACTICE_KEY], claude: [null, null] },
  { id: "other", name: "A key oprun does not know", about: "MY_TOKEN belongs to no company oprun knows. It works with your script all the same.", run: "python3 oprun.py MY_TOKEN hello.py", clip: ["practice-token-0000"], claude: YES },
  { id: "hand", name: "Paste it by hand", about: "With --paste nothing is read from the clipboard. Tap Paste, then return, and watch the screen clear.", run: "python3 oprun.py --paste --test", clip: [PRACTICE_KEY], claude: YES },
  { id: "missing", name: "The script is not there", about: "The name has a typo.", run: "python3 oprun.py ANTHROPIC_API_KEY helo.py", clip: [PRACTICE_KEY], claude: YES },
  { id: "leak", name: "The key in the command", about: "What oprun does when somebody writes the key itself in the command.", run: "python3 oprun.py --test " + PRACTICE_KEY, clip: [PRACTICE_KEY], claude: YES },
  { id: "tools", name: "What is installed?", about: "The question this page asks a-Shell after every install.", run: "python3 oprun.py --tools", clip: [PRACTICE_KEY], claude: YES }
];

var FAQ = [
  ["Do I need Developer Mode, or a jailbreak?", "No. a-Shell is a normal app from the App Store, and everything here runs inside it. Developer Mode can stay on or off."],
  ["Does it work on the iOS 27.4 beta?", "It should. Apple's notes for the beta list one change, about websites that leave out part of their certificate, and nothing about copying, pasting or opening apps. It has not been tried on an iPhone yet, so if something acts up, paste what a-Shell says into Fix it."],
  ["Is my key safe on this page?", "The page never asks for a key and has no box for one. If you paste a-Shell's text into Fix it and a key is in there, it is covered at once. Nothing you type here leaves your iPhone."],
  ["What does it cost?", "All seven tools, a-Shell and this page are free. Test my key is free too. Whatever asks Claude for an answer is paid from your API credit: Talk with Claude, claudekey's reading, and your own scripts."],
  ["Does my Claude subscription cover it?", "No. Keys from Claude's developer console are paid from API credit, which is separate from a Claude plan."],
  ["How long does Install everything take?", "A few minutes, because each tool is tested after it is installed. Keep a-Shell open. If one of them has a problem, the others are installed all the same."],
  ["Why do I have to copy the key every time?", "Because oprun does not keep it anywhere. That is the point of it. If you would rather save the key on the iPhone once, use claudekey."],
  ["How does my script get the key?", "Under its name, in memory. In Python that is `os.environ[\"ANTHROPIC_API_KEY\"]`. Claude's own Python library looks there by itself, so a script that uses it needs no change."],
  ["My script says there is no module named anthropic.", "Start it with oprun. Claude's library needs parts that iPhone cannot run, so oprun brings a small replacement for the scripts it starts."],
  ["Which keys can be tested?", "Those of " + FACTS.services.length + " companies, Claude, OpenAI, Google, GitHub and Resend among them. The list is under Key care. Any other key works with your scripts, it just cannot be tested."],
  ["Can I use a-Shell mini?", "Yes. It opens the same links and has Python."],
  ["iPhone asks to allow the paste every time. Can that stop?", "After it has asked once: Settings, Apps, a-Shell, Paste from Other Apps, Allow. Then a-Shell may read whatever you copy, without asking. Ask is the safer choice."],
  ["Nothing happens when I tap a tag.", "Another command may still be running in a-Shell. Type q or press return there. If a-Shell does not open at all, install it from the App Store, or open this page in Safari instead of inside another app."],
  ["The answer does not show up on my Home Screen copy.", "a-Shell cannot open that copy, so it leaves the answer on the clipboard. Go back to Key Desk and tap Bring in the result, then Paste."],
  ["Can I see the code?", "Yes, all of it. The Proof page shows oprun line by line, checks the files on the site against their fingerprints, and links to every tool."],
  ["How do I update?", "Tap the Install tag again. It gets the newest version of each tool and tests it. The page tells you when there is something newer."],
  ["How is this different from the Tackle Box and the other pages?", "It is the same install. This page adds a desk in front of all of them: one place for every command, your own tags, and the answers. Each tool keeps its own page, and there is a link to it under Tools."],
  ["How do I remove everything?", "In a-Shell: `rm ~/Documents/oprun.py` takes oprun off, and `mytools remove`, `desk remove` and `siri --uninstall` do the same for most of the others. Each says first what it would take. To clear this page's own notes: Settings here, Erase."]
];

/* Texts to try in Fix it: [name, what a-Shell showed] */
var SAMPLES = [
  ["No such file", "[Documents]$ python3 oprun.py --check ANTHROPIC_API_KEY\npython3: can't open file '/private/var/mobile/Containers/Data/Application/57E9/Documents/oprun.py': [Errno 2] No such file or directory\n[Documents]$ "],
  ["Not allowed to paste", "oprun 3.1\nNo key yet: iOS did not allow the paste (tap Allow Paste when it asks).\nIf a-Shell restarts while you are away, just start oprun again.\nCopy the key in 1Password, come back, press return (q to stop): "],
  ["One tool is missing", "        PROBLEM: the download did not arrive.\n\nDONE: 4 of 5 installed and tested.\nWhat says OK is ready to use. Run the install again for the rest."],
  ["The key was refused", "oprun 3.1\nANTHROPIC_API_KEY looks right: 108 characters.\nAsking Claude ...\nThe key does not work: Claude refused it.\nCopy the whole key again, or make a new one at https://platform.claude.com/settings/keys"]
];

/* Stops on the walk through oprun.py: [text to find in the file, title, explanation]. A stop whose line is not in the newest oprun is left out. */
var TOUR = [
  ["def run_tool(*command):", "No time limits", "In a-Shell every command is part of the app. Stopping one the usual way could close a-Shell, so oprun waits as long as you need to answer Allow Paste."],
  ["def set_clipboard(text):", "Clears, then looks again", "It replaces the key on the clipboard and reads the clipboard once more to make sure. If the key is still there, it tells you."],
  ["class Result:", "What this page is told", "A word such as works or refused, the key's name, and the version numbers of the seven tools. The key is never part of it."],
  ["def problem_with(name, value):", "Is this a key at all?", "Twelve questions, asked before anything is run. None of the answers repeats what was copied."],
  ["def whose(value):", "Never a guess", "A key goes only to the company that can be told from the way it starts. If two could be meant, oprun asks for the name."],
  ["def fetch(service, value):", "The question to the company", "One address for each company, over a secure connection. It does not follow redirects, so the key cannot be passed on to another site."],
  ["def lend(name, value):", "Lent, then taken back", "The key is put where the script looks for it, in memory only. When the script has ended, the old value comes back."],
  ["def save_script(name, result):", "No key in a saved script", "Copied code is checked before it is saved: no key in it, and Python can read it from start to end. An older file is kept."]
];

/* The way of the key, step by step */
var JOURNEY = [
  ["In 1Password", "Locked behind Face ID or your account password.", "Only you."],
  ["On the clipboard", "From the moment you copy it until oprun has it, usually a few seconds.", "Any app you open can ask for it, and iPhone asks you first. With Handoff on, your other Apple devices nearby can paste it too."],
  ["In oprun", "Held in memory. The clipboard is overwritten at once.", "Only oprun."],
  ["In your script", "The script finds it under its name, in memory.", "The script you chose. It can do anything with the key, so run only scripts you trust."],
  ["On its way to the company", "Sent over a secure connection by Test my key or by your script.", "The company the key belongs to, such as Anthropic for Claude."],
  ["Gone", "When the script ends, oprun takes the key back and closes.", "Nobody. Copy it again next time."]
];
var KEPT = [
  ["The text on its screen", "oprun never prints the key. A key pasted by hand is wiped from the screen at once."],
  ["The commands you typed", "Commands hold the key's name only. If a key is typed there anyway, oprun stops and says to replace it."],
  ["The app's settings for programs", "Each program gets its own copy of those. The key is only in the copy oprun and your script use."]
];

var LEAK = [
  ["Delete the key", "On the company's key page, find the key and delete it. From that second it is worthless, wherever it ended up. The pages are listed below.", KEYPAGE, "Open Claude's key page"],
  ["Make a new one", "On the same page. Give it a name that says where it is used, such as iPhone.", "", ""],
  ["Save it in 1Password", "Edit the old item and put the new key over the old one, so there is only one left to copy.", "", ""],
  ["Test the new key", "Copy it, then tap Test my key.", "tag:test", "Test my key"],
  ["Look at the usage", "Anything you do not recognize since the leak? Set a monthly limit while you are there.", "https://platform.claude.com/settings/limits", "Open Claude's limits page"],
  ["Forget the old copies", "Chats, notes and screenshots with the old key are harmless now. Delete them so nobody wonders.", "", ""]
];

var ONEPASSWORD = [
  { title: "Save a key", steps: ["On Claude's key page, make a key and copy it. It is shown once.", "In 1Password, make a new item of the type API Credential.", "Paste the key into the credential field. Give the item a clear name, such as Claude key iPhone.", "Save. Then copy the key from 1Password and tap Test my key, so you know the saved copy is whole."], link: ["https://support.1password.com/item-categories/", "1Password: item types"] },
  { title: "Get to it in one tap", steps: ["Open the item.", "Touch and hold the key field, then tap Pin to Home.", "From now on: open 1Password, tap Home, tap the key. It is copied."], link: ["https://support.1password.com/copy-passwords/", "1Password: copy and pin"] },
  { title: "Let 1Password clear the clipboard too", steps: ["Tap the icon for your account at the top left, then Settings, Security.", "Leave Clear Clipboard on. 1Password then removes what you copied after 90 seconds, even if you never used it."], link: ["https://support.1password.com/copy-passwords/", "1Password: clear the clipboard"] },
  { title: "Keep copies off your other devices", steps: ["With Handoff on, something you copy on the iPhone can be pasted on your Mac or iPad nearby for a short time.", "To stop that: Settings, General, AirPlay & Continuity, and turn Handoff off. It also stops other Handoff features."], link: ["https://support.apple.com/102430", "Apple: Universal Clipboard"] }
];

var SHORTCUTS = [
  { title: "Make the shortcut", steps: ["Tap Copy the link next to one of your tags below.", "Open the Shortcuts app and tap +.", "Add the action Open URLs and paste the link into it.", "Name it, for example Test my key, and tap Done."] },
  { title: "Put it on the Home Screen", steps: ["In Shortcuts, touch and hold the shortcut, tap Share, then Add to Home Screen.", "Pick an icon and tap Add."] },
  { title: "Say it to Siri", steps: ["Say Siri and the shortcut's name: Siri, Test my key.", "Copy the key first, because Siri cannot do that part."] },
  { title: "Use the Action button or a double tap on the back", steps: ["Action button: Settings, Action Button, Shortcut, then choose it.", "Back Tap: Settings, Accessibility, Touch, Back Tap, Double Tap, then choose it."] }
];

var HOMESCREEN = ["Open this page in Safari.", "Tap the Page Menu button, then Share. If your tab bar is set to Bottom or Top, tap Share directly.", "Scroll down and tap Add to Home Screen. Not there? Tap Edit Actions at the bottom and add it.", "Turn on Open as Web App, then tap Add."];

var TOOLS = [
  { name: "oprun", color: "red", what: "Lends a key to one script, and talks with Claude. Never saves the key.", more: "Copy a key in 1Password, tap a tag, done. It sees whose key it is, asks that company whether it works, and gives it to the one script you chose. It also finds your scripts, saves new ones from your Claude chat, and answers questions.", try: ["op-test", "op-ask", "op-find"], page: HOME + "oprun/" },
  { name: "claudekey", color: "mustard", what: "Saves your Claude key on the iPhone and reads pictures with Claude.", more: "For when you would rather not copy the key each time. It keeps the key in a-Shell, turns chat screenshots into text with drafts to pick from, counts what you use, and can stop at a limit you set.", try: ["ck-setup", "ck-page", "ck-check"], page: HOME + "claudekey/" },
  { name: "ictrl-ocr", color: "teal", what: "Reads the text in pictures and PDFs, on the iPhone itself.", more: "Bills, letters and screenshots become text. It finds totals and due dates, covers private details, and searches everything it has read. Free, and nothing is uploaded.", try: ["ocr-last", "ocr-total", "ocr-coming"], page: HOME },
  { name: "OCR Plus", color: "rose", what: "Reads chat screenshots and shows who is waiting on a reply.", more: "It puts screenshots from different apps into one timeline for each person, and can remind you about chats that went quiet.", try: ["plus-photos", "plus-waiting", "plus-timeline"], page: HOME + "ocr/" },
  { name: "Reply Desk", color: "ink", what: "Sorts your chats and says which one to answer first.", more: "It builds on what OCR Plus reads: the next step for each chat, days you talked about, contact cards, and first lines to send. It never sends anything for you.", try: ["desk-photos", "desk-next", "desk-board"], page: "https://github.com/ryanhebert0511/h/tree/main/desk" },
  { name: "siri_find", color: "brown", what: "Finds something you once talked about with Siri.", more: "It searches the reports and screenshots you bring into a-Shell, forgives words Siri misheard, and reads only.", try: ["siri-ask", "siri-doctor", "siri-last"], page: "https://rcheber76-siri-find.static.hf.space/" },
  { name: "Deal Desk", color: "olive", what: "Compares deals and prices.", more: "Deals posted today, a saved list for when there is no connection, clearance by store, and quick sums for prices per piece and stacked discounts.", try: ["deal-now", "deal-words", "deal-clear"], page: "https://dealdesk-install.khqg4xpthj.workers.dev/" }
];

/* What the tools do together: each job is a few commands in order */
var JOBS = [
  { title: "Answer the right chat first", about: "Your chats are in several apps, and you have screenshots of them.", items: ["desk-photos", "desk-next", "desk-opener"] },
  { title: "Turn a script from your chat into a button", about: "Claude wrote you a Python script? Tap the copy button on its code box first.", items: ["op-save", "op-find", "op-test"] },
  { title: "Get the numbers off a bill", about: "Take a picture of the bill and save it to a-Shell from the Share menu, or with the Files app.", items: ["ocr-last", "ocr-total", "ocr-coming"] },
  { title: "Understand a long letter", about: "Save the letter to a-Shell as a PDF or a picture, and copy your Claude key. This is paid from your API credit.", items: ["op-file", "st-sumup", "op-ask"] },
  { title: "Read handwriting or a bad photo", about: "When the iPhone's own reader gives up, Claude can often still read it. This is paid from your API credit.", items: ["ck-setup", "ck-latest", "ck-usage"] },
  { title: "Find an old talk with Siri", about: "siri_find searches the reports and screenshots you bring into a-Shell. The first command says how to bring them in.", items: ["siri-doctor", "siri-ask", "siri-last"] },
  { title: "Look before you buy", about: "Today's deals come from the web. The saved list also works in a store without signal.", items: ["deal-now", "deal-words", "deal-off", "deal-stores"] },
  { title: "Keep all of it fresh", about: "Once a week is plenty.", items: ["my-status", "op-all", "op-tools"] }
];

/* [what, its version, the day, what changed] */
var NEWS = [
  ["Key Desk", "1.0", "January 1, 2027", ["One page in front of all seven tools: one tap installs them, tests each one and comes back with the result", "Every command of every tool, to run, copy or hang up as a tag", "Practice, Fix it, Key care, Proof, and a copy for your Home Screen that works without a connection"]],
  ["oprun", "3.1", "January 1, 2027", ["Take as long as you like to answer Allow Paste. Before, a-Shell could close after a minute", "Lists all seven tools, and tells this page which ones are here"]],
  ["claudekey", "1.5.1", "January 1, 2027", ["The same repair: five minutes to answer Allow Paste, and a-Shell stays open"]],
  ["oprun", "3.0", "December 31, 2026", ["Tests the keys of 16 companies", "Talks with Claude, reads files, finds and saves your scripts", "Brings its own replacement for Claude's Python library"]],
  ["claudekey", "1.5.0", "December 30, 2026", ["One red tag does the whole setup", "Chats as a page with bubbles and copy buttons"]]
];

/* Where to read on: [address, what it is] */
var PLACES = [
  ["../oprun/", "oprun", "Keys, ready-made scripts and a script checker"],
  ["../claudekey/", "claudekey", "Setup step by step, a reader for its reports, costs"],
  ["../ocr/", "OCR Plus", "Reads pictures right in the browser too"],
  ["../", "All pages of this site", "Paper Desk and the rest"],
  ["../tackle/", "Tackle Box", "The same install, without the desk"],
  ["https://github.com/ryanhebert0511/h", "The files on GitHub", "Every version of everything"],
  ["README.md", "How this page is made", "And how it is tested"]
];
