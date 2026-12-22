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
 ("latest picks oldest", '    return found[-1][2] if found else ""', '    return found[0][2] if found else ""'),
 ("latest takes folders", '            if name.startswith(".") or not name.lower().endswith(PICTURE_ENDINGS) or not os.path.isfile(full):', '            if name.startswith(".") or not name.lower().endswith(PICTURE_ENDINGS):'),
 ("contact file name unsafe", '    stem = re.sub(r"[^A-Za-z0-9 ._\\-]+", "", full_name).strip(" .") or "contact"', '    stem = full_name or "contact"'),
 ("contact card lines end wrong", '    return "\\r\\n".join(lines) + "\\r\\n"', '    return "\\n".join(lines) + "\\n"'),
 ("card made with no name asked", '    if theirs and values.get("--name"):', '    if theirs:'),
 ("old key not flagged", '"" if days <= OLD_KEY_DAYS else', '"" if True else'),
 ("forget leaves usage", '    for extra in (usage_path(), cap_path(), dollar_cap_path(), rates_path(), me_path(), tone_path(), seen_path()):', '    for extra in (dollar_cap_path(), rates_path(), me_path(), tone_path(), seen_path()):'),
 ("forget leaves rates and dollar limit", '    for extra in (usage_path(), cap_path(), dollar_cap_path(), rates_path(), me_path(), tone_path(), seen_path()):', '    for extra in (usage_path(), cap_path(), me_path(), tone_path(), seen_path()):'),
 ("forget leaves number, notes and place", '    for extra in (usage_path(), cap_path(), dollar_cap_path(), rates_path(), me_path(), tone_path(), seen_path()):', '    for extra in (usage_path(), cap_path(), dollar_cap_path(), rates_path()):', "Version13"),
 ("own number not skipped", '    skip = values.get("--skip", []) + ([load_my_number()] if load_my_number() else [])', '    skip = values.get("--skip", [])', "Version13"),
 ("invitation sent although the number is in the chat", '    if my_number and my_number not in phone_numbers(transcript):', '    if my_number:', "Version13"),
 ("invitation never added", '    if my_number and my_number not in phone_numbers(transcript):', '    if False:', "Version13"),
 ("tone notes ignored", '    if tone:\n        prompt += TONE_NOTE % tone', '    if False:\n        prompt += TONE_NOTE % tone', "Version13"),
 ("tone length limit dropped", '    if len(tone) > MAX_TONE_CHARS:\n        say("Keep the notes', '    if False:\n        say("Keep the notes', "Version13"),
 ("bad own number saved", '    return "%s-%s-%s" % (digits[:3], digits[3:6], digits[6:]) if len(digits) == 10 else ""', '    return "%s-%s-%s" % (digits[:3], digits[3:6], digits[6:]) if digits else ""', "Version13"),
 ("--new rereads old pictures", '    fresh = [item for item in found if (item[0], item[1]) > mark]', '    fresh = list(found)', "Version13"),
 ("same-second pictures lost", '    fresh = [item for item in found if (item[0], item[1]) > mark]', '    fresh = [item for item in found if item[0] > mark[0]]', "Version13"),
 ("--new first run reads everything", '        return found[-1:], 0, True', '        return found, 0, True', "Version13"),
 ("--new forgets its place", '            _show_reading(text, note, path + ".txt", options, values, key, model)\n            if path in marks:', '            _show_reading(text, note, path + ".txt", options, values, key, model)\n            if False:', "Version13"),
 ("--new reads past a refusal", '                    say("Stopped here. Run it again to carry on from this picture.")\n                    break', '                    say("Stopped here. Run it again to carry on from this picture.")\n                    continue', "Version13"),
 ("--new blocked by a bad file", '                mark_seen(*marks[path])\n                failures += 1\n                continue', '                failures += 1\n                break', "Version13"),
 ("--new batch limit dropped", '    return fresh[:MAX_JOIN_PICTURES], max(0, len(fresh) - MAX_JOIN_PICTURES), False', '    return fresh, 0, False', "Version13"),
 ("shortcut folder not searched", '        if os.path.realpath(here) != os.path.realpath(folders[0]):\n            folders.append(here)', '        if False:\n            folders.append(here)', "Version13"),
 ("partly converted photo accepted", '    if want[0] and got[0] * got[1] < 0.9 * want[0] * want[1]:', '    if False:', "Version13"),
 ("non-JPEG conversion accepted", '    if done is None or image_type(jpeg[:16]) != "image/jpeg":\n        return b"", "it is a HEIC photo and it could not', '    if False:\n        return b"", "it is a HEIC photo and it could not', "Version13"),
 ("converted photo size limit dropped", '    if len(jpeg) > MAX_IMAGE_BYTES:\n        return b"", "it is a HEIC photo over 5 MB', '    if False:\n        return b"", "it is a HEIC photo over 5 MB', "Version13"),
 ("scratch picture left behind", '        try:\n            os.remove(out)\n        except OSError:', '        try:\n            pass\n        except OSError:', "Version13"),
 ("video frames left behind", '                    if folder:\n                        _remove_tree(folder)', '                    if False:\n                        _remove_tree(folder)', "Version13"),
 ("video sent as one picture", '                        text, note, problem = read_pictures(key, model, frames, chat=chat)', '                        text, note, problem = read_pictures(key, model, frames[:1], chat=chat)', "Version13"),
 ("end of the recording missed", '        last = max(0.0, seconds - 0.3)', '        last = max(0.0, seconds / 2)', "Version13"),
 ("video inside a join accepted", '        if is_video(data[:16]):\n            return "", b"", "it is a video; read it on its own, without --join"', '        if False:\n            return "", b"", "it is a video; read it on its own, without --join"', "Version13"),
 ("downloads allowed from any site", '    if not (url.startswith(PLUS_PAGE) or _is_local(url)):\n        return None\n    cafile = None', '    if False:\n        return None\n    cafile = None', "Version13"),
 ("download size limit dropped", '                return data if reply.status == 200 and 0 < len(data) <= limit else None', '                return data if reply.status == 200 else None', "Version13"),
 ("fingerprint not checked", '    if not want or hashlib.sha256(data).hexdigest() != want:', '    if False:', "Version13"),
 ("missing fingerprint accepted", '    if not want or hashlib.sha256(data).hexdigest() != want:', '    if want and hashlib.sha256(data).hexdigest() != want:', "Version13"),
 ("failed OCR Plus install reported as done", '    if problem or code or not plus_path():', '    if False:', "Version13"),
 ("OCR Plus download left behind", '    code, problem = _run_python_file(new, ["--finish-install"])\n    try:\n        os.remove(new)', '    code, problem = _run_python_file(new, ["--finish-install"])\n    try:\n        pass', "Version13"),
 ("install all skips OCR Plus", '    if "all" in args[1:]:', '    if False:', "Version13"),
 ("install all hides an OCR Plus problem", '        return result or extra', '        return result', "Version13"),
 ("practice download address accepted from anywhere", '    if override and _is_local(override):\n        return override.rstrip("/") + "/"', '    if override:\n        return override.rstrip("/") + "/"', "Version13"),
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
    name, old, new = item[:3]
    if src.count(old) != 1:
        return name, None
    folder = tempfile.mkdtemp(); path = os.path.join(folder, "claudekey.py")
    open(path, "w", encoding="utf-8").write(src.replace(old, new))
    # -f stops a run at its first failing test. A named test class is tried first, then everything.
    for extra in ([list(item[3:4])] if item[3:] else []) + [[]]:
        r = subprocess.run([sys.executable, tests, "-f"] + extra, env=dict(os.environ, CLAUDEKEY_TOOL=path), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
        if r.returncode != 0:
            return name, True
    return name, False
caught = missed = 0
with ThreadPoolExecutor(2) as pool:
    for name, ok in pool.map(one, M):
        caught += bool(ok); missed += (not ok)
        if not ok:
            print("  %s  %s" % ("SKIPPED" if ok is None else "MISSED", name))
print("planted bugs: %d, caught: %d, missed: %d" % (len(M), caught, missed))
sys.exit(1 if missed else 0)
