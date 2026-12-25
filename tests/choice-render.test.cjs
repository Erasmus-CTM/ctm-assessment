// choice-exercise.lua and question.lua through Quarto: the HTML of a question, what readers and the site search can
// see of its answer, the other formats, the messages for authors, and the hash that ties saved answers to a question.
const test = require('node:test');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const {spawnSync} = require('node:child_process');
const {JSDOM} = require('jsdom');
const {noQuarto, quarto, cellMarkup, visit, project, render, remove, FILTERS} = require('./choice-exercise.helpers.cjs');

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
  'a comment for the author': [['Choose', '<!-- Check this. -->Choose'], ['Too many.', 'Too many.\n<!-- Or not. -->']],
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
  'a bold option': [['- [x] two', '- [x] **two**']],
  'an italic option': [['- [x] two', '- [x] *two*']],
  'a crossed out option': [['- [x] two', '- [x] ~~two~~']],
  'an option in quotes': [['- [x] two', '- [x] "two"']],
  'an option with a link': [['- [x] two', '- [x] [two](one.html)']],
  'an option with another link': [['- [x] two', '- [x] [two](two.html)']],
  'an italic word in the question': [['with care', 'with *care*']],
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

// What Markdown would read as a quote, a list or a heading at the start of a line is text in an option, as in a list item.
const LITERAL = `
#| label: literal
#| shuffle: false
#| context-text: |
#|   Students know "2 < 3".
#|
#|   They have met: negative numbers.
Which one?

- [x] > 0
- [ ] - 3
- [ ] 17. mai
- [ ] # 5
- [ ] First
  - inside
  - the option
- [ ] ![A closed door](door.png)
- [ ] a

  second paragraph
- [ ] 3\\*4 _is_ a_b
- [ ] **bold**
- [ ] *bold*
- [ ] [bold](index.qmd)
- [ ] [bold](parts.qmd)
- [ ] x~2~
- [ ] x^2^`;

// Notes and an explanation with everything that Quarto finishes on the page itself.
const LINKS = `
Which one?

1. [ ] a
   > NOTEWORD [part](folder/other.qmd#sec-part), [root](/folder/other.qmd), [here](#sec-here), [web](https://example.invalid/x.qmd), [mail](mailto:a@example.invalid),
   > @eq-one, [-@eq-one], [@eq-one; @sec-here], text^[FOOTWORD with [its link](folder/other.qmd).] and more.
   >
   > | x | y |
   > |---|---|
   > | 1 | 2 |
2. [x] b
   > NOTEWORD no link.

EXPLANATIONWORD @tbl-one and [more](folder/other.qmd).[^1]

[^1]: FOOTWORD below.`;

// Each of these was lost or changed on the way to the page at some time.
const EXTRA = `
#| shuffle: false
#| context-text: >-
#|   Students know: limits.
#|   And sums.
Which one?

- [x] <table><tr><td>cell</td></tr></table>
- [ ] <div>block</div>
- [ ] [Text]{style="color:red"}
- [ ] [Text]{style="color:blue"}
- [ ] ~~~html
  <!-- shown -->
  ~~~
- [ ] first

  > NOTEWORD

  second[^k]

EXPLANATIONWORD[^k]

[^k]: FOOTWORD.

::: {.callout-tip}
## Rule
In a callout
:::

| x | y |
|---|---|
| [web](https://example.invalid/) | 2 |

![A dot](door.png)`;

const PIXEL = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==', 'base64');

