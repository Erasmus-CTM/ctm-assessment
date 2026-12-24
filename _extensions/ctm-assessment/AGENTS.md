# CTM Assessment: rules for AI agents

This course uses the CTM Assessment package in `_extensions/`. Read this file before you write or change a page.

This file is for course projects that use the package. If you work on CTM Assessment itself, follow the developer pages instead.

The file describes the version installed here. The exact parts and commits are in `_extensions/ctm-assessment/resolved-repos.json`. The website may describe a newer version. Where it differs from this file or from the `options.yml` files below, this folder is right for this course.

The guide for agents on the website, as one text file: https://erasmus-ctm.github.io/ctm-assessment/docs/llms-full.txt (the index of all pages is https://erasmus-ctm.github.io/ctm-assessment/docs/llms.txt).

## The rules

1. Write Markdown only. Never write raw HTML. Use these blocks instead:
   - `::: {.hint}` and `::: {.solution}`, closed by `:::`, directly under the exercise.
   - `::: {.reading-step title="Go deeper"}` and `::: {.details title="Table of values"}` for text that stays closed.
   - `::: {.embed src="applet.html" title="What it shows" height="600px"}` for a page inside the page.
   - `::: {#my-target}` and `:::` on the next line for the target of a link.
2. List `filters: [ctm-assessment]` once, in `_quarto.yml`. Do not list `math-exercise`, `py-exercise`, `choice-exercise`, `jsxgraph` or any other CTM filter, and do not run `quarto add` for a single part. One line may stand before `ctm-assessment`: `- path: _extensions/ctm-assessment/tab-ids.lua` with `at: pre-ast`, which links to tab titles need. Add it when a page has tabs (with `markdown-lint: true` such a page warns without it) or when the teacher wants links to tab titles.
3. Do not edit `_extensions/` or `.private-extensions/`. The package is installed there by a script (in a course made from the template: `python scripts/setup.py`).
4. Open every exercise in the dot form: ` ```{.math-exercise}`, ` ```{.py-exercise}`, ` ```{.choice-exercise}` or ` ```{.order-exercise}`. The older form without the dot needs `engine: markdown` in the page header on a Quarto newer than 1.8.
5. Give every exercise its own `#| label:`. Never change a label after students have used the page: they lose their saved answers.
6. Test every exercise. Write at least one right answer and one typical mistake that students really make.
   - A math exercise: `#| tests:` with `- name:`, `answers: [raw("...")]` and `expect: correct` or `expect: wrong`. Do not switch to `mode: custom` just to get tests.
   - A Python exercise: after the lines under `## TESTS ##`, add `## RIGHT ##` (the model answer) and one `## WRONG ##` for each typical mistake. The render runs them.
   - A STACK card: `#| tests:` runs for every variant.
   - A multiple choice question takes no tests. Build each wrong option on a typical mistake, and check yourself that exactly the options with `[x]` are right.
7. Copy option names from the `options.yml` file of the part. Never guess an option:

   | Part | File |
   |---|---|
   | Math exercises | `_extensions/math-exercise/options.yml` |
   | Python exercises | `_extensions/py-exercise/options.yml` |
   | Multiple choice questions | `_extensions/choice-exercise/options.yml` |
   | STACK questions | `_extensions/ctm-stack/options.yml` |
   | Course settings (`ctm-assessment:`) and AI feedback (`ai-feedback:`) | `_extensions/ctm-libs/options.yml` |

   A misspelled `#|` option gives a warning with "did you mean". An unknown key in a settings section gives a warning with the list of known keys.
8. Never put an API key, a token or a password in any file. The render stops when a key is named `api-key`, `key`, `token`, `secret`, `password` or `authorization` in a CTM section. Elsewhere nothing notices it, so keep keys out of every file.
9. Write the task text above the exercise as plain text. `#| task:` is read by the AI feedback only. Students never see it.
10. Set the language once (`lang: nb`), not per exercise.
11. Do not pin versions of single parts. A course made from the template pins one thing: its CTM Assessment commit in `quarto-extensions.yml`.

## Set up the project once

```yaml
filters:
  - ctm-assessment

ctm-assessment:
  strict: true          # a warning of any CTM filter stops the render
  markdown-lint: true   # warns about raw HTML that has a Markdown form

stack:
  cas: maxima           # only if a page has STACK cards; or sympy
```

With `strict: true`, render until there is no warning. Treat every warning that starts with `(W)` or `WARN` as an error.

## The shape of an exercise

A page needs only a `title:` in its header. Put the task text above the exercise, or in it. `_[answer]` is an answer field, and the text inside the brackets is the right answer. A hint comes directly under the exercise.

````markdown
```{.math-exercise}
#| label: week1-derivative
#| vars: x
#| tests:
#|   - name: the right answer
#|     answers: [raw("4*x^3")]
#|     expect: correct
#|   - name: forgot to lower the power
#|     answers: [raw("4*x^4")]
#|     expect: wrong
Differentiate $f(x)=x^4$. Then $f'(x)=$ _[4*x^3]
```

