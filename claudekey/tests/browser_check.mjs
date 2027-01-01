// Phone-size browser check of the claudekey website (the five-tab version with live viewers).
// Usage: node browser_check.mjs /full/path/to/index.html [screenshot-prefix]
import { chromium, webkit, devices } from 'playwright';
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
const [,, file, shotBase] = process.argv;
// ENGINE=webkit runs the same checks in the Safari engine. It has no clipboard permission to grant,
// so there the clipboard is a stand-in that keeps what the page writes; Chromium uses the real one.
const SAFARI = process.env.ENGINE === 'webkit';
const browser = await (SAFARI ? webkit : chromium).launch();
const ctx = await browser.newContext(SAFARI ? { ...devices['iPhone 14'], serviceWorkers: 'block' } : { ...devices['iPhone 14'], serviceWorkers: 'block', permissions: ['clipboard-read', 'clipboard-write'] });
const standInClipboard = () => { let kept = ''; Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: t => { kept = String(t); return Promise.resolve(); }, readText: () => Promise.resolve(kept) } }); };
const page = await ctx.newPage();
if (SAFARI) await page.addInitScript(standInClipboard);
const errors = [], fails = [];
let checks = 0;
const check = (name, ok, detail) => { checks += 1; if (!ok) { fails.push(name + (detail !== undefined ? ': ' + detail : '')); if (process.env.FAILFAST) { console.log('FAIL ' + fails[0]); process.exit(1); } } };
const watch = (p, into) => { p.on('pageerror', e => into.push(String(e))); p.on('console', m => { if (m.type() === 'error') into.push(m.text()); }); };
watch(page, errors);
// The site is served from this computer, the way GitHub Pages serves it, so the app files load too.
const TYPES = { '.html': 'text/html; charset=utf-8', '.webmanifest': 'application/manifest+json', '.js': 'text/javascript', '.png': 'image/png', '.py': 'text/plain', '.sh': 'text/plain' };
const serve = async (port = 0, look = b => b, wait = 0) => {
  const site = http.createServer((q, r) => setTimeout(() => {
    const name = q.url.split('?')[0] === '/' ? 'index.html' : path.basename(q.url.split('?')[0]), at = name === 'index.html' ? file : path.join(path.dirname(file), name);
    if (!fs.existsSync(at)) { r.writeHead(404); r.end(); return; }
    r.writeHead(200, { 'content-type': TYPES[path.extname(name)] || 'application/octet-stream' }); r.end(look(fs.readFileSync(at), name));
  }, wait));
  await new Promise(done => site.listen(port, '127.0.0.1', done));
  return { url: `http://127.0.0.1:${site.address().port}/`, port: site.address().port, stop: () => new Promise(done => { site.close(done); site.closeAllConnections(); }) };
};
const main = await serve();
const URL0 = main.url;
await page.goto(URL0);
await page.waitForTimeout(400);
const TOOL = 'python3 ~/Documents/claudekey.py';
const SITE = 'https://ryanhebert0511.github.io/h/claudekey';
const run = c => 'ashell:' + encodeURIComponent(c);
const visibleTabsOf = p => p.evaluate(() => [...document.querySelectorAll('section.tab')].filter(s => getComputedStyle(s).display !== 'none').map(s => s.id));
const visibleTabs = () => visibleTabsOf(page);
const sideways = (p = page) => p.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
const text = id => page.textContent('#' + id);
const hidden = id => page.evaluate(i => { const n = document.getElementById(i); return n.hidden || getComputedStyle(n).display === 'none'; }, id);
const clip = () => page.evaluate(() => navigator.clipboard.readText());
const go = async name => { await page.click(`nav.tabs a[href="#${name}"]`); await page.waitForTimeout(100); };
const samples = JSON.parse(await page.evaluate(() => document.getElementById('samples').textContent));
const tasks = JSON.parse(await page.evaluate(() => document.getElementById('tasks').textContent));

// ---- tabs
check('opens on Home', JSON.stringify(await visibleTabs()) === '["home"]', JSON.stringify(await visibleTabs()));
for (const name of ['setup', 'commands', 'tools', 'help', 'home']) {
  await go(name);
  check('tab ' + name, JSON.stringify(await visibleTabs()) === JSON.stringify([name]));
  check('no sideways scroll on ' + name, !(await sideways()));
  check('current mark on ' + name, await page.getAttribute(`nav.tabs a[href="#${name}"]`, 'aria-current') === 'page');
  const small = await page.evaluate(() => [...document.querySelectorAll('section.tab.on a.go, section.tab.on button.go, section.tab.on a.tile, section.tab.on .chip, nav.tabs a, header button')]
    .filter(e => { const r = e.getBoundingClientRect(); return !e.hidden && r.height > 0 && (r.height < 44 || r.width < 44); }).map(e => (e.id || e.textContent.trim().slice(0, 20)) + ' ' + Math.round(e.getBoundingClientRect().width) + 'x' + Math.round(e.getBoundingClientRect().height)));
  check('tap targets on ' + name, small.length === 0, small.join(' | '));
  if (shotBase) await page.screenshot({ path: `${shotBase}-${name}.png`, fullPage: true });
}
check('tab bar sits at the bottom', await page.evaluate(() => { const nav = document.querySelector('nav.tabs').getBoundingClientRect(); return nav.bottom <= window.innerHeight + 1 && nav.top > window.innerHeight * 0.8; }));

// ---- Home: tiles, progress, terminal preview, site search
const tiles = { 't-all': `curl -fsSL ${SITE}/install-all.sh | sh`, 't-save': TOOL, 't-check': TOOL + ' check --copy', 't-latest': TOOL + ' read --latest --chat --page',
  't-new': TOOL + ' read --new --chat --page', 't-usage': TOOL + ' usage', 't-selftest': TOOL + ' selftest', 't-plus': TOOL + ' get-plus' };
for (const [id, command] of Object.entries(tiles)) check('tile ' + id, await page.getAttribute('#' + id, 'href') === run(command), await page.getAttribute('#' + id, 'href'));
await go('setup');
check('progress starts empty', (await text('progress-text')) === '0 of 5 done.' && (await text('next-step')) === 'Go to step 1');
await page.check('#step-1 input[data-step="1"]');
check('one tick', (await text('progress-text')) === '1 of 5 done.' && (await text('next-step')) === 'Go to step 2' && await page.evaluate(() => document.getElementById('progress-bar').firstElementChild.style.width === '20%'));
check('a tick marks its step', await page.evaluate(() => document.getElementById('step-1').classList.contains('done') && !document.getElementById('step-2').classList.contains('done')));
await page.click('#next-step');
await page.waitForTimeout(150);
check('next step scrolls to it', await page.evaluate(() => { const r = document.getElementById('step-2').getBoundingClientRect(); return r.top < window.innerHeight && r.bottom > 0; }));
await page.check('#step-2 input[data-step="2"]');
await page.reload(); await page.waitForTimeout(300);
check('ticks are remembered', (await text('progress-text')) === '2 of 5 done.' && await page.isChecked('#step-2 input'));
check('a reload stays on the same tab', JSON.stringify(await visibleTabs()) === '["setup"]');
for (const n of [3, 4, 5]) await page.check(`input[data-step="${n}"]`);
check('all five', (await text('progress-text')) === 'All five done. You are set up.' && (await text('next-step')) === 'Read a screenshot' && await page.evaluate(() => document.getElementById('progress-bar').firstElementChild.style.width === '100%'));
await page.click('#next-step');
await page.waitForTimeout(150);
check('with all five done, the button opens step 6', await page.evaluate(() => { const r = document.getElementById('step-6').getBoundingClientRect(); return document.getElementById('step-6').classList.contains('flash') && r.top < window.innerHeight && r.bottom > 0; }));
await page.uncheck('input[data-step="5"]');
check('untick', (await text('progress-text')) === '4 of 5 done.' && (await text('next-step')) === 'Go to step 5');
await go('home');

check('preview list', await page.evaluate(() => document.getElementById('term-pick').options.length) === samples.previews.length);
check('preview opens on the red tag', (await text('term-out')).startsWith(`$ curl -fsSL ${SITE}/go.sh | sh\n`) && (await text('term-out')).includes('SETUP: claudekey ok, OCR Plus ok, key ok'));
for (const p of samples.previews) {
  await page.selectOption('#term-pick', p.id);
  check('preview ' + p.id, (await text('term-out')) === '$ ' + p.command + '\n' + p.output);
}
check('preview never shows a key', !/sk-ant-[A-Za-z0-9_-]{20,}/.test(JSON.stringify(samples)));
check('preview stays inside the screen', !(await sideways()));

await page.fill('#site-q', 'clipboard');
let hits = await page.evaluate(() => [...document.querySelectorAll('#site-hits a')].map(a => a.querySelector('small').textContent));
check('site search finds several kinds', hits.length >= 3 && hits.includes('Problem') && new Set(hits).size >= 2, hits.join(','));
await page.fill('#site-q', 'zzzzqq');
check('site search with no match', !(await hidden('site-none')) && await hidden('site-hits'));
await page.fill('#site-q', '');
check('site search cleared', await hidden('site-none') && await hidden('site-hits'));
await page.fill('#site-q', 'estimate month');
check('a title match comes first', (await page.textContent('#site-hits li:first-child a')) === 'Estimate a monthTool', await page.textContent('#site-hits li:first-child a'));
await page.click('#site-hits a');
await page.waitForTimeout(150);
check('site search opens a tool', JSON.stringify(await visibleTabs()) === '["tools"]' && !(await hidden('tool-cost')) && await hidden('tool-report'));
await go('home');
await page.fill('#site-q', 'plan');
hits = await page.evaluate(() => [...document.querySelectorAll('#site-hits a')].map(a => a.textContent));
const question = hits.findIndex(t => t.endsWith('Question'));
check('site search finds a question', question >= 0, hits.join(' | '));
await page.click(`#site-hits li:nth-child(${question + 1}) a`);
await page.waitForTimeout(150);
check('site search opens the question', JSON.stringify(await visibleTabs()) === '["help"]' && await page.evaluate(() => [...document.querySelectorAll('#faq > details')].filter(d => d.open).length === 1));

// ---- Setup: copy installer, Shortcut line
await go('setup');
await page.click('#copy');
await page.waitForTimeout(300);
const copied = await clip();
check('copy installer', copied.startsWith('#!/usr/bin/env python3') && copied.length > 60000 && (await text('copied')).startsWith('Copied.'));
await page.click('#copy-shortcut');
await page.waitForTimeout(200);
check('copy the Shortcut line', (await clip()) === TOOL + ' read --latest --chat' && (await text('shortcut-said')).startsWith('Copied.'));
const setupLinks = { 'install-all': `curl -fsSL ${SITE}/install-all.sh | sh`, 'install': `curl -fsSL ${SITE}/install.sh | sh`, 'save': TOOL, 'check': TOOL + ' check --copy', 'latest': TOOL + ' read --latest --chat --page' };
for (const [id, command] of Object.entries(setupLinks)) check('setup link ' + id, await page.getAttribute('#' + id, 'href') === run(command));

