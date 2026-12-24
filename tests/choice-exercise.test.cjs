// choice-exercise.js in JSDOM, with the real ctm-libs scripts: grading, the order of the options, what a feedback
// request may contain, and the exercise on the page. No Quarto: the markup is cellMarkup() of choice-exercise.helpers.cjs.
const test = require('node:test');
const assert = require('node:assert/strict');
const {JSDOM} = require('jsdom');
const {component, library, noLibs, cellMarkup} = require('./choice-exercise.helpers.cjs');

const wait = ms => new Promise(resolve => setTimeout(resolve, ms));

// ---- without ctm-libs: the pure functions ------------------------------------------------------------------------

function pureFunctions() {
  const w = new JSDOM('', {runScripts: 'outside-only'}).window;
  w.eval('globalThis.CTMLayout = {ready() {}};');
  w.eval(component('choice-exercise.js'));
  return w.ChoiceExercise;
}
const options = key => [...key].map((mark, i) => ({id: 'abcdef'[i], correct: mark === '+'}));
const graded = (key, chosen, partial) => {
  const {status, score} = pureFunctions().grade(options(key), [...chosen], partial);
  return [status, score];
};

test('one right option: right or wrong, never partly', () => {
  for (const partial of [false, true]) {
    assert.deepEqual(graded('-+-', 'b', partial), ['correct', 1]);
    assert.deepEqual(graded('-+-', 'a', partial), ['wrong', 0]);
    assert.deepEqual(graded('-+-', '', partial), ['wrong', 0]);
  }
});

test('several right options without partial credit: all of them and nothing else', () => {
  assert.deepEqual(graded('++--', 'ab', false), ['correct', 1]);
  assert.deepEqual(graded('++--', 'ba', false), ['correct', 1]);
  for (const chosen of ['a', 'b', 'abc', 'ac', 'abcd', 'cd', '']) assert.deepEqual(graded('++--', chosen, false), ['wrong', 0], chosen);
  assert.deepEqual(graded('+++', 'abc', false), ['correct', 1], 'a question can have right options only');
  assert.deepEqual(graded('+++', 'ab', false), ['wrong', 0]);
});

test('partial credit: the share of right options chosen minus the share of wrong ones, never below 0', () => {
  assert.deepEqual(graded('++--', 'ab', true), ['correct', 1]);
  assert.deepEqual(graded('++--', 'a', true), ['partial', 0.5]);
  assert.deepEqual(graded('++--', 'abc', true), ['partial', 0.5], 'a wrong choice counts against the right ones');
  assert.deepEqual(graded('++--', 'ac', true), ['wrong', 0], 'one right and one wrong cancel out');
  assert.deepEqual(graded('++--', 'abcd', true), ['wrong', 0], 'choosing everything earns nothing');
  assert.deepEqual(graded('++--', 'cd', true), ['wrong', 0], 'not below 0');
  assert.deepEqual(graded('++++--', 'abce', true), ['partial', 0.25]);
  assert.deepEqual(graded('+-----', 'ab', true), ['partial', 0.8]);
  assert.deepEqual(graded('++', 'a', true), ['partial', 0.5], 'no wrong options');
});

const LETTERS = ['a', 'b', 'c', 'd'];
// As CTMStore.seed() writes it: 32 hex digits, and then the exercise's label.
const student = n => require('node:crypto').createHash('md5').update('student ' + n).digest('hex');

test('the order is the same for the same student and question, and leaves the list alone', () => {
  const {shuffled} = pureFunctions(), list = LETTERS.slice();
  const first = Array.from({length: 50}, (_, n) => shuffled(list, 'true', student(n) + '|q').join(''));
  const again = Array.from({length: 50}, (_, n) => pureFunctions().shuffled(list, 'true', student(n) + '|q').join(''));
  assert.deepEqual(first, again);
  assert.deepEqual(list, LETTERS);
  assert.ok(new Set(first).size > 10, 'students get different orders');
  // A new algorithm would reorder the questions of every student who has already started.
  assert.deepEqual([1, 2, 3].map(n => shuffled(list, 'true', student(n) + '|q').join('')), ['dcab', 'cabd', 'dacb']);
});

test('shuffle: false keeps the order; keep-last moves all options but the last', () => {
  const {shuffled} = pureFunctions(), orders = new Set();
  for (let n = 0; n < 200; n++) {
    assert.deepEqual(Array.from(shuffled(LETTERS, 'false', student(n))), LETTERS);
    const order = shuffled(LETTERS, 'keep-last', student(n)).join('');
    assert.equal(order.at(-1), 'd');
    assert.equal([...order].sort().join(''), 'abcd', 'every option once');
    orders.add(order);
  }
  assert.equal(orders.size, 6, 'all orders of the other three');
});

