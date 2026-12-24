# ctm-assessment: Turn course notes into a place to practise

New documentation (draft): [https://erasmus-ctm.github.io/ctm-assessment/docs/](https://erasmus-ctm.github.io/ctm-assessment/docs/)

Bring writing, mathematics, Python, multiple choice and interactive diagrams together on a Quarto page. Students can try an idea, check their work and ask for help while staying close to your explanation.

[Try the activities](https://erasmus-ctm.github.io/ctm-assessment/example.html) · [Authoring guide](docs/authoring.md)

## Try it, then make it yours

Explore the examples as a student: change an answer, run a calculation, or improve a short piece of writing. Then open the source beneath an activity and adapt it for your course.

Choose one small learning goal. Start with an example that comes close, replace its task and draft, and decide how much help students should receive.

## Ideas for your teaching

- Pair a diagram with a mathematics question or a language activity.
- Reuse STACK questions from Moodle, checked in the browser by Maxima.
- Let students complete a short Python function and check it themselves.
- Ask which method fits before students calculate. Each wrong choice shows a [note you wrote](docs/draft/choice/options-and-notes.qmd). You can [bring quizdown questions along](docs/draft/choice/quizdown.qmd).
- Compare a gentle hint with a worked explanation of the same problem.
- Give feedback using the terminology and methods taught in your course.

## Continue in Jupyter

On a Python page, open **Settings**, then **Answers & storage** and **Export my answers**.
Choose **Download Jupyter notebook (.ipynb)**. Run the setup cells first. Students can
continue with their current code and follow links back to the course for checking
and feedback. See the [guide to saving and export](docs/draft/pages/saving-and-progress.qmd#continue-in-jupyter).

## Choose the kind of help

A useful hint leaves the student something to do. You can ask for one question,
a short explanation, or a review focused on a particular skill. The same task
can offer different help at different stages of learning.

**Feedback** can prepare a message to paste into an AI chat you already use.
If your course has an AI service set up, it can show the reply on the exercise
page. AI advice is for discussion and revision; it does not replace your
judgment or the exercise's checks.

## Open an example in your editor

[Example source — download and open in your editor](https://github.com/Erasmus-CTM/ctm-assessment/blob/main/example.qmd).

On GitHub, choose **Download raw file**, then open the saved `.qmd` in your
editor—for example, **VS Code**. The link above is editable Quarto source; use
the example link at the top of this README to try the rendered page.

This example also uses topic includes and feedback settings. Keep those files
in their original folders; the [source download guide](docs/example-source.md)
explains how to get a complete copy.

## Take the next step

- [Adapt your first activity](docs/authoring.md)
- [Install and configure the extension](docs/installation.md) (`quarto add https://erasmus-ctm.github.io/ctm-assessment/ctm-assessment.zip`, also on Windows)
- [Look up a specific option](docs/reference.md)
- [Run Python and exercises without internet in an exam](docs/exam-site-zip.md)
- [All documentation](docs/README.md)

These guides assume you can edit and render a Quarto document. The authoring
guide starts with the teaching task; setup details are kept separately.

## License

AGPL-3.0-or-later. See [LICENSE](LICENSE).

Developed by the **CTM team** for the Erasmus+ project
**“Computational Thinking makes sense of Mathematics”**
(**2023-1-NO01-KA220-HED-000166744**).
[Funding and acknowledgements](docs/acknowledgements.md).

## Coordinated dependency reviews

Normal builds use the component commits pinned in
`integration/feedback/repos.json`. A non-main review commit can declare exact dependency
SHAs in a `CTM-Review-Refs: {"ctm-libs":"<40-character SHA>"}` commit trailer.
The visibly named workflow step prints those refs; the umbrella records them in
`resolved-repos.json`. Main ignores review trailers. Merge upstream changes
first, with merge commits, then rerun consumers with default dependencies before
merging them. Releases and their changes: [CHANGELOG](CHANGELOG.md).
