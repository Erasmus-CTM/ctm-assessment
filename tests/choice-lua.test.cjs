// The two modules of choice-exercise that need no Quarto function, in the Pandoc that Quarto brings: formula-text.lua
// (what a screen reader says for a formula) and question.lua (which line is what). Tables of text and result;
// choice-render.test.cjs tests both as part of a page.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {spawnSync} = require('node:child_process');
const {extension, noProgram, quarto} = require('./choice-exercise.helpers.cjs');

const skip = noProgram;
const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'choice-lua-'));
test.after(() => fs.rmSync(dir, {recursive: true, force: true}));

// Calls a Lua function with each text. In Lua an empty list and an empty table are the same, so lists come back as {}.
function lua(module, call, texts) {
  const script = path.join(dir, module);
  fs.writeFileSync(script, `local M = dofile(arg[1])\nlocal out = {}\nfor i, text in ipairs(pandoc.json.decode(io.read("a"), false)) do out[i] = ${call} end\nprint(pandoc.json.encode(out))\n`);
  const {status, stdout, stderr} = spawnSync(quarto, ['pandoc', 'lua', script, path.join(extension, module)], {input: JSON.stringify(texts), encoding: 'utf8', timeout: 60000});
  assert.equal(status, 0, stderr);
  assert.equal(stderr, '', 'no message on the author\'s screen');
  return JSON.parse(stdout);
}
const spoken = texts => lua('formula-text.lua', 'M.text(text)', texts);
const read = texts => lua('question.lua', 'M.read(text)', texts);

// ---- formula-text.lua ------------------------------------------------------------------------------------------------

const FORMULAS = String.raw`
A^2=I                                           A²=I
x_1 \ne x_{n+1}                                 x₁ ≠ x_(n+1)
x_{12}+x_i^2                                    x₁₂+x_i²
10^{-4}\cdot 2^{n}                              10⁻⁴ · 2ⁿ
e^{-x^2}                                        e^(-x²)
A^T                                             A^T
90^\circ                                        90°
f'(x)+f^\prime                                  f′(x)+f′
\frac{1}{2}                                     1/2
\dfrac{a+b}{c}                                  (a+b)/c
\tfrac12\cos 2x                                 1/2 cos 2x
\frac{\frac12}{3}                               (1/2)/3
\frac1{k^2}                                     1/(k²)
\frac{df}{dx}                                   (df)/(dx)
\frac{-b\pm\sqrt{b^2-4ac}}{2}                   (-b ± √(b²-4ac))/2
\sqrt 2+\sqrt{x+1}                              √(2)+√(x+1)
\sqrt π+1                                       √(π)+1
\sqrt[3]{8}                                     root 3 of (8)
2\sqrt[3]{x}                                    2 root 3 of (x)
\cfrac{1}{2}                                    1/2
\ln\frac{x+1}{x-1}                              ln ((x+1)/(x-1))
\begin{pmatrix}1&-2\\\phantom{-}3&4\end{pmatrix} (1, -2; 3, 4)
\begin{pmatrix}0{,}9&0{,}1\\1&0\end{pmatrix}    (0,9 | 0,1; 1, 0)
\begin{aligned}A&=\begin{pmatrix}1&2\\3&4\end{pmatrix}\end{aligned}  A, =(1, 2; 3, 4)
\begin{pmatrix}\begin{pmatrix}1&2\end{pmatrix}&3\end{pmatrix}  ((1, 2), 3)
\begin{cases}0&x<0\\ [x]&x\ge 0\end{cases}      0, x<0; [x], x ≥ 0
{x^2}^3                                         (x²)³
\binom{n}{k}                                    (n choose k)
\begin{pmatrix}1&0\\0&1\end{pmatrix}            (1, 0; 0, 1)
\begin{bmatrix} a & b \\ c & d \\ \end{bmatrix} (a, b; c, d)
\begin{vmatrix}a&b\\c&d\end{vmatrix}            |a, b; c, d|
\begin{pmatrix}\frac{1}{2}\\[2pt]0\end{pmatrix} (1/2; 0)
\left[\begin{array}{c|c}1&2\end{array}\right]   [1, 2]
\begin{cases}x&x>0\\-x&\text{else}\end{cases}   x, x>0; -x, else
\int_0^1 x^2\,dx                                ∫₀¹ x² dx
\sum_{k=1}^{n} k                                ∑_(k=1)ⁿ k
\lim_{x\to 0} x                                 lim_(x → 0) x
\left(\frac{a+b}{2}\right)^2                    ((a+b)/2)²
\left.f\right|_{x=0}                            f|_(x=0)
\det(AB)=\det A\det B                           det (AB)= det A det B
\vec{v}\cdot\vec w                              vector v · vector w
\overline{z}+\hat{x}                            bar z+hat x
\|v\|\le|w|                                     ‖v‖ ≤ |w|
x\in\mathbb{R}^n                                x ∈ ℝⁿ
\{1,2\}\cup A\setminus B                        {1,2} ∪ A \ B
\neg(p\land q)\iff r                            ¬(p ∧ q) ⇔ r
\nabla\times\mathbf{F}=\mathbf{0}               ∇ × F=0
\alpha\Omega\varphi                             αΩφ
2\,\text{m/s if }v>0                            2 m/s if v>0
50\,\%~a                                        50 % a
\operatorname{rank}(A)                          rank(A)
\foo x                                          foo x
é^2                                             é²
x^\frac12+2^\tfrac{1}{2}                        x^(1/2)+2^(1/2)
\sqrt\frac12                                    √(1/2)
\frac1\frac12                                   1/(1/2)
2^\binom{n}{2}                                  2^(n choose 2)
3\frac12                                        3 1/2
A^\mathrm{T}B                                   A^T B
x_\text{max}                                    x_(max)
\operatorname{rank}A                            rank A
\overline{A\cup B}                              bar (A ∪ B)
\sum_{n=1}^{\infty}\frac{1}{n^2}                ∑_(n=1)^∞ 1/(n²)
`.trim().split('\n').map(line => line.split(/ {2,}|(?<=\}) (?=\()/));

