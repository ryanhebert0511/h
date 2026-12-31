// Throws thousands of odd pastes, addresses and backups at the page's readers and forms, in the page itself.
// Usage: node fuzz_site.mjs /full/path/index.html [rounds]   (ENGINE=webkit for the Safari engine)
import { chromium, webkit, devices } from 'playwright';
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
const [,, file, roundsArg] = process.argv;
const rounds = Number(roundsArg || 1500);
const browser = await (process.env.ENGINE === 'webkit' ? webkit : chromium).launch();
const page = await (await browser.newContext({ ...devices['iPhone 14'], serviceWorkers: 'block' })).newPage();
const errors = [];
page.on('pageerror', e => errors.push(String(e)));
page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
const site = http.createServer((q, r) => { const at = path.join(path.dirname(file), q.url === '/' ? path.basename(file) : path.basename(q.url)); if (!fs.existsSync(at)) { r.writeHead(404); r.end(); return; }
  r.writeHead(200, { 'content-type': { '.html': 'text/html; charset=utf-8', '.png': 'image/png', '.js': 'text/javascript' }[path.extname(at)] || 'application/manifest+json' }); r.end(fs.readFileSync(at)); });
await new Promise(done => site.listen(0, '127.0.0.1', done));
await page.goto(`http://127.0.0.1:${site.address().port}/#tools`);
await page.waitForTimeout(300);
const out = await page.evaluate(rounds => {
  const samples = JSON.parse(document.getElementById('samples').textContent);
  let seed = 20261227;
  const rnd = () => { seed = (seed * 1103515245 + 12345) & 0x7fffffff; return seed / 0x7fffffff; };
  const pick = list => list[Math.floor(rnd() * list.length)];
  const bits = ['', ' ', '\n', '\r\n', '\t', ': ', ':', '==', '== ', 'ME:', 'THEM:', 'ME: ', 'THEM: ', 'me: hi', '[', ']', '(', ')', '1. ', '2) ', '3.', 'THREE REPLY DRAFTS', '== OCR Plus report',
    'PHONE NUMBER(S) IN THIS PICTURE: ', '225-555-0142', '(225) 555-0142', '+1 225 555 0199', '12345678901234567890', '555-0100', 'RESULT: ', 'ALL GOOD', '3 PROBLEM(S)', 'live check: ', 'VALID', 'NOT ACCEPTED',
    'key: NONE', 'key shape: ', 'ok', 'paid requests this month: ', '5 of your limit of 0', '0 of your limit of 0', 'estimated cost this month: $', '0.00 of your $0.00 limit', 'claudekey 1.3.0 report, 2026-12-27 06:33',
    'This month (2026-12): ', '5 paid requests, 60 tokens in, 15 out.', 'About $', '1.2.3', ' at your rates', 'Your limit: 0 paid requests a month', 'Your limit: $ a month', 'Your limit: $0 a month', 'Your limit: $.. a month',
    '<img src=x onerror="window.hacked=1">', '<script>window.hacked=1</script>', '</textarea>', '&lt;', '\u0000', '\u202e', '\ud83d\ude00', '\ud83d', 'é', '中文', '  indented', '  ', 'a'.repeat(300), '9'.repeat(40), '%', '\\', '"', "'", '`', '${x}', 'null', 'undefined', '__proto__: x', 'constructor: y', 'toString: z', 'hasOwnProperty: w'];
  const lines = [samples.report, samples.chat, samples.drafts, samples.usage].join('\n').split('\n');
  const make = () => { const n = 1 + Math.floor(rnd() * 14); let text = ''; for (let i = 0; i < n; i++) text += rnd() < 0.45 ? pick(lines) + (rnd() < 0.8 ? '\n' : '') : pick(bits) + (rnd() < 0.3 ? pick(bits) : ''); return text; };
  const $ = id => document.getElementById(id);
  const problems = [];
  const note = (what, text) => { if (problems.length < 12) problems.push(what + ' <= ' + JSON.stringify(text).slice(0, 300)); };
  const numberFields = ['c-shots', 'c-in', 'c-out', 'c-pin', 'c-pout'];
  const numbers = ['', '0', '1', '5', '0.1', '-1', '1e3', '1e9', '1e400', 'abc', ' 7 ', '.5', '5.', '0x10', '١٢', '1,5', '999999', '1000000', '1000001', '0.0000001', 'NaN', 'Infinity'];
  for (let round = 0; round < rounds; round++) {
    const text = make();
    try {
      $('rep-in').value = text; $('rep-go').click();
      const verdict = $('rep-verdict').textContent, kind = $('rep-verdict').className;
      const hasResultGood = /^RESULT: ALL GOOD\s*$/m.test(text.replace(/\r/g, ''));
      if (verdict === 'All good.' && !hasResultGood) note('report called good with no good RESULT line', text);
      if (verdict === 'All good.' && /^RESULT: \d+ PROBLEM/m.test(text.replace(/\r/g, '')) && !/^RESULT: ALL GOOD\s*$/m.test(text.replace(/\r/g, '').split('\n').filter(l => /^RESULT: /.test(l)).pop() || '')) note('report called good though its last RESULT line names problems', text);
      if (!verdict) note('report gave no verdict', text);
      if (!/^verdict (good|warn|bad)$/.test(kind)) note('report verdict has no state: ' + kind, text);
      if (/NaN|Infinity|undefined|\[object/.test($('rep-lines').textContent.replace(text, '')) && !/NaN|Infinity|undefined|\[object/.test(text)) note('report shows a broken value', text);
      if ($('rep-lines').querySelector('img,script,b,i,a')) note('report rendered markup', text);
      $('chat-in').value = text; $('chat-go').click();
      const talk = $('chat-bubbles').querySelectorAll('.me,.them').length;
      if (!talk && ($('chat-alert').hidden || !/does not look like a chat read/.test($('chat-alert').textContent))) note('chat with no bubbles gave no message', text);
      if (!$('chat-alert').hidden && !$('chat-drafts-box').hidden && /^They sent/.test($('chat-alert').textContent) && !/PHONE NUMBER\(S\) IN THIS PICTURE: .*\d{3}/.test(text)) note('number alert beside drafts without the tool saying so', text);
      if ($('chat-bubbles').querySelector('img,script,b,i,a') || $('chat-drafts').querySelector('img,script,b,i,a')) note('chat rendered markup', text);
      if (!$('chat-card').hidden && !/^tel:\+1\d{10}$/.test($('card-call').getAttribute('href'))) note('call link is not a ten-digit number: ' + $('card-call').getAttribute('href'), text);
      if ($('chat-drafts').children.length > 3) note('more than three drafts', text);
      $('re-in').value = text; $('re-go').click();
      if ($('re-box').hidden === $('re-alert').hidden) note('reply gave neither a request nor a reason', text);
      if (!$('re-box').hidden && !$('chat-alert').hidden && /^They sent/.test($('chat-alert').textContent) && text.trim().length < 6000) note('a request was written though she sent a number', text);
      if (!$('re-box').hidden && !$('re-out').textContent.endsWith(text.replace(/\r/g, '').trim().slice(-6000))) note('the request does not hold the chat', text);
      if ($('re-out').querySelector('*') || $('re-alert').querySelector('*')) note('reply rendered markup', text);
      $('re-count-in').value = text; $('re-count-in').dispatchEvent(new Event('input', { bubbles: true }));
      if (!/^\d+ (of \d+ )?characters?(\. Cut \d+\.)?$/.test($('re-count').textContent)) note('length line is odd: ' + $('re-count').textContent, text);
      $('use-in').value = text; $('use-go').click();
      if (/NaN|Infinity|undefined/.test($('tool-usage').textContent.replace(text, '')) && !/NaN|Infinity|undefined/.test(text)) note('usage shows a broken value', text);
      if ($('use-stats').hidden && !$('use-note').textContent) note('usage gave no message', text);
      for (const id of ['use-req-meter', 'use-usd-meter']) { const w = $(id).firstElementChild.style.width; if (w && !/^\d+(\.\d+)?%$/.test(w)) note('meter width is ' + w, text); }
      const field = pick(numberFields), typed = pick(numbers);
      $(field).value = typed; $(field).dispatchEvent(new Event('input', { bubbles: true }));
      const cost = $('tool-cost').textContent;
      if (/NaN|Infinity|undefined|e\+/.test(cost)) note('cost shows a broken value after ' + field + '=' + typed, cost.slice(0, 200));
      for (const bar of document.querySelectorAll('#c-chart path.bar')) if (/NaN|Infinity|undefined/.test(bar.getAttribute('d'))) { note('chart bar path is broken after ' + field + '=' + typed, bar.getAttribute('d')); break; }
      if (!$('c-set').hidden && !/^python3 ~\/Documents\/claudekey\.py (rates [\d.]+ [\d.]+|cap --dollars \d+)$/.test($('c-rates').textContent) ) note('rates command is odd: ' + $('c-rates').textContent, typed);
      if (!$('c-set').hidden && !/^python3 ~\/Documents\/claudekey\.py cap --dollars \d+$/.test($('c-cap').textContent)) note('limit command is odd: ' + $('c-cap').textContent, typed);
    } catch (error) { note('threw ' + error, text); }
    if (window.hacked) { note('pasted markup ran', text); window.hacked = 0; }
  }
  // the command builder: whatever is typed, the command stays plain
  const tasks = JSON.parse($('tasks').textContent);
  const nasty = ['; rm -rf ~', '$(reboot)', '`id`', 'a && b', 'a | b', '> x', '"q"', "'q'", '\\', '\n', '--save-anyway', '-x', '../../etc/passwd', 'ünïcödé', '😀', ' ', '', '0', '225 555 0100', '+1 (225) 555-0100', 'x'.repeat(500)];
  for (const task of tasks) {
    $('task').value = task.id; $('task').dispatchEvent(new Event('change', { bubbles: true }));
    for (let i = 0; i < 60; i++) {
      for (const input of $('task-form').querySelectorAll('input[type=text]')) input.value = pick(nasty) + (rnd() < 0.5 ? pick(nasty) : '');
      for (const box of $('task-form').querySelectorAll('input[type=checkbox]')) box.checked = rnd() < 0.5;
      $('task-form').dispatchEvent(new Event('input', { bubbles: true }));
      const built = $('built').textContent, href = $('run').getAttribute('href');
      if (built && !/^[A-Za-z0-9 ._,~\/-]+$/.test(built)) note('builder made an unsafe command for ' + task.id, built);
      if (built && built.indexOf('python3 ~/Documents/claudekey.py ' + task.base) !== 0) note('builder command does not start with its task for ' + task.id, built);
      if (built && !task.danger && href !== 'ashell:' + encodeURIComponent(built)) note('run link differs from the shown command for ' + task.id, built + ' vs ' + href);
      if (!built && $('run').getAttribute('aria-disabled') !== 'true') note('run is on with no command for ' + task.id, '');
      if (built.length > 700) note('builder command is very long for ' + task.id, built.length);
    }
  }
  return problems;
}, rounds);
// addresses and backups: whatever arrives, the tag always does one of three things and nothing odd is shown or kept
const more = await page.evaluate(async rounds => {
  const $ = id => document.getElementById(id), problems = [];
  let seed = 99; const rnd = () => { seed = (seed * 1103515245 + 12345) & 0x7fffffff; return seed / 0x7fffffff; }; const pick = list => list[Math.floor(rnd() * list.length)];
  const note = (what, text) => { if (problems.length < 12) problems.push(what + ' <= ' + JSON.stringify(text).slice(0, 300)); };
  const tagLinks = [$('again').getAttribute('href'), 'ashell:' + encodeURIComponent('python3 ~/Documents/claudekey.py go'), $('t-latest').getAttribute('href')];
  const words = ['valid', 'busy', 'billing', 'spend_limit', 'no_permission', 'none', 'blocked', 'shape', 'not_saved', 'bad_key', 'needs_workspace', 'rejected', 'service_down', 'offline', 'timeout', 'cut_off', 'tls', 'unexpected', 'ok', 'no_model', 'capped',
    'constructor', '__proto__', 'hasOwnProperty', 'x', '', '<img src=x onerror=window.hacked=1>', 'VALID', 'valid ', '%', '%E0%A4%A', '\u0000'];
  const versions = ['1.5.0', '1%2E5%2E0', '1.4.9', '0.0.0', '999.999.999', '1000.0.0', '1.5', 'a.b.c', '1.5.0.0', '-1.0.0'], counts = ['0', '1', '39', '40', '999', '1000', '-1', '', 'x', '4e1'];
  const look = what => {
    const href = $('go').getAttribute('href'), shown = $('result').hidden ? '' : $('result').textContent;
    if (tagLinks.indexOf(href) < 0) note('the tag has an odd link ' + href, what);
    if (!$('go-title').textContent || !$('hello-title').textContent || !$('hello-text').textContent) note('the tag or heading is empty', what);
    if (/undefined|NaN|\[object|null/.test(shown + $('go').textContent + $('hello-title').textContent + $('hello-text').textContent)) note('a broken word is shown', what);
    if ($('result').querySelector('img,script')) note('markup in the result', what);
    if (!$('result').hidden && $('facts').children.length < 3) note('a result with too few lines', what);
    if (!$('result-next').hidden && !/^https:\/\/platform\.claude\.com\//.test($('result-next').getAttribute('href'))) note('odd next link', what);
    if (window.hacked) { note('markup ran', what); window.hacked = 0; }
  };
  for (let n = 0; n < rounds; n += 1) {
    if (rnd() < 0.2) localStorage.clear();
    const hash = rnd() < 0.7 ? '#setup-' + [pick(versions), pick(counts), pick(counts), pick(['ok', 'problem', 'OK', '']), pick(words)].join(pick(['-', '-', '-', '--', '%2D'])) : '#tested-' + pick(words) + pick(['', '', '%2E']);
    await new Promise(done => { const t = setTimeout(done, 60); window.addEventListener('hashchange', () => { clearTimeout(t); setTimeout(done, 0); }, { once: true }); location.hash = hash; });
    look(hash);
    const junk = () => pick([null, 1, -1, 'x', [], {}, true, '1.5.0', 'valid', 'ok', 40, [true, 'x'], [{ name: 'a', command: 'python3 ~/Documents/claudekey.py usage' }], [{ name: 5, command: 'rm' }], [{ name: '<b>', command: 'python3 ~/Documents/claudekey.py usage; rm' }]]);
    const kept = { claudekey: 1, steps: junk(), favs: junk(), theme: junk(), size: junk(), last: rnd() < 0.5 ? junk() : { version: pick(['1.5.0', '1.4.0', junk()]), passed: pick([40, 0, junk()]), total: pick([40, 0, junk()]), plus: pick(['ok', 'problem', junk()]), key: pick(words), at: pick([Date.now(), 1e20, -1, junk()]), tested: pick(['', 'ok', 'none', pick(words), junk()]) } };
    $('bk-in').value = rnd() < 0.1 ? JSON.stringify(kept).slice(0, 40) : JSON.stringify(kept); $('bk-load').click();
    look(kept);
    for (const code of document.querySelectorAll('#favs code')) if (!/^python3 ~\/Documents\/claudekey\.py [A-Za-z0-9 ._,~\/-]+$/.test(code.textContent)) note('a kept button holds an odd command', code.textContent);
    if (!/^(\d(\.\d+)? of 5 done\.|All five done\. You are set up\.)$/.test($('progress-text').textContent)) note('progress is odd: ' + $('progress-text').textContent, kept);
    for (const key of ['date', 'key', 'use']) { const box = $('rm-' + key); if (key === 'date') box.value = pick(['', '2027-02-29', '2028-02-29', '9999-12-31', '0001-01-01', '2027-06-15']); else box.checked = rnd() < 0.6; box.dispatchEvent(new Event('change', { bubbles: true })); }
    const save = $('rm-save').getAttribute('href');
    if (save !== '#tools') { const cal = decodeURIComponent(save.split(',').slice(1).join(',')); if (/NaN|undefined|Invalid/.test(cal) || !/^BEGIN:VCALENDAR\r\n[\s\S]*END:VCALENDAR\r\n$/.test(cal) || (cal.match(/DTSTART;VALUE=DATE:\d{8}\r/g) || []).length !== (cal.match(/BEGIN:VEVENT/g) || []).length) note('calendar file is odd', cal); }
    else if (!$('rm-note').textContent) note('no calendar file and no reason', $('rm-date').value);
  }
  return problems;
}, Math.ceil(rounds / 4));
out.push(...more);
site.closeAllConnections(); site.close();
for (const e of errors.slice(0, 5)) console.log('PAGE ERROR ' + e);
for (const p of out) console.log('PROBLEM ' + p);
console.log(`fuzz rounds: ${rounds}, problems: ${out.length}, page errors: ${errors.length}` + (process.env.ENGINE === 'webkit' ? ', engine: Safari (WebKit)' : ''));
await browser.close();
process.exit(out.length || errors.length ? 1 : 0);
