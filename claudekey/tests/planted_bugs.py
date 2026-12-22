"""Plant one bug at a time in a copy of the tool and confirm the test suite notices."""
import os, subprocess, sys, tempfile
tool, tests = sys.argv[1], sys.argv[2]
src = open(tool, encoding="utf-8").read()
M = [
 ("scrub stops hiding keys", '    return _KEY_FINDER.sub(lambda m: redact(m.group(0)), text)\n', '    return text\n'),
 ("scrub forgets remembered secrets", '            text = text.replace(secret, redact(secret))\n', '            pass\n'),
 ("redirects are followed", '    handlers = [_NoRedirect()]\n', '    handlers = []\n'),
 ("any stand-in address accepted", '        if host in LOCAL_HOSTS:\n            return override\n', '        return override\n'),
 ("plain http allowed", '    if not (url.lower().startswith("https://") or _is_local(url)):', '    if False:'),
 ("old profile block kept", '    lines = _strip_block(old.replace("\\r\\n", "\\n").replace("\\r", "\\n").split("\\n"))\n    while lines and not lines[-1].strip():\n        lines.pop()\n    backup', '    lines = old.replace("\\r\\n", "\\n").split("\\n")\n    while lines and not lines[-1].strip():\n        lines.pop()\n    backup'),
 ("key folder left open", '        os.chmod(key_dir(), 0o700)', '        os.chmod(key_dir(), 0o755)'),
 ("key not picked out of other words", '    if len(tokens) == 1:\n        return tokens[0]', '    if False:\n        return tokens[0]'),
 ("admin key allowed", '    if key.startswith("sk-ant-admin"):', '    if key.startswith("sk-ant-adminXX"):'),
 ("two keys allowed", '    if key.count("sk-ant-") > 1:', '    if key.count("sk-ant-") > 9:'),
 ("short key allowed", '    if len(key) < 40:', '    if len(key) < 4:'),
 ("refused key called valid", '    if status == 401:\n        return "bad_key"', '    if status == 401:\n        return "valid"'),
 ("refused key saved", '    if verdict == "bad_key":\n        say("Nothing was saved. Copy', '    if verdict == "bad_keyX":\n        say("Nothing was saved. Copy'),
 ("unchecked key saved", '    if verdict not in KEY_IS_REAL and not force:', '    if False:'),
 ("save-anyway ignored", '    force = "--save-anyway" in args', '    force = False'),
 ("clipboard not cleared", '        if clip_write(""):\n            say("Clipboard cleared', '        if True:\n            say("Clipboard cleared'),
 ("png labelled jpeg", '        return "image/png"', '        return "image/jpeg"'),
 ("phone numbers repeat", '        if digits not in seen:', '        if True:'),
 ("retired models picked", '        if model.get("lifecycle") not in (None, "", "active"):\n            continue\n', ''),
 ("no second try when busy", '        if reply["status"] not in (500, 502, 503, 504, 529):\n            break', '        break'),
 ("forget leaves profile line", '    if profile_remove():\n        removed.append("line in .profile")', '    if False:\n        removed.append("line in .profile")'),
 ("forget leaves key file", '        os.remove(key_path())\n        removed.append("saved key file")', '        removed.append("saved key file")'),
 ("key allowed on command line", '        if "sk-ant-" in arg:', '        if "sk-ant-XX" in arg:'),
 ("version header dropped", 'headers = {"x-api-key": key, "anthropic-version": API_VERSION,', 'headers = {"x-api-key": key,'),
 ("no size limit on pictures", '    if size > MAX_IMAGE_BYTES:', '    if False:'),
 ("heic not explained", '        if is_heic(data[:16]):', '        if False:'),
 ("cut-off not reported", '    if reply["data"].get("stop_reason") == "max_tokens":', '    if False:'),
 ("check ignores wrong env key", '            problems += 1\n    used, cap = month_usage(), load_cap()', '            pass\n    used, cap = month_usage(), load_cap()'),
 ("check ignores missing profile", '        problems += 0 if state == "ok" else 1', '        problems += 0'),
 ("report written with key folder perms off", '            os.chmod(temp, 0o600)', '            os.chmod(temp, 0o644)'),
 ("backup may hold the key", '        write_private(backup, "\\n".join(lines) + "\\n")  # your lines only, never the key', '        write_private(backup, old)'),
 ("key sent as bearer too", '               "user-agent": "claudekey/%s" % VERSION}', '               "user-agent": "claudekey/%s" % VERSION, "authorization": "Bearer " + key}'),
 ("selftest touches real key folder", '        os.environ["CLAUDEKEY_HOME"] = workdir\n', ''),
 ("timeouts treated as offline", '        except (socket.timeout, TimeoutError):\n            return {"status": 0, "data": None, "kind": "timeout"', '        except (socket.timeout, TimeoutError):\n            return {"status": 0, "data": None, "kind": "offline"'),
 ("monthly limit ignored", '    if cap and month_usage()["requests"] >= cap:', '    if False:'),
 ("paid requests not counted", '    if reply["status"] == 200 and reply["data"]:\n        record_usage(reply["data"])', '    if False:\n        record_usage(reply["data"])'),
 ("failed requests counted", '    if reply["status"] == 200 and reply["data"]:\n        record_usage(reply["data"])', '    if True:\n        record_usage(reply["data"])'),
 ("limit warning never shown", '    if cap and used * 5 >= cap * 4:', '    if False:'),
 ("own number goes in her card", '            (yours if side == "me" else theirs).append(number)', '            theirs.append(number)'),
 ("skip number ignored", '            if number.replace("-", "") in skipped or number in theirs or number in yours:', '            if number in theirs or number in yours:'),
 ("unknown options accepted", '            if arg not in flags:\n                return on, values, others, "%s is not an option here" % arg\n', ''),
 ("join sends pictures one by one", '    prompt = (CHAT_PROMPT if chat else PLAIN_PROMPT) + (JOIN_NOTE if len(paths) > 1 else "")', '    prompt = (CHAT_PROMPT if chat else PLAIN_PROMPT)'),
 ("join count limit dropped", '    if len(paths) > MAX_JOIN_PICTURES:', '    if False:'),
 ("join size limit dropped", '    if total > MAX_JOIN_BYTES:', '    if False:'),
 ("latest picks oldest", '        if changed > when:', '        if changed < when or when < 0:'),
 ("latest takes folders", ' or not os.path.isfile(full):\n            continue', ':\n            continue'),
 ("contact file name unsafe", '    stem = re.sub(r"[^A-Za-z0-9 ._\\-]+", "", full_name).strip(" .") or "contact"', '    stem = full_name or "contact"'),
 ("contact card lines end wrong", '    return "\\r\\n".join(lines) + "\\r\\n"', '    return "\\n".join(lines) + "\\n"'),
 ("card made with no name asked", '    if theirs and values.get("--name"):', '    if theirs:'),
 ("old key not flagged", '"" if days <= OLD_KEY_DAYS else', '"" if True else'),
 ("forget leaves usage", '    for extra in (usage_path(), cap_path(), dollar_cap_path(), rates_path()):', '    for extra in (dollar_cap_path(), rates_path()):'),
 ("forget leaves rates and dollar limit", '    for extra in (usage_path(), cap_path(), dollar_cap_path(), rates_path()):', '    for extra in (usage_path(), cap_path()):'),
 ("usage grows forever", '[-12:]\n    try:\n        write_private(usage_path()', '\n    try:\n        write_private(usage_path()'),
 ("picture not looked for in a-Shell folder", '    return inside if os.path.exists(inside) else path', '    return path'),
 ("dollar limit ignored", '    if limit and dollars is not None and dollars >= limit:', '    if False:'),
 ("dollar warning never shown", '    if limit and dollars is not None and dollars * 5 >= limit * 4:', '    if False:'),
 ("dollar limit set without rates", '        if not load_rates():\n            say("Set your prices first', '        if False:\n            say("Set your prices first'),
 ("rates off keeps dollar limit", '        for path in (rates_path(), dollar_cap_path()):', '        for path in (rates_path(),):'),
 ("negative rates accepted", '    return value if 0 <= value < 1e7 and value == value else None', '    return value'),
 ("drafts written although a number arrived", '        if theirs:\n            say("They sent a phone number, so no reply was drafted', '        if False:\n            say("They sent a phone number, so no reply was drafted'),
 ("drafts for non-chats", '        elif not has_sides(text):\n            say("Replies are only drafted', '        elif False:\n            say("Replies are only drafted'),
 ("pdf sent as a picture", '        blocks.append({"type": "document" if kind == "application/pdf" else "image",', '        blocks.append({"type": "image",'),
 ("pdf size limit dropped", '        if size > MAX_PDF_BYTES:', '        if False:'),
 ("model without pdf chosen", '            if need_pdf and not (caps.get("pdf_input") or {}).get("supported", True):\n                continue\n', ''),
 ("install ignores a wrong download", '    if want and got != want:', '    if False:'),
 ("install leaves the download behind", '    if me != target:\n        os.replace(me, target)', '    if me != target:\n        shutil_copy = open(target, "wb").write(open(me, "rb").read())'),
 ("use does not update the start-up file", '    save_key(key)\n    profile_set(key)\n    say("Now using', '    save_key(key)\n    say("Now using'),
 ("unsafe key names accepted", '    return os.path.join(keys_dir(), name) if _NAME_OK.match(name or "") else ""', '    return os.path.join(keys_dir(), name)'),
 ("forget leaves named keys", '    for name in names:\n        try:\n            os.remove(_named_key_path(name))', '    for name in []:\n        try:\n            os.remove(_named_key_path(name))'),
 ("named key folder left open", '        os.chmod(keys_dir(), 0o700)', '        os.chmod(keys_dir(), 0o755)'),
 ("ocr plus argv not restored", '        finally:\n            sys.argv = old_argv', '        finally:\n            pass'),
 ("own number not passed to ocr plus", '        if my_number:\n            argv += ["--my-number", my_number]', '        if False:\n            argv += ["--my-number", my_number]'),
 ("sides swapped for ocr plus", '        left = 60.0 if where == "them" else', '        left = 60.0 if where == "me" else'),
 ("ocr plus temp file left behind", '    finally:\n        try:\n            os.remove(temp)', '    finally:\n        try:\n            pass'),
 ("ocr plus crash stops the tool", '        except Exception as error:  # the other tool failed; say so and carry on\n            return "", "it stopped with %s" % type(error).__name__', '        except ZeroDivisionError as error:\n            return "", "it stopped with %s" % type(error).__name__'),
 ("garbled reply accepted", '    if 200 <= status < 300 and not isinstance(data, dict):', '    if False:'),
]
from concurrent.futures import ThreadPoolExecutor
if len(sys.argv) > 3 and sys.argv[3].startswith('only:'):
    M = [m for m in M if m[0] in sys.argv[3][5:].split('|')]
elif len(sys.argv) > 3:
    part, parts = [int(x) for x in sys.argv[3].split('/')]
    M = M[part::parts]
def one(item):
    name, old, new = item
    if src.count(old) != 1:
        return name, None
    folder = tempfile.mkdtemp(); path = os.path.join(folder, "claudekey.py")
    open(path, "w", encoding="utf-8").write(src.replace(old, new))
    r = subprocess.run([sys.executable, tests], env=dict(os.environ, CLAUDEKEY_TOOL=path), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    return name, r.returncode != 0
caught = missed = 0
with ThreadPoolExecutor(3) as pool:
    for name, ok in pool.map(one, M):
        caught += bool(ok); missed += (not ok)
        if not ok:
            print("  %s  %s" % ("SKIPPED" if ok is None else "MISSED", name))
print("planted bugs: %d, caught: %d, missed: %d" % (len(M), caught, missed))
sys.exit(1 if missed else 0)