test('a formula as a screen reader says it', {skip}, () => {
  const names = spoken(FORMULAS.map(([tex]) => tex));
  assert.deepEqual(FORMULAS.map(([tex], i) => [tex, names[i]]), FORMULAS);
});

test('a formula with a mistake gives some text and no error', {skip}, () => {
  const texts = ['', '\\', 'x\\', 'x^', 'x_', '\\frac{1}', '\\frac1', '\\sqrt', '\\sqrt[3', '{x', 'x}', '\\begin', '\\begin{pmatrix}1', '\\begin{pmatrix', '\\end{pmatrix}', '\\vec', '\\left', '\\right.', '\\mathbb', '^', '&', '\\\\'];
  const names = spoken(texts);
  assert.ok(names.every(name => typeof name === 'string'));
  assert.deepEqual([names[2], names[3], names[5], names[10]], ['x', 'x', '1/', 'x'], 'what can be read is read');
});

test('a fraction without its two parts gives some text and no error', {skip}, () => {
  assert.equal(spoken(['\\frac', 'x^\\frac', '\\binom', '\\frac\\frac', 'x^\\frac1\\sqrt']).length, 5);
});

// Two options with the same name cannot be told apart by ear.
const DISTINCT = [['\\sqrt{x}+1', '\\sqrt{x+1}'], ['\\frac{a+b}{c}', 'a+\\frac{b}{c}'], ['x^{2n}', 'x^2n'], ['x^{n+1}', 'x^n+1'], ['a_{12}', 'a_12'],
  ['2\\sqrt[3]{x}', '2^3\\sqrt{x}'], ['\\sqrt[k]{x}', 'k\\sqrt{x}'], ['\\ln\\frac{a+b}{c}', '\\ln(a+b)/c'], ['{x^2}^3', 'x^{23}'],
  ['\\begin{pmatrix}0{,}9&0{,}1\\end{pmatrix}', '\\begin{pmatrix}0&9&0&1\\end{pmatrix}'],
  ['\\begin{pmatrix}1&2\\end{pmatrix}', '\\begin{pmatrix}1\\\\2\\end{pmatrix}'], ['-x^2', '(-x)^2'], ['\\det A', 'A'], ['x\\le 1', 'x<1'], ['\\frac{1}{2\\pi}', '\\frac12\\pi'], ['\\bar z', 'z'], ['|A|', 'A']];
test('formulas that differ in meaning differ in their names', {skip}, () => {
  const names = spoken(DISTINCT.flat());
  DISTINCT.forEach((pair, i) => assert.notEqual(names[2 * i], names[2 * i + 1], pair.join(' and ')));
});

