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
  for (const file of ['repos\\.json', 'setup-feedback-integration\\.py']) assert.ok(changes.run.includes(file), file);
  assert.equal(evaluate('push', 'refs/heads/feature/test', 'skipped'), false);
  assert.equal(evaluate('workflow_dispatch', 'refs/heads/feature/test', 'failure'), false);
  assert.equal(evaluate('workflow_dispatch', 'refs/heads/feature/test', 'success'), true);
  assert.equal(evaluate('push', 'refs/heads/main', 'skipped', 'failure'), false);
  const build = workflow.jobs.build.steps;
  const render = build.find(step => step.name === 'Render and exercise the examples').run;
  assert.ok(render.includes('tests=(); [ "${{ github.event_name }}" = push ] || tests=(--test)'));
  assert.ok(render.includes('"${tests[@]}"'));
  for (const name of ['Install Chromium', 'Test all five integration tabs']) assert.equal(build.find(step => step.name === name).if, "github.event_name == 'workflow_dispatch'");
  // build needs the campaign job, which a push skips: deploy must not rely on the implicit success().
  const deploys = (event, ref, result, pagesSource) => Boolean(value(workflow.jobs.deploy.if, {
    github: {event_name: event, ref}, needs: {build: {result}}, vars: pagesSource ? {CTM_PAGES_SOURCE: pagesSource} : {}
  }));
  assert.equal(deploys('push', 'refs/heads/main', 'success'), true);
  // After the maintainer switches the Pages source to the gh-pages branch and sets CTM_PAGES_SOURCE, the Actions deploy stops.
  assert.equal(deploys('push', 'refs/heads/main', 'success', 'gh-pages'), false);
  assert.equal(deploys('push', 'refs/heads/main', 'success', 'actions'), true);
  assert.equal(deploys('push', 'refs/heads/main', 'failure'), false);
  assert.equal(deploys('push', 'refs/heads/feature/test', 'success'), false);
  assert.equal(deploys('pull_request', 'refs/pull/1/merge', 'success'), false);
  assert.equal(workflow.jobs.deploy.needs, 'build');
  // The fast tier: every unit and source-contract test without Quarto, browser or download.
  assert.ok(workflow.jobs.source.steps.some(step => step.run === 'npm test'));
  assert.ok(workflow.jobs.source.steps.some(step => step.run === "python -m unittest discover -s tests -p 'test_*.py'"));
});

