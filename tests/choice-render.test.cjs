// choice-exercise.lua and question.lua through Quarto: the HTML of a question, what readers and the site search can
// see of its answer, the other formats, the messages for authors, and the hash that ties saved answers to a question.
const test = require('node:test');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const {spawnSync} = require('node:child_process');
const {JSDOM} = require('jsdom');
const {noQuarto, quarto, cellMarkup, project, render, remove, FILTERS} = require('./choice-exercise.helpers.cjs');

const skip = noQuarto;
const folders = [];
test.after(() => folders.forEach(remove));
const create = files => { folders.push(project(files)); return folders.at(-1); };
const block = (text, fence = '```') => `${fence}{.choice-exercise}\n${text.trim()}\n${fence}\n\n`;
const id8 = text => crypto.createHash('sha1').update(text).digest('hex').slice(0, 8);

const SINGLE = `
#| label: single
Which matrix is singular?

1. [ ] the identity matrix
   > NOTEWORD its determinant is 1.
2. [x] the zero matrix
   > NOTEWORD it sends everything to 0.
3. [ ] a rotation

EXPLANATIONWORD its determinant is 0.`;
const MULTIPLE = `
#| label: multiple
#| partial-credit: true
#| shuffle: keep-last
#| reason: false
Which numbers are prime?

- [x] two
- [x] three
- [ ] four
  > NOTEWORD two times two.
- [ ] none of these`;

// Hash variants of one question. The first list must keep saved answers, the second must withdraw them.
const HASHED = `What is $1+1$? Choose with care.

> Count.

- [x] two
- [x] \`1+1\`
- [ ] $3$
  > Too many.

Because.`;
const SAME = {
  'another order': [['- [x] two\n- [x] `1+1`', '- [x] `1+1`\n- [x] two']],
  'another note': [['Too many.', 'Not **quite**.']],
  'no note': [['  > Too many.\n', '']],
  'another hint': [['> Count.', '> Count slowly.\n\n> Twice.']],
  'another explanation': [['Because.', 'Because $1+1=2$.']],
  'other line breaks': [['$1+1$? Choose with care', '$1+1$?\nChoose\nwith care']],
  'other bullets and indentation': [[/^- /gm, ' *  '], ['  > Too', '    > Too']],
  'options about display': [[/^/, '#| shuffle: false\n#| reason: false\n#| save: false\n#| context-text: Sums.\n#| partial-credit: false\n']],
};
const DIFFERENT = {
  'another word in the question': [['with care', 'without care']],
  'another formula in the question': [['$1+1$?', '$1+2$?']],
  'another word in an option': [['two', 'too']],
  'another formula in an option': [['$3$', '$4$']],
  'other code in an option': [['`1+1`', '`1+1.0`']],
  'code that becomes text': [['`1+1`', '1+1']],
  'another right option': [['[ ] $3$', '[x] $3$']],
  'one right option less': [['[x] two', '[ ] two']],
  'an option more': [['- [ ] $3$', '- [ ] zero\n- [ ] $3$']],
  'an option less': [['- [x] `1+1`\n', '']],
  'partial credit': [[/^/, '#| partial-credit: true\n']],
};
const variant = changes => changes.reduce((text, [from, to]) => {
  assert.notEqual(text.replace(from, to), text, 'the variant must differ: ' + from);
  return text.replace(from, to);
}, HASHED);
const ONE = 'Which?\n\n- [x] this\n- [ ] that', ONE_NUMBERED = ONE.replace('- [x]', '1. [x]').replace('- [ ]', '2. [ ]');
const slug = name => name.replace(/\W+/g, '-');
const labelled = (name, text) => block(`#| label: ${slug(name)}\n${text}`);

const PARTS = `
#| label: parts
# A heading with $h=1$ {.x}

QUESTIONWORD $q=1$, \`code-q\` and @eq-one, or

~~~python
question = 1
~~~

> HINTWORD $t=1$, \`code-t\` and @eq-one.

- [x] OPTIONWORD $o=1$, \`code-o\` and @eq-one
  > NOTEWORD $n=1$, \`code-n\` and @eq-one.
- [ ] OTHERWORD

  ~~~python
  option = 1
  ~~~

EXPLANATIONWORD $e<1$, \`code-e\` and @eq-one.`;

