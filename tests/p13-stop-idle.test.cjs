// The threshold logic of the WebKit Stop check: a core that stays busy for more than eight seconds after the new worker is ready fails.
const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');

// Readings in cores, one per window; each window lasts `window` ms and the first starts when the new worker is ready.
function samples(readings,window=1100) {
  return readings.map((cores,index)=>({startMs:index*window,endMs:(index+1)*window,cores}));
}
// What the check does: read a window, judge, stop as soon as the verdict is not "waiting".
function run(readings,limits,window) {
  const all=samples(readings,window);
  for(let count=1;count<=all.length;count++) {
    const result=judge(all.slice(0,count),limits);
    if(result.verdict!=='waiting')return {...result,reads:count};
  }
  return {verdict:'waiting',reads:all.length};
}
let judge,LIMITS,limitsFromEnv,limitsForProgram,PROGRAM_LIMITS;
test.before(async()=>{({judge,LIMITS,limitsFromEnv,limitsForProgram,PROGRAM_LIMITS}=await import('../tools/p13-stop-idle.mjs'));});

test('a browser that is quiet from the first window is idle with no busy time',()=>{
  assert.deepEqual(run([0.02,0.01,0],LIMITS),{verdict:'idle',busyMs:0,warn:false,reads:3});
});

test('the restarted worker\'s warm-up passes: four busy windows, then quiet (the macOS CI run of the numpy loop)',()=>{
  const result=run([0.99,0.99,1,0.47,0,0.01,0.02],LIMITS);
  assert.equal(result.verdict,'idle');
  assert.equal(result.busyMs,4400);
  assert.equal(result.warn,false,'within the warning limit');
});

test('a slow first restart passes with a warning: five busy windows (about 5.5 s) before the quiet run',()=>{
  const result=run([1,1,1,1,1,0,0,0],LIMITS);
  assert.equal(result.verdict,'idle');
  assert.equal(result.busyMs,5500);
  assert.equal(result.warn,true,'above the warning limit, below the failure limit');
});