// Where the module says something else than Pandoc: words for accents and functions, and simpler signs.
const OWN = {Im: 'Im', Re: 'Re', backslash: '\\', bar: 'bar', cdot: '·', cdots: '…', ddots: '…', dot: 'dot', epsilon: 'ε', hat: 'hat', implies: '⇒', lVert: '‖',
  rVert: '‖', mid: '|', perp: '⊥', phi: 'φ', sim: '~', tilde: 'tilde', top: 'T', varnothing: '∅', vartheta: 'θ', vdots: '…', vec: 'vector',
  ddot: 'double dot', degree: '°', overline: 'bar', setminus: '\\'};
test('every sign that the module knows is the one Pandoc gives, or one of a few chosen words', {skip}, () => {
  const table = fs.readFileSync(path.join(extension, 'formula-text.lua'), 'utf8').match(/local SYMBOLS = \{[\s\S]*?\n\}|local ACCENTS = .*/g).join(' ');
  const names = [...new Set([...table.matchAll(/(\w+)"?\]? = "/g)].map(match => match[1]))], bare = text => text.replace(/[\s\u2000-\u200b\u202f\u205f]/gu, '');
  assert.ok(names.length > 110);
  const pandoc = lua('formula-text.lua', "OWN[text] or pandoc.write(pandoc.read('$a \\\\' .. text .. ' b$', 'markdown'), 'plain')"
    .replace('OWN', 'pandoc.json.decode([[' + JSON.stringify(OWN) + ']], false)'), names);
  const ours = spoken(names.map(name => `a \\${name} b`));
  names.forEach((name, i) => assert.equal(bare(ours[i]), OWN[name] ? bare(`a${OWN[name]}b`) : bare(pandoc[i]), name));
});

test('a product below a fraction or in an index is told apart from a product beside it', {skip}, () => {
  const pairs = [['\\frac{1}{2}x', '\\frac{1}{2x}'], ['e^{xy}', 'e^xy'], ['\\frac{x}{y}z', '\\frac{x}{yz}'], ['\\overline{A\\cup B}', '\\overline{A}\\cup B'], ['3\\frac12', '\\frac{31}{2}'],
    ['\\vec{a}+b', '\\vec{a+b}'], ['A^\\mathrm{T}B', 'ATB'], ['x_\\text{max}', 'x\\text{max}']], names = spoken(pairs.flat());
  pairs.forEach((pair, i) => assert.notEqual(names[2 * i], names[2 * i + 1], pair.join(' and ')));
});

// ---- question.lua ----------------------------------------------------------------------------------------------------