test('every order is possible, and about equally likely', () => {
  const {shuffled} = pureFunctions(), counts = {}, places = [0, 0, 0, 0];
  for (let n = 0; n < 2400; n++) {
    const order = shuffled(LETTERS, 'true', student(n) + '|singular-matrix').join('');
    counts[order] = (counts[order] || 0) + 1;
    // One student, many questions: the option that authors write first must not stay at one place.
    places[shuffled(LETTERS, 'true', student(1) + '|question-' + n).indexOf('a')]++;
  }
  assert.equal(Object.keys(counts).length, 24);
  for (const [order, count] of Object.entries(counts)) assert.ok(count > 60 && count < 140, order + ' ' + count + ' times, about 100 expected');
  for (const count of places) assert.ok(count > 500 && count < 700, places.join(' ') + ', about 600 each expected');
});

// ---- on a page, with ctm-libs --------------------------------------------------------------------------------------

/* A page with questions. storage: what an earlier visit left behind (leave()). feedback, store: load these scripts.
 * policies: the page's feedback policies, as ctm-libs writes them. */
async function open(cells, {storage = {}, feedback = true, store = true, policies} = {}) {
  const dom = new JSDOM(`<!doctype html><html lang="en"><body><main>${[].concat(cells).join('\n')}</main></body></html>`,
    {url: 'https://example.invalid/course/page.html', runScripts: 'outside-only', pretendToBeVisual: true});
  const w = dom.window;
  Object.assign(w, {AbortController, TextEncoder});
  w.fetch = () => { throw new Error('No network in this test.'); };
  for (const [kind, entries] of Object.entries(storage)) for (const [key, value] of Object.entries(entries)) w[kind].setItem(key, value);
  if (policies) w.__aiFeedbackPolicies = policies;
  const files = ['ui/ctm-layout.js', 'locales/ctm-locale.js', 'locales/common.js', 'locales/ui.js', 'locales/choice-exercise.js',
    ...(feedback ? ['feedback/feedback-core.js', 'feedback/feedback-dom.js', 'feedback/ai-feedback.js'] : []), ...(store ? ['ui/ctm-store.js'] : [])];
  for (const file of files) w.eval(library(file));
  const results = [], errors = [];
  w.document.addEventListener('ctm:result', event => results.push(event.detail));
  w.addEventListener('error', event => { errors.push(event.message); event.preventDefault(); });
  w.eval(component('choice-exercise.js'));
  await wait(0);
  return {w, results, errors, cell: n => new Cell(w, w.document.getElementById('choice-exercise-' + (n || 1))),
    record: id => JSON.parse(w.localStorage.getItem(w.CTMStore.key(id || 'q1'))),
    // Leaves the page: what the browser keeps for the next visit.
    leave() {
      w.dispatchEvent(new w.Event('pagehide'));
      const kept = Object.fromEntries(['localStorage', 'sessionStorage'].map(kind => [kind, {...w[kind]}]));
      w.close();
      return kept;
    }};
}

class Cell {
  constructor(w, element) { this.w = w; this.element = element; }
  $(selector) { return this.element.querySelector(selector); }
  all(selector) { return [...this.element.querySelectorAll(selector)]; }
  text(selector) { return this.all(selector).map(element => element.textContent.replace(/\s+/g, ' ').trim()).join('|'); }
  // As a student does it: a click changes the box and sends the events.
  choose(...ids) { for (const id of ids) this.$(`input[value="${id}"]`).click(); return this; }
  check() { this.$('.choice-exercise-check').click(); return this; }
  clear() { this.$('.choice-exercise-clear').click(); return this; }
  write(text) {
    const field = this.$('textarea');
    field.value = text;
    field.dispatchEvent(new this.w.Event('input', {bubbles: true}));
    return this;
  }
  chosen() { return this.all('input').filter(box => box.checked).map(box => box.value).sort().join(''); }
  order() { return this.all('.choice-exercise-option').map(row => row.dataset.option).join(''); }
  verdict() { return [this.$('.choice-exercise-verdict').dataset.state, this.text('.choice-exercise-verdict > span:first-child')]; }
  // What tells the student something about an option.
  notes() { return this.text('.choice-exercise-shown-note'); }
  marks() { return this.all('.choice-exercise-option[data-state]').map(row => row.dataset.option + ' ' + row.dataset.state + ' ' + row.querySelector('.choice-exercise-mark').textContent).join('|'); }
  key(options, target = '.choice-exercise-check') {
    const event = new this.w.KeyboardEvent('keydown', {key: 'Enter', bubbles: true, cancelable: true, ...options});
    this.$(target).dispatchEvent(event);
    return event.defaultPrevented;
  }
  async ask() {
    const button = this.$('.choice-exercise-feedback');
    button.click();
    for (let i = 0; i < 50 && button.disabled; i++) await wait(0);
    assert.equal(button.disabled, false);
    return this.$('.ai-feedback-output pre')?.textContent ?? this.text('.ai-feedback-output');
  }
}

const SINGLE = {label: 'q1', question: 'Which matrix is singular?', explanation: 'EXPLANATION: its determinant is 0.', options: [
  {id: 'a', text: 'the identity matrix', note: 'NOTE-A: its determinant is 1.'},
  {id: 'b', text: 'the zero matrix', note: 'NOTE-B: it sends everything to 0.', correct: true},
  {id: 'c', text: 'a rotation', note: 'NOTE-C: turn back.'},
  {id: 'd', text: 'a reflection'}]};