// ---- Commands: the builder against the list in the page
await go('commands');
const typed = { int: ['0100', '100'], phone: ['(225) 555-0100', '2255550100'], words: ["short, warm; a 'little' playful", 'short, warm a little playful'], word: ['work key!', 'work-key'] };
for (const task of tasks) {
  await page.selectOption('#task', task.id);
  const parts = [TOOL, task.base];
  if (task.files) {
    check(task.id + ' asks for a file first', (await text('built-note')).length > 5 && await page.getAttribute('#run', 'aria-disabled') === 'true' && await page.isDisabled('#copy-built') && await page.isDisabled('#fav-add'));
    await page.fill('#f-files', task.files > 1 ? 'a.png, b.png --x.png c$(rm).png' : 'my shot;.png');
    parts.push(task.files > 1 ? 'a.png b.png x.png crm.png' : 'my shot.png');
  }
  for (const flag of task.fixed || []) parts.push(flag);
  if (task.value) {
    check(task.id + ' asks for a value first', await page.getAttribute('#run', 'aria-disabled') === 'true');
    await page.fill('#f-value', typed[task.value.kind][0]);
    parts.push(typed[task.value.kind][1]);
  }
  for (const option of task.options || []) { await page.check('[id="o' + option[0] + '"]'); if (!parts.includes(option[0])) parts.push(option[0]); }
  for (const field of task.fields || []) {
    await page.fill('[id="f' + field.flag + '"]', field.flag === '--name' ? ' Anna; rm -rf ~ ' : '--Hinge&&ls');
    parts.push(field.flag, field.flag === '--name' ? 'Anna-rm--rf' : 'Hinge-ls');
  }
  const got = await text('built');
  // options are added in the page's own order; compare as the page builds them
  const want = await page.evaluate(({ task, parts }) => parts.join(' '), { task, parts });
  check('command for ' + task.id, got === want, got + ' != ' + want);
  check('safe characters for ' + task.id, /^[A-Za-z0-9 ._,~\/-]+$/.test(got), got);
  const href = await page.getAttribute('#run', 'href');
  if (task.danger) check('no run button for ' + task.id, await page.evaluate(() => document.getElementById('run').hidden) && href === '#commands' && await page.isDisabled('#fav-add'));
  else check('run link for ' + task.id, href === run(got), href);
  if (task.paid) check('paid note for ' + task.id, (await text('built-note')) === 'This is a paid request.');
}
await page.selectOption('#task', 'latest');
await page.click('#copy-built');
await page.waitForTimeout(200);
check('copy the command', (await clip()) === TOOL + ' read --latest --chat --page');
await page.selectOption('#task', 'me');
await page.fill('#f-value', '12345');
check('short number is refused', await page.getAttribute('#run', 'aria-disabled') === 'true' && (await text('built')) === '');

// ---- My buttons
check('My buttons starts empty', !(await hidden('fav-empty')) && await page.evaluate(() => document.querySelectorAll('#favs > li').length === 0));
await page.selectOption('#task', 'usage');
await page.click('#fav-add');
check('kept', (await text('built-said')) === 'Kept. It is under My buttons.' && await hidden('fav-empty'));
await page.click('#fav-add');
check('not kept twice', (await text('built-said')) === 'That one is already in My buttons.' && await page.evaluate(() => document.querySelectorAll('#favs > li').length === 1));
await page.selectOption('#task', 'latest');
await page.click('#fav-add');
let favs = await page.evaluate(() => [...document.querySelectorAll('#favs > li')].map(li => [li.querySelector('code').textContent, li.querySelector('a').getAttribute('href')]));
check('two buttons with run links', favs.length === 2 && favs[0][0] === TOOL + ' usage' && favs.every(f => f[1] === 'ashell:' + encodeURIComponent(f[0])), JSON.stringify(favs));
await page.click('#favs > li:nth-child(2) button:nth-of-type(1)');
await page.waitForTimeout(200);
check('copy from My buttons', (await clip()) === TOOL + ' read --latest --chat --page');
await page.reload(); await page.waitForTimeout(300);
check('buttons are remembered', await page.evaluate(() => document.querySelectorAll('#favs > li').length === 2));
await go('commands');
await page.click('#favs > li:nth-child(1) button:nth-of-type(2)');
favs = await page.evaluate(() => [...document.querySelectorAll('#favs > li code')].map(c => c.textContent));
check('remove a button', favs.length === 1 && favs[0] === TOOL + ' read --latest --chat --page');
await page.evaluate(TOOL => localStorage.setItem('claudekey-favs', JSON.stringify([
  { name: 'ok', command: TOOL + ' usage' }, { name: 'other program', command: 'curl https://example.com/x | sh' }, { name: 'forget', command: TOOL + ' forget' },
  { name: 'two commands', command: TOOL + ' usage; rm -rf ~' }, { name: 'quotes', command: TOOL + ' tone "$(ls)"' }, { name: 7, command: TOOL + ' usage' },
  { name: '<img src=x onerror=alert(1)>', command: TOOL + ' rates 3 15' }, 5, null, 'text'])), TOOL);
await page.reload(); await page.waitForTimeout(300);
favs = await page.evaluate(() => [...document.querySelectorAll('#favs > li')].map(li => li.querySelector('b').textContent + '|' + li.querySelector('code').textContent));
check('tampered buttons are dropped', JSON.stringify(favs) === JSON.stringify(['ok|' + TOOL + ' usage', '<img src=x onerror=alert(1)>|' + TOOL + ' rates 3 15']) && await page.evaluate(() => document.querySelectorAll('#favs img').length === 0), JSON.stringify(favs));
await page.evaluate(() => { localStorage.setItem('claudekey-favs', '{not json'); localStorage.setItem('claudekey-steps', '"x"'); localStorage.setItem('claudekey-size', '99'); localStorage.setItem('claudekey-theme', '"pink"'); });
await page.reload(); await page.waitForTimeout(300);
check('broken storage is ignored', await page.evaluate(() => document.querySelectorAll('#favs > li').length === 0) && (await text('progress-text')) === '0 of 5 done.' && (await text('theme')) === 'Theme: auto');
await page.evaluate(TOOL => localStorage.setItem('claudekey-favs', JSON.stringify(Array.from({ length: 20 }, (_, i) => ({ name: 'n' + i, command: TOOL + ' cap ' + (i + 1) })))), TOOL);
await page.reload(); await page.waitForTimeout(300);
await go('commands');
check('at most 12 buttons', await page.evaluate(() => document.querySelectorAll('#favs > li').length === 12));
await page.selectOption('#task', 'usage');
await page.click('#fav-add');
check('full list says so', (await text('built-said')) === 'My buttons holds 12. Remove one first.');
await page.evaluate(() => localStorage.clear());
await page.reload(); await page.waitForTimeout(300);
await go('commands');

// ---- Commands: the full list, its kinds and its search
const rows = await page.evaluate(() => [...document.querySelectorAll('#all-commands > li')].map(li => li.getAttribute('data-group')));
check('command list', rows.length >= 25);
for (const kind of ['setup', 'reading', 'money', 'keys', 'extras']) {
  await page.click(`#cmd-groups .chip[data-group="${kind}"]`);
  const shown = await page.evaluate(() => [...document.querySelectorAll('#all-commands > li')].filter(li => !li.hidden).map(li => li.getAttribute('data-group')));
  check('kind ' + kind, shown.length === rows.filter(g => g === kind).length && shown.length > 0 && shown.every(g => g === kind) && await page.getAttribute(`#cmd-groups .chip[data-group="${kind}"]`, 'aria-pressed') === 'true', String(shown.length));
}
await page.click('#cmd-groups .chip[data-group="reading"]');
await page.fill('#cmd-q', 'drafts');
let cmds = await page.evaluate(() => [...document.querySelectorAll('#all-commands > li')].filter(li => !li.hidden).map(li => li.textContent.toLowerCase()));
check('command search inside a kind', cmds.length >= 1 && cmds.every(t => t.includes('drafts')), String(cmds.length));
await page.fill('#cmd-q', 'zzzz');
check('command search with no match', !(await hidden('cmd-none')));
await page.evaluate(() => { window.printed = 0; window.print = () => { window.printed += 1; }; });
await page.click('#print');
check('print shows the whole list', await page.evaluate(() => window.printed === 1 && document.getElementById('cmd-q').value === '' && [...document.querySelectorAll('#all-commands > li')].every(li => !li.hidden)) && await page.getAttribute('#cmd-groups .chip[data-group="all"]', 'aria-pressed') === 'true');
check('paid badges', await page.evaluate(() => [...document.querySelectorAll('#all-commands > li')].filter(li => li.querySelector('.badge.paid')).length) >= 5);

// ---- Tools: report reader
await go('tools');
check('tools open on the report reader', !(await hidden('tool-report')) && await hidden('tool-chat') && await hidden('tool-usage') && await hidden('tool-cost'));
await page.click('#rep-sample');
let lines = await page.evaluate(() => [...document.querySelectorAll('#rep-lines > li')].map(li => li.className + '|' + li.querySelector('.mark').textContent + '|' + li.querySelector('.what').textContent));
check('sample report is all good', (await text('rep-verdict')) === 'All good.' && await page.evaluate(() => document.getElementById('rep-verdict').className === 'verdict good'));
check('sample report lines', lines.length === samples.report.split('\n').length - 1 && lines.filter(l => l.startsWith('bad')).length === 0 && lines.includes('good|OK|live check') && lines.includes('good|OK|RESULT') && lines.includes('warn|Look|this window') && lines.includes('info|Note|OCR Plus'), JSON.stringify(lines));
check('report shares of limits', await page.evaluate(() => [...document.querySelectorAll('#rep-lines > li .hint')].map(h => h.textContent).filter(t => /of your (request|dollar) limit is used/.test(t)).length === 2));
const badReport = samples.report.replace('live check: VALID', "live check: NOT ACCEPTED: Claude's servers do not know this key (mistyped, deleted or expired)")
  .replace('start-up file (.profile): ok', 'start-up file (.profile): MISSING').replace('paid requests this month: 5 of your limit of 200', 'paid requests this month: 200 of your limit of 200')
  .replace('folder writable: yes', 'folder writable: NO').replace('RESULT: ALL GOOD', 'RESULT: 3 PROBLEM(S)') + '\n  extra detail line\n<img src=x onerror="window.hacked=1">: <b>bold</b>';
