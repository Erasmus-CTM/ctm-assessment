// The broad campaign is explicit; local source checks and main publication remain automatic.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const yaml = require('js-yaml');
const ROOT = path.resolve(__dirname, '..');
const PHRASE = 'broad testing campaign';
const load = name => yaml.load(fs.readFileSync(path.join(ROOT, '.github/workflows', name), 'utf8'));
const needs = job => Array.isArray(job.needs) ? job.needs : job.needs ? [job.needs] : [];
const manual = ['assets-board-inspection.yml', 'compare-assets-baseline.yml', 'measure-loading.yml',
  'offline-browser.yml', 'pyodide-cells-parity.yml', 'pyodide-parity.yml', 'quarto-versions.yml',
  'store-integration.yml'];
const mixed = {'assets.yml': ['official-metadata', 'archive-inspection', 'hook-provenance',
  'stdlib-availability', 'python-subset-candidate'], 'assets-board.yml': ['official-boards'],
  'assets-npm.yml': ['official-npm']};
function value(expression, context) {
  const source = expression.startsWith('${{') ? expression.slice(3, -2) : expression;
  return vm.runInNewContext(source, {cancelled: () => false, ...context});
}
function checkGuard(name) {
  const workflow = load(name), input = workflow.on.workflow_dispatch.inputs.confirmation;
  assert.equal(input.type, 'string', name);
  assert.equal(input.required, true, name);
  const guard = workflow.jobs.campaign;
  assert.deepEqual(guard.steps.map(step => step.uses).filter(Boolean), [], name + ': no checkout/download');
  assert.equal(guard.steps.length, 1, name);
  const step = guard.steps[0];
  assert.equal(step.env.CONFIRMATION, '${{ inputs.confirmation }}');
  // This exact quoted comparison precedes every broad job's dependency boundary.
  assert.ok(step.run.includes(`if [ "$CONFIRMATION" != '${PHRASE}' ]; then`), name);
  assert.ok(step.run.includes('exit 1'), name);
  assert.doesNotMatch(step.run, /checkout|curl|wget|npm|python|quarto|playwright/, name);
  return workflow;
}

test('every workflow is valid YAML with existing job dependencies', () => {
  for (const file of fs.readdirSync(path.join(ROOT, '.github/workflows')).filter(x => /\.ya?ml$/.test(x))) {
    const workflow = load(file);
    assert.ok(workflow.on && workflow.jobs, file);
    for (const [name, job] of Object.entries(workflow.jobs)) {
      for (const dependency of needs(job)) assert.ok(workflow.jobs[dependency], `${file}:${name} needs ${dependency}`);
    }
  }
});

test('broad-only workflows have no automatic triggers and fail an invalid confirmation cheaply', () => {
  for (const file of manual) {
    const workflow = checkGuard(file);
    assert.deepEqual(Object.keys(workflow.on), ['workflow_dispatch'], file);
    assert.equal(workflow.jobs.campaign.if, undefined, file);
    for (const [name, job] of Object.entries(workflow.jobs)) {
      if (name !== 'campaign') assert.ok(needs(job).includes('campaign'), `${file}:${name}`);
    }
  }
});

test('asset contracts remain automatic while all official/network jobs require confirmation', () => {
  for (const [file, broadJobs] of Object.entries(mixed)) {
    const workflow = checkGuard(file);
    assert.deepEqual(Object.keys(workflow.on).sort(), ['pull_request', 'push', 'workflow_dispatch']);
    assert.deepEqual(workflow.on.push.branches, ['main'], file + ': a branch push runs only through its pull request');
    assert.equal(workflow.jobs.campaign.if, "github.event_name == 'workflow_dispatch'");
    for (const name of broadJobs) assert.ok(needs(workflow.jobs[name]).includes('campaign'), file + ':' + name);
    for (const [name, job] of Object.entries(workflow.jobs)) {
      if (name !== 'campaign' && !broadJobs.includes(name)) assert.ok(!needs(job).includes('campaign'), file + ':' + name);
    }
  }
});

test('reusable course API bypass is explicit; an invalid direct manual run cannot reach comparison', () => {
  const workflow = checkGuard('compare-courses.yml');
  assert.deepEqual(Object.keys(workflow.on).sort(), ['workflow_call', 'workflow_dispatch']);
  assert.equal(workflow.on.workflow_call.inputs.confirmation, undefined);
  assert.equal(workflow.on.workflow_dispatch.inputs['tooling-ref'], undefined,
    'direct dispatch must not impersonate the reusable call discriminator');
  for (const name of ['tooling-ref', 'course', 'course-ref', 'base', 'head']) assert.equal(workflow.on.workflow_call.inputs[name].required, true, name);
  assert.ok(needs(workflow.jobs.courses).includes('campaign'));
  const evaluate = (tooling, result) => Boolean(value(workflow.jobs.courses.if, {
    inputs: {'tooling-ref': tooling}, needs: {campaign: {result}}
  }));
  assert.equal(evaluate('', 'failure'), false);
  assert.equal(evaluate('', 'success'), true);
  assert.equal(evaluate('1'.repeat(40), 'skipped'), true);
  assert.ok(needs(workflow.jobs.compare).includes('courses'));
  assert.ok(needs(workflow.jobs.browser).includes('courses'));
});