const MULTIPLE = {label: 'q1', multiple: true, question: 'Which numbers are prime?', explanation: 'EXPLANATION: two divisors.', options: [
  {id: 'a', text: 'two', note: 'NOTE-A: the only even one.', correct: true},
  {id: 'b', text: 'three', correct: true},
  {id: 'c', text: 'four', note: 'NOTE-C: two times two.'},
  {id: 'd', text: 'nine', note: 'NOTE-D: three times three.'}]};

const page = (name, options, run) => test(name, {skip: noLibs}, async () => {
  const opened = [];
  try {
    await run(async (cells, more) => { const p = await open(cells, {...options, ...more}); opened.push(p); return p; });
    for (const p of opened) assert.deepEqual(p.errors, [], 'no error on the page');
  } finally { for (const p of opened) p.w.close(); }
});

// ---- the feedback request --------------------------------------------------------------------------------------------

const RULES = ['Do not say or imply which options are correct, and do not rank, compare or eliminate options.',
  'Do not comment on options that the student did not choose.'];
const step = (prompt, more) => ({'step-prompt': prompt, ...more});
const course = policy => ({layers: [{policies: {course: policy, other: {'max-words': 90}}}], projectPolicy: 'course'});
// The levels at which the policy allows a full solution, counting requests from 1.
const POLICIES = [
  {name: 'the shipped policy', policies: undefined, open: [4, 5, 9]},
  {name: 'own steps, the solution in the middle', open: [2],
    policies: course({'base-prompt': 'Be kind.', steps: [step('One.'), step('Two.', {'allow-full-solution': true}), step('Three.')]})},
  {name: 'own steps without a solution', open: [], policies: course({steps: [step('One.'), step('Two.')]})},
  {name: 'no steps', open: [], policies: course({steps: []})},
  {name: 'no steps, solutions allowed', open: [1, 2, 3, 4, 5, 9], policies: course({steps: [], 'allow-full-solution': true})},
  {name: 'solutions allowed, but not at the first step', open: [2, 3, 4, 5, 9],
    policies: course({'allow-full-solution': true, steps: [step('One.', {'allow-full-solution': false}), step('Two.')]})},
  {name: 'a policy for choice-exercise only', open: [1, 2, 3, 4, 5, 9], policies: {...course({steps: [], 'allow-full-solution': true}), projectPolicy: {'choice-exercise': 'course'}}},
  {name: 'a policy for another component', open: [4, 5, 9], policies: {...course({steps: [], 'allow-full-solution': true}), projectPolicy: {'math-exercise': 'course'}}},
  {name: 'the policy that this question names', open: [2, 3, 4, 5, 9], selected: 'late',
    policies: {layers: [{policies: {late: {steps: [step('One.'), step('Two.', {'allow-full-solution': true})]}}}]}},
];

// What the student can read in copy mode, and the request itself.
function requestAt(w, question, {chosen, assessment = null, level, reason = '', policy = ''}) {
  const F = w.AIFeedback, cell = w.document.querySelector('.choice-exercise-cell');
  const data = JSON.parse(new JSDOM(cellMarkup({...question, policy})).window.document.querySelector('script').textContent);
  const request = w.ChoiceExercise.feedbackRequest(F, cell, data, {order: data.options, chosen: [...chosen], reason, assessment}, level);
  const applied = F.applyPolicy('choice-exercise', request, level, undefined, data.ai.policySelection);
  return {request: JSON.parse(JSON.stringify(request)), prompt: F.buildPrompt(applied), full: applied.feedback.allowFullRewrite};
}
const evidence = (request, label) => request.evidence.filter(item => item.label === label).map(item => item.text);
const notesIn = text => [...new Set(text.match(/NOTE-[A-D]/g) || [])].map(note => note.at(-1)).sort().join('');

// chosen, how the page marked it, and the notes that the student has read on the page by then
const STATES = {
  single: [
    {chosen: 'a', status: null, seen: ''}, {chosen: 'a', status: 'wrong', seen: 'A'}, {chosen: 'd', status: 'wrong', seen: ''},
    {chosen: 'b', status: null, seen: ''}, {chosen: 'b', status: 'correct', seen: 'ABC'}],
  multiple: [
    {chosen: 'ac', status: null, seen: ''}, {chosen: 'ac', status: 'wrong', seen: 'C'}, {chosen: 'cd', status: 'wrong', seen: 'CD'},
    {chosen: 'a', status: 'wrong', seen: ''}, {chosen: 'a', status: 'partial', seen: ''}, {chosen: 'abd', status: 'partial', seen: 'D'},
    {chosen: 'ab', status: null, seen: ''}, {chosen: 'ab', status: 'correct', seen: 'ACD'}]};