const NBSP = '\u00a0';
const END = '\n\n- [x] a\n- [ ] b';
// [what it shows, the text, the parts that matter]. Options are written as in ["+right", "-wrong / its note"].
const QUESTIONS = [
  ['a comment is left out', 'Which <!-- not --> one?' + END, {stem: 'Which  one?', options: ['+a', '-b']}],
  ['a comment over several lines, with an option in it', 'Which?\n<!-- old:\n- [x] c\n--> Read well.' + END, {stem: 'Which?\n Read well.', options: ['+a', '-b']}],
  ['a line with only a comment does not end a list', 'Which?\n\n- [x] a\n<!-- c -->\n- [ ] b', {options: ['+a', '-b'], explanation: ''}],
  ['nor a note', 'Which?\n\n- [x] a\n  > a note\n<!-- c -->\n  goes on\n- [ ] b', {options: ['+a / a note\ngoes on', '-b']}],
  ['a comment in code is code', 'Which?\n\n~~~html\n<!-- c -->\n~~~' + END, {stem: 'Which?\n\n~~~html\n<!-- c -->\n~~~', options: ['+a', '-b']}],
  ['the start of a comment in code is code', 'What is `<!--`?' + END, {stem: 'What is `<!--`?', options: ['+a', '-b']}],
  ['no-break spaces around a box', `Which?\n\n-${NBSP}[x]${NBSP}a\n-${NBSP}[${NBSP}]${NBSP}b${NBSP}c`, {options: ['+a', `-b${NBSP}c`]}],
  ['no-break spaces around a numbered box', `Which?\n\n1.${NBSP}[x] a\n${NBSP}2. [ ]${NBSP}b`, {options: ['+a', '-b'], multiple: false}],
  ['> in a formula of the question', 'Which?\n\n$$\na\n> b\n$$' + END, {stem: 'Which?\n\n$$\na\n> b\n$$', hints: [], options: ['+a', '-b']}],
  ['> in a formula of an option', 'Which?\n\n- [x] $$\n  a\n  > b\n  $$\n  > a note\n- [ ] b', {options: ['+$$\na\n> b\n$$ / a note', '-b']}],
  ['a hint after a formula on one line', 'Which?\n$$a$$\n> a hint' + END, {stem: 'Which?\n$$a$$', hints: ['a hint']}],
  ['a formula ends at an empty line, as in Markdown', 'Which?\n\n$$\na\n\n> a hint' + END, {hints: ['a hint'], options: ['+a', '-b']}],
  ['$$ in code or after a backslash opens no formula', 'Type `$$` or \\$\\$.\n> a hint' + END, {stem: 'Type `$$` or \\$\\$.', hints: ['a hint']}],
  ['a dollar sign in front of a formula opens no $$', 'It costs \\$$x$.\n> a hint' + END, {stem: 'It costs \\$$x$.', hints: ['a hint']}],
  ['a list below an option', 'Which?\n\n- [x] a\n  - more\n  1. and more\n- [ ] b', {options: ['+a\n- more\n1. and more', '-b']}],
  ['a list in the question', 'Which? See\n\n- this [x]\n- [x](x.html)\n- [x]{.box}\n- [x][ref]' + END, {stem: 'Which? See\n\n- this [x]\n- [x](x.html)\n- [x]{.box}\n- [x][ref]', options: ['+a', '-b']}],
  ['a list in the explanation', 'Which?' + END + '\n\nBecause\n\n- this\n- that', {options: ['+a', '-b'], explanation: 'Because\n\n- this\n- that'}],
  ['#| lines in code', 'Which?\n\n~~~python\n#| echo: false\n~~~' + END, {stem: 'Which?\n\n~~~python\n#| echo: false\n~~~', options: ['+a', '-b']}],
  ['a callout and a tabset in the explanation', 'Which?' + END + '\n\n::: {.callout-tip}\n## Rule\nText\n:::\n\n::: {.panel-tabset}\n## One\n1\n## Two\n2\n:::',
    {options: ['+a', '-b'], explanation: '::: {.callout-tip}\n## Rule\nText\n:::\n\n::: {.panel-tabset}\n## One\n1\n## Two\n2\n:::'}],
  ['a paragraph of an option below its note', 'Which?\n\n- [x] a\n  > a note\n\n  more\n- [ ] b', {options: ['+a\n\nmore / a note', '-b']}],
  ['the text of a footnote, wherever it stands', 'Which[^k]?\n\n- [x] a[^k]\n  > note[^2]\n[^2]: Two.\n- [ ] `[^c]`\n\n[^k]: The first\n    line.\n\n    More.\n\nBecause.',
    {stem: 'Which[^k]?\n\n[^k]: The first\n    line.\n\n    More.', options: ['+a[^k]\n\n[^k]: The first\n    line.\n\n    More. / note[^2]\n\n[^2]: Two.', '-`[^c]`'], explanation: 'Because.'}],
  ['capital X, + as a bullet', 'Which?\n\n+ [X] a\n+ [ ] b', {options: ['+a', '-b'], multiple: true}],
  ['numbers with a bracket', 'Which?\n\n1) [ ] a\n2) [x] b', {options: ['-a', '+b'], multiple: false}],
  ['code that ends with a longer fence', 'Which?\n\n1. [x] a\n   ```\n   code\n   `````\n2. [ ] b', {options: ['+a\n```\ncode\n`````', '-b']}],
  ['a line without indentation that goes on', 'Which?\n\n1. [x] a\ngoes on\n2. [ ] b', {options: ['+a\ngoes on', '-b']}],
  ['a link or a span at the start of a line in an option', 'Which?\n\n- [x] a\n  [x](b.html)\n  []{.gap} [x]{.big}\n- [ ] b', {options: ['+a\n[x](b.html)\n[]{.gap} [x]{.big}', '-b']}],
  ['two quotes in one note', 'Which?\n\n1. [ ] a\n   > first\n\n   > second\n2. [x] b', {options: ['-a / first\n\nsecond', '+b']}],
  ['an empty note', 'Which?\n\n1. [ ] a\n   >\n2. [x] b', {options: ['-a', '+b']}],
  ['a paragraph after a tab', 'Which?\n\n1. [x] a\n\n\tmore\n2. [ ] b', {options: ['+a\n\n more', '-b'], explanation: ''}],
  ['an explanation that is indented by less than the text of an option', 'Which?\n\n1. [ ] a\n2. [x] b\n\n Two is even.\n  Really.', {options: ['-a', '+b'], explanation: ' Two is even.\n  Really.'}],
  ['> in indented code of the question', 'Which?\n\n    >>> x = 1\n    >>> x' + END, {stem: 'Which?\n\n    >>> x = 1\n    >>> x', hints: []}],
  ['an indented hint directly under the question', 'Which?\n\t> a hint' + END, {stem: 'Which?', hints: ['a hint']}],
  ['numbered statements directly above bullets', 'Which are true?\n\n1. One.\n2. Two.\n- [ ] only 1\n- [x] only 2', {stem: 'Which are true?\n\n1. One.\n2. Two.', options: ['-only 1', '+only 2']}],
  ['a numbered question', '1. Which?\n- [x] a\n- [ ] b', {stem: '1. Which?', options: ['+a', '-b']}],
  ['brackets and a colon below a text', 'Two intervals.\n[0,1]: closed\nWhich?' + END + '\n\nThe first.\n[0,1]: closed', {stem: 'Two intervals.\n[0,1]: closed\nWhich?', explanation: 'The first.\n[0,1]: closed'}],
  ['an explanation that starts with a box or a label', 'Which unit?' + END + '\n\n[x] is the unit.\n[Note]: this is important', {explanation: '[x] is the unit.\n[Note]: this is important'}],
  ['> in a ::: block of the question', '::: {.callout-note}\n> quoted\n:::\n\nWhich?\n> a hint' + END, {stem: '::: {.callout-note}\n> quoted\n:::\n\nWhich?', hints: ['a hint']}],
  ['~~~ inside a block with backticks is code', 'Which?\n```python\na\n~~~\nb\n~~~\n```' + END, {stem: 'Which?\n```python\na\n~~~\nb\n~~~\n```', options: ['+a', '-b']}],
  ['~~~ directly under a text, in every part', 'Which?\n~~~\nc\n~~~\n> See\n> ~~~\n> h\n> ~~~\n\n- [x] a\n  ~~~~\n  ~~~\n  ~~~~\n  > note\n  > ~~~\n  > n\n  > ~~~\n- [ ] b\n\nBecause\n~~~\ne\n~~~',
    {stem: 'Which?\n\n~~~\nc\n~~~', hints: ['See\n\n~~~\nh\n~~~'], options: ['+a\n\n~~~~\n~~~\n~~~~ / note\n\n~~~\nn\n~~~', '-b'], explanation: 'Because\n\n~~~\ne\n~~~'}],
  ['the address of a link, wherever it stands', 'See [the book][Bk], [other].\n\n- [x] [a][bk]\n- [ ] [0][1]\n\nBecause.\n[bk]: https://example.org/book "Book"\n[other]: b.html',
    {stem: 'See [the book][Bk], [other].\n\n[bk]: https://example.org/book "Book"\n[other]: b.html', options: ['+[a][bk]\n\n[bk]: https://example.org/book "Book"', '-[0][1]'], explanation: 'Because.'}],
  ['a tab behind the bullet', 'Which?\n\n-\t[x] a\n-\t[ ]\tb', {options: ['+a', '-b']}],
  ['a line that holds only a no-break space is empty', `Which?${END}\n${NBSP}\nBecause`, {options: ['+a', '-b'], explanation: 'Because'}],
  // Where the last quote belongs is clear in each of these.
  ['a quote after the last option, and no notes', 'Which?' + END + '\n\n> a hint', {hints: ['a hint'], options: ['+a', '-b']}],
  ['a quote after the last option, and an indented note', 'Which?\n\n- [x] a\n  > a note\n- [ ] b\n\n> a hint', {hints: ['a hint'], options: ['+a / a note', '-b']}],
  ['a quote after a last option that has its note', 'Which?\n\n- [x] a\n\n> note 1\n\n- [ ] b\n  > note 2\n\n> a hint', {hints: ['a hint'], options: ['+a / note 1', '-b / note 2']}],
];