test('the examples site is published without the head check; it may lag behind the component heads between releases', () => {
  const workflow = load('examples-pages.yml');
  assert.ok(!JSON.stringify(workflow).includes('--require-heads'), 'no head check in the examples-site workflow');
  assert.ok(!JSON.stringify(workflow).includes('check-component-pins'));
  // The only gate on the heads is the release; the pins are moved by a re-pin pull request (weekly-repin.yml, or --update-pins before a release).
  const gated = fs.readdirSync(path.join(ROOT, '.github/workflows')).filter(x => /\.ya?ml$/.test(x))
    .filter(x => fs.readFileSync(path.join(ROOT, '.github/workflows', x), 'utf8').split('\n').some(line => !/^\s*#/.test(line) && line.includes('--require-heads')));
  assert.deepEqual(gated, ['release.yml']);
  const names = workflow.jobs.build.steps.map(step => step.name);
  assert.ok(names.includes('Render and exercise the examples'), 'main still renders and publishes');
  assert.equal(workflow.jobs.deploy.needs, 'build');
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
  assert.ok(steps.indexOf(gate) < steps.findIndex(step => /gh release create/.test(String(step.run || ''))));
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
  assert.ok(job['timeout-minutes'] <= 40);
  assert.ok(job.steps.some(step => step.run === 'python3 tools/ci/check-component-pins.py' && step.if === 'always()'), 'pin report, warnings only');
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
  assert.ok(workflow.jobs.examples.steps.some(step => step.run === 'npm run test:browser'));
  const demo = workflow.jobs.demo;
  assert.equal(demo.uses, './.github/workflows/compare-courses.yml');
  assert.deepEqual({course: demo.with.course, base: demo.with.base, head: demo.with.head, tooling: demo.with['tooling-ref']},
    {course: 'aacchhee/ctm-demo', base: 'pin', head: '${{ github.sha }}', tooling: '${{ github.sha }}'});
  assert.ok(!JSON.stringify(workflow).includes('pages'), 'never deploys');
});

test('the weekly re-pin opens one pull request, never merges, and names the setting it needs', () => {
  const workflow = load('weekly-repin.yml');
  assert.deepEqual(Object.keys(workflow.on).sort(), ['schedule', 'workflow_dispatch']);
  assert.equal(workflow.on.schedule.length, 1);
  const [minute, hour, , , weekday] = workflow.on.schedule[0].cron.split(' ');
  assert.match(weekday, /^[0-6]$/, 'weekly');
  assert.match(minute, /^\d+$/);
  assert.ok(!(Number(hour) >= 6 && Number(hour) <= 9), 'not between 06 and 09 UTC');
  assert.deepEqual(workflow.permissions, {contents: 'write', 'pull-requests': 'write', actions: 'write'});
  const text = fs.readFileSync(path.join(ROOT, '.github/workflows/weekly-repin.yml'), 'utf8');
  assert.doesNotMatch(text.replace(/^\s*#.*$/gm, ''), /--auto|auto-merge|gh pr merge|\/merge|pages\b.*deploy/i);
  assert.doesNotMatch(text, /graphql/i);
  const steps = workflow.jobs.repin.steps;
  const move = steps.find(step => step.id === 'repin');
  assert.match(move.run, /^python3 tools\/ci\/weekly-repin\.py /);
  assert.equal(workflow.jobs.repin.env.BRANCH, 'bot/weekly-repin');
  assert.equal(workflow.jobs.repin.env.GH_TOKEN, '${{ github.token }}');
  for (const name of ['Commit on the re-pin branch and push it (no force)', 'Open or update the re-pin pull request']) {
    assert.equal(steps.find(step => step.name === name).if, "steps.repin.outputs.moved == 'true'", name);
  }
  assert.ok(steps.indexOf(move) < steps.findIndex(step => step.name === 'Commit on the re-pin branch and push it (no force)'));
  const commit = steps.find(step => step.name === 'Commit on the re-pin branch and push it (no force)').run;
  assert.match(commit, /git add integration\/feedback\/repos\.json\n/, 'only the pin file is added');
  const open = steps.find(step => step.name === 'Open or update the re-pin pull request').run;
  assert.match(open, /Allow GitHub Actions to create and approve pull requests/, 'the failure names the repository setting');
  assert.match(open, /exit 1/);
  assert.doesNotMatch(open, /gh pr |gh api graphql|gh repo edit|actions\/permissions/, 'REST only; settings are not changed');
});

test('the P13 lock stays a reviewed step: no workflow regenerates it on a schedule', () => {
  const dispatchOnly = load('p13-lock-review.yml');
  assert.ok(dispatchOnly.on.workflow_dispatch !== undefined);
  assert.doesNotMatch(fs.readFileSync(path.join(ROOT, '.github/workflows/weekly-repin.yml'), 'utf8').replace(/^\s*#.*$/gm, ''), /p13|build-p13-assets/);
});

test('the weekly re-pin never rewrites history: merge path, create path, normal push', () => {
  const text = fs.readFileSync(path.join(ROOT, '.github/workflows/weekly-repin.yml'), 'utf8');
  const code = text.replace(/^\s*#.*$/gm, '');
  assert.doesNotMatch(code, /--force|--force-with-lease|push\s+-f\b|push\s+\S*\s*\+|reset --hard|rebase|--amend/);
  const steps = load('weekly-repin.yml').jobs.repin.steps;
  const prepare = steps.find(step => /merge --no-edit origin\/main/.test(String(step.run))).run;
  // Existing branch: check it out, merge main with a normal merge commit, abort and fail with a message on a conflict.
  assert.match(prepare, /rev-parse --verify -q "refs\/remotes\/origin\/\$BRANCH"/);
  assert.match(prepare, /git checkout -B "\$BRANCH" "origin\/\$BRANCH"/);
  assert.match(prepare, /git merge --abort/);
  assert.match(prepare, /::error title=Cannot merge main into[^\n]*\n?[^\n]*exit 1/s);
  // Missing branch: created from main.
  assert.match(prepare, /else\s+git checkout -B "\$BRANCH" origin\/main/);
  assert.equal(steps.find(step => step.uses === 'actions/checkout@v7').with['fetch-depth'], 0, 'the remote branches are present');
  const push = steps.find(step => step.id === 'push').run;
  assert.match(push, /git push origin "\$BRANCH"/);
  assert.doesNotMatch(push, /git push [^\n]*(-f|--force)/);
  // The update runs on the branch after the merge, and the body is computed against main.
  const names = steps.map(step => step.name);
  assert.ok(names.findIndex(n => /merge main into it/.test(n)) < names.indexOf('Move the Erasmus-CTM pins to their branch heads'));
  assert.match(steps.find(step => step.id === 'repin').run, /--base "\$RUNNER_TEMP\/base-repos\.json"/);
});

test('the weekly re-pin dispatches the dispatchable pull-request workflows on the branch', () => {
  const steps = load('weekly-repin.yml').jobs.repin.steps;
  const dispatch = steps.find(step => /gh workflow run/.test(String(step.run)));
  assert.equal(dispatch.if, "steps.push.outputs.pushed == 'true'", 'only after a push');
  const listed = [...dispatch.run.matchAll(/\b([\w-]+\.yml)\b/g)].map(match => match[1]);
  assert.match(dispatch.run, /gh workflow run "\$workflow" --ref "\$BRANCH"/);
  assert.deepEqual(listed.sort(), ['assets-complete-candidate.yml', 'assets-compose.yml', 'exam-site-zip.yml', 'similar-problems.yml']);
  assert.ok(steps.indexOf(dispatch) > steps.findIndex(step => step.id === 'push'));
  for (const file of listed) {
    const workflow = load(file);
    // Dispatchable without a confirmation input, and it also runs on the pull request the dispatch stands in for.
    assert.ok(Object.hasOwn(workflow.on, 'workflow_dispatch'), file);
    assert.ok(!(workflow.on.workflow_dispatch || {}).inputs, `${file} needs no input`);
    assert.ok(Object.hasOwn(workflow.on, 'pull_request'), file);
    // The jobs do not branch on the event: a dispatch runs what the pull request runs.
    assert.doesNotMatch(JSON.stringify(workflow.jobs), /github\.event_name/, file);
  }
  // examples-pages.yml is dispatched only with the broad-campaign confirmation: the re-pin never supplies it.
  assert.ok(!listed.includes('examples-pages.yml'));
  assert.doesNotMatch(dispatch.run, /confirmation|broad testing campaign|-f |--field/);
  // A workflow that a dispatch starts without a confirmation is a workflow the owner has not guarded: none of the listed ones has an input.
  assert.equal(load('weekly-repin.yml').permissions.actions, 'write');
});

test('the weekly re-pin branch step: created from main, or main merged into the existing branch, conflicts fail', () => {
  const {spawnSync} = require('node:child_process');
  const os = require('node:os');
  const script = load('weekly-repin.yml').jobs.repin.steps.find(step => /merge --no-edit origin\/main/.test(String(step.run))).run;
  const sh = (cwd, command, env = {}) => spawnSync('bash', ['-ec', command], {cwd, encoding: 'utf8', env: {...process.env, GIT_CONFIG_GLOBAL: '/dev/null', ...env}});
  const setup = () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'repin-'));
    const run = (cwd, command) => { const r = sh(cwd, command); assert.equal(r.status, 0, r.stderr); return r.stdout.trim(); };
    run(dir, 'git init -q --bare remote.git && git init -q -b main work && cd work && git config user.email a@b && git config user.name a && mkdir -p integration/feedback && echo base > integration/feedback/repos.json && git add . && git commit -qm base && git remote add origin ../remote.git && git push -q origin main');
    return {dir, work: path.join(dir, 'work'), run, runner: fs.mkdtempSync(path.join(dir, 'runner-'))};
  };
  const step = ctx => sh(ctx.work, script, {BRANCH: 'bot/weekly-repin', RUNNER_TEMP: ctx.runner});
  // Create path: no remote branch.
  let ctx = setup();
  let result = step(ctx);
  assert.equal(result.status, 0, result.stderr);
  assert.equal(ctx.run(ctx.work, 'git rev-parse --abbrev-ref HEAD'), 'bot/weekly-repin');
  assert.equal(ctx.run(ctx.work, 'git rev-parse HEAD'), ctx.run(ctx.work, 'git rev-parse origin/main'));
  assert.equal(fs.readFileSync(path.join(ctx.runner, 'base-repos.json'), 'utf8').trim(), 'base');
  // Merge path: the remote branch holds a hand-pushed commit and main moved on; both survive, as a normal merge commit.
  ctx = setup();
  ctx.run(ctx.work, 'git checkout -q -b bot/weekly-repin && echo lock > lock.json && git add lock.json && git commit -qm lock && git push -q origin bot/weekly-repin && git checkout -q main && echo more > other.txt && git add other.txt && git commit -qm main-moved && git push -q origin main');
  const lock = ctx.run(ctx.work, 'git rev-parse bot/weekly-repin');
  result = step(ctx);
  assert.equal(result.status, 0, result.stderr);
  assert.equal(ctx.run(ctx.work, 'git rev-parse --abbrev-ref HEAD'), 'bot/weekly-repin');
  assert.equal(ctx.run(ctx.work, 'git merge-base --is-ancestor origin/main HEAD && git merge-base --is-ancestor ' + lock + ' HEAD && echo yes'), 'yes');
  assert.equal(ctx.run(ctx.work, 'git rev-list --parents -n1 HEAD').split(' ').length, 3, 'a merge commit');
  assert.ok(fs.existsSync(path.join(ctx.work, 'lock.json')) && fs.existsSync(path.join(ctx.work, 'other.txt')));
  // Conflict: the step fails with a message that names the branch, and leaves no merge in progress.
  ctx = setup();
  ctx.run(ctx.work, 'git checkout -q -b bot/weekly-repin && echo branch > integration/feedback/repos.json && git commit -qam b && git push -q origin bot/weekly-repin && git checkout -q main && echo main2 > integration/feedback/repos.json && git commit -qam m && git push -q origin main');
  result = step(ctx);
  assert.notEqual(result.status, 0);
  assert.match(result.stdout + result.stderr, /Cannot merge main into bot\/weekly-repin/);
  assert.equal(sh(ctx.work, 'test ! -e .git/MERGE_HEAD').status, 0, 'merge aborted');
});

test('the exam lock, receipts, pins and workflows have a code owner', () => {
  const lines = fs.readFileSync(path.join(ROOT, '.github/CODEOWNERS'), 'utf8').split('\n').filter(x => x.trim() && !x.startsWith('#'));
  const owned = new Map(lines.map(line => { const [pattern, ...owners] = line.trim().split(/\s+/); return [pattern, owners]; }));
  for (const pattern of ['/integration/p13-complete-assets.json', '/integration/p13-assets-reviewed-digests.json',
    '/integration/assets-complete-reviewed-digests.json', '/integration/assets-*.json', '/integration/assets-licences/',
    '/integration/feedback/repos.json', '/.github/workflows/', '/.github/CODEOWNERS',
    '/scripts/p13_assets.py', '/scripts/ctm_assets.py', '/scripts/serve-offline.py', '/scripts/build-p13-assets.py',
    '/scripts/install-p13-site-assets.py', '/scripts/setup-feedback-integration.py', '/integration/offline-ide/', '/integration/p13-worker/',
    '/tools/p13-*', '/tools/offline-check.mjs', '/_extensions/ctm-assessment/']) {
    assert.deepEqual(owned.get(pattern), ['@aacchhee'], pattern);
  }
  for (const pattern of owned.keys()) if (!pattern.includes('*')) assert.ok(fs.existsSync(path.join(ROOT, pattern.slice(1))), pattern + ' exists');
  for (const file of ['p13-complete-assets.json', 'p13-assets-reviewed-digests.json', 'assets-complete-reviewed-digests.json']) {
    assert.ok(fs.existsSync(path.join(ROOT, 'integration', file)), file + ' exists');
  }
});

test('the gh-pages check runs by hand, only reads and compares with the live site', () => {
  const workflow = load('check-gh-pages.yml');
  assert.deepEqual(Object.keys(workflow.on), ['workflow_dispatch']);
  assert.deepEqual(workflow.permissions, {contents: 'read'});
  const job = workflow.jobs.check;
  assert.ok(job['timeout-minutes'] <= 10);
  assert.equal(job.steps.find(step => String(step.uses || '').startsWith('actions/checkout')).with['persist-credentials'], false);
  assert.ok(job.steps.some(step => /tools\/ci\/check-gh-pages\.py --remote .* --site-url "https:\/\/erasmus-ctm\.github\.io\/ctm-assessment\/"/.test(String(step.run || ''))));
  assert.ok(job.steps.every(step => !/git push|publish-pages/.test(String(step.run || ''))));
  assert.doesNotMatch(fs.readFileSync(path.join(ROOT, '.github/workflows/check-gh-pages.yml'), 'utf8'), /secrets\.|\$\{\{/, 'no secrets and no expressions');
});