const noUnzip = spawnSync('unzip', ['-v']).error && 'needs unzip';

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
    'literal.qmd': '---\ntitle: Literal\n---\n\n' + block(LITERAL).replace('{.choice-exercise}', '{.choice-exercise #own-id}'),
    'names.qmd': '---\ntitle: Names\n---\n\n$$x=1$$ {#eq-one}\n\n' + labelled('names', 'Which one?\n\n1. [ ] $x^2$ as in @eq-one, *not* 3\\*4\n2. [x] **both**')
      + labelled('matrices', 'Which one?\n\n1. [ ] $\\begin{pmatrix}1&0\\\\0&1\\end{pmatrix}$ or $\\tfrac12\\cos x$\n2. [x] $$\\int_0^1 x\\,dx$$\n3. [ ] `$x$`'),
    'spoken.qmd': '---\ntitle: Spoken\nbibliography: refs.bib\nchoice-exercise: {feedback: false}\n---\n\n' + labelled('others', 'Which one?\n\n1. [x] {{< var word >}} and $x^2$ as in @ada\n2. [ ] {{< var formula >}} and $x$'),
    '_variables.yml': 'word: VALUE\nformula: $y$\n',
    'extra.qmd': '---\ntitle: Extra\nlightbox: auto\n---\n\n' + labelled('extra', EXTRA),
    'refs.bib': '@book{ada, author = {Lovelace, Ada}, title = {Notes}, year = {1843}}\n',
    'links.qmd': '---\ntitle: Links\n---\n\n## Here {#sec-here}\n\n$$x=1$$ {#eq-one}\n\n| a |\n|---|\n| 1 |\n\n: A table {#tbl-one}\n\n' + labelled('links', LINKS),
    'folder/other.qmd': '---\ntitle: Other\n---\n\n## Part {#sec-part}\n\n' + labelled('back', 'Which one?\n\n1. [x] a\n2. [ ] b\n\nEXPLANATIONWORD [back](../links.qmd#sec-here).'),
    'door.png': PIXEL,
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
  return rendered = {log, dir: path.join(dir, '_site'), page: name => documents[name] ||= new JSDOM(fs.readFileSync(path.join(dir, '_site', name + '.html'), 'utf8')).window.document,
    search: JSON.parse(fs.readFileSync(path.join(dir, '_site/search.json'), 'utf8'))};
}
const cellOf = (page, label) => site().page(page).querySelector(`.choice-exercise-cell[data-ctm-id="${label}"]`);
const dataOf = cell => JSON.parse(cell.querySelector('script.choice-exercise-data').textContent);
const flat = text => text.replace(/\s+/g, ' ').trim();
const warningsOf = log => log.split('\n').filter(line => /^\(W\) |^WARN/.test(line));
// A rendered page with its scripts running, as a student has it: {w, cell(label), check(label, ...numbers of options)}.
async function student(file, options) {
  const {w, errors} = await visit(fs.readFileSync(file, 'utf8'), {url: 'https://example.invalid/course/' + path.basename(file), ...options});
  const cell = label => w.document.querySelector(`.choice-exercise-cell[data-ctm-id="${label}"]`);
  return {w, errors, cell, check(label, ...numbers) {
    const ids = dataOf(cell(label)).options.map(option => option.id);
    for (const number of numbers) cell(label).querySelector(`input[value="${ids[number - 1]}"]`).click();
    cell(label).querySelector('.choice-exercise-check').click();
    return cell(label);
  }};
}
const linksOf = element => [...element.querySelectorAll('a')].map(link => [link.getAttribute('href'), flat(link.textContent)]);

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
  const names = cellOf('names', 'names'), [first, second] = dataOf(names).options.map(option => option.id);
  assert.deepEqual(shape(names), parse(cellMarkup({number: 1, label: 'names', source: names.dataset.ctmSource, shuffle: 'true', context: {mode: 'auto', refs: 'auto', text: dataOf(names).ai.context.text},
    question: 'Which one?', options: [
      {id: first, text: '\\(x^2\\) as in @eq-one, *not* 3\\*4', plain: '\\(x^2\\) as in @eq-one, not 3*4', formulas: ['x²'],
        html: '<span class="math inline">\\(x^2\\)</span> as in <a href="#eq-one" class="quarto-xref">Equation&nbsp;1</a>, <em>not</em> 3*4'},
      {id: second, text: '**both**', plain: 'both', html: '<strong>both</strong>', correct: true}]})));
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
  // MathJax leaves the formula out of the box's name, so the script gets it in words.
  assert.deepEqual(data.options.map(option => option.formulas), [['o=1'], undefined]);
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

test('an option is read as the list item that it is', {skip}, () => {
  const cell = cellOf('literal', 'literal'), rows = [...cell.querySelectorAll('.choice-exercise-text')].map(row => row.innerHTML.replace(/\s*\n\s*/g, ''));
  assert.deepEqual(rows, ['&gt; 0', '- 3', '17. mai', '# 5', 'First<ul><li>inside</li><li>the option</li></ul>', '<img src="door.png" class="img-fluid" alt="A closed door">',
    '<p>a</p><p>second paragraph</p>', '3*4 <em>is</em> a_b', '<strong>bold</strong>', '<em>bold</em>', '<a href="./index.html">bold</a>', '<a href="./parts.html">bold</a>', 'x<sub>2</sub>', 'x<sup>2</sup>']);
  assert.deepEqual([cell.querySelectorAll('figure, figcaption').length, cell.querySelectorAll('blockquote').length], [0, 0]);
  const {options, ai} = dataOf(cell);
  assert.equal(new Set(options.map(option => option.id)).size, 14, 'options that look different are different answers');
  // What a student reads in an export has no marks of Markdown, except where they tell two options apart.
  const plain = options.map(option => option.plain ?? option.text);
  assert.deepEqual(plain.filter((_, i) => i !== 4 && i !== 5 && i !== 6), ['> 0', '- 3', '17. mai', '# 5', '3*4 is a_b', 'bold', '*bold*', '[bold](index.qmd)', '[bold](parts.qmd)', 'x₂', 'x²']);
  assert.equal(new Set(plain).size, 14);
  assert.deepEqual(options.slice(0, 4).map(option => option.text), ['\\> 0', '\\- 3', '17\\. mai', '\\# 5'], 'the AI gets Markdown');
  assert.equal(ai.contextText, 'Students know "2 < 3".\n\nThey have met: negative numbers.');
  // The author can link to the question.
  assert.equal(cell.id, 'own-id');
});

