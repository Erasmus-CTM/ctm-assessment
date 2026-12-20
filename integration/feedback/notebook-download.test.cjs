// Exercise the exporter that Quarto actually selected for the combined site.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {JSDOM} = require('jsdom');
const site = process.env.CTM_INTEGRATION_SITE;

test('lesson export preserves columns, notation and current work without disclosing saved data', {skip: !site}, async t => {
  const page = new JSDOM(fs.readFileSync(path.join(site, 'example.html'), 'utf8'));
  t.after(() => page.window.close());
  const scripts = page.window.document.querySelectorAll('script[src$="/ctm-export.js"]');
  assert.equal(scripts.length, 1);
  const dom = new JSDOM(String.raw`<main><h1 class="title">Table</h1>
    <table><tr><th>Name</th><th>A</th><th>B</th></tr>
    <tr><td rowspan="2">Set</td><td>1</td><td>2</td></tr>
    <tr><td><span class="math">P(A|B)</span></td><td><span class="math">\|x\|</span></td></tr></table>
    <details class="solution"><p>hiddenAnswer</p></details>
    <div id="cell"><div class="qpyodide-interactive-area"></div></div></main>`,
    {url: 'https://school.example/day.html?privateQuery', runScripts: 'outside-only'});
  const w = dom.window;
  t.after(() => w.close());
  w.localStorage.setItem('saved-work', 'otherDraft');
  let draft = 'beforeEdit', blob;
  w.qpyodideCellContainer = {cells: [{options: {context: 'interactive'},
    insertionLocation: w.document.querySelector('#cell'), units: [{getCode: () => draft}]}]};
  w.URL.createObjectURL = value => { blob = value; return 'blob:test'; };
  w.HTMLAnchorElement.prototype.click = () => {};
  w.eval(fs.readFileSync(path.join(site, scripts[0].getAttribute('src')), 'utf8'));
  w.CTMExport.open();
  draft = 'print("π")';
  [...w.document.querySelectorAll('#ctm-export-view button')].find(b => b.textContent.includes('.ipynb')).click();
  const raw = await new Promise((resolve, reject) => {
    const reader = new w.FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(reader.error);
    reader.readAsText(blob);
  });
  const book = JSON.parse(raw);
  assert.equal(book.nbformat, 4);
  const code = book.cells.filter(cell => cell.cell_type === 'code');
  assert.deepEqual(code.map(cell => cell.source), [draft]);
  assert.deepEqual(code[0].outputs, []);
  assert.equal(code[0].execution_count, null);
  const lesson = book.cells.map(cell => cell.source).join('\n');
  assert.ok(lesson.includes(String.raw`|  | $P(A\vert B)$ | $\Vert x\Vert$ |`), lesson);
  assert.doesNotMatch(raw, /beforeEdit|otherDraft|privateQuery|hiddenAnswer/);
  assert.equal(w.localStorage.getItem('saved-work'), 'otherDraft');
});
