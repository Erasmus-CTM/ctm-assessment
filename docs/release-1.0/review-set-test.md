# Review-set test (19 Nov 2026, repeated 20 Nov after the internal audit)

`scripts/setup-feedback-integration.py --test` was run locally with every component at its review head (the
`CTM-Review-Refs` of the umbrella branch) and a staged runtime-v3 (`--stack-native`). The builder stops at its first
failing stage, so the stages after ctm-libs' suite were run afterwards with the builder's environment.

| Component | 19 Nov | 20 Nov (after the [internal audit](audit-2026-11-20.md)) |
|---|---|---|
| ctm-checkers | `ac5fd12` | `8ece8a1` |
| ctm-libs | `bed034c` | `fbb721e` |
| math-exercise | `844f2c2` | `68dfac1` |
| py-exercise | `62661b5` | `648409c` |
| ctm-stack | `9f872e4` | `c3c32e2` |
| pyodide-interaktiv | `d7fe10a` | `f8bf0c2` |
| jsxgraph (upstream) | `5cd0d1e` | `5cd0d1e` |

| Stage | Result (20 Nov; 19 Nov the same unless noted) |
|---|---|
| Package build and example site render | passed |
| Umbrella unit tests (`unittest discover`) | 265 passed (19 Nov: 261) |
| `scripts/test-package.py` (installed archive, incl. a default-CAS Maxima card with the staged runtime) | passed |
| ctm-libs `sync-feedback-defaults.py --check`, `check-locales.py`; ctm-checkers `build.py --check` | passed |
| Umbrella `npm test` | 135 passed, 7 skipped, 0 failed |
| ctm-libs `npm test` | 487 passed of 495 (19 Nov: 482 of 490), 7 failed: the Pyodide checker tests stop with `ModuleNotFoundError: sympy` because this environment's npm Pyodide has no SymPy wheel (the same 7 fail on ctm-libs `main`) |
| math-exercise `npm test` | 208 passed, 1 skipped |
| py-exercise `npm test`; `unittest` | 50 passed; OK |
| pyodide-interaktiv `npm test` | 135 passed |
| Umbrella `npm run test:integration` | 29 passed |

Not run here: the browser tests (`--browser`) and the browser suites of the components. The environment's proxy refuses
`cdn.jsdelivr.net`, where Pyodide and KaTeX come from in online builds. CI runs them on the umbrella branch through
its review refs.

## Refresh of 6 December 2026

Every review branch merged its base branch (a merge commit, no rebase) and the component CI pins and the package's
`repos.json` name the refreshed review heads.

| Component | Base merged | Head |
|---|---|---|
| ctm-checkers | none (0 behind `main`) | `8ece8a1` |
| ctm-libs | `main` d3901d1 (Anthropic SDK, one settings gear, quiet package loading); then the Claude stream's stop, break-off and size bounds | `3916076` |
| math-exercise | none (0 behind `main`); CI pins name ctm-libs `3916076`, ctm-checkers `8ece8a1`; Python 3.9 row on ubuntu-24.04 | `e8ba6ba` |
| py-exercise | `main` 869cf5b (Monaco light/dark); CI pins name ctm-libs `3916076` | `ced7577` |
| ctm-stack | not refreshed (under separate review) | `c3c32e2` |
| pyodide-interaktiv | `feature/shared-feedback-integration` db12915; shipped ctm-libs synced to `3916076` | `239036f` |
| ctm-demo | `main` (the ctm2026 talk work, unchanged) | `153c40d` |

Local results on the refreshed heads (this environment has no Quarto, so every test that renders a page was not run):
ctm-checkers `pytest tests` 1758 passed, 18 failed for the missing `quarto`; ctm-libs `npm test` 358 passed, 139
skipped, 7 failed (the same 7 Pyodide checker tests that need a SymPy wheel); math-exercise 145 of 161 node tests
passed, the rest need Quarto or the native authoring distribution; py-exercise `npm test` 28 passed, 22 skipped, and
`unittest` OK; pyodide-interaktiv `npm test` 91 passed, 44 skipped, and the report test OK; umbrella `npm test`
130 passed, 12 skipped; `tools/ci/check-component-pins.py --strict` differs only for ctm-stack's own pins, which stay
until its branch is refreshed. The full `setup-feedback-integration.py --test` was not run for the same reason.

### P13 lock review for the refreshed heads (unapproved)

[Run 47634633576](https://github.com/Erasmus-CTM/ctm-assessment/actions/runs/47634633576) of `p13-lock-review.yml`
(workflow_dispatch on this branch at `ff2023a`, ctm-libs `e4bb707`, pyodide-interaktiv `1df9fbe`) against #80's
approved `73d8b6fb…` baseline: status UNAPPROVED. The proposed complete lock has 3,230 files and SHA256
`bc6e9d27cd46c428a78817a1230a269ff8a5b699142381691327b9ba780e5232` (approved baseline: 3,211 files); 19 additions (the
ctm-libs and pyodide-interaktiv application files under the new commits, licences and the coi-serviceworker licence),
no removals, only `manifest.json` and `THIRD-PARTY-NOTICES.md` changed, vendor versions unchanged, private index
`b8177517…` and runtime provenance `0c392018…` unchanged, diff SHA256
`591091f3d64219dc1e89cde49bdae88467a5d030dbd0fecf86f969ebffea2e34` (330,508 bytes), zero network calls in the carry.
The eight application files (ctm-libs `coi-serviceworker.js`, `pyodide-runtime.js`, `pyodide-worker-core.js`,
`pyodide-worker.js`; pyodide-interaktiv `qpyodide-cell-classes.js`, `qpyodide-document-engine-initialization.js`,
`qpyodide-worker-module.js`, `qpyodide-worker-plugin.js`) are byte-identical to those of the lock AC approved on
2 December (ctm-libs `66caad6`, pyodide-interaktiv `db12915`, `76b80cae…`); only the commit-named paths move. AC has not
approved this lock: `integration/p13-complete-assets.json` still records `76b80cae…` for `66caad6` and `db12915`.
