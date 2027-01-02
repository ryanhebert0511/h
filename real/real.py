"""Installs OCR Plus into the real a-Shell on a simulated iPhone, and then uses it there. Everything in it is made up."""
import glob, json, os, re, shutil, subprocess, sys, time
OUT = os.path.abspath("out"); os.makedirs(OUT, exist_ok=True); NAME = os.environ.get("APP", "a-Shell-mini"); BUNDLE = "AsheKube.app." + NAME
log = open(OUT + "/log.txt", "a", buffering=1); bad = []
def say(*a):
    t = " ".join(str(x) for x in a); print(t, flush=True); log.write(t + "\n")
def sh(c, t=600, env=None):
    try: r = subprocess.run(c, shell=True, capture_output=True, text=True, errors="replace", timeout=t, env=env)
    except subprocess.TimeoutExpired: return "TIMEOUT"
    return (r.stdout + r.stderr).strip()
def check(what, ok, more=""):
    say(("ok   " if ok else "BAD  ") + what, "" if ok else "\n" + str(more)[:3000])
    if not ok: bad.append(what)

# ---- the real a-Shell, as its own project built it for the simulator, from changes its author has taken in
TAKEN = open("real/taken.txt").read().split()
def get_app():
    rows = sh(f"gh api 'repos/holzschu/a-shell/actions/artifacts?per_page=100&name={NAME}-simulator.zip' --jq '.artifacts[]|[.id,.expired,.created_at,.workflow_run.head_sha,.size_in_bytes]|@tsv'")
    say("builds of", NAME, ":\n" + rows[:1500]); rows = [r.split("\t") for r in rows.splitlines() if r.count("\t") == 4]
    for i, old, made, sha, n in sorted((r for r in rows if r[1] == "false" and r[3] in TAKEN), key=lambda r: r[2], reverse=True):
        shutil.rmtree("got", True); os.makedirs("got"); say("taking", i, made, sha, n, sh(f"gh api repos/holzschu/a-shell/actions/artifacts/{i}/zip > got/a.zip && ditto -x -k got/a.zip got/x; ls got/x | head", 900))
        for z in glob.glob("got/x/*.zip"): sh(f"ditto -x -k '{z}' got/x", 600)
        apps = glob.glob("got/x/*.app") + glob.glob("got/x/*/*.app")
        if apps: return apps[0]
    return ""
app = get_app(); check("a build of the real a-Shell is there", bool(app), "none of its builds is kept any more")
if not app: sys.exit(1)
info = lambda k: sh(f"plutil -extract {k} raw -o - '{app}/Info.plist'"); say("APP", app, info("CFBundleIdentifier"), info("CFBundleShortVersionString"), info("CFBundleVersion"), sh(f"du -sh '{app}' | cut -f1")); BUNDLE = info("CFBundleIdentifier") or BUNDLE

# ---- the phone
dev = json.loads(sh("xcrun simctl list devices available -j"))["devices"]
pick = sorted(((tuple(int(x) for x in re.findall(r"\d+", k.split("iOS-")[1])), d["name"], d["udid"]) for k, v in dev.items() if ".iOS-" in k for d in v if re.fullmatch(r"iPhone \d+ Pro", d["name"])), reverse=True)
want = os.environ.get("WANT_OS", "27.2"); pick = [p for p in pick if ".".join(map(str, p[0])).startswith(want)] or pick; (ver, name, U) = pick[0]; say("PHONE", name, "iOS", ".".join(map(str, ver)), U)
say(sh(f"xcrun simctl boot {U}")); say(sh(f"xcrun simctl bootstatus {U} -b", 900)[-120:])

