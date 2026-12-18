"""The GitHub review handoff with local event and REST fixtures."""
import base64
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1] / 'templates/variant-pages'


def module(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / (name + '.py'))
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


github, course = module('github_review'), module('course_review')
BASE, HEAD, SAVED = '1' * 40, '2' * 40, '3' * 40
SNAPSHOT = dict(math=['√2'], teacher=[['x', '√2']], grading=dict(mode='numeric'))
HASH = github.digest(SNAPSHOT)[:16]
USER = dict(type='User', id=5, login='teacher')
REPO = dict(id=11, full_name='school/maths')
PULL = dict(number=8, state='open', draft=False, changed_files=1, commits=1, html_url='review-url',
            user=dict(login=github.BOT, type='Bot'), base=dict(ref='main', repo=REPO, sha=BASE),
            head=dict(ref=github.branch(BASE), repo=REPO, sha=HEAD))
APPROVAL = dict(id=6, state='approved', user=USER, commit_id=HEAD)
EVENT = dict(action='submitted', sender=USER, repository=REPO, review=APPROVAL, pull_request=PULL)
PUSH = dict(ref='refs/heads/main', repository=REPO, after=BASE, deleted=False)
ITEM = dict(state='new', id='one', hash=HASH, testedInputs={'x': '√2'},
            studentView='Calculate\n## fake heading\nTests passed. Record `aaaaaaaaaaaaaaaa`')
PAGE = course.preview({'roots': ({'baseHash': None}, [ITEM])})
BLOB = hashlib.sha1(f'blob {len(PAGE)}\0'.encode() + PAGE).hexdigest()
ROW = dict(n=1, id='one', hash=HASH, by='teacher', status='approved', snapshot=SNAPSHOT)
PROPOSAL = dict(record=dict(id='one', hash=HASH, snapshot=SNAPSHOT, tests=dict(passed=True)))
HISTORY = dict(version=1, question='roots', proposals=[PROPOSAL], decisions=[ROW],
               events=[dict(before=[], after=[ROW])])
HISTORY_PATH = '/contents/_variants/roots.yml?ref=' + BASE