test('which line of a question is what', {skip}, () => {
  const parts = read(QUESTIONS.map(([, text]) => text));
  QUESTIONS.forEach(([name, , expected], i) => {
    const {problems, warnings, hints, options, ...rest} = parts[i];
    assert.deepEqual([...Object.values(problems), ...Object.values(warnings)], [], name);
    const found = {...rest, hints: Object.values(hints), options: options.map(({correct, text, note}) => (correct ? '+' : '-') + text + (note ? ' / ' + note : ''))};
    for (const key of Object.keys(expected)) assert.deepEqual(found[key], expected[key], name + ': ' + key);
  });
});

test('a box that Markdown does not read as one is reported with its line', {skip}, () => {
  const wrong = ['[]', '[x]b', '[X]b', '[ ]b', '[ x] b', '[x ] b', '[ x ] b', '[*] b', '[v] b', '[✓] b', '[✔] b'];
  // The first two are right; the others are a link, a word in brackets and text, which need a box in front.
  const others = ['[x] b', '[X] b', '[x](b.html)', '[yes] b', 'b'];
  const problems = read([...wrong, ...others].map(box => `Which?\n\n- [x] a\n- [ ] c\n- ${box}`)).map(({problems}) => Object.values(problems));
  wrong.forEach((box, i) => assert.deepEqual(problems[i], ['has a box that is not understood, at `- ' + box + '`. Write [x] for a right option and [ ] for the others.']));
  assert.deepEqual(problems.slice(wrong.length).map(list => list.map(text => text.match(/^has a list item without a box, at `- .*?`/)?.[0])),
    [[], [], ['has a list item without a box, at `- [x](b.html)`'], ['has a list item without a box, at `- [yes] b`'], ['has a list item without a box, at `- b`']]);
});