test('formulas have names for screen readers, with references and marks from the page', {skip}, async () => {
  const {cell, check, errors} = await student(path.join(site().dir, 'names.html')), others = await student(path.join(site().dir, 'spoken.html'));
  const names = (label, page = {cell}) => dataOf(page.cell(label)).options.map(({id}) => page.cell(label).querySelector(`input[value="${id}"]`).getAttribute('aria-label'));
  assert.deepEqual(names('others', others), ['VALUE and x² as in Lovelace (1843)', null], 'a formula from a shortcode has no words: the browser names the option');
  assert.deepEqual(names('matrices'), ['(1, 0; 0, 1) or 1/2 cos x', '∫₀¹ x dx', null]);
  assert.doesNotMatch(site().log, /TeX math/i, 'Pandoc cannot write these formulas as text, but the author hears nothing of it');
  assert.deepEqual(warningsOf(site().log), []);
  assert.deepEqual(names('names'), ['x² as in Equation 1, not 3*4', null]);
  check('names', 1);
  assert.deepEqual(names('names'), ['x² as in Equation 1, not 3*4 Not correct', null]);
  assert.deepEqual(errors, []);
});

test('HTML, colours, code, callouts, tables and pictures survive in options and in the explanation', {skip}, async () => {
  const {cell, check, errors} = await student(path.join(site().dir, 'extra.html')), data = dataOf(cell('extra'));
  assert.equal(data.ai.contextText, 'Students know: limits. And sums.', 'as YAML reads a text after >');
  const texts = [...cell('extra').querySelectorAll('.choice-exercise-text')].map(text => flat(text.textContent));
  assert.deepEqual(texts, ['cell', 'block', 'Text', 'Text', '<!-- shown -->', 'first second1']);
  assert.equal(cell('extra').querySelectorAll('.choice-exercise-option')[5].querySelectorAll('p').length, 2);
  check('extra', 1);
  const why = cell('extra').querySelector('.choice-exercise-explained');
  assert.match(flat(why.textContent), /^EXPLANATIONWORD ?\(FOOTWORD\.\) .*Rule.* In a callout x y web 2/);
  assert.ok(why.querySelector('.callout-tip') && why.querySelector('table').classList.contains('table'));
  assert.ok(why.querySelector('img'));
  assert.equal(why.querySelector('a.lightbox'), null, 'a click on the picture does not leave the page');
  assert.deepEqual(errors, []);
});

test('two options that differ only in the address of a link or in a shortcode are two options', {skip}, () => {
  const dir = create({'_quarto.yml': 'project: {type: default}\nchoice-exercise: {feedback: false}\n' + FILTERS, '_variables.yml': 'x: x.html\na: A\nb: B\n',
    'page.qmd': '---\ntitle: Page\n---\n\n' + labelled('links', 'Which?\n\n1. [x] [see]({{< var x >}}) {{< var a >}}\n2. [ ] [see]({{< var x >}}) {{< var b >}}')});
  const {status, log} = render(dir, '--to', 'html');
  assert.equal(status, 0, log);
  const data = dataOf(new JSDOM(fs.readFileSync(path.join(dir, 'page.html'), 'utf8')).window.document.querySelector('.choice-exercise-cell'));
  assert.deepEqual(data.options.map(option => option.text.match(/\{\{< var \w >\}\}$/)?.[0]), ['{{< var a >}}', '{{< var b >}}']);
});

