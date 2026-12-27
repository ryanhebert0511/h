"""Runs the tool hundreds of times with odd arguments against its own practice server.
Each run must end by itself, print no crash report, and never show the key.
Usage: python3 fuzz_tool.py /path/to/claudekey.py [runs]"""
import importlib.util, os, random, shutil, subprocess, sys, tempfile
tool_path = os.path.abspath(sys.argv[1]); runs = int(sys.argv[2]) if len(sys.argv) > 2 else 400
spec = importlib.util.spec_from_file_location("ck_fuzz", tool_path); ck = importlib.util.module_from_spec(spec); spec.loader.exec_module(ck)
KEY = "sk-ant-api03-" + "FUZZfuzz0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJ_-" + "ZZ9Q"
rng = random.Random(20261227)
server, root = ck.start_practice_server()
home = tempfile.mkdtemp(prefix="ck-fuzz-")
base_env = dict(os.environ, CLAUDEKEY_HOME=home, CLAUDEKEY_BASE_URL=root, CLAUDEKEY_PLUS_URL="http://127.0.0.1:9/", PATH="/usr/bin:/bin")
base_env.pop("ANTHROPIC_API_KEY", None)
def fresh():
    for name in os.listdir(home):
        path = os.path.join(home, name)
        shutil.rmtree(path) if os.path.isdir(path) and not os.path.islink(path) else os.remove(path)
    open(os.path.join(home, "shot.png"), "wb").write(ck.tiny_png())
    open(os.path.join(home, "empty.png"), "wb").close()
    open(os.path.join(home, "notes.txt"), "w").write("not a picture\n")
    open(os.path.join(home, "broken.pdf"), "wb").write(b"%PDF-1.4 broken")
    os.mkdir(os.path.join(home, "folder.png"))
    subprocess.run([sys.executable, tool_path, "--stdin"], input=KEY + "\n", env=base_env, cwd=home, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True, timeout=60)
commands = sorted(ck.COMMANDS) + ["", "nonsense", "--help", "-h", "help", "--version", "--stdin", "--type", "--save-anyway"]
pool = list(ck.READ_FLAGS) + list(ck.READ_VALUES) + ["shot.png", "empty.png", "notes.txt", "broken.pdf", "folder.png", "missing.png", "../shot.png", "/etc/hostname", ".", "..", "~",
        "", " ", "--", "-", "--x", "--dollars", "0", "1", "-1", "5", "1e9", "999999999999999999999", "3.5", "abc", "work", "x" * 300, "née", "\u202e", "😀", "a b", "a;b", "$(id)", "`id`", "'", '"', "\\", "%s", "{0}",
        "2255550100", "(225) 555-0100", "12345", "+12255550100", "off", "none", "clear", "--offline", "--copy", "all", "0" * 64, "f" * 64, KEY, KEY[:30], "sk-ant-short"]
stdin_pool = ["", "\n", KEY + "\n", "y\n", "n\n", "garbage\n" * 3, "\x00\xff", "sk-ant-api03-short\n", " " + KEY + " \n\n"]
bad = []
fresh()
for index in range(runs):
    if index % 25 == 0:
        fresh()
    args = [rng.choice(commands)] + [rng.choice(pool) for _ in range(rng.randint(0, 4))]
    args = [a for a in args[:1] if a] + args[1:]
    env = dict(base_env)
    if rng.random() < 0.2:
        env["ANTHROPIC_API_KEY"] = rng.choice([KEY, "sk-ant-api03-" + "Q" * 60, "junk", ""])
    try:
        done = subprocess.run([sys.executable, tool_path] + args, input=rng.choice(stdin_pool), env=env, cwd=home, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True, errors="replace", timeout=90)
    except subprocess.TimeoutExpired:
        bad.append(("did not end in 90 seconds", args)); continue
    except ValueError:
        continue  # an argument the operating system itself refuses (a NUL byte)
    out = done.stdout
    if "Traceback (most recent call last)" in out:
        bad.append(("crash report", args, out[-300:]))
    if KEY in out or KEY[13:] in out or KEY[20:50] in out:
        bad.append(("the key was printed", args))
    if done.returncode not in (0, 1, 2):
        bad.append(("exit code %s" % done.returncode, args, out[-200:]))
    for folder, _, names in os.walk(home):
        for name in names:
            path = os.path.join(folder, name)
            allowed = path in (ck_key := os.path.join(home, ".claudekey", "key"), os.path.join(home, ".profile")) or os.path.join(home, ".claudekey", "keys") in path
            try:
                data = open(path, "rb").read()
            except OSError:
                continue
            if KEY.encode() in data and not allowed:
                bad.append(("the key was written to %s" % os.path.relpath(path, home), args))
server.shutdown(); server.server_close(); shutil.rmtree(home, ignore_errors=True)
seen = set()
for item in bad:
    if (item[0], item[1][0] if item[1] else "") in seen:
        continue
    seen.add((item[0], item[1][0] if item[1] else ""))
    print("PROBLEM", item[0], "| args:", [a if a != KEY else "<the key>" for a in item[1]], "|", (item[2] if len(item) > 2 else "").replace("\n", " / ")[-260:])
print("tool fuzz runs: %d, problems: %d" % (runs, len(bad)))
sys.exit(1 if bad else 0)