test('main still renders and publishes; only a confirmed manual build runs the broad test tail', () => {
  const workflow = checkGuard('examples-pages.yml');
  assert.ok(Object.hasOwn(workflow.on, 'pull_request'));
  assert.ok(workflow.on.push.branches.includes('main'));
  assert.equal(workflow.jobs.source.if, undefined);
  assert.deepEqual(needs(workflow.jobs.build), ['source', 'campaign']);
  const evaluate = (event, ref, result, source = 'success', repin = '') => Boolean(value(workflow.jobs.build.if, {
    github: {event_name: event, ref}, needs: {source: {result: source, outputs: {repin}}, campaign: {result}}
  }));
  assert.equal(evaluate('push', 'refs/heads/main', 'skipped'), true);
  assert.equal(evaluate('pull_request', 'refs/pull/1/merge', 'skipped'), false);
  // A pull request that re-pins the package builds it and runs every component's tests.
  assert.equal(evaluate('pull_request', 'refs/pull/1/merge', 'skipped', 'success', 'true'), true);
  assert.equal(evaluate('pull_request', 'refs/pull/1/merge', 'skipped', 'failure', 'true'), false);
  assert.equal(workflow.jobs.source.outputs.repin, '${{ steps.changes.outputs.repin }}');
  const changes = workflow.jobs.source.steps.find(step => step.id === 'changes');
  assert.equal(changes.if, "github.event_name == 'pull_request'");
  const changedPaths = /grep -qxE '([^']+)'/.exec(changes.run);
  assert.ok(changedPaths, 'extract the workflow’s whole-path pattern');
  const buildsPackage = new RegExp('^(?:' + changedPaths[1] + ')$');
  for (const file of ['integration/feedback/repos.json', 'scripts/setup-feedback-integration.py',
    'scripts/test-package.py', '_extensions/choice-exercise/question.lua', 'integration/feedback/choice.test.cjs',
    'tests/choice-render.test.cjs', 'examples/_choice.qmd', 'tests/order-render.test.cjs',
    'integration/feedback/order.test.cjs', 'tests/test_convert_quizdown.py']) assert.match(file, buildsPackage);
  assert.doesNotMatch('tests/test_convert_quizdownXpy', buildsPackage);
  assert.equal(evaluate('push', 'refs/heads/feature/test', 'skipped'), false);
  assert.equal(evaluate('workflow_dispatch', 'refs/heads/feature/test', 'failure'), false);
  assert.equal(evaluate('workflow_dispatch', 'refs/heads/feature/test', 'success'), true);
  assert.equal(evaluate('push', 'refs/heads/main', 'skipped', 'failure'), false);
  const build = workflow.jobs.build.steps;
  const render = build.find(step => step.name === 'Render and exercise the examples').run;
  assert.ok(render.includes('tests=(); [ "${{ github.event_name }}" = push ] || tests=(--test)'));
  assert.ok(render.includes('"${tests[@]}"'));
  for (const name of ['Install Chromium', 'Test all six integration tabs']) assert.equal(build.find(step => step.name === name).if, "github.event_name == 'workflow_dispatch'");
  // build needs the campaign job, which a push skips, and docs is skipped outside main: pages and deploy must not rely on the implicit success().
  const runs = (job, event, ref, results) => Boolean(value(workflow.jobs[job].if, {github: {event_name: event, ref}, needs: results}));
  const ok = {build: {result: 'success'}, docs: {result: 'success'}, pages: {result: 'success'}};
  assert.equal(runs('docs', 'push', 'refs/heads/main'), true);
  assert.equal(runs('docs', 'push', 'refs/heads/feature/test'), false);
  assert.equal(runs('docs', 'pull_request', 'refs/pull/1/merge'), false);
  assert.equal(runs('pages', 'push', 'refs/heads/main', ok), true);
  assert.equal(runs('deploy', 'push', 'refs/heads/main', ok), true);
  for (const job of ['pages', 'deploy']) {
    assert.equal(runs(job, 'push', 'refs/heads/main', {...ok, build: {result: 'failure'}, pages: {result: 'failure'}}), false, job + ': build failed');
    assert.equal(runs(job, 'push', 'refs/heads/main', {...ok, pages: {result: 'failure'}}), job === 'pages', job + ': the deploy needs the pages job; the pages job does not need the docs');
    assert.equal(runs(job, 'push', 'refs/heads/feature/test', ok), false, job + ': not main');
    assert.equal(runs(job, 'pull_request', 'refs/pull/1/merge', ok), false, job + ': a pull request publishes nothing');
    assert.equal(runs(job, 'workflow_dispatch', 'refs/heads/feature/test', ok), false, job + ': a run by hand on another branch');
  }
  assert.deepEqual(needs(workflow.jobs.pages).sort(), ['build', 'docs']);
  assert.equal(workflow.jobs.deploy.needs, 'pages');
  // The fast tier: every unit and source-contract test without Quarto, browser or download.
  assert.ok(workflow.jobs.source.steps.some(step => step.run === 'npm test'));
  assert.ok(workflow.jobs.source.steps.some(step => step.run === "python -m unittest discover -s tests -p 'test_*.py'"));
});

test('the package build checks the licence notices inside the built ZIP before it is uploaded', () => {
  const steps = load('examples-pages.yml').jobs.build.steps;
  const index = name => steps.findIndex(step => step.name === name);
  const check = steps[index('Check the licence notices inside the built package ZIP')];
  assert.ok(check, 'the notice check step');
  assert.equal(check.run, 'python tools/ci/check-distributed-notices.py .feedback-workspace/ctm-assessment.zip');
  assert.equal(check.if, undefined, 'it runs whenever the package is built');
  assert.ok(!check['continue-on-error'], 'a missing notice fails the build');
  assert.ok(index('Render and exercise the examples') < index(check.name), 'after the package build');
  const upload = steps.findIndex(step => step.with && step.with.name === 'ctm-assessment-package');
  assert.ok(index(check.name) < upload, 'before the package is uploaded');
  assert.ok(fs.existsSync(path.join(ROOT, 'tools/ci/check-distributed-notices.py')));
});

