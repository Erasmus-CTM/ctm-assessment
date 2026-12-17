# Documentation

New documentation (draft): [https://erasmus-ctm.github.io/ctm-assessment/docs/](https://erasmus-ctm.github.io/ctm-assessment/docs/)

[Back to the project](../README.md)

## For course authors

Start with the [authoring guide](authoring.md) to adapt an activity to your teaching.

- [Download and edit an example](example-source.md)
- [Installation and setup](installation.md)
- [Detailed options and functionality](reference.md)

## For exam IT

- [Offline Python website ZIP](exam-site-zip.md): what it contains, how it is built and checked
- [Serving an offline exam site](exam-server.md): headers, the bundled `serve.py`, nginx and Apache
- [Safe Exam Browser settings](exam-seb.md) and the manual check before the first exam
- [Offline install preparation](offline-install-preparation.md) and [offline browser checks](offline-browser-checks.md)

## For maintainers

- [Development and builds](development.md) and the [CI policy](development/ci-policy.md)
- [Integration workbench](integration-workbench.md): pins, review refs, the builder
- Asset composition and locks: [composition](assets-composition.md), [complete candidate](complete-assets-candidate.md),
  [npm](npm-subset-lock.md), [Python](python-subset-lock.md) and [board](board-subset-lock.md) subsets,
  [standard library availability](stdlib-availability.md), [example assets](example-assets.md)
- [Demo component activation](demo-component-activation.md),
  [source and diagram context fix](source-and-diagram-context-fix.md)
- [Acknowledgements and funding](acknowledgements.md)

## Project records

Dated designs and work logs. They describe decisions at the time they were written; the guides
above describe the current package. Earlier consolidation notes and release plans are kept in this repository's git history.

- **Similar practice problems:** [design of 23 to 25 October 2026](similar-problems.md)