for (const {name, policies, open: openLevels, selected} of POLICIES) {
  page('the key, unseen notes and the explanation are sent only with a full solution or a right answer: ' + name, {policies}, async load => {
    for (const [kind, question, key] of [['single', SINGLE, 'the zero matrix'], ['multiple', MULTIPLE, 'two\n- three']]) {
      const {w} = await load(cellMarkup({...question, policy: selected}));
      for (const state of STATES[kind]) for (const level of [1, 2, 3, 4, 5, 9]) {
        const {request, prompt, full} = requestAt(w, question, {...state, level, policy: selected, assessment: state.status && {status: state.status}});
        const where = `${kind}, chosen ${state.chosen}, ${state.status || 'not checked'}, request ${level}`;
        assert.equal(full, openLevels.includes(level), where + ': the policy of this test');
        if (full || state.status === 'correct') {
          assert.deepEqual(evidence(request, 'Correct answer'), ['- ' + key], where);
          assert.equal(evidence(request, "The author's explanation").length, 1, where);
          assert.equal(notesIn(prompt), kind === 'single' ? 'ABC' : 'ACD', where);
          assert.deepEqual(request.criteria, [], where);
        } else {
          assert.deepEqual([...new Set(request.evidence.map(item => item.label))].filter(label => !['Verdict shown to the student', "The author's note on an option"].includes(label)), [], where);
          assert.doesNotMatch(prompt, /EXPLANATION/, where);
          assert.equal(notesIn(prompt), state.seen, where);
          // The rules stay when a course writes its own policy text.
          assert.deepEqual(request.criteria, RULES, where);
          for (const rule of RULES) assert.ok(prompt.includes(rule), where);
        }
      }
    }
  });
}

page('without a full solution the request is the same whatever the key, the unseen notes and the explanation are', {}, async load => {
  // The same page and the same answer; only what the student cannot know differs.
  const change = (question, key) => ({...question, explanation: 'EXPLANATION: another one.', options: question.options.map(option =>
    ({...option, correct: key.includes(option.id), ...(option.id === 'a' ? {} : {note: 'NOTE of ' + option.id + ', rewritten'})}))});
  const cases = [
    {question: SINGLE, other: change(SINGLE, 'c'), chosen: 'a'}, {question: SINGLE, other: change(SINGLE, 'd'), chosen: 'a'},
    // a is a wrong choice in both; which of the others are right differs
    {question: {...MULTIPLE, options: MULTIPLE.options.map(option => ({...option, correct: option.id === 'b'}))}, other: change(MULTIPLE, 'cd'), chosen: 'a'}];
  for (const {question, other, chosen} of cases) for (const status of [null, 'wrong']) for (const level of [1, 2, 3, 4]) {
    const {w} = await load(cellMarkup(question));
    const ask = q => requestAt(w, q, {chosen, level, assessment: status && {status}});
    if (level < 4) assert.deepEqual(ask(question), ask(other));
    else assert.notDeepEqual(ask(question).request, ask(other).request, 'the comparison sees a difference');
    w.close();
  }
});

page('a request carries the question, every option, the answer, the reason, the verdict and the context', {}, async load => {
  const question = {...MULTIPLE, context: {mode: 'auto', refs: 'auto', text: 'A number is prime when …'}, contextText: 'Students know divisors.'};
  const {w} = await load(cellMarkup(question));
  const {request} = requestAt(w, question, {chosen: 'ca', level: 1, reason: 'They look odd.', assessment: {status: 'partial'}});
  assert.equal(request.task, 'Which numbers are prime?\n\nChoose all that apply:\n\n- two\n- three\n- four\n- nine');
  assert.deepEqual(request.responses.map(({label, value}) => [label, value]), [['Chosen answer', '- two\n- four'], ["The student's reason", 'They look odd.']]);
  assert.deepEqual(evidence(request, 'Verdict shown to the student'), ['The page marked this answer as partly correct.']);
  assert.deepEqual(request.materials.map(({role, text}) => [role, text]), [['context', 'A number is prime when …'], ['context', 'Students know divisors.']]);
  const single = requestAt(w, SINGLE, {chosen: 'a', level: 1}).request;
  assert.match(single.task, /\n\nChoose one answer:\n\n/);
  assert.deepEqual(single.responses.map(({id}) => id), ['choice'], 'an empty reason is not sent');
  assert.deepEqual(single.evidence, [], 'no verdict before a check');
  assert.deepEqual(requestAt(w, {...question, context: {mode: 'none', refs: 'none', text: 'A number …'}, contextText: undefined}, {chosen: 'a', level: 1}).request.materials, []);
});