test('the warm-up is the only Stop that is not measured against the limit, and it is still judged idle',()=>{
  const source=fs.readFileSync(path.join(__dirname,'../tools/p13-webkit-stop.mjs'),'utf8');
  assert.match(source,/for\(let index=-1;index<stops;index\+\+\)/,'one warm-up Run and Stop before the numbered ones');
  assert.match(source,/const rules=warmUp\?baselineLimits:limitsForProgram/);
  assert.match(source,/settle\(rules\)/);
  assert.match(source,/if\(warmUp\)report\.warmUp=entry;else report\.stops\.push\(entry\)/,'the warm-up is not one of the measured Stops');
  assert.match(source,/assert\.ok\(baseline\.idle/);
});

test('a core that stays busy for more than eight seconds after the new worker is ready fails',()=>{
  const result=run(Array(12).fill(1).concat([0,0,0]),LIMITS);
  assert.equal(result.verdict,'too-busy');
  assert.equal(result.reads,8,'it fails at the window that passes the limit, without waiting for the rest');
  assert.ok(result.busyMs>LIMITS.BUSY_AFTER_READY_MAX_MS);
});

test('a worker that WebKit keeps running for 89 seconds after every Stop does not pass',()=>{
  const busy=Array(80).fill(1);
  assert.equal(run([...busy,0,0,0],LIMITS,1110).verdict,'too-busy');
  assert.equal(run(busy,LIMITS,1110).verdict,'too-busy');
});

test('a quiet window between busy ones is not idle: the quiet run must be unbroken',()=>{
  assert.equal(judge(samples([1,0,1,0,0]),LIMITS).verdict,'waiting');
  assert.equal(run([1,0,1,0,0,0],LIMITS).verdict,'idle');
  assert.equal(run([1,0,1,0,0,0],LIMITS).busyMs,3300,'the busy time ends with the last busy window');
});

test('the time counts from the moment the new worker is ready, so a slow restart changes nothing',()=>{
  // The windows are the same however long the restart took before them: the samples carry no restart time.
  assert.equal(run([0.9,0.9,0.9,0,0,0],LIMITS,1100).verdict,'idle');
  // A slow meter (windows of 2.4 s) that sees three busy windows is within the limit; four are not.
  assert.equal(run([0.9,0.9,0.9,0,0,0],LIMITS,2400).verdict,'idle');
  assert.equal(run([0.9,0.9,0.9,0.9,0,0,0],LIMITS,2400).verdict,'too-busy');
});

test('a reading at the idle limit is quiet and one above it is busy',()=>{
  assert.equal(run([LIMITS.IDLE_MAX,LIMITS.IDLE_MAX,LIMITS.IDLE_MAX],LIMITS).verdict,'idle');
  assert.equal(judge(samples([LIMITS.IDLE_MAX+0.01,0,0]),LIMITS).verdict,'waiting');
});

test('the limits can be raised for a slow runner, and a typo cannot switch the check off',()=>{
  assert.equal(limitsFromEnv({}).BUSY_AFTER_READY_MAX_MS,8000);
  assert.equal(limitsFromEnv({}).BUSY_AFTER_READY_WARN_MS,5000);
  assert.equal(limitsFromEnv({P13_STOP_BUSY_MAX_MS:'12000'}).BUSY_AFTER_READY_MAX_MS,12000);
  assert.equal(run(Array(10).fill(1).concat([0,0,0]),limitsFromEnv({P13_STOP_BUSY_MAX_MS:'12000'})).verdict,'idle');
  for(const bad of ['0','-1','5s','1e9',' 5000','5000.5'])assert.throws(()=>limitsFromEnv({P13_STOP_BUSY_MAX_MS:bad}),/positive whole number|not be above/,bad);
  assert.throws(()=>limitsFromEnv({P13_STOP_BUSY_WARN_MS:'9000'}),/above P13_STOP_BUSY_MAX_MS/);
  assert.equal(limitsFromEnv({P13_STOP_BUSY_MAX_MS:'30000'}).BUSY_AFTER_READY_MAX_MS,30000,'the cap itself is allowed');
  assert.throws(()=>limitsFromEnv({P13_STOP_BUSY_MAX_MS:'30001'}),/must not be above 30000/);
  assert.throws(()=>limitsFromEnv({P13_STOP_BUSY_MAX_MS:'90000',P13_STOP_BUSY_WARN_MS:'90000'}),/must not be above 30000/);
});

test('the Stop check uses this logic and no longer waits 90 seconds for a busy core',()=>{
  const source=fs.readFileSync(path.join(__dirname,'../tools/p13-webkit-stop.mjs'),'utf8');
  assert.match(source,/from '\.\/p13-stop-idle\.mjs'/);
  assert.match(source,/judge\(samples,rules\)/);
  assert.doesNotMatch(source,/IDLE_WITHIN_MS|IDLE_WARN_MS/);
  // Only the baseline of the freshly loaded page may wait that long.
  for(const line of source.split('\n').filter(line=>/90000/.test(line)))assert.match(line,/GIVE_UP_MS=90000|baselineLimits=/,line);
  assert.match(source,/const baseline=await settle\(baselineLimits\)/);
  assert.match(source,/entry\.busyAfterReadyMs=idle\.busyMs/);
});

test('each program has its own limit: 8 s, and 20 s only for the one long numpy call',()=>{
  for(const name of ['numpy loop','catches KeyboardInterrupt','while True: pass']) {
    assert.equal(limitsForProgram(name).BUSY_AFTER_READY_MAX_MS,8000,name);
    assert.equal(limitsForProgram(name).BUSY_AFTER_READY_WARN_MS,5000,name);
  }
  const long=limitsForProgram('one long numpy call');
  assert.equal(long.BUSY_AFTER_READY_MAX_MS,20000);
  assert.equal(long.BUSY_AFTER_READY_WARN_MS,8000);
  assert.deepEqual(Object.keys(PROGRAM_LIMITS),['one long numpy call'],'no other program gets a higher limit');
  // The same 12 s of busy time passes for the long call and fails for the others.
  const busy=[...Array(11).fill(1),0,0,0];
  assert.equal(run(busy,limitsForProgram('one long numpy call')).verdict,'idle');
  assert.equal(run(busy,limitsForProgram('numpy loop')).verdict,'too-busy');
  assert.equal(run(busy,limitsForProgram('while True: pass')).verdict,'too-busy');
  // 21 s fails even for the long call.
  assert.equal(run([...Array(20).fill(1),0,0,0],limitsForProgram('one long numpy call')).verdict,'too-busy');
});

test('the environment overrides apply to every program and stay capped at 30 s',()=>{
  assert.equal(limitsForProgram('numpy loop',{P13_STOP_BUSY_MAX_MS:'12000'}).BUSY_AFTER_READY_MAX_MS,12000);
  assert.throws(()=>limitsForProgram('one long numpy call',{P13_STOP_BUSY_MAX_MS:'31000'}),/must not be above 30000/);
});

test('the Stop check runs the programs with their own limits, a numpy loop of short calls, one long call, and logs every measured time',()=>{
  const source=fs.readFileSync(path.join(__dirname,'../tools/p13-webkit-stop.mjs'),'utf8');
  assert.match(source,/limitsForProgram\(program\.name,process\.env\)/);
  assert.match(source,/name:'one long numpy call'.*rand\(700,700\)/);
  assert.match(source,/name:'numpy loop'.*rand\(400,400\)/,'the loop that measures the Stop uses short calls');
  assert.match(source,/for\(const x of report\.stops\)console\.log\(`Stop \$\{x\.stop\}/,'every Stop logs its measured time');
  assert.match(source,/can only take effect when that call ends/);
  const doc=fs.readFileSync(path.join(__dirname,'../docs/exam-seb.md'),'utf8').replace(/\s+/g,' ');
  assert.match(doc,/can only take effect when that call ends/);
  assert.match(doc,/4 to 17 seconds/);
});
