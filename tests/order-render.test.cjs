// order-exercise.lua through Quarto: the math-exercise block it writes, the order of the steps on the page, the hint and
// the explanation, the other formats, and the messages for authors. integration/feedback/order.test.cjs has the exercise
// on a page of the whole package.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {JSDOM} = require('jsdom');
const {noQuarto, project, render, remove} = require('./choice-exercise.helpers.cjs');

const skip = noQuarto;
const folders = [];
test.after(() => folders.forEach(remove));
const create = files => { folders.push(project(files)); return folders.at(-1); };
const FILTERS = 'engine: markdown\nfilters: [_extensions/choice-exercise/order-exercise.lua, ctm-libs, _extensions/ctm-libs/ctm-libs-end.lua]\n';
const page = (...blocks) => `---\ntitle: Steps\n${FILTERS}---\n\n` + blocks.map(text => '```{.order-exercise}\n' + text.trim() + '\n```\n\n').join('');

// The block that math-exercise gets: its options, its text, and its items in the order of the page.
function written(code) {
  const lines = code.textContent.trimEnd().split('\n');
  const options = Object.fromEntries(lines.filter(line => line.startsWith('#| ')).map(line => line.slice(3).split(/: (.*)/s)));
  const start = lines.findIndex(line => line.startsWith('::: {.parsons'));
  const items = lines.slice(start + 1, -1).map(line => line.match(/^- (s\d+): (.*)$/).slice(1));
  return {options, name: lines[start], stem: lines.filter(line => !line.startsWith('#|')).slice(0, start - Object.keys(options).length).join('\n').trim(), items,
    keys: items.map(([key]) => key), answer: options.answer.slice(1, -1).split(', ').map(key => items.find(item => item[0] === key)[1])};
}
const blocksOf = (dir, file = 'page.html') => {
  const document = new JSDOM(fs.readFileSync(path.join(dir, file), 'utf8')).window.document;
  return {document, blocks: [...document.querySelectorAll('pre.math-exercise')].map(written)};
};

test('the steps become a drag-and-drop exercise with their order as the answer', {skip}, () => {
  const dir = create({'page.qmd': page(`
#| label: solve-linear
#| partial-credit: true
# Solve $2x+3=7$, *slowly*. It costs \\$5 or 2\\*3.

> Think of **undoing** $+3$.

1. Write down $2x+3=7$.
2. Subtract 3 on both sides,
   then write \`x -= 3\`.
3. Divide **both** sides by 2.
- Multiply both sides by 2.

Because the last step is undone first, $x=2$.`)});
  const {status, log} = render(dir, 'page.qmd');
  assert.equal(status, 0, log);
  const {document, blocks: [block]} = blocksOf(dir);
  assert.deepEqual([block.options.label, block.options['partial-credit'], block.name], ['solve-linear', 'true', '::: {.parsons #steps}']);
  assert.equal(block.stem, 'Solve \\(2x+3=7\\), *slowly*. It costs \\$5 or 2\\*3.');
  assert.deepEqual(block.answer, ['Write down \\(2x+3=7\\).', 'Subtract 3 on both sides, then write `x -= 3`.', 'Divide **both** sides by 2.']);
  assert.equal(block.items.length, 4);
  const [hint, solution] = document.querySelectorAll('details.ctm-reveal');
  assert.deepEqual([hint, solution].map(part => [part.classList.contains('hint') || part.classList.contains('solution'), part.open]), [[true, false], [true, false]]);
  assert.equal(hint.querySelector('strong').textContent, 'undoing');
  assert.match(solution.textContent, /undone first, .*x=2/);
  assert.ok(document.querySelector('pre.math-exercise').compareDocumentPosition(hint) & 4, 'the hint is below the exercise');
});

