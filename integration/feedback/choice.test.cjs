// The multiple choice questions of the example page (examples/_choice.qmd), with the package's own scripts in jsdom:
// what a check shows, what the copied feedback request holds, and what is saved. `choice-singular` has one right
// answer, `choice-invertible` several.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {JSDOM, VirtualConsole} = require('jsdom');
const page = require('./page-scripts.cjs');
const site = process.env.CTM_INTEGRATION_SITE;

const file = site && path.join(site, 'example.html');
// The example page in a browser whose storage holds `storage`. An error in the page's scripts fails the test.
function open(storage = {}) {
  const virtualConsole = new VirtualConsole();
  virtualConsole.on('jsdomError', error => { throw error; });
  const w = new JSDOM(fs.readFileSync(file, 'utf8'), {url: 'https://integration.invalid/example.html', runScripts: 'outside-only', pretendToBeVisual: true, virtualConsole}).window;
  Object.assign(w, {AbortController, TextEncoder});  // jsdom has no TextEncoder; CTMStore measures a record with it
  w.fetch = () => { throw new Error('Copy mode must not call a provider'); };
  for (const [key, value] of Object.entries(storage)) w.localStorage.setItem(key, value);
  page.run(w, file, page.CHOICE);
  return w;
}
function question(w, label) {
  const cell = w.document.querySelector(`.choice-exercise-cell[data-ctm-id="${label}"]`);
  assert.ok(cell, label + ' is on the example page');
  const data = JSON.parse(cell.querySelector('script.choice-exercise-data').textContent);
  const input = id => cell.querySelector(`input[value="${id}"]`);
  return {
    cell, data,
    right: data.options.filter(option => option.correct), wrong: data.options.filter(option => !option.correct),
    choose(options) {
      for (const {id} of data.options) if (input(id).type === 'checkbox' && input(id).checked) input(id).click();
      for (const {id} of options) input(id).click();
    },
    check() { cell.querySelector('.choice-exercise-check').click(); return cell.querySelector('.choice-exercise-verdict').dataset.state; },
    notes: () => [...cell.querySelectorAll('.choice-exercise-option:has(.choice-exercise-shown-note)')].map(row => row.dataset.option).sort(),
    marks: () => Object.fromEntries([...cell.querySelectorAll('.choice-exercise-option[data-state]')].map(row => [row.dataset.option, row.dataset.state])),
    explained: () => !cell.querySelector('.choice-exercise-explained').hidden,
    order: () => [...cell.querySelectorAll('.choice-exercise-option')].map(row => row.dataset.option),
    async ask() {
      cell.querySelector('.choice-exercise-feedback').click();
      for (let i = 0; i < 40 && !cell.querySelector('pre.ai-feedback-prompt'); i++) await new Promise(resolve => setImmediate(resolve));
      // The instructions, a line USER, and the request as JSON.
      const prompt = cell.querySelector('pre.ai-feedback-prompt').textContent;
      return {prompt, request: JSON.parse(prompt.slice(prompt.indexOf('\nUSER\n') + 6))};
    },
  };
}
const ids = options => options.map(option => option.id).sort();
const stored = w => Object.fromEntries(Object.keys(w.localStorage).map(key => [key, w.localStorage.getItem(key)]));

test('choice-singular: one answer; a miss shows its own note only, the right answer shows every note and the explanation', {skip: !site}, () => {
  const w = open(), q = question(w, 'choice-singular');
  assert.deepEqual([q.data.multiple, q.right.length], [false, 1]);
  assert.equal(q.cell.querySelectorAll('.choice-exercise-options input[type=radio]').length, q.data.options.length);
  assert.ok(q.cell.querySelector('details.ctm-reveal.hint'), 'the hint is a closed panel');
  assert.equal(q.check(), 'empty');
  const miss = q.wrong.find(option => option.note);
  q.choose([miss]);
  assert.deepEqual(q.marks(), {}, 'nothing is graded before Check');
  assert.equal(q.check(), 'wrong');
  assert.deepEqual(q.marks(), {[miss.id]: 'wrong'});
  assert.deepEqual(q.notes(), [miss.id]);
  assert.equal(q.explained(), false);
  q.choose(q.right);
  assert.deepEqual([q.notes(), q.marks()], [[], {}], 'another choice withdraws the result');
  assert.equal(q.check(), 'correct');
  assert.deepEqual(q.marks(), {[q.right[0].id]: 'correct'});
  assert.deepEqual(q.notes(), ids(q.data.options.filter(option => option.note)));
  assert.equal(q.explained(), true);
  w.close();
});