page('the Feedback button: one step further each time, back to the first after a check, open once solved', {}, async load => {
  const cell = (await load(cellMarkup({...SINGLE, shuffle: 'true'}))).cell();
  assert.equal(await cell.ask(), 'Choose an answer first.');
  cell.choose('a');
  for (const level of [1, 2, 3]) {
    const prompt = await cell.ask();
    assert.match(prompt, new RegExp('CURRENT HINT LEVEL: ' + level + ' OF 4'));
    assert.doesNotMatch(prompt, /EXPLANATION|NOTE-|Correct answer|marked this answer/);
  }
  assert.match(await cell.ask(), /CURRENT HINT LEVEL: 4 OF 4[\s\S]*Correct answer[\s\S]*EXPLANATION/);
  cell.check();
  assert.equal(cell.text('.ai-feedback-output'), '', 'a check removes the old feedback');
  const checked = await cell.ask();
  assert.match(checked, /CURRENT HINT LEVEL: 1 OF 4[\s\S]*marked this answer as not correct/);
  assert.equal(notesIn(checked), 'A');
  assert.doesNotMatch(checked, /EXPLANATION|Correct answer/);
  // The options stand in the student's own order, as on the page.
  const task = JSON.parse(checked.slice(checked.indexOf('{"task"'))).task;
  assert.deepEqual(task.split('\n\n').at(-1).split('\n'), cell.all('.choice-exercise-text').map(text => '- ' + text.textContent));
  cell.choose('b');
  assert.equal(cell.text('.ai-feedback-output'), '', 'another choice removes the old feedback');
  assert.doesNotMatch(await cell.ask(), /marked this answer|EXPLANATION|NOTE-|Correct answer/, 'a new choice has no verdict yet');
  cell.check();
  assert.match(await cell.ask(), /CURRENT HINT LEVEL: 1 OF 4[\s\S]*marked this answer as correct[\s\S]*EXPLANATION/);
  cell.choose('c');
  assert.doesNotMatch(await cell.ask(), /marked this answer|EXPLANATION|NOTE-|Correct answer/, 'the right answer is not remembered');
});

// ---- the exercise on the page ------------------------------------------------------------------------------------------

page('a wrong choice shows the verdict and its own note, and never points at the right option', {}, async load => {
  const {w, cell: get, results} = await load(cellMarkup(SINGLE)), cell = get();
  assert.doesNotMatch(w.document.querySelector('main').textContent.replace(cell.$('script').textContent, ''), /NOTE-|EXPLANATION/, 'nothing before a check');
  cell.choose('a');
  assert.equal(cell.verdict()[1], '', 'choosing alone checks nothing: arrow keys choose while they move');
  cell.check();
  assert.deepEqual(cell.verdict(), ['wrong', '✗ Not correct yet. Try again.']);
  assert.equal(cell.marks(), 'a wrong Not correct');
  assert.equal(cell.notes(), 'NOTE-A: its determinant is 1.');
  assert.equal(cell.$('input[value="a"]').getAttribute('aria-describedby'), cell.$('.choice-exercise-option[data-option="a"] .choice-exercise-shown-note').id);
  assert.match(cell.text('.choice-exercise-verdict'), /There is a note under your answer\./);
  assert.equal(cell.$('.choice-exercise-explained').hidden, true);
  assert.equal(cell.text('.choice-exercise-explained'), '');
  assert.deepEqual(results.map(({id, status, score}) => [id, status, score]), [['q1', 'wrong', 0]]);
  // Another choice takes all of it away; without a note there is no word of one.
  cell.choose('d');
  assert.deepEqual([cell.verdict()[1], cell.marks(), cell.notes()], ['', '', '']);
  assert.equal(cell.$('input[value="a"]').hasAttribute('aria-describedby'), false);
  cell.check();
  assert.equal(cell.marks(), 'd wrong Not correct');
  assert.equal(cell.text('.choice-exercise-verdict'), '✗ Not correct yet. Try again.');
  // The same wrong choice later shows its note again.
  cell.choose('a').check();
  assert.equal(cell.notes(), 'NOTE-A: its determinant is 1.');
});

page('several answers: a miss shows notes only of the wrong choices and marks nothing', {}, async load => {
  const cell = (await load(cellMarkup(MULTIPLE))).cell();
  cell.choose('a', 'c').check();
  assert.deepEqual(cell.verdict(), ['wrong', '✗ Not correct yet. Look at each option again.']);
  assert.equal(cell.marks(), '');
  assert.equal(cell.notes(), 'NOTE-C: two times two.', 'the note of the right choice a would tell that it is right');
  cell.choose('c').check();
  assert.deepEqual([cell.verdict()[0], cell.marks(), cell.notes(), cell.$('.choice-exercise-explained').hidden], ['wrong', '', '', true],
    'one right option is missing, and nothing says which');
  assert.equal(cell.text('.choice-exercise-verdict'), '✗ Not correct yet. Look at each option again.');
});

page('a right answer shows every note and the explanation, with their formulas', {}, async load => {
  for (const [question, answer, notes] of [
    [SINGLE, 'b', 'NOTE-A: its determinant is 1.|NOTE-B: it sends everything to 0.|NOTE-C: turn back.'],
    [MULTIPLE, 'ab', 'NOTE-A: the only even one.|NOTE-C: two times two.|NOTE-D: three times three.']]) {
    const {w, cell: get, results} = await load(cellMarkup(question)), cell = get(), typeset = [];
    w.Quarto = {typesetMath: element => typeset.push(element.className)};
    cell.choose(...answer).check();
    assert.deepEqual(cell.verdict(), ['correct', '✓ Correct!']);
    assert.equal(cell.marks(), [...answer].map(id => id + ' correct Correct').join('|'));
    assert.equal(cell.notes(), notes);
    assert.equal(cell.$('.choice-exercise-explained').hidden, false);
    assert.equal(cell.text('.choice-exercise-explained'), question.explanation);
    assert.deepEqual(typeset, [...Array(3).fill('choice-exercise-shown-note'), 'choice-exercise-explained']);
    assert.deepEqual(results.map(({status, score}) => [status, score]), [['correct', 1]]);
    cell.check();
    assert.equal(cell.notes(), notes, 'a second check shows them once, and shows them again');
    assert.equal(cell.text('.choice-exercise-explained'), question.explanation);
    assert.equal(cell.all('.choice-exercise-mark').length, answer.length);
  }
});