test('the page never shows the steps in the right order, and always in the same one', {skip}, () => {
  const lists = [];
  for (let n = 2; n < 7; n++) for (let k = 0; k < 8; k++) lists.push(Array.from({length: n}, (_, i) => `step ${k}${i}`));
  const text = page(...lists.map((list, i) => 'Sort.\n\n' + list.map((step, j) => `${j + 1}. ${step}`).join('\n') + (i % 3 ? '' : '\n- extra')));
  const dir = create({'page.qmd': text, 'again.qmd': text});
  for (const file of ['page.qmd', 'again.qmd']) { const {status, log} = render(dir, file); assert.equal(status, 0, log); }
  const {blocks} = blocksOf(dir);
  blocks.forEach((block, i) => {
    assert.deepEqual(block.answer, lists[i]);
    const shown = block.items.map(([, step]) => step).filter(step => step !== 'extra');
    assert.deepEqual([...shown].sort(), [...lists[i]].sort());
    assert.notDeepEqual(shown, lists[i]);
  });
  assert.deepEqual(blocksOf(dir, 'again.html').blocks, blocks);
  const firsts = blocks.filter(block => block.items[0][0] === 's1').length;
  assert.ok(firsts > 0 && firsts < blocks.length / 2, 'the first step stands first now and then: ' + firsts);
});

test('id, classes and the older way to open a block stay, and the input is named in the language of the page', {skip}, () => {
  const steps = 'Ordne.\n\n1. eins\n2. zwei\n';
  const dir = create({'page.qmd': `---\ntitle: Schritte\nlang: de\n${FILTERS}---\n\n\`\`\`{.order-exercise #beweis .weit}\n${steps}\`\`\`\n\n\`\`\`{order-exercise}\n${steps}\`\`\`\n`});
  const {status, log} = render(dir, 'page.qmd');
  assert.equal(status, 0, log);
  const html = fs.readFileSync(path.join(dir, 'page.html'), 'utf8');
  assert.match(html, /class="[^"]*math-exercise weit/);
  assert.equal(new JSDOM(html).window.document.getElementById('beweis')?.querySelectorAll('pre').length, 1);
  assert.equal(html.match(/::: \{\.parsons #Schritte\}/g).length, 2);
  assert.match(html, /class="[^"]*\{math-exercise\}/);
  assert.doesNotMatch(html, /order-exercise\}/);
});

test('another format prints the question and the mixed steps, without hint, explanation or key', {skip}, () => {
  const dir = create({'page.qmd': page('#| label: a\n# Sort $x$.\n\n> HINTWORD\n\n1. first *one*\n2. then `two`\n3. last $y$\n- no step\n\nBECAUSEWORD')});
  const {status, log} = render(dir, 'page.qmd', '--to', 'gfm');
  assert.equal(status, 0, log);
  const text = fs.readFileSync(path.join(dir, 'page.md'), 'utf8');
  assert.match(text, /\*\*Sort \$x\$\.\*\*/);
  const steps = [...text.matchAll(/^- +(?:\\?_){4} (.*)$/gm)].map(match => match[1]);
  assert.deepEqual([...steps].sort(), ['first *one*', 'last $y$', 'no step', 'then `two`']);
  assert.notDeepEqual(steps.filter(step => step !== 'no step'), ['first *one*', 'then `two`', 'last $y$']);
  assert.doesNotMatch(text, /HINTWORD|BECAUSEWORD|answer|parsons|s1/);
});

test('in print a misspelt ordering option warns and stops a strict build', {skip}, () => {
  const text = page('#| label: sort\n#| partial-credt: true\n#| partial_credit: true\n#| save: false\nSort.\n\n1. First\n2. Second');
  const dir = create({
    'page.qmd': text,
    'strict.qmd': text.replace('title: Steps', 'title: Steps\nctm-assessment: {strict: true}'),
    '_extensions/math-exercise/_extension.yml': 'title: Mathematics exercises\nversion: 0.0.1\ncontributes: {filters: [filter.lua]}\n',
    '_extensions/math-exercise/filter.lua': 'return {}\n',
    '_extensions/math-exercise/options.yml': '- key: partial-credit\n  where: cell\n- key: label\n  where: cell\n- key: save\n  where: cell\n',
  });
  const normal = render(dir, 'page.qmd', '--to', 'gfm');
  assert.equal(normal.status, 0, normal.log);
  assert.match(normal.log, /sort: `#\| partial-credt` is not an option.+did you mean `partial-credit`/);
  assert.match(normal.log, /sort: `#\| partial_credit` is not an option/);
  assert.doesNotMatch(normal.log, /`#\| (?:label|save)` is not an option/);
  const strict = render(dir, 'strict.qmd', '--to', 'docx');
  assert.notEqual(strict.status, 0, strict.log);
  assert.match(strict.log, /strict: true stops the render/);
});

