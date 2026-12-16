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
// allowed 90 s, so a worker that ran on for 89 s after every Stop passed.) The restarted worker's own warm-up counts
// as busy time, and takes four to five and a half seconds on the macOS runner (a numpy loop; the first restart of a page is the
// slowest, so the check runs one Run and Stop first that it does not measure). The limit leaves room for that and for the
// whole-second windows of the meter, not for a zombie.
export const LIMITS = Object.freeze({
  IDLE_MAX: 0.35,
  IDLE_WINDOWS: 3,
  BUSY_AFTER_READY_MAX_MS: 8000,
  BUSY_AFTER_READY_WARN_MS: 5000,
});

// A Stop during one long C-level call (a big numpy matrix product that runs for seconds) can only take effect when that call
// ends: the old worker is not interrupted in the middle of it. In WebKit it can then keep a core busy for some seconds after the
// new worker is ready; on the macOS CI runner 4 to 17 s were observed. That is a property of the call, not of the Stop, so the
// program that is one long call has its own, higher limit. Every other program, including a numpy loop whose single calls are
// short, keeps the limit above.
export const PROGRAM_LIMITS = Object.freeze({
  'one long numpy call': Object.freeze({BUSY_AFTER_READY_MAX_MS: 20000, BUSY_AFTER_READY_WARN_MS: 8000}),
});

// The limits of the named program, with the environment overrides applied on top (they replace the limits of every program).
export function limitsForProgram(name, env = {}) {
  return limitsFromEnv(env, {...LIMITS, ...(PROGRAM_LIMITS[name] || {})});
}

// P13_STOP_BUSY_MAX_MS and P13_STOP_BUSY_WARN_MS raise the limits on a runner that is known to be slower. Only the milliseconds
// can be changed, a value that is not a positive whole number is an error, and nothing above ENV_CAP_MS (30 s) is accepted,
// so neither a typo nor a large number can switch the check off.
export const ENV_CAP_MS = 30000;
export function limitsFromEnv(env = {}, base = LIMITS) {
  const limits = {...base};
  for (const [name, key] of [['P13_STOP_BUSY_MAX_MS', 'BUSY_AFTER_READY_MAX_MS'], ['P13_STOP_BUSY_WARN_MS', 'BUSY_AFTER_READY_WARN_MS']]) {
    if (env[name] === undefined || env[name] === '') continue;
    if (!/^[1-9][0-9]*$/.test(String(env[name]))) throw new Error(`${name} must be a positive whole number of milliseconds, not "${env[name]}"`);
    if (Number(env[name]) > ENV_CAP_MS) throw new Error(`${name} must not be above ${ENV_CAP_MS} ms, not "${env[name]}"`);
    limits[key] = Number(env[name]);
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
