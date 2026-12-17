# Check generated questions before publishing a course

You can do all the work on GitHub. Save a lesson on `main` as usual. If it needs decisions, GitHub opens one pull request with the proposed maths and STACK questions. The previous site stays online while you review them.

| What did you change? | What happens on a push? |
| --- | --- |
| Prose, ordinary exercises or a pool of tasks you wrote yourself | Build and publish |
| Generated questions that already have the approvals they need | Build and publish |
| A page with `approval: optional` | Build and publish without asking about that page |
| A new generated question or an answer whose approval expired | Open a review for the questions that need a decision |

Every publication still has to pass the course's normal build. A failed question test stops the build. An optional question can still give a warning about unapproved variants. A course that makes every warning an error will stop on that warning.

## Set up once in your browser

Start with a Quarto website that builds from the repository root on `main` and writes to `_site`. Use a repository in which the people who can push to `main` are trusted course authors. The review shows the answers and feedback. Anyone who can read your repository can read them, including through the commit history. Restrict repository access if only teachers should see these answers.

1. Open **Settings → Actions → General**. Select **Allow GitHub Actions to create and approve pull requests**. If your organisation prevents this, use the local command below.
2. Open **Settings → Pages**. Choose **GitHub Actions** as the source. Disable the previous publishing workflow so it cannot publish ahead of review.
3. In the course, choose **Add file → Create new file**. Type each destination below, copy the corresponding file from this folder and commit it. Add the workflow last.

| Copy | Destination in your course |
| --- | --- |
| [course_review.py](course_review.py) | `.github/ctm/course_review.py` |
| [github_review.py](github_review.py) | `.github/ctm/github_review.py` |
| [pages.yml](pages.yml) | `.github/workflows/pages.yml` |

Keep the three files at the same version. If you use the course starter, keep its `scripts/setup.py` and `quarto-extensions.yml`. Pin your course to a tested version so the same tools produce and check the review. If the course needs additional software, add it in the build job.

## When GitHub asks for a review

1. Open **Pull requests → Check the proposed question variants**. Follow the link to the proposed questions. Compare the displayed text and answers with your intention. Check the difficulty, exceptional numbers, worked solutions and feedback. This is a text summary. Check diagrams and interactive controls in a rendered preview too.
2. If **every** proposal is suitable, open **Files changed → Review changes → Approve → Submit review**. This records one person's decision for each displayed proposal. A person with write access must do this. An automated assistant must use the separate agent review commands.
3. Wait for the workflow to finish. The files in **Files changed** should now be the saved decisions in `_variants/`. Merge the pull request. That push builds and publishes the site.

If you spot a mistake, edit the lesson on `main` and close the superseded request. A review of an older commit cannot approve a different lesson. To select individual versions or give a reason for a rejection, use the question's own review page. Keep the resulting history files with your course. A rejection stays in force. If the course asks for more versions than are available, generate more or adjust the target.

If GitHub cannot open a request, look in **Actions** for the first failed step. Check permissions and the question tests. Do not merge a preview file to get past a failed review. If your branch rules dismiss reviews after bot commits, a maintainer may need to review the final history changes as well.

## Choose when to ask

The default is a person's approval. A course using `approval: agent` also accepts current agent approvals. This workflow never commissions an agent. Where an approval is still missing, it asks a person.

To allow tested questions on a particular page without waiting for approval, put this in its YAML header. To choose it for the course, put it in `_quarto.yml`.

```yaml
ctm-assessment:
  variants:
    approval: optional
```

You can also set the GitHub Actions repository variable `CTM_VARIANTS` to `optional` for a course-wide override. This takes precedence over page settings. Leave it unset if even one page must require approval. Nothing in this workflow makes an unapproved question count as approved.

## Work on your computer

Install the course's CTM Assessment extensions and dependencies. From the course folder, run the following command with your own name.

```sh
python .github/ctm/course_review.py local "Alex Teacher"
```

Read the questions in the terminal. Type `APPROVE` only if all are suitable. Press Enter to leave them unchanged. The tool checks the questions again before saving and renders the course with its ordinary settings. When there is nothing to decide, it renders without prompting. Commit the changed files under `_variants/` with your lesson. If rendering fails after you save, the local decisions remain available for you to inspect.

Review uses a temporary copy of the course. Quarto may run your course code and build hooks more than once. Keep deployment in the workflow, outside your render hooks.