test('links and references in notes and in the explanation work on a website', {skip}, async () => {
  // Without JavaScript nothing of a note is there, not even a footnote at the end of the page or in the hidden links.
  const page = site().page('links').querySelector('main').cloneNode(true);
  page.querySelectorAll('script, template').forEach(element => element.remove());
  assert.doesNotMatch(page.textContent, /NOTEWORD|EXPLANATIONWORD|FOOTWORD/);
  assert.equal(page.querySelector('.footnotes, .footnote-ref'), null);
  const references = site().page('links').querySelector('.choice-exercise-references');
  assert.equal(references.hasAttribute('hidden'), true);
  assert.equal(references.closest('main'), null, 'the hidden links stay outside indexed prose');
  const search = site().search.filter(entry => entry.href.startsWith('links.html')).map(entry => entry.text).join(' ');
  assert.doesNotMatch(search, /Equation|Section 1|Table 1/, 'references used only inside notes and explanations stay out of search');
  const {check, errors} = await student(path.join(site().dir, 'links.html')), cell = check('links', 1), note = cell.querySelector('.choice-exercise-shown-note');
  assert.match(flat(note.textContent), /^NOTEWORD part, root, here, web, mail, Equation 1, 1, Equation 1, Section 1, text \(FOOTWORD with its link\.\) and more\./);
  assert.deepEqual(linksOf(note), [['./folder/other.html#sec-part', 'part'], ['./folder/other.html', 'root'], ['#sec-here', 'here'], ['https://example.invalid/x.qmd', 'web'], ['mailto:a@example.invalid', 'mail'],
    ['#eq-one', 'Equation 1'], ['#eq-one', '1'], ['#eq-one', 'Equation 1'], ['#sec-here', 'Section 1'], ['./folder/other.html', 'its link']]);
  assert.ok(note.querySelector('table').classList.contains('table'), 'a table looks like the others on the page');
  check('links', 2);
  const why = cell.querySelector('.choice-exercise-explained');
  assert.equal(flat(why.textContent), 'EXPLANATIONWORD Table 1 and more. (FOOTWORD below.)');
  assert.deepEqual(linksOf(why), [['#tbl-one', 'Table 1'], ['./folder/other.html', 'more']]);
  // The pages stand where the links say, also from a folder.
  const back = await student(path.join(site().dir, 'folder/other.html')), [[href]] = linksOf(back.check('back', 1).querySelector('.choice-exercise-explained'));
  assert.equal(href, '../links.html#sec-here');
  for (const [from, to] of [['.', './folder/other.html'], ['folder', '../links.html']]) assert.ok(fs.existsSync(path.join(site().dir, from, to)));
  assert.deepEqual([...errors, ...back.errors], []);
});

test('references to another chapter of a book work in every part of a question', {skip}, async t => {
  const dir = create({
    '_quarto.yml': 'project: {type: book, output-dir: _book}\nbook: {title: Book, chapters: [index.qmd, part/two.qmd, refs.qmd]}\nbibliography: refs.bib\nformat: {html: {theme: cosmo}}\n' + FILTERS,
    'index.qmd': '# One {#sec-one}\n\n$$x=1$$ {#eq-one}\n\n::: {#thm-one}\nA theorem.\n:::\n\n## Part {#sec-part}\n',
    'part/two.qmd': '# Two\n\n$$y=1$$ {#eq-two}\n\n' + labelled('book', 'See @eq-one.\n\n1. [ ] $x$ as in @eq-one or @sec-part\n   > NOTEWORD @eq-one, @thm-one, @eq-two, @sec-one, @sec-part and [there](../index.qmd#sec-part).\n2. [x] $x$ as in @sec-one\n\nEXPLANATIONWORD @thm-one and @ada.'),
    'refs.qmd': '# Sources {.unnumbered}\n\n::: {#refs}\n:::\n', 'refs.bib': '@book{ada, author = {Lovelace, Ada}, title = {Notes}, year = {1843}}\n'});
  const {status, log} = render(dir);
  assert.equal(status, 0, log);
  assert.deepEqual(warningsOf(log), []);
  const search = JSON.parse(fs.readFileSync(path.join(dir, '_book/search.json'), 'utf8'));
  const chapter = search.filter(entry => entry.href.startsWith('part/two.html'));
  assert.ok(chapter.some(entry => entry.text.includes('See')));
  assert.doesNotMatch(chapter.map(entry => entry.text).join(' '), /Theorem|NOTEWORD|EXPLANATIONWORD/);
  const {cell, check, errors} = await student(path.join(dir, '_book/part/two.html')), one = '../index.html';
  assert.deepEqual(linksOf(cell('book').querySelector('.choice-exercise-question')), [[one + '#eq-one', 'Equation 1.1']]);
  const name = text => [...cell('book').querySelectorAll('.choice-exercise-option')].find(row => row.querySelector('.choice-exercise-text').textContent.includes(text)).querySelector('input').getAttribute('aria-label');
  assert.equal(flat(name('Equation')), 'x as in Equation 1.1 or Section 1.1');
  check('book', 1);
  assert.deepEqual(linksOf(cell('book').querySelector('.choice-exercise-shown-note')), [[one + '#eq-one', 'Equation 1.1'], [one + '#thm-one', 'Theorem 1.1'], ['#eq-two', 'Equation 2.1'],
    [one, 'Chapter 1'], [one + '#sec-part', 'Section 1.1'], [one + '#sec-part', 'there']]);
  check('book', 2);
  assert.deepEqual(linksOf(cell('book').querySelector('.choice-exercise-explained')), [[one + '#thm-one', 'Theorem 1.1'], ['../refs.html#ref-ada', '1843']]);
  assert.deepEqual(errors, []);
  await t.test('a whole chapter in the name of an option', () => {
    assert.equal(flat(name('Chapter 1')).replace(/ Correct$/, ''), 'x as in Chapter 1');
  });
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
    'print.qmd': '---\ntitle: Print\nhighlight-style: none\n---\n\n$$x=1$$ {#eq-one}\n\n' + block(SINGLE) + block(MULTIPLE) + block(PARTS)
      + '[back](#linked)\n\n' + labelled('linked', 'LINKED?\n\n- [x] <div>first</div>\n- [ ] \\begin{pmatrix}1\\end{pmatrix} last').replace('{.choice-exercise}', '{.choice-exercise #linked}')});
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
    assert.equal(text.match(/☐|\\square/g)?.length, 11, format + ': one empty box for each option\n' + text);
    assert.match(text, /Equation.1|eq-one/, format);
    assert.doesNotMatch(text.slice(text.indexOf('LINKED?')), /^\s*(- ☐ ?)?\]/m, format + ': the box leaves no bracket behind');
    if (format === 'latex') assert.match(text, /\\textbf\{A heading with/);
    if (format === 'docx' && noUnzip) continue;
    const target = format === 'latex' ? text : spawnSync('unzip', ['-p', file, 'word/document.xml'], {encoding: 'utf8'}).stdout;
    assert.match(target, format === 'latex' ? /\\phantomsection\\label\{linked\}/ : /<w:bookmarkStart[^>]*w:name="linked"/, format + ': a link finds the question');
  }
});

