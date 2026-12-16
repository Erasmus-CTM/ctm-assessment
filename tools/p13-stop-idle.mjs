// The threshold logic of the WebKit Stop check (tools/p13-webkit-stop.mjs), kept apart so that Node tests can run it
// without a browser.
//
// After a Stop on the plain-LAN exam page the old worker is terminated and a new one starts. The check waits until the new
// worker is ready and then reads the browser's CPU in one-second windows. Every sample is {startMs, endMs, cores}, with the
// times counted from the moment the new worker was ready. That start point does not move with the speed of the runner: a slow
// restart makes the wait before it longer, not the time that counts here.
//
// The browser is idle after IDLE_WINDOWS consecutive windows at or below IDLE_MAX cores. The time from "the new worker is
// ready" to the start of that final quiet run is the time a core stayed busy. It must not be longer than
// BUSY_AFTER_READY_MAX_MS: a worker that WebKit keeps running after a Stop shows up as exactly that. (An earlier version
// allowed 90 s, so a worker that ran on for 89 s after every Stop passed.) The restarted worker's own start-up is not part of this
// time: the check waits until the new worker is ready and idle first, and that wait is reported as restartMs (4 to 5 s on the macOS
// runner). The limit leaves room for the whole-second windows of the meter and for a short run-on of the old worker, not for a zombie.
export const LIMITS = Object.freeze({
  IDLE_MAX: 0.35,
  IDLE_WINDOWS: 3,
  BUSY_AFTER_READY_MAX_MS: 8000,
  BUSY_AFTER_READY_WARN_MS: 5000,
});

// After a Stop the old worker is gone for the page, but WebKit can keep running it until Python looks at the interrupt buffer. Python
// looks only now and then (ctm-libs' worker: once in 50 checks of the interpreter), so in a loop of numpy calls that is about once
// every 50 calls. The time the old worker runs on is therefore about 50 times the length of one call. On the macOS CI runner, a loop
// of calls of about 0.35 s (700x700, an older and larger program than the current one) ran on for 16 to 19 s after about two in five later Stops;
// the current 500x500 loop (calls of about 0.15 to 0.2 s) runs on for about 3 to 4 s, and a loop of calls of about 0.1 s for at most about one second. A plain Python loop is ended within a second or two. So the program that loops over longer numpy calls has
// its own, higher limit; every other program keeps the general one.
export const PROGRAM_LIMITS = Object.freeze({
  'numpy loop of longer calls': Object.freeze({BUSY_AFTER_READY_MAX_MS: 20000, BUSY_AFTER_READY_WARN_MS: 8000}),
});

// The limits of the named program, with the environment overrides applied on top (they can only raise a limit).
export function limitsForProgram(name, env = {}) {
  return limitsFromEnv(env, {...LIMITS, ...(PROGRAM_LIMITS[name] || {})});
}

// P13_STOP_BUSY_MAX_MS and P13_STOP_BUSY_WARN_MS raise the limits on a runner that is known to be slower (a value below the
// limit of a program leaves that limit as it is). Only the milliseconds can be changed, a value that is not a positive whole number is an error, and nothing above ENV_CAP_MS (30 s) is accepted,
// so neither a typo nor a large number can switch the check off.
export const ENV_CAP_MS = 30000;
export function limitsFromEnv(env = {}, base = LIMITS) {
  const limits = {...base};
  for (const [name, key] of [['P13_STOP_BUSY_MAX_MS', 'BUSY_AFTER_READY_MAX_MS'], ['P13_STOP_BUSY_WARN_MS', 'BUSY_AFTER_READY_WARN_MS']]) {
    if (env[name] === undefined || env[name] === '') continue;
    if (!/^[1-9][0-9]*$/.test(String(env[name]))) throw new Error(`${name} must be a positive whole number of milliseconds, not "${env[name]}"`);
    if (Number(env[name]) > ENV_CAP_MS) throw new Error(`${name} must not be above ${ENV_CAP_MS} ms, not "${env[name]}"`);
    limits[key] = Math.max(limits[key], Number(env[name]));
  }
  if (limits.BUSY_AFTER_READY_WARN_MS > limits.BUSY_AFTER_READY_MAX_MS) throw new Error('P13_STOP_BUSY_WARN_MS is above P13_STOP_BUSY_MAX_MS');
  return limits;
}

// samples: the readings so far, oldest first. Returns
//   {verdict: 'idle', busyMs, warn}    the final quiet run is complete and the busy time is within the limit
//   {verdict: 'too-busy', busyMs}      a core was busy for longer than the limit: fail, no need to wait on
//   {verdict: 'waiting', busyMs}       neither yet: read another window
// busyMs is the time from "ready" to the end of the last busy window so far (to the start of the quiet run once idle).
export function judge(samples, limits = LIMITS) {
  let quiet = 0;
  for (let index = samples.length - 1; index >= 0 && samples[index].cores <= limits.IDLE_MAX; index--) quiet++;
  const last = samples.length - quiet - 1;
  const busyMs = last < 0 ? 0 : samples[last].endMs;
  if (busyMs > limits.BUSY_AFTER_READY_MAX_MS) return {verdict: 'too-busy', busyMs};
  if (quiet >= limits.IDLE_WINDOWS) return {verdict: 'idle', busyMs, warn: busyMs > limits.BUSY_AFTER_READY_WARN_MS};
  return {verdict: 'waiting', busyMs};
}
