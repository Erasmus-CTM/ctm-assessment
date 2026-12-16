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
// and the restart, it must read at most IDLE_MAX cores in IDLE_WINDOWS consecutive windows, and the next
// Run must work. A stray worker shows as a core that stays busy. The time counted is the time from the moment the
// new worker is ready (and idle) to the start of those quiet windows, and it must stay within a few seconds
// (tools/p13-stop-idle.mjs, BUSY_AFTER_READY_MAX_MS, 8 s; 20 s for the numpy loop of longer calls). The restarted worker's own
// start-up is not counted: it falls before "ready" and is logged as restartMs. One Run and Stop before the numbered ones is a
// warm-up, logged as Stop 0; it is judged with the limits of its program like the others.
// After a Stop the old worker notices only at Python's next interrupt check, in a numpy loop once in about 50 calls, so the time
// it runs on grows with the length of each call (about 50 times the length of one call). The 'numpy loop' program uses short calls, so it
// measures the Stop mechanism; 'numpy loop of longer calls' shows the run-on and has its own limit.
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
import {judge,limitsFromEnv,limitsForProgram} from './p13-stop-idle.mjs';

const BUSY_MIN=0.6, RUN_AFTER_STOP_MS=30000, GIVE_UP_MS=90000;
const limits=limitsFromEnv(process.env);
// The page that has just loaded is not a Stop: its own start-up may keep a core busy for longer, so the baseline is only waited for.
const baselineLimits={...limits,BUSY_AFTER_READY_MAX_MS:90000,BUSY_AFTER_READY_WARN_MS:90000};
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
  {name:'numpy loop',code:'import numpy as np\na=np.random.rand(400,400)\nprint("P13_STOP_STARTED",flush=True)\nwhile True:\n    a@a'},
  {name:'catches KeyboardInterrupt',code:'print("P13_STOP_STARTED",flush=True)\nwhile True:\n    try:\n        while True: pass\n    except KeyboardInterrupt: pass'},
  {name:'while True: pass',code:'print("P13_STOP_STARTED",flush=True)\nwhile True: pass'},
  // Longer calls (a 500x500 product takes about 0.15 to 0.2 s on the CI runner): the old worker runs on for about 50 calls after a Stop, which was 3 to 4 s in the runs so far. This program has a higher limit (PROGRAM_LIMITS) because a slower runner or longer calls would stretch that time. An older, larger loop (700x700, about 0.35 s a call) ran on for 16 to 19 s.
  {name:'numpy loop of longer calls',code:'import numpy as np\na=np.random.rand(500,500)\nprint("P13_STOP_STARTED",flush=True)\nwhile True:\n    a@a'}
];

async function ready(page) {
  await page.waitForFunction(()=>globalThis.qpyodideCellsReady&&globalThis.qpyodideCellContainer?.cells[0]?.primaryUnit?.editor,null,{timeout});
  await control(page,'.qpyodide-button-run').first().waitFor();
}
async function finished(page,limit=timeout) {
  await page.waitForFunction(()=>globalThis.QP_L&&globalThis.qpyodideCellContainer?.cells[0]?.primaryUnit?.runButton.title===globalThis.QP_L.runTitle&&!globalThis.qpyodideCellContainer?.cells[0]?.primaryUnit?.runButton.disabled,null,{timeout:limit});
}
const code=(page,text)=>page.evaluate(text=>qpyodideCellContainer.cells[0].primaryUnit.editor.setValue(text),text);

// Idle: the CPU is quiet for IDLE_WINDOWS consecutive one-second windows, and the time from "the new worker is ready" (now) to
// the start of those windows is within BUSY_AFTER_READY_MAX_MS (a busy window past the limit fails the check at once). GIVE_UP_MS
// only ends the loop for the baseline, which is waited for and not limited to a few seconds.
async function settle(rules=limits) {
  const started=Date.now();const samples=[],readings=[];
  for(;;) {
    const startMs=Date.now()-started;
    const cores=await meter.read(1000);
    samples.push({startMs,endMs:Date.now()-started,cores});readings.push(Number(cores.toFixed(2)));
    const result=judge(samples,rules);
    if(result.verdict!=='waiting'||Date.now()-started>=GIVE_UP_MS)return {idle:result.verdict==='idle',tooBusy:result.verdict==='too-busy',busyMs:result.busyMs,warn:Boolean(result.warn),afterMs:Date.now()-started,lastCores:cores,readings};
  }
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
  const baseline=await settle(baselineLimits);
  report.baseline=baseline;
  assert.ok(baseline.idle,'the page is idle before the first program: '+JSON.stringify(baseline));

  // Index -1 is a warm-up, logged as Stop 0: one Run and Stop before the numbered ones. It is judged with the limits of its program
  // (only the baseline of the freshly loaded page gets the long wait). Its restart, the first of the page, can take longer on a cold
  // runner; that time is not counted.
  for(let index=-1;index<stops;index++) {
    const warmUp=index<0;
    const program=PROGRAMS[Math.max(index,0)%PROGRAMS.length],entry={stop:index+1,program:program.name};
    if(warmUp)report.warmUp=entry;else report.stops.push(entry);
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
    const rules=limitsForProgram(program.name,process.env);
    entry.limitMs=rules.BUSY_AFTER_READY_MAX_MS;entry.warnMs=rules.BUSY_AFTER_READY_WARN_MS;
    const idle=await settle(rules);
    entry.idle=idle.idle;entry.idleAfterMs=idle.afterMs;entry.busyAfterReadyMs=idle.busyMs;entry.idleReadings=idle.readings;entry.lastCores=Number(idle.lastCores.toFixed(2));
    if(!idle.idle) {
      entry.leak=idle.tooBusy?`a core stayed busy for more than ${rules.BUSY_AFTER_READY_MAX_MS} ms after the new worker was ready (readings ${JSON.stringify(idle.readings)})`
        :`CPU stays at ${idle.lastCores.toFixed(2)} cores ${idle.afterMs} ms after the restart`;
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
  // The busy time after the new worker was ready, per Stop, in the job summary; above the warning limit it is a warning, above the maximum a failure.
  const all=[report.warmUp,...report.stops].filter(Boolean);
  const rows=all.map(x=>`| ${x.stop} | ${x.program} | ${x.busyCores} | ${x.busyAfterReadyMs===undefined?'-':(x.busyAfterReadyMs/1000).toFixed(1)+' s'} | ${x.limitMs===undefined?'-':x.limitMs/1000+' s'} | ${x.nextRunMs===undefined?'-':x.nextRunMs+' ms'} |`);
  // The measured value of every Stop (Stop 0 is the warm-up), every time, so that the trend can be read from the logs.
  for(const x of all)console.log(`Stop ${x.stop} (${x.program}): busy ${x.busyAfterReadyMs} ms after the new worker was ready (warning above ${x.warnMs} ms, failure above ${x.limitMs} ms)`);
  for(const x of all)if(x.busyAfterReadyMs>x.warnMs)console.log(`::warning::Stop ${x.stop} (${x.program}): a core stayed busy for ${(x.busyAfterReadyMs/1000).toFixed(1)} s after the new worker was ready (warning above ${x.warnMs/1000} s, failure above ${x.limitMs/1000} s); readings ${JSON.stringify(x.idleReadings)}`);
  if(process.env.GITHUB_STEP_SUMMARY)try{fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY,`### WebKit Stop check\n\n| Stop | Program | Busy cores | Busy after ready | Limit | Next Run |\n|---|---|---|---|---|---|\n${rows.join('\n')}\n\n`);}catch{}
  await browser.close();
}
