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
| ctm-libs | `main` d3901d1 (Anthropic SDK, one settings gear, quiet package loading) | `e4bb707` |
| math-exercise | none (0 behind `main`); CI pins name ctm-libs `e4bb707`, ctm-checkers `8ece8a1` | `1e44572` |
| py-exercise | `main` 869cf5b (Monaco light/dark); CI pins name ctm-libs `e4bb707` | `9635da9` |
| ctm-stack | not refreshed (under separate review) | `c3c32e2` |
| pyodide-interaktiv | `feature/shared-feedback-integration` db12915; shipped ctm-libs synced to `e4bb707` | `1df9fbe` |
| ctm-demo | `main` (the ctm2026 talk work, unchanged) | `153c40d` |

Local results on the refreshed heads (this environment has no Quarto, so every test that renders a page was not run):
ctm-checkers `pytest tests` 1758 passed, 18 failed for the missing `quarto`; ctm-libs `npm test` 358 passed, 139
skipped, 7 failed (the same 7 Pyodide checker tests that need a SymPy wheel); math-exercise 145 of 161 node tests
passed, the rest need Quarto or the native authoring distribution; py-exercise `npm test` 28 passed, 22 skipped, and
`unittest` OK; pyodide-interaktiv `npm test` 91 passed, 44 skipped, and the report test OK; umbrella `npm test`
130 passed, 12 skipped; `tools/ci/check-component-pins.py --strict` differs only for ctm-stack's own pins, which stay
until its branch is refreshed. The full `setup-feedback-integration.py --test` was not run for the same reason.
