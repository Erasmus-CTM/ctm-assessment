// The CPU meter of the WebKit Stop check sees a spinning process and a sleeping one.
const test=require('node:test'),assert=require('node:assert/strict');
const {spawn}=require('node:child_process');

function child(source) {
  return spawn(process.execPath,['-e',source],{stdio:'ignore'});
}

test('CPU times of ps parse on macOS and Linux',async()=>{
  const {parseCpuTime}=await import('../tools/p13-cpu.mjs');
  assert.equal(parseCpuTime('0:01.50'),1.5);
  assert.equal(parseCpuTime('1:02:03'),3723);
  assert.equal(parseCpuTime('00:00:07'),7);
  assert.equal(parseCpuTime('2-00:00:01'),172801);
  assert.throws(()=>parseCpuTime('abc'));
});

test('the meter reads about one core for a spinning process and about none for a sleeping one',async()=>{
  const {createMeter}=await import('../tools/p13-cpu.mjs');
  const spinning=child('for(;;){}'),sleeping=child('setInterval(()=>{},1000)');
  try {
    await new Promise(resolve=>setTimeout(resolve,500));
    // Match each child by its command line, not by name: one meter per child.
    const spin=createMeter({pattern:/for\(;;\)\{\}/}),sleep=createMeter({pattern:/setInterval\(\(\)=>\{\},1000\)/});
    assert.equal(spin.processCount(),1);assert.equal(sleep.processCount(),1);
    const [busy,idle]=await Promise.all([spin.read(1500),sleep.read(1500)]);
    assert.ok(busy>0.6,'spinning process: '+busy);
    assert.ok(idle<0.35,'sleeping process: '+idle);
    // The host-wide fallback sees the spinning process as well.
    const host=createMeter();host.useHost();
    assert.ok(await host.read(1500)>0.6);
  } finally {spinning.kill('SIGKILL');sleeping.kill('SIGKILL');}
});

test('a meter that finds no process reads zero, never a spurious load',async()=>{
  const {createMeter}=await import('../tools/p13-cpu.mjs');
  const meter=createMeter({pattern:/no-such-browser-process-xyz/});
  assert.equal(meter.processCount(),0);
  assert.equal(await meter.read(200),0);
});