::: {.hint}
Bring the power down as a factor, then lower it by one.
:::

```{.py-exercise}
#| label: week1-mean
def mean(values):
    return sum(values)

## TESTS ##
assert mean([2, 4, 6]) == 4, "The mean of 2, 4 and 6 is 4"
assert mean([1, 2]) == 1.5, "Do not cut off the decimals"
## RIGHT ##
def mean(values):
    return sum(values) / len(values)
## WRONG ##
def mean(values):
    return sum(values) // len(values)
```
````

The math exercise accepts any answer with the same value. Other checks (a number with a tolerance, an exact form, text, a list) are options: see `_extensions/math-exercise/options.yml`. The code above `## TESTS ##` is what students see and edit. Each `assert` message is the hint a student sees when the test fails.

### Multiple choice

Use it only when students must choose a method, a reason or a true statement. If they can type the answer, write a math exercise.

```{.choice-exercise}
#| label: week1-first-step
Which first step helps you to solve $x^2-5x=0$?

> Which factor do both terms share?

1. [x] Factor out $x$.
2. [ ] Divide both sides by $x$.
   > Is $x=0$ a solution? What happens to it when you divide?

$x(x-5)=0$ gives $x=0$ or $x=5$.
```

- One question in each block. Number the options when one is right. Write bullets (`- [x]`) when several can be right.
- A `>` line above the options is a hint. Below an option, indented, it is the note on that option. The text at the end is the explanation. Start it with a sentence, not with a list.
- Write a note on every wrong option. Give the student something to test. Do not name the right option.
- Each student sees the options in another order, so never write "the first one" or "all of the above".
- When the question holds a code block, open and close the exercise with four backticks.
- Questions written for quizdown: `python3 _extensions/choice-exercise/convert-quizdown.py PATH` shows what would change, and `--write` changes the files.

### Steps to put in order

```{.order-exercise}
#| label: week1-solve-linear
Solve $2x+3=7$. Put the steps in order. One of them does not belong.

> Which operation was done to $x$ last?

1. Subtract $3$ on both sides.
2. Divide both sides by $2$.
- Multiply both sides by $2$.

The last operation done to $x$ is undone first.
```

- Number the steps in the right order. The page mixes them. Write no `#| answer:`.
- A bullet below the numbers is a step that does not belong. A `>` line above the list is a hint. The text at the end is the solution.
- Each step is one line with text, formulas, code between backticks, bold or italics. Every two steps must differ.
- If two steps can swap places, do not use this block. Write a `.parsons` list in a math exercise.

## Check your work, in this order

1. `quarto render pages/week-3.qmd` (or `quarto render`). The render runs the tests of math exercises and the `## RIGHT ##` and `## WRONG ##` sections of Python exercises, and stops on the first problem.
2. Look at the page over HTTP, never by double-click: `quarto preview`, or `quarto render` and serve the output folder (`_site` for a website) with `python -m http.server -d _site`. Type each model answer, then each typical mistake. Open every hint and solution. The browser console shows no error. If you have no browser, say so in your report.
3. After a change to `filters:` or old parts: `python3 _extensions/ctm-assessment/migrate-project.py --check --filters`. It changes nothing and prints `No old CTM installs found.` when the project is clean. On Windows, write `py` for `python3`.
4. A STACK question file, outside the render: put the two wheels of `_extensions/ctm-checkers/` on `PYTHONPATH`, then run `python -m ctm_checkers.stack.cli test --file questions/q.xml`. It needs SymPy 1.13.3. Exit code 0 means all tests passed, 1 a test failed, 2 the question cannot be read.

## STACK cards

```{.stack-question}
#| label: expand-product
#| file: ../questions/polynomial-expansion.xml
#| question: Expand a product (form-sensitive)
#| variants: 3
#| tests:
#|   - name: expanded
#|     answers: {ans: ta}
#|     expect: correct
#|   - name: still a product
#|     answers: {ans: '(x+a)*(x+b)'}
#|     expect: {status: partial, score: 0.5}
```

- `file:` is a path from the page. Keep the exported Moodle XML as it is; use a card option when one does the job.
- With `cas: maxima`, install Node 22 or 24 and download the Maxima files once, in the project folder: `python _extensions/ctm-stack/stage-native.py --download --output _ctm-stack-native`. The folder is about 45 MB. Add `_ctm-stack-native/` to `.gitignore`.
- `answers:` names each input of the question (here `ans`). A value is Maxima text and may use the question's variables.
- A card whose question is random renders only after its variants are approved, or at `approval: optional` (see below).
- A card takes only `#| key: value` lines.

## Approving generated variants

Variants made from `variables:` (math) or from a STACK card publish by default only after a person approves them. `ctm-assessment: variants: approval:` says whose approval counts:

