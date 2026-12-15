// CPU meter for the WebKit Stop check (tools/p13-webkit-stop.mjs).
// A terminated worker that WebKit keeps running is a thread of the page's WebContent
// process burning one core, so the check reads the CPU time of the browser's processes
// (`ps`, the same on macOS and Linux) and, if the meter does not see a spinning program,
// of the whole host (os.cpus()). Values are cores: 1.0 is one core fully busy.
import {execFileSync} from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';

// "[[DD-]HH:]MM:SS[.cc]" (Linux: HH:MM:SS, macOS: M:SS.cc) to seconds.
export function parseCpuTime(text) {
  const [days,rest]=text.includes('-')?text.split('-'):['0',text];
  const parts=rest.split(':').map(Number);
  if(parts.some(Number.isNaN)||parts.length>3||!Number(days)&&Number.isNaN(Number(days)))throw new Error('Unreadable CPU time: '+text);
  return parts.reduce((total,part)=>total*60+part,0)+Number(days)*86400;
}

// Linux: `ps` counts whole seconds, /proc counts hundredths (CLK_TCK is 100 on the runners).
function linuxCpuTime(pid) {
  if(process.platform!=='linux')return null;
  try {
    const fields=fs.readFileSync(`/proc/${pid}/stat`,'utf8').replace(/^.*\) /,'').split(' ');
    return (Number(fields[11])+Number(fields[12]))/100;
  } catch {return null;}
}

// The processes of a Playwright WebKit (or the given pattern): {pid: cpu seconds}.
export const WEBKIT_PROCESSES=/ms-playwright|webkit-\d+[\\/]|MiniBrowser|WebKit\.(WebContent|Networking|GPU)|pw_run/i;
export function processTimes(pattern=WEBKIT_PROCESSES,ps=()=>execFileSync('ps',['-axo','pid=,time=,command='],{encoding:'utf8',maxBuffer:1<<26})) {
  const times={};
  for(const line of ps().split('\n')) {
    const found=/^\s*(\d+)\s+(\S+)\s+(.*)$/.exec(line);
    if(!found||found[1]==String(process.pid)||!pattern.test(found[3]))continue;
    try {times[found[1]]=linuxCpuTime(found[1])??parseCpuTime(found[2]);} catch {}
  }
  return times;
}
function hostBusySeconds() {
  return os.cpus().reduce((total,cpu)=>total+(cpu.times.user+cpu.times.nice+cpu.times.sys+cpu.times.irq)/1000,0);
}

// meter.read(ms): cores used over the next window by the browser's processes ('processes'),
// or by the whole host ('host') once meter.useHost() was called.
export function createMeter({pattern=WEBKIT_PROCESSES,ps,sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms))}={}) {
  let source='processes';
  return {
    get source() {return source;},
    useHost() {source='host';},
    async read(ms=1000) {
      const started=Date.now();
      if(source==='host') {
        const before=hostBusySeconds();await sleep(ms);
        return (hostBusySeconds()-before)/((Date.now()-started)/1000);
      }
      const before=processTimes(pattern,ps);await sleep(ms);const after=processTimes(pattern,ps);
      if(!Object.keys(after).length)return 0;
      let used=0;
      for(const [pid,seconds] of Object.entries(after))if(pid in before)used+=Math.max(0,seconds-before[pid]);
      return used/((Date.now()-started)/1000);
    },
    processCount() {return Object.keys(processTimes(pattern,ps)).length;}
  };
}