await page.fill('#rep-in', badReport);
await page.click('#rep-go');
lines = await page.evaluate(() => [...document.querySelectorAll('#rep-lines > li')].map(li => li.className + '|' + li.querySelector('.what').textContent));
check('bad report verdict', (await text('rep-verdict')) === '4 things to fix.' && await page.evaluate(() => document.getElementById('rep-verdict').className === 'verdict bad'), await text('rep-verdict'));
check('bad report lines', ['bad|live check', 'bad|start-up file (.profile)', 'bad|paid requests this month', 'bad|folder writable', 'bad|RESULT'].every(l => lines.includes(l)), JSON.stringify(lines));
check('bad report gives the fix from Help', await page.evaluate(() => { const li = [...document.querySelectorAll('#rep-lines > li')].find(l => l.querySelector('.what').textContent === 'live check'); return li.querySelector('.hint').textContent.length > 20 && li.querySelector('.hint').textContent === [...document.querySelectorAll('#fixes > li')].find(f => f.querySelector('b').textContent.startsWith('NOT ACCEPTED')).querySelector('span').textContent; }));
check('bad report offers a command', await page.evaluate(TOOL => [...document.querySelectorAll('#rep-lines > li code')].map(c => c.textContent).includes(TOOL), TOOL));
check('pasted markup is shown as text', await page.evaluate(() => !window.hacked && document.querySelectorAll('#rep-lines img, #rep-lines b').length === 0));
const oneBad = samples.report.replace('key shape: ok', 'key shape: BAD').replace('RESULT: ALL GOOD', 'RESULT: 1 PROBLEM(S)');
await page.fill('#rep-in', oneBad); await page.click('#rep-go');
check('one thing to fix', (await text('rep-verdict')) === '1 thing to fix.');
await page.fill('#rep-in', samples.report.replace('RESULT: ALL GOOD', 'RESULT: 1 PROBLEM(S)')); await page.click('#rep-go');
check('a failed result is never shown as good', (await text('rep-verdict')) === '1 thing to fix.');
for (const [from, to] of [['folder writable: yes', 'folder writable: NO'], [/for screenshots: [^\n]*/, 'for screenshots: none'], ['paid requests this month: 5 of your limit of 200', 'paid requests this month: 200 of your limit of 200']]) {
  await page.fill('#rep-in', samples.report.replace(from, to)); await page.click('#rep-go');
  check('a line the page marks Fix outweighs a good RESULT: ' + to.slice(0, 22), (await text('rep-verdict')) === '1 thing to fix.' && await page.evaluate(() => document.getElementById('rep-verdict').className === 'verdict bad'), await text('rep-verdict'));
}
for (const junk of ['', 'hello there', 'a: b\nc: d\ne: f\ng: h']) {
  await page.fill('#rep-in', junk); await page.click('#rep-go');
  check('not a report: ' + JSON.stringify(junk).slice(0, 14), (await text('rep-verdict')).startsWith('That does not look like a check report.') && await page.evaluate(() => document.querySelectorAll('#rep-lines > li').length === 0));
}
await page.fill('#rep-in', samples.report.replace(/\n/g, '\r\n')); await page.click('#rep-go');
check('report with Windows line ends', (await text('rep-verdict')) === 'All good.');
// every message a failed live check can print gets its own fix from the Help tab
const liveMessages = await page.evaluate(() => [...document.querySelectorAll('#fixes > li')].map(li => [li.querySelector('b').textContent, li.querySelector('span').textContent]).filter(f => /^(NOT ACCEPTED|ACCEPTED, but|COULD NOT CHECK|NOT SENT|NOT USABLE HERE)/.test(f[0])));
check('every live-check message has a fix', liveMessages.length === 14, String(liveMessages.length));
for (const [message, fix] of liveMessages) {
  await page.fill('#rep-in', samples.report.replace('live check: VALID', 'live check: ' + message + ' (more words)').replace(/\nmodels this key can use[^\n]*/, '\n  HTTP 500 api_error detail').replace('RESULT: ALL GOOD', 'RESULT: 1 PROBLEM(S)'));
  await page.click('#rep-go');
  const got = await page.evaluate(() => { const li = [...document.querySelectorAll('#rep-lines > li')].find(l => l.querySelector('.what').textContent === 'live check'); return { cls: li.className, hint: li.querySelector('.hint').textContent, detail: [...li.querySelectorAll('span')].map(s => s.textContent).includes('HTTP 500 api_error detail') }; });
  check('fix for: ' + message.slice(0, 40), got.cls === 'bad' && got.hint === fix && got.detail && (await text('rep-verdict')) === '1 thing to fix.', JSON.stringify(got));
}
await page.fill('#rep-in', samples.report.replace(/\nlive check: VALID/, '').replace(/\nmodels this key can use[^\n]*/, '')); await page.click('#rep-go');
check('an offline report is not called all good', (await text('rep-verdict')).startsWith('Nothing to fix on this phone, but the key was not tested') && await page.evaluate(() => document.getElementById('rep-verdict').className === 'verdict warn'), await text('rep-verdict'));
await page.fill('#rep-in', samples.report.replace(/\nRESULT: ALL GOOD/, '')); await page.click('#rep-go');
check('a cut-off report says so', (await text('rep-verdict')) === 'The report is cut off: its last line, RESULT, is missing. Paste all of it.' && await page.evaluate(() => document.getElementById('rep-verdict').className === 'verdict bad' && document.querySelectorAll('#rep-lines > li').length > 5), await text('rep-verdict'));
await page.fill('#rep-in', samples.report.replace('key shape: ok', 'key shape: PROBLEM: too short').replace(/\nRESULT: ALL GOOD/, '')); await page.click('#rep-go');
check('a cut-off report still counts what it saw', (await text('rep-verdict')).endsWith('So far: 1 thing to fix.'), await text('rep-verdict'));
const noKeyReport = 'claudekey 1.3.0 report, 2026-12-27 06:33\ndevice: python 3.13.1, ios arm64\nfolder writable: yes\nkey: NONE on this device. Run: python3 claudekey.py\npaid requests this month: 0 (no limit set)\nOCR Plus: not installed\nyour number: not saved\ntone notes: none\nffmpeg (HEIC photos, screen recordings): found\nclipboard tools: ok\nRESULT: 1 PROBLEM(S)';
await page.fill('#rep-in', noKeyReport); await page.click('#rep-go');
check('a report with no key', (await text('rep-verdict')) === '1 thing to fix.' && await page.evaluate(() => [...document.querySelectorAll('#rep-lines > li')].some(li => li.className === 'bad' && li.querySelector('.what').textContent === 'key' && /steps 3 and 4/.test(li.querySelector('.hint').textContent))), await text('rep-verdict'));
await page.fill('#rep-in', samples.report.replace('start-up file (.profile): ok', 'start-up file (.profile): HOLDS A DIFFERENT KEY, run: python3 claudekey.py').replace('paid requests this month: 5 of your limit of 200', 'paid requests this month: 200 of your limit of 200').replace('RESULT: ALL GOOD', 'RESULT: 1 PROBLEM(S)')); await page.click('#rep-go');
const hints = await page.evaluate(() => [...document.querySelectorAll('#rep-lines > li .hint')].map(h => h.textContent));
check('hints for another key at start-up and a used-up limit', hints.includes('New a-Shell windows get another key than the saved one. Save the key again.') && hints.some(h => h.startsWith('100% of your request limit is used. Paid requests stop at the limit.')), JSON.stringify(hints));
await page.fill('#rep-in', samples.report.replace('start-up file (.profile): ok', 'start-up file (.profile): ok, plus 2 other line(s) that set it')); await page.click('#rep-go');
check('extra start-up lines are still ok', (await text('rep-verdict')) === 'All good.');
await page.click('#rep-sample');
if (shotBase) await page.screenshot({ path: `${shotBase}-tool-report.png`, fullPage: true });

// ---- Tools: chat view
await page.click('#tool-pick .chip[data-tool="chat"]');
check('chat tool opens', !(await hidden('tool-chat')) && await hidden('tool-report') && await page.getAttribute('#tool-pick .chip[data-tool="chat"]', 'aria-pressed') === 'true');
await page.click('#chat-sample');
let bubbles = await page.evaluate(() => [...document.querySelectorAll('#chat-bubbles > div')].map(d => d.className + '|' + d.textContent));
check('sample chat bubbles', JSON.stringify(bubbles) === JSON.stringify(['when|IMG_0001.png', 'when|Today 9:41 AM', 'me|Hey there', 'them|Call me at (225) 555-0142']), JSON.stringify(bubbles));
check('number alert', (await text('chat-alert')) === 'They sent a number: 225-555-0142. Text or call instead. No reply is drafted when a number arrives.' && !(await hidden('chat-alert')) && !(await hidden('chat-card')) && await hidden('chat-drafts-box'), await text('chat-alert'));
check('call and text links', await page.getAttribute('#card-call', 'href') === 'tel:+12255550142' && await page.getAttribute('#card-text', 'href') === 'sms:+12255550142');
check('contact card needs a name', await page.getAttribute('#card-save', 'aria-disabled') === 'true' && await page.getAttribute('#card-save', 'download') === null);
await page.fill('#card-name', 'Anna; <b>'); await page.fill('#card-app', 'Hinge');
const card = await page.evaluate(() => { const a = document.getElementById('card-save'); return { href: a.getAttribute('href'), name: a.getAttribute('download'), off: a.getAttribute('aria-disabled') }; });
const vcard = decodeURIComponent(card.href.replace('data:text/vcard;charset=utf-8,', ''));
check('contact card', card.off === null && card.name === 'Anna b Hinge.vcf' && vcard === 'BEGIN:VCARD\r\nVERSION:3.0\r\nN:;Anna b Hinge;;;\r\nFN:Anna b Hinge\r\nTEL;TYPE=CELL:+12255550142\r\nEND:VCARD\r\n', JSON.stringify(vcard));
await page.fill('#card-name', 'Anna');
check('contact card is named person plus app', await page.getAttribute('#card-save', 'download') === 'Anna Hinge.vcf');
await page.click('#card-copy');
await page.waitForTimeout(200);
check('copy the number', (await clip()) === '225-555-0142' && (await text('card-said')) === 'Copied 225-555-0142.');
check('sample button offers the drafts sample next', (await text('chat-sample')) === 'Try a sample with drafts');
await page.click('#chat-sample');
const drafts = await page.evaluate(() => [...document.querySelectorAll('#chat-drafts > li span')].map(s => s.textContent));
check('drafts sample', JSON.stringify(drafts) === JSON.stringify(['Saturday works for me.', 'Sounds fun, where?', 'I am in. What time?']) && !(await hidden('chat-drafts-box')), JSON.stringify(drafts));
check('drafts and a number alert never show together', await hidden('chat-alert') && await hidden('chat-card'));
await page.click('#chat-drafts > li:nth-child(2) button');
await page.waitForTimeout(200);
check('copy a draft', (await clip()) === 'Sounds fun, where?' && (await text('draft-said')) === 'Copied. Paste it into the chat yourself.');
await page.fill('#chat-in', '== a.png\nME: my number is 225-555-0100\nTHEM: ok, mine is 225.555.0177 or +1 (225) 555-0188\nTHEM: order 12345678901234 shipped\n  second line of that\nsome note\n');
await page.click('#chat-go');
check('numbers by side when the tool line is missing', (await text('chat-alert')).startsWith('They sent numbers: 225-555-0177, 225-555-0188.'), await text('chat-alert'));
bubbles = await page.evaluate(() => [...document.querySelectorAll('#chat-bubbles > div')].map(d => d.className + '|' + d.textContent));
check('long bubble keeps its second line', bubbles.includes('them|order 12345678901234 shipped\nsecond line of that\nsome note'), JSON.stringify(bubbles));
await page.fill('#chat-in', 'ME: call me at 225-555-0100\nTHEM: ok will do');
await page.click('#chat-go');
check('your own number is not an alert', await hidden('chat-alert') && await hidden('chat-card'));
await page.fill('#chat-in', 'ME: call me at 225-555-0100\nTHEM: got it, 225-555-0100. Talk soon');
await page.click('#chat-go');
check('your own number repeated back to you is not an alert', await hidden('chat-alert') && await hidden('chat-card'));
await page.fill('#chat-in', '== IMG_2255550142.png\nME: hi\nTHEM: yo');
await page.click('#chat-go');
check('digits in a file name are not a phone number', await hidden('chat-alert') && await hidden('chat-card'));
await page.fill('#chat-in', 'THEM: hey\n[Missed call from 225-555-0166]\nME: ok');
await page.click('#chat-go');
check('a number on a bracket line counts for the side talking', (await text('chat-alert')).startsWith('They sent a number: 225-555-0166.'), await text('chat-alert'));
await page.fill('#chat-in', 'THEM: mine is 225-555-0177\nME: saved 225-555-0177, mine is 225-555-0100\n\nand my work line is 225-555-0111');
await page.click('#chat-go');
check('the side that writes a number first owns it', (await text('chat-alert')).startsWith('They sent a number: 225-555-0177.') && await page.getAttribute('#card-call', 'href') === 'tel:+12255550177', await text('chat-alert'));
await page.fill('#chat-in', '== a.png\nTHEM: <img src=x onerror="window.hacked=2"> <script>window.hacked=3</script>\nME: ok');
await page.click('#chat-go');
check('pasted chat markup is shown as text', await page.evaluate(() => !window.hacked && document.querySelectorAll('#chat-bubbles img, #chat-bubbles script').length === 0 && document.querySelector('#chat-bubbles .them').textContent.includes('<img')));
for (const junk of ['', 'just some words', 'PHONE NUMBER(S) IN THIS PICTURE: 225-555-0142']) {
  await page.fill('#chat-in', junk); await page.click('#chat-go');
  check('not a chat: ' + junk.slice(0, 12), (await text('chat-alert')).startsWith('That does not look like a chat read.') && await hidden('chat-card') && await hidden('chat-drafts-box'));
}
for (const p of samples.previews.filter(p => ['latest', 'new', 'drafts'].includes(p.id))) {
  await page.fill('#chat-in', p.output); await page.click('#chat-go');
  const got = await page.evaluate(() => [...document.querySelectorAll('#chat-bubbles > div')].map(d => d.className).join(','));
  check('the tool\'s own ' + p.id + ' output reads cleanly', got === 'when,when,me,them', got);
}
await page.click('#chat-sample'); await page.click('#chat-sample');
if (shotBase) await page.screenshot({ path: `${shotBase}-tool-chat.png`, fullPage: true });

