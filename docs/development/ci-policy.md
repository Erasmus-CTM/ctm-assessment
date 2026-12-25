# CI policy during the saving and quiz integration

Small source changes receive automatic source and fixture contracts. Broad
campaigns run only when AC explicitly requests a "broad testing campaign".
Enter that exact phrase in the workflow's `confirmation` input. A missing or
different value fails a cheap authorization job before broad jobs start; a
skipped campaign is never acceptance evidence. Reusable course-comparison calls
remain deliberately callable with their existing explicit-ref API. Their caller
owns authorization; this policy does not add a new required reusable input.

ctm-demo is the integration testbox and has no live students. Focused local
checks while wiring saving, quiz and variants are allowed, including ordinary
browser verification. One full final acceptance pass for the coherent ctm-demo
candidate is already authorized; it does not require another permission request.
Do not repeat the full campaign after each small fix. Repeated broad campaigns
need AC's explicit request.

After that ctm-demo acceptance passes **and AC has merged all its component
changes**, ask AC before starting the ingmat3a rollout. Special ingmat3a branches
may be prepared and tested autonomously; ingmat3a main serves live students and
must stay stable. This policy does not authorize changing or deploying that main.

## Merge exceptions

The offline exam ZIP is an optional workflow for development and review. Its
build and browser results are outside the ordinary merge gate. Run **Rendered
offline Python website ZIP** from Actions on the desired branch when comparing
or preparing an exam deployment. Publishing an exam ZIP still requires the
asset lock checks and the complete browser acceptance in that workflow.

## Automatic coverage

- **Fast tier, every pull request and every push to main:** `examples-pages.yml`
  runs `npm test` (every `tests/*.test.cjs`, including the comparison,
  persistence-comparator and variant-coverage negatives) and the Python unit
  tests, without Quarto renders or browser downloads (about two minutes). The
  main publication path still renders, uploads and deploys the example site.
- **Publishing happens in one place, and only for main.** The public site is
  published only by the `deploy` job of `examples-pages.yml` (environment
  `github-pages`), which runs on `main` and never on a pull request. One Pages
  artifact holds the examples site with the install files and, when the
  documentation built, the draft documentation at `/docs/` and the shared
  Maxima runtime that its pages load, all from the same `main` commit
  (`tools/ci/assemble-pages.py` puts them together and stops on a missing
  install file). On `main` the documentation job runs only the build and the
  documentation tests; Vale and the link check run on pull requests and
  nightly (`docs-draft.yml`, read-only permissions). A pull request builds and
  tests the documentation and publishes nothing; there are no previews.
- **If the documentation build fails on main,** the examples site and the
  install files are still deployed, `/docs/` is left out of that deploy, and
  the run is marked failed (the `docs-failed` job). The remedy for a flaky
  step is to re-run the failed docs job (Actions, "Re-run failed jobs"); the
  deploy then publishes the documentation too. A real failure is fixed on
  `main`. A deploy without the documentation removes the live `/docs/` until
  that re-run or the next good push. The Pages artifact is named with the run
  attempt (`github-pages-<attempt>`), so that a re-run of failed jobs does not
  leave two artifacts of the same name.
- **Write permissions.** A policy test checks that every workflow is read-only
  except the named jobs: the Pages `deploy` job, the release creation in
  `release.yml` and the ZIP upload in `exam-site-zip-release.yml` (each a small
  job that uses only the files the read-only build job uploaded). Every workflow declares its `permissions` at the top. The only
  triggers are `push`, `pull_request`, `schedule`, `workflow_dispatch` and
  `workflow_call` (so never `pull_request_target`, `workflow_run` or
  `issue_comment`), no workflow uses `secrets: inherit`, and a job that can
  write runs no local action or workflow. The owner should also set Settings,
  Actions, General, Workflow permissions to "Read repository contents", so that
  a workflow added later starts read-only. The release workflows start only on a version tag, and
  whoever can push a tag runs that tag's workflow with write access. The owner
  should add a tag ruleset on `refs/tags/v*` that restricts create, update and
  delete to the owner (Settings, Rules, Rulesets); a workflow cannot do that.
- **Re-pins:** a pull request that changes `integration/feedback/repos.json`,
  `scripts/setup-feedback-integration.py`, `scripts/test-package.py` or
  choice-exercise (`_extensions/choice-exercise/`, its examples, and the choice,
  ordering and quizdown converter tests) also builds the package and runs every
  component's tests (`--test`). The browser tail stays manual.
- **Release rule for the published package: the heads are checked at release only.**
  `release.yml` runs `python3 tools/ci/check-component-pins.py --require-heads`
  as its first command, before the release check, the build and the
  publication. It stops the release when a component of `repos.json` that
  belongs to Erasmus-CTM is not the head of its branch (`main`; for
  pyodide-interaktiv the integration branch that `repos.json` names), and when a
  head cannot be read. The everyday publication of the examples site
  (`examples-pages.yml`, the `build` job on `main`) does not run the check: the
  examples site may lag behind the component heads between releases, and a
  component merge never blocks it. Before a release, one `--update-pins` pull
  request moves every pin (the release paragraph of `docs/development.md`). A component that stays behind its head by a
  recorded decision carries `"lags-head": {"head": "<sha>", "reason": "..."}` in
  its `repos.json` entry. The exception is bound to a head: it holds only while
  the live head of the branch is that recorded commit, so a later commit (a
  security fix, say) fails the check again until the pin moves or the exception
  is renewed for the new head. Each exception needs a written, non-empty reason;
  it is printed as a warning on every run and does not stop the release. The
  check does not trust the branch named in the file it checks: every component
  must name `main` (pyodide-interaktiv: its integration branch), the list is in
  the script, and the owner is compared without regard to case.
