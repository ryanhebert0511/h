// Phone-size browser check of the website: tabs, command builder, cost estimate, search boxes, theme, copy.
import { chromium, devices } from 'playwright';
import fs from 'fs';
const [,, file, shotBase] = process.argv;
const browser = await chromium.launch();
const ctx = await browser.newContext({ ...devices['iPhone 14'], permissions: ['clipboard-read', 'clipboard-write'] });
const page = await ctx.newPage();
const errors = [], fails = [];
const check = (name, ok, detail) => { if (!ok) fails.push(name + (detail ? ': ' + detail : '')); };
page.on('pageerror', e => errors.push(String(e)));
page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
await page.goto('file://' + file);
await page.waitForTimeout(500);
const sideways = () => page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
const visibleTabs = () => page.evaluate(() => [...document.querySelectorAll('section.tab')].filter(s => getComputedStyle(s).display !== 'none').map(s => s.id));
const TOOL = 'python3 ~/Documents/claudekey.py';

// tabs
check('opens on Setup', JSON.stringify(await visibleTabs()) === '["setup"]');
for (const name of ['commands', 'cost', 'fix', 'more', 'setup']) {
  await page.click(`nav.tabs a[href="#${name}"]`);
  await page.waitForTimeout(120);
  check('tab ' + name, JSON.stringify(await visibleTabs()) === JSON.stringify([name]));
  check('no sideways scroll on ' + name, !(await sideways()));
  check('current mark on ' + name, await page.getAttribute(`nav.tabs a[href="#${name}"]`, 'aria-current') === 'page');
  const small = await page.evaluate(() => [...document.querySelectorAll('section.tab.on a.go, section.tab.on button.go, nav.tabs a')].filter(e => !e.hidden && e.getBoundingClientRect().height > 0 && e.getBoundingClientRect().height < 44).length);
  check('tap targets on ' + name, small === 0, String(small));
  if (shotBase) await page.screenshot({ path: `${shotBase}-${name}.png`, fullPage: true });
}
const covered = await page.evaluate(() => { const nav = document.querySelector('nav.tabs').getBoundingClientRect(); return nav.bottom <= window.innerHeight + 1 && nav.top > window.innerHeight * 0.8; });
check('tab bar sits at the bottom', covered);

// copy installer still carries the tool
await page.click('#copy');
await page.waitForTimeout(300);
const clip = await page.evaluate(() => navigator.clipboard.readText());
check('copy installer', clip.startsWith('#!/usr/bin/env python3') && clip.length > 60000 && (await page.textContent('#copied')).startsWith('Copied.'));

// command builder against the list in the page
await page.click('nav.tabs a[href="#commands"]');
const tasks = JSON.parse(await page.evaluate(() => document.getElementById('tasks').textContent));
const samples = { int: ['0100', '100'], phone: ['(225) 555-0100', '2255550100'], words: ["short, warm; a 'little' playful", 'short, warm a little playful'] };
let built = 0;
for (const task of tasks) {
  await page.selectOption('#task', task.id);
  const parts = [TOOL, task.base];
  if (task.files) {
    check(task.id + ' asks for a file first', (await page.textContent('#built-note')).length > 5 && await page.getAttribute('#run', 'aria-disabled') === 'true');
    await page.fill('#f-files', task.files > 1 ? 'a.png, b.png --x.png c$(rm).png' : 'my shot;.png');
    // spaces and commas split names; anything that is not a letter, digit, dot, dash or underscore is dropped
    parts.push(task.files > 1 ? 'a.png b.png x.png crm.png' : 'my shot.png');
  }
  for (const flag of task.fixed || []) parts.push(flag);
  if (task.value) {
    check(task.id + ' asks for a value first', await page.getAttribute('#run', 'aria-disabled') === 'true');
    await page.fill('#f-value', samples[task.value.kind][0]);
    parts.push(samples[task.value.kind][1]);
  }
  for (const option of task.options || []) { await page.check('#o' + option[0]); parts.push(option[0]); }
  for (const field of task.fields || []) {
    await page.fill('[id="f' + field.flag + '"]', field.flag === '--name' ? ' Anna; rm -rf ~ ' : '--Hinge&&ls');
    parts.push(field.flag, field.flag === '--name' ? 'Anna-rm--rf' : 'Hinge-ls');
  }
  const want = parts.join(' ');
  const got = await page.textContent('#built');
  check('command for ' + task.id, got === want, got + ' != ' + want);
  check('safe characters for ' + task.id, /^[A-Za-z0-9 ._,~\/-]+$/.test(got), got);
  const href = await page.getAttribute('#run', 'href');
  if (task.danger) {
    check('no run button for ' + task.id, await page.evaluate(() => document.getElementById('run').hidden) && href === '#commands');
  } else {
    check('run link for ' + task.id, href === 'ashell:' + encodeURIComponent(got), href);
  }
  if (task.paid) check('paid note for ' + task.id, (await page.textContent('#built-note')) === 'This is a paid request.');
  built += 1;
}
await page.selectOption('#task', 'latest');
await page.click('#copy-built');
await page.waitForTimeout(200);
check('copy the command', await page.evaluate(() => navigator.clipboard.readText()) === TOOL + ' read --latest --chat');
await page.selectOption('#task', 'me');
await page.fill('#f-value', '12345');
check('short number is refused', await page.getAttribute('#run', 'aria-disabled') === 'true' && (await page.textContent('#built')) === '');