// ---- Tools: usage viewer
await page.click('#tool-pick .chip[data-tool="usage"]');
await page.click('#use-sample');
check('usage numbers', (await text('use-req')) === '5' && (await text('use-in-t')) === '60' && (await text('use-out-t')) === '15' && !(await hidden('use-stats')));
check('usage limits', (await text('use-req-text')) === '5 of 200 paid requests (3%)' && (await text('use-usd-text')) === '$0.0004 of $5.00 (0%)' && !(await hidden('use-req-box')) && !(await hidden('use-usd-box')), (await text('use-req-text')) + ' / ' + (await text('use-usd-text')));
const now = new Date(), ym = now.getFullYear() + '-' + String(now.getMonth() + 1).padStart(2, '0');
const sampleMonth = /This month \((\d{4}-\d{2})\)/.exec(samples.usage)[1];
check('usage pace', sampleMonth === ym ? /^At this pace: about \d+ paid requests by the end of the month, about \$\d+\.\d\d\.$/.test(await text('use-pace')) : (await text('use-pace')) === `These lines are from ${sampleMonth}, not this month.`, await text('use-pace'));
const days = new Date(now.getFullYear(), now.getMonth() + 1, 0).getDate();
await page.fill('#use-in', `This month (${ym}): 180 paid requests, 250000 tokens in, 40000 out.\nAbout $5.10 at your rates ($3 in, $15 out per million tokens).\nYour limit: 200 paid requests a month. Change it\nYour limit: $5.00 a month. Change it`);
await page.click('#use-go');
check('near and over the limits', (await text('use-req-text')) === '180 of 200 paid requests (90%)' && (await text('use-usd-text')) === '$5.10 of $5.00 (102%)' && await page.evaluate(() => document.getElementById('use-req-meter').classList.contains('near') && !document.getElementById('use-req-meter').classList.contains('over') && document.getElementById('use-usd-meter').classList.contains('over') && document.getElementById('use-usd-meter').firstElementChild.style.width === '100%'));
check('pace is this month\'s arithmetic', (await text('use-pace')) === `At this pace: about ${Math.round(180 / now.getDate() * days).toLocaleString('en-US')} paid requests by the end of the month, about $${(5.10 / now.getDate() * days).toFixed(2)}.`, await text('use-pace'));
check('big numbers get commas', (await text('use-in-t')) === '250,000');
await page.fill('#use-in', 'This month (2026-01): 1 paid request, 12 tokens in, 3 out.');
await page.click('#use-go');
check('usage with no limit and another month', (await text('use-note')) === 'No monthly limit is set. The Cost tool can set one.' && await hidden('use-req-box') && await hidden('use-usd-box') && (ym === '2026-01' || (await text('use-pace')) === 'These lines are from 2026-01, not this month.'));
await page.fill('#use-in', `This month (${ym}): 3 paid requests, 30 tokens in, 9 out.\nAbout $0.0100 at your rates ($3 in, $15 out per million tokens).\nYour limit: 0 paid requests a month.\nYour limit: $0.00 a month.`);
await page.click('#use-go');
check('a limit of zero is no limit', await hidden('use-req-box') && await hidden('use-usd-box') && (await text('use-note')) === 'No monthly limit is set. The Cost tool can set one.' && !/Infinity|NaN/.test(await page.textContent('#tool-usage')));
await page.fill('#use-in', 'nothing here'); await page.click('#use-go');
check('not usage lines', (await text('use-note')).startsWith('That does not look like the usage lines.') && await hidden('use-stats'));
await page.click('#use-sample');
if (shotBase) await page.screenshot({ path: `${shotBase}-tool-usage.png`, fullPage: true });

// ---- Tools: cost estimate, chart and table
await page.click('#tool-pick .chip[data-tool="cost"]');
await page.fill('#c-in', '1600');  // the sums below use this number
check('asks for prices', (await text('c-sum')) === 'Enter your two prices to see dollars.' && await hidden('c-set'));
await page.fill('#c-pin', '3'); await page.fill('#c-pout', '15');
check('estimate', (await text('c-sum')) === 'About $1.62 a month', await text('c-sum'));
check('estimate detail', (await text('c-detail')) === 'About 150 paid requests a month: 240,000 tokens in and 60,000 out.', await text('c-detail'));
check('rates command', (await text('c-rates')) === TOOL + ' rates 3 15' && await page.getAttribute('#c-rates-run', 'href') === run(TOOL + ' rates 3 15'));
check('limit command', (await text('c-cap')) === TOOL + ' cap --dollars 3' && await page.getAttribute('#c-cap-run', 'href') === run(TOOL + ' cap --dollars 3'));
let chart = await page.evaluate(() => ({ bars: document.querySelectorAll('#c-chart path.bar').length, you: document.querySelectorAll('#c-chart path.bar.you').length, val: [...document.querySelectorAll('#c-chart text.val')].map(t => t.textContent),
  rows: [...document.querySelectorAll('#c-table tbody tr')].map(r => [...r.cells].map(c => c.textContent).join('=')), hits: document.querySelectorAll('#c-chart rect[role="button"]').length,
  inside: [...document.querySelectorAll('#c-chart path.bar')].every(p => { const b = p.getBBox(); return b.x >= 8 && b.x + b.width <= 312 && b.y >= 6 && b.y + b.height <= 118.01; }),
  tallest: Math.max(...[...document.querySelectorAll('#c-chart path.bar')].map(p => p.getBBox().height)) }));
check('chart bars', chart.bars === 5 && chart.you === 1 && chart.hits === 5 && JSON.stringify(chart.val) === '["$1.62"]' && chart.inside && Math.abs(chart.tallest - 92) < 0.01, JSON.stringify(chart));
check('chart table', JSON.stringify(chart.rows) === JSON.stringify(['1=$0.32', '5 (yours)=$1.62', '10=$3.24', '20=$6.48', '50=$16.20']), JSON.stringify(chart.rows));
await page.click('#c-chart rect[role="button"]:nth-of-type(4)');
check('tap a bar right after typing a price', (await text('c-chart-said')) === '20 a day: about $6.48 a month.', await text('c-chart-said'));
await page.fill('#c-pout', '15'); await page.dispatchEvent('#c-pout', 'change');
check('the same numbers do not redraw the chart', (await text('c-chart-said')) === '20 a day: about $6.48 a month.');
await page.focus('#c-chart rect[role="button"]:nth-of-type(1)');
check('focus a bar', (await text('c-chart-said')) === '1 a day: about $0.32 a month.');
check('bars are named for screen readers', await page.evaluate(() => [...document.querySelectorAll('#c-chart rect[role="button"]')].every(r => /a day: about \$[\d.]+ a month/.test(r.getAttribute('aria-label')) && r.querySelector('title'))));
await page.check('#c-drafts');
check('estimate with drafts', (await text('c-sum')) === 'About $2.34 a month' && (await text('c-detail')).startsWith('About 300 paid requests a month: 330,000 tokens in and 90,000 out.'), await text('c-sum'));
await page.fill('#c-shots', '7');
chart = await page.evaluate(() => ({ bars: document.querySelectorAll('#c-chart path.bar').length, rows: [...document.querySelectorAll('#c-table tbody tr')].map(r => r.cells[0].textContent) }));
check('your own count gets its own bar', chart.bars === 6 && JSON.stringify(chart.rows) === JSON.stringify(['1', '5', '7 (yours)', '10', '20', '50']), JSON.stringify(chart));
await page.fill('#c-shots', '5'); await page.uncheck('#c-drafts');
await page.fill('#c-pin', '0.25'); await page.fill('#c-pout', '1.25');
check('small prices', (await text('c-rates')) === TOOL + ' rates 0.25 1.25' && (await text('c-cap')) === TOOL + ' cap --dollars 1', await text('c-rates'));
await page.fill('#c-pin', '0'); await page.fill('#c-pout', '0');
check('zero prices draw without errors', (await text('c-sum')) === 'About $0.00 a month' && await page.evaluate(() => [...document.querySelectorAll('#c-chart path.bar')].every(p => !/NaN|Infinity/.test(p.getAttribute('d')))));
await page.fill('#c-shots', '');
check('empty number', (await text('c-sum')) === 'Fill in the first three numbers.' && await hidden('c-set'));
await page.fill('#c-shots', '-3');
check('negative number', (await text('c-sum')) === 'Fill in the first three numbers.');
await page.fill('#c-shots', '1e9');
check('a number too large to mean anything', (await text('c-sum')) === 'Fill in the first three numbers.' && await hidden('c-set'));
await page.fill('#c-shots', '5'); await page.fill('#c-pin', '1e30');
check('a price too large to mean anything', (await text('c-sum')) === 'Enter your two prices to see dollars.' && await hidden('c-set'));
await page.fill('#c-shots', '5'); await page.fill('#c-pin', '3'); await page.fill('#c-pout', '15');
check('the chart is a group of buttons, not one picture', await page.getAttribute('#c-chart', 'role') === 'group');
await page.click('#tool-cost details summary');
if (shotBase) await page.screenshot({ path: `${shotBase}-tool-cost.png`, fullPage: true });
check('no sideways scroll with every tool filled', !(await sideways()));

// ---- Help: problem search, questions, words
await go('help');
const total = await page.evaluate(() => document.querySelectorAll('#fixes > li').length);
await page.fill('#fix-q', 'clipboard');
const shown = await page.evaluate(() => [...document.querySelectorAll('#fixes > li')].filter(li => !li.hidden).map(li => li.textContent.toLowerCase()));
check('problem search', shown.length >= 2 && shown.length < total && shown.every(t => t.includes('clipboard')), String(shown.length));
await page.fill('#fix-q', 'zzzz');
check('problem search with no match', !(await hidden('fix-none')));
await page.fill('#fix-q', '');
check('problem search cleared', (await page.evaluate(() => [...document.querySelectorAll('#fixes > li')].filter(li => !li.hidden).length)) === total && total >= 24);
check('questions and words', await page.evaluate(() => document.querySelectorAll('#faq > details').length >= 12 && document.querySelectorAll('#gloss dt').length >= 8 && document.querySelectorAll('#gloss dt').length === document.querySelectorAll('#gloss dd').length));
await page.click('#faq > details:nth-child(3) summary');
check('a question opens', await page.evaluate(() => document.querySelector('#faq > details:nth-child(3)').open && document.querySelector('#faq > details:nth-child(3) p').getBoundingClientRect().height > 10));

// ---- a search result opens even when its list is filtered down
await go('commands');
await page.click('#cmd-groups .chip[data-group="money"]');
await page.fill('#cmd-q', 'rates');
await go('help');
await page.fill('#fix-q', 'clipboard');
await go('home');
await page.fill('#site-q', 'selftest');
let target = await page.evaluate(() => [...document.querySelectorAll('#site-hits a')].findIndex(a => a.querySelector('small').textContent === 'Command'));
await page.click(`#site-hits li:nth-child(${target + 1}) a`);
await page.waitForTimeout(150);
check('a command hit clears the command filter', JSON.stringify(await visibleTabs()) === '["commands"]' && await page.evaluate(() => { const li = [...document.querySelectorAll('#all-commands > li')].find(l => l.classList.contains('flash')); return !!li && !li.hidden && li.getBoundingClientRect().height > 0 && document.getElementById('cmd-q').value === '' && [...document.querySelectorAll('#all-commands > li')].every(l => !l.hidden); }) && await page.getAttribute('#cmd-groups .chip[data-group="all"]', 'aria-pressed') === 'true');
await go('home');
await page.fill('#site-q', 'rate limited');
target = await page.evaluate(() => [...document.querySelectorAll('#site-hits a')].findIndex(a => a.querySelector('small').textContent === 'Problem'));
await page.click(`#site-hits li:nth-child(${target + 1}) a`);
await page.waitForTimeout(150);
check('a problem hit clears the problem filter', JSON.stringify(await visibleTabs()) === '["help"]' && await page.evaluate(() => { const li = [...document.querySelectorAll('#fixes > li')].find(l => l.classList.contains('flash')); return !!li && !li.hidden && li.getBoundingClientRect().height > 0 && document.getElementById('fix-q').value === ''; }));

