// Stop regression check for WebKit: after every Stop on the plain-LAN exam page (no cross-origin
// isolation, so every Stop is a hard restart of the worker), the browser's CPU returns to idle.
// Hypothesis behind it: WebKit may keep running the WebAssembly of a terminated worker, and ctm-libs'
// self-stop probe (runtime/pyodide-worker.js, "Stop probe") and interrupt buffer end it; a worker that
// kept running would show as a core that stays busy. Whether a build without the probe leaks has not
// been seen in this job (see the limit below). Python-level loops (tools/p13-seb-profile.mjs) cannot
// show a leak either way.
//
// Measurement: CPU time of the browser's processes before and after a one-second window
// (tools/p13-cpu.mjs: `ps`, so it works on macOS and Linux). If that meter does not see the spinning
// program the check fails: it does not fall back to whole-host CPU, which includes background load.
// It is a control as much as a measurement: while each program runs, the meter must read at least BUSY_MIN cores, otherwise the check would pass because it is blind. After a Stop
// and the restart, it must read at most IDLE_MAX cores in IDLE_WINDOWS consecutive windows within
// IDLE_WITHIN_MS (the restarted worker's own start-up is busy and is waited out first), and the next
// Run must work. A stray worker shows as a core that stays busy.
//
// Limit: this check shows that Stop works on the shipped build; it does not prove that it would catch
// the leak. A control run against a copy of the site with the self-stop probe patched out (both worker
// copies, three programs, a 700 x 700 numpy loop among them) never showed a leak in Playwright WebKit
// 26.0 on the GitHub macos-15 runner: the CPU returned to idle each time (perhaps because the interrupt
// buffer that ctm-libs sets, ctm-libs#60, already lets WebKit end the worker for these programs; not confirmed).
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import {webkit,chromium} from 'playwright';
import {control} from './p13-controls.mjs';
import {createMeter} from './p13-cpu.mjs';

const BUSY_MIN=0.6, IDLE_MAX=0.35, IDLE_WINDOWS=3, IDLE_WITHIN_MS=90000, IDLE_WARN_MS=30000, RUN_AFTER_STOP_MS=30000;
const engine=process.env.P13_BROWSER||'webkit';
const stops=Number(process.env.P13_STOPS||8);
const lan=Object.values(os.networkInterfaces()).flat().find(x=>x.family==='IPv4'&&!x.internal)?.address;
assert.ok(lan,'non-loopback LAN address required');
const ports=JSON.parse(process.env.P13_PORTS||'{"plain":8765}');
const prefix=process.env.P13_PATH_PREFIX||'/';
const timeout=180000;
const browser=await ({chromium,webkit}[engine]).launch({headless:true,
  ...(engine==='chromium'?{executablePath:process.env.P13_BROWSER_EXECUTABLE||undefined,args:['--no-sandbox','--no-proxy-server']}:
    {proxy:{server:'http://127.0.0.1:9',bypass:'127.0.0.1,'+lan}})});
const report={engine,version:browser.version(),stops:[],meter:null};
const meter=createMeter();

// (a) a warm C-heavy loop, (b) a loop that catches KeyboardInterrupt and goes on, (c) a plain spin.
const PROGRAMS=[
  {name:'numpy loop',code:'import numpy as np\na=np.random.rand(700,700)\nprint("P13_STOP_STARTED",flush=True)\nwhile True:\n    a@a'},
  {name:'catches KeyboardInterrupt',code:'print("P13_STOP_STARTED",flush=True)\nwhile True:\n    try:\n        while True: pass\n    except KeyboardInterrupt: pass'},
  {name:'while True: pass',code:'print("P13_STOP_STARTED",flush=True)\nwhile True: pass'}
];

async function ready(page) {
  await page.waitForFunction(()=>globalThis.qpyodideCellsReady&&globalThis.qpyodideCellContainer?.cells[0]?.primaryUnit?.editor,null,{timeout});
  await control(page,'.qpyodide-button-run').first().waitFor();
}
async function finished(page,limit=timeout) {
  await page.waitForFunction(()=>globalThis.QP_L&&globalThis.qpyodideCellContainer?.cells[0]?.primaryUnit?.runButton.title===globalThis.QP_L.runTitle&&!globalThis.qpyodideCellContainer?.cells[0]?.primaryUnit?.runButton.disabled,null,{timeout:limit});
}
const code=(page,text)=>page.evaluate(text=>qpyodideCellContainer.cells[0].primaryUnit.editor.setValue(text),text);

// Idle: IDLE_WINDOWS consecutive one-second windows at or below IDLE_MAX, within the limit.
async function settle() {
  const started=Date.now();let quiet=0,last=0;const readings=[];
  while(Date.now()-started<IDLE_WITHIN_MS) {
    last=await meter.read(1000);readings.push(Number(last.toFixed(2)));
    quiet=last<=IDLE_MAX?quiet+1:0;
    if(quiet>=IDLE_WINDOWS)return {idle:true,afterMs:Date.now()-started,lastCores:last,readings};
  }
  return {idle:false,afterMs:Date.now()-started,lastCores:last,readings};
}