| Level | A variant publishes when |
|---|---|
| `required` (the default) | a person approved it |
| `agent` | a person or an AI agent approved it |
| `optional` | it passed its tests |

- Generate proposals as often as you like. Math: `python _extensions/math-exercise/question-variants.py --project . --file PAGE.qmd --label LABEL generate25more`. STACK: the same with `_extensions/ctm-stack/question-variants.py`.
- At `required`, do not approve. Tell the teacher which labels wait for review.
- At `agent`, decide only with the agent commands and `--agent "NAME"` (your model and tool), with a reason for every decision, approvals as well as rejections. STACK: `python _extensions/ctm-stack/question-variants.py agent-export --project . --file PAGE.qmd --label LABEL --output proposals.json`, then `agent-decide --project . --file PAGE.qmd --label LABEL --agent "NAME" --decisions decisions.json`. Math: `python _extensions/math-exercise/variants-review.py --project . --file PAGE.qmd --label LABEL --agent-export proposals.json`, then the same with `--agent "NAME" --decisions decisions.json`. The export says how to write `decisions.json`. Approve a variant that fits the template and hits no exceptional case (a division by zero, a degenerate matrix, a repeated root, an answer that a typical mistake also gives). Otherwise reject it and name the case.
- Never record a decision as a person. If a command refuses to run, stop and tell the teacher.
- Never edit files in `_variants/` by hand.
- Change the level only when the teacher has chosen it.

## Without AI feedback

`ai-feedback: enabled: false` in `_quarto.yml` switches AI feedback off for the whole project. No page can switch it back on. An exercise that only AI feedback can assess then needs `ai-feedback: without-ai:` set to `text`, `self-check` or `drop`, or the build stops. For exams, set `ctm-assessment: exam: true` and read the exam pages of the website.

## Common mistakes and what the render says

| The render says | What to do |
|---|---|
| `Saved answers: not saved on ...` | Add a unique `#| label:` to the exercise. |
| `math-exercise: duplicate question id` or `ctm-stack: duplicate STACK label` | Two exercises or cards share a label. Rename one. |
| `math-exercise question tests failed` | A test gave another result than you wrote. Fix the test or the right answer. |
| `py-exercise: the exercise does not agree with its model answer and typical mistakes` | The `## RIGHT ##` answer fails a test, or a `## WRONG ##` answer passes. Fix the tests or the answers. |
| `... looks like a credential. Remove it` | Delete the key. |
| `... has no right option. Mark it with [x].` | Write `[x]` before the right option of the multiple choice question. |
| `... right options in a numbered list, where students can choose only one. Use bullets:` | Write `-` before every option, or keep one `[x]`. |
| `... has more than one question, the second at ...` | Give each question its own block and label. |
| `order-exercise: ... needs a numbered list with at least two steps ...` | Write the steps as `1.`, `2.`, `3.` in the right order. |
| `... has a list item without a box, at ...` | Write `[ ]` or `[x]` in front of every option. Indent a list inside an option as far as the option's text. |
| `... is not an option of math-exercise` (or `py-exercise`, `choice-exercise`, `ctm-stack`) | A `#|` option is misspelled. |
| `... unknown option ...` (under a section such as `ai-feedback:` or `ctm-assessment:`) | A key is misspelled. The message lists the known keys. |
| `a separately added JSXGraph extension was installed inside this package's copy` | Delete the folder the message names. |
| `This page combines filters that use different ai-feedback versions` | Remove `ai-feedback` from `filters:` and delete the old `_extensions/ai-feedback`. |
| `seed: was removed` or `python-checkers: was removed` | Use generated variants, or `#| checker:` with `check(response, symbols)`. |
| `Stage the owned runtime-v4 package for cas: maxima` | Download the Maxima files (see STACK cards), or use `cas: sympy`. |
| `local assets do not support STACK questions` | A page with STACK cards cannot be built with `ctm-assessment: assets: local`. Use the default (`cdn`) or remove the cards. |
| `required variants publishing needs at least one current approved variant` | Tell the teacher which labels wait for review. |
| `agent variants publishing needs at least one current approved variant (by a person or an agent)` | Decide the variants with the agent commands (see Approving generated variants). |
| `markdown-lint: ... has tabsets, but Quarto drops the ids of ...` | Add the `tab-ids.lua` filter before `ctm-assessment` (see the rules). Every page with tabs warns, with or without links. |

If a message is not here, read it to the end. It usually says what to do.

## Report to the teacher

Say which pages and exercises you added or changed. Say that the render finished with no warning and that the tests pass. Then say what needs a human. That means variants waiting for review (at `approval: agent`, which ones you approved and why), the wording of AI feedback and the math itself. Add anything you did not check, such as the look in a browser.

Checks run in the student's browser, so a determined student can change them. Exercises are for practice, not for marks that count.
