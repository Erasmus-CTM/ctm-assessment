// choice-exercise in Chromium, on a page that Quarto renders (npm run test:browser): accessibility with axe-core in
// light and dark, in every state that a student meets, and a visit with the keyboard only. All files come from this
// computer; a small stand-in for MathJax marks the formulas that the page asks it to typeset.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const http = require('node:http');
const path = require('node:path');
const {setTimeout: sleep} = require('node:timers/promises');
const {chromium} = require('playwright');
const {noQuarto, project, render, remove, FILTERS} = require('./choice-exercise.helpers.cjs');

const skip = noQuarto;
const AXE = require.resolve('axe-core/axe.min.js');
const MATHJAX = `window.MathJax = {typeset: roots => roots.forEach(root => root.querySelectorAll('.math').forEach(math => { math.dataset.typeset = 'true'; }))};
window.MathJax.typeset([document]);`;

const PAGE = `---
title: Questions
---

## Matrices

[A link before the question](other.html)

\`\`\`{.choice-exercise}
#| label: singular
#| shuffle: false
# Determinants
What is always true when $\\det A = 0$?

> Look at the columns of \`A\`.

1. [ ] $A$ is the zero matrix.
   > NOTE-A: try $\\det B$ for another matrix.
2. [x] The columns of $A$ are linearly dependent.
   > NOTE-B: yes.
3. [ ] $A$ has an inverse.

EXPLANATION: see the [definition](other.html) of $\\det A$.
\`\`\`

\`\`\`{.choice-exercise}
#| label: primes
#| shuffle: false
#| partial-credit: true
Which numbers are prime?

- [x] two
- [x] three
  > NOTE-D: only by one and three.
- [ ] four
  > NOTE-C: two times two.
\`\`\`
`;