test('a comment in a line of code is code', {skip}, () => {
  const [{stem, options}, fenced] = read(['Which ``<!-- `x` -->`` shows?<!-- `y` -->\n\n- [x] `<!-- c -->` a<!-- d -->\n- [ ] `// c`',
    'Which?\n\n- [x] ~~~html\n  <!-- c -->\n  ~~~\n  > ~~~html\n  > <!-- in a note -->\n  > ~~~\n- [ ] b\n  <!-- - [ ] old -->\n<!-- Next year:\n- [ ] c\n-->']);
  assert.deepEqual([stem, options[0].text], ['Which ``<!-- `x` -->`` shows?', '`<!-- c -->` a']);
  assert.deepEqual(fenced.options.map(({text, note}) => [text, note]), [['~~~html\n<!-- c -->\n~~~', '~~~html\n<!-- in a note -->\n~~~'], ['b', undefined]], 'code that opens on the first line of an option, and in a quote');
});

test('what looks right but would be read as something else is reported', {skip}, () => {
  const mistakes = [
    ['Which?\n\n1. [ ] $$x^2$\n2. [x] b\n3. [ ] c', /^has a formula that is not closed before `2\. \[x\] b`/, 3],
    ['#| Students know limits.\nWhich?' + END, /^has `#\| Students know limits\.`, which is not a `#\| key: value` line\./, 2],
    ['Which?' + END + '\n\n# Another?', /^has more than one question.* In an explanation, write \*\*bold\*\* text/, 2],
    ['Which?\n\n- [ ] 1\n[x] 2\n- [x] 4', /^has a box that does not start a list item, at `\[x\] 2`/, 2],
    ['Which?\n\n- [x] 2\n-[x] 4\n- [ ] 5', /^has a box that does not start a list item, at `-\[x\] 4`/, 2],
    ['Which?\n\n1. 4\n2. [x] 5\n3. [ ] 6', /^has a list item without a box, at `1\. 4`/, 2],
    ['Which?\n\n- [+] 2\n- [-] 3\n- [x] 4\n- [ ] 5', /^has a list item without a box, at `- \[-\] 3`/, 2],
    ['Which?' + END + ' <!-- check this\n\nBecause.', /^has a comment that is not closed/, 2],
    ['\n\n1. [x] a\n2. [ ]\n\n[a][bk]\n\n[bk]: b.html', /^has an option without text/, 2, /^has no question/],
    ['Which?\n\n```python\nprint(1)\n\n1. [x] 1\n2. [ ] 2', /^has no options.* write ~~~ around the code, or four backticks around the question\.$/, 0],
    ['Which?' + END + '\n\n::: {.callout-tip}\n## Rule\n:::\n\n# Another?', /^has more than one question, the second at `# Another\?`/, 2]];
  read(mistakes.map(([text]) => text)).forEach(({problems, options}, i) => {
    const [, message, , second] = mistakes[i];
    assert.equal(problems.length, second ? 2 : 1, problems.join('\n'));
    for (const expected of [message, second].filter(Boolean)) assert.ok(problems.some(problem => expected.test(problem)), expected + ' in ' + problems.join('\n'));
    assert.equal(options.length || 0, mistakes[i][2], 'the options are still found');
  });
});