test('the documented format gate leaves a solution on the web page and keeps it out of EPUB', {skip}, () => {
  const guide = fs.readFileSync(path.join(__dirname, '../docs/draft/pages/reveals-and-modes.qmd'), 'utf8');
  const example = /```markdown\n(:::: \{\.content-visible[\s\S]*?)\n```/.exec(guide);
  assert.ok(example, 'use the exact example teachers copy');
  const dir = create({'page.qmd': '---\ntitle: Example\n' + FILTERS + '---\n\nA question.\n\n' + example[1] + '\n'});
  for (const format of ['html', 'epub']) {
    const result = render(dir, 'page.qmd', '--to', format);
    assert.equal(result.status, 0, result.log);
  }
  assert.match(fs.readFileSync(path.join(dir, 'page.html'), 'utf8'), /The derivative is/);
  const epub = spawnSync(quarto, ['pandoc', path.join(dir, 'page.epub'), '-t', 'plain'], {encoding: 'utf8'});
  assert.equal(epub.status, 0, epub.stderr);
  assert.match(epub.stdout, /A question\./);
  assert.doesNotMatch(epub.stdout, /The derivative is/);
});

// Each mistake with a label of its own: {label: [block, what the message says]}.
const MISTAKES = {
  none: ['Which?', /has no options/],
  order: ['Order these.\n\n1. first\n2. second', /has no options.*use an order-exercise block/],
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
  glued: ['Which?\n\n1. [ ] a\n2. [x]b\n3. [ ] c', /has a box that is not understood, at `2\. \[x\]b`\. Write \[x\] for a right option/],
  boxless: ['Which?\n\n- [x] a\n- [ ] b\n- c', /has a list item without a box, at `- c`\. Write \[x\] or \[ \] in front of an option/],
  below: ['Which?\n#| shuffle: false\n\n1. [x] a\n2. [ ] b', /has `#\| shuffle: false` below the first line of the question/],
  margin: ['Which?\n\n1. [x] a\n\n> its note\n\n2. [ ] b\n\n> its note, or a hint?', /has a quote after the last option, `> its note, or a hint\?`, that can be its note or a hint/],
  shuffle: ['#| shuffle: maybe\nWhich?\n\n1. [x] a\n2. [ ] b', /has `#\| shuffle: maybe`\. Use true, false or keep-last\./],
  partial: ['#| partial-credit: half\nWhich?\n\n- [x] a\n- [ ] b', /has `#\| partial-credit: half`\. Use true or false\./],
  reason: ['#| reason: always\nWhich?\n\n1. [x] a\n2. [ ] b', /has `#\| reason: always`\. Use auto, true or false\./],
  save: ['#| save: never\nWhich?\n\n1. [x] a\n2. [ ] b', /has `#\| save: never`\. Use true or false\./],
  theorem: ['Which?\n\n1. [x] a\n2. [ ] b', /has the id `#exr-one`, which Quarto numbers itself\. Put `::: \{#exr-one\}` and `:::` around the block instead/],
  policy: ['#| feedback-policy: gentle\nWhich?\n\n1. [x] a\n2. [ ] b', /has `#\| feedback-policy: gentle`, and there is no policy with this name/],
};

