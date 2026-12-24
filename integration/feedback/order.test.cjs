// An order-exercise on a page of the whole package: math-exercise shows its steps as a drag-and-drop input, the answer is
// the order of the author's list, and the texts for AI feedback do not tell it.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {spawnSync} = require('node:child_process');
const {JSDOM} = require('jsdom');
const site = process.env.CTM_INTEGRATION_SITE;

test('an order-exercise is a drag-and-drop exercise of math-exercise', {skip: !site}, t => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'ctm-order-'));
  t.after(() => fs.rmSync(dir, {recursive: true, force: true}));
  fs.cpSync(path.join(site, '../_extensions'), path.join(dir, '_extensions'), {recursive: true});
  fs.writeFileSync(path.join(dir, 'page.qmd'), '---\ntitle: Steps\nengine: markdown\nfilters: [ctm-assessment]\nai-feedback:\n  mode: copy\n---\n\n'
    + '[link](#proof)\n\n```{.order-exercise #proof}\n#| label: solve\nSolve $2x+3=7$. Put the steps in order.\n\n> Undo the last operation.\n\n'
    + '1. Write down $2x+3=7$.\n2. Subtract 3.\n3. Divide by 2.\n- Multiply by 2.\n\nREASON of the order.\n```\n');
  const result = spawnSync(process.env.QUARTO_BIN || 'quarto', ['render', 'page.qmd'], {cwd: dir, encoding: 'utf8', timeout: 240000});
  assert.equal(result.status, 0, result.stdout + result.stderr);
  const document = new JSDOM(fs.readFileSync(path.join(dir, 'page.html'), 'utf8')).window.document;
  const cells = document.querySelectorAll('.math-exercise-cell');
  assert.equal(cells.length, 1);
  assert.ok(document.getElementById('proof').contains(cells[0]), 'a link finds the exercise');
  assert.deepEqual([cells[0].dataset.mode, cells[0].dataset.ctmId], ['parsons', 'solve']);
  const [input] = JSON.parse(document.querySelector('[data-parsons]').dataset.parsons);
  const shown = input.items.map(item => item.text);
  const text = key => input.items.find(item => item.key === key).text;
  assert.deepEqual(input.answer.slice(1, -1).split(', ').map(text), ['Write down \\(2x+3=7\\).', 'Subtract 3.', 'Divide by 2.']);
  assert.equal(shown.length, 4);
  assert.notDeepEqual(shown.filter(step => step !== 'Multiply by 2.'), input.answer.slice(1, -1).split(', ').map(text));
  assert.deepEqual([...document.querySelectorAll('details.ctm-reveal')].map(part => [part.classList.contains('hint'), part.open]), [[true, false], [false, false]]);
  // The steps as text, for a page without scripts and for the AI request, stand in the mixed order too.
  assert.deepEqual([...cells[0].querySelectorAll('.math-parsons-static li')].map(item => item.textContent.replace(/\s+/g, ' ').trim()), shown);
});
