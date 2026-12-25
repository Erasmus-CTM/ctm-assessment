# Offline Python website ZIP

This website contains two Python IDE pages using the existing
pyodide-interaktiv windows and the shared page worker, and an **Exercises**
page with math-exercises and a py-exercise, which uses a fresh worker for each Check (a
technical check that the checkers run offline; its verdicts are not exam
evidence, see [What is and is not tamper-proof](#what-is-and-is-not-tamper-proof), at the end of this page). P13
adapts those windows; editing, saved answers, copy and export remain
available. It carries the complete verified asset bundle. JSXGraph boards and
STACK questions are online only: a local or exam render of a page with either
stops.

This IDE opts out of the frontend's default background package preloads;
explicit Python imports still request their required local packages. The
reviewed frontend commit is explicit in the workflow. Timing and request
measurements establish the observed effect; no speed threshold is assumed.

The workflow rebuilds the approved vendor lock from the exact inputs and checks its SHA-256,
so it needs no stored Actions artifact. It reproduces the reviewed vendor selections with the canonical
composer, then binds the worker, plugin and service worker to exact component
pins. The bundle includes the JSXGraph 1.14.4 distribution. The current complete lock has 3,236 files and SHA-256
`c5bc9d4a3db85d084e71e9b1cbf33f9d2e6ea1ab44f1a8339497c56b3b6558ec`
for ctm-libs `eb64d0a` and pyodide-interaktiv `706d49d`. Its small receipt is
`integration/p13-complete-assets.json` (the SHA-256, the number of files and the two
application commits); raw locks and logs remain CI artifacts, and the frozen older inspector
and its receipts are retained. The workflow stops when
the receipt's `application_refs` differ from the ctm-libs and pyodide-interaktiv pins in
`integration/feedback/repos.json`.

Until the exam site has its first release, the lock moves with those two pins. To re-pin it:

1. Move both pins together:
   `python scripts/setup-feedback-integration.py --update-pins --only ctm-libs,pyodide-interaktiv`.
2. Build the proposed lock and its diff against the approved vendor lock: dispatch
   `p13-lock-review.yml` on the branch (artifact `unapproved-p13-lock-review`), or run
   `scripts/review-p13-assets.py` with checkouts of the two pinned commits.
3. Review the summary and the diff. Only the application files of the two components (their
   commit-named paths and bytes), `manifest.json` and `THIRD-PARTY-NOTICES.md` should change;
   the vendor subset hashes and payloads stay the same.
4. Write the new SHA-256, file count and commits into `integration/p13-complete-assets.json`
   and into the paragraph above. `tests/test_public_text.py` fails while this page names
   another SHA-256 than the receipt.

Deployment verification (`verify_deployment` in `scripts/p13_assets.py`) checks
three things. Every file under `_ctm-assets/` must match the complete lock. The
eight application scripts that Quarto copies into the site (four from ctm-libs,
four from pyodide-interaktiv: the worker, runtime and cell files and
`coi-serviceworker.js`) must be present and equal the locked source bytes,
including any served gzip representation. Every other script file of the site (`.js`, `.mjs`, `.cjs`, `.wasm`, `.py`, `.pyc`,
`.whl`, `.zip`, `.so`, and a gzip copy of one) outside the `_ctm-assets/` folder at the site root
must have its path on the reviewed list `SITE_SCRIPTS` in the same file; a script that is
not listed fails the check with its path. A gzip copy of any file must unpack to exactly the bytes of the file it
sits next to (a gzip copy of a script also needs that script). The version suffix of a component folder under
`site_libs/quarto-contrib/` is not part of a listed path, and a component may have only one
version folder. This path list does not preapprove the contents of generated scripts or inline code.
The build records every file in `exam-evidence.json`, including the HTML pages,
and checks the extracted files against that inventory before browser testing.
The record includes the source revisions, asset receipt and ZIP digest. These
checks establish which bytes passed the tests. They do not authenticate the
person who approved the release. Repository and upstream
licence texts and source references are included.

Start **Rendered offline Python website ZIP** from Actions on the branch to test.
This workflow is optional for ordinary merges. To try unmerged component commits,
name them in a `CTM-Review-Refs` trailer on the selected branch's head (see
[Review refs in CI](development.md#review-refs-in-ci)). Such a trailer can change only
the components outside the locked application: math-exercise, py-exercise,
ctm-checkers, ctm-stack and JSXGraph. The build stops when the trailer names
ctm-libs or pyodide-interaktiv, because those must equal the `application_refs` of
the receipt; re-pin them together with the lock instead. It also stops when the
trailer names ctm-assessment, because the exam site uses the selected checkout.
`main` and release tags always build from the pins in
`integration/feedback/repos.json`. `exam-evidence.json` names the component commits
that were built under `components`, and those that differ from the pins under
`review_refs` (empty for a build from the pins).

The canonical carried installer and profile writer render `offline,exam`.
The exam profile sets `ctm-assessment: exam: true`, so AI feedback and similar-problem generation are off whatever another level says, and a build without local assets stops; answer saving and export remain on. Exam output is text
and PNG only: returned HTML stays literal, and executable animations and canvas
upgrades are disabled. Private build metadata is excluded.

The ZIP holds the contents of `_site-exam`, with `index.html` at its root,
`README-IT.txt` and `serve.py` (the [offline server](exam-server.md),
Python 3.12 or newer, standard library only). `SHA256SUMS` is published beside
the ZIP. CI extracts that exact ZIP and tests the IDE pages at the web root and below
`/dept/python/`; the exercise page is graded with every external request
refused, served by the extracted `serve.py` at both places
(`tools/offline-ide-exercises.mjs`). Real editor changes and Run execute basic Python; the nested page separately
checks an optional local NumPy import while external requests are refused.
Editor-ready and Run-enabled times are observation upper bounds, not exact
readiness events. First-run and warm-run durations are measured separately,
without speed thresholds. The plain-LAN contexts record actual Pyodide requests
from before navigation; strict-probe request lists cover only the probe interval. The existing strict
checker runs five fresh loads per page with isolation headers. A separate
ordinary static server tests plain LAN HTTP without custom headers.
The website artifact is uploaded only after acceptance. Its single ZIP is
uploaded as-is (archive:false), so downloading it does not add an outer ZIP.
For a release tag (`vX.Y.Z`) the accepted ZIP, `SHA256SUMS`, `exam-evidence.json` and
`README-IT.txt` are attached to that GitHub release.
A read-only job then downloads them from the release and checks the ZIP and
`exam-evidence.json` against `SHA256SUMS` on Linux, macOS and Windows, with the
commands that the exam guide (`docs/draft/exams/build-exam-site.qmd`) gives IT
(`sha256sum`, `shasum`, `certutil`), and checks that this `SHA256SUMS` is the one
of the accepted build.

Plain LAN HTTP supports Run and terminate/restart Stop; a restart resets Python
variables but preserves editor text and saved answers. Because the answers are saved in the browser, every candidate
must start with a fresh browser profile (their own login on the machine, a wiped machine, or on a shared iPad SEB's clear-session setting or a device reset); otherwise the next
candidate sees the previous one's code and answers. A secure page with
COOP `same-origin` and COEP `require-corp` supports cooperative interruption and
interactive input when its browser provides the required APIs. Stop falls back
to a restart if an interrupt does not unwind within two seconds. stop-after
(default 20 seconds) displays a slow-operation notice; it does not kill code.
The IDE's Stop button remains available immediately.

CI also runs fixed Chromium release branches 139.0.7258.138 and
147.0.7727.117, corresponding to SEB Windows CEF branches 139 and 147. CfT does
not provide the exact CEF patches 139.0.7258.139 and 147.0.7727.118; these are
one-patch-earlier engine proxies. WebKit uses Playwright 1.55.1 on macOS 15.
Engine tests are not real-SEB certification. Windows, macOS and iOS manual
checks remain required; see [Safe Exam Browser settings](exam-seb.md).
AC's established hand-in is text copied between windows on the existing exam
web server. Pictures and input have not been exam requirements. The real
server headers and SEB clipboard/download policy must be checked there.

P16 measurements use `loading-timing.cjs` with measurement-only existing,
Check, idle and interaction startup modes. AC chose to keep current interpreter
startup and `preload-packages: false` for exams; a default change waits for
network-profile evidence. The curated local results are in
`integration/p13-loading-summary.json`; raw traces remain outside Git.

This paragraph is included in the ZIP as `README-IT.txt`:

<!-- IT -->
Check the ZIP against SHA256SUMS (sha256sum -c SHA256SUMS). Extract every file in this ZIP into the webserver directory where the Python site should appear. Keep index.html, site_libs, _ctm-assets and the other supplied files together; do not rename or flatten their folders. Every regular file below that directory is public, so keep the TLS certificate and private key outside it. Any static web server works. For the recommended isolation headers either configure them (docs/exam-server.md in CTM Assessment) or run the included server, which needs only Python 3.12 or newer: python3 serve.py <directory> --bind 0.0.0.0 --port 8443 --cert /etc/ssl/exam.crt --key /etc/ssl/private/exam.key. The included server refuses to start when the private key resolves inside the served directory. Open the site's web address using the approved SEB configuration on Windows, macOS or iOS after its manual acceptance check (docs/exam-seb.md). Chrome/Edge can also open the site. No Quarto, Node or package installation is needed on the webserver. Plain HTTP supports Run and Stop; Stop restarts Python and resets its variables. Interactive input and cooperative interruption require a secure page with isolation headers and browser support. Copy and paste text into the exam answer window as usual; its SEB policy must permit this. The candidate's code and saved answers are kept in the browser and shown again after a reload. Every candidate must therefore start with a fresh browser profile: each candidate logs in under their own name on the machine, or the machine is wiped before the next candidate (on a shared iPad: SEB's clear-session setting, which clears the browser session, or a device reset). If two candidates use the same browser profile one after the other, the second sees the first one's code and answers. Do not clear browsing data during a candidate's sitting, because the saved answers are lost. External internet access is not required.
<!-- /IT -->

## What is and is not tamper-proof

The exam IDE is pyodide-interaktiv: the learner writes and runs code, and the hand-in is the text that
the learner copies into the exam's answer field. What the examiner reads is that text, which the examiner
grades; no checker's verdict is part of the evidence.

**math-exercise, py-exercise and choice-exercise are practice tools, not exam tools.** Their grading
runs in the learner's browser. A fresh Python exercise worker prevents ordinary
changes to files, names and library settings from affecting another Check.
The notebook cells share their page interpreter. Ordinary math checks share a
separate grading worker. Each custom math check starts a fresh worker.
Workers reuse the Python files that the page has already downloaded for checks.
If the server sets a Content Security Policy, allow `blob:` for workers
and module scripts on pages with those exercises.
Saved answers and results live in the browser. These
working-state boundaries do not make a browser-side verdict evidence of learning.

So: **do not use a verdict of math-exercise, py-exercise or choice-exercise, shown on the page or exported, as exam evidence.**
Grade the hand-in text. The **Exercises** page of this website is a check that the checkers run offline
(`tools/offline-ide-exercises.mjs`); leave it out of the navigation of a real exam if the exam does not need it.

What does hold in an exam build (`ctm-assessment: exam: true`, output mode `exam`): returned HTML is shown as
literal text and runs no script, there is no AI feedback, and a learner's Python runs in a worker, never as script of
the page.