page('notes and explanation appear although the page cannot typeset formulas yet', {}, async load => {
  const {w, cell: get} = await load(cellMarkup(SINGLE)), cell = get(), warnings = [];
  w.console.warn = (...args) => warnings.push(args[0]);
  w.Quarto = {typesetMath() { throw new Error('MathJax is not loaded'); }};
  cell.choose('b').check();
  assert.deepEqual([cell.all('.choice-exercise-shown-note').length, cell.text('.choice-exercise-explained')], [3, SINGLE.explanation]);
  assert.equal(warnings.length, 4);
});

page('partial credit is shown and stored as a percentage; without it the same answer is wrong', {}, async load => {
  const page = await load([cellMarkup({...MULTIPLE, partial: true}), cellMarkup({...MULTIPLE, number: 2, label: 'q2'})]);
  page.cell(1).choose('a').check();
  assert.deepEqual(page.cell(1).verdict(), ['partial', '½ Partly correct (50 %)']);
  assert.deepEqual([page.record('q1').result.status, page.record('q1').result.score], ['partial', 0.5]);
  assert.equal(page.cell(1).notes() + page.cell(1).marks(), '', 'nothing says which choice is right');
  page.cell(2).choose('a').check();
  assert.equal(page.cell(2).verdict()[0], 'wrong');
  assert.equal(page.cell(1).verdict()[0], 'partial', 'the other question keeps its verdict');
});

page('a check without a choice asks for one and is not a result', {}, async load => {
  const {cell: get, results, record} = await load(cellMarkup(SINGLE)), cell = get();
  cell.check();
  assert.deepEqual(cell.verdict(), ['empty', 'Choose an answer first.']);
  assert.deepEqual(results, []);
  assert.equal(record(), null);
  cell.choose('b');
  assert.equal(cell.verdict()[1], '');
});

page('Ctrl+Enter and Cmd+Enter check, from an option and from the reason; Enter alone does not', {}, async load => {
  for (const target of ['input[value="b"]', 'textarea']) for (const [keys, checks] of [
    [{ctrlKey: true}, true], [{metaKey: true}, true], [{}, false], [{shiftKey: true}, false], [{ctrlKey: true, isComposing: true}, false], [{ctrlKey: true, key: 'a'}, false]]) {
    const cell = (await load(cellMarkup(SINGLE))).cell();
    cell.choose('b');
    assert.equal(cell.key(keys, target), checks, target + JSON.stringify(keys) + ': the key is used up');
    assert.equal(cell.verdict()[1], checks ? '✓ Correct!' : '', target + JSON.stringify(keys));
  }
  const cell = (await load(cellMarkup(SINGLE))).cell();
  assert.match(cell.$('.choice-exercise-check').getAttribute('aria-keyshortcuts'), /Control\+Enter/);
});

page('the answer, the reason and the last result come back after a reload; notes and explanation do not', {}, async load => {
  const first = await load(cellMarkup(SINGLE));
  first.cell().choose('b').write('Its determinant is 0.').check();
  assert.deepEqual(first.record().inputs, {selected: ['b'], text: ['the zero matrix'], reason: 'Its determinant is 0.'});
  assert.deepEqual([first.record().component, first.record().source], ['choice-exercise', '0123456789abcdef']);
  const second = await load(cellMarkup(SINGLE), {storage: first.leave()}), cell = second.cell();
  assert.equal(cell.chosen(), 'b');
  assert.equal(cell.$('textarea').value, 'Its determinant is 0.');
  assert.match(cell.text('.choice-exercise-saved'), /^Last checked \S+: correct \(100 %\)$/);
  assert.deepEqual([cell.verdict()[1], cell.notes(), cell.marks(), cell.text('.choice-exercise-explained')], ['', '', '', '']);
  assert.doesNotMatch(await cell.ask(), /EXPLANATION|NOTE-|Correct answer/, 'the last result is not a check of this visit');
  cell.check();
  assert.deepEqual([cell.verdict()[0], cell.text('.choice-exercise-saved')], ['correct', '']);
});

page('a choice is saved without a check, and a new choice withdraws the old result', {}, async load => {
  const first = await load(cellMarkup(MULTIPLE));
  first.cell().choose('a', 'b').check().choose('c');
  await wait(350);
  assert.deepEqual([first.record().inputs.selected, first.record().result], [['a', 'b', 'c'], undefined]);
  const second = await load(cellMarkup(MULTIPLE), {storage: first.leave()});
  assert.deepEqual([second.cell().chosen(), second.cell().text('.choice-exercise-saved')], ['abc', '']);
  second.cell().choose('a', 'b', 'c');
  const third = await load(cellMarkup(MULTIPLE), {storage: second.leave()});
  assert.deepEqual([third.record(), third.cell().chosen()], [null, ''], 'an empty answer leaves nothing behind');
});