test('choice-invertible: several answers; a miss names no option that is right or missing', {skip: !site}, () => {
  const w = open(), q = question(w, 'choice-invertible');
  assert.equal(q.data.multiple, true);
  assert.ok(q.right.length > 1);
  assert.equal(q.cell.querySelectorAll('.choice-exercise-options input[type=checkbox]').length, q.data.options.length);
  q.choose(q.right.slice(1));
  assert.equal(q.check(), 'wrong');
  assert.deepEqual([q.marks(), q.notes(), q.explained()], [{}, [], false]);
  q.choose([...q.right, q.wrong[0]]);
  assert.equal(q.check(), 'wrong');
  assert.deepEqual([q.marks(), q.notes(), q.explained()], [{}, [q.wrong[0].id], false]);
  q.choose(q.right);
  assert.equal(q.check(), 'correct');
  assert.deepEqual(q.marks(), Object.fromEntries(q.right.map(option => [option.id, 'correct'])));
  assert.equal(q.explained(), true);
  w.close();
});

test('a copied feedback request holds the key, the notes and the explanation only after a right answer', {skip: !site}, async () => {
  for (const label of ['choice-singular', 'choice-invertible']) {
    const w = open(), q = question(w, label);
    const withheld = [...q.data.options.map(option => option.note), q.data.ai.explanation].filter(Boolean);
    const held = request => withheld.filter(text => request.evidence.some(item => item.text.includes(text)));
    const labels = request => request.evidence.map(item => item.label);
    q.choose([q.wrong[0]]);
    q.cell.querySelector('textarea').value = 'REASON_MARKER';
    let {prompt, request} = await q.ask();
    for (const option of q.data.options) assert.ok(request.task.includes(option.text.split('\n')[0]), label + ' lists every option');
    assert.deepEqual(request.responses.map(response => response.id), ['choice', 'reason']);
    assert.equal(request.responses[1].value, 'REASON_MARKER');
    assert.match(prompt, /Do not say or imply which options are correct/);
    assert.deepEqual(JSON.parse(JSON.stringify(request.evidence)), [{label: 'Verdict', text: 'The student has not checked this answer yet.'}], label + ': before a check');
    for (const text of withheld) assert.ok(!prompt.includes(JSON.stringify(text).slice(1, -1)), label + ': ' + text);
    q.check();
    ({request} = await q.ask());
    assert.deepEqual(held(request), [q.wrong[0].note], label + ': the note that the student sees');
    assert.ok(!labels(request).includes('Correct answer'));
    q.choose(q.right);
    q.check();
    ({request} = await q.ask());
    assert.ok(labels(request).includes('Correct answer'));
    assert.deepEqual(held(request), withheld, label + ': after a right answer');
    w.close();
  }
});

test('answer, reason, result and the order of the options are the same after a reload, and Reset removes them', {skip: !site}, () => {
  const first = open(), q = question(first, 'choice-singular'), many = question(first, 'choice-invertible');
  q.choose(q.right);
  assert.equal(q.check(), 'correct');
  const reason = q.cell.querySelector('textarea');
  reason.value = 'A volume of zero';
  reason.dispatchEvent(new first.Event('input', {bubbles: true}));
  reason.dispatchEvent(new first.Event('blur'));
  many.choose([many.right[0]]);
  many.check();
  first.dispatchEvent(new first.Event('pagehide'));
  const storage = stored(first), orders = [q.order(), many.order()];
  first.close();
  const second = open(storage), again = question(second, 'choice-singular'), manyAgain = question(second, 'choice-invertible');
  assert.deepEqual([again.order(), manyAgain.order()], orders);
  const checked = cell => [...cell.querySelectorAll('input:checked')].map(input => input.value);
  assert.deepEqual(checked(again.cell), ids(q.right));
  assert.deepEqual(checked(manyAgain.cell), [many.right[0].id]);
  assert.equal(again.cell.querySelector('textarea').value, 'A volume of zero');
  assert.match(again.cell.querySelector('.choice-exercise-saved').textContent, /100/);
  assert.equal(again.explained(), true, 'the result comes back with its explanation');
  assert.deepEqual([Object.keys(manyAgain.marks()), manyAgain.explained()], [[], false], 'and a miss still does not tell the answer');
  again.cell.querySelector('.choice-exercise-clear').click();
  assert.deepEqual(checked(again.cell), []);
  assert.equal(second.localStorage.getItem(second.CTMStore.key('choice-singular')), null);
  assert.notEqual(second.localStorage.getItem(second.CTMStore.key('choice-invertible')), null, 'Reset removes one answer');
  second.close();
});