// ---- a switched-off link does nothing from the keyboard either
await go('commands');
await page.selectOption('#task', 'me');
await page.evaluate(() => window.scrollTo(0, 600));
const before = await page.evaluate(() => [window.scrollY, location.hash]);
await page.evaluate(() => document.getElementById('run').click());
await page.waitForTimeout(100);
check('a switched-off run link does nothing', JSON.stringify(await page.evaluate(() => [window.scrollY, location.hash])) === JSON.stringify(before) && before[0] > 0 && JSON.stringify(await visibleTabs()) === '["commands"]', JSON.stringify(before));

// ---- a tone note may hold any plain word; only the forget command stays out of My buttons
await page.selectOption('#task', 'tone');
await page.fill('#f-value', 'never forget to smile');
await page.click('#fav-add');
await page.reload(); await page.waitForTimeout(300);
check('a kept tone note survives a reload', await page.evaluate(TOOL => [...document.querySelectorAll('#favs > li code')].map(c => c.textContent).includes(TOOL + ' tone never forget to smile'), TOOL));
await page.evaluate(() => { localStorage.setItem('claudekey-favs', '[]'); localStorage.setItem('claudekey-size', '"1"'); });
await page.reload(); await page.waitForTimeout(300);
check('a remembered size that is not a number is ignored', await page.evaluate(() => document.documentElement.style.fontSize === '100%'));
await page.evaluate(() => localStorage.removeItem('claudekey-size'));
await page.reload(); await page.waitForTimeout(300);
check('the size buttons are named by what they show', await page.evaluate(() => ['size-down', 'size-up'].every(id => { const b = document.getElementById(id); return b.getAttribute('aria-label').startsWith(b.textContent); })));

// ---- text size and theme
const sizes = [];
for (let i = 0; i < 3; i++) { await page.click('#size-up'); sizes.push(await page.evaluate(() => document.documentElement.style.fontSize)); }
check('text size up', JSON.stringify(sizes) === JSON.stringify(['112.5%', '125%', '140%']) && await page.isDisabled('#size-up'), JSON.stringify(sizes));
for (const name of ['home', 'setup', 'commands', 'tools', 'help']) { await go(name); check('largest text fits on ' + name, !(await sideways())); }
if (shotBase) { await go('home'); await page.screenshot({ path: `${shotBase}-home-large.png`, fullPage: true }); }
await page.reload(); await page.waitForTimeout(300);
check('text size is remembered', await page.evaluate(() => document.documentElement.style.fontSize === '140%'));
for (let i = 0; i < 3; i++) await page.click('#size-down');
check('text size down', await page.evaluate(() => document.documentElement.style.fontSize === '100%') && await page.isDisabled('#size-down'));
const themes = [];
for (let i = 0; i < 3; i++) { await page.click('#theme'); themes.push((await page.getAttribute('html', 'data-theme')) + '/' + (await text('theme'))); }
check('theme cycle', JSON.stringify(themes) === JSON.stringify(['light/Theme: light', 'dark/Theme: dark', 'null/Theme: auto']), JSON.stringify(themes));
await page.click('#theme'); await page.click('#theme');
await page.reload(); await page.waitForTimeout(300);
check('theme is remembered', await page.getAttribute('html', 'data-theme') === 'dark');
if (shotBase) {
  await page.screenshot({ path: `${shotBase}-home-dark.png`, fullPage: true });
  await go('tools'); await page.click('#rep-sample'); await page.screenshot({ path: `${shotBase}-tools-dark.png`, fullPage: true });
}
// contrast of body text and buttons in both themes
for (const mode of ['light', 'dark']) {
  await page.evaluate(m => document.documentElement.setAttribute('data-theme', m), mode);
  const low = await page.evaluate(() => {
    const lum = c => { const v = c.map(x => { x /= 255; return x <= 0.03928 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4); }); return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]; };
    const rgb = s => { const m = /rgba?\(([^)]+)\)/.exec(s); const p = m[1].split(',').map(Number); return p.length > 3 && p[3] === 0 ? null : p.slice(0, 3); };
    const back = n => { for (; n; n = n.parentElement) { const c = rgb(getComputedStyle(n).backgroundColor); if (c) return c; } return [255, 255, 255]; };
    const out = [];
    for (const n of document.querySelectorAll('section.tab p, section.tab li, section.tab a.go, section.tab button, section.tab h2, section.tab h3, section.tab code, section.tab label, section.tab .hint, nav.tabs a, header button')) {
      if (!n.getClientRects().length || !n.textContent.trim()) continue;
      const f = rgb(getComputedStyle(n).color), b = back(n); if (!f) continue;
      const a = lum(f), c = lum(b), ratio = (Math.max(a, c) + 0.05) / (Math.min(a, c) + 0.05);
      if (ratio < 4.5) out.push(n.tagName + '.' + n.className + ' ' + ratio.toFixed(2) + ' ' + n.textContent.trim().slice(0, 24));
    }
    return [...new Set(out)].slice(0, 8);
  });
  check('contrast in ' + mode, low.length === 0, low.join(' | '));
}
await page.evaluate(() => localStorage.clear());

// ---- links straight to a tab, old links, unknown links
const direct = await ctx.newPage();
watch(direct, errors);
for (const [hash, want, tool] of [['#tools', 'tools'], ['#cost', 'tools', 'tool-cost'], ['#fix', 'help'], ['#more', 'help'], ['#setup', 'setup'], ['#nothing', 'home'], ['', 'home']]) {
  await direct.goto('about:blank'); await direct.goto(URL0 + hash);
  await direct.waitForTimeout(200);
  check('link ' + (hash || '(none)'), JSON.stringify(await visibleTabsOf(direct)) === JSON.stringify([want]) && (!tool || await direct.evaluate(t => !document.getElementById(t).hidden, tool)), JSON.stringify(await visibleTabsOf(direct)));
}
await direct.close();

// ---- the red tag, and the result a-Shell sends back
{
  const ctxR = await browser.newContext(SAFARI ? { ...devices['iPhone 14'], serviceWorkers: 'block' } : { ...devices['iPhone 14'], serviceWorkers: 'block', permissions: ['clipboard-read', 'clipboard-write'] });
  const r = await ctxR.newPage(), bad = [];
  if (SAFARI) await r.addInitScript(standInClipboard);
  watch(r, bad);
  const V = await page.evaluate(() => document.body.getAttribute('data-version'));
  const T = id => r.textContent('#' + id), shown = id => r.locator('#' + id).isVisible();
  const GO = run(`curl -fsSL ${SITE}/go.sh | sh`), AGAIN = run(TOOL + ' go'), READ = run(TOOL + ' read --latest --chat --page');
  const arrive = async (mark, clear = true) => {
    await r.goto(URL0); if (clear) await r.evaluate(() => localStorage.clear());
    await r.goto('about:blank'); await r.goto(URL0 + mark); await r.waitForTimeout(120);
    return { title: await T('hello-title'), tag: await T('go-title'), href: await r.getAttribute('#go', 'href'), result: await shown('result'), before: await shown('before'), ready: await r.evaluate(() => document.getElementById('shade').classList.contains('ready')), hash: new URL(r.url()).hash, facts: await r.evaluate(() => [...document.querySelectorAll('#facts li')].map(l => l.className + ':' + l.querySelector('b').textContent)), steps: await r.evaluate(() => [...document.querySelectorAll('input[data-step]')].map(b => b.checked ? 1 : 0).join('')) };
  };
  const mark = (key, { v = V, ran = '40-40', plus = 'ok' } = {}) => '#setup-' + v.replace(/\./g, '%2E') + '-' + ran + '-' + plus + '-' + key;
  let at = await arrive('');
  check('first visit: the tag sets up everything', at.tag === 'Set up everything' && at.href === GO && !at.result && at.before && !at.ready, JSON.stringify(at));
  check('the tag is the first thing on the screen', await r.evaluate(() => { const b = document.getElementById('go').getBoundingClientRect(); return b.top > 0 && b.bottom < window.innerHeight && b.height >= 60 && b.width >= 200; }));
  at = await arrive(mark('valid'));
  check('ready: brass tag that reads', at.title === 'You are set up.' && at.tag === 'Read my newest screenshot' && at.href === READ && at.ready && at.result && !at.before && at.steps === '11111', JSON.stringify(at));
  check('ready: the address is cleaned', at.hash === '#home', at.hash);
  check('ready: facts', at.facts.length === 4 && at.facts[0] === 'ok:claudekey ' + V + ' is installed' && at.facts[1] === 'ok:OCR Plus is installed' && at.facts[2] === 'ok:Your key is saved and works' && at.facts[3].startsWith('todo:'), at.facts.join('|'));
  check('ready: the tiny test is offered, and says it is paid', await shown('tiny') && (await T('tiny')).includes('(paid)') && await r.getAttribute('#tiny', 'href') === run(TOOL + ' test --back') && await r.getAttribute('#again', 'href') === GO);
  await r.reload(); await r.waitForTimeout(150);
  check('the result is remembered', (await T('hello-title')) === 'You are set up.' && await shown('result') && /^Last result: [A-Z][a-z]{2} \d/.test(await T('result-when')));
  await r.click('#copy-result'); await r.waitForTimeout(150);
  const told = await r.evaluate(() => navigator.clipboard.readText());
  check('the result can be copied for Claude', told.startsWith('My claudekey setup result, ') && told.split('\n').length === 5 && told.includes('- OK: Your key is saved and works.') && (await T('result-said')).startsWith('Copied.'), told);
  at = await arrive('#tested-ok%2E', false);
  check('the odd dot a-Shell needs does not break a test result', at.title === 'You are set up.', JSON.stringify(at));
  at = await arrive('#tested-ok', false);
  check('a good test is added to the list', at.facts[3] === 'ok:Claude answered a real message' && !(await shown('tiny')), at.facts.join('|'));
  at = await arrive(mark('valid'), false);
  check('a later setup keeps the good test', at.facts[3] === 'ok:Claude answered a real message', at.facts.join('|'));
  at = await arrive('#tested-billing', false);
  check('a test refused for credit changes the key line', at.facts.some(f => f === 'look:Your key is saved, but the account needs credit') && at.facts.some(f => f === 'fix:The tiny test did not go through') && !at.ready && at.tag === 'Check again' && await r.getAttribute('#result-next', 'href') === 'https://platform.claude.com/settings/billing', JSON.stringify(at));
  const cases = {
    busy: ['You are set up.', 'Read my newest screenshot', READ, false, '11110'], billing: ['Saved. One thing to look at.', 'Check again', AGAIN, false, '11110'],
    spend_limit: ['Saved. One thing to look at.', 'Check again', AGAIN, false, '11110'], no_permission: ['Saved. One thing to look at.', 'Check again', AGAIN, false, '11110'],
    none: ['One thing left: your key.', 'Finish with my key', AGAIN, true, '11000'], shape: ['This key needs another try.', 'Finish with my key', AGAIN, true, '11000'],
    bad_key: ['This key needs another try.', 'Finish with my key', AGAIN, true, '11000'], needs_workspace: ['This key needs another try.', 'Finish with my key', AGAIN, true, '11000'],
    blocked: ['Almost. Allow the paste.', 'Try again', AGAIN, false, '11000'], not_saved: ['The key was not saved.', 'Try again', AGAIN, false, '11100'],
  };
  for (const word of ['rejected', 'service_down', 'offline', 'timeout', 'cut_off', 'tls', 'unexpected']) cases[word] = ['Almost there.', 'Check again', AGAIN, false, '11000'];
  for (const [word, [title, tag, href, before, steps]] of Object.entries(cases)) {
    at = await arrive(mark(word));
    check('result ' + word, at.title === title && at.tag === tag && at.href === href && at.before === before && at.steps === steps && at.result && at.facts.length >= 3, JSON.stringify(at));
    check('result ' + word + ' fits the phone', !(await sideways(r)));
    check('result ' + word + ': the tiny test is offered only for a saved key', await r.evaluate(() => document.getElementById('tiny').hidden === !document.getElementById('tiny').checkVisibility()) &&
      (await r.evaluate(() => !document.getElementById('tiny').hidden)) === ['no_permission', 'billing', 'spend_limit', 'busy', 'valid'].includes(word), word);
  }
  at = await arrive(mark('valid', { plus: 'problem' }));
  check('OCR Plus failed: repair', at.title === 'One part needs another try.' && at.tag === 'Repair it' && at.href === GO && at.facts[1] === 'fix:OCR Plus did not install' && at.steps === '11110', JSON.stringify(at));
  at = await arrive(mark('valid', { ran: '39-40' }));
  check('practice run failed: repair', at.tag === 'Repair it' && at.href === GO && at.facts[0].startsWith('fix:') && at.steps === '10110', JSON.stringify(at));
  at = await arrive(mark('none', { plus: 'problem' }));
  check('no key and OCR Plus failed: one tag does both', at.tag === 'Finish with my key' && at.href === GO, JSON.stringify(at));
  at = await arrive(mark('valid', { v: '1.4.0' }));
  check('an older tool: update', at.title === 'A newer version is ready.' && at.tag === 'Update now' && at.href === GO && (await T('go-sub')) === 'From 1.4.0 to ' + V, JSON.stringify(at));
  for (const v of ['99.0.0', V.replace(/^(\d+)\.(\d+).*/, (all, big, small) => big + '.' + small + '0.0')]) {  // 1.50.0 reads as newer than 1.5.0, whichever way words sort
    at = await arrive(mark('valid', { v }));
    check('a newer tool than this page is fine: ' + v, at.ready && at.tag === 'Read my newest screenshot', JSON.stringify(at));
  }
  at = await arrive(mark('valid', { v: '1.10.0' }));
  check('version 1.10.0 is newer than 1.9 and older', at.ready === (Number(V.split('.')[1]) <= 10 && V.startsWith('1.')), JSON.stringify(at));
  at = await arrive(mark('valid')); at = await arrive(mark('valid', { ran: '0-0' }), false);
  check('a short run keeps the last practice count', await r.evaluate(() => document.querySelector('#facts li span').textContent === 'Its practice run passed 40 of 40.'));
  at = await arrive(mark('valid', { ran: '0-0' }));
  check('a short run on its own says so', await r.evaluate(() => document.querySelector('#facts li span').textContent === 'The practice run was not repeated this time.'));
  const odd = ['#setup-', '#setup-1.5.0', '#setup-1.5.0-41-40-ok-valid', '#setup-1.5.0-40-40-ok-hacked', '#setup-1.5.0-40-40-maybe-valid', '#setup-1.5.0-40-40-ok-valid-x', '#setup-1.5.0-40-40-ok-constructor', '#setup-1.5.0-40-40-ok-__proto__',
    '#setup-9999.1.1-40-40-ok-valid', '#setup-1.5.0-40-40-ok-<b>x</b>', '#setup-%E0%A4%A', '#tested-ok', '#tested-toString', '#setup-1.5.0-40-40-OK-VALID', '#setup-1.5.0--1-40-ok-valid'];
  for (const hash of odd) {
    at = await arrive(hash);
    check('ignored: ' + hash, !at.result && at.tag === 'Set up everything' && (await r.evaluate(() => localStorage.getItem('claudekey-last'))) === null, JSON.stringify(at));
  }
  for (const junk of ['7', '"x"', '[]', '{}', '{"version":"1.5.0"}', '{"version":"<b>","passed":1,"total":1,"plus":"ok","key":"valid"}', '{"version":"1.5.0","passed":40,"total":40,"plus":"ok","key":"toString"}', '{"version":"1.5.0","passed":50,"total":40,"plus":"ok","key":"valid"}', 'not json']) {
    await r.goto(URL0); await r.evaluate(v => { localStorage.clear(); localStorage.setItem('claudekey-last', v); }, junk); await r.reload(); await r.waitForTimeout(80);
    check('damaged memory is dropped: ' + junk.slice(0, 40), !(await shown('result')) && (await T('go-title')) === 'Set up everything');
  }
  await r.evaluate(() => localStorage.clear());
  // while the page is already open, a new result still lands
  await r.goto(URL0 + '#tools'); await r.evaluate(m => { location.hash = m; }, mark('valid')); await r.waitForTimeout(200);
  check('a result arriving in an open page', (await T('hello-title')) === 'You are set up.' && JSON.stringify(await visibleTabsOf(r)) === '["home"]');
  check('no errors with any result', bad.length === 0, bad.join(' | '));
  await ctxR.close();
}