let dir, server, browser, origin;
const types = {'.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.woff': 'font/woff'};
test.before(async () => {
  if (skip) return;
  // Quarto's default theme. Others can have weaker colours of their own: the blue Check button of cosmo has a contrast of 3.97.
  dir = project({'_quarto.yml': 'project: {type: default, output-dir: _site}\nformat: {html: {theme: {light: default, dark: darkly}}}\n' + FILTERS,
    'index.qmd': PAGE, 'changed.qmd': PAGE.replace('has an inverse', 'has no inverse'),
    'deck.qmd': PAGE.replace('title: Questions', 'title: Deck\nformat: revealjs') + '\n## Last\n\nEnd.\n',
    'centred.qmd': PAGE.replace('title: Questions', 'title: Deck\nformat: {revealjs: {center: true}}') + '\n## Last {visibility="hidden"}\n\nEnd.\n',
    'picture.svg': '<svg xmlns="http://www.w3.org/2000/svg" width="800" height="500"><rect width="800" height="500" fill="teal"/></svg>',
    'picture.qmd': PAGE.replace('title: Questions', 'title: Picture\nformat: {revealjs: {logo: picture.svg, slide-number: true}}').replace('[A link before the question](other.html)', '![](picture.svg)')
      + '\n## Short {.smaller}\n\n![](picture.svg)\n\n```{.choice-exercise}\n#| label: short\n#| feedback: false\n#| reason: false\nWhich colour?\n\n1. [x] Teal\n2. [ ] Red\n```\n\n## Write\n\n![](picture.svg)\n\n::: {.ai-feedback #colour rows="1"}\nWhich colour?\n:::\n',
    'dark.qmd': '---\ntitle: Dark\nformat: {revealjs: {theme: dark}}\n---\n\n' + ['## Dark', '## Light {background-color="white"}'].map((heading, i) =>
      heading + '\n\n```{.choice-exercise}\n#| label: slide-' + (i + 1) + '\nHow much is $1 + 1$?\n\n1. [x] two\n2. [ ] three\n```\n').join('\n')});
  const {status, log} = render(dir);
  assert.equal(status, 0, log);
  const site = path.join(dir, '_site');
  server = http.createServer((request, response) => {
    // An answer is saved per page address: ?changed shows the same page after an edit by the author.
    const url = new URL(request.url, 'http://localhost'), name = url.search === '?changed' ? '/changed.html' : decodeURIComponent(url.pathname);
    const file = path.join(site, path.normalize(name));
    if (!file.startsWith(site + path.sep) || !fs.existsSync(file)) { response.writeHead(404); return response.end(); }
    response.writeHead(200, {'Content-Type': types[path.extname(file)] || 'application/octet-stream'});
    response.end(fs.readFileSync(file));
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  origin = 'http://127.0.0.1:' + server.address().port;
  // No request leaves this computer, not even an early connection that Chromium makes for a CDN in the page.
  browser = await chromium.launch({headless: true, args: ['--no-proxy-server', '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1'], ...(process.env.CHROMIUM_EXECUTABLE ? {executablePath: process.env.CHROMIUM_EXECUTABLE} : {})});
});
test.after(async () => { await browser?.close(); server?.close(); if (dir) remove(dir); });

// Opens the page as a new student: {page, single, multiple, errors}.
async function visit(options = {}) {
  const context = await browser.newContext({viewport: {width: 900, height: 1000}, serviceWorkers: 'block', ...options});
  await context.route(url => url.origin !== origin, route => /\/mathjax@/.test(route.request().url())
    ? route.fulfill({contentType: 'text/javascript', body: MATHJAX}) : route.abort());
  const page = await context.newPage(), errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto(origin + '/index.html');
  if (options.javaScriptEnabled !== false) await page.locator('.choice-exercise-check').last().waitFor();
  return {page, errors, single: page.locator('#choice-exercise-1'), multiple: page.locator('#choice-exercise-2'), close: () => context.close()};
}
// From now on the student has an AI service. Its replies come from the test.
async function useAI(page, wait = 0) {
  await page.context().route('https://ai.invalid/**', route => sleep(wait).then(() => route.fulfill({contentType: 'application/json', headers: {'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': '*'},
    body: JSON.stringify({choices: [{message: {content: 'REPLY: look at the *columns*.'}}]})})));
  await page.evaluate(() => window.AIFeedback.saveConfig({mode: 'api', baseUrl: 'https://ai.invalid/v1', model: 'some-model', apiKey: 'a-key', storage: 'session'}));
}
const verdict = cell => cell.locator('.choice-exercise-verdict');
const option = (cell, words) => cell.locator('.choice-exercise-option', {hasText: words}).locator('input');

// What axe-core finds in the questions, and the elements whose contrast it could measure.
async function violations(page) {
  if (!await page.evaluate(() => !!window.axe)) await page.addScriptTag({path: AXE});
  return page.evaluate(async () => {
    const {violations, passes} = await window.axe.run({include: [['.choice-exercise-cell']]}, {runOnly: {type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice']}});
    return {found: violations.flatMap(v => v.nodes.map(n => `${v.id}: ${n.target.join(' ')} ${n.any[0]?.message || n.failureSummary}`)),
      checked: passes.filter(p => p.id === 'color-contrast').flatMap(p => p.nodes.map(n => n.html))};
  });
}

for (const scheme of ['light', 'dark']) {
  test('axe-core finds nothing in any state: ' + scheme, {skip}, async () => {
    const {page, single, multiple, errors, close} = await visit();
    const clean = async (state, ...seen) => {
      // Colours that are still changing would be measured halfway.
      await page.evaluate(() => Promise.all(document.getAnimations().map(animation => animation.finished.catch(() => {}))));
      const {found, checked} = await violations(page);
      assert.deepEqual(found, [], scheme + ', ' + state);
      for (const text of seen) assert.ok(checked.some(html => html.includes(text)), `${scheme}, ${state}: axe measured the contrast of "${text}"`);
    };
    const setScheme = async () => {
      if (scheme === 'dark' && !await page.evaluate(() => document.body.classList.contains('quarto-dark'))) await page.evaluate(() => window.quartoToggleColorScheme());
      await page.waitForFunction(dark => document.body.classList.contains('quarto-dark') === dark, scheme === 'dark');
    };
    await setScheme();
    await single.locator('summary').click();
    await clean('untouched, with the hint open', 'Look at the columns', '<summary>');
    await single.locator('.choice-exercise-check').click();
    await clean('checked without a choice', 'Choose an answer first.');
    await option(single, 'zero matrix').check();
    await option(multiple, 'two').check();
    await option(multiple, 'four').check();
    for (const cell of [single, multiple]) await cell.locator('.choice-exercise-check').click();
    assert.deepEqual([await verdict(single).getAttribute('data-state'), await verdict(multiple).getAttribute('data-state')], ['wrong', 'wrong']);
    await clean('wrong', '✗ Not correct yet. Try again.', 'NOTE-A', 'choice-exercise-mark');
    await option(multiple, 'four').uncheck();
    await multiple.locator('.choice-exercise-check').click();
    assert.equal(await verdict(multiple).getAttribute('data-state'), 'partial');
    await single.locator('textarea').fill('Because of the zeros.');
    await single.locator('.choice-exercise-feedback').click();
    await single.locator('.ai-feedback-output pre').waitFor();
    await clean('partly right, and with a request to copy', '½ Partly correct', 'ai-feedback-prompt');
    await useAI(page);
    await single.locator('.choice-exercise-feedback').click();
    await single.locator('.ai-feedback-body', {hasText: 'REPLY'}).waitFor();
    await option(single, 'linearly dependent').check();
    assert.ok(await single.locator('.ai-feedback-body').isVisible());
    await clean('a reply about the earlier answer', 'This feedback is about your earlier answer.', 'REPLY');
    await single.locator('.choice-exercise-check').click();
    assert.equal(await verdict(single).getAttribute('data-state'), 'correct');
    await clean('solved', '✓ Correct!', 'NOTE-B', 'EXPLANATION', '>definition<', 'choice-exercise-mark');
    await page.reload();
    await setScheme();
    await single.locator('.choice-exercise-saved', {hasText: 'Last checked'}).waitFor();
    await clean('a second visit', 'Last checked', 'NOTE-B', 'EXPLANATION', '>definition<', 'choice-exercise-mark');
    await page.goto(origin + '/index.html?changed');
    await setScheme();
    await single.locator('.choice-exercise-saved summary').click();
    assert.match(await single.locator('.choice-exercise-saved pre').innerText(), /linearly dependent/);
    await clean('the question has changed', 'Outdated');
    assert.deepEqual(errors, []);
    await close();
  });
}

test('a student can do everything with the keyboard, and always sees where they are', {skip}, async () => {
  const {page, single, multiple, errors, close} = await visit();
  const press = async (...keys) => { for (const key of keys) await page.keyboard.press(key); };
  const focused = () => page.evaluate(() => {
    const element = document.activeElement, style = getComputedStyle(element);
    return {name: element.labels?.[0]?.innerText.trim() || element.innerText?.trim() || element.className, type: element.type || element.localName,
      cell: element.closest('.choice-exercise-cell')?.id, visible: (style.outlineStyle !== 'none' && parseFloat(style.outlineWidth) > 0) || style.boxShadow !== 'none'};
  });
  const expectFocus = async (name, type) => {
    const at = await focused();
    assert.match(at.name, name);
    assert.equal(at.type, type);
    assert.ok(at.visible, at.name + ': the focus can be seen');
  };
  await page.locator('main a', {hasText: 'A link before'}).focus();
  await press('Tab');
  await expectFocus(/zero matrix/, 'radio');
  assert.equal(await single.locator('input:checked').count(), 0, 'reaching the options chooses nothing');
  await press('Space');
  // Arrow keys choose while they move, so nothing may be checked by moving.
  await press('ArrowDown', 'ArrowDown');
  await expectFocus(/has an inverse/, 'radio');
  assert.equal(await verdict(single).innerText(), '');
  await press('Control+Enter');
  assert.match(await verdict(single).innerText(), /Not correct yet/);
  await expectFocus(/has an inverse/, 'radio');
  await press('ArrowUp');
  assert.equal(await verdict(single).innerText(), '');
  await expectFocus(/linearly dependent/, 'radio');
  // The rest of the exercise, in the order on the screen.
  await press('Tab');
  await expectFocus(/^Hint$/, 'summary');
  await press('Enter');
  assert.ok(await single.locator('.ctm-reveal-body').isVisible());
  await press('Tab');
  await expectFocus(/Why did you choose this/, 'textarea');
  await page.keyboard.type('The determinant');
  await press('Enter');
  assert.equal(await verdict(single).innerText(), '', 'Enter is a new line in the reason');
  await page.keyboard.type('is zero.');
  assert.equal(await single.locator('textarea').inputValue(), 'The determinant\nis zero.');
  await press('Tab');
  await expectFocus(/^Check$/, 'button');
  await press('Enter');
  assert.match(await verdict(single).innerText(), /✓ Correct!/);
  await expectFocus(/^Check$/, 'button');
  await press('Tab');
  await expectFocus(/^Clear answer$/, 'button');
  await press('Tab');
  await expectFocus(/^Feedback$/, 'button');
  await press('Enter');
  await single.locator('.ai-feedback-output pre').waitFor();
  assert.match(await single.locator('.ai-feedback-output pre').innerText(), /The determinant\\nis zero\./);
  // The button was off while the request was made. The student goes on from it, to the request, which scrolls with the keys.
  await expectFocus(/^Feedback$/, 'button');
  await press('Tab', 'Tab');
  await expectFocus(/^definition$/, 'a');
  await press('Tab');
  await expectFocus(/^SYSTEM/, 'pre');
  await press('End');
  await page.waitForFunction(() => document.activeElement.scrollTop > 0);
  await press('Tab');
  await expectFocus(/^Copy prompt$/, 'button');
  await press(...Array(5).fill('Shift+Tab'), 'Space');
  assert.equal(await single.locator('input:checked').count(), 0);
  assert.equal(await single.locator('textarea').inputValue(), '');
  await expectFocus(/^Clear answer$/, 'button');
  // Boxes: each has its own stop, and Space chooses.
  await multiple.locator('input').first().focus();
  await press('Space', 'Tab', 'Space', 'Tab');
  await expectFocus(/four/, 'checkbox');
  assert.equal(await multiple.locator('input:checked').count(), 2);
  await press('Meta+Enter');
  assert.match(await verdict(multiple).innerText(), /✓ Correct!/);
  // The button is off, and has no focus, while the student waits for a reply. It gets the focus back, unless the student has gone on.
  await useAI(page, 300);
  const ask = multiple.locator('.choice-exercise-feedback'), reply = multiple.locator('.ai-feedback-body', {hasText: 'REPLY'});
  await ask.focus();
  await press('Enter');
  await page.waitForFunction(() => document.activeElement === document.body);
  await reply.waitFor();
  await expectFocus(/^Feedback$/, 'button');
  await press('Enter');
  await page.waitForFunction(() => document.activeElement === document.body);
  await single.locator('textarea').focus();
  await reply.waitFor();
  await page.waitForFunction(() => ![...document.querySelectorAll('.choice-exercise-feedback')].some(button => button.disabled));
  await expectFocus(/Why did you choose this/, 'textarea');
  assert.deepEqual(errors, []);
  await close();
});

test('screen readers get names, groups, the verdict and the note', {skip}, async () => {
  const {page, single, multiple, close} = await visit();
  const group = page.getByRole('group', {name: 'Choose one answer'});
  assert.equal(await group.getByRole('radio').count(), 3);
  assert.equal(await page.getByRole('group', {name: 'Choose all that apply'}).getByRole('checkbox').count(), 3);
  // MathJax hides its formulas from the name of a box, so the option's own words name it.
  assert.equal(await multiple.getByRole('status').innerText(), '');
  await group.getByRole('radio', {name: 'A is the zero matrix.', exact: true}).check();
  await single.getByRole('button', {name: 'Check', exact: true}).click();
  assert.match(await single.getByRole('status').innerText(), /Not correct yet[\s\S]*There is a note under your answer/);
  const description = id => page.evaluate(id => document.getElementById(id)?.innerText, id);
  // After a check the name tells what the mark on the screen shows, for an option with formulas and for one without.
  const wrong = group.getByRole('radio', {name: 'A is the zero matrix. Not correct', exact: true});
  assert.match(await description(await wrong.getAttribute('aria-describedby')), /NOTE-A/);
  // With several notes, each box has its own.
  for (const words of ['two', 'three']) await option(multiple, words).check();
  await multiple.getByRole('button', {name: 'Check', exact: true}).click();
  assert.match(await multiple.getByRole('status').innerText(), /Correct!/);
  assert.equal(await multiple.getByRole('checkbox', {name: 'two Correct', exact: true}).count(), 1);
  assert.match(await description(await option(multiple, 'four').getAttribute('aria-describedby')), /NOTE-C/);
  assert.match(await description(await option(multiple, 'three').getAttribute('aria-describedby')), /NOTE-D/);
  assert.match(await description(await group.getAttribute('aria-describedby')), /What is always true/);
  assert.equal(await page.getByRole('textbox', {name: 'Why did you choose this?'}).count(), await page.locator('.choice-exercise-reason').count());
  await close();
});

test('formulas in a note and in the explanation are typeset when they appear', {skip}, async () => {
  const {page, single, errors, close} = await visit();
  const count = selector => single.locator(selector + ' .math[data-typeset]').count();
  await option(single, 'zero matrix').check();
  await single.locator('.choice-exercise-check').click();
  assert.equal(await count('.choice-exercise-shown-note'), 1);
  assert.equal(await count('.choice-exercise-explained'), 0);
  await option(single, 'linearly dependent').check();
  await single.locator('.choice-exercise-check').click();
  assert.equal(await count('.choice-exercise-explained'), 1);
  // The last result is back before the page has typeset its formulas.
  await page.reload();
  await single.locator('.choice-exercise-saved', {hasText: 'Last checked'}).waitFor();
  await page.waitForFunction(() => window.MathJax);
  assert.deepEqual([await count('.choice-exercise-shown-note'), await count('.choice-exercise-explained')], [1, 1]);
  assert.deepEqual(errors, []);
  await close();
});

test('a question that is taller than its slide can be answered, and its keys do not move the slides', {skip}, async () => {
  const {page, errors, close} = await visit({viewport: {width: 1100, height: 700}});
  page.setDefaultTimeout(5000);
  await page.goto(origin + '/deck.html');
  await page.waitForFunction(() => window.Reveal?.isReady());
  await page.evaluate(() => window.Reveal.slide(1));
  const slide = () => page.evaluate(() => { const s = window.Reveal.getCurrentSlide(); return [s.id, s.scrollHeight > s.clientHeight, s.scrollTop > 0]; });
  assert.deepEqual(await slide(), ['matrices', true, false]);
  const cell = page.locator('#choice-exercise-1'), check = cell.locator('.choice-exercise-check');
  await option(cell, 'zero matrix').check();
  await check.click();
  assert.match(await verdict(cell).innerText(), /Not correct yet/);
  const box = await check.boundingBox();
  await check.scrollIntoViewIfNeeded();
  assert.ok((await check.boundingBox()).y + box.height <= 700, 'the button can be brought into view');
  assert.deepEqual(await slide(), ['matrices', true, true]);
  await check.focus();
  await page.keyboard.press('Space');
  assert.equal((await slide())[0], 'matrices');
  // The box is as large as the text beside it.
  const [input, text] = await option(cell, 'zero matrix').evaluate(input => [input, input.parentElement].map(element => parseFloat(window.getComputedStyle(element).fontSize)));
  assert.equal(input, text);
  assert.deepEqual(errors, []);
  await close();
});

test('without JavaScript the question can be read, and nothing tells the answer', {skip}, async () => {
  const {page, single, close} = await visit({javaScriptEnabled: false});
  const text = await page.locator('main').innerText();
  for (const words of ['What is always true', 'linearly dependent', 'Which numbers are prime?', 'Please enable JavaScript']) assert.ok(text.includes(words), words);
  assert.doesNotMatch(text, /NOTE-|EXPLANATION|"correct"/);
  assert.equal(await single.getByRole('radio').count(), 3);
  await close();
});

for (const deck of ['deck', 'centred']) {
  test('every button of a tall slide can be reached, also after the exercise has grown, on a computer, a tablet and a phone: ' + deck, {skip}, async () => {
    // On a phone held upright, reveal.js puts the slides below each other.
    for (const [width, height] of [[1280, 800], [820, 1180], [1180, 820], [844, 390], [390, 800]]) {
      const {page, multiple, errors, close} = await visit({viewport: {width, height}});
      await page.goto(`${origin}/${deck}.html`);
      await page.waitForFunction(() => window.Reveal?.isReady());
      const scrollView = await page.evaluate(() => window.Reveal.isScrollView());
      assert.equal(scrollView, width === 390);
      await page.evaluate(scrollView => scrollView ? document.querySelector('#matrices').closest('.scroll-page').scrollIntoView() : window.Reveal.slide(1), scrollView);
      await page.evaluate(() => { for (const box of document.querySelectorAll('#choice-exercise-2 input')) if (box.value !== 'four') box.click(); });
      for (const name of ['check', 'feedback']) await multiple.locator('.choice-exercise-' + name).evaluate(button => button.click());
      await multiple.locator('.ai-feedback-prompt').waitFor();
      await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(() => setTimeout(resolve, 50)))));
      for (const place of ['.choice-exercise-check', '.ai-feedback-output > button']) {
        const hit = await multiple.locator(place).last().evaluate(button => {
          const slide = button.closest('section'), middle = () => { const box = button.getBoundingClientRect(); return [box.x + box.width / 2, box.y + box.height / 2]; };
          // As far as a student can scroll the slide in the direction of the button.
          slide.scrollTop = 0;
          for (let i = 0; i < 400 && document.elementFromPoint(...middle()) !== button; i++) slide.scrollTop += 10;
          return document.elementFromPoint(...middle()) === button;
        });
        assert.ok(hit, `${place} at ${width}x${height}`);
      }
      assert.equal(await page.locator('#ctm-settings .ctm-save-bar button').count(), 4, 'the last slide is no part of this');
      if (!scrollView) assert.equal(await page.locator('.reveal').evaluate(reveal => reveal.getBoundingClientRect().top), 0, 'the settings button does not move the deck');
      assert.deepEqual(errors, []);
      await close();
    }
  });
}

test('a picture keeps its room beside an exercise, and the settings button and a writing task fit on the slide', {skip}, async () => {
  for (const [width, height] of [[1280, 720], [844, 390], [390, 800]]) {
    const {page, errors, close} = await visit({viewport: {width, height}});
    await page.goto(origin + '/picture.html');
    await page.waitForFunction(() => window.Reveal?.isReady());
    const settled = () => page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(() => setTimeout(resolve, 50)))));
    const size = slide => page.locator(`#${slide} img`).evaluate(img => [img.offsetWidth, img.offsetHeight]);
    for (const [i, slide] of ['matrices', 'short', 'write'].entries()) {
      if (width > 390) await page.evaluate(i => window.Reveal.slide(i + 1), i);
      await settled();
      const [wide, high] = await size(slide);
      assert.ok(wide >= 220 && high >= 139, `${slide} at ${width}: ${wide} x ${high}`);
      if (width === 390) continue;
      assert.ok(Math.abs(wide / high - 1.6) < .02, 'the picture keeps its shape');
      // Beside a short question it gets all the room that is left, and nothing scrolls.
      if (slide === 'short') {
        assert.ok(high > 145, String(high));
        assert.ok(await page.locator('#short').evaluate(slide => slide.scrollHeight <= slide.clientHeight));
      }
    }
    if (width > 390) {
      const [gear, number] = await Promise.all(['.ctm-settings-toolbar .ctm-icon-button', '.reveal > .slide-number'].map(place => page.locator(place).boundingBox()));
      assert.ok(gear.y + gear.height <= number.y && gear.x < number.x + number.width, 'one below the other');
      assert.ok(await page.locator('#write').evaluate(slide => slide.scrollWidth <= slide.clientWidth), 'no scrollbar across the slide');
      await page.locator('.ctm-settings-toolbar .ctm-icon-button').focus();
      await page.keyboard.press('Space');
      assert.ok(await page.locator('#ctm-settings').evaluate(dialog => dialog.open), 'Space opens the settings');
      assert.equal(await page.evaluate(() => window.Reveal.getIndices().h), 3, 'and does not move the slides');
    }
    assert.deepEqual(errors, []);
    await close();
  }
});