# ---- the page's own address leads to this Mac, with a certificate that the phone and a-Shell trust
HOST = "ryanhebert0511.github.io"
RAW = "raw.githubusercontent.com"
open("leaf.ext", "w").write(f"subjectAltName=DNS:{HOST},DNS:{RAW}\nextendedKeyUsage=serverAuth\nkeyUsage=critical,digitalSignature,keyEncipherment\nbasicConstraints=CA:FALSE\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid\n")
sh("openssl req -x509 -newkey rsa:2048 -nodes -days 30 -keyout ca.key -out ca.pem -subj '/CN=OCR Plus test' -addext 'basicConstraints=critical,CA:TRUE' -addext 'keyUsage=critical,keyCertSign' -addext 'subjectKeyIdentifier=hash'")
sh(f"openssl req -newkey rsa:2048 -nodes -keyout leaf.key -out leaf.csr -subj '/CN={HOST}' && openssl x509 -req -in leaf.csr -CA ca.pem -CAkey ca.key -CAcreateserial -days 30 -extfile leaf.ext -out leaf.pem")
say("trust", sh(f"xcrun simctl keychain {U} add-root-cert ca.pem") or "ok")
say(sh(f"printf '127.0.0.1 {HOST} {RAW}\\n::1 {HOST} {RAW}\\n' | sudo tee -a /etc/hosts; sudo dscacheutil -flushcache; sudo killall -HUP mDNSResponder"))
served = subprocess.Popen("sudo python3 -u real/serve.py > out/serve.txt 2>&1", shell=True)
for _ in range(60):
    if sh(f"curl -sS --cacert ca.pem -o /dev/null -w '%{{http_code}}' https://{HOST}/h/ocr/version.json").endswith("200"): break
    time.sleep(1)
say(sh("cat out/serve.txt"), "| the other host:", sh(f"curl -sS --cacert ca.pem https://{RAW}/ryanhebert0511/h/main/ocr/version.json")[:120])
v = sh(f"curl -sS --cacert ca.pem https://{HOST}/h/ocr/version.json"); say("version.json from here:", v[:200]); t = sh(f"curl -sS --cacert ca.pem https://{HOST}/h/tools.json"); check("the page's address answers with the new build, and passes the rest on", '"4.2' in v and "ictrl-ocr" in t, [v[:200], t[:200]])

# ---- a-Shell with that certificate beside its own, signed again
ent = sh(f"codesign -d --entitlements ent.plist --xml '{app}'; cat ent.plist"); say("entitlements", re.sub(r"\s+", " ", ent)[:600])
lists = sh(f"find '{app}' -name cacert.pem").splitlines(); say("lists of certificates:", len(lists), [p[len(app):] for p in lists])
for p in lists:
    os.chmod(p, 0o644)
    with open(p, "a") as f: f.write("\n" + open("ca.pem").read())
say("signed again", sh(f"codesign --force --sign - --entitlements ent.plist '{app}' && codesign --verify '{app}' && echo fine")); say("installed", sh(f"xcrun simctl install {U} '{app}'", 900) or "ok")
data = sh(f"xcrun simctl get_app_container {U} {BUNDLE} data"); check("it is on the phone", os.path.isdir(data), data); docs = data + "/Documents"

# ---- the walk a person takes
ONLY = os.environ.get("ONLY", "").split()
if not ONLY and not sh("which xcodegen"): say("xcodegen", sh("brew install xcodegen 2>&1 | tail -1", 900))
if not ONLY: say(sh("cd real/Real && xcodegen generate 2>&1 | tail -1"))
b = "SUCCEEDED" if ONLY else sh(f"cd real/Real && xcodebuild build-for-testing -project Real.xcodeproj -scheme Real -destination 'id={U}' -derivedDataPath dd 2>&1 | grep -E 'error|BUILD|TEST BUILD' | tail -20", 1500); check("the walk is built", "SUCCEEDED" in b, b)
env = dict(os.environ, TEST_RUNNER_OUT=OUT, TEST_RUNNER_ASH=BUNDLE); t0 = time.time()
r = "" if ONLY else sh(f"cd real/Real && xcodebuild test-without-building -project Real.xcodeproj -scheme Real -destination 'id={U}' -derivedDataPath dd > '{OUT}/xcode.txt' 2>&1; grep -E 'error:|failed|passed|Executed' '{OUT}/xcode.txt' | tail -8", 1800, env)
walk = open(OUT + "/real.txt").read() if os.path.exists(OUT + "/real.txt") else ""; say(walk or "the walk wrote nothing:\n" + r)
if ONLY: say("no walk this time, only:", ONLY); walk = "ok   the real a-Shell opens"; sh(f"xcrun simctl launch {U} {BUNDLE}"); time.sleep(20); os.makedirs(docs, exist_ok=True)
bad += [l[5:] for l in walk.splitlines() if l.startswith("BAD")]; check(f"the walk ran, {time.time() - t0:.0f}s", "ok   the real a-Shell opens" in walk, r)

