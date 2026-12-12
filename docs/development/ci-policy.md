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

## Automatic coverage

- **Fast tier, every pull request and every push to main:** `examples-pages.yml`
  runs `npm test` (every `tests/*.test.cjs`, including the comparison,
  persistence-comparator and variant-coverage negatives) and the Python unit
  tests, without Quarto renders or browser downloads (about two minutes). The
  main publication path still renders, uploads and deploys the example site.
- **Re-pins:** a pull request that changes `integration/feedback/repos.json`,
  `scripts/setup-feedback-integration.py` or `scripts/test-package.py` also
  builds the package and runs every component's tests (`--test`, about 15
  minutes). The browser tail stays manual.
- **Release rule for the published package:** the publish job of
  `examples-pages.yml` (the `build` job on `main`, which builds the published
  `ctm-assessment.tar.gz` and `.zip`) runs
  `python3 tools/ci/check-component-pins.py --require-heads` before it builds
  anything. It stops the publication when a component of `repos.json` that
  belongs to Erasmus-CTM is not the head of its branch (`main`; for
  pyodide-interaktiv the integration branch that `repos.json` names), and when
  a head cannot be read. A component fix that is merged therefore reaches the
  published package only through a re-pin, and a pin that lags its branch is
  visible as a failed publication, not as a warning nobody reads. Pull requests
  and branches are not stopped. A component that stays behind its head by a
  recorded decision carries `"lags-head": {"head": "<sha>", "reason": "..."}` in
  its `repos.json` entry. The exception is bound to a head: it holds only while
  the live head of the branch is that recorded commit, so a later commit (a
  security fix, say) fails the check again until the pin moves or the exception
  is renewed for the new head. Each exception needs a written, non-empty reason;
  it is printed as a warning on every run and does not stop the publication. The
  check does not trust the branch named in the file it checks: every component
  must name `main` (pyodide-interaktiv: its integration branch), the list is in
  the script, and the owner is compared without regard to case. `release.yml`
  runs the same check as its first command, before the release check, the build
  and the publication. The P13 complete
  lock (`integration/p13-complete-assets.json`) follows the package's pins and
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
  tests against the component branch tips (`--follow-branches --test` and the
  browser tabs, about 25 minutes) and reports component CI pins that differ
  from `repos.json` (`tools/ci/check-component-pins.py`). It never deploys and
  blocks nothing.
- **Weekly on Sundays at 03:30 UTC, warnings only:** `weekly.yml` builds the
  package at its pins with every component's tests and the browser tabs, and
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