test('every mistake on a page is reported at once, with the label of its question', {skip}, () => {
  const right = 'Which?\n\n1. [x] a\n2. [ ] b';
  const dir = create({'_quarto.yml': 'project: {type: default}\n' + FILTERS,
    'bad.qmd': '---\ntitle: Bad\n---\n\n' + labelled('fine', right) + Object.entries(MISTAKES).map(([label, [text]]) => label === 'theorem' ? labelled(label, text).replace('{.choice-exercise}', '{.choice-exercise #exr-one}') : labelled(label, text)).join('')
      + block('Which?\n\n1. [ ] a\n2. [ ] b')});
  for (const format of ['html', 'latex']) {
    // Only a page with a Feedback button needs the policy.
    const mistakes = Object.entries(MISTAKES).filter(([label]) => format === 'html' || label !== 'policy');
    const {status, log} = render(dir, 'bad.qmd', '--to', format);
    assert.notEqual(status, 0, format + ' must stop the render');
    assert.match(log, /choice-exercise: correct these questions in bad\.qmd:/);
    const lines = log.split('\n').filter(line => /^ {2}- /.test(line)).map(line => line.slice(4));
    for (const [label, [, message]] of mistakes) {
      const own = lines.filter(line => line.startsWith(label + ' '));
      assert.equal(own.length, 1, label + ': one message\n' + lines.join('\n'));
      assert.match(own[0], message);
    }
    // A question without a label is named by its place on the page.
    assert.match(lines.at(-1), new RegExp('^choice-exercise-' + (Object.keys(MISTAKES).length + 2) + ' has no right option'));
    assert.equal(lines.length, mistakes.length + 1, lines.join('\n'));
  }
});

test('two options that differ only in a picture, in HTML, in code, in a style or in a paragraph are two options', {skip}, () => {
  const pairs = {pictures: ['![](a.png)', '![](b.png)'], html: ['`<b>x</b>`{=html}', '`<i>x</i>`{=html}'], blocks: ['~~~\n  x\n  ~~~', '~~~\n  y\n  ~~~'],
    lines: ['`a b`', '`a  b`'], indented: ['~~~python\n  if a:\n    b\n  ~~~', '~~~python\n  if a:\n  b\n  ~~~'], underline: ['x', '[x]{.underline}'], paragraphs: ['ab\n\n  c', 'a\n\n  bc']};
  const long = 'word '.repeat(30).trim();
  const dir = create({'_quarto.yml': 'project: {type: default}\n' + FILTERS, 'a.png': PIXEL, 'b.png': PIXEL,
    'page.qmd': '---\ntitle: Pairs\n---\n\n' + Object.entries(pairs).map(([label, [a, b]]) => labelled(label, `Which?\n\n- [x] ${a}\n- [ ] ${b}`)).join('')
      + labelled('long', `Which?\n\n1. [x] ${long}\n   > ${long}\n2. [ ] b`)
      + labelled('described', 'Which?\n\n1. [x] ![](a.png){fig-alt="a door"}\n2. [ ] ![](b.png){fig-alt="a wall"}')
      + '```{choice-exercise}\n#|\u00a0label: undotted\n#| shuffle:\nWhich?\n\n1. [x] a\n2. [ ] b\n```\n\n'
      + '```{.choice-exercise}\n#| label:\n#| colour: red\nWhich?\n\n1. [x] a\n2. [ ] b\n```\n\n'
      + '```{.choice-exercise label="inside" shuffle=false}\nWhich[^gone]?\n\n1. [x] a\n2. [ ] b\n```\n\n[^gone]: Text.\n'});
  const {status, log} = render(dir, '--to', 'html');
  assert.equal(status, 0, log);
  const page = new JSDOM(fs.readFileSync(path.join(dir, 'page.html'), 'utf8')).window.document, cells = [...page.querySelectorAll('.choice-exercise-cell')];
  assert.equal(cells.length, Object.keys(pairs).length + 5);
  for (const cell of cells) assert.equal(new Set(dataOf(cell).options.map(option => option.id)).size, 2, cell.dataset.ctmId);
  const named = label => cells.find(cell => cell.dataset.ctmId === label);
  assert.deepEqual([dataOf(named('long')).options[0].text, dataOf(named('long')).options[0].note, dataOf(named('long')).options[0].plain], [long, long, undefined]);
  assert.deepEqual(dataOf(named('described')).options.map(option => option.text.match(/!\[(.*?)\]/)[1]), ['a door', 'a wall']);
  assert.doesNotMatch(named('undotted').textContent.replace(/<script[\s\S]*/, ''), /\[x\]/);
  // The same page gives the same HTML each time.
  for (const cell of cells) {
    const names = cell.getAttributeNames().filter(name => name.startsWith('data-ctm-'));
    assert.deepEqual(names, names.slice().sort());
  }
  assert.ok(warningsOf(log).some(line => line.startsWith(`(W) choice-exercise: choice-exercise-${cells.length - 1}: \`#| colour\` is not an option`)), 'an empty label is no name');
  const last = 'choice-exercise-' + cells.length;
  assert.deepEqual(warningsOf(log).filter(line => line.includes(last)).sort(), [
    `(W) choice-exercise: ${last}: \`label\` on the first line of the block is ignored. Write \`#| label: …\` below it.`,
    `(W) choice-exercise: ${last}: \`shuffle\` on the first line of the block is ignored. Write \`#| shuffle: …\` below it.`,
    `(W) choice-exercise: ${last}: the text of the footnote \`[^gone]\` is not in the block. Write \`[^gone]: …\` inside it.`]);
});