# ---- what it left in a-Shell
def read(p):
    try: return open(p, encoding="utf-8", errors="replace").read()
    except OSError as e: return f"(nothing: {e.strerror})"
last = read(docs + "/mytools/last-result.txt"); say("a-Shell's own report:\n" + last); ONLY or check("a-Shell's own report says 3 of 3, with this version", "3 of 3 installed and tested" in last and "OCR Plus 4.2" in last, last)
say(sh(f"cd '{docs}' && ls -la . bin ocrplus mytools 2>&1 | head -60"))

# ---- and then it is used there, line by line, the way a new window runs them
shutil.copy("fix/chat.png", docs + "/ocrplus/shots/chat.png") if os.path.isdir(docs + "/ocrplus/shots") else None; shutil.copy("fix/p05.jpg", docs + "/bill.jpg"); shutil.copy("fix/bill.pdf", docs + "/bill.pdf"); [shutil.copy(f"fix/{f}", docs) for f in ("rec_chat.mov", "article.mp4", "side90.jpg")]; shutil.copy("real/diag.py", docs); shutil.copytree("fix/odd", docs + "/odd", dirs_exist_ok=True)
LINES = [("ocr", "ocr ~/Documents/ocrplus/shots/chat.png", 120), ("doctor", "ocrplus --doctor", 200), ("read", "ocrplus", 400), ("waiting", "ocrplus --waiting", 300), ("who", "ocrplus --find rain", 300), ("doc", "ocrplus doc ~/Documents/bill.jpg", 300), ("connect", "ocrplus connect", 200), ("list", "ocrplus --list", 200), ("status", "mytools status", 200), ("self", "ocrplus --selftest", 900),
         ("photos", "ocrplus --photos", 600), ("copy", "ocrplus --all --copy", 500), ("clip", "ocrplus ~/Documents/rec_chat.mov", 600), ("film", "ocrplus ~/Documents/article.mp4", 600),
         ("alone", "curl -fsSL https://ryanhebert0511.github.io/h/ocr/install.sh | sh", 900), ("again", "curl -fsSL https://ryanhebert0511.github.io/h/ocr/all-app.sh | sh", 900), ("diag", "python3 ~/Documents/diag.py", 600), ("ask", "ocrplus --photos", 25)]
