// The mixed-worker page (a notebook cell, two Python exercises and three maths exercises) is kept in three orders, and
// tools/p13-shared-worker.mjs finds each cell by its component and label, so that it tests the same cells in every order.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const ROOT = path.resolve(__dirname, '..');
const FIXTURES = ['p13-worker', 'p13-worker-maths-first', 'p13-worker-python-first'];
const read = file => fs.readFileSync(path.join(ROOT, file), 'utf8');

function cells(fixture) {
  const page = read(`integration/${fixture}/index.qmd`);
  return [...page.matchAll(/```\{([a-z-]+)\}\n([\s\S]*?)\n```\n/g)].map(([text, component, body]) => ({
    component, label: body.match(/^#\| label: (\S+)$/m)[1], text,
  }));
}
const kind = cell => cell.component === 'pyodide-python' ? 'notebook' : cell.component;

test('the three fixtures hold the same cells and the same settings', () => {
  const original = cells('p13-worker');
  assert.equal(original.length, 6);
  assert.deepEqual(original.map(cell => cell.label).sort(),
    ['ide-proof', 'loop-proof', 'math-proof', 'partial-proof', 'python-proof', 'python-state']);
  for (const fixture of FIXTURES) {
    assert.equal(read(`integration/${fixture}/_quarto.yml`), read('integration/p13-worker/_quarto.yml'), fixture + ': _quarto.yml');
    assert.deepEqual(cells(fixture).map(cell => cell.text).sort(), original.map(cell => cell.text).sort(), fixture + ': the same cells, byte for byte');
  }
});

test('each fixture has its own order: notebook first, maths first and interleaved, Python first with the notebook last', () => {
  const orders = Object.fromEntries(FIXTURES.map(fixture => [fixture, cells(fixture).map(kind)]));
  assert.equal(orders['p13-worker'][0], 'notebook');
  const interleaved = orders['p13-worker-maths-first'];
  assert.equal(interleaved[0], 'math-exercise');
  for (let i = 1; i < interleaved.length; i++) assert.notEqual(interleaved[i], interleaved[i - 1], 'no two neighbours of one kind: ' + interleaved);
  const pythonFirst = orders['p13-worker-python-first'];
  assert.deepEqual(pythonFirst.slice(0, 2), ['py-exercise', 'py-exercise']);
  assert.equal(pythonFirst.at(-1), 'notebook');
  assert.equal(new Set(Object.values(orders).map(order => order.join())).size, 3, 'three different orders');
  // The two Python exercises also change places, so a test that took the first Python cell would check the wrong one.
  const python = fixture => cells(fixture).filter(cell => cell.component === 'py-exercise').map(cell => cell.label).join();
  assert.notEqual(python('p13-worker-maths-first'), python('p13-worker'));
});

test('the mixed-worker test finds every cell by its component and label, never by its place on the page', () => {
  const tool = read('tools/p13-shared-worker.mjs');
  assert.match(tool, /const cell=\(component,id\)=>`\.\$\{component\}-cell\[data-ctm-id="\$\{id\}"\]`/);
  assert.match(tool, /qpyodide-interactive-area\[data-id="\$\{NOTEBOOK_ID\}"\]/);
  assert.match(tool, /qpyodideCellContainer\.cells\.find\(c=>c\.options\?\.label===id\)/);
  // No cell taken by its index: not the n-th exercise, not the first notebook cell, not the page's first button or output.
  assert.doesNotMatch(tool, /-cell'\)\.nth\(|cells\[0\]|page\.locator\('\.qpyodide-button-run'\)|querySelector\('\.qpyodide-output-code-area'\)|querySelector\('\.py-exercise-check'\)/);
  for (const {component, label} of cells('p13-worker')) {
    const found = component === 'pyodide-python' ? /NOTEBOOK_ID='ide-proof'/.test(tool) : tool.includes(`cell('${component}','${label}')`);
    assert.ok(found, `the test finds ${label} by its label`);
  }
  // Six verdicts before and after Stop, and no exercise worker left at the end of a round.
  assert.ok(tool.includes("const VERDICTS=['python-state','math-proof','python-proof','python-state','python-proof','python-proof'];"));
  assert.ok(tool.includes("assert.deepEqual(await verdicts(),VERDICTS,'six verdicts before Stop');"));
  assert.ok(tool.includes("assert.deepEqual(await verdicts(),VERDICTS,'the same six verdicts after Stop');"));
  assert.ok(tool.includes("await settleGrading(0,1,'no exercise worker is left at the end of the first round, only the ordinary maths worker');"));
  assert.ok(tool.includes("await settleGrading(roundStart,0,"));
});