page('writing a reason after the check keeps the result, on the page and in the saved answer', {}, async load => {
  for (const save of [() => wait(350), cell => cell.$('textarea').dispatchEvent(new cell.w.Event('blur')), cell => cell.w.dispatchEvent(new cell.w.Event('pagehide'))]) {
    const page = await load(cellMarkup(SINGLE)), cell = page.cell();
    cell.choose('a').check().write('I guessed.');
    await save(cell);
    assert.deepEqual([page.record().inputs.reason, page.record().result?.status], ['I guessed.', 'wrong']);
    assert.deepEqual([cell.verdict()[0], cell.notes()], ['wrong', 'NOTE-A: its determinant is 1.']);
    assert.match(await cell.ask(), /I guessed\.[\s\S]*marked this answer as not correct/);
    assert.equal(page.results.length, 1, 'the reason is not graded');
  }
  // A reason alone is kept too, but it is not an answer.
  const page = await load(cellMarkup(SINGLE));
  page.cell().write('No idea yet.');
  const again = await load(cellMarkup(SINGLE), {storage: page.leave()});
  assert.deepEqual([again.cell().$('textarea').value, again.cell().chosen()], ['No idea yet.', '']);
});

page('Clear answer empties the question and deletes the saved answer', {}, async load => {
  const page = await load([cellMarkup(SINGLE), cellMarkup({...SINGLE, number: 2, label: 'q2'})]), cell = page.cell(1);
  page.cell(2).choose('a').check();
  cell.choose('b').write('Because.').check();
  await cell.ask();
  cell.clear();
  assert.deepEqual([cell.chosen(), cell.$('textarea').value, cell.verdict()[1], cell.notes(), cell.marks(), cell.text('.choice-exercise-explained'), cell.text('.ai-feedback-output'), cell.$('.choice-exercise-explained').hidden],
    ['', '', '', '', '', '', '', true]);
  assert.equal(page.record('q1'), null);
  assert.deepEqual([page.cell(2).chosen(), page.record('q2').inputs.selected], ['a', ['a']], 'only this question');
  const again = await load(cellMarkup(SINGLE), {storage: page.leave()});
  assert.deepEqual([again.cell(1).chosen(), again.cell(1).text('.choice-exercise-saved')], ['', '']);
  // "Last checked" goes as well, also when the student stops saving in this course.
  for (const remove of [back => back.cell().clear(), back => back.w.CTMStore.setEnabled(false)]) {
    const checked = await load(cellMarkup(SINGLE));
    checked.cell().choose('a').check();
    const back = await load(cellMarkup(SINGLE), {storage: checked.leave()});
    assert.match(back.cell().text('.choice-exercise-saved'), /Last checked/);
    remove(back);
    assert.equal(back.cell().text('.choice-exercise-saved'), '');
  }
});

page('an answer to a question that has changed is shown, not filled in or counted as current', {}, async load => {
  const first = await load(cellMarkup(SINGLE));
  first.cell().choose('b').write('Its determinant <b>is</b> 0.').check();
  const changed = {...SINGLE, source: 'fedcba9876543210', options: SINGLE.options.slice(1)};
  const second = await load(cellMarkup(changed), {storage: first.leave()}), cell = second.cell();
  assert.deepEqual([cell.chosen(), cell.$('textarea').value], ['', '']);
  assert.match(cell.text('.choice-exercise-saved > p'), /^Last checked .*correct \(100 %\).*Outdated/i);
  assert.match(cell.text('.choice-exercise-saved summary'), /has changed since you answered/);
  assert.equal(cell.$('.choice-exercise-saved details').open, false);
  assert.equal(cell.$('.choice-exercise-saved pre').textContent, 'the zero matrix\nIts determinant <b>is</b> 0.');
  cell.choose('c').check();
  assert.equal(cell.text('.choice-exercise-saved'), '');
  assert.deepEqual([second.record().source, second.record().inputs.selected], ['fedcba9876543210', ['c']]);
});

page('save: false keeps nothing in the browser; the question still works', {}, async load => {
  const page = await load(cellMarkup({...SINGLE, save: false}));
  page.cell().choose('b').write('Because.').check();
  await wait(350);
  assert.equal(page.cell().verdict()[0], 'correct');
  assert.equal(page.record(), null);
  assert.equal((await load(cellMarkup({...SINGLE, save: false}), {storage: page.leave()})).cell().chosen(), '');
});