if ONLY: LINES = sorted((x for x in LINES if x[0] in ONLY), key=lambda x: ONLY.index(x[0]))
profile = docs + "/.profile"; was = read(profile) if os.path.exists(profile) else ""
tcc = f"sqlite3 '{data.split('/data/Containers')[0]}/data/Library/TCC/TCC.db' "; say("into Photos", sh(f"xcrun simctl addmedia {U} fix/dark.png") or "ok", "| allowed:", sh(f"xcrun simctl privacy {U} grant photos {BUNDLE}") or "ok"); say("the phone's own list of permissions:", sh(tcc + '"select service, client, auth_value, auth_reason, auth_version from access"'))
if ver[0] == 26: say("full access, the way this iOS writes it down:", sh(tcc + "\"update access set auth_version=2 where service='kTCCServicePhotos'\"") or "ok", sh(f"xcrun simctl spawn {U} launchctl kickstart -k system/com.apple.tccd") or "ok")
for key, line, most in LINES:
    if key == "ask": sh(f"xcrun simctl terminate {U} {BUNDLE}"); say("the question is open again:", sh(f"xcrun simctl privacy {U} reset photos {BUNDLE}") or "ok")
    for f in glob.glob(docs + "/r_*"): os.remove(f)
    open(profile, "w").write(was + ("\n" if was and not was.endswith("\n") else "") + f"{line} > ~/Documents/r_{key}.txt 2>&1\necho finished > ~/Documents/r_end.txt\n"); sh(f"xcrun simctl terminate {U} {BUNDLE}"); time.sleep(1); sh(f"xcrun simctl launch {U} {BUNDLE}"); t = time.time()
    while time.time() - t < most and not os.path.exists(docs + "/r_end.txt"): time.sleep(0.5)
    took, text = time.time() - t, read(docs + f"/r_{key}.txt"); shutil.copy(docs + f"/r_{key}.txt", OUT + f"/r_{key}.txt") if os.path.exists(docs + f"/r_{key}.txt") else None; sh(f"xcrun simctl io {U} screenshot '{OUT}/b_{key}.png'", 60)
    say(f"---- {line}   ({took:.0f}s)\n" + "\n".join((text if key == "diag" else text[:1500] + ("\n ...\n" + text[-900:] if len(text) > 2400 else text[1500:])).splitlines()))
    ends = os.path.exists(docs + "/r_end.txt")
    if key == "ask": say("the iPhone's own question is in the picture b_ask"); continue
    if key == "again" and ONLY and os.path.isdir(docs + "/ocrplus/shots"): shutil.copy("fix/chat.png", docs + "/ocrplus/shots/chat.png")
    if key == "photos": say(sh(f"find '{docs}/Photos' | sed 's|.*/Documents/||' | head -40; cut -c1-900 '{docs}/Photos/.photos-index.json'"))
    if key == "copy": clip = sh(f"xcrun simctl pbpaste {U}", 60); say("on the clipboard:\n" + clip[:600])
    good = {"ocr": lambda: len(text.split()) > 8, "doctor": lambda: "Python" in text and "Traceback" not in text and "yes opens pictures" in text and re.search(r"yes reads videos$", text, re.M), "read": lambda: re.search(r"\b1 (chat|picture|screenshot)|Greta|waiting", text) and "Traceback" not in text, "waiting": lambda: "Traceback" not in text and len(text) > 5, "who": lambda: "Traceback" not in text, "doc": lambda: re.search(r"\$\s?\d", text) and "Traceback" not in text,
            "connect": lambda: "Messenger" in text and "Traceback" not in text, "list": lambda: text.count("\n") > 300, "status": lambda: "OCR Plus" in text and "Traceback" not in text, "self": lambda: re.search(r"(\d{3}) of \1 enhancements checked, \d+ checks, 0 failed", text), "photos": lambda: "Kim Lee" in text and "Traceback" not in text and " 0 error(s)" in text, "copy": lambda: "copied to clipboard" in text and "Tessa" in clip, "clip": lambda: "Looking forward to it" in text and re.search(r"\b(2[4-9]|3\d) message", text), "film": lambda: "from 1 video" in text and len(re.findall(r"^\s+\d:\d\d  ", text, re.M)) > 25, "diag": lambda: "DONE" in text and text.count("the tiny clip, time ") == 3 == text.count(": fine ") and "the same dots every time" in text and not re.search(r"(own reader|as OCR Plus opens them): +(?!(\d+) of \2)", text), "alone": lambda: "4.2" in text and "Traceback" not in text, "again": lambda: "3 of 3" in text}[key]()
    check(f"{line.split(' | ')[0][:60]} ends and says what it should, {took:.0f}s", ends and bool(good) and "command not found" not in text, (f"no end after {most}s\n" if not ends else "") + text[-1500:])