- **Pins move by hand.** No workflow moves them. They move when a component
  change matters, and at each release: one pull request runs
  `scripts/setup-feedback-integration.py --update-pins` (the release paragraph
  of `docs/development.md`). When ctm-libs or pyodide-interaktiv moved, the pull
  request also needs a new P13 receipt: dispatch `p13-lock-review.yml` on its
  branch; read the summary and the lock diff from the job log or from the
  artifact `unapproved-p13-lock-review`, or from the job log if the artifact is
  unavailable; review the
  lock diff; then commit the regenerated `integration/p13-complete-assets.json`
  and the matching hashes and pins in `docs/exam-site-zip.md`.
  An exam ZIP build fails until the lock matches. The
  nightly `track-components.yml` run has a `heads` job
  (`check-component-pins.py --require-heads`) that fails when a pin is behind
  the head of its branch, so that the failed scheduled run reaches the owner; a
  lag that is decided and recorded (`lags-head`) does not fail it. The release
  stops when a pin is behind its head. No workflow opens
  pull requests, so the repository setting "Allow GitHub Actions to create and
  approve pull requests" can stay off.
- **Components do not pin each other.** ctm-libs, ctm-stack, math-exercise and
  py-exercise test against the current `main` of their Erasmus-CTM dependencies
  (an unmerged dependency branch through the `CTM-Review-Refs` trailer or the
  workflow input described in each repository's CI notes) and log the commits they
  resolved. choice-exercise is part of this repository and has no pin: its tests here run
  against the pinned ctm-libs. `check-component-pins.py` compares a component's pin file with
  `repos.json` only when it still names a commit; a component with no pin file,
  or one that names `main`, is not reported. Third-party pins (JSXGraph, Pyodide,
  npm, the runtime release, the STACK commit, the P13 asset lock) stay pinned.
- **P13 lock:** the complete lock
  (`integration/p13-complete-assets.json`) follows the package's pins and
  needs no separate gate: the exam site has no release yet, so on AC's
  instruction the lock is re-pinned with ctm-libs and pyodide-interaktiv
  (regenerated with `p13-lock-review.yml`) until AC confirms a release. From
  that release on, a change of the lock is a reviewed change again. JSXGraph, which another owner maintains, is pinned by its
  reviewed lock and is not compared. The component CI pin
  comparison (`--strict`) is a separate check and stays a warning in ordinary CI.
  A re-pin that changes ctm-libs or pyodide-interaktiv also needs the P13
  complete lock to be regenerated (`integration/p13-complete-assets.json`); after
  AC confirms a release of the exam site, that change is reviewed and approved
  again.
- **Runner image:** jobs that install Chromium with Playwright run on
  `ubuntu-24.04`. `ubuntu-latest` moved to a release that Playwright 1.55 does
  not support, and the nightly run's "Install Chromium" step failed on it every
  night. A job that installs Chromium on a floating label fails the policy test.
- **Nightly at 02:30 UTC, warnings only:** `track-components.yml` builds and
  tests against the component branch tips (`--follow-branches --keep-pins
  jsxgraph --test` and the browser tabs, with a 90-minute limit; JSXGraph, which
  another owner maintains, stays at its pin and moves by hand after a review) and reports component CI pins that differ
  from `repos.json` (`tools/ci/check-component-pins.py`). It never deploys and
  blocks nothing.
- **Weekly on Sundays at 03:30 UTC, warnings only:** `weekly.yml` builds the
  package at its pins with every component's tests and the browser tabs, with a
  90-minute limit for that job. It also
  re-renders ctm-demo's `main` with the package it pins and with umbrella
  `main`, comparing the pages (`compare-courses.yml`, Chromium). It never
  deploys and blocks nothing; a failure means umbrella `main` would change or
  break the demo site.
- The fixture-contract jobs in `assets.yml`, `assets-board.yml`, `assets-npm.yml`
  and `assets-compose.yml` stay automatic, on pull requests and main (a branch
  push without a pull request runs nothing, so no commit is tested twice).
  Official archive resolution, materialization, provenance renders and runtime
  probes are manual.
- `offline-server.yml` retains its narrow HTTP contract triggers.
- `jsxgraph-renderer-calibration.yml` retains its scoped PR contract: two actual
  Quarto frames and source/identity/geometry negative mutations. Its duplicate
  branch-push trigger is removed.
- Owner-created release tags retain the existing release procedure. No tag is
  created by this policy.

## Explicit broad coverage

Confirmed dispatch retains the existing assertions and artifacts for examples
and component integration; actual store persistence in all three browsers;
course rendered/browser comparison and its baseline replay; Pyodide parity,
goldens and cells; loading measurements; Quarto versions; branch-tip tracking (also nightly);
offline browser controls; and official asset inspection/materialization.
Other broad PR/push triggers and weekly schedules are removed.

`compare-courses.yml` keeps its dispatch and reusable inputs, including separate
tooling/package/course refs, browser selection, shards and reviewed component
refs. `store-integration.yml` remains its own dispatch gate; a course comparison
alone does not execute that persistence fixture. For manual Pyodide build
comparison, supply `base`; the optional `expected` input names an existing,
independently reviewed expected-difference JSON file. Empty means no allowance;
a supplied missing file fails. No browser errors or failing assertions are
filtered by this policy.

Freeze the candidate's source, package/component pins, tooling and course commits
before final acceptance. Record the resolved tuple, head/tree, run/job IDs,
commands, complete failures and checks/skips, and artifact hashes. Keep original
controls and failed attempts. A focused source check, skipped/manual job or
bounded renderer proof does not clear saving, quiz, variants, raw errors,
accessibility or full course behavior. Acceptance concerns that exact frozen
candidate; later source changes require a proportionate focused recheck and a
documented decision about whether they invalidate the final evidence.