test('in a layout an exercise is one cell, with its hint and its solution closed, and in print one cell too', {skip}, () => {
  const all = FILTERS.replace('ctm-libs,', 'ctm-libs, _extensions/choice-exercise/choice-exercise.lua,');
  const dir = create({'page.qmd': `---\ntitle: Grid\nkeep-typ: true\n${all}---\n\n::: {layout-ncol=2}\n`
    + '```{.order-exercise}\nSort.\n\nRead both steps.\n\n> HINT\n\n1. alpha\n2. beta\n\nWHY\n```\n\n```{.choice-exercise}\nWhich?\n\nRead both options.\n\n> HINT\n\n1. [x] alpha\n2. [ ] beta\n\nWHY\n```\n:::\n'});
  for (const format of ['html', 'typst', 'latex']) { const {status, log} = render(dir, 'page.qmd', '--to', format); assert.equal(status, 0, log); }
  const cells = [...blocksOf(dir).document.querySelectorAll('.quarto-layout-cell')];
  assert.equal(cells.length, 2);
  assert.deepEqual([...cells[0].querySelectorAll('details.ctm-reveal')].map(part => [part.open, part.textContent.match(/HINT|WHY/)?.[0]]), [[false, 'HINT'], [false, 'WHY']]);
  assert.ok(cells[1].matches('.choice-exercise-cell'));
  const grid = fs.readFileSync(path.join(dir, 'page.typ'), 'utf8').split('#grid(').slice(1);
  assert.equal(grid.length, 1);
  assert.deepEqual(grid[0].split('rect(').slice(1).map(cell => [...cell.matchAll(/Sort\.|Which\?|alpha|beta/g)].map(String).sort()), [['Sort.', 'alpha', 'beta'], ['Which?', 'alpha', 'beta']]);
  const latex = fs.readFileSync(path.join(dir, 'page.tex'), 'utf8');
  assert.match(latex, /Sort\.\n\s*\nRead both steps\./);
  assert.match(latex, /Which\?\n\s*\nRead both options\./);
});

test('one render names every mistake of a page, and what a drag-and-drop exercise cannot show', {skip}, () => {
  const steps = '\n\n1. one\n2. two';
  const dir = create({'page.qmd': page(
    '#| label: key\n#| answer: [s1, s2]\nSort.' + steps, '#| label: picture\nSort ![](a.png).' + steps, '#| label: link\nSort.\n\n1. [one](a.html)\n2. two',
    '#| label: long\nSort.\n\n1. one\n\n   more\n2. two', '#| label: short\nSort.\n\n1. one\n2. {{< meta title >}}', '#| label: fine\nSort.' + steps, 'Sort.\n\n1. one',
    '#| label: inner\nSort.\n\n1. one\n   - more\n2. two', '#| label: field\nUse `vec[0]`.' + steps, '#| label: nth\nThe *n*th.' + steps) + '```{.order-exercise #exr-two}\n#| label: id\nSort.' + steps + '\n```\n'});
  const {status, log} = render(dir, 'page.qmd');
  assert.notEqual(status, 0);
  assert.match(log, /order-exercise: correct these questions in page\.qmd:/);
  assert.deepEqual([...log.matchAll(/^ +- (\S+) (.*?\.) /gm)].map(match => [match[1], match[2]]), [
    ['key', 'has `#| answer:`.'], ['picture', 'has an image in the question, which a drag-and-drop exercise does not show.'],
    ['link', 'has a link in the step `[one](a.html)`.'], ['long', 'has a step of several paragraphs, `one`.'],
    ['short', 'has a shortcode in the step `{{< meta title >}}`.'], ['order-exercise-7', 'needs a numbered list with at least two steps, in the right order: `1.'],
    ['inner', 'has a list in the step `one`.'], ['field', 'has `vec[` in the question, which starts an answer field of math-exercise.'],
    ['nth', 'has italics inside a word in the question, which a drag-and-drop exercise does not show.'], ['id', 'has the id `#exr-two`, which Quarto numbers itself.']]);
});