// The same reader for an order-exercise (question.lua with order = true). Steps are written "+step", steps that do not
// belong "-step".
const order = texts => lua('question.lua', 'M.read(text, true)', texts);
const STEPS = '\n\n1. one\n2. two';

test('which line of an ordering is what', {skip}, () => {
  const cases = [
    ['numbers are the steps, a bullet below them does not belong', 'Sort.' + STEPS + '\n- three\n* four', ['Sort.', [], ['+one', '+two', '-three', '-four'], '']],
    ['a step put in later, a no-break space, and a number inside a step', 'Sort.\n\n1. one\n2.\u00a0two\n2. takes\n   2.5 s\n3. four', ['Sort.', [], ['+one', '+two', '+takes\n2.5 s', '+four'], '']],
    ['all numbers may be 1', 'Sort.\n\n1. one\n1. two\n1) three', ['Sort.', [], ['+one', '+two', '+three'], '']],
    ['a hint above, an explanation below', '# Sort\n\n> first\n\n> second' + STEPS + '\n\nBecause.\n\n- a list', ['# Sort', ['first', 'second'], ['+one', '+two'], 'Because.\n\n- a list']],
    ['a step goes on in an indented line', 'Sort.\n\n1. one\n   and more\n2. two', ['Sort.', [], ['+one\nand more', '+two'], '']],
    ['a comment is left out', 'Sort.\n\n1. one\n<!-- 2. old -->\n2. two', ['Sort.', [], ['+one', '+two'], '']]];
  order(cases.map(([, text]) => text)).forEach(({stem, hints, options, explanation, problems}, i) => {
    assert.deepEqual(Object.values(problems), [], cases[i][0]);
    assert.deepEqual([stem, Object.values(hints), options.map(({correct, text}) => (correct ? '+' : '-') + text), explanation], cases[i][2], cases[i][0]);
  });
});

test('an ordering that students could not solve is reported', {skip}, () => {
  const wrong = [
    ['Sort.', /^needs a numbered list with at least two steps/], ['Sort.\n\n1. one', /^needs a numbered list/], ['Sort.\n\n- one\n- two', /^needs a numbered list/],
    ['1. one\n2. two', /^has no question\. Write it above the list\./], ['Sort.\n\n1. one\n2. one\n3. two', /^has the same step twice: `one`/],
    ['Sort.\n\n1. one\n2. two\n- one', /^has the same step twice: `one`/], ['Sort.\n\n1. [x] one\n2. two', /^has a box, at `1\. \[x\] one`/],
    ['Sort.\n\n1. one\n2. two\n3.', /^has a step without text, at `3\.`/], ['Sort.\n\n1. one\n   > note\n2. two', /^has a quote under a step, at `1\. one`/],
    ['Sort.' + STEPS + '\n\nText.\n\n3. three', /^has a second numbered list, at `3\. three`/], ['Sort.' + STEPS + '\n\n~~~\ncode', /^has a code block that is not closed/],
    ['Sort.' + STEPS + '\n\n# Another?', /^has more than one question/],
    ['Sort.\n\n2. two\n1. one\n3. three', /^numbers its steps 2, 1, 3\. /], ['Sort the events between 1933 and\n1945. Begin with the first.\n\n1. one\n2. two', /^numbers its steps 1945, 1, 2\. .*no line of the question/],
    ['Sort.\n\n1. one\n2.two\n3. three', /^has a number without a space behind it, at `2\.two`/], ['Sort.' + STEPS + '\n3.three', /^has a number without a space behind it, at `3\.three`/]];
  order(wrong.map(([text]) => text)).forEach(({problems}, i) => {
    assert.equal(problems.length, 1, wrong[i][0] + '\n' + JSON.stringify(problems));
    assert.match(problems[0], wrong[i][1]);
  });
});