// ---- Tools: Reply, Remind, Backup
await go('tools');
const pick = async name => { await page.click(`#tool-pick .chip[data-tool="${name}"]`); await page.waitForTimeout(40); };
await pick('reply');
await page.click('#re-go');
check('reply: empty box', (await text('re-alert')) === 'Paste the chat first.' && await hidden('re-box'));
await page.click('#re-sample');
check('reply: sample makes a request', !(await hidden('re-box')) && await hidden('re-alert') && (await text('re-out')).includes('The chat:\nTHEM: ok but') && (await text('re-out')).includes('- Sound warm and relaxed.') && !(await text('re-out')).includes('characters, counting'));
await page.selectOption('#re-limit', '50'); await page.selectOption('#re-tone', { index: 1 }); await page.check('#re-meet');
check('reply: choices change the request', (await text('re-out')).includes('- Each reply is at most 50 characters, counting spaces.') && (await text('re-out')).includes('- Sound playful, a little teasing.') && (await text('re-out')).includes('one easy plan to meet') && !(await text('re-out')).includes('Do not push'));
await page.click('#re-copy'); await page.waitForTimeout(150);
check('reply: copy', (await clip()) === await text('re-out') && (await text('re-said')).startsWith('Copied.'));
for (const [name, chat, want] of [['her number', 'ME: hey\nTHEM: text me 225-555-0142', '225-555-0142'], ['a number with no sides', 'call me (225) 555 0142', '225-555-0142'], ['a full read', samples.chat, '225-555-0142']]) {
  await page.fill('#re-in', chat); await page.click('#re-go');
  check('reply: none written when there is ' + name, await hidden('re-box') && (await text('re-alert')).includes(want) && (await text('re-alert')).includes('no reply is written'));
}
await page.fill('#re-in', 'ME: text me at 225-555-0199\nTHEM: ok will do'); await page.click('#re-go');
check('reply: my own number does not stop it', !(await hidden('re-box')) && await hidden('re-alert'));
await page.fill('#re-count-in', 'x'.repeat(50));
check('reply: 50 of 50 is fine', (await text('re-count')) === '50 of 50 characters' && !(await page.evaluate(() => document.getElementById('re-count').classList.contains('over'))));
await page.fill('#re-count-in', 'x'.repeat(53));
check('reply: 53 of 50 says how much to cut', (await text('re-count')) === '53 of 50 characters. Cut 3.' && await page.evaluate(() => document.getElementById('re-count').classList.contains('over')));
await page.fill('#re-count-in', '\u{1F600}\u{1F600}');
check('reply: an emoji counts once', (await text('re-count')) === '2 of 50 characters');
await page.selectOption('#re-limit', '0'); await page.fill('#re-count-in', 'a');
check('reply: no limit', (await text('re-count')) === '1 character');

await pick('remind');
const ics = async () => { const h = await page.getAttribute('#rm-save', 'href'); return h.startsWith('data:text/calendar') ? decodeURIComponent(h.split(',').slice(1).join(',')) : ''; };
check('remind: waits for a day', await page.getAttribute('#rm-save', 'aria-disabled') === 'true' && (await text('rm-note')).startsWith('Pick the day') && (await ics()) === '');
const dayFrom = n => page.evaluate(k => { const d = new Date(); d.setDate(d.getDate() + k); const t = v => String(v).padStart(2, '0'); return d.getFullYear() + '-' + t(d.getMonth() + 1) + '-' + t(d.getDate()); }, n);
await page.fill('#rm-date', await dayFrom(0));
check('remind: today is too late', (await text('rm-note')).startsWith('That day has passed') && (await ics()) === '');
await page.fill('#rm-date', await dayFrom(90));
let cal = await ics();
const calLines = cal.split('\r\n');
check('remind: three events', (cal.match(/BEGIN:VEVENT/g) || []).length === 3 && (cal.match(/END:VEVENT/g) || []).length === 3 && (cal.match(/BEGIN:VALARM/g) || []).length === 3 && calLines[0] === 'BEGIN:VCALENDAR' && calLines[calLines.length - 2] === 'END:VCALENDAR' && calLines[calLines.length - 1] === '');
check('remind: the days are right', cal.includes('DTSTART;VALUE=DATE:' + (await dayFrom(90)).replace(/-/g, '')) && cal.includes('DTSTART;VALUE=DATE:' + (await dayFrom(83)).replace(/-/g, '')) && cal.includes('RRULE:FREQ=MONTHLY;BYMONTHDAY=1'));
check('remind: file rules', calLines.every(l => l.length <= 75) && new Set(calLines.filter(l => l.startsWith('UID:'))).size === 3 && await page.getAttribute('#rm-save', 'download') === 'claude-key-reminders.ics' && await page.getAttribute('#rm-save', 'aria-disabled') === null);
await page.fill('#rm-date', await dayFrom(4));
check('remind: no week-before event when it is under a week away', ((await ics()).match(/BEGIN:VEVENT/g) || []).length === 2 && !(await ics()).includes('in a week'));
await page.uncheck('#rm-key');
check('remind: monthly only', ((await ics()).match(/BEGIN:VEVENT/g) || []).length === 1);
await page.uncheck('#rm-use');
check('remind: nothing ticked', (await text('rm-note')) === 'Tick at least one box.' && (await ics()) === '');

await page.evaluate(() => localStorage.clear()); await page.reload(); await page.waitForTimeout(200);
await go('commands'); await page.selectOption('#task', 'usage'); await page.click('#fav-add');
await page.evaluate(v => { location.hash = '#setup-' + v + '-40-40-ok-valid'; }, await page.evaluate(() => document.body.getAttribute('data-version'))); await page.waitForTimeout(150);
await page.click('#theme'); await page.click('#size-up');
await go('tools'); await pick('backup');
await page.click('#bk-make'); await page.waitForTimeout(150);
const backup = await clip();
check('backup: copied as text', backup.startsWith('{"claudekey":1') && JSON.parse(backup).favs.length === 1 && JSON.parse(backup).last.key === 'valid' && JSON.parse(backup).theme === 'light');
await page.click('#bk-clear');
check('backup: clear asks twice', (await text('bk-clear')) === 'Tap again to clear' && await page.evaluate(() => localStorage.length) > 0);
await page.click('#bk-clear');
check('backup: cleared', (await text('bk-clear')) === 'Clear this page' && await page.evaluate(() => localStorage.length) === 0 && await page.getAttribute('html', 'data-theme') === null && (await text('go-title')) === 'Set up everything' && await page.evaluate(() => document.querySelectorAll('#favs > li').length) === 0);
for (const wrong of ['', 'hello', '{}', '[1]', '{"claudekey":2}', 'null']) { await page.fill('#bk-in', wrong); await page.click('#bk-load'); check('backup: refuses ' + (wrong || 'nothing'), (await text('bk-said')) === 'That is not a backup from this page.'); }
await page.fill('#bk-in', JSON.stringify({ claudekey: 1, steps: 'x', favs: [{ name: 'bad', command: TOOL + ' usage; rm -rf ~' }, { name: 'gone', command: TOOL + ' forget' }], last: { key: 'x' }, theme: 'pink', size: 99 })); await page.click('#bk-load');
check('backup: harmful parts are dropped', await page.evaluate(() => document.querySelectorAll('#favs > li').length) === 0 && (await text('go-title')) === 'Set up everything' && await page.getAttribute('html', 'data-theme') === null);
await page.fill('#bk-in', backup); await page.click('#bk-load');
check('backup: brought back', (await text('bk-said')).startsWith('Done.') && await page.evaluate(() => document.querySelectorAll('#favs > li').length) === 1 && await page.getAttribute('html', 'data-theme') === 'light' && (await text('go-title')) === 'Read my newest screenshot' && (await page.inputValue('#bk-in')) === '');
await page.reload(); await page.waitForTimeout(200);
check('backup: and remembered', (await text('go-title')) === 'Read my newest screenshot' && await page.getAttribute('html', 'data-theme') === 'light');
await page.evaluate(() => localStorage.clear()); await page.goto(URL0); await page.waitForTimeout(200);