test('the examples site is published without the head check; it may lag behind the component heads between releases', () => {
  const workflow = load('examples-pages.yml');
  assert.ok(!JSON.stringify(workflow).includes('--require-heads'), 'no head check in the examples-site workflow');
  assert.ok(!JSON.stringify(workflow).includes('check-component-pins'));
  // The only gate on the heads is the release; the pins move when a component change matters and at each release (--update-pins).
  const gated = fs.readdirSync(path.join(ROOT, '.github/workflows')).filter(x => /\.ya?ml$/.test(x))
    .filter(x => fs.readFileSync(path.join(ROOT, '.github/workflows', x), 'utf8').split('\n').some(line => !/^\s*#/.test(line) && line.includes('--require-heads')));
  // The release stops a pin that is behind its head; the nightly run fails on one, so that the owner is told (no workflow moves the pins).
  assert.deepEqual(gated, ['release.yml', 'track-components.yml']);
  const names = workflow.jobs.build.steps.map(step => step.name);
  assert.ok(names.includes('Render and exercise the examples'), 'main still renders and publishes');
});

test('the nightly run fails when a pin is behind the head of its branch, in a job of its own', () => {
  const workflow = load('track-components.yml');
  assert.ok(['schedule'].every(name => workflow.on[name] !== undefined));
  const job = workflow.jobs.heads;
  assert.ok(job, 'a heads job');
  assert.equal(needs(job).length, 0, 'it needs no other job: a needs on follow-branches would skip it when that fails');
  assert.ok(!job.if, 'it runs every night, whatever the other job does');
  assert.ok(job['timeout-minutes'] <= 10);
  const check = job.steps.find(step => step.run === 'python3 tools/ci/check-component-pins.py --require-heads');
  assert.ok(check, 'the head check, failing on a pin behind its head');
  assert.ok(!check['continue-on-error'] && !check.if, 'its failure is not hidden');
  assert.ok(!job['continue-on-error']);
  assert.equal(check.env.GITHUB_TOKEN, '${{ github.token }}');
  // The warnings-only report of the other job stays; it is not the check.
  assert.ok(!JSON.stringify(workflow.jobs['follow-branches']).includes('--require-heads'));
});

test('a release stops before it is built or published when a shipped component is behind its head', () => {
  const steps = load('release.yml').jobs.release.steps;
  const gate = steps.find(step => step.run === 'python3 tools/ci/check-component-pins.py --require-heads');
  assert.ok(gate, 'release.yml runs the head check');
  assert.equal(gate.if, undefined, 'the head check is unconditional');
  assert.equal(gate['continue-on-error'], undefined, 'a failed head check stops the release');
  // The first step that runs anything of the repository's own, ahead of the release check, the build and the publication.
  const firstOwn = steps.findIndex(step => /release-check|setup-feedback-integration|gh release|npm /.test(String(step.run || '')));
  assert.ok(steps.indexOf(gate) < firstOwn);
  assert.equal(steps.filter(step => step.run !== undefined).indexOf(gate), 0, 'the first step that runs a command');
  // Nothing in the build job writes: the release is created by the small job that follows and uses only the uploaded files.
  assert.ok(!steps.some(step => /gh release create/.test(String(step.run || ''))));
  const publish = load('release.yml').jobs.publish;
  assert.equal(publish.needs, 'release');
  assert.ok(publish.steps.some(step => /gh release create/.test(String(step.run || ''))));
  assert.ok(!publish.steps.some(step => step.uses && String(step.uses).startsWith('actions/checkout')), 'the publish job runs nothing of the repository');
});

test('release actions and sources are immutable before packaging', () => {
  const workflow = load('release.yml');
  for (const [jobName, job] of Object.entries(workflow.jobs)) {
    for (const step of job.steps || []) {
      if (step.uses) assert.match(String(step.uses), /^[^@\s]+@[0-9a-f]{40}$/, `release.yml:${jobName} action is pinned`);
    }
  }
  const steps = workflow.jobs.release.steps;
  const checkout = steps.find(step => String(step.uses || '').startsWith('actions/checkout@'));
  assert.equal(checkout.with['persist-credentials'], false, 'the release checkout retains no write credential');
  const clean = steps.find(step => step.name === 'Dependency setup left the tagged source clean');
  const build = steps.find(step => step.name === 'Build and test the release from its pins');
  assert.ok(steps.indexOf(clean) < steps.indexOf(build), 'the source check precedes packaging');
  assert.match(clean.run, /git status --porcelain=v1 --untracked-files=all --ignored=matching/);
  assert.match(clean.run, /exit 1/);
});

test('a job that installs Chromium with Playwright runs on a pinned Ubuntu release', () => {
  // ubuntu-latest moved to a release Playwright 1.55 does not support: "Install Chromium" failed in every nightly run.
  for (const file of fs.readdirSync(path.join(ROOT, '.github/workflows')).filter(x => /\.ya?ml$/.test(x))) {
    for (const [name, job] of Object.entries(load(file).jobs)) {
      if (!(job.steps || []).some(step => /playwright install/.test(String(step.run || '')))) continue;
      assert.match(String(job['runs-on']), /^ubuntu-24\.04$|^\$\{\{ matrix\./, `${file} ${name} runs on ${job['runs-on']}`);
    }
  }
});

test('nightly branch-tip tracking runs without confirmation, warns only and never deploys', () => {
  const workflow = checkGuard('track-components.yml');
  assert.deepEqual(Object.keys(workflow.on).sort(), ['schedule', 'workflow_dispatch']);
  assert.equal(workflow.on.schedule.length, 1);
  assert.deepEqual(workflow.permissions, {contents: 'read'});
  assert.equal(workflow.jobs.campaign.if, "github.event_name == 'workflow_dispatch'");
  const job = workflow.jobs['follow-branches'];
  assert.ok(needs(job).includes('campaign'));
  const evaluate = (event, result) => Boolean(value(job.if, {github: {event_name: event}, needs: {campaign: {result}}}));
  assert.equal(evaluate('schedule', 'skipped'), true);
  assert.equal(evaluate('workflow_dispatch', 'failure'), false);
  assert.equal(evaluate('workflow_dispatch', 'success'), true);
  assert.equal(job['timeout-minutes'], 90);
  assert.ok(job.steps.some(step => step.run === 'python3 tools/ci/check-component-pins.py' && step.if === 'always()'), 'pin report, warnings only');
  // JSXGraph moves by hand after a review: the nightly run builds it at its pin, whatever its upstream tip is.
  const follow = job.steps.find(step => /--follow-branches/.test(String(step.run)));
  assert.ok(follow, 'the follow-branches step');
  assert.match(follow.run, /--keep-pins jsxgraph\b/);
  assert.equal((follow.run.match(/--keep-pins/g) || []).length, 1, 'the flag is given once');
  assert.doesNotMatch(follow.run, /--keep-pins[ =][^ ]*,/, 'only jsxgraph is kept');
  assert.ok(job.steps.every(step => !String(step.uses || '').includes('pages') && !String(step.run || '').includes('--strict')));
});

test('bounded default contracts remain automatic; dispatch refs and expected files stay explicit', () => {
  for (const file of ['assets-compose.yml', 'offline-server.yml', 'jsxgraph-renderer-calibration.yml']) {
    const on = load(file).on;
    assert.ok((Array.isArray(on) && on.includes('pull_request')) || Object.hasOwn(on, 'pull_request'), file);
    assert.ok(!Object.hasOwn(on, 'schedule'), file);
  }
  assert.equal(load('jsxgraph-renderer-calibration.yml').on.push, undefined);
  const baseline = load('compare-assets-baseline.yml');
  for (const name of ['examples', 'main-course', 'demo']) assert.equal(baseline.jobs[name].with['tooling-ref'], '${{ github.event.pull_request.head.sha || github.sha }}');
  const parity = load('pyodide-parity.yml');
  assert.ok(Object.hasOwn(parity.on.workflow_dispatch.inputs, 'base'));
  assert.ok(Object.hasOwn(parity.on.workflow_dispatch.inputs, 'expected'));
  assert.equal(parity.jobs.builds.if, "inputs.base != ''");
  const grade = parity.jobs.builds.steps.find(step => step.name === 'Grade every exercise of both builds under Pyodide 0.28.3');
  assert.equal(grade.env.EXPECTED, '${{ inputs.expected }}');
  assert.ok(grade.run.includes('[ ! -f "$EXPECTED" ]'));
});

test('the weekly campaign builds with every test and re-renders the demo site, warning only', () => {
  const workflow = checkGuard('weekly.yml');
  assert.deepEqual(Object.keys(workflow.on).sort(), ['schedule', 'workflow_dispatch']);
  assert.equal(workflow.on.schedule.length, 1);
  assert.match(workflow.on.schedule[0].cron, /^\S+ \S+ \* \* [0-6]$/, 'once a week');
  assert.deepEqual(workflow.permissions, {contents: 'read'});
  assert.equal(workflow.jobs.campaign.if, "github.event_name == 'workflow_dispatch'");
  for (const name of ['examples', 'demo']) {
    const job = workflow.jobs[name];
    assert.ok(needs(job).includes('campaign'), name);
    const evaluate = (event, result) => Boolean(value(job.if, {github: {event_name: event}, needs: {campaign: {result}}}));
    assert.equal(evaluate('schedule', 'skipped'), true, name);
    assert.equal(evaluate('workflow_dispatch', 'failure'), false, name);
    assert.equal(evaluate('workflow_dispatch', 'success'), true, name);
  }
  assert.ok(workflow.jobs.examples.steps.some(step => step.run === 'python scripts/setup-feedback-integration.py --test'));
  assert.equal(workflow.jobs.examples['timeout-minutes'], 90);
  assert.ok(workflow.jobs.examples.steps.some(step => step.run === 'npm run test:browser'));
  const demo = workflow.jobs.demo;
  assert.equal(demo.uses, './.github/workflows/compare-courses.yml');
  assert.deepEqual({course: demo.with.course, base: demo.with.base, head: demo.with.head, tooling: demo.with['tooling-ref']},
    {course: 'aacchhee/ctm-demo', base: 'pin', head: '${{ github.sha }}', tooling: '${{ github.sha }}'});
  assert.ok(!JSON.stringify(workflow).includes('pages'), 'never deploys');
});

test('the P13 lock stays a reviewed step: no workflow regenerates it on a schedule', () => {
  const dispatchOnly = load('p13-lock-review.yml');
  assert.ok(dispatchOnly.on.workflow_dispatch !== undefined);
  // No workflow that starts on a schedule or a push touches the lock.
  for (const file of workflowFiles()) {
    if (file === 'p13-lock-review.yml') continue;
    const workflow = load(file);
    if (!triggers(workflow).some(name => ['schedule', 'push'].includes(name))) continue;
    assert.doesNotMatch(fs.readFileSync(path.join(ROOT, '.github/workflows', file), 'utf8').replace(/^\s*#.*$/gm, ''), /build-p13-assets/, file);
  }
});

test('the exam lock, receipts, pins and workflows have a code owner', () => {
  const lines = fs.readFileSync(path.join(ROOT, '.github/CODEOWNERS'), 'utf8').split('\n').filter(x => x.trim() && !x.startsWith('#'));
  // Which files are owned, by folder or by name, is checked in tests/codeowners.test.cjs; here the lines must name paths that exist.
  const owned = new Map(lines.map(line => { const [pattern, ...owners] = line.trim().split(/\s+/); return [pattern, owners]; }));
  for (const owners of owned.values()) assert.deepEqual(owners, ['@aacchhee']);
  for (const pattern of owned.keys()) if (!pattern.includes('*')) assert.ok(fs.existsSync(path.join(ROOT, pattern.slice(1))), pattern + ' exists');
  for (const file of ['p13-complete-assets.json', 'p13-assets-reviewed-digests.json', 'assets-complete-reviewed-digests.json']) {
    assert.ok(fs.existsSync(path.join(ROOT, 'integration', file)), file + ' exists');
  }
});

// Every workflow is read-only except the jobs named here, whatever starts it: a pull request, a push to any branch, a dispatch or the
// schedule all run the workflow file of the ref that started them, with the permissions that file declares.
const workflowFiles = () => fs.readdirSync(path.join(ROOT, '.github/workflows')).filter(x => /\.ya?ml$/.test(x));
const triggers = workflow => Object.keys(workflow.on || {});
const writes = permissions => typeof permissions === 'string' ? (permissions === 'write-all' ? ['write-all'] : []) : Object.entries(permissions || {}).filter(([, level]) => level === 'write').map(([name]) => name);
// The jobs that may write, with the scopes they may have. Each is small and uses only the files of an earlier read-only job, or main.
//   deploy: GitHub's Pages deploy action (the github-pages environment checks where it runs; the job itself runs only on main)
//   release / exam-site-zip-release publish: create the release and attach the ZIP, on a version tag only
const WRITERS = {
  'examples-pages.yml': {deploy: ['id-token', 'pages']},
  'release.yml': {publish: ['contents']},
  'exam-site-zip-release.yml': {'publish-release-zip': ['contents']},
};
// Only these start a workflow: a commit, a pull request, the clock, a person, or a call from another workflow. Every other event
// (pull_request_target, workflow_run, issue_comment, issues, reviews, ...) can run with the base token or on text a stranger wrote.
const ALLOWED_TRIGGERS = ['push', 'pull_request', 'schedule', 'workflow_dispatch', 'workflow_call'];

test('every workflow is read-only except the named deploy and publish jobs, and none uses a trigger that runs with the base token', () => {
  for (const file of workflowFiles()) {
    const workflow = load(file);
    for (const name of triggers(workflow)) assert.ok(ALLOWED_TRIGGERS.includes(name), file + ': the trigger ' + name + ' is not one of ' + ALLOWED_TRIGGERS.join(', '));
    // An explicit top-level permissions block in every file: without one the repository's default (possibly write) applies.
    assert.ok(workflow.permissions !== undefined && workflow.permissions !== null, file + ' has no top-level permissions');
    assert.ok(!/secrets:\s*inherit/.test(fs.readFileSync(path.join(ROOT, '.github/workflows', file), 'utf8')), file + ' passes every secret on with secrets: inherit');
    const named = WRITERS[file] || {};
    const top = writes(workflow.permissions);
    // No file asks for a write scope at the top; the jobs that write say so themselves.
    assert.deepEqual([...top].sort(), [], file + ': top-level permissions');
    for (const [name, job] of Object.entries(workflow.jobs)) {
      const allowed = named[name] || [];
      assert.deepEqual(writes(job.permissions).filter(scope => !allowed.includes(scope)), [], file + ': job ' + name);
    }
  }
  for (const [file, jobs] of Object.entries(WRITERS)) for (const name of Object.keys(jobs)) {
    const job = load(file).jobs[name];
    assert.ok(job, file + ' has the job ' + name);
    // A job that can write runs nothing that lives in the repository's workflow files or actions: no local action or workflow.
    assert.ok(!String(job.uses || '').startsWith('./'), file + ': ' + name + ' calls a local workflow');
    for (const step of job.steps || []) assert.ok(!String(step.uses || '').startsWith('./'), file + ': ' + name + ' uses a local action');
  }
});

test('the jobs that write run only for main or a version tag', () => {
  const only = (file, job) => String(load(file).jobs[job].if || '');
  assert.match(only('examples-pages.yml', 'deploy'), /github\.ref == 'refs\/heads\/main'/);
  assert.match(only('examples-pages.yml', 'deploy'), /github\.event_name != 'pull_request'/);
  assert.deepEqual(load('release.yml').on.push.tags, ['v*.*.*']);
  assert.deepEqual(triggers(load('release.yml')), ['push']);
  assert.deepEqual(triggers(load('exam-site-zip-release.yml')), ['push']);
  assert.match(only('exam-site-zip-release.yml', 'publish-release-zip'), /startsWith\(github\.ref, 'refs\/tags\/v'\)/);
  // The release job that builds and tests cannot write, and the one that writes runs nothing from the repository.
  assert.deepEqual(writes(load('release.yml').permissions), []);
  assert.deepEqual(writes(load('release.yml').jobs.release.permissions), []);
});

test('reusable workflows have read-only permissions in every job they run', () => {
  // The tag workflow calls the same read-only acceptance workflow as a manual exam build.
  for (const file of workflowFiles()) {
    const workflow = load(file);
    if (!triggers(workflow).includes('workflow_call')) continue;
    assert.deepEqual(writes(workflow.permissions), [], file);
    for (const [name, job] of Object.entries(workflow.jobs)) assert.deepEqual(writes(job.permissions), [], file + ': job ' + name);
  }
  const release = load('exam-site-zip-release.yml');
  assert.deepEqual(triggers(release), ['push']);
  assert.deepEqual(release.on.push.tags, ['v*.*.*']);
  assert.equal(release.jobs.zip.uses, './.github/workflows/exam-site-zip.yml');
  assert.deepEqual(writes(release.permissions), []);
  assert.deepEqual(writes(release.jobs.zip.permissions), []);
  assert.deepEqual(writes(release.jobs['publish-release-zip'].permissions), ['contents']);
  assert.ok(!release.jobs['publish-release-zip'].steps.some(step => /python3? [^-<]|node |npm |bash |\.\/|source /.test(String(step.run || '').replace(/python3 - "\$GITHUB_WORKSPACE\/docs\/exam-site-zip\.md" > README-IT\.txt <<'PY'[\s\S]*?\n\s*PY\n/, ''))), 'it runs no script of the repository');
  assert.match(release.jobs['publish-release-zip'].if, /startsWith\(github\.ref, 'refs\/tags\/v'\)/);
  assert.equal(release.jobs['publish-release-zip'].needs.includes('zip'), true);
  assert.ok(!triggers(load('exam-site-zip.yml')).includes('push'), 'the ZIP workflow no longer starts on a tag by itself');
});

test('the documentation workflow builds and tests, publishes nothing, and has read-only permissions everywhere', () => {
  const text = fs.readFileSync(path.join(ROOT, '.github/workflows/docs-draft.yml'), 'utf8');
  const workflow = load('docs-draft.yml');
  assert.deepEqual(workflow.permissions, {contents: 'read'});
  for (const [name, job] of Object.entries(workflow.jobs)) assert.equal(job.permissions, undefined, name + ' takes the read-only top-level permissions');
  assert.deepEqual(Object.keys(workflow.jobs).sort(), ['build', 'current-quarto', 'smoke']);
  assert.ok(!triggers(workflow).includes('push'), 'main builds the documentation through examples-pages.yml');
  assert.deepEqual(workflow.on.pull_request.types, ['opened', 'synchronize', 'reopened', 'labeled']);
  assert.ok(triggers(workflow).includes('schedule') && triggers(workflow).includes('workflow_call'));
  const code = text.replace(/^\s*#.*$/gm, '');
  assert.doesNotMatch(code, /git push|gh-pages|publish-pages|--remote|github\.token|GITHUB_TOKEN|GH_TOKEN|deployments|environment:|\bpreview\b/);
  assert.match(code, /build\.py --skip-install --profile draft/);
  // The test of the examples site's _filters/example-source.lua runs on every pull request, after Quarto is set up, and fails
  // instead of skipping when Quarto is missing.
  const steps = workflow.jobs.build.steps;
  const quarto = steps.findIndex(step => String(step.uses).startsWith('quarto-dev/quarto-actions/setup'));
  const filter = steps.findIndex(step => /-p 'test_example_source_filter\.py'/.test(String(step.run)));
  assert.ok(quarto >= 0 && filter > quarto, 'the filter test runs after Quarto is set up');
  assert.equal(steps[filter].if, undefined, 'the filter test runs in every build of the job');
  assert.equal(steps[filter].env.CTM_REQUIRE_QUARTO, '1');
});

test('the Pages deploy publishes the examples site, the documentation and its Maxima runtime in one artifact, from main', () => {
  const workflow = load('examples-pages.yml');
  assert.equal(workflow.jobs.docs.uses, './.github/workflows/docs-draft.yml');
  const pages = workflow.jobs.pages;
  assert.deepEqual(writes(pages.permissions), []);
  const downloads = pages.steps.filter(step => String(step.uses).startsWith('actions/download-artifact')).map(step => step.with.name).sort();
  assert.deepEqual(downloads, ['docs-maxima-runtime', 'docs-site', 'rendered-examples']);
  const withDocs = pages.steps.find(step => /--docs/.test(String(step.run))), alone = pages.steps.find(step => /tools\/ci\/assemble-pages\.py/.test(String(step.run)) && !/--docs/.test(String(step.run)));
  const assemble = withDocs.run;
  for (const option of ['--examples', '--docs', '--runtime', '--out']) assert.ok(assemble.includes(option), option);
  // The documentation goes in only when it built; without it the examples site is deployed alone.
  assert.equal(withDocs.if, "${{ needs.docs.result == 'success' }}");
  assert.equal(alone.if, "${{ needs.docs.result != 'success' }}");
  for (const step of pages.steps.filter(step => ['docs-site', 'docs-maxima-runtime'].includes(step.with && step.with.name))) assert.equal(step.if, "${{ needs.docs.result == 'success' }}");
  const uploads = pages.steps.filter(step => String(step.uses).startsWith('actions/upload-pages-artifact'));
  assert.equal(uploads.length, 1);
  assert.equal(uploads[0].with.path, '${{ runner.temp }}/pages');
  // A re-run of failed jobs uploads another artifact: it is named by the attempt, and the deploy names the same one.
  assert.equal(uploads[0].with.name, 'github-pages-${{ github.run_attempt }}');
  const deployStep = workflow.jobs.deploy.steps.find(step => String(step.uses).startsWith('actions/deploy-pages'));
  assert.equal(pages.outputs.site, uploads[0].with.name);
  assert.equal(deployStep.with.artifact_name, '${{ needs.pages.outputs.site }}');
  assert.ok(assemble.includes('--out "$RUNNER_TEMP/pages"'));
  assert.ok(!JSON.stringify(workflow.jobs.build).includes('upload-pages-artifact'), 'one Pages artifact, made by the pages job');
  // The docs-draft jobs that the call runs upload the two artifacts that the pages job downloads.
  const docs = load('docs-draft.yml').jobs.build.steps.filter(step => String(step.uses).startsWith('actions/upload-artifact')).map(step => step.with.name).sort();
  assert.deepEqual(docs, ['docs-maxima-runtime', 'docs-site']);
  assert.equal(workflow.jobs.deploy.environment.name, 'github-pages');
  assert.deepEqual(writes(workflow.jobs.deploy.permissions).sort(), ['id-token', 'pages']);
  assert.ok(!fs.existsSync(path.join(ROOT, 'robots.txt')), 'no robots.txt: the previews it hid are gone');
  // A failed documentation build does not stop the examples site: pages waits for build only, and a separate job fails the run.
  const evaluate = (job, results, event = 'push', ref = 'refs/heads/main') => Boolean(value(workflow.jobs[job].if, {github: {event_name: event, ref}, needs: results}));
  for (const docs of ['success', 'failure', 'skipped']) assert.equal(evaluate('pages', {build: {result: 'success'}, docs: {result: docs}}), true, 'docs ' + docs);
  assert.equal(evaluate('pages', {build: {result: 'failure'}, docs: {result: 'success'}}), false);
  assert.equal(evaluate('deploy', {pages: {result: 'success'}}), true);
  assert.deepEqual(needs(workflow.jobs.pages).sort(), ['build', 'docs']);
  assert.equal(workflow.jobs['docs-failed'].needs, 'docs');
  assert.equal(evaluate('docs-failed', {docs: {result: 'failure'}}), true);
  assert.equal(evaluate('docs-failed', {docs: {result: 'success'}}), false);
  assert.match(JSON.stringify(workflow.jobs['docs-failed'].steps), /exit 1/);
  // On main the documentation job runs only the build and its tests.
  assert.deepEqual(workflow.jobs.docs.with, {light: true});
  const lightSkipped = load('docs-draft.yml').jobs.build.steps.filter(step => step.if === '${{ !inputs.light }}').map(step => step.name.split(' (')[0]).sort();
  assert.deepEqual(lightSkipped, ['Internal links', 'Public text', 'Vale']);
});

test('nothing publishes a branch: no gh-pages publisher, check or setting is left', () => {
  for (const file of ['tools/ci/publish-pages.py', 'tools/ci/check-gh-pages.py', '.github/workflows/check-gh-pages.yml',
    'tests/test_publish_pages.py', 'tests/test_check_gh_pages.py']) assert.ok(!fs.existsSync(path.join(ROOT, file)), file);
  for (const file of workflowFiles()) {
    const code = fs.readFileSync(path.join(ROOT, '.github/workflows', file), 'utf8').replace(/^\s*#.*$/gm, '');
    assert.doesNotMatch(code, /gh-pages|CTM_PAGES_SOURCE|publish-pages|check-gh-pages|git push (?!origin "\$BRANCH")/, file);
  }
});

test('the exam ZIP runs on demand and its accepted artifact still needs every browser profile', () => {
  const workflow = load('exam-site-zip.yml');
  assert.deepEqual(triggers(workflow).sort(), ['workflow_call', 'workflow_dispatch']);
  assert.deepEqual(workflow.jobs['accepted-website'].needs, ['website', 'seb-engine-profile']);
  assert.equal(workflow.jobs['accepted-website'].if, undefined, 'use the default success requirement');
  const profiles = workflow.jobs['seb-engine-profile'];
  for (const job of [workflow.jobs.website, profiles]) {
    const checkout = job.steps.find(step => step.uses?.startsWith('actions/checkout@'));
    assert.equal(checkout.with.ref, '${{ github.sha }}');
  }
  assert.ok(profiles.strategy.matrix.include.some(profile => profile.engine === 'webkit'));
  assert.ok(profiles.steps.some(step => String(step.run || '').includes('node tools/p13-webkit-stop.mjs')));
});

test('the exam ZIP workflow tests the mixed-worker page in every fixture order', () => {
  const workflow = load('exam-site-zip.yml');
  const step = workflow.jobs.website.steps.find(step => step.name === 'Build and test concurrent IDE, Python and mathematics consumers');
  assert.ok(step, 'the mixed-worker step');
  const fixtures = fs.readdirSync(path.join(ROOT, 'integration')).filter(name => /^p13-worker/.test(name)).sort();
  assert.deepEqual(fixtures, ['p13-worker', 'p13-worker-maths-first', 'p13-worker-python-first']);
  const loop = step.run.match(/^for fixture in ([^;]+); do$/m);
  assert.ok(loop, 'the step loops over the fixtures');
  assert.deepEqual(loop[1].trim().split(/\s+/).sort(), fixtures, 'every fixture, and only those');
  const body = step.run.replace(/\\\n\s*/g, ' ');
  for (const needle of ['--path "integration/$fixture"', '--project "$RUNNER_TEMP/p13-mixed/$fixture"', '(cd "$RUNNER_TEMP/p13-mixed/$fixture" && quarto render --profile offline,exam)',
    'P13_MIXED_SITE="$RUNNER_TEMP/p13-mixed/$fixture/_site-exam"', 'P13_MIXED_REPORT="$RUNNER_TEMP/p13-shared-worker-$fixture.json" node tools/p13-shared-worker.mjs'])
    assert.ok(body.includes(needle), needle);
  assert.ok(!/P13_EXTRA_ROUNDS/.test(step.run), 'the default run; extra rounds are for a longer session by hand');
  const evidence = workflow.jobs.website.steps.find(step => step.name === 'Preserve acceptance evidence');
  assert.ok(evidence.with.path.includes('${{ runner.temp }}/p13-shared-worker-*.json'), 'every report is kept');
});

test('the exam ZIP builds pass the review refs on, and the guard keeps the locked application at its pins', () => {
  const {spawnSync} = require('node:child_process');
  const python = process.env.PYTHON || (process.platform === 'win32' ? 'python' : 'python3');
  const steps = load('exam-site-zip.yml').jobs.website.steps;
  const builds = steps.filter(step => /scripts\/build-course\.py/.test(String(step.run)));
  assert.equal(builds.length, 2, 'the offline IDE and the mixed-worker builds');
  for (const step of builds) {
    const calls = String(step.run).replace(/\\\n\s*/g, ' ').split('\n').filter(line => /scripts\/build-course\.py/.test(line));
    for (const call of calls) assert.ok(call.includes('--review-refs "$CTM_REVIEW_REFS"'), step.name + ': ' + call);
  }
  const index = name => steps.findIndex(step => step.name === name);
  const guard = steps[index('Keep the exam application at its pins')];
  assert.ok(guard, 'the guard step exists');
  assert.ok(index('Select reviewed component sources') < index(guard.name), 'after the refs are read');
  assert.ok(index(guard.name) < steps.indexOf(builds[0]), 'before the first build');
  const script = guard.run.split("<<'PYTHON'\n")[1].split('\nPYTHON')[0];
  const run = (refs, ref = 'refs/heads/review') => spawnSync(python, ['-'], {input: script, encoding: 'utf8',
    env: {...process.env, CTM_REVIEW_REFS: JSON.stringify(refs), GITHUB_REF: ref}});
  const sha = 'a'.repeat(40);
  assert.equal(run({}).status, 0);
  assert.equal(run({'math-exercise': sha, 'ctm-checkers': sha}).status, 0, 'other components may follow a review');
  for (const name of ['ctm-libs', 'pyodide-interaktiv']) {
    const result = run({[name]: sha, 'math-exercise': sha});
    assert.notEqual(result.status, 0, name);
    assert.match(result.stderr, new RegExp(name + '.*application_refs'));
  }
  // install-project.py refuses ctm-assessment in --review-refs; the guard says so before the first build.
  const own = run({'ctm-assessment': sha, 'math-exercise': sha});
  assert.notEqual(own.status, 0, 'ctm-assessment');
  assert.match(own.stderr, /names ctm-assessment: the exam site is built from this checkout/);
  assert.equal(run({}, 'refs/tags/v1.0.0').status, 0, 'a release builds from the pins');
  assert.notEqual(run({'math-exercise': sha}, 'refs/tags/v1.0.0').status, 0, 'a tagged commit cannot name review refs');
});

test('a pull request that changes the package build, the installer or the pins builds, installs and renders the package on Windows', () => {
  const {spawnSync} = require('node:child_process');
  const python = process.env.PYTHON || (process.platform === 'win32' ? 'python' : 'python3');
  const workflow = load('package-on-windows.yml');
  assert.deepEqual(triggers(workflow), ['pull_request', 'workflow_dispatch']);
  assert.deepEqual(workflow.permissions, {contents: 'read'});
  for (const file of ['integration/feedback/repos.json', 'integration/windows-course/**', '_extensions/ctm-assessment/**', '_extensions/choice-exercise/**',
    'scripts/setup-feedback-integration.py', 'scripts/test-package.py', 'scripts/install-project.py', '.github/workflows/package-on-windows.yml']) {
    assert.ok(workflow.on.pull_request.paths.includes(file), file);
  }
  assert.deepEqual(Object.keys(workflow.jobs), ['package']);
  const job = workflow.jobs.package;
  assert.equal(job['runs-on'], 'windows-latest');
  assert.equal(job.permissions, undefined, 'the read-only top-level permissions');
  assert.ok(!job.steps.some(step => /upload-artifact|upload-pages-artifact|deploy-pages/.test(String(step.uses || ''))), 'it uploads nothing');
  const quarto = job.steps.find(step => String(step.uses || '').startsWith('quarto-dev/quarto-actions/setup'));
  const required = JSON.parse(fs.readFileSync(path.join(ROOT, 'integration/feedback/repos.json'), 'utf8')).quarto;
  assert.equal(quarto.with.version, required, 'the Quarto version the package requires');
  const runs = job.steps.map(step => String(step.run || ''));
  const at = pattern => runs.findIndex(run => pattern.test(run));
  assert.ok(at(/python tools\/ci\/review-dependencies\.py/) >= 0, 'the review refs of a pull request');
  const build = at(/scripts\/setup-feedback-integration\.py .*--test-package/);
  const install = at(/scripts\/install-project\.py --project "\$RUNNER_TEMP\/windows-course"/);
  assert.ok(build >= 0 && install > build, 'the package test, then the course install');
  assert.match(runs[build], /--review-refs "\$CTM_REVIEW_REFS"/);
  assert.match(runs[install], /integration\/windows-course "\$RUNNER_TEMP\/windows-course"/);
  assert.match(runs[install], /--review-refs "\$CTM_REVIEW_REFS"/);
  assert.match(runs[install], /quarto render "\$RUNNER_TEMP\/windows-course"/);
  // The check of the rendered course, run here on a stand-in for it.
  const check = runs[at(/Installed and rendered on Windows/)];
  const script = check.split("<<'PY'\n")[1].split('\nPY')[0];
  const course = fs.mkdtempSync(path.join(require('node:os').tmpdir(), 'windows-course-'));
  try {
    const pins = JSON.parse(fs.readFileSync(path.join(ROOT, 'integration/feedback/repos.json'), 'utf8')).repositories;
    const record = {repositories: Object.fromEntries(Object.entries(pins).filter(([, spec]) => spec.commit).map(([name, spec]) => [name, {commit: spec.commit}]))};
    fs.mkdirSync(path.join(course, '.private-extensions'));
    fs.writeFileSync(path.join(course, '.private-extensions/resolved-repos.json'), JSON.stringify(record));
    fs.mkdirSync(path.join(course, '_site/pages'), {recursive: true});
    const page = (file, text) => fs.writeFileSync(path.join(course, '_site', file), text, 'utf8');
    page('index.html', '<title>Øvingskurs</title> ai-feedback-activity math-exercise-cell py-exercise-cell qpyodide-insertion-location-1 <iframe choice-exercise-cell');
    page('pages/uke1.html', '<title>Uke 1 – «Øving»</title> math-exercise-cell py-exercise-cell');
    const run = (refs = {}) => spawnSync(python, ['-', course], {input: script, cwd: ROOT, encoding: 'utf8', env: {...process.env, CTM_REVIEW_REFS: JSON.stringify(refs)}});
    let result = run();
    assert.equal(result.status, 0, result.stderr);
    result = run({'math-exercise': 'a'.repeat(40)});
    assert.notEqual(result.status, 0, 'a review ref that was not installed');
    page('pages/uke1.html', '<title>Uke 1 – «Øving»</title> math-exercise-cell');
    result = run();
    assert.notEqual(result.status, 0);
    assert.match(result.stderr, /pages\/uke1\.html: \['py-exercise-cell'\] missing/);
  } finally {
    fs.rmSync(course, {recursive: true, force: true});
  }
});

test('after a release tag, a read-only job checks the released ZIP against its SHA256SUMS with the commands of the exam guide', () => {
  const release = load('exam-site-zip-release.yml');
  const job = release.jobs['verify-release-zip'];
  assert.ok(job, 'the job exists');
  assert.match(String(job.if), /startsWith\(github\.ref, 'refs\/tags\/v'\)/);
  assert.deepEqual(needs(job), ['publish-release-zip'], 'after the upload');
  assert.deepEqual(writes(job.permissions), [], 'read-only');
  assert.deepEqual([...job.strategy.matrix.os].sort(), ['macos-latest', 'ubuntu-latest', 'windows-latest']);
  assert.ok(!job.steps.some(step => String(step.uses || '').startsWith('actions/checkout')), 'nothing of the repository runs');
  const run = job.steps.map(step => String(step.run || '')).join('\n');
  assert.match(run, /gh release download "\$TAG"/);
  assert.match(run, /cmp SHA256SUMS "\$RUNNER_TEMP\/accepted\/SHA256SUMS"/, 'the release serves the checksums of the accepted build');
  // The guide tells exam IT how to check the ZIP on each system; the job uses the same commands.
  const guide = fs.readFileSync(path.join(ROOT, 'docs/draft/exams/build-exam-site.qmd'), 'utf8');
  for (const command of ['sha256sum -c SHA256SUMS', 'shasum -a 256 -c SHA256SUMS', 'certutil -hashfile']) {
    assert.ok(run.includes(command), command);
    assert.ok(guide.includes(command), 'the guide names ' + command);
  }
});

test('the release check fails on a changed ZIP and on checksums of another build, on each system', {skip: process.platform === 'win32'}, () => {
  const {spawnSync} = require('node:child_process');
  const crypto = require('node:crypto');
  const os = require('node:os');
  const step = load('exam-site-zip-release.yml').jobs['verify-release-zip'].steps.find(item => item.run).run;
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'release-check-'));
  const sha = file => crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex');
  try {
    const served = path.join(root, 'served'), accepted = path.join(root, 'accepted'), bin = path.join(root, 'bin');
    for (const folder of [served, accepted, bin]) fs.mkdirSync(folder);
    const sums = () => ['python-offline-website.zip', 'exam-evidence.json'].map(name => sha(path.join(served, name)) + '  ' + name + '\n').join('');
    fs.writeFileSync(path.join(served, 'python-offline-website.zip'), crypto.randomBytes(4096));
    fs.writeFileSync(path.join(served, 'exam-evidence.json'), '{"files": {}}\n');
    fs.writeFileSync(path.join(served, 'SHA256SUMS'), sums());
    fs.copyFileSync(path.join(served, 'SHA256SUMS'), path.join(accepted, 'SHA256SUMS'));
    // Stand-ins: gh serves the release; certutil prints as Windows does (CRLF, upper case); shasum is sha256sum.
    const tool = (name, body) => fs.writeFileSync(path.join(bin, name), '#!/bin/bash\n' + body + '\n', {mode: 0o755});
    tool('gh', `cp "${served}"/* .`);
    tool('certutil', `h=$(sha256sum "$2" | cut -d' ' -f1 | tr 'a-f' 'A-F'); printf 'SHA256 hash of %s:\\r\\n%s\\r\\nCertUtil: -hashfile command completed successfully.\\r\\n' "$2" "$h"`);
    tool('shasum', 'shift 2; sha256sum "$@"');
    const check = system => {
      const work = fs.mkdtempSync(path.join(root, 'work-'));
      return spawnSync('bash', ['-c', step], {cwd: work, encoding: 'utf8', env: {...process.env, PATH: bin + path.delimiter + process.env.PATH,
        RUNNER_OS: system, RUNNER_TEMP: root, TAG: 'v1.0.0', GITHUB_REPOSITORY: 'owner/repo'}});
    };
    for (const system of ['Linux', 'macOS', 'Windows']) {
      const result = check(system);
      assert.equal(result.status, 0, system + ': ' + result.stdout + result.stderr);
    }
    const zip = path.join(served, 'python-offline-website.zip');
    const bytes = fs.readFileSync(zip);
    bytes[100] ^= 0xff;
    fs.writeFileSync(zip, bytes);
    for (const system of ['Linux', 'macOS', 'Windows']) assert.notEqual(check(system).status, 0, system + ': a changed ZIP');
    fs.writeFileSync(path.join(served, 'SHA256SUMS'), sums());
    for (const system of ['Linux', 'Windows']) assert.notEqual(check(system).status, 0, system + ': the checksums of another build');
  } finally {
    fs.rmSync(root, {recursive: true, force: true});
  }
});
