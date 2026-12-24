# Installation and setup

[Start here](../README.md) · [Authoring guide](authoring.md)

## Install the tested package

CTM Assessment combines **math-exercise, ctm-stack (STACK questions),
py-exercise, choice-exercise (multiple choice), pyodide-interaktiv and JSXGraph** ([jsxgraph/jsxgraph-quarto](https://github.com/jsxgraph/jsxgraph-quarto),
the upstream `main` at the commit pinned in `repos.json`) with **ctm-libs**, their internal library: settings, languages, the
Python runtime of the page and AI feedback (formerly the ai-feedback
extension). **ctm-checkers** is the Python checker library: from math-exercise
0.11 on, math-exercise grades with it, in the browser and at build time, and
STACK questions run on its STACK engine. Install it once in your Quarto project:

```sh
quarto add https://erasmus-ctm.github.io/ctm-assessment/ctm-assessment.zip
```

On Windows only the `.zip` works with `quarto add <URL>`: Quarto unpacks a
downloaded archive as a ZIP there, so the `.tar.gz` stops with
`InvalidDataException`. The `.tar.gz` (same files, same URL with `.tar.gz`) stays
available; where `quarto add` does not accept it, download it and install the
local file:

```sh
curl -L -o ctm-assessment.tar.gz https://erasmus-ctm.github.io/ctm-assessment/ctm-assessment.tar.gz
quarto add ctm-assessment.tar.gz
```

```yaml
filters: [ctm-assessment]
py-exercise:
  feedback: true
pyodide:
  feedback: true
ai-feedback:
  mode: copy
```

**How the components are delivered.** The archive *bundles* one copy of each
component, at the exact commits pinned in
[`integration/feedback/repos.json`](../integration/feedback/repos.json) and
tested together (unit, render, integration and browser tests). Nothing is
fetched when you render. `_extensions/ctm-assessment/resolved-repos.json`
(installed with the package, also on the
[example site](https://erasmus-ctm.github.io/ctm-assessment/resolved-repos.json))
lists the package version, those commits and the SHA-256 of every installed
file. The package installs the folders `ctm-assessment`, `ctm-libs`,
`ctm-checkers`, `jsxgraph`, `math-exercise`, `ctm-stack`, `py-exercise`,
`choice-exercise` and `pyodide-interaktiv`; authors list only `ctm-assessment`.

**Checks on the author's computer.** Install Python 3.12 for STACK questions,
math exercises with `#| tests:` or generated variants, and Python exercises
with `## RIGHT ##` or `## WRONG ##`. For math and STACK, install PyYAML and
the same SymPy version as the browser uses. On macOS and Linux, run

```sh
python3 -m pip install pyyaml sympy==1.13.3
python3 -c "import sympy, yaml; print(sympy.__version__)"
```

On Windows use `python` in both commands. The second command should print
`1.13.3`. If Quarto starts a different interpreter, set `MATH_EXERCISE_PYTHON`
for math or `CTM_STACK_PYTHON` for STACK to the full path of the Python executable that printed `1.13.3`.

**STACK questions** (`{.stack-question}` blocks) use Maxima by default.
Install Node 22 or 24 and stage the runtime once in the project folder.
On macOS and Linux use `python3` in place of `python` if needed.

```sh
python _extensions/ctm-stack/stage-native.py --download --output _ctm-stack-native
```

See the [ctm-stack documentation](https://github.com/Erasmus-CTM/ctm-stack#readme)
and the [source of the runtime](authoring.md#where-the-browsers-maxima-comes-from).
Use `cas: sympy` on a card or `stack: cas: sympy` in the project to keep the
SymPy backend without the Maxima download. Before upgrading a course with
SymPy approvals, set `stack: cas: sympy` or plan to review its variants again
under Maxima. Equivalence reasoning cells also need the staged runtime
and Node 20 or later. Set `MATH_EXERCISE_NODE` to choose the Node executable.

Do you still have an `_extensions/ai-feedback` folder? You can delete it. A project made for an older version can be moved with `_extensions/ctm-assessment/migrate-project.py` (see [Moving a project to CTM Assessment](#moving-a-project-to-ctm-assessment)).

**Versions.** The URL above is the latest build of `main`
([changes](../CHANGELOG.md)). No release has been tagged yet. A tagged release
will also be GitHub release assets,
`https://github.com/Erasmus-CTM/ctm-assessment/releases/download/v<version>/ctm-assessment.zip`
(and `.tar.gz`);
until then, a course that must stay on one version builds the package from a
full commit SHA (below).

In the browser, learners' pages load Pyodide, Monaco, KaTeX and JSXGraph from
jsDelivr, each at one exact version: the libraries in ctm-libs' `assets.json`
(for example KaTeX 0.16.47, Monaco 0.46.0), the boards' JSXGraph 1.14.4 and
MathJax 4.1.3 in `_extensions/ctm-assessment/jsxgraph-pins.yml`, and Pyodide at
the version named by ctm-libs' runtime, 0.28.3 (pyodide-interaktiv uses the
same by default). The scripts and styles of ctm-libs and the
components are files the browser caches, each loaded once per page. The `ctm-assessment` filter
sets JSXGraph's (`_extensions/ctm-assessment/jsxgraph-pins.yml`) unless your
project sets its own `jsxgraph: src_jxg/src_css/src_mjx`. Licence notices are
installed with each component, or in `_extensions/ctm-assessment/licenses/`
where the component's folder has none.

All components give their action buttons (Check, Reset, Run, Feedback, Help,
Export) one common size, from the same `--ctm-button-font-size`,
`--ctm-button-padding-y`, `--ctm-button-padding-x`, `--ctm-button-line-height`
and `--ctm-button-radius` variables; set them in your project's CSS or theme to
change all of them together. Each component styles only its own elements, so
one never changes another's look.

Python exercises use a worker even on a page without notebook cells.
A check that takes longer than 20 seconds offers **Stop**. Loading Python
and its packages has a separate limit of 180 seconds. Change the time for all components with
`ctm-assessment: {stop-after: 30}` (seconds), or per component
(`math-exercise: {stop-after: ...}`, `py-exercise: {stop-after: ...}`).
Likewise `ctm-assessment: {lang: nb}` sets the interface language of every
component (English, German and Norwegian Bokmål everywhere; some components
also have Nynorsk, Swedish, Danish or Spanish, see the
[reference](reference.md#settings-for-all-components); a component's own `lang`
wins). These settings combine key by key across `_quarto.yml`, profiles,
`_quarto.yml.local`, `_metadata.yml` and the page: see the
[reference](reference.md#settings-for-all-components).

The JSXGraph versions and the warning about a nested JSXGraph come with the
`ctm-assessment` filter. A page that lists individual component filters
instead (for example `filters: [jsxgraph, math-exercise]`) gets the versions by
adding `metadata-files: [_extensions/ctm-assessment/jsxgraph-pins.yml]` to
`_quarto.yml`.

**Block form.** Write exercises as ` ```{.math-exercise} `, ` ```{.py-exercise} ` and ` ```{.choice-exercise} `,
and Pyodide cells as ` ```{.pyodide-python} ` (with the dot). This renders on every
supported Quarto, with no setting in the page.
The older forms ` ```{math-exercise} ` and ` ```{py-exercise} ` still work on Quarto 1.8,
but newer Quarto (checked with 1.11.9) reads the name up to the hyphen as a language
(`math`, `py`) and sends the page to Jupyter, so a page that uses them needs
`engine: markdown` in its front matter (in `_quarto.yml` it has no effect). A page with
an older ` ```{pyodide-python} ` block (interactive Pyodide cells, from the Pyodide extension)
needs the same. Both forms give the same exercise, cell, labels and saved work, so a page
can be changed to the dot form without losing students' answers.
Give every option in a `#|` line at the top of the block: anything else on the opening line
(an `#id`, other classes, `key=value`) is ignored.

The single `ctm-assessment` filter runs the components in a tested order:
ctm-libs, JSXGraph, math-exercise, ctm-stack, py-exercise, choice-exercise, pyodide-interaktiv,
and last ctm-libs' end filter (it prints the page's message about AI feedback left out,
below). Keep API keys out of the project. A credential such as `api-key`
under a CTM section stops the render. Quarto may print metadata before this check.

To update, run the same `quarto add` command again; Quarto replaces the
installed copies with the new tested set.

`quarto add Erasmus-CTM/ctm-assessment` (the source repository) is not an
installation command: the repository holds the manifest and tests, not
component sources. Use the archive, a CI `ctm-assessment-package` artifact, or
build locally and run `quarto add .feedback-workspace/ctm-assessment`.

### Course repositories that build from source

A course repository can install the package built from a ctm-assessment ref
instead of the published archive. The ref is a branch name, a release tag
(none is tagged yet), or a full 40-character commit SHA: `git fetch` cannot fetch an
abbreviated SHA such as `c565cf3`. Fetch ctm-assessment at that ref, then run
its installer:

```sh
git init -q .private-extensions/ctm-assessment
git -C .private-extensions/ctm-assessment fetch --depth 1 https://github.com/Erasmus-CTM/ctm-assessment.git main   # or a full commit SHA, or a release tag once one exists
git -C .private-extensions/ctm-assessment checkout -q --detach FETCH_HEAD
python .private-extensions/ctm-assessment/scripts/install-project.py --project .
```

It builds the package with the components pinned in that ref's
`integration/feedback/repos.json`; at a release tag, these are the release's
components, so the installed files are those of the release archive. With
`--release v<version>` the installer first checks that the checkout is that
release. It prints the installed version. It replaces only the extensions the package
owns, keeps the course's own extensions, and checks every installed file. If
`quarto add` or that check fails, the previously installed extensions are put
back and the installer stops with a one-line message. The component commits it
used are written to `.private-extensions/resolved-repos.json`. Keep
`.private-extensions/` out of Git.

For a coordinated review, `--review-refs` builds with other component commits,
each a full 40-character SHA, given as `NAME=SHA[,NAME=SHA...]` or as a JSON
object:

```sh
python .private-extensions/ctm-assessment/scripts/install-project.py --project . --review-refs math-exercise=7bc409d12ce3b740040191453e6dd2467aea5ca6,py-exercise=a97443195d354c4aa6fbe514c092dec7c91faa39
python .private-extensions/ctm-assessment/scripts/install-project.py --project . --review-refs '{"math-exercise": "7bc409d12ce3b740040191453e6dd2467aea5ca6"}'
```

Use the `NAME=SHA` form in Windows PowerShell 5.1, which removes the inner
quotes of the JSON form. ctm-assessment itself cannot be set this way: the
installer always builds the checkout it is part of, so fetch the ref you want.
The same holds for choice-exercise, which is part of that checkout.
The names are those of `repos.json`: `ctm-libs`, `math-exercise`,
`ctm-checkers`, `ctm-stack`, `py-exercise`, `pyodide-interaktiv`, `jsxgraph`;
`ai-feedback=` is still read as `ctm-libs`.

**Windows paths.** The build folder defaults to
`.private-extensions/ctm-assessment-build` inside the course, and component
files sit several folders deeper. With a long course path (for example under
OneDrive) this can pass Windows' 260-character path limit. Build in a short
folder instead:

```powershell
python .private-extensions\ctm-assessment\scripts\install-project.py --project . --workspace C:\ctm-build
```

## A site without AI feedback

The same source builds a site without any AI feedback, for example for an
exam period or a course that does not use it. Add a profile:

```yaml
# _quarto-no-ai.yml
ai-feedback:
  enabled: false
```

and render with `quarto render --profile no-ai`, or render with the
environment variable `CTM_FEEDBACK=off`. No page can turn it back on. Nothing
of AI feedback reaches the HTML: no feedback scripts, configuration, activity
data, criteria, starters or Feedback buttons; checks, Run and Reset work as
before. Exercises that only AI feedback can assess (`.ai-feedback` activities,
and a math-exercise in custom mode without a checker) stop the build until the
profile says what becomes of them, for example `without-ai: text` next to
`enabled: false`: they then show their task without an answer box (see the
[ctm-libs reference](https://github.com/Erasmus-CTM/ctm-libs/blob/main/docs/reference.md#exercises-that-only-ai-feedback-can-assess)).
A page that asked for feedback gets one build message naming what was left
out. Use `filters: [ctm-assessment]`, or standalone pyodide-interaktiv 1.9 or
later, so every component uses the shared feedback switch.

## Components are parts of the package

math-exercise, py-exercise and choice-exercise are parts of CTM Assessment: found without the
package, they stop the render with the install command. choice-exercise has no
repository of its own; it is developed and tested in ctm-assessment. The other repositories
keep their own tests and example builds for development, against a ctm-libs
installation (`quarto add Erasmus-CTM/ctm-libs`) with `CTM_COMPONENT_DEV=1`;
see each component's development guide. You can also install the notebook
on its own with `quarto add Erasmus-CTM/pyodide-interaktiv@release/1.10`.
That command includes ctm-libs and a small `ai-feedback` extension for older projects.
Inside the package, the package's ctm-libs serves it; its settings under
`pyodide:` combine key by key across levels, and builds without AI feedback
leave out its Feedback buttons and every AI-only cell option.

**Separately added copies next to the package do not conflict.** The
package installs its folders directly under `_extensions/`, while
`quarto add Erasmus-CTM/<repository>` installs under `_extensions/Erasmus-CTM/`.
Each component uses the ctm-libs installed next to it, so `filters:
[ctm-assessment]` keeps using the tested set (the installation test renders
exactly this situation). A short filter name such as `math-exercise` selects
the package's copy. List either `ctm-assessment` or individual component
filters on a page, not both. A page that combines the package with a separately
added ai-feedback 0.8 (the version before ctm-libs) stops with a message naming
both: a page uses one version.

**Projects set up for ai-feedback.** Install CTM Assessment and list
`filters: [ctm-assessment]`. `quarto add Erasmus-CTM/ai-feedback` now installs
ctm-libs only; on a fresh installation, listing `ai-feedback` fails with
Quarto's extension-not-found error. Remove the old filter entry and its
folder. A stale standalone ai-feedback 0.8.1 listed next to the package's
components still stops with the migration message. Standalone
pyodide-interaktiv 1.9 keeps its generated forwarder for older projects.

**JSXGraph is part of the package.** Do not also run `quarto add
jsxgraph/jsxgraph-quarto` in the same project: Quarto would place that copy
inside the package's `_extensions/jsxgraph/`, where it is never used (rendering
warns about it), and installing or updating the package replaces a JSXGraph
added before it. Use the short filter name `jsxgraph`.

Python exercises use the Pyodide runtime. Text/image feedback requires no Python
execution. Every script loads once per page, whichever filters a page lists.

## Moving a project to CTM Assessment

A project that added the components one by one (`quarto add
Erasmus-CTM/pyodide-interaktiv`, `math-exercise`, `py-exercise`, `ctm-libs`,
`ai-feedback`, often next to `quarto add jsxgraph/jsxgraph-quarto`) moves to the
package in two steps, run in the project folder:

1. Install the package: `quarto add
   https://erasmus-ctm.github.io/ctm-assessment/ctm-assessment.zip`
2. Move the old copies aside and repair the filters:
   `python3 _extensions/ctm-assessment/migrate-project.py`
   (macOS and Linux) or `py _extensions/ctm-assessment/migrate-project.py`
   (Windows). Add `--filters` to also replace the old names in `filters:` by
   `ctm-assessment`.

The script moves (it deletes nothing) every old CTM install under
`_extensions/<owner>/` (`ctm-libs`, `ai-feedback`, `math-exercise`,
`py-exercise`, `choice-exercise`, `pyodide-interaktiv`, `ctm-stack`, `ctm-checkers`), an old
`_extensions/ai-feedback` and a leftover `_extensions/jsxgraph/jsxgraph` into
`.ctm-migration-backup/<UTC time>/files/`, with their relative paths, and writes
a `README.txt` there. It moves a folder only when it is a CTM component (its
`_extension.yml` is the one the package ships, or names CTM as title or author).
These stay where they are and are named: a third-party extension that happens to
carry a component's name, a component the package does not ship (`stack-sympy`:
keep it, or remove it by hand), a symbolic link, and anything that resolves
outside the project. The package's own folders (named by
`_extensions/ctm-assessment/resolved-repos.json`) and other extensions such as
quizdown stay too ([another script](draft/choice/quizdown.qmd) turns quizdown questions into
multiple choice exercises). The script stops with the install command when
`_extensions/ctm-assessment` is missing. Run without `--project` it works on the
project that holds it. Python 3.9 or later; nothing to install.

**To go back:** `python3 _extensions/ctm-assessment/migrate-project.py --undo`
(`py ...` on Windows) moves the folders back and restores the original text of
every rewritten file. It takes the newest backup, or `--undo <UTC time>` a named
one, and works even when the package is no longer installed. It never overwrites:
if a folder it would restore exists again, or a page was changed or deleted since,
it says so and changes nothing. For a deleted page it names the way on: copy the
saved original from `<backup>/files/<path>` back to `<path>`, then run `--undo`
again. If it is interrupted or fails halfway, run it
again: it records each item it restores and carries on. A damaged `manifest.json`
is an error (exit 1), not "nothing to undo".

**What happens to `filters:`.** Quarto finds a filter that names an extension
(`pyodide-interaktiv`, `Erasmus-CTM/pyodide-interaktiv`) by that extension's
name, so after the move the owner-prefixed names of the components the package
ships still run the package's copy. Without `--filters` the script rewrites only
what would break or rest on that fallback, in page front matter, `_quarto.yml`,
`_quarto-*.yml` profiles and `_metadata.yml`:

- `ai-feedback` and `<owner>/ai-feedback` become `ctm-libs` (which carries the
  feedback), or are dropped when the same list names `ctm-libs` or
  `ctm-assessment` already. The package has no `ai-feedback` folder, so Quarto
  stops the build with "Could not run ... ai-feedback as a JSON filter" once the
  old one is gone.
- `<owner>/<component>` becomes `<component>`, but only when
  `_extensions/<owner>/<component>` is among the folders being moved or does not
  exist, and no file of that name sits next to the page or in the
  project (an executable filter such as `filters/math-exercise`; a folder of that
  name, such as a content section `ai-feedback/`, does not count). Otherwise the
  entry is left and named. The same rule applies to `--filters`.

Plain names (`filters: [pyodide-interaktiv, math-exercise]`) are not touched:
the package installs each under its plain name. With `--filters` every CTM
component name, with or without owner, including `ai-feedback`, becomes one
`ctm-assessment`, where the first of them stood. Other filters (local `.lua`
files, quizdown, `jsxgraph`) and the order stay. Only the filter lines are
edited, as text: comments, quoting and line endings elsewhere in the file are
byte for byte as they were, and the originals are saved in the backup folder.
The comment of an entry that is dropped stays on its own line.

Some things are named in the report and left to you: front matter after a blank
line or an HTML comment, a second YAML block in a page, a `metadata-files:`
entry that names old filters, an explicit `.lua` path into an old folder, a
flow list over several lines, a list read from an include, a `"filters":` key
written with quotes, a notebook, and `_extensions/<owner>/<component>` folders
below the project root (`unit/_extensions/...`). When any of these remain, the
script does the safe work first and then exits with status 3 (the summary says
so); with `--dry-run` it exits 0.

`--dry-run` shows what would change without changing it. `--check` changes
nothing and exits with status 1 while anything is left to move, rewrite or fix by
hand (with `--filters`, also while old names remain in `filters:`), for a
course's CI. Items that need your hands, such as a nested install, are named
and not changed by the script: move or edit them yourself. Run the script again at any time: with nothing left to do it says
so and does nothing. If a move fails halfway (a file held open on Windows), the
script stops, names what moved, the backup folder and the `--undo` command, and
exits with status 1.

If the project commits `_extensions/` to Git, commit the removal of the old
folders and the new package folders (`git add -A _extensions`). The backup
folder is a dot-folder that Quarto ignores; add `.ctm-migration-backup/` to
`.gitignore` unless you want to keep it in the repository (the script never
edits `.gitignore`).

New projects load CTM Assessment: install the package and list
`filters: [ctm-assessment]`. Installing and loading pyodide-interaktiv,
math-exercise or py-exercise directly is kept only for existing (legacy)
projects. Such a project may keep its separately added copies and need none of
this. Left next to the package they do not conflict, but a page that names
`Erasmus-CTM/pyodide-interaktiv` stops with "This page combines two CTM
installations" as soon as the two ctm-libs versions differ; the migration
removes that situation.

## Feedback setup

For feedback directly on the page, follow the [connection guide](https://github.com/Erasmus-CTM/ctm-libs/blob/main/docs/installation.md#provider-settings-and-data-sent). Without a connection, Feedback prepares a message to copy into an AI chat.