test('an id that Quarto numbers itself gives the message of the component', {skip}, () => {
  const names = ['thm', 'lem', 'cor', 'prp', 'cnj', 'def', 'exm', 'exr'];
  const dir = create({'_quarto.yml': 'project: {type: default}\n' + FILTERS, 'page.qmd': '---\ntitle: Ids\n---\n\n'
    + names.map(name => labelled(name, 'Which?\n\n1. [x] a\n2. [ ] b').replace('{.choice-exercise}', `{.choice-exercise #${name}-one}`)).join('')});
  const {status, log} = render(dir, '--to', 'html');
  assert.notEqual(status, 0);
  assert.deepEqual([...log.matchAll(/has the id `#(\w+)-one`, which Quarto numbers itself/g)].map(match => match[1]), names);
});

test('the same option twice is reported, also when only the layout of its text differs', {skip}, async t => {
  const twice = {spaces: 'Which?\n\n1. [x] a $x$\n2. [ ] b\n3. [ ] a  $x$', lines: 'Which?\n\n- [x] a **b**\n- [ ] a\n  __b__'};
  const page = questions => '---\ntitle: Bad\n---\n\n' + questions.map(([label, text]) => labelled(label, text)).join('') + labelled('fine', 'Which?\n\n- [x] a **b**\n- [ ] a b');
  const dir = create({'_quarto.yml': 'project: {type: default}\n' + FILTERS, 'both.qmd': page([...Object.entries(twice), ['none', 'Which?']]),
    ...Object.fromEntries(Object.entries(twice).map(entry => [entry[0] + '.qmd', page([entry])]))});
  const reported = name => {
    const {status, log} = render(dir, name + '.qmd', '--to', 'html');
    assert.notEqual(status, 0);
    return log.split('\n').filter(line => /^ {2}- /.test(line)).map(line => line.replace(/\. Write.*/, '.'));
  };
  assert.deepEqual(reported('spaces'), ['  - spaces has the same option twice: `a  $x$`.']);
  assert.deepEqual(reported('lines'), ['  - lines has the same option twice: `a`.']);
  await t.test('together with the other mistakes of the page', () => {
    assert.deepEqual(reported('both').map(line => line.split(' ')[3]), ['spaces', 'lines', 'none']);
  });
});

test('AI feedback gets a shortcode as the author wrote it, and a warning says so', {skip}, () => {
  const text = label => labelled(label, 'Which?\n\n> Hint {{< var word >}}.\n\n1. [x] a {{< var word >}} b\n   > Note {{< var word >}}.\n2. [ ] c');
  const dir = create({'_quarto.yml': 'project: {type: default}\n' + FILTERS, '_variables.yml': 'word: VALUE\n',
    'on.qmd': '---\ntitle: On\n---\n\n' + text('on') + labelled('fine', 'Which?\n\n> {{< var word >}}\n\n1. [x] a\n2. [ ] b'),
    'off.qmd': '---\ntitle: Off\nchoice-exercise: {feedback: false}\n---\n\n' + text('off')});
  const {status, log} = render(dir, '--to', 'html');
  assert.equal(status, 0, log);
  assert.deepEqual(warningsOf(log), ['(W) choice-exercise: on: the question has a shortcode. Students see its value, but AI feedback gets only the shortcode.']);
  for (const name of ['on', 'off']) {
    const cell = new JSDOM(fs.readFileSync(path.join(dir, name + '.html'), 'utf8')).window.document.querySelector('.choice-exercise-cell');
    assert.deepEqual([flat(cell.querySelector('.choice-exercise-text').textContent), flat(cell.querySelector('template').content.textContent)], ['a VALUE b', 'Note VALUE.']);
    assert.equal(dataOf(cell).options[0].text, 'a {{< var word >}} b');
  }
});

