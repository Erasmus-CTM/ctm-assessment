Warning: truncated output (original token count: 22113)
Total output lines: 823

# Changes

## Unreleased

- **Teacher guides and runtime context.** The home page helps teachers choose an activity or jump to the references. Installation and the guided practice page explain Quarto files and local Python prerequisites before the first tested example. The Help section explains which activities share Python state. The mixed-worker acceptance fixture checks notebook and Python exercise independence in both directions and records Check times; the offline guide no longer describes Python exercises as using the notebook worker.

- **Documentation: how answers are graded, typed and announced** (documentation only, no change to the package). It describes the components that the next re-pin brings, so the build of these pages passes only with that pin. "Check an answer" has new sections on `decimals: exact` and `check-domain`, and says what `mode: exact`, `lowest_terms`, `single_fraction` and `reject` now read from the answer as typed. It also gives the rules of numeric mode (the 10⁻⁸ boundary, decimal places counted from the point, halves rounded away from zero, real numbers only) and of lists, and says what a blank or unreadable field saves. "What students can type" explains the kinds in `vars` (`x real, n integer`), says which exercises have an Input help button, and says that `x^0.5` counts as `sqrt(x)` by default and not in `mode: exact`. The label of a generated exercise or STACK card is unique in the project, with a new section on the math variants page, the troubleshooting page and the index of build messages. The accessibility page has the keyboard (Enter, Shift+Enter, Ctrl+Enter or Cmd+Enter) and the short spoken result of each check, and the matrix page has the new feedback texts and marks that do not rely on colour. Three new live examples: `math-vars-kinds`, `math-check-domain` and `math-check-decimals-exact`. The generated tables of math options, STACK options and feedback settings change with the re-pin.
- **Documentation corrections: approval, strict builds, STACK limits and licences** (documentation, and one sentence of the package's `AGENTS.md`). Approval is explained once, in "Who approves" on the math variants page, and other pages link there instead of repeating it or saying that every variant needs an approval. A table there, "What the build says", lists the message for each situation and level. The review steps on the math and STACK pages both say to stop the review tool before rendering. The page of generated-variant examples says once that they show source only. The details of an agent's decision file moved to a recipe for agents. Strict mode is described as stopping on warnings from CTM filters, and the settings page explains a misspelled key in a table. The STACK pages now say that marks are kept in the browser, that the Maxima engine loads Python only for a Python check, and that the time limits of a calculation differ by engine. They warn that `LowestTerms` does not compare the value, and a new example combines `AlgEquiv` and `LowestTerms`. The Python overview counts top-level statements as tests. The licence page names SymPy, STACK, Maxima and ECL, and links to the runtime's notices.
- **The package carries the rules for AI agents, and the documentation site has `llms.txt`.** `_extensions/ctm-assessment/AGENTS.md` is a new file of the package: an agent in a course repository reads the rules, the commands and the common build messages of the version the course uses. It is one more entry in the file record `extension_sha256` of `resolved-repos.json`. It adds no asset, so the P13 lock `integration/p13-complete-assets.json` and its receipt do not change and `p13-lock-review.yml` is not needed. The documentation build (`docs/draft/_tools/build.py`) now also runs `_tools/llms.py` after the render. It writes `llms.txt` (an index that links to a plain Markdown copy of every page), `llms-full.txt` (the agent guide, the quick starts and the reference pages in one file) and `md/` into the site, with tests. The agent pages of the documentation are finished: the first page has a generated box of pinned versions, the rules link the `options.yml` files at the pinned commits, the common mistakes come from real build messages, and the Python recipe uses `## RIGHT ##` and `## WRONG ##`, which the render now runs. The course template's `AGENTS.md` shrinks to a pointer to the package file.
- **Re-pin: the note that only an agent approved some variants is no longer a warning.** `integration/feedback/repos.json` pins ctm-checkers `ad88949`, math-exercise `266cc80`, ctm-stack `ab137f0`, ctm-libs `c74faf0` and py-exercise `868ad06`; JSXGraph and pyodide-interaktiv stay at their pins. At `approval: agent` the build now prints that note as ordinary output, so a strict build does not stop at it. The P13 receipt is regenerated for ctm-libs (`p13-lock-review.yml` run 49992425120; the superseded `ceb6dffc…` is listed in `docs/exam-site-zip.md`). The documentation site's allow-list of build warnings no longer has the five entries for that note. Help (troubleshooting and the index of build messages), the maintenance page and `test_build.py` say the same.
- **Draft documentation: the Help section** (documentation only, no change to the package). `docs/draft/help/` has Settings (where a setting can be written, which level wins, and every setting of every section with its default and where it can be written), Languages, Versions and sources, Troubleshooting (with an index of build messages), Questions and answers, Accessibility and a Glossary. The tables come from the installed package: `_tools/generate.py` writes `settings-overview.md` and `build-messages.md` and shows the versions in plain words. `_tools/data/build-messages.yml` names each listed message as the code writes it, and the generator stops when the code no longer has it. Licences and credits lost its "being written" note and now names the project.
- **The "For developers" menu of the draft documentation has its pages** (documentation only, no change to the package). `docs/draft/contributing/` now has Architecture (the parts, how `repos.json`, `setup-feedback-integration.py`, the asset lock and releases make the package), Local setup and tests, CI and code owners (the CI policy and `.github/CODEOWNERS`), Pins, re-pins and releases (how to move a pin, renew the exam asset lock receipt, the nightly pin check, and a release), APIs (a short guide that links to the interface documents in each part's repository), and Documentation maintenance (build and tests of the site, generated tables, the example-file convention, renewing the approvals of the STACK cards with `docs/draft/_tools/cards.py`, and Vale). `.vale.ini` and the menu name the new pages. The older files in `docs/` stay. `docs/draft/_tools/cards.py approve-again` now treats a card with nothing to renew as success and says so.
- **The README links to the new documentation site** (documentation only, no change to the code). The README and docs/README point to the new documentation (draft).
- **An AI agent can approve generated variants (`approval: agent`).** `integration/feedback/repos.json` pins ctm-checkers `3424435`, math-exercise `20caac2`, ctm-stack `47bdd53` and ctm-libs `cf95b1b` (py-exercise, JSXGraph and pyodide-interaktiv stay at their pins), and the P13 receipt is regenerated for ctm-libs (`p13-lock-review.yml` run 49943186041; the superseded `435b02e6…` is listed in `docs/exam-site-zip.md`). A page can now publish variants that a person or an agent approved, with a reason for every agent decision, and a person's decision always wins. The draft documentation explains the three levels (`required`, `agent`, `optional`) and the agent steps (export, judge, decide with reasons, render) on the math variants page, the STACK variants page and the rules for agents. The documentation site now uses `approval: agent`: its STACK cards were approved by an agent through the agent commands, and the decisions are in `docs/draft/_variants/`. The allow-list of build warnings now holds only the message that says agent approval published a card's variants, and `test_build.py` checks that a card without an approved variant still stops the build. `docs/draft/_tools/cards.py` runs the agent commands for the site's cards, and `docs/development.md` says how to renew their approvals after a pin move.
- **Re-pin to the merged mains of 16 December 2026.** `integration/feedback/repos.json` pins ctm-checkers `bd18217` (0.15.0), math-exercise `b8940dd`, py-exercise `561189c`, ctm-stack `6fb91f5` and ctm-libs `9cca119` (`--update-pins --only ctm-libs,math-exercise,py-exercise,ctm-checkers,ctm-stack`); JSXGraph and pyodide-interaktiv stay at their pins. The P13 receipt is regenerated for ctm-libs (`p13-lock-review.yml` run 49920232661: 3230 files, sha256 `435b02e6`, pyodide-interaktiv `a91a793` unchanged). `tests/fixtures/ctm-stack-runtime.json` follows the ctm-stack commit (runtime-v4 is unchanged). The draft documentation follows the new behaviour: a Python check's "valid: False" message shows at `[[feedback:checker]]`, or in the result box (ctm-checkers); a Maxima approval no longer holds the Python version (ctm-stack); equivalence comments show as text and a wrong drag-and-drop `compare` stops the build (math-exercise); the Python export and download keep the saved last check after a reload, and `## RIGHT ##` / `## WRONG ##` check a model answer when the page renders (py-exercise); a key of `0` accepts `0.1+0.2-0.3` (ctm-checkers 0.15.0.dev0), and grading of small values is stricter (`5e-9` is no longer right for `0`). math-exercise and py-exercise now warn about a misspelled `#|` option, and `strict: true` stops the build on it; a STACK card still says nothing. Every existing Maxima approval shows as changed once after this update, so a `required` build stops until the variants are approved again.
- **Each idea is shown once in the draft documentation** (documentation only, no change to the package). Where two or more examples showed the same idea, one is kept and the other pages link to it. Hint and solution blocks, the price-with-tax Python exercise, the running total, a matrix answer with a mark for each entry, the basis of a space, a point on a board, the feedback examples (now an index with links) and the repeated includes on the math pages each have one live example. Examples that used the same task for different features now use different tasks. Small points of the removed examples moved into the kept ones (the `dynamic-basis-method` note for the AI now sits on the row-space example), and the inventory on "More math examples" matches the pages.
- **The draft documentation has a STACK section** (documentation only, no change to the package). `docs/draft/stack/` holds a quick start, what works, the Maxima runtime, how to choose between the Maxima and SymPy engines, examples, variants and review, Python checks and the option reference. Eleven live examples are in `docs/draft/_examples/stack-*.qmd`, with their XML questions in `docs/draft/stack/questions/`. The docs project first set `ctm-assessment: variants: approval: optional`, so the cards needed no approval files (now `approval: agent`, see above).
- **`approval: optional` is a normal choice** (documentation only). The math variants page and the rules for AI agents no longer forbid it. Approval by a person stays the default; with `approval: optional` a page publishes variants that no person has checked.
- **More math examples in the documentation** (documentation only, no change to the package). "Math, More examples" has eight pages by topic (checks, algebra, open-ended answers, linear algebra, graphics, variants, feedback and context, and a Norwegian page) with a hub page. Each example shows an idea that no other page of the documentation shows, so ideas that Math, Inputs, Feedback or JSXGraph already cover are not repeated. The 39 example files are `docs/draft/_examples/mx-*.qmd`. Each has the copy-ready source, a one-line "what this shows" and a "Try this". Live examples have `#| tests:` with the right answer and a typical mistake, where the package supports them: only equivalence exercises and a pool with `field-labels` cannot have tests. The variant templates are shown as code only, because they need approved variants. The null-space example carries the `dynamic-basis-method` note, and the row-space and polynomial examples tell readers to copy it. The argument that starts anywhere is a section of Inputs, Equivalence reasoning, and a table of graph checks (Euler circuit, not planar, bipartite) is on the graph editor page. The two mini-machine exercises share one note in one example. The similar-problem examples set `#| similar: true`.
- **The documentation explains `.ai-context` blocks early** (documentation only). Start (the Quick start and "Build your first page") says what an `.ai-context` block is, who reads it and that a page without AI feedback can ignore it, and links to "Lesson text". The math, shared-notes and writing examples point to the same place.
- **The label of an example's source panel stays out of the AI feedback context** (documentation only, no change to the package). `docs/draft/_filters/example-source.lua` now gives the panel the class `ai-feedback-ignore` as well, so "Source of this example" no longer reaches the context of an exercise on a page such as `math/checking`. A test of the built site checks it (`test_the_example_source_label_stays_out_of_the_ai_feedback_context`); the filter tests match the panel by `class="example-source[^\"]*"`.
- **Draft documentation: the special inputs section** (documentation only, no change to the package). `docs/draft/inputs/` has pages for drag-and-drop answers (ordering, grouping, matching, reuse of items, steps that can mix), matrix answers (fixed, any matrix that works, a size that students choose, an empty answer) and equivalence reasoning (chains of steps, a step that does not follow, comments, positive variables, expressions), plus the section start page. The 16 examples are in `docs/draft/_examples/inputs-*.qmd`. Every drag-and-drop and matrix example has `#| tests:` for a typical mistake, and the build checks the model answer of every equivalence reasoning example. The graph editor page is written separately.
- **CI checks that the copies of `options_drift.py` are identical** (tests and CI only, no change to the package). The checker of `options.yml` is kept as a copy in ctm-libs, math-exercise, py-exercise and ctm-stack (`scripts/options_drift.py`, read at the commits that `repos.json` pins) and in `docs/draft/_tools/`. `tools/ci/check-options-drift-copies.py` fails when one differs or cannot be read; the documentation workflow runs it, with `tests/test_check_options_drift_copies.py`. The copy that most of the five share is the reference, and the message names the copies that differ. The component copies are read at the commits that `repos.json` pins, so a component's own edit of its copy is caught when the pin of ctm-assessment moves to it, not when the component changes.
- **Documentation: JSXGraph boards and the graph editor** (documentation only, no change to the package). `docs/draft/jsxgraph/` has a quick start (`index.qmd`), `boards-in-exercises.qmd` (a point, a slider or clicks as the answer; a board as context for typed answers and AI feedback; boards for generated variants), `examples.qmd` and `reference.qmd` (block options, the answer functions, the graph editor, messages, versions). `docs/draft/inputs/graphs.qmd` covers the graph editor and `graph_from_response`. Ten live examples live in `docs/draft/_examples/jsxgraph-*.qmd`; each exercise has `tests` for a typical mistake.
- **The "Explore with Python" section of the draft documentation** (documentation only, no change to the package). `docs/draft/explore/` has an index, examples (a plot, an animation, `input()`, a worked example), data files and saving, exam mode (the page is itself in exam mode) and a reference. The examples are `docs/draft/_examples/explore-*.qmd`.
- **The Python section of the draft documentation** (documentation only, no change to the package). `docs/draft/python/` now has a quick start (`index`), `examples`, `tests` (write tests that help), `rules` (forbid a function, a loop or an import), `plots-and-numpy`, `checkers` (check recursion, printed text and many inputs), `saving` (saved code, download, hand-in string), `ai-feedback` (feedback on code, with a policy file for code review) and `reference` (the generated option table). The 16 examples live in `docs/draft/_examples/python-*.qmd`; each has a Try this line with a typical mistake and the message students see. The model answer and the mistakes of every example were run against the tests of the exercise.
- **Documentation: the Exams section** (documentation only, no change to the package). New pages under `docs/draft/exams/`: get the offline exam site, serve it on the exam network, Safe Exam Browser settings with a dry run, and a checklist for exam IT. Four live examples in `docs/draft/_examples/exams-*.qmd`: the exam editor, a practice exercise with tests, a server check and five dry-run programs.
- **More fixes to the documentation examples** (documentation only, no change to the package). The rounding examples (`decplaces`, `sigfigs`) now ask for a calculated value, and the page says to use `mode: exact` to round a given number. The Math start page no longer says that students never see the right answer. Python examples state the task in plain text, because `#| task:` is read only by the AI. The variants template asks for `#| variants: 6`, so `strict: true` passes after approval. The ask-first example says where to save its policy file and what to add to the page header. The applet and the sample photo can be copied. One wording for the Quarto versions that need `engine: markdown`. Typical mistakes in the logarithm, speed and expansion examples are ones students make, the exact example shows that `0.75` is refused, and one example is a different expansion. Smaller wording fixes on the start, math, pages, feedback and agents pages.
- **No workflow moves the pins by itself.** The weekly re-pin workflow (`weekly-repin.yml`, `tools/ci/weekly-repin.py`) and its tests are removed, and with them the need for the repository setting "Allow GitHub Actions to create and approve pull requests". Pins move when a component change matters and at each release (`--update-pins`, plus a new P13 receipt from `p13-lock-review.yml` when ctm-libs or pyodide-interaktiv move). The nightly `track-components.yml` run has a new `heads` job (`check-component-pins.py --require-heads`) that fails when a pin is behind the head of its branch, so that a failed scheduled run tells the owner, and `release.yml` still stops a release whose pin is behind its head. The nightly run keeps JSXGraph at its pin (`--keep-pins jsxgraph`, a new option of `scripts/setup-feedback-integration.py` that works with `--follow-branches`): JSXGraph is maintained by another owner and moves by hand after a review. Docs: `docs/development/ci-policy.md`, `docs/development.md`.
- **Fixes to the documentation examples** (documentation only, no change to the package). The rounding examples (`decplaces`, `sigfigs`) now ask for a calculated value, and the page says to use `mode: exact` to round a given number. The Math start page no longer says that students never see the right answer. Python examples state the task in plain text, because `#| task:` is read only by the AI. The variants template asks for `#| variants: 6`, so `strict: true` passes after approval. The ask-first example says where to save its policy file and what to add to the page header. The applet and the sample photo can be copied. One wording for the Quarto versions that need `engine: markdown`. Typical mistakes in the logarithm, speed and expansion examples are ones students make, the exact example shows that `0.75` is refused, and one example is a different expansion. Smaller wording fixes on the start, math, pages, feedback and agents pages.
- **Follow-ups after the documentation sections landed** (documentation only, no change to the package). The panel of an `example-file` div is labelled "Source of this example. Copy it into your own page." whenever its `lang` is `markdown`; YAML and `.py` panels keep "File NAME". The page test accepts a closing line of three or more colons. The ball example's typical mistake is the drop height, `122.5`. `pages/links-into-tabs.qmd` shows its linked example whole. "maths" becomes "math" in the math pages. Links that pointed at a section index now point at the exact page. Tests: `docs/draft/_tools/tests/test_example_source_filter.py`.
- **Three follow-ups to the whole-example panel of the documentation** (documentation only, no change to the package). An empty `example-file` div inside a wrapped example (a policy file the example needs) still becomes its panel. The panel of a wrapped example is labelled "Source of this example. Copy it into your own page."; panels of YAML and `.py` files keep "File NAME". The page test finds an empty file div that is the last `:::` of a page and requires the include inside the div. Tests: `docs/draft/_tools/tests/test_example_source_filter.py`.
- **The documentation shows an exercise in the form the author wrote, and a whole example as one panel** (documentation only, no behaviour change of the package). `docs/draft/_filters/example-source.lua` showed `{.math-exercise}` and `{.py-exercise}` as `{math-exercise}` and `{py-exercise}`. The source under an example now keeps the dot form with its id, other classes and attributes (Pandoc keeps no order between them, so the class comes first), or the older form. `{pyodide-python}` cells are unchanged. An example with a hint, a solution, a note or tabs around its exercise goes inside an `example-file` div together with its include; the page shows the example and then the whole file, and no exercise inside the div gets a second panel. Tests: `docs/draft/_tools/tests/test_example_source_filter.py`.
- **The page test no longer takes an `.ai-feedback-ignore` box for an activity** (documentation tests only). `docs/draft/_tools/tests/test_example_source_filter.py` matched `.ai-feedback` as the start of a longer class name, so a note box of the class `.ai-feedback-ignore` in an example file was treated as an activity and had to be shown as a file. It now matches the class `.ai-feedback` exactly, also in the bare form `::: ai-feedback`. New test: `test_a_box_of_the_class_ai_feedback_ignore_is_not_an_activity`.
- **The documentation build works from a clean checkout** (no change to the package). `docs/draft/_generated/` is git-ignored and `generate.py` writes it after the install step, but the install (`quarto add`) reads every page, so a page that includes a generated table stopped the build. `build.py` now writes a placeholder (an HTML comment) for every `_generated/*.md` that a page includes, before the install; `generate.py` replaces them, and the build stops if one is left. Test: `docs/draft/_tools/tests/test_build.py` (`CleanCheckout`).
- **The documentation is published with the examples site, from main only; pull requests build and test it and publish nothing.** The `deploy` job of `examples-pages.yml` (environment `github-pages`, run on main) is now the only way the public site and the documentation are published. It uploads one Pages artifact that holds the examples site with its install files (`ctm-assessment.zip`, `ctm-assessment.tar.gz`, `resolved-repos.json`), the draft documentation at `/docs/` (built from the same main commit with `build.py --profile draft`, by calling `docs-draft.yml`), and the shared Maxima runtime the documentation needs at `/runtime/maxima-<hash>/`. `tools/ci/assemble-pages.py` puts them together and stops, publishing nothing, when an install file is missing, a runtime file does not match its hash, or a documentation page names another runtime. If the documentation build fails on main, the examples site and the install files are still deployed without `/docs/`, and the run is marked failed (job `docs-failed`); re-running the failed docs job publishes the documentation. The Pages artifact is named by the run attempt, so a re-run of failed jobs can deploy. A deploy without the documentation removes the live `/docs/` until that re-run or the next good push. The policy test now also requires explicit top-level `permissions` in every workflow, allows only the `push`, `pull_request`, `schedule`, `workflow_dispatch` and `workflow_call` triggers, and forbids `secrets: inherit` and local actions in jobs that can write. Without documentation the assembler also refuses an examples site that has its own `docs/` or `runtime/` folder. On main the documentation job runs only the build and its tests; Vale and the link check run on pull requests and nightly. `robots.txt` is removed (it only hid the previews). `docs-draft.yml` (also dispatched by the weekly re-pin) builds, tests, runs Vale and the link check and, nightly or for a pull request with the label `docs-smoke`, the browser smoke test; every job is read-only, nothing is pushed, and there are no previews. The switch of Pages to a `gh-pages` branch is dropped: `tools/ci/publish-pages.py`, `tools/ci/check-gh-pages.py`, `check-gh-pages.yml`, the `publish-gh-pages` job, the `CTM_PAGES_SOURCE` setting and the preview profile are removed. Tests: `tests/test_assemble_pages.py`, `tests/ci-policy.test.cjs`, `docs/draft/_tools/tests/test_build.py`.
- **No workflow that a pull request starts has a write permission.** The step that attaches the exam ZIP to a release moved from `exam-site-zip.yml`, which runs on pull requests, to the new `exam-site-zip-release.yml`, which starts only on a version tag, calls `exam-site-zip.yml` to build and test the ZIP, and then uploads it. `weekly-repin.yml` runs only scripts of main: the `bot/weekly-repin` branch is checked out as a separate folder, only its `integration/feedback/repos.json` is read and written, and git commits and pushes it; no script of the branch runs with the write token. `release.yml` and `exam-site-zip-release.yml` build and test in read-only jobs; a small job that uses only the uploaded files creates the release or attaches the ZIP. A policy test fails when any workflow declares a write permission outside the named deploy, release and re-pin jobs, or uses `pull_request_target`, `workflow_run` or `issue_comment`. Tests: `tests/ci-policy.test.cjs`.
- **Examples and guides use the dot form `{.math-exercise}` / `{.py-exercise}`** (no behaviour change of the package beyond what math-exercise and py-exercise now accept). Newer Quarto reads the
  older form's name up to the hyphen as a language and sends the page to Jupyter; the dot form is a class that every Quarto leaves for the filter, so a page of such exercises needs no
  `engine: markdown`. The older form still works (on Quarto 1.8, or with `engine: markdown` on newer Quarto). `{pyodide-python}` (the Pyodide extension's block) still needs `engine: markdown`
  on newer Quarto, so `example.qmd`, which includes Pyodide cells, keeps its setting (its comment now says why). `_filters/example-source.lua` shows the whole opening line the author wrote (id, classes and attributes). `docs/installation.md` says that anything on the opening line except the class is ignored. The comment and a step name of `quarto-versions.yml` say what still needs Jupyter on newer Quarto.
  `docs/installation.md` says which form needs what; `scripts/test-package.py` builds its first page with dot-form blocks. Needs math-exercise, py-exercise and ctm-checkers with the dot
  form: `integration/feedback/repos.json` pins ctm-checkers `effd967`, math-exercise `8adb18b` and py-exercise `5200ece` (`--update-pins --only ctm-checkers,math-exercise,py-exercise`), all merged mains, and ctm-libs `04752bf` (its main prints the `.zip` install command that math-exercise's tests expect); the P13 receipt is regenerated for it (`p13-lock-review.yml`, 3230 files, pyodide-interaktiv unchanged).
- **The basis example names its space `plane`** (no behaviour change). `examples/_mathematics.qmd` passed `space_name="the plane"` to `assess_basis`, and the feedback sentences add "the" themselves ("the the plane"). The name is now `plane` (ctm-checkers also drops a leading "the" or "a" now).

- **The package test expects the `.zip` install command in the ctm-checkers error of ctm-libs** (no behaviour change). `quarto add .../ctm-assessment.tar.gz` fails on Windows, and ctm-libs, ctm-stack and the components now print the `.zip` in their own messages; `scripts/test-package.py` expects the `.zip` from the pinned ctm-libs. The shared `ctm-bootstrap.lua` keeps the `.tar.gz` hint for now, because pyodide-interaktiv copies it too; its hint moves to the `.zip` together with pyodide-interaktiv later. The `.tar.gz` stays published.
- **A draft documentation site is built and published from `docs/draft`** (no behaviour change of the package). Quarto website with a teacher menu and a separate "For developers" menu; the
  build (`docs/draft/_tools/build.py`) installs the package from the same commit with `scripts/install-project.py`, writes the generated reference pages (`docs/draft/_generated/`: options of every component
  from their `options.yml`, languages, reveal titles, policy fields, migrate exit codes, versions and sources), renders with `ctm-assessment: strict: true`-style behaviour (any CTM filter warning fails the build,
  except the one page and message in `docs/draft/_tools/allowed-warnings.yml`), and a filter (`docs/draft/_filters/example-source.lua`) shows the source of every live example under it. New `docs-draft.yml`
  (main -> `/docs/`, published with the examples site; nightly browser smoke test and pull requests labelled `docs-smoke`; Vale and an offline link check). The shared Maxima runtime is one folder,
 …7113 tokens truncated…ires it.
- **Moving a project: temporary file:** `migrate-project.py`
  writes a rewritten page through a temporary file that is created new in the
  page's folder (`tempfile.mkstemp`), so a link or a file that is already named
  `<page>.ctm-migrate.tmp` is neither followed nor overwritten, and `--undo`
  keeps working. Just before the rename the target must still be a regular file,
  not a link, inside the project. The temporary file is removed on every error.
- **Maxima and ECL named precisely:** the authoring guide
  says that the browser's Maxima and ECL are M. Gerbershagen's Emscripten port
  at the commits recorded by stack-wasm-maxima's `runtime/build/pins.json`, with
  the declared ECL overlay, and that the STACK Maxima library is unchanged at
  its pin.
- **The exam guides say that every candidate needs a fresh browser profile** (documentation only). The page saves a candidate's code and answers in the browser, so a second candidate on the same profile would see the first one's work. `docs/exam-seb.md` and the IT paragraph of `docs/exam-site-zip.md` (the `README-IT.txt` of the ZIP) now say that each candidate logs in under their own name or the machine is wiped between candidates, and that browsing data must not be cleared during a sitting. The line that told IT not to clear browsing data at start-up is gone. The manual check has a step for the next candidate. Test: `tests/test_exam_docs.py`.
- **The WebKit Stop check fails when a core stays busy for more than eight seconds after the new worker is ready.** `tools/p13-webkit-stop.mjs` used to wait up to 90 seconds for the browser to go idle, so a worker that WebKit kept running after every Stop would have passed. The time now counts from the moment the new worker is ready, so a slow restart does not matter; above five seconds it warns, above eight it fails. For a numpy loop of longer calls (500 by 500 matrices, about 0.15 to 0.2 seconds a call) the limits are 8 and 20 seconds: after Stop the old worker notices only when Python next looks at the interrupt buffer, in a numpy loop about once every 50 calls, so it runs on for about fifty times the length of one call. The current program runs on for about 3 to 4 seconds on the macOS CI runner; an older, larger loop (calls of about 0.35 seconds) ran on for 16 to 19 seconds, and a loop of shorter calls for 0 to about one second. The check logs the measured time of every Stop, the warm-up as Stop 0. One Run and Stop come before the eight numbered ones; they are judged like the others, and the time the new worker takes to start is not counted. `P13_STOP_BUSY_MAX_MS` and `P13_STOP_BUSY_WARN_MS` can raise a limit for a slow runner, up to 30 seconds, and never lower it. The threshold logic is in `tools/p13-stop-idle.mjs`. Test: `tests/p13-stop-idle.test.cjs`.
- **`.github/CODEOWNERS` covers more of what decides what ships.** The owner now also owns everything in `scripts/`, `tools/ci/`, `integration/`, the exam tools (`tools/p13-*`, `tools/offline-ide-exercises.mjs`), the exam guides (`docs/exam-*.md`) and the tests that gate the exam site, the package and the releases. Test: `tests/codeowners.test.cjs`.
- **The documentation says that included parts keep their own licences.** The licences page and the footer of every page said "Software: AGPL-3.0-or-later". They now say "CTM Assessment's own code: AGPL-3.0-or-later. Included parts keep their own licences", with a short list and a link to the NOTICE file. Test: `docs/draft/_tools/tests/test_site.py`.
- **Public text no longer cites reviews or finding numbers.** The CHANGELOG, code and test comments, and the docs say what changed without naming a review or a finding. A test fails on a line that cites one (`tests/test_public_text.py`, `NoReviewCitations`). A test of the public-text check was renamed (`test_text_removed_earlier_does_not_come_back`).

## 0.13.0

Shared saved answers, progress and quizzes across maths and Python exercises, with page and course deletion and a device saving switch. Restoring an answer never runs Python or checks it automatically. Changed exercises retain the old answer as read-only history and mark old scores outdated.

Copy controls remain available when saving is off. “Export my answers” opens selectable text with “Copy all” first; Markdown and HTML downloads are secondary. Pyodide cells save code only; current output and plots can be copied or exported without storing output.

Pins for this review set: ctm-libs 1320be6ac38a25269abffe82652feea8f1af8636, math-exercise 59c4e95f332ba314ea11031ff44ef77bd3bdd68a, py-exercise e9af7a40bb67801ff37d77cae68cdb4cb1483258, pyodide-interaktiv c0acbada72e2cf29c74ca0c88fc537eb85506370 and ctm-checkers a1637dc95b9e11d8a0c838c801cd53e20997eceb. The checker pin supplies the declarative author-test API required by this math-exercise revision; the installed archive is tested with passing and deliberately failing built-in and legacy custom assertions. The JSXGraph pin is unchanged. The step-4 design clarifies that correctness rules supplied outside a block participate in its source hash.

## 0.12.0

The last set before the ingmat3a migration: **links into collapsed callouts
work**, the comparison of old and new renderings **flags a migration that
drops a construct**, and ctm-checkers is **0.6.0** (STACK).

Components: ctm-libs at a3df529 (ctm-libs#30, on top of a4777b1), ctm-checkers
0.6.0 at 9e042dc (before: 0.2.0 at 8c3db5e); math-exercise, py-exercise,
pyodide-interaktiv and JSXGraph unchanged, at the commits recorded in
`_extensions/ctm-assessment/resolved-repos.json`.

### Changed for authors and learners

- **A link to a collapsed callout opens it.** A link, a typed address or the
  Back button that lands on a callout that is closed (`collapse: true`), on
  something inside it, or on a callout inside a tab or a reveal (and a reveal
  inside a callout) now opens every closed layer around the target, outermost
  first, and scrolls to it, as it does for tabs and reveals (ctm-libs#30:
  `ctm-nav` of ctm-libs). A page that has only a collapsible callout, with no
  tabset and no reveal, still does not load `ctm-nav` (unchanged), so its
  callout is not opened by a link.
- **STACK exercises follow STACK's rules** (ctm-checkers 0.3 to 0.6): input
  rules and messages (S-13), the inverse trigonometric functions, and the
  other STACK changes of ctm-checkers' CHANGELOG. Only STACK verdicts change.
  math-exercise's tables, and so the math exercises' verdicts, do not
  change. The pyodide parity job shows it on the re-pin: Pyodide 0.27.2
  against 0.28.3 has 0 differences (L2 = 0), and the build with ctm-checkers
  8c3db5e (0.2.0) against the build with 9e042dc (0.6.0) has 0 differences
  in status, score, details and feedback over 10541 graded responses, 720
  variant fixtures, 34 authored question tests and 28 Python programs of
  the example site, math-exercise, ctm-demo and ingmat3a (and 2827
  responses of `linalg-branch`), so the math goldens are identical.

### For maintainers

- **`compare-rendered.mjs` flags a migration that drops a construct** (review
  of set 3, addendum 3). Besides the three invariants of step 4 (reveal
  words, the position of the switch, duplicate ids) it now also reports, and
  no category of `expect` files can explain: a lecture/learning switch that
  the old page has and the new one lacks (`switch dropped`; a page without
  reading steps never had one), a second switch (`switch duplicated`), fewer
  tabsets, tab panes, embedded pages (`iframe`) or callouts on the new page
  than on the old one, and a plain `<div id>` that another old page links to
  and the new page no longer has (`anchor dropped`; the id may move to
  `ctm-tab-target`). Tests: `tests/compare-rendered.test.cjs` (each new
  check has a mutation that the old tool did not report).
- **`compare-rendered.mjs` compares long pages line by line.** Its line
  table was capped at 6e7 cells (a page of some 7700 lines or more on each
  side after the first and before the last difference), and a longer page
  became one changed block that no category could explain. ingmat3a's
  `linalg-branch` crossed that line when its weeks 8 to 12 were restructured
  (3336 unexplained differences on the same migration that had none). Pages
  over the cap now go through Myers' difference, which takes time and memory
  in proportion to the differences (one block only beyond 6000 changed
  lines). Test: a page of 12000 lines with 40 migrated reveals.
- **The known failure `collapsed-callout-target` is gone** from
  `tools/compare-rendered/expect/step4-migration.yml`: the ctm-nav fix makes
  the callout-target pages equal. The course comparison of the migration now
  has one known failure (`jsxgraph-resize-loop`).
- `integration/feedback/repos.json`: ctm-libs a3df529 and ctm-checkers 9e042dc.

## 0.11.0

Consolidation step 3: **pyodide-interaktiv 1.9 runs on ctm-libs**, the
package's library, like the other components: one Python worker, one
language catalogue, one settings reader and one feedback implementation on
every page. Authors keep their pages and `filters: [ctm-assessment]`.

Components: ctm-libs at a35c9f1 (step 3, on top of 0.10.0's 8c7e5f6),
math-exercise and py-exercise with ctm-libs' new bootstrap copy (no
behaviour change), pyodide-interaktiv 1.9.0; ctm-checkers (0.2.0 at 8c3db5e)
and JSXGraph unchanged, at the commits recorded in
`_extensions/ctm-assessment/resolved-repos.json`.

### Changed for authors and learners

- **Pyodide cells no longer hold up the other exercises.** On a page with
  Pyodide cells, math and Python checks run as soon as Python has started;
  matplotlib and the other extra packages load in the background without
  getting in a check's way. Pyodide's own cells and Run buttons wait for
  them, as before. A Run clicked while the page's setup and output cells
  are still running waits for them (its button shows that it is loading),
  so a cell that uses their names never runs before them. If they cannot be loaded, the status line says that plots
  are not available (naming the package), that other Python code works
  normally, and offers Retry.
- **A page that cannot be isolated is reloaded once, not again and again.**
  Where a host sends no COOP/COEP headers (GitHub Pages) the page reloads once
  so that the service worker can isolate it. WebKit cannot be isolated this
  way and reports that reload as a plain navigation; the page then reloaded
  every two seconds. It now reloads once and `input()` stays unavailable
  there, as in other browsers that cannot isolate. A hard reload (which
  bypasses the worker) is not taken for the failed check, and the failure is
  remembered for 24 hours, not for good.
- **pyodide-interaktiv's scripts are cacheable files** (they were inline),
  and pages with `embed-resources: true` work with Pyodide cells.
- **`pyodide:` settings combine key by key** across `_quarto.yml`, profiles,
  `_metadata.yml` and the page, as every other CTM section; `ctm-assessment:
  lang` reaches Pyodide's interface; `nn` pages get its Bokmål texts.
- **Builds without AI feedback** leave out Pyodide's Feedback buttons and
  every AI-only cell option (`#| task:` text included), in any filter order.
- After **Stop** without cross-origin isolation (a restart), Run waits until
  the new start is ready, and the setup cells run again first.
- **The `ai-feedback` folder is no longer installed** with the package (it
  was a thin alias of ctm-libs since 0.9). `filters: [ctm-assessment]` is
  unchanged; a page listing `ai-feedback` with the package's components uses
  `filters: [ctm-assessment]` instead. An old copy left in a course is inert.

### For maintainers

- `repos.json`: ctm-libs packages its library only (its alias is a declared
  copy until ctm-libs deletes it); pyodide-interaktiv is compared like the
  other components for its `ctm-bootstrap.lua`, and no component keeps a
  retired copy.
- New checks: `integration/feedback/pyodide-browser.cjs` (in `npm run
  test:browser`), the D2 comparison in `loading-timing.cjs`
  (`CTM_TIMING_D2_LIMIT_S`, `measure-loading.yml`), `tools/pyodide-cells.mjs`
  and the workflow *Pyodide cells, old against new*, and
  `tools/compare-rendered/expect/step3.yml` (`compare-rendered.mjs` reads
  Pyodide's settings script by its values).
- `setup-feedback-integration.py --check-pins`, and the stacked-set merge
  protocol.

## 0.10.0

Consolidation step 2: math-exercise grades with **ctm-checkers**, the
package's new Python checker library, instead of checker code of its own.
**Nothing changes in grading**: every exercise of the umbrella's example
site, math-exercise's example site, ctm-demo (with its review build) and
ingmat3a gets the same status, score, details and feedback as with 0.9.0
(CI compares both builds of all four), and ctm-checkers' golden tables
reproduce math-exercise 0.10's verdicts. Authors install and list only CTM
Assessment, as before:

```sh
quarto add https://erasmus-ctm.github.io/ctm-assessment/ctm-assessment.tar.gz
```

Components: ctm-libs 0.9.0 at 8c7e5f6, math-exercise 0.11.0, ctm-checkers
0.2.0 at 8c3db5e (new), py-exercise, pyodide-interaktiv and JSXGraph
unchanged, at the commits recorded in
`_extensions/ctm-assessment/resolved-repos.json`.

### Changed for authors

- **New folder `_extensions/ctm-checkers`**, installed with the package: the
  checks of every math-exercise mode, custom checkers, `assess_basis` and
  `graph_from_response`, for the browser (its page script `ctm-checkers.js`,
  about 40 KB, loaded once on a page with an exercise and cached like the
  other files) and for build time (question tests, rounding of generated
  variants). `math-exercise.js` is about 20 KB smaller. A course repository
  that keeps installed extensions out of git adds
  `/_extensions/ctm-checkers/` to its `.gitignore`.
- **Without ctm-checkers** (a partial installation), a page with a math
  exercise stops rendering with the install command; pages without one
  render.
- **The exercise syntax, the HTML of exercises, generated variants, the
  question-test command and every interface text are unchanged.**

### math-exercise 0.11 for learners and authors

- **Stop**: a check waiting behind the one a learner stops is now stopped
  too ("Stopped. Python was restarted …"; the next Check runs on the
  restarted Python). In 0.10 it ran after the restart. A runtime that stops
  answering after Stop no longer holds up later checks.
- Learner code in a Pyodide cell that rebinds `__import__` or `globals` no
  longer stops every check on the page.
- **A build without AI feedback stops at an exercise in `mode: custom`
  without a `checker`** (breaking for builds without AI feedback): such an
  exercise (assessed by AI feedback only) follows ctm-libs'
  `ai-feedback: without-ai` (the build stops and names it, unless the
  setting says `text`, `self-check` or `drop`). Builds with AI feedback
  are unchanged.
- `question-tests.py` runs the question tests in ctm-checkers, with the same
  output and exit status.

### ctm-libs

ctm-libs moves from 4acb7c6 to 40bad7d: `ctm.checkers` (it finds, installs
and calls ctm-checkers for components; ctm-libs #23), then to e415cee
(ctm-libs #25, step 4 follow-ups): in WebKit a deep link to a tab title far
down a page keeps the tab row in view, and `markdown-lint` resolves nested
includes against the page, as Quarto does; then to 8c7e5f6, the head of
step 4's set (ctm-libs #29 on #28, with #26 merged before them): the focus
stays where a deep link put it when WebKit's late jump to the fragment drops
it (#29); `markdown-lint`'s reading as an API for maintainer tools,
`ctm.source.read()`, `ctm.ui.rawHTML()` and `ctm.ui.defaultTitle()` (#28,
no change to a page); ctm-checkers' STACK engine as a part of its own, one
install per runtime and payload (#26, step 2). With it ctm-checkers moves
from 4bd916d (0.1.1.dev0) to 8c3db5e (0.2.0, ctm-checkers #3 and #4), the
commit ctm-libs' own tests use since #26: its STACK engine is a wheel and
page script of their own, which math pages do not load, and its install
code leaves no name behind; math-exercise's verdicts are unchanged (the
parity check).

### For maintainers

- `integration/feedback/repos.json` pins ctm-checkers (U2a) and the package
  builder keeps checker Python in one home: no packaged folder but
  ctm-checkers defines `_math_check` or `assess_basis` (in any file) or
  ships a wheel, and math-exercise's only Python files are `variants.py`
  and `question-tests.py`.
- `tools/compare-rendered/expect/step2.yml`: the one expected rendered
  difference, ctm-checkers' page script on pages with a math exercise.
- `tools/compare-browser.mjs` checks a page that only the new site has (a
  course's test page) on its own (check `new-only`): reveals closed at
  first, the switch, Enter and Space on every summary, print and embedded
  pages; its links and console are checked as before.
  `expect/step4-migration-ctm-demo.yml`, named in the dispatch that previews
  ctm-demo's migration (not loaded otherwise), explains exactly what it
  changes: its step-4 UI test pages, the index page's link to them and the
  edited words of the help page. A `known-failures` entry can name the
  `place` and the `target` (`page#id`) of a link's target;
  `collapsed-callout-target` (in `step4-migration.yml`, ctm-demo's test
  page only) records that ctm-nav.js does not open a collapsed callout
  around a target.

## 0.9.0

CTM Assessment 0.9.0 is the first versioned release of the package. The
components' shared parts move into **ctm-libs**, the package's internal
library (the ai-feedback repository, renamed): settings, languages, the
Python runtime of the page and AI feedback. Authors install and list only
CTM Assessment, as before:

```sh
quarto add https://erasmus-ctm.github.io/ctm-assessment/ctm-assessment.tar.gz
```

Components: ctm-libs 0.9.0 (with the `ai-feedback` alias), math-exercise
0.10.0, py-exercise 0.4.0, pyodide-interaktiv 1.8.0 and JSXGraph, at the
commits recorded in `_extensions/ctm-assessment/resolved-repos.json`.

### Changed for authors

- **Settings combine key by key** in every CTM section (`ai-feedback`,
  `ctm-assessment`, `math-exercise`, `py-exercise`) across `_quarto.yml`,
  profiles, `_quarto.yml.local`, `_metadata.yml` and the page: a page that
  sets one option keeps the project's other options (F-79).
- **New key `ctm-assessment: lang`**: the interface language of every
  component. A component's own `lang` still wins.
- **py-exercise speaks Norwegian Bokmål** (`nb`), and pages in Nynorsk (`nn`)
  get the Bokmål interface. On Norwegian pages py-exercise now also asks for
  AI feedback in Norwegian.
- **math-exercise `feedback: auto` means on**: every exercise has a Feedback
  button unless `feedback: false` (or a build without AI feedback).
- **A site without AI feedback** (P22): `ai-feedback: enabled: false` (for
  example in a profile: `quarto render --profile no-ai`) or
  `CTM_FEEDBACK=off`. No page can turn it back on; nothing of AI feedback
  reaches the HTML (no files, configuration, activity data, criteria,
  starters, Feedback buttons); activities keep their visible task; pages that
  asked for feedback get one build message.
- **Policy keys** (A2): `policy-files` adds up over project, profiles,
  `_metadata.yml` and page; `policy` selects, the nearest setting winning.
  `project-policy`, `page-policy` and `page-policy-files` keep working in 0.9
  with a warning each.
- **A credential in the metadata stops the render** (`api-key`, `token`,
  `secret`, … in any CTM section; A1).
- **Unknown `ai-feedback:` and `ctm-assessment:` options warn** that they
  become errors in 1.0 (A3); `version:` is not an option (A7). Values that
  were accepted loosely (`py-exercise: submission`, `show-test-hints`,
  `feedback`; a component section that is not a mapping) warn likewise.
- **`py-exercise: show-test-hints: false`** written as a YAML boolean now
  hides the test hints; it was ignored before.
- **Explicit context also sends the section's prose** (A5): with
  `context: <block ids>`, feedback requests hold the listed blocks and then
  the prose of the exercise's own section, without context blocks (the
  listed ones come first, the others belong to other exercises).
- **The AI context stays in the exercise's tab and leaves out closed
  material**, for automatic and explicit context alike: a tab of a tabset
  starts a section as a heading does (nested tabsets too), and after a tabset
  its section goes on without the tabs' prose; the content of `<details>`
  blocks and collapsed callouts (solutions, reading steps, hints) is not sent
  as section prose, except to an exercise inside such a block. Before,
  automatic context could carry other tabs' prose and closed solutions. This
  changes what a feedback request contains, not grading.
- **Scripts are cacheable files** (D1): the runtime, the message catalogues,
  AI feedback and the components' scripts are HTML dependencies, loaded once
  per page, instead of about 190 KB inlined per page.
- **Pyodide 0.28.3** (Python 3.13; SymPy 1.13.3 as before) for the page's
  Python runtime (D4), as pyodide-interaktiv already used. Every exercise of
  the example sites and courses grades alike under both versions (the parity
  harness).
- **A component without CTM Assessment stops the render** with the install
  command (math-exercise and py-exercise; component development builds use
  `CTM_COMPONENT_DEV=1`).
- **`filters: [ai-feedback]` is deprecated**: it keeps working in 0.9 with
  one build warning. Use `filters: [ctm-assessment]`.
- **Fixed: `</script>` in an exercise or a setting no longer breaks the
  page.** py-exercise (exercise data: starter and test code, captions; its
  settings) and math-exercise (its settings) write the JSON in the page's
  scripts with `<`, `>` and `&` escaped, as ctm-libs does for feedback data.
  Before, a starter or test containing `</script>` broke the page.

- **Reveals, the lecture/reading switch, links into tabs and embedded
  pages, in Markdown** (step 4; ctm-libs 4acb7c6):
  `::: {.reading-step title="…"}`, `::: {.hint}`, `::: {.solution}` and
  `::: {.details title="…"}` are closed boxes; a page with reading steps
  gets the switch at its top (`::: {.modes}` places it, `ctm-assessment:
  modes: false` leaves it out); `::: {.embed src title height}` embeds a
  page. See the [authoring guide](docs/authoring.md#show-explanations-step-by-step).
- **Links into tabs and reveals are on by default:** every page with a
  tabset (or a reveal) loads ctm-libs' `ctm-ui.css` and `ctm-nav.js`, which
  open the tabs and reveals around a link's target, from the page or another
  page, and focus it. `ctm-assessment: tab-links: false` turns them off; a
  site that still has its own tab-link script sets it until it removes the
  script.
- **Ids on tab headings** with the project-level filter
  `_extensions/ctm-assessment/tab-ids.lua` (`filters: - path: …, at: pre-ast`
  before `- ctm-assessment` in `_quarto.yml`): a tab heading's id and
  attributes move to the start of its pane, so links to a tab work (and
  `quiz=` reaches the filters). Ids with a cross-reference prefix, and ids of
  the form of Quarto's own pane ids (`tabset-1-2`), are not moved, with a
  warning. A project with the line stops with an older package.
- **Reveals take over six class names** (backwards-incompatible for a site
  that uses them; none of the CTM courses, this package or its components
  does): in HTML a div with `.reading-step`, `.hint`, `.solution` (Quarto's
  visible *Solution.* before) or `.details` becomes a closed reveal, `.embed`
  an embedded page (it needs `src` and `title`) and `.modes` the place of the
  switch.
- **`ctm-assessment: markdown-lint: true`** warns at render time about raw
  HTML that has a Markdown form (`<details>`, `<summary>`, `<div id>`
  anchors, `<iframe>`, a hand-written switch), tabsets in a project without
  the `tab-ids.lua` line and a `.details` without a title, with files and
  lines.
- **A build without AI feedback stops at exercises that only AI feedback can
  assess** (ctm-libs #21; breaking for builds without AI feedback): `.ai-feedback`
  activities (and, with component versions that ask ctm-libs, exercises
  without a static check) are named in one error. `ai-feedback: without-ai: text` (or `self-check`) shows them
  as text with a note, `drop` removes them. Builds with AI feedback are
  unchanged.

### Unchanged

The author syntax of every component, grading (no checker changed), the
`ai-feedback:` section, `.ai-feedback` activities and policy files, the
settings dialog and "Remember on this device" as its default,
`filters: [ctm-assessment]`, and the order in which the package runs the
components (now ctm-libs, JSXGraph, math-exercise, py-exercise,
pyodide-interaktiv).

### Installation and releases

- Releases are GitHub release assets:
  `quarto add https://github.com/Erasmus-CTM/ctm-assessment/releases/download/v0.9.0/ctm-assessment.tar.gz`
  installs exactly 0.9.0; the site URL above stays the latest build of `main`.
- Course repositories that build from source can fetch ctm-assessment at a
  release tag (`v0.9.0`): the installer builds that release's pinned
  components, so the files equal the release archive.
  `install-project.py --release v0.9.0` checks that the checkout is that
  release. The installer reads `--review-refs ai-feedback=SHA` as ctm-libs
  (for 0.9 only) and prints the installed version.

### For maintainers

- `integration/feedback/repos.json`: `ctm-libs` (repository
  Erasmus-CTM/ctm-libs, extensions `ctm-libs` and `ai-feedback`) replaces
  `ai-feedback`, which stays accepted as an alias name in `--source`, `--ref`,
  `--review-refs`, `--only` and review trailers.
- The builder checks that every copy of `ctm-bootstrap.lua` equals ctm-libs'
  `bootstrap/ctm-bootstrap.lua` and that no component but pyodide-interaktiv
  still ships `feedback-loader.lua` or `shared/pyodide-runtime.js`; tests get
  `CTM_LIBS_EXTENSION`; `--update-pins --only NAME[,NAME]` re-pins only those
  repositories; `--follow-branches` keeps a pin that its branch does not
  contain (the JSXGraph fork pin), with a log line; the record names the
  package version.
- New checks: the Pyodide parity harness (`integration/pyodide-parity`, a job
  of the examples workflow), the rendered-page comparison
  (`tools/compare-rendered.mjs`, workflow "Compare rendered courses"), a
  build without AI feedback, settings across components, delivery, and the
  examples' effective policies after the move to the new policy keys.
- Release workflow on tags `v*.*.*` (`scripts/release-check.py`: the tag
  names the package version, every component is pinned, the release notes are
  this file's section).
- Step 4 (A2): `tools/migrate-course-html.py` converts a course's raw HTML
  to the Markdown forms (`--config` also edits `_quarto.yml`) and, with
  `--check --baseline`, lints a course that has not migrated yet;
  **Compare rendered courses** compares each course from the package it
  pins to the pull request's head, takes `course-base-ref`, a package per
  side (`pin`), `convert`, `expect` and `browser` on demand, and checks the
  fixture course `integration/step4-course` against its migration
  (`expect/step4-migration.yml`) and in Chromium, Firefox and WebKit
  (`tools/compare-browser.mjs`); `expect/step4.yml` lists step 4's
  differences on pages without its Markdown. The `tab-ids.lua` canary runs
  in its own job of **Quarto versions**, which fails the run with the
  current Quarto release too. The umbrella's own unlabelled exercises got
  labels.
- Step 4 follow-ups: the converter and its lint follow nested
  includes with ctm-libs' own rule (`ctm.source.files()`, run by
  `tools/source-files.lua` through `quarto pandoc lua`; the tool now needs
  Quarto and `--ctm-libs DIR` or `CTM_LIBS_EXTENSION`), and the converter
  removes a hand-written anchor that repeats the id of the tab heading it
  follows (with the `tab-ids.lua` line the page would have it twice; links
  keep working). `compare-rendered.mjs` checks three invariants that no
  expected category can explain: every reveal keeps its words (more only as
  the words that followed a raw `<details>` closed early by a heading), the
  switch stays where it was or goes to the top of the page, and no id occurs
  more often than before. `compare-browser.mjs` checks the same for reveals
  and the switch, compares the Tab presses to reach the switch, has a
  `--first-visit` mode (no isolation headers, coi-serviceworker active) and
  reads `known-failures` from the expect file; the fixture course has
  tabsets far down a long page with deep links from another page. A reveal may take in the heading after it only where the old
  course's Markdown had that heading inside the raw `<details>`
  (`migrate-course-html.py --reveal-ends`, read by both tools);
  `compare-browser.mjs --shard I/N` splits a large course into jobs, the
  first visit is sampled and keeps Pyodide and Monaco blocked, console
  errors name their frame, and a link in a collapsed callout is clicked.
  A heading inside a `:::` div (a callout's title)
  closes no raw `<details>` in `--reveal-ends`; the converter resolves
  include lines from memory and writes nothing into a course it only reads;
  a console message is put down to an iframe only from the same page load;
  the first visit loads a target of every kind of place on each page.
- The converter keeps no copy of ctm-libs' rules (AC's decision P1): which
  lines are Markdown, the raw HTML `markdown-lint` names and the reveals'
  default titles come from ctm-libs itself (`ctm.source.read()`,
  `ctm.ui.rawHTML()`, `ctm.ui.defaultTitle()`, ctm-libs #28), run by
  `tools/markdown-lines.lua` through `quarto pandoc lua`; the tool needs a
  ctm-libs with them. Its results on ingmat3a (`main`, `linalg-branch`),
  ctm-demo and the fixture course are unchanged.
