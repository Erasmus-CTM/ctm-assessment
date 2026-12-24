const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const { chromium } = require('playwright');
const site = process.env.CTM_INTEGRATION_SITE;
assert.ok(site, 'Run scripts/setup-feedback-integration.py --browser.');
const types = {'.html':'text/html', '.js':'text/javascript', '.css':'text/css', '.json':'application/json', '.wasm':'application/wasm', '.svg':'image/svg+xml'};
const server = http.createServer((req, res) => {
  const requested = decodeURIComponent(new URL(req.url, 'http://localhost').pathname);
  const file = path.resolve(site, '.' + (requested === '/' ? '/example.html' : requested));
  if (!file.startsWith(path.resolve(site) + path.sep)) { res.writeHead(403); res.end(); return; }
  fs.readFile(file, (error, body) => {
    if (error) { res.writeHead(404); res.end(); return; }
    res.writeHead(200, {'Content-Type': types[path.extname(file)] || 'application/octet-stream', 'Cross-Origin-Opener-Policy':'same-origin', 'Cross-Origin-Embedder-Policy':'credentialless'});
    res.end(body);
  });
});
(async () => {
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  let browser;
  const report = {checks: [], pageErrors: [], failedRequests: []};
  try {
    browser = await chromium.launch({headless: true,
      ...(process.env.CHROMIUM_EXECUTABLE ? {executablePath: process.env.CHROMIUM_EXECUTABLE} : {}),
      ...(process.env.CTM_BROWSER_PROXY ? {proxy: {server: process.env.CTM_BROWSER_PROXY, bypass: '127.0.0.1,localhost'}} : {})});
    const page = await browser.newPage({viewport: {width: 1280, height: 900}, serviceWorkers: 'block'});
    page.setDefaultTimeout(120000);
    page.on('pageerror', e => report.pageErrors.push(e.message));
    page.on('requestfailed', request => report.failedRequests.push({url: request.url(), error: request.failure()?.errorText}));
    await page.addInitScript(() => {
      // Include preloaded and single-use exercise workers, even before the notebook starts.
      window.__feedbackExecutionCount = 0;
      const post = Worker.prototype.postMessage;
      Worker.prototype.postMessage = function (message, ...rest) {
        if (message?.type === 'runPython') window.__feedbackExecutionCount++;
        return post.call(this, message, ...rest);
      };
    });
    await page.goto('http://127.0.0.1:' + server.address().port + '/example.html', {waitUntil: 'domcontentloaded'});
    console.log('Waiting for real Pyodide and Monaco initialization…');
    await page.locator('.py-exercise-check').first().waitFor({state: 'attached'});
    await page.locator('.math-check-btn').first().waitFor({state: 'attached'});
    await page.waitForFunction(() => globalThis.monaco?.editor.getModels().some(m => m.getValue().includes('def add')));
    console.log('Python and mathematics controls initialized.');
    await page.evaluate(() => {
      const apply = AIFeedback.applyPolicy;
      window.__scopedPolicyCalls = [];
      AIFeedback.applyPolicy = function (...args) {
        const result = apply(...args);
        window.__scopedPolicyCalls.push({integration:args[0], selection:args[4], words:result.feedback.maxWords, task:result.task, full:result.feedback.allowFullRewrite});
        return result;
      };
    });
    assert.equal(await page.locator('.ai-feedback-activity .feedback-criteria').count(), 0);
    assert.ok(!/read the handwritten Spanish|Do not rewrite the whole response/i.test(await page.locator('#handwriting').innerText()));
    assert.equal(await page.locator('#handwriting #handwriting-sample-download').count(), 1);
    report.checks.push('Learner cards omit reviewer instructions and expose the handwriting download');
    // Switch tabs before interacting with the real consumer controls.
    const pythonTab = page.getByRole('tab', {name: 'Python', exact: true});
    const plainTextTab = page.getByRole('tab', {name: 'Plain text', exact: true});
    await pythonTab.click();
    assert.equal(await page.locator('[role=tab][aria-selected="true"]').innerText(), 'Python');
    const additionId = await page.evaluate(() => window.__pyExercises.find(x => x.label === 'integration-add').id);
    const addition = page.locator('#py-exercise-' + additionId);
    await addition.locator('.py-exercise-check').click();
    await addition.locator('.py-test-fail').first().waitFor();
    report.checks.push('Python starter fails its tests');
    const setCode = code => page.evaluate(code => monaco.editor.getModels().find(m => m.getValue().includes('def add')).setValue(code), code);
    await setCode('def add(a, b):\n    return a + b');
    await addition.locator('.py-exercise-check').click();
    await page.waitForFunction(id => document.querySelectorAll('#py-exercise-' + id + ' .py-test-pass').length === 3, additionId);
    report.checks.push('Python corrected response passes all three checks');
    await setCode('import os\ndef add(a, b):\n    return a + b');
    await addition.locator('.py-exercise-check').click();
    await addition.locator('.py-exercise-violations').waitFor();
    report.checks.push('Forbidden imports are rejected');
    await addition.locator('.py-exercise-reset').click();
    assert.equal(await addition.locator('.py-exercise-result').textContent(), '');
    assert.ok(await page.evaluate(() => monaco.editor.getModels().some(m => m.getValue().includes('return a - b'))));
    report.checks.push('Reset restores the starter and clears results');
    async function assertCompactMathControls(expectedRows = 7) {
      const rows = await page.locator('.tab-pane.active .math-exercise-controls').evaluateAll(bars => bars.map(bar => {
        const check = bar.querySelector('.math-check-btn');
        const reference = check.cloneNode(true);
        reference.style.alignSelf = 'center'; reference.style.visibility = 'hidden';
        bar.append(reference);
        const normal = reference.getBoundingClientRect().height; reference.remove();
        return {normal, heights: [...bar.querySelectorAll('button')].map(button => button.getBoundingClientRect().height)};
      }));
      assert.equal(rows.length, expectedRows, 'Check every math control row in the active tab');
      assert.ok(rows.every(row => row.normal > 0 && row.heights.every(height => height <= row.normal + 1)), JSON.stringify(rows));
      report.checks.push('Math controls retain their native compact button height at ' + page.viewportSize().width + 'px');
    }
    await page.getByRole('tab', {name: 'Mathematics', exact: true}).click();
    await assertCompactMathControls();
    assert.ok(await page.locator('.tab-pane.active .math-exercise-cell:not([data-initial-values]) .math-input').evaluateAll(fields => fields.every(field => field.value === '')));
    assert.equal(await page.locator('.math-exercise-cell[data-initial-values]').count(), 2, 'Only policy comparison examples start from a shared attempt');
    await page.screenshot({path:path.join(site,'mathematics-blank-defaults.png'),fullPage:true});
    await page.locator('#task-math-product .math-input').fill('42');
    await page.locator('#task-math-product .math-check-btn').click();
    await page.waitForFunction(() => document.querySelector('.math-input').classList.contains('math-input-ok'));
    report.checks.push('Mathematics checker accepts 42');
    const policyPrompts = [];
    for (const label of ['policy-question','policy-worked']) {
      const cell = page.locator('[data-label="' + label + '"]');
      assert.equal(await cell.locator('.math-input').inputValue(),'3');
      await cell.locator('.math-feedback-btn').click();
      await cell.locator('pre.ai-feedback-prompt').waitFor();
      policyPrompts.push(await cell.locator('pre.ai-feedback-prompt').textContent());
    }
    assert.match(policyPrompts[0],/Ask one guiding question/);
    assert.match(policyPrompts[1],/Give a complete worked solution/);
    const comparison = await page.evaluate(() => ['guiding-question','worked-explanation'].map(name => window.__scopedPolicyCalls.find(c=>c.selection?.name===name)));
    assert.equal(comparison[0].task,comparison[1].task);
    assert.equal(comparison[0].full,false);assert.equal(comparison[1].full,true);
    const sources=page.locator('details[data-source-kind="exercise"]');
    assert.equal(await sources.count(),24+await page.locator('.choice-exercise-cell').count(),'each exercise, multiple choice questions too, shows its source');
    assert.equal(await page.locator('details.math-example-source[open]').count(),0);
    const exerciseSource=page.locator('.tab-pane.active details[data-source-kind="exercise"]').first();
    const sourceGroup=exerciseSource.locator('..');
    const policySource=sourceGroup.locator('details[data-source-kind="policy"]');
    await exerciseSource.locator('summary').click();
    assert.match(await exerciseSource.innerText(),/feedback-policy: practice-feedback/);
    assert.equal(await policySource.getAttribute('open'),null);
    await policySource.locator('summary').click();
    assert.notEqual(await exerciseSource.getAttribute('open'),null);
    assert.match(await policySource.innerText(),/guiding-question:/);
    await sourceGroup.screenshot({path:path.join(site,'mathematics-example-source.png')});
    await exerciseSource.locator('summary').click();
    assert.notEqual(await policySource.getAttribute('open'),null);
    await policySource.locator('summary').click();
    report.checks.push('Quarto source and policy YAML open independently and start collapsed');

    await plainTextTab.click();
    await page.locator('#spanish-writing .ai-feedback-button').first().click();
    await page.locator('#spanish-writing pre').waitFor();
    assert.match(await page.locator('#spanish-writing pre').textContent(), /Yo vive en Trondheim/);
    await page.locator('#spanish-writing .ai-feedback-gear').click();
    assert.equal(await page.locator('dialog#ctm-settings[open]').count(), 1);
    assert.equal(await page.locator('dialog#ctm-settings[open] #ctm-settings-ai .ai-feedback-settings').count(), 1);
    report.checks.push('Shared feedback copy prompt and cogwheel work beside all consumers');
    assert.deepEqual(report.pageErrors, []);
    await page.screenshot({path: path.join(site, 'integration-desktop.png'), fullPage: true});
    await page.locator('dialog#ctm-settings .ctm-settings-close').click();
    await pythonTab.click();
    const solutions = {
      'practice-price': 'def price_with_tax(price, rate):\n    tax = price * rate\n    return price + tax',
      'practice-total': 'def total(values):\n    result = 0\n    for value in values:\n        result += value\n    return result',
      'practice-greet': 'def greet(name):\n    message = f"Hello, {name}!"\n    print(message)\n    return message\n\ngreet("Ada")',
      'practice-circle': 'def circle_area(radius):\n    pi = 3.14159\n    return pi * radius ** 2',
      'practice-palindrome': 'def is_palindrome(text):\n    normalized = text.lower()\n    return normalized == normalized[::-1]'
    };
    const exercises = await page.evaluate(() => window.__pyExercises.filter(x => x.label.startsWith('practice-')));
    assert.equal(exercises.length, 5);
    assert.equal(await page.locator('.py-exercise-feedback').count(), 6, 'Every Python task needs a Feedback button');
    for (const exercise of exercises) {
      const cell = page.locator('#py-exercise-' + exercise.id);
      await cell.scrollIntoViewIfNeeded();
      await page.waitForFunction(id => {
        const box = document.querySelector('#py-exercise-' + id + ' .monaco-editor')?.getBoundingClientRect();
        return box && box.width > 100 && box.height > 40;
      }, exercise.id);
      const bounds = await cell.locator('.monaco-editor').boundingBox();
      assert.ok(bounds && bounds.width > 100 && bounds.height > 40, exercise.label + ': editor must lay out after opening its tab');
      const result = cell.locator('.py-exercise-result');
      const modelId = await page.evaluate(starter => monaco.editor.getModels().find(m => m.getValue().trim() === starter.trim()).uri.toString(), exercise.starter);
      const replace = code => page.evaluate(({modelId, code}) => monaco.editor.getModels().find(m => m.uri.toString() === modelId).setValue(code), {modelId, code});
      const runCheck = async () => {
        await cell.locator('.py-exercise-check').click();
        await page.waitForFunction(id => !document.querySelector('#py-exercise-' + id + ' .py-exercise-check').disabled, exercise.id);
      };
      const feedback = async () => {
        const before = await page.evaluate(() => window.__feedbackExecutionCount);
        await cell.locator('.py-exercise-feedback').click();
        await cell.locator('.py-exercise-feedback-output pre').waitFor();
        assert.equal(await page.evaluate(() => window.__feedbackExecutionCount), before, 'Feedback must not execute code');
        const prompt = await cell.locator('.py-exercise-feedback-output pre').textContent();
        assert.ok(prompt.includes(JSON.stringify(exercise.task)));
        assert.ok(!prompt.includes(exercise.tests));
        assert.doesNotMatch(prompt, /For course authors|Feature:|## TESTS ##|submissionKey/);
        return prompt;
      };
      assert.match(await feedback(), /"evidence":\[\]/);
      await runCheck();
      assert.equal(await result.locator('.py-exercise-error').count(), 0, exercise.label + ': starter must run');
      assert.ok(await result.locator('.py-test-fail').count() > 0, exercise.label + ': starter must need work');
      if (exercise.label === 'practice-greet') assert.match(await result.locator('.py-exercise-stdout').innerText(), /Hello, Ada!/);
      if (!exercise.showTestHints) assert.ok(!(await result.innerText()).includes('Ignore differences in letter case'));
      const checkedPrompt = await feedback();
      assert.match(checkedPrompt, /Checks passed/);
      assert.doesNotMatch(checkedPrompt, /Ignore differences in letter case|Return the greeting as well as printing it/);
      await replace(solutions[exercise.label]);
      assert.match(await feedback(), /"evidence":\[\]/, 'Editing must discard the earlier checker evidence');
      await runCheck();
      assert.equal(await result.locator('.py-exercise-all-passed').count(), 1, exercise.label + ': corrected solution must pass');
      assert.match(await feedback(), /Checks passed/);
      if (exercise.label === 'practice-total' || exercise.label === 'practice-circle') {
        await replace(exercise.label === 'practice-total' ? 'def total(values):\n    return sum(values)' : 'import math\ndef circle_area(radius):\n    return math.pi * radius ** 2');
        await runCheck();
        assert.equal(await result.locator('.py-exercise-violations').count(), 1, exercise.label + ': task restriction must be enforced');
      }
      await cell.locator('.py-exercise-reset').click();
      assert.equal(await result.textContent(), '');
      assert.equal(await cell.locator('.py-exercise-feedback-output').textContent(), '');
      assert.equal(await page.evaluate(id => monaco.editor.getModels().find(m => m.uri.toString() === id).getValue(), modelId), exercise.starter);
      report.checks.push(exercise.label + ': Feedback without execution, fresh checker evidence, passing correction and exact Reset');
    }
    await page.locator('#task-price .ai-feedback-gear').click();
    assert.equal(await page.locator('dialog#ctm-settings[open]').count(), 1);
    assert.equal(await page.locator('dialog#ctm-settings[open] #ctm-settings-ai .ai-feedback-settings').count(), 1);
    await page.locator('dialog#ctm-settings .ctm-settings-close').click();
    // Test the real Python button in API mode with a mocked provider response.
    let apiRequest;
    const mathReply = [
      String.raw`The area is $\pi \times r^2$, not $\pi \times r$. Also \(x_1 * x_2\).`,
      '', String.raw`$$\frac{1}{2}$$`, '', String.raw`\[A = \pi r^2\]`, '',
      'Code: `$literal$`.', '```python', 'print("$not_math$")', '```',
      String.raw`Variables \\(x\\), \\(y\\).`,
      String.raw`Gradient \\(\\nabla f = \\left(\\frac{\\partial f}{\\partial x}, \\frac{\\partial f}{\\partial y}\\right)\\).`,
      '', String.raw`\\[\\begin{pmatrix}a&b\\\\c&d\\end{pmatrix}\\]`, '',
      '<img src=x onerror=alert(1)>'
    ].join('\n');
    // Math exercises may already use KaTeX. Observe only new requests
    // during feedback, and inspect only the mock provider's response.
    const remoteMath = [];
    page.on('request', request => {
      const url = new URL(request.url());
      if (/\/katex(?:@|\/|\.mjs)/i.test(url.pathname) && url.origin !== new URL(page.url()).origin)
        remoteMath.push(url.href);
    });
    async function checkFeedbackMath(id) {
      const body = page.locator('#' + id + ' .ai-feedback-body');
      const mode = await page.evaluate(() => window.CTM_ASSETS.mode);
      const math = body.locator('.ai-feedback-math');
      await math.nth(8).waitFor({state: 'attached'});
      assert.equal(await math.count(), 9);
      assert.equal(await body.locator('.ai-feedback-math[data-display="true"]').count(), 3);
      await body.locator('.katex').nth(8).waitFor({state: 'attached'});
      assert.equal(await body.locator('.katex').count(), 9);
      assert.equal(await body.locator('.katex-display').count(), 3);
      if (mode === 'local') assert.deepEqual(remoteMath, []);
      else {
        assert.equal(mode, 'cdn');
        for (const url of remoteMath) {
          assert.ok(url.startsWith('https://cdn.jsdelivr.net/npm/katex@0.16.47/dist/'), url);
        }
      }
    }
    await page.route('https://feedback-test.invalid/v1/chat/completions', async route => {
      if (route.request().method() === 'POST') apiRequest = route.request().postDataJSON();
      await route.fulfill({status: 200, contentType: 'application/json', headers: {'access-control-allow-origin': '*', 'access-control-allow-headers': 'authorization, content-type', 'access-control-allow-methods': 'POST, OPTIONS'}, body: JSON.stringify({choices: [{finish_reason: 'stop', message: {content: mathReply}}]})});
    });
    await page.evaluate(() => AIFeedback.saveConfig({mode: 'api', storage: 'session', baseUrl: 'https://feedback-test.invalid/v1', model: 'test-model', apiKey: 'test-only'}));
    const executionCount = await page.evaluate(() => window.__feedbackExecutionCount);
    await page.locator('#task-price .py-exercise-feedback').click();
    await page.locator('#task-price .ai-feedback-body').waitFor();
    await checkFeedbackMath('task-price');
    assert.equal(await page.locator('#task-price .ai-feedback-body code').first().textContent(), '$literal$');
    assert.equal(await page.locator('#task-price .ai-feedback-body pre code').textContent(), 'print("$not_math$")');
    assert.equal(await page.locator('#task-price .ai-feedback-body img').count(), 0);
    assert.equal(await page.locator('#task-price .katex-error').count(), 0);
    const sent = JSON.parse(apiRequest.messages[1].content);
    assert.match(sent.task, /price_with_tax/);
    assert.equal(sent.responses[0].language, 'python');
    assert.deepEqual(sent.evidence, []);
    assert.doesNotMatch(JSON.stringify(apiRequest), /assert price_with_tax|submissionKey|test-only/);
    assert.equal(await page.evaluate(() => window.__feedbackExecutionCount), executionCount);
    await page.getByRole('tab', {name: 'Mathematics', exact: true}).click();
    const mathCases = [
      {id: 'task-math-product', start: ['42'], attempt: ['42'], correct: ['42']},
      {id: 'task-math-fields', start: ['', ''], attempt: ['5', ''], correct: ['5', '3']},
      {id: 'task-math-vector', start: ['', ''], attempt: ['2*x', ''], correct: ['2*x+y', 'x']},
      {id: 'task-math-matrix', start: ['', '', '', ''], attempt: ['1', '', '', '4'], correct: ['1', '3', '2', '4']},
      {id: 'task-math-basis', start: ['', '', ''], attempt: ['1', '-1', ''], correct: ['1', '1', '-1', '0', '0', '-1'], dynamic: true}
    ];
    for (const example of mathCases) {
      const cell = page.locator('#' + example.id);
      const feedback = cell.locator('.math-feedback-btn');
      assert.deepEqual(await cell.locator('.math-input').evaluateAll(fields => fields.map(f => f.value)), example.start);
      for (let i = 0; i < example.attempt.length; i++) await cell.locator('.math-input').nth(i).fill(example.attempt[i]);
      let runs = await page.evaluate(() => window.__feedbackExecutionCount);
      await feedback.click();
      await cell.locator('.ai-feedback-body').waitFor();
      await checkFeedbackMath(example.id);
      assert.equal(await page.evaluate(() => window.__feedbackExecutionCount), runs);
      assert.equal(await cell.locator('.katex-error').count(), 0);
      let request = JSON.parse(apiRequest.messages[1].content);
      assert.doesNotMatch(JSON.stringify(apiRequest), /For course authors|def check|assess_basis|data-answer|test-only/);
      if (example.id !== 'task-math-product') assert.deepEqual(request.evidence, []);
      if (example.dynamic) {
        await cell.locator('[data-dynamic-action="add-col"]').click();
        assert.equal(await cell.locator('.ai-feedback-output').textContent(), '');
      }
      for (let i = 0; i < example.correct.length; i++) await cell.locator('.math-input').nth(i).fill(example.correct[i]);
      await cell.locator('.math-check-btn').click();
      await page.waitForFunction(id => !document.querySelector('#' + id + ' .math-check-btn').disabled, example.id);
      assert.equal(await cell.locator('.math-input-wrong,.math-input-err,.math-input-partial').count(), 0);
      assert.ok(await cell.locator('.math-fb-ok').count(), example.id + ' must pass its actual checker');
      runs = await page.evaluate(() => window.__feedbackExecutionCount);
      await feedback.click(); await cell.locator('.ai-feedback-body').waitFor();
      request = JSON.parse(apiRequest.messages[1].content);
      assert.ok(request.evidence.length > 0, example.id + ' keeps matching check evidence');
      assert.equal(await page.evaluate(() => window.__feedbackExecutionCount), runs);
      await cell.locator('.math-input').first().fill('999');
      assert.equal(await cell.locator('.math-input-ok,.math-input-wrong,.math-input-partial,.math-input-dependent').count(), 0, 'Edits must clear old Check colors');
      await feedback.click(); await cell.locator('.ai-feedback-body').waitFor();
      assert.deepEqual(JSON.parse(apiRequest.messages[1].content).evidence, []);
      assert.equal(await page.evaluate(() => window.__feedbackExecutionCount), runs);
      await feedback.click(); await cell.locator('.ai-feedback-body').waitFor();
      assert.match(apiRequest.messages[0].content, /CURRENT HINT LEVEL: 3 OF 4/);
      await feedback.click(); await cell.locator('.ai-feedback-body').waitFor();
      assert.match(apiRequest.messages[0].content, /CURRENT HINT LEVEL: 4 OF 4/);
      assert.match(apiRequest.messages[0].content, /A complete rewrite or solution is permitted/);
      report.checks.push(example.id + ': partial draft, real Check, four feedback steps, matching evidence, no feedback execution and LaTeX');
    }
    await page.locator('#task-math-product .ai-feedback-gear').click();
    assert.equal(await page.locator('dialog#ctm-settings[open]').count(), 1);
    assert.equal(await page.locator('dialog#ctm-settings[open] #ctm-settings-ai .ai-feedback-settings').count(), 1);
    await page.locator('dialog#ctm-settings .ctm-settings-close').click();
    await page.screenshot({path: path.join(site, 'mathematics-practice-desktop.png'), fullPage: true});
    await page.getByRole('tab', {name: 'Pyodide', exact: true}).click();
    await page.waitForFunction(() => globalThis.qpyodideCellContainer?.cells.length === 3 && qpyodideCellContainer.cells.every(c => c.primaryUnit?.editor));
    await page.evaluate(async () => {
      const proxy = await qpyodideReady, run = proxy.runCell;
      window.__pyodideRunCount = 0;
      proxy.runCell = function(...args) { window.__pyodideRunCount++; return run.apply(this,args); };
    });
    const compact = await page.locator('.qpyodide-editor-toolbar').evaluateAll(bars => bars.every(bar => {
      const reference = bar.querySelector('.qpyodide-button-run').cloneNode(true);
      reference.style.alignSelf='center'; reference.style.visibility='hidden'; bar.append(reference);
      const normal=reference.getBoundingClientRect().height; reference.remove();
      return normal > 0 && [...bar.querySelectorAll('button')].every(b=>b.getBoundingClientRect().height<=normal+1);
    }));
    assert.ok(compact,'Pyodide settings gear must not stretch the original compact controls');
    const pyodideCases = [
      {id:'task-pyodide-price', result:'100', solution:'price = 80\nrate = 0.25\ntax = price * rate\nprint(price + tax)'},
      {id:'task-pyodide-total', result:'10', solution:'values = [3, 5, 2]\ntotal = 0\nfor value in values:\n    total += value\nprint(total)'},
      {id:'task-pyodide-circle', result:'28.27431', solution:'def circle_area(radius):\n    pi = 3.14159\n    return pi * radius ** 2\nprint(circle_area(3))'}
    ];
    for (const [index, example] of pyodideCases.entries()) {
      const cell = page.locator('#'+example.id), feedback = cell.locator('.qpyodide-button-feedback');
      const ask = async () => {
        const runs = await page.evaluate(() => window.__pyodideRunCount);
        await feedback.click(); await cell.locator('.ai-feedback-body').waitFor();
        await checkFeedbackMath(example.id);
        assert.equal(await page.evaluate(() => window.__pyodideRunCount), runs);
        assert.equal(await cell.locator('.katex-error').count(),0);
        assert.doesNotMatch(JSON.stringify(apiRequest), /For course authors|TODO_AUTHOR|test-only/);
        return JSON.parse(apiRequest.messages[1].content);
      };
      assert.deepEqual((await ask()).evidence,[]);
      await cell.locator('.qpyodide-button-run').click();
      await page.waitForFunction(index => qpyodideCellContainer.cells[index].primaryUnit.feedbackEvidence !== null, index);
      assert.ok((await ask()).evidence.some(e=>e.label==='Learner stdout'));
      await page.evaluate(({index,code})=>qpyodideCellContainer.cells[index].primaryUnit.editor.setValue(code), {index,code:example.solution});
      assert.deepEqual((await ask()).evidence,[]);
      assert.match(apiRequest.messages[0].content,/Do not supply a complete rewritten response or finished solution/);
      assert.match(apiRequest.messages[0].content,/CURRENT HINT LEVEL: 2 OF 3/);
      await ask();
      assert.match(apiRequest.messages[0].content,/CURRENT HINT LEVEL: 3 OF 3/);
      await cell.locator('.qpyodide-button-run').click();
      await page.waitForFunction(index => qpyodideCellContainer.cells[index].primaryUnit.feedbackEvidence !== null,index);
      assert.match(await cell.locator('.qpyodide-output-code-area').innerText(),new RegExp(example.result.replace('.', '\\.')));
      if(index===2)assert.match(JSON.stringify((await ask()).materials),/pi.*r/);
      const confirmation=page.waitForEvent('dialog');
      const resetClick=cell.locator('.qpyodide-button-reset').click();
      const dialog=await confirmation;assert.equal(dialog.type(),'confirm');await dialog.accept();await resetClick;
      assert.equal(await cell.locator('.qpyodide-output-feedback-area').textContent(),'');
      assert.equal(await cell.locator('.qpyodide-output-code-area').textContent(),'');
      assert.ok(await page.evaluate(index => {const u=qpyodideCellContainer.cells[index].primaryUnit;return u.getCode()===u.code && u.getFeedbackEvidence().length===0;},index));
      report.checks.push(example.id+': real worker run, matching stdout, no feedback execution, three hints, LaTeX and Reset');
    }
    await page.locator('#task-pyodide-price .ai-feedback-gear').click();
    assert.equal(await page.locator('dialog#ctm-settings[open]').count(),1);
    assert.equal(await page.locator('dialog#ctm-settings[open] #ctm-settings-ai .ai-feedback-settings').count(),1);
    await page.locator('dialog#ctm-settings .ctm-settings-close').click();
    await page.screenshot({path:path.join(site,'pyodide-practice-desktop.png'),fullPage:true});
    // Local policy overrides enable the same progression in both review integrations.
    await page.evaluate(() => {
      window.__savedPolicies = window.__aiFeedbackPolicies;
      // Self-contained: the activities select practice-feedback, which here only limits the length (as
      // feedback/page.yml did before it extended course-feedback for the policy-files/policy keys).
      window.__aiFeedbackPolicies = {pageLayers:[],projectPolicy:{'py-exercise':'code-hints','plain-text':'writing-hints'},layers:[{policies:{
        'practice-feedback':{'max-words':160},
        'code-hints':{'reset-on-run':false,steps:[{'step-prompt':'LOCAL FIRST'},{'step-prompt':'LOCAL SECOND'}]},
        'writing-hints':{steps:[{'step-prompt':'WRITING FIRST'},{'step-prompt':'WRITING SECOND'}]}
      }}]};
    });
    await pythonTab.click();
    const policyCell=page.locator('#task-price');
    const policyAsk=async()=>{await policyCell.locator('.py-exercise-feedback').click();await policyCell.locator('.ai-feedback-body').waitFor();return apiRequest.messages[0].content;};
    assert.match(await policyAsk(),/LOCAL FIRST/);assert.match(await policyAsk(),/LOCAL SECOND/);
    await policyCell.locator('.py-exercise-check').click();
    await page.waitForFunction(()=>!document.querySelector('#task-price .py-exercise-check').disabled);
    assert.match(await policyAsk(),/LOCAL SECOND/);
    await policyCell.locator('.py-exercise-reset').click();assert.match(await policyAsk(),/LOCAL FIRST/);
    await page.evaluate(()=>window.__aiFeedbackPolicies.layers[0].policies['code-hints']['reset-on-run']=true);
    await policyAsk();assert.match(await policyAsk(),/LOCAL SECOND/);
    await policyCell.locator('.py-exercise-check').click();
    await page.waitForFunction(()=>!document.querySelector('#task-price .py-exercise-check').disabled);
    assert.match(await policyAsk(),/LOCAL FIRST/);
    await plainTextTab.click();
    const writing=page.locator('#spanish-writing');
    for(const marker of ['WRITING FIRST','WRITING SECOND']){
      await writing.locator('button').first().click();await writing.locator('.ai-feedback-body').waitFor();assert.ok(apiRequest.messages[0].content.includes(marker));
    }
    await page.evaluate(()=>window.__aiFeedbackPolicies=window.__savedPolicies);
    report.checks.push('Local YAML-equivalent policies enable text/Python steps, preserve Check progress when configured, and reset on Check/Reset by default');


    await page.getByRole('tab', {name:'JSXGraph',exact:true}).click();
    await page.evaluate(() => AIFeedback.saveConfig({mode:'copy', storage:'session'}));
    const graphPanel=page.locator('.tab-pane.active');
    const frames=graphPanel.locator('iframe');assert.equal(await frames.count(),2);
    for(let i=0;i<2;i++) {
      const frame=await (await frames.nth(i).elementHandle()).contentFrame();
      await frame.waitForFunction(()=>window.JXG && Object.keys(JXG.boards).length>0);
      assert.ok(await frame.locator('svg').count());
    }
    await assertCompactMathControls(1);
    const diagramMath=page.locator('#task-jsxgraph-math');
    assert.equal(await diagramMath.locator('.math-input').inputValue(), '');
    await diagramMath.locator('.math-input').fill('5');await diagramMath.locator('.math-check-btn').click();
    await diagramMath.locator('.math-fb-ok').waitFor();
    await diagramMath.screenshot({path:path.join(site,'triangle-task.png')});
    const shapes=page.locator('#german-shapes');
    await shapes.locator('button').first().click();await shapes.locator('pre').waitFor();
    assert.match(await shapes.locator('pre').textContent(),/der Kreis|das Quadrat/);
    assert.equal(await shapes.locator('.ai-feedback-images img').count(),1);
    assert.equal(await shapes.locator('a[download]').count(),1);
    await page.evaluate(() => AIFeedback.saveConfig({mode:'api',storage:'session',
      baseUrl:'https://feedback-test.invalid/v1',model:'test-model',apiKey:'test-only'}));
    function visualPayload() {
      const parts=apiRequest.messages[1].content;
      assert.ok(Array.isArray(parts));
      assert.equal(parts.filter(part=>part.type==='image_url').length,1);
      const request=JSON.parse(parts[0].text);
      assert.equal(request.attachments.length,1);
      assert.equal(request.attachments[0].role,'context');
      assert.doesNotMatch(JSON.stringify(apiRequest),/data-answer|math-drafts|MutationObserver|def check/);
      return request;
    }
    await diagramMath.locator('.math-feedback-btn').click();
    await diagramMath.locator('.ai-feedback-body').waitFor();
    let diagramRequest=visualPayload();
    fs.writeFileSync(path.join(site,'triangle-feedback-context.png'),Buffer.from(apiRequest.messages[1].content.find(part=>part.type==='image_url').image_url.url.split(',')[1],'base64'));
    assert.match(diagramRequest.responses[0].value,/5/);
    const triangleState=JSON.parse(diagramRequest.materials.find(m=>m.id==='diagram-assessment-triangle').text).state;
    assert.equal(triangleState.givenLengths.AB,3);assert.equal(triangleState.givenLengths.BC,4);
    assert.equal(triangleState.vertices.length,3);
    // Prove collection reflects the live board, rather than a fixed text substitute.
    const triangleFrame=await (await frames.nth(0).elementHandle()).contentFrame();
    await triangleFrame.evaluate(()=>{c.setPosition(JXG.COORDS_BY_USER,[3,8]);board.update();});
    await diagramMath.locator('.math-feedback-btn').click();
    await diagramMath.locator('.ai-feedback-body').waitFor();
    diagramRequest=visualPayload();
    assert.equal(JSON.parse(diagramRequest.materials.find(m=>m.id==='diagram-assessment-triangle').text).state.givenLengths.BC,8);
    await triangleFrame.evaluate(()=>{c.setPosition(JXG.COORDS_BY_USER,[3,4]);board.update();});
    await shapes.locator('button').first().click();await shapes.locator('.ai-feedback-body').waitFor();
    const shapeRequest=visualPayload();
    fs.writeFileSync(path.join(site,'shapes-feedback-context.png'),Buffer.from(apiRequest.messages[1].content.find(part=>part.type==='image_url').image_url.url.split(',')[1],'base64'));
    assert.match(shapeRequest.responses[0].value,/der Kreis/);
    assert.equal(JSON.parse(shapeRequest.materials.find(m=>m.id==='diagram-assessment-german-shapes').text).state.shapes.length,2);
    report.checks.push('Diagram images and live state reach real math/text feedback requests as context; typed answers remain responses; copy mode exposes images');
    const diagramSource=graphPanel.locator('details[data-source-kind="jsxgraph"]').first();
    const diagramSourceGroup=diagramSource.locator('..');
    assert.equal(await diagramSourceGroup.locator('details').count(),3);
    for (const kind of ['jsxgraph','exercise','policy']) {
      const panel=diagramSourceGroup.locator('details[data-source-kind="'+kind+'"]');
      await panel.locator('summary').click();
      assert.equal(await diagramSourceGroup.locator('details[open]').count(),1);
      await diagramSourceGroup.screenshot({path:path.join(site,'jsxgraph-'+kind+'-source.png')});
      await panel.locator('summary').click();
    }
    report.checks.push('JSXGraph code, Quarto exercise source and policy YAML are separate sibling disclosures');
    await page.screenshot({path:path.join(site,'jsxgraph-examples.png'),fullPage:true});
    report.checks.push('JSXGraph draws triangle, circle and square; mathematics checks length and German naming uses plain-text feedback');

    await pythonTab.click();
    await page.evaluate(() => AIFeedback.saveConfig({mode: 'copy', storage: 'session'}));
    report.checks.push('Python API feedback uses shared settings and current code without execution or hidden tests (mock provider)');
    report.checks.push('Feedback renders all four LaTeX delimiters and preserves literal code');
    await page.getByRole('tab', {name:'Multiple choice', exact:true}).click();
    const question = page.locator('.choice-exercise-cell[data-ctm-id="choice-singular"]');
    const key = await question.evaluate(cell => JSON.parse(cell.querySelector('.choice-exercise-data').textContent).options.filter(option => option.correct).map(option => option.id));
    await question.locator('.choice-exercise-option:not([data-option="' + key[0] + '"]) input').first().check();
    await question.locator('.choice-exercise-check').click();
    await question.locator('.choice-exercise-verdict[data-state="wrong"]').waitFor();
    await question.locator('.choice-exercise-feedback').click();
    await question.locator('pre.ai-feedback-prompt').waitFor();
    assert.doesNotMatch(await question.locator('pre.ai-feedback-prompt').textContent(), /"label":"Correct answer"/);
    await question.locator('.choice-exercise-option[data-option="' + key[0] + '"] input').check();
    await question.locator('.choice-exercise-check').click();
    await question.locator('.choice-exercise-verdict[data-state="correct"]').waitFor();
    await question.locator('.choice-exercise-explained').waitFor({state:'visible'});
    report.checks.push('A multiple choice question checks its answer, and its feedback request names no right answer before that');
    const scoped = await page.evaluate(() => window.__scopedPolicyCalls);
    for (const integration of ['plain-text','math-exercise','py-exercise','pyodide-interaktiv','choice-exercise']) {
      assert.ok(scoped.some(c => c.integration === integration && c.selection?.name === 'practice-feedback' && c.words === 160), integration + ': named page policy must reach the actual feedback request');
    }
    report.checks.push('All five integrations apply the selected YAML page policy to real feedback requests');
    // Only notebook cells share the page interpreter.
    // Mathematics and Python checks must keep grading correctly in both cases.
    await page.evaluate(() => mainPyodide.runPythonAsync('symbols = None\nSymbol = None\nsympify = None\nMatrix = None\nsqrt = None'));
    await page.getByRole('tab', {name: 'Mathematics', exact: true}).click();
    const productCell = page.locator('#task-math-product .math-exercise-cell');
    async function checkProduct(value, expected) {
      await productCell.locator('.math-feedback-area').evaluate(area => { area.innerHTML = ''; });
      await page.locator('#task-math-product .math-input').fill(value);
      await page.locator('#task-math-product .math-check-btn').click();
      await productCell.locator(expected).first().waitFor();
    }
    await checkProduct('6*7', '.math-fb-ok');
    report.checks.push('Learner rebinding sympy names in a Pyodide cell does not affect mathematics checks');
    await page.evaluate(() => { const proxy = mainPyodide; proxy.restart('Notebook restart'); });
    // waitForFunction does not await a returned promise; await the restart first.
    await page.evaluate(async () => { await globalThis.qpyodideInstance; return true; });
    await page.waitForFunction(() => !!globalThis.mainPyodide);
    await checkProduct('41', '.math-fb-wrong');
    await checkProduct('42', '.math-fb-ok');
    await page.getByRole('tab', {name: 'Python', exact: true}).click();
    await addition.locator('.py-exercise-check').click();
    await addition.locator('.py-test-fail').first().waitFor();
    assert.equal(await addition.locator('.py-exercise-error').count(), 0);
    report.checks.push('After a Pyodide restart, mathematics and Python checks grade again without reloading');
    assert.deepEqual(report.pageErrors, []);
    await page.screenshot({path: path.join(site, 'python-practice-desktop.png'), fullPage: true});
    await page.setViewportSize({width: 390, height: 844});
    await page.locator('#task-price').scrollIntoViewIfNeeded();
    assert.ok(await page.locator('.py-exercise-buttons').evaluateAll(bars => bars.every(bar => {
      const bounds = bar.getBoundingClientRect();
      return [...bar.children].every(button => {
        const rect = button.getBoundingClientRect();
        return rect.left >= bounds.left - 1 && rect.right <= bounds.right + 1 && button.scrollWidth <= button.clientWidth + 1;
      });
    })), 'Python controls must fit on mobile without squeezing or overflowing labels');
    await page.screenshot({path: path.join(site, 'python-practice-mobile.png'), fullPage: true});
    await page.getByRole('tab', {name: 'Mathematics', exact: true}).click();
    await assertCompactMathControls();
    await page.screenshot({path: path.join(site, 'mathematics-practice-mobile.png'), fullPage: true});
    console.log(JSON.stringify(report, null, 2));
  } finally {
    console.log(JSON.stringify(report, null, 2));
    fs.writeFileSync(path.join(site, 'browser-smoke.json'), JSON.stringify(report, null, 2) + '\n');
    await browser?.close();
    await new Promise(resolve => server.close(resolve));
  }
})().catch(error => {console.error(error); process.exitCode = 1;});