// The contrast between the text of a place and a colour behind it.
const contrast = (place, background) => place.evaluate((element, background) => {
  const context = document.createElement('canvas').getContext('2d', {willReadFrequently: true});
  const light = colour => {
    context.fillStyle = colour; context.fillRect(0, 0, 1, 1);
    const [r, g, b] = [...context.getImageData(0, 0, 1, 1).data].map(v => (v /= 255) <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4);
    return .2126 * r + .7152 * g + .0722 * b + .05;
  };
  const text = light(getComputedStyle(element).color), page = light(background);
  return Math.max(text, page) / Math.min(text, page);
}, background);

test('results are readable on every page colour, also when the only theme is dark', {skip}, async () => {
  const {page, single, multiple, close} = await visit();
  await option(multiple, 'two').check();
  await multiple.locator('.choice-exercise-check').click();
  for (const answer of ['zero matrix', 'linearly dependent']) {
    await option(single, answer).check();
    await single.locator('.choice-exercise-check').click();
    // Background and text of Quarto's themes cosmo, darkly, solar, superhero, slate and cyborg, and of the slides in moon. The page keeps the class of a light one.
    for (const [background, color] of [['#fff', '#373a3c'], ['#222', '#fff'], ['#002b36', '#adb5bd'], ['#0f2537', '#ebebeb'], ['#272b30', '#aaa'], ['#060606', '#adafae'], ['#002b36', '#93a1a1']]) {
      await page.evaluate(style => { Object.assign(document.body.style, style); }, {background, color});
      // The switch between a light and a dark theme marks the dark one, which can have weaker text than the colours need.
      for (const [marked, least] of background === '#fff' ? [[false, 4.5]] : [[false, 4.5], [true, 7]]) {
        await page.evaluate(marked => document.body.classList.toggle('quarto-dark', marked), marked);
        for (const place of [verdict(single).locator('span').first(), single.locator('.choice-exercise-mark').first(), verdict(multiple).locator('span').first()]) {
          const found = await contrast(place, background);
          assert.ok(found >= least, `"${await place.textContent()}" on ${background}${marked ? ', the dark theme of a pair' : ''}: ${found.toFixed(2)}`);
        }
      }
    }
  }
  await close();
});

test('results and the line about saved answers are readable on a dark and on a light slide of a dark deck', {skip}, async () => {
  const {page, close} = await visit();
  await page.goto(origin + '/dark.html');
  for (const [i, background] of ['#191919', '#ffffff'].entries()) {
    await page.evaluate(i => window.Reveal.slide(i + 1), i);
    const cell = page.locator('#choice-exercise-' + (i + 1));
    for (const answer of ['three', 'two']) {
      await option(cell, answer).check();
      await cell.locator('.choice-exercise-check').click();
      for (const place of [verdict(cell).locator('span').first(), cell.locator('.choice-exercise-mark').first(), page.locator('.ctm-save-summary')]) {
        const found = await contrast(place, background);
        assert.ok(found >= 4.5, `"${await place.textContent()}" on ${background}: ${found.toFixed(2)}`);
      }
    }
  }
  await close();
});
