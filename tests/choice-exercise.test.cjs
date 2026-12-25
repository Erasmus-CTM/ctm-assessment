// choice-exercise.js in JSDOM, with the real ctm-libs scripts: grading, the order of the options, what a feedback
// request may contain, and the exercise on the page. No Quarto: the markup is cellMarkup() of choice-exercise.helpers.cjs.
const test = require('node:test');
const assert = require('node:assert/strict');
const {JSDOM} = require('jsdom');
const {component, noLibs, cellMarkup, visit} = require('./choice-exercise.helpers.cjs');

const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
async function until(condition) {
  for (let i = 0; i < 200 && !condition(); i++) await wait(0);
  assert.ok(condition(), 'waited too long until ' + condition);
}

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

// A page with questions. The options are those of visit() in choice-exercise.helpers.cjs.
async function open(cells, options) {
  const {w, results, errors} = await visit(`<!doctype html><html lang="en"><body><main>${[].concat(cells).join('\n')}</main></body></html>`, options);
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
  // The request to copy, or the AI's reply, or an error.
  async ask() {
    const button = this.$('.choice-exercise-feedback');
    button.click();
    await until(() => !button.disabled);
    return this.$('.ai-feedback-output pre')?.textContent ?? this.text('.ai-feedback-output');
  }
  async request() { return parsed(await this.ask()); }
}

/* A request as the AI gets it: {prompt, level, full, task, responses, evidence, ...}. level: the hint level, 1 for a policy
 * without steps. full: whether the instructions allow a full solution. */