# ---- a-Shell is closed in the middle of a run: the next one goes on from there
if not ONLY or "cut" in ONLY:
    shots, part = docs + "/ocrplus/shots", docs + "/ocrplus/ocr_out/done.json.part"; [shutil.copy("fix/" + f, shots) for f in ("dark.png", "side90.jpg", "p05.jpg", "long.png", "page1.png", "receipt.jpg")]; notes = lambda: read(part).count('"h": ')
    def begin(tag): [os.remove(f) for f in glob.glob(docs + "/r_*")]; open(profile, "w").write(f"ocrplus --all > ~/Documents/r_{tag}.txt 2>&1\necho finished > ~/Documents/r_end.txt\n"); sh(f"xcrun simctl terminate {U} {BUNDLE}"); time.sleep(1); sh(f"xcrun simctl launch {U} {BUNDLE}"); return time.time()
    t = begin("cut1")
    while time.time() - t < 200 and notes() < 2 and not os.path.exists(docs + "/r_end.txt"): time.sleep(0.05)
    sh(f"xcrun simctl terminate {U} {BUNDLE}"); had = notes(); ended = os.path.exists(docs + "/r_end.txt"); t = begin("cut2")
    while time.time() - t < 400 and not os.path.exists(docs + "/r_end.txt"): time.sleep(0.5)
    text = read(docs + "/r_cut2.txt"); say(f"---- closed after {had} of 7 files, then once more   ({time.time() - t:.0f}s)\n" + text[:300] + "\n ...\n" + text[-900:])
    check(f"a run cut short after {had} files goes on from there", had >= 2 and not ended and re.search(r"cut short\. This one went on from there: (\d+) file", text) and "0 error(s)" in text and not os.path.exists(part), [had, ended, text[-600:]])
open(profile, "w").write(was) if was else (os.path.exists(profile) and os.remove(profile))
# ---- a link that starts a-Shell when it is closed: the way links used to be written, and the way the page writes them now
from urllib.parse import quote
LINK = "echo started > ~/Documents/r_link.txt"; FORMS = {"old": "ashell:" + quote(LINK, safe="~()*!.'-_"), "new": "ashell:" + "".join("%%%02X" % b for b in LINK.encode())}
def crashes(): return len(glob.glob(os.path.expanduser("~/Library/Logs/DiagnosticReports/*Shell*.ips")))
sh(f"xcrun simctl privacy {U} grant photos {BUNDLE}"); say("links:", FORMS); say("simctl may open them without a question:", sh(f"xcrun simctl spawn {U} defaults write com.apple.launchservices.schemeapproval 'com.apple.CoreSimulator.CoreSimulatorBridge-->ashell' {BUNDLE}") or "ok")
for form in ("old", "new"):
    came = 0; before = crashes()
    for _ in range(8):
        sh(f"xcrun simctl terminate {U} {BUNDLE}"); time.sleep(1.5); os.path.exists(docs + "/r_link.txt") and os.remove(docs + "/r_link.txt"); sh(f"xcrun simctl openurl {U} '{FORMS[form]}'", 60); t = time.time()
        while time.time() - t < 15 and not os.path.exists(docs + "/r_link.txt"): time.sleep(0.3)
        came += os.path.exists(docs + "/r_link.txt")
    time.sleep(6); n = crashes() - before; say(f"---- {form} links from closed: {came} of 8 ran, {n} crash reports")
    if form == "new": check("a link starts a-Shell from closed, 8 times of 8, and nothing crashes", came == 8 and n == 0, [came, n])
say("asked for:\n" + sh("grep -v '/lib/\\|/pdf/\\|/voice/\\|/app/' out/served.txt | tail -60"))
say("crash reports:", sh(f"ls -t ~/Library/Logs/DiagnosticReports | head -20; mkdir -p '{OUT}/crash'; cp ~/Library/Logs/DiagnosticReports/*Shell* '{OUT}/crash/' 2>/dev/null; true"))
sh("sudo pkill -f real/serve.py"); say("ALL OK" if not bad else f"{len(bad)} BAD: " + "; ".join(bad)); sys.exit(1 if bad else 0)