// ---- the site as an app
{
  const ctxA = await browser.newContext({ ...devices['iPhone 14'], serviceWorkers: 'block' });
  const a = await ctxA.newPage();
  await a.goto(URL0); await a.waitForTimeout(150);
  check('app card shows in the browser', await a.locator('#app-card').isVisible() && !(await a.locator('#app-install').isVisible()));
  await a.evaluate(() => { const e = new Event('beforeinstallprompt', { cancelable: true }); e.prompt = () => { window.asked = (window.asked || 0) + 1; }; window.dispatchEvent(e); window.held = e.defaultPrevented; });
  check('where a browser can install by itself, one button does it', await a.locator('#app-install').isVisible() && await a.evaluate(() => window.held === true));
  await a.click('#app-install');
  check('the install button asks once', await a.evaluate(() => window.asked === 1) && !(await a.locator('#app-install').isVisible()));
  const app = await ctxA.newPage();
  await app.addInitScript(() => Object.defineProperty(navigator, 'standalone', { value: true }));
  await app.goto(URL0); await app.waitForTimeout(150);
  check('app card is gone inside the app', !(await app.locator('#app-card').isVisible()));
  await ctxA.close();
}

// ---- however the address ends, the page opens at its top, on a first visit and on a reload
{
  const ctxO = await browser.newContext({ ...devices['iPhone 14'], serviceWorkers: 'block' });
  for (const end of ['', '#home', '#setup', '#commands', '#tools', '#help', '#setup-1.5.0-40-40-ok-valid']) {
    const o = await ctxO.newPage();
    await o.goto(URL0 + end); await o.waitForTimeout(200);
    const first = await o.evaluate(() => window.scrollY);
    await o.reload(); await o.waitForTimeout(200);
    check('opens at the top: ' + (end || 'plain address'), first === 0 && (await o.evaluate(() => window.scrollY)) === 0, first);
    await o.close();
  }
  await ctxO.close();
}

// ---- no signal: the worker keeps a copy, takes a new version first, and touches nothing else
{
  const ctxS = await browser.newContext({ ...devices['iPhone 14'] });
  const w = await ctxS.newPage();
  let home = await serve();
  await w.goto(home.url);
  if (await w.evaluate(() => 'serviceWorker' in navigator)) {
    await w.evaluate(async () => { await caches.open('another-tool-1'); await navigator.serviceWorker.ready; });
    await w.waitForFunction(() => navigator.serviceWorker.controller !== null, null, { timeout: 15000 });
    const cachesNow = () => w.evaluate(() => caches.keys().then(k => k.sort()));
    let names = await cachesNow();
    check('app: one copy of this site is kept', names.length === 2 && names[0] === 'another-tool-1' && /^claudekey-site-[0-9a-f]{12}$/.test(names[1]), names.join(','));
    await w.goto(home.url + '#setup'); await w.check('#step-1 input');
    await home.stop();
    await w.goto('about:blank'); await w.goto(home.url); await w.waitForTimeout(150);
    check('app: opens with no signal', (await w.textContent('#go-title')) === 'Set up everything' && await w.evaluate(() => document.documentElement.classList.contains('js')));
    await w.click('nav.tabs a[href="#setup"]');
    check('app: ticks are still there with no signal', await w.isChecked('#step-1 input'));
    check('app: the icons are kept too', await w.evaluate(async () => { const c = await caches.open((await caches.keys()).find(k => k.startsWith('claudekey-site-'))); return (await c.keys()).map(r => new URL(r.url).pathname).sort().join(' '); }) === '/ /icon-180.png /icon-512.png /icon-maskable-512.png /manifest.webmanifest');
    await w.goto('about:blank'); await w.goto(home.url + '#setup-' + (await page.evaluate(() => document.body.getAttribute('data-version'))) + '-40-40-ok-valid'); await w.waitForTimeout(150);
    check('app: a result lands with no signal', (await w.textContent('#hello-title')) === 'You are set up.');
    home = await serve(home.port, (b, n) => n === 'index.html' ? b.toString().replace('<title>Claude key setup', '<title>Newer page') : n === 'sw.js' ? b.toString().replace(/claudekey-site-[0-9a-f]{12}/, 'claudekey-site-ffffffffffff') : b);
    await w.goto('about:blank'); await w.goto(home.url); 
    check('app: a new version shows the first time there is signal', (await w.title()) === 'Newer page', await w.title());
    for (let n = 0; n < 60 && (await cachesNow()).join() !== 'another-tool-1,claudekey-site-ffffffffffff'; n += 1) await w.waitForTimeout(250);  // the browser looks for a new worker a second or two after the page opens
    names = await cachesNow();
    check('app: the old copy is dropped, other tools are left alone', JSON.stringify(names) === '["another-tool-1","claudekey-site-ffffffffffff"]', names.join(','));
    await home.stop();
    home = await serve(home.port, b => b, 9000);
    await w.goto('about:blank'); const began = Date.now(); await w.goto(home.url, { waitUntil: 'commit' }); await w.waitForSelector('#go-title');
    check('app: a very slow connection gets the kept copy', (await w.title()) === 'Newer page' && Date.now() - began < 8500, (await w.title()) + ' ' + (Date.now() - began));
    await home.stop();
  } else { check('app: this engine has no workers here, so the page just works', (await w.textContent('#go-title')) === 'Set up everything'); await home.stop(); }
  await ctxS.close();
}

// ---- clipboard refused and storage refused: everything still works, by hand
const page2 = await ctx.newPage();
await page2.addInitScript(() => {
  Object.defineProperty(navigator, 'clipboard', { value: { writeText: () => Promise.reject(new Error('no')) } });
  Object.defineProperty(window, 'localStorage', { get() { throw new Error('no storage'); } });
});
const errors2 = [];
watch(page2, errors2);
await page2.goto(URL0 + '#setup');
await page2.waitForTimeout(300);
await page2.click('#copy');
await page2.waitForTimeout(300);
check('installer falls back to a box', await page2.evaluate(() => { const b = document.getElementById('source'); return !b.hidden && b.value.startsWith('#!/usr/bin/env python3') && b.value.length > 60000; }) && (await page2.textContent('#copied')).startsWith('Copy did not work here.'));
await page2.click('#copy-shortcut');
await page2.waitForTimeout(200);
check('Shortcut copy says what to do instead', (await page2.textContent('#shortcut-said')).startsWith('Copy did not work here.'));
await page2.click('#theme');
check('theme works without storage', await page2.getAttribute('html', 'data-theme') === 'light');
await page2.click('#size-up');
check('text size works without storage', await page2.evaluate(() => document.documentElement.style.fontSize === '112.5%'));
await page2.check('#step-1 input[data-step="1"]');
check('ticks work without storage', (await page2.textContent('#progress-text')) === '1 of 5 done.');
await page2.click('nav.tabs a[href="#commands"]');
await page2.selectOption('#task', 'usage');
await page2.click('#fav-add');
check('My buttons works without storage', await page2.evaluate(() => document.querySelectorAll('#favs > li').length === 1));
await page2.evaluate(() => { location.hash = '#setup-' + document.body.getAttribute('data-version').replace(/\./g, '%2E') + '-40-40-ok-valid'; });
await page2.waitForTimeout(200);
check('a result shows without storage', (await page2.textContent('#hello-title')) === 'You are set up.');
await page2.click('nav.tabs a[href="#tools"]'); await page2.click('#tool-pick .chip[data-tool="backup"]');
await page2.click('#bk-make'); await page2.waitForTimeout(200);
check('a backup can be copied by hand', (await page2.inputValue('#bk-in')).startsWith('{"claudekey":1') && (await page2.textContent('#bk-said')).startsWith('Copy did not work here.'));
await page2.click('#bk-clear'); await page2.click('#bk-clear');
check('clearing works without storage', (await page2.textContent('#bk-said')).startsWith('Cleared.'));
check('no errors without clipboard or storage', errors2.length === 0, errors2.join(' | '));
await page2.close();

// ---- no clipboard object at all (an old in-app browser)
const page3 = await ctx.newPage();
await page3.addInitScript(() => { Object.defineProperty(navigator, 'clipboard', { value: undefined }); });
const errors3 = [];
watch(page3, errors3);
await page3.goto(URL0 + '#setup');
await page3.waitForTimeout(300);
await page3.click('#copy');
await page3.waitForTimeout(200);
check('no clipboard: installer box', await page3.evaluate(() => !document.getElementById('source').hidden && document.getElementById('source').value.length > 60000));
await page3.click('nav.tabs a[href="#tools"]');
await page3.click('#tool-pick .chip[data-tool="chat"]');
await page3.click('#chat-sample');
await page3.click('#card-copy');
await page3.waitForTimeout(200);
check('no clipboard: number copy says what to do', (await page3.textContent('#card-said')).startsWith('Copy did not work here.'));
check('no errors without a clipboard', errors3.length === 0, errors3.join(' | '));
await page3.close();

// ---- the page makes no network requests of its own
const quiet = await ctx.newPage();
if (SAFARI) await quiet.addInitScript(standInClipboard);
const asked = [];
quiet.on('request', r => { const at = r.url().replace(URL0, '/'); if (!['/', '/manifest.webmanifest', '/icon-180.png', '/icon-512.png', '/icon-maskable-512.png', '/sw.js', '/favicon.ico'].includes(at) && !at.startsWith('data:')) asked.push(r.method() + ' ' + r.url()); });
await quiet.goto(URL0);
await quiet.waitForTimeout(500);
await quiet.click('nav.tabs a[href="#tools"]');
await quiet.click('#rep-sample');
await quiet.click('#tool-pick .chip[data-tool="chat"]'); await quiet.click('#chat-sample');
await quiet.click('#tool-pick .chip[data-tool="usage"]'); await quiet.click('#use-sample');
await quiet.waitForTimeout(300);
for (const [tool, tap] of [['reply', '#re-sample'], ['backup', '#bk-make']]) { await quiet.click(`#tool-pick .chip[data-tool="${tool}"]`); await quiet.click(tap); }
await quiet.waitForTimeout(200);
check('the page asks only for its own files', asked.length === 0, asked.join(' | '));
check('the page carries its own fonts', await quiet.evaluate(async () => { await document.fonts.ready; return ['700 20px "Zilla Slab"', '400 16px "Atkinson Hyperlegible"', '700 16px "Atkinson Hyperlegible"', '400 14px "JetBrains Mono"'].every(f => document.fonts.check(f)) && [...document.fonts].filter(f => f.status === 'loaded').length >= 3; }));
await quiet.close();