// Where a quote or a paragraph stands decides what it is.
const PLACES = `
#| label: places
#| shuffle: false
Which one? The list below is part of the question.

- [link](x.html)
- plain

~~~markdown
- [x] an option in code

> a quote in code
~~~

> HINT-1 above the options,
going on without its mark.

1. [ ] first
> NOTE-1 at the margin.

> NOTE-1 after an empty line, but before another option.

2. [x] second

   SECOND paragraph of the option

   - and its list
   > NOTE-2 indented.
3. [ ] third [x]
> NOTE-3 at the margin of the last option.

> HINT-2 below the options.

After the options.

- a list
- in the explanation`;

let rendered = null;
function site() {
  if (rendered) return rendered;
  const dir = create({
    '_quarto.yml': 'project: {type: website, output-dir: _site}\nwebsite: {title: Course, search: true}\nformat: {html: {theme: cosmo, toc: true}}\nai-feedback: {policy-files: policies.yml}\n' + FILTERS,
    'policies.yml': 'ai-feedback:\n  policies:\n    calm:\n      base-prompt: Stay calm.\n',
    'index.qmd': '---\ntitle: Questions\n---\n\n## Matrices {#sec-matrices}\n\n' + block(SINGLE) + block(MULTIPLE)
      // The same question with the marks and the texts for the answer elsewhere.
      + block(SINGLE.replace('label: single', 'label: single-2').replace('[ ] the identity', '[x] the identity').replace('[x] the zero', '[ ] the zero').replace('EXPLANATIONWORD', 'EXPLANATIONWORD now'))
      + block(SINGLE.replace('label: single', 'label: ai\n#| feedback-policy: calm\n#| context: none\n#| context-text: Students know "2 < 3".')),
    'parts.qmd': '---\ntitle: Parts\n---\n\n## Before\n\n$$x=1$$ {#eq-one}\n\n' + block(PARTS),
    'places.qmd': '---\ntitle: Places\n---\n\n' + block(PLACES),
    'settings.qmd': '---\ntitle: Settings\nlang: de\nchoice-exercise:\n  feedback: false\n  shuffle: keep-last\n  partial-credit: true\n  reason: true\n---\n\n'
      + block(MULTIPLE.replace(/#\| (partial|shuffle|reason).*\n/g, '')) + block(MULTIPLE.replace('label: multiple', 'label: own\n#| save: false').replace('keep-last', 'false').replace('partial-credit: true', 'partial-credit: false'))
      + block(SINGLE.replace('label: single', 'label: auto\n#| reason: auto')),
    'hash.qmd': '---\ntitle: Hash\n---\n\n' + labelled('base', HASHED)
      + Object.entries({...SAME, ...DIFFERENT}).map(([name, changes]) => labelled(name, variant(changes))).join('')
      + labelled('bullets', ONE) + labelled('numbers', ONE_NUMBERED) + labelled('numbers partial', '#| partial-credit: true\n' + ONE_NUMBERED),
  });
  const {status, log} = render(dir);
  assert.equal(status, 0, log);
  const documents = {};
  return rendered = {log, page: name => documents[name] ||= new JSDOM(fs.readFileSync(path.join(dir, '_site', name + '.html'), 'utf8')).window.document,
    search: JSON.parse(fs.readFileSync(path.join(dir, '_site/search.json'), 'utf8'))};
}
const cellOf = (page, label) => site().page(page).querySelector(`.choice-exercise-cell[data-ctm-id="${label}"]`);
const dataOf = cell => JSON.parse(cell.querySelector('script.choice-exercise-data').textContent);
const flat = text => text.replace(/\s+/g, ' ').trim();

// An element as nested lists, without the white space between tags.
function shape(node) {
  if (node.nodeType === 3) return flat(node.textContent);
  const children = [...(node.localName === 'template' ? node.content : node).childNodes].filter(child => child.nodeType !== 8).map(shape).filter(child => child !== '');
  return [node.localName, Object.fromEntries([...node.attributes].map(a => [a.name, a.value]).sort()),
    ...(node.matches('script.choice-exercise-data') ? [JSON.parse(node.textContent)] : children)];
}

test('the HTML is what the browser script expects', {skip}, () => {
  // The markup that choice-exercise.test.cjs runs the script on must stay the filter's.
  const parse = html => shape(new JSDOM(html).window.document.querySelector('.choice-exercise-cell'));
  const options = (...list) => list.map(([text, correct, note]) => ({id: id8(text), text, correct, note}));
  const context = {mode: 'auto', refs: 'auto', text: 'Matrices'};
  const single = cellOf('index', 'single'), multiple = cellOf('index', 'multiple');
  assert.deepEqual(shape(single), parse(cellMarkup({number: 1, label: 'single', source: single.dataset.ctmSource, shuffle: 'true', context,
    question: 'Which matrix is singular?', explanation: 'EXPLANATIONWORD its determinant is 0.',
    options: options(['the identity matrix', false, 'NOTEWORD its determinant is 1.'], ['the zero matrix', true, 'NOTEWORD it sends everything to 0.'], ['a rotation', false])})));
  assert.deepEqual(shape(multiple), parse(cellMarkup({number: 2, label: 'multiple', source: multiple.dataset.ctmSource, shuffle: 'keep-last', multiple: true, partial: true, reason: false, context,
    question: 'Which numbers are prime?', options: options(['two', true], ['three', true], ['four', false, 'NOTEWORD two times two.'], ['none of these', false])})));
  // Both belong to the page's saved answers.
  const manifest = JSON.parse(site().page('index').getElementById('ctm-store-manifest').textContent);
  assert.deepEqual(manifest.exercises.map(({component, id, save, source}) => [component, id, save, source]).slice(0, 2),
    [single, multiple].map(cell => ['choice-exercise', cell.dataset.ctmId, true, cell.dataset.ctmSource]));
  const files = [...site().page('index').querySelectorAll('script[src], link[href]')].map(element => element.getAttribute('src') || element.getAttribute('href'));
  for (const file of [/\/choice-exercise-[\d.]+\/choice-exercise\.js$/, /\/choice-exercise-[\d.]+\/choice-exercise\.css$/, /\/ctm-store\.js$/, /\/ai-feedback\.js$/]) {
    assert.equal(files.filter(name => file.test(name)).length, 1, file + ' once in\n' + files.join('\n'));
  }
});

test('the page shows the question and its options, but no key, note or explanation', {skip}, () => {
  const visible = name => {
    const main = site().page(name).querySelector('main').cloneNode(true);
    main.querySelectorAll('script, template').forEach(element => element.remove());
    return main;
  };
  const text = flat(visible('index').textContent);
  for (const word of ['Which matrix is singular?', 'the zero matrix', 'Choose one answer', 'Choose all that apply', 'none of these', 'Please enable JavaScript']) assert.ok(text.includes(word), word);
  assert.doesNotMatch(visible('index').innerHTML + visible('parts').innerHTML, /NOTEWORD|EXPLANATIONWORD|\[[x ]\]|☐|correct/i);
  // Two questions that differ only in the right option look the same, up to their own names.
  const look = label => {
    const cell = cellOf('index', label).cloneNode(true);
    cell.querySelectorAll('script, template').forEach(element => element.remove());
    ['data-ctm-id', 'data-ctm-source', 'data-ctm-runtime-id'].forEach(name => cell.removeAttribute(name));
    return flat(cell.outerHTML.replaceAll(cell.id, 'ID'));
  };
  assert.notEqual(cellOf('index', 'single').dataset.ctmSource, cellOf('index', 'single-2').dataset.ctmSource);
  assert.deepEqual(['single', 'single-2'].map(label => dataOf(cellOf('index', label)).options.findIndex(option => option.correct)), [1, 0]);
  assert.equal(look('single'), look('single-2'));
});

test('the site search finds the question, but no note, explanation or key', {skip}, () => {
  // The question of places.qmd shows an [x] on purpose.
  const text = JSON.stringify(site().search.filter(entry => !entry.href.startsWith('places')));
  for (const word of ['Which matrix is singular?', 'the zero matrix', 'QUESTIONWORD', 'OPTIONWORD']) assert.ok(text.includes(word), word);
  assert.doesNotMatch(JSON.stringify(site().search), /NOTE-|After the options/);
  assert.doesNotMatch(text, /NOTEWORD|EXPLANATIONWORD|\\"correct\\"|\[x\]/);
});

test('formulas, code and cross-references work in every part of a question', {skip}, () => {
  const cell = cellOf('parts', 'parts'), template = kind => cell.querySelector('template.choice-exercise-' + kind).content;
  const parts = {q: ['QUESTIONWORD', cell.querySelector('.choice-exercise-question')], t: ['HINTWORD', cell.querySelector('details.hint')],
    o: ['OPTIONWORD', cell.querySelector('.choice-exercise-option')], n: ['NOTEWORD', template('note')], e: ['EXPLANATIONWORD', template('explanation')]};
  for (const [letter, [word, part]] of Object.entries(parts)) {
    assert.ok(part.textContent.includes(word), word);
    const formulas = [...part.querySelectorAll('.math.inline')].map(math => math.textContent);
    assert.ok(formulas.includes(`\\(${letter}${letter === 'e' ? '<' : '='}1\\)`), word + ': ' + formulas);
    assert.deepEqual([...part.querySelectorAll('p code')].concat([...part.querySelectorAll('.choice-exercise-text > code')]).map(code => code.textContent), ['code-' + letter], word);
    const reference = part.querySelector('a.quarto-xref');
    assert.deepEqual([reference?.getAttribute('href'), flat(reference?.textContent || '')], ['#eq-one', 'Equation 1'], word);
    assert.doesNotMatch(part.textContent, /@eq-one/, word);
  }
  assert.deepEqual([...cell.querySelectorAll('pre code')].map(code => code.textContent), ['question = 1', 'option = 1']);
  assert.equal(cell.querySelectorAll('.choice-exercise-option').length, 2);
  // For the AI: Markdown with \( \), and nothing that could end the script early.
  const data = dataOf(cell);
  assert.match(data.ai.task, /QUESTIONWORD \\\(q=1\\\), `code-q`[\s\S]*question = 1/);
  assert.match(data.options[0].note, /NOTEWORD \\\(n=1\\\), `code-n`/);
  assert.match(data.ai.explanation, /EXPLANATIONWORD \\\(e<1\\\)/);
  assert.doesNotMatch(cell.querySelector('script.choice-exercise-data').innerHTML, /[<>&]/);
  assert.match(data.ai.context.text, /Before/);
  // MathJax leaves the formula out of the box's name, so the name is written down; the other option names itself.
  assert.match(cell.querySelector('input').getAttribute('aria-label'), /^OPTIONWORD o\s*=\s*1, code-o and /);
  assert.equal(cell.querySelectorAll('input')[1].hasAttribute('aria-label'), false);
});

test('the place of a quote or a paragraph decides what it is', {skip}, () => {
  const cell = cellOf('places', 'places'), texts = selector => [...cell.querySelectorAll(selector)].map(element => flat((element.content || element).textContent));
  const question = flat(cell.querySelector('.choice-exercise-question').textContent);
  for (const words of ['Which one?', 'link', 'plain', '- [x] an option in code', '> a quote in code']) assert.ok(question.includes(words), words);
  assert.deepEqual(texts('.choice-exercise-text'), ['first', 'second SECOND paragraph of the option and its list', 'third [x]']);
  assert.deepEqual(texts('details.hint .ctm-reveal-body'), ['HINT-1 above the options, going on without its mark.', 'HINT-2 below the options.']);
  assert.deepEqual(texts('template.choice-exercise-note'), ['NOTE-1 at the margin. NOTE-1 after an empty line, but before another option.', 'NOTE-2 indented.', 'NOTE-3 at the margin of the last option.']);
  assert.deepEqual(texts('template.choice-exercise-explanation'), ['After the options. a list in the explanation']);
  assert.deepEqual(dataOf(cell).options.map(option => option.correct), [false, true, false]);
});

test('a heading in a question is its title, not a heading of the page', {skip}, () => {
  const cell = cellOf('parts', 'parts'), page = site().page('parts');
  assert.match(flat(cell.querySelector('.choice-exercise-question > .choice-exercise-title').textContent), /^A heading with/);
  assert.equal(cell.querySelector('h1, h2, h3, h4, h5, h6, section'), null);
  assert.deepEqual([...page.querySelectorAll('#TOC a')].map(link => flat(link.textContent)), ['Before']);
});

test('page settings apply to every question, and a question can set its own', {skip}, () => {
  const pick = ({lang, shuffle, partial, reason, ai}) => ({lang, shuffle, partial, reason, ai});
  const cell = cellOf('settings', 'multiple');
  assert.deepEqual(pick(dataOf(cell)), {lang: 'de', shuffle: 'keep-last', partial: true, reason: true, ai: undefined});
  assert.deepEqual(pick(dataOf(cellOf('settings', 'own'))), {lang: 'de', shuffle: 'false', partial: false, reason: false, ai: undefined});
  assert.equal(cell.querySelector('legend').textContent, 'Wähle alle zutreffenden Antworten');
  // Without a Feedback button the notes wait in their templates only.
  assert.doesNotMatch(cell.querySelector('script.choice-exercise-data').textContent, /NOTEWORD/);
  assert.match(cell.querySelector('template.choice-exercise-note').content.textContent, /NOTEWORD/);
  assert.deepEqual([cell.dataset.ctmSave, cellOf('settings', 'own').dataset.ctmSave], ['true', 'false']);
  // reason: auto follows the button: this page has none, and the first page has one.
  const {reason, ai} = dataOf(cellOf('index', 'ai'));
  assert.deepEqual([dataOf(cellOf('settings', 'auto')).reason, reason], [false, true]);
  assert.deepEqual([ai.policySelection, ai.context.mode, ai.contextText], [{exercise: 'ai', name: 'calm'}, 'none', 'Students know "2 < 3".']);
});

test('saved answers survive changes that do not touch the question, and only those', {skip}, () => {
  const source = name => { const cell = cellOf('hash', slug(name)); assert.ok(cell, name); return cell.dataset.ctmSource; };
  const base = source('base');
  for (const name of Object.keys(SAME)) assert.equal(source(name), base, name + ' must keep the saved answers');
  const seen = new Map([[base, 'base']]);
  for (const name of [...Object.keys(DIFFERENT), 'bullets', 'numbers']) {
    assert.equal(seen.get(source(name)), undefined, name + ' must withdraw the saved answers');
    seen.set(source(name), name);
  }
  assert.equal(source('numbers partial'), source('numbers'), 'partial credit means nothing with one right option');
  // A new value withdraws the saved answers of every course: change it only together with SCORING in choice-exercise.lua.
  assert.equal(base, '60d63ab118dd7747');
  assert.deepEqual([...cellOf('hash', 'base').querySelectorAll('.choice-exercise-option')].map(row => row.dataset.option), ['two', '`1+1`', '$3$'].map(id8));
});

test('the other formats print the question with empty boxes and nothing that tells the answer', {skip}, () => {
  const dir = create({'_quarto.yml': 'project: {type: default}\n' + FILTERS,
    'print.qmd': '---\ntitle: Print\nhighlight-style: none\n---\n\n$$x=1$$ {#eq-one}\n\n' + block(SINGLE) + block(MULTIPLE) + block(PARTS)});
  for (const format of ['latex', 'docx']) {
    const {status, log} = render(dir, 'print.qmd', '--to', format, '-o', 'out.' + format);
    assert.equal(status, 0, log);
    const file = path.join(dir, 'out.' + format);
    const text = format === 'latex' ? fs.readFileSync(file, 'utf8').split('\\begin{document}')[1]
      : spawnSync(quarto, ['pandoc', file, '-f', format, '-t', 'markdown-task_lists', '--wrap=none'], {encoding: 'utf8'}).stdout;
    const order = ['Which matrix is singular?', 'Choose one answer', 'the identity matrix', 'the zero matrix', 'a rotation',
      'Which numbers are prime?', 'Choose all that apply', 'two', 'three', 'four', 'none of these', 'A heading with', 'QUESTIONWORD', 'question = 1', 'OPTIONWORD', 'OTHERWORD', 'option = 1'];
    let at = -1;
    for (const part of order) { const next = text.indexOf(part, at + 1); assert.ok(next > at, format + ': ' + part + ' is missing or in another place\n' + text); at = next; }
    assert.doesNotMatch(text, /NOTEWORD|EXPLANATIONWORD|HINTWORD|\[x\]|☒|JavaScript/i, format);
    assert.equal(text.match(/☐|\\square/g)?.length, 9, format + ': one empty box for each option\n' + text);
    assert.match(text, /Equation.1|eq-one/, format);
  }
});

// Each mistake with a label of its own: {label: [block, what the message says]}.
const MISTAKES = {
  none: ['Which?', /has no options/],
  order: ['Order these.\n\n1. first\n2. second', /has no options.*\.parsons list in a math-exercise block/],
  stemless: ['1. [x] a\n2. [ ] b', /has no question/],
  alone: ['Which?\n\n1. [x] a', /has only one option/],
  empty: ['Which?\n\n1. [x] a\n2. [ ]', /has an option without text, at `2\. \[ \]`/],
  unmarked: ['Which?\n\n1. [ ] a\n2. [ ] b', /has no right option/],
  many: ['Which?\n\n1. [x] a\n2. [x] b\n3. [ ] c', /has 2 right options in a numbered list.*Use bullets/],
  mixed: ['Which?\n\n1. [x] a\n- [ ] b', /mixes numbered options and bullets, at `- \[ \] b`/],
  box: ['Which?\n\n1. [ ] a\n2. [ ] b\n3. [ x] c', /has a box that is not understood, at `3\. \[ x\] c`/],
  split: ['Which?\n\n1. [x] a\n2. [ ] b\n\nBecause.\n\n1. [ ] c', /has options in two places, the second time at `1\. \[ \] c`/],
  second: ['# One\n1. [x] a\n2. [ ] b\n\n# Two\n1. [x] a\n2. [ ] b', /has more than one question, the second at `# Two`/],
  yaml: ['---\nshuffle_answers: false\n---\nWhich?\n\n1. [x] a\n2. [ ] b', /starts with a --- block of settings/],
  fence: ['Which?\n\n1. [x] a\n2. [ ] b\n\n   ~~~python\n   c', /has a code block that is not closed/],
  twice: ['Which?\n\n1. [x] a $x$\n2. [ ] b\n3. [ ] a  $x$', /has the same option twice: `a {1,2}\$x\$`/],
  shuffle: ['#| shuffle: maybe\nWhich?\n\n1. [x] a\n2. [ ] b', /has `#\| shuffle: maybe`\. Use true, false or keep-last\./],
  partial: ['#| partial-credit: half\nWhich?\n\n- [x] a\n- [ ] b', /has `#\| partial-credit: half`\. Use true or false\./],
  reason: ['#| reason: always\nWhich?\n\n1. [x] a\n2. [ ] b', /has `#\| reason: always`\. Use auto, true or false\./],
};

test('every mistake on a page is reported at once, with the label of its question', {skip}, () => {
  const right = 'Which?\n\n1. [x] a\n2. [ ] b';
  const dir = create({'_quarto.yml': 'project: {type: default}\n' + FILTERS,
    'bad.qmd': '---\ntitle: Bad\n---\n\n' + labelled('fine', right) + Object.entries(MISTAKES).map(([label, [text]]) => labelled(label, text)).join('')
      + block('Which?\n\n1. [ ] a\n2. [ ] b')});
  for (const args of [['--to', 'html'], ['--to', 'latex']]) {
    const {status, log} = render(dir, 'bad.qmd', ...args);
    assert.notEqual(status, 0, args.join(' ') + ' must stop the render');
    assert.match(log, /choice-exercise: correct these questions in bad\.qmd:/);
    const lines = log.split('\n').filter(line => /^ {2}- /.test(line)).map(line => line.slice(4));
    for (const [label, [, message]] of Object.entries(MISTAKES)) {
      const own = lines.filter(line => line.startsWith(label + ' '));
      assert.equal(own.length, 1, label + ': one message\n' + lines.join('\n'));
      assert.match(own[0], message);
    }
    // A question without a label is named by its place on the page.
    assert.match(lines.at(-1), new RegExp('^choice-exercise-' + (Object.keys(MISTAKES).length + 2) + ' has no right option'));
    assert.equal(lines.length, Object.keys(MISTAKES).length + 1, lines.join('\n'));
  }
});

test('an unknown option is named in a warning, with the likely one; strict: true stops the render', {skip}, () => {
  const text = '---\ntitle: Options\n---\n\n' + block('#| label: typo\n#| shufle: false\n#| points: 3\nWhich?\n\n1. [x] a\n2. [ ] b\n   > Tip: read again.')
    + labelled('fine', '#| shuffle: false\n#| partial-credit: true\n#| reason: auto\n#| save: true\n#| feedback-policy: ""\n#| context: none\n#| context-text: x\nWhich?\n\n1. [x] a\n2. [ ] b');
  const dir = create({'_quarto.yml': 'project: {type: default}\n' + FILTERS, 'options.qmd': text, 'strict.qmd': text.replace('title: Options', 'title: Options\nctm-assessment:\n  strict: true')});
  const {status, log} = render(dir, 'options.qmd', '--to', 'html');
  assert.equal(status, 0, log);
  const warnings = log.split('\n').filter(line => /choice-exercise: /.test(line));
  assert.equal(warnings.length, 3, log);
  assert.match(warnings[0], /typo: `#\| points` is not an option of choice-exercise and is ignored/);
  assert.match(warnings[1], /typo: `#\| shufle` is not an option of choice-exercise \(did you mean `shuffle`\?\)/);
  // quizdown authors write hints for the whole question there.
  assert.match(warnings[2], /typo: the hint under the last option, `Tip: read again\.`, is a note on that option/);
  assert.doesNotMatch(log, /fine/);
  const strict = render(dir, 'strict.qmd', '--to', 'html');
  assert.notEqual(strict.status, 0);
  assert.match(strict.log, /`#\| (points|shufle)` is not an option/);
});