page('each student has their own order, which a reload keeps', {}, async load => {
  const question = {...SINGLE, shuffle: 'true'}, seen = new Set();
  for (let n = 0; n < 12; n++) {
    const storage = {localStorage: {'ctm|1|%2Fcourse%2F|~seed': student(n)}};
    const first = await load(cellMarkup(question), {storage}), order = first.cell().order();
    assert.equal(order, first.w.ChoiceExercise.shuffled(LETTERS, 'true', student(n) + '|q1').join(''));
    seen.add(order);
    first.cell().choose('b').check();
    assert.equal(first.cell().marks(), 'b correct Correct', 'the marks follow the option, not the place');
    const second = await load(cellMarkup(question), {storage: first.leave()});
    assert.equal(second.cell().order(), order);
    assert.equal(second.cell().chosen(), 'b');
  }
  assert.ok(seen.size > 5, [...seen].join(' '));
  // Without a saved seed the first visit makes one.
  const first = await load(cellMarkup(question)), order = first.cell().order();
  assert.equal((await load(cellMarkup(question), {storage: first.leave()})).cell().order(), order);
  for (let n = 0; n < 12; n++) {
    const storage = {localStorage: {'ctm|1|%2Fcourse%2F|~seed': student(n)}};
    assert.equal((await load(cellMarkup({...question, shuffle: 'keep-last'}), {storage})).cell().order().at(-1), 'd');
    assert.equal((await load(cellMarkup({...question, shuffle: 'false'}), {storage})).cell().order(), 'abcd');
  }
});

page('a build without AI feedback has no Feedback button and no word about it; all else works', {feedback: false}, async load => {
  const page = await load([cellMarkup({...SINGLE, ai: false, reason: true}), cellMarkup({...SINGLE, ai: false, reason: false, number: 2, label: 'q2'})]), cell = page.cell(1);
  assert.equal(cell.$('.choice-exercise-feedback, .ai-feedback-gear, .ai-feedback-output'), null);
  assert.deepEqual([cell.text('.choice-exercise-reason'), cell.$('textarea').hasAttribute('aria-describedby')], ['Why did you choose this?', false]);
  assert.equal(page.cell(2).$('textarea'), null);
  cell.choose('b').write('Because.').check();
  assert.deepEqual([cell.verdict()[0], cell.all('.choice-exercise-shown-note').length, page.record().inputs.reason], ['correct', 3, 'Because.']);
  page.cell(2).choose('a').check().clear();
  assert.equal(page.cell(2).chosen(), '');
  // The page asked for feedback, but its script is missing; or the script is there for another exercise.
  assert.equal((await load(cellMarkup(SINGLE))).cell().$('.choice-exercise-feedback'), null);
  assert.equal((await load(cellMarkup({...SINGLE, ai: false}), {feedback: true})).cell().$('.choice-exercise-feedback'), null);
});

page('without CTMStore the question works and keeps nothing', {store: false}, async load => {
  const {w, cell: get} = await load(cellMarkup({...SINGLE, shuffle: 'true'})), cell = get();
  assert.equal(w.CTMStore, undefined);
  assert.equal(cell.order(), w.ChoiceExercise.shuffled(LETTERS, 'true', '|q1').join(''));
  cell.choose('a').check();
  assert.equal(cell.verdict()[0], 'wrong');
  cell.choose('b').write('Because.').check();
  assert.equal(cell.verdict()[0], 'correct');
  assert.match(await cell.ask(), /EXPLANATION/);
  cell.clear();
  assert.deepEqual([cell.chosen(), cell.$('textarea').value, cell.verdict()[1], w.localStorage.length], ['', '', '', 0]);
});

page('the reason field is labelled, and says that feedback can use it', {}, async load => {
  const cell = (await load(cellMarkup(SINGLE))).cell(), field = cell.$('textarea');
  assert.equal(cell.$('.choice-exercise-reason label').htmlFor, field.id);
  assert.equal(cell.w.document.getElementById(field.getAttribute('aria-describedby')).textContent, 'Optional. Feedback can respond to your reason.');
  assert.equal((await load(cellMarkup({...SINGLE, reason: false}))).cell().$('textarea'), null);
});

page('texts follow the language of the page', {}, async load => {
  const cell = (await load(cellMarkup({...SINGLE, lang: 'de'}))).cell();
  cell.choose('a').check();
  assert.deepEqual([cell.text('.choice-exercise-check'), cell.text('.choice-exercise-clear'), cell.verdict()[1], cell.marks()],
    ['Prüfen', 'Antwort löschen', '✗ Noch nicht richtig. Versuche es erneut.', 'a wrong Nicht richtig']);
});

page('Export my answers gets the chosen text and the reason, in the order on the page', {}, async load => {
  const {w, cell: get} = await load(cellMarkup({...MULTIPLE, shuffle: 'true'}), {storage: {localStorage: {'ctm|1|%2Fcourse%2F|~seed': student(3)}}}), cell = get();
  const item = () => { const {title, parts} = w.CTMStore.exportItems()[0]; return JSON.parse(JSON.stringify({title, parts})); };
  assert.deepEqual([item().title, item().parts.length], ['q1', 0]);
  cell.choose('a', 'b', 'c').write('They look odd.');
  const chosen = cell.all('.choice-exercise-option').filter(row => row.querySelector('input').checked).map(row => row.querySelector('.choice-exercise-text').textContent);
  assert.deepEqual(item().parts.map(({label, text}) => [label, text]), [['Answer', chosen.join('\n')], ['Why did you choose this?', 'They look odd.']]);
});

page('running the script again changes nothing', {}, async load => {
  const {w, cell: get} = await load(cellMarkup(SINGLE)), cell = get();
  w.ChoiceExercise.setup(cell.element);
  assert.deepEqual([cell.all('.choice-exercise-check').length, cell.all('textarea').length], [1, 1]);
});