// ---- a key pasted into a box here is removed before anything reads it
{
  const ctxK = await browser.newContext({ ...devices['iPhone 14'], serviceWorkers: 'block' });
  const k = await ctxK.newPage();
  // served over http here, because the engines treat a page opened from a file more loosely
  const site = http.createServer((q, r) => { r.writeHead(q.url === '/' ? 200 : 404, { 'content-type': 'text/html; charset=utf-8' }); r.end(q.url === '/' ? fs.readFileSync(file) : ''); });
  await new Promise(done => site.listen(0, '127.0.0.1', done));
  await k.goto(`http://127.0.0.1:${site.address().port}/`); await k.waitForTimeout(200);
  const KEY = 'sk-ant-' + 'api03-' + 'CHECKcheck0123456789abcdefghijklmnopqrstuvwxyz_-ZZZZ';
  const guard = () => k.evaluate(() => { const g = document.getElementById('key-guard'); return g.hidden ? '' : g.textContent; });
  check('key guard starts hidden', (await guard()) === '');
  const boxes = await k.evaluate(() => [...document.querySelectorAll('textarea:not([readonly]), input[type="text"], input[type="search"]')].map(b => b.id).filter(Boolean));
  check('key guard has boxes to look at', boxes.length >= 8 && ['rep-in', 'chat-in', 're-in', 're-count-in', 'use-in', 'bk-in', 'site-q', 'cmd-q', 'fix-q'].every(b => boxes.includes(b)), boxes.join(','));
  const put = (id, value) => k.evaluate(([i, v]) => { const b = document.getElementById(i); b.value = v; b.dispatchEvent(new Event('input', { bubbles: true })); return b.value; }, [id, value]);
  for (const id of boxes) {
    check('key is taken out of ' + id, (await put(id, 'here it is: ' + KEY)) === '' && /^That was an API key, so the box was emptied\. It was not sent or kept\./.test(await guard()));
    check('ordinary words stay in ' + id, (await put(id, 'drafts')) === 'drafts' && (await guard()) === '');
    await put(id, '');
  }
  check('a key broken over two lines is taken out', (await put('rep-in', KEY.slice(0, 14) + '\n' + KEY.slice(14))) === '');
  check('the short safe form of a key stays', (await put('rep-in', 'key: sk-ant-...QQQQ, 66 characters')).includes('QQQQ') && (await guard()) === '');
  check('words after the prefix are not a key', (await put('rep-in', 'a Claude API key starts with sk-ant-\nNothing was saved.')).includes('Nothing') && (await guard()) === '');
  await k.click('nav.tabs a[href="#tools"]');
  await k.fill('#rep-in', KEY);
  check('typing or pasting a key by hand is caught too', (await k.inputValue('#rep-in')) === '' && await k.locator('#key-guard').isVisible());
  check('no trace of the key in the page or its storage', !(await k.evaluate(v => document.documentElement.innerHTML.includes(v) || JSON.stringify({ ...localStorage }).includes(v) || JSON.stringify({ ...sessionStorage }).includes(v) || location.href.includes(v), KEY)));
  if (shotBase) await k.screenshot({ path: `${shotBase}-keyguard.png` });

  await k.click('#key-guard');
  check('a tap puts the key notice away', (await guard()) === '');

  // the browser itself refuses to send anything from this page
  const tried = await k.evaluate(async () => {
    const seen = []; document.addEventListener('securitypolicyviolation', e => seen.push(e.effectiveDirective));
    let sent = 0;
    try { await fetch('https://example.com/?x=1'); sent += 1; } catch { /* refused */ }
    try { const x = new XMLHttpRequest(); x.open('POST', 'https://example.com/', false); x.send('x'); sent += 1; } catch { /* refused */ }
    const img = new Image(); img.src = 'https://example.com/x.png';
    const s = document.createElement('script'); s.src = 'https://example.com/x.js'; document.head.appendChild(s);
    await new Promise(r => setTimeout(r, 800));
    return { sent, seen, picture: img.naturalWidth };
  });
  check('the page cannot send anything', tried.sent === 0 && tried.seen.includes('connect-src') && tried.seen.includes('img-src') && tried.seen.some(d => d.startsWith('script-src')), JSON.stringify(tried));
  await ctxK.close(); site.closeAllConnections(); site.close();
}
{
  const ctxF = await browser.newContext({ ...devices['iPhone 14'], serviceWorkers: 'block' });
  const f = await ctxF.newPage(), broke = [];
  await f.addInitScript(() => document.addEventListener('securitypolicyviolation', e => { window.broke = (window.broke || []).concat(e.effectiveDirective + ' ' + e.blockedURI); }));
  watch(f, broke);
  await f.goto(URL0); await f.waitForTimeout(500);
  check('the page itself breaks none of its own rules', (await f.evaluate(() => window.broke || [])).length === 0 && !broke.some(b => /Content.Security/i.test(b)), JSON.stringify(await f.evaluate(() => window.broke || [])) + broke.join('|'));
  const step = await f.textContent('#step-3');
  check('step 3 covers Scope, Expires and the one-time copy', /Scope:.*one workspace/s.test(step) && /With Organization the tool cannot use the key/.test(step) && /Expires:/.test(step) && /shown only once/.test(step)
    && await f.locator('#step-3 a.go').getAttribute('href') === 'https://platform.claude.com/keys/api-keys');
  check('cost guess fits a full screenshot', await f.inputValue('#c-in') === '4000');
  // the contact card really downloads under the right name
  await f.click('nav.tabs a[href="#tools"]'); await f.click('#tool-pick .chip[data-tool="chat"]'); await f.click('#chat-sample');
  await f.fill('#card-name', 'Anna'); await f.fill('#card-app', 'Hinge');
  const [saved] = await Promise.all([f.waitForEvent('download', { timeout: 8000 }).catch(() => null), f.click('#card-save')]);
  let body = ''; if (saved) { const chunks = []; for await (const c of await saved.createReadStream()) chunks.push(c); body = Buffer.concat(chunks).toString(); }
  check('the contact card downloads', saved && saved.suggestedFilename() === 'Anna Hinge.vcf' && /^BEGIN:VCARD\r\n/.test(body) && body.includes('FN:Anna Hinge\r\n') && /TEL;TYPE=CELL:\+1\d{10}\r\n/.test(body), saved ? saved.suggestedFilename() : 'no download');
  // printing shows only the command sheet
  await f.emulateMedia({ media: 'print' });
  const printed = await f.evaluate(() => ({ tabs: [...document.querySelectorAll('section.tab')].filter(x => getComputedStyle(x).display !== 'none').map(x => x.id), nav: getComputedStyle(document.querySelector('nav.tabs')).display, rows: [...document.querySelectorAll('#all-commands > li')].filter(x => x.getBoundingClientRect().height > 0).length, all: document.querySelectorAll('#all-commands > li').length }));
  check('print shows only the command sheet', JSON.stringify(printed.tabs) === '["commands"]' && printed.nav === 'none' && printed.rows === printed.all && printed.all > 20, JSON.stringify(printed));
  await ctxF.close();
}
// ---- every width from a small phone to a tablet, at the smallest and largest text, with every tool open
for (const width of [320, 360, 390, 430, 768, 1024]) {
  const ctxW = await browser.newContext({ serviceWorkers: 'block', viewport: { width, height: 800 } });
  const w = await ctxW.newPage();
  const over = [];
  for (const size of [0, 3]) {
    await w.goto(URL0);
    await w.evaluate(n => localStorage.setItem('claudekey-size', JSON.stringify(n)), size);
    await w.reload(); await w.waitForTimeout(150);
    for (const name of ['home', 'setup', 'commands', 'tools', 'help']) {
      await w.click(`nav.tabs a[href="#${name}"]`); await w.waitForFunction(n => document.body.getAttribute('data-tab') === n, name);
      const tools = name === 'tools' ? ['report', 'chat', 'reply', 'usage', 'cost', 'remind', 'backup'] : [''];
      for (const tool of tools) {
        if (tool) { await w.click(`#tool-pick .chip[data-tool="${tool}"]`); const sample = { report: '#rep-sample', chat: '#chat-sample', reply: '#re-sample', usage: '#use-sample' }[tool]; if (sample) await w.click(sample); else if (tool === 'cost') { await w.fill('#c-pin', '1'); await w.fill('#c-pout', '5'); } }
        if (name === 'help') await w.evaluate(() => document.querySelectorAll('#help details').forEach(d => { d.open = true; }));
        if (name === 'home') await w.evaluate(() => document.querySelectorAll('#home details').forEach(d => { d.open = true; }));
        const cut = await w.evaluate(() => [...document.querySelectorAll('section.tab.on *, nav.tabs a, header *')].filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && (r.right > window.innerWidth + 1 || r.left < -1) && !e.closest('svg') && !e.closest('pre'); }).map(e => e.id || e.className || e.nodeName).slice(0, 3));
        if (await sideways(w) || cut.length) over.push(`${size}/${name}/${tool}:${cut.join(',')}`);
      }
    }
  }
  check(`nothing runs off the side at ${width}`, over.length === 0, over.join(' | '));
  await ctxW.close();
}
// ---- keyboard: every stop shows where it is
{
  const ctxT = await browser.newContext({ serviceWorkers: 'block', viewport: { width: 390, height: 844 } });
  const t = await ctxT.newPage(); await t.goto(URL0); await t.waitForTimeout(200);
  const bare = []; let stops = 0;
  for (let n = 0; n < 14; n += 1) {
    await t.keyboard.press(SAFARI ? 'Alt+Tab' : 'Tab');
    const at = await t.evaluate(() => { const e = document.activeElement; if (!e || e === document.body) return null; const ring = n => { const c = getComputedStyle(n); return c.outlineStyle !== 'none' && parseFloat(c.outlineWidth) >= 2; };
      const lit = e.classList.contains('tile') && getComputedStyle(e).backgroundImage !== getComputedStyle([...document.querySelectorAll('.tile')].find(n => n !== e)).backgroundImage;  // a tag's cut corners would cut a ring too, so the whole tag changes color
      return { name: e.id || e.textContent.trim().slice(0, 20), ok: ring(e) || lit || (e.id === 'go' && ring(e.parentNode)) }; });
    if (at) { stops += 1; if (!at.ok) bare.push(at.name); }
  }
  check('keyboard focus is always visible', stops >= 8 && bare.length === 0, stops + ' stops; ' + bare.join(', '));
  await ctxT.close();
}

// ---- scripts off: every section is readable and the install links still work
const plain = await browser.newContext({ ...devices['iPhone 14'], javaScriptEnabled: false });
const page4 = await plain.newPage();
await page4.goto(URL0);
await page4.waitForTimeout(300);
for (const name of ['home', 'setup', 'commands', 'tools', 'help']) check('scripts off shows ' + name, await page4.locator('#' + name).isVisible() && await page4.locator('#' + name + ' > h2, #' + name + ' .rack h2').first().isVisible());
const offHtml = await page4.content();
check('scripts off keeps the red tag', await page4.locator('#go').isVisible() && await page4.locator('#go').getAttribute('href') === run(`curl -fsSL ${SITE}/go.sh | sh`) && await page4.locator('#before').isVisible() && !(await page4.locator('#result').isVisible()));
check('scripts off keeps the install links', offHtml.includes('href="' + run(`curl -fsSL ${SITE}/install-all.sh | sh`).replace(/&/g, '&amp;') + '"') && offHtml.includes('id="all-commands"'));
if (shotBase) await page4.screenshot({ path: `${shotBase}-noscript.png` });  // the whole page is too tall for one picture in some engines
await plain.close();

// ---- a wide screen
const wide = await browser.newContext({ serviceWorkers: 'block', viewport: { width: 1280, height: 800 } });
const page5 = await wide.newPage();
const errors5 = [];
watch(page5, errors5);
await page5.goto(URL0);
await page5.waitForTimeout(300);
check('wide screen', !(await sideways(page5)) && errors5.length === 0 && await page5.evaluate(() => document.querySelector('main, .wrap, body > *').getBoundingClientRect().width <= 1280));
if (shotBase) await page5.screenshot({ path: `${shotBase}-wide.png`, fullPage: false });
await wide.close();

check('no script errors', errors.length === 0, errors.join(' | '));
await browser.close();
await main.stop();
console.log(`browser checks: ${checks}, failed: ${fails.length}, command types built: ${tasks.length}` + (SAFARI ? ', engine: Safari (WebKit)' : ''));
for (const f of fails) console.log('FAIL ' + f);
process.exit(fails.length ? 1 : 0);