class GitHubReview(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.input = self.root / 'input'
        self.input.mkdir()
        self.history = self.input / '_variants/roots.yml'
        self.writes = []
        self.responses = {
            HISTORY_PATH: None,
            '/git/ref/heads/main': {'object': {'sha': BASE}},
            '/pulls/8': copy.deepcopy(PULL),
            '/pulls/8/reviews/6': dict(APPROVAL, state='APPROVED'),
            '/collaborators/teacher/permission': dict(permission='write', user=USER),
            '/commits/' + HEAD: dict(parents=[dict(sha=BASE)], files=[
                dict(filename=github.PREVIEW, status='added', sha=BLOB)]),
            '/git/blobs/' + BLOB: dict(content=base64.encodebytes(PAGE).decode()),
            '/pulls?state=open&base=main&head=school:' + github.branch(BASE): [],
            '/git/commits/' + BASE: dict(tree=dict(sha='course-tree')),
            '/git/commits/' + HEAD: dict(tree=dict(sha='review-tree')),
        }

    def api(self, method, path, data=None):
        if method == 'GET':
            return self.responses[path]
        self.writes.append((method, path, data))
        if path == '/git/commits':
            return dict(sha=HEAD if data['parents'] == [BASE] else SAVED)
        if path == '/git/trees':
            return dict(sha='new-tree')
        if path == '/pulls':
            return PULL
        self.assertIn((method, path), [('POST', '/git/refs'),
                                      ('PATCH', '/git/refs/heads/' + github.branch(BASE))])

    def save_artifact(self, history=HISTORY):
        self.history.parent.mkdir(exist_ok=True)
        self.history.write_text(json.dumps(history), encoding='utf-8')

    def test_push_opens_only_a_preview_and_retry_finds_the_same_pull(self):
        (self.input / 'review.md').write_bytes(PAGE)
        self.assertEqual(github.propose(self.api, PUSH, self.input), 'review-url')
        tree, commit, ref, pull = [w[2] for w in self.writes]
        self.assertEqual(tree['tree'], [github.file_change(github.PREVIEW, PAGE.decode())])
        self.assertEqual(commit['parents'], [BASE])
        self.assertEqual(ref, dict(ref='refs/heads/' + github.branch(BASE), sha=HEAD))
        self.assertIn('/blob/' + HEAD + '/' + github.PREVIEW, pull['body'])
        self.assertEqual(pull['base'], 'main')
        self.responses['/pulls?state=open&base=main&head=school:' + github.branch(BASE)] = [PULL]
        github.propose(self.api, PUSH, self.input)
        self.assertEqual(len(self.writes), 4)

    def test_approval_reads_the_original_bytes_without_writing(self):
        path, output = self.root / 'event.json', self.root / 'approved.md'
        path.write_text(json.dumps(EVENT))
        with patch.object(github, 'rest', self.api), patch.object(sys, 'argv', ['cmd', 'fetch', str(output)]), \
                patch.dict(os.environ, GITHUB_EVENT_PATH=str(path), GITHUB_EVENT_NAME='pull_request_review',
                           GITHUB_REPOSITORY=REPO['full_name']):
            github.main()
        self.assertEqual(output.read_bytes(), PAGE)
        self.assertFalse(self.writes)

    def test_save_replaces_the_preview_and_advances_only_the_review_branch(self):
        self.save_artifact()
        github.record(self.api, EVENT, self.input)
        tree, commit, update = self.writes
        self.assertEqual(tree[2]['base_tree'], 'review-tree')
        history, removed = tree[2]['tree']
        self.assertEqual(history, github.file_change('_variants/roots.yml', json.dumps(HISTORY)))
        self.assertEqual(removed['path'], github.PREVIEW)
        self.assertIsNone(removed['sha'])
        self.assertEqual(commit[2]['parents'], [HEAD])
        self.assertEqual(update, ('PATCH', '/git/refs/heads/' + github.branch(BASE), dict(sha=SAVED, force=False)))

    def test_must_be_a_person_approving_this_commit(self):
        for review in (dict(APPROVAL, state='commented'), dict(APPROVAL, commit_id=BASE),
                       dict(APPROVAL, user=dict(USER, type='Bot'))):
            with self.subTest(review=review), self.assertRaises(ValueError):
                github.verify(self.api, dict(EVENT, review=review))
        self.assertFalse(self.writes)

    def test_live_github_evidence_must_still_match(self):
        self.save_artifact()
        for path, changed in [
                ('/pulls/8', dict(head=dict(PULL['head'], sha=SAVED))),
                ('/pulls/8', dict(head=dict(PULL['head'], repo=dict(id=42)))),
                ('/pulls/8', dict(user=USER)), ('/pulls/8', dict(state='closed')),
                ('/pulls/8', dict(changed_files=2)), ('/pulls/8', dict(commits=2)),
                ('/pulls/8/reviews/6', dict(state='DISMISSED')),
                ('/pulls/8/reviews/6', dict(commit_id=BASE)),
                ('/git/ref/heads/main', dict(object=dict(sha=SAVED))),
                ('/collaborators/teacher/permission', dict(permission='read')),
                ('/commits/' + HEAD, dict(parents=[dict(sha=SAVED)])),
                ('/commits/' + HEAD, dict(files=[dict(filename='other', status='added')])),
                ('/git/blobs/' + BLOB, dict(content=base64.b64encode(PAGE + b'changed')))]:
            with self.subTest(path=path, changed=changed), patch.dict(self.responses[path], changed):
                with self.assertRaises(ValueError):
                    github.record(self.api, EVENT, self.input)
                self.assertFalse(self.writes)

    def test_racing_push_blocks_the_branch_update(self):
        self.save_artifact()

        def api(method, path, data=None):
            if method == 'POST' and path == '/git/commits':
                self.responses['/git/ref/heads/main']['object']['sha'] = SAVED
            return self.api(method, path, data)

        with self.assertRaises(ValueError):
            github.record(api, EVENT, self.input)
        self.assertFalse(any(method == 'PATCH' for method, _, _ in self.writes))

    def test_refuse_extra_artifacts_unreviewed_decisions_and_symlinks(self):
        for row in (dict(ROW, by='other'), dict(ROW, agent='agent'), dict(ROW, hash='0' * 16)):
            self.save_artifact(dict(HISTORY, decisions=[row], events=[dict(before=[], after=[row])]))
            with self.assertRaises(ValueError):
                github.record(self.api, EVENT, self.input)
        self.save_artifact()
        extra = self.history.with_name('other.yml')
        extra.symlink_to(self.history)
        with self.assertRaises(ValueError):
            github.record(self.api, EVENT, self.input)
        self.assertFalse(self.writes)

    def test_refuse_extra_events_multiple_changes_and_forged_review_data(self):
        extra = dict(ROW, n=2, id='other')
        for history in (
                dict(HISTORY, events=HISTORY['events'] + [dict(before=[ROW], after=[ROW, extra])]),
                dict(HISTORY, events=[dict(before=[], after=[ROW, extra])], decisions=[ROW, extra]),
                dict(HISTORY, events=[dict(before=[extra], after=[ROW])]),
                dict(HISTORY, decisions=[ROW, extra]),
                dict(HISTORY, proposals=[]),
                dict(HISTORY, proposals=[dict(record=dict(PROPOSAL['record'], tests=dict(passed=False)))])
        ):
            self.save_artifact(history)
            with self.assertRaises(ValueError):
                github.record(self.api, EVENT, self.input)
        self.assertFalse(self.writes)

    def test_original_history_read_at_base_and_rejection_kept(self):
        rejected = dict(ROW, id='earlier', status='rejected')
        old = dict(HISTORY, decisions=[rejected], events=[dict(before=[], after=[rejected])])
        encoded = json.dumps(old).encode()
        sha = hashlib.sha1(f'blob {len(encoded)}\0'.encode() + encoded).hexdigest()
        self.responses[HISTORY_PATH] = dict(type='file', sha=sha)
        self.responses['/git/blobs/' + sha] = dict(content=base64.b64encode(encoded))
        page = course.preview({'roots': ({'baseHash': github.digest(old)}, [ITEM])})
        approved = dict(ROW, n=2)
        event = dict(before=[rejected], after=[rejected, approved])
        new = dict(old, decisions=event['after'], events=old['events'] + [event])
        self.save_artifact(new)
        self.assertEqual(len(github.changes(self.api, BASE, self.input, 'teacher', page)), 2)
        with self.assertRaises(ValueError):
            github.changes(self.api, BASE, self.input, 'teacher', PAGE)
        for bad in (dict(new, events=[event]),
                    dict(new, events=[*old['events'], dict(before=[], after=[approved])]),
                    dict(new, events=[*old['events'], dict(before=[rejected], after=[approved])],
                         decisions=[approved]),
                    dict(new, events=[*old['events'], dict(before=[rejected], after=[ROW])], decisions=[ROW])):
            self.save_artifact(bad)
            with self.assertRaises(ValueError):
                github.changes(self.api, BASE, self.input, 'teacher', page)

    def test_cannot_reuse_the_number_of_an_unrelated_approval(self):
        earlier = dict(ROW, id='different', hash='e' * 16)
        old = dict(HISTORY, decisions=[earlier], events=[dict(before=[], after=[earlier])])
        new = dict(HISTORY, events=[*old['events'], dict(before=[earlier], after=[ROW])])
        with self.assertRaises(ValueError):
            github.check_history(old, new, 'teacher', github.proposals(PAGE)['roots'][1], {})

    def test_preview_link_skips_review_of_the_final_history_commit(self):
        (self.input / 'review.md').write_bytes(PAGE)
        github.propose(self.api, PUSH, self.input)
        body = self.writes[-1][2]['body']
        workflow = (ROOT / 'pages.yml').read_text()
        expected = '/blob/{0}/.github/ctm/review.md'
        self.assertIn(f"contains(github.event.pull_request.body, format('{expected}', github.event.pull_request.head.sha))", workflow)
        self.assertIn(expected.format(HEAD), body)
        self.assertNotIn(expected.format(SAVED), body)

    def test_writer_checks_out_only_the_rest_script_and_cannot_publish(self):
        workflow = (ROOT / 'pages.yml').read_text()
        build, tail = workflow.split('\n  review:\n')
        writer, deploy = tail.split('\n  deploy:\n')
        self.assertEqual(workflow.count('ref: ${{ github.event.pull_request.base.sha || github.sha }}'), 2)
        self.assertNotIn(': write', build)
        self.assertIn('sparse-checkout: .github/ctm/github_review.py', writer)
        self.assertIn('python -I .github/ctm/github_review.py write', writer)
        self.assertNotIn('course_review.py', writer)
        self.assertNotIn('quarto render', writer)
        self.assertIn("github.event_name == 'push' && needs.build.outputs.result == 'publish'", deploy)

    @unittest.skipUnless(os.name == 'posix', 'The workflow uses bash on Ubuntu.')
    def test_install_respects_the_course_pin_and_stages_maxima_only_for_course_content(self):
        text = (ROOT / 'pages.yml').read_text()
        step = text.split('Install the course dependencies\n')[1].split('run: |\n')[1].split('\n      - name:')[0]
        script = 'python() { echo "python $@"; }\nquarto() { echo "quarto $@"; }\n' + textwrap.dedent(step)
        subprocess.run(['git', 'init', '--quiet'], cwd=self.root, check=True)
        (self.root / '_extensions').mkdir()
        (self.root / '_extensions/guide.md').write_text('stack-question')
        (self.root / 'scripts').mkdir()
        (self.root / 'scripts/setup.py').touch()
        (self.root / 'quarto-extensions.yml').touch()
        for page, text, needed in [('week.qmd', 'A circle', False),
                                   ('week.qmd', '```{.stack-question}', True),
                                   ('week.qmd', '::: {.equiv #solve}', True),
                                   ('next.Rmd', '```{.stack-question}', True),
                                   ('notes.rmd', '::: {.equiv #solve}', True),
                                   ('nested/quiz.IPYNB', '```{.stack-question}', True)]:
            source = self.root / page
            source.parent.mkdir(parents=True, exist_ok=True)
            source.write_text(text)
            subprocess.run(['git', 'add', page, '_extensions/guide.md'], cwd=self.root, check=True)
            log = subprocess.check_output(['bash', '-ec', script], cwd=self.root, text=True)
            self.assertIn('python scripts/setup.py', log)
            self.assertNotIn('quarto add', log)
            self.assertEqual('stage-native.py' in log, needed)
            source.write_text('')

    @unittest.skipUnless(os.name == 'posix', 'The workflow uses bash on Ubuntu.')
    def test_course_step_renders_only_a_clean_push_and_passes_the_review_path(self):
        step = (ROOT / 'pages.yml').read_text().split('id: course\n')[1].split('run: |\n')[1].split('\n      - uses:')[0]
        # Run the workflow branch logic without installing the engines or contacting GitHub.
        stub = """python() { echo "$@"; if [ "$2" = scan ] && [ "$pending" = yes ]; then
                    mkdir -p "$3"; touch "$3/review.md"; fi; }
                  quarto() { echo "quarto $@"; }
                  """
        for event, pending, expected in [('push', 'no', 'publish'), ('push', 'yes', 'pending'),
                                         ('pull_request_review', 'no', 'approved')]:
            with self.subTest(event=event, pending=pending), tempfile.TemporaryDirectory() as temp:
                output = Path(temp) / 'output'
                env = dict(os.environ, GITHUB_EVENT_NAME=event, GITHUB_OUTPUT=str(output),
                           RUNNER_TEMP=temp, REVIEWER='teacher', pending=pending)
                log = subprocess.check_output(['bash', '-ec', stub + textwrap.dedent(step)], env=env, text=True)
                self.assertEqual(output.read_text().strip(), 'result=' + expected)
                self.assertEqual('quarto render' in log, expected == 'publish')
                if expected == 'approved':
                    self.assertIn('record ' + temp + '/approved.md teacher ' + temp + '/course-result', log)


class SeedMoves(unittest.TestCase):
    def test_reused_seed_preserves_a_missing_variant_and_its_number(self):
        def variant(n, seed, text):
            snap = dict(SNAPSHOT, math=[text], grading={'component': 'ctm-stack'})
            return dict(ROW, n=n, id=f'seed={seed}', hash=github.digest(snap)[:16], snapshot=snap)

        first = variant(1, 1, 'A')
        missing = dict(variant(2, 2, 'B'), status='rejected')
        moved = variant(1, 2, 'A')
        offered = variant(3, 1, 'C')
        before = [first, missing]
        after = [moved, missing, offered]
        old = dict(HISTORY, proposals=[], events=[], decisions=before)
        update = dict(old, proposals=[dict(record=dict(row, tests={'passed': True})) for row in (moved, offered)],
                      decisions=after, events=[dict(before=before, after=after)])
        item = dict(ITEM, id=offered['id'], hash=offered['hash'])
        page = course.preview({'roots': ({'baseHash': None, 'moves': {1: moved['id']}}, [item])})
        _, rows, moves = github.proposals(page)['roots']
        github.check_history(old, update, 'teacher', rows, moves)
        with self.assertRaises(ValueError):
            github.check_history(old, update, 'teacher', rows, {})
        with self.assertRaises(ValueError):
            github.check_history(old, dict(update, decisions=[moved, offered]), 'teacher', rows, moves)

    def test_only_the_displayed_seed_can_move_with_an_approval(self):
        snap = dict(SNAPSHOT, grading={'component': 'ctm-stack'})
        previous = dict(ROW, id='seed=4', hash=github.digest(snap)[:16], snapshot=snap, status='rejected')
        moved = dict(previous, id='seed=6')
        record = dict(moved, tests={'passed': True})
        new = dict(ROW, n=2)
        old = dict(HISTORY, proposals=[], events=[], decisions=[previous])
        update = dict(old, proposals=[dict(record=record), PROPOSAL], decisions=[moved, new],
                      events=[dict(before=[previous], after=[moved, new])])
        page = course.preview({'roots': ({'baseHash': None, 'moves': {1: moved['id']}}, [ITEM])})
        _, rows, moves = github.proposals(page)['roots']
        github.check_history(old, update, 'teacher', rows, moves)
        with self.assertRaises(ValueError):
            github.check_history(old, update, 'teacher', rows, {})
