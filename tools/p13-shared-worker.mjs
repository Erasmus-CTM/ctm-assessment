import assert from 'node:assert/strict';
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import {chromium} from 'playwright';
const root=path.resolve(process.env.P13_MIXED_SITE),report=[];
// Optional extended session. The default run still exercises both hosting modes.
const rounds=Number(process.env.P13_EXTRA_ROUNDS||0);
assert.ok(Number.isSafeInteger(rounds)&&rounds>=0);
const mime={'.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.json':'application/json','.css':'text/css','.wasm':'application/wasm','.svg':'image/svg+xml'};
async function serve(isolated){
  const server=http.createServer((req,res)=>{
    const file=path.resolve(root,'.'+new URL(req.url,'http://local').pathname);
    if(!file.startsWith(root+path.sep)||!fs.existsSync(file)||!fs.statSync(file).isFile()){res.writeHead(404);res.end();return;}
    if(server.numpyUnavailable && /\/numpy-[^/]+\.whl$/i.test(file)){
      res.writeHead(503,{'Cache-Control':'no-store'});res.end();return;
    }
    res.writeHead(200,{'Content-Type':mime[path.extname(file)]||'application/octet-stream',...(isolated?{'Cross-Origin-Opener-Policy':'same-origin','Cross-Origin-Embedder-Policy':'require-corp'}:{})});fs.createReadStream(file).pipe(res);
  });
  await new Promise(resolve=>server.listen(0,'0.0.0.0',resolve));return server;
}
const lan=Object.values(os.networkInterfaces()).flat().find(x=>x.family==='IPv4'&&!x.internal)?.address;
assert.ok(lan);
const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_EXECUTABLE||undefined,args:['--no-sandbox','--no-proxy-server','--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, EXCLUDE '+lan]});
try{
 for(const isolated of [false,true]){
  const server=await serve(isolated),base=`http://${isolated?'127.0.0.1':lan}:${server.address().port}`;
  const downloads=[];
  let editorStyles=0;
  server.on('request',req=>{if(/\/editor\.main\.css(?:[?]|$)/.test(req.url))editorStyles++;});
  server.on('request',req=>{if(/pyodide|python_stdlib|[.]whl/i.test(req.url))downloads.push(req.url);});
  const context=await browser.newContext({serviceWorkers:'block'}),errors=[],external=[];
  await context.route('**/*',r=>{if(new URL(r.request().url()).origin!==base){external.push(r.request().url());return r.abort();}return r.continue();});
  const page=await context.newPage();page.on('pageerror',e=>errors.push(e.message));
  await page.addInitScript(()=>{globalThis.__p13Workers=[];const NativeWorker=Worker;globalThis.Worker=class extends NativeWorker{constructor(url,options){super(url,options);__p13Workers.push(options?.name||String(url));}};globalThis.__p13Results=[];document.addEventListener('ctm:result',e=>__p13Results.push(e.detail));});
  try{
    await page.goto(base+'/index.html');
    assert.equal(await page.locator("#ctm-store-manifest").count(),1);
    await page.waitForFunction(()=>qpyodideCellsReady&&document.querySelector('.py-exercise-check')&&!document.querySelector('.py-exercise-check').disabled,null,{timeout:180000});
    const python=page.locator('.py-exercise-cell').nth(0),state=page.locator('.py-exercise-cell').nth(1);
    const workerCount=()=>page.evaluate(()=>__p13Workers.filter(x=>x==='ctm-grading'||x.includes('pyodide-worker-core.js')).length);
    await page.evaluate(()=>{window.initialNotebook=mainPyodide;});
    const timings=[];
    async function check(cell,id){
      const before=await page.evaluate(name=>__p13Results.filter(x=>x.id===name).length,id);
      const start=Date.now();
      await cell.locator('.py-exercise-check').click();
      await page.waitForFunction(({id,before})=>__p13Results.filter(x=>x.id===id).length===before+1,{id,before},{timeout:180000});
      await cell.locator('.py-exercise-all-passed').waitFor({timeout:180000});
      timings.push({label:id,elapsedMs:Date.now()-start});
    }
    // Run a graded exercise before any notebook cell and then run the
    // notebook's own first lesson. They must not share names, files or settings.
    await check(state,'python-state');
    assert.equal(await workerCount(),3,'notebook, ordinary maths and the first Python check');
    await page.locator('.qpyodide-button-run').first().click();
    await page.waitForFunction(()=>document.querySelector('.qpyodide-output-code-area')?.textContent.includes('IDE_VISIBLE 42'),null,{timeout:180000});
    const math=page.locator('.math-exercise-cell[data-label="math-proof"]'),loop=page.locator('.math-exercise-cell[data-label="loop-proof"]');
    await math.locator('.math-input').fill('4');await math.locator('.math-check-btn').click();
    await math.locator('.math-fb-ok').waitFor({timeout:180000});
    await check(python,'python-proof');
    assert.ok(downloads.some(url=>url.includes('pyodide.asm.wasm')));
    const runtimeFiles=downloads.filter(url=>/pyodide[.](asm[.](wasm|js)|mjs)|python_stdlib|pyodide-lock|[.](whl|zip|tar)$/.test(url));
    assert.deepEqual(runtimeFiles,[...new Set(runtimeFiles)],'notebook and graders share each runtime download');
    assert.equal(editorStyles,1,'the notebook and Python exercises share one editor stylesheet');
    const firstDownloads=downloads.length;
    await check(state,'python-state');
    await check(python,'python-proof');
    assert.deepEqual(downloads.slice(firstDownloads),[],'repeat Python checks must reuse downloaded files');
    assert.ok(!(await page.locator('body').innerText()).includes('PRIVATE_AUTHORED_SENTINEL'));
    assert.equal(await page.evaluate(()=>mainPyodide===initialNotebook),true);
    assert.equal(await workerCount(),6,'one notebook, one ordinary maths worker and four Python checks');
    await page.evaluate(()=>qpyodideCellContainer.cells[0].primaryUnit.editor.setValue('print(lesson_value, csv.field_size_limit(), lesson_context.prec, Path("lesson.csv").read_text(), Path("practice.csv").exists())'));
    await page.locator('.qpyodide-button-run').first().click();
    await page.waitForFunction(()=>document.querySelector('.qpyodide-output-code-area')?.textContent.includes('42 9 4 name False'),null,{timeout:180000});
    const count=await page.evaluate(()=>__p13Results.length);
    await loop.locator('.math-input').fill('1');await loop.locator('.math-check-btn').click();
    await loop.locator('.math-stop-btn').waitFor({timeout:180000});
    // A check in its own worker can finish while a custom maths worker
    // is busy. Stopping the math operation cannot cancel or grade it again.
    await check(python,'python-proof');
    assert.equal(await page.evaluate(()=>__p13Results.length),count+1,'only the independent Python check publishes a result');
    await loop.locator('.math-stop-btn').click();
    await loop.locator('.math-fb-err').waitFor();
    assert.equal(await page.evaluate(()=>__p13Results.length),count+1,'Stop cannot grade the stopped operation or replay Python work');
    const afterStop=await page.evaluate(()=>__p13Results.length);
    await page.waitForFunction(()=>qpyodideCellsReady,null,{timeout:180000});
    await page.evaluate(()=>qpyodideCellContainer.cells[0].primaryUnit.editor.setValue('print("IDE_AFTER_STOP", lesson_value, Path("lesson.csv").read_text())'));
    await page.locator('.qpyodide-button-run').first().click();
    await page.waitForFunction(()=>document.querySelector('.qpyodide-output-code-area')?.textContent.includes('IDE_AFTER_STOP 42 name'),null,{timeout:180000});
    assert.equal(await page.evaluate(()=>mainPyodide===initialNotebook),true);
    await math.locator('.math-input').fill('5');
    await math.locator('.math-check-btn').click();
    await math.locator('.math-fb-wrong').waitFor({timeout:180000});
    assert.equal(await workerCount(),8,'only the custom and Python checks needed new workers');
    assert.ok(!(await page.evaluate(()=>CTMExport.open().markdown)).includes('PRIVATE_AUTHORED_SENTINEL'));
    assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
    assert.deepEqual(downloads.slice(firstDownloads),[],'custom and ordinary maths must reuse downloaded files');
    // Alternate fresh Python attempts with ordinary maths while offline.
    // No check should need the network after the files have been loaded.
    const remaining=[];
    if(rounds){
      await context.setOffline(true);
      try{
        for(let i=0;i<rounds;i++){
          const correct=i%2===0;
          await check(correct?state:python,correct?'python-state':'python-proof');
          await math.locator('.math-input').fill(correct?'4':'5');
          await math.locator('.math-input').press('Control+Enter');
          await math.locator(correct?'.math-fb-ok':'.math-fb-wrong').waitFor({timeout:180000});
          assert.equal(await workerCount(),9+i);
          assert.equal(await page.evaluate(()=>mainPyodide===initialNotebook),true);
          remaining.push(page.workers().length);
        }
        assert.deepEqual(downloads.slice(firstDownloads),[]);
        assert.ok((await page.evaluate(()=>CTMExport.open().markdown)).includes('IDE_AFTER_STOP'));
      }finally{await context.setOffline(false);}
    }
    // A blank second field earns zero. A correct first field keeps its share
    // both in the spoken feedback and in the saved result.
    const partial=page.locator('.math-exercise-cell[data-label="partial-proof"]');
    await partial.locator('.math-input').first().fill('4');
    await partial.locator('.math-check-btn').click();
    await partial.locator('.math-exercise-status').filter({hasText:'50%'}).waitFor({state:'attached'});
    assert.deepEqual(downloads.slice(firstDownloads),[]);
    await page.waitForTimeout(400);
    const lastAnswer=await math.locator('.math-input').inputValue();
    const completedWorkers=await workerCount();
    // Simulate an unavailable worker script on a new visit. Retry the two
    // exercises in the opposite order before touching the notebook's Retry.
    await page.addInitScript(()=>{
      const Native=Worker;
      window.Worker=class extends Native {
        constructor(url,options){
          if(!window.workersAvailable && (options?.name==='ctm-grading'||String(url).includes('pyodide-worker-core.js')))throw Error('Python temporarily unavailable');
          super(url,options);
        }
      };
    });
    await page.reload();
    const retry=page.locator('.ctm-python-status').getByRole('button',{name:'Retry',exact:true});
    await retry.waitFor({timeout:120000});
    await page.waitForFunction(expected=>document.querySelector('.math-exercise-cell[data-label="math-proof"] .math-input')?.value===expected,lastAnswer,{timeout:30000});
    assert.match(await math.locator(".math-saved-result").innerText(), rounds%2 ? /correct.*100\s*%/i : /wrong.*0\s*%/i);
    await partial.locator('.math-saved-result').waitFor();
    assert.equal(await partial.locator(".math-saved-result").getAttribute("data-outdated"),"false");
    assert.match(await partial.locator('.math-saved-result').innerText(),/50\s*%/);
    assert.equal(await partial.locator('.math-input').first().inputValue(),'4');
    assert.equal(await partial.locator('.math-input').last().inputValue(),'');
    // Neither Python answer differs from its starter. Both were checked,
    // and their marks must survive before any interpreter can start.
    for(const cell of [python,state]){
      const saved=cell.locator('.py-exercise-saved-result');
      await saved.waitFor();
      assert.doesNotMatch(await saved.innerText(),/outdated/i);
      assert.match(await saved.innerText(),/correct.*100\s*%/i);
    }
    await math.locator('.math-input').fill('4');
    await math.locator('.math-check-btn').click();
    await math.locator('.math-fb-err').waitFor();
    await python.locator('.py-exercise-check').click();
    await python.locator('.py-exercise-error').waitFor();
    await page.evaluate(()=>{window.workersAvailable=true;});
    await math.locator('.math-check-btn').click();
    await math.locator('.math-fb-ok').waitFor({timeout:180000});
    assert.ok(await retry.isVisible());
    assert.ok(await python.locator('.py-exercise-error').isVisible());
    await check(python,'python-proof');
    assert.ok(await retry.isVisible());
    assert.equal(await page.evaluate(()=>!!globalThis.mainPyodide),false);
    const beforeRetry=await page.evaluate(()=>__p13Results.length);
    await retry.focus();
    await page.keyboard.press('Enter');
    await page.waitForFunction(()=>globalThis.qpyodideCellsReady===true,null,{timeout:180000});
    assert.equal(await page.evaluate(()=>__p13Results.length),beforeRetry,'notebook Retry never replays a grade');
    assert.ok(await math.locator('.math-fb-ok').isVisible());
    assert.ok(await python.locator('.py-exercise-all-passed').isVisible());
    // Losing a package download must not give correct work a zero. Retry
    // the same answer twice and count only requests for the recovered wheel.
    const numpyRequests=()=>downloads.filter(url=>/\/numpy-[^/]+\.whl(?:[?]|$)/i.test(url)).length;
    const beforeFailure=numpyRequests();
    await page.evaluate(()=>{
      const code=monaco.editor.getModels().find(model=>model.getValue().includes('csv.field_size_limit(8)'));
      if(!code)throw Error('The Python state exercise has no editor');
      code.setValue('import numpy\n'+code.getValue());
    });
    server.numpyUnavailable=true;
    try{
      await state.locator('.py-exercise-check').click();
      await state.locator('.py-exercise-error').waitFor({timeout:180000});
      assert.ok(numpyRequests()>beforeFailure);
      assert.equal(await page.evaluate(()=>__p13Results.length),beforeRetry,'a failed package download is not a grade');
    }finally{server.numpyUnavailable=false;}
    const failedRequests=numpyRequests();
    await check(state,'python-state');
    await check(state,'python-state');
    assert.equal(numpyRequests(),failedRequests+1,'successful retries share the downloaded package');
    assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
    report.push({isolated,restoredPartial:true,restoredStarter:true,workerCount:completedWorkers,verdictsBeforeStop:count+1,verdictsAfterStop:afterStop,independentRetries:true,packageRetry:true,restoredAnswer:lastAnswer,workersAfterRound:remaining,checkTimings:timings,ok:true});
  }finally{await context.close();await new Promise(resolve=>server.close(resolve));}
 }
}finally{fs.writeFileSync(process.env.P13_MIXED_REPORT||'/tmp/p13-shared-worker.json',JSON.stringify({browser:browser.version(),results:report},null,2)+'\n');await browser.close();}