test('the texts follow the language of choice-exercise, then of ctm-assessment, then of the page', {skip}, async t => {
  const page = front => '---\ntitle: Page\nlang: nb\n' + front + '---\n\n' + block(ONE);
  const pages = {own: [page('choice-exercise: {lang: de}\nctm-assessment: {lang: en}\n'), 'Wähle alle zutreffenden Antworten'],
    shared: [page('ctm-assessment: {lang: en}\n'), 'Choose all that apply'], page: [page(''), 'Velg alle som passer']};
  const dir = create({'_quarto.yml': 'project: {type: default}\n' + FILTERS, ...Object.fromEntries(Object.entries(pages).map(([name, [text]]) => [name + '.qmd', text]))});
  const check = (format, ...names) => {
    const {status, log} = render(dir, '--to', format);
    assert.equal(status, 0, log);
    for (const name of names) {
      const text = fs.readFileSync(path.join(dir, name + (format === 'latex' ? '.tex' : '.html')), 'utf8');
      assert.deepEqual(Object.values(pages).map(([, words]) => words).filter(words => text.includes(words)), [pages[name][1]], name + ' as ' + format);
    }
  };
  check('html', 'own', 'shared', 'page');
  check('latex', 'page');
  await t.test('also in PDF and Word', () => check('latex', 'own', 'shared', 'page'));
});

test('an unknown option is named in a warning, with the likely one; strict: true stops the render', {skip}, () => {
  const text = '---\ntitle: Options\n---\n\n' + block('#| label: typo\n#| shufle: false\n#| points: 3\nWhich?\n\n1. [x] a\n2. [ ] b\n   > Tip: read again.')
    + labelled('fine', '#| shuffle: false\n#| partial-credit: true\n#| reason: auto\n#| save: true\n#| feedback-policy: ""\n#| context: none\n#| context-text: x\nWhich?\n\n1. [x] a\n2. [ ] b');
  const dir = create({'_quarto.yml': 'project: {type: default}\nchoice-exercise: {stop-after: 5, lang: en, save: answers}\n' + FILTERS, 'options.qmd': text, 'strict.qmd': text.replace('title: Options', 'title: Options\nctm-assessment:\n  strict: true')});
  const {status, log} = render(dir, 'options.qmd', '--to', 'html');
  assert.equal(status, 0, log);
  const [setting, ...warnings] = warningsOf(log);
  assert.equal(warnings.length, 3, log);
  // A choice is checked at once: there is nothing to stop.
  assert.match(setting, /choice-exercise: unknown option stop-after \(_quarto\.yml\) is ignored\. Known options: lang, save, feedback, shuffle, partial-credit, reason\./);
  assert.match(warnings[0], /typo: `#\| points` is not an option of choice-exercise and is ignored/);
  assert.match(warnings[1], /typo: `#\| shufle` is not an option of choice-exercise \(did you mean `shuffle`\?\)/);
  // quizdown authors write hints for the whole question there.
  assert.match(warnings[2], /typo: the hint under the last option, `Tip: read again\.`, is a note on that option/);
  assert.doesNotMatch(log, /fine/);
  const strict = render(dir, 'strict.qmd', '--to', 'html');
  assert.notEqual(strict.status, 0);
  assert.match(strict.log, /`#\| (points|shufle)` is not an option/);
});

test('print keeps the project language and validates choice settings and options', {skip}, () => {
  const front = '---\ntitle: Options\nctm-assessment: {save: none}\n---\n\n';
  const question = block(`#| shufle: false\n${ONE}`);
  const dir = create({
    '_quarto.yml': 'project: {type: default}\nctm-assessment: {lang: de}\nchoice-exercise: {shufle: false}\n' + FILTERS,
    'page.qmd': front + question,
    'strict.qmd': front.replace('save: none', 'strict: true') + question,
  });
  const normal = render(dir, 'page.qmd', '--to', 'gfm');
  assert.equal(normal.status, 0, normal.log);
  assert.match(fs.readFileSync(path.join(dir, 'page.md'), 'utf8'), /Wähle alle zutreffenden Antworten/);
  assert.match(normal.log, /choice-exercise: unknown option shufle/);
  assert.match(normal.log, /`#\| shufle` is not an option of choice-exercise/);
  const strict = render(dir, 'strict.qmd', '--to', 'docx');
  assert.notEqual(strict.status, 0, strict.log);
  assert.match(strict.log, /strict: true stops the render/);
  assert.match(strict.log, /gave 2 warnings/);
});