function parsed(prompt) {
  assert.ok(prompt.includes('\nUSER\n{'), 'a request, not: ' + prompt);
  return {...JSON.parse(prompt.slice(prompt.indexOf('\nUSER\n') + 6)), prompt, level: Number(prompt.match(/CURRENT HINT LEVEL: (\d+) OF/)?.[1] ?? 1),
    full: /A complete rewrite or solution is permitted/.test(prompt)};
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

const page = (name, {todo, ...options}, run) => test(name, {skip: noLibs, todo}, async () => {
  const opened = [];
  try {
    await run(async (cells, more) => { const p = await open(cells, {...options, ...more}); opened.push(p); return p; });
    for (const p of opened) assert.deepEqual(p.errors, [], 'no error on the page');
  } finally { for (const p of opened) p.w.close(); }
});

// ---- the feedback request --------------------------------------------------------------------------------------------

const RULES = ['Do not say or imply which options are correct, and do not rank, compare or eliminate options.',
  'Do not single out an option that the student did not choose.'];
const UNCHECKED = 'The student has not checked this answer yet. Do not say or imply whether it is right or wrong.';
const SOLVED = 'The page marked the answer as correct. Do not suggest that the choice is wrong.';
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
function requestAt(w, question, {chosen, assessment = null, level, reason = '', reasonIsOlder = false, policy = ''}) {
  const F = w.AIFeedback, cell = w.document.querySelector('.choice-exercise-cell');
  const data = JSON.parse(new JSDOM(cellMarkup({...question, policy})).window.document.querySelector('script').textContent);
  const request = w.ChoiceExercise.feedbackRequest(F, cell, data, {order: data.options, chosen: [...chosen], reason, reasonIsOlder, assessment}, level);
  const applied = F.applyPolicy('choice-exercise', request, level, undefined, data.ai.policySelection);
  return {request: JSON.parse(JSON.stringify(request)), prompt: F.buildPrompt(applied), full: applied.feedback.allowFullRewrite};
}
// Every item of evidence that a request may have. seen: the letters of the notes that the student has read. open: with
// the key, the other notes and the explanation.
const VERDICTS = {correct: 'correct', partial: 'partly correct', wrong: 'not correct'};
function evidenceFor(question, status, seen, open) {
  const read = yes => yes ? ' (the student has seen it)' : ' (the student has not seen it)', wasRead = option => seen.includes(option.id.toUpperCase());
  return [{label: 'Verdict', text: status ? `The page marked this answer as ${VERDICTS[status]}. The student has seen this.` : 'The student has not checked this answer yet.'},
    ...(open ? [{label: 'Correct answer', text: question.options.filter(option => option.correct).map(option => '- ' + option.text).join('\n')},
      {label: "The author's explanation" + read(status === 'correct'), text: question.explanation}] : []),
    ...question.options.filter(option => option.note && (open || wasRead(option))).map(option =>
      ({label: "The author's note on an option" + read(wasRead(option)), text: `- ${option.text}\n\n${option.note}`}))];
}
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
    for (const [kind, question] of [['single', SINGLE], ['multiple', MULTIPLE]]) {
      const {w} = await load(cellMarkup({...question, policy: selected}));
      for (const state of STATES[kind]) for (const level of [1, 2, 3, 4, 5, 9]) {
        const {request, prompt, full} = requestAt(w, question, {...state, level, policy: selected, assessment: state.status && {status: state.status}});
        const where = `${kind}, chosen ${state.chosen}, ${state.status || 'not checked'}, request ${level}`;
        assert.equal(full, openLevels.includes(level), where + ': the policy of this test');
        const solved = state.status === 'correct', allowed = full || solved;
        assert.deepEqual(request.evidence, evidenceFor(question, state.status, state.seen, allowed), where);
        // Nothing of it stands anywhere else in the request.
        assert.equal(/EXPLANATION/.test(prompt), allowed, where);
        assert.equal(notesIn(prompt), allowed ? (kind === 'single' ? 'ABC' : 'ACD') : state.seen, where);
        // The rules stay when a course writes its own policy text.
        const rules = [...(solved ? [SOLVED] : []), ...(allowed ? [] : [...(state.status ? [] : [UNCHECKED]), ...RULES])];
        assert.deepEqual(request.criteria, rules, where);
        for (const rule of [SOLVED, UNCHECKED, ...RULES]) assert.equal(prompt.includes(rule), rules.includes(rule), where + ': ' + rule);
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
  assert.deepEqual(request.evidence[0], {label: 'Verdict', text: 'The page marked this answer as partly correct. The student has seen this.'});
  assert.deepEqual(request.materials.map(({role, text}) => [role, text]), [['context', 'A number is prime when …'], ['context', 'Students know divisors.']]);
  const single = requestAt(w, SINGLE, {chosen: 'a', level: 1}).request;
  assert.match(single.task, /\n\nChoose one answer:\n\n/);
  assert.deepEqual(single.responses.map(({id}) => id), ['choice'], 'an empty reason is not sent');
  assert.deepEqual(single.evidence, [{label: 'Verdict', text: 'The student has not checked this answer yet.'}]);
  const older = requestAt(w, SINGLE, {chosen: 'a', level: 1, reason: 'It looks right.', reasonIsOlder: true}).request;
  assert.deepEqual(older.responses[1], {id: 'reason', label: "The student's reason, written for an earlier choice", format: 'text', value: 'It looks right.'});
  assert.deepEqual(requestAt(w, {...question, context: {mode: 'none', refs: 'none', text: 'A number …'}, contextText: undefined}, {chosen: 'a', level: 1}).request.materials, []);
});

// What a request may hold, for a question and what its page shows at that moment.
function expectNoMore(request, question, cell, status, where) {
  const open = request.full || status === 'correct';
  // The options stand in the student's own order, as on the page.
  const order = cell.order(), inOrder = {...question, options: [...question.options].sort((a, b) => order.indexOf(a.id) - order.indexOf(b.id))};
  assert.equal(request.task, `${question.question}\n\n${question.multiple ? 'Choose all that apply:' : 'Choose one answer:'}\n\n${inOrder.options.map(option => '- ' + option.text).join('\n')}`, where);
  assert.deepEqual(request.evidence, evidenceFor(inOrder, status, notesIn(cell.notes()), open), where);
  assert.equal(/EXPLANATION/.test(request.prompt), open, where);
}

page('the Feedback button goes one step further each time, and a check does not start again', {}, async load => {
  const question = {...SINGLE, shuffle: 'true'}, cell = (await load(cellMarkup(question))).cell();
  assert.equal(await cell.ask(), 'Choose an answer first.');
  cell.choose('a');
  const ask = async (level, status, where) => {
    const request = await cell.request();
    assert.deepEqual([request.level, request.full], [level, level === 4], where);
    expectNoMore(request, question, cell, status, where);
    return request;
  };
  await ask(1, null, 'not checked');
  await ask(2, null, 'not checked, again');
  cell.check();
  assert.equal(cell.text('.ai-feedback-output'), '', 'the request to copy knew nothing of the check, so it goes away');
  await ask(3, 'wrong', 'checked');
  await ask(4, 'wrong', 'the last step');
  await ask(4, 'wrong', 'and the last step again');
});

page('the step with the solution comes only after a hint about the same answer', {}, async load => {
  const cell = (await load(cellMarkup(SINGLE))).cell(), levels = [];
  const ask = async (...ids) => {
    if (ids.length) cell.choose(...ids);
    const request = await cell.request();
    levels.push(request.level);
    expectNoMore(request, SINGLE, cell, cell.verdict()[0] || null, levels.join(' '));
  };
  for (let i = 0; i < 4; i++) await ask(...(i ? [] : ['a']));
  await ask('c');  // the right option would be the next one that the student tries
  await ask('d');
  await ask('a');
  await ask();
  cell.choose('c').check();
  await ask();
  await ask();
  assert.deepEqual(levels, [1, 2, 3, 4, 3, 3, 3, 4, 3, 4]);
  // Once the page has marked the answer as correct, there is nothing left to hold back.
  cell.choose('b').check();
  await ask();
  assert.equal(levels.at(-1), 4);
  // The right answer is not remembered for another choice, nor for the same choice before its next check.
  await ask('a');
  await ask('b');
  assert.deepEqual(levels.slice(-2), [3, 3]);
  cell.clear().choose('a');
  await ask();
  assert.equal(levels.at(-1), 1, 'Clear answer starts again');
});

page('after a reload the first request repeats a hint, and only then the solution comes', {}, async load => {
  let page = await load(cellMarkup(SINGLE));
  const next = async (level, status) => {
    const cell = page.cell(), request = await cell.request();
    assert.equal(request.level, level);
    expectNoMore(request, SINGLE, cell, status, 'step ' + level);
  };
  const reload = async () => { page = await load(cellMarkup(SINGLE), {storage: page.leave()}); };
  page.cell().choose('a');
  await next(1, null);
  await reload();
  await next(2, null);
  await next(3, null);
  await reload();
  await next(3, null);
  await reload();
  page.cell().check();
  await next(3, 'wrong');
  await reload();
  await next(3, 'wrong');
  await next(4, 'wrong');
  await reload();
  await next(3, 'wrong');
  page.cell().choose('b').check();
  await reload();
  await next(4, 'correct');
});

// [the policy, the levels of: three requests about one answer, a check, two more about it, one about another answer, two more]
for (const [name, policy, levels] of [
  ['a solution in the middle', {steps: [step('One.'), step('Two.', {'allow-full-solution': true}), step('Three.')]}, [1, 2, 3, 3, 3, 1, 2, 3]],
  ['a solution at the first step', {steps: [step('One.', {'allow-full-solution': true}), step('Two.')]}, [1, 2, 2, 2, 2, 1, 2, 2]],
  ['no solution', {steps: [step('One.'), step('Two.'), step('Three.')]}, [1, 2, 3, 3, 3, 3, 3, 3]],
  ['solutions allowed, except at the first two steps', {'allow-full-solution': true, steps: [step('One.', {'allow-full-solution': false}), step('Two.', {'allow-full-solution': false}), step('Three.')]}, [1, 2, 3, 3, 3, 2, 3, 3]],
  ['a check that starts again', {'reset-on-run': true}, [1, 2, 3, 1, 2, 3, 4, 4]]]) {
  page("the steps of a course's own policy: " + name, {policies: course(policy)}, async load => {
    const cell = (await load(cellMarkup(SINGLE))).cell(), seen = [];
    const ask = async times => { for (let i = 0; i < times; i++) { const request = await cell.request(); seen.push(request.level); expectNoMore(request, SINGLE, cell, cell.verdict()[0] || null, name + ' ' + seen.join(' ')); } };
    cell.choose('a');
    await ask(3);
    cell.check();
    await ask(2);
    cell.choose('d');
    await ask(3);
    assert.deepEqual(seen, levels);
  });
}

page("a check starts the hints again when the course's policy says so, also with a reply on the page", {policies: course({'reset-on-run': true}), reply: () => 'REPLY'}, async load => {
  const cell = (await load(cellMarkup(SINGLE))).cell(), hints = [];
  cell.choose('a');
  for (let i = 0; i < 4; i++) {
    if (i === 3) cell.check();
    await cell.ask();
    hints.push(cell.text('.ai-feedback-hint'));
  }
  assert.deepEqual(hints, ['Hint 1', 'Hint 2', 'Hint 3', 'Hint 1']);
  cell.check();
  assert.match(cell.text('.ai-feedback-output'), /REPLY/, 'the reply on the page stays');
});

// Numbers in [0, 1) that are the same in every run.
function numbers(seed) {
  return () => { seed = (seed * 48271) % 2147483647; return (seed - 1) / 2147483646; };
}
for (const [n, {name, policies, open: openLevels, selected}] of POLICIES.entries()) {
  page('whatever a student does, no request says more than it may: ' + name, {policies}, async load => {
    for (const question of [{...SINGLE, shuffle: 'true', policy: selected}, {...MULTIPLE, partial: true, policy: selected}]) {
      const random = numbers(20 + n), pick = list => list[Math.floor(random() * list.length)], did = [];
      let page = await load(cellMarkup(question)), cell = page.cell(), status = null, about = null, last = 0, full = 0;
      for (let i = 0; i < 90; i++) {
        const action = pick(['choose', 'choose', 'check', 'check', 'ask', 'ask', 'ask', 'ask', 'write', 'reload', ...(i % 10 ? [] : ['clear'])]);
        did.push(action);
        if (action === 'choose') {
          const before = cell.chosen();
          cell.choose(pick(LETTERS));
          if (cell.chosen() !== before) status = null;
        } else if (action === 'check') {
          cell.check();
          status = {empty: null}[cell.verdict()[0]] === null ? null : cell.verdict()[0];
        } else if (action === 'write') cell.write('Reason ' + i);
        else if (action === 'clear') { cell.clear(); status = about = null; last = 0; }
        else if (action === 'reload') {
          page = await load(cellMarkup(question), {storage: page.leave()});
          cell = page.cell();
          about = null;  // the result stays: status does not change
        } else if (cell.chosen()) {
          const request = await cell.request(), where = `${question.multiple ? 'several' : 'one'}: ${did.join(' ')} (chosen ${cell.chosen()}, ${status || 'not checked'}, step ${request.level})`;
          assert.equal(request.full, openLevels.includes(request.level), where + ': the policy of this test');
          expectNoMore(request, question, cell, status, where);
          assert.ok(request.level <= last + 1, where + ': a step was left out after ' + last);
          if (request.full && !openLevels.includes(1) && status !== 'correct') assert.equal(about, cell.chosen(), where + ': the solution without a hint about this answer');
          about = cell.chosen(); last = request.level; full += request.full;
        }
      }
      // The walk came to what it is about.
      assert.ok(openLevels.length ? full > 2 : full === 0, full + ' requests with a solution: ' + did.join(' '));
    }
  });
}

page('the request tells for which choice the reason was written', {}, async load => {
  let page = await load(cellMarkup(SINGLE));
  const label = async () => (await page.cell().request()).responses[1].label;
  page.cell().write('It is empty.').choose('a');
  assert.equal(await label(), "The student's reason", 'written before the first choice');
  page.cell().write('It is quite empty.');
  assert.equal(await label(), "The student's reason");
  page.cell().choose('b');
  assert.equal(await label(), "The student's reason, written for an earlier choice");
  page = await load(cellMarkup(SINGLE), {storage: page.leave()});
  assert.equal(await label(), "The student's reason, written for an earlier choice", 'also after a reload');
  page.cell().choose('a');
  assert.equal(await label(), "The student's reason", 'back at the choice that it was written for');
  page.cell().choose('b').write('It sends everything to 0.');
  assert.equal(await label(), "The student's reason");
  page = await load(cellMarkup(SINGLE), {storage: page.leave()});
  assert.equal(await label(), "The student's reason");
  page.cell().choose('c');
  assert.equal(await label(), "The student's reason, written for an earlier choice", 'a reason that came back belongs to the choice that came back');
  page.cell().clear().choose('a').write('New.');
  assert.equal(await label(), "The student's reason");
});

const EARLIER = 'This feedback is about your earlier answer.';
page('a reason written before the first choice belongs to the choice that is used first', {}, async load => {
  for (const use of [cell => cell.check(), cell => cell.ask()]) {
    const page = await load(cellMarkup(SINGLE)), cell = page.cell();
    cell.write('It has a zero row.').choose('b');
    const request = await use(cell);
    if (typeof request === 'string') assert.equal(parsed(request).responses[1].label, "The student's reason");
    cell.choose('a');
    assert.equal((await cell.request()).responses[1].label, "The student's reason, written for an earlier choice");
  }
});

page('a request to copy goes away when the student changes the reason; a reply stays', {}, async load => {
  const page = await load(cellMarkup(SINGLE)), cell = page.cell().choose('a');
  assert.ok(!(await cell.ask()).includes('Because it is singular.'));
  cell.write('Because it is singular.');
  assert.equal(cell.text('.ai-feedback-output'), '');
  assert.ok((await cell.ask()).includes('Because it is singular.'));
  const other = (await load(cellMarkup(SINGLE), {reply: () => 'A REPLY'})).cell().choose('a');
  await other.ask();
  other.write('Because.');
  assert.match(other.text('.ai-feedback-output'), /A REPLY/);
});

page('a reply stays when the student picks another option, and says that it is about the earlier answer', {}, async load => {
  const sent = [], page = await load(cellMarkup(SINGLE), {reply: body => { sent.push(body); return 'REPLY-' + sent.length + ': try it on the *others*.'; }}), cell = page.cell();
  const output = () => cell.text('.ai-feedback-output'), first = 'Hint 1REPLY-1: try it on the others.';
  cell.choose('a');
  await cell.ask();
  assert.equal(output(), first);
  cell.choose('c');
  assert.equal(output(), EARLIER + first);
  assert.equal(cell.$('.ai-feedback-output').firstElementChild.textContent, EARLIER, 'said before the reply, not after it');
  cell.choose('d');
  assert.equal(output(), EARLIER + first, 'said once');
  cell.choose('a');
  assert.equal(output(), first, 'the answer that the reply is about');
  cell.check();
  assert.equal(output(), first, 'a check of that answer takes nothing away');
  cell.choose('d').check();
  assert.equal(output(), '', 'a check of another answer does');
  await cell.ask();
  assert.equal(output(), 'Hint 2REPLY-2: try it on the others.');
  cell.clear();
  assert.equal(output(), '');
  assert.equal(sent.length, 2, 'only the button sends requests');
  for (const body of sent) assert.doesNotMatch(JSON.stringify(body), /EXPLANATION|NOTE-|Correct answer/);
});

page('a request to copy goes away with the answer that it is about', {}, async load => {
  const cell = (await load(cellMarkup(SINGLE))).cell();
  for (const change of [() => cell.choose('d'), () => cell.check()]) {
    cell.choose('a');
    await cell.ask();
    assert.ok(cell.$('.ai-feedback-output pre'));
    change();
    assert.equal(cell.text('.ai-feedback-output'), '');
  }
});

page('a reply that comes after another choice is not shown', {}, async load => {
  let answer;
  const cell = (await load(cellMarkup(SINGLE), {reply: () => new Promise(resolve => { answer = resolve; })})).cell(), button = cell.$('.choice-exercise-feedback');
  cell.choose('a');
  button.click();
  await until(() => answer);
  cell.choose('c');
  answer('REPLY');
  await until(() => !button.disabled);
  assert.equal(cell.text('.ai-feedback-output'), 'Feedback cancelled.', 'the student learns why nothing comes');
});

page('a check while the reply is on its way: a request about a checked answer goes on, any other is cancelled', {}, async load => {
  for (const [checkedBefore, shown] of [[true, 'Hint 1REPLY'], [false, 'Feedback cancelled.']]) {
    let answer;
    const cell = (await load(cellMarkup(SINGLE), {reply: () => new Promise(resolve => { answer = resolve; })})).cell(), button = cell.$('.choice-exercise-feedback');
    cell.choose('a');
    if (checkedBefore) cell.check();
    button.click();
    await until(() => answer);
    cell.check();
    answer('REPLY');
    await until(() => !button.disabled);
    assert.equal(cell.text('.ai-feedback-output'), shown);
    assert.equal(cell.verdict()[0], 'wrong');
  }
});

page('a reply stays while its formulas are still being typeset, whatever the student does', {}, async load => {
  for (const act of [cell => cell.choose('c'), cell => cell.check()]) {
    const cell = (await load(cellMarkup(SINGLE), {reply: () => 'What is $\\det A$?'})).cell(), button = cell.$('.choice-exercise-feedback');
    let typeset;
    cell.w.AIFeedback.typesetFeedback = () => new Promise(resolve => { typeset = resolve; });
    cell.choose('a');
    button.click();
    await until(() => typeset);
    act(cell);
    typeset();
    await until(() => !button.disabled);
    assert.match(cell.text('.ai-feedback-output'), /Hint 1.*What is/);
    cell.w.AIFeedback.typesetFeedback = async () => {};
    await cell.ask();
    assert.equal(cell.text('.ai-feedback-hint'), 'Hint 2', 'it counts as a hint');
  }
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

page('MathJax typesets a note before Quarto does, because it can load a missing part, and forgets the notes that go', {}, async load => {
  const {w, cell: get} = await load(cellMarkup(SINGLE)), cell = get(), typeset = [], cleared = [];
  w.Quarto = {typesetMath: () => assert.fail('Quarto does not wait for MathJax')};
  w.MathJax = {typesetPromise: async ([element]) => { typeset.push(element.textContent); throw new Error('no such command'); },
    typesetClear: elements => cleared.push(...Array.from(elements).filter(element => element.textContent).map(element => element.className + ' ' + element.isConnected))};
  w.console.warn = () => {};
  cell.choose('a').check();
  assert.deepEqual(typeset, ['NOTE-A: its determinant is 1.']);
  cleared.length = 0;
  cell.choose('b');
  assert.deepEqual(cleared, ['choice-exercise-shown-note true']);
});

page('slides with KaTeX typeset the notes and the explanation as well', {}, async load => {
  const {w, cell: get} = await load(cellMarkup(SINGLE).replace(SINGLE.explanation, '<span class="math inline">x^2</span> and <span class="math display">y_1</span>')), cell = get(), shown = [];
  w.katex = {render: (tex, element, options) => { shown.push([tex, options.displayMode, options.throwOnError]); element.textContent = 'formula'; }};
  cell.choose('b').check();
  assert.deepEqual(shown, [['x^2', false, false], ['y_1', true, false]]);
});

page('Space on a button stays in the exercise, so that slides do not move on', {}, async load => {
  const page = await load(cellMarkup(SINGLE)), cell = page.cell(), outside = [];
  page.w.document.addEventListener('keydown', event => outside.push(event.key + ' ' + event.target.className.split(' ').at(-1)));
  for (const target of ['.choice-exercise-check', '.choice-exercise-feedback', '.choice-exercise-question']) assert.equal(cell.key({key: ' '}, target), false);
  cell.key({key: 'n'}, '.choice-exercise-check');
  assert.deepEqual(outside, ['  choice-exercise-question', 'n choice-exercise-check']);
});

page('two questions on a page share no id, and each reason field has its own label', {}, async load => {
  const page = await load([cellMarkup(SINGLE), cellMarkup({...SINGLE, number: 2, label: 'q2'})]), {document} = page.w;
  for (const n of [1, 2]) page.cell(n).choose('b').write('Because.').check();
  const ids = [...document.querySelectorAll('[id]')].map(element => element.id);
  assert.equal(new Set(ids).size, ids.length, ids.join(' '));
  for (const element of document.querySelectorAll('[aria-describedby]')) assert.ok(element.closest('.choice-exercise-cell').contains(document.getElementById(element.getAttribute('aria-describedby'))));
  assert.deepEqual([...document.querySelectorAll('textarea')].map(field => [field.labels.length, field.autocomplete]), [[1, 'off'], [1, 'off']]);
  // The hints of one question do not count for the other.
  assert.deepEqual([(await page.cell(1).request()).level, (await page.cell(1).request()).level, (await page.cell(2).request()).level], [1, 2, 1]);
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
  const {cell: get, results} = await load(cellMarkup(SINGLE)), cell = get();
  assert.match(cell.$('.choice-exercise-check').getAttribute('aria-keyshortcuts'), /Control\+Enter/);
  cell.choose('b');
  cell.key({ctrlKey: true}, 'input[value="b"]');
  for (let i = 0; i < 3; i++) cell.key({ctrlKey: true, repeat: true}, 'input[value="b"]');
  assert.equal(results.length, 1, 'a held key checks once');
  cell.$('.choice-exercise-explained').innerHTML = '<a href="#there">there</a>';
  assert.equal(cell.key({ctrlKey: true}, '.choice-exercise-explained a'), false, 'on a link the browser opens a new tab');
  assert.equal(results.length, 1);
});

page('after a reload the answer, the reason and the last result come back, with marks, notes and explanation', {}, async load => {
  const first = await load(cellMarkup(SINGLE));
  first.cell().choose('b').write('Its determinant is 0.').check();
  assert.deepEqual(first.record().inputs, {selected: ['b'], text: ['the zero matrix'], reason: 'Its determinant is 0.'});
  assert.deepEqual([first.record().component, first.record().source], ['choice-exercise', '0123456789abcdef']);
  const shown = cell => [cell.chosen(), cell.marks(), cell.notes(), cell.text('.choice-exercise-explained'), cell.$('.choice-exercise-explained').hidden];
  const before = shown(first.cell());
  const second = await load(cellMarkup(SINGLE), {storage: first.leave()}), cell = second.cell();
  assert.deepEqual(shown(cell), before);
  assert.deepEqual([notesIn(before[2]), before[4]], ['ABC', false]);
  assert.equal(cell.$('textarea').value, 'Its determinant is 0.');
  assert.match(cell.text('.choice-exercise-saved'), /^Last checked \S+: correct \(100 %\)$/);
  assert.deepEqual([cell.text('.choice-exercise-verdict'), cell.verdict()[0]], ['', undefined], 'a screen reader would read a verdict out as something new');
  assert.deepEqual(second.results, [], 'coming back is not a check');
  assert.deepEqual((await cell.request()).evidence, evidenceFor(SINGLE, 'correct', 'ABC', true));
  cell.check();
  assert.deepEqual([cell.verdict()[0], cell.text('.choice-exercise-saved'), notesIn(cell.notes()), cell.all('.choice-exercise-mark').length], ['correct', '', 'ABC', 1]);
  cell.choose('a');
  assert.deepEqual(shown(cell), ['a', '', '', '', true]);
});

page('a miss comes back as it was, and still does not point at a right option', {}, async load => {
  const partial = {...MULTIPLE, partial: true};
  for (const [question, answer, status, marks, notes] of [[SINGLE, 'a', 'wrong', 'a wrong Not correct', 'A'], [SINGLE, 'd', 'wrong', 'd wrong Not correct', ''],
    [MULTIPLE, 'ac', 'wrong', '', 'C'], [partial, 'abd', 'partial', '', 'D']]) {
    const first = await load(cellMarkup(question));
    first.cell().choose(...answer).check();
    assert.equal(first.cell().verdict()[0], status);
    const second = await load(cellMarkup(question), {storage: first.leave()}), cell = second.cell(), where = answer + ' ' + status;
    assert.deepEqual([cell.marks(), notesIn(cell.notes()), cell.text('.choice-exercise-explained'), cell.$('.choice-exercise-explained').hidden, cell.verdict()[1]], [marks, notes, '', true, ''], where);
    assert.match(cell.text('.choice-exercise-saved'), /^Last checked/, where);
    const request = await cell.request();
    assert.deepEqual(request.evidence, evidenceFor(question, status, notes, false), where);
  }
});

page('a saved result shows nothing when the page would mark the answer differently now', {}, async load => {
  // Someone changed the browser's storage, or an old version of the page marked it.
  const first = await load(cellMarkup(SINGLE));
  first.cell().choose('a').check();
  const storage = first.leave(), name = Object.keys(storage.localStorage).find(key => storage.localStorage[key].includes('"selected"')), record = JSON.parse(storage.localStorage[name]);
  Object.assign(record.result, {status: 'correct', score: 1});
  storage.localStorage[name] = JSON.stringify(record);
  const cell = (await load(cellMarkup(SINGLE), {storage})).cell();
  assert.deepEqual([cell.chosen(), cell.marks(), cell.notes(), cell.text('.choice-exercise-explained')], ['a', '', '', '']);
  assert.match(cell.text('.choice-exercise-saved'), /Last checked .*: correct/, 'the test changed the record');
  assert.deepEqual((await cell.request()).evidence, evidenceFor(SINGLE, null, '', false));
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

page('writing a reason keeps the result on the page also after a second tab has saved the question', {}, async load => {
  const page = await load(cellMarkup(SINGLE)), cell = page.cell(), name = page.w.CTMStore.key('q1');
  cell.choose('b').check();
  const before = page.record();
  // The browser tells a tab about what another one writes.
  const other = JSON.stringify({...before, inputs: {...before.inputs, reason: 'From the other tab'}});
  page.w.localStorage.setItem(name, other);
  page.w.dispatchEvent(new page.w.StorageEvent('storage', {key: name, newValue: other, storageArea: page.w.localStorage}));
  cell.write('Its determinant is 0.');
  await wait(350);
  assert.equal(cell.verdict()[0], 'correct');
  // The page and the store each read the clock, so the two times can differ.
  const {inputs, result} = page.record();
  assert.deepEqual([inputs.reason, result.status, result.score], ['Its determinant is 0.', before.result.status, before.result.score]);
  assert.ok(Math.abs(new Date(result.at) - new Date(before.result.at)) < 1000);
  // The same after a reload.
  const again = await load(cellMarkup(SINGLE), {storage: page.leave()});
  again.w.localStorage.setItem(name, other);
  again.w.dispatchEvent(new again.w.StorageEvent('storage', {key: name, newValue: other, storageArea: again.w.localStorage}));
  again.cell().write('One more word.');
  await wait(350);
  assert.equal(again.record().result?.status, 'correct');
  again.cell().choose('a');
  await wait(350);
  assert.equal(again.record().result, undefined, 'another choice still withdraws it');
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
  assert.deepEqual([cell.marks(), cell.notes(), cell.text('.choice-exercise-explained')], ['', '', ''], 'the old result is not one of this question');
  // Neither a check without a choice nor a reason alone takes the old answer away.
  const old = second.record();
  cell.check().write('Let me see.');
  await wait(350);
  assert.ok(cell.$('.choice-exercise-saved details'));
  assert.deepEqual(second.record(), old);
  cell.choose('c').check();
  assert.equal(cell.text('.choice-exercise-saved'), '');
  assert.deepEqual([second.record().source, second.record().inputs.selected], ['fedcba9876543210', ['c']]);
});

page('a removed question leaves no active result and its answer returns with the same label', {}, async load => {
  const remaining = {...SINGLE, number: 2, label: 'q2'};
  const first = await load([cellMarkup(SINGLE), cellMarkup(remaining)]);
  first.cell(1).choose('b').check();
  first.cell(2).choose('c').check();
  const second = await load(cellMarkup({...remaining, number: 1}), {storage: first.leave()});
  assert.equal(second.cell().chosen(), 'c');
  assert.deepEqual(Array.from(second.w.CTMStore.exportItems(), item => item.title), ['q2']);
  const returned = await load([cellMarkup({...remaining, number: 1}), cellMarkup({...SINGLE, number: 2})], {storage: second.leave()});
  assert.equal(returned.cell(1).chosen(), 'c');
  assert.equal(returned.cell(2).chosen(), 'b');
});

page('after a question has changed, a reason alone is kept again once the old answer is gone', {}, async load => {
  const changed = {...SINGLE, source: 'fedcba9876543210'};
  for (const leaveOld of [cell => cell.clear(), cell => { cell.choose('b').check(); cell.w.document.querySelector('.choice-exercise-clear').click(); }]) {
    const before = await load(cellMarkup(SINGLE));
    before.cell().choose('a').write('Old reason.').check();
    const page = await load(cellMarkup(changed), {storage: before.leave()}), cell = page.cell();
    cell.write('A new idea.');
    await wait(300);
    assert.equal(page.record().inputs.reason, 'Old reason.', 'a reason alone does not replace the old answer');
    leaveOld(cell);
    cell.write('A new idea.');
    await wait(300);
    assert.equal(page.record()?.inputs.reason, 'A new idea.');
  }
  // A choice that is taken back also replaces the old answer.
  const before = await load(cellMarkup(MULTIPLE));
  before.cell().choose('a').write('Old reason.').check();
  const page = await load(cellMarkup({...MULTIPLE, source: changed.source}), {storage: before.leave()});
  page.cell().choose('b', 'b');
  await wait(300);
  page.cell().write('A new idea.');
  await wait(300);
  assert.equal(page.record()?.inputs.reason, 'A new idea.');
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

page('a page in Nynorsk writes dates as in Bokmål, for a browser that does not know Nynorsk', {}, async load => {
  const first = await load(cellMarkup({...SINGLE, lang: 'nn'}));
  first.cell().choose('b').check();
  const used = [], storage = first.leave(), {toLocaleDateString} = Date.prototype;
  const page = await load(cellMarkup({...SINGLE, lang: 'nn'}), {storage, before(w) {
    w.Date.prototype.toLocaleDateString = function (locale) { used.push([].concat(locale).join(' ')); return toLocaleDateString.call(this, 'nb'); };
  }});
  assert.ok(page.cell().text('.choice-exercise-saved'));
  assert.deepEqual(used, ['nn nb']);
});

page('right and wrong are not swapped in any language, and the AI replies in the language of the question', {}, async load => {
  for (const [lang, right, wrong] of [['en', 'Correct', 'Not correct'], ['de', 'Richtig', 'Nicht richtig'], ['nb', 'Riktig', 'Ikke riktig'], ['nn', 'Rett', 'Ikkje rett']]) {
    const cell = (await load(cellMarkup({...SINGLE, lang}))).cell();
    cell.choose('a').check();
    assert.equal(cell.marks(), 'a wrong ' + wrong);
    cell.choose('b').check();
    assert.equal(cell.marks(), 'b correct ' + right);
    assert.ok((await cell.request()).prompt.includes('Write explanations in ' + lang + '.'));
  }
});

page('the page counts a question as answered with a choice, not with a reason alone', {}, async load => {
  const seen = [], before = w => w.document.addEventListener('ctm:store-restore', event => seen.push(event.detail.answered));
  for (const answer of [cell => cell.write('No idea.'), cell => cell.choose('a')]) {
    const first = await load(cellMarkup(SINGLE));
    answer(first.cell());
    await load(cellMarkup(SINGLE), {storage: first.leave(), before});
  }
  assert.deepEqual(seen, [false, true]);
});

page('the verdict speaks of notes only when a chosen option has one, once, with a rounded score', {}, async load => {
  const cell = (await load(cellMarkup(SINGLE))).cell();
  cell.check().check();
  assert.equal(cell.verdict()[1], 'Choose an answer first.');
  cell.choose('d').check();
  assert.equal(cell.text('.choice-exercise-sr'), '', 'only other options have a note');
  const thirds = {...MULTIPLE, partial: true, options: MULTIPLE.options.map(option => ({...option, correct: option.id !== 'd'}))};
  assert.match((await load(cellMarkup(thirds))).cell().choose('a', 'b').check().verdict()[1], /\(67 %\)/);
});

page('an option has no button in its label, and its name holds pictures and all paragraphs', {}, async load => {
  const html = '<p>first <span class="math inline">\\(x\\)</span></p><p>second</p><pre><button class="code-copy-button">Copy</button><code>y</code></pre><img src="p.png" alt="a parabola">';
  const cell = (await load(cellMarkup({...SINGLE, options: [{id: 'a', text: 'first', formulas: ['x'], html}, SINGLE.options[1]]}))).cell();
  assert.equal(cell.all('label button').length, 0);
  assert.equal(cell.$('input[value="a"]').getAttribute('aria-label'), 'first x second y a parabola');
});

page('texts follow the language of the page', {}, async load => {
  const cell = (await load(cellMarkup({...SINGLE, lang: 'de'}))).cell();
  cell.choose('a').check();
  assert.deepEqual([cell.text('.choice-exercise-check'), cell.text('.choice-exercise-clear'), cell.verdict()[1], cell.marks(), cell.text('.choice-exercise-sr')],
    ['Überprüfen', 'Antwort löschen', '✗ Noch nicht richtig. Versuche es erneut.', 'a wrong Nicht richtig', 'Unter deiner Antwort steht eine Anmerkung.']);
});

page('Export my answers gets the chosen text and the reason, in the order on the page', {}, async load => {
  const {w, cell: get} = await load(cellMarkup({...MULTIPLE, shuffle: 'true'}), {storage: {localStorage: {'ctm|1|%2Fcourse%2F|~seed': student(3)}}}), cell = get();
  const item = () => { const {title, parts} = w.CTMStore.exportItems()[0]; return JSON.parse(JSON.stringify({title, parts})); };
  assert.deepEqual([item().title, item().parts.length], ['q1', 0]);
  cell.choose('a', 'b', 'c').write('They look odd.');
  const chosen = cell.all('.choice-exercise-option').filter(row => row.querySelector('input').checked).map(row => row.querySelector('.choice-exercise-text').textContent);
  assert.deepEqual(item().parts.map(({label, text}) => [label, text]), [['Answer', chosen.join('\n')], ['Why did you choose this?', 'They look odd.']]);
});

// As choice-exercise.lua writes options with formulas, emphasis and references.
const FORMULAS = {label: 'q1', question: 'Which one?', options: [
  {id: 'a', text: '\\(x^2\\) as in @eq-one, *not* 3\\*4', plain: '\\(x^2\\) as in @eq-one, not 3*4', formulas: ['x²'],
    html: '<span class="math inline">\\(x^2\\)</span> as in <a href="#eq-one" class="quarto-xref">Equation 1.2</a>, <em>not</em> 3*4'},
  {id: 'b', text: '**both**', plain: 'both', html: '<strong>both</strong>', correct: true}]};

page('a screen reader hears the reference and the mark of an option with formulas', {}, async load => {
  const {cell: get} = await load(cellMarkup(FORMULAS)), cell = get(), name = id => cell.$(`input[value="${id}"]`).getAttribute('aria-label');
  assert.equal(name('a'), 'x² as in Equation 1.2, not 3*4');
  cell.choose('a').check();
  assert.equal(name('a'), 'x² as in Equation 1.2, not 3*4 Not correct', 'the name hides the mark beside the option');
  cell.choose('b');
  assert.equal(name('a'), 'x² as in Equation 1.2, not 3*4');
  cell.check();
  assert.equal(name('b'), null, 'an option without a formula is named by its own text, with the mark in it');
  assert.equal(cell.text('.choice-exercise-option[data-option="b"] label'), 'bothCorrect');
  // Right, and with a reload.
  const swapped = {...FORMULAS, options: FORMULAS.options.map(option => ({...option, correct: option.id === 'a'}))};
  const first = await load(cellMarkup(swapped));
  first.cell().choose('a').check();
  const second = await load(cellMarkup(swapped), {storage: first.leave()});
  assert.equal(second.cell().$('input[value="a"]').getAttribute('aria-label'), 'x² as in Equation 1.2, not 3*4 Correct');
});

page('students read their answer without the marks of Markdown, and the AI gets the Markdown', {}, async load => {
  const first = await load(cellMarkup(FORMULAS)), cell = first.cell();
  cell.choose('a').check();
  assert.deepEqual(first.record().inputs.text, [FORMULAS.options[0].plain]);
  assert.equal(first.w.CTMStore.exportItems()[0].parts[0].text, FORMULAS.options[0].plain);
  assert.equal((await cell.request()).responses[0].value, '- ' + FORMULAS.options[0].text);
  const changed = await load(cellMarkup({...FORMULAS, source: 'fedcba9876543210'}), {storage: first.leave()});
  assert.equal(changed.cell().$('.choice-exercise-saved pre').textContent, FORMULAS.options[0].plain);
});

page('running the script again changes nothing', {}, async load => {
  const {w, cell: get} = await load(cellMarkup(SINGLE)), cell = get();
  w.ChoiceExercise.setup(cell.element);
  assert.deepEqual([cell.all('.choice-exercise-check').length, cell.all('textarea').length], [1, 1]);
});