// cost estimate
await page.click('nav.tabs a[href="#cost"]');
check('asks for prices', (await page.textContent('#c-sum')) === 'Enter your two prices to see dollars.' && await page.evaluate(() => document.getElementById('c-set').hidden));
await page.fill('#c-pin', '3'); await page.fill('#c-pout', '15');
check('estimate', (await page.textContent('#c-sum')) === 'About $1.62 a month', await page.textContent('#c-sum'));
check('estimate detail', (await page.textContent('#c-detail')) === 'About 150 paid requests a month: 240,000 tokens in and 60,000 out.', await page.textContent('#c-detail'));
check('rates command', (await page.textContent('#c-rates')) === TOOL + ' rates 3 15' && await page.getAttribute('#c-rates-run', 'href') === 'ashell:' + encodeURIComponent(TOOL + ' rates 3 15'));
check('limit command', (await page.textContent('#c-cap')) === TOOL + ' cap --dollars 3' && await page.getAttribute('#c-cap-run', 'href') === 'ashell:' + encodeURIComponent(TOOL + ' cap --dollars 3'));
await page.check('#c-drafts');
check('estimate with drafts', (await page.textContent('#c-sum')) === 'About $2.34 a month' && (await page.textContent('#c-detail')).startsWith('About 300 paid requests a month: 330,000 tokens in and 90,000 out.'), await page.textContent('#c-sum'));
await page.fill('#c-pin', '0.25'); await page.fill('#c-pout', '1.25');
check('small prices', (await page.textContent('#c-rates')) === TOOL + ' rates 0.25 1.25' && (await page.textContent('#c-cap')) === TOOL + ' cap --dollars 1', await page.textContent('#c-rates'));
await page.fill('#c-shots', '');
check('empty number', (await page.textContent('#c-sum')) === 'Fill in the first three numbers.');

// search boxes
await page.click('nav.tabs a[href="#fix"]');
const total = await page.evaluate(() => document.querySelectorAll('#fixes > li').length);
await page.fill('#fix-q', 'clipboard');
const shown = await page.evaluate(() => [...document.querySelectorAll('#fixes > li')].filter(li => !li.hidden).map(li => li.textContent.toLowerCase()));
check('problem search', shown.length >= 2 && shown.length < total && shown.every(t => t.includes('clipboard')), String(shown.length));
await page.fill('#fix-q', 'zzzz');
check('problem search with no match', !(await page.evaluate(() => document.getElementById('fix-none').hidden)));
await page.fill('#fix-q', '');
check('problem search cleared', (await page.evaluate(() => [...document.querySelectorAll('#fixes > li')].filter(li => !li.hidden).length)) === total);
await page.click('nav.tabs a[href="#more"]');
await page.fill('#cmd-q', 'drafts');
const cmds = await page.evaluate(() => [...document.querySelectorAll('#all-commands > li')].filter(li => !li.hidden).map(li => li.textContent));
check('command search', cmds.length >= 2 && cmds.every(t => t.toLowerCase().includes('drafts')), String(cmds.length));
await page.click('#copy-shortcut');
await page.waitForTimeout(200);
check('copy the Shortcut line', await page.evaluate(() => navigator.clipboard.readText()) === TOOL + ' read --latest --chat');

// theme
const themes = [];
for (let i = 0; i < 3; i++) { await page.click('#theme'); themes.push((await page.getAttribute('html', 'data-theme')) + '/' + (await page.textContent('#theme'))); }
check('theme cycle', JSON.stringify(themes) === JSON.stringify(['light/Theme: light', 'dark/Theme: dark', 'null/Theme: auto']), JSON.stringify(themes));

// a link straight to a tab, and an unknown one
const direct = await ctx.newPage();
await direct.goto('file://' + file + '#cost');
await direct.waitForTimeout(200);
check('link to a tab', JSON.stringify(await direct.evaluate(() => [...document.querySelectorAll('section.tab')].filter(s => getComputedStyle(s).display !== 'none').map(s => s.id))) === '["cost"]');
await direct.goto('file://' + file + '#nothing');
await direct.waitForTimeout(200);
check('unknown tab opens Setup', JSON.stringify(await direct.evaluate(() => [...document.querySelectorAll('section.tab')].filter(s => getComputedStyle(s).display !== 'none').map(s => s.id))) === '["setup"]');

// clipboard refused: the installer falls back to the selectable box; storage refused: the theme still works
const page2 = await ctx.newPage();
await page2.addInitScript(() => {
  Object.defineProperty(navigator, 'clipboard', { value: { writeText: () => Promise.reject(new Error('no')) } });
  Object.defineProperty(window, 'localStorage', { get() { throw new Error('no storage'); } });
});
const errors2 = [];
page2.on('pageerror', e => errors2.push(String(e)));
await page2.goto('file://' + file);
await page2.click('#copy');
await page2.waitForTimeout(300);
check('fallback box', await page2.evaluate(() => !document.getElementById('source').hidden && document.getElementById('source').value.length > 60000));
await page2.click('#theme');
check('theme without storage', (await page2.getAttribute('html', 'data-theme')) === 'light' && errors2.length === 0, errors2.join(';'));

// scripts off: every section shows and the setup buttons are still links
const plain = await browser.newContext({ ...devices['iPhone 14'], javaScriptEnabled: false });
const page3 = await plain.newPage();
await page3.goto('file://' + file);
const html3 = await page3.content();
check('without scripts the install link is there', html3.includes('id="install-all" href="ashell:curl'));
await plain.close();

console.log(JSON.stringify({ errors, fails, commandsBuilt: built, result: errors.length + fails.length === 0 ? 'BROWSER CHECK: ZERO ERRORS' : 'BROWSER CHECK: PROBLEMS' }));
await browser.close();
process.exit(errors.length + fails.length === 0 ? 0 : 1);