try {
  const context=await browser.newContext({serviceWorkers:'block',acceptDownloads:false});
  const external=[];
  await context.route('**/*',route=>{
    const base=`http://${lan}:${ports.plain}`;
    if(new URL(route.request().url()).origin!==base){external.push(route.request().url());return route.abort();}
    return route.continue();
  });
  const page=await context.newPage();
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.goto(`http://${lan}:${ports.plain}${prefix}index.html`,{waitUntil:'commit'});
  await ready(page);
  assert.equal(await page.evaluate(()=>crossOriginIsolated),false,'plain LAN: no cross-origin isolation, every Stop is a hard restart');
  await code(page,'print("P13_STOP_BASE", 6*7)');
  await control(page,'.qpyodide-button-run').first().click();
  await page.waitForFunction(()=>document.querySelector('.qpyodide-output-code-area')?.textContent.includes('P13_STOP_BASE 42'),null,{timeout});
  await finished(page);
  const baseline=await settle();
  report.baseline=baseline;
  assert.ok(baseline.idle,'the page is idle before the first program: '+JSON.stringify(baseline));

  for(let index=0;index<stops;index++) {
    const program=PROGRAMS[index%PROGRAMS.length],entry={stop:index+1,program:program.name};
    report.stops.push(entry);
    await code(page,program.code);
    await control(page,'.qpyodide-button-run').first().click();
    await page.waitForFunction(()=>document.querySelector('.qpyodide-output-code-area')?.textContent.includes('P13_STOP_STARTED'),null,{timeout:60000});
    await page.waitForTimeout(1500);   // past the probe's 1 s start delay
    // The control: the meter must see the running program.
    let busy=await meter.read(1000);
    entry.busyCores=Number(busy.toFixed(2));entry.meter=meter.source;
    assert.ok(busy>=BUSY_MIN,`the CPU meter does not see "${program.name}" running (${busy.toFixed(2)} cores): the check would be blind`);
    // Stop (the run button), wait for the restarted worker, then for the CPU to settle.
    const stopped=Date.now();
    await control(page,'.qpyodide-button-run').first().click();
    await ready(page);await finished(page);
    entry.restartMs=Date.now()-stopped;
    const idle=await settle();
    entry.idle=idle.idle;entry.idleAfterMs=idle.afterMs;entry.idleReadings=idle.readings;entry.lastCores=Number(idle.lastCores.toFixed(2));
    if(!idle.idle) {
      entry.leak=`CPU stays at ${idle.lastCores.toFixed(2)} cores ${idle.afterMs} ms after the restart`;
      assert.fail(`After Stop ${index+1} ("${program.name}") the browser is still busy: ${entry.leak}`);
    }
    // The next Run works and starts at once.
    const next=Date.now();
    await code(page,`print("P13_STOP_NEXT",${index})`);
    await control(page,'.qpyodide-button-run').first().click();
    await page.waitForFunction(i=>document.querySelector('.qpyodide-output-code-area')?.textContent.includes('P13_STOP_NEXT '+i),index,{timeout:RUN_AFTER_STOP_MS});
    await finished(page,RUN_AFTER_STOP_MS);
    entry.nextRunMs=Date.now()-next;
  }
  assert.deepEqual(external,[],'no request left the site');
  assert.deepEqual(errors,[],'no page error');
  report.ok=true;
} finally {
  fs.writeFileSync(process.env.P13_REPORT||'/tmp/p13-webkit-stop.json',JSON.stringify(report,null,2)+'\n');
  console.log(JSON.stringify(report));
  // Idle time after each Stop in the job summary; a slow return to idle is a warning, not a failure.
  const rows=report.stops.map(x=>`| ${x.stop} | ${x.program} | ${x.busyCores} | ${x.idleAfterMs===undefined?'-':(x.idleAfterMs/1000).toFixed(1)+' s'} | ${x.nextRunMs===undefined?'-':x.nextRunMs+' ms'} |`);
  for(const x of report.stops)if(x.idleAfterMs>IDLE_WARN_MS)console.log(`::warning::Stop ${x.stop} (${x.program}): the CPU needed ${(x.idleAfterMs/1000).toFixed(1)} s to return to idle (above ${IDLE_WARN_MS/1000} s); readings ${JSON.stringify(x.idleReadings)}`);
  if(process.env.GITHUB_STEP_SUMMARY)try{fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY,`### WebKit Stop check\n\n| Stop | Program | Busy cores | Idle after | Next Run |\n|---|---|---|---|---|\n${rows.join('\n')}\n\n`);}catch{}
  await browser.close();
}
